#!/usr/bin/env python3
"""Convert cached LMFDB knowls and compact classification tables into autocrank's
JSONL v1.2 spool interchange format.

Reads strictly from a local offline cache populated from LMFDB's public read-only
PostgreSQL mirror (devmirror.lmfdb.xyz:5432, CC-BY-SA 4.0) so reruns are 100%
offline and deterministic.

Usage:
    python3 convert-lmfdb-spool.py /tmp/spool-build-lmfdb/cache \\
        | autocrank spool import - -o lmfdb.spool
    autocrank spool lint lmfdb.spool --strict
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

# Curated 0-argument KaTeX-safe macros from LMFDB's templates/base.html.
# Parameterized macros (\ideal, \classgroup, \modstar, \card) are expanded inline
# inside math spans so standalone symbol previews ($\macro$) never fail in KaTeX.
LMFDB_SYMBOLS: list[tuple[str, str, str, str]] = [
    ("C", r"\mathbb{C}", "CC", "Complex numbers"),
    ("R", r"\mathbb{R}", "RR", "Real numbers"),
    ("Q", r"\mathbb{Q}", "QQ", "Rational numbers"),
    ("Z", r"\mathbb{Z}", "ZZ", "Integers"),
    ("F", r"\mathbb{F}", "FF", "Finite field"),
    ("H", r"\mathbb{H}", "HH", "Quaternions or hyperbolic space"),
    ("HH", r"\mathcal{H}", "cal(H)", "Upper half-plane"),
    ("integers", r"\mathcal{O}", "cal(O)", "Ring of integers of a number field"),
    ("SL", r"\mathrm{SL}", "SL", "Special linear group"),
    ("GL", r"\mathrm{GL}", "GL", "General linear group"),
    ("PSL", r"\mathrm{PSL}", "PSL", "Projective special linear group"),
    ("PGL", r"\mathrm{PGL}", "PGL", "Projective general linear group"),
    ("ASL", r"\mathrm{ASL}", "ASL", "Affine special linear group"),
    ("AGL", r"\mathrm{AGL}", "AGL", "Affine general linear group"),
    ("ASp", r"\mathrm{ASp}", "ASp", "Affine symplectic group"),
    ("Sp", r"\mathrm{Sp}", "Sp", "Symplectic group"),
    ("PSp", r"\mathrm{PSp}", "PSp", "Projective symplectic group"),
    ("GSp", r"\mathrm{GSp}", "GSp", "General symplectic group"),
    ("CSp", r"\mathrm{GSp}", "GSp", "General symplectic group (alias)"),
    ("SO", r"\mathrm{SO}", "SO", "Special orthogonal group"),
    ("PSO", r"\mathrm{PSO}", "PSO", "Projective special orthogonal group"),
    ("PO", r"\mathrm{PO}", "PO", "Projective orthogonal group"),
    ("PGO", r"\mathrm{PO}", "PO", "Projective orthogonal group (alias)"),
    ("SOPlus", r"\mathrm{SO}^+", "SO^+", "Split special orthogonal group"),
    ("SOMinus", r"\mathrm{SO}^-", "SO^-", "Non-split special orthogonal group"),
    ("GO", r"\mathrm{O}", "O", "Orthogonal group (LMFDB convention)"),
    ("Orth", r"\mathrm{O}", "O", "Orthogonal group"),
    ("GOPlus", r"\mathrm{O}^+", "O^+", "Split orthogonal group"),
    ("OPlus", r"\mathrm{O}^+", "O^+", "Split orthogonal group (alias)"),
    ("GOMinus", r"\mathrm{O}^-", "O^-", "Non-split orthogonal group"),
    ("OMinus", r"\mathrm{O}^-", "O^-", "Non-split orthogonal group (alias)"),
    ("GSO", r"\mathrm{GSO}", "GSO", "General special orthogonal group"),
    ("CSO", r"\mathrm{GSO}", "GSO", "General special orthogonal group (alias)"),
    ("GSOPlus", r"\mathrm{GSO}^+", "GSO^+", "Split general special orthogonal group"),
    ("CSOPlus", r"\mathrm{GSO}^+", "GSO^+", "Split general special orthogonal group (alias)"),
    ("GSOMinus", r"\mathrm{GSO}^-", "GSO^-", "Non-split general special orthogonal group"),
    ("CSOMinus", r"\mathrm{GSO}^-", "GSO^-", "Non-split general special orthogonal group (alias)"),
    ("CO", r"\mathrm{GO}", "GO", "General orthogonal group"),
    ("GOrth", r"\mathrm{GO}", "GO", "General orthogonal group (alias)"),
    ("COPlus", r"\mathrm{GO}^+", "GO^+", "Split general orthogonal group"),
    ("GOrthPlus", r"\mathrm{GO}^+", "GO^+", "Split general orthogonal group (alias)"),
    ("COMinus", r"\mathrm{GO}^-", "GO^-", "Non-split general orthogonal group"),
    ("GOrthMinus", r"\mathrm{GO}^-", "GO^-", "Non-split general orthogonal group (alias)"),
    ("SU", r"\mathrm{SU}", "SU", "Special unitary group"),
    ("PSU", r"\mathrm{PSU}", "PSU", "Projective special unitary group"),
    ("GU", r"\mathrm{GU}", "GU", "General unitary group"),
    ("CU", r"\mathrm{GU}", "GU", "General unitary group (alias)"),
    ("GUnitary", r"\mathrm{GU}", "GU", "General unitary group (alias)"),
    ("GSU", r"\mathrm{GSU}", "GSU", "General special unitary group"),
    ("CSU", r"\mathrm{GSU}", "GSU", "General special unitary group (alias)"),
    ("Unitary", r"\mathrm{U}", "U", "Unitary group"),
    ("PU", r"\mathrm{PU}", "PU", "Projective unitary group"),
    ("PGU", r"\mathrm{PU}", "PU", "Projective unitary group (alias)"),
    ("Spin", r"\mathrm{Spin}", "Spin", "Spin group"),
    ("SpinPlus", r"\mathrm{Spin}^+", "Spin^+", "Split spin group"),
    ("SpinMinus", r"\mathrm{Spin}^-", "Spin^-", "Non-split spin group"),
    ("OmegaPlus", r"\Omega^+", "Omega^+", "Derived orthogonal group (plus type)"),
    ("OmegaMinus", r"\Omega^-", "Omega^-", "Derived orthogonal group (minus type)"),
    ("POmega", r"\mathrm{P}\Omega", "POmega", "Projective derived orthogonal group"),
    ("POmegaPlus", r"\mathrm{P}\Omega^+", "POmega^+", "Projective derived orthogonal group (plus type)"),
    ("POmegaMinus", r"\mathrm{P}\Omega^-", "POmega^-", "Projective derived orthogonal group (minus type)"),
    ("GammaL", r"\Gamma\mathrm{L}", "GammaL", "Semilinear group"),
    ("PGammaL", r"\mathrm{P}\Gamma\mathrm{L}", "PGammaL", "Projective semilinear group"),
    ("SigmaL", r"\Sigma\mathrm{L}", "SigmaL", "Special semilinear group"),
    ("SigmaSp", r"\Sigma\mathrm{Sp}", "SigmaSp", "Symplectic semilinear group"),
    ("PSigmaL", r"\mathrm{P}\Sigma\mathrm{L}", "PSigmaL", "Projective special semilinear group"),
    ("PSigmaSp", r"\mathrm{P}\Sigma\mathrm{Sp}", "PSigmaSp", "Projective symplectic semilinear group"),
    ("AGammaL", r"\mathrm{A}\Gamma\mathrm{L}", "AGammaL", "Affine semilinear group"),
    ("ASigmaL", r"\mathrm{A}\Sigma\mathrm{L}", "ASigmaL", "Affine special semilinear group"),
    ("ASigmaSp", r"\mathrm{A}\Sigma\mathrm{Sp}", "ASigmaSp", "Affine symplectic semilinear group"),
    ("GammaU", r"\Gamma\mathrm{U}", "GammaU", "Unitary semilinear group"),
    ("PGammaU", r"\mathrm{P}\Gamma\mathrm{U}", "PGammaU", "Projective unitary semilinear group"),
    ("PSOPlus", r"\mathrm{PSO}^+", "PSO^+", "Projective split special orthogonal group"),
    ("PSOMinus", r"\mathrm{PSO}^-", "PSO^-", "Projective non-split special orthogonal group"),
    ("POPlus", r"\mathrm{PO}^+", "PO^+", "Projective split orthogonal group"),
    ("POMinus", r"\mathrm{PO}^-", "PO^-", "Projective non-split orthogonal group"),
    ("PGOPlus", r"\mathrm{PO}^+", "PO^+", "Projective split orthogonal group (alias)"),
    ("PGOMinus", r"\mathrm{PO}^-", "PO^-", "Projective non-split orthogonal group (alias)"),
    ("mathstrut", r"\vphantom(", "vphantom(()", "Vertical math strut"),
    ("Dic", r"\mathrm{Dic}", "Dic", "Dicyclic group"),
    ("SD", r"\mathrm{SD}", "SD", "Semidihedral group"),
    ("OD", r"\mathrm{OD}", "OD", "Generalized dihedral/oddihedral group"),
    ("Aut", r"\operatorname{Aut}", "Aut", "Automorphism group"),
    ("Out", r"\operatorname{Out}", "Out", "Outer automorphism group"),
    ("End", r"\operatorname{End}", "End", "Endomorphism ring"),
    ("Gal", r"\operatorname{Gal}", "Gal", "Galois group"),
    ("Hom", r"\operatorname{Hom}", "Hom", "Homomorphism group"),
    ("Ord", r"\operatorname{Ord}", "Ord", "Order"),
    ("Pic", r"\operatorname{Pic}", "Pic", "Picard group"),
    ("Reg", r"\operatorname{Reg}", "Reg", "Regulator"),
    ("Res", r"\operatorname{Res}", "Res", "Restriction or residue"),
    ("sgn", r"\operatorname{sgn}", "sgn", "Sign"),
    ("Spec", r"\operatorname{Spec}", "Spec", "Prime spectrum"),
    ("Sym", r"\operatorname{Sym}", "Sym", "Symmetric power or group"),
    ("sym", r"\operatorname{Sym}", "Sym", "Symmetric power (LMFDB alias)"),
    ("trace", r"\operatorname{tr}", "tr", "Trace"),
    ("He", r"\mathrm{He}", "He", "Held sporadic simple group"),
    ("HS", r"\mathrm{HS}", "HS", "Higman-Sims sporadic simple group"),
    ("McL", r"\mathrm{McL}", "McL", "McLaughlin sporadic simple group"),
    ("Ru", r"\mathrm{Ru}", "Ru", "Rudvalis sporadic simple group"),
    ("Co", r"\mathrm{Co}", "Co", "Conway sporadic simple group"),
]

# Non-mathematical scratch / dynamic-template knowls excluded from Layer 1.
EXCLUDED_KNOWL_IDS = {
    "test.knowlparam",
    "test.suggestions",
    "test.text",
    "users.edgarcosta.note",
    "users.jhs.note",
    "sage.test",
    "lmfdb.external_definitions",
    "lmfdb.object_information",
    "content.edit_board",
}

# LMFDB category prefix -> (Chapter Name, Default Subtopic)
CAT_TO_DOMAIN: dict[str, tuple[str, str]] = {
    "ec": ("Elliptic Curves", "General"),
    "g2c": ("Genus 2 Curves", "General"),
    "ag": ("Algebraic Geometry & Curves", "Algebraic Geometry"),
    "curve": ("Algebraic Geometry & Curves", "Curves"),
    "k3": ("Algebraic Geometry & Curves", "K3 Surfaces"),
    "hmsurface": ("Algebraic Geometry & Curves", "Hilbert Modular Surfaces"),
    "clusterpicture": ("Algebraic Geometry & Curves", "Cluster Pictures"),
    "varieties": ("Algebraic Geometry & Curves", "Varieties"),
    "av": ("Abelian Varieties", "General"),
    "mf": ("Modular Forms & Curves", "Modular Forms"),
    "cmf": ("Modular Forms & Curves", "Classical Modular Forms"),
    "gl2": ("Modular Forms & Curves", "GL(2) Subgroups"),
    "hecke_algebra": ("Modular Forms & Curves", "Hecke Algebras"),
    "paramodulargroup": ("Modular Forms & Curves", "Paramodular Groups"),
    "gsp4": ("Modular Forms & Curves", "GSp(4) Subgroups"),
    "pqm": ("Modular Forms & Curves", "Quaternionic Modular Forms"),
    "sh": ("Modular Forms & Curves", "Shimura Varieties"),
    "shimcurve": ("Modular Forms & Curves", "Shimura Curves"),
    "modcurve": ("Modular Forms & Curves", "Modular Curves"),
    "cande": ("Modular Forms & Curves", "Completeness & Extent"),
    "modlgal": ("Mod-l Galois Representations", "General"),
    "lfunction": ("L-Functions", "General"),
    "zeros": ("L-Functions", "Zeros"),
    "specialfunction": ("L-Functions", "Special Functions"),
    "nf": ("Number Fields", "General"),
    "af": ("Number Fields", "Arithmetic Functions"),
    "field": ("Number Fields", "Fields"),
    "lf": ("Local Fields", "General"),
    "drinfeld": ("Drinfeld Modules", "General"),
    "gg": ("Galois Groups", "General"),
    "group": ("Abstract Groups", "General"),
    "st_group": ("Sato-Tate Groups", "General"),
    "hgm": ("Hypergeometric Motives", "General"),
    "artin": ("Artin Representations", "General"),
    "character": ("Characters", "General"),
    "mot": ("Motives & Representations", "Motives"),
    "motives": ("Motives & Representations", "Motives"),
    "repn": ("Motives & Representations", "Representations"),
    "crystals": ("Motives & Representations", "Crystals"),
    "lattice": ("Lattices", "General"),
    "belyi": ("Belyi Maps", "General"),
    "alg": ("Algebra & Foundations", "Algebra"),
    "ring": ("Algebra & Foundations", "Rings"),
    "combin": ("Algebra & Foundations", "Combinatorics"),
    "commensurable": ("Algebra & Foundations", "Commensurability"),
    "lucant": ("Algebra & Foundations", "Arithmetic"),
    "rcs": ("Completeness & Sources", "Reliability & Completeness"),
    "dq": ("Completeness & Sources", "Data Extent"),
    "stats": ("Completeness & Sources", "Statistics"),
    "doc": ("LMFDB Guides", "Documentation"),
    "intro": ("LMFDB Guides", "Introduction"),
    "sage": ("LMFDB Guides", "SageMath"),
    "portrait": ("LMFDB Guides", "Visual Portraits"),
    "content": ("LMFDB Guides", "Site Info"),
    "upload": ("Modular Forms & Curves", "Modular Curves Notes"),
}

# Known url_for endpoints inside LMFDB knowls -> canonical URLs.
URL_FOR_MAP: dict[str, str] = {
    "ec.rational_elliptic_curves": "https://www.lmfdb.org/EllipticCurve/Q/",
    "ecnf.index": "https://www.lmfdb.org/EllipticCurve/",
    "number_fields.number_field_render_webpage": "https://www.lmfdb.org/NumberField/",
    "number_fields.by_label": "https://www.lmfdb.org/NumberField/",
    "local_fields.index": "https://www.lmfdb.org/LocalNumberField/",
    "abstract.index": "https://www.lmfdb.org/Groups/Abstract/",
    "abstract.by_label": "https://www.lmfdb.org/Groups/Abstract/",
    "galois_groups.index": "https://www.lmfdb.org/GaloisGroup/",
    "st.index": "https://www.lmfdb.org/SatoTateGroup/",
    "lattice.lattice_render_webpage": "https://www.lmfdb.org/Lattice/",
    "cmf.index": "https://www.lmfdb.org/ModularForm/GL2/Q/holomorphic/",
    "hmf.hilbert_modular_form_render_webpage": "https://www.lmfdb.org/ModularForm/GL2/TotallyReal/",
    "bmf.index": "https://www.lmfdb.org/ModularForm/GL2/ImaginaryQuadratic/",
    "smf.index": "https://www.lmfdb.org/ModularForm/GSp/Q/",
    "maass.index": "https://www.lmfdb.org/ModularForm/GL2/Q/Maass/",
    "maass_forms.index": "https://www.lmfdb.org/ModularForm/GL2/Q/Maass/",
    "g2c.index": "https://www.lmfdb.org/Genus2Curve/Q/",
    "higher_genus_w_automorphisms.index": "https://www.lmfdb.org/HigherGenus/C/Aut/",
    "abvarfq.index": "https://www.lmfdb.org/Variety/Abelian/Fq/",
    "abvarfq.abelian_varieties": "https://www.lmfdb.org/Variety/Abelian/Fq/",
    "belyi.index": "https://www.lmfdb.org/Belyi/",
    "hgm.index": "https://www.lmfdb.org/Motive/Hypergeometric/Q/",
    "hypergm.index": "https://www.lmfdb.org/Motive/Hypergeometric/Q/",
    "artin.index": "https://www.lmfdb.org/ArtinRepresentation/",
    "artin_representations.index": "https://www.lmfdb.org/ArtinRepresentation/",
    "characters.render_characterNavigation": "https://www.lmfdb.org/Character/",
    "characters.render_Dirichletwebpage": "https://www.lmfdb.org/Character/Dirichlet/",
    "characters.render_Heckewebpage": "https://www.lmfdb.org/Character/Hecke/",
    "l_functions.l_function_top_page": "https://www.lmfdb.org/L/",
    "modcurve.index": "https://www.lmfdb.org/ModularCurve/Q/",
    "modcurve.index_Q": "https://www.lmfdb.org/ModularCurve/Q/",
    "shimcurve.index": "https://www.lmfdb.org/knowledge/show/shimcurve",
    "api.index": "https://www.lmfdb.org/api/",
    "API.index": "https://www.lmfdb.org/api/",
    "api.options": "https://www.lmfdb.org/api/options",
    "api.stats": "https://www.lmfdb.org/api/stats",
    "API.stats": "https://www.lmfdb.org/api/stats",
    "knowledge.index": "https://www.lmfdb.org/knowledge/",
    "knowledge.show": "https://www.lmfdb.org/knowledge/show/",
    "datasets": "https://www.lmfdb.org/datasets",
    "license": "https://www.lmfdb.org/license",
    "citation": "https://www.lmfdb.org/citation",
    "acknowledgment": "https://www.lmfdb.org/acknowledgment",
    "contact": "https://www.lmfdb.org/contact",
    "about": "https://www.lmfdb.org/about",
    "universe": "https://www.lmfdb.org/universe",
    "workshops": "https://www.lmfdb.org/workshops",
}

CTRL_CHAR_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u00ad\u034f\u061c\u180e"
    r"\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufe00-\ufe0f\ufeff\U000e0000-\U000e01ef]"
)
ID_BAD_RE = re.compile(r"[^A-Za-z0-9._:-]+")

URL_FROM_KNOWL: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^g2c\.(\d+\.[a-z]+\.\d+\.\d+)$"), "https://www.lmfdb.org/Genus2Curve/Q/{0}"),
    (re.compile(r"^g2c\.(\d+\.[a-z]+)$"), "https://www.lmfdb.org/Genus2Curve/Q/{0}"),
    (re.compile(r"^gg\.(\d+t\d+)$"), "https://www.lmfdb.org/GaloisGroup/{0}"),
    (re.compile(r"^lattice\.(.+)$"), "https://www.lmfdb.org/Lattice/{0}"),
    (re.compile(r"^cmf\.(.+)$"), "https://www.lmfdb.org/ModularForm/GL2/Q/holomorphic/{0}"),
    (re.compile(r"^nf\.(.+)$"), "https://www.lmfdb.org/NumberField/{0}"),
    (re.compile(r"^ec\.q\.(.+)$"), "https://www.lmfdb.org/EllipticCurve/Q/{0}"),
    (re.compile(r"^ec\.(\d+\.\d+\.\d+\.\d+)-(\d+\.\d+)-([a-z]+)(\d+)$"), "https://www.lmfdb.org/EllipticCurve/{0}/{1}/{2}/{3}"),
    (re.compile(r"^av\.fq\.(.+)$"), "https://www.lmfdb.org/Variety/Abelian/Fq/{0}"),
    (re.compile(r"^st_group\.(.+)$"), "https://www.lmfdb.org/SatoTateGroup/{0}"),
    (re.compile(r"^belyi\.(.+)$"), "https://www.lmfdb.org/Belyi/{0}"),
    (re.compile(r"^hecke_algebra\.(.+)$"), "https://www.lmfdb.org/ModularForm/GL2/Q/HeckeAlgebra/{0}"),
    (re.compile(r"^modlmf\.(.+)$"), "https://www.lmfdb.org/ModularForm/GL2/ModL/{0}"),
    (re.compile(r"^group\.abstract\.(.+)$"), "https://www.lmfdb.org/Groups/Abstract/{0}"),
    (re.compile(r"^artin\.(.+)$"), "https://www.lmfdb.org/ArtinRepresentation/{0}"),
    (re.compile(r"^character\.dirichlet\.(.+)$"), "https://www.lmfdb.org/Character/Dirichlet/{0}"),
]

SUP_MAP = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
SUB_MAP = str.maketrans("0123456789+-=()aehklmnopstx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕₖₗₘₙₒₚₛₜₓ")


def clean_ctrl(s: str) -> str:
    return CTRL_CHAR_RE.sub("", s.replace("\r\n", "\n").replace("\r", "\n"))


def is_junk_table(t: str) -> bool:
    return (
        t.startswith("test_")
        or t.endswith(("_test", "_old", "_new", "_temp", "_save", "_consts", "_rand", "_poc_test"))
        or "_test_" in t
    )


def sanitize_id(raw_id: str) -> str:
    s = ID_BAD_RE.sub("_", raw_id.strip())
    while ".." in s:
        s = s.replace("..", ".")
    s = s.strip(".")
    if not s or not s[0].isalnum():
        s = "item_" + s
    if len(s) > 120:
        h = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:8]
        s = f"{s[:110]}-{h}"
    return s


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


def external_definition_link(site: str, xid: str) -> tuple[str, str, str | None] | None:
    if xid.count("@") == 1:
        xid, fragment = xid.split("@", 1)
    else:
        fragment = None
    xid = xid.strip()
    if site == "arxiv":
        return f"https://arxiv.org/abs/{xid}", f"arXiv:{xid}", fragment
    if site == "doi":
        return f"https://doi.org/{xid}", f"doi:{xid}", fragment
    if site == "groupprops":
        return f"https://groupprops.subwiki.org/wiki/{xid}", f"groupprops:{xid}", fragment
    if site == "href":
        if xid.startswith("{") and xid.endswith("}") and "}{" in xid:
            url, disp = xid[1:-1].split("}{", 1)
            return url.strip(), disp.strip(), fragment
        return None
    if site == "mathlib":
        disp = "mathlib:" + (xid.split("#")[-1] if "#" in xid else xid)
        return f"https://leanprover-community.github.io/mathlib4_docs/Mathlib/{xid}", disp, fragment
    if site == "mathworld":
        return f"https://mathworld.wolfram.com/{xid}.html", f"mathworld:{xid}", fragment
    if site == "mr":
        return f"https://www.ams.org/mathscinet-getitem?mr={xid}", f"MR:{xid}", fragment
    if site == "nlab":
        return f"https://ncatlab.org/nlab/show/{xid.replace(' ', '+')}", f"nlab:{xid}", fragment
    if site == "stacks":
        return f"https://stacks.math.columbia.edu/tag/{xid}", f"stacks:{xid}", fragment
    if site == "wikidata":
        return f"https://www.wikidata.org/wiki/{xid}", f"wikidata:{xid}", fragment
    if site == "wikipedia":
        return f"https://en.wikipedia.org/wiki/{xid}", f"wiki:{xid}", fragment
    if site == "zbl":
        return f"https://zbmath.org/?q={xid}", f"zbl:{xid}", fragment
    return None


def convert_cites_in_prose(text: str) -> str:
    """Convert \\cite{...} using LMFDB's external_definition_link rules."""
    out: list[str] = []
    i = 0
    n = len(text)
    needle = r"\cite"
    while i < n:
        pos = text.find(needle, i)
        if pos == -1:
            out.append(text[i:])
            break
        after = pos + len(needle)
        if after < n and text[after].isalpha():
            out.append(text[i:after])
            i = after
            continue
        j = after
        while j < n and text[j].isspace():
            j += 1
        if j >= n or text[j] != "{":
            out.append(text[i:after])
            i = after
            continue
        bal = read_balanced(text, j, "{", "}")
        if bal is None:
            out.append(text[i:j])
            i = j
            continue
        out.append(text[i:pos])
        raw_cite = re.sub(r"\s+", " ", bal[0]).strip()
        # Handle \cite{\href{url}{label}} (may contain commas inside label)
        if raw_cite.lstrip("\\").startswith("href{"):
            inner_h = raw_cite.lstrip("\\")[4:].strip()
            res = external_definition_link("href", inner_h)
            if res:
                url, disp, frag = res
                out.append(f"[{disp}]({url})" + (f" ({frag})" if frag else ""))
                i = bal[1]
                continue
        parts = [p.strip() for p in raw_cite.split(",") if p.strip()]
        rendered: list[str] = []
        # Re-join accidentally split \href{url}{a, b}
        merged_parts: list[str] = []
        buf = ""
        for p in parts:
            if buf:
                buf += ", " + p
                if buf.count("{") <= buf.count("}"):
                    merged_parts.append(buf)
                    buf = ""
            elif p.lstrip("\\").startswith("href{") and p.count("{") > p.count("}"):
                buf = p
            else:
                merged_parts.append(p)
        if buf:
            merged_parts.append(buf)

        for ref in merged_parts:
            r_clean = ref.strip()
            r_unsl = r_clean.lstrip("\\")
            res = None
            if r_unsl.lower().startswith("href{"):
                res = external_definition_link("href", r_unsl[4:].strip())
            elif re.match(r"^mr:?(\d+)", r_unsl, re.I):
                m_mr = re.match(r"^mr:?(.+)$", r_unsl, re.I)
                assert m_mr is not None
                res = external_definition_link("mr", m_mr.group(1).strip())
            elif ":" in r_unsl:
                site, xid = r_unsl.split(":", 1)
                res = external_definition_link(site.strip().lower(), xid.strip())
            if res:
                url, disp, frag = res
                rendered.append(f"[{disp}]({url})" + (f" ({frag})" if frag else ""))
            else:
                rendered.append(r_clean)
        out.append(", ".join(rendered) if rendered else "")
        i = bal[1]
    return "".join(out)


