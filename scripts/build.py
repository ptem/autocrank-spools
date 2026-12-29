#!/usr/bin/env python3
"""Unified CLI for testing, building, auditing, and staging autocrank-spools."""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "registry.toml"
AUDIT_SCRIPT = ROOT / "lib" / "audit_spool.py"
DIST_DIR = ROOT / "dist"


def find_autocrank() -> str:
    env_bin = os.environ.get("AUTOCRANK_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    on_path = shutil.which("autocrank")
    if on_path:
        return on_path
    for candidate in (
        ROOT.parent / "autocrank" / "target" / "release" / "autocrank",
        ROOT.parent / "autocrank" / "target" / "debug" / "autocrank",
    ):
        if candidate.is_file():
            return str(candidate)
    raise SystemExit("autocrank binary not found (set AUTOCRANK_BIN or add autocrank to PATH)")


def load_registry() -> dict[str, dict]:
    data = tomllib.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return data["spools"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CONVERTER_TESTS: dict[str, list[str]] = {
    "stacks": ["converters/stacks/test_convert_stacks.py"],
    "nlab": ["converters/nlab/test_convert_nlab_spool.py"],
    "dlmf": ["converters/dlmf/test_convert_dlmf.py"],
    "kerodon": ["converters/kerodon/test-convert-kerodon-spool.py"],
    "lmfdb": ["converters/lmfdb/test-convert-lmfdb-spool.py"],
    "symmetricfunctions": ["converters/symmetricfunctions/test_converter.py"],
    "qseries-modern": ["converters/qseries-modern/verify_identities.py"],
    "theorem-search": ["converters/theorem-search/test_convert_theorem_search.py"],
}


def cmd_list(_args: argparse.Namespace) -> int:
    spools = load_registry()
    print(f"{'NAME':20} {'TYPE':10} {'ITEMS':>7} {'SIZE':>9} {'DIST':>10} {'CACHE':>8} {'REDIST':>6}  VERSION")
    for name, info in spools.items():
        dist_p = DIST_DIR / f"{name}.spool"
        if dist_p.is_file():
            dist_state = "match" if sha256_file(dist_p) == info["sha256"] else "DIFF"
        else:
            dist_state = "missing"
        cdir = info.get("cache_dir") or info.get("workspace_dir") or ""
        if not cdir:
            cache_state = "inline"
        else:
            cache_state = "ok" if (ROOT / cdir).exists() else "missing"
        size_mb = f"{info['size_bytes']/1048576:.2f} MiB"
        redist = "yes" if info.get("redistributable") else "no"
        print(
            f"{name:20} {info['source_type']:10} {info['items']:7d} {size_mb:>9} "
            f"{dist_state:>10} {cache_state:>8} {redist:>6}  {info['version']}"
        )
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    targets = list(CONVERTER_TESTS.keys()) if args.name == "all" else [args.name]
    failed: list[str] = []
    for name in targets:
        if name not in CONVERTER_TESTS:
            raise SystemExit(f"Unknown converter `{name}` (choices: {', '.join(CONVERTER_TESTS)})")
        if args.fast and name == "qseries-modern":
            print(f"==> [{name}] syntax check (--fast skips full verify_identities.py)")
            script = ROOT / "converters" / "qseries-modern" / "build_qseries_modern.py"
            r = subprocess.run([sys.executable, "-m", "py_compile", str(script)])
            if r.returncode != 0:
                failed.append(name)
            continue
        for rel in CONVERTER_TESTS[name]:
            script = ROOT / rel
            print(f"==> [{name}] python3 {rel}")
            r = subprocess.run([sys.executable, str(script)], cwd=str(script.parent))
            if r.returncode != 0:
                failed.append(name)
    if failed:
        print(f"FAILED converter tests: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"All converter tests passed ({len(targets)} suite(s)).")
    return 0


def run_build_once(name: str, out_spool: Path) -> None:
    ac = find_autocrank()
    spools = load_registry()
    info = spools.get(name)
    if info is None and name not in CONVERTER_TESTS:
        raise SystemExit(f"Unknown spool `{name}`")
    if info is not None and info["source_type"] == "workspace":
        ws_dir = (ROOT / info["workspace_dir"]).resolve()
        export_script = ws_dir / "scripts" / "export_corpus_spool.py"
        if not export_script.is_file():
            raise SystemExit(f"Workspace export script not found: {export_script}")
        subprocess.run([sys.executable, str(export_script), "--out", str(out_spool)], cwd=str(ws_dir), check=True)
        return

    if name == "theorem-search":
        src = ROOT / "cache" / "theorem-search"
        out_spool.parent.mkdir(parents=True, exist_ok=True)
        conv = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "converters/theorem-search/convert-theorem-search-spool.py"),
                str(src),
            ],
            stdout=subprocess.PIPE,
        )
        assert conv.stdout is not None
        imp = subprocess.Popen(
            [ac, "spool", "import", "--strict-edges", "-o", str(out_spool), "-"],
            stdin=conv.stdout,
        )
        conv.stdout.close()
        imp_rc = imp.wait()
        conv_rc = conv.wait()
        if conv_rc != 0:
            raise subprocess.CalledProcessError(conv_rc, conv.args)
        if imp_rc != 0:
            raise subprocess.CalledProcessError(imp_rc, imp.args)
        return

    with tempfile.TemporaryDirectory(prefix=f"ac-spool-{name}-") as td:
        tmp = Path(td)
        jsonl = tmp / f"{name}.jsonl"
        patches: Path | None = None
        extra_import: list[str] = ["--strict-edges"]

        if name == "stacks":
            src = ROOT / "cache" / "stacks-project"
            subprocess.run(
                [sys.executable, str(ROOT / "converters/stacks/convert-stacks-spool.py"), str(src), "-o", str(jsonl)],
                check=True,
            )
        elif name == "nlab":
            src = ROOT / "cache" / "nlab-content"
            with jsonl.open("w", encoding="utf-8") as fh:
                subprocess.run(
                    [sys.executable, str(ROOT / "converters/nlab/convert-nlab-spool.py"), str(src)],
                    stdout=fh,
                    check=True,
                )
        elif name == "dlmf":
            src = ROOT / "cache" / "dlmf"
            subprocess.run(
                [sys.executable, str(ROOT / "converters/dlmf/convert-dlmf-spool.py"), str(src), "-o", str(jsonl)],
                check=True,
            )
            patches = ROOT / "converters/dlmf/patches.jsonl"
        elif name == "kerodon":
            src = ROOT / "cache" / "kerodon"
            subprocess.run(
                [sys.executable, str(ROOT / "converters/kerodon/convert-kerodon-spool.py"), str(src), "-o", str(jsonl)],
                check=True,
            )
            patches = ROOT / "converters/kerodon/patches.jsonl"
        elif name == "lmfdb":
            src = ROOT / "cache" / "lmfdb" / "cache"
            subprocess.run(
                [sys.executable, str(ROOT / "converters/lmfdb/convert-lmfdb-spool.py"), str(src), "-o", str(jsonl)],
                check=True,
            )
        elif name == "symmetricfunctions":
            src = ROOT / "cache" / "symmetricfunctions" / "repo"
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "converters/symmetricfunctions/convert-symmetricfunctions-spool.py"),
                    str(src),
                    "-o",
                    str(jsonl),
                ],
                check=True,
            )
        elif name == "qseries-modern":
            conv_dir = ROOT / "converters/qseries-modern"
            subprocess.run([sys.executable, str(conv_dir / "build_qseries_modern.py")], cwd=str(conv_dir), check=True)
            generated = conv_dir / "qseries-modern.jsonl"
            shutil.move(str(generated), str(jsonl))
        else:
            raise SystemExit(f"No build recipe wired for `{name}`")

        import_input = jsonl
        if patches and patches.is_file():
            merged = tmp / f"{name}-merged.jsonl"
            with merged.open("wb") as out_fh:
                out_fh.write(jsonl.read_bytes())
                if not jsonl.read_bytes().endswith(b"\n"):
                    out_fh.write(b"\n")
                out_fh.write(patches.read_bytes())
            import_input = merged
            extra_import.append("--allow-overrides")

        out_spool.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [ac, "spool", "import", *extra_import, "-o", str(out_spool), str(import_input)],
            check=True,
        )


