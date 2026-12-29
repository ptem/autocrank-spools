#!/usr/bin/env python3
"""Convert a local checkout of the nLab (https://github.com/ncatlab/nlab-content)
into autocrank's JSONL spool interchange format.

Handles nLab's Maruku Markdown + itex2MML dialect with a mode-aware pipeline:
- Strips wiki sidebar TOC chrome (+-- {: .rightHandSide}), [[!redirects]], [[!include]],
  and imagefromfile blocks.
- Lowers Maruku theorem/proof divs (+-- {: .num_defn #Anchor} ... =--) and LaTeX
  theorem environments while tracking anchors for \\ref{...} / \\eqref{...} resolution.
- Converts itex2MML \\array{...} (including \\arrayopts{\\rowlines{solid}}) into KaTeX
  \\begin{array}{...}, unwraps \\begin{tikzcd} and \\begin{xymatrix} into fenced diagram
  blocks, and converts prose HTML links/formatting without leaking raw HTML or Maruku IALs.
- Resolves [[page|label]] links through nLab's redirect table + case/plural matching into
  mount-independent [[@self/<id>|label]] links and citation-authority graph edges.

Usage:
    python3 scripts/convert-nlab-spool.py /path/to/nlab-content \\
        | autocrank spool import - -o nlab.spool
    autocrank spool lint nlab.spool --strict
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote_plus

# Curated KaTeX-safe compatibility macros for nLab itex2MML expressions.
# Every entry is 0-argument, cycle-free, and KaTeX-valid standalone ($\macro$).
# 1-argument macros (\widebar, \widecheck, \root, \slash, \abs) are lowered inline
# in clean_math_span so standalone symbol previews never fail KaTeX.
NLAB_SYMBOLS = [
    ("sslash", r"\mathbin{/\mkern-6mu/}", "//", "Homotopy quotient / double slash"),
    ("colim", r"\mathop{\mathrm{colim}}", "colim", "Colimit"),
    ("hocolim", r"\mathop{\mathrm{hocolim}}", "hocolim", "Homotopy colimit"),
    ("holim", r"\mathop{\mathrm{holim}}", "holim", "Homotopy limit"),
    ("Set", r"\mathrm{Set}", "Set", "Category of sets"),
    ("Top", r"\mathrm{Top}", "Top", "Category of topological spaces"),
    ("Cat", r"\mathrm{Cat}", "Cat", "Category of small categories"),
    ("Grpd", r"\mathrm{Grpd}", "Grpd", "Category of groupoids"),
    ("Vect", r"\mathrm{Vect}", "Vect", "Category of vector spaces"),
    ("Mod", r"\mathrm{Mod}", "Mod", "Category of modules"),
    ("sSet", r"\mathrm{sSet}", "sSet", "Category of simplicial sets"),
    ("Fin", r"\mathrm{Fin}", "Fin", "Category of finite sets"),
    ("Sh", r"\mathrm{Sh}", "Sh", "Category of sheaves"),
    ("PSh", r"\mathrm{PSh}", "PSh", "Category of presheaves"),
    ("Fun", r"\mathrm{Fun}", "Fun", "Functor category"),
    ("Map", r"\mathrm{Map}", "Map", "Mapping space"),
    ("Span", r"\mathrm{Span}", "Span", "Category of spans"),
    ("Disc", r"\mathrm{Disc}", "Disc", "Discrete objects functor"),
    ("Sm", r"\mathrm{Sm}", "Sm", "Category of smooth schemes/manifolds"),
    ("Ho", r"\mathrm{Ho}", "Ho", "Homotopy category"),
    ("Ind", r"\mathrm{Ind}", "Ind", "Ind-completion"),
    ("Sym", r"\mathrm{Sym}", "Sym", "Symmetric algebra/power"),
    ("Res", r"\mathrm{Res}", "Res", "Restriction functor"),
    ("Hom", r"\mathrm{Hom}", "Hom", "Hom-set or internal hom"),
    ("Ext", r"\mathrm{Ext}", "Ext", "Ext functor"),
    ("Tor", r"\mathrm{Tor}", "Tor", "Tor functor"),
    ("Aut", r"\mathrm{Aut}", "Aut", "Automorphism group"),
    ("Gal", r"\mathrm{Gal}", "Gal", "Galois group"),
    ("GL", r"\mathrm{GL}", "GL", "General linear group"),
    ("Spec", r"\mathrm{Spec}", "Spec", "Prime spectrum"),
    ("op", r"\mathrm{op}", "op", "Opposite category/algebra"),
    ("id", r"\mathrm{id}", "id", "Identity morphism"),
    ("Id", r"\mathrm{Id}", "Id", "Identity functor/morphism"),
    ("im", r"\mathrm{im}", "im", "Image"),
    ("coker", r"\mathrm{coker}", "coker", "Cokernel"),
    ("dom", r"\mathrm{dom}", "dom", "Domain"),
    ("cod", r"\mathrm{cod}", "cod", "Codomain"),
    ("tr", r"\mathrm{tr}", "tr", "Trace"),
    ("pt", r"\mathrm{pt}", "pt", "Point / terminal object"),
    ("vol", r"\mathrm{vol}", "vol", "Volume"),
    ("ad", r"\mathrm{ad}", "ad", "Adjoint action"),
    ("ess", r"\mathrm{ess}", "ess", "Essentially / essential"),
    ("esh", r"\mathord{\text{ʃ}}", "esh", "Shape modality (cohesive HoTT)"),
    ("parr", r"\mathbin{\text{⅋}}", "parr", "Multiplicative disjunction (linear logic par)"),
    ("swArrow", r"\mathrel{\text{⇙}}", "<=/", "Southwest double arrow (2-cell)"),
    ("seArrow", r"\mathrel{\text{⇘}}", "\\=>", "Southeast double arrow (2-cell)"),
    ("neArrow", r"\mathrel{\text{⇗}}", "/=>", "Northeast double arrow (2-cell)"),
    ("nwArrow", r"\mathrel{\text{⇖}}", "<=\\", "Northwest double arrow (2-cell)"),
    ("llbracket", r"[\![", "[[", "Left double square bracket"),
    ("rrbracket", r"]\!]", "]]", "Right double square bracket"),
    ("llangle", r"\langle\!\langle", "<<", "Left double angle bracket"),
    ("rrangle", r"\rangle\!\rangle", ">>", "Right double angle bracket"),
    ("mapsfrom", r"\leftarrow\!\!\!|", "<-|", "Reversed maps-to arrow"),
]

# All invisible, bidi, Unicode Tag, and non-printable ASCII control characters flagged by
# autocrank's library::scan_core::detect_bidi_or_control_char (plus U+FEFF everywhere).
CONTROL_CHAR_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u061c\u200b\u200e\u200f"
    r"\u202a-\u202e\u2060\u2066-\u2069\ufeff"
    r"\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)


def strip_control_chars(s: str) -> str:
    return CONTROL_CHAR_RE.sub("", s)

# Greek & math Unicode -> readable ASCII slug pieces for deterministic item IDs.
UNICODE_SLUG_MAP = {
    "∞": "infinity",
    "ℤ": "z",
    "ℝ": "r",
    "ℂ": "c",
    "ℕ": "n",
    "ℚ": "q",
    "𝔽": "f",
    "ℙ": "p",
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "ε": "epsilon",
    "ζ": "zeta",
    "η": "eta",
    "θ": "theta",
    "κ": "kappa",
    "λ": "lambda",
    "μ": "mu",
    "ν": "nu",
    "ξ": "xi",
    "π": "pi",
    "ρ": "rho",
    "σ": "sigma",
    "τ": "tau",
    "φ": "phi",
    "χ": "chi",
    "ψ": "psi",
    "ω": "omega",
    "Γ": "gamma",
    "Δ": "delta",
    "Θ": "theta",
    "Λ": "lambda",
    "Ξ": "xi",
    "Π": "pi",
    "Σ": "sigma",
    "Φ": "phi",
    "Ψ": "psi",
    "Ω": "omega",
    "₀": "0",
    "₁": "1",
    "₂": "2",
    "₃": "3",
    "₄": "4",
    "₅": "5",
    "₆": "6",
    "₇": "7",
    "₈": "8",
    "₉": "9",
    "⁰": "0",
    "¹": "1",
    "²": "2",
    "³": "3",
    "⁴": "4",
    "⁵": "5",
    "⁶": "6",
    "⁷": "7",
    "⁸": "8",
    "⁹": "9",
}

REDIRECT_RE = re.compile(r"^\s*\[\[!redirects\s+(.+?)\s*\]\]\s*$", re.M | re.I)
INCLUDE_RE = re.compile(r"^\s*\[\[!include\s+.*?\]\]\s*$", re.M | re.I)
CATEGORY_RE = re.compile(r"^\s*category:\s*(.+?)\s*$", re.M | re.I)
CONTEXT_BLOCK_RE = re.compile(r"###\s*Context\s*###([\s\S]{0,1400})")
H4_RE = re.compile(r"^####\s+(.+?)\s*$", re.M)

MARUKU_CLASS_LABELS = {
    "num_defn": ("Definition", True),
    "num-defn": ("Definition", True),
    "num_def": ("Definition", True),
    "num_defin": ("Definition", True),
    "num_definition": ("Definition", True),
    "un_defn": ("Definition", False),
    "un-defn": ("Definition", False),
    "un_def": ("Definition", False),
    "un_definition": ("Definition", False),
    "un-definition": ("Definition", False),
    "num_prop": ("Proposition", True),
    "num-prop": ("Proposition", True),
    "num_pro": ("Proposition", True),
    "num_pop": ("Proposition", True),
    "num_proposition": ("Proposition", True),
    "un_prop": ("Proposition", False),
    "un-prop": ("Proposition", False),
    "un_proposition": ("Proposition", False),
    "un-proposition": ("Proposition", False),
    "num_theorem": ("Theorem", True),
    "num-theorem": ("Theorem", True),
    "num_thm": ("Theorem", True),
    "un_theorem": ("Theorem", False),
    "un-theorem": ("Theorem", False),
    "un_thm": ("Theorem", False),
    "un_theo": ("Theorem", False),
    "num_lemma": ("Lemma", True),
    "num-lemma": ("Lemma", True),
    "num_lem": ("Lemma", True),
    "un_lemma": ("Lemma", False),
    "un-lemma": ("Lemma", False),
    "un_lem": ("Lemma", False),
    "un_lemmaa": ("Lemma", False),
    "num_cor": ("Corollary", True),
    "num_corollary": ("Corollary", True),
    "un_cor": ("Corollary", False),
    "un_corollary": ("Corollary", False),
    "un-corollary": ("Corollary", False),
    "un_corolary": ("Corollary", False),
    "un_corllary": ("Corollary", False),
    "num_remark": ("Remark", True),
    "num-remark": ("Remark", True),
    "num_rem": ("Remark", True),
    "num_remak": ("Remark", True),
    "num_remarks": ("Remark", True),
    "un_remark": ("Remark", False),
    "un-remark": ("Remark", False),
    "un_rem": ("Remark", False),
    "num_example": ("Example", True),
    "num-example": ("Example", True),
    "num_exaple": ("Example", True),
    "num_exampl": ("Example", True),
    "num_exmple": ("Example", True),
    "num_exmaple": ("Example", True),
    "num_examples": ("Example", True),
    "un_example": ("Example", False),
    "un-example": ("Example", False),
    "un_ex": ("Example", False),
    "num_conjecture": ("Conjecture", True),
    "un_conjecture": ("Conjecture", False),
    "num_observation": ("Observation", True),
    "un_observation": ("Observation", False),
    "num_note": ("Note", True),
    "num_not": ("Note", True),
    "un_note": ("Note", False),
    "un_axiom": ("Axiom", False),
    "un_assumptio": ("Assumption", False),
    "proof": ("Proof", False),
    "num_proof": ("Proof", False),
    "un_proof": ("Proof", False),
    "standout": ("Note", False),
    "query": ("Question", False),
}

TEX_THM_ENV_LABELS = {
    "definition": ("Definition", True),
    "defn": ("Definition", True),
    "proposition": ("Proposition", True),
    "prop": ("Proposition", True),
    "theorem": ("Theorem", True),
    "lemma": ("Lemma", True),
    "corollary": ("Corollary", True),
    "remark": ("Remark", True),
    "rmk": ("Remark", True),
    "example": ("Example", True),
    "proof": ("Proof", False),
}

NOTES_SECTION_HEADS = {
    "references",
    "selected writings",
    "literature",
    "related concepts",
    "related entries",
    "related nlab entries",
    "related $n$lab entries",
    "related pages",
    "see also",
    "external links",
    "links",
    "further reading",
}

TOPIC_CANON = {
    "topos theory": "Topos theory",
    "group theory": "Group theory",
    "stable homotopy theory": "Stable homotopy theory",
    "category theory": "Category theory",
    "category": "Category theory",
    "higher category theory": "Higher category theory",
    "homotopy theory": "Homotopy theory",
    "homotopy": "Homotopy theory",
    "model category theory": "Model category theory",
    "differential geometry": "Differential geometry",
    "algebraic geometry": "Algebraic geometry",
    "algebraic topology": "Algebraic topology",
    "algebraic quantum field theory": "Algebraic QFT",
    "algbraic quantum field theory": "Algebraic QFT",
    "algebraic qunantum field theory": "Algebraic QFT",
    "aqft": "Algebraic QFT",
    "quantum field theory": "Quantum field theory",
    "higher algebra": "Higher algebra",
    "homological algebra": "Homological algebra",
    "monoidal categories": "Monoidal categories",
    "limits and colimits": "Limits and colimits",
    "riemannian geometry": "Riemannian geometry",
    "complex geometry": "Complex geometry",
    "higher geometry": "Higher geometry",
    "manifolds and cobordisms": "Manifolds and cobordisms",
    "type theory": "Type theory",
    "quantum systems": "Quantum systems",
    "string theory": "String theory",
    "super-geometry": "Supergeometry",
    "supergeometry": "Supergeometry",
    "operator algebra": "Operator algebras",
    "operator algebras": "Operator algebras",
    "probability": "Probability theory",
    "probability theory": "Probability theory",
    "cohesive toposes": "Cohesive toposes",
    "cohesive ∞-toposes": "Cohesive ∞-toposes",
    "svg": "General",
    "adjective": "General",
    "applications": "General",
}


@dataclass
class RawPage:
    dir_id: str
    title: str
    item_id: str
    raw_text: str
    chapter: str
    categories: list[str] = field(default_factory=list)
    redirects: list[str] = field(default_factory=list)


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
        return f"{iso[:10]}-{sha}", iso
    except Exception:
        return "0.1.0", "1970-01-01T00:00:00Z"


def slugify_title(title: str, fallback_num: str) -> str:
    s = "".join(UNICODE_SLUG_MAP.get(ch, ch) for ch in title)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > 96:
        s = s[:96].rstrip("-")
    if not s or not s[0].isalnum():
        s = f"page-{fallback_num}"
    return s


def clean_topic_label(raw: str) -> str:
    s = strip_control_chars(html.unescape(raw))
    s = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", s)
    s = s.replace(r"$\infty$", "∞").replace(r"\infty", "∞")
    s = re.sub(r"\$\(([^$]+)\)\$", r"(\1)", s)
    s = s.replace("$", "").strip().strip("#").strip()
    s = re.sub(r"\s+", " ", s)
    if not s or s.startswith("+--") or s.startswith("=--") or s.startswith("{:"):
        return "General"
    if any(ch in s for ch in ("\\", "{", "}", "^", "_")) or len(s) > 48:
        return "General"
    low = s.lower()
    if low in TOPIC_CANON:
        return TOPIC_CANON[low]
    # Normalize "Foo Theory" / "foo theory" casing variants into consistent sentence case
    s = re.sub(r"\bTheory\b", "theory", s)
    s = re.sub(r"\bCategory\b", "category", s)
    s = re.sub(r"\bTopos\b", "topos", s)
    s = re.sub(r"\bAlgebra\b", "algebra", s)
    s = re.sub(r"\bGeometry\b", "geometry", s)
    s = re.sub(r"\bTopology\b", "topology", s)
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s[:60]


def extract_chapter(txt: str, cats: list[str]) -> str:
    m = CONTEXT_BLOCK_RE.search(txt)
    if m:
        for raw_h4 in H4_RE.findall(m.group(1)):
            cand = clean_topic_label(raw_h4)
            if cand and cand != "General" and cand.lower() not in {"contents", "context"}:
                return cand
    for c in cats:
        cl = c.strip().lower()
        if cl and cl not in {"people", "empty", "meta", "reference", "disambiguation"}:
            return clean_topic_label(c.strip().capitalize())
    return "General"


def load_pages(root: Path, include_people: bool, limit: int | None) -> list[RawPage]:
    pages_dir = root / "pages"
    if not pages_dir.is_dir():
        raise FileNotFoundError(f"missing {pages_dir}")

    all_paths = sorted(pages_dir.rglob("content.md"))
    raw_entries: list[tuple[str, str, str, list[str], list[str]]] = []
    for p in all_paths:
        name_file = p.parent / "name"
        if not name_file.is_file():
            continue
        title = strip_control_chars(
            name_file.read_text(encoding="utf-8", errors="replace")
        ).strip()
        if not title:
            continue
        if " > " in title or title.endswith(" - contents") or title.endswith(" - table"):
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if len(txt.strip()) < 30:
            continue
        cats: list[str] = []
        for cm in CATEGORY_RE.finditer(txt):
            for part in cm.group(1).split(","):
                pt = part.strip()
                if pt:
                    cats.append(pt)
        cat_lows = {c.lower() for c in cats}
        if "empty" in cat_lows or "meta" in cat_lows:
            continue
        if not include_people and "people" in cat_lows:
            continue
        redirects = [
            strip_control_chars(m.group(1)).strip()
            for m in REDIRECT_RE.finditer(txt)
            if strip_control_chars(m.group(1)).strip()
        ]
        raw_entries.append((p.parent.name, title, txt, cats, redirects))
        if limit is not None and len(raw_entries) >= limit:
            break

    used_ids: set[str] = set()
    pages: list[RawPage] = []
    for dir_id, title, txt, cats, redirects in raw_entries:
        base_id = slugify_title(title, dir_id)
        item_id = base_id
        if item_id in used_ids:
            item_id = f"{base_id}-{dir_id}"
        while item_id in used_ids:
            item_id = f"{item_id}-x"
        used_ids.add(item_id)
        chapter = extract_chapter(txt, cats)
        pages.append(
            RawPage(
                dir_id=dir_id,
                title=title,
                item_id=item_id,
                raw_text=txt,
                chapter=chapter,
                categories=cats,
                redirects=redirects,
            )
        )
    if limit is None and len(pages) >= 20:
        chap_counts: dict[str, int] = {}
        for pg in pages:
            chap_counts[pg.chapter] = chap_counts.get(pg.chapter, 0) + 1
        for pg in pages:
            if chap_counts.get(pg.chapter, 0) <= 2:
                pg.chapter = "General"
    return pages


def build_link_index(pages: list[RawPage]) -> tuple[dict[str, str], dict[str, str]]:
    exact_idx: dict[str, str] = {}
    low_idx: dict[str, str] = {}
    # Pass 1: redirects (lower priority than canonical titles)
    for pg in pages:
        for r in pg.redirects:
            rk = re.sub(r"\s+", " ", html.unescape(r).strip())
            if rk and rk not in exact_idx:
                exact_idx[rk] = pg.item_id
            lk = rk.lower()
            if lk and lk not in low_idx:
                low_idx[lk] = pg.item_id
    # Pass 2: canonical page titles always win (preserving case distinction e.g. Set vs set)
    for pg in pages:
        ek = re.sub(r"\s+", " ", html.unescape(pg.title).strip())
        if ek:
            exact_idx[ek] = pg.item_id
        lk = ek.lower()
        if lk:
            # Prefer lowercase canonical concept over capitalized category when case-insensitive
            if lk not in low_idx or pg.title == lk:
                low_idx[lk] = pg.item_id
    return exact_idx, low_idx


def lookup_nlab_target(target: str, link_index: tuple[dict[str, str], dict[str, str]]) -> str | None:
    exact_idx, low_idx = link_index
    raw = re.sub(r"\s+", " ", html.unescape(target).strip())
    if not raw:
        return None
    if raw in exact_idx:
        return exact_idx[raw]
    k = raw.lower()
    if k in low_idx:
        return low_idx[k]
    candidates = []
    if k.endswith("ies") and len(k) > 4:
        candidates.append(k[:-3] + "y")
    if k.endswith("ves") and len(k) > 4:
        candidates.append(k[:-3] + "f")
        candidates.append(k[:-3] + "fe")
    if k.endswith("es") and len(k) > 3:
        candidates.append(k[:-2])
    if k.endswith("s") and len(k) > 2:
        candidates.append(k[:-1])
    for cand in candidates:
        if cand in low_idx:
            return low_idx[cand]
    return None


def read_balanced(s: str, i: int, open_ch: str, close_ch: str) -> tuple[str, int] | None:
    if i >= len(s) or s[i] != open_ch:
        return None
    depth = 0
    start = i
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if s[i] == open_ch:
            depth += 1
        elif s[i] == close_ch:
            depth -= 1
            if depth == 0:
                return s[start + 1 : i], i + 1
        i += 1
    return None


def strip_balanced_cmd_arg(s: str, cmd: str) -> str:
    """Remove all occurrences of `\\cmd{...}` cleanly with balanced brace matching."""
    out: list[str] = []
    i = 0
    n = len(s)
    needle = "\\" + cmd
    nlen = len(needle)
    while i < n:
        pos = s.find(needle, i)
        if pos == -1:
            out.append(s[i:])
            break
        after = pos + nlen
        if after < n and s[after].isalpha():
            out.append(s[i:after])
            i = after
            continue
        out.append(s[i:pos])
        j = after
        while j < n and s[j].isspace():
            j += 1
        if j < n and s[j] == "{":
            bal = read_balanced(s, j, "{", "}")
            if bal is not None:
                i = bal[1]
                continue
        i = after
    return "".join(out)


def unwrap_one_arg_cmd(s: str, cmd: str, skip_first_arg: bool = False) -> str:
    """Replace `\\cmd{X}` (or `\\cmd{arg1}{X}` when skip_first_arg=True) with `X`."""
    out: list[str] = []
    i = 0
    n = len(s)
    needle = "\\" + cmd
    nlen = len(needle)
    while i < n:
        pos = s.find(needle, i)
        if pos == -1:
            out.append(s[i:])
            break
        after = pos + nlen
        if after < n and s[after].isalpha():
            out.append(s[i:after])
            i = after
            continue
        out.append(s[i:pos])
        j = after
        while j < n and s[j].isspace():
            j += 1
        # Optional [opt] before first {
        if j < n and s[j] == "[":
            opt = read_balanced(s, j, "[", "]")
            if opt is not None:
                j = opt[1]
                while j < n and s[j].isspace():
                    j += 1
        if skip_first_arg:
            first = read_balanced(s, j, "{", "}") if j < n and s[j] == "{" else None
            if first is None:
                i = after
                continue
            j = first[1]
            while j < n and s[j].isspace():
                j += 1
            if j < n and s[j] == "[":
                opt2 = read_balanced(s, j, "[", "]")
                if opt2 is not None:
                    j = opt2[1]
                    while j < n and s[j].isspace():
                        j += 1
        if j < n and s[j] == "{":
            body = read_balanced(s, j, "{", "}")
            if body is not None:
                inner_b = body[0].strip()
                # Strip nested `$...$` inside `\scalebox{.8}{$X$}` inside math mode
                if len(inner_b) >= 2 and inner_b[0] == "$" and inner_b[-1] == "$":
                    inner_b = inner_b[1:-1]
                out.append(inner_b)
                i = body[1]
                continue
        i = after
    return "".join(out)


def convert_itex_arrays(math_src: str) -> str:
    """Recursively convert itex2MML `\\array{...}` into KaTeX `\\begin{array}{ccc...}...\\end{array}`."""
    out: list[str] = []
    i = 0
    n = len(math_src)
    while i < n:
        pos = math_src.find(r"\array", i)
        if pos == -1:
            out.append(math_src[i:])
            break
        after = pos + 6
        if after < n and math_src[after].isalpha():
            out.append(math_src[i:after])
            i = after
            continue
        j = after
        while j < n and math_src[j].isspace():
            j += 1
        if j >= n or math_src[j] != "{":
            out.append(math_src[i:after])
            i = after
            continue
        bal = read_balanced(math_src, j, "{", "}")
        if bal is None:
            # Source typo: unclosed brace inside \array{...}; balance to end of math span
            tail_inner = math_src[j + 1 :]
            open_b = tail_inner.count("{") - tail_inner.count("}")
            if open_b > 0:
                tail_inner = tail_inner + ("}" * open_b)
            bal = (tail_inner, n)
        out.append(math_src[i:pos])
        inner = convert_itex_arrays(bal[0])
        has_rowlines = r"\rowlines{solid}" in inner
        inner = strip_balanced_cmd_arg(inner, "arrayopts")
        inner = strip_balanced_cmd_arg(inner, "rowopts")
        inner = strip_balanced_cmd_arg(inner, "cellopts")
        # Split top-level rows on `\\` to count max columns accurately
        rows: list[str] = []
        cur: list[str] = []
        depth = 0
        env_d = 0
        k = 0
        m = len(inner)
        while k < m:
            if inner.startswith(r"\begin{", k):
                env_d += 1
                cur.append(r"\begin{")
                k += 7
                continue
            if inner.startswith(r"\end{", k):
                if env_d > 0:
                    env_d -= 1
                cur.append(r"\end{")
                k += 5
                continue
            if depth == 0 and env_d == 0 and inner[k : k + 2] == r"\\":
                rows.append("".join(cur))
                cur = []
                k += 2
                continue
            if inner[k] == "\\" and k + 1 < m:
                cur.append(inner[k : k + 2])
                k += 2
                continue
            if inner[k] == "{":
                depth += 1
            elif inner[k] == "}" and depth > 0:
                depth -= 1
            cur.append(inner[k])
            k += 1
        tail = "".join(cur)
        if tail.strip() or not rows:
            rows.append(tail)
        max_cols = 1
        for row in rows:
            cols = 1
            d = 0
            ed = 0
            r_idx = 0
            rn = len(row)
            while r_idx < rn:
                if row.startswith(r"\begin{", r_idx):
                    ed += 1
                    r_idx += 7
                    continue
                if row.startswith(r"\end{", r_idx):
                    if ed > 0:
                        ed -= 1
                    r_idx += 5
                    continue
                if row[r_idx] == "\\" and r_idx + 1 < rn:
                    r_idx += 2
                    continue
                if row[r_idx] == "{":
                    d += 1
                elif row[r_idx] == "}" and d > 0:
                    d -= 1
                elif d == 0 and ed == 0 and row[r_idx] == "&":
                    cols += 1
                r_idx += 1
            if cols > max_cols:
                max_cols = cols
        col_spec = "c" * min(max_cols, 24)
        sep = r" \\ \hline " if has_rowlines else r" \\ "
        joined = sep.join(r.strip() for r in rows)
        out.append(rf"\begin{{array}}{{{col_spec}}} {joined} \end{{array}}")
        i = bal[1]
    return "".join(out)


def convert_multiscripts(math_src: str) -> str:
    """Convert itex2MML `\\multiscripts{pre}{base}{post}` to `{pre}{base}{post}`."""
    out: list[str] = []
    i = 0
    n = len(math_src)
    needle = r"\multiscripts"
    while i < n:
        pos = math_src.find(needle, i)
        if pos == -1:
            out.append(math_src[i:])
            break
        out.append(math_src[i:pos])
        j = pos + len(needle)
        args = []
        for _ in range(3):
            while j < n and math_src[j].isspace():
                j += 1
            bal = read_balanced(math_src, j, "{", "}") if j < n and math_src[j] == "{" else None
            if bal is None:
                break
            args.append(bal[0])
            j = bal[1]
        if len(args) == 3:
            pre, base, post = args
            out.append(f"{{{pre}}}{{{base}}}{{{post}}}")
            i = j
        else:
            i = pos + len(needle)
    return "".join(out)


def convert_underoverset(math_src: str) -> str:
    """Convert itex2MML `\\underoverset{below}{above}{base}` into KaTeX `\\underset{below}{\\overset{above}{base}}`."""
    out: list[str] = []
    i = 0
    n = len(math_src)
    needle = r"\underoverset"
    while i < n:
        pos = math_src.find(needle, i)
        if pos == -1:
            out.append(math_src[i:])
            break
        after = pos + len(needle)
        if after < n and math_src[after].isalpha():
            out.append(math_src[i:after])
            i = after
            continue
        out.append(math_src[i:pos])
        j = after
        args = []
        for _ in range(3):
            while j < n and math_src[j].isspace():
                j += 1
            bal = read_balanced(math_src, j, "{", "}") if j < n and math_src[j] == "{" else None
            if bal is None:
                break
            args.append(convert_underoverset(bal[0]))
            j = bal[1]
        if len(args) == 3:
            below, above, base = args
            out.append(rf"\underset{{{below}}}{{\overset{{{above}}}{{{base}}}}}")
            i = j
        else:
            out.append(r"\overset")
            i = after
    return "".join(out)


MATH_ENTITY_MAP = {
    "&#8696;": r"\nrightarrow ",
    "&#x21f8;": r"\nrightarrow ",
    "&#8614;": r"\mapsto ",
    "&#8594;": r"\to ",
    "&#8592;": r"\leftarrow ",
    "&#8658;": r"\Rightarrow ",
    "&#8660;": r"\Leftrightarrow ",
    "&#x2192;": r"\to ",
    "&#x21a6;": r"\mapsto ",
    "&#x21d2;": r"\Rightarrow ",
    "&solb;": r"{\mathbin{\text{⧄}}}",
    "&lt;": "<",
    "&gt;": ">",
    "&nbsp;": r"\ ",
    "&quot;": '"',
}

# Exact verified itex2MML built-ins, standard math operators, and unambiguous nLab typos.
# Every entry was verified against actual nLab source context; no blind catch-alls.
ITEX_MACRO_MAP: dict[str, str] = {
    # itex2MML / standard LaTeX aliases missing from KaTeX
    "widecheck": r"\check",
    "widebar": r"\overline",
    "overbar": r"\overline",
    "bottom": r"\bot",
    "infinity": r"\infty",
    "Vee": r"\bigvee",
    "Wedge": r"\bigwedge",
    "union": r"\cup",
    "intersection": r"\cap",
    "integral": r"\int",
    "product": r"\prod",
    "Sum": r"\sum",
    "invamp": r"\parr",
    "bigsqcap": r"\mathop{\text{⨅}}",
    "nequiv": r"\not\equiv",
    "nin": r"\notin",
    "nsubset": r"\not\subset",
    "nsupset": r"\not\supset",
    "nothing": r"\varnothing",
    "righttoleftarrow": r"\circlearrowleft",
    "qed": r"\square",
    "uparr": r"\uparrow",
    "searr": r"\searrow",
    "into": r"\hookrightarrow",
    "embedsin": r"\hookrightarrow",
    "udots": r"\mathinner{\text{⋰}}",
    "defneq": r"\coloneqq",
    "acts": r"\curvearrowright",
    "blank": r"{-}",
    "Del": r"\nabla",
    "sb": "_",
    "sp": r"\,",
    "mbox": r"\text",
    "rlap": r"\mathrlap",
    "llap": r"\mathllap",
    "clap": r"\mathclap",
    "textsize": r"\textstyle",
    "arccot": r"\operatorname{arccot}",
    "arcsec": r"\operatorname{arcsec}",
    "arccsc": r"\operatorname{arccsc}",
    "sech": r"\operatorname{sech}",
    "csch": r"\operatorname{csch}",
    "sgn": r"\operatorname{sgn}",
    "sign": r"\operatorname{sign}",
    "box": r"\square",
    "plus": "+",
    # Standard blackboard / calligraphic / fraktur shorthand used in nLab pages
    "PP": r"\mathbb{P}",
    "Q": r"\mathbb{Q}",
    "cO": r"\mathcal{O}",
    "cP": r"\mathcal{P}",
    "cT": r"\mathcal{T}",
    "mg": r"\mathfrak{g}",
    # Verified unambiguous upstream nLab TeX typos
    "mathb": r"\mathbb",
    "matbb": r"\mathbb",
    "mnathbb": r"\mathbb",
    "athbb": r"\mathbb",
    "matbbf": r"\mathbf",
    "mathgbf": r"\mathbf",
    "matrhbf": r"\mathbf",
    "mthbf": r"\mathbf",
    "mathbd": r"\mathbf",
    "mathf": r"\mathbf",
    "matcal": r"\mathcal",
    "mathal": r"\mathcal",
    "mmathcal": r"\mathcal",
    "nathcal": r"\mathcal",
    "mathfral": r"\mathfrak",
    "mathrak": r"\mathfrak",
    "lamba": r"\lambda",
    "Lamba": r"\Lambda",
    "lamda": r"\lambda",
    "alphe": r"\alpha",
    "aloha": r"\alpha",
    "epilon": r"\epsilon",
    "epsion": r"\epsilon",
    "Gama": r"\Gamma",
    "gama": r"\gamma",
    "omgea": r"\omega",
    "rchi": r"\chi",
    "xhi": r"\chi",
    "veps": r"\varepsilon",
    "pho": r"\phi",
    "vu": r"\nu",
    "Deta": r"\Delta",
    "that": r"\theta",
    "pin": r"\psi",
    "cloneqq": r"\coloneqq",
    "colob": r"\colon",
    "colol": r"\colon",
    "colonb": r"\colon",
    "con": r"\colon",
    "dahsv": r"\dashv",
    "dasv": r"\dashv",
    "simewq": r"\simeq",
    "someq": r"\simeq",
    "wim": r"\sim",
    "bulllet": r"\bullet",
    "inft": r"\infty",
    "inffty": r"\infty",
    "parital": r"\partial",
    "subet": r"\subset",
    "usbset": r"\subset",
    "oplu": r"\oplus",
    "otime": r"\otimes",
    "otimess": r"\otimes",
    "letimes": r"\ltimes",
    "corpdod": r"\coprod",
    "limt": r"\lim",
    "llt": r"\ll",
    "pahntom": r"\phantom",
    "phanrtom": r"\phantom",
    "overet": r"\overset",
    "oversey": r"\overset",
    "ovserset": r"\overset",
    "stackrerl": r"\stackrel",
    "athllap": r"\mathllap",
    "mathrlal": r"\mathrlap",
    "dlap": r"\mathclap",
    "trac": r"\frac",
    "hatt": r"\hat",
    "jhat": r"\hat",
    "at": r"\hat",
    "bart": r"\bar",
    "bat": r"\bar",
    "scqup": r"\sqcup",
    "hookrightarow": r"\hookrightarrow",
    "ookrightarrow": r"\hookrightarrow",
    "lookrightarrow": r"\hookrightarrow",
    "longightarrow": r"\longrightarrow",
    "longrightarrpw": r"\longrightarrow",
    "leftarow": r"\leftarrow",
    "LeftRightarrow": r"\Leftrightarrow",
    "twohearightarrow": r"\twoheadrightarrow",
    "mapstp": r"\mapsto",
    "maptos": r"\mapsto",
    "maptso": r"\mapsto",
    "langlw": r"\langle",
    "lanlge": r"\langle",
    "swArr": r"\swArrow",
    "vect": r"\vec",
    "on": r"\in",
    "ht": r"\gt",
    "ig": r"\big",
    "BOT": r"\bot",
    "rhi": r"\rho",
    "o": r"\to",
    "edge": r"\wedge",
    "cdotH": r"\cdot H",
    "inV": r"\in V",
    "inI": r"\in I",
    "timesS": r"\times S",
    "timesk": r"\times k",
    "toF": r"\to F",
    "toE": r"\to E",
    "neqX": r"\neq X",
    "rightarrowC": r"\rightarrow C",
    "PhiY": r"\Phi Y",
    "etaR": r"\eta_R",
    "chiPT": r"\chi\mathrm{PT}",
    "inftyGrpd": r"\infty\mathrm{Grpd}",
    "if": r"\text{if }",
    "or": r"\text{or}",
    "otherwise": r"\text{otherwise}",
    "open": r"\text{open}",
    "true": r"\mathrm{true}",
    "weight": r"\text{weight}",
    "bibrane": r"\mathrm{bi\text{-}brane}",
    "ocf": r"\mathrm{cof}",
    "math": r"\mathrm{math}",
    "maps": r"\colon",
}

# Verified nLab upright operator / category / type-theory identifier macros lowered to \mathrm{...}
# (kept inline rather than cluttering scope_symbols with page-local names).
NLAB_UPRIGHT_OPS: set[str] = {
    "Ac", "Actions", "Ad", "Alg", "An", "Arr", "At", "Average", "BV", "BiSect", "Bun", "Bund",
    "CE", "CRing", "CartSp", "Ch", "Cl", "Cof", "Comp", "Con", "Cone", "Const", "Core", "Cube",
    "Cvx", "DGCat", "DSt", "Desc", "Diff", "Div", "Emb", "Fil", "FinPoset", "Finset", "Frac",
    "Frame", "Frob", "Func", "Geo", "Geov", "Gr", "Grey", "Groupoids", "Grp", "Grps", "Hdn",
    "Hilb", "Imm", "Int", "IsEquiv", "Isom", "Kan", "LConst", "LGrass", "Lan", "Leaf", "Man",
    "Maps", "Match", "Mon", "NSymm", "Node", "Nodes", "OM", "Ob", "Op", "Ops", "Ord", "Ouv",
    "PPhi", "Param", "Perf", "Poly", "Pos", "PreSpectrum", "ProSet", "Prod", "Pros", "Proset",
    "Pt", "QBit", "QSymm", "RH", "Rep", "Rh", "Ring", "SCvx", "SU", "Schur", "Sel", "Seq",
    "Simp", "SimpSet", "Singularities", "SortOf", "Sp", "Spaces", "Spect", "Spectrum", "Spin",
    "Spt", "Stab", "Str", "StrExt", "TV", "Tr", "Tw", "Type", "VBun", "Zar",
    "aim", "aker", "an", "biid", "bind", "boxes", "bracket", "card", "cat", "cl", "classical",
    "coDisc", "codim", "coev", "coim", "comp", "conn", "cons", "const", "conv", "corec", "del",
    "dist", "el", "et", "ev", "eval", "even", "ex", "fib", "fil", "hol", "inj", "inv", "iso",
    "kg", "layers", "lcm", "lemmab", "len", "length", "lev", "lf", "loc", "lr", "lrl", "map",
    "mult", "mx", "nd", "ob", "obj", "offsets", "ord", "pb", "pert", "pr", "pred", "proj",
    "qSet", "qc", "ran", "rat", "rcone", "refl", "return", "rig", "rlr", "rtt", "sPhi", "sd", "sing",
    "spin", "stable", "strict", "supp", "theorem", "theorema", "tot", "tra", "trans", "trunc",
    "unit", "unr",
}

# Verified single-letter accidental backslashes in nLab math (e.g. `\X` -> `X`, `\d` -> `\mathrm{d}`)
NLAB_SINGLE_LETTER_MAP: dict[str, str] = {
    "A": "A", "B": "B", "C": "C", "D": "D", "E": "E", "G": "G", "I": "I", "J": "J",
    "L": "L", "M": "M", "N": r"\mathbb{N}", "T": "T", "U": "U", "V": "V", "W": "W",
    "X": "X", "Y": "Y",
    "a": "a", "b": "b", "d": r"\mathrm{d}", "e": r"\mathrm{e}", "f": "f", "g": "g",
    "i": "i", "k": "k", "m": r"\mathrm{m}", "n": "n", "p": "p", "s": r"\mathrm{s}",
    "x": "x", "y": "y", "z": "z",
}

# Match control words with EVEN preceding backslashes so matrix row-breaks `\\C` or `\\a` are NEVER corrupted!
ALL_KNOWN_LOWERINGS_RE = re.compile(
    r"(?<!\\)((?:\\\\)*)\\([A-Za-z]+)(?![A-Za-z])"
)


def convert_root_cmd(math_src: str) -> str:
    """Convert itex2MML `\\root{n}{x}` or `\\root n {x}` into KaTeX `\\sqrt[n]{x}`."""
    out: list[str] = []
    i = 0
    n = len(math_src)
    needle = r"\root"
    while i < n:
        pos = math_src.find(needle, i)
        if pos == -1:
            out.append(math_src[i:])
            break
        after = pos + len(needle)
        if after < n and math_src[after].isalpha():
            out.append(math_src[i:after])
            i = after
            continue
        out.append(math_src[i:pos])
        j = after
        while j < n and math_src[j].isspace():
            j += 1
        # Read degree atom (braced `{n}` or single char/command)
        if j < n and math_src[j] == "{":
            deg_b = read_balanced(math_src, j, "{", "}")
            if deg_b is None:
                out.append(r"\sqrt")
                i = after
                continue
            deg, j = deg_b
        elif j < n:
            deg = math_src[j]
            j += 1
        else:
            out.append(r"\sqrt")
            i = after
            continue
        while j < n and math_src[j].isspace():
            j += 1
        if j < n and math_src[j] == "{":
            rad_b = read_balanced(math_src, j, "{", "}")
            if rad_b is not None:
                rad, j = rad_b
                out.append(rf"\sqrt[{deg}]{{{convert_root_cmd(rad)}}}")
                i = j
                continue
        out.append(rf"\sqrt[{deg}]")
        i = j
    return "".join(out)


def convert_one_arg_template(math_src: str, cmd: str, prefix: str, suffix: str) -> str:
    """Replace `\\cmd{X}` with `prefix + X + suffix` using balanced braces."""
    out: list[str] = []
    i = 0
    n = len(math_src)
    needle = "\\" + cmd
    nlen = len(needle)
    while i < n:
        pos = math_src.find(needle, i)
        if pos == -1:
            out.append(math_src[i:])
            break
        after = pos + nlen
        if after < n and math_src[after].isalpha():
            out.append(math_src[i:after])
            i = after
            continue
        out.append(math_src[i:pos])
        j = after
        while j < n and math_src[j].isspace():
            j += 1
        if j < n and math_src[j] == "{":
            bal = read_balanced(math_src, j, "{", "}")
            if bal is not None:
                out.append(f"{prefix}{bal[0]}{suffix}")
                i = bal[1]
                continue
        out.append(prefix + suffix)
        i = after
    return "".join(out)


def convert_tabular_to_array(math_src: str) -> str:
    """Convert LaTeX `\\begin{tabular}{colspec}...\\end{tabular}` inside math/diagrams into
    KaTeX `\\begin{array}{colspec}...\\end{array}`, wrapping prose runs in `\\text{...}` while
    preserving embedded `$...$` math spans and TeX commands like `\\phantom{...}`.
    """
    pat = re.compile(r"\\begin\{tabular\}\s*\{([^}]*)\}([\s\S]*?)\\end\{tabular\}")

    def wrap_tabular_cell(cell: str) -> str:
        c = cell.strip()
        if not c:
            return ""
        if c.startswith(r"\phantom{") and c.endswith("}"):
            return c
        parts: list[str] = []
        pos = 0
        for m in re.finditer(r"\$([^$]+)\$", c):
            pre = c[pos : m.start()]
            if pre:
                parts.append(rf"\text{{{pre}}}")
            parts.append(m.group(1))
            pos = m.end()
        tail = c[pos:]
        if tail:
            if tail.strip().startswith(r"\phantom{") and tail.strip().endswith("}"):
                parts.append(tail.strip())
            else:
                parts.append(rf"\text{{{tail}}}")
        return "".join(parts)

    def repl(m: re.Match[str]) -> str:
        colspec = re.sub(r"[^lcr|:]", "c", m.group(1).lower()) or "c"
        body = m.group(2)
        rows = re.split(r"\\\\", body)
        out_rows = []
        for row in rows:
            cells = row.split("&")
            out_rows.append(" & ".join(wrap_tabular_cell(cell) for cell in cells))
        return rf"\begin{{array}}{{{colspec}}} " + r" \\ ".join(out_rows) + r" \end{array}"

    return pat.sub(repl, math_src)


def decode_math_html_entities(s: str) -> str:
    """Decode numeric and named HTML entities inside math spans safely for KaTeX."""
    if "&" not in s:
        return s
    # Explicit math-safe entity overrides first
    for ent, tex_rep in MATH_ENTITY_MAP.items():
        if ent in s or ent.lower() in s:
            s = re.sub(re.escape(ent), lambda _: tex_rep, s, flags=re.I)
    # Context-aware &amp;: inside \text{...} or \mathbin{...} or non-alignment math -> \&,
    # otherwise (alignment separator inside array/aligned/matrix/cases) -> &.
    if "&amp;" in s or "&AMP;" in s:
        has_align_env = bool(
            re.search(
                r"\\begin\{(?:array|aligned|align|align\*|matrix|pmatrix|bmatrix|vmatrix|cases|dcases|split|gathered)\}|\\array\s*\{",
                s,
            )
        )
        # First replace &amp; inside \text{...} / \mathbin{...} / \mathrel{...} -> \&
        out_a: list[str] = []
        idx = 0
        n = len(s)
        while idx < n:
            m_wrap = re.search(r"\\(?:text|mathbin|mathrel|operatorname)\s*\{", s[idx:])
            if not m_wrap:
                out_a.append(s[idx:])
                break
            start_w = idx + m_wrap.start()
            brace_pos = idx + m_wrap.end() - 1
            bal = read_balanced(s, brace_pos, "{", "}")
            if bal is None:
                out_a.append(s[idx:])
                break
            out_a.append(s[idx:start_w])
            inner_w = re.sub(r"&amp;", r"\\&", bal[0], flags=re.I)
            out_a.append(s[start_w : brace_pos + 1] + inner_w + "}")
            idx = bal[1]
        s = "".join(out_a)
        if has_align_env:
            s = re.sub(r"&amp;", "&", s, flags=re.I)
        else:
            s = re.sub(r"&amp;", r"\\&", s, flags=re.I)

    # Decode remaining numeric (&#...;) and named (&eacute;, &ndash;, etc.) entities
    def repl_ent(m: re.Match[str]) -> str:
        raw = m.group(0)
        dec = html.unescape(raw)
        if dec == raw:
            return raw
        if dec == "&":
            return r"\&"
        if dec == "$":
            return r"\$"
        if dec == "#":
            return r"\#"
        return dec

    s = re.sub(r"&(?:#x[0-9a-fA-F]+|#\d+|[A-Za-z][A-Za-z0-9]{1,20});", repl_ent, s)
    return s


# Commands taking 1 braced argument (accent/font/lap/box) or 2 arguments (overset/underset/stackrel/frac)
ONE_ARG_TEX_CMDS = {
    "mathbf", "mathcal", "mathbb", "mathfrak", "mathrm", "mathit", "mathsf", "mathtt",
    "mathscr", "operatorname", "text", "textbf", "textit", "textrm", "texttt", "mathsf",
    "hat", "widehat", "tilde", "widetilde", "bar", "overline", "underline", "vec", "dot",
    "ddot", "check", "acute", "grave", "breve", "mathring", "underbrace", "overbrace",
    "mathllap", "mathrlap", "mathclap", "phantom", "hphantom", "vphantom", "sqrt", "boxed",
    "mathbin", "mathord", "mathrel", "mathop",
}
TWO_ARG_TEX_CMDS = {"overset", "underset", "stackrel", "frac", "tfrac", "dfrac", "textcolor", "color"}
ACCENT_CMDS_NEED_BRACE = {
    "hat", "widehat", "tilde", "widetilde", "bar", "overline", "underline", "vec",
    "dot", "ddot", "check", "acute", "grave", "breve", "mathring", "sqrt",
}
BARE_SCRIPT_OPERATORS = {
    "int", "oint", "inf", "sup", "min", "max", "coprod", "prod", "sum", "det",
    "lim", "liminf", "limsup", "ker", "dim", "deg", "gcd", "exp", "log", "ln",
    "sin", "cos", "tan", "arg", "Pr", "hom",
}


def read_tex_atom_span(s: str, i: int) -> int | None:
    """Return end index of one complete TeX atom starting at `i` (skipping leading whitespace),
    consuming arguments of known 1-arg / 2-arg commands and `\\left...\\right` groups.
    """
    n = len(s)
    while i < n and s[i].isspace():
        i += 1
    if i >= n:
        return None
    if s[i] == "{":
        bal = read_balanced(s, i, "{", "}")
        return bal[1] if bal is not None else None
    if s[i] == "\\":
        j = i + 1
        if j >= n:
            return None
        if s[j].isalpha():
            while j < n and s[j].isalpha():
                j += 1
            cmd = s[i + 1 : j]
            if cmd == "left":
                # Match balanced \left ... \right <delim>
                depth = 1
                k = j
                while k < n and depth > 0:
                    if s.startswith(r"\left", k) and (k + 5 >= n or not s[k + 5].isalpha()):
                        depth += 1
                        k += 5
                        continue
                    if s.startswith(r"\right", k) and (k + 6 >= n or not s[k + 6].isalpha()):
                        depth -= 1
                        k += 6
                        if depth == 0:
                            while k < n and s[k].isspace():
                                k += 1
                            if k < n:
                                if s[k] == "\\" and k + 1 < n:
                                    k += 2
                                    while k < n and s[k].isalpha():
                                        k += 1
                                else:
                                    k += 1
                            return k
                        continue
                    k += 1
                return None
            if cmd in ONE_ARG_TEX_CMDS:
                # Optional [arg] for \sqrt[n]{x}
                k = j
                while k < n and s[k].isspace():
                    k += 1
                if cmd == "sqrt" and k < n and s[k] == "[":
                    opt = read_balanced(s, k, "[", "]")
                    if opt is not None:
                        k = opt[1]
                arg1 = read_tex_atom_span(s, k)
                return arg1 if arg1 is not None else j
            if cmd in TWO_ARG_TEX_CMDS:
                arg1 = read_tex_atom_span(s, j)
                if arg1 is None:
                    return j
                arg2 = read_tex_atom_span(s, arg1)
                return arg2 if arg2 is not None else arg1
            return j
        return j + 1
    return i + 1


def brace_unbraced_cmd_args(s: str) -> str:
    """Brace unbraced command-with-argument operands for KaTeX:
    - `\\hat \\mathbf{c}` -> `\\hat{\\mathbf{c}}`
    - `\\sqrt \\left(...\\right)` -> `\\sqrt{\\left(...\\right)}`
    - `\\underset{A}\\underbrace{B}` -> `\\underset{A}{\\underbrace{B}}`
    - `\\overset \\underset{A}{B} ...` -> `\\overset{\\underset{A}{B}}{...}`
    - `_\\mathllap{...}` -> `_{\\mathllap{...}}`, `_\\int` -> `_{\\int}`
    """
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        # 1. Subscript / superscript followed by unbraced multi-token command or bare operator
        if ch in ("_", "^") and (i == 0 or s[i - 1] != "\\"):
            j = i + 1
            while j < n and s[j].isspace():
                j += 1
            if j < n and s[j] == "\\":
                k = j + 1
                while k < n and s[k].isalpha():
                    k += 1
                cmd = s[j + 1 : k]
                if cmd in ONE_ARG_TEX_CMDS or cmd in TWO_ARG_TEX_CMDS:
                    end = read_tex_atom_span(s, j)
                    if end is not None and end > k:
                        inner = brace_unbraced_cmd_args(s[j:end])
                        out.append(f"{ch}{{{inner}}}")
                        i = end
                        continue
                if cmd in BARE_SCRIPT_OPERATORS:
                    out.append(f"{ch}{{\\{cmd}}}")
                    i = k
                    continue
            out.append(ch)
            i += 1
            continue

        # 2. Accent / decorator / 2-arg command whose argument starts with `\` (not `{`)
        if ch == "\\" and i + 1 < n and s[i + 1].isalpha():
            j = i + 1
            while j < n and s[j].isalpha():
                j += 1
            cmd = s[i + 1 : j]
            if cmd in ACCENT_CMDS_NEED_BRACE:
                k = j
                opt_txt = ""
                while k < n and s[k].isspace():
                    k += 1
                if cmd == "sqrt" and k < n and s[k] == "[":
                    opt = read_balanced(s, k, "[", "]")
                    if opt is not None:
                        opt_txt = s[k : opt[1]]
                        k = opt[1]
                        while k < n and s[k].isspace():
                            k += 1
                if k < n and s[k] == "\\":
                    m2 = k + 1
                    while m2 < n and s[m2].isalpha():
                        m2 += 1
                    subcmd = s[k + 1 : m2]
                    if subcmd in ONE_ARG_TEX_CMDS or subcmd in TWO_ARG_TEX_CMDS or subcmd == "left":
                        end = read_tex_atom_span(s, k)
                        if end is not None:
                            inner = brace_unbraced_cmd_args(s[k:end])
                            out.append(f"\\{cmd}{opt_txt}{{{inner}}}")
                            i = end
                            continue
            if cmd in ("overset", "underset", "stackrel"):
                # Ensure both argument 1 and argument 2 are braced when they are commands with args
                k = j
                while k < n and s[k].isspace():
                    k += 1
                a1_end = read_tex_atom_span(s, k)
                if a1_end is not None:
                    a1_raw = s[k:a1_end].strip()
                    k2 = a1_end
                    while k2 < n and s[k2].isspace():
                        k2 += 1
                    a2_end = read_tex_atom_span(s, k2)
                    if a2_end is not None:
                        a2_raw = s[k2:a2_end].strip()
                        need_fix = (not a1_raw.startswith("{") and a1_raw.startswith("\\") and len(a1_raw) > 1) or (
                            not a2_raw.startswith("{") and a2_raw.startswith("\\") and len(a2_raw) > 1
                        )
                        if need_fix:
                            a1_b = a1_raw if a1_raw.startswith("{") else "{" + brace_unbraced_cmd_args(a1_raw) + "}"
                            a2_b = a2_raw if a2_raw.startswith("{") else "{" + brace_unbraced_cmd_args(a2_raw) + "}"
                            if a1_raw.startswith("{"):
                                a1_b = "{" + brace_unbraced_cmd_args(a1_raw[1:-1]) + "}"
                            if a2_raw.startswith("{"):
                                a2_b = "{" + brace_unbraced_cmd_args(a2_raw[1:-1]) + "}"
                            out.append(f"\\{cmd}{a1_b}{a2_b}")
                            i = a2_end
                            continue
            out.append(s[i:j])
            i = j
            continue

        if ch == "\\" and i + 1 < n:
            out.append(s[i : i + 2])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def fix_double_scripts(s: str) -> str:
    """Resolve itex2MML chained subscripts/superscripts (`X_a_b` -> `{X_a}_b`, `X^{a}^{b}` -> `{X^{a}}^{b}`,
    `H'_D^{-2n}` -> `{H'_D}^{-2n}`, `f' '` -> `f''`, `^{}^b` -> `^b`) so KaTeX parses them cleanly.
    """
    # Empty script followed by another script of same kind
    s = re.sub(r"\^\{\}\s*\^", "^", s)
    s = re.sub(r"_\{\}\s*_", "_", s)
    # Space between primes (`f' '(x)` -> `f''(x)`)
    s = re.sub(r"'\s+'", "''", s)
    # Left-superscript separated by whitespace after a superscripted atom: `(-1)^{|f|} ^t` -> `(-1)^{|f|} {}^t`
    s = re.sub(r"(\^(?:\{[^{}]*\}|[A-Za-z0-9]))[ \t]+\^", r"\1 {}^", s)

    # Iteratively wrap `atom <script1> [<other_script>] <same_script2>` into `{atom <script1> [<other_script>]}<same_script2>`
    def _wrap_pass(text: str) -> str:
        n = len(text)
        # Scan left-to-right tracking tokens at current brace level; recurse into {...}
        # Simple token-stream approach: collect top-level atoms with their attached scripts.
        out: list[str] = []
        i = 0
        while i < n:
            if text[i] == "{":
                bal = read_balanced(text, i, "{", "}")
                if bal is not None:
                    base = "{" + _wrap_pass(bal[0]) + "}"
                    i = bal[1]
                else:
                    out.append(text[i])
                    i += 1
                    continue
            elif text[i] == "\\" and i + 1 < n:
                j = i + 1
                if text[j].isalpha():
                    while j < n and text[j].isalpha():
                        j += 1
                    cmd = text[i + 1 : j]
                    if cmd in ("begin", "end"):
                        out.append(text[i:j])
                        i = j
                        continue
                    base = text[i:j]
                    i = j
                elif text[j] in ("{", "}", "|"):
                    base = text[i : i + 2]
                    i += 2
                else:
                    out.append(text[i : i + 2])
                    i += 2
                    continue
            elif text[i] in ("_", "^", "'"):
                out.append(text[i])
                i += 1
                continue
            else:
                base = text[i]
                i += 1

            # Absorb primes and scripts directly attached to `base`
            has_sub = False
            has_sup = False
            cur = base
            while i < n:
                j = i
                # Only allow whitespace before script if it's NOT after a newline-empty or separated token
                # Wait: in TeX, `A_1 _2` or `A_1_2` without newline attaches to A
                while j < n and text[j] in (" ", "\t"):
                    j += 1
                if j < n and text[j] == "'":
                    # Primes count as superscript in KaTeX
                    k = j
                    while k < n and text[k] == "'":
                        k += 1
                    if has_sup:
                        cur = "{" + cur + "}" + text[j:k]
                        has_sub = False
                    else:
                        cur = cur + text[j:k]
                        has_sup = True
                    i = k
                    continue
                if j < n and text[j] in ("_", "^"):
                    kind = text[j]
                    arg_start = j + 1
                    while arg_start < n and text[arg_start] in (" ", "\t"):
                        arg_start += 1
                    if arg_start >= n:
                        break
                    if text[arg_start] == "{":
                        bal2 = read_balanced(text, arg_start, "{", "}")
                        if bal2 is None:
                            break
                        arg_txt = "{" + _wrap_pass(bal2[0]) + "}"
                        arg_end = bal2[1]
                    elif text[arg_start] == "\\" and arg_start + 1 < n:
                        k = arg_start + 1
                        if text[k].isalpha():
                            while k < n and text[k].isalpha():
                                k += 1
                            arg_txt = text[arg_start:k]
                            arg_end = k
                        else:
                            arg_txt = text[arg_start : arg_start + 2]
                            arg_end = arg_start + 2
                    else:
                        arg_txt = text[arg_start]
                        arg_end = arg_start + 1

                    if (kind == "_" and has_sub) or (kind == "^" and has_sup):
                        cur = "{" + cur + "}" + kind + arg_txt
                        has_sub = kind == "_"
                        has_sup = kind == "^"
                    else:
                        cur = cur + kind + arg_txt
                        if kind == "_":
                            has_sub = True
                        else:
                            has_sup = True
                    i = arg_end
                    continue
                break
            out.append(cur)
        return "".join(out)

    return _wrap_pass(s)


def fix_text_mode_math_cmds(s: str) -> str:
    """Fix math-only commands (e.g. `\\infty`) mistakenly placed inside `\\text{...}`."""
    if r"\text{" not in s:
        return s
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        pos = s.find(r"\text{", i)
        if pos == -1:
            out.append(s[i:])
            break
        bal = read_balanced(s, pos + 5, "{", "}")
        if bal is None:
            out.append(s[i:])
            break
        out.append(s[i:pos])
        inner = bal[0]
        # Replace bare `_` inside `\text{_}` -> `\_`
        inner = re.sub(r"(?<!\\)_", r"\\_", inner)
        # If `\infty` appears inside `\text{...}` without `$`, break out of \text
        if r"\infty" in inner and "$" not in inner:
            inner = re.sub(r"\\infty\b", r"}\\infty\\text{", inner)
            inner = re.sub(r"\\text\{\}", "", rf"\text{{{inner}}}")
            out.append(inner)
        else:
            out.append(rf"\text{{{inner}}}")
        i = bal[1]
    return "".join(out)


def normalize_math_macros_and_entities(s: str) -> str:
    """Apply curated itex2MML/operator/typo lowerings and HTML entity decoding cleanly."""
    s = decode_math_html_entities(s)

    # Fix broken `\mathca;{C}` typo before general macro map
    s = s.replace(r"\mathca;{", r"\mathcal{")
    # Fix `\underoversey` before `\underoverset`
    s = re.sub(r"\\underoversey\b", r"\\underoverset", s)

    if r"\underoverset" in s:
        s = convert_underoverset(s)
    if r"\array" in s:
        s = convert_itex_arrays(s)
    if r"\multiscripts" in s:
        s = convert_multiscripts(s)
    if r"\root" in s:
        s = convert_root_cmd(s)
    if r"\slash" in s:
        s = convert_one_arg_template(s, "slash", r"\not{", "}")
    if r"\abs" in s:
        s = convert_one_arg_template(s, "abs", r"\left|", r"\right|")
    if r"\begin{tabular}" in s:
        s = convert_tabular_to_array(s)

    # Unwrap box commands (including nested `$...$` inside `\scalebox{...}{$...$}`)
    for cmd, skip_first in (
        ("scalebox", True),
        ("raisebox", True),
        ("rotatebox", True),
        ("mathraisebox", True),
    ):
        if "\\" + cmd in s:
            s = unwrap_one_arg_cmd(s, cmd, skip_first_arg=skip_first)

    # Convert xcolor `rgb,255:red,R;green,G;blue,B` into KaTeX `#RRGGBB`
    if "rgb,255:" in s:
        def repl_rgb(m: re.Match[str]) -> str:
            r = max(0, min(255, int(m.group(1))))
            g = max(0, min(255, int(m.group(2))))
            b = max(0, min(255, int(m.group(3))))
            return f"\\textcolor{{#{r:02x}{g:02x}{b:02x}}}"
        s = re.sub(
            r"\\textcolor\{rgb,255:red,(\d+);green,(\d+);blue,(\d+)\}",
            repl_rgb,
            s,
        )

    # Fix specific context-dependent source typos before general macro table (preserving `\\` row breaks!)
    # `\F_1`, `\F_2` -> `\mathbb{F}_1`, `\mathbb{F}_2`; `\F_\nabla` -> `F_\nabla`
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\F(?=_\{?[0-9pq]\b)", r"\1\\mathbb{F}", s)
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\F(?![A-Za-z])", r"\1F", s)
    # `\char` when NOT followed by digit / quote / `"` / `'` -> `\operatorname{char}`
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\char(?![A-Za-z0-9\"'`])", r"\1\\operatorname{char}", s)
    # `\c_2` / `\c_n` (accidental backslash on c, not cedilla accent `\c{c}`) -> `c_`
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\c(?=_)", r"\1c", s)
    # `\H` not followed by `{` (accidental backslash on cohomology H, not Hungarian umlaut `\H{o}`)
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\H(?![A-Za-z{])", r"\1H", s)
    # `k_\u` -> `k_\mu`, `\mathbf{f\r}` -> `\mathbf{fr}`, `\. ` -> `\, .`, `Y_\red` -> `Y_{\mathrm{red}}`
    s = re.sub(r"_\\u(?![A-Za-z{])", r"_\\mu", s)
    s = s.replace(r"\mathbf{f\r}", r"\mathbf{fr}")
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\\.(?=\s|\\tag|$)", r"\1\\,.", s)
    s = re.sub(r"_\\red(?![A-Za-z{])", r"_{\\mathrm{red}}", s)

    # Apply exact curated macro lowerings (even-backslash & word-boundary safe)
    def repl_macro(m: re.Match[str]) -> str:
        lead = m.group(1)
        cmd = m.group(2)
        if cmd in ITEX_MACRO_MAP:
            return lead + ITEX_MACRO_MAP[cmd]
        if cmd in NLAB_UPRIGHT_OPS:
            return lead + rf"\mathrm{{{cmd}}}"
        if cmd in NLAB_SINGLE_LETTER_MAP:
            rep = NLAB_SINGLE_LETTER_MAP[cmd]
            # Add a leading space if `rep` starts with a letter so `\times\k` never pastes into `\timesk`
            if rep and rep[0].isalpha() and not lead:
                return " " + rep
            return lead + rep
        return m.group(0)

    s = ALL_KNOWN_LOWERINGS_RE.sub(repl_macro, s)
    return s


def fix_array_and_cases_envs(s: str) -> str:
    """Fix missing column specs on `\\begin{array}`, uppercase column align chars (`C`/`L`/`R`),
    and bare `\\left\\{ ... & ... \\right.` without `\\begin{array}` / `\\begin{cases}`.
    """
    # Lowercase uppercase alignment letters in \begin{array}{cccC}
    s = re.sub(
        r"\\begin\{array\}\{([lcrLCR|:]+)\}",
        lambda m: f"\\begin{{array}}{{{m.group(1).lower()}}}",
        s,
    )
    # Missing column spec immediately after \begin{array} (not followed by `{`)
    def repl_bare_array(m: re.Match[str]) -> str:
        body = m.group(1)
        max_cols = max((row.count("&") + 1 for row in body.split(r"\\")), default=1)
        col_spec = "c" * min(max_cols, 24)
        return rf"\begin{{array}}{{{col_spec}}}{body}\end{{array}}"

    s = re.sub(
        r"\\begin\{array\}(?!\s*\{)([\s\S]*?)\\end\{array\}",
        repl_bare_array,
        s,
    )
    # Bare `\left\{ ... & ... \\ ... \right.` without an inner array/cases/matrix
    def repl_bare_cases(m: re.Match[str]) -> str:
        inner = m.group(1)
        if "&" in inner and r"\\" in inner and r"\begin{" not in inner:
            return rf"\begin{{cases}}{inner}\end{{cases}}"
        return m.group(0)

    s = re.sub(r"\\left\\\{([\s\S]*?)\\right\.", repl_bare_cases, s)
    return s


def clean_math_span(
    span: str, anchors: dict[str, str], eq_counter: list[int], is_display: bool
) -> str:
    s = span
    # Strip HTML `<a href="...">label</a>` links embedded inside `\text{...}` in math
    if "<a " in s.lower() or "</a>" in s.lower():
        s = re.sub(r"<a\b[^>]*>([\s\S]*?)</a>", r"\1", s, flags=re.I)
        s = re.sub(r"</?a\b[^>]*>", "", s, flags=re.I)

    # Strip stray prose list commands leaked inside math (e.g. `\end{itemize}` inside `\begin{cases}`)
    s = re.sub(r"\\(?:begin|end)\{(?:itemize|enumerate)\}", "", s)

    # Number labeled display equations and strip \label{...} without leaving blank lines
    eq_tag = None
    for m in re.finditer(r"\\label\{([^}]*)\}", s):
        k = m.group(1).strip()
        if k:
            if k in anchors and anchors[k].isdigit():
                eq_tag = anchors[k]
            else:
                eq_counter[0] += 1
                eq_tag = str(eq_counter[0])
                anchors[k] = eq_tag
    s = re.sub(r"[ \t]*\\label\{[^}]*\}[ \t]*\n?", "", s)
    if eq_tag and is_display and r"\tag{" not in s:
        s = s.rstrip() + f" \\tag{{{eq_tag}}}"

    # Resolve any stray \ref{...} / \eqref{...} inside math into \text{...}
    def repl_math_ref(m: re.Match[str]) -> str:
        is_eq = m.group(1) == "eq"
        key = m.group(2).strip()
        res = anchors.get(key)
        if not res:
            res = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key).replace("_", " ").replace("-", " ")
        return rf"\text{{({res})}}" if is_eq else rf"\text{{{res}}}"

    if r"\ref{" in s or r"\eqref{" in s:
        s = re.sub(r"\\(eq)?ref\{([^}]*)\}", repl_math_ref, s)

    # Fix stray `\(` inside `$...$` math (e.g. `\(E \circ E)` -> `(E \circ E)`)
    s = re.sub(r"(?<!\\)\\\(", "(", s)
    # Fix missing closing brace on `^{\mathrlap{\stackrel{X}}}` before `\\` BEFORE `convert_itex_arrays`
    # so `read_balanced` on `\array{...}` closes at the real array boundary instead of swallowing `}`
    s = re.sub(
        r"(\^\{[ \t]*\\(?:mathrlap|mathllap|mathclap)\{)\\stackrel(\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})\}(?=\s*\\\\)",
        r"\1\2}}",
        s,
    )
    # Fix `\stackrel{A}` missing its 2nd argument immediately before `}` -> `A`
    s = re.sub(r"\\stackrel\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}(?=\s*\})", r"\1", s)

    s = normalize_math_macros_and_entities(s)

    # Handle `$` inside display math (e.g. `$$A = B$ for all $x$$` or `$$$\ldots$$$`)
    if is_display and "$" in s:
        stripped = s.strip()
        if len(stripped) >= 2 and stripped.startswith("$") and stripped.endswith("$") and stripped.count("$") == 2:
            s = stripped[1:-1]
        else:
            # Convert balanced `$ prose $` switches inside display math into `\text{ prose }`
            s = re.sub(
                r"(?<!\\)\$([^$\n]+?)(?<!\\)\$",
                lambda m: (
                    rf"\text{{{m.group(1)}}}"
                    if re.search(r"[A-Za-z]{2,}", m.group(1)) and "\\" not in m.group(1)
                    else m.group(1)
                ),
                s,
            )
            # Remove any leftover stray unescaped `$` inside display math
            s = re.sub(r"(?<!\\)\$", "", s)

    s = fix_array_and_cases_envs(s)

    # Escape unescaped `#` inside math -> `\#` (apartness relation, connected sum, sharp modality)
    s = re.sub(r"(?<!\\)#", r"\\#", s)

    # Collapse long runs of `\!` (6+) into `\mkern{-<3k>mu}` so KaTeX never exceeds maxExpand
    s = re.sub(
        r"(?:\\!\s*){6,}",
        lambda m: f"\\mkern{-3 * m.group(0).count(chr(92) + '!')}mu ",
        s,
    )

    # Escape unescaped `%` in single-line math so it never comments out closing braces or `$`
    if "%" in s and "\n" not in s.strip():
        s = re.sub(r"(?<!\\)%", r"\\%", s)

    # Fix math-only commands inside `\text{...}` (e.g. `\text{... (\infty,1)-topos}`)
    s = fix_text_mode_math_cmds(s)

    # Fix `\hat _H{flat}` -> `\hat{H}_{flat}` and double underscore `V__{B_1}` -> `V_{B_1}`
    s = re.sub(r"\\hat\s*_([A-Za-z])\{([^{}]+)\}", r"\\hat{\1}_{\2}", s)
    s = re.sub(r"(?<!\\)__+", "_", s)
    # Fix `{_^n}` empty subscript directly before superscript (`_^` -> `^`) and `_{_` -> `_{`
    s = re.sub(r"_\^", "^", s)
    s = re.sub(r"_\{_", "_{", s)
    # Fix trailing bare `C^` at end of math span (e.g. `$C^$-system` typo for `$C^*$-system`)
    if re.fullmatch(r"\s*C\^\s*", s):
        s = "C^*"
    s = re.sub(r"([_^])[ \t]*$", "", s)

    # Rewrite bare `^\dot` / `_\dot` -> `^{\bullet}` and `^\hat` -> `^{\wedge}`
    s = re.sub(r"([_^])\\dot(?![A-Za-z{])", r"\1{\\bullet}", s)
    s = re.sub(r"\^\\hat(?![A-Za-z{])", r"^{\\wedge}", s)

    # Brace scope_symbols whose expansions start with `\mathbin`/`\mathord`/`\mathrel` when scripted
    s = re.sub(
        r"([_^])(\\(?:parr|esh|sslash|swArrow|seArrow|neArrow|nwArrow))(?![A-Za-z])",
        r"\1{\2}",
        s,
    )

    # Fix `^'` and `_'` (`e_0^'` -> `e_0^{\prime}`, `V_{y_'}` -> `V_{y_{\prime}}`)
    s = re.sub(r"\^'", r"^{\\prime}", s)
    s = re.sub(r"_'", r"_{\\prime}", s)

    # Fix bare trailing `_` or `^` immediately before spacing command (`a^2_ \,` -> `a^2 \,`, `\Delta^\n\;`)
    s = re.sub(r"([_^])[ \t]*(?=\\[,;:!]|\\quad|\\qquad|\n\s*\\[,;:!])", "", s)

    # Insert empty base `{}` between spacing commands and `^`/`_` (`\,^n` -> `\,{}^n`, `\quad_j` -> `\quad{}_j`)
    s = re.sub(r"(\\(?:[,;:!]|quad|qquad))[ \t]*([_^])", r"\1{}\2", s)

    # Brace unbraced accent/decorator/2-arg command args & script commands/operators
    s = brace_unbraced_cmd_args(s)

    # Fix double subscripts / double superscripts (`X_a_b` -> `{X_a}_b`, `f' '` -> `f''`, etc.)
    s = fix_double_scripts(s)

    # Brace unbraced `^op` -> `^{\mathrm{op}}` so KaTeX does not render `^o p`
    s = re.sub(r"\^op(?![A-Za-z{])", r"^{\\mathrm{op}}", s)
    # Wrap accented non-ASCII Latin inside scripts (`^{ét}` -> `^{\text{ét}}`, `_é` -> `_{\text{é}}`)
    s = re.sub(r"([_^])\{([A-Za-z]*[^\x00-\x7f][A-Za-z]*)\}", r"\1{\\text{\2}}", s)
    s = re.sub(r"([_^])([^\x00-\x7f])", r"\1{\2}", s)

    # Repair known single-span unbalanced-brace source typos (`[I^{\vee 2],D]`, `p^{length(M(G))`, `i\gt 0}`)
    s = s.replace(r"[I^{\vee 2],D]", r"[I^{\vee 2},D]")
    s = s.replace(r"\pi_{\{0,1,2,3\}h", r"\pi_{\{0,1,2,3\}}h")
    # Check remaining top-level brace balance
    depth = 0
    neg = False
    idx_b = 0
    nb = len(s)
    while idx_b < nb:
        if s[idx_b] == "%" and "\n" in s:
            nl = s.find("\n", idx_b)
            idx_b = nb if nl == -1 else nl + 1
            continue
        if s[idx_b] == "\\" and idx_b + 1 < nb:
            idx_b += 2
            continue
        if s[idx_b] == "{":
            depth += 1
        elif s[idx_b] == "}":
            depth -= 1
            if depth < 0:
                neg = True
        idx_b += 1
    if depth > 0 and not neg:
        s = s.rstrip() + ("}" * depth)
    elif depth == -1 and s.rstrip().endswith("}"):
        s = s.rstrip()[:-1]

    # Collapse blank lines inside display math so CommonMark never breaks $$ blocks
    if is_display:
        s = re.sub(r"\n[ \t]*\n+", "\n", s).strip()
    return s


def strip_maruku_and_lower_theorem_blocks(text: str, anchors: dict[str, str]) -> str:
    """Single-pass document-order lowering of both Maruku `+-- {: .num_...} ... =--`
    and LaTeX `\\begin{proposition|definition|...}` blocks using one shared counter table,
    while dropping `.rightHandSide` / `.toc` / `.clickDown` sidebars cleanly.
    """
    lines = text.splitlines()
    out: list[str] = []
    stack: list[tuple[str, str | None]] = []
    counters: dict[str, int] = {}
    skip_next_dup_heading: str | None = None

    open_re = re.compile(r"^\s*\+--\s*(\{:?\s*[^}]*\})?\s*$")
    close_re = re.compile(r"^\s*=--+\s*$")
    class_re = re.compile(r"\.([A-Za-z0-9_-]+)")
    id_re = re.compile(r"#([^}\s]+)")

    env_names = "|".join(TEX_THM_ENV_LABELS.keys())
    tex_open_re = re.compile(
        rf"\\begin\{{({env_names})\}}(?:\[([^\]]*)\])?(?:\s*\\label\{{([^}}]*)\}})?",
    )
    tex_close_re = re.compile(rf"\\end\{{({env_names})\}}")
    pending_tex_label_for: str | None = None

    def next_label(lbl: str, numbered: bool) -> str:
        if numbered:
            counters[lbl] = counters.get(lbl, 0) + 1
            return f"{lbl} {counters[lbl]}"
        return lbl

    for line in lines:
        om = open_re.match(line)
        if om:
            ial = om.group(1) or ""
            classes = class_re.findall(ial)
            ids = id_re.findall(ial)
            if any(st[0] == "drop" for st in stack) or any(
                c in {"rightHandSide", "toc", "clickDown"} for c in classes
            ):
                stack.append(("drop", None))
                continue
            label_info = None
            for c in classes:
                cl = c.lower()
                if cl in MARUKU_CLASS_LABELS:
                    label_info = MARUKU_CLASS_LABELS[cl]
                    break
            if label_info is not None:
                lbl, numbered = label_info
                full_lbl = next_label(lbl, numbered)
                for aid in ids:
                    anchors.setdefault(aid, full_lbl)
                stack.append(("keep", full_lbl))
                if lbl == "Proof":
                    out.append("")
                    out.append(f"*{full_lbl}.*")
                else:
                    out.append("")
                    out.append(f"**{full_lbl}.**")
                skip_next_dup_heading = lbl.lower()
            else:
                for aid in ids:
                    anchors.setdefault(aid, aid)
                stack.append(("keep", None))
            continue

        if close_re.match(line):
            if stack:
                mode, _ = stack.pop()
                if mode == "keep":
                    out.append("")
            skip_next_dup_heading = None
            continue

        if any(st[0] == "drop" for st in stack):
            continue

        # Capture `\label{...}` on the line immediately following `\begin{proposition}`
        if pending_tex_label_for is not None:
            lm = re.match(r"^\s*\\label\{([^}]*)\}\s*$", line)
            if lm:
                lbl_key = lm.group(1).strip()
                if lbl_key:
                    anchors.setdefault(lbl_key, pending_tex_label_for)
                pending_tex_label_for = None
                continue
            if line.strip():
                pending_tex_label_for = None

        if skip_next_dup_heading is not None:
            stripped = line.strip()
            if not stripped:
                continue
            # Match single or compound duplicate headings (`###### Definition`, `###### Definition/Proposition`)
            hm = re.match(r"^#{1,6}\s+([A-Za-z]+(?:\s*/\s*[A-Za-z]+)*)\s*#*$", stripped)
            if hm and hm.group(1).lower().startswith(skip_next_dup_heading[:4]):
                skip_next_dup_heading = None
                continue
            skip_next_dup_heading = None

        # Lower LaTeX theorem environments in document order using the SAME counters
        if r"\begin{" in line:
            def repl_tex_open(m: re.Match[str]) -> str:
                nonlocal pending_tex_label_for
                env = m.group(1)
                opt_title = (m.group(2) or "").strip()
                lbl_id = (m.group(3) or "").strip()
                lbl, numbered = TEX_THM_ENV_LABELS[env]
                full = next_label(lbl, numbered)
                if lbl_id:
                    anchors.setdefault(lbl_id, full)
                else:
                    pending_tex_label_for = full
                if lbl == "Proof":
                    return f"\n*{full}.*\n"
                if opt_title:
                    return f"\n**{full} ({opt_title}).**\n"
                return f"\n**{full}.**\n"

            line = tex_open_re.sub(repl_tex_open, line)
        if r"\end{" in line:
            line = tex_close_re.sub("\n", line)

        out.append(line)

    return "\n".join(out)


SVG_ARROW_INCLUDES = {
    "svg rightarrow": r"\rightarrow",
    "svg triplelengthrightarrow": r"\longrightarrow",
    "svg hookrightarrow": r"\hookrightarrow",
    "svg downarrow": r"\downarrow",
    "svg downarrowtail": r"\downarrow",
    "svg hookdownarrow": r"\downarrow",
    "svg searrow": r"\searrow",
    "svg nearrow": r"\nearrow",
}

TEX_DIM_RE = re.compile(
    r"^\s*[+-]?\d*(?:\.\d+)?\s*(?:em|ex|pt|pc|px|mm|cm|in|bp|dd|cc|sp|mu)\s*$",
    re.I,
)


def protect_nowiki_blocks(text: str) -> str:
    """Convert `<nowiki>...</nowiki>` verbatim wiki blocks and Maruku `~~~` tilde fences into
    standard Markdown fenced code blocks or inline code spans before Maruku/diagram/math splitting.
    """
    # Normalize Maruku `~~~ ... ~~~` tilde code fences to standard ``` fences
    if "~~~" in text:
        def repl_tilde(m: re.Match[str]) -> str:
            body = html.unescape(m.group(1)).strip("\n")
            fence = "````" if "```" in body else "```"
            return f"\n\n{fence}text\n{body}\n{fence}\n\n"
        text = re.sub(r"^[ \t]*~~~[^\n]*\n([\s\S]*?)^[ \t]*~~~[ \t]*$", repl_tilde, text, flags=re.M)

    if "<nowiki>" not in text.lower():
        return text

    def repl(m: re.Match[str]) -> str:
        body = m.group(1)
        # Unwrap redundant `<code>...</code>` inside `<nowiki>` so later HTML stripping never creates ```` ``` ````
        body = re.sub(r"^\s*<code\b[^>]*>([\s\S]*?)</code>\s*$", r"\1", body, flags=re.I)
        if "\n" in body:
            lines = body.strip("\n").splitlines()
            non_empty = [ln for ln in lines if ln.strip()]
            min_ind = min((len(ln) - len(ln.lstrip(" ")) for ln in non_empty), default=0)
            dedented = "\n".join(ln[min_ind:] if len(ln) >= min_ind else ln for ln in lines)
            fence = "````" if "```" in dedented else "```"
            return f"\n\n{fence}text\n{dedented}\n{fence}\n\n"
        stripped = body.strip()
        if not stripped:
            return ""
        if "`" in stripped:
            return f"`` {stripped} ``"
        return f"`{stripped}`"

    # Multi-line <nowiki> eats leading/trailing line spaces; single-line preserves surrounding prose spaces
    text = re.sub(r"[ \t]*<nowiki>([\s\S]*?\n[\s\S]*?)</nowiki>[ \t]*", repl, text, flags=re.I)
    text = re.sub(r"<nowiki>([^\n]*?)</nowiki>", repl, text, flags=re.I)
    return text


def replace_inline_svg_arrows(text: str) -> str:
    """Replace nLab's inline arrow SVG includes (`\\begin{svg} [[!include SVG rightarrow]] \\end{svg}`)
    with equivalent LaTeX arrow commands before general `<svg>` placeholder substitution.
    """
    if "SVG " not in text and "svg " not in text.lower():
        return text

    def repl(m: re.Match[str]) -> str:
        key = re.sub(r"\s+", " ", m.group(1).strip()).lower()
        return SVG_ARROW_INCLUDES.get(key, m.group(0))

    return re.sub(
        r"\\begin\{svg\}\s*\[\[!include\s+([^\]]+)\]\]\s*\\end\{svg\}",
        repl,
        text,
        flags=re.I,
    )


def brace_nested_matrix_in_diagram(body: str) -> str:
    """Wrap unbraced nested matrix/cases/array/aligned environments containing `&` inside
    diagram cells in `{...}` so `comm-diagram.js`'s `splitTopLevelCols` never splits them.
    """
    env_pat = re.compile(
        r"\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|cases|dcases|array|aligned)\}"
    )
    out: list[str] = []
    i = 0
    n = len(body)
    depth = 0
    while i < n:
        if body[i] == "\\" and i + 1 < n:
            m = env_pat.match(body, i)
            if m and depth == 0:
                ename = m.group(1)
                end_tag = f"\\end{{{ename}}}"
                end_pos = body.find(end_tag, m.end())
                if end_pos != -1:
                    inner = body[i : end_pos + len(end_tag)]
                    if "&" in inner:
                        out.append("{" + inner + "}")
                        i = end_pos + len(end_tag)
                        continue
            out.append(body[i : i + 2])
            i += 2
            continue
        if body[i] == "{":
            depth += 1
        elif body[i] == "}" and depth > 0:
            depth -= 1
        out.append(body[i])
        i += 1
    return "".join(out)


def clean_diagram_body(lang: str, body: str) -> str:
    """Normalize `tikzcd` / `xymatrix` diagram bodies for clean offline `comm-diagram.js` + KaTeX rendering."""
    s = body.strip()
    # Special-case rotated arrow glyphs before general \rotatebox unwrapping
    s = re.sub(r"\\rotatebox(?:\[[^\]]*\])?\{180\}\{\s*\$?\\longmapsto\$?\s*\}", r"\\mapsfrom", s)
    s = re.sub(r"\\rotatebox(?:\[[^\]]*\])?\{180\}\{\s*\$?\\mapsto\$?\s*\}", r"\\mapsfrom", s)
    s = re.sub(r"\\rotatebox(?:\[[^\]]*\])?\{-?90\}\{\s*\$?\\mapsto\$?\s*\}", r"\\downarrow", s)

    # Normalize `\mbox` -> `\text` BEFORE unwrapping `\text{... \begin{array} ...}` and `\text{\rm{...}}`
    s = re.sub(r"\\mbox(?![A-Za-z])", r"\\text", s)

    # Convert \begin{tabular} inside diagram nodes into KaTeX \begin{array}
    if r"\begin{tabular}" in s:
        s = convert_tabular_to_array(s)

    # Unwrap \text{... \begin{array}...\end{array} ...} where \begin{array} cannot live in text mode
    if r"\text{" in s and r"\begin{array}" in s:
        out_t: list[str] = []
        ti = 0
        tn = len(s)
        while ti < tn:
            pos_t = s.find(r"\text{", ti)
            if pos_t == -1:
                out_t.append(s[ti:])
                break
            bal_t = read_balanced(s, pos_t + 5, "{", "}")
            if bal_t is None:
                out_t.append(s[ti:])
                break
            out_t.append(s[ti:pos_t])
            if r"\begin{array}" in bal_t[0]:
                out_t.append("{" + bal_t[0] + "}")
            else:
                out_t.append(s[pos_t : bal_t[1]])
            ti = bal_t[1]
        s = "".join(out_t)

    # Replace `\fbox{...}` containing math/array/`$` with KaTeX math-mode `\boxed{...}`
    if r"\fbox{" in s:
        out_f: list[str] = []
        fi = 0
        fn = len(s)
        while fi < fn:
            pos_f = s.find(r"\fbox{", fi)
            if pos_f == -1:
                out_f.append(s[fi:])
                break
            bal_f = read_balanced(s, pos_f + 5, "{", "}")
            if bal_f is None:
                out_f.append(s[fi:])
                break
            out_f.append(s[fi:pos_f])
            inner_f = bal_f[0].strip()
            if len(inner_f) >= 2 and inner_f.startswith("$") and inner_f.endswith("$"):
                inner_f = inner_f[1:-1].strip()
            if r"\begin{array}" in inner_f or "\\" in inner_f:
                out_f.append(rf"\boxed{{{inner_f}}}")
            else:
                out_f.append(rf"\boxed{{\text{{{inner_f}}}}}")
            fi = bal_f[1]
        s = "".join(out_f)

    # Fix `\text{\rm{...}}` -> `\mathrm{...}` inside diagrams
    s = re.sub(r"\\text\{\\rm\{([^{}]*)\}\}", r"\\mathrm{\1}", s)

    # Unwrap \scalebox, \raisebox, \rotatebox, \mathraisebox (including nested $...$)
    for cmd in ("scalebox", "raisebox", "rotatebox", "mathraisebox"):
        if "\\" + cmd in s:
            s = unwrap_one_arg_cmd(s, cmd, skip_first_arg=True)

    # Normalize macros, entities, and box wrappers (avoiding `#` or `^'` breaking arrow syntax)
    s = decode_math_html_entities(s)
    s = re.sub(r"\\mbox\b", r"\\text", s)
    s = re.sub(r"\\widebar\b", r"\\overline", s)
    s = re.sub(r"\\widecheck\b", r"\\check", s)
    if "rgb,255:" in s:
        def repl_rgb(m: re.Match[str]) -> str:
            r = max(0, min(255, int(m.group(1))))
            g = max(0, min(255, int(m.group(2))))
            b = max(0, min(255, int(m.group(3))))
            return f"\\textcolor{{#{r:02x}{g:02x}{b:02x}}}"
        s = re.sub(
            r"\\textcolor\{rgb,255:red,(\d+);green,(\d+);blue,(\d+)\}",
            repl_rgb,
            s,
        )

    if lang == "tikzcd":
        # Strip empty space labels `"\\ "` / `"\ "` that comm-diagram.js trims to invalid `\`
        s = re.sub(r'"\\\s+"', '""', s)
        # Strip column-spacing modifiers `&[+30pt]` / `&[-10pt]` so they never render as node text
        def strip_col_dim(m: re.Match[str]) -> str:
            return "&" if TEX_DIM_RE.match(m.group(1)) else m.group(0)
        s = re.sub(r"&\[([^\]]+)\]", strip_col_dim, s)
        # Rewrite relative `from=rr` -> `rr, <-` so comm-diagram.js renders reversed arrows natively
        s = re.sub(r"\bfrom\s*=\s*([rlud]+)\b", r"\1, <-", s)
    elif lang == "xymatrix":
        # Normalize `\begin{xymatrix@R=...}` or `\begin{xymatrix[...]}` header to `\begin{xymatrix}`
        s = re.sub(r"^\\begin\{xymatrix[^}]*\}", r"\\begin{xymatrix}", s)
        s = re.sub(r"\\end\{xymatrix[^}]*\}$", r"\\end{xymatrix}", s)
        # Separate `\rtwocell_` -> `\rtwocell _` so comm-diagram.js `\b` word boundary matches
        s = re.sub(r"(\\[rlud]+(?:upper|lower)?twocell)_", r"\1 _", s)
        # Strip stray `$` around math arrows inside xymatrix labels (already rendered in KaTeX math mode!)
        # Avoid stripping `$` inside `\textrm{...}` / `\text{...}` where `$...$` is valid KaTeX text-mode math
        s = re.sub(
            r"\$(\\(?:big|Big|bigg|Bigg)\\(?:Down|Up|Left|Right)arrow|\\(?:Down|Up|Left|Right)arrow)\$",
            r"\1",
            s,
        )
        # Clean stray trailing `\ ` before `&` or `\\` inside xymatrix cells (`J' \ar[ur]^{F'}\ &`)
        s = re.sub(r"(?<!\\)\\[ \t]+(?=&|\\\\)", " ", s)

    # Guard row-initial non-dimension bracketed nodes (`\\[X/G]` -> `\\{[X/G]}`) so `\\[len]` won't eat them
    def guard_row_bracket(m: re.Match[str]) -> str:
        inner = m.group(2)
        if TEX_DIM_RE.match(inner):
            return m.group(0)
        return f"{m.group(1)}{{[{inner}]}}"

    s = re.sub(r"(\\\\\s*\*?\s*)\[([^\]]*)\]", guard_row_bracket, s)

    # Guard nested matrix/cases/array environments containing `&` inside diagram cells
    s = brace_nested_matrix_in_diagram(s)
    return s


def extract_and_fence_diagrams(text: str) -> str:
    """Unwrap tikzcd / xymatrix (from optional centre/center/$$ wrappers) into fenced blocks,
    and replace non-renderable tikzpicture/svg/imagefromfile blocks cleanly.
    """
    text = replace_inline_svg_arrows(text)

    # Convert imagefromfile blocks into clean upstream file links instead of silent drops
    def repl_imagefromfile(m: re.Match[str]) -> str:
        fm = re.search(r'"file_name"\s*:\s*"([^"]+)"', m.group(0))
        if fm:
            fname = fm.group(1).strip()
            url = f"https://ncatlab.org/nlab/files/{quote_plus(fname)}"
            return f"\n\n*(Image on nLab: [{fname}]({url}))*\n\n"
        return ""

    text = re.sub(
        r"(?:\\begin\{cent(?:re|er)\}\s*)?\\begin\{imagefromfile\}[\s\S]*?\\end\{imagefromfile\}(?:\s*\\end\{cent(?:re|er)\})?",
        repl_imagefromfile,
        text,
    )

    # Replace tikzpicture & raw svg environments with concise upstream placeholder
    text = re.sub(
        r"(?:\\begin\{cent(?:re|er)\}\s*)?\\begin\{tikzpicture\}[\s\S]*?\\end\{tikzpicture\}(?:\s*\\end\{cent(?:re|er)\})?",
        "\n\n*(TikZ diagram available on upstream nLab.)*\n\n",
        text,
    )
    text = re.sub(
        r"\\begin\{svg\}[\s\S]*?\\end\{svg\}",
        "\n\n*(SVG diagram available on upstream nLab.)*\n\n",
        text,
    )
    text = re.sub(
        r"<svg\b[\s\S]*?</svg>",
        "\n\n*(SVG diagram available on upstream nLab.)*\n\n",
        text,
        flags=re.I,
    )

    arrow_re = re.compile(r"\\(?:ar\b|arrow\b|rar\b|dar\b|lar\b|uar\b|drar\b|dlar\b|urar\b|ular\b)")

    def fence_tikzcd(m: re.Match[str]) -> str:
        body = m.group(1).strip()
        if not body:
            return ""
        if not arrow_re.search(body):
            return "\n\n*(TikZ diagram available on upstream nLab.)*\n\n"
        cleaned_body = clean_diagram_body("tikzcd", body)
        return f"\n\n```tikzcd\n{cleaned_body}\n```\n\n"

    # Unwrap optional $$ or \begin{centre}/\begin{center} around \begin{tikzcd}...\end{tikzcd}
    text = re.sub(
        r"(?:\\begin\{cent(?:re|er)\}\s*)?(?:\$\$\s*)?(\\begin\{tikzcd\}[\s\S]*?\\end\{tikzcd\})(?:\s*\$\$)?(?:\s*\\end\{cent(?:re|er)\})?",
        fence_tikzcd,
        text,
    )

    xy_arrow_re = re.compile(r"\\(?:ar(?![A-Za-z])|[rlud]+(?:upper|lower)?twocell(?![A-Za-z]))")

    def fence_xymatrix_env(m: re.Match[str]) -> str:
        body = m.group(1).strip()
        if not body:
            return ""
        # Arrowless xymatrix blocks are pure layout grids -> emit as KaTeX display array
        if not xy_arrow_re.search(body):
            inner = re.sub(r"^\\begin\{xymatrix[^}]*\}", "", body)
            inner = re.sub(r"\\end\{xymatrix[^}]*\}$", "", inner).strip()
            max_cols = max((row.count("&") + 1 for row in inner.split(r"\\")), default=1)
            col_spec = "c" * min(max_cols, 24)
            return f"\n\n$$\n\\begin{{array}}{{{col_spec}}}\n{inner}\n\\end{{array}}\n$$\n\n"
        cleaned_body = clean_diagram_body("xymatrix", body)
        return f"\n\n```xymatrix\n{cleaned_body}\n```\n\n"

    # Match both `\begin{xymatrix}` and modifier variants `\begin{xymatrix@R=14pt@C=30pt}` / `\begin{xymatrix[border = 2pc]}`
    text = re.sub(
        r"(?:\\begin\{cent(?:re|er)\}\s*)?(?:\$\$\s*)?(\\begin\{xymatrix[^}]*\}[\s\S]*?\\end\{xymatrix[^}]*\})(?:\s*\$\$)?(?:\s*\\end\{cent(?:re|er)\})?",
        fence_xymatrix_env,
        text,
    )

    # Also unwrap bare \begin{centre} / \begin{center}
    text = re.sub(r"\\(?:begin|end)\{cent(?:re|er)\}", "\n", text)

    # Unwrap standalone $$ \xymatrix...{...} $$ into ```xymatrix fences
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        pos = text.find(r"\xymatrix", i)
        if pos == -1:
            out.append(text[i:])
            break
        # Check if already inside a ``` fence
        preceding = text[:pos]
        if preceding.count("```") % 2 == 1:
            out.append(text[i : pos + 9])
            i = pos + 9
            continue
        # Scan modifiers until '{'
        j = pos + 9
        while j < n and text[j] != "{":
            if text[j] == "\\" and j + 1 < n:
                j += 2
            else:
                j += 1
        bal = read_balanced(text, j, "{", "}") if j < n and text[j] == "{" else None
        if bal is None:
            out.append(text[i : pos + 9])
            i = pos + 9
            continue
        xy_raw = clean_diagram_body("xymatrix", text[pos : bal[1]])
        end_pos = bal[1]
        # Strip surrounding $$ ... $$ if immediately adjacent
        prefix = text[i:pos]
        m_pre = re.search(r"\$\$\s*$", prefix)
        m_post = re.match(r"^\s*\$\$", text[end_pos:])
        if m_pre and m_post:
            prefix = prefix[: m_pre.start()]
            end_pos += m_post.end()
        out.append(prefix)
        out.append(f"\n\n```xymatrix\n{xy_raw}\n```\n\n")
        i = end_pos
    return "".join(out)


def classify_backslash_brackets(text: str) -> str:
    """Distinguish display math `\\[ ... \\]` from Maruku escaped brackets `\\[<a href=...\\]`
    and prose parenthetical comments.
    """
    prose_words_re = re.compile(
        r"\b(?:the|and|that|this|with|from|which|where|there|have|been|perhaps|somewhere|because|maybe)\b",
        re.I,
    )

    def repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        low = inner.lower()
        if any(
            tok in low
            for tok in ("<a ", "http://", "https://", "arxiv", "doi:", "isbn", "issn", "pdf]", "pdf)")
        ):
            return f"[{inner}]"
        stripped = inner.strip()
        if stripped in {"...", "…"} or (
            "\n" not in inner
            and "\\" not in inner
            and "_" not in inner
            and "^" not in inner
            and "=" not in inner
        ):
            return f"[{inner}]"
        # Reject long prose editorial brackets containing no LaTeX math operators
        if len(prose_words_re.findall(stripped)) >= 3 and not re.search(r"\\[A-Za-z]{2,}", stripped):
            return f"[{inner}]"
        return f"\n\n$$\n{stripped}\n$$\n\n"

    # Skip fenced code blocks
    parts = re.split(r"(^```[^\n]*\n[\s\S]*?^```\s*$)", text, flags=re.M)
    for idx in range(0, len(parts), 2):
        if r"\[" in parts[idx]:
            parts[idx] = re.sub(r"\\\[([\s\S]*?)\\\]", repl, parts[idx])
    return "".join(parts)


def escape_table_cell_pipes(cell: str) -> str:
    """Keep Markdown pipe tables intact: replace `|` inside `$...$` math with `\\vert`
    and escape `|` outside math (outside `[[...|...]]` wikilinks) as `\\|`.
    """
    out: list[str] = []
    i = 0
    n = len(cell)
    while i < n:
        if cell[i : i + 2] == "[[":
            end_wl = cell.find("]]", i + 2)
            if end_wl != -1:
                out.append(cell[i : end_wl + 2])
                i = end_wl + 2
                continue
        if cell[i] == "\\" and i + 1 < n:
            out.append(cell[i : i + 2])
            i += 2
            continue
        if cell[i] == "$":
            j = i + 1
            while j < n:
                if cell[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if cell[j] == "$":
                    break
                j += 1
            if j < n and cell[j] == "$":
                inner = re.sub(r"(?<!\\)\|", r"\\vert ", cell[i + 1 : j])
                out.append("$" + inner + "$")
                i = j + 1
                continue
        if cell[i] == "|":
            out.append(r"\|")
            i += 1
            continue
        out.append(cell[i])
        i += 1
    return "".join(out)


def convert_html_tables(text: str) -> str:
    """Convert HTML `<table>...</table>` into Markdown pipe tables BEFORE `$` splitting,
    so unescaped corner separators (`$r$&#8595;\\$n$&#8594;`) never shift `$` parity across cells.
    """

    def clean_cell(raw_c: str) -> str:
        c = re.sub(r"<[^>]+>", "", raw_c)
        # Fix nLab corner header diagonal backslash right before `$var$` (`$r$&#8595;\$n$&#8594;`)
        c = re.sub(r"\\(\$[^$\n]+\$)", r" / \1", c)
        # Fix escaped quote typo `\"` in ditto table cells (`<td>\"</td>` -> `"` )
        c = c.replace(r'\"', '"')
        c = re.sub(r"\s+", " ", c).strip()
        return escape_table_cell_pipes(c)

    def repl_table(m: re.Match[str]) -> str:
        tbl = m.group(0)
        rows_raw = re.findall(r"<tr\b[^>]*>([\s\S]*?)</tr>", tbl, flags=re.I)
        if not rows_raw:
            return ""
        parsed_rows: list[list[str]] = []
        for r in rows_raw:
            cells = re.findall(r"<t[hd]\b[^>]*>([\s\S]*?)</t[hd]>", r, flags=re.I)
            clean_cells = [clean_cell(c) for c in cells]
            if clean_cells:
                parsed_rows.append(clean_cells)
        if not parsed_rows:
            return ""
        ncols = max(len(r) for r in parsed_rows)
        norm_rows = [r + [""] * (ncols - len(r)) for r in parsed_rows]
        lines = [
            "| " + " | ".join(norm_rows[0]) + " |",
            "| " + " | ".join(["---"] * ncols) + " |",
        ]
        for r in norm_rows[1:]:
            lines.append("| " + " | ".join(r) + " |")
        return "\n\n" + "\n".join(lines) + "\n\n"

    # Skip fenced code blocks
    parts = re.split(r"(^```[^\n]*\n[\s\S]*?^```\s*$)", text, flags=re.M)
    for idx in range(0, len(parts), 2):
        if "<table" in parts[idx].lower():
            parts[idx] = re.sub(r"<table\b[\s\S]*?</table>", repl_table, parts[idx], flags=re.I)
    return "".join(parts)


def safe_unescape_prose(s: str) -> str:
    """Decode HTML entities cleanly in prose without synthesizing HTML tags, unescaped `$`, or control chars."""
    if "&" not in s:
        return s
    # Convert nLab's `&lt;https://...>` / `&lt;http://...>` autolinks into Markdown links
    s = re.sub(
        r"&lt;(https?://[^>\s]+)&gt;|&lt;(https?://[^>\s]+)>",
        lambda m: (
            lambda u: f"[{u}]({u.replace('(', '%28').replace(')', '%29')})"
        )(m.group(1) or m.group(2)),
        s,
        flags=re.I,
    )
    # Convert `&lt;user@domain>` autolinked emails into clean text
    s = re.sub(r"&lt;([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})(?:&gt;|>)", r"`\1`", s)
    # Convert HTML numeric dollar entity `&#36;` into escaped `\$` (currency, not math opener)
    s = re.sub(r"&#(?:36|x24);", r"\\$", s, flags=re.I)

    def repl(m: re.Match[str]) -> str:
        raw = m.group(0)
        dec = html.unescape(raw)
        if dec == raw:
            return raw
        if CONTROL_CHAR_RE.search(dec):
            return ""
        if dec == "$":
            return r"\$"
        if dec == "<":
            # Safe to unescape `<` when not immediately followed by tag-opening `[A-Za-z!?]`
            nxt = s[m.end() : m.end() + 1]
            if not nxt or not (nxt.isalpha() or nxt in ("!", "?")):
                return "<"
            return raw
        if dec == ">":
            return ">"
        return dec

    return re.sub(r"&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]+);", repl, s)


def resolve_nlab_href(
    href: str,
    label: str,
    link_index: tuple[dict[str, str], dict[str, str]],
    current_id: str,
    emitted_links: list[tuple[str, str]],
) -> str:
    """Resolve nLab show URLs or relative `+`-separated page links into `[[@self/id|label]]`."""
    h = href.strip()
    if not h:
        return label
    # Local in-page anchor `#Foo` -> render clean text (target IDs are stripped from headings)
    if h.startswith("#"):
        return label
    # Full nLab URL: https://ncatlab.org/nlab/show/Page+Name#Anchor
    m_nlab = re.match(r"^https?://(?:www\.)?ncatlab\.org/nlab/show/([^#?]+)", h, flags=re.I)
    if m_nlab:
        page_raw = m_nlab.group(1).replace("+", " ")
        page_raw = re.sub(r"%([0-9a-fA-F]{2})", lambda mm: chr(int(mm.group(1), 16)), page_raw)
        dest_id = lookup_nlab_target(page_raw, link_index)
        if dest_id and dest_id != current_id:
            clean_lbl = (label or page_raw).replace("]]", "").replace("|", "/").strip()
            emitted_links.append((dest_id, clean_lbl[:80]))
            return f"[[@self/{dest_id}|{clean_lbl}]]"
        safe_url = h.replace("(", "%28").replace(")", "%29")
        return f"[{label}]({safe_url})"
    # External URL
    if h.startswith(("http://", "https://", "mailto:")):
        safe_url = h.replace("(", "%28").replace(")", "%29")
        return f"[{label}]({safe_url})"
    # Relative nLab file URL
    if h.startswith("/nlab/files/"):
        safe_url = f"https://ncatlab.org{h}".replace("(", "%28").replace(")", "%29")
        return f"[{label}]({safe_url})"
    # Relative nLab page link: `category+theory#References` or `monad#Relation`
    base_page = h.split("#", 1)[0].strip()
    if base_page and "/" not in base_page and not base_page.startswith("."):
        page_name = base_page.replace("+", " ").replace("%20", " ")
        dest_id = lookup_nlab_target(page_name, link_index)
        if dest_id and dest_id != current_id:
            clean_lbl = (label or page_name).replace("]]", "").replace("|", "/").strip()
            emitted_links.append((dest_id, clean_lbl[:80]))
            return f"[[@self/{dest_id}|{clean_lbl}]]"
        safe_url = f"https://ncatlab.org/nlab/show/{h}".replace("(", "%28").replace(")", "%29")
        return f"[{label}]({safe_url})"
    return label


def clean_prose_segment(
    prose: str,
    anchors: dict[str, str],
    link_index: tuple[dict[str, str], dict[str, str]],
    current_id: str,
    emitted_links: list[tuple[str, str]],
) -> str:
    # Protect inline backtick code spans so prose cleanups never mangle verbatim code (e.g. `[[!include ...]]`)
    code_slots: list[str] = []
    if "`" in prose:
        def stash_code(m: re.Match[str]) -> str:
            idx = len(code_slots)
            code_slots.append(m.group(0))
            return f"\x00ACNLABCODE{idx}\x00"
        prose = re.sub(r"(`+)([^`\n]+?)\1", stash_code, prose)

    s = prose

    # Remove redirects (including malformed/multiline/unclosed trailing `[[!redirects ...`),
    # trailing categories, TOC boilerplate, and \tableofcontents
    s = REDIRECT_RE.sub("", s)
    s = re.sub(r"^\s*\[\[!redirects\s+[\s\S]*?(?:\]{1,2}|$)", "", s, flags=re.M | re.I)
    s = CATEGORY_RE.sub("", s)

    # Convert any leftover HTML tables (main pass already ran before math splitting)
    if "<table" in s.lower():
        s = convert_html_tables(s)

    # Convert non-sidebar [[!include Page]] into @self link (or upstream link) instead of silent deletion
    def repl_include(m: re.Match[str]) -> str:
        raw_inc = re.sub(r"^\s*\[\[!include\s+|\s*\]\]\s*$", "", m.group(0), flags=re.I).strip()
        if not raw_inc or raw_inc.lower().endswith((" - contents", " - sidebar")):
            return ""
        dest_id = lookup_nlab_target(raw_inc, link_index)
        if dest_id and dest_id != current_id:
            emitted_links.append((dest_id, raw_inc[:80]))
            return f"\n\n*(Included section: [[@self/{dest_id}|{raw_inc}]])*\n\n"
        url = f"https://ncatlab.org/nlab/show/{quote_plus(raw_inc)}"
        return f"\n\n*(Included section on nLab: [{raw_inc}]({url}))*\n\n"

    s = INCLUDE_RE.sub(repl_include, s)
    s = re.sub(r"^\s*#+\s*[Cc]ontents\s*#*\s*$", "", s, flags=re.M)
    # Maruku `{:toc}` replaces its preceding dummy list item (`* table of contents`,
    # `* automatic table of contents goes here`, typos like `* tabe of contents`, etc.).
    s = re.sub(
        r"^[ \t]*[*+-][ \t]*[^\n]*\n[ \t]*\{:\s*toc\s*\}[ \t]*$",
        "",
        s,
        flags=re.M | re.I,
    )
    s = re.sub(
        r"^\s*[*+-]\s*(?:automatic\s+)?table of contents(?:\s+goes here)?\s*$",
        "",
        s,
        flags=re.M | re.I,
    )
    s = re.sub(r"^\s*\{:\s*toc\s*\}\s*$", "", s, flags=re.M | re.I)
    s = s.replace(r"\tableofcontents", "")
    s = s.replace(r"\linebreak", "\n\n")

    # Convert HTML <a href="...">label</a> -> @self or Markdown link
    def repl_a(m: re.Match[str]) -> str:
        href = m.group(1).strip()
        label = re.sub(r"<[^>]+>", "", m.group(2)).strip() or href
        return resolve_nlab_href(href, label, link_index, current_id, emitted_links)

    s = re.sub(
        r"""<a\b[^>]*href\s*=\s*["']([^"']+)["'][^>]*>([\s\S]*?)</a>""",
        repl_a,
        s,
        flags=re.I,
    )

    # Convert <img src="..."> into concise upstream image links so captions never dangle
    def repl_img(m: re.Match[str]) -> str:
        tag = m.group(0)
        sm = re.search(r"""src\s*=\s*["']([^"']+)["']""", tag, flags=re.I)
        if not sm:
            return ""
        src = sm.group(1).strip()
        if src.startswith("/"):
            src = f"https://ncatlab.org{src}"
        if not src.startswith(("http://", "https://")):
            return ""
        am = re.search(r"""alt\s*=\s*["']([^"']+)["']""", tag, flags=re.I)
        fname = (am.group(1).strip() if am and am.group(1).strip() else src.rsplit("/", 1)[-1])
        safe_src = src.replace("(", "%28").replace(")", "%29")
        return f" *(Image on nLab: [{fname}]({safe_src}))* "

    s = re.sub(r"<img\b[^>]*>", repl_img, s, flags=re.I)
    s = re.sub(r"</img\s*>", "", s, flags=re.I)
    s = re.sub(r"</?br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?(?:em|i)\b[^>]*>", "*", s, flags=re.I)
    s = re.sub(r"</?(?:strong|b)\b[^>]*>", "**", s, flags=re.I)
    s = re.sub(r"</?code\b[^>]*>", "`", s, flags=re.I)
    s = re.sub(
        r"</?(?:div|span|center|p|small|big|font|sup|sub|u|blockquote|ul|ol|li|hr|details|summary|cite|math|semantics|mrow|mi|mo|mn|msup|msub|msubsup|mfrac|mtext|annotation|tr|td|th|thead|tbody|table|a)\b[^>]*>",
        "",
        s,
        flags=re.I,
    )
    # Strip remaining malformed/unclosed `<a href=...` fragments from broken wiki HTML
    s = re.sub(r"<a\b[^\n>]*", "", s, flags=re.I)

    # Avoid `[[text](url)]` wiki-link collision when &lbrack; wraps a Markdown link:
    # rewrite paired `&lbrack;[...&rbrack;` to balanced `([...])` instead of `([...)]`.
    s = re.sub(r"&lbrack;(\[(?:(?!\n\n|&lbrack;|&rbrack;)[\s\S])*?)&rbrack;", r"(\1)", s)
    s = s.replace("&lbrack;[", "([").replace("]&rbrack;", "])")
    s = s.replace("&lbrack;", "[").replace("&rbrack;", "]")
    s = s.replace(r"\[", "[").replace(r"\]", "]")
    s = s.replace(r"\'", "'")
    s = safe_unescape_prose(s)

    # Strip inline Maruku IALs: `{: ...}` and `{#Anchor}` (including non-ASCII/apostrophe anchors)
    s = re.sub(r"^\s*\{[#:]\s*[^}\n]+\}\s*$", "", s, flags=re.M)
    s = re.sub(r"\{:\s*[^}\n]+\}", "", s)
    s = re.sub(r"\{#[^}\s]+\}", "", s)

    # Fix ATX headings without space (`###Title###` -> `### Title`) and trailing hashes (horizontal ws ONLY!)
    s = re.sub(
        r"^(#{1,6})([^\s#][^\n]*?)[ \t]*#*[ \t]*$",
        lambda m: f"{m.group(1)} {m.group(2).strip()}",
        s,
        flags=re.M,
    )
    s = re.sub(
        r"^(#{1,6}[ \t]+[^\n]*?)[ \t]+#+[ \t]*$",
        lambda m: m.group(1).rstrip(),
        s,
        flags=re.M,
    )

    # Close nLab's unclosed `**(subtitle)` bold lines so asterisks never leak into prose
    s = re.sub(
        r"^(\s*)\*\*(\([^*\n]+\))\s*$",
        r"\1**\2**",
        s,
        flags=re.M,
    )
    # Resolve \ref{...}, \eqref{...}, and nLab `(eq:Label)` references without noun stutter
    noun_ref_re = re.compile(
        r"\b(Def\.|Definition|Prop\.|Proposition|Thm\.|Theorem|Lem\.|Lemma|Rem\.|Remark|Ex\.|Example|Cor\.|Corollary)[ \t]*\\(eq)?ref\{([^}]*)\}",
        flags=re.I,
    )

    def repl_noun_ref(m: re.Match[str]) -> str:
        noun = m.group(1)
        key = m.group(3).strip()
        if not key:
            return noun
        resolved = anchors.get(key)
        if resolved:
            # Extract trailing number if resolved is `Definition 1` -> `Def. 1`
            num_m = re.search(r"(\d+)\s*$", resolved)
            if num_m:
                return f"{noun} {num_m.group(1)}"
            return resolved
        pretty = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key)
        pretty = re.sub(r"([A-Za-z])(\d)", r"\1 \2", pretty).replace("_", " ").replace("-", " ")
        return f"{noun} ({pretty})"

    s = noun_ref_re.sub(repl_noun_ref, s)

    def repl_ref(m: re.Match[str]) -> str:
        is_eq = m.group(1) == "eq"
        key = m.group(2).strip()
        if not key:
            return ""
        resolved = anchors.get(key)
        if resolved:
            return f"({resolved})" if is_eq else resolved
        pretty = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key)
        pretty = re.sub(r"([A-Za-z])(\d)", r"\1 \2", pretty).replace("_", " ").replace("-", " ")
        return f"({pretty})" if is_eq else pretty

    s = re.sub(r"\\(eq)?ref\{([^}]*)\}", repl_ref, s)
    # Handle malformed `\refFooBar` (missing braces) and bare `\ref ` typos in prose
    def repl_malformed_ref(m: re.Match[str]) -> str:
        key = m.group(1)
        resolved = anchors.get(key)
        if resolved:
            return resolved
        pretty = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key)
        return f"({pretty})"

    s = re.sub(r"\\ref([A-Z][A-Za-z0-9_-]+)", repl_malformed_ref, s)
    s = re.sub(r"[ \t]*\\ref(?=\s|$|[.,;:)])", "", s)
    # Resolve nLab `(eq:Label)` prose references against numbered equation anchors
    def repl_eq_paren(m: re.Match[str]) -> str:
        key = m.group(1).strip()
        resolved = anchors.get(key) or anchors.get(f"eq:{key}")
        if resolved:
            return f"({resolved})"
        return m.group(0)

    s = re.sub(r"\(eq:([A-Za-z0-9_.:-]+)\)", repl_eq_paren, s)
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"\\cite(?:\[[^\]]*\])?\{([^}]+)\}", r"[\1]", s)

    # Lower raw TeX prose formatting commands cleanly
    for cmd, wrap in (("emph", "*"), ("textit", "*"), ("textbf", "**")):
        if "\\" + cmd + "{" in s:
            s = re.sub(rf"\\{cmd}\{{([^{{}}]+)\}}", rf"{wrap}\1{wrap}", s)
    s = re.sub(r"\{\\it\s+([^{}]+)\}", r"*\1*", s)
    s = re.sub(r"\{\\bf\s+([^{}]+)\}", r"**\1**", s)
    s = re.sub(r"\\footnote\{([^{}]+)\}", r" (\1)", s)
    s = re.sub(r"\\(?:begin|end)\{(?:itemize|enumerate)\}", "\n", s)

    # Resolve nLab [[target|label]] and [[target]] wiki-links (including :pic and :file)
    def repl_wikilink(m: re.Match[str]) -> str:
        raw = m.group(1).strip()
        if not raw or raw.startswith("!") or raw.startswith("@self/"):
            return m.group(0) if raw.startswith("@self/") else ""
        if "|" in raw:
            target, label = raw.split("|", 1)
            target = target.strip()
            label = label.strip()
        else:
            target = raw
            label = raw
        if target.endswith(":pic"):
            fname = target[:-4].strip()
            url = f"https://ncatlab.org/nlab/files/{quote_plus(fname)}"
            return f"*(Diagram on nLab: [{fname}]({url}))*"
        if target.endswith(":file"):
            fname = target[:-5].strip()
            url = f"https://ncatlab.org/nlab/files/{quote_plus(fname)}"
            shown = label[:-5].strip() if label.endswith(":file") else (label or fname)
            return f"[{shown}]({url})"
        # Strip #section anchor from target
        base_target = target.split("#", 1)[0].strip()
        if not base_target:
            return label or target
        # Interwiki links like [[schreiber:Page|label]] or [[wikipedia:Page|label]]
        if ":" in base_target and not base_target.startswith("http"):
            prefix, rest = base_target.split(":", 1)
            if prefix.lower() == "wikipedia":
                url = f"https://en.wikipedia.org/wiki/{quote_plus(rest.strip())}"
                return f"[{label or rest.strip()}]({url})"
            if re.fullmatch(r"[a-zA-Z0-9_-]{2,24}", prefix):
                url = f"https://ncatlab.org/{prefix}/show/{quote_plus(rest.strip())}"
                return f"[{label or rest.strip()}]({url})"
        dest_id = lookup_nlab_target(base_target, link_index)
        # Clean any inline `$...$` math inside the wikilink label through clean_math_span!
        if "$" in label:
            dummy_eq = [0]
            label = re.sub(
                r"(?<!\\)\$([^$\n]+?)(?<!\\)\$",
                lambda mm: "$" + clean_math_span(mm.group(1), anchors, dummy_eq, False).strip() + "$",
                label,
            )
        if dest_id and dest_id != current_id:
            clean_lbl = (label.strip() or base_target).replace("]]", "").replace("|", "/").strip()
            if clean_lbl:
                emitted_links.append((dest_id, clean_lbl[:80]))
                return f"[[@self/{dest_id}|{clean_lbl}]]"
            emitted_links.append((dest_id, base_target[:80]))
            return f"[[@self/{dest_id}]]"
        return label.strip() or base_target

    # Allow balanced single `[...]` inside wikilink labels (e.g. `[[module|$\mathbb{K}[G]$-modules]]`)
    s = re.sub(r"\[\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\]", repl_wikilink, s)

    # Rewrite relative nLab Markdown links `[text](page+name#anchor)` and strip dead `#Anchor` links
    def repl_md_link(m: re.Match[str]) -> str:
        lbl = m.group(1)
        href = m.group(2)
        return resolve_nlab_href(href, lbl, link_index, current_id, emitted_links)

    s = re.sub(r"\[([^\[\]\n]+)\]\(([^)\s]+)\)", repl_md_link, s)
    if code_slots:
        s = re.sub(r"\x00ACNLABCODE(\d+)\x00", lambda m: code_slots[int(m.group(1))], s)
    return s


def process_text_mode_aware(
    text: str,
    anchors: dict[str, str],
    link_index: tuple[dict[str, str], dict[str, str]],
    current_id: str,
    emitted_links: list[tuple[str, str]],
) -> str:
    """Split text into fenced code blocks, math spans (`$$...$$` / `$...$`), and prose so
    math transformations never touch prose and prose cleanups never corrupt math.
    """
    # Step 1: Split out fenced code blocks (including ```tikzcd and ```xymatrix)
    parts: list[tuple[str, str]] = []
    fence_re = re.compile(r"(^```[^\n]*\n[\s\S]*?^```\s*$)", re.M)
    pos = 0
    for fm in fence_re.finditer(text):
        if fm.start() > pos:
            parts.append(("text", text[pos : fm.start()]))
        parts.append(("fence", fm.group(1)))
        pos = fm.end()
    if pos < len(text):
        parts.append(("text", text[pos:]))

    # Pre-scan display-equation \label{...} in document order so forward (eq:...) and \eqref work
    eq_counter = [0]
    for lm in re.finditer(r"\\label\{([^}]+)\}", text):
        lk = lm.group(1).strip()
        if lk and lk not in anchors:
            eq_counter[0] += 1
            anchors[lk] = str(eq_counter[0])
    eq_counter = [0]

    out_chunks: list[str] = []
    for kind, chunk in parts:
        if kind == "fence":
            out_chunks.append(chunk)
            continue
        # Step 2: Scan chunk for prose vs math spans (skipping inline code and `[[...|...]]` links)
        n = len(chunk)
        i = 0
        prose_start = 0
        sub_out: list[str] = []
        top_math_env_re = re.compile(
            r"\\begin\{(equation\*?|align\*?|alignat\*?|gather\*?|multline\*?)\}"
        )
        while i < n:
            # Keep inline code spans `` `...` `` intact inside prose
            if chunk[i] == "`":
                ticks = 0
                j = i
                while j < n and chunk[j] == "`":
                    ticks += 1
                    j += 1
                end_code = chunk.find("`" * ticks, j)
                if end_code != -1 and "\n\n" not in chunk[j:end_code]:
                    i = end_code + ticks
                    continue
                i = j
                continue
            # Keep [[...]] wiki-links intact inside prose (even if label has `$...$`)
            if chunk[i : i + 2] == "[[":
                end_wl = chunk.find("]]", i + 2)
                if end_wl != -1 and "\n" not in chunk[i:end_wl]:
                    i = end_wl + 2
                    continue
            # Handle top-level LaTeX display math environments (`\begin{equation}...\end{equation}`, etc.)
            if chunk[i] == "\\" and chunk.startswith(r"\begin{", i):
                m_env = top_math_env_re.match(chunk, i)
                if m_env:
                    ename = m_env.group(1)
                    end_tag = f"\\end{{{ename}}}"
                    end_pos = chunk.find(end_tag, m_env.end())
                    if end_pos != -1:
                        if i > prose_start:
                            sub_out.append(
                                clean_prose_segment(
                                    chunk[prose_start:i], anchors, link_index, current_id, emitted_links
                                )
                            )
                        inner_raw = chunk[m_env.end() : end_pos]
                        base_env = ename.rstrip("*")
                        if base_env == "align":
                            wrapped = f"\\begin{{aligned}}\n{inner_raw.strip()}\n\\end{{aligned}}"
                        elif base_env == "gather":
                            wrapped = f"\\begin{{gathered}}\n{inner_raw.strip()}\n\\end{{gathered}}"
                        else:
                            wrapped = inner_raw
                        inner_math = clean_math_span(wrapped, anchors, eq_counter, True)
                        sub_out.append(f"\n$$\n{inner_math}\n$$\n")
                        i = end_pos + len(end_tag)
                        prose_start = i
                        continue
            if chunk[i] == "\\" and i + 1 < n and chunk[i + 1] == "$":
                i += 2
                continue
            if chunk[i] == "$":
                is_disp = i + 1 < n and chunk[i + 1] == "$"
                dlen = 2 if is_disp else 1
                j = i + dlen
                found = -1
                while j < n:
                    if chunk[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if is_disp:
                        # Never let $$ swallow a markdown section heading `## ...`
                        if chunk[j] == "\n" and chunk[j + 1 : j + 4] == "## ":
                            break
                        if j + 1 < n and chunk[j] == "$" and chunk[j + 1] == "$":
                            found = j
                            break
                        # Catch single-line `$$...$` typo (e.g. `$$x = y.$ For more...`)
                        if chunk[j] == "$" and (j + 1 >= n or chunk[j + 1] != "$") and "\n" not in chunk[i + 2 : j]:
                            break
                    else:
                        if chunk[j] == "\n" and j + 1 < n and chunk[j + 1] == "\n":
                            break
                        if chunk[j] == "$":
                            found = j
                            break
                    j += 1
                if found != -1:
                    if i > prose_start:
                        sub_out.append(
                            clean_prose_segment(
                                chunk[prose_start:i], anchors, link_index, current_id, emitted_links
                            )
                        )
                    raw_inner = chunk[i + dlen : found]
                    inner_math = clean_math_span(raw_inner, anchors, eq_counter, is_disp)
                    if is_disp:
                        sub_out.append(f"\n$$\n{inner_math}\n$$\n")
                    else:
                        # Move leading/trailing spaces OUTSIDE inline `$...$` so Pandoc/markdown.rs closes math cleanly
                        if re.fullmatch(r"(?:\\[ ,;!:]|\s)*", inner_math):
                            sub_out.append(" ")
                        else:
                            lead_sp = " " if raw_inner[:1].isspace() else ""
                            trail_sp = " " if raw_inner[-1:].isspace() else ""
                            trimmed = inner_math.strip()
                            if trimmed.endswith("\\") and not trimmed.endswith("\\\\"):
                                trimmed = trimmed[:-1].rstrip()
                            if trimmed:
                                sub_out.append(f"{lead_sp}${trimmed}${trail_sp}")
                            else:
                                sub_out.append(lead_sp or trail_sp)
                    i = found + dlen
                    prose_start = i
                    continue
                # Handle nLab typo `$$...$` (opened with $$, closed with single $ in same paragraph)
                if is_disp:
                    k = i + 2
                    single_end = -1
                    while k < n:
                        if chunk[k] == "\\" and k + 1 < n:
                            k += 2
                            continue
                        if chunk[k] == "\n" and k + 1 < n and chunk[k + 1] == "\n":
                            break
                        if chunk[k] == "$":
                            single_end = k
                            break
                        k += 1
                    if single_end != -1:
                        if i > prose_start:
                            sub_out.append(
                                clean_prose_segment(
                                    chunk[prose_start:i], anchors, link_index, current_id, emitted_links
                                )
                            )
                        inner_math = clean_math_span(chunk[i + 2 : single_end], anchors, eq_counter, False)
                        trimmed = inner_math.strip()
                        if trimmed:
                            sub_out.append(f"${trimmed}$")
                        i = single_end + 1
                        prose_start = i
                        continue
                # Unclosed stray `$` or `$$`: escape so KaTeX/lint stay balanced
                if i > prose_start:
                    sub_out.append(
                        clean_prose_segment(
                            chunk[prose_start:i], anchors, link_index, current_id, emitted_links
                        )
                    )
                sub_out.append(r"\$\$" if is_disp else r"\$")
                i += dlen
                prose_start = i
                continue
            i += 1
        if prose_start < n:
            sub_out.append(
                clean_prose_segment(
                    chunk[prose_start:n], anchors, link_index, current_id, emitted_links
                )
            )
        out_chunks.append("".join(sub_out))

    res = "".join(out_chunks)
    # Guard any Markdown table rows so bare `|` inside `$...$` math never splits GFM columns
    def fix_table_row(m: re.Match[str]) -> str:
        row = m.group(0)
        if "$" not in row:
            return row
        return re.sub(
            r"(?<!\\)\$([^$\n]+?)(?<!\\)\$",
            lambda mm: "$" + re.sub(r"(?<!\\)\|", r"\\vert ", mm.group(1)) + "$",
            row,
        )

    res = re.sub(r"^[ \t]*\|.+\|[ \t]*$", fix_table_row, res, flags=re.M)
    # Collapse excessive blank lines
    res = re.sub(r"\n{3,}", "\n\n", res).strip()
    return res


def split_entry_sections(cleaned_md: str) -> tuple[str, str, str]:
    """Split a cleaned nLab entry into `(statement, body_prose, notes_refs)`."""
    # Split on level-2 headings `## ...` outside fenced code blocks
    sections: list[tuple[str, str]] = []
    cur_head = ""
    cur_lines: list[str] = []
    in_fence = False
    for line in cleaned_md.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            cur_lines.append(line)
            continue
        if not in_fence:
            hm = re.match(r"^##\s+(.+?)\s*$", line)
            if hm:
                sections.append((cur_head, "\n".join(cur_lines).strip()))
                cur_head = hm.group(1).strip()
                cur_lines = []
                continue
        cur_lines.append(line)
    sections.append((cur_head, "\n".join(cur_lines).strip()))

    statement_parts: list[str] = []
    body_parts: list[str] = []
    notes_parts: list[str] = []

    for head, body in sections:
        if not body:
            continue
        hlow = head.lower().strip()
        if not head:
            # Strip redundant single `# PageTitle` banner lines from opening intro
            non_h1 = [ln for ln in body.splitlines() if not re.match(r"^#\s+[^#]", ln.strip())]
            cleaned_intro = "\n".join(non_h1).strip()
            if cleaned_intro:
                statement_parts.append(cleaned_intro)
        elif hlow in {"idea", "overview", "summary", "introduction"} and (
            not statement_parts
            or sum(len(p) for p in statement_parts) < 350
        ):
            statement_parts.append(body)
        elif hlow in NOTES_SECTION_HEADS:
            notes_parts.append(f"## {head}\n\n{body}")
        else:
            body_parts.append(f"## {head}\n\n{body}")

    if not statement_parts and body_parts:
        # Promote first body section to statement so every item has a real summary
        first = body_parts.pop(0)
        statement_parts.append(first)
    elif not statement_parts and notes_parts:
        statement_parts.append(notes_parts.pop(0))

    stmt = "\n\n".join(statement_parts).strip()
    body_prose = "\n\n".join(body_parts).strip()
    notes_refs = "\n\n".join(notes_parts).strip()

    # Keep statement scannable for huge (>4 KB) intro walls,
    # never splitting inside a `$$...$$` math block or fenced code block.
    if len(stmt) > 4096:
        paras = stmt.split("\n\n")
        kept: list[str] = []
        moved: list[str] = []
        acc = 0
        in_disp_math = False
        in_code_fence = False
        for p in paras:
            if not moved and (
                not kept or in_disp_math or in_code_fence or acc + len(p) <= 3200
            ):
                kept.append(p)
                acc += len(p)
                if p.count("```") % 2 == 1:
                    in_code_fence = not in_code_fence
                if not in_code_fence and p.count("$$") % 2 == 1:
                    in_disp_math = not in_disp_math
            else:
                moved.append(p)
        if moved:
            stmt = "\n\n".join(kept).strip()
            moved_txt = "### Overview (continued)\n\n" + "\n\n".join(moved).strip()
            body_prose = f"{moved_txt}\n\n{body_prose}".strip() if body_prose else moved_txt

    return stmt, body_prose, notes_refs


SELF_LINK_RE = re.compile(r"\[\[@self/([^\]|\n]+)(?:\|([^\]\n]*))?\]\]")


def extract_final_self_links(
    texts: tuple[str, ...], current_id: str
) -> list[tuple[str, str]]:
    """Extract deduplicated outgoing `(dest_id, anchor_text)` links directly from the final emitted
    text fields (skipping fenced code blocks and math spans) for exact inline-vs-table parity.
    """
    dedup: list[tuple[str, str]] = []
    seen: set[str] = set()
    for text in texts:
        if not text or "[[@self/" not in text:
            continue
        # Strip fenced code blocks first
        parts = re.split(r"(^```[^\n]*\n[\s\S]*?^```\s*$)", text, flags=re.M)
        for idx in range(0, len(parts), 2):
            seg = parts[idx]
            # Strip $...$ and $$...$$ math spans (skipping `$` inside `[[@self/...]]`)
            n = len(seg)
            i = 0
            while i < n:
                if seg[i : i + 8] == "[[@self/":
                    end_wl = seg.find("]]", i + 8)
                    if end_wl != -1 and "\n" not in seg[i:end_wl]:
                        inner = seg[i + 8 : end_wl]
                        if "|" in inner:
                            dest_id, anchor = inner.split("|", 1)
                        else:
                            dest_id, anchor = inner, inner
                        dest_id = dest_id.strip()
                        anchor = anchor.strip() or dest_id
                        if dest_id and dest_id != current_id and dest_id not in seen:
                            seen.add(dest_id)
                            dedup.append((dest_id, anchor[:80]))
                        i = end_wl + 2
                        continue
                if seg[i] == "\\" and i + 1 < n and seg[i + 1] == "$":
                    i += 2
                    continue
                if seg[i] == "$":
                    is_disp = i + 1 < n and seg[i + 1] == "$"
                    dlen = 2 if is_disp else 1
                    j = i + dlen
                    while j < n:
                        if seg[j] == "\\" and j + 1 < n:
                            j += 2
                            continue
                        if is_disp and j + 1 < n and seg[j] == "$" and seg[j + 1] == "$":
                            j += 2
                            break
                        if not is_disp and seg[j] == "$":
                            j += 1
                            break
                        j += 1
                    i = j
                    continue
                i += 1
    return dedup


def convert_page(
    pg: RawPage, link_index: tuple[dict[str, str], dict[str, str]]
) -> tuple[dict, list[tuple[str, str]]] | None:
    anchors: dict[str, str] = {}
    emitted_links: list[tuple[str, str]] = []

    txt = strip_control_chars(pg.raw_text.replace("\r\n", "\n"))
    # Strip leading/trailing horizontal spacer lines `***` + `$\,$`
    txt = re.sub(r"^\s*\$\s*\\,\s*\$\s*$", "", txt, flags=re.M)
    txt = protect_nowiki_blocks(txt)
    txt = strip_maruku_and_lower_theorem_blocks(txt, anchors)
    txt = extract_and_fence_diagrams(txt)
    txt = convert_html_tables(txt)
    txt = classify_backslash_brackets(txt)
    cleaned = process_text_mode_aware(txt, anchors, link_index, pg.item_id, emitted_links)

    stmt, body_prose, notes_refs = split_entry_sections(cleaned)
    if not stmt and not body_prose and not notes_refs:
        return None

    # Deduplicate aliases (keep redirects + clean variants, capped cleanly)
    aliases: list[str] = []
    seen_al: set[str] = {pg.title.lower()}
    for r in pg.redirects:
        rl = strip_control_chars(r).strip()
        if rl and rl.lower() not in seen_al:
            seen_al.add(rl.lower())
            aliases.append(rl)

    # Recompute outgoing links from the final emitted fields for 100% inline-vs-table parity
    dedup_links = extract_final_self_links((stmt, body_prose, notes_refs), pg.item_id)

    item_rec = {
        "record": "item",
        "id": pg.item_id,
        "slug": pg.item_id,
        "kind": "entry",
        "title": pg.title,
        "statement": stmt,
        "proof": body_prose,
        "notes": notes_refs,
        "scope_id": "root",
        "locator": f"nLab · {pg.chapter}",
        "aliases": aliases[:40],
        "state": "corpus",
    }
    return item_rec, dedup_links


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert nLab checkout into autocrank spool JSONL")
    ap.add_argument("nlab_dir", type=Path, help="Path to local ncatlab/nlab-content checkout")
    ap.add_argument("--name", default="nlab", help="Spool pack name (default: nlab)")
    ap.add_argument(
        "--include-people",
        action="store_true",
        help="Include category: people biography pages (excluded by default)",
    )
    ap.add_argument("--limit", type=int, default=None, help="Optional page cap for fast testing")
    args = ap.parse_args()

    version, built_at = detect_git_version(args.nlab_dir)
    pages = load_pages(args.nlab_dir, include_people=args.include_people, limit=args.limit)
    link_index = build_link_index(pages)

    year = version[:4] if len(version) >= 4 and version[:4].isdigit() else "2026"
    out = sys.stdout
    manifest = {
        "record": "manifest",
        "name": args.name,
        "kind": "corpus",
        "version": version,
        "built_at": built_at,
        "cite_key": "nlab",
        "bibtex": (
            f"@misc{{nlab,\n"
            f"  author = {{{{nLab authors}}}},\n"
            f"  title = {{{{nLab}}}},\n"
            f"  howpublished = {{\\url{{https://ncatlab.org/nlab/}}}},\n"
            f"  year = {{{year}}},\n"
            f"  note = {{Snapshot {version}}}\n"
            f"}}"
        ),
        "citation": "nLab authors, nLab",
        "url_template": "https://ncatlab.org/nlab/show/{title_url}",
        "locator_template": "nLab · {title}",
    }
    out.write(json.dumps(manifest, ensure_ascii=False) + "\n")

    scope = {
        "record": "scope",
        "scope_id": "root",
        "standing_assumptions": (
            "Community-edited reference wiki for mathematics, physics, and philosophy "
            "from the point of view of higher category theory and homotopy type theory. "
            "Conventions vary by entry; check each page's Definition section before citing."
        ),
        "defaults": {},
        "symbols": [
            {"stem": st, "tex": tx, "typst": ty, "definition": df}
            for st, tx, ty, df in NLAB_SYMBOLS
        ],
    }
    out.write(json.dumps(scope, ensure_ascii=False) + "\n")

    emitted_items: list[dict] = []
    all_links: list[tuple[str, str, str]] = []
    skipped_empty_after_clean = 0
    for pg in pages:
        converted = convert_page(pg, link_index)
        if converted is None:
            skipped_empty_after_clean += 1
            continue
        item_rec, links = converted
        emitted_items.append(item_rec)
        for dest_id, anchor in links:
            all_links.append((pg.item_id, dest_id, anchor))

    valid_ids = {rec["id"] for rec in emitted_items}
    # If any empty-after-clean page was dropped, strip any links pointing to it cleanly
    if skipped_empty_after_clean > 0:
        def strip_dropped_self(txt: str) -> str:
            if "[[@self/" not in txt:
                return txt
            return SELF_LINK_RE.sub(
                lambda m: m.group(0) if m.group(1).strip() in valid_ids else (m.group(2) or m.group(1)).strip(),
                txt,
            )
        for rec in emitted_items:
            rec["statement"] = strip_dropped_self(rec["statement"])
            rec["proof"] = strip_dropped_self(rec["proof"])
            rec["notes"] = strip_dropped_self(rec["notes"])
        all_links = [(fr, to, anc) for fr, to, anc in all_links if fr in valid_ids and to in valid_ids]

    for item_rec in emitted_items:
        out.write(json.dumps(item_rec, ensure_ascii=False) + "\n")

    for from_id, to_id, anchor in all_links:
        link_rec = {
            "record": "link",
            "from_id": from_id,
            "to_id": to_id,
            "relation": "wiki_link",
            "anchor_text": anchor,
        }
        out.write(json.dumps(link_rec, ensure_ascii=False) + "\n")

    sys.stderr.write(
        f"convert-nlab-spool: emitted {len(emitted_items)} entries "
        f"(skipped {skipped_empty_after_clean} empty-after-clean) and {len(all_links)} internal links\n"
    )


if __name__ == "__main__":
    main()
