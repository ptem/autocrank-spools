#!/usr/bin/env python3
"""Convert a local checkout of Per Alexandersson's The Symmetric Functions Catalog
(https://github.com/PerAlexandersson/symmetricfunctions.com) into autocrank's JSONL
spool interchange format.

Stdlib-only, deterministic converter. Preserves:
- Page overview entries, sections, subsections, and theorem-like statements
  (theorem, proposition, lemma, corollary, definition, conjecture, problem, question)
  with attached proofs.
- Structured polydata metadata tables and polynomial-family relation graph edges.
- Mode-aware TeX -> Markdown/KaTeX conversion (separate prose vs math vs code vs table).
- Young tableaux (\\begin{ytableau} and \\ytableaushort) rendered as KaTeX arrays.
- Markdown pipe tables lowered from \\begin{tabular} and standalone \\begin{array}.
- Mount-independent [[@self/<id>|label]] cross-links (pipe-free inside tables).
- Formatted BibLaTeX/BibTeX references from bibliography.bib inside each item's `notes`.
- All math-mode macros from assets/tex-init.js declared cleanly in `scope.symbols`.
- Upstream SVG figure links, OEIS links, and CC BY 4.0 / MIT license attribution.

Usage:
    python3 convert-symmetricfunctions-spool.py /path/to/symmetricfunctions.com \\
        -o base.jsonl
    autocrank spool import base.jsonl -o symmetricfunctions.spool
    autocrank spool lint symmetricfunctions.spool --strict
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

BASE_URL = "https://www.symmetricfunctions.com"

# Site-chrome / non-corpus pages excluded from the spool.
EXCLUDED_PAGES = {
    "403",
    "404",
    "search",
    "todo-list",
    "index",
    "polynomialList",
}

# Theorem-like environments extracted as standalone items.
# Examples and remarks remain inline inside their enclosing section/subsection.
EXTRACTED_ENVS = (
    "theorem",
    "proposition",
    "lemma",
    "corollary",
    "definition",
    "conjecture",
    "problem",
    "question",
)

# tex-init.js macros skipped in scope.symbols because they are prose-only, KaTeX builtins,
# or argument-taking macros (expanded inline in sanitize_math_inner so standalone scope-symbol
# previews in autocrank's Spools UI never emit `.katex-error`).
SKIP_SYMBOLS = {
    "defin",            # prose bolding command; zero math-mode uses in corpus
    "det",              # KaTeX builtin \mathop{\mathrm{det}}
    "coloneqq",         # KaTeX builtin mathrel :=
    "abs",              # 1-arg macro; expanded inline in sanitize_math_inner
    "qbinom",           # 2-arg macro; expanded inline in sanitize_math_inner
    "fallingFactorial", # 2-arg macro; expanded inline in sanitize_math_inner
}

# Curated definitions for core Symmetric Functions Catalog macros.
SYMBOL_DEFS: dict[str, str] = {
    "abs": "Absolute value or cardinality delimiter",
    "qbinom": "q-binomial (Gaussian) coefficient",
    "fallingFactorial": "Falling factorial notation",
    "iddots": "Inverse diagonal dots",
    "interl": "Interlacing relation on partitions or roots",
    "thsup": "Ordinal superscript 'th'",
    "kostantP": "Kostant partition function",
    "opsurj": "Ordered set partitions / surjections",
    "grpc": "Cyclic group C",
    "rskArrow": "RSK correspondence arrow",
    "rskDualArrow": "Dual RSK correspondence arrow",
    "rskbArrow": "Type B RSK correspondence arrow",
    "rskbDualArrow": "Dual type B RSK correspondence arrow",
    "revCompl": "Reverse complementation operator",
    "promotion": "Promotion operator on tableaux or posets",
    "evac": "Schützenberger evacuation operator",
    "pfaff": "Pfaffian",
    "cryss": "Crystal reflection operator s̃",
    "cryse": "Crystal raising operator ẽ",
    "crysf": "Crystal lowering operator f̃",
    "setPM": "Perfect matchings set",
    "setN": "Natural numbers N = {0, 1, 2, ...}",
    "setP": "Positive integers N_+ = {1, 2, 3, ...}",
    "setZ": "Integers Z",
    "setQ": "Rational numbers Q",
    "setR": "Real numbers R",
    "setC": "Complex numbers C",
    "spaceSym": "Ring of symmetric functions Λ",
    "spaceQSym": "Ring of quasisymmetric functions QSym",
    "catalan": "Catalan numbers or objects",
    "DP": "Set of Dyck paths",
    "frobChar": "Frobenius characteristic map",
    "glChar": "GL_n character map",
    "symS": "Symmetric group S",
    "symB": "Hyperoctahedral group (type B)",
    "symD": "Even signed permutation group (type D)",
    "asymS": "Affine symmetric group",
    "gtp": "Gelfand–Tsetlin polytope",
    "GT": "Gelfand–Tsetlin patterns",
    "SYT": "Standard Young tableaux",
    "SSYT": "Semistandard Young tableaux",
    "BST": "Border-strip tableaux",
    "atom": "Demazure atom",
    "chrom": "Chromatic symmetric or quasisymmetric function",
    "chSym": "Chromatic symmetric function s̃",
    "completeH": "Complete homogeneous symmetric function h",
    "elementaryE": "Elementary symmetric function e",
    "forgotten": "Forgotten symmetric function f",
    "gessel": "Gessel fundamental quasisymmetric function F",
    "monomial": "Monomial symmetric function m",
    "powerSum": "Power-sum symmetric function p",
    "powerSumShifted": "Shifted power-sum symmetric function p#",
    "qmonom": "Monomial quasisymmetric function M",
    "qSchur": "Quasisymmetric Schur function",
    "qWhittaker": "q-Whittaker polynomial W",
    "grothendieck": "Grothendieck polynomial",
    "grothendieckStable": "Stable Grothendieck polynomial G",
    "grothendieckDual": "Dual stable Grothendieck polynomial g",
    "hallLittlewoodP": "Hall–Littlewood P polynomial",
    "hallLittlewoodQ": "Hall–Littlewood Q polynomial",
    "hallLittlewoodT": "Hall–Littlewood H polynomial",
    "hallLittlewoodH": "Modified Hall–Littlewood polynomial H̃",
    "jackP": "Jack P polynomial",
    "jackJ": "Integral-form Jack J polynomial",
    "jackShifted": "Shifted Jack P# polynomial",
    "jackShiftedJ": "Shifted Jack J# polynomial",
    "key": "Key polynomial (Demazure character)",
    "kohnert": "Kohnert polynomial",
    "kSchur": "k-Schur function",
    "lascoux": "Lascoux polynomial",
    "lascouxAtom": "Lascoux atom",
    "LLT": "LLT polynomial",
    "LLTG": "Graph LLT polynomial",
    "macdonaldE": "Nonsymmetric Macdonald E polynomial",
    "macdonaldEQuasi": "Quasisymmetric Macdonald polynomial",
    "macdonaldH": "Modified Macdonald polynomial H̃",
    "macdonaldJ": "Integral-form Macdonald J polynomial",
    "macdonaldP": "Macdonald P polynomial",
    "schurS": "Schur polynomial s",
    "schurP": "Schur P-function",
    "schurQ": "Schur Q-function",
    "schurKP": "K-theoretic Schur P-function GP",
    "schurKQ": "K-theoretic Schur Q-function GQ",
    "schurSp": "Symplectic Schur function sp",
    "schurOr": "Orthogonal Schur function o",
    "schurShifted": "Shifted Schur function s*",
    "schurCylindric": "Cylindric Schur function",
    "schurFactorial": "Factorial Schur function",
    "schubert": "Schubert polynomial",
    "stanleySym": "Stanley symmetric function F",
    "zonal": "Zonal symmetric function Z",
    "parking": "Parking functions",
    "peakQSym": "Peak quasisymmetric function",
    "pPartition": "P-partition generating function",
    "GL": "General linear group GL",
    "des": "Number of descents",
    "Des": "Descent set",
    "Peak": "Peak set",
    "inv": "Number of inversions",
    "coinv": "Number of coinversions",
    "maj": "Major index",
    "dinv": "Diagonal inversion statistic",
    "area": "Area statistic on lattice paths",
    "bounce": "Bounce statistic on Dyck paths",
    "arm": "Arm length of a box in a Young diagram",
    "leg": "Leg length of a box in a Young diagram",
    "charge": "Lascoux–Schützenberger charge statistic",
    "cocharge": "Lascoux–Schützenberger cocharge statistic",
    "jdt": "Jeu de taquin",
    "rw": "Reading word",
    "std": "Standardization map",
    "length": "Length of a partition or permutation",
    "supp": "Support",
    "sign": "Sign",
    "trace": "Trace",
    "exc": "Number of excedances",
    "fix": "Number of fixed points",
    "asc": "Number of ascents",
    "cyc": "Number of cycles",
}

# Explicit chapter facets for pages not listed in tex-source/index.tex.
FALLBACK_CHAPTERS: dict[str, str] = {
    # Macdonald, Jack, Hall-Littlewood, LLT, k-Schur
    "macdonaldE": "Macdonald, Jack, and Hall–Littlewood",
    "macdonaldEperm": "Macdonald, Jack, and Hall–Littlewood",
    "macdonaldH": "Macdonald, Jack, and Hall–Littlewood",
    "macdonaldP": "Macdonald, Jack, and Hall–Littlewood",
    "macdonaldPinterpolation": "Macdonald, Jack, and Hall–Littlewood",
    "hallLittlewood": "Macdonald, Jack, and Hall–Littlewood",
    "jack": "Macdonald, Jack, and Hall–Littlewood",
    "jackF": "Macdonald, Jack, and Hall–Littlewood",
    "jackShifted": "Macdonald, Jack, and Hall–Littlewood",
    "zonal": "Macdonald, Jack, and Hall–Littlewood",
    "koornwinder": "Macdonald, Jack, and Hall–Littlewood",
    "whittaker": "Macdonald, Jack, and Hall–Littlewood",
    "llt": "Macdonald, Jack, and Hall–Littlewood",
    "unicellular-llt": "Macdonald, Jack, and Hall–Littlewood",
    "kschur": "Macdonald, Jack, and Hall–Littlewood",
    "qtCatalan": "Macdonald, Jack, and Hall–Littlewood",
    # Schur and related symmetric functions
    "schur": "Schur and symmetric functions",
    "schurFlagged": "Schur and symmetric functions",
    "schurKP": "Schur and symmetric functions",
    "schurMisc": "Schur and symmetric functions",
    "schurPQ": "Schur and symmetric functions",
    "schurRibbon": "Schur and symmetric functions",
    "schurSS": "Schur and symmetric functions",
    "schurShifted": "Schur and symmetric functions",
    "schurSymplecticOrthogonal": "Schur and symmetric functions",
    "schurZeta": "Schur and symmetric functions",
    "cylindricSchur": "Schur and symmetric functions",
    "loopSchur": "Schur and symmetric functions",
    "superSymmetricSchur": "Schur and symmetric functions",
    "symplecticQ": "Schur and symmetric functions",
    "characterSymmetricFunctions": "Schur and symmetric functions",
    "murnaghanNakayama": "Schur and symmetric functions",
    "restrictedSchurFunctions": "Schur and symmetric functions",
    "pGrothendieck": "Schur and symmetric functions",
    "booleanProductPolynomials": "Schur and symmetric functions",
    "cycleIndexPolynomial": "Schur and symmetric functions",
    "eulerianSymmetric": "Schur and symmetric functions",
    "lah": "Schur and symmetric functions",
    "petrie": "Schur and symmetric functions",
    "parkingFunctionSymmetric": "Schur and symmetric functions",
    "stanleySymmetric": "Schur and symmetric functions",
    "thomPolynomials": "Schur and symmetric functions",
    # Chromatic symmetric functions
    "chromaticQuasisymmetric": "Chromatic symmetric functions",
    "chromaticEexpansion": "Chromatic symmetric functions",
    "kromaticSymmetric": "Chromatic symmetric functions",
    "tutteSymmetric": "Chromatic symmetric functions",
    "weightedBondSymmetric": "Chromatic symmetric functions",
    "weightedChromatic": "Chromatic symmetric functions",
    # Quasisymmetric and noncommutative symmetric functions
    "gessel": "Quasisymmetric and noncommutative functions",
    "hivert": "Quasisymmetric and noncommutative functions",
    "pPartitions": "Quasisymmetric and noncommutative functions",
    "peakQuasisymmetric": "Quasisymmetric and noncommutative functions",
    "qsymSchur": "Quasisymmetric and noncommutative functions",
    "nonCommutativeFunctions": "Quasisymmetric and noncommutative functions",
    "nonCommutativeShifted": "Quasisymmetric and noncommutative functions",
    "ncSchur": "Quasisymmetric and noncommutative functions",
    "oddSchur": "Quasisymmetric and noncommutative functions",
    # Schubert, Grothendieck, key, Lascoux, Kohnert
    "schubert": "Schubert, Grothendieck, and key polynomials",
    "schubertVariations": "Schubert, Grothendieck, and key polynomials",
    "grothendieck": "Schubert, Grothendieck, and key polynomials",
    "key": "Schubert, Grothendieck, and key polynomials",
    "generalizedDemazureAtoms": "Schubert, Grothendieck, and key polynomials",
    "lascoux": "Schubert, Grothendieck, and key polynomials",
    "kohnert": "Schubert, Grothendieck, and key polynomials",
    "assaf": "Schubert, Grothendieck, and key polynomials",
    # New proofs and OEIS proofs
    "cspStretchedSYTProof": "New proofs and OEIS proofs",
    "cylindricMNProof": "New proofs and OEIS proofs",
    "gtSnakesProof": "New proofs and OEIS proofs",
    "hstarFlaggedKostkaProof": "New proofs and OEIS proofs",
    "kVeroneseGammaProof": "New proofs and OEIS proofs",
    "narayanaMatchingProof": "New proofs and OEIS proofs",
    "signedIndependenceProof": "New proofs and OEIS proofs",
    "ssytSwapConnectivityProof": "New proofs and OEIS proofs",
    "weightedMNProof": "New proofs and OEIS proofs",
    "oeisA046739": "New proofs and OEIS proofs",
    "oeisA111636": "New proofs and OEIS proofs",
    "oeisA152947": "New proofs and OEIS proofs",
    "oeisA178301": "New proofs and OEIS proofs",
    "oeisA189912": "New proofs and OEIS proofs",
    "oeisA321966": "New proofs and OEIS proofs",
    "oeisA358628": "New proofs and OEIS proofs",
    "oeisA395454": "New proofs and OEIS proofs",
    "oeisProofs": "New proofs and OEIS proofs",
    # Representation theory and geometry
    "algebras-and-rings": "Representation theory and geometry",
    "dot-action": "Representation theory and geometry",
    "specht-modules": "Representation theory and geometry",
    "zeroHecke": "Representation theory and geometry",
    "yang-baxter": "Representation theory and geometry",
    # Real-rooted polynomials
    "polyaFrequency": "Real-rooted polynomials",
    "totalPositivity": "Real-rooted polynomials",
    "schubertMatroidZ": "Real-rooted polynomials",
    # Combinatorial objects and polytopes
    "combinatorialObjects": "Combinatorial objects and polytopes",
    "lattice-path-matroids": "Combinatorial objects and polytopes",
    "positroids": "Combinatorial objects and polytopes",
    # Miscellaneous
    "common-mistakes": "Miscellaneous",
    "dictionary": "Miscellaneous",
    "my-equations": "Miscellaneous",
    "np-complete-games": "Miscellaneous",
    "researchStories": "Miscellaneous",
}

POLYDATA_META_KEYS = {
    "Name",
    "Symbol",
    "Space",
    "Basis",
    "Rating",
    "Bib",
    "Year",
    "Category",
    "Keywords",
}

POLYDATA_REL_LABELS = {
    "positivein": ("positive_in", "Positive in"),
    "expandspositivein": ("positive_in", "Positive in"),
    "contains": ("contains", "Contains"),
    "supersetof": ("contains", "Contains"),
    "generalizes": ("generalizes", "Generalizes"),
    "specializesto": ("specializes_to", "Specializes to"),
    "degeneratesto": ("degenerates_to", "Degenerates to"),
    "ktheoreticanalogueof": ("k_theoretic_analogue_of", "K-theoretic analogue of"),
    "kanalogueof": ("k_theoretic_analogue_of", "K-theoretic analogue of"),
    "stablelimit": ("stable_limit", "Stable limit"),
    "signedin": ("signed_in", "Signed in"),
    "expandssignedin": ("signed_in", "Signed in"),
    "transformsto": ("transforms_to", "Transforms to"),
    "dualto": ("dual_to", "Dual to"),
    "nsymqsymdual": ("nsym_qsym_dual", "NSym/QSym dual"),
    "refinedby": ("refined_by", "Refined by"),
}

BIDI_CONTROL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
VALID_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
YTABLEAU_COLORS = {
    "lightgray": "#e5e5e5",
    "lightblue": "#d6e8f7",
    "lightgreen": "#d7efd7",
    "gray": "#cccccc",
    "yellow": "#fff3b0",
}

ACCENT_REPLACEMENTS = (
    (r"{\v C}", "Č"), (r"\v{C}", "Č"), (r"{\v c}", "č"), (r"\v{c}", "č"),
    (r"{\v s}", "š"), (r"\v{s}", "š"), (r"{\v S}", "Š"), (r"\v{S}", "Š"),
    (r"{\v z}", "ž"), (r"\v{z}", "ž"), (r"{\v Z}", "Ž"), (r"\v{Z}", "Ž"),
    (r"{\v r}", "ř"), (r"\v{r}", "ř"), (r"{\v e}", "ě"), (r"\v{e}", "ě"),
    (r"{\v n}", "ň"), (r"\v{n}", "ň"),
    (r"{\'e}", "é"), (r"\'{e}", "é"), (r"\'e", "é"),
    (r"{\'E}", "É"), (r"\'{E}", "É"), (r"\'E", "É"),
    (r"{\'a}", "á"), (r"\'{a}", "á"), (r"\'a", "á"),
    (r"{\'A}", "Á"), (r"\'{A}", "Á"), (r"\'A", "Á"),
    (r"{\'o}", "ó"), (r"\'{o}", "ó"), (r"\'o", "ó"),
    (r"{\'O}", "Ó"), (r"\'{O}", "Ó"), (r"\'O", "Ó"),
    (r"{\'u}", "ú"), (r"\'{u}", "ú"), (r"\'u", "ú"),
    (r"{\'i}", "í"), (r"\'{i}", "í"), (r"\'i", "í"), (r"{\'\i}", "í"), (r"\'{\i}", "í"),
    (r"{\'c}", "ć"), (r"\'{c}", "ć"), (r"\'c", "ć"),
    (r"{\'n}", "ń"), (r"\'{n}", "ń"), (r"\'n", "ń"),
    (r"{\'s}", "ś"), (r"\'{s}", "ś"), (r"\'s", "ś"),
    (r"{\'z}", "ź"), (r"\'{z}", "ź"), (r"\'z", "ź"),
    (r"{\'y}", "ý"), (r"\'{y}", "ý"), (r"\'y", "ý"),
    (r"{\`e}", "è"), (r"\`{e}", "è"), (r"\`e", "è"),
    (r"{\`a}", "à"), (r"\`{a}", "à"), (r"\`a", "à"),
    (r"{\`o}", "ò"), (r"\`{o}", "ò"), (r"\`o", "ò"),
    (r"{\`u}", "ù"), (r"\`{u}", "ù"), (r"\`u", "ù"),
    (r"{\`i}", "ì"), (r"\`{i}", "ì"),
    (r"{\^e}", "ê"), (r"\^{e}", "ê"), (r"\^e", "ê"),
    (r"{\^a}", "â"), (r"\^{a}", "â"), (r"\^a", "â"),
    (r"{\^o}", "ô"), (r"\^{o}", "ô"), (r"\^o", "ô"),
    (r"{\^i}", "î"), (r"\^{i}", "î"), (r"\^i", "î"), (r"{\^\i}", "î"),
    (r"{\^u}", "û"), (r"\^{u}", "û"), (r"\^u", "û"),
    (r'{\"o}', "ö"), (r'\"{o}', "ö"), (r'\"o', "ö"),
    (r'{\"O}', "Ö"), (r'\"{O}', "Ö"), (r'\"O', "Ö"),
    (r'{\"u}', "ü"), (r'\"{u}', "ü"), (r'\"u', "ü"),
    (r'{\"U}', "Ü"), (r'\"{U}', "Ü"), (r'\"U', "Ü"),
    (r'{\"a}', "ä"), (r'\"{a}', "ä"), (r'\"a', "ä"),
    (r'{\"A}', "Ä"), (r'\"{A}', "Ä"), (r'\"A', "Ä"),
    (r'{\"e}', "ë"), (r'\"{e}', "ë"), (r'\"e', "ë"),
    (r'{\"i}', "ï"), (r'\"{i}', "ï"), (r'\"i', "ï"), (r'{\"\i}', "ï"),
    (r'{\"y}', "ÿ"), (r'\"{y}', "ÿ"),
    (r"{\~n}", "ñ"), (r"\~{n}", "ñ"), (r"\~n", "ñ"),
    (r"{\~a}", "ã"), (r"\~{a}", "ã"), (r"\~a", "ã"),
    (r"{\~o}", "õ"), (r"\~{o}", "õ"), (r"\~o", "õ"),
    (r"{\H{o}}", "ő"), (r"\H{o}", "ő"), (r"\H o", "ő"),
    (r"{\H{u}}", "ű"), (r"\H{u}", "ű"), (r"\H u", "ű"),
    (r"\c{c}", "ç"), (r"{\c c}", "ç"), (r"\c{C}", "Ç"), (r"\c{s}", "ş"), (r"\c{t}", "ţ"),
    (r"\k{a}", "ą"), (r"\k{e}", "ę"),
    (r"\u{g}", "ğ"), (r"\u{a}", "ă"),
    (r"\.z", "ż"), (r"\.{z}", "ż"),
    (r"{\o}", "ø"), (r"\o{}", "ø"), (r"{\O}", "Ø"), (r"\O{}", "Ø"),
    (r"{\l}", "ł"), (r"\l{}", "ł"), (r"{\L}", "Ł"), (r"\L{}", "Ł"),
    (r"{\ss}", "ß"), (r"\ss{}", "ß"),
    (r"{\aa}", "å"), (r"\aa{}", "å"), (r"{\AA}", "Å"), (r"\AA{}", "Å"),
    (r"{\ae}", "æ"), (r"{\AE}", "Æ"),
    (r"{\oe}", "œ"), (r"\oe{}", "œ"),
    (r"{\i}", "ı"), (r"\i{}", "ı"), (r"\i ", "ı "),
    (r"\textquotesingle", "'"),
    (r"\textendash", "–"),
    (r"\textemdash", "—"),
    (r"{\dj}", "đ"), (r"\dj{}", "đ"), (r"\dj ", "đ "),
    (r"{\DJ}", "Đ"), (r"\DJ{}", "Đ"),
)


def decode_tex_accents(s: str) -> str:
    for src, dst in ACCENT_REPLACEMENTS:
        if src in s:
            s = s.replace(src, dst)
    # Catch \i before non-letter (e.g. Kantarc\i, Taşk\in — careful not to match \in!)
    s = re.sub(r"\\i(?![A-Za-z])", "ı", s)
    s = re.sub(r"\\dj(?=[a-zA-Z])", "đ", s)
    # Catch residual \'{x}, \"{x}, \`{x}, \^{x}, \~{x}, \={x}
    s = re.sub(r"\\([\'`^\"~=.])\{?([A-Za-z])\}?", lambda m: _apply_combining(m.group(1), m.group(2)), s)
    return s


def _apply_combining(accent: str, ch: str) -> str:
    comb = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307"}.get(accent)
    if not comb:
        return ch
    return unicodedata.normalize("NFC", ch + comb)


def sanitize_control_chars(s: str) -> str:
    s = BIDI_CONTROL_RE.sub("", s)
    return "".join(ch for ch in s if ch in "\n\t\r" or ord(ch) >= 32)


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


def read_balanced(s: str, open_idx: int, open_ch: str = "{", close_ch: str = "}") -> tuple[str, int] | None:
    if open_idx >= len(s) or s[open_idx] != open_ch:
        return None
    depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return s[open_idx + 1 : i], i + 1
        i += 1
    return None


def make_valid_id(
    raw: str,
    used: set[str],
    used_lower: set[str],
    fallback: str = "item",
) -> str:
    s = re.sub(r"[^A-Za-z0-9._:-]+", "-", raw.strip()).strip("-._:")
    s = re.sub(r"\.\.+", ".", s)
    if not s or s == ".":
        s = fallback
    s = s[:120]
    cand = s
    k = 2
    while cand in used or cand.lower() in used_lower or not VALID_ID_RE.match(cand):
        suffix = f"-{k}"
        cand = s[: 128 - len(suffix)] + suffix
        k += 1
    used.add(cand)
    used_lower.add(cand.lower())
    return cand


def mask_comments_and_code(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Strip unescaped % comments while preserving verbatim, lstlisting, and \\verb spans."""
    blocks: list[tuple[str, str]] = []
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        matched = False
        for env in ("verbatim*", "verbatim", "lstlisting"):
            btok = f"\\begin{{{env}}}"
            if text.startswith(btok, i):
                etok = f"\\end{{{env}}}"
                end_pos = text.find(etok, i + len(btok))
                finish = end_pos + len(etok) if end_pos != -1 else n
                body_start = i + len(btok)
                # Strip optional [...] on lstlisting
                if env == "lstlisting" and body_start < n and text[body_start] == "[":
                    opt = read_balanced(text, body_start, "[", "]")
                    if opt is not None:
                        body_start = opt[1]
                inner = text[body_start : (end_pos if end_pos != -1 else n)].strip("\n")
                lang = "bibtex" if "@misc{" in inner or "@article{" in inner or "@book{" in inner else "text"
                token = f"\x00CODE{len(blocks)}\x00"
                blocks.append(("block", f"```{lang}\n{inner}\n```"))
                out.append(f"\n\n{token}\n\n")
                i = finish
                matched = True
                break
        if matched:
            continue
        if text.startswith(r"\verb", i) and (i + 5 < n and not text[i + 5].isalpha()):
            j = i + 5
            if j < n and text[j] == "*":
                j += 1
            if j < n and not text[j].isspace():
                delim = text[j]
                close = text.find(delim, j + 1)
                if close != -1:
                    inner = text[j + 1 : close]
                    token = f"\x00CODE{len(blocks)}\x00"
                    blocks.append(("inline", f"`{inner}`"))
                    out.append(token)
                    i = close + 1
                    continue
        if text[i] == "%":
            bs = 0
            j = i - 1
            while j >= 0 and text[j] == "\\":
                bs += 1
                j -= 1
            if bs % 2 == 0:
                nl = text.find("\n", i)
                i = nl if nl != -1 else n
                continue
        out.append(text[i])
        i += 1
    return "".join(out), blocks


