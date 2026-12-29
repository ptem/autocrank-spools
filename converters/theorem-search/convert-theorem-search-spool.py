#!/usr/bin/env python3
"""Convert uw-math-ai/theorem-search-dataset into autocrank's JSONL spool interchange format.

Supports two input modes:
  1. Direct Parquet cache via DuckDB: pass `--cache-dir cache/theorem-search` (or positional path)
     to join paper.parquet, theorem.parquet, and theorem_slogan.parquet ordered by
     (paper_id, theorem_id), with optional `--category math.NT` filtering.
  2. Pre-joined NDJSON stream on stdin (ordered by paper_id), for custom DuckDB queries.

Two-pass per-paper grouping resolves intra-paper \\ref/\\eqref into mount-independent
[[@self/<id>|...]] wikilinks and `link` records while streaming with tiny memory.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Iterable

KIND_PREFIXES = (
    ("theorem", "theorem"),
    ("lemma", "lemma"),
    ("proposition", "proposition"),
    ("corollary", "corollary"),
    ("definition", "definition"),
    ("conjecture", "conjecture"),
    ("remark", "remark"),
    ("example", "example"),
    ("claim", "claim"),
    ("fact", "proposition"),
    ("criterion", "theorem"),
    ("scholium", "remark"),
    ("axiom", "definition"),
)

CATEGORY_RE = re.compile(r"^[A-Za-z0-9._-]+$")
ID_BAD_RE = re.compile(r"[^A-Za-z0-9._:-]+")
RENEW_RE = re.compile(
    r"\\(?:re)?newcommand\s*\{[^}]*\}(?:\[\d+\])?\s*\{(?:[^{}]|\{[^{}]*\})*\}"
)
LABEL_RE = re.compile(r"\\label\s*\{[^}]*\}")
VSPACE_RE = re.compile(r"\\(?:vspace|hspace)\*?\s*\{[^}]*\}")
TIKZCD_WRAPPED_RE = re.compile(
    r"(?:\$\$|\\\[|\\begin\s*\{(?:equation|align|gather)\*?\})?\s*"
    r"\\begin\s*\{tikzcd\}(?:\[[^\]]*\])?(.*?)\\end\s*\{tikzcd\}"
    r"\s*(?:\$\$|\\\]|\\end\s*\{(?:equation|align|gather)\*?\})?",
    re.DOTALL,
)
XYMATRIX_WRAPPED_RE = re.compile(
    r"(?:\$\$|\\\[|\\begin\s*\{(?:equation|align|gather)\*?\})?\s*"
    r"\\xymatrix(?:@[^{]*)?\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}"
    r"\s*(?:\$\$|\\\]|\\end\s*\{(?:equation|align|gather)\*?\})?",
    re.DOTALL,
)
DISPLAY_ENV_RE = re.compile(
    r"\\begin\s*\{(equation|align|gather|multline|flalign|eqnarray)(\*?)\}(.*?)\\end\s*\{\1\2\}",
    re.DOTALL,
)
ENUM_OPEN_RE = re.compile(r"\\begin\s*\{(enumerate|itemize|description)\}(?:\[[^\]]*\])?")
ENUM_CLOSE_RE = re.compile(r"\\end\s*\{(enumerate|itemize|description)\}")
ITEM_RE = re.compile(r"\\(?:item|ii)(?:\[([^\]]*)\])?\s*")
PROSE_FMT_RE = re.compile(
    r"\\(emph|textit|textsl|textrm|textsf|textup|textbf|texttt|underline|textsc)\s*\{([^{}]*)\}"
)
OLD_FONT_RE = re.compile(r"\{\\(rm|it|bf|sl|sf|sc|tt)\b\s*([^{}]*)\}")
REF_RE = re.compile(r"\\(eq|c|C|auto|name)?ref\*?\s*\{([^}]+)\}")
CITE_RE = re.compile(r"\\cite[a-z]*\*?(?:\[([^\]]*)\])?(?:\[([^\]]*)\])?\s*\{([^}]+)\}")
FOOTNOTE_RE = re.compile(r"\\footnote\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
PROSE_NOISE_RE = re.compile(
    r"\\(?:linebreak|newline|pagebreak|nopagebreak|noindent|indent|smallskip|medskip|bigskip|"
    r"qquad|quad|hfill|vfill|centering|raggedright|par|allowbreak|protect|relax|leavevmode)(?![A-Za-z])"
    r"(?:\[[^\]]*\])?"
)
UNBRACED_NONASCII_SCRIPT_RE = re.compile(r"([_^])([^\x00-\x7f])")
BIDI_CTRL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c]")
WS_RE = re.compile(r"[ \t]{2,}")
MULTI_NL_RE = re.compile(r"\n{3,}")
MATH_SPLIT_RE = re.compile(
    r"(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?:\\.|[^$\\])+\$)"
)


def infer_kind(name: str) -> str:
    low = (name or "").strip().lower()
    for prefix, kind in KIND_PREFIXES:
        if low.startswith(prefix):
            return kind
    return "theorem"


def sanitize_item_id(paper_id: str, theorem_id: int) -> str:
    base = ID_BAD_RE.sub("_", (paper_id or "doc").strip())
    while ".." in base:
        base = base.replace("..", ".")
    base = base.strip("._:-") or "doc"
    if len(base) > 96:
        base = base[:96].rstrip("._:-")
    return f"{base}:{theorem_id}"


def format_list_str(raw: str | None, max_items: int = 8) -> str:
    if not raw:
        return ""
    s = raw.strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            vals = ast.literal_eval(s)
            if isinstance(vals, list):
                names = [str(v).strip() for v in vals if str(v).strip()]
                if len(names) > max_items:
                    return ", ".join(names[: max_items - 1]) + f", et al. ({len(names)})"
                return ", ".join(names)
        except Exception:
            pass
    return s[:240]


def clean_short_meta(text: str | None, max_len: int = 180) -> str:
    if not text:
        return ""
    s = re.sub(r"\s+", " ", text).strip()
    s = CITE_RE.sub(lambda m: f"[{m.group(3).strip()}]", s)
    s = REF_RE.sub(lambda m: f"`{m.group(2).strip()}`", s)
    s = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", s)
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return escape_unbalanced_dollars(s)


def has_unbalanced_dollars(text: str) -> bool:
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
            i += 2
            continue
        if text[i] == "$":
            is_disp = i + 1 < n and text[i + 1] == "$"
            dlen = 2 if is_disp else 1
            j = i + dlen
            found = -1
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if is_disp:
                    if j + 1 < n and text[j] == "$" and text[j + 1] == "$":
                        found = j
                        break
                elif text[j] == "$":
                    found = j
                    break
                j += 1
            if found == -1:
                return True
            i = found + dlen
            continue
        i += 1
    return False


def escape_unbalanced_dollars(text: str) -> str:
    if "$" not in text or not has_unbalanced_dollars(text):
        return text
    return re.sub(r"(?<!\\)\$", r"\\$", text)


def clean_prose_chunk(
    chunk: str,
    label_map: dict[str, tuple[str, str]],
    self_id: str,
    links_out: list[tuple[str, str]],
) -> str:
    if not chunk:
        return chunk
    s = chunk
    s = RENEW_RE.sub("", s)
    s = LABEL_RE.sub("", s)
    s = VSPACE_RE.sub(" ", s)
    s = PROSE_NOISE_RE.sub(" ", s)
    s = s.replace("\\/", "")
    s = s.replace("~", " ")
    s = s.replace("``", '"').replace("''", '"')
    s = ENUM_OPEN_RE.sub("\n", s)
    s = ENUM_CLOSE_RE.sub("\n", s)

    def _item_sub(m: re.Match[str]) -> str:
        lbl = (m.group(1) or "").strip()
        return f"\n- **{lbl}** " if lbl else "\n- "

    s = ITEM_RE.sub(_item_sub, s)

    def _ref_sub(m: re.Match[str]) -> str:
        prefix = (m.group(1) or "").lower()
        lbl = m.group(2).strip()
        hit = label_map.get(lbl)
        if hit and hit[0] != self_id:
            target_id, target_name = hit
            links_out.append((target_id, target_name))
            return f"[[@self/{target_id}|{target_name}]]"
        if prefix == "eq":
            return f"(`{lbl}`)"
        return f"`{lbl}`"

    s = REF_RE.sub(_ref_sub, s)

    def _cite_sub(m: re.Match[str]) -> str:
        opt1 = (m.group(1) or "").strip()
        opt2 = (m.group(2) or "").strip()
        keys = m.group(3).strip()
        note = opt2 or opt1
        return f"[{keys}, {note}]" if note else f"[{keys}]"

    s = CITE_RE.sub(_cite_sub, s)
    s = FOOTNOTE_RE.sub(lambda m: f" ({m.group(1).strip()})", s)

    for _ in range(2):
        def _fmt_sub(m: re.Match[str]) -> str:
            cmd, inner = m.group(1), m.group(2)
            if cmd in ("emph", "textit", "textsl"):
                return f"*{inner}*" if inner.strip() else ""
            if cmd == "textbf":
                return f"**{inner}**" if inner.strip() else ""
            if cmd == "texttt":
                return f"`{inner}`" if inner.strip() else ""
            return inner

        ns = PROSE_FMT_RE.sub(_fmt_sub, s)
        ns = OLD_FONT_RE.sub(lambda m: m.group(2), ns)
        if ns == s:
            break
        s = ns

    s = s.replace("```", "` ` `")
    s = escape_unbalanced_dollars(s)
    return s


def clean_math_span(span: str) -> str:
    if span.startswith("\\[") and span.endswith("\\]"):
        inner = LABEL_RE.sub("", span[2:-2]).strip()
        inner = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", inner)
        return f"\n$$\n{inner}\n$$\n"
    if span.startswith("\\(") and span.endswith("\\)"):
        inner = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", span[2:-2].strip())
        return f"${inner}$"
    if span.startswith("$$") and span.endswith("$$"):
        inner = LABEL_RE.sub("", span[2:-2]).strip()
        inner = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", inner)
        return f"\n$$\n{inner}\n$$\n"
    inner = span[1:-1].replace("\\/", "")
    inner = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", inner)
    return f"${inner}$"


def clean_statement(
    body: str,
    label_map: dict[str, tuple[str, str]],
    self_id: str,
    links_out: list[tuple[str, str]],
) -> str:
    s = BIDI_CTRL_RE.sub("", (body or "")).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not s:
        return ""

    stashed: list[str] = []

    def _stash_tikz(m: re.Match[str]) -> str:
        inner = LABEL_RE.sub("", m.group(1)).strip()
        idx = len(stashed)
        if any(tok in inner for tok in ("\\ar", "\\arrow", "\\rar", "\\dar", "\\lar", "\\uar")):
            stashed.append(f"\n\n```tikzcd\n{inner}\n```\n\n")
        else:
            stashed.append("\n`[diagram]`\n")
        return f"@@ACSTASH{idx}@@"

    def _stash_xy(m: re.Match[str]) -> str:
        inner = LABEL_RE.sub("", m.group(1)).strip()
        idx = len(stashed)
        if "\\ar" in inner:
            stashed.append(f"\n\n```xymatrix\n{inner}\n```\n\n")
        else:
            stashed.append("\n`[diagram]`\n")
        return f"@@ACSTASH{idx}@@"

    def _stash_disp(m: re.Match[str]) -> str:
        env = m.group(1)
        inner = LABEL_RE.sub("", m.group(3)).strip()
        inner = UNBRACED_NONASCII_SCRIPT_RE.sub(r"\1{\2}", inner)
        idx = len(stashed)
        if env in ("align", "gather", "multline", "flalign", "eqnarray"):
            stashed.append(f"\n$$\n\\begin{{aligned}}\n{inner}\n\\end{{aligned}}\n$$\n")
        else:
            stashed.append(f"\n$$\n{inner}\n$$\n")
        return f"@@ACSTASH{idx}@@"

    s = TIKZCD_WRAPPED_RE.sub(_stash_tikz, s)
    s = XYMATRIX_WRAPPED_RE.sub(_stash_xy, s)
    s = DISPLAY_ENV_RE.sub(_stash_disp, s)

    parts = MATH_SPLIT_RE.split(s)
    out: list[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(clean_math_span(part))
        else:
            out.append(clean_prose_chunk(part, label_map, self_id, links_out))
    s = "".join(out)

    for idx, block in enumerate(stashed):
        s = s.replace(f"@@ACSTASH{idx}@@", block)

    s = WS_RE.sub(" ", s)
    s = MULTI_NL_RE.sub("\n\n", s)
    return s.strip()


def clean_single_line(text: str | None, max_len: int = 180) -> str:
    if not text:
        return ""
    s = re.sub(r"\s+", " ", text).strip()
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def flush_paper_group(rows: list[dict], write_fn: Callable[[str], object], stats: dict[str, int]) -> None:
    if not rows:
        return
    label_map: dict[str, tuple[str, str]] = {}
    prepared: list[tuple[dict, str, str]] = []
    for row in rows:
        if not BIDI_CTRL_RE.sub("", (row.get("body") or "")).strip():
            stats["skipped"] += 1
            continue
        thm_id = int(row["theorem_id"])
        paper_id = str(row.get("paper_id") or "")
        item_id = sanitize_item_id(paper_id, thm_id)
        name = clean_single_line(row.get("name"), 90) or f"Theorem {thm_id}"
        lbl = (row.get("label") or "").strip()
        if lbl and lbl not in label_map:
            label_map[lbl] = (item_id, name)
        prepared.append((row, item_id, name))

    emitted_ids: set[str] = set()
    pending_links: list[tuple[str, str, str]] = []

    for row, item_id, name in prepared:
        links_found: list[tuple[str, str]] = []
        stmt = clean_statement(row.get("body") or "", label_map, item_id, links_found)
        if not stmt:
            stats["skipped"] += 1
            continue
        emitted_ids.add(item_id)

        paper_id = str(row.get("paper_id") or "")
        source = str(row.get("source") or "arXiv").strip()
        prim_cat = (row.get("primary_category") or "").strip()
        cats = format_list_str(row.get("categories"), max_items=10)
        paper_title = clean_short_meta(row.get("title"), 130)
        authors = format_list_str(row.get("authors"), max_items=6)
        slogan = clean_short_meta(row.get("slogan"), 600)
        label = clean_single_line(row.get("label"), 80)
        thm_link = (row.get("thm_link") or "").strip()
        paper_link = (row.get("paper_link") or "").strip()
        url = thm_link or paper_link
        lic = (row.get("license") or "").strip()
        cites = row.get("citations")

        kind = infer_kind(name)
        chapter = prim_cat if (source == "arXiv" and prim_cat) else source

        if source == "arXiv":
            locator = f"arXiv:{paper_id} · {chapter} › {name}"
        else:
            locator = f"{source} · {chapter} › {name}"

        if paper_title and paper_title.lower() != name.lower() and paper_title.lower() != source.lower():
            title = clean_short_meta(f"{name}: {paper_title}", 180)
        else:
            title = clean_short_meta(name, 180)

        alias_parts = [p for p in (slogan, authors, cats, paper_id, label) if p]
        aliases_text = " · ".join(alias_parts)

        note_lines: list[str] = []
        if slogan:
            note_lines.append(f"**Slogan:** {escape_unbalanced_dollars(slogan)}")
        meta_bits: list[str] = []
        if paper_title:
            meta_bits.append(f"**Paper:** {escape_unbalanced_dollars(paper_title)}")
        if authors:
            meta_bits.append(f"**Authors:** {escape_unbalanced_dollars(authors)}")
        if source == "arXiv":
            meta_bits.append(f"**Source:** arXiv:{paper_id} ({cats or chapter})")
        else:
            meta_bits.append(f"**Source:** {source} ({paper_id})")
        if cites is not None:
            try:
                c_int = int(cites)
                if c_int > 0:
                    meta_bits.append(f"**Citations:** {c_int}")
            except Exception:
                pass
        if url:
            meta_bits.append(f"**URL:** {url}")
        if lic:
            meta_bits.append(f"**License:** {lic}")
        if meta_bits:
            note_lines.append("\n".join(meta_bits))

        write_fn(json.dumps({
            "record": "item",
            "id": item_id,
            "kind": kind,
            "title": title,
            "statement": stmt,
            "notes": "\n\n".join(note_lines),
            "scope_id": "default",
            "locator": locator,
            "aliases_text": aliases_text,
            "state": "corpus",
        }, ensure_ascii=False) + "\n")
        stats["items"] += 1

        seen_targets: set[str] = set()
        for target_id, anchor in links_found:
            if target_id in seen_targets:
                continue
            seen_targets.add(target_id)
            pending_links.append((item_id, target_id, anchor))

    for src_id, target_id, anchor in pending_links:
        if target_id not in emitted_ids:
            continue
        write_fn(json.dumps({
            "record": "link",
            "from_id": src_id,
            "to_id": target_id,
            "relation": "ref",
            "anchor_text": anchor,
        }, ensure_ascii=False) + "\n")
        stats["links"] += 1


def _sql_quote(path: Path) -> str:
    return "'" + str(path.resolve()).replace("'", "''") + "'"


def build_duckdb_query(cache_dir: Path, out_ndjson: Path, category: str | None = None) -> str:
    thm_p = cache_dir / "theorem.parquet"
    pap_p = cache_dir / "paper.parquet"
    slo_p = cache_dir / "theorem_slogan.parquet"
    where_clause = ""
    if category is not None:
        cat = category.strip()
        if not CATEGORY_RE.match(cat):
            raise ValueError(f"Invalid arXiv category filter: {category!r}")
        where_clause = (
            f"\n  WHERE p.primary_category = '{cat}' "
            f"OR COALESCE(p.categories, '') LIKE '%''{cat}''%'"
        )
    return (
        "COPY (\n"
        "  SELECT t.theorem_id, t.paper_id, t.name, t.body, t.label, t.link AS thm_link,\n"
        "         p.title, p.authors, p.link AS paper_link, p.primary_category, p.categories,\n"
        "         p.citations, p.source, p.license, s.slogan\n"
        f"  FROM {_sql_quote(thm_p)} t\n"
        f"  JOIN {_sql_quote(pap_p)} p ON p.paper_id = t.paper_id\n"
        f"  LEFT JOIN {_sql_quote(slo_p)} s ON s.theorem_id = t.theorem_id"
        f"{where_clause}\n"
        "  ORDER BY t.paper_id, t.theorem_id\n"
        f") TO {_sql_quote(out_ndjson)} (FORMAT JSON);"
    )


def find_duckdb_bin() -> str:
    env_bin = os.environ.get("DUCKDB_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    on_path = shutil.which("duckdb")
    if on_path:
        return on_path
    raise SystemExit("duckdb binary not found (install duckdb or set DUCKDB_BIN)")


def convert_stream(
    lines: Iterable[str],
    write_fn: Callable[[str], object],
    name: str,
    cite_key: str,
    citation: str,
    version: str,
) -> dict[str, int]:
    write_fn(json.dumps({
        "record": "manifest",
        "name": name,
        "kind": "corpus",
        "version": version,
        "built_at": "2026-02-01T00:00:00Z",
        "cite_key": cite_key,
        "citation": citation,
    }, ensure_ascii=False) + "\n")

    write_fn(json.dumps({
        "record": "scope",
        "scope_id": "default",
        "standing_assumptions": (
            "Extracted from uw-math-ai/theorem-search-dataset (CC-BY-SA-4.0). "
            "Author macros are pre-expanded inline; each item carries its source paper, "
            "arXiv category or textbook source, and a natural-language slogan for search."
        ),
        "defaults": {},
        "symbols": [
            {"stem": "Spec", "tex": r"\mathop{\mathrm{Spec}}", "definition": "Prime spectrum of a ring"},
            {"stem": "Hom", "tex": r"\mathop{\mathrm{Hom}}", "definition": "Morphisms"},
            {"stem": "CC", "tex": r"\mathbb{C}", "definition": "Complex numbers"},
            {"stem": "RR", "tex": r"\mathbb{R}", "definition": "Real numbers"},
            {"stem": "ZZ", "tex": r"\mathbb{Z}", "definition": "Integers"},
            {"stem": "QQ", "tex": r"\mathbb{Q}", "definition": "Rational numbers"},
            {"stem": "NN", "tex": r"\mathbb{N}", "definition": "Natural numbers"},
            {"stem": "FF", "tex": r"\mathbb{F}", "definition": "Finite field"},
            {"stem": "PP", "tex": r"\mathbb{P}", "definition": "Projective space"},
            {"stem": "VV", "tex": r"\mathbb{V}", "definition": "Vanishing locus"},
            {"stem": "co", "tex": r"\colon", "definition": "Colon punctuation in maps"},
            {"stem": "cF", "tex": r"\mathcal{F}", "definition": "Sheaf or family F"},
            {"stem": "oh", "tex": r"\mathcal{O}", "definition": "Structure sheaf O"},
        ],
    }, ensure_ascii=False) + "\n")

    stats = {"items": 0, "skipped": 0, "links": 0}
    cur_paper: str | None = None
    group: list[dict] = []

    for line in lines:
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        pid = str(row.get("paper_id") or "")
        if cur_paper is not None and pid != cur_paper:
            flush_paper_group(group, write_fn, stats)
            group = []
        cur_paper = pid
        group.append(row)

    flush_paper_group(group, write_fn, stats)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Convert uw-math-ai/theorem-search-dataset Parquet cache or NDJSON stdin to autocrank JSONL"
    )
    ap.add_argument(
        "cache_dir",
        nargs="?",
        type=Path,
        default=None,
        help="Optional cache directory containing paper.parquet, theorem.parquet, theorem_slogan.parquet "
        "(omit to read pre-joined NDJSON from stdin)",
    )
    ap.add_argument("-o", "--output", type=Path, default=None, help="Output JSONL path (default: stdout)")
    ap.add_argument("--name", default="theorem-search")
    ap.add_argument("--cite-key", default="TheoremSearch")
    ap.add_argument(
        "--citation",
        default="Alexander et al., Theorem Search Dataset (arXiv:2602.05216), CC-BY-SA-4.0",
    )
    ap.add_argument("--version", default="2026-02-theorem-search")
    ap.add_argument(
        "--category",
        default=None,
        help="Optional arXiv category filter when reading from Parquet cache (e.g. math.NT)",
    )
    args = ap.parse_args()

    out_fh = args.output.open("w", encoding="utf-8") if args.output else sys.stdout
    try:
        if args.cache_dir is not None:
            for req in ("paper.parquet", "theorem.parquet", "theorem_slogan.parquet"):
                if not (args.cache_dir / req).is_file():
                    raise SystemExit(
                        f"Missing {args.cache_dir / req}. Run converters/theorem-search/fetch_theorem_search.py first."
                    )
            duckdb_bin = find_duckdb_bin()
            with tempfile.TemporaryDirectory(prefix="ac-theorem-search-") as td:
                ndjson_path = Path(td) / "joined.ndjson"
                sql = build_duckdb_query(args.cache_dir, ndjson_path, category=args.category)
                subprocess.run([duckdb_bin, "-dark-mode", "-c", sql], check=True)
                with ndjson_path.open("r", encoding="utf-8") as in_fh:
                    stats = convert_stream(
                        in_fh, out_fh.write, args.name, args.cite_key, args.citation, args.version
                    )
        else:
            stats = convert_stream(
                sys.stdin, out_fh.write, args.name, args.cite_key, args.citation, args.version
            )
    finally:
        if args.output is not None:
            out_fh.close()

    print(
        f"converted {stats['items']} items, {stats['links']} intra-paper links (skipped {stats['skipped']} empty)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