def cmd_build(args: argparse.Namespace) -> int:
    spools = load_registry()
    targets = list(spools.keys()) if args.name == "all" else [args.name]
    for name in targets:
        out = DIST_DIR / f"{name}.spool"
        print(f"==> Building {name} -> {out}")
        run_build_once(name, out)
        sha1 = sha256_file(out)
        print(f"    built sha256: {sha1}")
        if args.determinism:
            with tempfile.TemporaryDirectory(prefix=f"ac-det-{name}-") as td:
                out2 = Path(td) / f"{name}.spool"
                run_build_once(name, out2)
                sha2 = sha256_file(out2)
                if sha1 != sha2:
                    print(f"    NON-DETERMINISTIC: build1={sha1} != build2={sha2}", file=sys.stderr)
                    return 1
                print("    determinism: PASS (identical SHA-256 across 2 builds)")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    spools = load_registry()
    targets = list(spools.keys()) if args.name == "all" else [args.name]
    failed: list[str] = []
    for name in targets:
        p = DIST_DIR / f"{name}.spool"
        if not p.is_file():
            print(f"[SKIP] {name}: {p} missing")
            if args.strict:
                failed.append(name)
            continue
        cmd = [sys.executable, str(AUDIT_SCRIPT), str(p)]
        if args.skip_katex:
            cmd.append("--skip-katex")
        if args.strict:
            cmd.append("--strict")
        if args.json:
            cmd.append("--json")
        r = subprocess.run(cmd)
        if r.returncode != 0:
            failed.append(name)
    return 1 if failed else 0