def load_tex_init_symbols(root: Path) -> list[dict]:
    js_path = root / "assets" / "tex-init.js"
    if not js_path.is_file():
        return []
    raw = js_path.read_text(encoding="utf-8", errors="replace")
    symbols: list[dict] = []
    seen: set[str] = set()
    for m in re.finditer(r'"\\\\([A-Za-z][A-Za-z0-9_-]*)"\s*:\s*"((?:\\.|[^"\\])*)"', raw):
        stem = m.group(1)
        if stem in SKIP_SYMBOLS or stem in seen:
            continue
        tex_val = json.loads('"' + m.group(2) + '"')
        # Normalize \kern{...mu} to \mkern...mu for strict KaTeX mathVsTextUnits compliance
        if r"\kern{" in tex_val:
            tex_val = re.sub(r"\\kern\{([^}]*mu)\}", r"\\mkern\1", tex_val)
        seen.add(stem)
        defn = SYMBOL_DEFS.get(stem) or f"SymCat macro: {stem}"
        symbols.append({
            "stem": stem,
            "tex": tex_val,
            "typst": "",
            "definition": defn,
        })
    return symbols


def parse_bib_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    i = 0
    n = len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        m_key = re.match(r"([A-Za-z][A-Za-z0-9_-]*)\s*=\s*", body[i:])
        if not m_key:
            break
        key = m_key.group(1).lower()
        i += m_key.end()
        if i >= n:
            break
        if body[i] == "{":
            bal = read_balanced(body, i, "{", "}")
            if bal is None:
                break
            val, i = bal
        elif body[i] == '"':
            j = i + 1
            buf = []
            depth = 0
            while j < n:
                ch = body[j]
                if ch == "\\" and j + 1 < n:
                    buf.append(body[j : j + 2])
                    j += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}" and depth > 0:
                    depth -= 1
                elif ch == '"' and depth == 0:
                    break
                buf.append(ch)
                j += 1
            val = "".join(buf)
            i = j + 1
        else:
            m_bare = re.match(r"([^,\s}]+)", body[i:])
            if not m_bare:
                break
            val = m_bare.group(1)
            i += m_bare.end()
        fields[key] = re.sub(r"\s+", " ", val).strip()
    return fields


def clean_bib_text(s: str) -> str:
    """Clean BibTeX braces and accent escapes while keeping inline $...$ and surrounding spaces intact."""
    s = decode_tex_accents(s)
    # Split on $...$ so math spans stay untouched
    parts = re.split(r"(\$[^$]*\$)", s)
    last_idx = len(parts) - 1
    for idx in range(0, len(parts), 2):
        p = parts[idx]
        p = (
            p.replace(r"\&", "&")
            .replace(r"\_", "_")
            .replace(r"\%", "%")
            .replace(r"\#", "#")
            .replace(r"\$", "$")
            .replace("~", " ")
        )
        p = re.sub(r"\\texttt\{([^{}]*)\}", r"`\1`", p)
        p = re.sub(r"\\emph\{([^{}]*)\}", r"*\1*", p)
        p = re.sub(r"\\textit\{([^{}]*)\}", r"*\1*", p)
        p = re.sub(r"\\textbf\{([^{}]*)\}", r"**\1**", p)
        p = re.sub(r"\\url\{([^{}]*)\}", r"\1", p)
        p = re.sub(r"\\text\{([^{}]*)\}", r"\1", p)
        p = p.replace("{", "").replace("}", "")
        p = p.replace("--", "–")
        # Preserve single leading/trailing spaces adjacent to inline $...$ segments!
        p = re.sub(r"\s+", " ", p)
        if idx == 0:
            p = p.lstrip()
        if idx == last_idx:
            p = p.rstrip()
        parts[idx] = p
    return re.sub(r" {2,}", " ", "".join(parts)).strip()


def clean_url_tex(u: str) -> str:
    u = u.strip()
    u = u.replace(r"\_", "_").replace(r"\%", "%").replace(r"\#", "#").replace(r"\&", "&")
    return u.replace("(", "%28").replace(")", "%29")


def format_bib_authors(raw: str) -> str:
    if not raw:
        return ""
    authors = [a.strip() for a in re.split(r"\s+and\s+", raw) if a.strip()]
    formatted = []
    for a in authors:
        a = clean_bib_text(a)
        if "," in a:
            last, first = [x.strip() for x in a.split(",", 1)]
            a = f"{first} {last}".strip()
        formatted.append(a)
    if len(formatted) <= 6:
        return ", ".join(formatted)
    return ", ".join(formatted[:3]) + " et al."


