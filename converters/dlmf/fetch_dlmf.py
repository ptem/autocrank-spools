#!/usr/bin/env python3
"""Polite, resumable, cached fetcher for NIST DLMF chapters 1-36 and their section pages."""
from __future__ import annotations

import argparse
import html
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://dlmf.nist.gov"
USER_AGENT = "autocrank-dlmf-spool-builder/0.1 (polite cached reference pack build)"


def is_valid_dlmf_html(data: bytes) -> bool:
    if len(data) < 500:
        return False
    text = data[:8000].decode("utf-8", errors="ignore")
    if "DLMF: Untitled Document" in text:
        return False
    if "Just a moment..." in text and "cf-browser-verification" in text:
        return False
    return "ltx_page_content" in data.decode("utf-8", errors="ignore")


def fetch_url(url: str, dest: Path, delay: float, max_retries: int = 3) -> tuple[bool, bool]:
    """Return (ok, fetched_from_network)."""
    if dest.exists() and dest.stat().st_size > 500:
        if is_valid_dlmf_html(dest.read_bytes()):
            return True, False
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status = getattr(resp, "status", 200)
                if status != 200:
                    print(f"[warn] {url} -> HTTP {status} (attempt {attempt})", file=sys.stderr)
                    time.sleep(delay * (2 ** attempt))
                    continue
                data = resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(f"[404] {url}", file=sys.stderr)
                return False, True
            print(f"[warn] {url} -> HTTP {e.code} (attempt {attempt})", file=sys.stderr)
            if e.code in (403, 429, 503):
                # Back off harder on rate limits; if Cloudflare challenge persists, abort cleanly.
                time.sleep(max(2.0, delay * (3 ** attempt)))
            else:
                time.sleep(delay * (2 ** attempt))
            continue
        except Exception as e:
            print(f"[warn] {url} -> {e} (attempt {attempt})", file=sys.stderr)
            time.sleep(delay * (2 ** attempt))
            continue

        text_head = data[:6000].decode("utf-8", errors="ignore")
        if ("cf-challenge" in text_head or "Just a moment..." in text_head) and "ltx_page_content" not in text_head:
            print(f"[BLOCKED] Anti-bot challenge encountered at {url}; aborting.", file=sys.stderr)
            sys.exit(2)
        if not is_valid_dlmf_html(data):
            print(f"[warn] {url} returned unexpected HTML ({len(data)} bytes)", file=sys.stderr)
            return False, True

        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return True, True
    return False, True


def extract_sections(chapter_html: str, ch_num: int) -> list[str]:
    found: set[str] = set()
    # Both <link rel="section" href="./17.1"> and TOC anchors href="./17.1"
    for m in re.finditer(r'href="\./(' + str(ch_num) + r'\.\d+)(?:#[^"]*)?"', chapter_html):
        found.add(m.group(1))
    # Also check rel="section" without ./ prefix just in case
    for m in re.finditer(r'<link[^>]+rel="section"[^>]+href="(?:\./)?(' + str(ch_num) + r'\.\d+)"', chapter_html):
        found.add(m.group(1))
    return sorted(found, key=lambda s: tuple(int(p) for p in s.split(".")))


def main() -> None:
    default_cache = Path(__file__).resolve().parent.parent.parent / "cache" / "dlmf"
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", type=Path, default=default_cache)
    ap.add_argument("--delay", type=float, default=0.18, help="Delay in seconds between network requests")
    ap.add_argument("--chapters-only", action="store_true")
    ap.add_argument("--chapters", nargs="*", type=int, default=list(range(1, 37)))
    ap.add_argument("--fetch-notations", action="store_true")
    args = ap.parse_args()

    cache_dir: Path = args.cache_dir
    pages_dir = cache_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    # Check index.html
    idx_path = cache_dir / "index.html"
    ok, net = fetch_url(f"{BASE_URL}/", idx_path, args.delay)
    if not ok:
        sys.exit("Failed to fetch index.html")
    if net:
        time.sleep(args.delay)

    if args.fetch_notations:
        for extra_slug, extra_name in [("not/", "not.html"), ("front/introduction", "introduction.html")]:
            ok_e, net_e = fetch_url(f"{BASE_URL}/{extra_slug}", cache_dir / extra_name, args.delay)
            if ok_e and net_e:
                time.sleep(args.delay)

    fetched_net = 0
    cached_hits = 0
    failed: list[str] = []
    all_sections: list[str] = []

    for ch in args.chapters:
        ch_path = cache_dir / f"{ch}.html"
        ok, net = fetch_url(f"{BASE_URL}/{ch}", ch_path, args.delay)
        if net:
            fetched_net += 1
            time.sleep(args.delay)
        else:
            cached_hits += 1
        if not ok:
            failed.append(str(ch))
            continue
        ch_html = ch_path.read_text(encoding="utf-8", errors="replace")
        secs = extract_sections(ch_html, ch)
        all_sections.extend(secs)
        print(f"[ch {ch:2d}] {len(secs):2d} sections", flush=True)

    print(f"[summary] chapters={len(args.chapters)} total_sections={len(all_sections)} net={fetched_net} cache={cached_hits} failed={len(failed)}", flush=True)

    if args.chapters_only:
        return

    # Fetch all section pages
    sec_net = 0
    sec_cache = 0
    t0 = time.time()
    for i, sec in enumerate(all_sections, 1):
        sec_path = pages_dir / f"{sec}.html"
        ok, net = fetch_url(f"{BASE_URL}/{sec}", sec_path, args.delay)
        if net:
            sec_net += 1
            time.sleep(args.delay)
        else:
            sec_cache += 1
        if not ok:
            failed.append(sec)
        if i % 50 == 0 or i == len(all_sections):
            elapsed = time.time() - t0
            print(f"[sections] {i}/{len(all_sections)} (net={sec_net} cache={sec_cache} fail={len(failed)} {elapsed:.1f}s)", flush=True)

    if failed:
        print(f"[FAILED] {failed}", file=sys.stderr)
        sys.exit(1)
    print(f"[done] All {len(all_sections)} sections cached cleanly in {pages_dir}", flush=True)


if __name__ == "__main__":
    main()
