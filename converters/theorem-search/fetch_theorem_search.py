#!/usr/bin/env python3
"""Resumable, SHA-256-verified fetcher for uw-math-ai/theorem-search-dataset Parquet files.

Downloads paper.parquet, theorem.parquet, and theorem_slogan.parquet (~631 MB total)
from Hugging Face into cache/theorem-search/ (gitignored) so converter runs stay offline.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = REPO_ROOT / "cache" / "theorem-search"
HF_BASE_URL = "https://huggingface.co/datasets/uw-math-ai/theorem-search-dataset/resolve/main"
USER_AGENT = "autocrank-theorem-search-spool-builder/0.1 (+https://github.com/ptem/autocrank-spools)"

# Pinned Hugging Face LFS SHA-256 digests and byte sizes (2026-02 snapshot).
PARQUET_FILES: dict[str, tuple[int, str]] = {
    "paper.parquet": (
        152_312_786,
        "726dd8095d66de95331857c7d46cbcdd747d9bb62b662fd4f21bc7572d1318a3",
    ),
    "theorem.parquet": (
        277_608_338,
        "ef609bcdee7964be010bd5c1fc9dbf0e744d89f26b8bfaf3175e9218b59b8846",
    ),
    "theorem_slogan.parquet": (
        201_326_144,
        "1c31a85994a1cfe28097c1e08b912b0ff25b51a2824a2837977f0b01fdad74e7",
    ),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(
    filename: str,
    dest: Path,
    expected_size: int,
    expected_sha256: str,
    verify: bool = True,
    max_retries: int = 3,
) -> None:
    if dest.is_file():
        actual_size = dest.stat().st_size
        if not verify and actual_size > 0:
            print(f"[cached] {filename} ({actual_size / 1048576:.1f} MiB)")
            return
        if actual_size == expected_size and sha256_file(dest) == expected_sha256:
            print(f"[cached] {filename} (sha256:{expected_sha256[:12]} verified)")
            return
        print(f"[refetch] {filename} failed local check; re-downloading", file=sys.stderr)

    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"{HF_BASE_URL}/{filename}"
    tmp = dest.with_suffix(dest.suffix + ".tmp")

    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            print(f"[fetch] {filename} -> {dest} (attempt {attempt}/{max_retries})", flush=True)
            h = hashlib.sha256()
            written = 0
            with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
                    written += len(chunk)
            digest = h.hexdigest()
            if verify and (written != expected_size or digest != expected_sha256):
                tmp.unlink(missing_ok=True)
                raise RuntimeError(
                    f"checksum mismatch for {filename}: got size={written} sha256={digest}, "
                    f"expected size={expected_size} sha256={expected_sha256}"
                )
            tmp.replace(dest)
            print(f"[ok]    {filename} ({written / 1048576:.1f} MiB, sha256:{digest[:12]})")
            return
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            tmp.unlink(missing_ok=True)
            if attempt >= max_retries:
                raise SystemExit(f"Failed to fetch {filename}: {exc}") from exc
            wait_s = 2.0 ** attempt
            print(f"[warn]  {filename}: {exc}; retrying in {wait_s:.0f}s", file=sys.stderr)
            time.sleep(wait_s)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fetch uw-math-ai/theorem-search-dataset Parquet files into cache/theorem-search/"
    )
    ap.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help="Destination directory for Parquet files (default: cache/theorem-search)",
    )
    ap.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip pinned SHA-256 verification (for newer upstream snapshots)",
    )
    args = ap.parse_args()

    for filename, (size, digest) in PARQUET_FILES.items():
        download_file(filename, args.cache_dir / filename, size, digest, verify=not args.no_verify)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