def load_bibliography(root: Path) -> dict[str, str]:
    bib_path = root / "bibliography.bib"
    if not bib_path.is_file():
        return {}
    raw = bib_path.read_text(encoding="utf-8", errors="replace")
    entries: dict[str, str] = {}
    i = 0
    n = len(raw)
    while i < n:
        m = re.search(r"(?m)^@([A-Za-z]+)\s*\{", raw[i:])
        if not m:
            break
        start = i + m.start()
        entry_type = m.group(1).lower()
        brace_idx = i + m.end() - 1
        bal = read_balanced(raw, brace_idx, "{", "}")
        if bal is None:
            break
        inner, i = bal
        if entry_type in ("comment", "string", "preamble"):
            continue
        if "," not in inner:
            continue
        key, body = inner.split(",", 1)
        key = key.strip()
        f = parse_bib_fields(body)
        author = format_bib_authors(f.get("author") or f.get("editor") or "")
        title = clean_bib_text(f.get("title", ""))
        venue_raw = f.get("journal") or f.get("journaltitle") or f.get("booktitle") or f.get("publisher") or f.get("school") or f.get("institution") or ""
        venue = clean_bib_text(venue_raw)
        series = clean_bib_text(f.get("series", ""))
        year = clean_bib_text(f.get("year") or f.get("date", "")[:4])
        vol = clean_bib_text(f.get("volume", ""))
        pages = clean_bib_text(f.get("pages", ""))
        doi = f.get("doi", "").strip()
        eprint = f.get("eprint", "").strip()
        url = f.get("url", "").strip()

        segs = []
        if author:
            segs.append(author)
        if title:
            segs.append(f"*{title}*")
        if series and series.lower() != venue.lower() and not f.get("journal") and not f.get("journaltitle"):
            pub = f"{series} {vol}, {venue}" if (vol and venue) else (f"{series}, {venue}" if venue else series)
            vol_used = bool(vol)
        else:
            pub = venue
            vol_used = False
        if vol and not vol_used and vol != year:
            pub = f"{pub} {vol}" if pub else vol
        if year:
            pub = f"{pub} ({year})" if pub else f"({year})"
        if pages:
            is_range = ("–" in pages or "-" in pages)
            if re.match(r"^(?:Article|Art\.|pp?\.|No\.)", pages, re.I):
                pg_str = pages
            elif is_range:
                pg_str = f"pp. {pages}"
            else:
                pg_str = f"p. {pages}"
            pub = f"{pub}, {pg_str}" if pub else pg_str
        if pub:
            segs.append(pub)
        text = ", ".join(segs)
        if text and not text.endswith("."):
            text += "."

        # Append clean link (DOI, arXiv, or URL)
        arxiv_id = ""
        m_arx = re.match(r"^(?:arXiv:)?([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?|[a-z-]+(?:\.[A-Z]{2})?/[0-9]{7}(?:v[0-9]+)?)$", eprint, re.I)
        if m_arx:
            arxiv_id = m_arx.group(1)
        elif "arxiv.org/abs/" in url:
            arxiv_id = url.split("arxiv.org/abs/", 1)[1].strip("/")

        links = []
        if doi:
            doi_clean = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
            safe_doi = clean_url_tex(doi_clean)
            links.append(f"[doi:{doi_clean}](https://doi.org/{safe_doi})")
        if arxiv_id:
            links.append(f"[arXiv:{arxiv_id}](https://arxiv.org/abs/{arxiv_id})")
        elif url and not doi:
            safe_url = clean_url_tex(url)
            links.append(f"[Link]({safe_url})")
        if links:
            text = (text + " " + " ".join(links)).strip()
        entries[key] = sanitize_control_chars(text)
    return entries


def extract_about_bibtex(root: Path) -> str:
    about = root / "tex-source" / "about.tex"
    if not about.is_file():
        return (
            "@misc{Alexandersson2020,\n"
            "  author = {Per Alexandersson},\n"
            "  title = {The symmetric functions catalog},\n"
            "  howpublished = {Online},\n"
            "  url = {https://www.symmetricfunctions.com}\n"
            "}"
        )
    txt = about.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\\begin\{lstlisting\}([\s\S]*?)\\end\{lstlisting\}", txt)
    if m:
        return m.group(1).strip()
    return ""


def parse_index_topics(src_dir: Path, lbl_to_page: dict[str, str]) -> dict[str, str]:
    idx_file = src_dir / "index.tex"
    mapping: dict[str, str] = {}
    if not idx_file.is_file():
        return mapping
    txt = idx_file.read_text(encoding="utf-8", errors="replace")
    for sm in re.finditer(r"\\begin\{topicsection\}\{([^}]*)\}([\s\S]*?)\\end\{topicsection\}", txt):
        sec_title = sm.group(1).strip().replace("--", "–")
        for cm in re.finditer(r"\\topiccard\{([^}]*)\}", sm.group(2)):
            cid = cm.group(1).strip()
            pg = lbl_to_page.get(cid, cid)
            mapping[pg] = sec_title
    return mapping


def parse_polydata_block(pid: str, body: str) -> dict:
    meta: dict[str, str] = {}
    relations: list[dict] = []
    for raw_ln in body.splitlines():
        ln = re.sub(r"(?<!\\)%.*$", "", raw_ln).strip()
        ln = re.sub(r"\\\\\s*$", "", ln).strip()
        if not ln or "&" not in ln:
            continue
        k_raw, v_raw = ln.split("&", 1)
        k = k_raw.strip()
        v = v_raw.strip()
        if not k or not v:
            continue
        if k in POLYDATA_META_KEYS:
            meta[k] = v
            continue
        k_norm = re.sub(r"\s+", "", k.lower())
        if k_norm in POLYDATA_REL_LABELS:
            rel_type, rel_label = POLYDATA_REL_LABELS[k_norm]
            # Parse structured or legacy relation rows matching gather.lua
            fields = [p.strip() for p in v.split("|")]
            attr_text = "|".join(fields[2:]) if len(fields) >= 3 else ""
            if len(fields) >= 3 and re.match(r"^[^=;|]+=", attr_text):
                refs = [r.strip() for r in fields[1].split(",") if r.strip()]
                attrs = {}
                for item in attr_text.split(";"):
                    item = item.strip()
                    if not item:
                        continue
                    if "=" in item:
                        ak, av = item.split("=", 1)
                        attrs[ak.strip()] = av.strip()
                    else:
                        attrs[item] = "true"
                for tgt in [t.strip() for t in fields[0].split(";") if t.strip()]:
                    relations.append({
                        "type": rel_type,
                        "label": rel_label,
                        "target": tgt,
                        "refs": refs,
                        "attrs": attrs,
                    })
            else:
                for chunk in v.split(";"):
                    chunk = chunk.strip()
                    if not chunk:
                        continue
                    if "|" in chunk:
                        tgt, ref_s = [x.strip() for x in chunk.split("|", 1)]
                        refs = [r.strip() for r in ref_s.split(",") if r.strip()]
                    else:
                        m_br = re.match(r"^(.*?)\s*\[([^\]]+)\]\s*$", chunk)
                        if m_br:
                            tgt = m_br.group(1).strip()
                            refs = [r.strip() for r in m_br.group(2).split(",") if r.strip()]
                        else:
                            tgt = chunk
                            refs = []
                    if tgt:
                        relations.append({
                            "type": rel_type,
                            "label": rel_label,
                            "target": tgt,
                            "refs": refs,
                            "attrs": {},
                        })
    return {"id": pid, "meta": meta, "relations": relations}


def split_top_level(s: str, sep: str) -> list[str]:
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    env_depth = 0
    math_delim: str | None = None
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\":
            if s.startswith(r"\begin{", i):
                env_depth += 1
                buf.append(r"\begin{")
                i += 7
                continue
            if s.startswith(r"\end{", i):
                if env_depth > 0:
                    env_depth -= 1
                buf.append(r"\end{")
                i += 5
                continue
            if sep == "\\\\" and s[i : i + 2] == "\\\\" and depth == 0 and env_depth == 0 and math_delim is None:
                out.append("".join(buf))
                buf = []
                i += 2
                m_sp = re.match(r"\s*\[[^\]]*\]", s[i:])
                if m_sp:
                    i += m_sp.end()
                continue
            if s[i : i + 2] == r"\(" and math_delim is None:
                math_delim = r"\("
                buf.append(r"\(")
                i += 2
                continue
            if s[i : i + 2] == r"\)" and math_delim == r"\(":
                math_delim = None
                buf.append(r"\)")
                i += 2
                continue
            if s[i : i + 2] == r"\[" and math_delim is None:
                math_delim = r"\["
                buf.append(r"\[")
                i += 2
                continue
            if s[i : i + 2] == r"\]" and math_delim == r"\[":
                math_delim = None
                buf.append(r"\]")
                i += 2
                continue
            if i + 1 < n:
                buf.append(s[i : i + 2])
                i += 2
                continue
        if ch == "{":
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
        elif ch == "$":
            tok = "$$" if i + 1 < n and s[i + 1] == "$" else "$"
            if math_delim is None:
                math_delim = tok
            elif math_delim == tok:
                math_delim = None
            buf.append(tok)
            i += len(tok)
            continue
        elif sep == "&" and ch == "&" and depth == 0 and env_depth == 0 and math_delim is None:
            out.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    out.append("".join(buf))
    return out


def split_top_level_commas(s: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in s:
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf).strip())
    return parts


def split_yshort_row(row: str) -> list[str]:
    row = row.strip()
    toks: list[str] = []
    i = 0
    n = len(row)
    while i < n:
        ch = row[i]
        if ch.isspace():
            i += 1
        elif ch == "{":
            bal = read_balanced(row, i, "{", "}")
            if bal is not None:
                toks.append(bal[0].strip())
                i = bal[1]
            else:
                i += 1
        elif ch == "*" and i + 1 < n and row[i + 1] == "(":
            bal = read_balanced(row, i + 1, "(", ")")
            if bal is not None:
                color = bal[0].strip()
                j = bal[1]
                while j < n and row[j].isspace():
                    j += 1
                # Attach color prefix to the next token
                if j < n:
                    if row[j] == "{":
                        b2 = read_balanced(row, j, "{", "}")
                        if b2 is not None:
                            toks.append(f"*({color}){b2[0].strip()}")
                            i = b2[1]
                            continue
                    elif row[j] == "\\":
                        mc = re.match(r"\\[A-Za-z]+", row[j:])
                        if mc:
                            toks.append(f"*({color}){mc.group(0)}")
                            i = j + mc.end()
                            continue
                    toks.append(f"*({color}){row[j]}")
                    i = j + 1
                    continue
                i = bal[1]
            else:
                toks.append(ch)
                i += 1
        elif ch == "\\":
            mc = re.match(r"\\[A-Za-z]+|\\.", row[i:])
            if mc:
                toks.append(mc.group(0))
                i += mc.end()
            else:
                toks.append(ch)
                i += 1
        else:
            toks.append(ch)
            i += 1
    return toks


def format_tableau_cell(raw: str) -> str:
    s = raw.strip()
    color_hex = ""
    mc = re.match(r"^\*\((lightgray|lightblue|lightgreen|gray|yellow)\)\s*([\s\S]*)$", s)
    if mc:
        color_hex = YTABLEAU_COLORS[mc.group(1)]
        s = mc.group(2).strip()
    # \none marks a borderless cell (either empty or holding a label like `\none 4` or `\none\vdots`)
    m_none = re.match(r"^\\none(?![A-Za-z])\s*([\s\S]*)$", s)
    if m_none:
        rest = m_none.group(1).strip()
        if not rest:
            return ""
        if len(rest) >= 2 and rest[0] == "$" and rest[-1] == "$" and not rest.startswith("$$"):
            rest = rest[1:-1].strip()
        return rf"\colorbox{{{color_hex}}}{{${rest}$}}" if color_hex else rest
    # Empty box or \; spacer box
    if not s or s in (r"\;", r"\,", r"\quad", "~"):
        inner = r"\phantom{0}"
    else:
        # Unwrap optional inline $...$ inside tableau cell
        if len(s) >= 2 and s[0] == "$" and s[-1] == "$" and not s.startswith("$$"):
            s = s[1:-1].strip()
        inner = s
    if color_hex:
        return rf"\colorbox{{{color_hex}}}{{${inner}$}}"
    return rf"\boxed{{{inner}}}"


def render_ytableau_katex(rows: list[list[str]], inline: bool = False) -> str:
    if not rows:
        return ""
    max_cols = max((len(r) for r in rows), default=0)
    if max_cols == 0:
        return ""
    # Limit extreme col spec safety
    col_spec = "c" * max_cols
    tex_rows = []
    for r in rows:
        padded = list(r) + [r"\none"] * (max_cols - len(r))
        tex_rows.append(" & ".join(format_tableau_cell(c) for c in padded))
    arr = rf"\begin{{array}}{{{col_spec}}} " + r" \\ ".join(tex_rows) + r" \end{array}"
    if inline:
        return f"${arr}$"
    return f"\n\n$$\n{arr}\n$$\n\n"


def escape_md_table_cell(md: str) -> str:
    """Make a Markdown table cell pipe-safe without breaking inline `$...$` KaTeX math.
    - Inside inline `$...$`: rewrite `\\|` -> `\\Vert ` and bare `|` -> `\\vert ` so GFM never
      splits the cell inside math and single bars never turn into double-bar norms.
    - Outside `$...$` (preserving `[[...]]` links): escape bare `|` as `\\|`.
    """
    out: list[str] = []
    i = 0
    n = len(md)
    in_math = False
    while i < n:
        if not in_math and md[i : i + 2] == "[[":
            end_w = md.find("]]", i + 2)
            if end_w != -1:
                out.append(md[i : end_w + 2])
                i = end_w + 2
                continue
        if md[i] == "\\" and i + 1 < n:
            if in_math and md[i + 1] == "|":
                out.append(r"\Vert ")
                i += 2
                continue
            out.append(md[i : i + 2])
            i += 2
            continue
        if md[i] == "$":
            in_math = not in_math
            out.append("$")
            i += 1
            continue
        if md[i] == "|":
            if in_math:
                out.append(r"\vert ")
            else:
                out.append(r"\|")
        else:
            out.append(md[i])
        i += 1
    return "".join(out).strip()


def normalize_cell_for_md_table(raw: str, ctx: "ConvertCtx", is_math_array: bool) -> str:
    s = raw.strip()
    if not s or s in (r"\;", r"\,", "~"):
        return ""
    if is_math_array:
        # Unwrap pure \text{...} cells (which may contain nested inline `$W$`) into prose/mixed Markdown
        if s.startswith(r"\text{"):
            tb = read_balanced(s, 5, "{", "}")
            if tb is not None and tb[1] == len(s):
                md_inner = convert_mixed(tb[0], ctx, in_table=True).strip()
                md_inner = re.sub(r"\s*\n+\s*", " ", md_inner)
                return escape_md_table_cell(md_inner)
        # Wrap cell in $...$ unless already math or bold text
        if s.startswith("$") and s.endswith("$"):
            inner = s[1:-1].strip()
            return escape_md_table_cell(f"${sanitize_math_inner(inner, ctx)}$")
        m_bf = re.fullmatch(r"\\textbf\{([^{}]*)\}", s)
        if m_bf:
            return escape_md_table_cell(f"**{m_bf.group(1).strip()}**")
        if re.fullmatch(r"[A-Za-z0-9\s.,;:'()/-]+", s) and not any(ch in s for ch in "^_\\"):
            return escape_md_table_cell(s)
        return escape_md_table_cell(f"${sanitize_math_inner(s, ctx)}$")
    md = convert_mixed(s, ctx, in_table=True).strip()
    md = re.sub(r"\s*\n+\s*", " ", md)
    return escape_md_table_cell(md)


