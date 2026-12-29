#!/usr/bin/env python3
"""Shared full-corpus audit gate for autocrank .spool files.

Checks:
1. `autocrank spool lint --strict --json`
2. SQLite integrity, application_id (0x41435350), and manifest completeness
3. Item/body invariants (empty statements, case-insensitive ID collisions, valid states, sizes)
4. Graph & link integrity (dangling deps/links, self-loops, dep cycles, dangling [[@self/...]])
5. Encoding, control characters, and comm-diagram.js row-initial bracket edge cases
6. Optional 100% full-corpus real KaTeX render via `lib/katex_check.mjs`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
KATEX_CHECK_MJS = Path(__file__).resolve().parent / "katex_check.mjs"
SPOOL_APP_ID = 0x41435350
VALID_STATES = {"formal", "verified", "refereed", "checked", "unverified", "adopted", "draft", "stale", "gap", "fail", "falsified"}
SELF_LINK_RE = re.compile(r"\[\[@self/([^\]|]+)(?:\|[^\]]*)?\]\]")
BAD_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\u200c\u200d\u202a-\u202e\u2060\ufeff\ufffd]")
BS_NON_ASCII_RE = re.compile(r"(?<!\\)\\([^\x00-\x7f])")
DIAG_ROW_BRACKET_RE = re.compile(r"\\\\\s*\[(?!\s*-?\d+(?:\.\d+)?\s*(?:pt|ex|em|mu|mm|cm|in|pc|bp|dd|cc|sp)\s*\])")


def find_autocrank_bin() -> str | None:
    env_bin = os.environ.get("AUTOCRANK_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    on_path = shutil.which("autocrank")
    if on_path:
        return on_path
    for rel in (
        REPO_ROOT.parent / "autocrank" / "target" / "release" / "autocrank",
        REPO_ROOT.parent / "autocrank" / "target" / "debug" / "autocrank",
    ):
        if rel.is_file():
            return str(rel)
    return None


def strip_fenced_blocks(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Remove fenced ``` blocks, returning (outside_text, [(lang, body), ...])."""
    out_lines: list[str] = []
    fences: list[tuple[str, str]] = []
    in_fence = False
    lang = ""
    buf: list[str] = []
    for line in text.splitlines():
        s = line.lstrip()
        if s.startswith("```"):
            if not in_fence:
                in_fence = True
                lang = s[3:].strip().lower()
                buf = []
            else:
                fences.append((lang, "\n".join(buf)))
                in_fence = False
                lang = ""
                buf = []
            out_lines.append("")
            continue
        if in_fence:
            buf.append(line)
        else:
            out_lines.append(line)
    return "\n".join(out_lines), fences