def split_call_args(arg_str: str) -> tuple[list[str], dict[str, str]]:
    """Parse Python/Jinja macro arguments into (positional_strings, keyword_strings)."""
    args: list[str] = []
    kwargs: dict[str, str] = {}
    i = 0
    n = len(arg_str)
    while i < n:
        while i < n and arg_str[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        # Check keyword name
        m_kw = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*", arg_str[i:])
        key = None
        if m_kw:
            key = m_kw.group(1)
            i += m_kw.end()
        if i >= n:
            break
        if arg_str[i] in ("'", '"'):
            quote = arg_str[i]
            i += 1
            buf: list[str] = []
            while i < n:
                ch = arg_str[i]
                if ch == "\\" and i + 1 < n:
                    nxt = arg_str[i + 1]
                    if nxt in ("'", '"', "\\"):
                        buf.append(nxt)
                    else:
                        buf.append("\\" + nxt)
                    i += 2
                    continue
                if ch == quote:
                    i += 1
                    break
                buf.append(ch)
                i += 1
            val = "".join(buf)
        else:
            start = i
            depth = 0
            while i < n:
                ch = arg_str[i]
                if ch in "([{":
                    depth += 1
                elif ch in ")]}":
                    depth = max(0, depth - 1)
                elif ch == "," and depth == 0:
                    break
                i += 1
            val = arg_str[start:i].strip()
        if key is not None:
            kwargs[key] = val
        else:
            args.append(val)
    return args, kwargs


def resolve_url_for(arg_str: str) -> str:
    pos, kw = split_call_args(arg_str)
    if not pos:
        return "https://www.lmfdb.org/"
    ep = pos[0].strip()
    if ep.startswith("."):
        ep = "knowledge" + ep
    base = URL_FOR_MAP.get(ep)
    if base is None:
        return "https://www.lmfdb.org/"
    if ep in ("abstract.by_label", "number_fields.by_label") and "label" in kw:
        return base + kw["label"].strip()
    if ep == "knowledge.show" and "ID" in kw:
        return base + kw["ID"].strip()
    return base


def strip_jinja_comments_and_conditionals(src: str) -> str:
    # Remove {# ... #} comments
    s = re.sub(r"\{#.*?#\}", "", src, flags=re.S)
    # Convert {% raw %}...{% endraw %} documentation examples into fenced code blocks
    # so macro expansion and prose checks never touch literal Jinja examples.
    s = re.sub(
        r"\{%-?\s*raw\s*-?%\}(.*?)\{%-?\s*endraw\s*-?%\}",
        lambda m: f"\n```jinja\n{m.group(1).strip()}\n```\n",
        s,
        flags=re.S,
    )
    s = re.sub(r"\{%-?\s*(?:end)?raw\s*-?%\}", "", s)

    def eval_if(text: str) -> str:
        pat_inner = re.compile(
            r"\{%-?\s*if\b([^%]*?)-?%\}((?:(?!\{%-?\s*if\b).)*?)(?:\{%-?\s*else\s*-?%\}((?:(?!\{%-?\s*if\b).)*?))?\{%-?\s*endif\s*-?%\}",
            re.S,
        )
        cur = text
        for _ in range(12):
            m = pat_inner.search(cur)
            if not m:
                break
            cond = m.group(1).strip()
            then_b = m.group(2)
            else_b = m.group(3)
            if "not BETA" in cond:
                rep = then_b
            elif cond == "BETA":
                # Keep informative beta prose (e.g. lattice.gram Minkowski reduction) when no else branch exists.
                rep = else_b if else_b is not None else then_b
            elif "_summary is defined" in cond:
                # Preserve static mathematical prose alongside dynamic summary tables (e.g. rcs.cande.lattice).
                stripped_then = re.sub(r"\{\{\s*[A-Za-z0-9_]+_summary(?:\(\))?\s*(?:\|\s*safe)?\s*\}\}", "", then_b).strip()
                if stripped_then and (else_b is None or "more recent version of the LMFDB" in else_b or "only be displayed" in else_b):
                    rep = stripped_then
                else:
                    rep = else_b if else_b is not None else ""
            elif else_b is not None:
                rep = else_b
            else:
                rep = ""
            cur = cur[: m.start()] + rep + cur[m.end() :]
        return cur

    s = eval_if(s)
    # Strip {% set ... %}, {% for ... %}, {% endfor %} statements cleanly (require closing %}).
    s = re.sub(r"\{%-?\s*(?:set|for|endfor|include|from|import)\b.*?%\}", "", s, flags=re.S)
    # Strip remaining zebra-striping {{ row_class.next() }} etc.
    s = re.sub(r'class="\s*\{\{\s*row_class\.next\(\)\s*\}\}\s*"', "", s)
    s = re.sub(r"\{\{\s*row_class\.next\(\)\s*\}\}", "", s)
    return s


def find_jinja_close(src: str, start: int) -> int:
    """Find closing `}}` outside single/double quotes and balanced `{...}` nesting."""
    i = start
    n = len(src)
    quote: str | None = None
    brace_depth = 0
    while i < n:
        ch = src[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "{":
            brace_depth += 1
            i += 1
            continue
        if ch == "}":
            if brace_depth > 0:
                brace_depth -= 1
                i += 1
                continue
            if i + 1 < n and src[i + 1] == "}":
                return i
        i += 1
    return -1


def sanitize_wikilink_label(label: str) -> str:
    """Make a wikilink label safe for autocrank's `[[@self/id|label]]` parser, which rejects
    any literal `[` or `]` inside `[[...]]`. Inside `$...$` math spans rewrite `[`/`]` to
    `\\lbrack`/`\\rbrack` so KaTeX still renders exact brackets; outside math use `(`/`)`."""
    s = re.sub(r"</?(?:em|i|strong|b|code)>", "", label)
    s = s.replace("|", "/").strip()
    if "[" not in s and "]" not in s:
        return s
    parts = re.split(r"(\$[^$]+\$)", s)
    out_p: list[str] = []
    for idx, p in enumerate(parts):
        if idx % 2 == 1:
            inner = p[1:-1]
            inner = inner.replace("[", r"{\lbrack}").replace("]", r"{\rbrack}")
            out_p.append(f"${inner}$")
        else:
            out_p.append(p.replace("[", "(").replace("]", ")"))
    return "".join(out_p)


def expand_jinja_macros(
    src: str,
    id_map: dict[str, str],
    titles: dict[str, str],
    refs_out: list[tuple[str, str, str]],
    is_doc_guide: bool = False,
) -> str:
    """Replace {{ KNOWL(...) }}, {{ KNOWL_INC(...) }}, {{ DEFINES(...) }}, {{ LINK_EXT(...) }},
    and {{ url_for(...) }} with CommonMark + [[@self/<id>|label]] links."""
    # Never expand inside fenced code blocks (such as {% raw %} examples).
    fence_parts = re.split(r"(```[\s\S]*?```)", src)
    if len(fence_parts) > 1:
        return "".join(
            p if idx % 2 == 1 else expand_jinja_macros(p, id_map, titles, refs_out, is_doc_guide=is_doc_guide)
            for idx, p in enumerate(fence_parts)
        )
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        pos = src.find("{{", i)
        if pos == -1:
            out.append(src[i:])
            break
        end = find_jinja_close(src, pos + 2)
        if end == -1:
            out.append(src[i:])
            break
        # Do not touch Jinja examples inside inline backticks in doc guides
        if is_doc_guide and pos > 0 and src[pos - 1] == "`":
            out.append(src[i : end + 2])
            i = end + 2
            continue
        out.append(src[i:pos])
        expr = src[pos + 2 : end].strip()
        # Strip trailing |safe filter
        expr_ns = re.sub(r"\|\s*safe\s*$", "", expr).strip()

        m = re.match(r"^(KNOWL|KNOWL_LINK|KNOWL_INC|DEFINES|LINK_EXT|TEXT_DATA|url_for)\s*\((.*)\)\s*$", expr_ns, re.S)
        if not m:
            # Handle rare dynamic helper expressions like {{ av_data(label) }} or {{ pol2 }}
            if re.match(r"^[A-Za-z0-9_]+_data\b|^[A-Za-z0-9_]+_summary\b|^dyn_gen\b", expr_ns):
                out.append("")
            elif expr_ns in ("name", "report", "pol2", "fragment", "x", "yy"):
                out.append(f"`{expr_ns}`")
            else:
                out.append("")
            i = end + 2
            continue

        fn = m.group(1)
        args_raw = m.group(2)
        pos_args, kw_args = split_call_args(args_raw)

        if fn in ("KNOWL", "KNOWL_LINK", "KNOWL_INC"):
            if not pos_args:
                i = end + 2
                continue
            raw_kid = pos_args[0].strip()
            disp = pos_args[1] if len(pos_args) >= 2 else kw_args.get("title")
            if disp is not None:
                disp = re.sub(r"\s+", " ", disp).strip()
            norm_id = id_map.get(raw_kid)
            fallback_lbl = disp or titles.get(raw_kid) or raw_kid
            safe_lbl = sanitize_wikilink_label(fallback_lbl)
            if norm_id is not None:
                rel = "knowl_inc" if fn == "KNOWL_INC" else "knowl_ref"
                refs_out.append((norm_id, rel, safe_lbl))
                if fn == "KNOWL_INC":
                    out.append(f"\n\n> *Included entry:* [[@self/{norm_id}|{safe_lbl}]]\n\n")
                else:
                    out.append(f"[[@self/{norm_id}|{safe_lbl}]]")
            else:
                # Dangling or excluded upstream target -> emit plain text (zero dangling @self links!)
                if fn == "KNOWL_INC" and kw_args.get("backupid") in id_map:
                    bk = kw_args["backupid"]
                    bnorm = id_map[bk]
                    blbl = sanitize_wikilink_label(disp or titles.get(bk) or bk)
                    refs_out.append((bnorm, "knowl_inc", blbl))
                    out.append(f"\n\n> *Included entry:* [[@self/{bnorm}|{blbl}]]\n\n")
                else:
                    out.append(re.sub(r"</?(?:em|i|strong|b|code)>", "", fallback_lbl).strip())
        elif fn == "DEFINES":
            term = (pos_args[0] if pos_args else kw_args.get("title", "")).strip()
            clar_kid = pos_args[1].strip() if len(pos_args) >= 2 else kw_args.get("clarification_kid")
            if clar_kid and clar_kid in id_map:
                norm_id = id_map[clar_kid]
                safe_term = sanitize_wikilink_label(term)
                refs_out.append((norm_id, "defines_ref", safe_term))
                out.append(f"[[@self/{norm_id}|**{safe_term}**]]")
            else:
                site_labels = {
                    "mathlib": "Mathlib", "stacks": "Stacks", "nlab": "nLab",
                    "wikipedia": "Wikipedia", "wikidata": "Wikidata", "doi": "DOI",
                    "arxiv": "arXiv", "mr": "MR", "zbl": "zbMATH",
                    "mathworld": "MathWorld", "groupprops": "Groupprops",
                }
                ext_links: list[tuple[str, str]] = []
                for site in ("mathlib", "stacks", "nlab", "wikipedia", "groupprops", "mathworld", "wikidata", "doi", "arxiv", "mr", "zbl"):
                    if site in kw_args:
                        res = external_definition_link(site, kw_args[site])
                        if res:
                            ext_links.append((site_labels[site], res[0]))
                if len(ext_links) == 1:
                    out.append(f"[**{term}**]({ext_links[0][1]})")
                elif len(ext_links) > 1:
                    primary = f"[**{term}**]({ext_links[0][1]})"
                    extras = ", ".join(f"[{sl}]({u})" for sl, u in ext_links[1:])
                    out.append(f"{primary} ({extras})")
                else:
                    out.append(f"**{term}**")
        elif fn == "LINK_EXT":
            label = (pos_args[0] if len(pos_args) >= 1 else "").strip()
            url = (pos_args[1] if len(pos_args) >= 2 else "").strip()
            if url.startswith(("http://", "https://")):
                out.append(f"[{label or url}]({url})")
            else:
                out.append(label)
        elif fn == "url_for":
            out.append(resolve_url_for(args_raw))
        elif fn == "TEXT_DATA":
            out.append("")
        i = end + 2
    return "".join(out)


class SimpleHTMLToMarkdown(HTMLParser):
    """Minimal HTML -> CommonMark converter for the HTML subset inside LMFDB knowls
    (tables including unclosed <td>/<th>/<tr> and nested layout tables, ul/ol lists,
    headings, links, em/strong/code/pre, img, sup/sub)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.href_stack: list[str] = []
        self.list_stack: list[tuple[str, int]] = []  # ("ul"|"ol", counter)
        # Stack of active tables; each entry is dict(rows, cur_row, cur_row_is_header, cur_cell, has_subtable)
        self.table_stack: list[dict[str, Any]] = []
        self.in_pre = False
        self.in_sup = False
        self.in_sub = False
        self.ignore_depth = 0
        self.link_text_buf: list[str] | None = None
        self.strip_next_ws = False

    def _cur_tbl(self) -> dict[str, Any] | None:
        return self.table_stack[-1] if self.table_stack else None

    def _emit(self, txt: str) -> None:
        if self.ignore_depth > 0:
            return
        if self.strip_next_ws:
            txt = txt.lstrip(" \t\r\n")
            if not txt:
                return
            self.strip_next_ws = False
        tbl = self._cur_tbl()
        if tbl is not None:
            if tbl["cur_cell"] is not None:
                tbl["cur_cell"].append(txt)
            # Ignore stray whitespace between <table>/<tr>/<td> structural tags
            return
        if self.link_text_buf is not None:
            self.link_text_buf.append(txt)
        else:
            self.out.append(txt)

    def _flush_cell(self, tbl: dict[str, Any]) -> None:
        if tbl["cur_cell"] is None:
            return
        if tbl["cur_row"] is None:
            tbl["cur_row"] = []
        cell = "".join(tbl["cur_cell"]).strip()
        cell = re.sub(r"\s+", " ", cell)
        # Escape literal `|` for GFM tables without breaking `[[@self/id|label]]`
        # (autocrank protects wiki-links before GFM table parsing).
        pieces = re.split(r"(\[\[@self/[^\]]+\]\])", cell)
        cell = "".join(p if i % 2 == 1 else p.replace("|", "\\|") for i, p in enumerate(pieces))
        tbl["cur_row"].append(cell)
        tbl["cur_cell"] = None

    def _flush_row(self, tbl: dict[str, Any]) -> None:
        self._flush_cell(tbl)
        if tbl["cur_row"] is not None:
            if any(c for c in tbl["cur_row"]):
                tbl["rows"].append((tbl["cur_row_is_header"], tbl["cur_row"]))
            tbl["cur_row"] = None
            tbl["cur_row_is_header"] = False

    def _render_table(self, tbl: dict[str, Any]) -> str:
        self._flush_row(tbl)
        rows = tbl["rows"]
        if not rows:
            return ""
        ncols = max(len(r) for _, r in rows)
        lines: list[str] = []
        first_is_hdr, first_row = rows[0]
        if first_is_hdr:
            padded = first_row + [""] * (ncols - len(first_row))
            lines.append("| " + " | ".join(padded) + " |")
            lines.append("| " + " | ".join(["---"] * ncols) + " |")
            start_idx = 1
        else:
            lines.append("| " + " | ".join([""] * ncols) + " |")
            lines.append("| " + " | ".join(["---"] * ncols) + " |")
            start_idx = 0
        for _, row in rows[start_idx:]:
            rp = row + [""] * (ncols - len(row))
            lines.append("| " + " | ".join(rp) + " |")
        return "\n\n" + "\n".join(lines) + "\n\n"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        ad = {k.lower(): (v or "") for k, v in attrs}
        if t in ("script", "style"):
            self.ignore_depth += 1
            return
        if t == "table":
            parent = self._cur_tbl()
            if parent is not None:
                parent["has_subtable"] = True
            self.table_stack.append(
                {"rows": [], "cur_row": None, "cur_row_is_header": False, "cur_cell": None, "has_subtable": False}
            )
            return
        tbl = self._cur_tbl()
        if t == "tr" and tbl is not None:
            self._flush_row(tbl)
            tbl["cur_row"] = []
            tbl["cur_row_is_header"] = False
            return
        if t in ("th", "td") and tbl is not None:
            self._flush_cell(tbl)
            if tbl["cur_row"] is None:
                tbl["cur_row"] = []
            if t == "th":
                tbl["cur_row_is_header"] = True
            tbl["cur_cell"] = []
            return
        if t == "ul":
            self.list_stack.append(("ul", 0))
            self._emit("\n\n")
        elif t == "ol":
            self.list_stack.append(("ol", 0))
            self._emit("\n\n")
        elif t == "li":
            if self.list_stack:
                kind, cnt = self.list_stack[-1]
                indent = "  " * max(0, len(self.list_stack) - 1)
                if kind == "ol":
                    cnt += 1
                    self.list_stack[-1] = (kind, cnt)
                    self._emit(f"\n{indent}{cnt}. ")
                else:
                    self._emit(f"\n{indent}- ")
            else:
                self._emit("\n- ")
            self.strip_next_ws = True
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            lvl = min(6, max(2, int(t[1])))
            self._emit("\n\n" + "#" * lvl + " ")
            self.strip_next_ws = True
        elif t == "p":
            self._emit("\n\n")
        elif t == "br":
            if tbl is not None and tbl["cur_cell"] is not None:
                self._emit(" / ")
            else:
                self._emit("  \n")
        elif t in ("em", "i"):
            self._emit("*")
        elif t in ("strong", "b"):
            self._emit("**")
        elif t == "code":
            if not self.in_pre:
                self._emit("`")
        elif t == "pre":
            self.in_pre = True
            self._emit("\n\n```\n")
        elif t == "a":
            href = ad.get("href", "").strip().strip('"').strip("'")
            if href.startswith("/"):
                href = "https://www.lmfdb.org" + href
            self.href_stack.append(href)
            if tbl is None and self.link_text_buf is None:
                self.link_text_buf = []
            else:
                self._emit("[")
        elif t == "img":
            src = ad.get("src", "").strip()
            if src.startswith("/"):
                src = "https://www.lmfdb.org" + src
            alt = ad.get("alt", "").strip() or "LMFDB figure"
            if src:
                self._emit(f"[{alt}]({src})")
        elif t == "sup":
            self.in_sup = True
        elif t == "sub":
            self.in_sub = True
        elif t == "blockquote":
            self._emit("\n\n> ")
            self.strip_next_ws = True
        elif t == "hr":
            self._emit("\n\n---\n\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style"):
            self.ignore_depth = max(0, self.ignore_depth - 1)
            return
        tbl = self._cur_tbl()
        if t in ("th", "td") and tbl is not None:
            self._flush_cell(tbl)
            return
        if t == "tr" and tbl is not None:
            self._flush_row(tbl)
            return
        if t == "table" and tbl is not None:
            popped = self.table_stack.pop()
            # Unwrap outer layout tables that merely held nested inner tables; emit inner tables directly.
            if not popped["has_subtable"]:
                rendered = self._render_table(popped)
                if rendered:
                    self.out.append(rendered)
            return
        if t in ("ul", "ol"):
            if self.list_stack:
                self.list_stack.pop()
            self._emit("\n\n")
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "blockquote"):
            if tbl is None:
                self._emit("\n\n")
        elif t in ("em", "i"):
            self._emit("*")
        elif t in ("strong", "b"):
            self._emit("**")
        elif t == "code":
            if not self.in_pre:
                self._emit("`")
        elif t == "pre":
            self.in_pre = False
            self._emit("\n```\n\n")
        elif t == "a":
            href = self.href_stack.pop() if self.href_stack else ""
            if self.link_text_buf is not None and tbl is None:
                lbl = re.sub(r"\s+", " ", "".join(self.link_text_buf)).strip()
                self.link_text_buf = None
                if href and href.startswith(("http://", "https://")):
                    self._emit(f"[{lbl or href}]({href})")
                else:
                    self._emit(lbl)
            else:
                if href and href.startswith(("http://", "https://")):
                    self._emit(f"]({href})")
                else:
                    self._emit("]")
        elif t == "sup":
            self.in_sup = False
        elif t == "sub":
            self.in_sub = False

    def handle_data(self, data: str) -> None:
        if self.in_sup:
            mapped = data.translate(SUP_MAP)
            self._emit(mapped if mapped != data else f"^({data})")
        elif self.in_sub:
            mapped = data.translate(SUB_MAP)
            self._emit(mapped if mapped != data else f"_({data})")
        else:
            self._emit(data)

    def handle_entityref(self, name: str) -> None:
        tok = f"&{name};"
        dec = html.unescape(tok)
        # Only decode recognized entities; never invent trailing `;` on bare URL query params.
        self._emit(dec if dec != tok else f"&{name}")

    def handle_charref(self, name: str) -> None:
        self._emit(html.unescape(f"&#{name};"))

    def close(self) -> None:
        super().close()
        while self.table_stack:
            popped = self.table_stack.pop()
            if not popped["has_subtable"]:
                rendered = self._render_table(popped)
                if rendered:
                    self.out.append(rendered)

    def get_text(self) -> str:
        return "".join(self.out)


def decode_html_entities_safe(text: str) -> str:
    if "&" not in text:
        return text
    urls: list[str] = []

    def _mask_url(m: re.Match[str]) -> str:
        urls.append(m.group(0))
        return f"\x00URL{len(urls) - 1}\x00"

    masked = re.sub(r"https?://[^\s)\]>\"']+", _mask_url, text)
    masked = re.sub(r"&#(?:x[0-9a-fA-F]+|\d+);", lambda m: html.unescape(m.group(0)), masked)

    def _unesc_named(m: re.Match[str]) -> str:
        tok = m.group(0)
        dec = html.unescape(tok)
        return dec if dec != tok else tok

    masked = re.sub(r"&[A-Za-z][A-Za-z0-9]{1,12};(?!\s*=)", _unesc_named, masked)
    for idx, u in enumerate(urls):
        masked = masked.replace(f"\x00URL{idx}\x00", u)
    return masked


def convert_html_in_prose(text: str) -> str:
    if "<" not in text and "&" not in text:
        return text
    if not re.search(r"</?(?:a|table|thead|tbody|tr|th|td|ul|ol|li|p|br|div|span|em|strong|b|i|code|pre|h[1-6]|img|sup|sub|blockquote|hr|script|style)\b", text, re.I):
        return decode_html_entities_safe(text)
    # Mask bare Markdown URLs so HTMLParser never parses `&param=val` query strings as HTML entities.
    md_urls: list[str] = []

    def _mask_md_url(m: re.Match[str]) -> str:
        md_urls.append(m.group(0))
        return f"\x00MU{len(md_urls) - 1}\x00"

    protected = re.sub(r"\]\(https?://[^\s)]+\)", _mask_md_url, text)
    parser = SimpleHTMLToMarkdown()
    parser.feed(protected)
    parser.close()
    res = parser.get_text()
    for idx, u in enumerate(md_urls):
        res = res.replace(f"\x00MU{idx}\x00", u)
    return decode_html_entities_safe(res)


def convert_html_with_math_masked(text: str) -> str:
    """Run HTML-to-Markdown across the whole chunk with math/code spans masked so
    `<a href="...">$p$-adic</a>` and `<ol><li>$x$<li>$y$</ol>` parse intact."""
    if "<" not in text and "&" not in text:
        return text
    if not re.search(r"</?(?:a|table|thead|tbody|tr|th|td|ul|ol|li|p|br|div|span|em|strong|b|i|code|pre|h[1-6]|img|sup|sub|blockquote|hr|script|style)\b", text, re.I):
        return text
    masks: list[str] = []

    def _stash(val: str) -> str:
        masks.append(val)
        return f"\x00HM{len(masks) - 1}\x00"

    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "`":
            bt = i
            while bt < n and text[bt] == "`":
                bt += 1
            blen = bt - i
            close = text.find("`" * blen, bt)
            if close != -1:
                out.append(_stash(text[i : close + blen]))
                i = close + blen
                continue
        if ch == "\\" and i + 1 < n and text[i + 1] == "$":
            out.append(text[i : i + 2])
            i += 2
            continue
        if ch == "\\" and text.startswith(r"\begin{", i):
            me = DISPLAY_ENV_RE.match(text, i)
            if me:
                end_tok = f"\\end{{{me.group(1)}{me.group(2)}}}"
                ep = text.find(end_tok, me.end())
                if ep != -1:
                    out.append(_stash(text[i : ep + len(end_tok)]))
                    i = ep + len(end_tok)
                    continue
        if ch == "\\" and i + 1 < n and text[i + 1] == "[":
            ep = text.find(r"\]", i + 2)
            if ep != -1:
                out.append(_stash(text[i : ep + 2]))
                i = ep + 2
                continue
        if ch == "\\" and i + 1 < n and text[i + 1] == "(":
            ep = text.find(r"\)", i + 2)
            if ep != -1:
                out.append(_stash(text[i : ep + 2]))
                i = ep + 2
                continue
        if ch == "$":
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
            if found != -1:
                out.append(_stash(text[i : found + dlen]))
                i = found + dlen
                continue
        out.append(ch)
        i += 1
    converted = convert_html_in_prose("".join(out))
    for idx, val in enumerate(masks):
        converted = converted.replace(f"\x00HM{idx}\x00", val)
    return converted


def expand_param_macro(s: str, cmd: str, n_args: int, fmt_fn: Any) -> str:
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
        j = after
        args: list[str] = []
        ok = True
        for _ in range(n_args):
            while j < n and s[j].isspace():
                j += 1
            if j < n and s[j] == "{":
                bal = read_balanced(s, j, "{", "}")
                if bal is None:
                    ok = False
                    break
                args.append(bal[0])
                j = bal[1]
            elif j < n and n_args == 1:
                args.append(s[j])
                j += 1
            else:
                ok = False
                break
        if ok and len(args) == n_args:
            out.append(s[i:pos])
            out.append(fmt_fn(*args))
            i = j
        else:
            out.append(s[i:after])
            i = after
    return "".join(out)


def has_top_level_newline_cmd(tex: str) -> bool:
    """True when `\\\\` appears at brace/environment depth 0 (outside \\begin{...}...\\end{...})."""
    env_depth = 0
    brace_depth = 0
    i = 0
    n = len(tex)
    while i < n:
        if tex.startswith(r"\begin{", i):
            env_depth += 1
            i += 7
            continue
        if tex.startswith(r"\end{", i):
            env_depth = max(0, env_depth - 1)
            i += 5
            continue
        if tex[i : i + 2] == r"\\":
            if env_depth == 0 and brace_depth == 0:
                return True
            i += 2
            continue
        if tex[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if tex[i] == "{":
            brace_depth += 1
        elif tex[i] == "}":
            brace_depth = max(0, brace_depth - 1)
        i += 1
    return False


def clean_math_span(inner: str, is_display: bool) -> str:
    s = inner
    # Decode numeric HTML entities inside math (e.g. &#1064; -> \text{Ш} for Tate-Shafarevich Sha).
    if "&#" in s:
        s = re.sub(r"&#(?:1064|x428);", r"\\text{Ш}", s, flags=re.I)
        s = re.sub(r"&#(?:x[0-9a-fA-F]+|\d+);", lambda m: html.unescape(m.group(0)), s)
    # Normalize Unicode minus (U+2212) to ASCII `-` before non-ASCII subscript bracing.
    s = s.replace("\u2212", "-")
    # Fix upstream `\langel` typo -> `\langle`.
    s = re.sub(r"\\langel\b", r"\\langle", s)
    # KaTeX v0.16 rejects `\mod^*` (`Got group of unknown type: 'internal'`); rewrite to `\mathbin{\mathrm{mod}}^*`.
    s = re.sub(r"\\mod\s*\^", r"\\mathbin{\\mathrm{mod}}^", s)
    # Brace unbraced font commands inside 1-arg accents (e.g. `\overline\mathbb{Q}` -> `\overline{\mathbb{Q}}`).
    s = re.sub(
        r"(\\(?:overline|underline|widehat|widetilde|hat|tilde|bar|vec))(\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|mathsf|mathit)\{[^{}]*\})",
        r"\1{\2}",
        s,
    )
    # Expand LMFDB parameterized macros (so scope.symbols only holds 0-arg macros)
    if r"\ideal" in s:
        s = expand_param_macro(s, "ideal", 1, lambda a: rf"\mathfrak{{{a}}}")
    if r"\classgroup" in s:
        s = expand_param_macro(s, "classgroup", 1, lambda a: rf"\operatorname{{Cl}}({a})")
    if r"\modstar" in s:
        s = expand_param_macro(s, "modstar", 2, lambda a, b: rf"\left({a}/{b}\right)^\times")
    if r"\card" in s:
        s = expand_param_macro(s, "card", 1, lambda a: rf"\# {a}")
    # Strip \label{...} inside display equations
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    # Wrap accented Latin words inside subscript/superscript braces (`X_{ndép}` -> `X_{\text{ndép}}`)
    # so KaTeX strict mode emits zero `unicodeTextInMathMode` warnings.
    s = re.sub(
        r"([_^])\{([A-Za-z]*[\u00c0-\u024f][A-Za-z\u00c0-\u024f-]*)\}",
        lambda m: f"{m.group(1)}{{\\text{{{m.group(2)}}}}}",
        s,
    )
    # Brace unbraced non-ASCII scripts (`_é` -> `_{\text{é}}`)
    s = re.sub(r"([_^])([^\x00-\x7f])", lambda m: f"{m.group(1)}{{\\text{{{m.group(2)}}}}}", s)
    # Rewrite trailing TeX control space (`\ ` right before end of math span) to `~`
    # so subsequent `.strip()` never leaves a dangling trailing backslash that breaks KaTeX.
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\[ \t]+(?=\s*$)", r"\1~", s)
    if is_display:
        # Collapse blank lines inside display math so CommonMark never splits $$ blocks
        s = re.sub(r"\n[ \t]*\n+", "\n", s).strip()
        # Wrap bare multiline display math (`\\` at top level) in `\begin{gathered}...\end{gathered}`
        # so KaTeX renders line breaks instead of emitting `newLineInDisplayMode` warnings.
        if has_top_level_newline_cmd(s):
            s_trimmed = re.sub(r"(?:\\\\\s*)+$", "", s).strip()
            s = f"\\begin{{gathered}}\n{s_trimmed}\n\\end{{gathered}}"
    return s


def clean_prose_segment(seg: str) -> str:
    s = decode_html_entities_safe(seg)
    # Clean rare raw TeX prose leaks (\textbf{}, \emph{}, \textit{}, \ref{}, etc.)
    s = re.sub(r"\\textbf\{([^{}]*)\}", r"**\1**", s)
    s = re.sub(r"\\(?:emph|textit)\{([^{}]*)\}", r"*\1*", s)
    s = re.sub(r"\{\\it\s+([^{}]*)\}", r"*\1*", s)
    s = re.sub(r"\{\\bf\s+([^{}]*)\}", r"**\1**", s)
    s = re.sub(r"\\linebreak\b", "  \n", s)
    # Convert TeX accents in prose
    for src_seq, dst_ch in (
        (r'\"o', "ö"), (r'\"{o}', "ö"), (r'\"O', "Ö"), (r'\"{O}', "Ö"),
        (r'\"u', "ü"), (r'\"{u}', "ü"), (r'\"U', "Ü"), (r'\"{U}', "Ü"),
        (r'\"a', "ä"), (r'\"{a}', "ä"), (r'\"A', "Ä"), (r'\"{A}', "Ä"),
        (r'\"e', "ë"), (r'\"{e}', "ë"), (r'\"i', "ï"), (r'\"{i}', "ï"),
        (r"\'e", "é"), (r"\'{e}", "é"), (r"\'E", "É"), (r"\'{E}", "É"),
        (r"\'a", "á"), (r"\'{a}", "á"), (r"\'o", "ó"), (r"\'{o}", "ó"),
        (r"\'u", "ú"), (r"\'{u}", "ú"), (r"\'i", "í"), (r"\'{i}", "í"),
        (r"\'I", "Í"), (r"\`e", "è"), (r"\`{e}", "è"), (r"\`a", "à"),
        (r"\`{a}", "à"), (r"\c{c}", "ç"), (r"\v{s}", "š"), (r"\v{c}", "č"),
        (r"\v{C}", "Č"),
    ):
        s = s.replace(src_seq, dst_ch)
    s = s.replace("``", '"').replace("''", '"')
    # Rewrite stray raw markdown links produced by old knowls with literal [[...]]? No, keep [[@self/...]] intact.
    return s


DISPLAY_ENV_RE = re.compile(r"\\begin\{(equation|align|eqnarray|gather|multline)(\*?)\}")


def convert_knowl_body(
    raw: str,
    id_map: dict[str, str],
    titles: dict[str, str],
    refs_out: list[tuple[str, str, str]],
    is_doc_guide: bool = False,
) -> str:
    """Mode-aware pipeline: strip Jinja -> expand KNOWL/DEFINES/LINK_EXT/url_for ->
    split code fences & math vs prose -> clean each mode separately."""
    if not raw:
        return ""
    s = clean_ctrl(raw)
    s = strip_jinja_comments_and_conditionals(s)
    # Remove HTML <!-- ... --> comments
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    # Expand Jinja knowl/link macros and \cite{...} before math splitting so links/labels
    # containing inline math (e.g. \cite{href{...}{$X_0(37)$}}) never split mid-command.
    s = expand_jinja_macros(s, id_map, titles, refs_out, is_doc_guide=is_doc_guide)
    s = convert_cites_in_prose(s)
    # Unwrap nested inline `$X$` inside `\text{$X$rest}` (e.g. gl2.cartan `\Aut_{\text{$R$-module}}`)
    # so `$` scanning never splits outer math spans in half.
    s = re.sub(r"\\text\{\$([^$\n{}]+)\$([^{}$]*)\}", r"{\1\\text{\2}}", s)
    # Run HTML-to-Markdown across each non-fenced block with math/code masked so inline
    # `<a href="...">$p$-adic</a>` and `<ol><li>$x$<li>$y$</ol>` preserve list & link state.
    fence_parts = re.split(r"(```[\s\S]*?```)", s)
    fence_parts = [p if idx % 2 == 1 else convert_html_with_math_masked(p) for idx, p in enumerate(fence_parts)]
    out_chunks: list[str] = []

    for idx, chunk in enumerate(fence_parts):
        if idx % 2 == 1:
            out_chunks.append(chunk)
            continue
        # Split inline backticks vs non-code ONLY for HTML safety?
        # Simpler: scan sequentially handling backticks, display envs, \[, \(, $$, $, and prose.
        sub_out: list[str] = []
        prose_start = 0
        i = 0
        n = len(chunk)

        def flush_prose(end_idx: int) -> None:
            if end_idx > prose_start:
                sub_out.append(clean_prose_segment(chunk[prose_start:end_idx]))

        while i < n:
            ch = chunk[i]
            # Inline code span `...`
            if ch == "`":
                bt_end = i
                while bt_end < n and chunk[bt_end] == "`":
                    bt_end += 1
                bt_len = bt_end - i
                close = chunk.find("`" * bt_len, bt_end)
                if close != -1:
                    flush_prose(i)
                    sub_out.append(chunk[i : close + bt_len])
                    i = close + bt_len
                    prose_start = i
                    continue
                i = bt_end
                continue

            # Escaped dollar \$
            if ch == "\\" and i + 1 < n and chunk[i + 1] == "$":
                i += 2
                continue

            # Display math environments \begin{equation[*]|align[*]|...}
            if ch == "\\" and chunk.startswith(r"\begin{", i):
                me = DISPLAY_ENV_RE.match(chunk, i)
                if me:
                    base = me.group(1)
                    full = base + me.group(2)
                    end_tok = f"\\end{{{full}}}"
                    end_pos = chunk.find(end_tok, me.end())
                    if end_pos != -1:
                        flush_prose(i)
                        inner = clean_math_span(chunk[me.end() : end_pos], True)
                        if base == "equation":
                            sub_out.append(f"\n\n$$\n{inner}\n$$\n\n")
                        else:
                            star = "align*" if base in ("align", "eqnarray") else f"{base}*"
                            sub_out.append(f"\n\n$$\n\\begin{{{star}}}\n{inner}\n\\end{{{star}}}\n$$\n\n")
                        i = end_pos + len(end_tok)
                        prose_start = i
                        continue

            # Display math \[ ... \]
            if ch == "\\" and i + 1 < n and chunk[i + 1] == "[":
                end_pos = chunk.find(r"\]", i + 2)
                if end_pos != -1:
                    flush_prose(i)
                    inner = clean_math_span(chunk[i + 2 : end_pos], True)
                    sub_out.append(f"\n\n$$\n{inner}\n$$\n\n")
                    i = end_pos + 2
                    prose_start = i
                    continue

            # Inline math \( ... \)
            if ch == "\\" and i + 1 < n and chunk[i + 1] == "(":
                end_pos = chunk.find(r"\)", i + 2)
                if end_pos != -1:
                    flush_prose(i)
                    inner = clean_math_span(chunk[i + 2 : end_pos], False).strip()
                    sub_out.append(f"${inner}$" if inner else "")
                    i = end_pos + 2
                    prose_start = i
                    continue

            # Display math $$ ... $$ or inline math $ ... $
            if ch == "$":
                is_disp = i + 1 < n and chunk[i + 1] == "$"
                dlen = 2 if is_disp else 1
                j = i + dlen
                found = -1
                while j < n:
                    if chunk[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    if is_disp:
                        if j + 1 < n and chunk[j] == "$" and chunk[j + 1] == "$":
                            found = j
                            break
                    else:
                        if chunk[j] == "$":
                            found = j
                            break
                    j += 1
                if found != -1:
                    raw_inner = chunk[i + dlen : found]
                    # Guard against prose currency like "$5 and $10" or accidental mismatched $
                    flush_prose(i)
                    inner = clean_math_span(raw_inner, is_disp)
                    if is_disp:
                        sub_out.append(f"\n\n$$\n{inner}\n$$\n\n")
                    else:
                        lead = " " if raw_inner[:1].isspace() else ""
                        trail = " " if raw_inner[-1:].isspace() else ""
                        trimmed = inner.strip()
                        sub_out.append(f"{lead}${trimmed}${trail}" if trimmed else (lead or trail))
                    i = found + dlen
                    prose_start = i
                    continue
                # Unclosed stray $ -> escape so spool lint stays balanced
                flush_prose(i)
                sub_out.append(r"\$\$" if is_disp else r"\$")
                i += dlen
                prose_start = i
                continue

            i += 1
        flush_prose(n)
        out_chunks.append("".join(sub_out))

    res = "".join(out_chunks)
    # Never leave a blockquote leader `> ` directly before a fenced code block (breaks CommonMark/lint fence toggles).
    res = re.sub(r"(?m)^>[ \t]*(```)", r"\n\1", res)
    # Remove any accidental residual unclosed <div>/<span> wrappers or literal raw HTML comments
    res = re.sub(r"\n{3,}", "\n\n", res).strip()
    # Fix any stray unmatched ``` fence (e.g. from incomplete HTML <pre> or doc example)
    if res.count("```") % 2 == 1:
        res += "\n```"
    return res


def clean_title(raw_title: str, fallback: str) -> str:
    t = clean_ctrl(raw_title or "")
    t = convert_html_in_prose(t)
    t = re.sub(r"\s+", " ", t).strip()
    # Convert \(...\) in titles to $...$
    t = re.sub(r"\\\((.+?)\\\)", r"$\1$", t)
    # Clean stray quotes or HTML leaks
    if t.count("$") % 2 == 1:
        t = t.replace("$", r"\$")
    return t or fallback


def knowl_locator(row: dict[str, Any], norm_id: str) -> str:
    ktype = row["type"]
    raw_id = row["id"]
    if ktype == 2:
        if raw_id.startswith("tables."):
            return f"{raw_id} · Database Schema › Tables"
        parts = raw_id.split(".", 2)
        tbl = parts[1] if len(parts) >= 2 else "unknown"
        return f"{raw_id} · Database Schema › {tbl}"
    cat = row.get("cat") or raw_id.split(".")[0]
    domain, default_sub = CAT_TO_DOMAIN.get(cat, ("General", cat))
    parts = raw_id.split(".")
    if ktype in (1, -1):
        sub = "Landmark Examples"
    elif cat == "ec" and len(parts) >= 2 and parts[1] == "q":
        sub = "Over Q"
    elif cat == "ec" and len(parts) >= 2 and parts[1] == "nf":
        sub = "Over Number Fields"
    elif cat == "rcs" and len(parts) >= 2:
        sub_map = {
            "source": "Sources",
            "rigor": "Reliability",
            "comp": "Completeness",
            "ack": "Acknowledgments",
            "cande": "Completeness & Extent",
            "history": "History",
        }
        sub = sub_map.get(parts[1], default_sub)
    else:
        sub = default_sub
    short_id = raw_id if len(raw_id) <= 44 else norm_id[:44]
    return f"{short_id} · {domain} › {sub}"


def knowl_url(raw_id: str) -> str:
    return f"https://www.lmfdb.org/knowledge/show/{raw_id}"


def annotation_object_url(raw_id: str) -> str | None:
    stem = re.sub(r"\.(top|bottom)$", "", raw_id)
    for rx, tmpl in URL_FROM_KNOWL:
        m = rx.match(stem)
        if m:
            return tmpl.format(*m.groups())
    return None


def fmt_bool(v: Any) -> str:
    if v is True:
        return "yes"
    if v is False:
        return "no"
    return "unknown"


def fmt_list_short(v: Any, limit: int = 12) -> str:
    if not v:
        return "none"
    items = [str(x) for x in v]
    if len(items) <= limit:
        return ", ".join(items)
    return ", ".join(items[:limit]) + f", ... ({len(items)} total)"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_spool_records(
    cache_dir: Path,
    version: str,
    built_at: str,
    include_columns: bool,
    include_tables: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records: list[dict[str, Any]] = []
    stats: dict[str, Any] = {"excluded_knowls": [], "tables_included": {}, "knowls_by_domain": Counter()}

    records.append(
        {
            "record": "manifest",
            "name": "lmfdb",
            "kind": "corpus",
            "version": version,
            "built_at": built_at,
            "cite_key": "lmfdb",
            "citation": "The LMFDB Collaboration, The L-functions and Modular Forms Database (CC-BY-SA 4.0)",
            "bibtex": (
                "@misc{lmfdb,\n"
                "  shorthand    = {LMFDB},\n"
                "  author       = {The {LMFDB Collaboration}},\n"
                "  title        = {The {L}-functions and modular forms database},\n"
                "  howpublished = {\\url{https://www.lmfdb.org}},\n"
                "  year         = {2026},\n"
                "  note         = {CC-BY-SA 4.0; exported from devmirror.lmfdb.xyz},\n"
                "}"
            ),
            "url_template": "https://www.lmfdb.org/{slug}",
            "locator_template": "{id}",
        }
    )
    records.append(
        {
            "record": "scope",
            "scope_id": "root",
            "standing_assumptions": (
                "Encyclopedic knowls and compact classification tables exported from the LMFDB "
                "(CC-BY-SA 4.0). Number fields have standard signatures $(r_1, r_2)$, elliptic curves "
                "use minimal Weierstrass models over $\\Q$ or number fields, modular forms use "
                "standard $q = e^{2\\pi i z}$ expansions, and finite groups use SmallGroup-inspired "
                "LMFDB labels `order.counter`."
            ),
            "defaults": {
                "license": "CC-BY-SA-4.0",
                "q_expansion": "exp(2*pi*i*z)",
            },
            "symbols": [
                {"stem": st, "tex": tx, "typst": ty, "definition": df}
                for st, tx, ty, df in LMFDB_SYMBOLS
            ],
        }
    )

    survey = json.loads((cache_dir / "survey.json").read_text(encoding="utf-8"))
    live_tables = {t["name"] for t in survey.get("meta_tables", [])}
    raw_knowls = load_jsonl(cache_dir / "kwl_knowls.jsonl")

    # Select Layer 1 knowls
    kept_knowls: list[dict[str, Any]] = []
    for row in raw_knowls:
        rid = row["id"]
        ktype = row["type"]
        if rid in EXCLUDED_KNOWL_IDS:
            stats["excluded_knowls"].append((rid, "internal_or_scratch"))
            continue
        if ktype == 2:
            if not include_columns:
                stats["excluded_knowls"].append((rid, "type2_disabled"))
                continue
            if rid.startswith("tables."):
                tname = rid.split(".", 1)[1]
                if tname not in live_tables or is_junk_table(tname):
                    stats["excluded_knowls"].append((rid, "defunct_or_test_table"))
                    continue
            elif rid.startswith("columns."):
                parts = rid.split(".", 2)
                if len(parts) < 3 or parts[1] not in live_tables or is_junk_table(parts[1]):
                    stats["excluded_knowls"].append((rid, "defunct_or_test_column"))
                    continue
        kept_knowls.append(row)

    # Pre-assign deterministic case-insensitively unique IDs for Layer 1 + Layer 2 so
    # `idx_items_id_nocase` never collides and cross-links never dangle.
    used_ids: set[str] = set()
    used_ids_lower: set[str] = set()
    id_map: dict[str, str] = {}
    titles: dict[str, str] = {}
    for row in kept_knowls:
        rid = row["id"]
        # Disambiguate columns.lfunc_lfunctions.A2..A10 (arithmetic) vs a2..a10 (analytic).
        if re.fullmatch(r"columns\.lfunc_lfunctions\.A\d+", rid):
            base = sanitize_id(rid.replace(".A", ".arith_A"))
        else:
            base = sanitize_id(rid)
        cand = base
        if cand in used_ids or cand.lower() in used_ids_lower:
            h = hashlib.sha256(rid.encode("utf-8")).hexdigest()[:6]
            cand = f"{base[:113]}-{h}"
        used_ids.add(cand)
        used_ids_lower.add(cand.lower())
        id_map[rid] = cand
        titles[rid] = clean_title(row.get("title") or "", rid)

    # Pre-load Layer 2 table sets so we can cross-link between Layer 1 and Layer 2!
    tdir = cache_dir / "tables"
    st0_rows = load_jsonl(tdir / "gps_st0.jsonl") if include_tables else []
    st_rows = load_jsonl(tdir / "gps_st_w1.jsonl") if include_tables else []
    gfam_rows = load_jsonl(tdir / "gps_families.jsonl") if include_tables else []
    grp_rows = load_jsonl(tdir / "gps_groups_curated.jsonl") if include_tables else []
    trans_rows = load_jsonl(tdir / "gps_transitive_d12.jsonl") if include_tables else []
    gmod_rows = load_jsonl(tdir / "gps_gmodules.jsonl") if include_tables else []
    hgcwa_comp_rows = load_jsonl(tdir / "hgcwa_complete.jsonl") if include_tables else []
    hgcwa_fam_rows = load_jsonl(tdir / "hgcwa_families.jsonl") if include_tables else []
    smf_fam_rows = load_jsonl(tdir / "smf_families.jsonl") if include_tables else []
    smf_dim_rows = load_jsonl(tdir / "smf_dims.jsonl") if include_tables else []
    shim_rows = load_jsonl(tdir / "shimura_curves.jsonl") if include_tables else []
    hgm_rows = load_jsonl(tdir / "hgm_motives.jsonl") if include_tables else []
    cp_rows = load_jsonl(tdir / "cluster_pictures.jsonl") if include_tables else []
    belyi_rows = load_jsonl(tdir / "belyi_passports_d6.jsonl") if include_tables else []
    hmf_rows = load_jsonl(tdir / "hmf_fields.jsonl") if include_tables else []
    lfunc_rs_rows = load_jsonl(tdir / "lfunc_rs_knowls.jsonl") if include_tables else []
    inv_db_rows = load_jsonl(tdir / "inv_dbs.jsonl") if include_tables else []
    inv_tbl_rows = load_jsonl(tdir / "inv_tables.jsonl") if include_tables else []
    ncmf_rows = load_jsonl(tdir / "noncong_modular_form.jsonl") if include_tables else []
    halfmf_rows = load_jsonl(tdir / "halfmf_forms.jsonl") if include_tables else []

    st0_ids = {r["label"]: sanitize_id(f"st0:{r['label']}") for r in st0_rows}
    st_ids = {r["label"]: sanitize_id(f"st:{r['label']}") for r in st_rows}
    grp_ids = {r["label"]: sanitize_id(f"grp:{r['label']}") for r in grp_rows}
    trans_ids = {r["label"]: sanitize_id(f"gg:{r['label']}") for r in trans_rows}

    emitted_links: list[dict[str, Any]] = []
    emitted_deps: list[dict[str, Any]] = []
    emitted_ext: list[dict[str, Any]] = []

    def add_link(src: str, dst: str, rel: str, anchor: str) -> None:
        if src != dst:
            emitted_links.append(
                {
                    "record": "link",
                    "from_id": src,
                    "to_id": dst,
                    "relation": rel,
                    "anchor_text": anchor[:120],
                }
            )

    def add_dep(src: str, dst: str) -> None:
        if src != dst:
            emitted_deps.append({"record": "dep", "from_id": src, "to_id": dst})

    def add_ext(item_id: str, auth: str, key: str) -> None:
        if key:
            emitted_ext.append(
                {
                    "record": "external_ref",
                    "item_id": item_id,
                    "authority": auth,
                    "ref_key": key,
                }
            )

    # Emit Layer 1: Knowls
    for row in kept_knowls:
        rid = row["id"]
        nid = id_map[rid]
        ktype = row["type"]
        title = titles[rid]
        refs_out: list[tuple[str, str, str]] = []
        body_md = convert_knowl_body(
            row.get("content") or "",
            id_map,
            titles,
            refs_out,
            is_doc_guide=(rid.startswith("doc.knowl")),
        )
        if not body_md.strip():
            body_md = f"LMFDB knowl `{rid}` ({title})."

        if ktype == 0:
            kind = "entry"
        elif ktype in (1, -1):
            kind = "remark"
        else:
            kind = "definition" if rid.startswith("tables.") else "column"

        notes_lines: list[str] = []
        status_lbl = "reviewed" if row.get("status") == 1 else "beta"
        notes_lines.append(f"LMFDB knowl `{rid}` ({status_lbl}). [View on LMFDB]({knowl_url(rid)})")
        obj_url = annotation_object_url(rid) if ktype in (1, -1) else None
        if obj_url:
            notes_lines.append(f"Object page: [{obj_url}]({obj_url})")
        # Cross-link column knowls to their parent table knowl
        if ktype == 2 and rid.startswith("columns."):
            tbl = rid.split(".", 2)[1]
            parent_kid = f"tables.{tbl}"
            if parent_kid in id_map:
                notes_lines.append(f"Table: [[@self/{id_map[parent_kid]}|{titles[parent_kid]}]]")
                add_link(nid, id_map[parent_kid], "schema_table", tbl)
        # Cross-link object annotations directly into Layer 2 classification items
        if ktype in (1, -1):
            stem = re.sub(r"\.(top|bottom)$", "", rid)
            if stem.startswith("st_group.") and stem[9:] in st_ids:
                tgt = st_ids[stem[9:]]
                notes_lines.append(f"Classification record: [[@self/{tgt}|Sato-Tate group {stem[9:]}]]")
                add_link(nid, tgt, "annotates", stem[9:])
            elif stem.startswith("group.abstract.") and stem[15:] in grp_ids:
                tgt = grp_ids[stem[15:]]
                notes_lines.append(f"Classification record: [[@self/{tgt}|Abstract group {stem[15:]}]]")
                add_link(nid, tgt, "annotates", stem[15:])
            elif stem.startswith("gg.") and stem[3:].upper() in trans_ids:
                tgt = trans_ids[stem[3:].upper()]
                notes_lines.append(f"Classification record: [[@self/{tgt}|Galois group {stem[3:].upper()}]]")
                add_link(nid, tgt, "annotates", stem[3:].upper())

        if row.get("defines"):
            defs = [
                decode_html_entities_safe(
                    clean_ctrl(
                        re.sub(
                            r"\[\[@self/[^|\]]+\|([^\]]+)\]\]",
                            r"\1",
                            expand_jinja_macros(str(d), id_map, titles, []),
                        )
                    )
                )
                for d in row["defines"]
                if d and len(str(d)) < 120
            ]
            defs = [re.sub(r"\s+", " ", d).strip() for d in defs if d.strip()]
            if defs and ktype == 0:
                notes_lines.append("Defines: " + ", ".join(defs[:15]))

        aliases: list[str] = [rid]
        if row.get("source_name") and ktype == 2:
            aliases.append(str(row["source_name"]))
        if nid != rid:
            aliases.append(nid)

        loc = knowl_locator(row, nid)
        domain = loc.split(" · ", 1)[1].split(" › ", 1)[0]
        stats["knowls_by_domain"][domain] += 1

        records.append(
            {
                "record": "item",
                "id": nid,
                "slug": f"knowledge/show/{rid}",
                "kind": kind,
                "title": title,
                "statement": body_md,
                "proof": "",
                "notes": decode_html_entities_safe(clean_ctrl("\n\n".join(notes_lines))),
                "scope_id": "root",
                "locator": loc,
                "aliases": list(dict.fromkeys(aliases)),
                "state": "corpus",
            }
        )
        add_ext(nid, "lmfdb_knowl", rid)
        seen_l: set[tuple[str, str]] = set()
        seen_d: set[str] = set()
        for dst, rel, anchor in refs_out:
            if (dst, rel) not in seen_l:
                seen_l.add((dst, rel))
                add_link(nid, dst, rel, anchor)
            if rel in ("knowl_inc", "defines_ref") and dst not in seen_d:
                seen_d.add(dst)
                add_dep(nid, dst)

    if not include_tables:
        records.extend(emitted_deps)
        records.extend(emitted_links)
        records.extend(emitted_ext)
        return records, stats

    def emit_table_item(
        iid: str,
        kind: str,
        title: str,
        stmt: str,
        notes: str,
        locator: str,
        aliases: list[str],
        ext_key: str | None = None,
        url_slug: str | None = None,
    ) -> None:
        if url_slug is None:
            m_u = re.search(r"https://www\.lmfdb\.org/([^\s)\]]+)", notes)
            url_slug = m_u.group(1) if m_u else "api/"
        records.append(
            {
                "record": "item",
                "id": iid,
                "slug": url_slug,
                "kind": kind,
                "title": clean_ctrl(title),
                "statement": clean_ctrl(stmt),
                "proof": "",
                "notes": clean_ctrl(notes),
                "scope_id": "root",
                "locator": clean_ctrl(locator),
                "aliases": list(dict.fromkeys(a for a in aliases if a)),
                "state": "corpus",
            }
        )
        if ext_key:
            add_ext(iid, "lmfdb_object", ext_key)

    def fmt_val(v: Any) -> str:
        return "—" if v is None else f"`{v}`"

    def fmt_schur(sm: Any) -> str:
        if sm is None:
            return "—"
        if not sm:
            return "trivial"
        return "$" + r" \times ".join(f"C_{{{d}}}" for d in sm) + "$"

    def fmt_comp_factors(cf: Any) -> str:
        if not cf:
            return "trivial"
        return ", ".join(grp_link(x) for x in cf)

    def fmt_grp_nullable(lbl: Any, order: Any) -> str:
        if lbl:
            return f"{grp_link(lbl)} (order `{order}`)" if order is not None else grp_link(lbl)
        if order is not None:
            return f"unlabeled (order `{order}`)"
        return "—"

    def fmt_gmod_gens(gens: Any) -> list[str]:
        if not gens or not isinstance(gens, list):
            return []
        out_l = ["", "Generators:", ""]
        for entry in gens[:12]:
            if isinstance(entry, list) and len(entry) == 2:
                perm = re.sub(r"\s+", "", str(entry[0]))
                mat = entry[1]
                out_l.append(f"- `{perm}` $\\mapsto$ `{mat}`")
            else:
                out_l.append(f"- `{entry}`")
        if len(gens) > 12:
            out_l.append(f"- ... ({len(gens)} total)")
        return out_l

    def fmt_gg_quotients(entries: Any, src_iid: str) -> str:
        if not entries or not isinstance(entries, list):
            return "none"
        parts_s = []
        for e in entries:
            if isinstance(e, list) and len(e) >= 3 and isinstance(e[1], list) and len(e[1]) == 2:
                ord_q, nt, mult = e[0], e[1], e[2]
                qlbl = f"{nt[0]}T{nt[1]}"
                if qlbl in trans_ids:
                    qdisp = f"[[@self/{trans_ids[qlbl]}|{qlbl}]]"
                    add_link(src_iid, trans_ids[qlbl], "quotient", qlbl)
                else:
                    qdisp = f"`{qlbl}`"
                msuf = f" (×{mult})" if mult and mult > 1 else ""
                parts_s.append(f"{qdisp} [ord `{ord_q}`]{msuf}")
            else:
                parts_s.append(f"`{e}`")
        return ", ".join(parts_s)

    def fmt_gg_subfields(entries: Any, src_iid: str) -> str:
        if not entries or not isinstance(entries, list):
            return "none"
        parts_s = []
        for e in entries:
            if isinstance(e, list) and len(e) >= 2 and isinstance(e[0], list) and len(e[0]) == 2:
                nt, mult = e[0], e[1]
                slbl = f"{nt[0]}T{nt[1]}"
                if slbl in trans_ids:
                    sdisp = f"[[@self/{trans_ids[slbl]}|{slbl}]]"
                    add_link(src_iid, trans_ids[slbl], "subfield_group", slbl)
                else:
                    sdisp = f"`{slbl}`"
                msuf = f" (×{mult})" if mult and mult > 1 else ""
                parts_s.append(f"{sdisp}{msuf}")
            else:
                parts_s.append(f"`{e}`")
        return ", ".join(parts_s)

    st0_pretty_map = {r["label"]: (r.get("pretty") or r.get("name") or r["label"]) for r in st0_rows}
    st_old_to_new = {r["old_label"]: r["label"] for r in st_rows if r.get("old_label")}

    def resolve_st_ref(raw_ref: str) -> str:
        if raw_ref in st_ids:
            return raw_ref
        return st_old_to_new.get(raw_ref, raw_ref)

    # Layer 2.1: Sato-Tate identity components (gps_st0, 25 rows)
    for r in st0_rows:
        lbl = r["label"]
        iid = st0_ids[lbl]
        pretty = r.get("pretty") or r.get("name") or lbl
        desc = (r.get("description") or "").replace("&0,\\\\", "&0\\\\")
        if desc:
            desc = f"${desc}$"
        lines = [
            f"Connected Sato-Tate identity component ${pretty}$ (label `{lbl}`).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Weight | {r.get('weight')} |",
            f"| Degree | {r.get('degree')} |",
            f"| Real dimension | {r.get('real_dimension')} |",
        ]
        if desc:
            lines.append(f"| Matrix description | {desc} |")
        if r.get("symplectic_form"):
            lines.append(f"| Symplectic form | ${r['symplectic_form']}$ |")
        if r.get("hodge_circle"):
            lines.append(f"| Hodge circle | ${r['hodge_circle']}$ |")
        stmt = "\n".join(lines)
        notes = f"Source table: `gps_st0`. [Sato-Tate groups on LMFDB](https://www.lmfdb.org/SatoTateGroup/)"
        if "st_group.identity_component" in id_map:
            notes += f"\n\nKnowl: [[@self/{id_map['st_group.identity_component']}|Identity component of a Sato-Tate group]]"
            add_link(iid, id_map["st_group.identity_component"], "definition_ref", "identity component")
        emit_table_item(
            iid,
            "entry",
            f"Sato-Tate identity component {r.get('name') or lbl}",
            stmt,
            notes,
            f"{lbl} · Sato-Tate Groups › Identity Components",
            [lbl, r.get("name") or "", f"st0 {lbl}"],
            f"gps_st0:{lbl}",
        )
    stats["tables_included"]["gps_st0"] = len(st0_rows)

    # Layer 2.2: Genus 1, 2, 3 Sato-Tate groups (gps_st WHERE weight = 1, 465 rows)
    genus_label = {2: "Genus 1 (degree 2)", 4: "Genus 2 (degree 4)", 6: "Genus 3 (degree 6)"}
    for r in st_rows:
        lbl = r["label"]
        iid = st_ids[lbl]
        deg = r.get("degree")
        st0_lbl = r.get("st0_label")
        cg_lbl = r.get("component_group")
        st0_disp = f"${st0_pretty_map[st0_lbl]}$" if st0_lbl in st0_pretty_map else str(r.get("identity_component") or st0_lbl)
        st0_txt = f"[[@self/{st0_ids[st0_lbl]}|{st0_disp}]]" if st0_lbl in st0_ids else f"`{r.get('identity_component') or st0_lbl}`"
        cg_txt = f"[[@self/{grp_ids[cg_lbl]}|{cg_lbl}]]" if cg_lbl in grp_ids else f"`{cg_lbl}`"
        n_comp = r.get("components")
        comp_noun = "component" if n_comp == 1 else "components"
        pretty = r.get("pretty") or r.get("name") or lbl
        lines = [
            f"Sato-Tate group ${pretty}$ (label `{lbl}`, {genus_label.get(deg, f'degree {deg}')}).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Identity component ($\\mathrm{{ST}}^0$) | {st0_txt} |",
            f"| Component group ($G/G^0$) | {cg_txt} ({n_comp} {comp_noun}) |",
            f"| Real dimension | {fmt_val(r.get('real_dimension'))} |",
            f"| Rational / Maximal | {fmt_bool(r.get('rational'))} / {fmt_bool(r.get('maximal'))} |",
            f"| Trace zero density | {fmt_val(r.get('trace_zero_density'))} |",
            f"| Moments ($M_2[a_1], M_4[a_1], M_1[a_2]$) | {fmt_val(r.get('second_trace_moment'))}, {fmt_val(r.get('fourth_trace_moment'))}, {fmt_val(r.get('first_a2_moment'))} |",
        ]
        if r.get("zvector"):
            lines.append(f"| $z$-vector | `{r['zvector']}` |")
        if r.get("moments"):
            m_lines = []
            for row_m in r["moments"][:3]:
                if isinstance(row_m, list) and row_m:
                    m_lines.append(f"${row_m[0]}$: `{row_m[1:9]}`")
            if m_lines:
                lines.append("| Moment sequences (first 8) | " + "; ".join(m_lines) + " |")
        sub_resolved = [resolve_st_ref(s) for s in (r.get("subgroups") or [])]
        sup_resolved = [resolve_st_ref(s) for s in (r.get("supgroups") or [])]
        if sub_resolved:
            sub_links = [f"[[@self/{st_ids[s]}|{s}]]" if s in st_ids else f"`{s}`" for s in sub_resolved[:20]]
            lines.append("| Maximal subgroups | " + ", ".join(sub_links) + (" ..." if len(sub_resolved) > 20 else "") + " |")
        if sup_resolved:
            sup_links = [f"[[@self/{st_ids[s]}|{s}]]" if s in st_ids else f"`{s}`" for s in sup_resolved[:20]]
            lines.append("| Minimal supergroups | " + ", ".join(sup_links) + (" ..." if len(sup_resolved) > 20 else "") + " |")

        if st0_lbl in st0_ids:
            add_link(iid, st0_ids[st0_lbl], "identity_component", st0_lbl)
        if cg_lbl in grp_ids:
            add_link(iid, grp_ids[cg_lbl], "component_group", cg_lbl)
        for s in sub_resolved:
            if s in st_ids:
                add_link(iid, st_ids[s], "subgroup", s)
        for s in sup_resolved:
            if s in st_ids:
                add_link(iid, st_ids[s], "supgroup", s)

        notes = f"Source table: `gps_st` (weight 1). [View on LMFDB](https://www.lmfdb.org/SatoTateGroup/{lbl})"
        if r.get("old_label"):
            notes += f"\n\nFormer label: `{r['old_label']}`."
        aliases = [lbl, r.get("name") or "", r.get("old_label") or ""]
        emit_table_item(
            iid,
            "entry",
            f"Sato-Tate group {lbl} ({r.get('name') or lbl})",
            "\n".join(lines),
            notes,
            f"{lbl} · Sato-Tate Groups › {genus_label.get(deg, 'Classification')}",
            aliases,
            f"st_group:{lbl}",
        )
    stats["tables_included"]["gps_st (weight=1)"] = len(st_rows)

    # Layer 2.3: Group families (gps_families, 66 rows)
    for r in gfam_rows:
        fam = r["family"]
        iid = sanitize_id(f"gfam:{fam}")
        tex_pat = r.get("tex_name") or fam
        lines = [
            f"Finite group family **{r.get('name') or fam}** (code `{fam}`).",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| TeX pattern | `{tex_pat}` |",
            f"| Magma constructor | `{r.get('magma_cmd') or 'none'}` |",
            f"| Priority | `{r.get('priority')}` |",
        ]
        if r.get("input"):
            lines.extend(["", "Input regex:", "", "```text", str(r["input"]), "```"])
        notes = "Source table: `gps_families`. [Abstract groups on LMFDB](https://www.lmfdb.org/Groups/Abstract/)"
        kn = r.get("knowl")
        if kn:
            for cand in (f"group.{kn}", kn):
                if cand in id_map:
                    notes += f"\n\nKnowl: [[@self/{id_map[cand]}|{titles[cand]}]]"
                    add_link(iid, id_map[cand], "definition_ref", cand)
                    break
        emit_table_item(
            iid,
            "definition",
            f"Group family: {r.get('name') or fam} ({fam})",
            "\n".join(lines),
            notes,
            f"{fam} · Abstract Groups › Families",
            [fam, r.get("name") or ""],
            f"gps_families:{fam}",
        )
    stats["tables_included"]["gps_families"] = len(gfam_rows)

    # Layer 2.4: Curated finite abstract groups (512 rows: order<=63, non-abelian simple, quasisimple<=200, almost_simple<=500)
    def grp_link(lbl: Any) -> str:
        if not lbl:
            return "none"
        s = str(lbl)
        return f"[[@self/{grp_ids[s]}|{s}]]" if s in grp_ids else f"`{s}`"

    for r in grp_rows:
        lbl = r["label"]
        iid = grp_ids[lbl]
        tex = r.get("tex_name") or r.get("name") or lbl
        elem_val = r.get("elementary")
        is_brauer_elem = isinstance(elem_val, int) and elem_val > 1
        is_pgroup = (r.get("order") or 1) > 1 and isinstance(r.get("pgroup"), int) and r.get("pgroup") > 1
        props = [
            p
            for flag, p in (
                (r.get("abelian"), "abelian"),
                (r.get("cyclic"), "cyclic"),
                (is_brauer_elem, f"elementary ($p \\mid {elem_val}$)" if is_brauer_elem else ""),
                (is_pgroup, f"${r.get('pgroup')}$-group" if is_pgroup else ""),
                (r.get("nilpotent"), "nilpotent"),
                (r.get("supersolvable"), "supersolvable"),
                (r.get("solvable"), "solvable"),
                (r.get("metabelian"), "metabelian"),
                (r.get("metacyclic"), "metacyclic"),
                (r.get("perfect"), "perfect"),
                (r.get("simple"), "simple"),
                (r.get("almost_simple"), "almost simple"),
                (r.get("quasisimple"), "quasisimple"),
                (r.get("dihedral"), "dihedral"),
                (r.get("rational"), "rational"),
            )
            if flag
        ]
        dl_str = "not solvable" if not r.get("solvable") else fmt_val(r.get("derived_length"))
        nc_raw = r.get("nilpotency_class")
        nc_str = "not nilpotent" if nc_raw == -1 else fmt_val(nc_raw)
        lines = [
            f"Finite abstract group ${tex}$ (LMFDB label `{lbl}`, order `{r.get('order')}`).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Order / Exponent | `{r.get('order')}` / `{r.get('exponent')}` |",
            f"| Properties | {', '.join(props) if props else 'none'} |",
            f"| Generators / Rank | {fmt_val(r.get('ngens'))} / {fmt_val(r.get('rank'))} |",
            f"| Center $Z(G)$ | {fmt_grp_nullable(r.get('center_label'), r.get('center_order'))} |",
            f"| Derived subgroup $[G,G]$ | {grp_link(r.get('commutator_label'))} |",
            f"| Abelianization $G^{{\\mathrm{{ab}}}}$ | {grp_link(r.get('abelian_quotient'))} |",
            f"| Frattini $\\Phi(G)$ / $G/\\Phi(G)$ | {grp_link(r.get('frattini_label'))} / {grp_link(r.get('frattini_quotient'))} |",
            f"| $\\Aut(G)$ / $\\Out(G)$ | {fmt_grp_nullable(r.get('aut_group'), r.get('aut_order'))} / {fmt_grp_nullable(r.get('outer_group'), r.get('outer_order'))} |",
            f"| Conjugacy classes / Subgroups / Normal | {fmt_val(r.get('number_conjugacy_classes'))} / {fmt_val(r.get('number_subgroups'))} / {fmt_val(r.get('number_normal_subgroups'))} |",
            f"| Derived length / Nilpotency class | {dl_str} / {nc_str} |",
            f"| Composition factors | {fmt_comp_factors(r.get('composition_factors'))} |",
        ]
        if r.get("schur_multiplier") is not None:
            lines.append(f"| Schur multiplier | {fmt_schur(r['schur_multiplier'])} |")
        if r.get("permutation_degree") is not None or r.get("transitive_degree") is not None:
            lines.append(f"| Min permutation / transitive degree | {fmt_val(r.get('permutation_degree'))} / {fmt_val(r.get('transitive_degree'))} |")

        for field_name, rel in (
            ("center_label", "center"),
            ("commutator_label", "derived_subgroup"),
            ("abelian_quotient", "abelianization"),
            ("frattini_label", "frattini_subgroup"),
            ("frattini_quotient", "frattini_quotient"),
            ("aut_group", "aut_group"),
            ("outer_group", "out_group"),
        ):
            tgt = r.get(field_name)
            if tgt in grp_ids:
                add_link(iid, grp_ids[tgt], rel, str(tgt))
        seen_cf: set[str] = set()
        for cf_lbl in (r.get("composition_factors") or []):
            if cf_lbl in grp_ids and cf_lbl not in seen_cf:
                seen_cf.add(cf_lbl)
                add_link(iid, grp_ids[cf_lbl], "composition_factor", str(cf_lbl))

        sub_ch = "Simple & Landmark Groups" if (r.get("simple") and not r.get("abelian")) else "Small Groups (order < 64)"
        notes = f"Source table: `gps_groups` (curated slice: order $\\le 63$, non-abelian simple, quasisimple $\\le 200$, almost simple $\\le 500$). [View on LMFDB](https://www.lmfdb.org/Groups/Abstract/{lbl})"
        if r.get("old_label"):
            notes += f"\n\nFormer label: `{r['old_label']}`."
        emit_table_item(
            iid,
            "entry",
            f"Abstract group {lbl} ({r.get('name') or lbl}, order {r.get('order')})",
            "\n".join(lines),
            notes,
            f"{lbl} · Abstract Groups › {sub_ch}",
            [lbl, r.get("name") or "", r.get("old_label") or ""],
            f"group.abstract:{lbl}",
        )
    stats["tables_included"]["gps_groups (curated)"] = len(grp_rows)

    # Layer 2.5: Transitive Galois groups of degree <= 12 (475 rows)
    for r in trans_rows:
        lbl = r["label"]
        iid = trans_ids[lbl]
        pretty = r.get("pretty") or r.get("name") or lbl
        abs_lbl = r.get("abstract_label")
        abs_txt = grp_link(abs_lbl)
        if abs_lbl in grp_ids:
            add_link(iid, grp_ids[abs_lbl], "abstract_group", str(abs_lbl))
        props = [
            p
            for flag, p in (
                (r.get("ab") == 1, "abelian"),
                (r.get("cyc") == 1, "cyclic"),
                (r.get("solv") == 1, "solvable"),
                (r.get("prim") == 1, "primitive"),
                (r.get("arith_equiv") == 1, "arithmetically equivalent pair"),
            )
            if flag
        ]
        raw_pretty = r.get("pretty")
        if raw_pretty:
            pretty_clean = str(raw_pretty).strip()
            if not (pretty_clean.startswith("$") and pretty_clean.endswith("$")) and any(c in pretty_clean for c in ("_", "^", "\\")):
                pretty_clean = f"${pretty_clean}$"
        else:
            pretty_clean = f"`{r.get('name') or lbl}`"
        nilp_raw = r.get("nilpotency")
        nilp_str = "not nilpotent" if nilp_raw == -1 else fmt_val(nilp_raw)
        gap_id = (r.get("gapidfull") or "").strip()
        abs_cell = f"{abs_txt} (GAP `{gap_id}`)" if gap_id else abs_txt
        lines = [
            f"Transitive permutation / Galois group {pretty_clean} (label `{lbl}`, degree `{r.get('n')}`, order `{r.get('order')}`).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Abstract group | {abs_cell} |",
            f"| Parity / Transitivity | {fmt_val(r.get('parity'))} / {fmt_val(r.get('transitivity'))} |",
            f"| Properties | {', '.join(props) if props else 'none'} |",
            f"| Nilpotency class | {nilp_str} |",
            f"| Conjugacy classes | {fmt_val(r.get('num_conj_classes'))} |",
            f"| Malle invariants $(a^{{-1}}, b, c, d)$ | {fmt_val(r.get('malle_ainv'))}, {fmt_val(r.get('malle_b'))}, {fmt_val(r.get('malle_c'))}, {fmt_val(r.get('malle_d'))} |",
        ]
        if r.get("quotients"):
            lines.append(f"| Quotients ({len(r['quotients'])}) | {fmt_gg_quotients(r['quotients'], iid)} |")
        if r.get("subfields"):
            lines.append(f"| Subfield types ({len(r['subfields'])}) | {fmt_gg_subfields(r['subfields'], iid)} |")
        notes = f"Source table: `gps_transitive` (degree $n \\le 12$). [View on LMFDB](https://www.lmfdb.org/GaloisGroup/{lbl})"
        emit_table_item(
            iid,
            "entry",
            f"Galois group {lbl} ({r.get('name') or lbl})",
            "\n".join(lines),
            notes,
            f"{lbl} · Galois Groups › Degree {r.get('n')}",
            [lbl, r.get("name") or "", f"{r.get('n')}t{r.get('t')}"],
            f"gg:{lbl}",
        )
    stats["tables_included"]["gps_transitive (n<=12)"] = len(trans_rows)

    # Layer 2.6: Small Galois modules (gps_gmodules, 73 rows)
    for r in gmod_rows:
        code = f"{r['n']}T{r['t']}.{r['dim']}.{r['index']}"
        iid = sanitize_id(f"gmod:{code}")
        gg_lbl = f"{r['n']}T{r['t']}"
        gg_txt = f"[[@self/{trans_ids[gg_lbl]}|{gg_lbl}]]" if gg_lbl in trans_ids else f"`{gg_lbl}`"
        if gg_lbl in trans_ids:
            add_link(iid, trans_ids[gg_lbl], "galois_group", gg_lbl)
        comp_raw = r.get("complete")
        comp_str = "unknown" if comp_raw is None else ("complete" if comp_raw > 0 else "partial")
        stmt_lines = [
            f"Galois module **{r.get('name') or code}** over {gg_txt} "
            f"(dimension `{r.get('dim')}`, index `{r.get('index')}`, status: {comp_str})."
        ]
        stmt_lines.extend(fmt_gmod_gens(r.get("gens")))
        stmt = "\n".join(stmt_lines)
        emit_table_item(
            iid,
            "example",
            f"Galois module {code} ({r.get('name') or code})",
            stmt,
            f"Source table: `gps_gmodules`. [Galois group {gg_lbl}](https://www.lmfdb.org/GaloisGroup/{gg_lbl})",
            f"{code} · Galois Groups › Galois Modules",
            [code, r.get("name") or ""],
            f"gps_gmodules:{code}",
        )
    stats["tables_included"]["gps_gmodules"] = len(gmod_rows)

    # Layer 2.7: Higher-genus curves with automorphisms (hgcwa_complete 14, hgcwa_families 42)
    for r in hgcwa_comp_rows:
        g = r["genus"]
        iid = sanitize_id(f"hgcwa:g{g}")
        stmt = (
            f"Completeness summary for curves of genus $g = {g}$ with nontrivial automorphisms.\n\n"
            "| Field | Value |\n| --- | --- |\n"
            f"| Families count | `{r.get('num_families')}` |\n"
            f"| Refined passports | `{r.get('num_refined_pp')}` |\n"
            f"| Generating vectors | `{r.get('num_gen_vectors')}` |\n"
            f"| Unique groups | `{r.get('num_unique_groups')}` |\n"
            f"| $g_0 > 0$ computed | `{r.get('g0_gt0_compute')}` |\n"
            f"| Topological / braid computed | `{r.get('top_braid_compute')}` |"
        )
        emit_table_item(
            iid,
            "entry",
            f"Curves with automorphisms completeness: genus {g}",
            stmt,
            "Source table: `hgcwa_complete`. [Curves with automorphisms on LMFDB](https://www.lmfdb.org/HigherGenus/C/Aut/)",
            f"genus-{g} · Algebraic Geometry & Curves › Curves with Automorphisms",
            [f"hgcwa genus {g}"],
            f"hgcwa_complete:{g}",
        )
    stats["tables_included"]["hgcwa_complete"] = len(hgcwa_comp_rows)

    for r in hgcwa_fam_rows:
        lbl = r["label"]
        iid = sanitize_id(f"hgcwa_f:{lbl}")
        grp = r.get("group")
        if grp in grp_ids:
            add_link(iid, grp_ids[grp], "aut_group", str(grp))
        stmt = (
            f"Family `{lbl}` of genus $g = {r.get('genus')}$ curves with automorphism group {grp_link(grp)} "
            f"(order `{r.get('group_order')}`, quotient genus $g_0 = {r.get('g0')}$, dimension `{r.get('dim')}`, "
            f"signature `{r.get('signature')}`, branching points $r = {r.get('r')}$)."
        )
        emit_table_item(
            iid,
            "entry",
            f"Curve automorphism family {lbl} (genus {r.get('genus')})",
            stmt,
            f"Source table: `hgcwa_families`. [Curves with automorphisms on LMFDB](https://www.lmfdb.org/HigherGenus/C/Aut/{lbl})",
            f"{lbl} · Algebraic Geometry & Curves › Curves with Automorphisms",
            [lbl],
            f"hgcwa_families:{lbl}",
        )
    stats["tables_included"]["hgcwa_families"] = len(hgcwa_fam_rows)

    # Layer 2.8: Siegel modular form families (14) & dimension formulas (72)
    for r in smf_fam_rows:
        name = r["name"]
        iid = sanitize_id(f"smf_f:{name}")
        latex_n = r.get("latex_name") or name
        dim_args = r.get("dim_args_default")
        if isinstance(dim_args, dict):
            dim_args_str = ", ".join(f"`{k} = {v}`" for k, v in sorted(dim_args.items()))
        else:
            dim_args_str = fmt_val(dim_args)
        stmt = (
            f"Siegel modular form space ${latex_n}$ (degree `{r.get('degree')}`, internal name `{name}`).\n\n"
            f"Default dimension arguments: {dim_args_str}."
        )
        emit_table_item(
            iid,
            "definition",
            f"Siegel modular form space {r.get('plain_name') or name}",
            stmt,
            "Source table: `smf_families`. [Siegel modular forms on LMFDB](https://www.lmfdb.org/ModularForm/GSp/Q/)",
            f"{name} · Modular Forms & Curves › Siegel Modular Forms",
            [name, r.get("plain_name") or ""],
            f"smf_families:{name}",
        )
    stats["tables_included"]["smf_families"] = len(smf_fam_rows)

    for idx_s, r in enumerate(smf_dim_rows):
        key_s = f"{r.get('group')}-{r.get('space')}-{r.get('sym_power')}-{idx_s}"
        iid = sanitize_id(f"smf_d:{key_s}")
        desc = clean_ctrl(r.get("description") or "").replace("\\\\ge", r"\ge").replace("\\\\le", r"\le")
        lines = [
            f"Siegel modular form dimension formula: **{r.get('title') or r.get('space')}** for `{r.get('group')}` (space `{r.get('space')}`).",
            "",
        ]
        if desc:
            lines.append(convert_knowl_body(desc, id_map, titles, []))
            lines.append("")
        if r.get("author"):
            lines.append(f"Author: {r['author']}.")
        series_cols = [k for k in ("6", "51", "42", "411", "33", "321", "3111", "222", "2211", "21111", "111111") if r.get(k)]
        if series_cols:
            lines.append("")
            lines.append("| Partition | Generating series (truncated if long) |")
            lines.append("| --- | --- |")
            for k in series_cols:
                val = str(r[k])
                if len(val) > 160:
                    val = val[:157] + "..."
                lines.append(f"| `{k}` | `{val}` |")
        emit_table_item(
            iid,
            "entry",
            f"SMF dimension series: {r.get('group')} ({r.get('space')})",
            "\n".join(lines),
            "Source table: `smf_dims`. [Siegel modular forms on LMFDB](https://www.lmfdb.org/ModularForm/GSp/Q/)",
            f"{r.get('group')} · Modular Forms & Curves › Siegel Modular Forms",
            [f"smf_dims {r.get('group')} {r.get('space')}"],
            f"smf_dims:{key_s}",
        )
    stats["tables_included"]["smf_dims"] = len(smf_dim_rows)

    # Layer 2.9: Shimura curves (deduplicated by label; upstream table has 1 exact duplicate row)
    seen_shim: set[str] = set()
    shim_kept = 0
    for r in shim_rows:
        lbl = r["label"]
        if lbl in seen_shim:
            continue
        seen_shim.add(lbl)
        shim_kept += 1
        iid = sanitize_id(f"shim:{lbl}")
        lines = [
            f"Shimura curve `{lbl}` (discriminant $D = {r.get('disc')}$, level $N = {r.get('level')}$, genus $g = {r.get('genus')}$).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Atkin-Lehner group / orders | `{r.get('atkin_lehner')}` |",
        ]
        if r.get("model"):
            lines.append(f"| Model | `{r['model']}` |")
        emit_table_item(
            iid,
            "entry",
            f"Shimura curve {lbl} (genus {r.get('genus')})",
            "\n".join(lines),
            f"Source table: `shimura_curves`. [Shimura curves knowl on LMFDB](https://www.lmfdb.org/knowledge/show/shimcurve)",
            f"{lbl} · Modular Forms & Curves › Shimura Curves",
            [lbl],
            f"shimura_curves:{lbl}",
        )
    stats["tables_included"]["shimura_curves"] = shim_kept

    # Layer 2.10: Hypergeometric motives (285 rows)
    for r in hgm_rows:
        lbl = r["label"]
        iid = sanitize_id(f"hgm:{lbl}")
        lines = [
            f"Hypergeometric motive `{lbl}` (weight `{r.get('weight')}`, conductor `{r.get('cond')}`, sign `{r.get('sign')}`).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Parameters $(A, B)$ | $A = {r.get('A')}$, $B = {r.get('B')}$ |",
            f"| Hodge vector | `{r.get('hodge')}` |",
            f"| Central value | {fmt_val(r.get('centralval'))} |",
            f"| Cyclotomic params $(C_2, C_3, C_5, C_7)$ | {fmt_val(r.get('C2'))}, {fmt_val(r.get('C3'))}, {fmt_val(r.get('C5'))}, {fmt_val(r.get('C7'))} |",
        ]
        if r.get("req") is not None:
            lines.append(f"| Required field / degree `req` | `{r['req']}` |")
        if r.get("A2"):
            lines.append(f"| Wild $2$-adic parameter `A2` | `{r['A2']}` |")
        emit_table_item(
            iid,
            "entry",
            f"Hypergeometric motive {lbl}",
            "\n".join(lines),
            f"Source table: `hgm_motives`. [View on LMFDB](https://www.lmfdb.org/Motive/Hypergeometric/Q/{lbl})",
            f"{lbl} · Hypergeometric Motives › Motives",
            [lbl],
            f"hgm:{lbl}",
        )
    stats["tables_included"]["hgm_motives"] = len(hgm_rows)

    # Layer 2.11: Cluster pictures (279 rows)
    for r in cp_rows:
        raw_lbl = r["label"]
        iid = sanitize_id(f"cp:{raw_lbl}")
        stmt = (
            f"Genus {r.get('genus')} cluster picture `{raw_lbl}`.\n\n"
            "| Invariant | Value |\n| --- | --- |\n"
            f"| Size / Depth | `{r.get('size')}` / `{r.get('depth')}` |\n"
            f"| Potential toric rank | `{r.get('potential_toric_rank')}` |\n"
            f"| Potential good reduction | {fmt_bool(r.get('potential_good_reduction'))} |\n"
            f"| Potential good Jacobian reduction | {fmt_bool(r.get('potential_good_jacobian_reduction'))} |"
        )
        emit_table_item(
            iid,
            "entry",
            f"Cluster picture {raw_lbl} (genus {r.get('genus')})",
            stmt,
            f"Source table: `cluster_pictures`. [Cluster pictures knowl on LMFDB](https://www.lmfdb.org/knowledge/show/ag.cluster_picture)",
            f"{raw_lbl} · Algebraic Geometry & Curves › Cluster Pictures",
            [raw_lbl],
            f"cluster_picture:{raw_lbl}",
        )
    stats["tables_included"]["cluster_pictures"] = len(cp_rows)

    # Layer 2.12: Low-degree Belyi map passports (deg <= 6, 107 rows)
    geom_name = {"S": "spherical", "E": "Euclidean", "H": "hyperbolic"}
    for r in belyi_rows:
        plbl = r["plabel"]
        iid = sanitize_id(f"belyi_p:{plbl}")
        gtype = geom_name.get(str(r.get("geomtype")), str(r.get("geomtype")))
        gg_lbl = str(r.get("group") or "")
        gg_txt = f"[[@self/{trans_ids[gg_lbl]}|{gg_lbl}]]" if gg_lbl in trans_ids else f"`{gg_lbl}`"
        if gg_lbl in trans_ids:
            add_link(iid, trans_ids[gg_lbl], "monodromy_group", gg_lbl)
        lines = [
            f"Belyi map passport `{plbl}` (degree `{r.get('deg')}`, genus `{r.get('g')}`, {gtype} geometry).",
            "",
            "| Invariant | Value |",
            "| --- | --- |",
            f"| Monodromy group | {gg_txt} |",
            f"| Ramification orders $(a, b, c)$ | `{r.get('abc')}` |",
            f"| Partitions $(\\lambda_0, \\lambda_1, \\lambda_\\infty)$ | `{r.get('lambdas')}` |",
            f"| Passport size / Galois orbits | `{r.get('pass_size')}` / `{r.get('num_orbits')}` |",
            f"| Max degree of field of moduli | `{r.get('maxdegbf')}` |",
            f"| Primitive | {fmt_bool(r.get('is_primitive'))} (primitivization: `{r.get('primitivization') or 'self'}`) |",
        ]
        emit_table_item(
            iid,
            "entry",
            f"Belyi passport {plbl} (deg {r.get('deg')}, g={r.get('g')})",
            "\n".join(lines),
            f"Source table: `belyi_passports` (degree $\\le 6$). [View on LMFDB](https://www.lmfdb.org/Belyi/{plbl})",
            f"{plbl} · Belyi Maps › Passports (deg <= 6)",
            [plbl, r.get("BelyiDB_plabel") or ""],
            f"belyi_passport:{plbl}",
        )
    stats["tables_included"]["belyi_passports (deg<=6)"] = len(belyi_rows)

    # Layer 2.13: Totally real fields with Hilbert modular forms (400 rows)
    for r in hmf_rows:
        lbl = r["label"]
        iid = sanitize_id(f"hmf_f:{lbl}")
        stmt = (
            f"Totally real number field `{lbl}` in the Hilbert modular forms database "
            f"(degree `{r.get('degree')}`, discriminant `{r.get('discriminant')}`, narrow class number `{r.get('narrow_class_no')}`)."
        )
        emit_table_item(
            iid,
            "entry",
            f"Hilbert modular form base field {lbl}",
            stmt,
            f"Source table: `hmf_fields`. [Number field {lbl}](https://www.lmfdb.org/NumberField/{lbl})",
            f"{lbl} · Modular Forms & Curves › Hilbert Base Fields",
            [lbl],
            f"hmf_fields:{lbl}",
        )
    stats["tables_included"]["hmf_fields"] = len(hmf_rows)

    # Layer 2.14: Noncongruence (6) and Half-integral weight (3) landmark forms
    for r in ncmf_rows:
        lbl = r["label"]
        iid = sanitize_id(f"ncmf:{lbl}")
        stmt = (
            f"Noncongruence modular form `{lbl}` in space `{r.get('mf_space')}` "
            f"(weight `{r.get('weight')}`, cusp width `{r.get('cusp_width')}`, valuation `{r.get('valuation')}`, field `{r.get('K')}`, $u = {r.get('u_str')}$)."
        )
        emit_table_item(
            iid,
            "example",
            f"Noncongruence modular form {lbl}",
            stmt,
            "Source table: `noncong_modular_form`.",
            f"{lbl} · Modular Forms & Curves › Noncongruence Forms",
            [lbl],
            f"noncong_modular_form:{lbl}",
        )
    stats["tables_included"]["noncong_modular_form"] = len(ncmf_rows)

    for r in halfmf_rows:
        lbl = r["label"]
        iid = sanitize_id(f"halfmf:{lbl}")
        stmt = (
            f"Half-integral weight modular form space `{lbl}` "
            f"(level `{r.get('level')}`, weight `{r.get('weight')}/2`, character `{r.get('character')}`, dim `{r.get('dim')}`, theta dim `{r.get('dimtheta')}`)."
        )
        emit_table_item(
            iid,
            "example",
            f"Half-integral weight modular form space {lbl}",
            stmt,
            "Source table: `halfmf_forms`.",
            f"{lbl} · Modular Forms & Curves › Half-Integral Weight Forms",
            [lbl],
            f"halfmf_forms:{lbl}",
        )
    stats["tables_included"]["halfmf_forms"] = len(halfmf_rows)

    # Layer 2.15: L-function provenance registry (lfunc_rs_knowls, 6 rows)
    for r in lfunc_rs_rows:
        key = r["load_key"]
        iid = sanitize_id(f"lfunc_rs:{key}")
        lines = [f"L-function provenance and rigor mapping for load key `{key}`.", ""]
        for col in ("source", "reliability", "completeness", "acknowledgments"):
            tgt_k = r.get(col)
            if tgt_k and tgt_k in id_map:
                lines.append(f"- **{col.title()}:** [[@self/{id_map[tgt_k]}|{titles[tgt_k]}]]")
                add_link(iid, id_map[tgt_k], f"lfunc_{col}", tgt_k)
            elif tgt_k:
                lines.append(f"- **{col.title()}:** `{tgt_k}`")
        emit_table_item(
            iid,
            "entry",
            f"L-function provenance: {key}",
            "\n".join(lines),
            "Source table: `lfunc_rs_knowls`.",
            f"{key} · L-Functions › Provenance & Rigor",
            [key],
            f"lfunc_rs_knowls:{key}",
        )
    stats["tables_included"]["lfunc_rs_knowls"] = len(lfunc_rs_rows)

    # Layer 2.16: Database inventory overview (1 master overview item + inv_dbs + inv_tables)
    mt = sorted(survey.get("meta_tables", []), key=lambda x: (-(x["total"] or 0), x["name"]))
    inv_lines = [
        "Complete snapshot of LMFDB PostgreSQL table row counts recorded in `meta_tables` (read-only mirror `devmirror.lmfdb.xyz`).",
        "",
        "| Table | Rows | Label column |",
        "| --- | --- | --- |",
    ]
    for t in mt:
        tot = f"{t['total']:,}" if t.get("total") is not None else "unknown"
        tname = t["name"]
        tk = f"tables.{tname}"
        t_disp = f"[[@self/{id_map[tk]}|{tname}]]" if tk in id_map else f"`{tname}`"
        inv_lines.append(f"| {t_disp} | {tot} | `{t.get('label_col') or '-'}` |")
    emit_table_item(
        "meta:inventory",
        "entry",
        "LMFDB database inventory and table row counts",
        "\n".join(inv_lines),
        "Source table: `meta_tables`. [API stats on LMFDB](https://www.lmfdb.org/api/stats)",
        "meta:inventory · Completeness & Sources › Database Inventory",
        ["meta_tables", "lmfdb inventory", "row counts", "database overview"],
        "meta_tables:inventory",
    )
    for t in mt:
        tk = f"tables.{t['name']}"
        if tk in id_map:
            add_link("meta:inventory", id_map[tk], "lists_table", t["name"])

    for r in inv_db_rows:
        nm = r["name"]
        iid = sanitize_id(f"inv_db:{nm}")
        stmt = f"LMFDB database group **{r.get('nice_name') or nm}** (prefix `{nm}`)."
        emit_table_item(
            iid,
            "entry",
            f"LMFDB database: {r.get('nice_name') or nm}",
            stmt,
            "Source table: `inv_dbs`.",
            f"{nm} · Completeness & Sources › Database Inventory",
            [nm, r.get("nice_name") or ""],
            f"inv_dbs:{nm}",
        )
    stats["tables_included"]["inv_dbs"] = len(inv_db_rows)

    for r in inv_tbl_rows:
        nm = r["name"]
        iid = sanitize_id(f"inv_tbl:{nm}")
        stmt = f"LMFDB inventory table **{r.get('nice_name') or nm}** (`{nm}`, last scanned `{r.get('scan_date')}`)."
        notes_raw = r.get("NOTES")
        if isinstance(notes_raw, dict) and notes_raw.get("description"):
            stmt += "\n\n" + convert_knowl_body(str(notes_raw["description"]), id_map, titles, [])
        tk = f"tables.{nm}"
        if tk in id_map:
            add_link(iid, id_map[tk], "describes_table", nm)
            stmt += f"\n\nSchema knowl: [[@self/{id_map[tk]}|{titles[tk]}]]"
        emit_table_item(
            iid,
            "entry",
            f"Inventory table: {r.get('nice_name') or nm} ({nm})",
            stmt,
            "Source table: `inv_tables`.",
            f"{nm} · Completeness & Sources › Database Inventory",
            [nm, r.get("nice_name") or ""],
            f"inv_tables:{nm}",
        )
    stats["tables_included"]["inv_tables"] = len(inv_tbl_rows)

    records.extend(emitted_deps)
    records.extend(emitted_links)
    records.extend(emitted_ext)
    return records, stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert cached LMFDB knowls and classification tables to autocrank spool JSONL.")
    ap.add_argument("cache_dir", type=Path, help="Path to local LMFDB cache directory")
    ap.add_argument("-o", "--out", type=Path, help="Output JSONL file (defaults to stdout)")
    ap.add_argument("--version", default="2026-12-26-devmirror", help="Spool version tag")
    ap.add_argument("--timestamp", default="2026-12-26T00:00:00Z", help="Deterministic built_at ISO-8601 timestamp")
    ap.add_argument("--no-columns", action="store_true", help="Exclude type=2 tables.* and columns.* schema knowls")
    ap.add_argument("--no-tables", action="store_true", help="Exclude Layer 2 classification tables")
    ap.add_argument("--stats-json", type=Path, help="Optional path to write conversion statistics JSON")
    args = ap.parse_args()

    records, stats = build_spool_records(
        cache_dir=args.cache_dir,
        version=args.version,
        built_at=args.timestamp,
        include_columns=not args.no_columns,
        include_tables=not args.no_tables,
    )

    out_stream = args.out.open("w", encoding="utf-8") if args.out else sys.stdout
    for rec in records:
        out_stream.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if args.out:
        out_stream.close()

    n_items = sum(1 for r in records if r["record"] == "item")
    n_deps = sum(1 for r in records if r["record"] == "dep")
    n_links = sum(1 for r in records if r["record"] == "link")
    n_ext = sum(1 for r in records if r["record"] == "external_ref")
    sys.stderr.write(
        f"[convert-lmfdb] items={n_items} deps={n_deps} links={n_links} ext_refs={n_ext} "
        f"excluded_knowls={len(stats['excluded_knowls'])}\n"
    )
    if args.stats_json:
        out_stats = {
            "items": n_items,
            "deps": n_deps,
            "links": n_links,
            "external_refs": n_ext,
            "excluded_knowls_count": len(stats["excluded_knowls"]),
            "excluded_knowls_sample": stats["excluded_knowls"][:30],
            "tables_included": stats["tables_included"],
            "knowls_by_domain": dict(sorted(stats["knowls_by_domain"].items(), key=lambda x: -x[1])),
            "symbols_count": len(LMFDB_SYMBOLS),
        }
        args.stats_json.write_text(json.dumps(out_stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