def render_tabular_markdown(body: str, ctx: "ConvertCtx", is_math_array: bool = False) -> str:
    s = body.replace("\r\n", "\n")
    s = re.sub(r"\\(?:toprule|midrule|bottomrule|hline)\b", lambda m: m.group(0) + r"\\", s)
    rows_raw = split_top_level(s, "\\\\")
    data_rows: list[list[str]] = []
    for r in rows_raw:
        tr = r.strip()
        if not tr or re.fullmatch(r"\\(?:toprule|midrule|bottomrule|hline)", tr):
            continue
        cells = split_top_level(tr, "&")
        data_rows.append([normalize_cell_for_md_table(c, ctx, is_math_array) for c in cells])
    if not data_rows:
        return ""
    ncols = max(len(r) for r in data_rows)
    norm = [r + [""] * (ncols - len(r)) for r in data_rows]
    lines = [
        "| " + " | ".join(norm[0]) + " |",
        "| " + " | ".join(["---"] * ncols) + " |",
    ]
    for r in norm[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n\n" + "\n".join(lines) + "\n\n"


@dataclass
class ConvertCtx:
    page_stem: str
    item_id: str
    label_to_item: dict[str, tuple[str, str, str]]  # label -> (page_stem, target_id, display_title)
    poly_map: dict[str, dict]
    bib_entries: dict[str, str]
    cited_keys: list[str] = field(default_factory=list)
    cited_set: set[str] = field(default_factory=set)
    refs_out: list[tuple[str, str]] = field(default_factory=list)
    footnotes: list[str] = field(default_factory=list)
    code_blocks: list[tuple[str, str]] = field(default_factory=list)

    def add_cite(self, key: str) -> None:
        k = key.strip()
        if k and k not in self.cited_set:
            self.cited_set.add(k)
            self.cited_keys.append(k)

    def make_link(self, lbl: str, anchor: str, in_table: bool = False) -> str:
        lbl_clean = lbl.strip()
        info = self.label_to_item.get(lbl_clean)
        disp = anchor.strip()
        if not info:
            return disp or lbl_clean
        _, target_id, target_title = info
        if target_id == self.item_id:
            return disp or target_title
        safe_disp = re.sub(r"\s+", " ", disp.replace("]]", "").replace("|", "/")).strip()
        if in_table:
            self.refs_out.append((target_id, safe_disp or target_title))
            if safe_disp and safe_disp.lower() != target_id.lower():
                return f"{safe_disp} ([[@self/{target_id}]])"
            return f"[[@self/{target_id}]]"
        if safe_disp:
            self.refs_out.append((target_id, safe_disp))
            return f"[[@self/{target_id}|{safe_disp}]]"
        self.refs_out.append((target_id, target_title))
        return f"[[@self/{target_id}|{target_title}]]"


def expand_arg_macros_in_math(s: str) -> str:
    """Expand SymCat's argument-taking math macros (\\qbinom, \\fallingFactorial, \\abs)
    inline with balanced brace parsing so scope_symbols stays 0-arity and standalone symbol
    previews in autocrank never fail KaTeX.
    """
    specs = {
        "qbinom": (2, lambda a, b: rf"\genfrac{{[}}{{]}}{{0pt}}{{}}{{{a}}}{{{b}}}"),
        "fallingFactorial": (2, lambda a, b: rf"({a} \downharpoonright {b})"),
        "abs": (1, lambda a: rf"\left\lvert {a} \right\rvert"),
    }
    changed = True
    while changed:
        changed = False
        out: list[str] = []
        i = 0
        n = len(s)
        while i < n:
            if s[i] == "\\":
                m_cmd = re.match(r"\\([A-Za-z]+)", s[i:])
                if m_cmd and m_cmd.group(1) in specs:
                    arity, fmt = specs[m_cmd.group(1)]
                    j = i + m_cmd.end()
                    args: list[str] = []
                    ok = True
                    for _ in range(arity):
                        while j < n and s[j].isspace():
                            j += 1
                        if j < n and s[j] == "{":
                            bal = read_balanced(s, j, "{", "}")
                            if bal is None:
                                ok = False
                                break
                            args.append(bal[0])
                            j = bal[1]
                        elif j < n and s[j] == "\\":
                            mc = re.match(r"\\[A-Za-z]+|\\.", s[j:])
                            if mc:
                                args.append(mc.group(0))
                                j += mc.end()
                            else:
                                ok = False
                                break
                        elif j < n:
                            args.append(s[j])
                            j += 1
                        else:
                            ok = False
                            break
                    if ok and len(args) == arity:
                        out.append(fmt(*args))
                        i = j
                        changed = True
                        continue
            out.append(s[i])
            i += 1
        s = "".join(out)
    return s


def sanitize_math_inner(inner: str, ctx: ConvertCtx) -> str:
    s = re.sub(r"[ \t]*\\label\{[^}]*\}[ \t]*\n?", "", inner)
    # Strip \todo{...} inside math safely
    s = strip_command_arg(s, "todo")
    # Expand argument-taking macros (\qbinom, \fallingFactorial, \abs) inline
    if any(tok in s for tok in (r"\qbinom", r"\fallingFactorial", r"\abs")):
        s = expand_arg_macros_in_math(s)
    # Convert \defin{x} -> \boldsymbol{x}
    s = re.sub(r"\\defin\{", r"\\boldsymbol{", s)
    # Convert rare \cite{...} or \hyperref[...]{...} inside math
    def repl_cite_math(m: re.Match[str]) -> str:
        opt = (m.group(1) or "").strip("[]").strip()
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        for k in keys:
            ctx.add_cite(k)
        label = ", ".join(keys) + (f", {opt}" if opt else "")
        return rf"\text{{[{label}]}}"

    s = re.sub(r"\\cite(\[[^\]]*\])?\{([^}]*)\}", repl_cite_math, s)
    s = re.sub(
        r"\\hyperref\[([^\]]*)\]\{([^{}]*)\}",
        lambda m: rf"\text{{{m.group(2).strip()}}}",
        s,
    )
    # Lower prose formatting commands accidentally left inside math
    s = re.sub(r"\\emph\{([^{}]*)\}", r"\\text{\1}", s)
    s = re.sub(r"\\textit\{([^{}]*)\}", r"\\mathit{\1}", s)
    s = re.sub(r"\\textbf\{([^{}]*)\}", r"\\mathbf{\1}", s)
    s = re.sub(r"\{\\bf\s+([^{}]*)\}", r"\\mathbf{\1}", s)
    s = re.sub(r"\{\\it\s+([^{}]*)\}", r"\\mathit{\1}", s)
    # Lower booktabs rules inside KaTeX math arrays to \hline
    s = re.sub(r"\\(?:toprule|midrule|bottomrule)\b", r"\\hline", s)
    # Brace unbraced non-ASCII scripts (`_é` -> `_{é}`)
    s = re.sub(r"([_^])([^\x00-\x7f])", r"\1{\2}", s)
    # Keep \lt and \gt intact (HTML-safe and built into KaTeX 0.16)
    # Normalize \kern{...} inside math if any
    s = re.sub(r"\\kern\{([^}]*)\}", r"\\mkern\1", s)
    # Collapse blank lines so CommonMark never breaks $$ blocks
    s = re.sub(r"\n[ \t]*\n+", "\n", s)
    return s.strip()


def strip_command_arg(s: str, cmd: str, has_opt: bool = False) -> str:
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
        if has_opt and j < n and s[j] == "[":
            opt = read_balanced(s, j, "[", "]")
            if opt is not None:
                j = opt[1]
                while j < n and s[j].isspace():
                    j += 1
        if j < n and s[j] == "{":
            bal = read_balanced(s, j, "{", "}")
            if bal is not None:
                i = bal[1]
                continue
        i = after
    return "".join(out)


def find_matching_end(text: str, start_after_begin: int, env: str) -> tuple[int, int] | None:
    """Find matching \\end{env} accounting for nested \\begin{env}."""
    depth = 1
    pos = start_after_begin
    pat = re.compile(rf"\\(begin|end)\{{{re.escape(env)}\}}")
    while depth > 0:
        m = pat.search(text, pos)
        if not m:
            return None
        if m.group(1) == "begin":
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return m.start(), m.end()
        pos = m.end()
    return None


def lower_lists(text: str, ctx: ConvertCtx, depth: int = 0) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    pat = re.compile(r"\\begin\{(itemize|enumerate)\}(?:\[[^\]]*\])?")
    while i < n:
        m = pat.search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i : m.start()])
        env = m.group(1)
        end_pair = find_matching_end(text, m.end(), env)
        if end_pair is None:
            out.append(text[m.start() : m.end()])
            i = m.end()
            continue
        body_start = m.end()
        body = text[body_start : end_pair[0]]
        # Recursively lower nested lists inside body first
        body = lower_lists(body, ctx, depth + 1)
        # Split on top-level \item
        items: list[tuple[str, str]] = []
        item_re = re.compile(r"\\item(?:\[([^\]]*)\])?(?![A-Za-z])")
        matches = list(item_re.finditer(body))
        for idx, im in enumerate(matches):
            lbl = (im.group(1) or "").strip()
            end_it = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
            items.append((lbl, body[im.end() : end_it].strip()))
        indent = "  " * depth
        lines = []
        for idx, (lbl, it_raw) in enumerate(items, start=1):
            bullet = f"{idx}." if env == "enumerate" else "-"
            it_md = convert_mixed(it_raw, ctx).strip()
            if lbl:
                lbl_md = convert_mixed(lbl, ctx).strip()
                it_md = f"**{lbl_md}** {it_md}" if it_md else f"**{lbl_md}**"
            it_lines = it_md.splitlines() or [""]
            lines.append(f"{indent}{bullet} {it_lines[0]}")
            for sub in it_lines[1:]:
                if sub.strip():
                    lines.append(f"{indent}  {sub}")
                else:
                    lines.append("")
        out.append("\n\n" + "\n".join(lines) + "\n\n")
        i = end_pair[1]
    return "".join(out)


def parse_kv_opt(opt: str) -> dict[str, str]:
    res: dict[str, str] = {}
    for part in opt.split(","):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            res[k.strip()] = v.strip()
    return res


def lower_structural_blocks(text: str, ctx: ConvertCtx) -> str:
    """Lower figuregallery, modeltabs, figure, center, blockquote, ytableau, ytableaushort,
    tabular, standalone array, subsubsection, and inline example/remark/proof environments.
    """
    # Strip cssvars and metakeywords / metatitle / metadescription / specialblock
    for env_drop in ("cssvars",):
        text = re.sub(rf"\\begin\{{{env_drop}\}}[\s\S]*?\\end\{{{env_drop}\}}", "", text)

    # \subsubsection[lbl]{title} -> ### title
    def repl_subsub(m: re.Match[str]) -> str:
        t_raw = m.group(2).strip()
        t_md = clean_title_tex(t_raw)
        return f"\n\n### {t_md}\n\n"

    text = re.sub(r"\\subsubsection(?:\[([^\]]*)\])?\{((?:[^{}]|\{[^{}]*\})*)\}", repl_subsub, text)

    # \begin{modeltabs}[...] ... \end{modeltabs}
    def repl_modeltabs(m: re.Match[str]) -> str:
        body = m.group(1)
        out_parts = []
        pos = 0
        while True:
            mt = re.search(r"\\modeltab\s*\{", body[pos:])
            if not mt:
                break
            b1 = read_balanced(body, pos + mt.end() - 1, "{", "}")
            if not b1:
                break
            tab_lbl, j = b1
            while j < len(body) and body[j].isspace():
                j += 1
            b2 = read_balanced(body, j, "{", "}")
            if not b2:
                break
            tab_body, pos = b2
            tab_md = lower_structural_blocks(tab_body, ctx)
            tab_md = convert_mixed(tab_md, ctx).strip()
            out_parts.append(f"#### {clean_title_tex(tab_lbl)}\n\n{tab_md}")
        return "\n\n" + "\n\n".join(out_parts) + "\n\n"

    while r"\begin{modeltabs}" in text:
        idx = text.find(r"\begin{modeltabs}")
        end_p = find_matching_end(text, idx + len(r"\begin{modeltabs}"), "modeltabs")
        if not end_p:
            break
        start_b = idx + len(r"\begin{modeltabs}")
        if start_b < len(text) and text[start_b] == "[":
            opt = read_balanced(text, start_b, "[", "]")
            if opt:
                start_b = opt[1]
        rep = repl_modeltabs(re.match(r"([\s\S]*)", text[start_b : end_p[0]]))
        text = text[:idx] + rep + text[end_p[1] :]

    # \begin{figuregallery}[...] ... \end{figuregallery}
    while r"\begin{figuregallery}" in text:
        idx = text.find(r"\begin{figuregallery}")
        end_p = find_matching_end(text, idx + len(r"\begin{figuregallery}"), "figuregallery")
        if not end_p:
            break
        start_b = idx + len(r"\begin{figuregallery}")
        if start_b < len(text) and text[start_b] == "[":
            opt = read_balanced(text, start_b, "[", "]")
            if opt:
                start_b = opt[1]
        body = text[start_b : end_p[0]]
        slides = []
        pos = 0
        while True:
            mg = re.search(r"\\galleryitem\s*\{", body[pos:])
            if not mg:
                break
            b1 = read_balanced(body, pos + mg.end() - 1, "{", "}")
            if not b1:
                break
            cap, j = b1
            while j < len(body) and body[j].isspace():
                j += 1
            b2 = read_balanced(body, j, "{", "}")
            if not b2:
                break
            content, pos = b2
            cap_md = convert_mixed(cap.strip(), ctx).strip()
            cnt_md = convert_mixed(lower_structural_blocks(content, ctx), ctx).strip()
            if cap_md:
                slides.append(f"**{cap_md}**\n\n{cnt_md}")
            else:
                slides.append(cnt_md)
        text = text[:idx] + "\n\n" + "\n\n".join(slides) + "\n\n" + text[end_p[1] :]

    # Unwrap \begin{figure}, \begin{center}
    text = re.sub(r"\\(?:begin|end)\{(?:figure|center)\}", "\n\n", text)

    # \begin{blockquote} ... \end{blockquote}
    while r"\begin{blockquote}" in text:
        idx = text.find(r"\begin{blockquote}")
        end_p = find_matching_end(text, idx + len(r"\begin{blockquote}"), "blockquote")
        if not end_p:
            break
        inner = text[idx + len(r"\begin{blockquote}") : end_p[0]].strip()
        inner_md = convert_mixed(lower_structural_blocks(inner, ctx), ctx).strip()
        quoted = "\n".join(f"> {ln}" if ln.strip() else ">" for ln in inner_md.splitlines())
        text = text[:idx] + f"\n\n{quoted}\n\n" + text[end_p[1] :]

    # \begin{ytableau} ... \end{ytableau}
    def repl_ytab(m: re.Match[str]) -> str:
        body = m.group(1)
        rows = [split_top_level(r.rstrip(), "&") for r in split_top_level(body, "\\\\") if r.strip()]
        return render_ytableau_katex(rows, inline=False)

    text = re.sub(r"\\begin\{ytableau\}([\s\S]*?)\\end\{ytableau\}", repl_ytab, text)

    # \ytableaushort{...}
    out_y: list[str] = []
    pos = 0
    while pos < len(text):
        idx = text.find(r"\ytableaushort", pos)
        if idx == -1:
            out_y.append(text[pos:])
            break
        after = idx + len(r"\ytableaushort")
        if after < len(text) and text[after].isalpha():
            out_y.append(text[pos:after])
            pos = after
            continue
        out_y.append(text[pos:idx])
        j = after
        while j < len(text) and text[j].isspace():
            j += 1
        bal = read_balanced(text, j, "{", "}") if j < len(text) and text[j] == "{" else None
        if bal is None:
            out_y.append(text[idx:after])
            pos = after
            continue
        raw_arg, pos = bal
        rows = [split_yshort_row(r) for r in split_top_level_commas(raw_arg.strip()) if r.strip()]
        # Standalone line => block display, else inline
        line_start = text.rfind("\n", 0, idx) + 1
        line_end = text.find("\n", pos)
        if line_end == -1:
            line_end = len(text)
        is_standalone = (text[line_start:idx].strip() == "" and text[pos:line_end].strip() == "")
        out_y.append(render_ytableau_katex(rows, inline=not is_standalone))
    text = "".join(out_y)

    # \begin{tabular}[opt]{spec} ... \end{tabular} -> Markdown table
    out_t: list[str] = []
    pos = 0
    while pos < len(text):
        idx = text.find(r"\begin{tabular}", pos)
        if idx == -1:
            out_t.append(text[pos:])
            break
        end_p = find_matching_end(text, idx + len(r"\begin{tabular}"), "tabular")
        if not end_p:
            out_t.append(text[pos:])
            break
        out_t.append(text[pos:idx])
        j = idx + len(r"\begin{tabular}")
        while j < len(text) and text[j].isspace():
            j += 1
        if j < len(text) and text[j] == "[":
            opt = read_balanced(text, j, "[", "]")
            if opt:
                j = opt[1]
        while j < len(text) and text[j].isspace():
            j += 1
        spec_bal = read_balanced(text, j, "{", "}") if j < len(text) and text[j] == "{" else None
        if spec_bal:
            j = spec_bal[1]
        body = text[j : end_p[0]]
        out_t.append(render_tabular_markdown(body, ctx, is_math_array=False))
        pos = end_p[1]
    text = "".join(out_t)

    # Standalone \begin{array}{spec} outside math:
    # - with booktabs rules -> Markdown pipe table
    # - without booktabs rules -> wrap in display math $$...$$
    # Walk while skipping existing math spans ($...$, $$...$$, \[...\], equation/align/gather/multline).
    out_a: list[str] = []
    pos = 0
    n_txt = len(text)
    math_env_re = re.compile(r"\\begin\{(equation|align|aligned|eqnarray|gather|gathered|multline)(\*?)\}")
    while pos < n_txt:
        # Skip existing display math environments
        if text[pos] == "\\" and text.startswith(r"\begin{", pos):
            mm = math_env_re.match(text, pos)
            if mm:
                full_m = mm.group(1) + mm.group(2)
                ep = find_matching_end(text, mm.end(), full_m)
                if ep:
                    out_a.append(text[pos : ep[1]])
                    pos = ep[1]
                    continue
        if text.startswith(r"\[", pos):
            ei = text.find(r"\]", pos + 2)
            if ei != -1:
                out_a.append(text[pos : ei + 2])
                pos = ei + 2
                continue
        if text.startswith("$$", pos):
            ei = text.find("$$", pos + 2)
            if ei != -1:
                out_a.append(text[pos : ei + 2])
                pos = ei + 2
                continue
        if text[pos] == "$" and (pos == 0 or text[pos - 1] != "\\"):
            j = pos + 1
            while j < n_txt:
                if text[j] == "\\" and j + 1 < n_txt:
                    j += 2
                    continue
                if text[j] == "$":
                    break
                j += 1
            if j < n_txt:
                out_a.append(text[pos : j + 1])
                pos = j + 1
                continue
        if text.startswith(r"\begin{array}", pos):
            end_p = find_matching_end(text, pos + len(r"\begin{array}"), "array")
            if end_p:
                raw_arr = text[pos : end_p[1]]
                if any(tok in raw_arr for tok in (r"\toprule", r"\midrule", r"\bottomrule")):
                    j = pos + len(r"\begin{array}")
                    while j < n_txt and text[j].isspace():
                        j += 1
                    spec_bal = read_balanced(text, j, "{", "}") if j < n_txt and text[j] == "{" else None
                    if spec_bal:
                        j = spec_bal[1]
                    body = text[j : end_p[0]]
                    out_a.append(render_tabular_markdown(body, ctx, is_math_array=True))
                else:
                    inner_arr = re.sub(r"\n[ \t]*\n+", "\n", raw_arr).strip()
                    out_a.append(f"\n\n$$\n{inner_arr}\n$$\n\n")
                pos = end_p[1]
                continue
        out_a.append(text[pos])
        pos += 1
    text = "".join(out_a)

    # Lower inline example/remark/proof AND any nested theorem-like envs left inside examples/remarks
    inline_envs = ("example", "remark", "proof") + EXTRACTED_ENVS
    inline_env_re = re.compile(r"\\begin\{(" + "|".join(inline_envs) + r")(\*?)\}")
    out_e: list[str] = []
    pos = 0
    while pos < len(text):
        m = inline_env_re.search(text, pos)
        if not m:
            out_e.append(text[pos:])
            break
        env = m.group(1)
        star = m.group(2)
        full_env = env + star
        end_p = find_matching_end(text, m.end(), full_env)
        if not end_p:
            out_e.append(text[pos : m.end()])
            pos = m.end()
            continue
        out_e.append(text[pos : m.start()])
        j = m.end()
        opt_title = ""
        ws_m = re.match(r"\s*", text[j:])
        j_opt = j + (ws_m.end() if ws_m else 0)
        if j_opt < end_p[0] and text[j_opt] == "[":
            bal = read_balanced(text, j_opt, "[", "]")
            if bal is not None:
                opt_title = bal[0].strip()
                j = bal[1]
        body = text[j : end_p[0]].strip()
        body_md = convert_mixed(lower_structural_blocks(body, ctx), ctx).strip()
        label_word = env.capitalize()
        opt_md = convert_mixed(opt_title, ctx).strip().rstrip(".") if opt_title else ""
        if env == "proof":
            head = f"*Proof ({opt_md}).*" if opt_md else "*Proof.*"
        else:
            head = f"**{label_word} ({opt_md}).**" if opt_md else f"**{label_word}.**"
        out_e.append(f"\n\n{head} {body_md}\n\n" if body_md else f"\n\n{head}\n\n")
        pos = end_p[1]
    text = "".join(out_e)

    # Lower itemize / enumerate lists
    text = lower_lists(text, ctx)
    return text


