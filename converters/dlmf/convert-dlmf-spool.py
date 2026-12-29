#!/usr/bin/env python3
"""Convert cached NIST DLMF HTML5 pages (Chapters 1-36) into autocrank's JSONL spool format.

Zero third-party dependencies (Python stdlib only). Reads a local cache produced by
polite fetching of https://dlmf.nist.gov/ (index.html, <ch>.html, pages/<ch>.<sec>.html)
so reruns are deterministic and completely offline.

Granularity (hybrid):
- Chapters (id="17", kind="entry"): overview + section directory + chapter metadata.
- Sections (id="17.6", kind="entry"): intro/caveat prose + subsection/equation directory + notes.
- Subsections (id="17.6.i", kind="entry"): subsection prose (with inline equation links and
  unnumbered defining equations like 17.1 idem) + equation/table directory + notes.
- Numbered equations (id="17.6.E1", kind="formula"): display equation + validity conditions
  (with per-row inline conditions when rows have distinct constraints) + standing section/subsection
  assumptions + sentence-split local context + sibling cross-links + errata metadata.
- Moved/removed equation tombstones (e.g. 18.39.E1, 25.11.E36): kept under their canonical IDs as
  kind="entry" with [Moved]/[Removed] tag and errata notes so links never dangle.
- Numbered tables (id="1.14.T1", kind="table"): caption + preceding condition note + GFM table
  (expanding colspan, flattening nested header tables, avoiding promoted data headers).

Usage:
    python3 convert-dlmf-spool.py /tmp/spool-build-dlmf/cache -o base.jsonl
    cat base.jsonl patches.jsonl | autocrank spool import - -o dlmf.spool --allow-overrides --strict-edges
    autocrank spool lint dlmf.spool --strict
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

VOID_TAGS = frozenset(
    {
        "area", "base", "br", "col", "embed", "hr", "img",
        "input", "link", "meta", "param", "source", "track", "wbr",
    }
)
SKIP_RAW_TAGS = frozenset({"script", "style", "noscript"})

# Zero-argument DLMF macros kept semantic in scope.symbols so users can render and adopt them
# directly via `$@` autocomplete. Macros taking arguments (\NVar, \ifrac, \Sci, \rselection,
# \lselection, \selection, \parbox, \raisebox, \cfracstyle, \mspace, \dddot, \sideset) are
# lowered inline so standalone symbol previews ($\macro) never fail KaTeX.
DLMF_SYMBOLS = [
    ("pvint", r"\mathop{\mathrm{p.v.}\!\int}", "p.v. integral", "Cauchy principal value integral (DLMF §1.14)"),
    ("qint", r"\int", "integral", "Jackson q-integral, distinguished by d_q x (DLMF §17.13)"),
    ("Residue", r"\operatorname*{Res}", "Res", "Residue operator (DLMF §1.10)"),
]

INVISIBLE_CHARS_RE = re.compile("[\u200b\u200c\u200d\u2060\u2061\u2062\u2063\u2064\ufeff\u00ad]")
NUMBERED_EQ_ID_RE = re.compile(r"^E\d+(?:_\d+)*$")
NUMBERED_TBL_ID_RE = re.compile(r"^T\d+(?:_\d+)*$")
SECTION_REF_RE = re.compile(r"^(?:\./)?(\d+\.\d+)(?:#([A-Za-z0-9._-]+))?$")
CHAPTER_REF_RE = re.compile(r"^(?:\./)?(\d+)(?:#([A-Za-z0-9._-]+))?$")
FIG_LOCAL_RE = re.compile(r"^#(F\d+(?:_\d+)*)$")
FIG_SEC_RE = re.compile(r"^(?:\./)?(\d+\.\d+)#(F\d+(?:_\d+)*)$")
MATH_ALPHA_RE = re.compile(r"[\U0001d400-\U0001d7ff]")

STANDING_SENT_RE = re.compile(
    r"(?:\*?Throughout\*?|\*?For the remainder of\*?)\s+(?:this\s+(?:sub)?section|§\s*(?:\[\[@self/[^\]]+\]\]|\d+\.\d+(?:\([ivx]+\))?))\b[^.?!]*(?:\.|$)",
    re.I,
)
STANDING_MID_SUB_RE = re.compile(
    r"[^.?!]*\bthroughout\s+this\s+(?:sub)?section\b[^.?!]*\.",
    re.I,
)
WIKILINK_RE = re.compile(r"\[\[@self/([^|\]]+)(?:\|([^\]]*))?\]\]")
BARE_CONNECTIVE_RE = re.compile(
    r"^(?:and|or|with|where|when|then|here|also|now|thus|hence|so|if|provided|for|in which|respectively|let|suppose|assume)[,.:;]?$",
    re.I,
)
TRAILING_STUB_RE = re.compile(
    r"(?:[:,;]|\b(?:and|or|with|where|when|then|here|by|that|if|set|let|suppose|assume|define|take|put|becomes|yields|gives|is|are|have|satisfies|namely|to|of|for|from|in|as|into|write|denote|equal to|defined by|given by|such that|form))\s*$",
    re.I,
)
INCOMPLETE_COMMA_END_RE = re.compile(
    r",\s*(?:and|or|with|where|when|then|if|let|that|such that|which|while|since|so|for|by|to|in|of|as)?\s*$",
    re.I,
)
FORWARD_INTRO_RE = re.compile(
    r"^(?:The following|In the next|For the next|For each\b.*,\s*(?:set|let|define)|"
    r"Again,\s*with|Further properties|More generally,\s*for|When\b.*,\s*we have|"
    r"Insertion of\b.*yields|Substituting\b.*gives)\b",
    re.I,
)
SHARED_LEAD_RE = re.compile(
    r"^(?:For|With|Again,\s*with|Assuming|Suppose|Let|Taking|When|If|Provided|Given|In\s+(?:\(\[\[@self/|this))\b",
    re.I,
)
STOPWORD_KW_PREFIX_RE = re.compile(r"^(?:of|in|for|to|by|with|on|at|from|as|the|a|an)\s+", re.I)
ABBREV_END_RE = re.compile(
    r"(?:\b(?:e\.g|i\.e|cf|etc|pp|p|vs|fig|figs|eq|eqs|sec|ch|no|vol|approx|resp|st|dr|prof|mr|mrs|al)|(?:^|\s)[A-Z])\.$",
    re.I,
)
UNIC_SUB_MAP = str.maketrans(
    "0123456789+-=()aehijklmnoprstuvx",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ",
)
UNIC_SUP_MAP = str.maketrans(
    "0123456789+-=()ni",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ",
)


@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    children: list[Node | str] = field(default_factory=list)

    def classes(self) -> set[str]:
        cls = self.attrs.get("class", "")
        return set(cls.split()) if cls else set()

    def has_class(self, name: str) -> bool:
        return name in self.classes()

    def attr(self, name: str, default: str = "") -> str:
        return self.attrs.get(name, default)

    def iter_elements(self):
        yield self
        for ch in self.children:
            if isinstance(ch, Node):
                yield from ch.iter_elements()

    def find_first(self, *, tag: str | None = None, cls: str | None = None, node_id: str | None = None) -> Node | None:
        for el in self.iter_elements():
            if tag is not None and el.tag != tag:
                continue
            if cls is not None and not el.has_class(cls):
                continue
            if node_id is not None and el.attr("id") != node_id:
                continue
            return el
        return None

    def find_all(self, *, tag: str | None = None, cls: str | None = None) -> list[Node]:
        out: list[Node] = []
        for el in self.iter_elements():
            if tag is not None and el.tag != tag:
                continue
            if cls is not None and not el.has_class(cls):
                continue
            out.append(el)
        return out

    def direct_children(self, *, tag: str | None = None, cls: str | None = None) -> list[Node]:
        out: list[Node] = []
        for ch in self.children:
            if not isinstance(ch, Node):
                continue
            if tag is not None and ch.tag != tag:
                continue
            if cls is not None and not ch.has_class(cls):
                continue
            out.append(ch)
        return out


class DOMBuilder(HTMLParser):
    """Minimal HTML5 tree builder that captures <math alttext="..."> directly as leaf nodes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("document", {})
        self.stack: list[Node] = [self.root]
        self.skip_depth = 0
        self.math_depth = 0
        self.math_fallback_buf: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if self.math_depth > 0:
            self.math_depth += 1
            return
        if self.skip_depth > 0:
            if t in SKIP_RAW_TAGS:
                self.skip_depth += 1
            return
        if t in SKIP_RAW_TAGS:
            self.skip_depth = 1
            return
        adict = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if t == "math":
            node = Node("math", adict)
            self.stack[-1].children.append(node)
            self.math_depth = 1
            if "alttext" not in adict:
                self.math_fallback_buf = []
                self.stack.append(node)
            else:
                self.math_fallback_buf = None
            return
        node = Node(t, adict)
        self.stack[-1].children.append(node)
        if t not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if self.math_depth > 0 or self.skip_depth > 0 or t in SKIP_RAW_TAGS:
            return
        adict = {k.lower(): (v if v is not None else "") for k, v in attrs}
        self.stack[-1].children.append(Node(t, adict))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self.math_depth > 0:
            self.math_depth -= 1
            if self.math_depth == 0 and self.math_fallback_buf is not None:
                node = self.stack.pop()
                node.children.append("".join(self.math_fallback_buf))
                self.math_fallback_buf = None
            return
        if self.skip_depth > 0:
            if t in SKIP_RAW_TAGS:
                self.skip_depth -= 1
            return
        if t in VOID_TAGS:
            return
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.math_depth > 0:
            if self.math_fallback_buf is not None:
                self.math_fallback_buf.append(data)
            return
        if data:
            self.stack[-1].children.append(data)


def parse_html(raw: str) -> Node:
    b = DOMBuilder()
    b.feed(raw)
    b.close()
    return b.root


def normalize_plain_unicode(text: str) -> str:
    s = INVISIBLE_CHARS_RE.sub("", text)
    if MATH_ALPHA_RE.search(s):
        s = MATH_ALPHA_RE.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), s)
    s = s.replace("\u00a0", " ").replace("\u2009", " ").replace("\u2002", " ").replace("\u2003", " ").replace("\u200a", " ")
    return s


def collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def strip_tex_line_comments(tex: str) -> str:
    out: list[str] = []
    i = 0
    n = len(tex)
    while i < n:
        ch = tex[i]
        if ch == "\\" and i + 1 < n:
            out.append(tex[i : i + 2])
            i += 2
            continue
        if ch == "%":
            j = i + 1
            while j < n and tex[j] != "\n":
                j += 1
            if j < n and tex[j] == "\n":
                j += 1
                while j < n and tex[j] in " \t":
                    j += 1
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def find_balanced_brace(s: str, open_idx: int) -> int | None:
    if open_idx >= len(s) or s[open_idx] != "{":
        return None
    depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def skip_ws_and_opt(s: str, i: int) -> int:
    n = len(s)
    while i < n and s[i].isspace():
        i += 1
    if i < n and s[i] == "[":
        depth = 0
        j = i
        while j < n:
            if s[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if s[j] == "[":
                depth += 1
            elif s[j] == "]":
                depth -= 1
                if depth == 0:
                    j += 1
                    while j < n and s[j].isspace():
                        j += 1
                    return j
            j += 1
    return i


def rewrite_cmd_args(
    s: str,
    cmd: str,
    nargs: int,
    fn,
    *,
    allow_opt: bool = False,
    preserve_cs_space: bool = False,
) -> str:
    """Replace occurrences of `\\cmd` taking `nargs` braced arguments using `fn(*args)`."""
    needle = "\\" + cmd
    if needle not in s:
        return s
    nlen = len(needle)
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        pos = s.find(needle, i)
        if pos == -1:
            out.append(s[i:])
            break
        bs = 0
        k = pos - 1
        while k >= 0 and s[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 1:
            out.append(s[i : pos + nlen])
            i = pos + nlen
            continue
        after = pos + nlen
        if after < n and s[after].isalpha():
            out.append(s[i:after])
            i = after
            continue
        j = skip_ws_and_opt(s, after) if allow_opt else after
        args: list[str] = []
        ok = True
        for _ in range(nargs):
            while j < n and s[j].isspace():
                j += 1
            if j >= n or s[j] != "{":
                ok = False
                break
            end_b = find_balanced_brace(s, j)
            if end_b is None:
                ok = False
                break
            args.append(s[j + 1 : end_b])
            j = end_b + 1
        if not ok:
            out.append(s[i:after])
            i = after
            continue
        out.append(s[i:pos])
        repl = fn(*args)
        if (
            preserve_cs_space
            and repl
            and repl[0].isascii()
            and repl[0].isalpha()
            and pos > 0
            and s[pos - 1].isascii()
            and s[pos - 1].isalpha()
        ):
            p = pos - 1
            while p >= 0 and s[p].isascii() and s[p].isalpha():
                p -= 1
            if p >= 0 and s[p] == "\\":
                cbs = 0
                q = p - 1
                while q >= 0 and s[q] == "\\":
                    cbs += 1
                    q -= 1
                if cbs % 2 == 0:
                    repl = " " + repl
        out.append(repl)
        i = j
    return "".join(out)


def split_text_with_inline_math(raw_text: str, cmd_name: str = "text") -> str:
    """Convert `\\mbox{foo $x$ bar}` into `\\text{foo }x\\text{ bar}` so no nested `$` breaks spool lint."""
    if "$" not in raw_text:
        return f"\\{cmd_name}{{{raw_text}}}"
    parts: list[str] = []
    i = 0
    n = len(raw_text)
    while i < n:
        pos = raw_text.find("$", i)
        if pos == -1:
            tail = raw_text[i:]
            if tail:
                parts.append(f"\\{cmd_name}{{{tail}}}")
            break
        if pos > 0 and raw_text[pos - 1] == "\\":
            parts.append(f"\\{cmd_name}{{{raw_text[i : pos + 1]}}}")
            i = pos + 1
            continue
        lead = raw_text[i:pos]
        if lead:
            parts.append(f"\\{cmd_name}{{{lead}}}")
        end = raw_text.find("$", pos + 1)
        while end != -1 and raw_text[end - 1] == "\\":
            end = raw_text.find("$", end + 1)
        if end == -1:
            parts.append(f"\\{cmd_name}{{{raw_text[pos + 1 :]}}}")
            break
        inner_math = raw_text[pos + 1 : end].strip()
        if inner_math:
            parts.append(inner_math)
        i = end + 1
    return "".join(parts) if parts else ""


def modernize_legacy_font_cmds(tex: str) -> str:
    mapping = {"rm": "mathrm", "cal": "mathcal", "sf": "mathsf", "bf": "mathbf", "it": "mathit"}
    tex = rewrite_cmd_args(tex, "it", 1, lambda a: rf"\mathit{{{a}}}")
    out: list[str] = []
    i = 0
    n = len(tex)
    pat = re.compile(r"\{\\(rm|cal|sf|bf|it)(?![A-Za-z])\s*")
    while i < n:
        m = pat.search(tex, i)
        if not m:
            out.append(tex[i:])
            break
        out.append(tex[i : m.start()])
        end_b = find_balanced_brace(tex, m.start())
        if end_b is None:
            out.append(tex[m.start() : m.end()])
            i = m.end()
            continue
        inner = tex[m.end() : end_b].strip()
        if inner.startswith("{") and find_balanced_brace(inner, 0) == len(inner) - 1:
            inner = inner[1:-1].strip()
        inner = modernize_legacy_font_cmds(inner)
        # Keep outer braces so accents like `\widetilde{\cal{A}}` stay valid KaTeX.
        out.append(rf"{{\{mapping[m.group(1)]}{{{inner}}}}}")
        i = end_b + 1
    return "".join(out)


def has_top_level_rowbreak(tex: str) -> bool:
    depth = 0
    i = 0
    n = len(tex)
    while i < n:
        if tex.startswith(r"\begin{", i):
            depth += 1
            i += 7
            continue
        if tex.startswith(r"\end{", i):
            if depth > 0:
                depth -= 1
            i += 5
            continue
        if tex[i : i + 2] == r"\\":
            if depth == 0:
                return True
            i += 2
            continue
        if tex[i] == "\\" and i + 1 < n:
            i += 2
            continue
        i += 1
    return False


def unwrap_outer_braces_in_aligned(tex: str) -> str:
    if not has_top_level_rowbreak(tex):
        return tex
    lines: list[str] = []
    cur: list[str] = []
    brace = 0
    env = 0
    i = 0
    n = len(tex)
    while i < n:
        if tex.startswith(r"\begin{", i):
            env += 1
            cur.append(r"\begin{")
            i += 7
            continue
        if tex.startswith(r"\end{", i):
            if env > 0:
                env -= 1
            cur.append(r"\end{")
            i += 5
            continue
        if brace == 0 and env == 0 and tex[i : i + 2] == r"\\":
            lines.append("".join(cur).strip())
            cur = []
            i += 2
            continue
        if tex[i] == "\\" and i + 1 < n:
            cur.append(tex[i : i + 2])
            i += 2
            continue
        if tex[i] == "{":
            brace += 1
        elif tex[i] == "}" and brace > 0:
            brace -= 1
        cur.append(tex[i])
        i += 1
    lines.append("".join(cur).strip())
    if len(lines) <= 1:
        return tex
    cleaned = []
    for ln in lines:
        ln_s = ln.strip()
        if ln_s.startswith("{") and find_balanced_brace(ln_s, 0) == len(ln_s) - 1:
            ln_s = ln_s[1:-1].strip()
        cleaned.append(ln_s)
    return r" \\ ".join(cleaned)


TALL_MATH_RE = re.compile(
    r"\\(?:frac|tfrac|dfrac|cfrac|sum|prod|int|oint|iint|iiint|pvint|qint|atop|genfrac|begin|binom|dbinom|tbinom|sqrt|middle|over|choose|big|Big|bigg|Bigg|overbrace|underbrace|overset|underset|stackrel)\b"
)


def simplify_trivial_left_right(tex: str) -> str:
    """Replace redundant `\\left(...\\right)` around flat single-line arguments (like `\\Gamma\\left(z\\right)`
    and `F\\left(a,b;c;z\\right)`) with plain `(...)` for cleaner KaTeX typography and search previews."""
    if r"\left(" not in tex:
        return tex
    out: list[str] = []
    i = 0
    n = len(tex)
    while i < n:
        pos = tex.find(r"\left(", i)
        if pos == -1:
            out.append(tex[i:])
            break
        # Find matching \right at depth 0
        j = pos + 6
        depth = 1
        end_pos = -1
        while j < n:
            if tex.startswith(r"\left", j) and (j + 5 >= n or not tex[j + 5].isalpha()):
                depth += 1
                j += 5
                continue
            if tex.startswith(r"\right", j) and (j + 6 >= n or not tex[j + 6].isalpha()):
                depth -= 1
                if depth == 0:
                    end_pos = j
                    break
                j += 6
                continue
            if tex[j] == "\\" and j + 1 < n:
                j += 2
                continue
            j += 1
        if end_pos != -1 and end_pos + 6 < n and tex[end_pos + 6] == ")":
            inner = tex[pos + 6 : end_pos]
            if not TALL_MATH_RE.search(inner) and r"\left" not in inner and r"\right" not in inner and "/" not in inner:
                out.append(tex[i:pos])
                out.append("(" + inner + ")")
                i = end_pos + 7
                continue
        out.append(tex[i : pos + 6])
        i = pos + 6
    return "".join(out)


def clean_tex_math(raw_alt: str, *, is_display: bool = False) -> str:
    """Clean LaTeXML/DLMF alttext LaTeX into standard KaTeX v0.16.11 compatible TeX."""
    s = strip_tex_line_comments(raw_alt)
    s = INVISIBLE_CHARS_RE.sub("", s)
    s = s.replace("\u00a0", " ")

    for _ in range(4):
        ns = rewrite_cmd_args(s, "NVar", 1, lambda a: a, preserve_cs_space=True)
        if ns == s:
            break
        s = ns

    for _ in range(4):
        ns = rewrite_cmd_args(s, "ifrac", 2, lambda a, b: rf"\tfrac{{{a}}}{{{b}}}")
        if ns == s:
            break
        s = ns

    s = rewrite_cmd_args(s, "Sci", 2, lambda m, e: rf"{m}\times 10^{{{e}}}")

    if r"\*" in s:
        s = re.sub(r"(\\[A-Za-z]+)\\\*(?=[A-Za-z])", r"\1 ", s)
        s = s.replace(r"\*", "")

    s = rewrite_cmd_args(s, "cfracstyle", 1, lambda _: "")
    s = rewrite_cmd_args(s, "raisebox", 2, lambda _len, body: body.strip().strip("$"), allow_opt=True)
    s = rewrite_cmd_args(s, "parbox", 2, lambda _w, body: split_text_with_inline_math(body.strip(), "text"), allow_opt=True)
    s = rewrite_cmd_args(s, "mspace", 1, lambda dim: rf"\mkern {dim.strip()}")

    if r"\begin{array}[" in s:
        s = re.sub(r"\\begin\{array\}\[[^\]]*\]", r"\\begin{array}", s)

    s = rewrite_cmd_args(s, "rselection", 1, lambda a: rf"\begin{{rcases}}{a.strip()}\end{{rcases}}")
    s = rewrite_cmd_args(s, "lselection", 1, lambda a: rf"\begin{{cases}}{a.strip()}\end{{cases}}")
    s = rewrite_cmd_args(s, "selection", 1, lambda a: rf"\begin{{Bmatrix}}{a.strip()}\end{{Bmatrix}}")
    s = rewrite_cmd_args(s, "dddot", 1, lambda a: rf"\overset{{\mkern1mu\cdots}}{{{a}}}")
    s = rewrite_cmd_args(
        s,
        "sideset",
        3,
        lambda _l, r, op: (
            rf"\mathop{{{{{op.strip()}}}'}}"
            if "prime" in r and r.count("prime") == 1
            else (rf"\mathop{{{{{op.strip()}}}''}}" if "prime" in r and r.count("prime") >= 2 else f"{op.strip()}{r}")
        ),
    )

    s = modernize_legacy_font_cmds(s)

    for txt_cmd in ("mbox", "hbox", "text", "textrm", "textit", "textbf"):
        if "$" in s and f"\\{txt_cmd}" in s:
            s = rewrite_cmd_args(
                s,
                txt_cmd,
                1,
                lambda a, _c=txt_cmd: split_text_with_inline_math(
                    a, "textit" if _c == "textit" else ("textbf" if _c == "textbf" else "text")
                ),
            )

    s = re.sub(r"\\(?:mbox|hbox)(?![A-Za-z])", r"\\text", s)
    s = re.sub(r"(\\(?:mskip|mkern)\s*-?[\d.]+mu)(?=[A-Za-z])", r"\1 ", s)
    s = simplify_trivial_left_right(s)
    s = re.sub(r"([_^])([^\x00-\x7f])", r"\1{\2}", s)
    s = re.sub(r"[ \t]*\n[ \t]*", " ", s).strip()

    if is_display and has_top_level_rowbreak(s):
        body = unwrap_outer_braces_in_aligned(s)
        env = "aligned" if "&" in body else "gathered"
        s = rf"\begin{{{env}}} {body} \end{{{env}}}"
    if not is_display and has_top_level_rowbreak(s):
        s = s.replace(r"\\", " ")
    if "$" in s:
        s = re.sub(r"(?<!\\)\$", r"\$", s)
    return re.sub(r"  +", " ", s).strip()


def math_to_plain_text(raw_alt: str) -> str:
    """Convert small math snippets inside titles/locators into clean Markdown-safe Unicode."""
    s = strip_tex_line_comments(raw_alt)
    for _ in range(3):
        ns = rewrite_cmd_args(s, "NVar", 1, lambda a: a, preserve_cs_space=True)
        if ns == s:
            break
        s = ns
    for _ in range(3):
        ns = rewrite_cmd_args(s, "ifrac", 2, lambda a, b: f"{a}/{b}")
        ns = rewrite_cmd_args(ns, "tfrac", 2, lambda a, b: f"({a}/{b})")
        ns = rewrite_cmd_args(ns, "dfrac", 2, lambda a, b: f"({a}/{b})")
        ns = rewrite_cmd_args(ns, "frac", 2, lambda a, b: f"({a}/{b})")
        if ns == s:
            break
        s = ns
    for _ in range(2):
        ns = rewrite_cmd_args(s, "sqrt", 1, lambda a: f"√({a})" if len(a.strip()) > 1 else f"√{a.strip()}")
        if ns == s:
            break
        s = ns
    s = rewrite_cmd_args(s, "operatorname", 1, lambda a: a)
    s = rewrite_cmd_args(s, "operatorname*", 1, lambda a: a)
    for cmd in ("mathrm", "mathbf", "mathit", "mathcal", "mathbb", "mathfrak", "mathscr", "mathsf", "text", "textrm"):
        for _ in range(2):
            ns = rewrite_cmd_args(s, cmd, 1, lambda a: a)
            if ns == s:
                break
            s = ns
    s = s.replace(r"\left", "").replace(r"\right", "").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    s = s.replace(r"\displaystyle", "").replace(r"\textstyle", "")
    greek_map = {
        r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ", r"\epsilon": "ε",
        r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η", r"\theta": "θ", r"\vartheta": "ϑ",
        r"\iota": "ι", r"\kappa": "κ", r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν",
        r"\xi": "ξ", r"\pi": "π", r"\rho": "ρ", r"\sigma": "σ", r"\tau": "τ",
        r"\upsilon": "υ", r"\phi": "ϕ", r"\varphi": "φ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
        r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ", r"\Xi": "Ξ",
        r"\Pi": "Π", r"\Sigma": "Σ", r"\Upsilon": "Υ", r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
        r"\infty": "∞", r"\pm": "±", r"\mp": "∓", r"\times": "×", r"\cdot": "·",
        r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥", r"\neq": "≠", r"\ne": "≠",
        r"\approx": "≈", r"\sim": "∼", r"\equiv": "≡",
        r"\longrightarrow": "→", r"\longleftarrow": "←", r"\Longrightarrow": "⇒",
        r"\longleftrightarrow": "↔", r"\leftrightarrow": "↔", r"\mapsto": "↦",
        r"\to": "→", r"\rightarrow": "→", r"\leftarrow": "←",
        r"\partial": "∂", r"\nabla": "∇", r"\prime": "′", r"\ell": "ℓ", r"\hbar": "ℏ",
        r"\dots": "…", r"\ldots": "…", r"\cdots": "⋯",
        r"\sum": "∑", r"\prod": "∏", r"\int": "∫",
    }
    for k, v in greek_map.items():
        s = re.sub(re.escape(k) + r"(?![A-Za-z])", v, s)

    def _to_sub(val: str) -> str:
        clean = val.replace("{", "").replace("}", "").replace(" ", "")
        if clean and all(c in "0123456789+-=()aehijklmnoprstuvx" for c in clean):
            return clean.translate(UNIC_SUB_MAP)
        return clean

    def _to_sup(val: str) -> str:
        clean = val.replace("{", "").replace("}", "").replace(" ", "")
        if clean and all(c in "0123456789+-=()ni" for c in clean):
            return clean.translate(UNIC_SUP_MAP)
        return f"^{clean}" if clean else ""

    s = re.sub(r"_\{([^{}]+)\}", lambda m: _to_sub(m.group(1)), s)
    s = re.sub(r"_([A-Za-z0-9])", lambda m: _to_sub(m.group(1)), s)
    s = re.sub(r"\^\{([^{}]+)\}", lambda m: _to_sup(m.group(1)), s)
    s = re.sub(r"\^([A-Za-z0-9])", lambda m: _to_sup(m.group(1)), s)
    s = s.replace("{", "").replace("}", "").replace("\\", "").replace("_", "")
    s = re.sub(r"\((\d+/\d+)\)", r"\1", s)
    return collapse_ws(normalize_plain_unicode(s))


def is_hidden_phantom(node: Node) -> bool:
    if node.has_class("ltx_phantom"):
        return True
    style = node.attr("style")
    if style and "visibility:hidden" in style.replace(" ", "").lower():
        return True
    return False


def node_to_plain_text(node: Node | str) -> str:
    if isinstance(node, str):
        return normalize_plain_unicode(node)
    if is_hidden_phantom(node):
        return ""
    if node.tag == "math":
        alt = node.attr("alttext")
        if alt:
            return math_to_plain_text(alt)
        return normalize_plain_unicode("".join(str(c) for c in node.children if isinstance(c, str)))
    if node.has_class("ltx_info") or node.has_class("ltx_tag_section") or node.has_class("ltx_tag_subsection"):
        return ""
    if node.tag == "br":
        return " "
    return collapse_ws("".join(node_to_plain_text(ch) for ch in node.children))


def resolve_dlmf_href(
    href: str,
    current_sec: str,
    anchor_to_item: dict[tuple[str, str], str],
    valid_ids: set[str],
) -> str | None:
    if not href:
        return None
    if href.startswith(("./bib/", "./errata/", "./help/", "./about/", "./not/", "./front/", "./software/", "./idx/", "./lof/", "./lot/", "./search/", "http://", "https://", "mailto:", "/cdn-cgi/")):
        return None
    if href.startswith("#"):
        anchor = href[1:]
        if not anchor or anchor == "info" or anchor.endswith(".info"):
            return current_sec if current_sec in valid_ids else None
        hit = anchor_to_item.get((current_sec, anchor))
        if hit and hit in valid_ids:
            return hit
        cand = f"{current_sec}.{anchor}"
        if cand in valid_ids:
            return cand
        return current_sec if current_sec in valid_ids else None
    m_sec = SECTION_REF_RE.match(href)
    if m_sec:
        sec_id, anchor = m_sec.group(1), m_sec.group(2)
        if anchor:
            if anchor == "info" or anchor.endswith(".info"):
                return sec_id if sec_id in valid_ids else None
            hit = anchor_to_item.get((sec_id, anchor))
            if hit and hit in valid_ids:
                return hit
            cand = f"{sec_id}.{anchor}"
            if cand in valid_ids:
                return cand
        return sec_id if sec_id in valid_ids else None
    m_ch = CHAPTER_REF_RE.match(href)
    if m_ch:
        ch_id = m_ch.group(1)
        return ch_id if ch_id in valid_ids else None
    return None


def clean_prose_md(s: str) -> str:
    s = s.replace("\r\n", "\n")
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r" +([,.;:])(?![A-Za-z0-9])", r"\1", s)
    s = re.sub(r"\$\s+([’']s\b)", r"$\1", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    return s.strip()


def split_sentences_md(text: str) -> list[str]:
    """Split Markdown prose into sentences without splitting inside `$...$`, `$$...$$`, `[[...]]`, or abbreviations."""
    s = text.strip()
    if not s:
        return []
    sents: list[str] = []
    start = 0
    i = 0
    n = len(s)
    math_delim = 0  # 0 = prose, 1 = inline $...$, 2 = display $$...$$
    wiki_d = 0
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "$":
            is_dbl = i + 1 < n and s[i + 1] == "$"
            if math_delim == 0:
                math_delim = 2 if is_dbl else 1
                i += math_delim
                continue
            if math_delim == 2 and is_dbl:
                math_delim = 0
                i += 2
                continue
            if math_delim == 1:
                math_delim = 0
                i += 1
                continue
        if math_delim == 0:
            if s[i : i + 2] == "[[":
                wiki_d += 1
                i += 2
                continue
            if s[i : i + 2] == "]]" and wiki_d > 0:
                wiki_d -= 1
                i += 2
                continue
            if wiki_d == 0 and ch in ".?!" and i + 1 < n and s[i + 1].isspace():
                frag = s[start : i + 1].strip()
                if ch == "." and ABBREV_END_RE.search(frag):
                    i += 1
                    continue
                j = i + 1
                while j < n and s[j].isspace():
                    j += 1
                if j < n and (s[j].isupper() or s[j] in "$(\"[‘“*"):
                    if frag:
                        sents.append(frag)
                    start = j
                    i = j
                    continue
        i += 1
    tail = s[start:].strip()
    if tail:
        sents.append(tail)
    return sents


def ends_complete_sentence(s: str) -> bool:
    st = s.strip()
    if not st:
        return False
    if st.endswith((":", ",", ";", "=", "–", "—")):
        return False
    if st[-1] in ".?!":
        return not bool(ABBREV_END_RE.search(st))
    return False


def split_inter_eq_prose(md_text: str) -> tuple[str, str]:
    """Split prose sitting between two equations into (trail_for_prev, lead_for_next)."""
    sents = split_sentences_md(md_text)
    if not sents:
        return "", ""
    trail: list[str] = []
    lead: list[str] = []
    # Walk from end to peel off incomplete lead-in sentences and explicit forward-intros for next eq
    cut = len(sents)
    while cut > 0:
        cand = sents[cut - 1].strip()
        if BARE_CONNECTIVE_RE.match(cand):
            lead.insert(0, cand)
            cut -= 1
            continue
        if not ends_complete_sentence(cand) or cand.endswith(":") or TRAILING_STUB_RE.search(cand):
            lead.insert(0, cand)
            cut -= 1
            continue
        if cut == len(sents) and FORWARD_INTRO_RE.search(cand):
            lead.insert(0, cand)
            cut -= 1
            continue
        break
    trail = sents[:cut]
    # Also peel any single trailing sentence starting with `For each ...,` / `Insertion of ...` if there's an earlier complete sentence
    return clean_prose_md(" ".join(trail)), clean_prose_md(" ".join(lead))


def clean_condition_line(raw: str) -> str:
    s = collapse_ws(raw)
    s = re.sub(r"[,;]+$", "", s).strip()
    return s


def inline_constraint_to_tex(sp: Node) -> str:
    """Convert an `<span class="ltx_constraint">` into KaTeX-safe text with no `$` inside."""
    parts: list[str] = []
    for ch in sp.children:
        if isinstance(ch, str):
            txt = normalize_plain_unicode(ch).strip()
            txt = re.sub(r"[,;.]+$", "", txt).strip()
            if txt:
                parts.append(rf"\text{{{txt}}}")
        elif isinstance(ch, Node) and ch.tag == "math":
            alt = ch.attr("alttext")
            if alt:
                parts.append(clean_tex_math(alt, is_display=False))
        elif isinstance(ch, Node):
            sub = inline_constraint_to_tex(ch)
            if sub:
                parts.append(sub)
    return r"\ ".join(p for p in parts if p).strip()


def extract_equation_rows_tex_and_constraints(
    tr_nodes: list[Node],
    renderer: Renderer,
) -> tuple[str, list[str]]:
    """Extract KaTeX display math and constraints, inlining per-row constraints when distinct (e.g. 30.1.E2)."""
    events: list[tuple[str, object]] = []
    for tr in tr_nodes:
        if tr.find_first(cls="ltx_info") is not None:
            continue
        c_spans = tr.find_all(tag="span", cls="ltx_constraint")
        cells_tex: list[str] = []
        for td in tr.direct_children(tag="td"):
            tcls = td.classes()
            if "ltx_eqn_eqno" in tcls or "ltx_eqn_center_padleft" in tcls or "ltx_eqn_center_padright" in tcls:
                continue
            if td.find_first(cls="ltx_constraint") is not None:
                continue
            math_nodes = td.find_all(tag="math")
            if math_nodes:
                parts = []
                for mn in math_nodes:
                    alt = mn.attr("alttext")
                    if alt:
                        parts.append(clean_tex_math(alt, is_display=False))
                joined = " ".join(p for p in parts if p).strip()
                if joined:
                    cells_tex.append(joined)
        if cells_tex:
            events.append(("math", cells_tex))
        if c_spans:
            events.append(("constraint", c_spans))

    math_events = [e for e in events if e[0] == "math"]
    cons_events = [e for e in events if e[0] == "constraint"]

    # Inline per-row constraints when multiple math rows each have their own constraint row (prevents contradiction)
    inline_per_row = (
        len(math_events) >= 2
        and len(cons_events) >= 2
        and len(cons_events) == len(math_events)
        and all(events[2 * k][0] == "math" and events[2 * k + 1][0] == "constraint" for k in range(len(math_events)))
    )

    row_lines: list[str] = []
    use_aligned = False
    constraints: list[str] = []

    if inline_per_row:
        use_aligned = True
        for k in range(len(math_events)):
            cells_tex: list[str] = events[2 * k][1]  # type: ignore[assignment]
            c_spans: list[Node] = events[2 * k + 1][1]  # type: ignore[assignment]
            c_tex = r",\ ".join(inline_constraint_to_tex(sp) for sp in c_spans if inline_constraint_to_tex(sp))
            if len(cells_tex) == 1:
                row = f"{re.sub(r'\\displaystyle\s*', '', cells_tex[0]).strip()}"
            else:
                lhs = re.sub(r"\\displaystyle\s*", "", cells_tex[0]).strip()
                rhs = " & ".join(re.sub(r"\\displaystyle\s*", "", c).strip() for c in cells_tex[1:])
                row = f"{lhs} & {rhs}"
            if c_tex:
                row += rf" && \quad ({c_tex})"
            row_lines.append(row)
        return r"\begin{aligned} " + r" \\ ".join(row_lines) + r" \end{aligned}", []

    for kind, payload in events:
        if kind == "math":
            cells_tex = payload  # type: ignore[assignment]
            if len(cells_tex) == 1:
                row_lines.append(cells_tex[0])
            elif len(cells_tex) == 2:
                use_aligned = True
                row_lines.append(f"{cells_tex[0]} & {cells_tex[1]}")
            else:
                use_aligned = True
                row_lines.append(" & ".join(cells_tex))
        else:
            for sp in payload:  # type: ignore[assignment]
                txt = clean_prose_md(collapse_ws(renderer.render_children(sp)))
                if txt and txt not in constraints:
                    constraints.append(txt)

    if not row_lines:
        return "", constraints
    if len(row_lines) == 1 and not use_aligned:
        return clean_tex_math(row_lines[0], is_display=True), constraints
    cleaned_rows = [re.sub(r"\\displaystyle\s*", "", ln).strip() for ln in row_lines]
    if len(cleaned_rows) == 1 and "&" in cleaned_rows[0]:
        return cleaned_rows[0].replace(" & ", " ").strip(), constraints
    if any("&" in r for r in cleaned_rows):
        return r"\begin{aligned} " + r" \\ ".join(cleaned_rows) + r" \end{aligned}", constraints
    return r"\begin{gathered} " + r" \\ ".join(cleaned_rows) + r" \end{gathered}", constraints


def extract_equation_rows_tex(tr_nodes: list[Node]) -> str:
    """Fast math-only check helper (does not record links)."""
    dummy = Renderer("", {}, set(), record_refs=False)
    tex, _ = extract_equation_rows_tex_and_constraints(tr_nodes, dummy)
    return tex


def extract_eq_num_from_trs(tr_nodes: list[Node]) -> str:
    for tr in tr_nodes:
        tag_el = tr.find_first(tag="span", cls="ltx_tag_equation")
        if tag_el is None:
            tag_el = tr.find_first(tag="span", cls="ltx_tag_equationgroup")
        if tag_el is not None:
            return collapse_ws(node_to_plain_text(tag_el)).strip("()")
    return ""


class Renderer:
    """Converts DLMF DOM subtrees into Markdown + KaTeX + [[@self/<id>|label]] links."""

    def __init__(
        self,
        current_sec: str,
        anchor_to_item: dict[tuple[str, str], str],
        valid_ids: set[str],
        refs_out: list[tuple[str, str]] | None = None,
        *,
        record_refs: bool = True,
        inline_eq_links: bool = False,
        self_item_id: str | None = None,
    ) -> None:
        self.current_sec = current_sec
        self.anchor_to_item = anchor_to_item
        self.valid_ids = valid_ids
        self.refs_out = refs_out
        self.record_refs = record_refs
        self.inline_eq_links = inline_eq_links
        self.self_item_id = self_item_id

    def render_children(self, node: Node, *, in_table_cell: bool = False) -> str:
        parts: list[str] = []
        for ch in node.children:
            piece = self.render(ch, in_table_cell=in_table_cell)
            if not piece:
                continue
            # Prevent adjacent inline <math> spans from fusing into a `$$` seam (e.g. 22.13.T1)
            if (
                parts
                and parts[-1].endswith("$")
                and not parts[-1].endswith("$$")
                and piece.startswith("$")
                and not piece.startswith("$$")
            ):
                parts.append(" ")
            parts.append(piece)
        return "".join(parts)

    def render(self, node: Node | str, *, in_table_cell: bool = False) -> str:
        if isinstance(node, str):
            s = normalize_plain_unicode(node)
            if "$" in s:
                s = s.replace("$", r"\$")
            if in_table_cell:
                s = s.replace("|", r"\|").replace("\n", " ")
            return s
        tag = node.tag
        cls = node.classes()
        if "ltx_info" in cls or "ltx_toclist" in cls or is_hidden_phantom(node):
            return ""
        if tag == "math":
            alt = node.attr("alttext")
            if not alt:
                return normalize_plain_unicode("".join(str(c) for c in node.children if isinstance(c, str)))
            cleaned = clean_tex_math(alt, is_display=False)
            if not cleaned:
                return ""
            if in_table_cell:
                cleaned = cleaned.replace("|", r"\vert ").replace("\n", " ")
            return f"${cleaned}$"
        if tag == "a":
            href = node.attr("href")
            inner = collapse_ws(self.render_children(node, in_table_cell=in_table_cell))
            if not inner:
                return ""
            m_fl = FIG_LOCAL_RE.match(href)
            if m_fl:
                return f"[{inner.replace('[', '(').replace(']', ')')}](https://dlmf.nist.gov/{self.current_sec}.{m_fl.group(1)})"
            m_fs = FIG_SEC_RE.match(href)
            if m_fs:
                return f"[{inner.replace('[', '(').replace(']', ')')}](https://dlmf.nist.gov/{m_fs.group(1)}.{m_fs.group(2)})"
            target = resolve_dlmf_href(href, self.current_sec, self.anchor_to_item, self.valid_ids)
            if target and "ltx_ref" in cls and not href.startswith("./bib/"):
                if self.self_item_id and target == self.self_item_id:
                    return inner
                safe_lbl = inner.replace("[[", "").replace("]]", "").replace("|", "/")
                if self.record_refs and self.refs_out is not None:
                    self.refs_out.append((target, safe_lbl))
                if in_table_cell:
                    return f"[[@self/{target}]]"
                return f"[[@self/{target}|{safe_lbl}]]"
            if href.startswith(("http://", "https://")) and "external" in cls:
                return f"[{inner.replace('[', '(').replace(']', ')')}]({href})"
            if href.startswith("./errata/"):
                return f"[{inner.replace('[', '(').replace(']', ')')}](https://dlmf.nist.gov/{href[2:]})"
            return inner
        if tag == "br":
            return " " if in_table_cell else "\n"
        if tag == "span":
            if "ltx_font_italic" in cls:
                inner = self.render_children(node, in_table_cell=in_table_cell).strip()
                return f"*{inner}*" if inner else ""
            if "ltx_font_bold" in cls:
                inner = self.render_children(node, in_table_cell=in_table_cell).strip()
                return f"**{inner}**" if inner else ""
            if "ltx_font_typewriter" in cls:
                inner = self.render_children(node, in_table_cell=in_table_cell).strip()
                return f"`{inner}`" if inner else ""
            return self.render_children(node, in_table_cell=in_table_cell)
        if tag in ("em", "i"):
            inner = self.render_children(node, in_table_cell=in_table_cell).strip()
            return f"*{inner}*" if inner else ""
        if tag in ("strong", "b"):
            inner = self.render_children(node, in_table_cell=in_table_cell).strip()
            return f"**{inner}**" if inner else ""
        if tag == "code":
            inner = self.render_children(node, in_table_cell=in_table_cell).strip()
            return f"`{inner}`" if inner else ""
        if tag == "cite":
            return self.render_children(node, in_table_cell=in_table_cell)
        if tag == "p":
            if in_table_cell:
                return collapse_ws(self.render_children(node, in_table_cell=True))
            body = clean_prose_md(self.render_children(node))
            return f"{body}\n\n" if body else ""
        if tag in ("ul", "ol"):
            items: list[str] = []
            idx = 1
            for li in node.direct_children(tag="li"):
                tag_el = li.find_first(tag="span", cls="ltx_tag_item")
                prefix = f"{idx}. " if tag == "ol" else "- "
                if tag_el is not None:
                    raw_tag = node_to_plain_text(tag_el).strip()
                    if raw_tag and raw_tag not in ("•", "–", "-", "·"):
                        prefix = f"- **{raw_tag}** " if tag == "ul" else f"{idx}. "
                txt = self.render_li(li)
                if txt:
                    items.append(f"{prefix}{txt}")
                    idx += 1
            return ("\n" + "\n".join(items) + "\n\n") if items else ""
        if tag == "dl":
            pairs: list[tuple[str, str]] = []
            cur_dt = ""
            for ch in node.children:
                if not isinstance(ch, Node):
                    continue
                if ch.tag == "dt":
                    cur_dt = collapse_ws(self.render_children(ch))
                elif ch.tag == "dd":
                    dd_txt = clean_prose_md(self.render_children(ch))
                    dt_clean = cur_dt.strip("*") if cur_dt.startswith("**") and cur_dt.endswith("**") else cur_dt
                    pairs.append((dt_clean, dd_txt))
            if not pairs:
                return ""
            is_ordered = all(re.match(rf"^{idx}\.$", dt.strip()) for idx, (dt, _) in enumerate(pairs, 1))
            rows = []
            for idx, (dt_clean, dd_txt) in enumerate(pairs, 1):
                if is_ordered and dd_txt:
                    rows.append(f"{idx}. {dd_txt}")
                elif dt_clean and dd_txt:
                    rows.append(f"- **{dt_clean}** {dd_txt}")
                elif dd_txt:
                    rows.append(f"- {dd_txt}")
            return ("\n" + "\n".join(rows) + "\n\n") if rows else ""
        if tag == "table" and ("ltx_tabular" in cls or in_table_cell):
            if in_table_cell:
                frags: list[str] = []
                for tr in node.find_all(tag="tr"):
                    cells = [collapse_ws(self.render_children(td, in_table_cell=True)) for td in tr.direct_children() if td.tag in ("th", "td")]
                    line = " ".join(c for c in cells if c)
                    if line:
                        frags.append(line)
                return collapse_ws(" ".join(frags))
            return "\n" + self.render_tabular(node) + "\n\n"
        if tag in ("div", "section"):
            if "ltx_equation_container" in cls or "ltx_equationgroup_container" in cls:
                return self.render_equation_container(node)
            return self.render_children(node, in_table_cell=in_table_cell)
        if tag == "table" and ("ltx_equation" in cls or "ltx_equationgroup" in cls):
            return self.render_equation_table_node(node)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "figcaption", "img"):
            return ""
        return self.render_children(node, in_table_cell=in_table_cell)

    def render_li(self, li: Node) -> str:
        parts = [
            self.render(ch)
            for ch in li.children
            if not (isinstance(ch, Node) and ch.has_class("ltx_tag_item"))
        ]
        return clean_prose_md("".join(parts)).replace("\n\n", " ")

    def render_equation_table_node(self, tbl: Node) -> str:
        if self.inline_eq_links:
            tid = tbl.attr("id")
            if NUMBERED_EQ_ID_RE.match(tid):
                eid = f"{self.current_sec}.{tid}"
                trs = []
                for tc in tbl.direct_children():
                    if tc.tag == "tbody":
                        trs.extend(tc.direct_children(tag="tr"))
                    elif tc.tag == "tr":
                        trs.append(tc)
                eq_num = extract_eq_num_from_trs(trs) or f"{self.current_sec}.{tid[1:]}"
                if eid in self.valid_ids:
                    return f" ([[@self/{eid}|{eq_num}]]) "
            else:
                links = []
                for tb in tbl.direct_children(tag="tbody"):
                    tbid = tb.attr("id")
                    if NUMBERED_EQ_ID_RE.match(tbid):
                        eid = f"{self.current_sec}.{tbid}"
                        eq_num = extract_eq_num_from_trs(tb.direct_children(tag="tr")) or f"{self.current_sec}.{tbid[1:]}"
                        if eid in self.valid_ids:
                            links.append(f"([[@self/{eid}|{eq_num}]])")
                if links:
                    return " " + ", ".join(links) + " "
        trs = []
        for ch in tbl.direct_children():
            if ch.tag == "tbody":
                trs.extend(ch.direct_children(tag="tr"))
            elif ch.tag == "tr":
                trs.append(ch)
        tex, constraints = extract_equation_rows_tex_and_constraints(trs, self)
        out: list[str] = []
        if tex:
            out.append(f"\n$$\n{tex}\n$$\n")
        if constraints:
            out.append(clean_condition_line(" ".join(constraints)) + "\n\n")
        return "".join(out)

    def render_equation_container(self, container: Node) -> str:
        tbl = container.find_first(tag="table")
        return self.render_equation_table_node(tbl) if tbl is not None else ""

    def _extract_tr_cells(self, tr: Node, *, in_table_cell: bool = True) -> tuple[list[str], bool]:
        cells: list[str] = []
        elems = [c for c in tr.direct_children() if c.tag in ("th", "td")]
        th_first = bool(elems and elems[0].tag == "th" and elems[0].has_class("ltx_th_row"))
        for td in elems:
            cells.append(collapse_ws(self.render_children(td, in_table_cell=in_table_cell)))
            cs_raw = td.attr("colspan", "1").strip()
            if cs_raw.isdigit():
                cs = int(cs_raw)
                if 1 < cs <= 12:
                    cells.extend([""] * (cs - 1))
        return cells, th_first

    def render_tabular(self, table: Node) -> str:
        header_rows: list[list[str]] = []
        body_rows: list[list[str]] = []
        body_th_rows = 0
        raw_body_trs: list[Node] = []
        for sec in table.direct_children():
            if sec.tag == "thead":
                for tr in sec.direct_children(tag="tr"):
                    cells, _ = self._extract_tr_cells(tr, in_table_cell=True)
                    if cells:
                        header_rows.append(cells)
            elif sec.tag == "tbody":
                for tr in sec.direct_children(tag="tr"):
                    cells, th_first = self._extract_tr_cells(tr, in_table_cell=True)
                    if cells:
                        body_rows.append(cells)
                        raw_body_trs.append(tr)
                        if th_first:
                            body_th_rows += 1
            elif sec.tag == "tr":
                cells, th_first = self._extract_tr_cells(tr, in_table_cell=True)
                if cells:
                    body_rows.append(cells)
                    raw_body_trs.append(tr)
                    if th_first:
                        body_th_rows += 1
        all_rows = header_rows + body_rows
        if not all_rows:
            return ""
        max_cols = max(len(r) for r in all_rows)
        # Render headerless 2-col notation tables (*.1 like 15.1, 17.1) as clean pipe-free bullet lists
        if not header_rows and max_cols == 2 and body_th_rows >= max(1, len(body_rows) // 2):
            list_lines: list[str] = []
            for tr in raw_body_trs:
                elems = [c for c in tr.direct_children() if c.tag in ("th", "td")]
                if len(elems) == 2:
                    sym = collapse_ws(self.render_children(elems[0], in_table_cell=False))
                    desc = collapse_ws(self.render_children(elems[1], in_table_cell=False))
                    if sym and desc:
                        list_lines.append(f"- {sym}: {desc}")
                    elif sym or desc:
                        list_lines.append(f"- {sym or desc}")
                elif elems:
                    txt = collapse_ws(self.render_children(elems[0], in_table_cell=False))
                    if txt:
                        list_lines.append(f"- {txt}")
            if list_lines:
                return "\n".join(list_lines)

        max_cols = max(1, min(max_cols, 16))

        def pad(r: list[str]) -> list[str]:
            r2 = [c.replace("|", r"\|") for c in r[:max_cols]]
            while len(r2) < max_cols:
                r2.append("")
            return r2

        if header_rows:
            hdr = pad(header_rows[0])
            rest = [pad(r) for r in header_rows[1:] + body_rows]
        else:
            hdr = [""] * max_cols
            rest = [pad(r) for r in body_rows]
        lines = [
            "| " + " | ".join(hdr) + " |",
            "| " + " | ".join("---" for _ in hdr) + " |",
        ]
        for r in rest:
            lines.append("| " + " | ".join(r) + " |")
        return "\n".join(lines)


def parse_defines_aliases(dd: Node) -> list[str]:
    """Extract clean short English labels from DLMF `Defines:` entries without garbling multi-item lines."""
    out: list[str] = []
    # Each entry usually sits in `<span class="ltx_text ltx_font_bold">MATH: english label</span>`
    spans = dd.find_all(tag="span", cls="ltx_font_bold")
    raw_texts = [collapse_ws(node_to_plain_text(sp)) for sp in spans] if spans else [collapse_ws(node_to_plain_text(dd))]
    for raw in raw_texts:
        if ":" not in raw:
            continue
        after = raw.split(":", 1)[1].strip()
        # Drop leading `= <math>` equivalence prefix (e.g. `15.2.E1`)
        after = re.sub(r"^=\s*\S+\s+", "", after).strip()
        # Drop trailing `(locally)` scope tag
        after = re.sub(r"\s*\(locally\)\s*$", "", after, flags=re.I).strip()
        # Drop trailing punctuation
        after = after.rstrip(".,;")
        if 1 < len(after) <= 80 and not after.startswith("="):
            out.append(after)
    return out


def extract_info_metadata(
    section_or_eq: Node,
    renderer: Renderer,
    *,
    errata_only: bool = False,
    heading_label: str = "",
) -> tuple[list[str], list[str], list[str]]:
    """Return (notes_lines, keywords, defines_aliases) from the direct `.ltx_info` box (supporting `<table>` and `<tbody>`)."""
    info = section_or_eq.direct_children(tag="div", cls="ltx_info")
    if not info:
        trs: list[Node] = []
        if section_or_eq.tag == "tbody":
            trs.extend(section_or_eq.direct_children(tag="tr"))
        else:
            for tb in section_or_eq.direct_children(tag="tbody"):
                trs.extend(tb.direct_children(tag="tr"))
            trs.extend(section_or_eq.direct_children(tag="tr"))
        for tr in trs:
            for td in tr.direct_children(tag="td"):
                found = td.direct_children(tag="div", cls="ltx_info")
                if found:
                    info.extend(found)
    notes: list[str] = []
    keywords: list[str] = []
    defines: list[str] = []
    for box in info:
        dl = box.find_first(tag="dl")
        if dl is None:
            continue
        cur_dt = ""
        for ch in dl.children:
            if not isinstance(ch, Node):
                continue
            if ch.tag == "dt":
                cur_dt = collapse_ws(node_to_plain_text(ch)).rstrip(":")
            elif ch.tag == "dd":
                low = cur_dt.lower()
                if low in ("permalink", "referenced by", "see also", "on this page", "dlmf"):
                    continue
                if low == "keywords":
                    for a in ch.find_all(tag="a", cls="ltx_keyword"):
                        kw = collapse_ws(node_to_plain_text(a))
                        if kw and not STOPWORD_KW_PREFIX_RE.match(kw):
                            keywords.append(kw)
                    continue
                if low == "defines":
                    if not errata_only:
                        txt = clean_prose_md(renderer.render_children(ch))
                        if txt:
                            notes.append(f"**Defines:** {txt}")
                        defines.extend(parse_defines_aliases(ch))
                    continue
                is_errata = low.startswith(("addition", "correction", "erratum", "update", "revision", "removal", "clarification", "modification", "proof sketch"))
                if is_errata or (not errata_only and low in ("notes", "author", "authors", "acknowledgements", "note")):
                    txt = clean_prose_md(renderer.render_children(ch))
                    if txt:
                        lbl = f"{cur_dt} ({heading_label})" if (heading_label and is_errata) else cur_dt
                        notes.append(f"**{lbl}:** {txt}")
    return notes, keywords, defines


def get_heading_node(sec: Node) -> Node | None:
    for ch in sec.direct_children():
        if ch.tag in ("h1", "h2", "h3", "h4"):
            return ch
    return None


def clean_heading_text(sec: Node) -> str:
    h = get_heading_node(sec)
    return collapse_ws(node_to_plain_text(h)) if h is not None else ""


def parse_version_from_index(cache_dir: Path) -> tuple[str, str]:
    idx = (cache_dir / "index.html").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"Version\s+([\d.]+);\s*Release date\s+(\d{4}-\d{2}-\d{2})", idx)
    if m:
        ver, dt = m.group(1), m.group(2)
        return f"{ver}-{dt}", f"{dt}T00:00:00Z"
    return "1.2.9", "2026-12-15T00:00:00Z"


def collect_chapter_info(cache_dir: Path, chapters: list[int]) -> dict[int, tuple[str, list[str]]]:
    info: dict[int, tuple[str, list[str]]] = {}
    for ch in chapters:
        p = cache_dir / f"{ch}.html"
        if not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8", errors="replace")
        tm = re.search(r"<title>(.*?)</title>", raw, re.S)
        title = html.unescape(tm.group(1)) if tm else f"Chapter {ch}"
        title = re.sub(r"^DLMF:\s*Chapter\s+\d+\s*", "", title)
        title = collapse_ws(normalize_plain_unicode(title))
        secs: set[str] = set()
        for m in re.finditer(r'href="\./(' + str(ch) + r'\.\d+)(?:#[^"]*)?"', raw):
            secs.add(m.group(1))
        info[ch] = (title, sorted(secs, key=lambda s: tuple(int(x) for x in s.split("."))))
    return info


@dataclass
class EqBlockEntry:
    block_idx: int
    eid: str
    eq_num: str
    tr_nodes: list[Node]
    shared_trs: list[Node]
    info_root: Node
    is_group_member: bool
    group_member_idx: int = 0
    group_member_count: int = 1


@dataclass
class RawFormula:
    item_id: str
    eq_num: str
    sec_id: str
    sub_id: str | None
    para_heading: str
    para_id: str
    sub_heading: str
    sec_heading: str
    ch_num: int
    ch_title: str
    tr_nodes: list[Node]
    group_constraints_trs: list[Node]
    lead_nodes: list[Node]
    trail_nodes: list[Node]
    shared_lead_nodes: list[Node]
    prev_para_tail_node: Node | None
    next_para_where_eq: tuple[str, str] | None
    next_para_where_node: Node | None
    prev_sibling_eqs: list[tuple[str, str]]
    next_sibling_eqs: list[tuple[str, str]]
    standing_sentences: list[str]
    info_root: Node
    is_group_member: bool = False
    group_member_idx: int = 0
    group_member_count: int = 1
    para_eq_count: int = 1
    extra_keywords: list[str] = field(default_factory=list)


@dataclass
class RawTable:
    item_id: str
    tbl_num: str
    sec_id: str
    sub_id: str | None
    caption_node: Node | None
    table_node: Node
    fig_node: Node
    context_para_node: Node | None
    sub_heading: str
    sec_heading: str
    ch_num: int
    ch_title: str


@dataclass
class RawSection:
    item_id: str
    sec_id: str
    title: str
    ch_num: int
    ch_title: str
    node: Node
    has_subsections: bool
    subsection_ids: list[str]
    direct_eq_ids: list[str]
    direct_tbl_ids: list[str]
    child_para_nodes: list[Node]
    has_caveat_para: bool
    caveat_heading: str


@dataclass
class RawSubsection:
    item_id: str
    sec_id: str
    sub_id: str
    title: str
    sec_heading: str
    ch_num: int
    ch_title: str
    node: Node
    eq_ids: list[str]
    tbl_ids: list[str]
    child_para_nodes: list[Node]


def is_equation_container(node: Node) -> bool:
    return node.tag == "div" and (
        node.has_class("ltx_equation_container") or node.has_class("ltx_equationgroup_container")
    )


def extract_standing_sentences(container: Node, sec_id: str) -> tuple[list[str], list[str]]:
    """Return `(section_wide, local_only)` complete standing-assumption sentences from `container`."""
    sec_wide: list[str] = []
    local_only: list[str] = []
    rend = Renderer(sec_id, {}, set(), record_refs=False)
    for ch in container.direct_children():
        if ch.tag != "div" or not ch.has_class("ltx_para"):
            continue
        for sub in ch.direct_children(tag="p"):
            plain = collapse_ws(node_to_plain_text(sub))
            if not (re.search(r"\b(?:Throughout|For the remainder of)\b", plain, re.I)):
                continue
            rendered = clean_prose_md(rend.render_children(sub))
            for sent in split_sentences_md(rendered):
                st = sent.strip()
                if len(st) < 20 or not ends_complete_sentence(st):
                    continue
                if TRAILING_STUB_RE.search(st[:-1].strip()):
                    continue
                if st[0].islower():
                    continue
                m = STANDING_SENT_RE.search(st) or STANDING_MID_SUB_RE.search(st)
                if not m:
                    continue
                # Strip italic stars around "Throughout" / "For the remainder of" and normalize line wraps
                clean_st = collapse_ws(re.sub(r"\*(Throughout|For the remainder of)\*", r"\1", st))
                is_section_scope = bool(
                    re.search(r"\bthis\s+section\b", clean_st, re.I)
                    or re.search(rf"§\s*{re.escape(sec_id)}(?!\s*\()", clean_st)
                )
                target = sec_wide if is_section_scope else local_only
                if clean_st not in target:
                    target.append(clean_st)
    return sec_wide, local_only


def is_numbered_eq_node(node: Node) -> bool:
    if is_equation_container(node):
        tbl = node.find_first(tag="table")
    elif node.tag == "table" and (node.has_class("ltx_equation") or node.has_class("ltx_equationgroup")):
        tbl = node
    else:
        return False
    if tbl is None:
        return False
    if NUMBERED_EQ_ID_RE.match(tbl.attr("id")):
        return True
    return any(NUMBERED_EQ_ID_RE.match(tb.attr("id")) for tb in tbl.direct_children(tag="tbody"))


def para_first_prose_where(para_div: Node) -> Node | None:
    """If `para_div` opens with a prose `<p>` starting with lowercase `where ` (not preceding a numbered eq), return it."""
    kids = [c for c in para_div.children if isinstance(c, Node) and not c.has_class("ltx_info")]
    if not kids or kids[0].tag != "p":
        return None
    if len(kids) > 1 and is_numbered_eq_node(kids[1]):
        return None
    txt = collapse_ws(node_to_plain_text(kids[0]))
    if re.match(r"^where\b", txt):
        return kids[0]
    return None


def para_first_eq_info(para_div: Node) -> tuple[str, str] | None:
    """If `para_div` opens with a short `where` + numbered equation, return `(eid, eq_num)`."""
    first_prose_txt = ""
    for ch in para_div.children:
        if not isinstance(ch, Node) or ch.has_class("ltx_info"):
            continue
        if is_equation_container(ch) or (ch.tag == "table" and (ch.has_class("ltx_equation") or ch.has_class("ltx_equationgroup"))):
            if first_prose_txt and re.match(r"^(?:where|with)\b", first_prose_txt, re.I):
                tbl = ch.find_first(tag="table") if is_equation_container(ch) else ch
                if tbl is not None:
                    tid = tbl.attr("id")
                    if NUMBERED_EQ_ID_RE.match(tid):
                        trs = []
                        for tc in tbl.direct_children():
                            if tc.tag == "tbody":
                                trs.extend(tc.direct_children(tag="tr"))
                            elif tc.tag == "tr":
                                trs.append(tc)
                        return tid, extract_eq_num_from_trs(trs) or tid[1:]
            return None
        txt = collapse_ws(node_to_plain_text(ch))
        if txt:
            if not first_prose_txt:
                first_prose_txt = txt
            else:
                return None
    return None


def is_valid_shared_lead(lead_txt: str) -> bool:
    """True only when opening prose is a self-contained hypothesis/condition safe to prepend to sibling equations."""
    t = lead_txt.strip()
    if len(t) < 9 or len(t) > 220:
        return False
    if BARE_CONNECTIVE_RE.match(t) or not SHARED_LEAD_RE.match(t):
        return False
    if ends_complete_sentence(t):
        return not bool(TRAILING_STUB_RE.search(t[:-1].strip()))
    if t.endswith(","):
        body = t[:-1].strip()
        if len(body) < 8 or BARE_CONNECTIVE_RE.match(body) or TRAILING_STUB_RE.search(body):
            return False
        # Must not contain an unfinished subordinate clause ending right before the comma
        if re.search(r"\b(?:such that|so that|satisfies|becomes|yields|gives|defined by|given by)\s*$", body, re.I):
            return False
        return True
    return False


def harvest_para_contents(
    para_div: Node,
    prev_para_div: Node | None,
    next_para_div: Node | None,
    sec_id: str,
    sub_id: str | None,
    para_heading: str,
    para_id: str,
    sub_heading: str,
    sec_heading: str,
    ch_num: int,
    ch_title: str,
    standing_sentences: list[str],
    formulas: list[RawFormula],
    anchor_to_item: dict[tuple[str, str], str],
    para_eq_ids_out: list[str],
) -> None:
    # Recurse into ul/ol/dl items containing nested div.ltx_para with numbered equations (e.g. 15.12.E1, 23.22.E1-E3)
    for ch in para_div.children:
        if not isinstance(ch, Node) or ch.tag not in ("ul", "ol", "dl"):
            continue
        item_tags = ("li",) if ch.tag in ("ul", "ol") else ("dd",)
        for li in ch.direct_children():
            if li.tag not in item_tags:
                continue
            nested_paras = [c for c in li.direct_children(tag="div", cls="ltx_para")]
            for nidx, np in enumerate(nested_paras):
                n_prev = nested_paras[nidx - 1] if nidx > 0 else None
                n_next = nested_paras[nidx + 1] if nidx + 1 < len(nested_paras) else None
                harvest_para_contents(
                    np, n_prev, n_next, sec_id, sub_id, para_heading, para_id,
                    sub_heading, sec_heading, ch_num, ch_title, standing_sentences,
                    formulas, anchor_to_item, para_eq_ids_out,
                )

    blocks: list[tuple[str, Node]] = []
    for ch in para_div.children:
        if not isinstance(ch, Node) or ch.has_class("ltx_info"):
            continue
        if is_numbered_eq_node(ch):
            blocks.append(("eq" if is_equation_container(ch) else "eqtbl", ch))
        else:
            blocks.append(("prose", ch))

    eq_entries: list[EqBlockEntry] = []
    blocks_eq_ids: dict[int, list[tuple[str, str]]] = {}
    for bi, (bkind, obj) in enumerate(blocks):
        if bkind not in ("eq", "eqtbl"):
            continue
        tbl = obj.find_first(tag="table") if bkind == "eq" else obj
        if tbl is None:
            continue
        tid = tbl.attr("id")
        if NUMBERED_EQ_ID_RE.match(tid):
            trs: list[Node] = []
            for tc in tbl.direct_children():
                if tc.tag == "tbody":
                    trs.extend(tc.direct_children(tag="tr"))
                elif tc.tag == "tr":
                    trs.append(tc)
            eq_num = extract_eq_num_from_trs(trs) or f"{sec_id}.{tid[1:]}"
            eq_entries.append(EqBlockEntry(bi, tid, eq_num, trs, [], tbl, False, 0, 1))
            blocks_eq_ids[bi] = [(f"{sec_id}.{tid}", eq_num)]
        else:
            tbodies = tbl.direct_children(tag="tbody")
            shared_trs: list[Node] = []
            for tb in tbodies:
                if not NUMBERED_EQ_ID_RE.match(tb.attr("id")):
                    for tr in tb.direct_children(tag="tr"):
                        if tr.find_first(cls="ltx_constraint") is not None:
                            shared_trs.append(tr)
            for tr in tbl.direct_children(tag="tr"):
                if tr.find_first(cls="ltx_constraint") is not None:
                    shared_trs.append(tr)
            numbered_tbs = [tb for tb in tbodies if NUMBERED_EQ_ID_RE.match(tb.attr("id"))]
            gcount = len(numbered_tbs)
            glist: list[tuple[str, str]] = []
            for gi, tb in enumerate(numbered_tbs):
                tbid = tb.attr("id")
                trs = tb.direct_children(tag="tr")
                eq_num = extract_eq_num_from_trs(trs) or f"{sec_id}.{tbid[1:]}"
                eq_entries.append(EqBlockEntry(bi, tbid, eq_num, trs, shared_trs, tb, True, gi, gcount))
                glist.append((f"{sec_id}.{tbid}", eq_num))
            if glist:
                blocks_eq_ids[bi] = glist

    if not eq_entries:
        return

    ordered_eq_bis = sorted(blocks_eq_ids.keys())
    num_eq_blocks = len(ordered_eq_bis)
    total_para_eqs = len(eq_entries)

    # Only share a genuinely self-contained opening hypothesis across sibling equations
    shared_lead: list[Node] = []
    if num_eq_blocks > 1 and ordered_eq_bis[0] > 0:
        lead_prose_nodes = [
            blocks[k][1] for k in range(ordered_eq_bis[0])
            if blocks[k][0] == "prose" and not is_equation_container(blocks[k][1])
        ]
        if lead_prose_nodes and len(lead_prose_nodes) == ordered_eq_bis[0]:
            lead_txt = collapse_ws(" ".join(node_to_plain_text(n) for n in lead_prose_nodes))
            if is_valid_shared_lead(lead_txt):
                shared_lead = lead_prose_nodes

    # Cross-ltx_para mid-sentence lead-in (e.g. 15.10.E8, 15.11.E7, 11.6.E7)
    prev_para_tail_node: Node | None = None
    if ordered_eq_bis[0] == 0 and prev_para_div is not None:
        p_kids = [c for c in prev_para_div.children if isinstance(c, Node) and not c.has_class("ltx_info")]
        if p_kids and not is_equation_container(p_kids[-1]) and p_kids[-1].tag == "p":
            ptxt = collapse_ws(node_to_plain_text(p_kids[-1]))
            if ptxt and (not ends_complete_sentence(ptxt) or ptxt.endswith(":")):
                prev_para_tail_node = p_kids[-1]

    # Cross-ltx_para trailing `where` equation (e.g. 34.8.E1 -> 34.8.E2) or prose `where` (e.g. 10.17.E15)
    next_para_where_eq: tuple[str, str] | None = None
    next_para_where_node: Node | None = None
    if next_para_div is not None:
        hit = para_first_eq_info(next_para_div)
        if hit is not None:
            next_para_where_eq = (f"{sec_id}.{hit[0]}", hit[1])
        else:
            next_para_where_node = para_first_prose_where(next_para_div)

    for entry in eq_entries:
        bi = entry.block_idx
        item_id = f"{sec_id}.{entry.eid}"
        anchor_to_item[(sec_id, entry.eid)] = item_id
        para_eq_ids_out.append(item_id)

        lead: list[Node] = []
        trail: list[Node] = []
        for pi in range(bi - 1, -1, -1):
            if blocks[pi][0] == "prose":
                lead.insert(0, blocks[pi][1])
            else:
                break
        for ni in range(bi + 1, len(blocks)):
            if blocks[ni][0] == "prose":
                trail.append(blocks[ni][1])
            else:
                break

        pos_in_blocks = ordered_eq_bis.index(bi)
        prev_sib = blocks_eq_ids[ordered_eq_bis[pos_in_blocks - 1]] if pos_in_blocks > 0 else []
        next_sib = blocks_eq_ids[ordered_eq_bis[pos_in_blocks + 1]] if pos_in_blocks + 1 < num_eq_blocks else []
        use_shared = shared_lead if (pos_in_blocks > 0 and shared_lead) else []
        use_next_where = next_para_where_eq if pos_in_blocks + 1 == num_eq_blocks else None
        use_next_where_node = next_para_where_node if (pos_in_blocks + 1 == num_eq_blocks and not trail) else None

        formulas.append(
            RawFormula(
                item_id=item_id,
                eq_num=entry.eq_num,
                sec_id=sec_id,
                sub_id=sub_id,
                para_heading=para_heading,
                para_id=para_id,
                sub_heading=sub_heading,
                sec_heading=sec_heading,
                ch_num=ch_num,
                ch_title=ch_title,
                tr_nodes=entry.tr_nodes,
                group_constraints_trs=entry.shared_trs,
                lead_nodes=lead,
                trail_nodes=trail,
                shared_lead_nodes=use_shared,
                prev_para_tail_node=prev_para_tail_node if pos_in_blocks == 0 else None,
                next_para_where_eq=use_next_where,
                next_para_where_node=use_next_where_node,
                prev_sibling_eqs=prev_sib,
                next_sibling_eqs=next_sib,
                standing_sentences=list(standing_sentences),
                info_root=entry.info_root,
                is_group_member=entry.is_group_member,
                group_member_idx=entry.group_member_idx,
                group_member_count=entry.group_member_count,
                para_eq_count=total_para_eqs,
            )
        )


def parse_section_page(
    html_path: Path,
    sec_id: str,
    ch_num: int,
    ch_title: str,
    anchor_to_item: dict[tuple[str, str], str],
    sections_out: list[RawSection],
    subsections_out: list[RawSubsection],
    formulas_out: list[RawFormula],
    tables_out: list[RawTable],
) -> None:
    dom = parse_html(html_path.read_text(encoding="utf-8", errors="replace"))
    sec_el = dom.find_first(tag="section", cls="ltx_section")
    if sec_el is None:
        return
    sec_heading = clean_heading_text(sec_el) or f"Section {sec_id}"
    anchor_to_item[(sec_id, "")] = sec_id
    sec_wide_0, sec_local_0 = extract_standing_sentences(sec_el, sec_id)
    sec_standing = list(dict.fromkeys(sec_wide_0 + sec_local_0))

    sub_els = sec_el.direct_children(tag="section", cls="ltx_subsection")
    # Pre-scan subsections for section-wide standing assumptions (e.g. `Throughout §14.20 ...` in 14.20#i.p1)
    sub_standing_map: dict[str, list[str]] = {}
    for sub in sub_els:
        sid = sub.attr("id")
        sw, sl = extract_standing_sentences(sub, sec_id)
        for s_sent in sw:
            if s_sent not in sec_standing:
                sec_standing.append(s_sent)
        sub_standing_map[sid] = sl
    direct_eq_ids: list[str] = []
    direct_tbl_ids: list[str] = []
    direct_para_nodes: list[Node] = []
    has_caveat_para = False
    caveat_heading = ""
    subsection_ids: list[str] = []

    def add_table_figure(
        fig_outer: Node,
        sub_id: str | None,
        sub_heading: str,
        tbl_ids_target: list[str],
        prev_para: Node | None,
        recent_paras: list[Node],
    ) -> None:
        panels = fig_outer.find_all(tag="figure", cls="ltx_figure_panel")
        figs_to_add = panels if panels else [fig_outer]
        for fig in figs_to_add:
            tid = fig.attr("id")
            tbl = fig.find_first(tag="table", cls="ltx_tabular")
            if NUMBERED_TBL_ID_RE.match(tid) and tbl is not None:
                item_id = f"{sec_id}.{tid}"
                anchor_to_item[(sec_id, tid)] = item_id
                cap = fig.find_first(tag="figcaption")
                cap_txt = collapse_ws(node_to_plain_text(cap)) if cap else ""
                m_tn = re.search(r"Table\s+([0-9._]+)", cap_txt)
                tbl_num = m_tn.group(1) if m_tn else f"{sec_id}.{tid[1:]}"
                ctx_para = None
                tbl_pat = re.compile(rf"\bTables?\b(?:(?!\.\s).)*?\b{re.escape(tbl_num)}\b")
                cands = ([prev_para] if prev_para is not None else []) + list(reversed(recent_paras))
                for cand in cands:
                    p_txt = collapse_ws(node_to_plain_text(cand))
                    if tbl_pat.search(p_txt) and len(p_txt) <= 650:
                        ctx_para = cand
                        break
                tables_out.append(
                    RawTable(
                        item_id=item_id, tbl_num=tbl_num, sec_id=sec_id, sub_id=sub_id,
                        caption_node=cap, table_node=tbl, fig_node=fig, context_para_node=ctx_para,
                        sub_heading=sub_heading, sec_heading=sec_heading, ch_num=ch_num, ch_title=ch_title,
                    )
                )
                tbl_ids_target.append(item_id)

    def walk_container(
        container: Node,
        sub_id: str | None,
        sub_heading: str,
        standing: list[str],
        eq_ids_target: list[str],
        tbl_ids_target: list[str],
        child_para_out: list[Node],
    ) -> None:
        nonlocal has_caveat_para, caveat_heading
        kids = [
            c for c in container.direct_children()
            if not (c.has_class("ltx_info") or c.has_class("ltx_toclist") or c.tag in ("h1", "h2", "h3", "h4", "h5", "h6"))
        ]
        prev_para_div: Node | None = None
        recent_paras: list[Node] = []
        for idx, ch in enumerate(kids):
            next_para_div = kids[idx + 1] if idx + 1 < len(kids) and kids[idx + 1].tag == "div" and kids[idx + 1].has_class("ltx_para") else None
            if ch.tag == "section" and ch.has_class("ltx_paragraph"):
                child_para_out.append(ch)
                p_id = ch.attr("id")
                p_heading = clean_heading_text(ch)
                if sub_id is None and p_heading and any(
                    w in p_heading.lower() for w in ("analytic continuation", "convention", "notation", "remark", "warning", "note")
                ):
                    has_caveat_para = True
                    caveat_heading = p_heading
                p_parent_id = f"{sec_id}.{sub_id}" if sub_id else sec_id
                if p_id:
                    anchor_to_item[(sec_id, p_id)] = p_parent_id
                p_eqs_start = len(formulas_out)
                p_eq_ids: list[str] = []
                pkids = [
                    pc for pc in ch.direct_children()
                    if not (pc.has_class("ltx_info") or pc.tag in ("h1", "h2", "h3", "h4"))
                ]
                active_heading = p_heading
                p_prev: Node | None = None
                p_recent: list[Node] = []
                for pidx, pch in enumerate(pkids):
                    p_next = pkids[pidx + 1] if pidx + 1 < len(pkids) and pkids[pidx + 1].tag == "div" and pkids[pidx + 1].has_class("ltx_para") else None
                    if pch.tag == "div" and pch.has_class("ltx_para"):
                        para_id = pch.attr("id")
                        if para_id:
                            anchor_to_item[(sec_id, para_id)] = p_parent_id
                        # Drop inherited paragraph heading after "Further properties include" transition (e.g. 25.12.E13)
                        p_plain = collapse_ws(node_to_plain_text(pch))
                        if p_plain.startswith("Further properties include") and len(formulas_out) > p_eqs_start:
                            active_heading = ""
                        harvest_para_contents(
                            pch, p_prev, p_next, sec_id, sub_id, active_heading, p_id, sub_heading, sec_heading,
                            ch_num, ch_title, standing, formulas_out, anchor_to_item, p_eq_ids,
                        )
                        p_prev = pch
                        p_recent.append(pch)
                    elif pch.tag == "figure" and pch.has_class("ltx_table"):
                        add_table_figure(pch, sub_id, sub_heading, tbl_ids_target, p_prev, p_recent)
                        p_prev = None
                new_eqs = formulas_out[p_eqs_start:]
                for f in new_eqs:
                    if f.para_heading == p_heading:
                        f.para_eq_count = sum(1 for x in new_eqs if x.para_heading == p_heading)
                if p_id and len(new_eqs) == 1:
                    anchor_to_item[(sec_id, p_id)] = new_eqs[0].item_id
                eq_ids_target.extend(p_eq_ids)
                prev_para_div = None
                continue

            if ch.tag == "div" and ch.has_class("ltx_para"):
                para_id = ch.attr("id")
                parent_id = f"{sec_id}.{sub_id}" if sub_id else sec_id
                if para_id:
                    anchor_to_item[(sec_id, para_id)] = parent_id
                harvest_para_contents(
                    ch, prev_para_div, next_para_div, sec_id, sub_id, "", "", sub_heading, sec_heading,
                    ch_num, ch_title, standing, formulas_out, anchor_to_item, eq_ids_target,
                )
                prev_para_div = ch
                recent_paras.append(ch)
                continue

            if ch.tag == "figure" and ch.has_class("ltx_table"):
                add_table_figure(ch, sub_id, sub_heading, tbl_ids_target, prev_para_div, recent_paras)
                prev_para_div = None
                continue

    walk_container(sec_el, None, "", sec_standing, direct_eq_ids, direct_tbl_ids, direct_para_nodes)

    for sub in sub_els:
        sub_id = sub.attr("id")
        if not sub_id:
            continue
        item_id = f"{sec_id}.{sub_id}"
        sub_heading = clean_heading_text(sub) or f"§{sec_id}({sub_id})"
        anchor_to_item[(sec_id, sub_id)] = item_id
        subsection_ids.append(item_id)
        sub_standing = sec_standing + [s for s in sub_standing_map.get(sub_id, []) if s not in sec_standing]
        sub_eq_ids: list[str] = []
        sub_tbl_ids: list[str] = []
        sub_para_nodes: list[Node] = []
        walk_container(sub, sub_id, sub_heading, sub_standing, sub_eq_ids, sub_tbl_ids, sub_para_nodes)
        for el in sub.iter_elements():
            eid = el.attr("id")
            if eid and (sec_id, eid) not in anchor_to_item:
                anchor_to_item[(sec_id, eid)] = item_id
        subsections_out.append(
            RawSubsection(
                item_id=item_id, sec_id=sec_id, sub_id=sub_id, title=sub_heading, sec_heading=sec_heading,
                ch_num=ch_num, ch_title=ch_title, node=sub, eq_ids=sub_eq_ids, tbl_ids=sub_tbl_ids,
                child_para_nodes=sub_para_nodes,
            )
        )

    for el in sec_el.iter_elements():
        eid = el.attr("id")
        if eid and (sec_id, eid) not in anchor_to_item:
            anchor_to_item[(sec_id, eid)] = sec_id

    sections_out.append(
        RawSection(
            item_id=sec_id, sec_id=sec_id, title=sec_heading, ch_num=ch_num, ch_title=ch_title,
            node=sec_el, has_subsections=bool(sub_els), subsection_ids=subsection_ids,
            direct_eq_ids=direct_eq_ids, direct_tbl_ids=direct_tbl_ids, child_para_nodes=direct_para_nodes,
            has_caveat_para=has_caveat_para, caveat_heading=caveat_heading,
        )
    )


def chapter_facet(ch_num: int, ch_title: str) -> str:
    return f"Ch. {ch_num:02d} {ch_title}"


def make_locator(short_id: str, ch_num: int, ch_title: str, sec_title: str = "") -> str:
    chap = chapter_facet(ch_num, ch_title)
    if sec_title and sec_title.lower() != ch_title.lower():
        return f"{short_id} · {chap} › {sec_title}"
    return f"{short_id} · {chap}"


def extract_entry_prose(container: Node, renderer: Renderer) -> str:
    """Render section/subsection prose keeping unnumbered equations inline and linking numbered ones."""
    blocks: list[str] = []
    for ch in container.direct_children():
        if ch.has_class("ltx_info") or ch.has_class("ltx_toclist") or ch.tag in ("h1", "h2", "h3", "h4"):
            continue
        if ch.tag == "section" and ch.has_class("ltx_subsection"):
            continue
        if ch.tag == "section" and ch.has_class("ltx_paragraph"):
            h_node = get_heading_node(ch)
            ph = clean_prose_md(collapse_ws(renderer.render_children(h_node))).replace("**", "").rstrip(".") if h_node is not None else ""
            p_parts: list[str] = []
            for pch in ch.direct_children():
                if pch.has_class("ltx_info") or pch.tag in ("h1", "h2", "h3", "h4"):
                    continue
                if pch.tag == "div" and pch.has_class("ltx_para"):
                    txt = clean_prose_md(renderer.render_children(pch))
                    if txt:
                        p_parts.append(txt)
            if p_parts:
                blocks.append((f"**{ph}.** " + "\n\n".join(p_parts)) if ph else "\n\n".join(p_parts))
            continue
        if ch.tag == "div" and ch.has_class("ltx_para"):
            txt = clean_prose_md(renderer.render_children(ch))
            if txt:
                blocks.append(txt)
    return "\n\n".join(b for b in blocks if b.strip()).strip()


def extract_wikilinks(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for m in WIKILINK_RE.finditer(text):
        tgt = m.group(1).strip()
        lbl = (m.group(2) if m.group(2) is not None else tgt).strip()
        out.append((tgt, lbl))
    return out


def pnode_has_numbered_eq(pnode: Node) -> bool:
    for tbl in pnode.find_all(tag="table"):
        if NUMBERED_EQ_ID_RE.match(tbl.attr("id")):
            return True
        if any(NUMBERED_EQ_ID_RE.match(tb.attr("id")) for tb in tbl.direct_children(tag="tbody")):
            return True
    return False


def dedup_aliases(raw: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for a in raw:
        c = collapse_ws(a)
        if not c or c in seen:
            continue
        seen.add(c)
        out.append(c)
    return out


def make_formula_title(f: RawFormula) -> str:
    if f.para_heading:
        return f.para_heading if f.para_eq_count == 1 else f"{f.para_heading} ({f.eq_num})"
    if f.sub_heading:
        return f"{f.sub_heading} ({f.eq_num})"
    return f"{f.sec_heading} ({f.eq_num})"


def format_sibling_refs(eqs: list[tuple[str, str]], valid_ids: set[str]) -> str:
    vis = [(eid, num) for eid, num in eqs if eid in valid_ids]
    if not vis:
        return ""
    if len(vis) == 1:
        return f"([[@self/{vis[0][0]}|{vis[0][1]}]])"
    if len(vis) == 2:
        return f"([[@self/{vis[0][0]}|{vis[0][1]}]]) and ([[@self/{vis[1][0]}|{vis[1][1]}]])"
    return f"([[@self/{vis[0][0]}|{vis[0][1]}]])–([[@self/{vis[-1][0]}|{vis[-1][1]}]])"


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert cached NIST DLMF HTML5 pages to autocrank spool JSONL.")
    ap.add_argument("cache_dir", type=Path, help="Path to /tmp/spool-build-dlmf/cache")
    ap.add_argument("--chapters", nargs="*", type=int, help="Optional subset of chapter numbers (1..36)")
    ap.add_argument("-o", "--out", type=Path, help="Output JSONL file (defaults to stdout)")
    args = ap.parse_args()

    cache_dir: Path = args.cache_dir
    pages_dir = cache_dir / "pages"
    if not (cache_dir / "index.html").is_file() or not pages_dir.is_dir():
        sys.exit(f"Missing cache files under {cache_dir}")

    version, built_at = parse_version_from_index(cache_dir)
    chapters = sorted(args.chapters) if args.chapters else list(range(1, 37))
    ch_info = collect_chapter_info(cache_dir, chapters)

    anchor_to_item: dict[tuple[str, str], str] = {}
    raw_sections: list[RawSection] = []
    raw_subsections: list[RawSubsection] = []
    raw_formulas: list[RawFormula] = []
    raw_tables: list[RawTable] = []

    for ch in chapters:
        if ch not in ch_info:
            continue
        ch_title, sec_list = ch_info[ch]
        for sec_id in sec_list:
            sec_path = pages_dir / f"{sec_id}.html"
            if sec_path.is_file():
                parse_section_page(
                    sec_path, sec_id, ch, ch_title,
                    anchor_to_item, raw_sections, raw_subsections, raw_formulas, raw_tables,
                )

    valid_ids: set[str] = {str(ch) for ch in chapters if ch in ch_info}
    valid_ids.update(s.item_id for s in raw_sections)
    valid_ids.update(s.item_id for s in raw_subsections)
    valid_ids.update(f.item_id for f in raw_formulas)
    valid_ids.update(t.item_id for t in raw_tables)

    formula_by_id = {f.item_id: f for f in raw_formulas}
    table_by_id = {t.item_id: t for t in raw_tables}
    sub_by_id = {s.item_id: s for s in raw_subsections}
    sec_by_id = {s.item_id: s for s in raw_sections}

    out_stream = args.out.open("w", encoding="utf-8") if args.out else sys.stdout

    def emit(obj: dict) -> None:
        out_stream.write(json.dumps(obj, ensure_ascii=False) + "\n")

    release_num = version.split("-")[0]
    release_date = built_at[:10]
    bibtex_str = (
        "@misc{NIST:DLMF,\n"
        '  key = "{\\relax DLMF}",\n'
        '  title = "{NIST Digital Library of Mathematical Functions}",\n'
        f'  howpublished = "\\url{{https://dlmf.nist.gov/}}, Release {release_num} of {release_date}",\n'
        '  url = "https://dlmf.nist.gov/",\n'
        '  note = "F.~W.~J. Olver, A.~B. {Olde Daalhuis}, D.~W. Lozier, B.~I. Schneider, '
        'R.~F. Boisvert, C.~W. Clark, B.~R. Miller, B.~V. Saunders, H.~S. Cohl, and M.~A. McClain, eds."\n'
        "}"
    )
    emit(
        {
            "record": "manifest",
            "name": "dlmf",
            "kind": "corpus",
            "version": version,
            "built_at": built_at,
            "cite_key": "NIST:DLMF",
            "bibtex": bibtex_str,
            "citation": (
                f"F. W. J. Olver, A. B. Olde Daalhuis, D. W. Lozier, B. I. Schneider, "
                f"R. F. Boisvert, C. W. Clark, B. R. Miller, B. V. Saunders, H. S. Cohl, "
                f"and M. A. McClain, eds., NIST Digital Library of Mathematical Functions, "
                f"https://dlmf.nist.gov/, Release {release_num} of {release_date}."
            ),
            "url_template": "https://dlmf.nist.gov/{id}",
            "locator_template": "§{id}",
        }
    )
    emit(
        {
            "record": "scope",
            "scope_id": "root",
            "standing_assumptions": (
                "NIST DLMF standing conventions: $\\mathrm{i} = \\sqrt{-1}$, "
                "$\\mathrm{e} = \\exp(1)$, $\\ln z$ and fractional powers take their principal values "
                "unless stated otherwise, and $\\operatorname{ph} z$ denotes the phase (argument). "
                "Olver's regularized hypergeometric notations $\\mathbf{F}(a,b;c;z) = "
                "{{}_{2}F_{1}}(a,b;c;z)/\\Gamma(c)$ and $\\mathbf{M}(a,b,z) = M(a,b,z)/\\Gamma(b)$ "
                "are entire in their parameters. Each chapter's §N.1 Special Notation governs "
                "local parameter ranges alongside the convergence and branch-cut constraints attached "
                "to individual formulas."
            ),
            "defaults": {
                "dlmf_release": release_num,
                "branch_cut": "principal_value",
                "hypergeometric_bold_F": "regularized_2F1_over_Gamma_c",
                "hypergeometric_bold_M": "regularized_1F1_over_Gamma_b",
            },
            "symbols": [
                {"stem": stem, "tex": tex, "typst": typst, "definition": defn}
                for (stem, tex, typst, defn) in DLMF_SYMBOLS
            ],
        }
    )

    emitted_links: set[tuple[str, str, str]] = set()
    link_count = 0

    def emit_links(from_id: str, refs: list[tuple[str, str]], relation: str) -> None:
        nonlocal link_count
        for target, anchor in refs:
            if target == from_id or target not in valid_ids:
                continue
            key = (from_id, target, relation)
            if key in emitted_links:
                continue
            emitted_links.add(key)
            emit({"record": "link", "from_id": from_id, "to_id": target, "relation": relation, "anchor_text": anchor[:120]})
            link_count += 1

    # Precompute collision-free titles across all items (zero duplicate titles corpus-wide)
    title_counts: dict[str, int] = {}
    for ch in chapters:
        if ch in ch_info:
            ct = f"Chapter {ch}: {ch_info[ch][0]}"
            title_counts[ct] = title_counts.get(ct, 0) + 1
    for s in raw_sections:
        st = f"§{s.sec_id} {s.title}"
        title_counts[st] = title_counts.get(st, 0) + 1
    for sub in raw_subsections:
        st = f"§{sub.sec_id}({sub.sub_id}) {sub.title}"
        title_counts[st] = title_counts.get(st, 0) + 1
    raw_formula_titles: dict[str, str] = {}
    for f in raw_formulas:
        ft = make_formula_title(f)
        raw_formula_titles[f.item_id] = ft
        title_counts[ft] = title_counts.get(ft, 0) + 1
    formula_title_by_id: dict[str, str] = {}
    for f in raw_formulas:
        ft = raw_formula_titles[f.item_id]
        suffix = f" ({f.eq_num})"
        if title_counts.get(ft, 0) > 1 and not ft.endswith(suffix):
            ft = f"{ft}{suffix}"
        formula_title_by_id[f.item_id] = ft

    # Pass 2a: Chapter items
    for ch in chapters:
        if ch not in ch_info:
            continue
        ch_title, sec_list = ch_info[ch]
        ch_id = str(ch)
        ch_notes: list[str] = []
        ch_path = cache_dir / f"{ch}.html"
        if ch_path.is_file():
            ch_dom = parse_html(ch_path.read_text(encoding="utf-8", errors="replace"))
            ch_sec_node = ch_dom.find_first(tag="section", cls="ltx_chapter")
            if ch_sec_node is not None:
                c_rend = Renderer(ch_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=ch_id)
                c_notes, _k, _d = extract_info_metadata(ch_sec_node, c_rend)
                ch_notes.extend(c_notes)
        toc_lines = [f"- [[@self/{sid}|§{sid} {sec_by_id[sid].title}]]" for sid in sec_list if sid in sec_by_id]
        emit(
            {
                "record": "item",
                "id": ch_id,
                "slug": ch_id,
                "kind": "entry",
                "title": f"Chapter {ch}: {ch_title}",
                "statement": "\n".join(toc_lines) if toc_lines else f"Chapter {ch}: {ch_title}.",
                "proof": "",
                "notes": "\n\n".join(ch_notes),
                "scope_id": "root",
                "locator": f"Ch. {ch} · {chapter_facet(ch, ch_title)}",
                "aliases": [f"Ch. {ch}", f"Chapter {ch}", ch_title],
                "state": "corpus",
                "exported": True,
            }
        )
        emit({"record": "external_ref", "item_id": ch_id, "authority": "dlmf", "ref_key": f"Ch.{ch}"})
        if ch_notes:
            emit_links(ch_id, extract_wikilinks("\n\n".join(ch_notes)), "notes_ref")

    def formula_toc_line(eid: str) -> str:
        fobj = formula_by_id[eid]
        ftitle = formula_title_by_id.get(eid, make_formula_title(fobj))
        suffix = f" ({fobj.eq_num})"
        disp = ftitle[: -len(suffix)] if ftitle.endswith(suffix) else ftitle
        return f"- [[@self/{eid}|({fobj.eq_num})]] {disp}"

    # Pass 2b: Section items
    for s in raw_sections:
        stmt_refs: list[tuple[str, str]] = []
        s_rend = Renderer(s.sec_id, anchor_to_item, valid_ids, stmt_refs, inline_eq_links=True, self_item_id=s.item_id)
        n_rend = Renderer(s.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=s.item_id)
        sec_prose = extract_entry_prose(s.node, s_rend)
        sec_notes, sec_kws, sec_defs = extract_info_metadata(s.node, n_rend)
        for pnode in s.child_para_nodes:
            ph_lbl = clean_heading_text(pnode)
            eq_free = not pnode_has_numbered_eq(pnode)
            p_notes, p_kws, p_defs = extract_info_metadata(
                pnode, n_rend, errata_only=not eq_free, heading_label=ph_lbl
            )
            sec_notes.extend(x for x in p_notes if x not in sec_notes)
            sec_kws.extend(p_kws)
            sec_defs.extend(p_defs)
        notes_refs = extract_wikilinks("\n\n".join(sec_notes))

        parts = []
        if sec_prose:
            parts.append(sec_prose)
        if s.subsection_ids:
            toc = [f"- [[@self/{sub_id}|§{s.sec_id}({sub_by_id[sub_id].sub_id}) {sub_by_id[sub_id].title}]]" for sub_id in s.subsection_ids]
            parts.append("**Subsections**\n\n" + "\n".join(toc))
        if s.direct_eq_ids:
            parts.append("**Formulas**\n\n" + "\n".join(formula_toc_line(eid) for eid in s.direct_eq_ids))
        if s.direct_tbl_ids:
            parts.append("**Tables**\n\n" + "\n".join(f"- [[@self/{tid}|Table {table_by_id[tid].tbl_num}]]" for tid in s.direct_tbl_ids))
        stmt = "\n\n".join(parts).strip() or f"§{s.sec_id} {s.title}."
        sec_notes.insert(0, f"**Chapter:** [[@self/{s.ch_num}|Chapter {s.ch_num}: {s.ch_title}]]")
        prose_targets = {t for t, _ in extract_wikilinks(sec_prose)}
        clean_stmt_refs = [(t, a) for t, a in stmt_refs if t in prose_targets]
        emit(
            {
                "record": "item",
                "id": s.item_id,
                "slug": s.item_id,
                "kind": "entry",
                "title": f"§{s.sec_id} {s.title}",
                "statement": stmt,
                "proof": "",
                "notes": "\n\n".join(sec_notes),
                "scope_id": "root",
                "locator": make_locator(f"§{s.sec_id}", s.ch_num, s.ch_title, s.title),
                "aliases": dedup_aliases([f"§{s.sec_id}", s.sec_id, f"DLMF {s.sec_id}", s.title] + sec_defs + sec_kws),
                "state": "corpus",
                "exported": True,
            }
        )
        emit({"record": "external_ref", "item_id": s.item_id, "authority": "dlmf", "ref_key": s.sec_id})
        emit_links(s.item_id, clean_stmt_refs, "ref")
        emit_links(s.item_id, notes_refs, "notes_ref")

    # Pass 2c: Subsection items
    for sub in raw_subsections:
        stmt_refs = []
        sub_rend = Renderer(sub.sec_id, anchor_to_item, valid_ids, stmt_refs, inline_eq_links=True, self_item_id=sub.item_id)
        n_rend = Renderer(sub.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=sub.item_id)
        sub_prose = extract_entry_prose(sub.node, sub_rend)
        sub_notes, sub_kws, sub_defs = extract_info_metadata(sub.node, n_rend)
        for pnode in sub.child_para_nodes:
            ph_lbl = clean_heading_text(pnode)
            eq_free = not pnode_has_numbered_eq(pnode)
            p_notes, p_kws, p_defs = extract_info_metadata(
                pnode, n_rend, errata_only=not eq_free, heading_label=ph_lbl
            )
            sub_notes.extend(x for x in p_notes if x not in sub_notes)
            sub_kws.extend(p_kws)
            sub_defs.extend(p_defs)
        notes_refs = extract_wikilinks("\n\n".join(sub_notes))

        parts = []
        if sub_prose:
            parts.append(sub_prose)
        if sub.eq_ids:
            parts.append("**Formulas**\n\n" + "\n".join(formula_toc_line(eid) for eid in sub.eq_ids))
        if sub.tbl_ids:
            parts.append("**Tables**\n\n" + "\n".join(f"- [[@self/{tid}|Table {table_by_id[tid].tbl_num}]]" for tid in sub.tbl_ids))
        stmt = "\n\n".join(parts).strip() or f"§{sub.sec_id}({sub.sub_id}) {sub.title}."
        sub_notes.insert(0, f"**Section:** [[@self/{sub.sec_id}|§{sub.sec_id} {sub.sec_heading}]]")
        prose_targets = {t for t, _ in extract_wikilinks(sub_prose)}
        clean_stmt_refs = [(t, a) for t, a in stmt_refs if t in prose_targets]
        emit(
            {
                "record": "item",
                "id": sub.item_id,
                "slug": sub.item_id,
                "kind": "entry",
                "title": f"§{sub.sec_id}({sub.sub_id}) {sub.title}",
                "statement": stmt,
                "proof": "",
                "notes": "\n\n".join(sub_notes),
                "scope_id": "root",
                "locator": make_locator(f"§{sub.sec_id}({sub.sub_id})", sub.ch_num, sub.ch_title, sub.sec_heading),
                "aliases": dedup_aliases([f"§{sub.sec_id}({sub.sub_id})", f"{sub.sec_id}.{sub.sub_id}", f"DLMF {sub.sec_id}({sub.sub_id})", sub.title] + sub_defs + sub_kws),
                "state": "corpus",
                "exported": True,
            }
        )
        emit({"record": "external_ref", "item_id": sub.item_id, "authority": "dlmf", "ref_key": f"{sub.sec_id}({sub.sub_id})"})
        emit_links(sub.item_id, clean_stmt_refs, "ref")
        emit_links(sub.item_id, notes_refs, "notes_ref")

    # Pass 2d: Formula items (and moved/removed tombstones)
    emitted_formulas = 0
    emitted_tombstones = 0
    for f in raw_formulas:
        f_rend = Renderer(f.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=f.item_id)
        n_rend = Renderer(f.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=f.item_id)

        eq_tex, constraints = extract_equation_rows_tex_and_constraints(f.tr_nodes, f_rend)
        fallback_notice = ""
        if not eq_tex:
            notice_parts: list[str] = []
            for tr in f.tr_nodes:
                if tr.find_first(cls="ltx_info") is not None or tr.find_first(cls="ltx_constraint") is not None:
                    continue
                for td in tr.direct_children(tag="td"):
                    if td.has_class("ltx_eqn_eqno") or td.has_class("ltx_eqn_center_padleft") or td.has_class("ltx_eqn_center_padright"):
                        continue
                    txt = clean_prose_md(f_rend.render_children(td))
                    if txt:
                        notice_parts.append(txt)
            fallback_notice = " ".join(notice_parts).strip()
            if not fallback_notice:
                continue

        if eq_tex:
            for tr in f.group_constraints_trs:
                for sp in tr.find_all(tag="span", cls="ltx_constraint"):
                    txt = clean_prose_md(collapse_ws(f_rend.render_children(sp)))
                    if txt and txt not in constraints:
                        constraints.append(txt)

        # Sentence-split adjacent lead/trail prose so inter-equation prose never bleeds
        lead_raw = clean_prose_md(" ".join(f_rend.render(n) for n in f.lead_nodes))
        trail_raw = clean_prose_md(" ".join(f_rend.render(n) for n in f.trail_nodes))
        lead_md = ""
        trail_md = ""
        if eq_tex:
            if f.prev_sibling_eqs and lead_raw:
                _, lead_md = split_inter_eq_prose(lead_raw)
            else:
                lead_md = lead_raw

            if f.next_sibling_eqs and trail_raw:
                trail_md, _ = split_inter_eq_prose(trail_raw)
                # Preserve short bare trailing `where`/`with`/`here` by linking the next sibling equation
                if not trail_md and re.match(r"^(?:where|with|here)\b", trail_raw, re.I):
                    sib_str = format_sibling_refs(f.next_sibling_eqs, valid_ids)
                    if sib_str:
                        kw = trail_raw.strip().rstrip(":,;.").split()[0].lower()
                        if kw == "where":
                            trail_md = f"Where terms are defined in {sib_str}."
                        elif kw == "with":
                            trail_md = f"With definitions in {sib_str}."
                        else:
                            trail_md = f"See {sib_str} for local definitions."
            else:
                trail_md = trail_raw

            # For equationgroup members before the last row, drop forward-looking "In the next ..." tails
            if f.is_group_member and f.group_member_idx + 1 < f.group_member_count and trail_md:
                sents = split_sentences_md(trail_md)
                sents = [st for st in sents if not re.match(r"^(?:In the next|For the next|Next,)\b", st, re.I)]
                trail_md = clean_prose_md(" ".join(sents))

            # Merge short lowercase continuation (e.g. `$n$ fixed.` in 26.8.E41) into comma-terminated constraints
            if constraints and trail_md and constraints[-1].rstrip().endswith(",") and len(trail_md) <= 80 and trail_md[0] in "$a-z(":
                c_head = clean_condition_line(" ".join(constraints))
                constraints = [f"{c_head}, {trail_md}"]
                trail_md = ""

            # Clean bare lead-in connectives (`and`, `with`, `Then`) into crisp sibling context link
            if lead_md and BARE_CONNECTIVE_RE.match(lead_md.strip()):
                if f.prev_sibling_eqs:
                    prev_str = format_sibling_refs(f.prev_sibling_eqs, valid_ids)
                    lead_md = f"Continued from {prev_str}:" if prev_str else ""
                else:
                    lead_md = ""

            # Prepend shared self-contained opening hypothesis across sibling equations (e.g. 21.2.E10, 21.3.E5, 33.9.E4)
            if f.shared_lead_nodes:
                sh_md = clean_prose_md(" ".join(f_rend.render(n) for n in f.shared_lead_nodes))
                if sh_md and sh_md not in lead_md:
                    if not lead_md:
                        lead_md = sh_md
                    elif sh_md.endswith("."):
                        lead_md = f"{sh_md}\n\n{lead_md}"
                    elif lead_md.startswith("Continued from "):
                        lead_md = f"{sh_md} c{lead_md[1:]}"
                    elif lead_md[0].islower() or lead_md[0] == "$":
                        lead_md = f"{sh_md} {lead_md}"
                    else:
                        lead_md = f"{sh_md[:-1] if sh_md.endswith(',') else sh_md}.\n\n{lead_md}"

            # Prepend cross-ltx_para incomplete lead-in (e.g. 15.10.E8, 15.11.E7, 11.6.E7); skip bare connectives like `and`
            if f.prev_para_tail_node is not None and not lead_md:
                pp_md = clean_prose_md(f_rend.render(f.prev_para_tail_node))
                if pp_md and not BARE_CONNECTIVE_RE.match(pp_md.strip()):
                    _, pp_lead = split_inter_eq_prose(pp_md)
                    cand_pp = pp_lead or pp_md
                    if not BARE_CONNECTIVE_RE.match(cand_pp.strip()):
                        lead_md = cand_pp

            # Capture cross-ltx_para prose `where ...` continuation (e.g. 10.17.E15)
            if not trail_md and f.next_para_where_node is not None:
                nw_md = clean_prose_md(f_rend.render(f.next_para_where_node))
                nw_sents = split_sentences_md(nw_md)
                if nw_sents and re.match(r"^where\b", nw_sents[0]):
                    trail_md = nw_sents[0]

            # Clean bare dangling trailing stub when not already linked
            if trail_md and (BARE_CONNECTIVE_RE.match(trail_md.strip()) or re.search(r"\b(?:and where|where|with|defined by|given by)$", trail_md.strip(), re.I)):
                target_eq = f.next_sibling_eqs if f.next_sibling_eqs else ([f.next_para_where_eq] if f.next_para_where_eq else [])
                sib_str = format_sibling_refs(target_eq, valid_ids)
                if sib_str:
                    if BARE_CONNECTIVE_RE.match(trail_md.strip()):
                        trail_md = f"See {sib_str}."
                    else:
                        trail_md = f"{trail_md.rstrip()} {sib_str}."
                elif BARE_CONNECTIVE_RE.match(trail_md.strip()):
                    trail_md = ""
            elif not trail_md and f.next_para_where_eq is not None and f.next_para_where_eq[0] in valid_ids:
                wid, wnum = f.next_para_where_eq
                trail_md = f"See also ([[@self/{wid}|{wnum}]]) for local definitions."

        f_notes, f_kws, f_defs = extract_info_metadata(f.info_root, n_rend)
        notes_refs = extract_wikilinks("\n\n".join(f_notes))

        parts = []
        if lead_md and eq_tex:
            parts.append(lead_md)
        parts.append(f"$$\n{eq_tex}\n$$" if eq_tex else fallback_notice)
        if constraints:
            parts.append("**Conditions:** " + clean_condition_line(" ".join(constraints)))
        if trail_md and eq_tex:
            parts.append(trail_md)
        if eq_tex and f.standing_sentences:
            # Surface section/subsection standing constraints (e.g. `Throughout this subsection s ≠ 1.`)
            new_s = [st for st in f.standing_sentences if st not in " ".join(parts)]
            if new_s:
                parts.append("**Standing assumption:** " + " ".join(new_s))
        stmt = "\n\n".join(parts).strip()
        stmt_refs = extract_wikilinks(stmt)

        parent_id = f"{f.sec_id}.{f.sub_id}" if f.sub_id else f.sec_id
        parent_lbl = f"§{f.sec_id}({f.sub_id}) {f.sub_heading}" if f.sub_id else f"§{f.sec_id} {f.sec_heading}"
        f_notes.insert(0, f"**Context:** [[@self/{parent_id}|{parent_lbl}]]")
        sec_obj = sec_by_id.get(f.sec_id)
        if sec_obj and sec_obj.has_caveat_para and f.sub_id:
            f_notes.insert(1, f"**Section note:** [[@self/{f.sec_id}|§{f.sec_id} ({sec_obj.caveat_heading})]]")

        title = formula_title_by_id.get(f.item_id, make_formula_title(f))
        item_kind = "formula"
        if not eq_tex:
            item_kind = "entry"
            tag = "[Removed]" if fallback_notice.lower().startswith("removed") else ("[Moved]" if fallback_notice.lower().startswith("moved") else "[See ref]")
            title = f"{title} {tag}"
        aliases_raw = [f.eq_num, f"({f.eq_num})", f.item_id, f"DLMF {f.eq_num}"]
        if f.para_heading and f.para_heading != title:
            aliases_raw.append(f.para_heading)
        aliases_raw.extend(f_defs)
        aliases_raw.extend(f_kws)
        aliases_raw.extend(f.extra_keywords)

        emit(
            {
                "record": "item",
                "id": f.item_id,
                "slug": f.item_id,
                "kind": item_kind,
                "title": title,
                "statement": stmt,
                "proof": "",
                "notes": "\n\n".join(f_notes),
                "scope_id": "root",
                "locator": make_locator(f"§{f.eq_num}", f.ch_num, f.ch_title, f.sec_heading),
                "aliases": dedup_aliases(aliases_raw),
                "state": "corpus",
                "exported": True,
            }
        )
        emit({"record": "external_ref", "item_id": f.item_id, "authority": "dlmf", "ref_key": f.eq_num})
        emit_links(f.item_id, stmt_refs, "statement_ref")
        emit_links(f.item_id, notes_refs, "notes_ref")
        if eq_tex:
            emitted_formulas += 1
        else:
            emitted_tombstones += 1

    # Pass 2e: Table items
    for t in raw_tables:
        t_rend = Renderer(t.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=t.item_id)
        n_rend = Renderer(t.sec_id, anchor_to_item, valid_ids, record_refs=False, self_item_id=t.item_id)
        cap_md = clean_prose_md(t_rend.render_children(t.caption_node)) if t.caption_node is not None else ""
        ctx_md = clean_prose_md(t_rend.render(t.context_para_node)) if t.context_para_node is not None else ""
        tbl_md = t_rend.render_tabular(t.table_node)
        if not tbl_md:
            continue
        t_notes, t_kws, t_defs = extract_info_metadata(t.fig_node, n_rend)
        notes_refs = extract_wikilinks("\n\n".join(t_notes))
        parent_id = f"{t.sec_id}.{t.sub_id}" if t.sub_id else t.sec_id
        parent_lbl = f"§{t.sec_id}({t.sub_id}) {t.sub_heading}" if t.sub_id else f"§{t.sec_id} {t.sec_heading}"
        t_notes.insert(0, f"**Context:** [[@self/{parent_id}|{parent_lbl}]]")

        plain_cap = collapse_ws(node_to_plain_text(t.caption_node)) if t.caption_node else ""
        plain_cap = re.sub(r"^Table\s+[0-9._]+:\s*", "", plain_cap).rstrip(".")
        title = f"Table {t.tbl_num}: {plain_cap}" if plain_cap else f"Table {t.tbl_num}"
        if len(title) > 120:
            title = title[:117].rstrip() + "..."
        stmt_parts = [p for p in (cap_md, ctx_md, tbl_md) if p]
        stmt = "\n\n".join(stmt_parts).strip()
        stmt_refs = extract_wikilinks(stmt)
        emit(
            {
                "record": "item",
                "id": t.item_id,
                "slug": t.item_id,
                "kind": "table",
                "title": title,
                "statement": stmt,
                "proof": "",
                "notes": "\n\n".join(t_notes),
                "scope_id": "root",
                "locator": make_locator(f"Table {t.tbl_num}", t.ch_num, t.ch_title, t.sec_heading),
                "aliases": dedup_aliases([f"Table {t.tbl_num}", t.item_id, f"DLMF Table {t.tbl_num}"] + t_defs + t_kws),
                "state": "corpus",
                "exported": True,
            }
        )
        emit({"record": "external_ref", "item_id": t.item_id, "authority": "dlmf", "ref_key": f"Table {t.tbl_num}"})
        emit_links(t.item_id, stmt_refs, "statement_ref")
        emit_links(t.item_id, notes_refs, "notes_ref")

    if args.out:
        out_stream.close()

    print(
        f"[convert-dlmf] version={version} chapters={len(ch_info)} sections={len(raw_sections)} "
        f"subsections={len(raw_subsections)} formulas={emitted_formulas} tombstones={emitted_tombstones} "
        f"tables={len(raw_tables)} links={link_count}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