def cmd_verify_registry(_args: argparse.Namespace) -> int:
    spools = load_registry()
    ok = True
    for name, info in spools.items():
        p = DIST_DIR / f"{name}.spool"
        if not p.is_file():
            print(f"[MISSING] {name}: {p}")
            ok = False
            continue
        sha = sha256_file(p)
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        m = dict(con.execute("SELECT key, value FROM manifest").fetchall())
        items = con.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        con.close()
        diffs = []
        if sha != info["sha256"]:
            diffs.append(f"sha256 {sha[:12]} != {info['sha256'][:12]}")
        if m.get("content_hash") != info["content_hash"]:
            diffs.append("content_hash mismatch")
        if items != info["items"]:
            diffs.append(f"items {items} != {info['items']}")
        if m.get("version") != info["version"]:
            diffs.append(f"version {m.get('version')} != {info['version']}")
        if diffs:
            print(f"[DRIFT] {name}: {'; '.join(diffs)}")
            ok = False
        else:
            print(f"[OK] {name:20} | {items:6d} items | sha256:{sha[:12]} | {info['version']}")
    return 0 if ok else 1


def cmd_install(args: argparse.Namespace) -> int:
    spools = load_registry()
    targets = list(spools.keys()) if args.name == "all" else [args.name]
    xdg_data = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    blobs_root = xdg_data / "autocrank" / "spools" / "blobs" / "sha256"
    for name in targets:
        src = DIST_DIR / f"{name}.spool"
        if not src.is_file():
            raise SystemExit(f"Missing built spool: {src}")
        sha = sha256_file(src)
        dest_dir = blobs_root / sha[:2]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{sha}.spool"
        if dest.is_file() and sha256_file(dest) == sha:
            print(f"[EXISTS] {name:20} -> {dest}")
            continue
        tmp = dest_dir / f".{sha}.tmp.{os.getpid()}"
        shutil.copy2(src, tmp)
        os.chmod(tmp, 0o600)
        os.replace(tmp, dest)
        print(f"[STAGED] {name:20} -> {dest}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="autocrank-spools build, test, audit, and registry tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="Show registry status against dist/ and cache/")

    p_test = sub.add_parser("test", help="Run converter unit/regression tests")
    p_test.add_argument("name", nargs="?", default="all", help="Converter name or `all`")
    p_test.add_argument("--fast", action="store_true", help="Skip long numeric verification in qseries-modern")

    p_build = sub.add_parser("build", help="Rebuild one or all spools from cache/ into dist/")
    p_build.add_argument("name", help="Spool name or `all`")
    p_build.add_argument("--determinism", action="store_true", help="Build twice and verify identical SHA-256")

    p_audit = sub.add_parser("audit", help="Run shared full-corpus audit gate on dist/*.spool")
    p_audit.add_argument("name", nargs="?", default="all", help="Spool name or `all`")
    p_audit.add_argument("--skip-katex", action="store_true", help="Skip Node KaTeX pass")
    p_audit.add_argument("--strict", action="store_true", help="Fail non-zero on any blocker")
    p_audit.add_argument("--json", action="store_true", help="Emit JSON output")

    sub.add_parser("verify-registry", help="Verify dist/*.spool against registry.toml hashes and counts")

    p_inst = sub.add_parser("install", help="Stage dist/*.spool blobs into ~/.local/share/autocrank/spools/blobs/")
    p_inst.add_argument("name", nargs="?", default="all", help="Spool name or `all`")

    args = ap.parse_args()
    dispatch = {
        "list": cmd_list,
        "test": cmd_test,
        "build": cmd_build,
        "audit": cmd_audit,
        "verify-registry": cmd_verify_registry,
        "install": cmd_install,
    }
    return dispatch[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