def lower_prose(seg: str, ctx: ConvertCtx, in_table: bool = False) -> str:
    """Lower prose-only TeX commands (balanced braces) without touching math."""
    out: list[str] = []
    i = 0
    n = len(seg)
    while i < n:
        ch = seg[i]
        if ch == "\\":
            # \hyperref[label]{text}
            if seg.startswith(r"\hyperref", i) and (i + 9 >= n or not seg[i + 9].isalpha()):
                j = i + 9
                while j < n and seg[j].isspace():
                    j += 1
                if j < n and seg[j] == "[":
                    lbl_b = read_balanced(seg, j, "[", "]")
                    if lbl_b is not None:
                        lbl, j = lbl_b
                        while j < n and seg[j].isspace():
                            j += 1
                        if j < n and seg[j] == "{":
                            txt_b = read_balanced(seg, j, "{", "}")
                            if txt_b is not None:
                                anchor_raw, i = txt_b
                                anchor_md = convert_mixed(anchor_raw, ctx, in_table=in_table).strip()
                                out.append(ctx.make_link(lbl, anchor_md, in_table=in_table))
                                continue

            # \cite[opt]{keys}
            if seg.startswith(r"\cite", i) and (i + 5 >= n or not seg[i + 5].isalpha()):
                j = i + 5
                while j < n and seg[j].isspace():
                    j += 1
                opts = []
                while j < n and seg[j] == "[":
                    ob = read_balanced(seg, j, "[", "]")
                    if ob is None:
                        break
                    opts.append(convert_mixed(ob[0].strip(), ctx, in_table=in_table).strip())
                    j = ob[1]
                    while j < n and seg[j].isspace():
                        j += 1
                if j < n and seg[j] == "{":
                    kb = read_balanced(seg, j, "{", "}")
                    if kb is not None:
                        keys_raw, i = kb
                        keys = [k.strip() for k in keys_raw.split(",") if k.strip()]
                        for k in keys:
                            ctx.add_cite(k)
                        opt_txt = ", ".join(o for o in opts if o)
                        if keys:
                            inner = ", ".join(keys) + (f", {opt_txt}" if opt_txt else "")
                            out.append(f"[{inner}]")
                        continue

            # \name[short]{Full} or \name{Full}
            if seg.startswith(r"\name", i) and (i + 5 >= n or not seg[i + 5].isalpha()):
                j = i + 5
                while j < n and seg[j].isspace():
                    j += 1
                if j < n and seg[j] == "[":
                    ob = read_balanced(seg, j, "[", "]")
                    if ob is not None:
                        j = ob[1]
                        while j < n and seg[j].isspace():
                            j += 1
                if j < n and seg[j] == "{":
                    nb = read_balanced(seg, j, "{", "}")
                    if nb is not None:
                        full, i = nb
                        out.append(clean_title_tex(full))
                        continue

            # \svgimg[opt]{path}{alt}
            if seg.startswith(r"\svgimg", i) and (i + 7 >= n or not seg[i + 7].isalpha()):
                j = i + 7
                while j < n and seg[j].isspace():
                    j += 1
                if j < n and seg[j] == "[":
                    ob = read_balanced(seg, j, "[", "]")
                    if ob is not None:
                        j = ob[1]
                        while j < n and seg[j].isspace():
                            j += 1
                pb = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if pb is not None:
                    path_s, j = pb
                    while j < n and seg[j].isspace():
                        j += 1
                    ab = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                    if ab is not None:
                        alt_raw, i = ab
                        alt = clean_title_tex(re.sub(r"\s+", " ", alt_raw)).strip()
                        p_clean = path_s.strip().lstrip("/")
                        url = f"{BASE_URL}/{p_clean}".replace("(", "%28").replace(")", "%29")
                        fname = p_clean.rsplit("/", 1)[-1]
                        if alt and len(alt) <= 120:
                            out.append(f"*(Figure: [{alt}]({url}))*")
                        elif alt:
                            out.append(f"*(Figure [{fname}]({url}): {alt})*")
                        else:
                            out.append(f"*(Figure: [{fname}]({url}))*")
                        continue

            # \filelink{path}{label}
            if seg.startswith(r"\filelink", i) and (i + 9 >= n or not seg[i + 9].isalpha()):
                j = i + 9
                while j < n and seg[j].isspace():
                    j += 1
                pb = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if pb is not None:
                    path_s, j = pb
                    while j < n and seg[j].isspace():
                        j += 1
                    lb = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                    if lb is not None:
                        lbl_raw, i = lb
                        p_clean = path_s.strip().lstrip("/")
                        url = f"{BASE_URL}/{p_clean}".replace("(", "%28").replace(")", "%29")
                        lbl = re.sub(r"\s+", " ", convert_mixed(lbl_raw, ctx, in_table=in_table)).strip()
                        out.append(f"[{lbl or p_clean}]({url})")
                        continue

            # \href{url}{text}
            if seg.startswith(r"\href", i) and (i + 5 >= n or not seg[i + 5].isalpha()):
                j = i + 5
                while j < n and seg[j].isspace():
                    j += 1
                ub = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if ub is not None:
                    url_raw, j = ub
                    while j < n and seg[j].isspace():
                        j += 1
                    tb = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                    if tb is not None:
                        lbl_raw, i = tb
                        u_clean = url_raw.strip().replace(r"\_", "_").replace(r"\%", "%").replace(r"\#", "#").replace("(", "%28").replace(")", "%29")
                        lbl = convert_mixed(lbl_raw, ctx, in_table=in_table).strip()
                        out.append(f"[{lbl or u_clean}]({u_clean})")
                        continue

            # \oeis{Axxxxxx}
            if seg.startswith(r"\oeis", i) and (i + 5 >= n or not seg[i + 5].isalpha()):
                j = i + 5
                while j < n and seg[j].isspace():
                    j += 1
                ob = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if ob is not None:
                    oid, i = ob
                    oid = oid.strip()
                    out.append(f"[{oid}](https://oeis.org/{oid})")
                    continue

            # \topiccard{label}{title}{description}
            if seg.startswith(r"\topiccard", i) and (i + 10 >= n or not seg[i + 10].isalpha()):
                j = i + 10
                while j < n and seg[j].isspace():
                    j += 1
                b1 = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if b1 is not None:
                    cid, j = b1
                    while j < n and seg[j].isspace():
                        j += 1
                    b2 = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                    if b2 is not None:
                        ctitle, j = b2
                        while j < n and seg[j].isspace():
                            j += 1
                        b3 = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                        if b3 is not None:
                            cdesc, i = b3
                            t_clean = clean_title_tex(ctitle)
                            d_clean = convert_mixed(cdesc.strip(), ctx, in_table=in_table).strip()
                            lnk = ctx.make_link(cid.strip(), t_clean, in_table=in_table)
                            out.append(f"- {lnk}: {d_clean}" if d_clean else f"- {lnk}")
                            continue

            # \url{...}
            if seg.startswith(r"\url", i) and (i + 4 >= n or not seg[i + 4].isalpha()):
                j = i + 4
                while j < n and seg[j].isspace():
                    j += 1
                ub = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if ub is not None:
                    u, i = ub
                    u = u.strip()
                    out.append(u)
                    continue

            # \footnote{...}
            if seg.startswith(r"\footnote", i) and (i + 9 >= n or not seg[i + 9].isalpha()):
                j = i + 9
                while j < n and seg[j].isspace():
                    j += 1
                fb = read_balanced(seg, j, "{", "}") if j < n and seg[j] == "{" else None
                if fb is not None:
                    fn_raw, i = fb
                    fn_md = convert_mixed(fn_raw, ctx, in_table=False).strip()
                    fn_idx = len(ctx.footnotes) + 1
                    ctx.footnotes.append(fn_md)
                    out.append(f"[^{fn_idx}]")
                    continue

            # Drop \label{...}, \todo{...}, \icon{...}, \metakeywords{...}, \specialblock{...}
            for drop_cmd in ("label", "todo", "icon", "metakeywords", "specialblock"):
                if seg.startswith("\\" + drop_cmd, i):
                    after = i + len(drop_cmd) + 1
                    if after >= n or not seg[after].isalpha():
                        j = after
                        while j < n and seg[j].isspace():
                            j += 1
                        if j < n and seg[j] == "{":
                            db = read_balanced(seg, j, "{", "}")
                            if db is not None:
                                i = db[1]
                                if drop_cmd == "label":
                                    # Avoid leaving a stray space/newline between a term and trailing punctuation
                                    # when `\label{...}` sat immediately before `:`, `;`, `,`, `.`, `)`, `?`, `!`.
                                    if i < n and seg[i] in ":;,.?!)":
                                        while out and out[-1] and out[-1][-1] in " \t\n":
                                            trimmed = out[-1].rstrip(" \t\n")
                                            if trimmed:
                                                out[-1] = trimmed
                                                break
                                            out.pop()
                                    elif out and out[-1].endswith("\n"):
                                        # Avoid `\n with shape` when `\label{...} with shape` started a line
                                        while i < n and seg[i] in " \t":
                                            i += 1
                                break
            else:
                # 1-arg formatting commands
                m_fmt = re.match(r"\\(defin|emph|textit|textbf|texttt|text|textrm|enquote|textsc|textsf|underline|mbox)\b\s*\{", seg[i:])
                if m_fmt:
                    cmd = m_fmt.group(1)
                    brace_pos = i + m_fmt.end() - 1
                    fb = read_balanced(seg, brace_pos, "{", "}")
                    if fb is not None:
                        inner_raw, i = fb
                        if cmd == "texttt":
                            out.append(f"`{inner_raw.strip()}`")
                        else:
                            inner_md = convert_mixed(inner_raw, ctx, in_table=in_table)
                            if cmd in ("defin", "textbf"):
                                out.append(f"**{inner_md.strip()}**" if inner_md.strip() else "")
                            elif cmd in ("emph", "textit"):
                                out.append(f"*{inner_md.strip()}*" if inner_md.strip() else "")
                            elif cmd == "enquote":
                                out.append(f'"{inner_md.strip()}"')
                            else:
                                out.append(inner_md)
                        continue

                # \ref{...} / \eqref{...} fallback
                m_ref = re.match(r"\\(eq)?ref\{([^}]*)\}", seg[i:])
                if m_ref:
                    lbl = m_ref.group(2).strip()
                    i += m_ref.end()
                    out.append(ctx.make_link(lbl, "", in_table=in_table))
                    continue

                # Spacing / layout tokens
                m_sp = re.match(r"\\(?:noindent|medskip|smallskip|bigskip|hfill|newline|linebreak|break|relax|centering|quad|qquad)\b", seg[i:])
                if m_sp:
                    if m_sp.group(0) in (r"\newline", r"\linebreak"):
                        out.append("\n\n")
                    elif m_sp.group(0) in (r"\bigskip", r"\medskip", r"\smallskip"):
                        out.append("\n\n")
                    elif m_sp.group(0) in (r"\quad", r"\qquad"):
                        out.append(" ")
                    i += m_sp.end()
                    continue

                if seg[i : i + 2] == r"\&":
                    out.append("&")
                    i += 2
                    continue
                if seg[i : i + 2] == r"\%":
                    out.append("%")
                    i += 2
                    continue
                if seg[i : i + 2] == r"\#":
                    out.append("#")
                    i += 2
                    continue
                if seg[i : i + 2] == r"\_":
                    out.append("_")
                    i += 2
                    continue
                if seg[i : i + 2] == r"\$":
                    out.append(r"\$")
                    i += 2
                    continue
                if seg[i : i + 2] in (r"\ ", r"\,", r"\;", r"\:"):
                    out.append(" ")
                    i += 2
                    continue
                if seg.startswith(r"\LaTeX", i) and (i + 6 >= n or not seg[i + 6].isalpha()):
                    j = i + 6
                    if seg.startswith("{}", j):
                        j += 2
                    out.append("LaTeX")
                    i = j
                    continue
                if seg.startswith(r"\S", i) and (i + 2 >= n or not seg[i + 2].isalpha()):
                    out.append("§")
                    i += 2
                    continue
                if seg[i : i + 2] == r"\\":
                    out.append("\n")
                    i += 2
                    continue

                # Old-style {\it ...} handled below; pass through anything else
                out.append(ch)
                i += 1
                continue
            continue

        # Grouping braces wrapping \cite{...} (including compound `{\cite{...} and \cite{...}}`)
        if ch == "{":
            bal_grp = read_balanced(seg, i, "{", "}")
            if bal_grp is not None and r"\cite" in bal_grp[0]:
                if not re.match(r"\{\\(?:it|bf|em|sl|rm|sc|tt)\b", seg[i:]):
                    out.append(convert_mixed(bal_grp[0], ctx, in_table=in_table))
                    i = bal_grp[1]
                    continue
            m_old = re.match(r"\{\\(it|bf|em|sl|rm|sc|tt)\b\s*", seg[i:])
            if m_old:
                bal = read_balanced(seg, i, "{", "}")
                if bal is not None:
                    inner_raw = seg[i + m_old.end() : bal[1] - 1]
                    inner_md = convert_mixed(inner_raw, ctx, in_table=in_table).strip()
                    cmd = m_old.group(1)
                    if cmd in ("it", "em", "sl"):
                        out.append(f"*{inner_md}*" if inner_md else "")
                    elif cmd == "bf":
                        out.append(f"**{inner_md}**" if inner_md else "")
                    elif cmd == "tt":
                        out.append(f"`{inner_md}`" if inner_md else "")
                    else:
                        out.append(inner_md)
                    i = bal[1]
                    continue

        out.append(ch)
        i += 1

    s = "".join(out)
    s = decode_tex_accents(s)
    s = s.replace("``", '"').replace("''", '"').replace("~", " ")
    # Convert TeX --- and -- in prose (outside code/math) to Unicode em/en dashes cleanly
    # Avoid touching Markdown horizontal rules or table separator lines (`---`).
    s = re.sub(r"(?<=\w)---(?=\w)", "—", s)
    s = re.sub(r"(?<=[A-Za-z0-9)])--(?=[A-Za-z0-9(])", "–", s)
    # Clean residual empty \text{} or double spaces
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s