def extract_math_spans(text: str) -> list[tuple[bool, str]]:
    """Extract (is_display, tex) spans outside fenced code blocks."""
    clean, _ = strip_fenced_blocks(text)
    spans: list[tuple[bool, str]] = []
    n = len(clean)
    i = 0
    while i < n:
        if clean[i] == "\\" and i + 1 < n and clean[i + 1] == "$":
            i += 2
            continue
        if clean[i] == "$":
            is_disp = i + 1 < n and clean[i + 1] == "$"
            dlen = 2 if is_disp else 1
            start = i + dlen
            j = start
            found = -1
            while j < n:
                if clean[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if is_disp:
                    if j + 1 < n and clean[j] == "$" and clean[j + 1] == "$":
                        found = j
                        break
                else:
                    if clean[j] == "$":
                        found = j
                        break
                j += 1
            if found != -1:
                tex = clean[start:found].strip()
                if tex:
                    spans.append((is_disp, tex))
                i = found + dlen
                continue
            break
        i += 1
    return spans


def count_dep_cycles(edges: list[tuple[str, str]]) -> int:
    adj: dict[str, list[str]] = defaultdict(list)
    nodes: set[str] = set()
    for u, v in edges:
        adj[u].append(v)
        nodes.add(u)
        nodes.add(v)
    color: dict[str, int] = {}
    cycles = 0
    for start in sorted(nodes):
        if color.get(start, 0) != 0:
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        color[start] = 1
        while stack:
            u, idx = stack[-1]
            nbrs = adj.get(u, ())
            if idx < len(nbrs):
                stack[-1] = (u, idx + 1)
                v = nbrs[idx]
                c = color.get(v, 0)
                if c == 1:
                    cycles += 1
                elif c == 0:
                    color[v] = 1
                    stack.append((v, 0))
            else:
                color[u] = 2
                stack.pop()
    return cycles


def load_scope_macros(con: sqlite3.Connection) -> dict[str, str]:
    macros: dict[str, str] = {}
    for _scope, stem, tex, expanded_tex in con.execute(
        "SELECT scope_id, stem, tex, expanded_tex FROM scope_symbols ORDER BY scope_id, stem"
    ):
        clean_stem = stem.strip().lstrip("\\")
        if not clean_stem:
            continue
        body = (expanded_tex or tex or "").strip()
        if not body:
            continue
        # Guard against direct self-invocation (`\foo -> \foo`)
        if re.search(rf"(?<!\\)\\{re.escape(clean_stem)}(?![A-Za-z@])", body):
            continue
        macros[f"\\{clean_stem}"] = body
    return macros


def run_autocrank_lint(spool_path: Path) -> dict[str, Any]:
    ac = find_autocrank_bin()
    if not ac:
        return {"skipped": True, "reason": "autocrank binary not found on PATH or ../autocrank/target/"}
    proc = subprocess.run(
        [ac, "spool", "lint", "--max-examples", "20", "--json", str(spool_path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        return {"error": proc.stderr.strip() or f"exit {proc.returncode}"}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"error": f"non-JSON lint output: {proc.stdout[:300]}"}


def run_katex_audit(con: sqlite3.Connection, max_examples: int = 25) -> dict[str, Any]:
    node = os.environ.get("NODE_BIN") or shutil.which("node")
    if not node:
        nix_nodes = sorted(Path("/nix/store").glob("*-nodejs-*/bin/node"))
        if nix_nodes:
            node = str(nix_nodes[-1])
    if not node:
        return {"skipped": True, "reason": "node not found on PATH"}
    macros = load_scope_macros(con)
    spans: list[dict[str, Any]] = []
    rows = con.execute(
        """
        SELECT i.id, i.title, i.statement, COALESCE(b.proof_or_prose, ''), COALESCE(b.notes, '')
        FROM items i
        LEFT JOIN bodies b ON b.item_id = i.id
        ORDER BY i.seq
        """
    )
    for item_id, title, stmt, proof, notes in rows:
        for field_name, text in (("title", title), ("statement", stmt), ("proof", proof), ("notes", notes)):
            if not text or "$" not in text:
                continue
            for is_disp, tex in extract_math_spans(text):
                spans.append({"loc": f"{item_id}.{field_name}", "display": is_disp, "tex": tex})

    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump({"macros": macros, "spans": spans, "max_examples": max_examples}, tf)
        tmp_path = Path(tf.name)
    try:
        proc = subprocess.run([node, str(KATEX_CHECK_MJS), str(tmp_path)], capture_output=True, text=True)
        if proc.returncode != 0:
            return {"error": proc.stderr.strip() or f"node exited {proc.returncode}"}
        result = json.loads(proc.stdout)
        result["macro_count"] = len(macros)
        return result
    finally:
        tmp_path.unlink(missing_ok=True)


def audit_spool(spool_path: Path, run_katex: bool = True, max_examples: int = 15) -> dict[str, Any]:
    spool_path = spool_path.resolve()
    raw_bytes = spool_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    con = sqlite3.connect(f"file:{spool_path}?mode=ro", uri=True)
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        app_id = con.execute("PRAGMA application_id").fetchone()[0]
        manifest = dict(con.execute("SELECT key, value FROM manifest").fetchall())

        items = con.execute(
            """
            SELECT i.id, i.slug, i.kind, i.title, i.statement, i.state, i.scope_id,
                   COALESCE(b.proof_or_prose, ''), COALESCE(b.notes, '')
            FROM items i
            LEFT JOIN bodies b ON b.item_id = i.id
            ORDER BY i.seq
            """
        ).fetchall()

        all_ids = {r[0] for r in items}
        lower_counts = Counter(r[0].lower() for r in items)
        ci_collisions = [k for k, v in lower_counts.items() if v > 1]

        empty_statements: list[str] = []
        unknown_states: list[str] = []
        stmt_sizes: list[int] = []
        over_8kb: list[str] = []
        dangling_self_links: list[str] = []
        bad_ctrl_items: list[str] = []
        bs_non_ascii_items: list[str] = []
        diag_bracket_items: list[str] = []
        kinds = Counter()

        for item_id, _slug, kind, title, stmt, state, _scope_id, proof, notes in items:
            kinds[kind] += 1
            stmt_b = len(stmt.encode("utf-8"))
            stmt_sizes.append(stmt_b)
            if not stmt.strip():
                empty_statements.append(item_id)
            if stmt_b > 8192:
                over_8kb.append(f"{item_id} ({stmt_b} B)")
            if state.strip().lower() not in VALID_STATES:
                unknown_states.append(f"{item_id}:{state}")

            for field_name, txt in (("title", title), ("statement", stmt), ("proof", proof), ("notes", notes)):
                if not txt:
                    continue
                if BAD_CTRL_RE.search(txt) and len(bad_ctrl_items) < max_examples:
                    bad_ctrl_items.append(f"{item_id}.{field_name}")
                if BS_NON_ASCII_RE.search(txt) and len(bs_non_ascii_items) < max_examples:
                    bs_non_ascii_items.append(f"{item_id}.{field_name}")
                for m in SELF_LINK_RE.finditer(txt):
                    tgt = m.group(1).strip()
                    if tgt not in all_ids and len(dangling_self_links) < max_examples:
                        dangling_self_links.append(f"{item_id} -> {tgt}")
                _, fences = strip_fenced_blocks(txt)
                for lang, body in fences:
                    if lang in ("xymatrix", "tikzcd") and DIAG_ROW_BRACKET_RE.search(body):
                        if len(diag_bracket_items) < max_examples:
                            diag_bracket_items.append(f"{item_id}.{field_name}")

        deps = con.execute("SELECT from_id, to_id FROM deps").fetchall()
        links = con.execute("SELECT from_id, to_id FROM links").fetchall()
        dangling_deps = [f"{u}->{v}" for u, v in deps if u not in all_ids or v not in all_ids][:max_examples]
        dangling_links = [f"{u}->{v}" for u, v in links if u not in all_ids or v not in all_ids][:max_examples]
        self_deps = [u for u, v in deps if u == v][:max_examples]
        dep_cycles = count_dep_cycles(deps)

        stmt_sizes.sort()
        n = len(stmt_sizes)
        pct = lambda p: stmt_sizes[min(n - 1, int(p * n))] if n else 0

        report: dict[str, Any] = {
            "path": str(spool_path),
            "name": manifest.get("name", ""),
            "kind": manifest.get("kind", ""),
            "version": manifest.get("version", ""),
            "size_bytes": len(raw_bytes),
            "sha256": sha256,
            "content_hash": manifest.get("content_hash", ""),
            "sqlite": {
                "integrity_check": integrity,
                "application_id_ok": app_id == SPOOL_APP_ID,
            },
            "counts": {
                "items": len(items),
                "deps": len(deps),
                "links": len(links),
                "kinds": dict(kinds.most_common()),
            },
            "sizes": {
                "statement_p50_bytes": pct(0.50),
                "statement_p95_bytes": pct(0.95),
                "statement_p99_bytes": pct(0.99),
                "statement_max_bytes": stmt_sizes[-1] if n else 0,
                "over_8kb_count": len(over_8kb),
                "over_8kb_examples": over_8kb[:max_examples],
            },
            "invariants": {
                "empty_statements": len(empty_statements),
                "ci_id_collisions": len(ci_collisions),
                "unknown_states": len(unknown_states),
                "dangling_deps": len(dangling_deps),
                "dangling_links": len(dangling_links),
                "self_deps": len(self_deps),
                "dep_cycles": dep_cycles,
                "dangling_self_links_sampled": len(dangling_self_links),
                "bad_ctrl_chars_sampled": len(bad_ctrl_items),
                "backslash_non_ascii_sampled": len(bs_non_ascii_items),
                "diagram_row_bracket_risk_sampled": len(diag_bracket_items),
                "examples": {
                    "empty_statements": empty_statements[:max_examples],
                    "ci_id_collisions": ci_collisions[:max_examples],
                    "unknown_states": unknown_states[:max_examples],
                    "dangling_deps": dangling_deps,
                    "dangling_links": dangling_links,
                    "self_deps": self_deps,
                    "dangling_self_links": dangling_self_links,
                    "bad_ctrl_chars": bad_ctrl_items,
                    "backslash_non_ascii": bs_non_ascii_items,
                    "diagram_row_bracket_risk": diag_bracket_items,
                },
            },
            "autocrank_lint": run_autocrank_lint(spool_path),
            "katex": run_katex_audit(con, max_examples=max_examples) if run_katex else {"skipped": True},
        }
    finally:
        con.close()
    return report


def has_blocking_failures(rep: dict[str, Any]) -> list[str]:
    fails: list[str] = []
    if rep["sqlite"]["integrity_check"] != "ok":
        fails.append(f"sqlite integrity_check={rep['sqlite']['integrity_check']}")
    if not rep["sqlite"]["application_id_ok"]:
        fails.append("invalid SQLite application_id")
    inv = rep["invariants"]
    for key in ("ci_id_collisions", "dangling_deps", "dangling_links", "dangling_self_links_sampled"):
        if inv[key] > 0:
            fails.append(f"{key}={inv[key]}")
    lint = rep["autocrank_lint"]
    if not lint.get("skipped"):
        if "error" in lint:
            fails.append(f"autocrank_lint error: {lint['error']}")
        else:
            if lint.get("total_defects", 0) > 0:
                fails.append(f"autocrank_lint total_defects={lint['total_defects']}")
            if lint.get("scan_flags"):
                fails.append(f"autocrank_lint scan_flags={lint['scan_flags']}")
    kt = rep["katex"]
    if not kt.get("skipped"):
        if "error" in kt:
            fails.append(f"katex error: {kt['error']}")
        elif kt.get("error_count", 0) > 0:
            fails.append(f"katex error_count={kt['error_count']}")
    return fails


def main() -> int:
    ap = argparse.ArgumentParser(description="Shared full-corpus audit gate for autocrank .spool packs")
    ap.add_argument("spool", type=Path, help="Path to .spool file")
    ap.add_argument("--skip-katex", action="store_true", help="Skip full-corpus Node KaTeX parse")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on any blocking failure")
    ap.add_argument("--json", action="store_true", help="Emit full JSON report")
    ap.add_argument("--max-examples", type=int, default=15)
    args = ap.parse_args()

    rep = audit_spool(args.spool, run_katex=not args.skip_katex, max_examples=args.max_examples)
    fails = has_blocking_failures(rep)
    rep["blocking_failures"] = fails

    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        lint = rep["autocrank_lint"]
        kt = rep["katex"]
        lint_str = (
            "skipped"
            if lint.get("skipped")
            else f"defects={lint.get('total_defects', '?')} flags={len(lint.get('scan_flags', []))}"
        )
        kt_str = (
            "skipped"
            if kt.get("skipped")
            else f"{kt.get('passed', 0)}/{kt.get('total', 0)} ok (errors={kt.get('error_count', '?')}, warns={kt.get('warning_count', '?')})"
        )
        status = "PASS" if not fails else "FAIL"
        print(
            f"[{status}] {rep['name']} ({rep['version']}) | {rep['counts']['items']} items | "
            f"{rep['size_bytes']/1048576:.2f} MiB | sha256:{rep['sha256'][:12]} | "
            f"lint: {lint_str} | katex: {kt_str}"
        )
        if fails:
            for f in fails:
                print(f"  BLOCKER: {f}")

    return 1 if (args.strict and fails) else 0


if __name__ == "__main__":
    raise SystemExit(main())
