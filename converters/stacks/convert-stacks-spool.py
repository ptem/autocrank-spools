#!/usr/bin/env python3
"""Convert a local checkout of the Stacks Project (https://github.com/stacks/stacks-project)
into autocrank's JSONL spool interchange format.

Uses a mode-aware TeX lexer (Prose vs InlineMath vs DisplayMath vs Diagram vs Footnote) so
math-mode macros (such as ``\\etale``), nested prose formatting, footnotes, cross-references,
numbered lists, multi-proof blocks, and ``\\xymatrix`` commutative diagrams lower cleanly
without leaking raw TeX or breaking KaTeX.

Usage:
    python3 scripts/convert-stacks-spool.py /path/to/stacks-project \\
        | autocrank spool import - -o stacks.spool
    autocrank spool lint stacks.spool --strict
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ENV_NAMES = (
    "theorem",
    "proposition",
    "lemma",
    "definition",
    "example",
    "remark",
    "remarks",
    "situation",
    "exercise",
)

# Curated KaTeX-safe preamble macros extracted from Stacks Project preamble.tex.
# Includes \etale and \proetale so math-mode subscripts like S_\etale render cleanly in KaTeX.
STACKS_SYMBOLS = [
    ("Spec", r"\mathop{\mathrm{Spec}}", "Spec", "Prime spectrum of a commutative ring"),
    ("Hom", r"\mathop{\mathrm{Hom}}\nolimits", "Hom", "Set or group of morphisms"),
    ("Ext", r"\mathop{\mathrm{Ext}}\nolimits", "Ext", "Ext groups"),
    ("SheafHom", r"\mathop{\mathcal{H}\!\mathit{om}}\nolimits", "cal(H)om", "Internal sheaf Hom"),
    ("SheafExt", r"\mathop{\mathcal{E}\!\mathit{xt}}\nolimits", "cal(E)xt", "Sheaf Ext"),
    ("Sch", r"\mathit{Sch}", "Sch", "Category of schemes"),
    ("Mor", r"\mathop{\mathrm{Mor}}\nolimits", "Mor", "Set of morphisms"),
    ("Ob", r"\mathop{\mathrm{Ob}}\nolimits", "Ob", "Objects of a category"),
    ("Sh", r"\mathop{\mathit{Sh}}\nolimits", "Sh", "Category of sheaves"),
    ("NL", r"\mathop{N\!L}\nolimits", "NL", "Naive cotangent complex"),
    ("CH", r"\mathop{\mathrm{CH}}\nolimits", "CH", "Chow group"),
    ("QCoh", r"\mathit{QCoh}", "QCoh", "Quasi-coherent modules"),
    ("Ker", r"\mathop{\mathrm{Ker}}", "Ker", "Kernel"),
    ("Im", r"\mathop{\mathrm{Im}}", "Im", "Image"),
    ("Coker", r"\mathop{\mathrm{Coker}}", "Coker", "Cokernel"),
    ("Coim", r"\mathop{\mathrm{Coim}}", "Coim", "Coimage"),
    ("Pic", r"\mathop{\mathrm{Pic}}\nolimits", "Pic", "Picard group"),
    ("Picardstack", r"\mathcal{P}\!\mathit{ic}", "cal(P)ic", "Picard stack"),
    ("Picardfunctor", r"\mathrm{Pic}", "Pic", "Picard functor"),
    ("QCohstack", r"\mathcal{QC}\!\mathit{oh}", "cal(QC)oh", "Stack of quasi-coherent modules"),
    ("Cohstack", r"\mathcal{C}\!\mathit{oh}", "cal(C)oh", "Stack of coherent modules"),
    ("Spacesstack", r"\mathcal{S}\!\mathit{paces}", "cal(S)paces", "Stack of algebraic spaces"),
    ("Quotfunctor", r"\mathrm{Quot}", "Quot", "Quot functor"),
    ("Hilbfunctor", r"\mathrm{Hilb}", "Hilb", "Hilbert functor"),
    ("Curvesstack", r"\mathcal{C}\!\mathit{urves}", "cal(C)urves", "Stack of curves"),
    ("Polarizedstack", r"\mathcal{P}\!\mathit{olarized}", "cal(P)olarized", "Stack of polarized schemes"),
    ("Complexesstack", r"\mathcal{C}\!\mathit{omplexes}", "cal(C)omplexes", "Stack of complexes"),
    ("Deformationcategory", r"\mathcal{D}\!\mathit{ef}", "cal(D)ef", "Deformation category"),
    ("etale", r"\mathrm{\acute{e}tale}", "etale", "Étale topology or site subscript"),
    ("proetale", r"\mathrm{pro\text{-}\acute{e}tale}", "pro-etale", "Pro-étale topology or site subscript"),
    ("colim", r"\mathop{\mathrm{colim}}", "colim", "Colimit"),
]

BLOCK_START_RE = re.compile(
    r"\\begin\{(?P<env>" + "|".join(ENV_NAMES) + r")\}"
    r"|(?P<sec_cmd>\\section\{)"
)
NEXT_STRUCT_BOUNDARY_RE = re.compile(
    r"\\begin\{(?:" + "|".join(ENV_NAMES) + r")\}"
    r"|\\(?:sub)?section\{"
    r"|\\input\{chapters\}"
    r"|\\end\{document\}"
)
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq)?ref\{([^}]+)\}")
STRIP_ENV_RE = re.compile(
    r"\\begin\{(reference|history|slogan)\}(.*?)\\end\{\1\}", re.DOTALL
)
REF_NOUN_FOLD_RE = re.compile(
    r"\b(Lemma|Theorem|Proposition|Definition|Remark|Remarks|Example|Situation|Section|Equation|Exercise)"
    r"\s+\[\[@self/([A-Za-z0-9_-]+)\|Tag \2\]\]"
)
DISPLAY_ENV_OPEN_RE = re.compile(
    r"\\begin\{(equation|align|eqnarray|gather|multline)(\*?)\}"
)
UNBRACED_ACCENT_SCRIPT_RE = re.compile(r"([_^])([^\x00-\x7f])")
KERN_SCRIPT_RE = re.compile(r"(\\[,;:!])([_^])")
MATH_LINEBREAK_RE = re.compile(r"\\linebreak(?:\[\d+\])?")
XY_SPACING_DIM_RE = re.compile(
    r"^-?\d+(?:\.\d+)?\s*(?:ex|em|pt|pc|px|mm|cm|in|mu|sp)$", re.IGNORECASE
)
ROMAN_NUMERAL_RE = re.compile(r"\\romannumeral\s*(\d+)")
LIST_TOK_RE = re.compile(
    r"\\begin\{(enumerate|itemize)\}(?:\[[^\]]*\])?"
    r"|\\end\{(enumerate|itemize)\}"
    r"|\\setcounter\{enumi\}\{(\d+)\}"
    r"|^[ \t]*\\item(?:\[([^\]]*)\])?[ \t]*",
    re.MULTILINE,
)

TEX_PROSE_ACCENTS: tuple[tuple[str, str], ...] = (
    # Caron (\v)
    (r"{\v C}", "Č"), (r"\v{C}", "Č"),
    (r"{\v c}", "č"), (r"\v{c}", "č"),
    (r"{\v S}", "Š"), (r"\v{S}", "Š"),
    (r"{\v s}", "š"), (r"\v{s}", "š"),
    (r"{\v Z}", "Ž"), (r"\v{Z}", "Ž"),
    (r"{\v z}", "ž"), (r"\v{z}", "ž"),
    (r"{\v R}", "Ř"), (r"\v{R}", "Ř"),
    (r"{\v r}", "ř"), (r"\v{r}", "ř"),
    (r"{\v n}", "ň"), (r"\v{n}", "ň"),
    (r"{\v e}", "ě"), (r"\v{e}", "ě"),
    # Acute (\')
    (r"{\'e}", "é"), (r"\'{e}", "é"), (r"\'e", "é"),
    (r"{\'E}", "É"), (r"\'{E}", "É"), (r"\'E", "É"),
    (r"{\'a}", "á"), (r"\'{a}", "á"), (r"\'a", "á"),
    (r"{\'A}", "Á"), (r"\'{A}", "Á"), (r"\'A", "Á"),
    (r"{\'o}", "ó"), (r"\'{o}", "ó"), (r"\'o", "ó"),
    (r"{\'O}", "Ó"), (r"\'{O}", "Ó"), (r"\'O", "Ó"),
    (r"{\'u}", "ú"), (r"\'{u}", "ú"), (r"\'u", "ú"),
    (r"{\'U}", "Ú"), (r"\'{U}", "Ú"), (r"\'U", "Ú"),
    (r"{\'{\i}}", "í"), (r"\'{\i}", "í"), (r"{\'i}", "í"), (r"\'{i}", "í"), (r"\'i", "í"),
    (r"{\'c}", "ć"), (r"\'{c}", "ć"), (r"\'c", "ć"),
    (r"{\'n}", "ń"), (r"\'{n}", "ń"), (r"\'n", "ń"),
    (r"{\'s}", "ś"), (r"\'{s}", "ś"), (r"\'s", "ś"),
    (r"{\'z}", "ź"), (r"\'{z}", "ź"), (r"\'z", "ź"),
    (r"{\'y}", "ý"), (r"\'{y}", "ý"), (r"\'y", "ý"),
    # Grave (\`)
    (r"{\`e}", "è"), (r"\`{e}", "è"), (r"\`e", "è"),
    (r"{\`E}", "È"), (r"\`{E}", "È"), (r"\`E", "È"),
    (r"{\`a}", "à"), (r"\`{a}", "à"), (r"\`a", "à"),
    (r"{\`A}", "À"), (r"\`{A}", "À"), (r"\`A", "À"),
    (r"{\`o}", "ò"), (r"\`{o}", "ò"), (r"\`o", "ò"),
    (r"{\`u}", "ù"), (r"\`{u}", "ù"), (r"\`u", "ù"),
    # Circumflex (\^)
    (r"{\^e}", "ê"), (r"\^{e}", "ê"), (r"\^e", "ê"),
    (r"{\^a}", "â"), (r"\^{a}", "â"), (r"\^a", "â"),
    (r"{\^o}", "ô"), (r"\^{o}", "ô"), (r"\^o", "ô"),
    (r"{\^u}", "û"), (r"\^{u}", "û"), (r"\^u", "û"),
    (r"{\^{\i}}", "î"), (r"\^{\i}", "î"), (r"{\^i}", "î"), (r"\^i", "î"),
    # Diaeresis (\")
    (r"{\"o}", "ö"), (r"\"{o}", "ö"), (r"\"o", "ö"),
    (r"{\"O}", "Ö"), (r"\"{O}", "Ö"), (r"\"O", "Ö"),
    (r"{\"u}", "ü"), (r"\"{u}", "ü"), (r"\"u", "ü"),
    (r"{\"U}", "Ü"), (r"\"{U}", "Ü"), (r"\"U", "Ü"),
    (r"{\"a}", "ä"), (r"\"{a}", "ä"), (r"\"a", "ä"),
    (r"{\"A}", "Ä"), (r"\"{A}", "Ä"), (r"\"A", "Ä"),
    (r"{\"e}", "ë"), (r"\"{e}", "ë"), (r"\"e", "ë"),
    (r"{\"{\i}}", "ï"), (r"\"{\i}", "ï"), (r"{\"i}", "ï"), (r"\"i", "ï"),
    # Tilde (\~) & Cedilla (\c)
    (r"{\~n}", "ñ"), (r"\~{n}", "ñ"), (r"\~n", "ñ"),
    (r"{\~a}", "ã"), (r"\~{a}", "ã"), (r"\~a", "ã"),
    (r"{\~o}", "õ"), (r"\~{o}", "õ"), (r"\~o", "õ"),
    (r"{\c c}", "ç"), (r"\c{c}", "ç"),
    (r"{\c C}", "Ç"), (r"\c{C}", "Ç"),
    (r"{\c s}", "ş"), (r"\c{s}", "ş"),
    # Special Nordic / Polish / German letters
    (r"{\o}", "ø"), (r"{\O}", "Ø"),
    (r"{\l}", "ł"), (r"{\L}", "Ł"),
    (r"{\ss}", "ß"),
    (r"{\ae}", "æ"), (r"{\AE}", "Æ"),
    (r"{\oe}", "œ"), (r"{\OE}", "Œ"),
    (r"{\aa}", "å"), (r"{\AA}", "Å"),
)


def int_to_roman_lower(n: int) -> str:
    if n <= 0:
        return str(n)
    vals = (
        (1000, "m"), (900, "cm"), (500, "d"), (400, "cd"),
        (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
        (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"),
    )
    out: list[str] = []
    rem = n
    for v, sym in vals:
        while rem >= v:
            out.append(sym)
            rem -= v
    return "".join(out)


def replace_tex_prose_accents(s: str) -> str:
    for src_seq, dst_ch in TEX_PROSE_ACCENTS:
        if src_seq in s:
            s = s.replace(src_seq, dst_ch)
    s = ROMAN_NUMERAL_RE.sub(lambda m: int_to_roman_lower(int(m.group(1))), s)
    s = re.sub(r"\\S(?![A-Za-z])", "§", s)
    s = re.sub(r"\\proetale\b", "pro-étale", s)
    s = re.sub(r"\\etale\b", "étale", s)
    s = s.replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#")
    return s


def strip_tex_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        # Find first unescaped % (preceded by an even number of backslashes).
        i = 0
        n = len(line)
        cut = -1
        while i < n:
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == "%":
                cut = i
                break
            i += 1
        if cut != -1:
            line = line[:cut]
        out.append(line)
    return "\n".join(out)


def load_tags(root: Path) -> dict[str, str]:
    """Return mapping full_label -> 4-char tag."""
    mapping: dict[str, str] = {}
    tags_file = root / "tags" / "tags"
    if not tags_file.is_file():
        raise FileNotFoundError(f"missing {tags_file}")
    for raw in tags_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "," not in line:
            continue
        tag, full_label = line.split(",", 1)
        mapping[full_label.strip()] = tag.strip()
    return mapping


def load_chapters(root: Path) -> list[tuple[str, str]]:
    """Return ordered (chapter_slug, chapter_title) pairs from chapters.tex."""
    ch_file = root / "chapters.tex"
    chapters: list[tuple[str, str]] = []
    seen: set[str] = set()
    if ch_file.is_file():
        txt = ch_file.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"\\hyperref\[([a-z0-9-]+)-section-phantom\]\{([^}]+)\}", txt):
            slug = m.group(1)
            title = clean_inline_tex(m.group(2))
            if (root / f"{slug}.tex").is_file() and slug not in seen:
                seen.add(slug)
                chapters.append((slug, title))
    return chapters


def detect_git_version(root: Path) -> tuple[str, str]:
    try:
        sha = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--short=8", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        iso = subprocess.check_output(
            ["git", "-C", str(root), "show", "-s", "--format=%cI", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        date = iso[:10]
        return f"{date}-{sha}", iso
    except Exception:
        return "0.1.0", "1970-01-01T00:00:00Z"


def build_stacks_bibtex(built_at: str) -> str:
    year = built_at[:4] if len(built_at) >= 4 and built_at[:4].isdigit() else "2026"
    return (
        "@misc{stacks-project,\n"
        "  author       = {The {Stacks project authors}},\n"
        "  title        = {The Stacks project},\n"
        "  howpublished = {\\url{https://stacks.math.columbia.edu}},\n"
        f"  year         = {{{year}}},\n"
        "}"
    )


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
    return n - 1


def find_balanced_bracket(s: str, open_idx: int) -> int:
    """Return index of closing `]` matching `[` at `open_idx`, respecting nested `[...]` and `{...}`."""
    if open_idx >= len(s) or s[open_idx] != "[":
        return -1
    b_depth = 0
    c_depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            c_depth += 1
        elif ch == "}":
            c_depth = max(0, c_depth - 1)
        elif c_depth == 0:
            if ch == "[":
                b_depth += 1
            elif ch == "]":
                b_depth -= 1
                if b_depth == 0:
                    return i
        i += 1
    return -1


def clean_inline_tex(
    s: str,
    chapter: str = "",
    label_to_tag: dict[str, str] | None = None,
) -> str:
    s = replace_tex_prose_accents(s)
    s = s.replace("``", '"').replace("''", '"').replace("~", " ")
    s = re.sub(r"\\ ", " ", s)
    if label_to_tag is not None:
        def _repl_ref(m: re.Match[str]) -> str:
            lbl = m.group(1).strip()
            tag = resolve_label(chapter, lbl, label_to_tag)
            return f"Tag {tag}" if tag else lbl

        s = re.sub(r"\\(?:eq)?ref\{([^}]+)\}", _repl_ref, s)
    s = re.sub(r"\\emph\{([^{}]*)\}", r"*\1*", s)
    s = re.sub(r"\\textit\{([^{}]*)\}", r"*\1*", s)
    s = re.sub(r"\\textbf\{([^{}]*)\}", r"**\1**", s)
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\url\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def resolve_label(chapter: str, raw_label: str, label_to_tag: dict[str, str]) -> str | None:
    lbl = raw_label.strip()
    if lbl in label_to_tag:
        return label_to_tag[lbl]
    prefixed = f"{chapter}-{lbl}"
    return label_to_tag.get(prefixed)


def _skip_xymatrix_modifiers(text: str, start: int) -> int:
    n = len(text)
    brace = start
    while brace < n:
        while brace < n and text[brace].isspace():
            brace += 1
        if brace >= n or text[brace] == "{":
            break
        if text[brace] == "@":
            brace += 1
            if brace >= n:
                break
            if text[brace] == "{":
                brace = find_balanced_brace(text, brace) + 1
            elif text[brace] in "([<":
                close_ch = {"(": ")", "[": "]", "<": ">"}[text[brace]]
                end_m = text.find(close_ch, brace + 1)
                brace = end_m + 1 if end_m != -1 else brace + 1
            else:
                brace += 1
                if brace < n and text[brace] == "=":
                    brace += 1
                    if brace < n and text[brace] == "{":
                        brace = find_balanced_brace(text, brace) + 1
                    else:
                        while brace < n and not text[brace].isspace() and text[brace] not in "@{":
                            brace += 1
                elif brace < n and text[brace] == "{":
                    brace = find_balanced_brace(text, brace) + 1
            continue
        if text[brace] == "\\" and brace + 1 < n:
            brace += 2
        else:
            brace += 1
    return brace


def extract_xymatrix_diagrams(text: str) -> tuple[str, list[str]]:
    """Extract all \\xymatrix{...} blocks (unwrapping enclosing \\vcenter, standalone \\left(...\\right),
    $$, \\[, equation*) into placeholders so math/prose passes never nest code fences inside math."""
    diagrams: list[str] = []
    out: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        idx = text.find(r"\xymatrix", pos)
        if idx == -1:
            out.append(text[pos:])
            break
        brace = _skip_xymatrix_modifiers(text, idx + len(r"\xymatrix"))
        if brace >= n or text[brace] != "{":
            out.append(text[pos : idx + len(r"\xymatrix")])
            pos = idx + len(r"\xymatrix")
            continue
        end_brace = find_balanced_brace(text, brace)
        diagram = text[idx : end_brace + 1].strip()
        start = idx
        end = end_brace + 1

        # Unwrap optional enclosing \vcenter{ ... }
        lead = text[pos:start]
        m_vc = re.search(r"\\vcenter\s*\{\s*$", lead)
        if m_vc:
            m_vc_close = re.match(r"\s*\}", text[end:])
            if m_vc_close:
                start = pos + m_vc.start()
                end += m_vc_close.end()
                lead = text[pos:start]

        # Unwrap optional enclosing \left( ... \right)[.,;:]? ONLY when the display block contains nothing else
        m_open = re.search(
            r"(\$\$|\\\[|\\begin\{equation\*?\})\s*(?:(?P<lp>\\left\()\s*)?$",
            lead,
        )
        if m_open:
            opener = m_open.group(1)
            has_lp = m_open.group("lp") is not None
            if opener == "$$":
                close_pat = r"\$\$"
            elif opener == r"\[":
                close_pat = r"\\\]"
            else:
                env_full = opener[len(r"\begin{") : -1]
                close_pat = r"\\end\{" + re.escape(env_full) + r"\}"
            if has_lp:
                full_close_pat = r"\s*\\right\)\s*[.,;:]?\s*" + close_pat
            else:
                full_close_pat = r"\s*" + close_pat
            m_close = re.match(full_close_pat, text[end:])
            if m_close:
                start = pos + m_open.start()
                end += m_close.end()
                lead = text[pos:start]

        out.append(lead)
        sentinel = f"\x00XY{len(diagrams)}\x00"
        diagrams.append(diagram)
        out.append(sentinel)
        pos = end

    return "".join(out), diagrams


def _split_top_level(s: str, sep: str, track_envs: bool = True) -> list[str]:
    """Split `s` on `sep` (`\\\\` or `&`) strictly outside `{...}` braces and nested `\\begin...\\end`."""
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    env_depth = 0
    i = 0
    n = len(s)
    slen = len(sep)
    while i < n:
        if track_envs and s.startswith(r"\begin{", i):
            env_depth += 1
            cur.append(r"\begin{")
            i += 7
            continue
        if track_envs and s.startswith(r"\end{", i):
            env_depth = max(0, env_depth - 1)
            cur.append(r"\end{")
            i += 5
            continue
        if depth == 0 and env_depth == 0 and s[i : i + slen] == sep:
            parts.append("".join(cur))
            cur = []
            i += slen
            continue
        if s[i] == "\\" and i + 1 < n:
            cur.append(s[i : i + 2])
            i += 2
            continue
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth = max(0, depth - 1)
        cur.append(s[i])
        i += 1
    parts.append("".join(cur))
    return parts


def _has_top_level_newline(inner: str) -> bool:
    """Return True if `inner` contains top-level `\\\\` outside braces and nested environments."""
    return len(_split_top_level(inner, r"\\", track_envs=True)) > 1


def normalize_eqnarray_to_align(inner: str) -> str:
    """Convert 3-column TeX eqnarray rows (`a & op & b`) to 2-column KaTeX align* rows (`a & op b`)."""
    s = re.sub(r"\\nonumber\b", "", inner)
    rows = _split_top_level(s, r"\\", track_envs=True)
    out_rows: list[str] = []
    for row in rows:
        cols = _split_top_level(row, "&", track_envs=True)
        if len(cols) >= 3:
            merged = cols[0].rstrip() + " & " + cols[1].strip() + " " + " & ".join(c.lstrip() for c in cols[2:])
            out_rows.append(merged)
        else:
            out_rows.append(row)
    return r"\\".join(out_rows)


def _fix_math_mode_etale_typo(s: str) -> str:
    """Replace math-mode `\\'etale` typos with `\\etale` while leaving text-mode `\\text{...\\'etale...}` intact."""
    if r"\'etale" not in s:
        return s
    out: list[str] = []
    i = 0
    n = len(s)
    text_cmd_re = re.compile(r"\\(?:text(?:rm|it|bf|sf|tt|up|sl)?|mbox|hbox)\{")
    while i < n:
        if s[i] == "\\":
            tm = text_cmd_re.match(s, i)
            if tm:
                end_b = find_balanced_brace(s, tm.end() - 1)
                out.append(s[i : end_b + 1])
                i = end_b + 1
                continue
            if s.startswith(r"\'etale", i) and (i + 7 >= n or not s[i + 7].isalpha()):
                out.append(r"\etale")
                i += 7
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def sanitize_math_inner(
    inner: str,
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
) -> str:
    """Keep math-mode TeX intact while lowering KaTeX-incompatible TeX idioms."""
    def repl_math_ref(m: re.Match[str]) -> str:
        lbl = m.group(1)
        tag = resolve_label(chapter, lbl, label_to_tag)
        if tag:
            if tag in item_tags:
                refs_out.append((tag, f"Tag {tag}"))
            return rf"\text{{Tag {tag}}}"
        return rf"\text{{{lbl}}}"

    s = REF_RE.sub(repl_math_ref, inner)
    # Remove LaTeX soft-break hints (\linebreak, \linebreak[0]) unsupported in KaTeX.
    s = MATH_LINEBREAK_RE.sub(" ", s)
    # Fix author typos like S_{affine, \'etale} in math mode without breaking \text{... \'etale ...}.
    s = _fix_math_mode_etale_typo(s)
    # KaTeX uses \S rather than \mathsection.
    s = re.sub(r"\\mathsection\b", r"\\S", s)
    # Guard kerning-command scripts (\!_\varphi, \,_V^u) which crash KaTeX 0.16 with internal group error.
    s = KERN_SCRIPT_RE.sub(r"\1{}\2", s)
    s = UNBRACED_ACCENT_SCRIPT_RE.sub(lambda m: f"{m.group(1)}{{\\text{{{m.group(2)}}}}}", s)
    return s


def _read_tex_atom(s: str, i: int) -> tuple[str, int] | None:
    n = len(s)
    while i < n and s[i].isspace():
        i += 1
    if i >= n:
        return None
    if s[i] == "{":
        end_b = find_balanced_brace(s, i)
        return s[i + 1 : end_b], end_b + 1
    if s[i] == "\\":
        j = i + 1
        if j < n and (s[j].isalpha() or s[j] == "@"):
            while j < n and (s[j].isalpha() or s[j] == "@"):
                j += 1
        elif j < n:
            j += 1
        return s[i:j], j
    return s[i], i + 1


def _read_xy_label_seq(s: str, i: int) -> tuple[str, int]:
    """Read one or more xy-pic arrow labels (^/-/(t)/atom or _/atom or |/atom) starting at i."""
    n = len(s)
    start = i
    while i < n:
        q = i
        while q < n and s[q].isspace():
            q += 1
        if q >= n or s[q] not in "^_|":
            break
        q += 1
        while q < n:
            if s[q] in "-<>":
                q += 1
                continue
            if s[q] == "!":
                q += 1
                if q < n and s[q] == "{":
                    q = find_balanced_brace(s, q) + 1
                continue
            if s[q] == "(":
                pe = s.find(")", q + 1)
                if pe != -1:
                    q = pe + 1
                    continue
            break
        atom = _read_tex_atom(s, q)
        if atom is None:
            break
        i = atom[1]
    return s[start:i], i


def _normalize_xy_arrows(inner: str) -> str:
    """Normalize valid xy-pic arrow idioms into canonical forms supported by autocrank comm-diagram.js:
      1. Space between `\\...twocell` and `_` (so JS `\\b` word-boundary matches).
      2. Crossing-break hops `\\ar'[d][dd]` -> `\\ar[dd]`.
      3. Labels placed before `[dir]` (`\\ar@<1ex>^{lbl}[r]`) -> `\\ar@<1ex>[r]^{lbl}`.
      4. Backtick turn chains (`\\ar `r[d] `d[l] ... [dll]`) -> curved `\\ar@/.../[dll]` with labels.
    """
    # 1. Insert space between twocell command and immediate `_`
    s = re.sub(r"(\\[rlud]+(?:upper|lower)?twocell)_", r"\1 _", inner)

    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s.startswith(r"\ar", i) and (i + 3 >= n or not s[i + 3].isalpha()):
            p = i + 3
            # 2. Hop arrows: \ar'[d][dd] -> \ar[dd]
            q = p
            while q < n and s[q].isspace():
                q += 1
            if q < n and s[q] == "'":
                q2 = q + 1
                while q2 < n and s[q2].isspace():
                    q2 += 1
                if q2 < n and s[q2] == "[":
                    end_hop = find_balanced_bracket(s, q2)
                    if end_hop != -1:
                        out.append(r"\ar")
                        i = end_hop + 1
                        continue

            # 4. Backtick turn arrows: \ar `r[d] `d[l]^p [dll]
            if q < n and s[q] == "`":
                tp = q
                turn_dirs: list[str] = []
                saved_labels: list[str] = []
                ok_turns = True
                while tp < n:
                    while tp < n and s[tp].isspace():
                        tp += 1
                    if tp < n and s[tp] == "`":
                        tp += 1
                        m_td = re.match(r"([rlud]+)", s[tp:])
                        if not m_td:
                            ok_turns = False
                            break
                        turn_dirs.append(m_td.group(1))
                        tp += m_td.end()
                        while tp < n and s[tp].isspace():
                            tp += 1
                        if tp < n and s[tp] == "[":
                            eb = find_balanced_bracket(s, tp)
                            if eb == -1:
                                ok_turns = False
                                break
                            tp = eb + 1
                        lbl_seg, tp2 = _read_xy_label_seq(s, tp)
                        if lbl_seg.strip():
                            saved_labels.append(lbl_seg.strip())
                        tp = tp2
                        continue
                    break
                while tp < n and s[tp].isspace():
                    tp += 1
                if ok_turns and turn_dirs and tp < n and s[tp] == "[":
                    end_dest = find_balanced_bracket(s, tp)
                    if end_dest != -1:
                        dest_dir = s[tp + 1 : end_dest].strip()
                        if re.fullmatch(r"[rlud]+", dest_dir):
                            # Snake connecting arrows (going right then down-left to [dll]) curve below;
                            # outer-right bypasses like [rrdd] curve above.
                            curve = "@/_1.5pc/" if ("l" in dest_dir and "d" in dest_dir) else "@/^2pc/"
                            lbl_tail = "".join(saved_labels)
                            out.append(f"\\ar{curve}[{dest_dir}]{lbl_tail}")
                            i = end_dest + 1
                            continue

            # 3. Label-before-direction: \ar(@...)* (^/_ label)+ [dir]
            # Walk @-modifiers first
            mp = p
            while mp < n:
                while mp < n and s[mp].isspace():
                    mp += 1
                if mp < n and s[mp] == "@":
                    mp += 1
                    if mp >= n:
                        break
                    if s[mp] == "{":
                        mp = find_balanced_brace(s, mp) + 1
                    elif s[mp] in "([<":
                        close_ch = {"(": ")", "[": "]", "<": ">"}[s[mp]]
                        end_m = s.find(close_ch, mp + 1)
                        mp = end_m + 1 if end_m != -1 else mp + 1
                    elif s[mp] == "/":
                        end_m = s.find("/", mp + 1)
                        mp = end_m + 1 if end_m != -1 else mp + 1
                    else:
                        mp += 1
                    continue
                break
            mods = s[p:mp]
            lp = mp
            while lp < n and s[lp].isspace():
                lp += 1
            if lp < n and s[lp] in "^_|":
                lbl_seg, after_lbl = _read_xy_label_seq(s, lp)
                dp = after_lbl
                while dp < n and s[dp].isspace():
                    dp += 1
                if dp < n and s[dp] == "[":
                    end_d = find_balanced_bracket(s, dp)
                    if end_d != -1 and re.fullmatch(r"[rlud]+", s[dp + 1 : end_d].strip()):
                        dest = s[dp : end_d + 1]
                        out.append(f"\\ar{mods}{dest}{lbl_seg.strip()}")
                        i = end_d + 1
                        continue

        out.append(s[i])
        i += 1
    return "".join(out)


def _brace_row_initial_brackets(inner: str) -> str:
    """Brace row-initial `[...]` immediately after top-level `\\\\` when `[...]` is a math node
    (e.g., `[X/G]`, `[U/R]`, `[n - 1]`, `[0]`) rather than a `\\\\[len]` spacing argument."""
    out: list[str] = []
    depth = 0
    env_depth = 0
    i = 0
    n = len(inner)
    while i < n:
        if inner.startswith(r"\begin{", i):
            env_depth += 1
            out.append(r"\begin{")
            i += 7
            continue
        if inner.startswith(r"\end{", i):
            env_depth = max(0, env_depth - 1)
            out.append(r"\end{")
            i += 5
            continue
        if depth == 0 and env_depth == 0 and inner[i : i + 2] == r"\\":
            out.append(r"\\")
            i += 2
            ws_start = i
            while i < n and inner[i].isspace():
                i += 1
            out.append(inner[ws_start:i])
            if i < n and inner[i] == "[":
                end_b = find_balanced_bracket(inner, i)
                if end_b != -1:
                    b_content = inner[i + 1 : end_b].strip()
                    if not XY_SPACING_DIM_RE.match(b_content):
                        out.append("{" + inner[i : end_b + 1] + "}")
                        i = end_b + 1
                        continue
            continue
        if inner[i] == "\\" and i + 1 < n:
            out.append(inner[i : i + 2])
            i += 2
            continue
        if inner[i] == "{":
            depth += 1
        elif inner[i] == "}":
            depth = max(0, depth - 1)
        out.append(inner[i])
        i += 1
    return "".join(out)


def clean_diagram_tex(
    diag: str,
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
) -> str:
    def repl_ref(m: re.Match[str]) -> str:
        lbl = m.group(1)
        tag = resolve_label(chapter, lbl, label_to_tag)
        if tag:
            if tag in item_tags:
                refs_out.append((tag, f"Tag {tag}"))
            return rf"\text{{Tag {tag}}}"
        return rf"\text{{{lbl}}}"

    s = REF_RE.sub(repl_ref, diag).strip()
    s = KERN_SCRIPT_RE.sub(r"\1{}\2", s)
    s = MATH_LINEBREAK_RE.sub(" ", s)
    s = _fix_math_mode_etale_typo(s)

    # Apply arrow normalization and row-initial bracket bracing strictly inside \xymatrix...{ BODY }
    m_xy = re.match(r"\\xymatrix\b", s)
    if m_xy:
        brace = _skip_xymatrix_modifiers(s, m_xy.end())
        if brace < len(s) and s[brace] == "{":
            end_b = find_balanced_brace(s, brace)
            prefix = s[: brace + 1]
            body = s[brace + 1 : end_b]
            suffix = s[end_b:]
            body = _normalize_xy_arrows(body)
            body = _brace_row_initial_brackets(body)
            s = prefix + body + suffix
    return s.strip()


def try_lower_embedded_xymatrix_to_katex(diag: str) -> str | None:
    """When a small `\\xymatrix` sits embedded inside a larger math expression (e.g.
    `\\text{Equalizer}(\\xymatrix{A \\ar@<1ex>[r] \\ar@<-1ex>[r] & B})` or
    `\\left\\{ \\vcenter{\\xymatrix{X' \\ar[d] & Y' \\ar[d] \\ar[l] \\ar[r] & Y \\ar[d] \\\\ ...}} \\right\\}`),
    lower it directly to native KaTeX so outer `align*` / `\\left(...\\right)` stay unbroken.
    Returns None if the diagram uses diagonals, curves, twocells, or long-range jumps."""
    m_xy = re.match(r"\\xymatrix\b", diag.strip())
    if not m_xy:
        return None
    s = diag.strip()
    brace = _skip_xymatrix_modifiers(s, m_xy.end())
    if brace >= len(s) or s[brace] != "{":
        return None
    end_b = find_balanced_brace(s, brace)
    body = s[brace + 1 : end_b]
    if "twocell" in body or "`" in body or r"\ar'" in body or "@/" in body:
        return None

    raw_rows = _split_top_level(body, r"\\", track_envs=True)
    # Strip trailing empty row caused by trailing \\
    if raw_rows and not raw_rows[-1].strip():
        raw_rows.pop()
    if not raw_rows:
        return None

    grid: list[list[str]] = []
    # edges[(r1, c1, r2, c2)] = list of labels ("" if unlabeled)
    edges: dict[tuple[int, int, int, int], list[str]] = {}
    ncols = 0

    for r_idx, raw_row in enumerate(raw_rows):
        raw_cols = _split_top_level(raw_row, "&", track_envs=True)
        ncols = max(ncols, len(raw_cols))
        row_nodes: list[str] = []
        for c_idx, cell in enumerate(raw_cols):
            node_parts: list[str] = []
            i = 0
            cn = len(cell)
            while i < cn:
                if cell.startswith(r"\ar", i) and (i + 3 >= cn or not cell[i + 3].isalpha()):
                    p = i + 3
                    # Skip @-modifiers (only allow shift @<...>, reject custom styles like @{-->})
                    while p < cn:
                        while p < cn and cell[p].isspace():
                            p += 1
                        if p < cn and cell[p] == "@":
                            p += 1
                            if p < cn and cell[p] == "<":
                                end_a = cell.find(">", p + 1)
                                if end_a == -1:
                                    return None
                                p = end_a + 1
                                continue
                            return None
                        break
                    if p >= cn or cell[p] != "[":
                        return None
                    end_d = find_balanced_bracket(cell, p)
                    if end_d == -1:
                        return None
                    dir_str = cell[p + 1 : end_d].strip()
                    if dir_str not in ("r", "l", "u", "d"):
                        return None
                    dr, dc = {"r": (0, 1), "l": (0, -1), "u": (-1, 0), "d": (1, 0)}[dir_str]
                    p = end_d + 1
                    lbl_seg, p = _read_xy_label_seq(cell, p)
                    lbl_clean = ""
                    if lbl_seg.strip():
                        # Extract single ^ or _ label atom
                        lm = re.match(r"^\s*[\^_](?:[-<>]|\([^)]*\)|!\{[^}]*\})*\s*", lbl_seg)
                        if not lm:
                            return None
                        atom = _read_tex_atom(lbl_seg, lm.end())
                        if atom is None or lbl_seg[atom[1] :].strip():
                            return None
                        lbl_clean = atom[0].strip()
                    edges.setdefault((r_idx, c_idx, r_idx + dr, c_idx + dc), []).append(lbl_clean)
                    i = p
                    continue
                node_parts.append(cell[i])
                i += 1
            row_nodes.append("".join(node_parts).strip())
        grid.append(row_nodes)

    nrows = len(grid)
    for row_nodes in grid:
        while len(row_nodes) < ncols:
            row_nodes.append("")

    # Validate all arrow targets are in bounds
    for (r1, c1, r2, c2) in edges:
        if not (0 <= r2 < nrows and 0 <= c2 < ncols):
            return None

    # Case 1: 1-row adjacent-column arrows (Equalizer, Coequalizer, Coker, cosk_1, simplicial)
    if nrows == 1:
        pieces: list[str] = []
        for c in range(ncols):
            pieces.append(grid[0][c])
            if c + 1 < ncols:
                r_lbls = edges.get((0, c, 0, c + 1), [])
                l_lbls = edges.get((0, c + 1, 0, c), [])
                nr, nl = len(r_lbls), len(l_lbls)
                if nr == 0 and nl == 0:
                    return None
                if nr == 1 and nl == 0:
                    pieces.append(f"\\xrightarrow{{{r_lbls[0]}}}" if r_lbls[0] else r"\longrightarrow")
                elif nr == 0 and nl == 1:
                    pieces.append(f"\\xleftarrow{{{l_lbls[0]}}}" if l_lbls[0] else r"\longleftarrow")
                elif all(not x for x in r_lbls + l_lbls):
                    if nr == 2 and nl == 0:
                        pieces.append(r"\rightrightarrows")
                    elif nr == 0 and nl == 2:
                        pieces.append(r"\leftleftarrows")
                    elif nr == 1 and nl == 1:
                        pieces.append(r"\rightleftarrows")
                    else:
                        stack = [r"\rightarrow"] * nr + [r"\leftarrow"] * nl
                        pieces.append(r"\mathrel{\substack{" + r" \\[-0.6ex] ".join(stack) + "}}")
                else:
                    return None
        return " ".join(p for p in pieces if p)

    # Case 2: Small rectilinear grid with unlabeled single cardinal arrows (e.g. 0BPA, 0BQ5)
    for lbls in edges.values():
        if len(lbls) != 1 or lbls[0]:
            return None
    # Reject opposing bidirectional arrows on the same edge for matrix lowering
    for (r1, c1, r2, c2) in edges:
        if (r2, c2, r1, c1) in edges:
            return None

    mat_rows: list[str] = []
    for r in range(nrows):
        node_row: list[str] = []
        for c in range(ncols):
            node_row.append(grid[r][c])
            if c + 1 < ncols:
                if (r, c, r, c + 1) in edges:
                    node_row.append(r"\rightarrow")
                elif (r, c + 1, r, c) in edges:
                    node_row.append(r"\leftarrow")
                else:
                    node_row.append("")
        mat_rows.append(" & ".join(node_row))
        if r + 1 < nrows:
            vert_row: list[str] = []
            for c in range(ncols):
                if (r, c, r + 1, c) in edges:
                    vert_row.append(r"\downarrow")
                elif (r + 1, c, r, c) in edges:
                    vert_row.append(r"\uparrow")
                else:
                    vert_row.append("")
                if c + 1 < ncols:
                    vert_row.append("")
            mat_rows.append(" & ".join(vert_row))
    return "\\begin{matrix}\n" + " \\\\\n".join(mat_rows) + "\n\\end{matrix}"


def lower_prose_segment(
    seg: str,
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
    list_stack: list[list[Any]],
) -> str:
    """Lower prose-only TeX links, citations, lists, and accents into Markdown."""
    out: list[str] = []
    i = 0
    n = len(seg)
    while i < n:
        if seg[i] == "\\":
            # \hyperref[label]{text}
            if seg.startswith(r"\hyperref[", i):
                close_br = find_balanced_bracket(seg, i + len(r"\hyperref"))
                if close_br != -1 and close_br + 1 < n and seg[close_br + 1] == "{":
                    lbl = seg[i + len(r"\hyperref[") : close_br]
                    end_b = find_balanced_brace(seg, close_br + 1)
                    anchor = clean_inline_tex(seg[close_br + 2 : end_b])
                    tag = resolve_label(chapter, lbl, label_to_tag)
                    if tag and tag in item_tags:
                        disp = anchor or f"Tag {tag}"
                        refs_out.append((tag, disp))
                        out.append(f"[[@self/{tag}|{disp}]]")
                    elif tag:
                        out.append(f"{anchor} (Tag {tag})" if anchor else f"Tag {tag}")
                    else:
                        out.append(anchor or lbl)
                    i = end_b + 1
                    continue

            # \ref{label} and \eqref{label}
            m_ref = re.match(r"\\(?:eq)?ref\{([^}]+)\}", seg[i:])
            if m_ref:
                lbl = m_ref.group(1)
                tag = resolve_label(chapter, lbl, label_to_tag)
                if tag and tag in item_tags:
                    refs_out.append((tag, f"Tag {tag}"))
                    out.append(f"[[@self/{tag}|Tag {tag}]]")
                elif tag:
                    out.append(f"Tag {tag}")
                else:
                    out.append(f"`{lbl}`")
                i += m_ref.end()
                continue

        out.append(seg[i])
        i += 1

    s = "".join(out)
    # Fold "Lemma [[@self/070S|Tag 070S]]" -> "[[@self/070S|Lemma 070S]]"
    s = REF_NOUN_FOLD_RE.sub(r"[[@self/\2|\1 \2]]", s)

    # Prose-only layout/accent/quote cleanup (safe because math spans were split out)
    s = re.sub(r"\\(?:noindent|medskip|smallskip|bigskip|hfill|newline|break)\b", "", s)
    s = replace_tex_prose_accents(s)
    s = s.replace("``", '"').replace("''", '"').replace("~", " ")
    s = re.sub(r"\\ ", " ", s)

    # Stateful list lowering: preserve enumerate numbering, \setcounter{enumi}{N}, and nested indentation.
    def _repl_list_tok(m: re.Match[str]) -> str:
        if m.group(1):
            env = m.group(1)
            list_stack.append([env, 0])
            return "\n\n" if len(list_stack) == 1 else "\n"
        if m.group(2):
            if list_stack:
                list_stack.pop()
            return "\n\n" if not list_stack else "\n"
        if m.group(3):
            if list_stack:
                list_stack[-1][1] = int(m.group(3))
            return ""
        # \item or \item[label]
        opt_lbl = m.group(4)
        depth = max(1, len(list_stack))
        indent = "   " * (depth - 1)
        if opt_lbl is not None:
            clean_lbl = clean_inline_tex(opt_lbl, chapter, label_to_tag)
            return f"{indent}- {clean_lbl} " if clean_lbl else f"{indent}- "
        if list_stack and list_stack[-1][0] == "enumerate":
            list_stack[-1][1] += 1
            n_item = list_stack[-1][1]
            # CommonMark only allows `1.` to interrupt a paragraph without a blank line;
            # items `2.`+ following a diagram or display equation need a blank line so they
            # stay list items rather than merging inline into the trailing prose line.
            lead_nl = "\n" if (depth == 1 and n_item > 1) else ""
            return f"{lead_nl}{indent}{n_item}. "
        return f"{indent}- "

    s = LIST_TOK_RE.sub(_repl_list_tok, s)
    return s


def convert_mixed_body(
    src: str,
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
    footnotes: list[str],
    list_stack: list[list[Any]] | None = None,
) -> str:
    """Mode-aware splitter: routes prose chunks through `lower_prose_segment` and keeps math spans intact."""
    if list_stack is None:
        list_stack = []
    out: list[str] = []
    prose_buf: list[str] = []
    i = 0
    n = len(src)

    def flush_prose() -> None:
        if prose_buf:
            chunk = "".join(prose_buf)
            prose_buf.clear()
            out.append(lower_prose_segment(chunk, chapter, label_to_tag, item_tags, refs_out, list_stack))

    while i < n:
        # Escaped dollar \$ stays in prose
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "$":
            prose_buf.append(r"\$")
            i += 2
            continue

        # Display math environments: \begin{equation|align|eqnarray|gather|multline}[*]
        if src[i] == "\\" and src.startswith(r"\begin{", i):
            m_env = DISPLAY_ENV_OPEN_RE.match(src, i)
            if m_env:
                env_base = m_env.group(1)
                env_full = env_base + m_env.group(2)
                end_tok = f"\\end{{{env_full}}}"
                end_idx = src.find(end_tok, m_env.end())
                if end_idx != -1:
                    flush_prose()
                    raw_inner = src[m_env.end() : end_idx]
                    inner = sanitize_math_inner(raw_inner, chapter, label_to_tag, item_tags, refs_out).strip()
                    if env_base == "equation":
                        if "\x00XY" not in inner and _has_top_level_newline(inner):
                            out.append(f"\n$$\n\\begin{{gathered}}\n{inner}\n\\end{{gathered}}\n$$\n")
                        else:
                            out.append(f"\n$$\n{inner}\n$$\n")
                    else:
                        if env_base == "eqnarray":
                            inner = normalize_eqnarray_to_align(inner)
                        star_env = "align*" if env_base in ("align", "eqnarray") else f"{env_base}*"
                        out.append(f"\n$$\n\\begin{{{star_env}}}\n{inner}\n\\end{{{star_env}}}\n$$\n")
                    i = end_idx + len(end_tok)
                    continue

        # Display math \[ ... \]
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "[":
            end_idx = src.find(r"\]", i + 2)
            if end_idx != -1:
                flush_prose()
                inner = sanitize_math_inner(src[i + 2 : end_idx], chapter, label_to_tag, item_tags, refs_out).strip()
                if "\x00XY" not in inner and _has_top_level_newline(inner):
                    out.append(f"\n$$\n\\begin{{gathered}}\n{inner}\n\\end{{gathered}}\n$$\n")
                else:
                    out.append(f"\n$$\n{inner}\n$$\n")
                i = end_idx + 2
                continue

        # Inline math \( ... \)
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "(":
            end_idx = src.find(r"\)", i + 2)
            if end_idx != -1:
                flush_prose()
                inner = sanitize_math_inner(src[i + 2 : end_idx], chapter, label_to_tag, item_tags, refs_out).strip()
                out.append(f"${inner}$")
                i = end_idx + 2
                continue

        # Display math $$ ... $$
        if src[i] == "$" and i + 1 < n and src[i + 1] == "$":
            j = i + 2
            found = -1
            while j + 1 < n:
                if src[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if src[j] == "$" and src[j + 1] == "$":
                    found = j
                    break
                j += 1
            if found != -1:
                flush_prose()
                inner = sanitize_math_inner(src[i + 2 : found], chapter, label_to_tag, item_tags, refs_out).strip()
                if "\x00XY" not in inner and _has_top_level_newline(inner):
                    out.append(f"\n$$\n\\begin{{gathered}}\n{inner}\n\\end{{gathered}}\n$$\n")
                else:
                    out.append(f"\n$$\n{inner}\n$$\n")
                i = found + 2
                continue

        # Inline math $ ... $
        if src[i] == "$":
            j = i + 1
            found = -1
            while j < n:
                if src[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if src[j] == "$":
                    found = j
                    break
                j += 1
            if found != -1:
                flush_prose()
                inner = sanitize_math_inner(src[i + 1 : found], chapter, label_to_tag, item_tags, refs_out).strip()
                out.append(f"${inner}$")
                i = found + 1
                continue

        # \cite[opt]{key} or \cite{key} handled BEFORE top-level $ splitting so math inside [opt]
        # (e.g., \cite[$\mathsection 4.1$]{DS18}) never strands `\cite[` in prose.
        if src[i] == "\\" and src.startswith(r"\cite", i) and (i + 5 >= n or not src[i + 5].isalpha()):
            p = i + 5
            while p < n and src[p].isspace():
                p += 1
            opt_raw = ""
            if p < n and src[p] == "[":
                end_br = find_balanced_bracket(src, p)
                if end_br != -1:
                    opt_raw = src[p + 1 : end_br]
                    p = end_br + 1
                    while p < n and src[p].isspace():
                        p += 1
            if p < n and src[p] == "{":
                end_b = find_balanced_brace(src, p)
                key = src[p + 1 : end_b].strip()
                flush_prose()
                if opt_raw.strip():
                    opt_md = convert_mixed_body(
                        opt_raw, chapter, label_to_tag, item_tags, refs_out, footnotes, []
                    ).strip()
                    opt_md = re.sub(r"\s+", " ", opt_md)
                    out.append(f"[{key}, {opt_md}]")
                else:
                    out.append(f"[{key}]")
                i = end_b + 1
                continue

        # \href{url}{text}
        if src[i] == "\\" and src.startswith(r"\href{", i):
            b1 = i + len(r"\href")
            e1 = find_balanced_brace(src, b1)
            p2 = e1 + 1
            while p2 < n and src[p2].isspace():
                p2 += 1
            if p2 < n and src[p2] == "{":
                e2 = find_balanced_brace(src, p2)
                url = src[b1 + 1 : e1].strip()
                lbl_raw = src[p2 + 1 : e2]
                flush_prose()
                lbl_md = convert_mixed_body(
                    lbl_raw, chapter, label_to_tag, item_tags, refs_out, footnotes, []
                ).strip()
                if url == f"mailto:{lbl_md}" or not url:
                    out.append(lbl_md or url)
                else:
                    out.append(f"[{lbl_md or url}]({url})")
                i = e2 + 1
                continue

        # Balanced prose groups containing nested inline math (\footnote{...}, {\it ...}, \emph{...})
        # must be handled at prose level before their inner $ is split off as top-level math!
        if src[i] == "\\" and src.startswith(r"\footnote{", i):
            flush_prose()
            brace = i + len(r"\footnote")
            end_b = find_balanced_brace(src, brace)
            fn_raw = src[brace + 1 : end_b]
            fn_md = convert_mixed_body(fn_raw, chapter, label_to_tag, item_tags, refs_out, footnotes, []).strip()
            fn_idx = len(footnotes) + 1
            footnotes.append(fn_md)
            out.append(f"[^{fn_idx}]")
            i = end_b + 1
            continue

        if src[i] == "{":
            m_grp = re.match(r"\{\\(it|bf|em|sl|rm|sc)\b\s*", src[i:])
            if m_grp:
                flush_prose()
                end_b = find_balanced_brace(src, i)
                inner_raw = src[i + m_grp.end() : end_b]
                inner_md = convert_mixed_body(inner_raw, chapter, label_to_tag, item_tags, refs_out, footnotes, []).strip()
                cmd = m_grp.group(1)
                if cmd in ("it", "em", "sl"):
                    out.append(f"*{inner_md}*" if inner_md else "")
                elif cmd == "bf":
                    out.append(f"**{inner_md}**" if inner_md else "")
                else:
                    out.append(inner_md)
                i = end_b + 1
                continue

        if src[i] == "\\":
            m_fmt = re.match(r"\\(emph|textit|textbf|texttt|text|textrm|url)\{", src[i:])
            if m_fmt:
                flush_prose()
                cmd = m_fmt.group(1)
                brace = i + m_fmt.end() - 1
                end_b = find_balanced_brace(src, brace)
                inner_raw = src[brace + 1 : end_b]
                if cmd == "url":
                    out.append(inner_raw.strip())
                else:
                    inner_md = convert_mixed_body(inner_raw, chapter, label_to_tag, item_tags, refs_out, footnotes, []).strip()
                    if cmd in ("emph", "textit"):
                        out.append(f"*{inner_md}*" if inner_md else "")
                    elif cmd == "textbf":
                        out.append(f"**{inner_md}**" if inner_md else "")
                    elif cmd == "texttt":
                        out.append(f"`{inner_md}`" if inner_md else "")
                    else:
                        out.append(inner_md)
                i = end_b + 1
                continue

        prose_buf.append(src[i])
        i += 1

    flush_prose()
    return "".join(out)


def restore_diagrams_outside_math(
    text: str,
    diagrams: list[str],
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
) -> str:
    """Restore extracted \\xymatrix sentinels: inline small embedded diagrams natively into KaTeX
    when surrounded by math expressions, and emit full diagrams as ```xymatrix strictly outside $$...$$."""
    if not diagrams:
        return text

    cleaned = [clean_diagram_tex(d, chapter, label_to_tag, item_tags, refs_out) for d in diagrams]
    xy_tok_re = re.compile(r"\x00XY(\d+)\x00")
    vcenter_xy_re = re.compile(r"\\vcenter\s*\{\s*\x00XY(\d+)\x00\s*\}")
    pure_spacing_re = re.compile(
        r"^(?:\s|\\quad|\\qquad|\\,|\\;|\\:|\\!|\\ |~|[.,;:])*$"
    )
    text_only_re = re.compile(
        r"^(?:\s|\\quad|\\qquad|\\,|\\;|~)*\\text\{([^{}]*)\}(?:\s|\\quad|\\qquad|\\,|\\;|~|[.,;:])*$"
    )

    def split_display_block(m: re.Match[str]) -> str:
        inner = m.group(1)
        if "\x00XY" not in inner:
            return m.group(0)

        # Unwrap any \vcenter{ \x00XYk\x00 } so neither inlining nor splitting strands \vcenter{}.
        unwrapped = vcenter_xy_re.sub(lambda vm: f"\x00XY{vm.group(1)}\x00", inner)

        # Check whether this display block has genuine surrounding math (beyond spacing/text labels).
        stripped_outer = re.sub(r"\\begin\{(align|gather|multline)\*?\}", "", unwrapped)
        stripped_outer = re.sub(r"\\end\{(align|gather|multline)\*?\}", "", stripped_outer)
        non_xy = xy_tok_re.sub("", stripped_outer)
        non_xy_clean = re.sub(r"\\text\{[^{}]*\}", "", non_xy)
        has_surrounding_math = not pure_spacing_re.match(non_xy_clean)

        if has_surrounding_math:
            # Try lowering every embedded \xymatrix inside this math expression to native KaTeX.
            inlined_map: dict[int, str] = {}
            all_inlined = True
            for tm in xy_tok_re.finditer(unwrapped):
                idx = int(tm.group(1))
                if idx not in inlined_map:
                    lowered = try_lower_embedded_xymatrix_to_katex(cleaned[idx])
                    if lowered is None:
                        all_inlined = False
                        break
                    inlined_map[idx] = lowered
            if all_inlined:
                inlined_inner = xy_tok_re.sub(lambda tm: inlined_map[int(tm.group(1))], unwrapped)
                return f"$$\n{inlined_inner.strip()}\n$$"

        # Otherwise split into clean math + ```xymatrix blocks outside $$...$$.
        work = re.sub(r"\\begin\{(align|gather|multline)\*?\}", "", unwrapped)
        work = re.sub(r"\\end\{(align|gather|multline)\*?\}", "", work)
        pieces: list[str] = []
        pos = 0
        for tm in xy_tok_re.finditer(work):
            between = work[pos : tm.start()].strip()
            if between and not pure_spacing_re.match(between):
                tm_txt = text_only_re.match(between)
                if tm_txt:
                    pieces.append(tm_txt.group(1).strip())
                else:
                    pieces.append(f"$$\n{between}\n$$")
            idx = int(tm.group(1))
            pieces.append(f"```xymatrix\n{cleaned[idx]}\n```")
            pos = tm.end()
        tail = work[pos:].strip()
        if tail and not pure_spacing_re.match(tail):
            tm_txt = text_only_re.match(tail)
            if tm_txt:
                pieces.append(tm_txt.group(1).strip())
            else:
                pieces.append(f"$$\n{tail}\n$$")
        return "\n\n" + "\n\n".join(p for p in pieces if p) + "\n\n"

    s = re.sub(r"\$\$([\s\S]*?)\$\$", split_display_block, text)
    s = vcenter_xy_re.sub(
        lambda m: f"\n\n```xymatrix\n{cleaned[int(m.group(1))]}\n```\n\n",
        s,
    )
    s = xy_tok_re.sub(
        lambda m: f"\n\n```xymatrix\n{cleaned[int(m.group(1))]}\n```\n\n",
        s,
    )
    return s


def tex_to_markdown(
    raw: str,
    chapter: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    refs_out: list[tuple[str, str]],
) -> str:
    s = strip_tex_comments(raw)
    s = LABEL_RE.sub("", s)
    s, diagrams = extract_xymatrix_diagrams(s)
    footnotes: list[str] = []
    s = convert_mixed_body(s, chapter, label_to_tag, item_tags, refs_out, footnotes, [])

    if footnotes:
        fn_lines = [f"[^{i}]: {body}" for i, body in enumerate(footnotes, start=1)]
        s = s.rstrip() + "\n\n" + "\n\n".join(fn_lines)

    s = restore_diagrams_outside_math(s, diagrams, chapter, label_to_tag, item_tags, refs_out)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def humanize_label(local_label: str, env: str, section_title: str) -> str:
    slug = local_label.strip()
    for prefix in (
        f"{env}-",
        "lemma-",
        "theorem-",
        "proposition-",
        "definition-",
        "remark-",
        "remarks-",
        "example-",
        "exercise-",
        "situation-",
    ):
        if slug.startswith(prefix):
            slug = slug[len(prefix) :]
            break
    words = slug.replace("-", " ").replace("_", " ").strip()
    if words:
        words = re.sub(r"\bpro etale\b", "pro-étale", words, flags=re.IGNORECASE)
        words = re.sub(r"\betale\b", "étale", words, flags=re.IGNORECASE)
        words = re.sub(r"\bcech\b", "Čech", words, flags=re.IGNORECASE)
        words = words[0].upper() + words[1:]
    return words or section_title or local_label


def collect_exported_tags(
    root: Path,
    chapters: list[tuple[str, str]],
    label_to_tag: dict[str, str],
    include_exercises: bool,
) -> set[str]:
    """Pre-scan selected chapters so `[[@self/<TAG>]]` is emitted only for tags present as items."""
    tags: set[str] = set()
    for ch_slug, _ in chapters:
        txt = strip_tex_comments((root / f"{ch_slug}.tex").read_text(encoding="utf-8", errors="replace"))
        pos = 0
        n = len(txt)
        while pos < n:
            m = BLOCK_START_RE.search(txt, pos)
            if not m:
                break
            if m.group("sec_cmd") is not None:
                brace_end = find_balanced_brace(txt, m.end() - 1)
                pos = brace_end + 1
                continue
            env = m.group("env")
            body_start = m.end()
            if body_start < n and txt[body_start] == "[":
                end_br = find_balanced_bracket(txt, body_start)
                if end_br != -1:
                    body_start = end_br + 1
            end_marker = f"\\end{{{env}}}"
            end_idx = txt.find(end_marker, body_start)
            if end_idx == -1:
                pos = body_start
                continue
            pos = end_idx + len(end_marker)
            if env == "exercise" and not include_exercises:
                continue
            lm = LABEL_RE.search(txt[body_start:end_idx])
            if not lm:
                continue
            local_label = lm.group(1).strip()
            tag = label_to_tag.get(f"{ch_slug}-{local_label}") or label_to_tag.get(local_label)
            if tag:
                tags.add(tag)
    return tags


def parse_chapter(
    tex_path: Path,
    chapter_slug: str,
    chapter_title: str,
    label_to_tag: dict[str, str],
    item_tags: set[str],
    include_exercises: bool,
) -> tuple[list[dict], list[dict], list[dict], list[dict], int]:
    raw = tex_path.read_text(encoding="utf-8", errors="replace")
    txt = strip_tex_comments(raw)
    items: list[dict] = []
    deps: list[dict] = []
    links: list[dict] = []
    ext_refs: list[dict] = []
    skipped_untagged = 0

    current_section = chapter_title
    pos = 0
    n = len(txt)
    while pos < n:
        m = BLOCK_START_RE.search(txt, pos)
        if not m:
            break
        if m.group("sec_cmd") is not None:
            brace_end = find_balanced_brace(txt, m.end() - 1)
            current_section = clean_inline_tex(txt[m.end() : brace_end])
            pos = brace_end + 1
            continue

        env = m.group("env")
        body_start = m.end()
        explicit_title_raw = ""
        if body_start < n and txt[body_start] == "[":
            end_br = find_balanced_bracket(txt, body_start)
            if end_br != -1:
                explicit_title_raw = txt[body_start + 1 : end_br]
                body_start = end_br + 1
        explicit_title = clean_inline_tex(explicit_title_raw, chapter_slug, label_to_tag)
        end_marker = f"\\end{{{env}}}"
        end_idx = txt.find(end_marker, body_start)
        if end_idx == -1:
            pos = body_start
            continue
        body_raw = txt[body_start:end_idx]
        after_env = end_idx + len(end_marker)
        pos = after_env

        if env == "exercise" and not include_exercises:
            continue

        # Capture ALL proofs belonging to this item before the next environment/section boundary,
        # including intervening commentary paragraphs (e.g., notation or warnings before the proof)
        # and multi-proof blocks (\begin{proof}[First proof] ... \begin{proof}[Second proof] ...).
        next_b = NEXT_STRUCT_BOUNDARY_RE.search(txt, after_env)
        trail_end = next_b.start() if next_b else n
        trail = txt[after_env:trail_end]

        proof_blocks: list[tuple[str, str]] = []
        inter_prose_raw = ""
        t_pos = 0
        last_proof_abs_end = after_env
        while t_pos < len(trail):
            pm = re.search(r"\\begin\{proof\}", trail[t_pos:])
            if not pm:
                break
            p_abs_start = t_pos + pm.start()
            if not proof_blocks:
                inter_prose_raw = trail[:p_abs_start].strip()
            p_body_start = t_pos + pm.end()
            p_opt_raw = ""
            if p_body_start < len(trail) and trail[p_body_start] == "[":
                end_pbr = find_balanced_bracket(trail, p_body_start)
                if end_pbr != -1:
                    p_opt_raw = trail[p_body_start + 1 : end_pbr]
                    p_body_start = end_pbr + 1
            p_end = trail.find(r"\end{proof}", p_body_start)
            if p_end == -1:
                break
            proof_blocks.append((p_opt_raw, trail[p_body_start:p_end]))
            t_pos = p_end + len(r"\end{proof}")
            last_proof_abs_end = after_env + t_pos

        if proof_blocks:
            pos = last_proof_abs_end

        lm = LABEL_RE.search(body_raw)
        if not lm:
            skipped_untagged += 1
            continue
        local_label = lm.group(1).strip()
        full_label = f"{chapter_slug}-{local_label}"
        tag = label_to_tag.get(full_label) or label_to_tag.get(local_label)
        if not tag:
            skipped_untagged += 1
            continue

        slogan = ""
        notes_parts: list[str] = []
        note_refs: list[tuple[str, str]] = []

        def collect_meta(mm: re.Match[str]) -> str:
            nonlocal slogan
            k = mm.group(1)
            if k == "slogan":
                val = clean_inline_tex(mm.group(2), chapter_slug, label_to_tag)
                if val and not slogan:
                    slogan = val
            elif k in ("reference", "history"):
                val = tex_to_markdown(mm.group(2), chapter_slug, label_to_tag, item_tags, note_refs)
                if val:
                    notes_parts.append(f"{k.title()}: {val}")
            return ""

        body_clean_meta = STRIP_ENV_RE.sub(collect_meta, body_raw)
        if inter_prose_raw:
            inter_clean = STRIP_ENV_RE.sub(collect_meta, inter_prose_raw)
            inter_md = tex_to_markdown(inter_clean, chapter_slug, label_to_tag, item_tags, note_refs)
            if inter_md:
                notes_parts.append(f"Note: {inter_md}")

        stmt_refs: list[tuple[str, str]] = []
        proof_refs: list[tuple[str, str]] = []
        stmt_md = tex_to_markdown(body_clean_meta, chapter_slug, label_to_tag, item_tags, stmt_refs)

        proof_md_parts: list[str] = []
        multi_proof = len(proof_blocks) > 1
        for p_idx, (p_opt_raw, p_raw) in enumerate(proof_blocks, start=1):
            p_clean = STRIP_ENV_RE.sub(collect_meta, p_raw)
            p_md = tex_to_markdown(p_clean, chapter_slug, label_to_tag, item_tags, proof_refs)
            if not p_md:
                continue
            p_heading = ""
            if p_opt_raw.strip():
                opt_md = clean_inline_tex(p_opt_raw, chapter_slug, label_to_tag).rstrip(".")
                if opt_md and opt_md.lower() != "proof":
                    p_heading = opt_md
            elif multi_proof:
                p_heading = f"Proof {p_idx}"
            if p_heading:
                proof_md_parts.append(f"**{p_heading}.** {p_md}")
            else:
                proof_md_parts.append(p_md)
        proof_md = "\n\n".join(proof_md_parts)

        if explicit_title:
            title = explicit_title
        elif slogan and len(slogan) <= 120:
            title = slogan
        else:
            title = humanize_label(local_label, env, current_section)

        kind = "remark" if env == "remarks" else env
        # Keep aliases focused on stable labels and slogans (chapter/section lives in locator + chapter facet)
        # so landmark theorems aren't drowned out by section-title repetition.
        aliases = [full_label, local_label]
        if slogan and slogan != title:
            aliases.append(slogan)
        aliases_dedup = list(dict.fromkeys(a for a in aliases if a))

        if chapter_title and current_section and current_section.lower() != chapter_title.lower():
            locator = f"Tag {tag} · {chapter_title} › {current_section}"
        elif chapter_title:
            locator = f"Tag {tag} · {chapter_title}"
        else:
            locator = f"Tag {tag}"

        items.append(
            {
                "record": "item",
                "id": tag,
                "slug": full_label,
                "kind": kind,
                "title": title,
                "statement": stmt_md,
                "proof": proof_md,
                "notes": "\n\n".join(notes_parts),
                "scope_id": "root",
                "locator": locator,
                "aliases": aliases_dedup,
                "state": "corpus",
                "exported": True,
            }
        )
        ext_refs.append(
            {
                "record": "external_ref",
                "item_id": tag,
                "authority": "stacks_label",
                "ref_key": full_label,
            }
        )

        seen_deps: set[str] = set()
        for target_tag, anchor in stmt_refs:
            if target_tag != tag and target_tag not in seen_deps:
                seen_deps.add(target_tag)
                deps.append({"record": "dep", "from_id": tag, "to_id": target_tag})
                links.append(
                    {
                        "record": "link",
                        "from_id": tag,
                        "to_id": target_tag,
                        "relation": "statement_ref",
                        "anchor_text": anchor,
                    }
                )
        seen_proof_links: set[str] = set()
        for target_tag, anchor in proof_refs:
            if target_tag != tag and target_tag not in seen_proof_links:
                seen_proof_links.add(target_tag)
                links.append(
                    {
                        "record": "link",
                        "from_id": tag,
                        "to_id": target_tag,
                        "relation": "proof_ref",
                        "anchor_text": anchor,
                    }
                )
        seen_note_links: set[str] = set()
        for target_tag, anchor in note_refs:
            if target_tag != tag and target_tag not in seen_note_links:
                seen_note_links.add(target_tag)
                links.append(
                    {
                        "record": "link",
                        "from_id": tag,
                        "to_id": target_tag,
                        "relation": "note_ref",
                        "anchor_text": anchor,
                    }
                )

    return items, deps, links, ext_refs, skipped_untagged


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert Stacks Project git checkout to autocrank spool JSONL.")
    ap.add_argument("stacks_dir", type=Path, help="Path to local stacks-project checkout")
    ap.add_argument("--chapters", nargs="*", help="Optional subset of chapter slugs (e.g. algebra schemes morphisms)")
    ap.add_argument("--include-exercises", action="store_true", help="Include exercise environments")
    ap.add_argument("-o", "--out", type=Path, help="Output JSONL file (defaults to stdout)")
    args = ap.parse_args()

    root: Path = args.stacks_dir
    label_to_tag = load_tags(root)
    chapters = load_chapters(root)
    if args.chapters:
        wanted = set(args.chapters)
        chapters = [(s, t) for (s, t) in chapters if s in wanted]
        if not chapters:
            sys.exit(f"No matching chapters found in {root}")

    version, built_at = detect_git_version(root)
    out_stream = args.out.open("w", encoding="utf-8") if args.out else sys.stdout

    def emit(obj: dict) -> None:
        out_stream.write(json.dumps(obj, ensure_ascii=False) + "\n")

    emit(
        {
            "record": "manifest",
            "name": "stacks",
            "kind": "corpus",
            "version": version,
            "built_at": built_at,
            "cite_key": "stacks-project",
            "bibtex": build_stacks_bibtex(built_at),
            "citation": "The Stacks Project Authors, The Stacks Project",
            "url_template": "https://stacks.math.columbia.edu/tag/{id}",
            "locator_template": "Tag {id}",
        }
    )
    emit(
        {
            "record": "scope",
            "scope_id": "root",
            "standing_assumptions": (
                "ZFC set theory without universes. Categories are small unless explicitly "
                "listed as big categories. Every ring is commutative with $1$ "
                "(the zero ring with $1 = 0$ is allowed), and all modules are unitary. "
                "Natural numbers start at $1$ ($\\mathbf{N} = \\{1, 2, 3, \\ldots\\}$)."
            ),
            "defaults": {
                "ring": "commutative_unital",
                "natural_numbers": "from_1",
                "categories": "small_unless_explicitly_big",
            },
            "symbols": [
                {"stem": stem, "tex": tex, "typst": typst, "definition": defn}
                for (stem, tex, typst, defn) in STACKS_SYMBOLS
            ],
        }
    )

    item_tags = collect_exported_tags(root, chapters, label_to_tag, args.include_exercises)
    total_items = 0
    total_deps = 0
    total_links = 0
    total_skipped = 0
    for ch_slug, ch_title in chapters:
        items, deps, links, ext_refs, skipped = parse_chapter(
            root / f"{ch_slug}.tex",
            ch_slug,
            ch_title,
            label_to_tag,
            item_tags,
            args.include_exercises,
        )
        for rec in items:
            emit(rec)
        for rec in deps:
            emit(rec)
        for rec in links:
            emit(rec)
        for rec in ext_refs:
            emit(rec)
        total_items += len(items)
        total_deps += len(deps)
        total_links += len(links)
        total_skipped += skipped

    if args.out:
        out_stream.close()
    print(
        f"[convert-stacks] chapters={len(chapters)} items={total_items} "
        f"deps={total_deps} links={total_links} skipped_untagged={total_skipped}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
