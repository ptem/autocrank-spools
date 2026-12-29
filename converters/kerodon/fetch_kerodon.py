#!/usr/bin/env python3
"""Polite, cached BFS fetcher for Kerodon structural pages (Parts, Chapters, Sections, Subsections).

Respects kerodon.net/robots.txt (never fetches /changes, /recent-comments, or /tag/*/cite).
Caches every page under <cache>/pages/<TAG>.html so reruns never re-hit the network.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = "https://kerodon.net"
UA = "autocrank-kerodon-spool-builder/0.1 (+https://github.com/ptem/autocrank)"
TAG_TREE_RE = re.compile(
    r"(Part|Chapter|Section|Subsection)\s+<a\s+href=\"/tag/([A-Z0-9]+)\"[^>]*>([^<]+)</a>"
)
NEIGHBOUR_RE = re.compile(
    r"<li class=\"(?:left|right)\"><a href=\"/tag/([A-Z0-9]+)\">(?:previous|next)</a>"
)
TAG_RE = re.compile(r"^[A-Z0-9]{4}$")


class RateLimiter:
    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delta = now - self._last
            if delta < self._min_interval:
                time.sleep(self._min_interval - delta)
            self._last = time.monotonic()


def fetch_url(url: str, limiter: RateLimiter, max_retries: int = 4) -> tuple[int, bytes]:
    for attempt in range(max_retries + 1):
        limiter.wait()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b""
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                ra = e.headers.get("Retry-After")
                delay = float(ra) if ra and ra.isdigit() else (2.0 ** (attempt + 1))
                print(f"[retry] {url} HTTP {e.code}, sleeping {delay:.1f}s", file=sys.stderr, flush=True)
                time.sleep(min(delay, 60.0))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt < max_retries:
                delay = 2.0 ** (attempt + 1)
                print(f"[retry] {url} {type(e).__name__}: {e}, sleeping {delay:.1f}s", file=sys.stderr, flush=True)
                time.sleep(min(delay, 30.0))
                continue
            raise
    raise RuntimeError(f"exhausted retries for {url}")


def atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def extract_tree_tags(html_text: str) -> list[str]:
    m = re.search(r'<ul class="tree" id="tree">(.*?)<script', html_text, re.S)
    block = m.group(1) if m else ""
    found = [tag for _, tag, _ in TAG_TREE_RE.findall(block) if TAG_RE.match(tag)]
    return found


def main() -> None:
    default_cache = Path(__file__).resolve().parent.parent.parent / "cache" / "kerodon"
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else default_cache
    pages_dir = cache / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    limiter = RateLimiter(0.32)

    # Ensure home, bibliography, statistics exist
    for rel, fname in [("/", "home.html"), ("/bibliography", "bibliography.html"), ("/statistics", "statistics.html")]:
        dest = cache / fname
        if not dest.is_file():
            status, body = fetch_url(BASE + rel, limiter)
            if status != 200:
                raise RuntimeError(f"{rel} returned {status}")
            atomic_write(dest, body)

    # Seed Part tags from home.html + 00FP (Appendix)
    home_html = (cache / "home.html").read_text(encoding="utf-8", errors="replace")
    seeds = []
    for tag in re.findall(r'href="/tag/([A-Z0-9]{4})"', home_html):
        if tag not in seeds:
            seeds.append(tag)
    for extra in ("0000", "02GZ", "00FP"):
        if extra not in seeds:
            seeds.append(extra)

    # Fetch seed pages first and discover full tree
    discovered: list[str] = []
    seen: set[str] = set()
    queue = list(seeds)
    while queue:
        tag = queue.pop(0)
        if tag in seen:
            continue
        seen.add(tag)
        p = pages_dir / f"{tag}.html"
        if not p.is_file():
            status, body = fetch_url(f"{BASE}/tag/{tag}", limiter)
            if status != 200:
                print(f"[warn] seed {tag} returned {status}", file=sys.stderr, flush=True)
                continue
            atomic_write(p, body)
        txt = p.read_text(encoding="utf-8", errors="replace")
        # If this is a Part page, follow tree and next/prev Part neighbours
        is_part = bool(re.search(r'<h1[^>]*class="tex-part"', txt)) or tag in ("0000", "02GZ", "00FP")
        for child in extract_tree_tags(txt):
            if child not in discovered:
                discovered.append(child)
            if is_part and child not in seen and child not in queue:
                pass  # fetch all discovered in parallel pool below
        if is_part:
            for nb in NEIGHBOUR_RE.findall(txt):
                if nb not in seen and nb not in queue:
                    queue.append(nb)

    to_fetch = [t for t in discovered if not (pages_dir / f"{t}.html").is_file()]
    print(f"[fetch] seeds={len(seen)} discovered={len(discovered)} to_fetch={len(to_fetch)}", flush=True)

    fetched = 0
    failed: list[str] = []
    t0 = time.monotonic()

    def worker(tag: str) -> tuple[str, int]:
        p = pages_dir / f"{tag}.html"
        if p.is_file():
            return tag, 200
        status, body = fetch_url(f"{BASE}/tag/{tag}", limiter)
        if status == 200:
            atomic_write(p, body)
        return tag, status

    if to_fetch:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = {pool.submit(worker, t): t for t in to_fetch}
            for fut in as_completed(futs):
                t = futs[fut]
                try:
                    tag, status = fut.result()
                    if status == 200:
                        fetched += 1
                    else:
                        failed.append(f"{tag}:{status}")
                        print(f"[warn] {tag} -> HTTP {status}", file=sys.stderr, flush=True)
                except Exception as e:
                    failed.append(f"{t}:{e}")
                    print(f"[err] {t} -> {e}", file=sys.stderr, flush=True)
                if (fetched + len(failed)) % 50 == 0 or (fetched + len(failed)) == len(to_fetch):
                    elapsed = time.monotonic() - t0
                    print(
                        f"[progress] {fetched + len(failed)}/{len(to_fetch)} "
                        f"ok={fetched} fail={len(failed)} elapsed={elapsed:.1f}s",
                        flush=True,
                    )

    meta = {
        "base": BASE,
        "seeds": sorted(seen),
        "discovered_count": len(discovered),
        "discovered_tags": discovered,
        "newly_fetched": fetched,
        "failed": failed,
        "pdf_last_modified": "2026-06-25T09:34:43Z",
        "version": "2026-06-25",
    }
    atomic_write(cache / "meta.json", (json.dumps(meta, indent=2) + "\n").encode("utf-8"))
    print(f"[done] total_cached={len(list(pages_dir.glob('*.html')))} failed={len(failed)}", flush=True)


if __name__ == "__main__":
    main()