DISPLAY_ENV_RE = re.compile(r"\\begin\{(equation|align|eqnarray|gather|multline)(\*?)\}")


def convert_mixed(src: str, ctx: ConvertCtx, in_table: bool = False) -> str:
    """Mode-aware splitter: routes prose chunks through `lower_prose`, keeps math intact."""
    out: list[str] = []
    prose_buf: list[str] = []
    i = 0
    n = len(src)

    def flush() -> None:
        if prose_buf:
            chunk = "".join(prose_buf)
            prose_buf.clear()
            out.append(lower_prose(chunk, ctx, in_table=in_table))

    while i < n:
        # Leave code sentinels untouched
        if src[i] == "\x00":
            m_tok = re.match(r"\x00CODE\d+\x00", src[i:])
            if m_tok:
                flush()
                out.append(m_tok.group(0))
                i += m_tok.end()
                continue

        # Escaped dollar \$ stays in prose
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "$":
            prose_buf.append(r"\$")
            i += 2
            continue

        # Display math environments
        if src[i] == "\\" and src.startswith(r"\begin{", i):
            m_env = DISPLAY_ENV_RE.match(src, i)
            if m_env:
                base = m_env.group(1)
                full = base + m_env.group(2)
                end_p = find_matching_end(src, m_env.end(), full)
                if end_p is not None:
                    flush()
                    inner = sanitize_math_inner(src[m_env.end() : end_p[0]], ctx)
                    if base == "equation":
                        inner = re.sub(r"\\begin\{split\}", r"\\begin{aligned}", inner)
                        inner = re.sub(r"\\end\{split\}", r"\\end{aligned}", inner)
                        out.append(f"\n\n$$\n{inner}\n$$\n\n")
                    elif base in ("align", "eqnarray"):
                        out.append(f"\n\n$$\n\\begin{{align*}}\n{inner}\n\\end{{align*}}\n$$\n\n")
                    elif base == "gather":
                        out.append(f"\n\n$$\n\\begin{{gathered}}\n{inner}\n\\end{{gathered}}\n$$\n\n")
                    else:
                        out.append(f"\n\n$$\n\\begin{{aligned}}\n{inner}\n\\end{{aligned}}\n$$\n\n")
                    i = end_p[1]
                    continue

        # \[ ... \] display math
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "[":
            end_idx = src.find(r"\]", i + 2)
            if end_idx != -1:
                flush()
                inner = sanitize_math_inner(src[i + 2 : end_idx], ctx)
                out.append(f"\n\n$$\n{inner}\n$$\n\n")
                i = end_idx + 2
                continue

        # \( ... \) inline math
        if src[i] == "\\" and i + 1 < n and src[i + 1] == "(":
            end_idx = src.find(r"\)", i + 2)
            if end_idx != -1:
                flush()
                inner = sanitize_math_inner(src[i + 2 : end_idx], ctx)
                out.append(f"${inner}$")
                i = end_idx + 2
                continue

        # $$ ... $$ display math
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
                flush()
                inner = sanitize_math_inner(src[i + 2 : found], ctx)
                out.append(f"\n\n$$\n{inner}\n$$\n\n")
                i = found + 2
                continue

        # $ ... $ inline math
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
                flush()
                raw_inner = src[i + 1 : found]
                lead = " " if raw_inner[:1].isspace() else ""
                trail = " " if raw_inner[-1:].isspace() else ""
                inner = sanitize_math_inner(raw_inner, ctx)
                if inner:
                    out.append(f"{lead}${inner}${trail}")
                else:
                    out.append(lead or trail)
                i = found + 1
                continue
            # Unmatched lone $: escape so lint stays balanced
            prose_buf.append(r"\$")
            i += 1
            continue

        # Balanced prose wrappers that can contain nested $...$ must be handled BEFORE splitting math
        if src[i] == "{" and r"\cite" in src[i : min(n, i + 260)]:
            if not re.match(r"\{\\(?:it|bf|em|sl|rm|sc|tt)\b", src[i:]):
                bal_c = read_balanced(src, i, "{", "}")
                if bal_c is not None and r"\cite" in bal_c[0] and "$" not in bal_c[0]:
                    # Only unwrap pure citation-grouping braces (not arbitrary TeX blocks)
                    stripped_c = re.sub(r"\\cite(?:\[[^\]]*\])*\{[^}]*\}|\band\b|\bsee\b|[.,;\s]", "", bal_c[0], flags=re.I)
                    if not stripped_c:
                        flush()
                        out.append(lower_prose(bal_c[0], ctx, in_table=in_table))
                        i = bal_c[1]
                        continue
        if src[i] == "\\":
            m_wrap = re.match(r"\\(footnote|defin|emph|textit|textbf|texttt|text|textrm|enquote|href|filelink|svgimg|topiccard|name|hyperref|cite|todo)\b", src[i:])
            if m_wrap:
                cmd = m_wrap.group(1)
                # Verify there is an argument right after optional whitespace/opt-brackets
                j = i + m_wrap.end()
                while j < n and src[j].isspace():
                    j += 1
                if cmd in ("name", "svgimg", "hyperref", "cite"):
                    while j < n and src[j] == "[":
                        ob = read_balanced(src, j, "[", "]")
                        if ob is None:
                            break
                        j = ob[1]
                        while j < n and src[j].isspace():
                            j += 1
                if j < n and src[j] == "{":
                    b1 = read_balanced(src, j, "{", "}")
                    if b1 is not None:
                        end_pos = b1[1]
                        if cmd in ("href", "filelink", "svgimg", "topiccard"):
                            j2 = end_pos
                            while j2 < n and src[j2].isspace():
                                j2 += 1
                            if j2 < n and src[j2] == "{":
                                b2 = read_balanced(src, j2, "{", "}")
                                if b2 is not None:
                                    end_pos = b2[1]
                                    if cmd == "topiccard":
                                        j3 = end_pos
                                        while j3 < n and src[j3].isspace():
                                            j3 += 1
                                        if j3 < n and src[j3] == "{":
                                            b3 = read_balanced(src, j3, "{", "}")
                                            if b3 is not None:
                                                end_pos = b3[1]
                        flush()
                        out.append(lower_prose(src[i:end_pos], ctx, in_table=in_table))
                        i = end_pos
                        continue

        if src[i] == "{":
            m_old = re.match(r"\{\\(it|bf|em|sl|rm|sc|tt)\b\s*", src[i:])
            if m_old:
                bal = read_balanced(src, i, "{", "}")
                if bal is not None:
                    flush()
                    out.append(lower_prose(src[i : bal[1]], ctx, in_table=in_table))
                    i = bal[1]
                    continue

        prose_buf.append(src[i])
        i += 1

    flush()
    return "".join(out)


def clean_title_tex(s: str) -> str:
    s = decode_tex_accents(s)
    s = strip_command_arg(s, "todo")
    # Convert \(...\) inline math delimiters to $...$
    s = re.sub(r"\\\(([\s\S]*?)\\\)", lambda m: f"${m.group(1).strip()}$", s)
    # Strip braces wrapping \cite{...} in theorem optional titles (e.g. `{[Key]}`)
    s = re.sub(r"\{\s*(\\cite(?:\[[^\]]*\])*\{[^}]*\})\s*\}", r"\1", s)
    def repl_cite_title(m: re.Match[str]) -> str:
        opt = (m.group(1) or "").strip("[]").strip()
        keys = ", ".join(k.strip() for k in m.group(2).split(",") if k.strip())
        return f"[{keys}, {opt}]" if opt else f"[{keys}]"

    s = re.sub(r"\\cite(\[[^\]]*\])*\{([^}]*)\}", repl_cite_title, s)
    s = re.sub(r"\\hyperref\[[^\]]*\]\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\name(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\emph\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\textit\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\textbf\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\defin\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\enquote\{([^{}]*)\}", r'"\1"', s)
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = s.replace("~", " ").replace("``", '"').replace("''", '"').replace(r"\&", "&")
    # Convert -- and strip stray grouping braces outside $...$
    parts = re.split(r"(\$[^$]*\$)", s)
    for idx in range(0, len(parts), 2):
        p = parts[idx].replace("--", "–")
        p = p.replace("{", "").replace("}", "")
        parts[idx] = p
    s = "".join(parts)
    return sanitize_control_chars(re.sub(r"\s+", " ", s)).strip()


def finalize_markdown(raw: str, ctx: ConvertCtx) -> str:
    s = convert_mixed(lower_structural_blocks(raw, ctx), ctx)
    if ctx.footnotes:
        fn_lines = [f"[^{idx}]: {body}" for idx, body in enumerate(ctx.footnotes, start=1)]
        s = s.rstrip() + "\n\n" + "\n\n".join(fn_lines)
    # Restore code blocks
    for idx, (_, code_md) in enumerate(ctx.code_blocks):
        tok = f"\x00CODE{idx}\x00"
        if tok in s:
            s = s.replace(tok, code_md)
    # Strip stray leading indentation on standalone figure lines (e.g. ` *(Figure: ...)`)
    s = re.sub(r"(?m)^[ \t]+(\*\(Figure)", r"\1", s)
    # Clean stray blank lines and whitespace
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    # Remove any accidental residual \x00 tokens
    s = s.replace("\x00", "")
    return sanitize_control_chars(s).strip()


def format_bib_notes(ctx: ConvertCtx) -> str:
    if not ctx.cited_keys:
        return ""
    lines = ["## References", ""]
    for k in ctx.cited_keys:
        entry = ctx.bib_entries.get(k)
        if entry:
            lines.append(f"- **[{k}]** {entry}")
        else:
            lines.append(f"- **[{k}]** *(Citation key not present in upstream bibliography.bib.)*")
    return "\n".join(lines).strip()


# Upstream typos in polydata Symbol fields where a macro is not defined in assets/tex-init.js.
UPSTREAM_SYMBOL_TYPOS: dict[str, str] = {
    r"\LLTnc": r"\operatorname{LLT}^{\mathrm{nc}}",
    r"\stanleySymAffineInvolution": r"\widehat{\tilde{F}}",
    r"\whittaker": r"W",
}


def format_polydata_section(poly: dict, ctx: ConvertCtx) -> str:
    meta = poly["meta"]
    rels = poly["relations"]
    lines = ["| Field | Value |", "| --- | --- |"]
    for key in ("Name", "Symbol", "Space", "Basis", "Year", "Category", "Bib", "Keywords"):
        val = meta.get(key)
        if not val:
            continue
        if key == "Bib":
            keys = [k.strip() for k in val.split(",") if k.strip()]
            for k in keys:
                ctx.add_cite(k)
            disp = ", ".join(f"[{k}]" for k in keys)
        elif key == "Name":
            disp = clean_title_tex(val)
        elif key == "Symbol":
            disp = re.sub(r"\\\(([\s\S]*?)\\\)", lambda m: f"${m.group(1).strip()}$", val.strip())
            for bad_mac, repl_mac in UPSTREAM_SYMBOL_TYPOS.items():
                if bad_mac in disp:
                    disp = re.sub(re.escape(bad_mac) + r"(?![A-Za-z])", lambda _, r=repl_mac: r, disp)
        else:
            disp = clean_title_tex(val)
        lines.append(f"| {key} | {escape_md_table_cell(disp)} |")
    if rels:
        lines.append("")
        lines.append("| Relation | Family | Details |")
        lines.append("| --- | --- | --- |")
        for r in rels:
            tgt = r["target"]
            tgt_info = ctx.label_to_item.get(tgt)
            if tgt_info:
                _, tgt_id, tgt_title = tgt_info
                if tgt_id == ctx.item_id:
                    # Target lives inside this same entry (e.g., secondary polydata block); avoid self-link
                    pname = clean_title_tex(ctx.poly_map[tgt]["meta"].get("Name", tgt_title)) if tgt in ctx.poly_map else tgt_title
                    tgt_cell = pname
                else:
                    tgt_cell = f"{tgt_title} ([[@self/{tgt_id}]])" if tgt_title.lower() != tgt_id.lower() else f"[[@self/{tgt_id}]]"
                    ctx.refs_out.append((tgt_id, tgt_title))
            elif tgt in ctx.poly_map:
                pname = clean_title_tex(ctx.poly_map[tgt]["meta"].get("Name", tgt))
                tgt_cell = pname
            else:
                tgt_cell = tgt
            det_parts = []
            for k in r["refs"]:
                ctx.add_cite(k)
                det_parts.append(f"[{k}]")
            for ak, av in r["attrs"].items():
                if ak == "include" and av.lower() == "false":
                    continue
                av_clean = clean_title_tex(av)
                det_parts.append(f"{ak}={av_clean}")
            det_cell = escape_md_table_cell("; ".join(det_parts))
            lines.append(f"| {r['label']} | {escape_md_table_cell(tgt_cell)} | {det_cell} |")
    return "\n".join(lines).strip()


