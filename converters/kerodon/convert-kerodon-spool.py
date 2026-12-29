#!/usr/bin/env python3
"""Convert a cached copy of Kerodon (https://kerodon.net) into autocrank's JSONL spool format.

Kerodon is powered by Gerby (like the Stacks Project) and serves complete structural pages
(Parts, Chapters, Sections, and Subsections) with embedded `<article class="env-...">` items,
full proofs, equation numbers, `data-tag` cross-references, citations, and raw Xy-pic
`\\xymatrix` commutative diagrams.

Usage:
    # First run (politely fetches and caches all ~516 structural pages, respecting robots.txt):
    python3 convert-kerodon-spool.py /path/to/kerodon-cache --fetch \\
        | autocrank spool import - -o kerodon.spool

    # Subsequent runs (100% offline from cache, deterministic):
    python3 convert-kerodon-spool.py /path/to/kerodon-cache \\
        | autocrank spool import - -o kerodon.spool
    autocrank spool lint kerodon.spool --strict
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

BASE_URL = "https://kerodon.net"
USER_AGENT = "autocrank-kerodon-spool-builder/0.1 (+https://github.com/ptem/autocrank)"
DEFAULT_VERSION = "2026-06-25"
DEFAULT_BUILT_AT = "2026-06-25T09:34:43Z"

# Core Kerodon notation symbols (all zero-argument, KaTeX-safe, ready for `$@` adoption).
KERODON_SYMBOLS = [
    ("SetDelta", r"\operatorname{Set_{\Delta}}", "Set_Delta", "Category of simplicial sets"),
    ("CatInfty", r"\operatorname{Cat}_{\infty}", "Cat_oo", "Infinity-category of (small) infinity-categories"),
    ("Kan", r"\operatorname{Kan}", "Kan", "Infinity-category of Kan complexes / spaces"),
    ("Sing", r"\operatorname{Sing}_{\bullet}", "Sing_.", "Singular simplicial set functor"),
    ("Nerve", r"\operatorname{N}_{\bullet}", "N_.", "Nerve functor from categories to simplicial sets"),
    ("DuskinNerve", r"\operatorname{N}^{\operatorname{D}}_{\bullet}", "N^D_.", "Duskin nerve functor from bicategories to simplicial sets"),
    ("hcNerve", r"\operatorname{N}^{\operatorname{hc}}_{\bullet}", "N^hc_.", "Homotopy coherent nerve functor"),
    ("hCat", r"\operatorname{h}\!", "h", "Homotopy category functor"),
    ("Fun", r"\operatorname{Fun}", "Fun", "Functor category / simplicial set of functors"),
    ("Hom", r"\operatorname{Hom}", "Hom", "Set or space of morphisms"),
    ("Map", r"\operatorname{Map}", "Map", "Mapping space or simplicial set"),
    ("Tw", r"\operatorname{Tw}", "Tw", "Twisted arrow category / infinity-category"),
    ("colim", r"\mathop{\mathrm{colim}}", "colim", "Colimit"),
]

VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
BLOCK_TAGS = frozenset(
    {"div", "ul", "ol", "dl", "article", "section", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "table", "pre"}
)
BIDI_CONTROL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TAG_TREE_RE = re.compile(
    r"(Part|Chapter|Section|Subsection)\s+<a\s+href=\"/tag/([A-Z0-9]+)\"[^>]*>([^<]+)</a>"
)
NEIGHBOUR_RE = re.compile(
    r'<li class="(?:left|right)"><a href="/tag/([A-Z0-9]+)">(?:previous|next)</a>'
)
TAG_RE = re.compile(r"^[A-Z0-9]{4}$")
TEX_LENGTH_RE = re.compile(r"^-?\d+(?:\.\d+)?\s*(?:pt|ex|em|pc|px|mm|cm|in|bp|dd|cc|sp)$", re.I)

ENV_DISPLAY_NAMES = {
    "definition": "Definition",
    "proposition": "Proposition",
    "theorem": "Theorem",
    "lemma": "Lemma",
    "corollary": "Corollary",
    "remark": "Remark",
    "example": "Example",
    "exercise": "Exercise",
    "warning": "Warning",
    "variant": "Variant",
    "construction": "Construction",
    "notation": "Notation",
    "question": "Question",
    "convention": "Convention",
}

RETIRED_SECTION_REASONS = {
    "00MB": "expanded",
    "03DT": "discarded",
    "00MC": "no_context",
    "00MD": "obsolete",
    "01NH": "reorganized",
    "00ME": "reclassified",
    "00MF": "retired_section",
    "01W2": "temporarily_removed",
    "02QR": "retired_subsection",
}


# ---------------------------------------------------------------------------
# Polite, cached fetcher (respects kerodon.net/robots.txt)
# ---------------------------------------------------------------------------

class _RateLimiter:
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


def _fetch_url(url: str, limiter: _RateLimiter, method: str = "GET", max_retries: int = 4) -> tuple[int, bytes, dict[str, str]]:
    for attempt in range(max_retries + 1):
        limiter.wait()
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                body = b"" if method == "HEAD" else resp.read()
                return resp.status, body, hdrs
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b"", {}
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                ra = e.headers.get("Retry-After") if e.headers else None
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


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def _extract_tree_tags(html_text: str) -> list[str]:
    m = re.search(r'<ul class="tree" id="tree">(.*?)<script', html_text, re.S)
    block = m.group(1) if m else ""
    return [tag for _, tag, _ in TAG_TREE_RE.findall(block) if TAG_RE.match(tag)]


def _parse_http_date_iso(raw: str) -> tuple[str, str]:
    from email.utils import parsedate_to_datetime

    try:
        dt = parsedate_to_datetime(raw)
        iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        return iso[:10], iso
    except Exception:
        return DEFAULT_VERSION, DEFAULT_BUILT_AT


def fetch_kerodon_cache(cache_dir: Path, min_interval: float = 0.32, workers: int = 2) -> None:
    """Politely fetch and cache Kerodon structural pages, bibliography, and stats.

    Respects kerodon.net/robots.txt (never requests /changes, /recent-comments, or /tag/*/cite).
    """
    pages_dir = cache_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    limiter = _RateLimiter(min_interval)

    for rel, fname in [("/", "home.html"), ("/bibliography", "bibliography.html"), ("/statistics", "statistics.html")]:
        dest = cache_dir / fname
        if not dest.is_file():
            status, body, _ = _fetch_url(BASE_URL + rel, limiter)
            if status != 200:
                raise RuntimeError(f"{rel} returned HTTP {status}")
            _atomic_write(dest, body)

    version, built_at = DEFAULT_VERSION, DEFAULT_BUILT_AT
    try:
        status, _, hdrs = _fetch_url(BASE_URL + "/kerodon.pdf", limiter, method="HEAD")
        if status == 200 and "last-modified" in hdrs:
            version, built_at = _parse_http_date_iso(hdrs["last-modified"])
    except Exception as e:
        print(f"[warn] HEAD /kerodon.pdf failed: {e}", file=sys.stderr)

    home_html = (cache_dir / "home.html").read_text(encoding="utf-8", errors="replace")
    seeds: list[str] = []
    for tag in re.findall(r'href="/tag/([A-Z0-9]{4})"', home_html):
        if tag not in seeds:
            seeds.append(tag)
    for extra in ("0000", "02GZ", "00FP"):
        if extra not in seeds:
            seeds.append(extra)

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
            status, body, _ = _fetch_url(f"{BASE_URL}/tag/{tag}", limiter)
            if status != 200:
                print(f"[warn] seed {tag} returned HTTP {status}", file=sys.stderr, flush=True)
                continue
            _atomic_write(p, body)
        txt = p.read_text(encoding="utf-8", errors="replace")
        is_part = bool(re.search(r'<h1[^>]*class="tex-part"', txt)) or tag in ("0000", "02GZ", "00FP")
        for child in _extract_tree_tags(txt):
            if child not in discovered:
                discovered.append(child)
        if is_part:
            for nb in NEIGHBOUR_RE.findall(txt):
                if nb not in seen and nb not in queue:
                    queue.append(nb)

    to_fetch = [t for t in discovered if not (pages_dir / f"{t}.html").is_file()]
    print(f"[fetch] seeds={len(seen)} discovered={len(discovered)} to_fetch={len(to_fetch)}", file=sys.stderr, flush=True)
    fetched = 0
    failed: list[str] = []

    def worker(tag: str) -> tuple[str, int]:
        p = pages_dir / f"{tag}.html"
        if p.is_file():
            return tag, 200
        status, body, _ = _fetch_url(f"{BASE_URL}/tag/{tag}", limiter)
        if status == 200:
            _atomic_write(p, body)
        return tag, status

    if to_fetch:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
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
                done = fetched + len(failed)
                if done % 50 == 0 or done == len(to_fetch):
                    print(f"[progress] {done}/{len(to_fetch)} ok={fetched} fail={len(failed)}", file=sys.stderr, flush=True)

    meta = {
        "base": BASE_URL,
        "seeds": sorted(seen),
        "discovered_count": len(discovered),
        "discovered_tags": discovered,
        "newly_fetched": fetched,
        "failed": failed,
        "pdf_last_modified": built_at,
        "version": version,
    }
    _atomic_write(cache_dir / "meta.json", (json.dumps(meta, indent=2) + "\n").encode("utf-8"))


# ---------------------------------------------------------------------------
# Minimal HTML5-aware DOM builder (handles Gerby's unclosed <p>, <li>, <dt>/<dd>)
# ---------------------------------------------------------------------------

@dataclass
class Node:
    tag: str  # "#text" or "#root" or lowercase HTML tag
    attrs: dict[str, str] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    text: str = ""

    def cls_set(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def has_class(self, c: str) -> bool:
        return c in self.attrs.get("class", "").split()

    def iter_nodes(self):
        yield self
        for ch in self.children:
            if ch.tag != "#text":
                yield from ch.iter_nodes()

    def iter_own_nodes(self):
        """Iterate descendant elements while skipping nested child `<article>` subtrees."""
        yield self
        for ch in self.children:
            if ch.tag != "#text" and ch.tag != "article":
                yield from ch.iter_own_nodes()

    def find_first(self, tag: str | None = None, id_val: str | None = None, cls: str | None = None) -> "Node | None":
        for nd in self.iter_nodes():
            if nd.tag == "#root":
                continue
            if tag and nd.tag != tag:
                continue
            if id_val and nd.attrs.get("id") != id_val:
                continue
            if cls and not nd.has_class(cls):
                continue
            return nd
        return None

    def inner_text(self) -> str:
        if self.tag == "#text":
            return self.text
        return "".join(ch.inner_text() for ch in self.children)

    def own_inner_text(self) -> str:
        if self.tag == "#text":
            return self.text
        return "".join(ch.own_inner_text() for ch in self.children if ch.tag != "article")


class _MiniHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack: list[Node] = [self.root]

    def _auto_close(self, new_tag: str) -> None:
        if new_tag in BLOCK_TAGS or new_tag == "p":
            while len(self.stack) > 1 and self.stack[-1].tag == "p":
                self.stack.pop()
        if new_tag == "li":
            while len(self.stack) > 1 and self.stack[-1].tag in ("p", "li"):
                self.stack.pop()
        if new_tag in ("dt", "dd"):
            while len(self.stack) > 1 and self.stack[-1].tag in ("p", "dt", "dd"):
                self.stack.pop()
        if new_tag == "tr":
            while len(self.stack) > 1 and self.stack[-1].tag in ("td", "th", "tr"):
                self.stack.pop()
        if new_tag in ("td", "th"):
            while len(self.stack) > 1 and self.stack[-1].tag in ("td", "th"):
                self.stack.pop()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        self._auto_close(t)
        ad = {k.lower(): (v if v is not None else "") for k, v in attrs}
        nd = Node(t, ad)
        self.stack[-1].children.append(nd)
        if t not in VOID_TAGS:
            self.stack.append(nd)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        self._auto_close(t)
        ad = {k.lower(): (v if v is not None else "") for k, v in attrs}
        self.stack[-1].children.append(Node(t, ad))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in VOID_TAGS:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == t:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if not data:
            return
        # Coalesce adjacent text chunks: Python's html.parser splits data at `< ` (e.g. `$m < n$`).
        children = self.stack[-1].children
        if children and children[-1].tag == "#text":
            children[-1].text += data
        else:
            children.append(Node("#text", text=data))


_MATH_LT_TAG_RE = re.compile(r"([_^]\s*\{\s*)<(?=[A-Za-z])")


def parse_html(text: str) -> Node:
    parser = _MiniHTMLParser()
    cleaned = BIDI_CONTROL_RE.sub("", text)
    cleaned = _MATH_LT_TAG_RE.sub(r"\1&lt;", cleaned)
    parser.feed(cleaned)
    parser.close()
    return parser.root


# ---------------------------------------------------------------------------
# TeX math, macro, and diagram normalization helpers
# ---------------------------------------------------------------------------

def find_balanced_brace(s: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def find_balanced_bracket(s: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _lower_ext_arrow(s: str, cmd: str, arrow_tex: str) -> str:
    """Lower Kerodon's extpfeil macros (\\xRightarrow[below]{above}, \\xhookrightarrow{above})
    into KaTeX-native \\overset / \\underset constructs."""
    needle = "\\" + cmd
    out: list[str] = []
    pos = 0
    n = len(s)
    while pos < n:
        idx = s.find(needle, pos)
        if idx == -1:
            out.append(s[pos:])
            break
        after = idx + len(needle)
        if after < n and s[after].isalpha():
            out.append(s[pos:after])
            pos = after
            continue
        out.append(s[pos:idx])
        j = after
        while j < n and s[j].isspace():
            j += 1
        below = None
        if j < n and s[j] == "[":
            end_br = find_balanced_bracket(s, j)
            if end_br != -1:
                below = s[j + 1 : end_br].strip()
                j = end_br + 1
                while j < n and s[j].isspace():
                    j += 1
        if j < n and s[j] == "{":
            end_b = find_balanced_brace(s, j)
            if end_b != -1:
                above = _lower_ext_arrow(s[j + 1 : end_b].strip(), cmd, arrow_tex)
                core = rf"\overset{{{above}}}{{{arrow_tex}}}" if above else arrow_tex
                if below:
                    below_l = _lower_ext_arrow(below, cmd, arrow_tex)
                    core = rf"\underset{{{below_l}}}{{{core}}}"
                out.append(core)
                pos = end_b + 1
                continue
        out.append(arrow_tex)
        pos = after
    return "".join(out)


def _convert_eqnarray_to_align(s: str) -> str:
    """Convert \\begin{eqnarray[*]}...\\end{eqnarray[*]} into KaTeX-supported \\begin{align*}...\\end{align*}."""
    def repl(m: re.Match[str]) -> str:
        body = m.group(1)
        body = re.sub(r"\\label\{[^}]*\}", "", body)
        rows = _split_tex_rows(body)
        new_rows: list[str] = []
        for r in rows:
            cols = _split_tex_cols(r)
            if len(cols) == 3:
                left, rel, right = cols[0].strip(), cols[1].strip(), cols[2].strip()
                if left:
                    new_rows.append(f"{left} &{rel} {right}")
                else:
                    new_rows.append(f"&{rel} {right}")
            else:
                new_rows.append(r.strip())
        return r"\begin{align*} " + r" \\ ".join(new_rows) + r" \end{align*}"

    return re.sub(r"\\begin\{eqnarray\*?\}([\s\S]*?)\\end\{eqnarray\*?\}", repl, s)


def _split_tex_rows(body: str) -> list[str]:
    rows: list[str] = []
    cur: list[str] = []
    depth = 0
    env_depth = 0
    i = 0
    n = len(body)
    while i < n:
        if body.startswith(r"\begin{", i):
            env_depth += 1
            cur.append(r"\begin{")
            i += 7
            continue
        if body.startswith(r"\end{", i):
            if env_depth > 0:
                env_depth -= 1
            cur.append(r"\end{")
            i += 5
            continue
        if depth == 0 and env_depth == 0 and body[i : i + 2] == r"\\":
            rows.append("".join(cur))
            cur = []
            i += 2
            continue
        if body[i] == "\\" and i + 1 < n:
            cur.append(body[i : i + 2])
            i += 2
            continue
        if body[i] == "{":
            depth += 1
        elif body[i] == "}" and depth > 0:
            depth -= 1
        cur.append(body[i])
        i += 1
    tail = "".join(cur)
    if tail.strip() or not rows:
        rows.append(tail)
    return rows


def _split_tex_cols(row: str) -> list[str]:
    cols: list[str] = []
    cur: list[str] = []
    depth = 0
    env_depth = 0
    i = 0
    n = len(row)
    while i < n:
        if row.startswith(r"\begin{", i):
            env_depth += 1
            cur.append(r"\begin{")
            i += 7
            continue
        if row.startswith(r"\end{", i):
            if env_depth > 0:
                env_depth -= 1
            cur.append(r"\end{")
            i += 5
            continue
        if row[i] == "\\" and i + 1 < n:
            cur.append(row[i : i + 2])
            i += 2
            continue
        if row[i] == "{":
            depth += 1
        elif row[i] == "}" and depth > 0:
            depth -= 1
        elif depth == 0 and env_depth == 0 and row[i] == "&":
            cols.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(row[i])
        i += 1
    cols.append("".join(cur))
    return cols


def _lower_raise_cmd(s: str) -> str:
    """Unwrap TeX primitive `\\raise {dim}{body}` (used by Kerodon for cubical sets `\\square^n`)
    to `{body}` so KaTeX parses it cleanly without nesting `$...$` inside math delimiters."""
    needle = r"\raise"
    out: list[str] = []
    pos = 0
    n = len(s)
    while pos < n:
        idx = s.find(needle, pos)
        if idx == -1:
            out.append(s[pos:])
            break
        after = idx + len(needle)
        if after < n and s[after].isalpha():
            out.append(s[pos:after])
            pos = after
            continue
        out.append(s[pos:idx])
        j = after
        while j < n and s[j].isspace():
            j += 1
        if j < n and s[j] == "{":
            end_dim = find_balanced_brace(s, j)
            if end_dim != -1:
                k = end_dim + 1
                while k < n and s[k].isspace():
                    k += 1
                if k < n and s[k] == "{":
                    end_body = find_balanced_brace(s, k)
                    if end_body != -1:
                        body = _lower_raise_cmd(s[k + 1 : end_body].strip())
                        out.append(body)
                        pos = end_body + 1
                        continue
        out.append(needle)
        pos = after
    return "".join(out)


def normalize_math_tex(raw: str, is_display: bool = False) -> str:
    s = raw.strip()
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"\\linebreak(?:\s*\[[^\]]*\])?", " ", s)
    s = _lower_ext_arrow(s, "xRightarrow", r"\Longrightarrow")
    s = _lower_ext_arrow(s, "xhookrightarrow", r"\hookrightarrow")
    if r"\raise" in s:
        s = _lower_raise_cmd(s)
    if r"\begin{eqnarray" in s:
        s = _convert_eqnarray_to_align(s)
    # Strip redundant \begin{equation}...\end{equation} inside $$...$$
    if is_display:
        m_eq = re.match(r"^\\begin\{equation\*?\}([\s\S]*?)\\end\{equation\*?\}$", s.strip())
        if m_eq:
            s = m_eq.group(1).strip()
        # Normalize single \begin{equation}...\end{equation} embedded with trailing punctuation
        s = re.sub(r"\\begin\{equation\*?\}", "", s)
        s = re.sub(r"\\end\{equation\*?\}", "", s)
    # Replace \empty spacer token with nothing (or braces handled in diagrams)
    s = re.sub(r"\\empty(?![A-Za-z])", "", s)
    # Guard left-subscripts/superscripts right after TeX spacing commands or `:` (`\quad _{f}` -> `\quad {}_{f}`,
    # `: _{f}` -> `: {}_{f}`) so KaTeX does not attach `_` to an internal spacing group or colon.
    s = re.sub(r"(\\(?:quad|qquad|,|;|:|!)\s*)([_^])", r"\1{}\2", s)
    s = re.sub(r"(:[ \t]+)([_^])", r"\1{}\2", s)
    # Brace unbraced non-ASCII scripts (`_é` -> `_{\text{é}}`)
    s = re.sub(r"([_^])([^\x00-\x7f])", lambda m: f"{m.group(1)}{{\\text{{{m.group(2)}}}}}", s)
    # Collapse plasTeX multi-spaces lightly while keeping math structure
    s = re.sub(r"[ \t]{2,}", " ", s)
    if is_display:
        s = re.sub(r"\n[ \t]*\n+", "\n", s).strip()
    return s.strip()


def _guard_xymatrix_row_brackets(body: str) -> str:
    """Wrap row-initial `[...]` cells (like `\\\\[n-1]` or `\\\\[0,k]`) in braces `\\\\ {[...]}`
    so Xy-pic and autocrank's comm-diagram.js do not swallow them as vertical row spacing."""
    rows = _split_tex_rows(body)
    fixed: list[str] = []
    for idx, row in enumerate(rows):
        if idx > 0:
            lead_ws = len(row) - len(row.lstrip())
            trimmed = row[lead_ws:]
            # Also strip Kerodon's `\empty` hack before `[0,1]`
            m_emp = re.match(r"^\\empty(?![A-Za-z])\s*", trimmed)
            if m_emp:
                trimmed = trimmed[m_emp.end():]
            if trimmed.startswith("["):
                end_br = find_balanced_bracket(trimmed, 0)
                if end_br != -1:
                    inner = trimmed[1:end_br].strip()
                    if not TEX_LENGTH_RE.match(inner):
                        row = row[:lead_ws] + "{" + trimmed[: end_br + 1] + "}" + trimmed[end_br + 1 :]
        fixed.append(row)
    return r" \\ ".join(r.strip() for r in fixed)


def _skip_xymatrix_modifiers(s: str, start: int) -> int:
    brace = start
    n = len(s)
    while brace < n:
        while brace < n and s[brace].isspace():
            brace += 1
        if brace >= n or s[brace] == "{":
            break
        if s[brace] == "@":
            brace += 1
            if brace >= n:
                break
            if s[brace] == "{":
                eb = find_balanced_brace(s, brace)
                brace = eb + 1 if eb != -1 else n
            elif s[brace] in "([<":
                close_ch = {"(": ")", "[": "]", "<": ">"}[s[brace]]
                em = s.find(close_ch, brace + 1)
                brace = em + 1 if em != -1 else n
            else:
                mod_ch = s[brace]
                brace += 1
                if brace < n and s[brace] == "=":
                    brace += 1
                    if brace < n and s[brace] == "{":
                        eb = find_balanced_brace(s, brace)
                        brace = eb + 1 if eb != -1 else n
                    else:
                        while brace < n and not s[brace].isspace() and s[brace] not in "@{":
                            brace += 1
                elif mod_ch in ("*", "!") and brace < n and s[brace] == "{":
                    eb = find_balanced_brace(s, brace)
                    brace = eb + 1 if eb != -1 else n
            continue
        brace += 1
    return brace


def normalize_xymatrix(raw_diag: str) -> str:
    """Normalize plasTeX-spaced \\xymatrix blocks for clean TeX and autocrank offline SVG rendering."""
    s = raw_diag.strip()
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"\\linebreak(?:\s*\[[^\]]*\])?", " ", s)
    s = _lower_ext_arrow(s, "xRightarrow", r"\Longrightarrow")
    s = _lower_ext_arrow(s, "xhookrightarrow", r"\hookrightarrow")
    if r"\raise" in s:
        s = _lower_raise_cmd(s)
    s = re.sub(r"\\txt\s*\{", r"\\text{", s)
    s = re.sub(r"\\xymatrix\s*@", r"\\xymatrix@", s)
    # Rewrite `\xymatrix@1{` -> `\xymatrix{` so autocrank's comm-diagram.js does not swallow `{...}` as an `@1` arg.
    s = re.sub(r"\\xymatrix@1(?=\s*\{)", r"\\xymatrix", s)
    s = re.sub(r"(@[A-Za-z])\s*=", r"\1=", s)
    s = re.sub(r"\\ar\s+\[", r"\\ar[", s)
    s = re.sub(r"\\ar\s*@\s*\{", r"\\ar@{", s)
    s = re.sub(r"\\ar\s*@\s*/", r"\\ar@/", s)
    s = re.sub(r"\\ar\s*@\s*<", r"\\ar@<", s)
    s = re.sub(r"\\ar\s*@\s*\(", r"\\ar@(", s)
    s = re.sub(r"\\ar\s*@\s*\[", r"\\ar@[", s)
    s = re.sub(r"\\operatorname\s+\{", r"\\operatorname{", s)
    s = re.sub(r"\\textnormal\s+\{", r"\\textnormal{", s)

    idx = s.find(r"\xymatrix")
    if idx != -1:
        brace = _skip_xymatrix_modifiers(s, idx + len(r"\xymatrix"))
        if brace < len(s) and s[brace] == "{":
            end_b = find_balanced_brace(s, brace)
            if end_b != -1:
                prefix = s[: brace + 1]
                body = s[brace + 1 : end_b]
                suffix = s[end_b:]
                body = _guard_xymatrix_row_brackets(body)
                body = re.sub(r"\\empty(?![A-Za-z])\s*", "", body)
                body = re.sub(r"[ \t]{2,}", " ", body)
                s = prefix + " " + body.strip() + " " + suffix
    s = re.sub(r"\n[ \t]*\n+", "\n", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def extract_xymatrix_blocks(raw_tex: str) -> list[tuple[str, str]]:
    """Split a display math string into ordered segments: ('math', tex) or ('xy', normalized_xy)."""
    segs: list[tuple[str, str]] = []
    pos = 0
    n = len(raw_tex)
    while pos < n:
        idx = raw_tex.find(r"\xymatrix", pos)
        if idx == -1:
            tail = raw_tex[pos:].strip()
            if tail:
                segs.append(("math", tail))
            break
        lead = raw_tex[pos:idx].strip()
        brace = _skip_xymatrix_modifiers(raw_tex, idx + len(r"\xymatrix"))
        end_b = find_balanced_brace(raw_tex, brace) if brace < n and raw_tex[brace] == "{" else -1
        if end_b == -1:
            tail = raw_tex[pos:].strip()
            if tail:
                segs.append(("math", tail))
            break
        if lead:
            # Strip trailing wrapper like `\vcenter{` if unmatched (rare)
            if lead.endswith(r"\vcenter{") or lead.endswith(r"\vcenter {"):
                lead = re.sub(r"\\vcenter\s*\{$", "", lead).strip()
                after_pos = end_b + 1
                m_close = re.match(r"\s*\}", raw_tex[after_pos:])
                if m_close:
                    end_b += m_close.end()
            if lead:
                segs.append(("math", lead))
        diag = normalize_xymatrix(raw_tex[idx : end_b + 1])
        segs.append(("xy", diag))
        pos = end_b + 1
    return segs


def format_display_math_block(raw_inner: str, eq_label: str = "") -> str:
    """Turn raw TeX from a Gerby `<div class="equation">` into clean Markdown math and/or fenced xymatrix."""
    s = raw_inner.strip()
    # Unwrap outer \[ ... \] or $$ ... $$
    if s.startswith(r"\[") and s.endswith(r"\]"):
        s = s[2:-2].strip()
    elif s.startswith("$$") and s.endswith("$$") and len(s) >= 4:
        s = s[2:-2].strip()

    # Handle bare \xymatrix (and surrounding math) strictly outside $$...$$
    if r"\xymatrix" in s:
        s = re.sub(r"\\label\{[^}]*\}", "", s).strip()
        # Unwrap outer equation/gathered containers around \xymatrix so fences never split an env.
        for _ in range(3):
            m_wrap = re.match(
                r"^\\begin\{(equation\*?|gathered|align\*?|eqnarray\*?|center)\}([\s\S]*?)\\end\{\1\}$",
                s,
            )
            if not m_wrap:
                break
            s = m_wrap.group(2).strip()
        segs = extract_xymatrix_blocks(s)
        parts: list[str] = []
        pure_punct_re = re.compile(r"^(?:\s|\\quad|\\qquad|\\,|\\;|\\:|\\!|\\ |~|[.,;:])*$")
        text_only_re = re.compile(r"^(?:\s|\\quad|\\qquad|~)*\\text\{([^{}]*)\}(?:\s|\\quad|\\qquad|~|[.,;:])*$")
        bare_env_re = re.compile(r"^(?:\\(?:begin|end)\{(?:equation\*?|gathered|align\*?|eqnarray\*?|center)\}\s*)+$")
        for kind, content in segs:
            if kind == "xy":
                parts.append(f"```xymatrix\n{content}\n```")
            else:
                norm = normalize_math_tex(content, is_display=True)
                norm = re.sub(r"\\(?:begin|end)\{(?:equation\*?|gathered|center)\}", "", norm).strip()
                if not norm or pure_punct_re.match(norm) or bare_env_re.match(norm):
                    continue
                tm = text_only_re.match(norm)
                if tm:
                    parts.append(tm.group(1).strip())
                else:
                    parts.append(f"$$\n{norm}\n$$")
        if eq_label and not any(p.startswith("$$") for p in parts):
            parts.insert(0, f"*({eq_label})*")
        return "\n\n".join(parts)

    norm = normalize_math_tex(s, is_display=True)
    if not norm:
        return ""
    if eq_label and r"\tag{" not in norm:
        norm = f"{norm} \\tag{{{eq_label}}}"
    return f"$$\n{norm}\n$$"


_INLINE_ADJUNCTION_RE = re.compile(
    r"^\\xymatrix@1\s*\{\s*(.+?)\s*\\ar\s*@\s*<[^>]+>\s*\[r\]\s*\^-\s*\{([^}]*)\}\s*&\s*(.+?)\s*\\ar\s*@\s*<[^>]+>\s*\[l\]\s*\^-\s*\{([^}]*)\}\s*\}$",
    re.S,
)


def _try_inline_adjunction_tex(inner: str) -> str | None:
    m = _INLINE_ADJUNCTION_RE.match(inner.strip())
    if not m:
        return None
    left_obj = normalize_math_tex(m.group(1), is_display=False)
    top_lbl = normalize_math_tex(m.group(2), is_display=False)
    right_obj = normalize_math_tex(m.group(3), is_display=False)
    bot_lbl = normalize_math_tex(m.group(4), is_display=False)
    return rf"{left_obj} \underset{{{bot_lbl}}}{{\overset{{{top_lbl}}}{{\rightleftarrows}}}} {right_obj}"


def process_inline_text(raw: str) -> str:
    """Mode-aware pass on HTML text nodes: preserve/normalize `$...$` math and clean rare prose leaks."""
    if not raw:
        return ""
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        if raw[i] == "\\" and i + 1 < n and raw[i + 1] == "$":
            out.append(r"\$")
            i += 2
            continue
        if raw[i] == "$":
            is_disp = i + 1 < n and raw[i + 1] == "$"
            dlen = 2 if is_disp else 1
            j = i + dlen
            found = -1
            while j < n:
                if raw[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if is_disp:
                    if j + 1 < n and raw[j] == "$" and raw[j + 1] == "$":
                        found = j
                        break
                elif raw[j] == "$":
                    found = j
                    break
                j += 1
            if found != -1:
                inner = raw[i + dlen : found]
                if not is_disp and r"\xymatrix" in inner:
                    adj = _try_inline_adjunction_tex(inner)
                    if adj is not None:
                        out.append(f"${adj}$")
                        i = found + dlen
                        continue
                if is_disp or r"\xymatrix" in inner:
                    block = format_display_math_block(inner)
                    out.append(f"\n\n{block}\n\n" if block else "")
                else:
                    norm = normalize_math_tex(inner, is_display=False)
                    out.append(f"${norm}$")
                i = found + dlen
                continue
            # Unmatched `$` in this text node: consume it literally so the loop always advances.
            out.append(raw[i : i + dlen])
            i += dlen
            continue
        # Handle prose segment until next '$'
        nxt = raw.find("$", i)
        if nxt == -1:
            prose = raw[i:]
            i = n
        else:
            prose = raw[i:nxt]
            i = nxt
        prose = prose.replace("\u00a0", " ")
        if "\\" in prose:
            prose = re.sub(r"\\linebreak(?:\s*\[[^\]]*\])?", " ", prose)
            prose = re.sub(r"\\emph\{([^{}]*)\}", r"*\1*", prose)
            prose = re.sub(r"\\textit\{([^{}]*)\}", r"*\1*", prose)
            prose = re.sub(r"\\textbf\{([^{}]*)\}", r"**\1**", prose)
            prose = re.sub(r"\\texttt\{([^{}]*)\}", r"`\1`", prose)
            prose = re.sub(r"\\textnormal\{([^{}]*)\}", r"\1", prose)
        out.append(prose)
    return "".join(out)


def clean_heading_text(raw: str) -> str:
    """Turn a Gerby heading/title containing inline `$...$` into clean Unicode/plain text for locators & titles."""
    s = html.unescape(raw)
    s = s.replace(r"$\infty $", "∞").replace(r"$\infty$", "∞").replace(r"\infty", "∞")
    s = re.sub(r"\$\s*([^$]+?)\s*\$", lambda m: _flatten_simple_math(m.group(1)), s)
    s = s.replace("``", '"').replace("''", '"').replace("~", " ")
    s = re.sub(r"\\ ", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _flatten_simple_math(m: str) -> str:
    s = m.strip()
    s = s.replace(r"\leq", "≤").replace(r"\geq", "≥").replace(r"\neq", "≠")
    s = s.replace(r"\times", "×").replace(r"\rightarrow", "→").replace(r"\simeq", "≃")
    s = s.replace(r"\in", "∈").replace(r"\subset", "⊂").replace(r"\subseteq", "⊆")
    # Strip nested font/operator wrappers inside-out until fixed point (e.g. `\operatorname{\mathcal{QC}}` -> `QC`).
    wrap_re = re.compile(r"\\(?:operatorname|mathcal|mathscr|mathrm|mathbf|mathbb|mathit|mathsf|mathtt|textnormal|textrm|textbf|textit|text|pmb|boldsymbol|bold)\s*\{([^{}]*)\}")
    for _ in range(6):
        ns = wrap_re.sub(r"\1", s)
        if ns == s:
            break
        s = ns
    s = re.sub(r"\\bf\b\s*", "", s)
    s = re.sub(r"\\([A-Za-z]+)", lambda mm: _greek_or_cmd(mm.group(1)), s)
    s = s.replace("{", "").replace("}", "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*_\s*", "_", s)
    return s


_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "iota": "ι",
    "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ",
    "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
    "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "infty": "∞", "bullet": "•", "circ": "∘", "ast": "*", "star": "⋆",
    "emptyset": "∅", "varnothing": "∅", "partial": "∂", "cdots": "⋯", "ldots": "…",
    "to": "→", "simeq": "≃", "cong": "≅", "equiv": "≡",
}


def _greek_or_cmd(name: str) -> str:
    return _GREEK.get(name, name)


# ---------------------------------------------------------------------------
# Bibliography loader
# ---------------------------------------------------------------------------

def load_bibliography(cache_dir: Path) -> dict[str, str]:
    bib_path = cache_dir / "bibliography.html"
    if not bib_path.is_file():
        return {}
    root = parse_html(bib_path.read_text(encoding="utf-8", errors="replace"))
    entries: dict[str, str] = {}
    for ul in root.iter_nodes():
        if ul.tag == "ul" and ul.has_class("entries"):
            for li in ul.children:
                if li.tag != "li":
                    continue
                key = ""
                for a in li.iter_nodes():
                    if a.tag == "a":
                        href = a.attrs.get("href", "")
                        if href.startswith("/bibliography/"):
                            key = href[len("/bibliography/"):].strip()
                            break
                if not key:
                    continue
                text = clean_heading_text(li.inner_text())
                text = re.sub(r"\s+", " ", text).strip().rstrip(".")
                entries[key] = text
    return entries


# ---------------------------------------------------------------------------
# DOM -> Markdown renderer (preserves math, links, footnotes, lists, diagrams)
# ---------------------------------------------------------------------------

REF_NOUN_FOLD_RE = re.compile(
    r"\b(Lemma|Theorem|Proposition|Definition|Corollary|Remark|Remarks|Example|Exercise|"
    r"Construction|Notation|Warning|Variant|Question|Convention|Chapter|Section|Subsection|Equation)"
    r"\s+\[\[@self/([A-Za-z0-9._:-]+)\|([^\]]+)\]\]"
)


@dataclass
class RenderContext:
    self_id: str
    tag_to_target: dict[str, str]
    retired_map: dict[str, dict]
    bib: dict[str, str]
    refs_out: list[tuple[str, str]] = field(default_factory=list)
    cites_out: list[str] = field(default_factory=list)


def _render_children(node: Node, ctx: RenderContext, in_list_depth: int = 0) -> str:
    return "".join(_render_node(ch, ctx, in_list_depth) for ch in node.children)


def _render_node(node: Node, ctx: RenderContext, in_list_depth: int = 0) -> str:
    if node.tag == "#text":
        return process_inline_text(node.text)
    t = node.tag
    if t in ("script", "style", "article"):
        return ""
    if t == "span":
        if node.has_class("qed"):
            return ""
        if node.has_class("cite"):
            return _render_cite_span(node, ctx)
        if node.has_class("equation-label"):
            return ""
        return _render_children(node, ctx, in_list_depth)
    if t == "img":
        return ""
    if t == "a":
        if node.attrs.get("title") == "Future reference":
            return "[?]"
        if node.has_class("environment-identifier"):
            return ""
        data_tag = node.attrs.get("data-tag", "").strip()
        href = node.attrs.get("href", "").strip()
        if not data_tag and href.startswith("/tag/"):
            cand = href[len("/tag/"):].split("/")[0].split("#")[0].strip()
            if TAG_RE.match(cand):
                data_tag = cand
        inner_txt = _render_children(node, ctx, in_list_depth).strip()
        if data_tag:
            target = ctx.tag_to_target.get(data_tag)
            if target:
                disp = re.sub(r"[\[\]|]", "", inner_txt).strip() or f"Tag {data_tag}"
                ctx.refs_out.append((target, disp))
                return f"[[@self/{target}|{disp}]]"
            if data_tag in ctx.retired_map:
                return f"{inner_txt or f'Tag {data_tag}'} (retired)"
            return inner_txt or f"Tag {data_tag}"
        if href.startswith("/bibliography/"):
            key = href[len("/bibliography/"):].strip()
            if key and key not in ctx.cites_out:
                ctx.cites_out.append(key)
            return inner_txt or key
        if href.startswith("http://") or href.startswith("https://"):
            disp = inner_txt or href
            return f"[{disp}]({href})"
        return inner_txt
    if t == "em" or t == "i":
        inner = _render_children(node, ctx, in_list_depth)
        lead = inner[: len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()) :]
        core = inner.strip()
        if not core:
            return inner
        if "\n\n" in core or "```" in core:
            return inner
        return f"{lead}*{core}*{trail}"
    if t in ("strong", "b"):
        inner = _render_children(node, ctx, in_list_depth)
        lead = inner[: len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()) :]
        core = inner.strip()
        if not core:
            return inner
        return f"{lead}**{core}**{trail}"
    if t == "q":
        inner = _render_children(node, ctx, in_list_depth).strip()
        return f'"{inner}"'
    if t == "br":
        return "\n"
    if t == "div" and node.has_class("equation"):
        eq_label = ""
        raw_parts: list[str] = []
        for ch in node.children:
            if ch.tag == "span" and ch.has_class("equation-label"):
                eq_label = ch.inner_text().strip()
            else:
                raw_parts.append(ch.inner_text())
        block = format_display_math_block("".join(raw_parts), eq_label=eq_label)
        return f"\n\n{block}\n\n" if block else ""
    if t == "p":
        inner = _render_children(node, ctx, in_list_depth).strip()
        if not inner:
            return ""
        # Tidy HTML source indentation after `<strong>Proof.</strong>\n      ...`
        inner = re.sub(r"(\*\*Proof[^*]*\*\*)\s+", r"\1 ", inner)
        inner = re.sub(r"\n[ \t]+", "\n", inner)
        return f"\n\n{inner}\n\n"
    if t in ("ul", "ol"):
        items_md: list[str] = []
        idx = 1
        for ch in node.children:
            if ch.tag != "li":
                continue
            body = _render_children(ch, ctx, in_list_depth + 1).strip()
            body = _fold_ref_nouns(body)
            marker = ch.attrs.get("data-marker", "").strip()
            if marker:
                prefix = f"- **{marker}** "
            else:
                prefix = f"{idx}. " if t == "ol" else "- "
            idx += 1
            if not body:
                continue
            # Keep multi-paragraph list items indented cleanly by 2 spaces
            lines = body.splitlines()
            first = lines[0]
            rest = [f"  {ln}" if ln.strip() else "" for ln in lines[1:]]
            joined = "\n".join([first] + rest)
            items_md.append(f"{prefix}{joined}")
        if not items_md:
            return ""
        return "\n\n" + "\n\n".join(items_md) + "\n\n"
    if t == "dl":
        pairs: list[str] = []
        cur_dt = ""
        for ch in node.children:
            if ch.tag == "dt":
                cur_dt = _render_children(ch, ctx, in_list_depth).strip()
            elif ch.tag == "dd":
                body = _render_children(ch, ctx, in_list_depth + 1).strip()
                body = _fold_ref_nouns(body)
                if cur_dt:
                    lines = body.splitlines()
                    first = lines[0] if lines else ""
                    rest = [f"  {ln}" if ln.strip() else "" for ln in lines[1:]]
                    joined = "\n".join([first] + rest) if rest else first
                    pairs.append(f"- **{cur_dt}** {joined}".rstrip())
                    cur_dt = ""
                elif body:
                    pairs.append(body)
        if not pairs:
            return ""
        return "\n\n" + "\n\n".join(pairs) + "\n\n"
    if t == "blockquote":
        inner = _render_children(node, ctx, in_list_depth).strip()
        if not inner:
            return ""
        quoted = "\n".join(f"> {ln}" if ln.strip() else ">" for ln in inner.splitlines())
        return f"\n\n{quoted}\n\n"
    if t == "div":
        return _render_children(node, ctx, in_list_depth)
    return _render_children(node, ctx, in_list_depth)


def _render_cite_span(node: Node, ctx: RenderContext) -> str:
    parts: list[str] = []
    for ch in node.children:
        if ch.tag == "a":
            href = ch.attrs.get("href", "")
            txt = ch.inner_text().strip()
            if href.startswith("/bibliography/"):
                key = href[len("/bibliography/"):].strip()
                if key and key not in ctx.cites_out:
                    ctx.cites_out.append(key)
                parts.append(txt or key)
            else:
                parts.append(txt)
        else:
            parts.append(ch.inner_text())
    joined = re.sub(r"\s+", " ", "".join(parts)).strip()
    return joined


def _fold_ref_nouns(md: str) -> str:
    return REF_NOUN_FOLD_RE.sub(lambda m: f"[[@self/{m.group(2)}|{m.group(1)} {m.group(3)}]]", md)


def _polish_markdown(md: str) -> str:
    s = md
    s = _fold_ref_nouns(s)
    # Collapse `§[[@self/0004|1.1]]` -> `[[@self/0004|§1.1]]`
    s = re.sub(r"§\s*\[\[@self/([A-Za-z0-9._:-]+)\|([^\]]+)\]\]", r"[[@self/\1|§\2]]", s)
    # Clean stray spaces before punctuation outside code fences
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _format_notes(bib_keys: list[str], bib: dict[str, str]) -> str:
    if not bib_keys:
        return ""
    lines = ["References:"]
    seen: set[str] = set()
    for k in bib_keys:
        if k in seen:
            continue
        seen.add(k)
        entry = bib.get(k, "")
        if entry:
            lines.append(f"- **{k}**: {entry}.")
        else:
            lines.append(f"- **{k}**")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Page & corpus extraction (two-pass so proofs, equations, and links resolve)
# ---------------------------------------------------------------------------

@dataclass
class RawArticle:
    tag: str
    env: str
    number: str
    named_raw: str
    html_id: str
    node: Node
    proof_nodes: list[Node] = field(default_factory=list)
    preceding_prose_nodes: list[Node] = field(default_factory=list)
    chapter_tag: str = ""
    chapter_num: str = ""
    chapter_title: str = ""
    section_title: str = ""
    subsection_title: str = ""
    page_tag: str = ""
    equation_tags: list[str] = field(default_factory=list)
    is_retired: bool = False
    retired_reason: str = ""


@dataclass
class RawStructural:
    tag: str
    level: str  # "part" | "chapter" | "section" | "subsection"
    number: str
    title: str
    html_id: str
    intro_nodes: list[Node]
    opening_intro_nodes: list[Node]
    chapter_num: str
    chapter_title: str
    section_title: str
    subsection_title: str


def _parse_breadcrumbs(root: Node) -> tuple[str, str, str, str, str, str, bool]:
    """Return (ch_tag, ch_num, ch_title, sec_title, sub_title, sec_tag, is_retired)."""
    crumbs_ul = root.find_first("ul", id_val="crumbs")
    ch_tag = ch_num = ch_title = sec_title = sub_title = sec_tag = ""
    is_retired = False
    if not crumbs_ul:
        return ch_tag, ch_num, ch_title, sec_title, sub_title, sec_tag, is_retired
    for li in crumbs_ul.children:
        if li.tag != "li":
            continue
        raw = re.sub(r"\s+", " ", li.inner_text()).strip()
        raw = re.sub(r"\s*\(cite\)\s*$", "", raw).strip()
        a = li.find_first("a")
        atag = a.attrs.get("data-tag", "") if a else ""
        if atag in ("00FN", "00FP"):
            is_retired = True
        m = re.match(r"^(Part|Chapter|Section|Subsection)\s+(\S+)(?::\s*(.*))?$", raw)
        if not m:
            continue
        lvl, num, ttl = m.group(1), m.group(2), clean_heading_text(m.group(3) or "")
        if lvl == "Chapter":
            ch_tag, ch_num, ch_title = atag, num, ttl
        elif lvl == "Section":
            sec_tag = atag
            sec_title = f"{num} {ttl}".strip() if ttl else num
        elif lvl == "Subsection":
            sub_title = f"{num} {ttl}".strip() if ttl else num
    return ch_tag, ch_num, ch_title, sec_title, sub_title, sec_tag, is_retired


def _extract_article_header(art: Node) -> tuple[str, str, str, Node | None]:
    """Return (number, named_raw, named_cites_key_list_text, env_ident_node)."""
    ident = art.find_first("a", cls="environment-identifier")
    number = ""
    named_raw = ""
    if ident:
        dt_span = ident.find_first("span")
        for sp in ident.children:
            if sp.tag == "span" and not sp.has_class("named") and sp.attrs.get("data-tag"):
                number = sp.inner_text().strip()
                break
        if not number and dt_span and not dt_span.has_class("named"):
            number = dt_span.inner_text().strip()
        named_span = ident.find_first("span", cls="named")
        if named_span:
            named_raw = named_span.inner_text().strip()
    return number, named_raw, "", ident


def _extract_proof_target_tag(proof_node: Node) -> str | None:
    """Detect explicit deferred proofs like `Proof of Proposition <a data-tag="0031">1.3.4.1</a>.`"""
    first_p = proof_node.find_first("p")
    if not first_p:
        return None
    strong = first_p.find_first("strong")
    if not strong:
        return None
    st_txt = re.sub(r"\s+", " ", strong.inner_text()).strip()
    if not st_txt.lower().startswith("proof of "):
        return None
    a = strong.find_first("a")
    if a:
        dt = a.attrs.get("data-tag", "").strip()
        if TAG_RE.match(dt):
            return dt
        href = a.attrs.get("href", "")
        if href.startswith("/tag/"):
            cand = href[len("/tag/"):].split("/")[0].strip()
            if TAG_RE.match(cand):
                return cand
    return None


def _collect_equation_tags(node: Node) -> list[str]:
    tags: list[str] = []
    for nd in node.iter_own_nodes():
        if nd.tag == "div" and nd.has_class("equation"):
            eid = nd.attrs.get("id", "").strip()
            if TAG_RE.match(eid):
                tags.append(eid)
    return tags


def _extract_articles_recursive(node: Node) -> list[Node]:
    """Return every `<article>` in `node` in document order, recovering sibling articles
    accidentally nested inside an unclosed upstream `<article>` (e.g. `04M1` in `00ME`)."""
    found: list[Node] = []
    if node.tag == "article":
        found.append(node)
    for ch in node.children:
        if ch.tag != "#text":
            found.extend(_extract_articles_recursive(ch))
    return found


def _collect_corpus(
    cache_dir: Path,
    include_exercises: bool,
) -> tuple[dict[str, RawArticle], dict[str, RawStructural], dict[str, RawArticle], dict[str, str]]:
    pages_dir = cache_dir / "pages"
    if not pages_dir.is_dir():
        raise FileNotFoundError(f"missing {pages_dir} (run with --fetch first)")

    main_articles: dict[str, RawArticle] = {}
    retired_articles: dict[str, RawArticle] = {}
    structurals: dict[str, RawStructural] = {}
    eq_to_parent: dict[str, str] = {}
    deferred_proofs: list[tuple[str, Node]] = []

    for html_path in sorted(pages_dir.glob("*.html")):
        page_tag = html_path.stem
        root = parse_html(html_path.read_text(encoding="utf-8", errors="replace"))
        ch_tag, ch_num, ch_title, sec_title, sub_title, sec_tag, is_retired = _parse_breadcrumbs(root)
        if page_tag in ("00FN", "00FP"):
            is_retired = True

        div_tag = root.find_first("div", id_val="tag")
        if not div_tag:
            continue

        # Parse structural heading
        heading_node = None
        lvl = ""
        h_num = ""
        h_title = ""
        h_id = ""
        for ch in div_tag.children:
            if ch.tag in ("h1", "h2", "h3") and ch.attrs.get("id") != "structure":
                heading_node = ch
                break
        if heading_node:
            cls_s = heading_node.cls_set()
            if "tex-part" in cls_s:
                lvl = "part"
            elif "tex-chapter" in cls_s:
                lvl = "chapter"
            elif "tex-section" in cls_s:
                lvl = "section"
            elif "tex-subsection" in cls_s:
                lvl = "subsection"
            h_id = heading_node.attrs.get("id", "")
            sp = heading_node.find_first("span")
            if sp and sp.attrs.get("data-tag"):
                h_num = sp.inner_text().strip()
                rest_parts = []
                for c in heading_node.children:
                    if c is not sp:
                        rest_parts.append(c.inner_text())
                h_title = clean_heading_text("".join(rest_parts))
            else:
                h_title = clean_heading_text(heading_node.inner_text())

        # Walk top-level children of div#tag (collecting intro prose vs. articles/proofs)
        intro_nodes: list[Node] = []
        opening_intro_nodes: list[Node] = []
        pending_prose_nodes: list[Node] = []
        seen_any_article = False
        last_article: RawArticle | None = None
        in_structure_tail = False
        for ch in div_tag.children:
            if ch is heading_node:
                continue
            if ch.tag == "h2" and ch.attrs.get("id") == "structure":
                in_structure_tail = True
                continue
            if in_structure_tail:
                continue
            if ch.tag == "script":
                continue

            arts_here = _extract_articles_recursive(ch)
            if not arts_here:
                # Attach inline equation tags found in structural intro to the structural page itself
                if not is_retired:
                    for eid in _collect_equation_tags(ch):
                        eq_to_parent[eid] = page_tag
                intro_nodes.append(ch)
                if not seen_any_article:
                    opening_intro_nodes.append(ch)
                if ch.tag != "#text" or ch.text.strip():
                    pending_prose_nodes.append(ch)
                continue

            seen_any_article = True
            for art in arts_here:
                classes = art.cls_set()
                env_cls = next((c[4:] for c in sorted(classes) if c.startswith("env-")), "")
                if not env_cls:
                    continue
                if env_cls == "proof":
                    pending_prose_nodes = []
                    target_tag = _extract_proof_target_tag(art)
                    if target_tag:
                        deferred_proofs.append((target_tag, art))
                    elif last_article is not None:
                        last_article.proof_nodes.append(art)
                        if not is_retired:
                            for eid in _collect_equation_tags(art):
                                eq_to_parent[eid] = last_article.tag
                    continue

                aid = art.attrs.get("id", "").strip()
                if not TAG_RE.match(aid):
                    continue
                if env_cls == "exercise" and not include_exercises:
                    last_article = None
                    pending_prose_nodes = []
                    continue

                num, named_raw, _, _ = _extract_article_header(art)
                ra = RawArticle(
                    tag=aid,
                    env=env_cls,
                    number=num,
                    named_raw=named_raw,
                    html_id=aid,
                    node=art,
                    preceding_prose_nodes=list(pending_prose_nodes),
                    chapter_tag=ch_tag,
                    chapter_num=ch_num,
                    chapter_title=ch_title,
                    section_title=sec_title,
                    subsection_title=sub_title,
                    page_tag=page_tag,
                    equation_tags=_collect_equation_tags(art),
                    is_retired=is_retired,
                    retired_reason=RETIRED_SECTION_REASONS.get(sec_tag or page_tag, "retired"),
                )
                pending_prose_nodes = []
                last_article = ra
                if is_retired:
                    if aid not in retired_articles:
                        retired_articles[aid] = ra
                else:
                    if aid not in main_articles:
                        main_articles[aid] = ra
                    for eid in ra.equation_tags:
                        eq_to_parent[eid] = aid

        if not is_retired and lvl:
            structurals[page_tag] = RawStructural(
                tag=page_tag,
                level=lvl,
                number=h_num,
                title=h_title,
                html_id=h_id,
                intro_nodes=intro_nodes,
                opening_intro_nodes=opening_intro_nodes,
                chapter_num=ch_num or (h_num if lvl == "chapter" else ""),
                chapter_title=ch_title or (h_title if lvl == "chapter" else ""),
                section_title=sec_title or (f"{h_num} {h_title}".strip() if lvl == "section" else ""),
                subsection_title=sub_title or (f"{h_num} {h_title}".strip() if lvl == "subsection" else ""),
            )

    # Resolve deferred proofs (attaching equations to the target theorem)
    unattached_proofs = 0
    for target_tag, pnode in deferred_proofs:
        if target_tag in main_articles:
            main_articles[target_tag].proof_nodes.append(pnode)
            for eid in _collect_equation_tags(pnode):
                eq_to_parent[eid] = target_tag
        elif target_tag in retired_articles:
            retired_articles[target_tag].proof_nodes.append(pnode)
        else:
            unattached_proofs += 1

    if unattached_proofs:
        print(f"[warn] unattached deferred proofs: {unattached_proofs}", file=sys.stderr)

    # Drop any retired entry whose tag is actually alive in main_articles
    for alive_tag in list(main_articles.keys()):
        retired_articles.pop(alive_tag, None)

    return main_articles, structurals, retired_articles, eq_to_parent


def _format_locator(tag: str, ch_num: str, ch_title: str, sec_title: str, sub_title: str) -> str:
    ch_part = ""
    if ch_num.isdigit() and ch_title:
        ch_part = f"{int(ch_num):02d}. {ch_title}"
    elif ch_title:
        ch_part = ch_title
    parts = [p for p in (ch_part, sec_title, sub_title) if p]
    if parts:
        return f"Tag {tag} · " + " › ".join(parts)
    return f"Tag {tag}"


def _clean_named_title(named_raw: str) -> str:
    s = named_raw.strip()
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
    # Strip trailing inline citations like `[MR1897816]` from titles (preserved in notes)
    s = re.sub(r"\s*\[[^\]]+\]\s*$", "", s).strip()
    # Also strip inline citations inside parenthetical titles e.g. `Duskin [MR1897816]`
    s = re.sub(r"\s*\[(?:MR|arXiv|Lurie|HTT|HA|SAG|BGN|Stacks|Joyal|[A-Za-z]{2,}\d{2,})[^\]]*\]", "", s).strip()
    s = clean_heading_text(s)
    return s.rstrip(".").strip()


def _extract_bib_keys_from_node(node: Node) -> list[str]:
    keys: list[str] = []
    for a in node.iter_nodes():
        if a.tag == "a":
            href = a.attrs.get("href", "")
            if href.startswith("/bibliography/"):
                k = href[len("/bibliography/"):].strip()
                if k and k not in keys:
                    keys.append(k)
    return keys


def _load_meta(cache_dir: Path) -> tuple[str, str]:
    meta_path = cache_dir / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            ver = str(meta.get("version") or DEFAULT_VERSION)
            built = str(meta.get("pdf_last_modified") or DEFAULT_BUILT_AT)
            return ver, built
        except Exception:
            pass
    return DEFAULT_VERSION, DEFAULT_BUILT_AT


def convert(cache_dir: Path, include_exercises: bool, out_stream) -> None:
    bib = load_bibliography(cache_dir)
    main_articles, structurals, retired_articles, eq_to_parent = _collect_corpus(
        cache_dir, include_exercises=include_exercises
    )
    version, built_at = _load_meta(cache_dir)

    # Build unified link target table (no dangling @self links possible)
    tag_to_target: dict[str, str] = {}
    for t in main_articles:
        tag_to_target[t] = t
    for t in structurals:
        tag_to_target[t] = t
    for eq_tag, parent_tag in eq_to_parent.items():
        if parent_tag in tag_to_target:
            tag_to_target[eq_tag] = parent_tag

    retired_meta: dict[str, dict] = {}
    for aid, ra in sorted(retired_articles.items()):
        targets: list[str] = []
        for a in ra.node.iter_own_nodes():
            if a.tag == "a":
                dt = a.attrs.get("data-tag", "").strip()
                if dt and dt in main_articles and dt not in targets:
                    targets.append(dt)
        note_txt = clean_heading_text(ra.node.own_inner_text())
        if len(note_txt) > 320:
            note_txt = note_txt[:317] + "..."
        retired_meta[aid] = {
            "record": "retired",
            "old_id": aid,
            "reason": ra.retired_reason,
            "targets": targets,
            "note": note_txt,
        }

    def emit(obj: dict) -> None:
        out_stream.write(json.dumps(obj, ensure_ascii=False) + "\n")

    emit(
        {
            "record": "manifest",
            "name": "kerodon",
            "kind": "corpus",
            "version": version,
            "built_at": built_at,
            "cite_key": "kerodon",
            "bibtex": (
                "@misc{kerodon,\n"
                "  title        = {Kerodon},\n"
                "  author       = {Jacob Lurie},\n"
                "  howpublished = {\\url{https://kerodon.net}},\n"
                "  year         = {2018},\n"
                "}"
            ),
            "citation": "Jacob Lurie, Kerodon, https://kerodon.net",
            "url_template": "https://kerodon.net/tag/{id}",
            "locator_template": "Tag {id}",
        }
    )
    root_standing = (
        "An $\\infty$-category is modeled as a simplicial set satisfying the weak Kan extension "
        "condition (inner horn filling for $0 < i < n$). Ordinary categories are identified with "
        "their nerves $\\operatorname{N}_{\\bullet}(\\mathcal{C})$ where noted, and small versus "
        "large categories are distinguished via universes (see Chapter 9). Composition is written "
        "$g \\circ f$."
    )
    root_defaults = {
        "infty_category_model": "quasicategory",
        "composition_order": "right_to_left",
    }
    root_symbols = [
        {"stem": stem, "tex": tex, "typst": typst, "definition": defn}
        for (stem, tex, typst, defn) in KERODON_SYMBOLS
    ]
    emit(
        {
            "record": "scope",
            "scope_id": "root",
            "standing_assumptions": root_standing,
            "defaults": root_defaults,
            "symbols": root_symbols,
        }
    )

    # Emit dedicated subsection/section scopes for pages whose opening prose fixes standing hypotheses
    standing_re = re.compile(
        r"\b(?:throughout this (?:sub)?section|for the remainder of this (?:sub)?section|"
        r"fixed throughout|regard .* as fixed|we fix\b|let us fix\b)\b",
        re.I,
    )
    preceding_ctx_re = re.compile(
        r"\b(?:outlined|constructed|defined|described|introduced|notation)\s+above\b",
        re.I,
    )
    page_scope_ids: dict[str, str] = {}
    for st_tag in sorted(structurals.keys()):
        st = structurals[st_tag]
        if not st.opening_intro_nodes:
            continue
        raw_open_txt = re.sub(r"\s+", " ", "".join(nd.own_inner_text() for nd in st.opening_intro_nodes)).strip()
        if not standing_re.search(raw_open_txt):
            continue
        ctx_sc = RenderContext(st_tag, tag_to_target, retired_meta, bib)
        setup_md = _polish_markdown("".join(_render_node(nd, ctx_sc) for nd in st.opening_intro_nodes))
        if not setup_md:
            continue
        sid = f"sub-{st_tag}"
        page_scope_ids[st_tag] = sid
        lvl_cap = st.level.capitalize()
        hdr = f"**{lvl_cap} {st.number} ({st.title}) standing setup:**" if st.number and st.title else f"**{lvl_cap} standing setup:**"
        emit(
            {
                "record": "scope",
                "scope_id": sid,
                "standing_assumptions": f"{root_standing}\n\n{hdr} {setup_md}",
                "defaults": root_defaults,
                "symbols": root_symbols,
            }
        )

    deps_out: list[dict] = []
    links_out: list[dict] = []
    ext_refs_out: list[dict] = []
    diagram_items = 0
    proof_count = 0

    # Emit main-text articles sorted deterministically by tag
    for aid in sorted(main_articles.keys()):
        ra = main_articles[aid]
        env_disp = ENV_DISPLAY_NAMES.get(ra.env, ra.env.capitalize())
        if ra.named_raw:
            raw_t = _clean_named_title(ra.named_raw)
            title = f"{raw_t} ({env_disp} {ra.number})" if (raw_t and ra.number) else (raw_t or f"{env_disp} {ra.number or aid}")
        else:
            title = f"{env_disp} {ra.number}" if ra.number else f"{env_disp} {aid}"

        ctx_stmt = RenderContext(aid, tag_to_target, retired_meta, bib)
        # Capture citations inside `<span class="named">` before identifier is skipped
        for k in _extract_bib_keys_from_node(ra.node):
            if k not in ctx_stmt.cites_out:
                ctx_stmt.cites_out.append(k)
        stmt_md = _polish_markdown(_render_children(ra.node, ctx_stmt))
        if not stmt_md:
            stmt_md = f"{env_disp} {ra.number or aid}."

        proof_parts: list[str] = []
        all_proof_refs: list[tuple[str, str]] = []
        all_cites = list(ctx_stmt.cites_out)
        for pn in ra.proof_nodes:
            ctx_p = RenderContext(aid, tag_to_target, retired_meta, bib)
            pmd = _polish_markdown(_render_children(pn, ctx_p))
            if pmd:
                proof_parts.append(pmd)
            all_proof_refs.extend(ctx_p.refs_out)
            for k in ctx_p.cites_out:
                if k not in all_cites:
                    all_cites.append(k)
        proof_md = "\n\n".join(proof_parts).strip()
        if proof_md:
            proof_count += 1
        if "```xymatrix" in stmt_md or "```xymatrix" in proof_md:
            diagram_items += 1

        note_sections: list[str] = []
        note_refs: list[tuple[str, str]] = []
        if ra.preceding_prose_nodes and preceding_ctx_re.search(stmt_md):
            ctx_n = RenderContext(aid, tag_to_target, retired_meta, bib)
            prec_md = _polish_markdown("".join(_render_node(nd, ctx_n) for nd in ra.preceding_prose_nodes))
            if prec_md:
                note_sections.append(f"Context (preceding paragraph):\n\n{prec_md}")
                note_refs.extend(ctx_n.refs_out)
                for k in ctx_n.cites_out:
                    if k not in all_cites:
                        all_cites.append(k)
        bib_notes = _format_notes(all_cites, bib)
        if bib_notes:
            note_sections.append(bib_notes)
        notes_md = "\n\n".join(note_sections).strip()

        aliases: list[str] = []
        if ra.number:
            aliases.append(f"{env_disp} {ra.number}")
            aliases.append(ra.number)
        if ra.named_raw:
            nc = _clean_named_title(ra.named_raw)
            if nc and nc != title:
                aliases.append(nc)
        aliases.append(f"Tag {aid}")
        aliases_dedup = list(dict.fromkeys(a for a in aliases if a))

        locator = _format_locator(aid, ra.chapter_num, ra.chapter_title, ra.section_title, ra.subsection_title)
        emit(
            {
                "record": "item",
                "id": aid,
                "slug": f"{ra.env}-{ra.number}" if ra.number else aid,
                "kind": ra.env,
                "title": title,
                "statement": stmt_md,
                "proof": proof_md,
                "notes": notes_md,
                "scope_id": page_scope_ids.get(ra.page_tag, "root"),
                "locator": locator,
                "aliases": aliases_dedup,
                "state": "corpus",
                "exported": True,
            }
        )
        seen_nrefs: set[str] = set()
        for target, anchor in note_refs:
            if target != aid and target not in seen_nrefs:
                seen_nrefs.add(target)
                links_out.append(
                    {
                        "record": "link",
                        "from_id": aid,
                        "to_id": target,
                        "relation": "note_ref",
                        "anchor_text": anchor,
                    }
                )
        if ra.number:
            ext_refs_out.append(
                {
                    "record": "external_ref",
                    "item_id": aid,
                    "authority": "kerodon_number",
                    "ref_key": ra.number,
                }
            )

        seen_deps: set[str] = set()
        for target, anchor in ctx_stmt.refs_out:
            if target != aid and target not in seen_deps:
                seen_deps.add(target)
                deps_out.append({"record": "dep", "from_id": aid, "to_id": target})
                links_out.append(
                    {
                        "record": "link",
                        "from_id": aid,
                        "to_id": target,
                        "relation": "statement_ref",
                        "anchor_text": anchor,
                    }
                )
        seen_prefs: set[str] = set()
        for target, anchor in all_proof_refs:
            if target != aid and target not in seen_prefs:
                seen_prefs.add(target)
                links_out.append(
                    {
                        "record": "link",
                        "from_id": aid,
                        "to_id": target,
                        "relation": "proof_ref",
                        "anchor_text": anchor,
                    }
                )

    # Emit structural pages (exported=False so browse stays focused on results while §/Chapter links peek cleanly)
    for st_tag in sorted(structurals.keys()):
        st = structurals[st_tag]
        ctx_s = RenderContext(st_tag, tag_to_target, retired_meta, bib)
        intro_md = _polish_markdown("".join(_render_node(nd, ctx_s) for nd in st.intro_nodes))
        if not intro_md:
            lvl_cap = st.level.capitalize()
            intro_md = f"{lvl_cap} {st.number}: {st.title}." if st.number and st.title else f"{lvl_cap} {st.title or st_tag}."
        if "```xymatrix" in intro_md:
            diagram_items += 1
        notes_md = _format_notes(ctx_s.cites_out, bib)
        lvl_cap = st.level.capitalize()
        title = f"{lvl_cap} {st.number}: {st.title}" if st.number and st.title else (st.title or f"{lvl_cap} {st_tag}")
        locator = _format_locator(st_tag, st.chapter_num, st.chapter_title, st.section_title, st.subsection_title)
        emit(
            {
                "record": "item",
                "id": st_tag,
                "slug": st.html_id or st_tag,
                "kind": st.level,
                "title": title,
                "statement": intro_md,
                "proof": "",
                "notes": notes_md,
                "scope_id": "root",
                "locator": locator,
                "aliases": [x for x in (st.number, f"{lvl_cap} {st.number}" if st.number else "", st.title) if x],
                "state": "corpus",
                "exported": False,
            }
        )
        if st.number:
            ext_refs_out.append(
                {
                    "record": "external_ref",
                    "item_id": st_tag,
                    "authority": "kerodon_number",
                    "ref_key": st.number,
                }
            )
        if st.html_id:
            ext_refs_out.append(
                {
                    "record": "external_ref",
                    "item_id": st_tag,
                    "authority": "kerodon_anchor",
                    "ref_key": st.html_id,
                }
            )
        seen_s: set[str] = set()
        for target, anchor in ctx_s.refs_out:
            if target != st_tag and target not in seen_s:
                seen_s.add(target)
                links_out.append(
                    {
                        "record": "link",
                        "from_id": st_tag,
                        "to_id": target,
                        "relation": "statement_ref",
                        "anchor_text": anchor,
                    }
                )

    for eq_tag, parent_tag in sorted(eq_to_parent.items()):
        if parent_tag in main_articles or parent_tag in structurals:
            ext_refs_out.append(
                {
                    "record": "external_ref",
                    "item_id": parent_tag,
                    "authority": "kerodon_equation",
                    "ref_key": eq_tag,
                }
            )

    for rec in deps_out:
        emit(rec)
    for rec in links_out:
        emit(rec)
    for rec in ext_refs_out:
        emit(rec)
    for aid in sorted(retired_meta.keys()):
        emit(retired_meta[aid])

    print(
        f"[convert-kerodon] items={len(main_articles)} structural={len(structurals)} "
        f"proofs={proof_count} diagram_items={diagram_items} deps={len(deps_out)} "
        f"links={len(links_out)} ext_refs={len(ext_refs_out)} retired={len(retired_meta)} bib={len(bib)}",
        file=sys.stderr,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert cached Kerodon HTML pages to autocrank spool JSONL.")
    ap.add_argument("cache_dir", type=Path, help="Local cache directory (pages/*.html, bibliography.html, meta.json)")
    ap.add_argument("--fetch", action="store_true", help="Politely download missing pages into cache_dir before converting")
    ap.add_argument("--exclude-exercises", action="store_true", help="Exclude exercise environments")
    ap.add_argument("-o", "--out", type=Path, help="Output JSONL path (defaults to stdout)")
    args = ap.parse_args()

    if args.fetch:
        fetch_kerodon_cache(args.cache_dir)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as fh:
            convert(args.cache_dir, include_exercises=not args.exclude_exercises, out_stream=fh)
    else:
        convert(args.cache_dir, include_exercises=not args.exclude_exercises, out_stream=sys.stdout)


if __name__ == "__main__":
    main()