def split_entry_statement_body(md: str, limit: int = 3400) -> tuple[str, str]:
    if len(md) <= limit:
        return md, ""
    paras = md.split("\n\n")
    head: list[str] = []
    tail: list[str] = []
    acc = 0
    in_math = False
    in_fence = False
    for idx, p in enumerate(paras):
        ps = p.strip()
        prev_s = head[-1].strip() if head else ""
        # Never split right after a bold caption line (e.g. `**Tableau $3$ of $6$**`) or colon intro
        prev_is_caption = bool(prev_s and prev_s.startswith("**") and prev_s.endswith("**") and "\n" not in prev_s and len(prev_s) <= 120)
        prev_ends_colon = bool(prev_s and prev_s.endswith(":"))
        # Prefer breaking cleanly right before a ### / #### subheading once past 55% of budget
        is_subheading = bool(ps.startswith(("### ", "#### ")))
        # Never split right before a list continuation or referential/lowercase continuation
        looks_continuation = bool(
            ps.startswith(("- ", "* ", "and ", "where ", "with ", "which ", "whose ", "so ", "for ", "This ", "These ", "Here ", "Thus ", "Hence ", "Moreover,"))
            or re.match(r"^\d+\.\s", ps)
        )
        # Never leave a tiny orphan tail (<450 bytes) in proof_or_prose
        remaining_bytes = sum(len(x) + 2 for x in paras[idx:])
        if not tail:
            if not head or in_math or in_fence or prev_is_caption or prev_ends_colon:
                keep = True
            elif is_subheading and acc >= int(limit * 0.55):
                keep = False
            elif remaining_bytes < 450 and acc + remaining_bytes <= limit + 600:
                keep = True
            elif acc + len(p) <= limit:
                keep = True
            elif looks_continuation and acc <= limit + 1200:
                keep = True
            else:
                keep = False
        else:
            keep = False

        if keep:
            head.append(p)
            acc += len(p)
            if p.count("```") % 2 == 1:
                in_fence = not in_fence
            if not in_fence and p.count("$$") % 2 == 1:
                in_math = not in_math
        else:
            tail.append(p)
    return "\n\n".join(head).strip(), "\n\n".join(tail).strip()


@dataclass
class RawUnit:
    unit_id: str
    page_stem: str
    slug: str
    kind: str
    title: str
    locator: str
    raw_tex: str
    proof_tex: str = ""
    aliases: list[str] = field(default_factory=list)
    poly_blocks: list[dict] = field(default_factory=list)
    child_links: list[tuple[str, str]] = field(default_factory=list)
    is_page_overview: bool = False
    is_extracted_thm: bool = False
    extra_notes: str = ""
    extra_labels: list[str] = field(default_factory=list)
    parent_id: str = ""
    parent_title: str = ""


def extract_first_defin_term(raw_tex: str) -> str:
    m = re.search(r"\\defin\s*\{", raw_tex)
    if not m:
        return ""
    bal = read_balanced(raw_tex, m.end() - 1, "{", "}")
    if not bal:
        return ""
    term = clean_title_tex(bal[0]).strip(" .,;:")
    if not term or len(term) > 72 or "$$" in term:
        return ""
    if term[0].isascii() and term[0].islower():
        term = term[0].upper() + term[1:]
    return term


def extract_top_level_theorems(
    body: str,
    owner_id: str,
    owner_title: str,
    page_stem: str,
    chapter: str,
    locator_prefix: str,
    used_ids: set[str],
    used_ids_lower: set[str],
) -> tuple[str, list[RawUnit]]:
    """Replace top-level extracted theorem-like environments (and immediately following proofs)
    with crisp pointer placeholders, returning (updated_body, extracted_units).
    """
    env_pat = re.compile(r"\\begin\{(" + "|".join(EXTRACTED_ENVS) + r")(\*?)\}")
    out: list[str] = []
    extracted: list[RawUnit] = []
    pos = 0
    n = len(body)
    counters: dict[str, int] = {}

    while pos < n:
        # Skip over \begin{figure|example|example*|remark|remark*|figuregallery|modeltabs}
        m = env_pat.search(body, pos)
        if not m:
            out.append(body[pos:])
            break
        # Check whether m.start() is inside an enclosing non-extracted env
        prefix = body[: m.start()]
        inside_skip = False
        for skip_env in ("example", "example*", "remark", "remark*", "figure", "figuregallery", "modeltabs"):
            opens = len(re.findall(rf"\\begin\{{{re.escape(skip_env)}\}}", prefix))
            closes = len(re.findall(rf"\\end\{{{re.escape(skip_env)}\}}", prefix))
            if opens > closes:
                inside_skip = True
                break
        if inside_skip:
            out.append(body[pos : m.end()])
            pos = m.end()
            continue

        env = m.group(1)
        star = m.group(2)
        full_env = env + star
        end_p = find_matching_end(body, m.end(), full_env)
        if end_p is None:
            out.append(body[pos : m.end()])
            pos = m.end()
            continue

        out.append(body[pos : m.start()])
        j = m.end()
        ws_m = re.match(r"\s*", body[j:])
        j_opt = j + (ws_m.end() if ws_m else 0)
        opt_title = ""
        if j_opt < end_p[0] and body[j_opt] == "[":
            ob = read_balanced(body, j_opt, "[", "]")
            if ob is not None:
                opt_title = ob[0].strip()
                j = ob[1]
        stmt_raw = body[j : end_p[0]].strip()
        next_pos = end_p[1]

        # Attach immediately following \begin{proof} or \begin{proof*}
        proof_raw = ""
        m_pf = re.match(r"\s*\\begin\{(proof\*?)\}", body[next_pos:])
        if m_pf:
            pf_env = m_pf.group(1)
            pf_start = next_pos + m_pf.end()
            pf_end = find_matching_end(body, pf_start, pf_env)
            if pf_end is not None:
                pj = pf_start
                pws = re.match(r"\s*", body[pj:])
                pj_opt = pj + (pws.end() if pws else 0)
                pf_opt = ""
                if pj_opt < pf_end[0] and body[pj_opt] == "[":
                    pob = read_balanced(body, pj_opt, "[", "]")
                    if pob is not None:
                        pf_opt = pob[0].strip()
                        pj = pob[1]
                proof_raw = body[pj : pf_end[0]].strip()
                if pf_opt:
                    proof_raw = f"({pf_opt}) " + proof_raw
                next_pos = pf_end[1]

        # Determine stable item ID: prefer first explicit \label inside stmt_raw if unused (case-insensitively)
        lbl_m = re.search(r"\\label\{([^}]+)\}", stmt_raw)
        extra_labels = [lm.group(1).strip() for lm in re.finditer(r"\\label\{([^}]+)\}", stmt_raw + "\n" + proof_raw)]
        counters[env] = counters.get(env, 0) + 1
        cand_id = (
            lbl_m.group(1).strip()
            if (lbl_m and lbl_m.group(1).strip().lower() not in used_ids_lower)
            else f"{owner_id}-{env}-{counters[env]}"
        )
        uid = make_valid_id(cand_id, used_ids, used_ids_lower, fallback=f"{owner_id}-{env}")

        # Determine clean title (if opt_title contains \cite or is pure author-year, keep it in statement!)
        extra_note = ""
        opt_title_norm = re.sub(r"\{\s*(\\cite(?:\[[^\]]*\])*\{[^}]*\})\s*\}", r"\1", opt_title)
        is_pure_cite = bool(opt_title_norm and re.fullmatch(r"(?:see|proved in|from)?\s*\\cite(?:\[[^\]]*\])*\{[^}]*\}", opt_title_norm, re.I))
        opt_clean = clean_title_tex(opt_title_norm) if opt_title_norm else ""
        has_cite_bracket = bool(opt_clean and re.search(r"\[[A-Za-z][A-Za-z0-9]*\d{2,4}", opt_clean))
        is_author_year = bool(
            opt_clean
            and (
                re.fullmatch(r"[A-Za-zÀ-ÿ–\-.,;\s]+\d{4}[a-z]?(?:,\s*(?:Thm|Prop|Lem|Cor|Sec|Eq)\.?\s*[\w.\-–]+)?", opt_clean)
                or has_cite_bracket
                or opt_clean.lower().startswith(("see ", "proved in ", "from "))
            )
        )
        if opt_title_norm and not is_pure_cite and not is_author_year:
            title = opt_clean
        elif is_pure_cite or is_author_year:
            stmt_raw = f"({opt_title_norm}) " + stmt_raw
            idx_suffix = f" {counters[env]}" if counters[env] > 1 else ""
            # Extract clean theorem name if present before `, see [` / `, [`
            lead_name = re.split(r",?\s*(?:see\s+)?\[|;\s*see\b", opt_clean, maxsplit=1)[0].strip(" ,;.")
            if lead_name and len(lead_name) <= 45 and not re.search(r"\d{4}", lead_name) and not lead_name.lower().startswith(("see", "proved in", "from")):
                # Distinguish author-only prefixes like "Borcea–Brändén" vs named theorems like "Obreschkoff–Dedieu"
                title = f"{owner_title} ({env.capitalize()}{idx_suffix}: {lead_name})"
            else:
                defin_title = extract_first_defin_term(stmt_raw) if env == "definition" else ""
                title = defin_title or f"{owner_title} ({env.capitalize()}{idx_suffix})"
        else:
            defin_title = extract_first_defin_term(stmt_raw) if env == "definition" else ""
            if defin_title:
                title = defin_title
            else:
                idx_suffix = f" {counters[env]}" if counters[env] > 1 else ""
                title = f"{owner_title} ({env.capitalize()}{idx_suffix})"

        slug = f"{page_stem}.htm#{lbl_m.group(1).strip()}" if lbl_m else f"{page_stem}.htm#{owner_id}"
        loc = f"{locator_prefix} › {title}"
        extracted.append(
            RawUnit(
                unit_id=uid,
                page_stem=page_stem,
                slug=slug,
                kind=env,
                title=title,
                locator=loc,
                raw_tex=stmt_raw,
                proof_tex=proof_raw,
                aliases=list(dict.fromkeys(lbl for lbl in extra_labels if lbl)),
                is_extracted_thm=True,
                extra_notes=extra_note,
                extra_labels=extra_labels,
                parent_id=owner_id,
                parent_title=owner_title,
            )
        )
        # Emit concise pointer in parent body
        out.append(f"\n\n**{env.capitalize()}:** [[@self/{uid}|{title}]]\n\n")
        pos = next_pos

    return "".join(out), extracted


def strip_and_collect_polydata(body: str) -> tuple[str, list[dict]]:
    polys: list[dict] = []
    out: list[str] = []
    pos = 0
    while pos < len(body):
        idx = body.find(r"\begin{polydata}", pos)
        if idx == -1:
            out.append(body[pos:])
            break
        end_p = find_matching_end(body, idx + len(r"\begin{polydata}"), "polydata")
        if end_p is None:
            out.append(body[pos:])
            break
        out.append(body[pos:idx])
        j = idx + len(r"\begin{polydata}")
        while j < len(body) and body[j].isspace():
            j += 1
        nb = read_balanced(body, j, "{", "}") if j < len(body) and body[j] == "{" else None
        if nb is not None:
            pid, bstart = nb
            pbody = body[bstart : end_p[0]]
            polys.append(parse_polydata_block(pid.strip(), pbody))
        pos = end_p[1]
    return "".join(out), polys


def parse_file_sections(raw_no_comments: str) -> tuple[str, str, str, list[dict]]:
    """Return (metatitle, metadesc, preamble, sections_list)."""
    mt = ""
    md = ""
    mt_m = re.search(r"\\metatitle\s*\{", raw_no_comments)
    if mt_m:
        b = read_balanced(raw_no_comments, mt_m.end() - 1, "{", "}")
        if b:
            mt = clean_title_tex(b[0])
    md_m = re.search(r"\\metadescription\s*\{", raw_no_comments)
    if md_m:
        b = read_balanced(raw_no_comments, md_m.end() - 1, "{", "}")
        if b:
            md = clean_title_tex(b[0])

    # Strip metatitle / metadescription / metakeywords / cssvars from body
    body = raw_no_comments
    for cmd in ("metatitle", "metadescription", "metakeywords"):
        body = strip_command_arg(body, cmd)
    body = re.sub(r"\\begin\{cssvars\}[\s\S]*?\\end\{cssvars\}", "", body)

    sec_re = re.compile(r"\\section(?:\[([^\]]*)\])?\s*\{")
    sub_re = re.compile(r"\\subsection(?:\[([^\]]*)\])?\s*\{")

    sec_positions = []
    for m in sec_re.finditer(body):
        b = read_balanced(body, m.end() - 1, "{", "}")
        if b:
            sec_positions.append((m.start(), b[1], (m.group(1) or "").strip(), clean_title_tex(b[0])))

    if not sec_positions:
        return mt, md, body.strip(), []

    preamble = body[: sec_positions[0][0]].strip()
    sections = []
    for idx, (s_start, s_body_start, s_lbl, s_title) in enumerate(sec_positions):
        s_end = sec_positions[idx + 1][0] if idx + 1 < len(sec_positions) else len(body)
        s_text = body[s_body_start:s_end]
        sub_positions = []
        for m in sub_re.finditer(s_text):
            b = read_balanced(s_text, m.end() - 1, "{", "}")
            if b:
                sub_positions.append((m.start(), b[1], (m.group(1) or "").strip(), clean_title_tex(b[0])))
        if not sub_positions:
            sections.append({"label": s_lbl, "title": s_title, "intro": s_text.strip(), "subs": []})
        else:
            intro = s_text[: sub_positions[0][0]].strip()
            subs = []
            for j, (_, sb_start, sb_lbl, sb_title) in enumerate(sub_positions):
                sb_end = sub_positions[j + 1][0] if j + 1 < len(sub_positions) else len(s_text)
                subs.append({"label": sb_lbl, "title": sb_title, "body": s_text[sb_start:sb_end].strip()})
            sections.append({"label": s_lbl, "title": s_title, "intro": intro, "subs": subs})
    return mt, md, preamble, sections


def build_spool_jsonl(repo_root: Path, pack_name: str, out_stream) -> dict:
    src_dir = repo_root / "tex-source"
    if not src_dir.is_dir():
        raise FileNotFoundError(f"missing {src_dir}")

    version, built_at = detect_git_version(repo_root)
    symbols = load_tex_init_symbols(repo_root)
    bib_entries = load_bibliography(repo_root)
    about_bib = extract_about_bibtex(repo_root)

    tex_files = sorted(p for p in src_dir.glob("*.tex") if p.stem not in EXCLUDED_PAGES)

    # Pre-scan all labels -> page_stem so index.tex maps cleanly
    lbl_to_page_raw: dict[str, str] = {}
    for p in tex_files:
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"\\(?:sub)*section\[([^\]]+)\]|\\label\{([^}]+)\}", txt):
            lbl = (m.group(1) or m.group(2)).strip()
            lbl_to_page_raw[lbl] = p.stem
    index_topics = parse_index_topics(src_dir, lbl_to_page_raw)

    used_ids: set[str] = set()
    used_ids_lower: set[str] = set()
    lbl_to_page_lower = {k.lower(): v for k, v in lbl_to_page_raw.items()}
    units: list[RawUnit] = []
    label_to_item: dict[str, tuple[str, str, str]] = {}
    poly_map: dict[str, dict] = {}
    file_code_blocks: dict[str, list[tuple[str, str]]] = {}
    ext_refs: list[tuple[str, str]] = []  # (item_id, ref_key)
    struct_links: list[tuple[str, str, str, str]] = []  # (from_id, to_id, rel, anchor)

    # First reserve all explicit section/subsection/polydata labels so synthetic IDs never collide
    for p in tex_files:
        raw = p.read_text(encoding="utf-8", errors="replace")
        txt, code_blocks = mask_comments_and_code(raw)
        file_code_blocks[p.stem] = code_blocks
        mt, md, preamble, sections = parse_file_sections(txt)
        chapter = index_topics.get(p.stem) or FALLBACK_CHAPTERS.get(p.stem) or "Miscellaneous"
        page_title = mt or p.stem

        is_multi_sec = len(sections) > 1
        page_unit: RawUnit | None = None
        if is_multi_sec or not sections:
            pid_cand = p.stem
            if pid_cand.lower() in lbl_to_page_lower and lbl_to_page_lower[pid_cand.lower()] != p.stem:
                pid_cand = f"{p.stem}-page"
            if any(s["label"].lower() == pid_cand.lower() for s in sections):
                pid_cand = f"{p.stem}-page"
            page_id = make_valid_id(pid_cand, used_ids, used_ids_lower, fallback=f"{p.stem}-page")
            pre_clean, pre_polys = strip_and_collect_polydata(preamble)
            for pb in pre_polys:
                poly_map[pb["id"]] = pb
                label_to_item.setdefault(pb["id"], (p.stem, page_id, clean_title_tex(pb["meta"].get("Name", page_title))))
                ext_refs.append((page_id, pb["id"]))
            page_unit = RawUnit(
                unit_id=page_id,
                page_stem=p.stem,
                slug=f"{p.stem}.htm",
                kind="entry",
                title=page_title,
                locator=f"{p.stem}.htm · {chapter} › {page_title}",
                raw_tex=pre_clean or md or page_title,
                aliases=[p.stem, page_title],
                poly_blocks=pre_polys,
                is_page_overview=True,
            )
            units.append(page_unit)
            label_to_item.setdefault(p.stem, (p.stem, page_id, page_title))
            ext_refs.append((page_id, p.stem))
            for lm in re.finditer(r"\\label\{([^}]+)\}", pre_clean):
                lbl = lm.group(1).strip()
                if lbl:
                    label_to_item.setdefault(lbl, (p.stem, page_id, page_title))
                    ext_refs.append((page_id, lbl))

        for s_idx, sec in enumerate(sections, start=1):
            s_lbl = sec["label"]
            s_title = sec["title"] or page_title
            if s_lbl and s_lbl.lower() not in used_ids_lower:
                s_id = make_valid_id(s_lbl, used_ids, used_ids_lower)
            else:
                s_id = make_valid_id(f"{p.stem}-sec-{s_idx}", used_ids, used_ids_lower)
            s_slug = f"{p.stem}.htm" if (not is_multi_sec) else f"{p.stem}.htm#{s_lbl or s_id}"
            s_loc = f"{s_slug} · {chapter} › {s_title}"
            s_intro_raw = (preamble + "\n\n" + sec["intro"]).strip() if (not is_multi_sec and preamble) else sec["intro"]
            s_intro_raw, s_polys = strip_and_collect_polydata(s_intro_raw)
            s_intro_raw, s_thms = extract_top_level_theorems(
                s_intro_raw, s_id, s_title, p.stem, chapter, s_loc, used_ids, used_ids_lower
            )
            s_aliases = [a for a in ([s_lbl, p.stem if not is_multi_sec else "", mt if (not is_multi_sec and mt != s_title) else ""]) if a]
            for pb in s_polys:
                poly_map[pb["id"]] = pb
                pname = clean_title_tex(pb["meta"].get("Name", ""))
                if pname and pname != s_title:
                    s_aliases.append(pname)
                kws = pb["meta"].get("Keywords", "")
                if kws:
                    s_aliases.extend(k.strip() for k in kws.split(",") if k.strip())
                label_to_item[pb["id"]] = (p.stem, s_id, pname or s_title)
                ext_refs.append((s_id, pb["id"]))

            sec_unit = RawUnit(
                unit_id=s_id,
                page_stem=p.stem,
                slug=s_slug,
                kind="entry",
                title=s_title,
                locator=s_loc,
                raw_tex=s_intro_raw or (md if not is_multi_sec else ""),
                aliases=list(dict.fromkeys(s_aliases)),
                poly_blocks=s_polys,
                is_page_overview=not is_multi_sec,
            )
            units.append(sec_unit)
            if s_lbl:
                label_to_item[s_lbl] = (p.stem, s_id, s_title)
                ext_refs.append((s_id, s_lbl))
            if not is_multi_sec:
                label_to_item.setdefault(p.stem, (p.stem, s_id, s_title))
                ext_refs.append((s_id, p.stem))
            if page_unit is not None:
                page_unit.child_links.append((s_id, s_title))
                struct_links.append((page_unit.unit_id, s_id, "has_section", s_title))
            for lm in re.finditer(r"\\label\{([^}]+)\}", s_intro_raw):
                lbl = lm.group(1).strip()
                label_to_item.setdefault(lbl, (p.stem, s_id, s_title))
                ext_refs.append((s_id, lbl))
            for m_subsub in re.finditer(r"\\subsubsection\[([^\]]+)\]", s_intro_raw):
                ss_lbl = m_subsub.group(1).strip()
                if ss_lbl:
                    label_to_item.setdefault(ss_lbl, (p.stem, s_id, s_title))
                    ext_refs.append((s_id, ss_lbl))
            for m_gid in re.finditer(r"\\begin\{(?:figuregallery|modeltabs)\}\[[^\]]*\bid=([A-Za-z0-9_-]+)", s_intro_raw):
                gid = m_gid.group(1)
                label_to_item.setdefault(gid, (p.stem, s_id, s_title))
                ext_refs.append((s_id, gid))

            for tu in s_thms:
                units.append(tu)
                sec_unit.child_links.append((tu.unit_id, tu.title))
                struct_links.append((s_id, tu.unit_id, "contains_result", tu.title))
                for lbl in tu.extra_labels:
                    label_to_item[lbl] = (p.stem, tu.unit_id, tu.title)
                    ext_refs.append((tu.unit_id, lbl))

            for sb_idx, sub in enumerate(sec["subs"], start=1):
                sb_lbl = sub["label"]
                sb_title = sub["title"] or f"Section {sb_idx}"
                if sb_lbl and sb_lbl.lower() not in used_ids_lower:
                    sb_id = make_valid_id(sb_lbl, used_ids, used_ids_lower)
                else:
                    sb_id = make_valid_id(f"{s_id}-sub-{sb_idx}", used_ids, used_ids_lower)
                sb_slug = f"{p.stem}.htm#{sb_lbl or sb_id}"
                sb_loc = f"{sb_slug} · {chapter} › {s_title} › {sb_title}"
                sb_body, sb_polys = strip_and_collect_polydata(sub["body"])
                sb_body, sb_thms = extract_top_level_theorems(
                    sb_body, sb_id, sb_title, p.stem, chapter, sb_loc, used_ids, used_ids_lower
                )
                sb_aliases = [sb_lbl] if sb_lbl else []
                for pb in sb_polys:
                    poly_map[pb["id"]] = pb
                    pname = clean_title_tex(pb["meta"].get("Name", ""))
                    if pname and pname != sb_title:
                        sb_aliases.append(pname)
                    label_to_item[pb["id"]] = (p.stem, sb_id, pname or sb_title)
                    ext_refs.append((sb_id, pb["id"]))
                # Ensure unique readable title if identical to parent or sibling (we keep clean subsection titles
                # and deduplicate exact collisions later only if needed)
                sb_unit = RawUnit(
                    unit_id=sb_id,
                    page_stem=p.stem,
                    slug=sb_slug,
                    kind="entry",
                    title=sb_title,
                    locator=sb_loc,
                    raw_tex=sb_body,
                    aliases=list(dict.fromkeys(a for a in sb_aliases if a)),
                    poly_blocks=sb_polys,
                    parent_id=s_id,
                    parent_title=s_title,
                )
                units.append(sb_unit)
                if sb_lbl:
                    label_to_item[sb_lbl] = (p.stem, sb_id, sb_title)
                    ext_refs.append((sb_id, sb_lbl))
                sec_unit.child_links.append((sb_id, sb_title))
                struct_links.append((s_id, sb_id, "has_subsection", sb_title))
                for lm in re.finditer(r"\\label\{([^}]+)\}", sb_body):
                    lbl = lm.group(1).strip()
                    label_to_item.setdefault(lbl, (p.stem, sb_id, sb_title))
                    ext_refs.append((sb_id, lbl))
                for m_subsub in re.finditer(r"\\subsubsection\[([^\]]+)\]", sb_body):
                    ss_lbl = m_subsub.group(1).strip()
                    if ss_lbl:
                        label_to_item.setdefault(ss_lbl, (p.stem, sb_id, sb_title))
                        ext_refs.append((sb_id, ss_lbl))
                for m_gid in re.finditer(r"\\begin\{(?:figuregallery|modeltabs)\}\[[^\]]*\bid=([A-Za-z0-9_-]+)", sb_body):
                    gid = m_gid.group(1)
                    label_to_item.setdefault(gid, (p.stem, sb_id, sb_title))
                    ext_refs.append((sb_id, gid))

                for tu in sb_thms:
                    units.append(tu)
                    sb_unit.child_links.append((tu.unit_id, tu.title))
                    struct_links.append((sb_id, tu.unit_id, "contains_result", tu.title))
                    for lbl in tu.extra_labels:
                        label_to_item[lbl] = (p.stem, tu.unit_id, tu.title)
                        ext_refs.append((tu.unit_id, lbl))

    def emit(obj: dict) -> None:
        out_stream.write(json.dumps(obj, ensure_ascii=False) + "\n")

    emit({
        "record": "manifest",
        "name": pack_name,
        "kind": "corpus",
        "version": version,
        "built_at": built_at,
        "cite_key": "Alexandersson2020",
        "bibtex": about_bib,
        "citation": "Per Alexandersson, The Symmetric Functions Catalog (https://www.symmetricfunctions.com), CC BY 4.0",
        "url_template": f"{BASE_URL}/{{slug}}",
        "locator_template": "{slug}",
    })
    emit({
        "record": "scope",
        "scope_id": "root",
        "standing_assumptions": (
            "Conventions follow Per Alexandersson's *The Symmetric Functions Catalog* "
            f"(source commit `{version}`). "
            "Natural numbers are $\\setN = \\{0, 1, 2, \\ldots\\}$ and positive integers are $\\setP = \\{1, 2, 3, \\ldots\\}$. "
            "Young diagrams mainly use English notation unless French notation is stated locally. "
            "Symmetric functions live in $\\spaceSym$ over an infinite alphabet $x = (x_1, x_2, \\ldots)$ unless finite $n$ is specified. "
            "Content is licensed under Creative Commons Attribution 4.0 International (CC BY 4.0); "
            "upstream build code is MIT licensed."
        ),
        "defaults": {
            "natural_numbers": "from_0",
        },
        "symbols": symbols,
    })

    all_deps: set[tuple[str, str]] = set()
    all_links: set[tuple[str, str, str, str]] = set()
    item_ids = {u.unit_id for u in units}

    for u in units:
        ctx = ConvertCtx(
            page_stem=u.page_stem,
            item_id=u.unit_id,
            label_to_item=label_to_item,
            poly_map=poly_map,
            bib_entries=bib_entries,
            code_blocks=file_code_blocks.get(u.page_stem, []),
        )
        body_md = finalize_markdown(u.raw_tex, ctx) if u.raw_tex.strip() else ""

        # Append polydata metadata/relation tables
        poly_sections = []
        for pb in u.poly_blocks:
            sec_md = format_polydata_section(pb, ctx)
            if sec_md:
                hdr = f"### Catalog data: {clean_title_tex(pb['meta'].get('Name', pb['id']))}" if len(u.poly_blocks) > 1 else "### Catalog data"
                poly_sections.append(f"{hdr}\n\n{sec_md}")
            for r in pb["relations"]:
                tgt_info = label_to_item.get(r["target"])
                if tgt_info:
                    tgt_id = tgt_info[1]
                    if tgt_id != u.unit_id and tgt_id in item_ids:
                        all_deps.add((u.unit_id, tgt_id))
                        all_links.add((u.unit_id, tgt_id, f"poly_{r['type']}", r["label"]))

        # Record real mathematical cross-references as deps + links
        for tgt_id, anchor in ctx.refs_out:
            if tgt_id != u.unit_id and tgt_id in item_ids:
                all_deps.add((u.unit_id, tgt_id))
                all_links.add((u.unit_id, tgt_id, "ref", anchor[:80]))

        if u.is_extracted_thm:
            stmt_md = body_md or u.title
            proof_md = ""
            if u.proof_tex.strip():
                pctx = ConvertCtx(
                    page_stem=u.page_stem,
                    item_id=u.unit_id,
                    label_to_item=label_to_item,
                    poly_map=poly_map,
                    bib_entries=bib_entries,
                    cited_keys=ctx.cited_keys,
                    cited_set=ctx.cited_set,
                    code_blocks=file_code_blocks.get(u.page_stem, []),
                )
                proof_md = finalize_markdown(u.proof_tex, pctx)
                for tgt_id, anchor in pctx.refs_out:
                    if tgt_id != u.unit_id and tgt_id in item_ids:
                        all_deps.add((u.unit_id, tgt_id))
                        all_links.add((u.unit_id, tgt_id, "proof_ref", anchor[:80]))
        else:
            stmt_md, rest_md = split_entry_statement_body(body_md, limit=3400)
            fold_parts = []
            if rest_md:
                fold_parts.append(rest_md)
            if poly_sections:
                fold_parts.extend(poly_sections)
            if u.child_links:
                toc_lines = ["### Contents", ""]
                for cid, ctitle in u.child_links:
                    if cid in item_ids:
                        toc_lines.append(f"- [[@self/{cid}|{ctitle}]]")
                if len(toc_lines) > 2:
                    fold_parts.append("\n".join(toc_lines))
            if not stmt_md and fold_parts:
                stmt_md = fold_parts.pop(0)
            elif not stmt_md:
                stmt_md = f"{u.title} (from *The Symmetric Functions Catalog*)."
            proof_md = "\n\n".join(fold_parts).strip()

        notes_parts = []
        if u.parent_id and u.parent_id in item_ids and u.parent_id != u.unit_id:
            pt = u.parent_title or u.parent_id
            notes_parts.append(f"Context: [[@self/{u.parent_id}|{pt}]]")
            struct_links.append((u.unit_id, u.parent_id, "in_section", pt))
        bib_md = format_bib_notes(ctx)
        if bib_md:
            notes_parts.append(bib_md)
        if u.extra_notes:
            notes_parts.append(u.extra_notes)
        notes_md = "\n\n".join(notes_parts).strip()

        emit({
            "record": "item",
            "id": u.unit_id,
            "slug": u.slug,
            "kind": u.kind,
            "title": u.title,
            "statement": stmt_md,
            "proof": proof_md,
            "notes": notes_md,
            "scope_id": "root",
            "locator": u.locator,
            "aliases": list(dict.fromkeys(a for a in u.aliases if a))[:40],
            "state": "corpus",
            "exported": True,
        })

    for from_id, to_id in sorted(all_deps):
        emit({"record": "dep", "from_id": from_id, "to_id": to_id})

    for from_id, to_id, rel, anchor in sorted(all_links):
        emit({"record": "link", "from_id": from_id, "to_id": to_id, "relation": rel, "anchor_text": anchor})

    for from_id, to_id, rel, anchor in sorted(set(struct_links)):
        if from_id in item_ids and to_id in item_ids:
            emit({"record": "link", "from_id": from_id, "to_id": to_id, "relation": rel, "anchor_text": anchor[:80]})

    seen_ext: set[tuple[str, str]] = set()
    for item_id, ref_key in sorted(set(ext_refs)):
        if item_id in item_ids and ref_key and (item_id, ref_key) not in seen_ext:
            seen_ext.add((item_id, ref_key))
            emit({"record": "external_ref", "item_id": item_id, "authority": "symcat_label", "ref_key": ref_key})

    return {
        "version": version,
        "pages": len(tex_files),
        "items": len(units),
        "symbols": len(symbols),
        "bib_entries": len(bib_entries),
        "polydata": len(poly_map),
        "deps": len(all_deps),
        "links": len(all_links) + len(set(struct_links)),
        "ext_refs": len(seen_ext),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert symmetricfunctions.com repo to autocrank spool JSONL.")
    ap.add_argument("repo_dir", type=Path, help="Path to PerAlexandersson/symmetricfunctions.com checkout")
    ap.add_argument("--name", default="symmetricfunctions", help="Canonical spool pack name")
    ap.add_argument("-o", "--out", type=Path, help="Output JSONL path (defaults to stdout)")
    args = ap.parse_args()

    out_stream = args.out.open("w", encoding="utf-8") if args.out else sys.stdout
    try:
        stats = build_spool_jsonl(args.repo_dir, args.name, out_stream)
    finally:
        if args.out:
            out_stream.close()

    print(
        f"[convert-symmetricfunctions] version={stats['version']} pages={stats['pages']} "
        f"items={stats['items']} symbols={stats['symbols']} bib={stats['bib_entries']} "
        f"polydata={stats['polydata']} deps={stats['deps']} links={stats['links']} "
        f"ext_refs={stats['ext_refs']}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
