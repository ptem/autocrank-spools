#!/usr/bin/env python3
"""
Generator for the @qseries-modern JSONL interchange stream (77 items, 7 chapters).
All concrete q-series identities, asymptotics, modular transformations, radial limits,
knot expansions, dilogarithm values, and congruences match verify_identities.py.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

OUT_DIR = Path(__file__).parent
JSONL_PATH = OUT_DIR / "qseries-modern.jsonl"
VERIFY_RESULTS = json.loads((OUT_DIR / "verify_results.json").read_text(encoding="utf-8"))

MANIFEST = {
    "record": "manifest",
    "name": "qseries-modern",
    "kind": "corpus",
    "version": "2026-12-26-v2.0-w1.2",
    "built_at": "2026-12-26T00:00:00Z",
    "cite_key": "qseries-modern-spool",
    "citation": (
        "Modern q-Series Reference Pack (@qseries-modern): Habiro Ring, Mock Modular & "
        "Appell-Lerch Theory, Quantum Modular Forms, Nahm Sums, Modern Partition Advances, "
        "Quasimodular Partition q-Brackets & q-MZVs, and 3D Enumerative q-Series "
        "(compiled from verified primary literature, 1988-2026)"
    ),
    "bibtex": (
        "@misc{qseries-modern-spool,\n"
        "  title = {Modern $q$-Series Reference Pack (@qseries-modern)},\n"
        "  howpublished = {autocrank corpus spool (77 items across 7 chapters)},\n"
        "  year = {2026},\n"
        "  note = {Habiro ring, mock modular and Appell-Lerch theory, quantum modular forms, "
        "Nahm sums, modern partition advances, quasimodular partition q-brackets and q-MZVs, "
        "and 3D enumerative q-series; compiled from verified primary literature, 1988--2026}\n"
        "}"
    ),
    "locator_template": "{id}",
}

SCOPE = {
    "record": "scope",
    "scope_id": "root",
    "standing_assumptions": (
        "Unless stated otherwise, $\\tau = x + i y \\in \\mathbb{H}$ ($y > 0$) and "
        "$q = e^{2\\pi i \\tau}$ with $|q| < 1$ (except for Habiro elements and Kontsevich-Zagier "
        "strange functions evaluated at roots of unity $\\zeta_m = e^{2\\pi i / m}$). "
        "Standard $q$-shifted factorials specify their base explicitly as $(a;q)_n$. "
        "Partitions of $n$ are written $\\lambda \\vdash n$ with count $p(n)$, length $\\ell(\\lambda)$, "
        "and largest part $\\lambda_1$. Natural numbers $\\mathbb{N}$ start at $0$."
    ),
    "defaults": {
        "natural_numbers": "from_0",
        "q_nome": "exp_2pi_i_tau",
        "upper_half_plane": "tau_eq_x_plus_iy_y_gt_0",
    },
    "symbols": [
        {
            "stem": "qpoch",
            "tex": "(a;q)_n",
            "typst": "(a;q)_n",
            "expanded_tex": "\\prod_{k=0}^{n-1}(1 - a q^k)",
            "definition": "Finite or infinite $q$-shifted factorial ($q$-Pochhammer symbol) with explicit base $q$.",
        },
        {
            "stem": "qbin",
            "tex": "\\begin{bmatrix} n \\\\ k \\end{bmatrix}_q",
            "typst": "binom(n, k)_q",
            "expanded_tex": "\\frac{(q;q)_n}{(q;q)_k (q;q)_{n-k}}",
            "definition": "Gaussian ($q$-binomial) coefficient for integers $0 \\le k \\le n$.",
        },
        {
            "stem": "habiro",
            "tex": "\\widehat{\\mathbb{Z}[q]}",
            "typst": "hat(ZZ[q])",
            "expanded_tex": "\\varprojlim_n \\mathbb{Z}[q]/((q;q)_n)",
            "definition": "Habiro ring (cyclotomic completion of $\\mathbb{Z}[q]$).",
        },
        {
            "stem": "cyclotomic",
            "tex": "\\Phi_n(q)",
            "typst": "Phi_n(q)",
            "expanded_tex": "\\prod_{\\substack{1 \\le k \\le n \\\\ \\gcd(k,n)=1}}(q - e^{2\\pi i k / n})",
            "definition": "The $n$-th cyclotomic polynomial in $q$.",
        },
        {
            "stem": "appell_lerch",
            "tex": "\\mu(u,v;\\tau)",
            "typst": "mu(u,v;tau)",
            "expanded_tex": "\\frac{e^{\\pi i u}}{\\vartheta(v;\\tau)} \\sum_{n \\in \\mathbb{Z}} \\frac{(-1)^n q^{n(n+1)/2} e^{2\\pi i n v}}{1 - e^{2\\pi i u} q^n}",
            "definition": "Zwegers normalized Appell-Lerch sum.",
        },
        {
            "stem": "jacobi_theta",
            "tex": "\\vartheta(z;\\tau)",
            "typst": "theta(z;tau)",
            "expanded_tex": "\\sum_{\\nu \\in \\frac{1}{2}+\\mathbb{Z}} e^{\\pi i \\nu^2 \\tau + 2\\pi i \\nu(z + 1/2)}",
            "definition": "Zwegers Jacobi theta function of weight $1/2$ and index $1/2$.",
        },
        {
            "stem": "dedekind_eta",
            "tex": "\\eta(\\tau)",
            "typst": "eta(tau)",
            "expanded_tex": "q^{1/24} \\prod_{n=1}^{\\infty} (1 - q^n)",
            "definition": "Dedekind eta function on the upper half-plane $\\mathbb{H}$.",
        },
        {
            "stem": "shadow_op",
            "tex": "\\xi_k",
            "typst": "xi_k",
            "expanded_tex": "2 i y^k \\overline{\\frac{\\partial}{\\partial \\bar{\\tau}}}",
            "definition": "Bruinier-Funke antilinear differential shadow operator on weight-$k$ harmonic Maass forms.",
        },
        {
            "stem": "eichler_int",
            "tex": "g^*(\\tau)",
            "typst": "g^*(tau)",
            "expanded_tex": "\\int_{-\\bar{\\tau}}^{i\\infty} \\frac{\\overline{g(-\\bar{z})}}{(-i(z+\\tau))^k}\\,dz",
            "definition": "Non-holomorphic Eichler integral associated to a modular form $g$ of weight $2-k$.",
        },
        {
            "stem": "rogers_dilog",
            "tex": "L(x)",
            "typst": "L(x)",
            "expanded_tex": "\\operatorname{Li}_2(x) + \\frac{1}{2}\\log(x)\\log(1-x)",
            "definition": "Rogers dilogarithm on $(0,1)$, normalized so $L(0)=0$ and $L(1)=\\pi^2/6$.",
        },
        {
            "stem": "dilog",
            "tex": "\\operatorname{Li}_2(x)",
            "typst": "Li_2(x)",
            "expanded_tex": "\\sum_{n=1}^{\\infty} \\frac{x^n}{n^2}",
            "definition": "Classical Euler dilogarithm.",
        },
        {
            "stem": "bloch_group",
            "tex": "\\mathcal{B}(F)",
            "typst": "cal(B)(F)",
            "definition": "Bloch group of a field $F$, quotient of the kernel of $\\delta([x]) = x \\wedge (1-x)$ by 5-term relations.",
        },
        {
            "stem": "nahm_sum",
            "tex": "f_{A,B,C}(q)",
            "typst": "f_(A,B,C)(q)",
            "expanded_tex": "\\sum_{n \\in \\mathbb{Z}_{\\ge 0}^r} \\frac{q^{\\frac{1}{2} n^T A n + B^T n + C}}{(q;q)_{n_1}\\cdots(q;q)_{n_r}}",
            "definition": "Multivariable Nahm $q$-hypergeometric sum attached to data $(A,B,C)$.",
        },
        {
            "stem": "spt",
            "tex": "\\operatorname{spt}(n)",
            "typst": "spt(n)",
            "definition": "Andrews smallest parts function: total count of appearances of the smallest part over all partitions of $n$.",
        },
        {
            "stem": "sl2z",
            "tex": "\\operatorname{SL}_2(\\mathbb{Z})",
            "typst": "SL_2(ZZ)",
            "definition": "Full modular group of $2 \\times 2$ integer matrices of determinant $1$.",
        },
        {
            "stem": "ord_val",
            "tex": "\\operatorname{ord}",
            "typst": "ord",
            "definition": "Order of vanishing or multiplicative order.",
        },
        {
            "stem": "quasimod_ring",
            "tex": "\\widetilde{M}_*(\\operatorname{SL}_2(\\mathbb{Z}))",
            "typst": "tilde(M)_*(SL_2(ZZ))",
            "expanded_tex": "\\mathbb{C}[E_2, E_4, E_6]",
            "definition": "Graded ring of quasimodular forms on $\\operatorname{SL}_2(\\mathbb{Z})$.",
        },
        {
            "stem": "q_bracket",
            "tex": "\\langle f \\rangle_q",
            "typst": "angle.l f angle.r_q",
            "expanded_tex": "(q;q)_\\infty \\sum_{\\lambda \\in \\mathcal{P}} f(\\lambda)\\, q^{|\\lambda|}",
            "definition": "Bloch-Okounkov partition $q$-bracket of a function $f : \\mathcal{P} \\to \\mathbb{C}$.",
        },
        {
            "stem": "shifted_sym",
            "tex": "\\Lambda^*",
            "typst": "Lambda^*",
            "definition": "Algebra of shifted symmetric functions on integer partitions, generated by $Q_2, Q_3, Q_4, \\dots$",
        },
        {
            "stem": "bk_bracket",
            "tex": "[s_1, \\dots, s_l]",
            "typst": "[s_1, ..., s_l]",
            "definition": "Bachmann-Kuhn multiple divisor-sum bracket in the algebra $\\mathcal{MD}$.",
        },
        {
            "stem": "q_mzv",
            "tex": "\\zeta_q(s_1, \\dots, s_l)",
            "typst": "zeta_q(s_1, ..., s_l)",
            "expanded_tex": "\\sum_{n_1 > \\dots > n_l > 0} \\frac{q^{(s_1-1)n_1 + \\dots + (s_l-1)n_l}}{[n_1]_q^{s_1} \\cdots [n_l]_q^{s_l}}",
            "definition": "Bradley-Zhao multiple $q$-zeta value with $[n]_q = (1 - q^n)/(1 - q)$.",
        },
        {
            "stem": "macmahon",
            "tex": "M(q)",
            "typst": "M(q)",
            "expanded_tex": "\\prod_{n=1}^{\\infty} (1 - q^n)^{-n}",
            "definition": "MacMahon generating function for 3D plane partitions.",
        },
    ],
}


def item(
    id_: str,
    kind: str,
    title: str,
    chapter: str,
    section: str,
    statement: str,
    proof: str = "",
    notes: str = "",
    aliases: list[str] | None = None,
    deps: list[str] | None = None,
) -> dict:
    return {
        "record": "item",
        "id": id_,
        "slug": id_,
        "kind": kind,
        "title": title,
        "locator": f"{id_.upper()} · {chapter} › {section}",
        "scope_id": "root",
        "statement": statement,
        "proof": proof,
        "notes": notes,
        "aliases": aliases or [],
        "_extra_deps": deps or [],
    }


C1 = "Habiro Ring & Cyclotomic Expansions"
C2 = "Mock Modular & Appell-Lerch Theory"
C3 = "Quantum Modular Forms & False Theta Functions"
C4 = "Nahm Sums, Rogers Dilogarithm & Modularity"
C5 = "Modern Partition & q-Series Advances"
C6 = "Quasimodular Forms, Partition q-Brackets & q-MZVs"
C7 = "Enumerative Geometry & 3D Partition q-Series"

ITEMS: list[dict] = [
    # =========================================================================
    # Chapter 1: Habiro Ring & Cyclotomic Expansions (11 items)
    # =========================================================================
    item(
        "hab-01", "definition", "Habiro ring (cyclotomic completion of ℤ[q])", C1, "Cyclotomic completion",
        (
            "The **Habiro ring** (cyclotomic completion of $\\mathbb{Z}[q]$) is the inverse limit\n\n"
            "$$\\widehat{\\mathbb{Z}[q]} := \\varprojlim_{n \\ge 0} \\frac{\\mathbb{Z}[q]}{((q;q)_n)},$$\n\n"
            "where $(q;q)_n = \\prod_{k=1}^n (1 - q^k)$. Every element $f(q) \\in \\widehat{\\mathbb{Z}[q]}$ "
            "admits a (non-unique) representation as a convergent infinite series "
            "$f(q) = \\sum_{n=0}^{\\infty} a_n(q) (q;q)_n$ with $a_n(q) \\in \\mathbb{Z}[q]$. "
            "Equivalently, $\\widehat{\\mathbb{Z}[q]} \\cong \\varprojlim_{f \\in \\Phi^*} \\mathbb{Z}[q] / (f)$, "
            "where $\\Phi^*$ is the multiplicative monoid of finite products $\\prod_{n \\ge 1} \\Phi_n(q)^{e_n}$ ($e_n \\ge 0$, "
            "finitely many nonzero) ordered by divisibility, and $\\Phi_n(q)$ is the $n$-th cyclotomic polynomial."
        ),
        (
            "Because $(q;q)_n = (-1)^n \\prod_{d=1}^n \\Phi_d(q)^{\\lfloor n/d \\rfloor}$, every finite product of "
            "cyclotomic polynomials (with arbitrary multiplicities) divides $(q;q)_n$ for sufficiently large $n$. "
            "Thus the principal ideals $((q;q)_n)$ are cofinal with the ideals $(f)$ for $f \\in \\Phi^*$, "
            "making the two inverse systems canonically isomorphic."
        ),
        (
            "Primary source: K. Habiro, Cyclotomic completions of polynomial rings, Publ. Res. Inst. Math. Sci. 40 (2004), "
            "1127-1146 (arXiv:math/0209324), Sections 1, 3, and 4. "
            "Also defined over $\\mathbb{Z}[q,q^{-1}]$ with identical cyclotomic completion. "
            "Complements the formal power series ring $\\mathbb{Z}[[q]]$ used in autocrank-qseries/threads/q-pochhammer."
        ),
        ["habiro-ring", "cyclotomic-completion"],
    ),
    item(
        "hab-02", "theorem", "Evaluation and Taylor expansion maps at roots of unity", C1, "Analytic properties",
        (
            "For every complex root of unity $\\zeta$ of order $m \\ge 1$, the [[@self/hab-01|Habiro ring]] admits "
            "a well-defined ring homomorphism (evaluation) $\\operatorname{ev}_{\\zeta} : \\widehat{\\mathbb{Z}[q]} \\to \\mathbb{Z}[\\zeta]$ "
            "and a well-defined Taylor expansion homomorphism\n\n"
            "$$T_{\\zeta} : \\widehat{\\mathbb{Z}[q]} \\longrightarrow \\mathbb{Z}[\\zeta][[q - \\zeta]].$$\n\n"
            "For $f(q) = \\sum_{n=0}^{\\infty} a_n(q)(q;q)_n$, $\\operatorname{ev}_{\\zeta}(f) = \\sum_{n=0}^{m-1} a_n(\\zeta)(\\zeta;\\zeta)_n$ "
            "is a finite sum because $\\Phi_m(q) \\mid (q;q)_n$ for all $n \\ge m$. "
            "Moreover, $T_{\\zeta}$ is injective for every root of unity $\\zeta$."
        ),
        (
            "If $\\zeta$ has exact order $m$, then $(q - \\zeta)^r$ divides $(q;q)_n$ in $\\mathbb{Z}[\\zeta][q]$ whenever "
            "$n \\ge r m$, because each block of $m$ consecutive factors $(1 - q^j)$ contains a factor divisible by $1 - q^m$ "
            "and hence by $(q - \\zeta)$. Therefore $f(q) \\pmod{(q - \\zeta)^r}$ stabilizes once $n \\ge r m$. "
            "Injectivity follows from studying divisibility by prime-power cyclotomic polynomials (Habiro 2004, Section 5, Theorems 5.2 and 5.4)."
        ),
        (
            "Primary source: K. Habiro, Cyclotomic completions of polynomial rings, Publ. RIMS 40 (2004), 1127-1146 "
            "(arXiv:math/0209324), Sections 4-6. Note that $T_1 : \\widehat{\\mathbb{Z}[q]} \\hookrightarrow \\mathbb{Z}[[q-1]]$ "
            "recovers the Ohtsuki / perturbative power series expansion of unified 3-manifold invariants."
        ),
        ["taylor-expansion-roots-of-unity", "habiro-evaluation"],
    ),
    item(
        "hab-03", "theorem", "Uniqueness principle for Habiro elements", C1, "Analytic properties",
        (
            "Let $f \\in \\widehat{\\mathbb{Z}[q]}$ be an element of the [[@self/hab-01|Habiro ring]]. "
            "Call two positive integers $m, n$ **$\\mathbb{Z}$-adjacent** if $m/n = p^e$ for some prime $p$ and nonzero integer $e \\in \\mathbb{Z}$. "
            "Suppose $S \\subset \\mathbb{N}_{\\ge 1}$ is a set of orders such that there exists $n \\in \\mathbb{N}_{\\ge 1}$ "
            "that is $\\mathbb{Z}$-adjacent to infinitely many $m \\in S$ (for instance, $S = \\{n p^k : k \\ge 1\\}$ for a fixed prime $p$, "
            "or $S = \\{\\text{primes}\\}$ via $n = 1$). If $\\operatorname{ev}_{\\zeta}(f) = 0$ at a primitive $m$-th root of unity $\\zeta$ "
            "for every $m \\in S$, then $f = 0$. "
            "Equivalently, by [[@self/hab-02|injectivity of the Taylor map]], a Habiro element is uniquely determined by "
            "its evaluations on any such set $S$ (e.g., all prime orders, or all prime-power orders for a fixed prime), "
            "or by its formal Taylor expansion $T_{\\zeta}(f)$ at any single root of unity."
        ),
        (
            "Whenever $m/n = p^e$ ($e > 0$), $\\Phi_m(\\zeta_n)$ generates a prime-power ideal above $(p)$ in $\\mathbb{Z}[\\zeta_n]$; "
            "vanishing at infinitely many $m$ $\\mathbb{Z}$-adjacent to $n$ forces $\\operatorname{ev}_{\\zeta_n}(f)$ (and inductively every "
            "Taylor coefficient of $T_{\\zeta_n}(f)$) to lie either in $\\bigcap_{k \\ge 1} (p)^k = (0)$ (if one prime $p$ occurs infinitely often) "
            "or in $\\bigcap_p (p) = (0)$ (if infinitely many distinct primes occur). Hence $T_{\\zeta_n}(f) = 0$, so $f = 0$ by [[@self/hab-02|hab-02]]."
        ),
        (
            "Primary source: K. Habiro, Cyclotomic completions of polynomial rings, Publ. RIMS 40 (2004), 1127-1146 "
            "(arXiv:math/0209324), Theorems 6.1 and 6.3; applied to unified WRT invariants in Habiro, "
            "Invent. Math. 171 (2008), 1-81 (arXiv:math/0605314)."
        ),
        ["habiro-uniqueness", "identity-theorem-roots-of-unity"],
    ),
    item(
        "hab-04", "definition", "Kontsevich-Zagier strange function F(q)", C1, "Strange function",
        (
            "The **Kontsevich-Zagier strange function** is the formal series\n\n"
            "$$F(q) := \\sum_{n=0}^{\\infty} (q;q)_n = \\sum_{n=0}^{\\infty} \\prod_{j=1}^n (1 - q^j).$$\n\n"
            "It converges nowhere on the open complex plane away from roots of unity (neither for $|q| < 1$ nor for $|q| > 1$), "
            "yet belongs to the [[@self/hab-01|Habiro ring]] $\\widehat{\\mathbb{Z}[q]}$ and therefore terminates to an algebraic integer "
            "$F(\\zeta_m) \\in \\mathbb{Z}[\\zeta_m]$ at every $m$-th root of unity $\\zeta_m = e^{2\\pi i / m}$. "
            "Low-order exact values are:\n\n"
            "$$F(1) = 1, \\quad F(-1) = 3, \\quad F(\\zeta_3) = 5 - \\zeta_3, \\quad F(i) = 8 - 3i, \\quad F(\\zeta_6) = 17 - 13\\zeta_6.$$"
        ),
        (
            "Direct finite truncation: since $(q;q)_n$ vanishes at $q = \\zeta_m$ for all $n \\ge m$, "
            "$F(\\zeta_m) = \\sum_{n=0}^{m-1} (\\zeta_m; \\zeta_m)_n$. For instance, at $q = i$: "
            "$1 + (1-i) + (1-i)(2) + (1-i)(2)(1+i) = 1 + (1-i) + (2-2i) + 4 = 8 - 3i$. "
 "All five listed values ($m = 1, 2, 3, 4, 6$) were machine-verified."
        ),
        (
            "Primary source: D. Zagier, Vassiliev invariants and a strange identity related to the Dedekind eta-function, "
            "Topology 40 (2001), no. 5, 945-960. For its interpretation as a quantum modular form, see [[@self/qm-04|Zagier 2010]]. "
            "For its relation to the trefoil knot, see [[@self/hab-11|hab-11]]."
        ),
        ["strange-function", "kontsevich-zagier"],
    ),
    item(
        "hab-05", "theorem", "Zagier's strange identity and asymptotic expansion of F(q)", C1, "Strange function",
        (
            "Let $\\chi_{12}(n) = \\left(\\frac{12}{n}\\right)$ be the primitive Dirichlet character modulo $12$ "
            "($+1$ for $n \\equiv 1, 11$, $-1$ for $n \\equiv 5, 7$, and $0$ otherwise). "
            "The [[@self/hab-04|Kontsevich-Zagier function]] satisfies Zagier's **strange identity** to all orders at every root of unity "
            "$q = \\zeta_m e^{-t}$ as $t \\to 0^+$:\n\n"
            "$$F(q) \\sim -\\frac{1}{2} \\sum_{n=1}^{\\infty} n \\chi_{12}(n) q^{(n^2 - 1)/24},$$\n\n"
            "where the right-hand side is interpreted via its asymptotic power series in $t$. "
            "At $q = e^{-t}$ ($\\zeta_1 = 1$), the Taylor expansion is\n\n"
            "$$F(e^{-t}) = e^{t/24} \\sum_{m=0}^{\\infty} \\frac{(-1)^m}{24^m m!} \\left(-\\frac{1}{2} L(-2m-1, \\chi_{12})\\right) t^m "
            "= 1 + t + \\frac{3}{2} t^2 + \\frac{19}{6} t^3 + \\frac{69}{8} t^4 + \\frac{3451}{120} t^5 + O(t^6).$$\n\n"
            "In terms of $x = 1 - q$, $F(1 - x) = 1 + x + 2x^2 + 5x^3 + 15x^4 + 53x^5 + 217x^6 + O(x^7)$, "
            "generating the Fishburn numbers (unlabeled $(\\mathbf{2}+\\mathbf{2})$-free posets)."
        ),
        (
            "The asymptotic equivalence follows from Zagier's sum-of-tails identity $\\sum_{n=0}^{\\infty}((q;q)_\\infty - (q;q)_n) = "
            "(q;q)_\\infty D(q) + \\frac{1}{2}\\sum_{n=1}^{\\infty} n\\chi_{12}(n) q^{(n^2-1)/24}$ (Zagier 2001, Theorem 2) "
            "combined with Mellin inversion on $\\widetilde{\\eta}(\\tau) = \\sum_{n=1}^{\\infty} n \\chi_{12}(n) q^{n^2/24}$ "
 "([[@self/qm-04|qm-04]]). Machine-verified to $O(t^{12})$: "
            "$n![t^n]F(e^{-t}) = (1, 1, 3, 19, 207, 3451, \\dots)$ and $[x^n]F(1-x) = (1, 1, 2, 5, 15, 53, 217, \\dots)$."
        ),
        (
            "Primary source: D. Zagier, Vassiliev invariants and a strange identity related to the Dedekind eta-function, "
            "Topology 40 (2001), 945-960, Theorems 1 and 2."
        ),
        ["zagier-strange-identity", "fishburn-numbers"],
    ),
    item(
        "hab-06", "theorem", "Cyclotomic expansion of the colored Jones polynomial of the trefoil", C1, "Knot invariants",
        (
            "For every integer $N \\ge 1$, let $J_N(3_1^\\ell; q)$ be the $N$-th colored Jones polynomial of the left-handed trefoil "
            "normalized by $J_N(\\text{unknot}; q) = 1$ and $J_2(3_1^\\ell; q) = q^{-1} + q^{-3} - q^{-4}$. Then\n\n"
            "$$J_N(3_1^\\ell; q) = \\sum_{n=0}^{N-1} (-1)^n q^{-n(n+3)/2} \\prod_{j=1}^{n} \\left(q^N + q^{-N} - q^j - q^{-j}\\right).$$\n\n"
            "For the mirror (right-handed) trefoil $3_1^r$, replacing $q \\mapsto q^{-1}$ yields the equivalent $q$-Pochhammer form\n\n"
            "$$J_N(3_1^r; q) = \\sum_{n=0}^{N-1} q^n (q^{1-N};q)_n (q^{1+N};q)_n,$$\n\n"
            "which is an explicit instance of a [[@self/hab-01|Habiro]] cyclotomic expansion whose coefficients "
            "$C_n(q) = (-1)^n q^{\\mp n(n+3)/2}$ lie in $\\mathbb{Z}[q, q^{-1}]$ independently of $N$."
        ),
        (
            "Notice that $(1 - q^{j-N})(1 - q^{j+N}) = -q^j(q^N + q^{-N} - q^j - q^{-j})$. Taking the product over $j=1,\\dots,n$ "
            "gives $(q^{1-N};q)_n (q^{1+N};q)_n = (-1)^n q^{n(n+1)/2} \\prod_{j=1}^n (q^N + q^{-N} - q^j - q^{-j})$, "
            "so multiplying by $q^n$ produces $(-1)^n q^{n(n+3)/2} \\prod_{j=1}^n (q^N + q^{-N} - q^j - q^{-j})$. "
 "Machine-verified against the Rosso-Jones torus-knot formula for $N = 1, \\dots, 5$ "
            "and between both forms for $N = 1, \\dots, 4$."
        ),
        (
            "Primary source: K. Habiro, On the quantum $\\mathfrak{sl}_2$ invariants of knots and integral homology spheres, "
            "Geom. Topol. Monogr. 4 (2002), 55-68 (arXiv:math/0211044); G. Masbaum, Skein-theoretical derivation of some formulas "
            "of Habiro, Algebr. Geom. Topol. 3 (2003), 537-556 (arXiv:math/0306345)."
        ),
        ["trefoil-colored-jones", "habiro-trefoil"],
    ),
    item(
        "hab-07", "theorem", "Habiro-Masbaum cyclotomic expansion for the figure-eight knot", C1, "Knot invariants",
        (
            "For every integer $N \\ge 1$, the normalized $N$-th colored Jones polynomial of the figure-eight knot $4_1$ "
            "(with $J_N(\\text{unknot}; q) = 1$ and $J_2(4_1; q) = q^2 - q + 1 - q^{-1} + q^{-2}$) is given by\n\n"
            "$$J_N(4_1; q) = \\sum_{n=0}^{N-1} \\prod_{j=1}^n \\left(q^N + q^{-N} - q^j - q^{-j}\\right) "
            "= \\sum_{n=0}^{N-1} (-1)^n q^{-n(n+1)/2} (q^{1-N};q)_n (q^{1+N};q)_n.$$\n\n"
            "In particular, $J_N(4_1; q) = J_N(4_1; q^{-1})$ (reflecting amphichirality of $4_1$), and at $q = \\zeta_N = e^{2\\pi i / N}$ "
            "it specializes to Kashaev's invariant\n\n"
            "$$\\langle 4_1 \\rangle_N = J_N(4_1; \\zeta_N) = \\sum_{n=0}^{N-1} |(\\zeta_N; \\zeta_N)_n|^2,$$\n\n"
            "whose exponential growth rate satisfies $\\lim_{N \\to \\infty} \\frac{2\\pi}{N} \\log \\langle 4_1 \\rangle_N = \\operatorname{Vol}(S^3 \\setminus 4_1) \\approx 2.0298832$."
        ),
        (
            "At $q = \\zeta_N$, we have $q^N = q^{-N} = 1$, so $q^N + q^{-N} - q^j - q^{-j} = 2 - 2\\cos(2\\pi j / N) = |1 - \\zeta_N^j|^2$. "
            "The equivalence of the two sums follows from the same factorization as in [[@self/hab-06|hab-06]]. "
 "Machine-verified for $N = 1, \\dots, 5$, amphichirality, Kashaev equality, "
            "and subleading volume estimate at $N = 150$: $\\frac{2\\pi}{N}(\\log \\langle 4_1 \\rangle_N - \\frac{3}{2}\\log N) \\approx 2.0185$."
        ),
        (
            "Primary source: K. Habiro, Geom. Topol. Monogr. 4 (2002), 55-68 (arXiv:math/0211044); "
            "G. Masbaum, Skein-theoretical derivation of some formulas of Habiro, Algebr. Geom. Topol. 3 (2003), "
            "537-556 (arXiv:math/0306345), Section 5 (Theorem 5.1, $p = -1$); "
            "R. M. Kashaev, Lett. Math. Phys. 39 (1997), 269-275; H. Murakami and J. Murakami, Acta Math. 186 (2001), 85-104."
        ),
        ["figure-eight-colored-jones", "kashaev-invariant"],
    ),
    item(
        "hab-08", "theorem", "Habiro's unified Witten-Reshetikhin-Turaev invariant", C1, "3-manifold invariants",
        (
            "For every closed, oriented integral homology 3-sphere $M$, there exists a unique element "
            "$J_M \\in \\widehat{\\mathbb{Z}[q]}$ in the [[@self/hab-01|Habiro ring]] such that for every root of unity $\\zeta$ "
            "of order $r \\ge 1$,\n\n"
            "$$\\operatorname{ev}_{\\zeta}(J_M) = \\tau_{\\zeta}(M),$$\n\n"
            "where $\\tau_{\\zeta}(M)$ is the $\\mathfrak{sl}_2$ Witten-Reshetikhin-Turaev (WRT) invariant of $M$ at $q = \\zeta$ "
            "(normalized so $\\tau_{\\zeta}(S^3) = 1$). Consequently, every WRT invariant $\\tau_{\\zeta}(M)$ is an algebraic integer "
            "in $\\mathbb{Z}[\\zeta]$, and by [[@self/hab-03|the uniqueness principle]], $J_M$ is uniquely determined by the Ohtsuki "
            "perturbative series $T_1(J_M) \\in \\mathbb{Z}[[q - 1]]$."
        ),
        (
            "Habiro constructs $J_M$ via surgery presentations on algebraically split framed links with framings $\\pm 1$, "
            "expanding the colored Jones polynomial of the link in the cyclotomic basis and applying the Laplace transform "
            "on $\\mathfrak{sl}_2$ quantum group elements, which preserves integrality in $\\widehat{\\mathbb{Z}[q]}$. "
            "Uniqueness follows immediately from [[@self/hab-02|hab-02]] and [[@self/hab-03|hab-03]]."
        ),
        (
            "Primary source: K. Habiro, A unified Witten-Reshetikhin-Turaev invariant for integral homology spheres, "
            "Invent. Math. 171 (2008), no. 1, 1-81 (arXiv:math/0605314), Theorem 1.1. "
            "For the explicit example of the Poincare homology sphere $\\Sigma(2,3,5)$, see [[@self/qm-03|Lawrence-Zagier 1999]]."
        ),
        ["unified-wrt-invariant", "habiro-invariant"],
    ),
    item(
        "hab-09", "theorem", "Masbaum's cyclotomic expansion for twist knots", C1, "Knot invariants",
        (
            "Let $K_p$ denote the twist knot with $p$ full twists (so $K_0$ is the unknot, $K_1 = 3_1^r$ is the right-handed trefoil, "
            "$K_{-1} = 4_1$ is the figure-eight knot, and $K_2 = 5_2$). Writing $\\{m\\} := q^{m/2} - q^{-m/2}$ and "
            "$\\{m\\}! := \\prod_{j=1}^m \\{j\\}$, the normalized colored Jones polynomial admits the universal cyclotomic expansion\n\n"
            "$$J_N(K_p; q) = \\sum_{n=0}^{N-1} C_{p,n}(q) \\prod_{j=1}^n \\left(q^N + q^{-N} - q^j - q^{-j}\\right),$$\n\n"
            "where the coefficient $C_{p,n}(q) \\in \\mathbb{Z}[q, q^{-1}]$ is given by\n\n"
            "$$C_{p,n}(q) = q^{n(n+3)/4} \\sum_{k=0}^{n} (-1)^k q^{p k(k+1)} \\frac{\\{2k+1\\} \\{n\\}!}{\\{n-k\\}! \\{n+k+1\\}!}.$$"
        ),
        (
            "Derived in Kauffman bracket skein theory by expanding a twist region of $p$ full twists in the Jones-Wenzl idempotent "
            "basis and changing basis to Habiro's cyclotomic elements. Note the special cases: $C_{0,n}(q) = \\delta_{n,0}$, "
            "$C_{-1,n}(q) = 1$ (recovering [[@self/hab-07|hab-07]]), and $C_{1,n}(q) = (-1)^n q^{n(n+3)/2}$ "
 "(recovering [[@self/hab-06|hab-06]]). Machine-verified symbolically for $n = 0, \\dots, 4$ "
            "at $p = 0, -1, 1$, and at $p = 2, N = 2$ yielding $J_2(5_2; q) = q - q^2 + 2q^3 - q^4 + q^5 - q^6$."
        ),
        (
            "Primary source: G. Masbaum, Skein-theoretical derivation of some formulas of Habiro, Algebr. Geom. Topol. 3 (2003), "
            "537-556 (arXiv:math/0306345), Theorem 5.1."
        ),
        ["twist-knot-cyclotomic", "masbaum-formula"],
    ),
    item(
        "hab-10", "theorem", "q-Holonomicity of the colored Jones function", C1, "q-difference equations",
        (
            "For every knot $K \\subset S^3$, the sequence of normalized colored Jones polynomials $N \\mapsto J_N(K; q)$ "
            "is **$q$-holonomic**: it satisfies a nontrivial linear $q$-difference recurrence with coefficients in $\\mathbb{Z}[q, q^N]$,\n\n"
            "$$\\sum_{j=0}^{d} a_j(q, q^N) J_{N+j}(K; q) = 0 \\qquad (a_d \\neq 0).$$\n\n"
            "Explicitly, for the right-handed trefoil $3_1^r$ from [[@self/hab-06|hab-06]], setting "
            "$u_N(q) := (q^{N/2} - q^{-N/2}) J_N(3_1^r; q)$ gives the first-order inhomogeneous recurrence\n\n"
            "$$u_N(q) + q^{3N - 3/2} u_{N-1}(q) = q^{3(N-1)/2} \\left(q^{N - 1/2} - q^{-(N - 1/2)}\\right) \\qquad (N \\ge 2),$$\n\n"
            "whose elimination yields a homogeneous second-order recurrence corresponding (via $Q = q^N = M^2$, $M = q^{N/2}$) "
            "to the classical $A$-polynomial $(L - 1)(L + M^6)$ of the trefoil knot."
        ),
        (
            "General $q$-holonomicity is proved by expressing $J_N(K; q)$ as a multisum of proper $q$-hypergeometric terms "
            "via an $R$-matrix state sum and applying Wilf-Zeilberger $q$-multisum elimination (fundamental theorem of $q$-holonomic functions). "
 "The explicit trefoil recurrence was machine-verified symbolically for $N = 2, \\dots, 6$."
        ),
        (
            "Primary source: S. Garoufalidis and T. T. Q. Le, The colored Jones function is q-holonomic, Geom. Topol. 9 (2005), "
            "1253-1293 (arXiv:math/0309214), Theorem 1; S. Garoufalidis, On the characteristic and deformation varieties of a knot, "
            "Geom. Topol. Monogr. 7 (2004), 291-309 (arXiv:math/0306230). Complements Petkovsek-Wilf-Zeilberger (1996) in autocrank-qseries."
        ),
        ["q-holonomic", "aj-conjecture", "trefoil-recurrence"],
    ),
    item(
        "hab-11", "example", "Trefoil colored Jones specialization at roots of unity", C1, "Strange function",
        (
            "Evaluating the left-handed trefoil colored Jones polynomial [[@self/hab-06|hab-06]] at the primitive "
            "$N$-th root of unity $\\zeta_N = e^{2\\pi i / N}$ recovers the [[@self/hab-04|Kontsevich-Zagier strange function]] "
            "up to a single root-of-unity factor:\n\n"
            "$$J_N(3_1^\\ell; \\zeta_N) = \\zeta_N F(\\zeta_N) = \\zeta_N \\sum_{n=0}^{N-1} (\\zeta_N; \\zeta_N)_n \\qquad (N \\ge 1).$$\n\n"
            "In particular, $|J_N(3_1^\\ell; \\zeta_N)| = |F(\\zeta_N)|$ takes values $1, 3, \\sqrt{31}, \\sqrt{73}, \\dots$ for $N = 1, 2, 3, 4, \\dots$, "
            "growing polynomially in $N$ (consistent with the vanishing hyperbolic volume of the torus knot $3_1$)."
        ),
        (
            "At $q = \\zeta_N$, the cyclotomic expansion in [[@self/hab-06|hab-06]] simplifies to "
            "$\\sum_{n=0}^{N-1} (-1)^n \\zeta_N^{-n(n+3)/2} |(\\zeta_N; \\zeta_N)_n|^2$, which equals $\\zeta_N F(\\zeta_N)$ "
            "by a finite $q$-binomial transformation of the Kashaev invariant (Kontsevich-Zagier, see Zagier 2001, Section 1). "
 "Machine-verified numerically to $< 10^{-9}$ for all $N = 1, \\dots, 12$."
        ),
        (
            "Primary source: D. Zagier, Vassiliev invariants and a strange identity related to the Dedekind eta-function, "
            "Topology 40 (2001), 945-960; R. Lawrence and D. Zagier, Asian J. Math. 3 (1999), 93-108."
        ),
        ["trefoil-strange-function", "kashaev-trefoil"],
    ),

    # =========================================================================
    # Chapter 2: Mock Modular & Appell-Lerch Theory (13 items)
    # =========================================================================
    item(
        "mm-01", "definition", "Jacobi theta function in Zwegers normalization", C2, "Appell-Lerch sums",
        (
            "For $z \\in \\mathbb{C}$ and $\\tau \\in \\mathbb{H}$ ($q = e^{2\\pi i \\tau}$), define\n\n"
            "$$\\vartheta(z; \\tau) := \\sum_{\\nu \\in \\frac{1}{2} + \\mathbb{Z}} e^{\\pi i \\nu^2 \\tau + 2\\pi i \\nu(z + 1/2)} "
            "= -i q^{1/8} e^{-\\pi i z} (q;q)_\\infty (e^{2\\pi i z}; q)_\\infty (q e^{-2\\pi i z}; q)_\\infty.$$\n\n"
            "It is an odd holomorphic Jacobi form of weight $1/2$ and index $1/2$ satisfying "
            "$\\vartheta(z + 1; \\tau) = -\\vartheta(z; \\tau)$, "
            "$\\vartheta(z + \\tau; \\tau) = -e^{-\\pi i \\tau - 2\\pi i z} \\vartheta(z; \\tau)$, "
            "$\\vartheta(z; \\tau + 1) = e^{\\pi i / 4} \\vartheta(z; \\tau)$, and "
            "$\\vartheta(z / \\tau; -1/\\tau) = -i \\sqrt{-i\\tau} e^{\\pi i z^2 / \\tau} \\vartheta(z; \\tau)$."
        ),
        (
            "The product expansion follows directly from the Jacobi triple product identity (in autocrank-qseries/threads/theta-and-eta) "
 "and was verified numerically to $< 10^{-35}$."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Chapter 1, Section 1.3 (Proposition 1.3)."
        ),
        ["zwegers-theta", "jacobi-theta-half"],
    ),
    item(
        "mm-02", "definition", "Appell-Lerch sum μ(u, v; τ)", C2, "Appell-Lerch sums",
        (
            "For $u, v \\in \\mathbb{C} \\setminus (\\mathbb{Z}\\tau + \\mathbb{Z})$ and $\\tau \\in \\mathbb{H}$, "
            "Zwegers' normalized **Appell-Lerch sum** is defined by\n\n"
            "$$\\mu(u, v; \\tau) := \\frac{e^{\\pi i u}}{\\vartheta(v; \\tau)} \\sum_{n \\in \\mathbb{Z}} "
            "\\frac{(-1)^n q^{n(n+1)/2} e^{2\\pi i n v}}{1 - e^{2\\pi i u} q^n},$$\n\n"
            "where $\\vartheta(v; \\tau)$ is the [[@self/mm-01|Jacobi theta function]]. "
            "The series converges absolutely away from the simple poles $u \\in \\mathbb{Z}\\tau + \\mathbb{Z}$ and "
            "captures the meromorphic core of all classical mock theta functions."
        ),
        (
            "Absolute convergence follows from the quadratic exponent $q^{n(n+1)/2}$: for $n \\to +\\infty$ the denominator approaches $1$ "
            "while $q^{n(n+1)/2}$ decays super-exponentially; for $n \\to -\\infty$, factoring out $-e^{2\\pi i u} q^n$ gives "
            "exponent $n(n-1)/2$, which also decays super-exponentially."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Chapter 1, Section 1.3. Closely related to Fine's $F(a,b;t)$ Lambert series in autocrank-qseries/threads/mock-and-false-theta."
        ),
        ["appell-lerch-sum", "zwegers-mu"],
    ),
    item(
        "mm-03", "proposition", "Symmetry, shift, and elliptic identities for μ(u, v; τ)", C2, "Appell-Lerch sums",
        (
            "The [[@self/mm-02|Appell-Lerch sum]] satisfies the symmetry $\\mu(u, v; \\tau) = \\mu(v, u; \\tau) = \\mu(-u, -v; \\tau)$, "
            "the quasi-periodicity $\\mu(u + 1, v; \\tau) = -\\mu(u, v; \\tau)$ and "
            "$\\mu(u, v; \\tau) + e^{-2\\pi i(u - v) - \\pi i \\tau} \\mu(u + \\tau, v; \\tau) = -i e^{-\\pi i(u - v) - \\pi i \\tau / 4}$ "
            "(equivalently $\\mu(u + \\tau, v; \\tau) + e^{2\\pi i(u - v) + \\pi i \\tau} \\mu(u, v; \\tau) = -i e^{\\pi i(u - v) + 3\\pi i \\tau / 4}$), "
            "and the elliptic shift identity (for $u, v, u+z, v+z \\notin \\mathbb{Z}\\tau + \\mathbb{Z}$):\n\n"
            "$$\\mu(u + z, v + z; \\tau) - \\mu(u, v; \\tau) = "
            "\\frac{i \\eta(\\tau)^3 \\vartheta(u + v + z; \\tau) \\vartheta(z; \\tau)}{\\vartheta(u; \\tau)\\vartheta(v; \\tau)\\vartheta(u + z; \\tau)\\vartheta(v + z; \\tau)}.$$"
        ),
        (
            "The difference $\\mu(u+z, v+z; \\tau) - \\mu(u, v; \\tau)$ is meromorphic in $z$, transforms as a Jacobi form in $z$ "
            "with simple poles at $z \\equiv -u, -v \\pmod{\\mathbb{Z}\\tau + \\mathbb{Z}}$, and vanishes at $z = 0$; "
            "comparing residues with the right-hand theta quotient determines it uniquely by Liouville's theorem. "
 "Symmetry, $\\tau$-quasi-periodicity, and the shift identity (including the $+i$ sign) were verified to $< 10^{-35}$."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Proposition 1.4."
        ),
        ["mu-shift-identity", "appell-lerch-symmetries"],
    ),
    item(
        "mm-04", "definition", "Mordell integral h(z; τ) and error-function correction R(u; τ)", C2, "Completion",
        (
            "For $z \\in \\mathbb{C}$ and $\\tau \\in \\mathbb{H}$ ($y = \\operatorname{Im}\\tau > 0$), define the **Mordell integral**\n\n"
            "$$h(z; \\tau) := \\int_{-\\infty}^{\\infty} \\frac{e^{\\pi i \\tau x^2 - 2\\pi z x}}{\\cosh(\\pi x)}\\,dx,$$\n\n"
            "which satisfies $h(z; \\tau) + h(z + 1; \\tau) = \\frac{2}{\\sqrt{-i\\tau}} e^{\\pi i (z + 1/2)^2 / \\tau}$. "
            "Setting $E(w) := 2 \\int_0^w e^{-\\pi t^2}\\,dt = \\operatorname{erf}(\\sqrt{\\pi} w)$ and, for $u \\in \\mathbb{C}$, $a := \\operatorname{Im}(u)/y$, "
            "Zwegers' real-analytic correction function is\n\n"
            "$$R(u; \\tau) := \\sum_{\\nu \\in \\frac{1}{2} + \\mathbb{Z}} "
            "\\left\\{\\operatorname{sgn}(\\nu) - E\\!\\left((\\nu + a)\\sqrt{2y}\\right)\\right\\} "
            "(-1)^{\\nu - 1/2} e^{-\\pi i \\nu^2 \\tau - 2\\pi i \\nu u}.$$"
        ),
        (
            "The functional equation for $h(z; \\tau)$ follows from $e^{-2\\pi(z+1)x} + e^{-2\\pi z x} = 2 e^{-2\\pi(z+1/2)x}\\cosh(\\pi x)$, "
            "canceling the denominator and leaving a Gaussian integral. "
 "Verified numerically to $< 10^{-39}$. "
            "In numerical evaluation of $R(u; \\tau)$, writing $\\operatorname{sgn}(\\nu) - E(w) = \\pm\\operatorname{erfc}(\\pm\\sqrt{\\pi} w)$ "
            "avoids catastrophic cancellation."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Chapter 1, Section 1.2 (Definition 1.1 and Proposition 1.2 for $h$) and Section 1.4 "
            "(Definition 1.6 for $E$, Lemma 1.8 for convergence and real-analyticity of $R$, and Propositions 1.9-1.10 for elliptic and modular laws)."
        ),
        ["mordell-integral", "zwegers-R-function"],
    ),
    item(
        "mm-05", "theorem", "Zwegers' modular completion theorem for Appell-Lerch sums", C2, "Completion",
        (
            "Define the completed Appell-Lerch sum using [[@self/mm-02|mu(u,v;tau)]] and [[@self/mm-04|R(u;tau)]]:\n\n"
            "$$\\widehat{\\mu}(u, v; \\tau) := \\mu(u, v; \\tau) + \\frac{i}{2} R(u - v; \\tau).$$\n\n"
            "Then $\\widehat{\\mu}(u, v; \\tau)$ is a real-analytic meromorphic two-variable Jacobi form of weight $1/2$ "
            "and index matrix $\\bigl(\\begin{smallmatrix} -1/2 & 1/2 \\\\ 1/2 & -1/2 \\end{smallmatrix}\\bigr)$ (index $-1/2$ in $u - v$) "
            "on $\\operatorname{SL}_2(\\mathbb{Z})$ with multiplier $v_{\\eta}(\\gamma)^{-3}$, satisfying the elliptic laws "
            "$\\widehat{\\mu}(u + k\\tau + l, v + m\\tau + n; \\tau) = (-1)^{k+l+m+n} e^{\\pi i (k-m)^2\\tau + 2\\pi i (k-m)(u-v)} \\widehat{\\mu}(u,v;\\tau)$ "
            "and the modular generator laws\n\n"
            "$$\\widehat{\\mu}(u, v; \\tau + 1) = e^{-\\pi i / 4} \\widehat{\\mu}(u, v; \\tau), \\qquad "
            "\\widehat{\\mu}\\!\\left(\\frac{u}{\\tau}, \\frac{v}{\\tau}; -\\frac{1}{\\tau}\\right) = "
            "-\\sqrt{-i\\tau}\\, e^{-\\pi i (u - v)^2 / \\tau} \\widehat{\\mu}(u, v; \\tau).$$"
        ),
        (
            "Zwegers computes the $S$-transformation anomaly of $\\mu(u,v;\\tau)$ as a Mordell integral $h(u-v; \\tau)$ "
            "(Proposition 1.5) and shows via Poisson summation (Theorem 1.16) that for $u = a\\tau - b$ with $a \\in (-\\frac{1}{2}, \\frac{1}{2})$ "
            "and $b \\in \\mathbb{R}$, $-e^{-\\pi i a^2 \\tau + 2\\pi i a(b + 1/2)} R(a\\tau - b; \\tau) = "
            "\\int_{-\\bar{\\tau}}^{i\\infty} g_{a+1/2, b+1/2}(z) (-i(z + \\tau))^{-1/2}\\,dz$ is a non-holomorphic Eichler integral of the unary "
            "weight-$3/2$ theta series $g_{a+1/2, b+1/2}(\\tau) = \\sum_{\\nu \\in a + 1/2 + \\mathbb{Z}} \\nu e^{\\pi i \\nu^2 \\tau + 2\\pi i \\nu(b + 1/2)}$ "
            "(specializing at $u = 0$ to $g_{1/2, 1/2}(\\tau) = i\\,\\eta(\\tau)^3 = i\\sum_{\\nu \\in \\frac{1}{2}+\\mathbb{Z}} (-1)^{\\nu-1/2} \\nu q^{\\nu^2/2}$) "
            "whose $S$-transformation cancels that exact Mordell integral (Zwegers, Sections 1.4-1.5). "
            "Both generator laws verified to $1.1 \\times 10^{-41}$ ($S$) and $3.7 \\times 10^{-41}$ ($T$), "
            "along with $g_{1/2, 1/2}(\\tau) = i\\,\\eta(\\tau)^3$ and Theorem 1.16's Eichler integral identity to $< 10^{-35}$."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Theorem 1.11."
        ),
        ["zwegers-completion-theorem", "mu-hat"],
    ),
    item(
        "mm-06", "definition", "Harmonic weak Maass forms, mock modular forms, and shadow operator", C2, "Harmonic Maass forms",
        (
            "For $k \\in \\frac{1}{2}\\mathbb{Z}$ and a congruence subgroup $\\Gamma \\subseteq \\operatorname{SL}_2(\\mathbb{Z})$ "
            "(with $\\Gamma \\subseteq \\Gamma_0(4)$ when $k \\in \\frac{1}{2} + \\mathbb{Z}$), a **harmonic weak Maass form** "
            "of weight $k$ on $\\Gamma$ is a smooth function $f : \\mathbb{H} \\to \\mathbb{C}$ satisfying: "
            "(1) weight-$k$ modularity $f|_k \\gamma = f$ for all $\\gamma \\in \\Gamma$; "
            "(2) $\\Delta_k f = 0$, where $\\Delta_k := -y^2(\\partial_x^2 + \\partial_y^2) + iky(\\partial_x + i\\partial_y)$ "
            "is the weight-$k$ hyperbolic Laplacian; and "
            "(3) at most linear exponential growth at every cusp ($f(\\tau) = O(e^{C y})$ as $y \\to \\infty$). "
            "Its **shadow** is $\\xi_k(f) \\in M_{2-k}^!(\\Gamma)$, where $\\xi_k := 2i y^k \\overline{\\partial / \\partial \\bar{\\tau}}$. "
            "When $\\xi_k(f) \\in M_{2-k}(\\Gamma)$ is holomorphic at all cusps (for instance, in the cusp-shadow space $H_k^+(\\Gamma)$), "
            "$f$ decomposes canonically as $f = f^+ + f^-$ into a holomorphic part $f^+$ (called a **mock modular form** "
            "of weight $k$) and a non-holomorphic part $f^-$ built from incomplete Gamma functions (for general $\\xi_k(f) \\in M_{2-k}^!(\\Gamma)$, "
            "$f^-$ additionally carries finitely many $n > 0$ terms $\\Gamma(1-k, -4\\pi n y) q^n$, using a fixed analytic continuation / branch of "
            "$\\Gamma(1-k, z)$ off the negative real axis when $k \\notin \\mathbb{Z}_{\\le 0}$)."
        ),
        (
            "Because $\\Delta_k = -\\xi_{2-k} \\circ \\xi_k$, harmonicity $\\Delta_k f = 0$ implies that $\\xi_k(f)$ is annihilated by "
            "$\\partial / \\partial \\bar{\\tau}$, so it is weakly holomorphic of weight $2 - k$. When $\\xi_k(f) \\in M_{2-k}(\\Gamma)$, "
            "writing $f^-(\\tau) = c_f^-(0)\\psi_k(y) + \\sum_{n < 0} c_f^-(n) \\Gamma(1-k, 4\\pi|n|y) q^n$ "
            "(with $\\psi_k(y) = y^{1-k}$ for $k \\neq 1$ and $\\psi_1(y) = \\log y$), termwise differentiation recovers $\\xi_k(f)$ directly."
        ),
        (
            "Primary source: J. H. Bruinier and J. Funke, On two geometric theta lifts, Duke Math. J. 125 (2004), no. 1, 45-90, "
            "Section 3; K. Bringmann, A. Folsom, K. Ono, and L. Rolen, Harmonic Maass Forms and Mock Modular Forms: Theory and Applications, "
            "AMS Colloquium Publications Vol. 64, 2017, Chapters 4 and 5 (Sections 4.1-4.2, 5.2, and 5.4). "
            "For the cusp-shadow exact sequence and pairing on $H_k^+(\\Gamma)$, see [[@self/mm-07|mm-07]]."
        ),
        ["harmonic-weak-maass-form", "mock-modular-form", "shadow-operator"],
    ),
    item(
        "mm-07", "theorem", "Bruinier-Funke exact sequence and shadow pairing", C2, "Harmonic Maass forms",
        (
            "Let $H_k^+(\\Gamma)$ be the space of [[@self/mm-06|harmonic weak Maass forms]] of weight $k \\in \\frac{1}{2}\\mathbb{Z}$ "
            "whose non-holomorphic part decays exponentially at every cusp (so $\\xi_k(f)$ is a cusp form). Then the sequence\n\n"
            "$$0 \\longrightarrow M_k^!(\\Gamma) \\longrightarrow H_k^+(\\Gamma) \\xrightarrow{\\ \\xi_k\\ } S_{2-k}(\\Gamma) \\longrightarrow 0$$\n\n"
            "is exact. Furthermore, with the unnormalized Petersson inner product "
            "$\\langle g, h \\rangle := \\int_{\\Gamma \\backslash \\mathbb{H}} g(\\tau) \\overline{h(\\tau)}\\, y^{2-k} \\frac{dx\\,dy}{y^2}$, "
            "for any $g \\in S_{2-k}(\\Gamma)$ and $f \\in H_k^+(\\Gamma)$, the bilinear pairing $\\{g, f\\} := \\langle g, \\xi_k f \\rangle$ "
            "equals the finite sum of principal-part Fourier coefficients across the cusps $\\rho \\in \\Gamma \\backslash \\mathbb{P}^1(\\mathbb{Q})$ "
            "(of width $h_\\rho$):\n\n"
            "$$\\{g, f\\} = \\sum_{\\rho \\in \\Gamma \\backslash \\mathbb{P}^1(\\mathbb{Q})} h_\\rho \\sum_{n > 0} c_{g, \\rho}(n)\\, c_{f, \\rho}^+(-n).$$"
        ),
        (
            "Exactness at $M_k^!$ holds because $\\ker(\\xi_k)$ consists of holomorphic functions of at most exponential growth at cusps. "
            "For the pairing formula, $g(\\tau) f(\\tau)\\,d\\tau$ is a $\\Gamma$-invariant $1$-form on $\\mathbb{H}$ with exterior derivative "
            "$d(g f\\, d\\tau) = -g\\,\\overline{\\xi_k f}\\, y^{2-k} \\frac{dx \\wedge dy}{y^2}$; applying Stokes' theorem on a truncated "
            "fundamental domain for $\\Gamma \\backslash \\mathbb{H}$ as the cusp cutoff height $Y \\to \\infty$ evaluates the boundary integral "
            "directly in terms of the finite principal parts of $f^+$."
        ),
        (
            "Primary source: J. H. Bruinier and J. Funke, On two geometric theta lifts, Duke Math. J. 125 (2004), no. 1, 45-90, "
            "Proposition 3.5, Theorem 3.7, and Corollary 3.8."
        ),
        ["bruinier-funke-pairing", "xi-operator-surjectivity"],
    ),
    item(
        "mm-08", "theorem", "Zwegers' Appell-Lerch realizations of third-order mock theta functions", C2, "Classical mock thetas",
        (
            "Ramanujan's third-order mock theta functions $f(q) = \\sum_{n=0}^{\\infty} \\frac{q^{n^2}}{(-q;q)_n^2}$, "
            "$\\phi(q) = \\sum_{n=0}^{\\infty} \\frac{q^{n^2}}{(-q^2;q^2)_n}$, "
            "$\\psi(q) = \\sum_{n=1}^{\\infty} \\frac{q^{n^2}}{(q;q^2)_n}$, and "
            "$\\omega(q) = \\sum_{n=0}^{\\infty} \\frac{q^{2n(n+1)}}{(q;q^2)_{n+1}^2}$ admit bilateral Lambert-series forms "
            "expressible directly via the [[@self/mm-02|Appell-Lerch sum]] $\\mu(u,v;\\tau)$:\n\n"
            "$$f(q) = \\frac{1}{(q;q)_\\infty}\\left(1 + 4 \\sum_{n=1}^{\\infty} \\frac{(-1)^n q^{n(3n+1)/2}}{1 + q^n}\\right), \\qquad "
            "\\omega(q) = \\frac{1}{(q^2;q^2)_\\infty} \\sum_{n=-\\infty}^{\\infty} \\frac{(-1)^n q^{3n^2 + 3n}}{1 - q^{2n+1}}.$$\n\n"
            "Consequently, completing via [[@self/mm-05|Zwegers' completion]] embeds $q^{-1/24} f(q)$ and $q^{2/3}\\omega(q)$ "
            "as holomorphic parts of weight-$1/2$ harmonic weak Maass forms whose shadows are unary weight-$3/2$ theta series. "
            "They also satisfy the Ramanujan-Watson identities $2\\phi(-q) - f(q) = f(q) + 4\\psi(-q) = \\frac{(q;q)_\\infty}{(-q;q)_\\infty^2}$."
        ),
        (
            "The Appell-Lerch forms arise from Watson's (1936) transformation of basic hypergeometric series, rewriting "
            "each mock theta function directly in terms of $\\mu(u, v; k\\tau)$ plus an explicit weakly holomorphic $\\eta$-quotient: "
            "$q^{-1/24} f(q) = -4 q^{-1/6} \\mu(\\frac{1}{2}, \\tau; 3\\tau) - \\frac{\\eta(3\\tau)^4}{\\eta(\\tau)\\eta(6\\tau)^2}$ and "
            "$q^{2/3}\\omega(q) = -2i q^{-1/12} \\mu(3\\tau, 2\\tau; 6\\tau) + \\frac{\\eta(6\\tau)^4}{\\eta(2\\tau)\\eta(3\\tau)^2}$. "
            "All four $q$-series identities were machine-verified to $O(q^{55})$, and both exact $\\mu$-realizations were verified to $< 10^{-35}$."
        ),
        (
            "Primary source: S. P. Zwegers, Mock $\\vartheta$-functions and real analytic modular forms, Contemp. Math. 291 (2001), 269-277; "
            "S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), Section 4.5; "
            "G. N. Watson, J. London Math. Soc. 11 (1936), 55-80. "
            "Complements autocrank-qseries/threads/mock-and-false-theta (Fine's F(a,b;t) representations)."
        ),
        ["third-order-mock-theta-appell-lerch", "f-omega-lambert"],
    ),
    item(
        "mm-09", "theorem", "Zwegers' indefinite theta functions of signature (r-1, 1)", C2, "Indefinite thetas",
        (
            "Let $\\Lambda \\cong \\mathbb{Z}^r$ be a lattice equipped with an integer-valued (even) quadratic form $Q : \\Lambda \\to \\mathbb{Z}$ "
            "of signature $(r - 1, 1)$ and associated symmetric bilinear form $B(x, y) = Q(x + y) - Q(x) - Q(y)$ (so $B(\\Lambda, \\Lambda) \\subset \\mathbb{Z}$). "
            "Fix two vectors $c_1, c_2$ in the same connected component $C_Q$ of $\\{ c \\in \\mathbb{R}^r : Q(c) < 0 \\}$ (with $Q(c_j) < 0$), "
            "and adopt the convention $\\operatorname{sgn}(0) := 0$. For rational characteristics $a, b \\in \\mathbb{Q}^r$, the indefinite theta function\n\n"
            "$$\\vartheta_{a,b}^{c_1,c_2}(\\tau) := \\sum_{n \\in a + \\Lambda} "
            "\\left(\\operatorname{sgn}(B(c_1, n)) - \\operatorname{sgn}(B(c_2, n))\\right) e^{2\\pi i B(n, b)} q^{Q(n)}$$\n\n"
            "converges absolutely on $\\mathbb{H}$. Replacing each $\\operatorname{sgn}(B(c_j, n))$ by the smooth error function "
            "$E\\!\\left(\\frac{B(c_j, n)}{\\sqrt{-Q(c_j)}} \\sqrt{y}\\right)$ yields a real-analytic modular form $\\widehat{\\vartheta}_{a,b}^{c_1,c_2}(\\tau)$ "
            "of weight $r/2$ on a congruence subgroup (and, fixing $b = 0$ while letting $a$ vary over $A^{-1}\\Lambda / \\Lambda$ where $A$ "
            "is the Gram matrix of $B$, a vector-valued modular form for the Weil representation of $\\operatorname{Mp}_2(\\mathbb{Z})$, "
            "descending to $\\operatorname{SL}_2(\\mathbb{Z})$ when $r$ is even)."
        ),
        (
            "Vigneras's theorem (Vigneras 1977, Springer LNM 627, pp. 227-239; see Zwegers 2002, Section 2.2) guarantees modularity under Poisson summation whenever the "
            "smoothing kernel $f(x) = E(B(c_1,x)/\\sqrt{-Q(c_1)}) - E(B(c_2,x)/\\sqrt{-Q(c_2)})$ satisfies Vigneras's differential equation "
            "$(E - \\frac{1}{4\\pi}\\Delta_A) f = 0$ (where $E$ is the Euler operator and $\\Delta_A$ the Laplacian of $Q$), while integrality "
            "of $Q$ and rationality of $a, b$ ensure finite-index invariance under a congruence subgroup. "
            "Verified numerically for the even unimodular signature-$(1,1)$ lattice $Q(n_1,n_2)=n_1 n_2$ ($c_1=(1,-1), c_2=(1,-2)$): "
            "$\\widehat{\\vartheta}_{a,b}^{c_1,c_2}(-1/\\tau) = \\tau e^{2\\pi i B(a,b)} \\widehat{\\vartheta}_{b,-a}^{c_1,c_2}(\\tau)$ to error $9.1 \\times 10^{-42}$."
        ),
        (
            "Primary source: S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, Utrecht University, 2002 (arXiv:0807.4834), "
            "Chapter 2, Proposition 2.7, Theorem 2.8, and Corollary 2.9."
        ),
        ["indefinite-theta-function", "zwegers-signature-r-1-1"],
    ),
    item(
        "mm-10", "theorem", "Fifth-order mock theta functions via indefinite theta series", C2, "Indefinite thetas",
        (
            "Ramanujan's fifth-order mock theta functions $f_0(q) = \\sum_{n=0}^{\\infty} \\frac{q^{n^2}}{(-q;q)_n}$, "
            "$F_0(q) = \\sum_{n=0}^{\\infty} \\frac{q^{2n^2}}{(q;q^2)_n}$, $\\phi_0(q) = \\sum_{n=0}^{\\infty} q^{n^2}(-q;q^2)_n$, "
            "and $\\chi_0(q) = \\sum_{n=0}^{\\infty} \\frac{q^n}{(q^{n+1};q)_n}$ satisfy Hecke-type double-sum identities of signature $(1,1)$, such as\n\n"
            "$$(q;q)_\\infty f_0(q) = \\sum_{n=0}^{\\infty} \\sum_{|j| \\le n} (-1)^j q^{n(5n+1)/2 - j^2} (1 - q^{4n+2}),$$\n\n"
            "and Ramanujan's 1920-letter relation $\\chi_0(q) = 2F_0(q) - \\phi_0(-q)$ (proved by Watson 1937). "
            "By [[@self/mm-09|Zwegers' theorem]], completing the weight-$1$ indefinite theta series $q^{1/40}(q;q)_\\infty f_0(q)$ "
            "and dividing by $\\eta(\\tau) = q^{1/24}(q;q)_\\infty$ realizes $q^{-1/60} f_0(q)$ (and analogously shifted versions of the "
            "other fifth-order functions, such as $q^{-1/120}$ or $q^{11/60}$ shifts) as holomorphic parts of weight-$1/2$ harmonic weak Maass forms."
        ),
        (
            "The Hecke-type double sum for $(q;q)_\\infty f_0(q)$ is proved via the Bailey transform (Andrews 1986), and completing the square "
            "$n(5n+1)/2 - j^2 = \\frac{5}{2}(n + 1/10)^2 - j^2 - 1/40$ identifies $q^{1/40}(q;q)_\\infty f_0(q)$ as an indefinite binary theta "
            "series of signature $(1,1)$ whose cone $|j| \\le n$ is cut out by a difference of two sign functions as in [[@self/mm-09|mm-09]]. "
 "Both identities were machine-verified to $O(q^{50})$."
        ),
        (
            "Primary source: G. N. Watson, Proc. London Math. Soc. (2) 42 (1937), 274-304; G. E. Andrews, Trans. Amer. Math. Soc. 293 (1986), "
            "113-134; D. Hickerson, A proof of the mock theta conjectures, Invent. Math. 94 (1988), 639-660; "
            "S. P. Zwegers, Mock Theta Functions, Ph.D. thesis, 2002 (arXiv:0807.4834), Chapter 4, Section 4.4. "
            "Complements the universal mock theta $g_3$ card in autocrank-qseries/threads/mock-and-false-theta."
        ),
        ["fifth-order-mock-theta", "f0-hecke-sum", "chi0-conjecture"],
    ),
    item(
        "mm-11", "theorem", "Bringmann-Ono proof of the Andrews-Dragonette conjecture for f(q)", C2, "Rank & exact formulas",
        (
            "Write Ramanujan's third-order mock theta function as $f(q) = 1 + \\sum_{n=1}^{\\infty} \\alpha(n) q^n$, "
            "where $\\alpha(n) = N_{\\mathrm{even}}(n) - N_{\\mathrm{odd}}(n)$ is the difference between the counts of partitions of $n$ "
            "with even and odd Dyson rank. Then $\\alpha(n)$ is given by the exact conditionally convergent Rademacher-type series "
            "(conjectured by Andrews and Dragonette):\n\n"
            "$$\\alpha(n) = \\frac{\\pi}{(24n - 1)^{1/4}} \\sum_{k=1}^{\\infty} \\frac{(-1)^{\\lfloor (k+1)/2 \\rfloor} A_{2k}\\!\\left(n - \\frac{k(1+(-1)^k)}{4}\\right)}{k} "
            "I_{1/2}\\!\\left(\\frac{\\pi \\sqrt{24n - 1}}{12 k}\\right) "
            "= \\frac{1}{\\sqrt{n - 1/24}} \\sum_{k=1}^{\\infty} \\frac{(-1)^{\\lfloor (k+1)/2 \\rfloor} A_{2k}\\!\\left(n - \\frac{k(1+(-1)^k)}{4}\\right)}{\\sqrt{k}} "
            "\\sinh\\!\\left(\\frac{\\pi \\sqrt{24n - 1}}{12 k}\\right),$$\n\n"
            "where $A_k(n) = \\sum_{\\substack{0 \\le h < k \\\\ \\gcd(h,k)=1}} e^{\\pi i s(h,k) - 2\\pi i n h/k}$ is the Kloosterman sum "
            "with Dedekind sum $s(h,k) = \\sum_{r=1}^{k-1} \\left(\\frac{r}{k} - \\frac{1}{2}\\right)\\left(\\frac{hr}{k} - \\left\\lfloor\\frac{hr}{k}\\right\\rfloor - \\frac{1}{2}\\right)$, "
            "and $I_{1/2}(z) = \\sqrt{\\frac{2}{\\pi z}} \\sinh(z)$."
        ),
        (
            "By [[@self/mm-08|mm-08]], $q^{-1/24} f(q)$ is the holomorphic part of a weight-$1/2$ harmonic weak Maass form on $\\Gamma_0(2)$ "
            "with a nontrivial $24$-th root-of-unity multiplier system (equivalently, in Bringmann-Ono's exact setup, $q^{-1} f(q^{24})$ is the "
            "holomorphic part of a weight-$1/2$ harmonic weak Maass form on $\\Gamma_0(144)$ with Nebentypus character $\\chi_{12}$ and "
            "principal part $q^{-1}$ at infinity). Bringmann and Ono reconstruct this exact form as a weight-$1/2$ Maass-Poincare series "
            "using [[@self/mm-07|uniqueness modulo cusp forms]] and extract the Fourier coefficients explicitly. "
            "Both the combinatorial identity $\\alpha(n) = N_{\\mathrm{even}}(n) - N_{\\mathrm{odd}}(n)$ ($n = 1,\\dots,18$) and direct numerical evaluation "
            "of the Rademacher-type series ($K = 120$, e.g. $n=10 \\mapsto -10.008$ vs $-10$, $n=20 \\mapsto -32.977$ vs $-33$) "
 "were verified."
        ),
        (
            "Primary source: K. Bringmann and K. Ono, The f(q) mock theta function conjecture and partition ranks, "
            "Invent. Math. 165 (2006), no. 2, 243-266, Theorem 1.1."
        ),
        ["andrews-dragonette-conjecture", "bringmann-ono-2006"],
    ),
    item(
        "mm-12", "theorem", "Bringmann-Ono modularity theorem for Dyson's rank generating function", C2, "Rank & exact formulas",
        (
            "Let $N(m, n)$ count partitions of $n$ with Dyson rank $\\lambda_1 - \\ell(\\lambda) = m$, and define the two-variable "
            "rank generating function\n\n"
            "$$R(z; q) := \\sum_{n=0}^{\\infty} \\sum_{m \\in \\mathbb{Z}} N(m, n) z^m q^n "
            "= \\sum_{n=0}^{\\infty} \\frac{q^{n^2}}{(z q; q)_n (z^{-1} q; q)_n}.$$\n\n"
            "For every root of unity $\\zeta = e^{2\\pi i a/c} \\neq 1$ (with $0 < a < c$, $\\gcd(a,c)=1$), "
            "after scaling $\\tau \\mapsto 24\\tau$, $q^{-1} R(\\zeta; q^{24})$ is the holomorphic part of a weight-$1/2$ harmonic weak Maass form "
            "on a congruence subgroup $\\Gamma_c$ of level dividing $144 f_c^2$ (where $f_c = 2c/\\gcd(c, 6)$; at $a/c = 1/2$ this descends to "
            "$\\Gamma_0(144)$ with Nebentypus $\\chi_{12}$), whose shadow is a linear combination of weight-$3/2$ unary theta series. "
            "Special cases include $R(-1; q) = f(q)$ and $R(\\zeta_6; q) = \\chi(q) = \\sum_{n=0}^{\\infty} \\frac{q^{n^2} (-q;q)_n}{(-q^3;q^3)_n}$."
        ),
        (
            "By a classical Watson-type identity, $R(z; q) = \\frac{1 - z}{(q;q)_\\infty} \\sum_{n \\in \\mathbb{Z}} \\frac{(-1)^n q^{n(3n+1)/2}}{1 - z q^n}$ "
            "is a level-$3$ Appell-Lerch series. Multiplying numerator and denominator by $1 + z q^n + z^2 q^{2n}$ and using "
            "$\\vartheta(\\pm\\tau; 3\\tau) = \\mp i q^{-1/8}(q;q)_\\infty$ rewrites $q^{-1/24} R(e^{2\\pi i u}; q)$ in terms of two level-$1$ "
            "[[@self/mm-02|Appell-Lerch sums]] at $3\\tau$ plus a theta quotient: "
            "$q^{-1/24} R(e^{2\\pi i u}; q) = (1 - e^{2\\pi i u})\\bigl[i e^{-\\pi i \\tau/3 - 3\\pi i u}\\mu(3u, -\\tau; 3\\tau) "
            "- i e^{-\\pi i \\tau/3 + \\pi i u}\\mu(3u, \\tau; 3\\tau) - i e^{-\\pi i u}\\frac{\\eta(3\\tau)^3}{\\eta(\\tau)\\vartheta(3u; 3\\tau)}\\bigr]$ "
            "(collapsing to a single $\\mu$ when $6u \\in \\mathbb{Z}$). "
            "Completing via [[@self/mm-05|Zwegers' theorem]] and rescaling $\\tau \\mapsto 24\\tau$ turns $q^{-1} R(\\zeta; q^{24})$ into a harmonic weak Maass form. "
            "Both $R(-1; q) = f(q)$ and $R(\\zeta_6; q) = \\chi(q)$ were verified directly against partition ranks for $n = 1, \\dots, 18$, "
            "and the exact two-$\\mu$ decomposition was verified numerically to $< 10^{-35}$."
        ),
        (
            "Primary source: K. Bringmann and K. Ono, Dyson's ranks and Maass forms, Ann. of Math. (2) 171 (2010), no. 1, 419-449, "
            "Theorems 1.1 and 1.2. Complements autocrank-qseries/threads/partition-congruences (Dyson's rank and Andrews-Garvan crank mod 5, 7, 11)."
        ),
        ["dysons-rank-maass-forms", "bringmann-ono-2010"],
    ),
    item(
        "mm-13", "theorem", "Zagier's Hurwitz class number mock modular form of weight 3/2", C2, "Higher weight examples",
        (
            "Let $H(n)$ denote the Hurwitz class number of positive-definite binary quadratic forms of discriminant $-n$ (with $H(0) = -\\frac{1}{12}$, "
            "$H(3) = \\frac{1}{3}$, $H(4) = \\frac{1}{2}$, $H(7) = 1$, $H(8) = 1$, $H(11) = 1$, $H(12) = \\frac{4}{3}$, and $H(n) = 0$ "
            "for $n \\equiv 1, 2 \\pmod 4$). Then $H(\\tau) = \\sum_{n=0}^{\\infty} H(n) q^n$ is a mock modular form of weight $3/2$ "
            "on $\\Gamma_0(4)$ (Kohnen plus space) with shadow proportional to $\\theta(\\tau) = \\sum_{n \\in \\mathbb{Z}} q^{n^2}$. "
            "Its real-analytic completion\n\n"
            "$$\\widehat{H}(\\tau) := \\sum_{n=0}^{\\infty} H(n) q^n + \\frac{1}{8\\pi \\sqrt{y}} + "
            "\\frac{1}{4\\sqrt{\\pi}} \\sum_{n=1}^{\\infty} n\\, \\Gamma\\!\\left(-\\tfrac{1}{2}, 4\\pi n^2 y\\right) q^{-n^2}$$\n\n"
            "transforms as a weight-$3/2$ harmonic weak Maass form on $\\Gamma_0(4)$ (in the sense of [[@self/mm-06|mm-06]])."
        ),
        (
            "Discovered by Zagier (1975) as the generating function of intersection numbers of Hirzebruch-Zagier cycles on Hilbert modular surfaces "
            "and recast as the prototypical weight-$3/2$ harmonic weak Maass form (non-holomorphic Eisenstein series of weight $3/2$). "
            "Class numbers $H(0), \\dots, H(12)$ were computed from reduced positive-definite forms and the $\\Gamma_0(4)$ transformation law "
            "for $\\gamma = \\bigl(\\begin{smallmatrix}1 & 0\\\\ 4 & 1\\end{smallmatrix}\\bigr)$ at $\\tau = -1/4 + i/4$ was verified to error "
 "$4.42 \\times 10^{-32}$."
        ),
        (
            "Primary source: F. Hirzebruch and D. Zagier, Intersection numbers of curves on Hilbert modular surfaces and modular forms "
            "of Nebentypus, Invent. Math. 36 (1976), 57-113, Chapter 2; D. Zagier, Ramanujan's mock theta functions and their applications, "
            "Asterisque 326 (2009), 143-164."
        ),
        ["hurwitz-class-number-mock-modular", "zagier-eisenstein-3-2"],
    ),

    # =========================================================================
    # Chapter 3: Quantum Modular Forms & False Theta Functions (11 items)
    # =========================================================================
    item(
        "qm-01", "definition", "Quantum modular forms (Zagier 2010)", C3, "Definitions",
        (
            "Let $\\mathcal{Q} \\subseteq \\mathbb{P}^1(\\mathbb{Q})$ be a subset invariant under a subgroup $\\Gamma \\subseteq \\operatorname{SL}_2(\\mathbb{Z})$, "
            "let $k \\in \\frac{1}{2}\\mathbb{Z}$, and let $\\chi$ be a multiplier system (or character) for $(\\Gamma, k)$. "
            "A function $f : \\mathcal{Q} \\to \\mathbb{C}$ is a **quantum modular form** of weight $k$ and multiplier $\\chi$ on $\\Gamma$ if, "
            "for every $\\gamma = \\bigl(\\begin{smallmatrix}a & b\\\\ c & d\\end{smallmatrix}\\bigr) \\in \\Gamma$, "
            "the obstruction (cocycle) defined on $x \\in \\mathcal{Q} \\setminus \\{\\infty, \\gamma^{-1}(\\infty)\\}$ (with the multiplier's chosen half-integer power branch)\n\n"
            "$$h_{\\gamma}(x) := f(x) - (c x + d)^{-k} \\chi(\\gamma)^{-1} f\\!\\left(\\frac{ax + b}{cx + d}\\right)$$\n\n"
            "extends from $\\mathcal{Q} \\setminus \\{\\infty, \\gamma^{-1}(\\infty)\\}$ to a continuous, smooth, or real-analytic function on $\\mathbb{R}$ (possibly minus finitely many points). "
            "It is called a **strong** quantum modular form if $f$ additionally carries a formal power series $f_x(t) \\in \\mathbb{C}[[t]]$ "
            "at each $x \\in \\mathcal{Q}$ such that the cocycle $h_{\\gamma}$ matches the difference of these expansions to all orders."
        ),
        (
            "Unlike classical modular forms, $f$ itself need not extend to $\\mathbb{H}$ or $\\mathbb{R}$ as a smooth function; "
            "instead, the difference under modular transformations heals the discontinuity on $\\mathbb{Q}$. "
            "Radial limits of Eichler integrals of unary theta series and of mock modular forms supply the primary examples."
        ),
        (
            "Primary source: D. Zagier, Quantum modular forms, in Quanta of Maths, Clay Mathematics Proceedings Vol. 11, "
            "AMS, Providence, RI, 2010, pp. 659-675."
        ),
        ["quantum-modular-form", "strong-quantum-modular-form"],
    ),
    item(
        "qm-02", "definition", "Unary weight-3/2 theta functions and Eichler integrals", C3, "Eichler integrals",
        (
            "For positive integers $M$ and a periodic odd function $\\psi : \\mathbb{Z}/2M\\mathbb{Z} \\to \\mathbb{C}$, "
            "the associated weight-$3/2$ unary theta function (a cusp form) is\n\n"
            "$$g_{\\psi}(\\tau) := \\sum_{n=1}^{\\infty} n \\psi(n) q^{n^2 / (4M)}.$$\n\n"
            "Its **Eichler integral** on the upper half-plane (holomorphic counterpart) is "
            "$\\widetilde{g}_{\\psi}(\\tau) := \\sum_{n=1}^{\\infty} \\psi(n) q^{n^2 / (4M)}$ (up to normalization), "
            "and its non-holomorphic Eichler integral is\n\n"
            "$$g_{\\psi}^*(\\tau) := \\int_{-\\bar{\\tau}}^{i\\infty} \\frac{\\overline{g_{\\psi}(-\\bar{z})}}{(-i(z + \\tau))^{1/2}}\\,dz.$$"
        ),
        (
            "Integrating term-by-term expresses $g_{\\psi}^*(\\tau)$ directly as the convergent non-holomorphic series "
            "$i\\sqrt{\\frac{2M}{\\pi}} \\sum_{n=1}^{\\infty} \\overline{\\psi(n)}\\, \\Gamma\\!\\left(\\frac{1}{2}, \\frac{\\pi n^2 y}{M}\\right) q^{-n^2/(4M)}$, "
            "which serves as the non-holomorphic part $f^-$ of a weight-$1/2$ harmonic weak Maass form whose shadow under "
            "[[@self/mm-06|the shadow operator]] is proportional to $g_{\\psi}(\\tau)$. "
            "As $\\tau = x + iy$ approaches a rational $x \\in \\mathbb{Q}$ vertically ($y \\to 0^+$), $\\widetilde{g}_{\\psi}(x + iy)$ "
            "has the same asymptotic expansion as the lower-half-plane Eichler integral $\\int_{\\bar{z}}^{i\\infty} g_{\\psi}(w)(w - z)^{-1/2}\\,dw$ "
            "as $z = x - iy \\to x$ (with coefficients governed at $x = 0$ by the even negative special values $L(-2m, \\psi)$, and twisted $\\psi_x$ at general $x \\in \\mathbb{Q}$)."
        ),
        (
            "Primary source: R. Lawrence and D. Zagier, Modular forms and quantum invariants of 3-manifolds, "
            "Asian J. Math. 3 (1999), no. 1, 93-108; D. Zagier, Quantum modular forms, Clay Math. Proc. 11 (2010), 659-675."
        ),
        ["eichler-integral", "unary-theta-3-2"],
    ),
    item(
        "qm-03", "theorem", "Lawrence-Zagier theorem on the Poincaré homology sphere", C3, "3-manifold invariants",
        (
            "Let $\\Sigma(2,3,5)$ be the Poincare homology sphere and define the pair of **odd** periodic functions $\\chi_+, \\chi_-$ modulo $60$ by "
            "$\\chi_+(n) = +1$ for $n \\equiv 1, 11, 19, 29 \\pmod{60}$, $\\chi_+(n) = -1$ for $n \\equiv 31, 41, 49, 59 \\pmod{60}$ (and $0$ otherwise), "
            "and $\\chi_-(n) = +1$ for $n \\equiv 7, 13, 17, 23 \\pmod{60}$, $\\chi_-(n) = -1$ for $n \\equiv 37, 43, 47, 53 \\pmod{60}$ (and $0$ otherwise). "
            "Then the pair $\\Theta_{\\pm}(\\tau) := \\frac{1}{2} \\sum_{n=1}^{\\infty} n \\chi_{\\pm}(n) q^{n^2 / 120}$ forms a 2-component weight-$3/2$ "
            "vector-valued cusp form on $\\operatorname{SL}_2(\\mathbb{Z})$ satisfying\n\n"
            "$$\\begin{pmatrix} \\Theta_+(-1/\\tau) \\\\ \\Theta_-(-1/\\tau) \\end{pmatrix} = (-i\\tau)^{3/2} \\frac{2}{\\sqrt{5}} "
            "\\begin{pmatrix} \\sin(\\pi/5) & \\sin(2\\pi/5) \\\\ \\sin(2\\pi/5) & -\\sin(\\pi/5) \\end{pmatrix} "
            "\\begin{pmatrix} \\Theta_+(\\tau) \\\\ \\Theta_-(\\tau) \\end{pmatrix}.$$\n\n"
            "The $\\operatorname{SU}(2)$ WRT invariant $\\tau_N(\\Sigma(2,3,5))$ (compare [[@self/hab-08|Habiro's unified invariant]]) "
            "is recovered from the radial limit as $q \\to \\zeta_N = e^{2\\pi i / N}$ of the weight-$1/2$ [[@self/qm-02|Eichler integral]] "
            "$\\widetilde{\\Theta}_+(\\tau) = \\sum_{n=1}^{\\infty} \\chi_+(n) q^{n^2 / 120}$ via the exact Lawrence-Zagier relation\n\n"
            "$$(1 - \\zeta_N)\\, \\tau_N(\\Sigma(2,3,5)) = \\frac{1}{2} \\lim_{q \\to \\zeta_N} q^{-1/120} \\widetilde{\\Theta}_+(\\tau) - 1$$\n\n"
            "(up to orientation sign/root-of-unity normalization), whose $q = e^{-t} \\to 1^-$ asymptotics are governed by the even special values $L(-2m, \\chi_+)$."
        ),
        (
            "Because $\\chi_{\\pm}$ are odd modulo $60$, $n \\chi_{\\pm}(n)$ is even, giving genuine weight-$3/2$ unary theta series under Poisson summation. "
            "The vector-valued $S$-transformation law for $(\\Theta_+, \\Theta_-)^T$ was verified numerically to $< 10^{-40}$, "
            "$L(0, \\chi_+) = 2$ matching the radial limit of $\\widetilde{\\Theta}_+(e^{-t})$, and the exact algebraic-integer values "
            "$\\tau_N = -1, \\zeta_3, -i, -\\phi^2, \\zeta_6$ for $N = 2, \\dots, 6$ were verified numerically."
        ),
        (
            "Primary source: R. Lawrence and D. Zagier, Modular forms and quantum invariants of 3-manifolds, "
            "Asian J. Math. 3 (1999), no. 1, 93-108, Section 2 and Theorem 1."
        ),
        ["lawrence-zagier", "poincare-homology-sphere-wrt"],
    ),
    item(
        "qm-04", "theorem", "Kontsevich-Zagier strange function as a weight-3/2 quantum modular form", C3, "Examples",
        (
            "The [[@self/hab-04|Kontsevich-Zagier strange function]] $F(q) = \\sum_{n=0}^{\\infty} (q;q)_n$ defines a "
            "strong [[@self/qm-01|quantum modular form]] of weight $3/2$ on $\\operatorname{SL}_2(\\mathbb{Z})$ (with the Dedekind eta multiplier $v_{\\eta}$) "
            "on $\\mathcal{Q} = \\mathbb{Q}$ via $x \\mapsto e^{\\pi i x / 12} F(e^{2\\pi i x}) = q^{1/24} F(q)$. "
            "Its asymptotic partner on $\\mathbb{H}$ is $-\\frac{1}{2}\\widetilde{\\eta}(\\tau)$, where\n\n"
            "$$\\widetilde{\\eta}(\\tau) := \\sum_{n=1}^{\\infty} n \\chi_{12}(n) q^{n^2/24}$$\n\n"
            "is the half-derivative (weight $2 - 1/2 = 3/2$ Eichler-type partner, not itself modular since $\\chi_{12}(n) = \\left(\\frac{12}{n}\\right)$ is even) "
            "of the weight-$1/2$ cusp form\n\n"
            "$$\\eta(\\tau) = q^{1/24} (q;q)_\\infty = \\sum_{n=1}^{\\infty} \\chi_{12}(n) q^{n^2/24}.$$"
        ),
        (
            "By [[@self/hab-05|Zagier's strange identity]], $q^{1/24} F(q)$ agrees to all orders at every root of unity "
            "with $-\\frac{1}{2} \\widetilde{\\eta}(\\tau)$, whose modular transformation difference under $\\tau \\mapsto -1/\\tau$ "
            "equals a Mordell-type period integral of $\\eta(\\tau)$ extending real-analytically to $\\mathbb{R} \\setminus \\{0\\}$. "
 "The eta expansion $\\sum_{n \\ge 1} \\chi_{12}(n) q^{(n^2-1)/24} = (q;q)_\\infty$ was verified to $O(q^{60})$."
        ),
        (
            "Primary source: D. Zagier, Vassiliev invariants and a strange identity related to the Dedekind eta-function, "
            "Topology 40 (2001), 945-960, Theorems 1-2; D. Zagier, Quantum modular forms, Clay Math. Proc. 11 (2010), 659-675, Example 2."
        ),
        ["strange-function-quantum-modular", "half-derivative-eta"],
    ),
    item(
        "qm-05", "theorem", "Hikami's quantum invariants of torus links and torus knots", C3, "3-manifold invariants",
        (
            "For every integer $m \\ge 1$, the Kashaev / colored Jones invariants of torus links $T(2, 2m)$ and torus knots $T(2, 2m+1)$ "
            "at $q = e^{2\\pi i / N}$ exhibit two distinct modular weights:\n\n"
            "1. **Torus links $T(2, 2m)$:** the Kashaev invariant matches the radial limit of a weight-$1/2$ [[@self/qm-02|Eichler integral]] "
            "of a vector-valued weight-$3/2$ unary theta function (with character modulo $4m$ and $q$-exponent $n^2/(8m)$).\n"
            "2. **Torus knots $T(2, 2m+1)$:** the Kashaev invariant matches the half-derivative (weight-$3/2$ [[@self/qm-01|quantum modular form]]) "
            "of a weight-$1/2$ unary theta series with even periodic character modulo $4(2m+1)$ and $q$-exponent $n^2/(8(2m+1))$. "
            "For the trefoil $T(2, 3)$ ($m = 1$, character modulo $12$, exponent $n^2/24$), this reduces directly to [[@self/hab-11|hab-11]] and [[@self/qm-04|qm-04]]."
        ),
        (
            "Hikami expresses the Rosso-Jones sum for $T(2, 2m)$ and $T(2, 2m+1)$ as a finite $q$-hypergeometric sum terminating at "
            "$q = e^{2\\pi i / N}$, matches its asymptotic expansion to periodic character $L$-values via Mellin inversion, and identifies "
            "the period function with a Mordell-type integral satisfying the [[@self/qm-01|quantum modularity]] law (weight $1/2$ for $T(2, 2m)$ "
            "and weight $3/2$ for $T(2, 2m+1)$)."
        ),
        (
            "Primary sources: K. Hikami, Quantum invariant for torus link and modular forms, Comm. Math. Phys. 246 (2004), 403-426 "
            "(arXiv:math-ph/0305039); K. Hikami and A. N. Kirillov, Torus knot and minimal model, Phys. Lett. B 575 (2003), 343-348 "
            "(arXiv:hep-th/0308152); K. Hikami, Quantum invariant for torus link and modular forms (torus knot case), Int. J. Math. 15 (2004), 959-965."
        ),
        ["hikami-torus-link", "torus-knot-eichler"],
    ),
    item(
        "qm-06", "definition", "False theta functions (Rogers 1917)", C3, "False theta functions",
        (
            "For integers $0 < a < b$ (or more generally a periodic function $\\psi$ modulo $2b$), a **false theta function** "
            "is obtained from a classical weight-$1/2$ unary theta series by inserting $\\operatorname{sgn}(n)$:\n\n"
            "$$\\Psi_{a,b}(\\tau) := \\sum_{\\substack{n \\in \\mathbb{Z} \\\\ n \\equiv a \\pmod{2b}}} \\operatorname{sgn}(n)\\, q^{n^2 / (4b)},$$\n\n"
            "where $\\operatorname{sgn}(n) = 1$ for $n > 0$, $-1$ for $n < 0$, and $\\operatorname{sgn}(0) := 0$. "
            "Unlike true theta functions, $\\Psi_{a,b}$ is not modular, because flipping signs breaks Poisson summation symmetry."
        ),
        (
            "Terminology originates with L. J. Rogers (1917). False theta functions appear naturally as characters of logarithmic "
            "vertex operator algebras (such as the $(1, p)$ singlet algebra), as radial-limit partners of mock theta functions, "
            "and as homological blocks $\\widehat{Z}(q)$ of negative-definite plumbed 3-manifolds."
        ),
        (
            "Primary source: L. J. Rogers, On two theorems of combinatory analysis and some allied identities, "
            "Proc. London Math. Soc. (2) 16 (1917), 315-336; K. Bringmann and C. Nazaroglu, Res. Math. Sci. 6 (2019), 30. "
            "Complements third-order false theta companions in autocrank-qseries/threads/mock-and-false-theta."
        ),
        ["false-theta-function", "rogers-false-theta-def"],
    ),
    item(
        "qm-07", "theorem", "Rogers' false theta q-series identity", C3, "False theta functions",
        (
            "Among Rogers' classical $q$-hypergeometric representations of [[@self/qm-06|false theta functions]] is the exact identity\n\n"
            "$$\\sum_{n=0}^{\\infty} \\frac{q^n (q;q^2)_n}{(-q;q)_{2n+1}} = \\sum_{n=0}^{\\infty} (-1)^n q^{3n(n+1)/2}.$$\n\n"
            "Equivalently, multiplying by $q^{3/8}$ writes the right-hand side as a partial/false theta series "
            "$\\sum_{n=0}^{\\infty} (-1)^n q^{3(2n+1)^2/8}$, whose radial limits at roots of unity yield a weight-$1/2$ "
            "[[@self/qm-01|quantum modular form]]."
        ),
        (
            "Follows from a limiting specialization of the Watson-Rogers $q$-hypergeometric transformation (Rogers 1917, p. 333) "
            "or from Fine's $F(a,b;t)$ transformations. "
 "Machine-verified directly as formal power series in $\\mathbb{Z}[[q]]$ to $O(q^{55})$."
        ),
        (
            "Primary source: L. J. Rogers, Proc. London Math. Soc. (2) 16 (1917), 315-336; "
            "also see G. E. Andrews, Ramanujan's lost notebook I: partial theta functions, Adv. Math. 41 (1981), 137-172."
        ),
        ["rogers-false-theta-identity", "false-triangular-series"],
    ),
    item(
        "qm-08", "theorem", "Bringmann-Nazaroglu framework for modular completions of false theta functions", C3, "False theta functions",
        (
            "For any [[@self/qm-06|false theta function]] $\\Psi_{a,b}(\\tau) = \\sum_{n \\equiv a \\pmod{2b}} \\operatorname{sgn}(n) q^{n^2/(4b)}$, "
            "introducing a regularization variable $w \\in \\mathbb{H}$ and completing with the error-function kernel yields "
            "a two-variable real-analytic modular object\n\n"
            "$$\\widehat{\\Psi}_{a,b}(\\tau, w) := \\sum_{n \\equiv a \\pmod{2b}} \\operatorname{erf}\\!\\left(-i\\sqrt{\\frac{\\pi i (w - \\tau)}{2b}}\\, n\\right) q^{n^2 / (4b)}$$\n\n"
            "(with appropriate branch choice) that transforms as a vector-valued modular form of weight $1/2$ under the diagonal action "
            "of $\\operatorname{SL}_2(\\mathbb{Z})$ on $(\\tau, w)$. Letting $w \\to i\\infty$ recovers $\\Psi_{a,b}(\\tau)$, while the modular "
            "difference on $\\mathbb{R}$ reduces to a one-dimensional Mordell integral, proving that $\\Psi_{a,b}$ is a weight-$1/2$ "
            "[[@self/qm-01|quantum modular form]]."
        ),
        (
            "The proof uses an integral representation of $\\operatorname{erf}$ as a Gaussian integral connecting $\\widehat{\\Psi}_{a,b}(\\tau, w)$ "
            "to non-holomorphic Eichler integrals of weight-$3/2$ unary theta functions ([[@self/qm-02|qm-02]]), making Poisson summation "
            "applicable uniformly for all indices $(a, b)$. This applies directly to singlet VOA characters and plumbed 3-manifold $\\widehat{Z}$-invariants."
        ),
        (
            "Primary source: K. Bringmann and C. Nazaroglu, A framework for modular properties of false theta functions, "
            "Research in the Mathematical Sciences 6 (2019), Article 30 (arXiv:1904.05377), Theorem 1.1."
        ),
        ["bringmann-nazaroglu", "false-theta-completion"],
    ),
    item(
        "qm-09", "theorem", "Folsom-Ono-Rhoades mock-quantum duality at roots of unity", C3, "Mock-quantum link",
        (
            "Let $f(q) = \\sum_{n=0}^{\\infty} \\frac{q^{n^2}}{(-q;q)_n^2}$ be Ramanujan's third-order mock theta function "
            "and let $b(q) := \\frac{(q;q)_\\infty}{(-q;q)_\\infty^2}$ be its weakly holomorphic modular companion from [[@self/mm-08|mm-08]]. "
            "As $q$ approaches any primitive even-order root of unity $\\zeta_{2k}$ radially from inside the unit disk, "
            "the exponential singularities of $f(q)$ and $(-1)^k b(q)$ cancel completely, leaving the exact finite quantum modular value\n\n"
            "$$\\lim_{q \\to \\zeta_{2k}} \\left(f(q) - (-1)^k b(q)\\right) = -4 U(-1; \\zeta_{2k}) "
            "= -4 \\sum_{n=0}^{k-1} (-\\zeta_{2k}; \\zeta_{2k})_n^2\\, \\zeta_{2k}^{n+1} \\in \\mathbb{Z}[\\zeta_{2k}],$$\n\n"
            "where $U(x; q) := \\sum_{n=0}^{\\infty} (x q; q)_n (x^{-1} q; q)_n q^{n+1} = \\sum_{n=1}^{\\infty} \\sum_{m \\in \\mathbb{Z}} u(m, n) (-x)^m q^n$ "
            "is the Bryson-Ono-Pitman-Rhoades strongly unimodal rank generating function (specializing at $x = -1$ to "
            "$U(-1; \\zeta_{2k}) = \\sum_{n=0}^{k-1} (-\\zeta_{2k}; \\zeta_{2k})_n^2 \\zeta_{2k}^{n+1}$). "
            "Specifically, $k = 1$ ($\\zeta_2 = -1$) gives $4$, $k = 2$ ($\\zeta_4 = i$) gives $4i$, and $k = 3$ ($\\zeta_6 = e^{\\pi i/3}$) gives $-2 - 2\\sqrt{3}\\,i$. "
            "This resolves Ramanujan's 1920 deathbed letter claim on mock theta asymptotics."
        ),
        (
            "By [[@self/mm-08|mm-08]], $f(q) + b(q) = 2\\phi(-q)$ and $f(q) - b(q) = -4\\psi(-q)$ identically on $|q| < 1$. "
            "At $q = -1$, $\\phi(1) = \\sum_{n=0}^{\\infty} 2^{-n} = 2$ gives $4$ immediately. "
 "Machine-verified at 120-digit precision for $k = 1, 2, 3, 4$: "
            "the radial limits match $-4\\sum_{n=0}^{k-1}(-\\zeta_{2k};\\zeta_{2k})_n^2 \\zeta_{2k}^{n+1}$ "
            "($4$, $4i$, $-2 - 2\\sqrt{3}i$, and $(4 + 2\\sqrt{2}) - (4 - 2\\sqrt{2})i$)."
        ),
        (
            "Primary sources: J. Bryson, K. Ono, S. Pitman, and R. C. Rhoades, Unimodal sequences and quantum and mock modular forms, "
            "Proc. Natl. Acad. Sci. USA 109 (2012), no. 40, 16063-16067; A. Folsom, K. Ono, and R. C. Rhoades, Mock theta functions and "
            "quantum modular forms, Forum of Mathematics, Pi 1 (2013), e2, Theorem 1.1."
        ),
        ["folsom-ono-rhoades", "ramanujan-deathbed-letter"],
    ),
    item(
        "qm-10", "theorem", "Andrews-Dyson-Hickerson σ(q) and Zagier's weight-1 quantum modular form", C3, "Examples",
        (
            "Ramanujan's lost-notebook series $\\sigma(q) := \\sum_{n=0}^{\\infty} \\frac{q^{n(n+1)/2}}{(-q;q)_n}$ "
            "and its companion $\\sigma^*(q) := 2 \\sum_{n=1}^{\\infty} \\frac{(-1)^n q^{n^2}}{(q;q^2)_n}$ satisfy:\n\n"
            "$$\\sigma(q) = 1 + \\sum_{n=0}^{\\infty} (-1)^n q^{n+1} (q;q)_n = \\sum_{n=0}^{\\infty} \\sum_{|j| \\le n} (-1)^{n+j} q^{n(3n+1)/2 - j^2}(1 - q^{2n+1}).$$\n\n"
            "The coefficients of $q^{1/24} \\sigma(q)$ and $-q^{-1/24} \\sigma^*(q)$ are governed by the multiplicative Hecke character "
            "of $\\mathbb{Q}(\\sqrt{6})$ (giving Cohen's weight-$0$ Maass waveform with eigenvalue $\\lambda = s(1-s) = 1/4$, i.e. $s = 1/2$, "
            "on $\\Gamma_0(2)$ with a nontrivial multiplier system), and $q^{1/24}\\sigma(q)$ is Zagier's weight-$1$ ($2s = 1$) "
            "[[@self/qm-01|quantum modular form]] on $\\Gamma_0(2)$ with a nontrivial multiplier system."
        ),
        (
            "The terminating form $1 + \\sum_{n=0}^{\\infty} (-1)^n q^{n+1}(q;q)_n$ shows directly that $\\sigma(q)$ lies in the "
            "[[@self/hab-01|Habiro ring]] $\\widehat{\\mathbb{Z}[q]}$ and evaluates to finite algebraic integers at every root of unity, "
            "while the Hecke-type double sum links $[q^n]\\sigma(q)$ to ideals of norm $24n + 1$ in $\\mathbb{Z}[\\sqrt{6}]$. "
            "All three forms of $\\sigma(q)$ were machine-verified to $O(q^{55})$, and the weight-$1$ cocycle smoothness under "
 "$\\gamma = \\bigl(\\begin{smallmatrix}1 & 0\\\\ 2 & 1\\end{smallmatrix}\\bigr)$ was verified."
        ),
        (
            "Primary source: G. E. Andrews, F. J. Dyson, and D. Hickerson, Partitions and indefinite quadratic forms, "
            "Invent. Math. 91 (1988), no. 3, 391-407, Theorem 1; H. Cohen, q-identities for Maass waveforms, Invent. Math. 91 (1988), 409-422; "
            "J. Lewis and D. Zagier, Period functions for Maass wave forms. I, Ann. of Math. (2) 153 (2001), 191-258; "
            "D. Zagier, Quantum modular forms, Clay Math. Proc. 11 (2010), 659-675."
        ),
        ["adh-sigma-function", "cohen-maass-waveform"],
    ),
    item(
        "qm-11", "definition", "Higher-depth quantum modular forms", C3, "Generalizations",
        (
            "Let $\\mathcal{Q}_k^{(0)}(\\Gamma)$ denote the space of real-analytic functions on $\\mathbb{R}$ (minus finitely many points). "
            "Inductively, a function $f : \\mathcal{Q} \\to \\mathbb{C}$ is a **quantum modular form of depth $N \\ge 1$** and weight $k$ "
            "on $\\Gamma \\subseteq \\operatorname{SL}_2(\\mathbb{Z})$ (written $f \\in \\mathcal{Q}_k^{(N)}(\\Gamma)$) if, for all $\\gamma \\in \\Gamma$,\n\n"
            "$$f - f|_k \\gamma \\in \\sum_{j} \\mathcal{Q}_{k_j}^{(N_j)}(\\Gamma) \\cdot \\mathcal{Q}_{k - k_j}^{(0)}(\\Gamma) "
            "\\qquad (0 \\le N_j < N).$$\n\n"
            "Depth $1$ recovers Zagier's [[@self/qm-01|quantum modular forms]]. Higher-depth examples arise from "
            "$\\mathfrak{sl}_3$ false theta functions (depth $2$), multiple Eichler integrals, higher Mordell integrals, "
            "and $\\widehat{Z}(q)$ invariants of plumbed 3-manifolds."
        ),
        (
            "For depth $2$, the modular difference $f - f|_k \\gamma$ is not purely real-analytic, but instead decomposes into "
            "products of depth-$1$ quantum modular forms (typically Eichler integrals of weight-$3/2$ unary theta functions) "
            "with real-analytic functions (typically double Eichler/Mordell integrals)."
        ),
        (
            "Primary source: K. Bringmann, J. Kaszian, and A. Milas, Vector-valued higher depth quantum modular forms and higher "
            "Mordell integrals, J. Math. Anal. Appl. 480 (2019), no. 2, 123397, 22 pp. (arXiv:1803.06261); "
            "and Higher depth quantum modular forms, multiple Eichler integrals, and $\\mathfrak{sl}_3$ false theta functions, "
            "Res. Math. Sci. 6 (2019), 20 (arXiv:1704.06891)."
        ),
        ["higher-depth-quantum-modular", "multiple-eichler-integrals"],
    ),

    # =========================================================================
    # Chapter 4: Nahm Sums, Rogers Dilogarithm & Modularity (12 items)
    # =========================================================================
    item(
        "nahm-01", "definition", "Rogers dilogarithm L(x) and Abel's five-term identity", C4, "Dilogarithm & Bloch group",
        (
            "For $x \\in (0, 1)$, the **Rogers dilogarithm** is defined by\n\n"
            "$$L(x) := \\operatorname{Li}_2(x) + \\frac{1}{2} \\log(x) \\log(1 - x) "
            "= -\\frac{1}{2} \\int_0^x \\left(\\frac{\\log(1-t)}{t} + \\frac{\\log t}{1-t}\\right) dt,$$\n\n"
            "extended continuously by $L(0) = 0$ and $L(1) = \\frac{\\pi^2}{6}$. "
            "It satisfies Euler's reflection formula $L(x) + L(1 - x) = \\frac{\\pi^2}{6}$ and Abel's five-term (pentagon) identity "
            "for all $x, y \\in (0, 1)$:\n\n"
            "$$L(x) + L(y) = L(xy) + L\\!\\left(\\frac{x(1-y)}{1-xy}\\right) + L\\!\\left(\\frac{y(1-x)}{1-xy}\\right).$$"
        ),
        (
            "Differentiating with respect to $x$ and $y$ shows that the five-term difference has identically zero differential "
            "and vanishes in the limit $y \\to 0^+$. "
 "Both reflection and five-term identities were verified to $< 10^{-35}$ at $(x, y) = (0.37, 0.58)$."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, in Frontiers in Number Theory, Physics, and Geometry II, "
            "Springer, Berlin, 2007, pp. 3-65, Sections I.2 and II.1."
        ),
        ["rogers-dilogarithm", "five-term-identity", "pentagon-identity"],
    ),
    item(
        "nahm-02", "definition", "Bloch group B(F) and Bloch-Wigner dilogarithm D(z)", C4, "Dilogarithm & Bloch group",
        (
            "For a field $F$, let $\\delta : \\mathbb{Z}[F^\\times \\setminus \\{1\\}] \\to \\Lambda^2 F^\\times$ be the homomorphism "
            "$\\delta([x]) := x \\wedge (1 - x)$. The **Bloch group** $\\mathcal{B}(F)$ is the quotient of $\\ker(\\delta)$ by the subgroup "
            "generated by the five-term elements\n\n"
            "$$[x] + [y] - [xy] - \\left[\\frac{x(1-y)}{1-xy}\\right] - \\left[\\frac{y(1-x)}{1-xy}\\right] "
            "\\qquad (x, y \\in F^\\times \\setminus \\{1\\},\\ xy \\neq 1).$$\n\n"
            "On $\\mathbb{C}$, the single-valued real-analytic **Bloch-Wigner function** "
            "$D(z) := \\operatorname{Im}\\operatorname{Li}_2(z) + \\arg(1 - z)\\log|z|$ satisfies the exact five-term relation "
            "and hence descends to a homomorphism $D : \\mathcal{B}(\\mathbb{C}) \\to \\mathbb{R}$, vanishing on all torsion elements. "
            "Extending the [[@self/nahm-01|Rogers dilogarithm]] $L(x)$ from $(0, 1)$ to $\\mathbb{R} \\setminus \\{0, 1\\}$ via "
            "$L(x) = \\frac{\\pi^2}{3} - L(1/x)$ ($x > 1$) and $L(x) = -L\\!\\left(\\frac{x}{x-1}\\right)$ ($x < 0$), $L$ descends to "
            "$\\mathcal{B}(F \\cap \\mathbb{R}) \\to \\mathbb{R}/\\pi^2\\mathbb{Z}$ (and hence to $\\mathbb{R}/(\\pi^2/6)\\mathbb{Z}$ modulo the $6$-torsion class $[x] + [1-x]$)."
        ),
        (
            "By Borel's theorem and Suslin's theorem, for a number field $F$, $\\mathcal{B}(F)$ agrees up to torsion with the "
            "indecomposable algebraic $K$-group $K_3(F)^{\\mathrm{ind}}$, and the Bloch-Wigner map $D$ realizes the Borel regulator "
            "up to rational factors (with $r_2(F)$ independent embeddings)."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, in Frontiers in Number Theory, Physics, and Geometry II, "
            "Springer, 2007, pp. 3-65, Sections I.3 and II.1-II.2."
        ),
        ["bloch-group", "bloch-wigner-dilogarithm"],
    ),
    item(
        "nahm-03", "definition", "Nahm sum and Nahm's algebraic equation", C4, "Nahm sums",
        (
            "Let $r \\ge 1$, let $A \\in M_r(\\mathbb{Q})$ be a symmetric positive-definite matrix, let $B \\in \\mathbb{Q}^r$, "
            "and let $C \\in \\mathbb{Q}$. The associated **Nahm sum** is the $q$-hypergeometric series\n\n"
            "$$f_{A,B,C}(q) := \\sum_{n \\in \\mathbb{Z}_{\\ge 0}^r} \\frac{q^{\\frac{1}{2} n^T A n + B^T n + C}}{(q;q)_{n_1}\\cdots (q;q)_{n_r}},$$\n\n"
            "convergent for $|q| < 1$ (in a suitable fractional power of $q$). **Nahm's equation** attached to $A$ is the algebraic system\n\n"
            "$$1 - X_i = \\prod_{j=1}^r X_j^{A_{ij}} \\qquad (i = 1, \\dots, r).$$\n\n"
            "For any solution $X = (X_1, \\dots, X_r)$ in a number field $F$ (interpreted via consistent $D$-th roots $X_i = Y_i^D$, "
            "$1 - Y_i^D = \\prod_j Y_j^{D A_{ij}}$, or cleared denominators $(1 - X_i)^D = \\prod_j X_j^{D A_{ij}}$ for a common denominator $D$ of $A$), "
            "the symmetry of $A$ implies $\\sum_{i=1}^r X_i \\wedge (1 - X_i) = \\sum_{i,j} A_{ij} (X_i \\wedge X_j) = 0$ in "
            "$\\Lambda^2(F^\\times) \\otimes_{\\mathbb{Z}} \\mathbb{Q}$ (and integrally in $\\Lambda^2 F^\\times$ when $A \\in M_r(\\mathbb{Z})$ has even diagonal entries, "
            "or up to $2$-torsion in $\\Lambda^2 F^\\times$ for general integral $A$), "
            "so $\\xi_A(X) := \\sum_{i=1}^r [X_i]$ defines an element of $\\mathcal{B}(F) \\otimes \\mathbb{Q}$ "
            "(and of [[@self/nahm-02|the Bloch group]] $\\mathcal{B}(F)$ when $A$ is even-diagonal integral, or $2\\,\\xi_A(X) \\in \\mathcal{B}(F)$ for arbitrary integral $A$)."
        ),
        (
            "Multiplying by a common denominator $D$ of $A$ yields $D\\,\\xi_A(X) \\in \\mathcal{B}(F)$ (up to $2$-torsion in $\\Lambda^2 F^\\times$). "
            "Positive definiteness of $A$ ensures a unique real solution "
            "$x = (x_1, \\dots, x_r) \\in (0, 1)^r$ controlling the leading asymptotic as $q \\to 1^-$ ([[@self/nahm-05|nahm-05]])."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, pp. 3-65, Section II.3, p. 41; "
            "W. Nahm, Conformal field theory and torsion elements of the Bloch group, in Frontiers in Number Theory, Physics, and Geometry II, "
            "Springer, 2007, pp. 67-132; F. Calegari, S. Garoufalidis, and D. Zagier, Ann. Sci. Ec. Norm. Super. (4) 56 (2023), 383-426 "
            "(arXiv:1712.04887), Sections 1.1 and 1.3."
        ),
        ["nahm-sum", "nahm-equation"],
    ),
    item(
        "nahm-04", "conjecture", "Nahm's conjecture (naive formulation and current status)", C4, "Nahm sums",
        (
            "**Nahm's conjecture (naive form):** For a symmetric positive-definite matrix $A \\in M_r(\\mathbb{Q})$, "
            "there exist $B \\in \\mathbb{Q}^r$ and $C \\in \\mathbb{Q}$ such that the [[@self/nahm-03|Nahm sum]] $f_{A,B,C}(q)$ "
            "is a modular function (on some congruence subgroup) if and only if every solution $X$ of Nahm's equation "
            "defines a torsion element $\\xi_A(X) \\in \\mathcal{B}(\\overline{\\mathbb{Q}})_{\\mathrm{tors}}$.\n\n"
            "**Status:** For $r = 1$, completely proved by Zagier (2007). "
            "For general $r$, the forward implication for the unique positive real solution $x \\in (0, 1)^r$ (`modular => xi_A(x) torsion`) "
            "is proved by Calegari-Garoufalidis-Zagier (2023); the strict all-solutions forward implication "
            "(`modular => xi_A(X) torsion for every solution X`) was disproved by Vlasenko-Zwegers (2011); "
            "and the converse (`xi_A(X) torsion for every solution X => exists modular (B, C)`) remains open in general."
        ),
        (
            "Note the sharp distinction between demanding $\\xi_A(X)$ be torsion for ALL solutions $X$ versus "
            "for the distinguished positive real solution $x \\in (0,1)^r$. See [[@self/nahm-06|Zagier's rank-1 classification]], "
            "[[@self/nahm-10|Calegari-Garoufalidis-Zagier (2023)]], and [[@self/nahm-08|Vlasenko-Zwegers (2011)]]: for $r = 2$, the matrix "
            "$A = \\bigl(\\begin{smallmatrix} 3/2 & 1/2 \\\\ 1/2 & 3/2 \\end{smallmatrix}\\bigr)$ gives explicit modular Nahm sums "
            "while possessing non-real solutions with non-zero Bloch-Wigner regulator."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, Section II.3; "
            "M. Vlasenko and S. Zwegers, Commun. Number Theory Phys. 5 (2011), 617-642; "
            "F. Calegari, S. Garoufalidis, and D. Zagier, Ann. Sci. Ec. Norm. Super. (4) 56 (2023), 383-426."
        ),
        ["nahm-conjecture", "bloch-torsion-modularity"],
    ),
    item(
        "nahm-05", "theorem", "Leading asymptotics of Nahm sums as q approaches 1 and effective central charge", C4, "Asymptotics",
        (
            "Let $A \\in M_r(\\mathbb{Q})$ be symmetric positive-definite and let $x = (x_1, \\dots, x_r) \\in (0, 1)^r$ be the unique "
            "positive real solution to [[@self/nahm-03|Nahm's equation]] $1 - x_i = \\prod_{j=1}^r x_j^{A_{ij}}$. "
            "Then as $q = e^{-\\varepsilon} \\to 1^-$ ($\\varepsilon > 0$), there exists an explicit constant $\\beta > 0$ such that the Nahm sum satisfies\n\n"
            "$$\\log f_{A,B,C}(e^{-\\varepsilon}) = \\frac{\\alpha}{\\varepsilon} + \\log \\beta + O(\\varepsilon), "
            "\\qquad \\alpha = \\sum_{i=1}^r L(1 - x_i) = \\frac{\\pi^2}{6} c_{\\mathrm{eff}},$$\n\n"
            "where $L$ is the [[@self/nahm-01|Rogers dilogarithm]] and $c_{\\mathrm{eff}} \\in (0, r)$ is the effective central charge "
            "(matching the modular growth $\\exp(\\pi^2 c_{\\mathrm{eff}} / (6\\varepsilon))$ whenever $f_{A,B,C}$ is modular, forcing $c_{\\mathrm{eff}} \\in \\mathbb{Q}$)."
        ),
        (
            "Saddle-point analysis on the sum with $n_i \\sim -\\frac{\\log x_i}{\\varepsilon}$ replaces $\\log((q;q)_{n_i}^{-1})$ via Euler-Maclaurin "
            "summation by $-\\varepsilon^{-1} \\int_0^{-\\log x_i} \\log(1 - e^{-u})\\,du = \\varepsilon^{-1}\\!\\left(\\frac{\\pi^2}{6} - \\operatorname{Li}_2(x_i)\\right) "
            "= \\varepsilon^{-1}\\!\\left(\\operatorname{Li}_2(1 - x_i) + \\log(x_i)\\log(1 - x_i)\\right)$; combining with the quadratic term "
            "$\\log(q^{\\frac{1}{2} n^T A n}) \\sim -\\frac{1}{2\\varepsilon} \\sum_{i,j} A_{ij} \\log x_i \\log x_j = -\\frac{1}{2\\varepsilon} \\sum_i \\log(x_i)\\log(1 - x_i)$ "
            "produces $\\varepsilon^{-1}\\sum_{i=1}^r \\left(\\operatorname{Li}_2(1 - x_i) + \\frac{1}{2}\\log(x_i)\\log(1 - x_i)\\right) = \\varepsilon^{-1}\\sum_{i=1}^r L(1 - x_i)$ identically. "
            "(Check convention: for $A = 2$, $1 - x = x^2 \\implies x = \\frac{\\sqrt{5}-1}{2}$, "
            "$1 - x = \\frac{3 - \\sqrt{5}}{2}$, $L(1 - x) = \\frac{\\pi^2}{15}$, $c_{\\mathrm{eff}} = \\frac{2}{5}$.) "
 "Verified numerically: at $\\varepsilon = 0.01$, "
            "$\\frac{6}{\\pi^2}\\varepsilon \\log f_{2,0,0}(e^{-\\varepsilon}) = 0.39902 \\to 0.4$."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, Section II.3; "
            "S. Garoufalidis and D. Zagier, Ramanujan J. 55 (2021), 219-238 (arXiv:1812.07690)."
        ),
        ["nahm-asymptotics", "effective-central-charge"],
    ),
    item(
        "nahm-06", "theorem", "Zagier's classification of all seven modular rank-1 Nahm triples", C4, "Rank 1 & 2 classification",
        (
            "For rank $r = 1$, there are **exactly seven** triples $(A, B, C) \\in \\mathbb{Q}_{>0} \\times \\mathbb{Q} \\times \\mathbb{Q}$ "
            "such that the [[@self/nahm-03|Nahm sum]] $f_{A,B,C}(q) = \\sum_{n=0}^{\\infty} \\frac{q^{A n^2/2 + B n + C}}{(q;q)_n}$ "
            "is a modular function (confirming [[@self/nahm-04|Nahm's conjecture]] for $r = 1$):\n\n"
            "1. $(\\frac{1}{2}, 0, -\\frac{1}{40}) \\mapsto q^{-1/40} \\frac{(q^{1/2}; q)_\\infty}{(q^{1/4}, q; q^{5/4})_\\infty} = \\frac{\\eta(\\tau/2)}{\\eta(\\tau)} f_{2,0,-1/60}(q^{1/4})$ ($c_{\\mathrm{eff}} = \\frac{3}{5}$);\n"
            "2. $(\\frac{1}{2}, \\frac{1}{2}, \\frac{1}{40}) \\mapsto q^{1/40} \\frac{(q^{1/2}; q)_\\infty}{(q^{1/2}, q^{3/4}; q^{5/4})_\\infty} = \\frac{\\eta(\\tau/2)}{\\eta(\\tau)} f_{2,1,11/60}(q^{1/4})$ ($c_{\\mathrm{eff}} = \\frac{3}{5}$);\n"
            "3. $(1, 0, -\\frac{1}{48}) \\mapsto q^{-1/48}(-q^{1/2};q)_\\infty = \\frac{\\eta(\\tau)^2}{\\eta(\\tau/2)\\eta(2\\tau)}$;\n"
            "4. $(1, \\frac{1}{2}, \\frac{1}{24}) \\mapsto q^{1/24}(-q;q)_\\infty = \\frac{\\eta(2\\tau)}{\\eta(\\tau)}$;\n"
            "5. $(1, -\\frac{1}{2}, \\frac{1}{24}) \\mapsto q^{1/24}(-1;q)_\\infty = 2\\frac{\\eta(2\\tau)}{\\eta(\\tau)}$;\n"
            "6. $(2, 0, -\\frac{1}{60}) \\mapsto \\frac{q^{-1/60}}{(q, q^4; q^5)_\\infty}$ (first Rogers-Ramanujan identity);\n"
            "7. $(2, 1, \\frac{11}{60}) \\mapsto \\frac{q^{11/60}}{(q^2, q^3; q^5)_\\infty}$ (second Rogers-Ramanujan identity)."
        ),
        (
            "Zagier determines all possible values of $A$ by combining the asymptotic expansion ([[@self/nahm-05|nahm-05]]) "
            "with modularity constraints on the subleading coefficients and the constant $C$, leaving only $A \\in \\{1/2, 1, 2\\}$. "
            "For $A = 1/2$, the even-$n$ part of triple 1 gives Slater (96) "
            "$\\sum_{m=0}^{\\infty} \\frac{q^{m^2}}{(q;q)_{2m}} = \\frac{(-q;q^2)_\\infty (q^8, q^{12}, q^{20}; q^{20})_\\infty}{(q^2;q^2)_\\infty}$, "
            "and the odd-$n$ part of triple 2 (divided by $q^{3/4}$) gives Slater (95)/(97) "
            "$\\sum_{m=0}^{\\infty} \\frac{q^{m^2+2m}}{(q;q)_{2m+1}} = \\frac{(-q;q^2)_\\infty (q^4, q^{16}, q^{20}; q^{20})_\\infty}{(q^2;q^2)_\\infty}$. "
            "All seven full Nahm sums (triples 1-2 to $O(q^{15})$ in $q^{1/4}$, plus Slater (96) and (95)/(97) to $O(q^{50})$, and triples 3-7 to $O(q^{55})$) "
 "were verified exact."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, pp. 3-65, Section II.3, Table 1; "
            "L. J. Slater, Proc. London Math. Soc. (2) 54 (1952), 147-167; J. McLaughlin, A. V. Sills, and P. Zimmer, Electron. J. Combin. DS15 (2008)."
        ),
        ["zagier-seven-triples", "rank-1-nahm-sums"],
    ),
    item(
        "nahm-07", "theorem", "Rank-2 modular Nahm sums attached to the mod-7 Andrews-Gordon system", C4, "Rank 1 & 2 classification",
        (
            "For the rank-$2$ matrix $A = \\bigl(\\begin{smallmatrix} 2 & 2 \\\\ 2 & 4 \\end{smallmatrix}\\bigr)$ "
            "(twice the inverse Cartan matrix of the tadpole graph $T_2$), the three [[@self/nahm-03|Nahm sums]] with "
            "$(B, C) \\in \\{((0,0), -\\frac{1}{42}),\\ ((0,1), \\frac{5}{42}),\\ ((1,2), \\frac{17}{42})\\}$ are modular functions "
            "(coinciding with the $k = 3$ Andrews-Gordon identities modulo $7$):\n\n"
            "$$q^{-1/42} \\sum_{n_1, n_2 \\ge 0} \\frac{q^{n_1^2 + 2n_1 n_2 + 2n_2^2}}{(q;q)_{n_1}(q;q)_{n_2}} = \\frac{q^{-1/42}}{(q, q^2, q^5, q^6; q^7)_\\infty},$$\n\n"
            "$$q^{5/42} \\sum_{n_1, n_2 \\ge 0} \\frac{q^{n_1^2 + 2n_1 n_2 + 2n_2^2 + n_2}}{(q;q)_{n_1}(q;q)_{n_2}} = \\frac{q^{5/42}}{(q, q^3, q^4, q^6; q^7)_\\infty}, \\qquad "
            "q^{17/42} \\sum_{n_1, n_2 \\ge 0} \\frac{q^{n_1^2 + 2n_1 n_2 + 2n_2^2 + n_1 + 2n_2}}{(q;q)_{n_1}(q;q)_{n_2}} = \\frac{q^{17/42}}{(q^2, q^3, q^4, q^5; q^7)_\\infty}.$$\n\n"
            "The positive solution of Nahm's equation gives $c_{\\mathrm{eff}} = \\frac{6}{\\pi^2}(L(1 - x_1) + L(1 - x_2)) = \\frac{4}{7}$, "
            "matching the minimal model $M(2, 7)$."
        ),
        (
            "Substituting $N_1 = n_1 + n_2$ and $N_2 = n_2$ rewrites the exponent as $N_1^2 + N_2^2$ and the denominator as "
            "$(q;q)_{N_1 - N_2}(q;q)_{N_2}$, recovering the $k = 3$ Andrews-Gordon analytic identities "
            "(in autocrank-qseries/threads/theta-and-eta). All three identities were machine-verified to $O(q^{45})$ and "
 "$c_{\\mathrm{eff}} = 4/7$ to $< 10^{-32}$."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, Section II.3, Table 2; "
            "W. Nahm, A. Recknagel, and M. Terhoeven, Mod. Phys. Lett. A 8 (1993), no. 20, 1835-1847 (arXiv:hep-th/9211034)."
        ),
        ["rank-2-nahm-sums", "tadpole-t2-nahm", "mod-7-nahm"],
    ),
    item(
        "nahm-08", "theorem", "Vlasenko-Zwegers asymptotic method and counterexamples to naive Nahm conjecture", C4, "Counterexamples",
        (
            "Vlasenko and Zwegers developed an exact asymptotic algorithm for rank $r \\ge 2$ [[@self/nahm-03|Nahm sums]] "
            "and disproved the strict all-solutions forward implication of [[@self/nahm-04|Nahm's conjecture]]. "
            "For the symmetric positive-definite rank-$2$ matrix $A = \\bigl(\\begin{smallmatrix} 3/2 & 1/2 \\\\ 1/2 & 3/2 \\end{smallmatrix}\\bigr)$, "
            "explicit modular triples $(A, B, C)$ exist, namely:\n\n"
            "$$f_{A, (1/4, -1/4), -1/120}(q) = \\frac{q^{-1/120}}{(q^{1/2}, q^2; q^{5/2})_\\infty}, \\qquad "
            "f_{A, (3/4, 1/4), 11/120}(q) = \\frac{q^{11/120}}{(q, q^{3/2}; q^{5/2})_\\infty}$$\n\n"
            "(the two Rogers-Ramanujan modular functions with $q \\mapsto q^{1/2}$, giving $c_{\\mathrm{eff}} = 4/5$), "
            "even though under the consistent-root Nahm system $X_i = Y_i^D$, $1 - Y_i^D = \\prod_j Y_j^{D A_{ij}}$ "
            "($D = 2$: $1 - Y_1^2 = Y_1^3 Y_2$, $1 - Y_2^2 = Y_1 Y_2^3$), the complex solutions $Y_1 = -Y_2 = \\pm e^{\\pm i\\pi/6}$ "
            "yield $X_1 = X_2 = e^{\\pm i\\pi/3}$ with non-zero Bloch-Wigner value "
            "$D(X_1) + D(X_2) = \\pm 2 D(e^{i\\pi/3}) = \\pm \\operatorname{Vol}(S^3 \\setminus 4_1) \\approx \\pm 2.029883 \\neq 0$, "
            "so $\\xi_A(X) = [X_1] + [X_2]$ is non-torsion in $\\mathcal{B}(\\overline{\\mathbb{Q}}) \\otimes \\mathbb{Q}$. "
            "By contrast, under the same consistent-root system ($D = 3$: $1 - Y_1^3 = Y_1^4 Y_2^2$, $1 - Y_2^3 = Y_1^2 Y_2^4$), "
            "the companion matrix $A = \\bigl(\\begin{smallmatrix} 4/3 & 2/3 \\\\ 2/3 & 4/3 \\end{smallmatrix}\\bigr)$ "
            "(also with $c_{\\mathrm{eff}} = 4/5$) has all solutions torsion."
        ),
        (
            "The positive real solution $x_1 = x_2 = (\\sqrt{5}-1)/2$ satisfies $1 - x = x^2$ and controls the $q \\to 1^-$ radial asymptotics "
            "with $c_{\\mathrm{eff}} = 2 \\cdot \\frac{2}{5} = \\frac{4}{5}$, matching Rogers-Ramanujan in base $q^{1/2}$; "
            "complex solutions on other sign branches ($Y_1 = -Y_2 = e^{i\\pi/6} \\implies X_1 = X_2 = e^{i\\pi/3}$, which solve both the consistent-root "
            "and cleared-denominator systems) do not obstruct modularity. For $A = \\bigl(\\begin{smallmatrix} 4/3 & 2/3 \\\\ 2/3 & 4/3 \\end{smallmatrix}\\bigr)$, "
            "the consistent-root Groebner basis is $[Y_1 - Y_2, Y_2^6 + Y_2^3 - 1]$, forcing $X_1 = X_2 \\in \\{\\phi^{-1}, -\\phi\\}$ (all real, torsion). "
            "Both modular product identities ($O(q^{22})$), the non-torsion regulator $2D(e^{i\\pi/3}) = \\operatorname{Vol}(4_1)$, and the $A = (4/3, 2/3)$ Groebner basis "
 "were verified."
        ),
        (
            "Primary source: M. Vlasenko and S. Zwegers, Nahm's conjecture: asymptotic computations and counterexamples, "
            "Commun. Number Theory Phys. 5 (2011), no. 3, 617-642 (arXiv:1104.4008), Section 4; D. Zagier (2007), Section II.3, Table 2."
        ),
        ["vlasenko-zwegers", "nahm-counterexample"],
    ),
    item(
        "nahm-09", "theorem", "Garoufalidis-Zagier all-orders asymptotics of Nahm sums at roots of unity", C4, "Asymptotics",
        (
            "Let $f_{A,B,C}(q)$ be a [[@self/nahm-03|Nahm sum]] with symmetric positive-definite $A \\in M_r(\\mathbb{Q})$, "
            "and let $x = (x_1, \\dots, x_r) \\in (0, 1)^r$ be the unique positive solution of Nahm's equation $1 - x_i = \\prod_j x_j^{A_{ij}}$. "
            "For every rational $a/m$ ($m \\ge 1$, $\\gcd(a,m) = 1$, $\\zeta_m = e^{2\\pi i a/m}$), parameterizing $q = e^{2\\pi i \\tau}$ along "
            "$\\tau = \\frac{a}{m} + \\frac{i h}{2\\pi m}$ (so $q = \\zeta_m e^{-h/m}$ with fixed fractional-power branch) as $h \\to 0^+$, "
            "$f_{A,B,C}(q)$ admits an explicit asymptotic expansion to all orders in $h$:\n\n"
            "$$f_{A,B,C}\\!\\left(e^{2\\pi i (a/m + i h/(2\\pi m))}\\right) \\sim \\frac{1}{\\sqrt{\\det(I - D + A D)}} "
            "\\exp\\!\\left(\\frac{\\alpha}{m h}\\right) \\sum_{k=0}^{\\infty} c_k h^k,$$\n\n"
            "where $D = \\operatorname{diag}(1 - x_1, \\dots, 1 - x_r)$, "
            "$\\alpha = \\sum_{i=1}^r L(1 - x_i)$ as in [[@self/nahm-05|nahm-05]], the leading coefficient $c_0 = \\kappa_{A,B,C}(a/m)$ is expressed "
            "via the cyclic quantum dilogarithm, and whenever $\\kappa_{A,B,C}(a/m) \\neq 0$ and the quadratic form "
            "$Q(n) = \\frac{1}{2} n^T A n + B^T n$ satisfies $Q(\\mathbb{Z}^r) \\subset \\mathbb{Z}$ (or more generally $D_Q Q(\\mathbb{Z}^r) \\subset \\mathbb{Z}$ "
            "with $m$ odd and $\\gcd(m, D_Q) = 1$), the normalized series "
            "$\\Phi_{A,B,C}^{(x, a/m)}(h) := c_0^{-1} \\sum_{k=0}^{\\infty} c_k h^k \\in 1 + h F(\\zeta_m)[[h]]$ has coefficients in the cyclotomic "
            "extension $F(\\zeta_m)$ of the number field $F = \\mathbb{Q}(x_1, \\dots, x_r)$ "
            "(for general rational $A, B$ and arbitrary $m$, coefficients lie in $F(\\zeta_{m D'})$ where $D'$ clears denominators of $Q(\\mathbb{Z}^r)$, "
            "e.g. $A = 3, B = 0, m = 2$ requires $F(\\zeta_4)$; if $\\kappa = 0$, the entire $\\exp(\\alpha/(mh))$ saddle contribution can vanish). "
            "Equivalently, setting $q = \\zeta_m e^{-\\hbar}$ gives leading exponential $\\exp(\\alpha / (m^2 \\hbar))$."
        ),
        (
            "Proved by decomposing the summation indices $n \\in \\mathbb{Z}_{\\ge 0}^r$ into residue classes modulo $m$, "
            "applying Euler-Maclaurin summation to the cyclic quantum dilogarithm factors $\\prod_{k=1}^{n_i} (1 - \\zeta_m^k e^{-kh/m})^{-1}$, "
            "and evaluating the resulting formal Gaussian integral perturbatively around the unique saddle point $x$. "
            "Both the $1/(mh)$ exponential scaling ($m = 1,\\dots,5$) and the determinant factor $1/\\sqrt{2 - x}$ for $D = \\operatorname{diag}(1 - x)$ "
 "were verified numerically on $f_{2,0,-1/60}$."
        ),
        (
            "Primary source: S. Garoufalidis and D. Zagier, Asymptotics of Nahm sums at roots of unity, "
            "Ramanujan J. 55 (2021), 219-238 (arXiv:1812.07690), Theorem 3.1."
        ),
        ["garoufalidis-zagier-nahm", "cyclic-quantum-dilogarithm"],
    ),
    item(
        "nahm-10", "theorem", "Calegari-Garoufalidis-Zagier theorem on Bloch torsion and Nahm modularity", C4, "Proof of forward direction",
        (
            "Let $A \\in M_r(\\mathbb{Q})$ be a symmetric positive-definite matrix and let $x \\in (0, 1)^r$ be the unique positive solution "
            "of [[@self/nahm-03|Nahm's equation]], defining $\\xi_A(x) = \\sum_{i=1}^r [x_i] \\in \\mathcal{B}(F)$ over the number field "
            "$F = \\mathbb{Q}(x_1, \\dots, x_r)$. If there exist $B \\in \\mathbb{Q}^r$ and $C \\in \\mathbb{Q}$ such that the Nahm sum "
            "$f_{A,B,C}(q)$ is a modular function (on some congruence subgroup), then $\\xi_A(x)$ is a **torsion element** of the "
            "[[@self/nahm-02|Bloch group]] $\\mathcal{B}(F)$ (equivalently, its $K_3(F)^{\\mathrm{ind}}$ class vanishes modulo torsion)."
        ),
        (
            "For every prime $p$ and primitive $p$-th root of unity $\\zeta_p$, the cyclic quantum dilogarithm produces explicit "
            "units in $F(\\zeta_p)^\\times$ whose images under the Galois action detect the class of $\\xi_A(x)$ in $K_3(F) \\otimes \\mathbb{Q}_p$. "
            "Comparing these units with the [[@self/nahm-09|Garoufalidis-Zagier]] root-of-unity asymptotics of a modular function "
            "(which are constrained to be algebraic numbers independent of the non-trivial Galois twists) forces the $K_3$-class to vanish "
            "at infinitely many primes, and hence to be torsion."
        ),
        (
            "Primary source: F. Calegari, S. Garoufalidis, and D. Zagier, Bloch groups, algebraic K-theory, units, and Nahm's conjecture, "
            "Ann. Sci. Ec. Norm. Super. (4) 56 (2023), no. 2, 383-426 (arXiv:1712.04887), Theorem 1.8."
        ),
        ["calegari-garoufalidis-zagier", "nahm-conjecture-proved-direction"],
    ),
    item(
        "nahm-11", "theorem", "Accessible special values of the Rogers dilogarithm and rational CFT charges", C4, "Dilogarithm & Bloch group",
        (
            "The [[@self/nahm-01|Rogers dilogarithm]] $L(x)$ attains rational multiples of $\\pi^2/6$ at algebraic numbers solving "
            "[[@self/nahm-03|Nahm equations]] attached to modular triples:\n\n"
            "- $L\\!\\left(\\frac{1}{2}\\right) = \\frac{\\pi^2}{12}$ ($c_{\\mathrm{eff}} = \\frac{1}{2}$, Ising / $A = 1$);\n"
            "- $L\\!\\left(\\frac{3 - \\sqrt{5}}{2}\\right) = \\frac{\\pi^2}{15}$ ($c_{\\mathrm{eff}} = \\frac{2}{5}$, Rogers-Ramanujan / $A = 2$);\n"
            "- $L\\!\\left(\\frac{\\sqrt{5} - 1}{2}\\right) = \\frac{\\pi^2}{10}$ ($c_{\\mathrm{eff}} = \\frac{3}{5}$, dual $A = \\frac{1}{2}$);\n"
            "- $L\\!\\left(1 - \\frac{1}{\\sqrt{2}}\\right) + L(\\sqrt{2} - 1) = \\frac{\\pi^2}{8}$ ($c_{\\mathrm{eff}} = \\frac{3}{4}$, $A = \\bigl(\\begin{smallmatrix} 2 & 1 \\\\ 1 & 1 \\end{smallmatrix}\\bigr)$);\n"
            "- $2 L\\!\\left(\\frac{3 - \\sqrt{5}}{2}\\right) = \\frac{4}{5} \\cdot \\frac{\\pi^2}{6}$ ($c_{\\mathrm{eff}} = \\frac{4}{5}$, $A = \\bigl(\\begin{smallmatrix} 4/3 & 2/3 \\\\ 2/3 & 4/3 \\end{smallmatrix}\\bigr)$)."
        ),
        (
            "All five identities follow from Euler's reflection formula and Abel's five-term identity ([[@self/nahm-01|nahm-01]]). "
            "For example, substituting $x = y = \\phi^{-1} = (\\sqrt{5}-1)/2$ (so $1 - x = x^2 = \\phi^{-2}$ and $\\frac{x(1-y)}{1-xy} = \\frac{x^3}{1-x^2} = x^2$) "
            "into the five-term identity yields $2L(x) = 3L(x^2)$; combining with reflection $L(x) + L(x^2) = \\pi^2/6$ "
            "gives $L(x^2) = \\pi^2/15$ and $L(x) = \\pi^2/10$. "
 "All five identities verified to $< 10^{-33}$."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, pp. 3-65, Section I.1 and II.3."
        ),
        ["rogers-dilogarithm-special-values", "dilogarithm-ladders"],
    ),
    item(
        "nahm-12", "example", "Worked computation: Rogers-Ramanujan as the A = 2 Nahm system", C4, "Rank 1 & 2 classification",
        (
            "For $A = 2$, [[@self/nahm-03|Nahm's equation]] reads $1 - X = X^2$, whose unique solution in $(0, 1)$ is "
            "$x = \\phi^{-1} = \\frac{\\sqrt{5} - 1}{2}$, so $1 - x = \\phi^{-2} = \\frac{3 - \\sqrt{5}}{2}$. "
            "By [[@self/nahm-11|nahm-11]], $L(1 - x) = \\frac{\\pi^2}{15} = \\frac{2}{5} \\cdot \\frac{\\pi^2}{6}$, "
            "giving effective central charge $c_{\\mathrm{eff}} = \\frac{2}{5}$ and leading shift "
            "$C_0 = -\\frac{c_{\\mathrm{eff}}}{24} = -\\frac{1}{60}$. "
            "The two modular triples $(2, 0, -\\frac{1}{60})$ and $(2, 1, \\frac{11}{60})$ in [[@self/nahm-06|Zagier's table]] "
            "recover the two Rogers-Ramanujan identities:\n\n"
            "$$f_{2,0,-1/60}(q) = \\frac{q^{-1/60}}{(q, q^4; q^5)_\\infty}, \\qquad "
            "f_{2,1,11/60}(q) = \\frac{q^{11/60}}{(q^2, q^3; q^5)_\\infty},$$\n\n"
            "which are modular functions on $\\Gamma(60)$ (modular on $\\Gamma(5)$ with a nontrivial order-$12$ multiplier, while their ratio "
            "$R(q) = f_{2,1,11/60}(q)/f_{2,0,-1/60}(q)$ is a modular function on $\\Gamma(5)$ with trivial multiplier), spanning the characters "
            "of the Yang-Lee minimal model $M(2, 5)$."
        ),
        (
            "Direct check of the shift $C_1 = \\frac{11}{60} = C_0 + \\frac{1}{5}$ matches the conformal weight $h_{1,2} = -\\frac{1}{5}$ "
            "(difference $+\\frac{1}{5}$) of the $M(2, 5)$ minimal model. Note the ratio $f_{2,1,11/60}(q) / f_{2,0,-1/60}(q) = q^{1/5} \\frac{(q, q^4; q^5)_\\infty}{(q^2, q^3; q^5)_\\infty}$ "
            "is the Rogers-Ramanujan continued fraction $R(q)$ (covered classically in autocrank-qseries/threads/theta-and-eta). "
            "Verified as formal power series to $O(q^{55})$ and numerically at $\\varepsilon = 0.01$."
        ),
        (
            "Primary source: D. Zagier, The dilogarithm function, Springer, 2007, Section II.3; "
            "F. Calegari, S. Garoufalidis, and D. Zagier, Ann. Sci. Ec. Norm. Super. (4) 56 (2023), 383-426."
        ),
        ["rogers-ramanujan-nahm-example", "yang-lee-characters"],
    ),

    # =========================================================================
    # Chapter 5: Modern Partition & q-Series Advances (13 items)
    # =========================================================================
    item(
        "mp-01", "definition", "Andrews' smallest parts function spt(n) and generating function", C5, "spt-function & rank moments",
        (
            "For $n \\ge 1$, Andrews' **smallest parts function** $\\operatorname{spt}(n)$ counts the total number of appearances "
            "of the smallest part in all integer partitions of $n$ (e.g., $\\operatorname{spt}(4) = 10$, $\\operatorname{spt}(5) = 14$, "
            "$\\operatorname{spt}(6) = 26$). Its exact generating function is\n\n"
            "$$\\sum_{n=1}^{\\infty} \\operatorname{spt}(n) q^n = \\sum_{n=1}^{\\infty} \\frac{q^n}{(1 - q^n)^2 (q^{n+1}; q)_\\infty}.$$\n\n"
            "Moreover, in terms of the second Dyson rank moment $N_2(n) := \\sum_{m \\in \\mathbb{Z}} m^2 N(m, n)$, it satisfies\n\n"
            "$$\\operatorname{spt}(n) = n\\, p(n) - \\frac{1}{2} N_2(n) \\qquad (n \\ge 1).$$"
        ),
        (
            "Each partition with smallest part $n$ occurring $k \\ge 1$ times contributes weight $k$ via $\\sum_{k \\ge 1} k q^{kn} = \\frac{q^n}{(1-q^n)^2}$, "
            "while parts $> n$ are generated by $(q^{n+1};q)_\\infty^{-1}$. The identity with $N_2(n)$ follows from Watson's "
            "transformation relating the rank generating function ([[@self/mm-12|mm-12]]) to the second moment (Andrews 2008, Thm. 1). "
 "Verified directly against partition enumeration for $n = 1, \\dots, 20$."
        ),
        (
            "Primary source: G. E. Andrews, The number of smallest parts in the partitions of n, "
            "J. Reine Angew. Math. 624 (2008), 133-142, Theorem 1. Complements Dyson's rank and Andrews-Garvan crank in "
            "autocrank-qseries/threads/partition-congruences."
        ),
        ["spt-function", "smallest-parts-function"],
    ),
    item(
        "mp-02", "theorem", "Andrews' spt(n) congruences mod 5, 7, 13 and Garvan's prime-power congruences", C5, "spt-function & rank moments",
        (
            "Andrews' [[@self/mp-01|smallest parts function]] satisfies the three Ramanujan-type congruences\n\n"
            "$$\\operatorname{spt}(5n + 4) \\equiv 0 \\pmod{5}, \\qquad "
            "\\operatorname{spt}(7n + 5) \\equiv 0 \\pmod{7}, \\qquad "
            "\\operatorname{spt}(13n + 6) \\equiv 0 \\pmod{13} \\qquad (n \\ge 0).$$\n\n"
            "Generalizing Andrews' theorem, Garvan proved infinite families of congruences for $\\operatorname{spt}(n)$ modulo "
            "arbitrary powers $5^a, 7^b, 13^c$ (analogous to Watson's congruences for $p(n)$ modulo powers of $5, 7, 11$)."
        ),
        (
            "Andrews derives all three base congruences from $\\operatorname{spt}(n) = n p(n) - \\frac{1}{2} N_2(n)$ "
            "combined with $M_2(n) = 2n p(n)$ (Atkin-Garvan moment identity) and congruences relating rank and crank moments "
            "$N_2(n)$ and $M_2(n)$ modulo $5, 7, 13$. Garvan upgrades these to prime powers using classical modular equations and "
 "weak Maass form transformations. All three congruences verified for all indices $< 72$."
        ),
        (
            "Primary source: G. E. Andrews, J. Reine Angew. Math. 624 (2008), 133-142, Theorem 2; "
            "F. G. Garvan, Congruences for Andrews' spt-function modulo powers of 5, 7 and 13, "
            "Trans. Amer. Math. Soc. 364 (2012), no. 9, 4847-4873 (arXiv:1011.1955)."
        ),
        ["spt-congruences", "garvan-spt-prime-powers"],
    ),
    item(
        "mp-03", "theorem", "Bringmann's harmonic Maass form realization of spt(n)", C5, "spt-function & rank moments",
        (
            "Let $E_2(\\tau) = 1 - 24 \\sum_{n=1}^{\\infty} \\sigma_1(n) q^n$ be the weight-$2$ quasimodular Eisenstein series. "
            "Defining the holomorphic combination\n\n"
            "$$M^+(\\tau) := q^{-1/24} \\left(\\sum_{n=1}^{\\infty} \\operatorname{spt}(n) q^n - \\frac{E_2(\\tau)}{12 (q;q)_\\infty}\\right) "
            "= \\frac{1}{24 \\eta(\\tau)} - \\frac{E_2(\\tau)}{8 \\eta(\\tau)} - \\frac{1}{2} q^{-1/24} \\sum_{n=1}^{\\infty} N_2(n) q^n,$$\n\n"
            "the real-analytic completion\n\n"
            "$$\\mathcal{M}(\\tau) := M^+(\\tau) - \\frac{i\\sqrt{3}}{2\\pi} \\int_{-\\bar{\\tau}}^{i\\infty} \\frac{\\eta(z)}{(-i(z + \\tau))^{3/2}}\\,dz$$\n\n"
            "is a weight-$3/2$ harmonic weak Maass form on $\\operatorname{SL}_2(\\mathbb{Z})$ with multiplier $v_{\\eta}^{-1}$ "
            "(satisfying $\\mathcal{M}(-1/\\tau) = -(-i\\tau)^{3/2} \\mathcal{M}(\\tau)$), whose shadow under "
            "[[@self/mm-06|the shadow operator]] is proportional to $\\eta(\\tau)$."
        ),
        (
            "Since $\\sum_{n=1}^{\\infty} n p(n) q^n = q \\frac{d}{dq} (q;q)_\\infty^{-1} = \\frac{1 - E_2(\\tau)}{24(q;q)_\\infty}$, "
            "substituting $\\operatorname{spt}(n) = n p(n) - \\frac{1}{2} N_2(n)$ gives $M^+(\\tau)$ in terms of $N_2$. "
            "Notice that $+\\frac{E_2}{24\\eta}$ would cancel only $n p(n)$ and leave an uncanceled quasimodular anomaly of $-\\frac{E_2}{8\\eta}$; "
            "the exact coefficient $-\\frac{1}{12}$ cancels the $1/y$ anomaly from differentiating [[@self/mm-12|Dyson's rank generating function]] twice at $z = 1$. "
            "Both the algebraic $N_2$-identity ($n = 0,\\dots,18$) and the exact $S$-transformation of $\\mathcal{M}(\\tau)$ "
            "to error $< 10^{-40}$ were verified computationally."
        ),
        (
            "Primary source: K. Bringmann, On the explicit construction of higher deformations of partition statistics, "
            "Duke Math. J. 144 (2008), no. 2, 195-233, Theorem 1.1; K. Bringmann, A. Folsom, K. Ono, and L. Rolen, "
            "Harmonic Maass Forms and Mock Modular Forms, AMS Colloq. Publ. Vol. 64, 2017, Chapter 14 (Section 14.5)."
        ),
        ["bringmann-spt-maass-form", "quasi-weak-maass-form"],
    ),
    item(
        "mp-04", "theorem", "Ono's congruences for p(n) modulo every prime ≥ 5 and ℓ-adic fractals", C5, "Partition congruences",
        (
            "For every prime $\\ell \\ge 5$, there exist infinitely many mutually disjoint (non-nested) arithmetic progressions "
            "$An + B$ such that\n\n"
            "$$p(An + B) \\equiv 0 \\pmod{\\ell} \\qquad (n \\ge 0).$$\n\n"
            "More strongly, Folsom, Kent, and Ono established $\\ell$-adic self-similarity (fractal structure) of the "
            "generating functions $P_\\ell(b; 24z) = \\sum_{n=0}^{\\infty} p\\!\\left(\\frac{\\ell^b n + 1}{24}\\right) q^n \\pmod{\\ell^m}$ "
            "(with the convention $p(x) = 0$ for $x \\notin \\mathbb{Z}_{\\ge 0}$): for every prime $\\ell \\ge 5$ and $m \\ge 1$, "
            "there exists $b_0(\\ell, m)$ such that for all $b \\ge b_0(\\ell, m)$, these series lie in a fixed finite-dimensional "
            "Hecke-invariant space of half-integral weight modular forms modulo $\\ell^m$."
        ),
        (
            "Ono applies the Shimura lift and Serre's theorem on the $\\ell$-adic filtration of modular forms of half-integral weight "
            "to show that the Hecke algebra acts locally nilpotently modulo $\\ell$ on the twisted partition generating functions, "
            "producing infinitely many primes $Q$ with $T(Q^2)$ killing the form modulo $\\ell$."
        ),
        (
            "Primary source: K. Ono, Distribution of the partition function modulo m, Ann. of Math. (2) 151 (2000), no. 1, 293-307, Theorem 1; "
            "A. Folsom, Z. A. Kent, and K. Ono, l-adic properties of the partition function, Adv. Math. 229 (2012), no. 3, 1586-1609."
        ),
        ["ono-2000-congruences", "folsom-kent-ono"],
    ),
    item(
        "mp-05", "theorem", "Mahlburg's crank congruences modulo arbitrary prime powers ≥ 5", C5, "Partition congruences",
        (
            "Let $M(m, Q, n)$ denote the number of partitions of $n$ whose Andrews-Garvan crank is congruent to $m \\pmod{Q}$. "
            "Answering a conjecture of Ono, for every prime $\\ell \\ge 5$ and all positive integers $j, \\tau \\ge 1$, there exist infinitely many "
            "non-nested arithmetic progressions $An + B$ such that\n\n"
            "$$M(m, \\ell^j, An + B) \\equiv 0 \\pmod{\\ell^\\tau}$$\n\n"
            "simultaneously for all $0 \\le m < \\ell^j$. Summing over $m$ recovers $p(An + B) \\equiv 0 \\pmod{\\ell^\\tau}$ "
            "(generalizing [[@self/mp-04|Ono's theorem]] to prime powers with a combinatorial decomposition)."
        ),
        (
            "Mahlburg uses the fact that for any root of unity $\\zeta = e^{2\\pi i a / \\ell^j}$ ($\\zeta \\neq 1$), "
            "the shifted crank generating function $q^{-1/24} C(\\zeta; q) = q^{-1/24} \\frac{(q;q)_\\infty}{(\\zeta q; q)_\\infty (\\zeta^{-1} q; q)_\\infty}$ "
            "is a genuine weakly holomorphic modular form of weight $+1/2$ (a quotient of $\\eta(\\tau)$ by a Klein form / Jacobi theta torsion specialization, "
            "unlike the mock modular rank), and applies Hecke operators $T(Q^2)$ modulo $\\ell^\\tau$ uniformly to the entire family. "
            "The modular weight $+1/2$ scaling of $q^{-1/24} C(\\zeta_5; q)$ under $\\tau \\mapsto \\tau/(10\\tau + 1)$ was verified numerically "
 "to $< 10^{-12}$."
        ),
        (
            "Primary source: K. Mahlburg, Partition congruences and the Andrews-Garvan-Dyson crank, "
            "Proc. Natl. Acad. Sci. USA 102 (2005), no. 43, 15373-15376, Theorem 1.1. "
            "Complements the mod 5, 7, 11 crank card in autocrank-qseries/threads/partition-congruences."
        ),
        ["mahlburg-crank-congruences", "crank-prime-powers"],
    ),
    item(
        "mp-06", "theorem", "Bringmann-Lovejoy overpartition rank and harmonic weak Maass forms", C5, "Overpartitions",
        (
            "An **overpartition** of $n$ is a partition in which the first occurrence of each distinct part size may be overlined "
            "(with generating function $\\frac{(-q;q)_\\infty}{(q;q)_\\infty}$). Let $\\overline{N}(m, n)$ count overpartitions of $n$ "
            "with Dyson rank $\\lambda_1 - \\ell(\\lambda) = m$. Its generating function is\n\n"
            "$$\\overline{R}(z; q) := \\sum_{n=0}^{\\infty} \\sum_{m \\in \\mathbb{Z}} \\overline{N}(m, n) z^m q^n "
            "= \\sum_{n=0}^{\\infty} \\frac{(-1; q)_n q^{n(n+1)/2}}{(z q; q)_n (z^{-1} q; q)_n}.$$\n\n"
            "For every primitive $c$-th root of unity $z = \\zeta_c$ with $c > 2$ ($z \\neq \\pm 1$), $\\overline{R}(\\zeta_c; q)$ is the holomorphic "
            "part of a weight-$1/2$ harmonic weak Maass form on a congruence subgroup, parallel to [[@self/mm-12|Bringmann-Ono's theorem]] "
            "for ordinary partitions. At $z = -1$ ($c = 2$), the two simple poles merge into a double pole and $\\overline{R}(-1; q)$ is "
            "the holomorphic part of a weight-$3/2$ harmonic weak Maass form on $\\Gamma_0(16)$."
        ),
        (
            "Setting $z = 1$ yields $\\sum_{n=0}^{\\infty} \\frac{(-1;q)_n q^{n(n+1)/2}}{(q;q)_n^2} = \\frac{(-q;q)_\\infty}{(q;q)_\\infty}$ "
            "by the $q$-Gauss/Durfee-square decomposition for overpartitions. Rewriting $\\overline{R}(z; q)$ as an Appell-Lerch Lambert series "
            "and applying [[@self/mm-05|Zwegers' completion]] gives weight-$1/2$ modularity for $z \\neq \\pm 1$, while differentiating at the double pole "
            "$z = -1$ raises the weight to $3/2$. "
            "Verified both at $z = 1$ to $O(q^{45})$ and at $z = -1$ against direct overpartition enumeration for $n = 1, \\dots, 12$."
        ),
        (
            "Primary source: K. Bringmann and J. Lovejoy, Dyson's rank, overpartitions, and weak Maass forms, "
            "Int. Math. Res. Not. IMRN 2007, no. 19, Art. ID rnm063, 34 pp. (arXiv:0708.0692), Theorem 1.1 and Section 4."
        ),
        ["overpartition-rank", "bringmann-lovejoy"],
    ),
    item(
        "mp-07", "theorem", "Andrews-Schilling-Warnaar A₂ Bailey lemma and W₃ character identities", C5, "Higher-rank Bailey",
        (
            "Generalizing the classical ($A_1$) Bailey lemma to the root system $A_2$, Andrews, Schilling, and Warnaar define "
            "an **$A_2$ Bailey pair** relative to a parameter $a$ as a pair of sequences $(\\alpha_{L,M}, \\beta_{L,M})$ satisfying "
            "an explicit transformation involving two $q$-binomial weights coupled by the $A_2$ Cartan matrix. "
            "The $A_2$ Bailey lemma maps any $A_2$ Bailey pair to a new $A_2$ Bailey pair depending on two free parameters "
            "$(\\rho_1, \\rho_2)$, enabling iteration into an $A_2$ Bailey chain. "
            "Limiting specializations yield multisum Rogers-Ramanujan-type identities for characters of the $W_3$ minimal models "
            "(such as $M_3(3, 7)$ and $M_3(3, 8)$) and affine Kac-Moody algebra $A_2^{(1)}$."
        ),
        (
            "Whereas the classical $A_1$ Bailey lemma uses the $q$-Pfaff-Saalschutz summation (covered in "
            "autocrank-qseries/threads/q-pochhammer), the $A_2$ lemma relies on a higher-rank $A_2$ $q$-Gauss/Saalschutz summation "
            "and generates finite polynomial identities whose $L_1, L_2 \\to \\infty$ limits produce infinite products modulo $3k$ or $3k+1$."
        ),
        (
            "Primary source: G. E. Andrews, A. Schilling, and S. O. Warnaar, An $A_2$ Bailey lemma and Rogers-Ramanujan-type identities, "
            "J. Amer. Math. Soc. 12 (1999), no. 3, 677-702 (arXiv:math/9807125), Theorems 3.1 and 5.1."
        ),
        ["a2-bailey-lemma", "andrews-schilling-warnaar"],
    ),
    item(
        "mp-08", "theorem", "Warnaar's A₂ Bailey tree and affine A₂ Rogers-Ramanujan-type identities", C5, "Higher-rank Bailey",
        (
            "Extending the [[@self/mp-07|Andrews-Schilling-Warnaar A_2 Bailey chain]], Warnaar constructed a four-parameter "
            "**$A_2$ Bailey tree** equipped with branching moves that preserve $A_2$ Bailey pairs. "
            "Traversing the tree yields an infinite family of $A_2^{(1)}$ analogues of the Andrews-Gordon identities and "
            "proves Kanade and Russell's three-parameter $A_2^{(1)}$ principal-character conjecture (distinct from the modulo-$9$ "
            "Kanade-Russell identities $I_1, I_2, I_3$ in [[@self/mp-10|mp-10]])."
        ),
        (
            "The tree structure combines multiple dual $A_2$ Bailey lemmas (building on Warnaar's 2006 Hall-Littlewood approach "
            "and the $A_2$ Sears/Whipple transformations), allowing independent parameter shifts at each node rather than "
            "strictly linear iteration."
        ),
        (
            "Primary source: S. O. Warnaar, An $A_2$ Bailey tree and $A_2^{(1)}$ Rogers-Ramanujan-type identities, "
            "J. Eur. Math. Soc. (online first; arXiv:2303.09069, 2023)."
        ),
        ["a2-bailey-tree", "warnaar-2023"],
    ),
    item(
        "mp-09", "theorem", "Capparelli's partition identity and Alladi-Andrews-Gordon refinement", C5, "Lie-algebraic identities",
        (
            "For every integer $n \\ge 0$, the number of partitions of $n$ into parts $> 1$ satisfying "
            "$\\lambda_i - \\lambda_{i+1} \\ge 2$ and $\\lambda_i - \\lambda_{i+1} \\in \\{2, 3\\} \\implies \\lambda_i + \\lambda_{i+1} \\equiv 0 \\pmod{3}$ "
            "equals the number of partitions of $n$ into distinct parts $\\equiv 2, 3, 4, 6 \\pmod{6}$, "
            "and equivalently the number of partitions of $n$ into parts $\\equiv 2, 3, 9, 10 \\pmod{12}$:\n\n"
            "$$\\sum_{n=0}^{\\infty} c(n) q^n = (-q^2, -q^3, -q^4, -q^6; q^6)_\\infty = \\frac{1}{(q^2, q^3, q^9, q^{10}; q^{12})_\\infty}.$$\n\n"
            "Discovered via vertex-operator realizations of level-$3$ standard modules for the twisted affine Lie algebra $A_2^{(2)}$."
        ),
        (
            "By Euler's identity $(-q^3; q^3)_\\infty = \\frac{(q^6;q^6)_\\infty}{(q^3;q^3)_\\infty} = \\frac{1}{(q^3, q^9; q^{12})_\\infty}$ "
            "and $(-q^2, -q^4; q^6)_\\infty = \\frac{1}{(q^2, q^{10}; q^{12})_\\infty}$, the two infinite products coincide identically. "
            "Alladi, Andrews, and Gordon proved a three-parameter refinement via the method of weighted words. "
 "Combinatorial counts and both product sides were verified identically for $n = 0, \\dots, 35$."
        ),
        (
            "Primary source: S. Capparelli, On some representations of twisted affine Lie algebras and combinatorial identities, "
            "J. Algebra 154 (1993), 335-355; S. Capparelli, Trans. Amer. Math. Soc. 348 (1996), 481-501; "
            "K. Alladi, G. E. Andrews, and B. Gordon, J. Algebra 174 (1995), 636-658."
        ),
        ["capparelli-identity", "a2-2-level-3"],
    ),
    item(
        "mp-10", "theorem", "Kanade-Russell modulo 9 partition identities", C5, "Lie-algebraic identities",
        (
            "Discovered computationally by Kanade and Russell via IdentityFinder (2015), given analytic double-sum sides by "
            "Kursungoz and Kanade-Russell (2019), and proved in September 2026 preprints (Xia; Mizuno), the three symmetric "
            "modulo-$9$ Rogers-Ramanujan-type identities are:\n\n"
            "$$I_1 : \\quad \\sum_{a, b \\ge 0} \\frac{q^{a^2 + 3ab + 3b^2}}{(q;q)_a (q^3;q^3)_b} = \\frac{1}{(q, q^3, q^6, q^8; q^9)_\\infty},$$\n\n"
            "$$I_2 : \\quad \\sum_{a, b \\ge 0} \\frac{q^{a^2 + 3ab + 3b^2 + a + 3b}}{(q;q)_a (q^3;q^3)_b} = \\frac{1}{(q^2, q^3, q^6, q^7; q^9)_\\infty},$$\n\n"
            "$$I_3 : \\quad \\sum_{a, b \\ge 0} \\frac{q^{a^2 + 3ab + 3b^2 + 2a + 3b}}{(q;q)_a (q^3;q^3)_b} = \\frac{1}{(q^3, q^4, q^5, q^6; q^9)_\\infty}.$$\n\n"
            "Combinatorially, $I_1$ counts partitions satisfying $\\lambda_i - \\lambda_{i+2} \\ge 3$ and "
            "$\\lambda_i - \\lambda_{i+1} \\le 1 \\implies \\lambda_i + \\lambda_{i+1} \\equiv 0 \\pmod{3}$."
        ),
        (
            "The analytic double sums were established via staircase decompositions (Kanade-Russell 2019; Kursungoz 2019). "
            "While Bringmann-Jennings-Shaffer-Mahlburg (2020) and Rosengren (2023) proved the companion modulo-$12$ Kanade-Russell family, "
            "the modulo-$9$ identities $I_1, I_2, I_3$ remained open until September 2026 preprints by E. X. W. Xia and Y. Mizuno. "
            "All three sum-product identities were verified to $O(q^{40})$ and the combinatorial difference condition for $I_1$ "
 "was verified directly for $n = 0, \\dots, 27$."
        ),
        (
            "Primary sources: S. Kanade and M. C. Russell, Exp. Math. 24 (2015), 419-423; Electron. J. Combin. 26 (2019), P1.6 (arXiv:1803.02515); "
            "K. Kursungoz, Ann. Comb. 23 (2019), 835-888; mod-9 proofs (preprints, Sept. 2026): E. X. W. Xia (arXiv:2609.08816, arXiv:2609.24129) "
            "and Y. Mizuno (arXiv:2609.09653). For the companion modulo-12 identities (proved), see K. Bringmann, C. Jennings-Shaffer, and K. Mahlburg, "
            "J. Reine Angew. Math. 766 (2020), 109-135 (arXiv:1809.06089) and H. Rosengren, Ramanujan J. 61 (2023), 295-317 (arXiv:1912.03689)."
        ),
        ["kanade-russell-mod-9", "identityfinder"],
    ),
    item(
        "mp-11", "theorem", "Andrews-Warnaar product theorem for partial theta functions", C5, "Partial theta functions",
        (
            "For complex variables $a, b \\notin q^{-\\mathbb{Z}_{\\ge 0}}$ and $|q| < 1$, the product of two partial theta functions expands as\n\n"
            "$$\\left(\\sum_{n=0}^{\\infty} (-1)^n a^n q^{n(n-1)/2}\\right)\\left(\\sum_{n=0}^{\\infty} (-1)^n b^n q^{n(n-1)/2}\\right) "
            "= (q;q)_\\infty (a;q)_\\infty (b;q)_\\infty \\sum_{n=0}^{\\infty} \\frac{(ab q^{n-1}; q)_n\\, q^n}{(q;q)_n (a;q)_n (b;q)_n}$$\n\n"
            "(extending analytically to all $a, b \\in \\mathbb{C}$ upon absorbing $(a;q)_\\infty/(a;q)_n = (a q^n; q)_\\infty$ and "
            "$(b;q)_\\infty/(b;q)_n = (b q^n; q)_\\infty$ inside the sum). "
            "This generalizes Warnaar's (2003) extension of the Jacobi triple product identity and unifies numerous "
            "partial-theta identities from Ramanujan's Lost Notebook."
        ),
        (
            "Proved in Andrews and Warnaar (2007) directly from Heine's ${}_2\\phi_1$ transformations "
            "(while Warnaar 2003 established single-variable partial-theta extensions and bounded polynomial refinements via the Bailey lemma). "
            "Note the factor $(q;q)_\\infty (a;q)_\\infty (b;q)_\\infty$ with no denominator $(q;q)_\\infty$. "
            "Machine-verified for three rational specializations $(a, b) \\in \\{(-q, -q^2), (2q, -3q), (\\frac{1}{2}q, \\frac{1}{3}q^2)\\}$ "
            "to $O(q^{30})$."
        ),
        (
            "Primary source: G. E. Andrews and S. O. Warnaar, The product of partial theta functions, "
            "Adv. in Appl. Math. 39 (2007), 116-120; S. O. Warnaar, Partial theta functions. I. Beyond the lost notebook, "
            "Proc. London Math. Soc. (3) 87 (2003), 363-395 (arXiv:math/0105002)."
        ),
        ["andrews-warnaar-partial-theta", "warnaar-partial-theta"],
    ),
    item(
        "mp-12", "theorem", "DeSalvo-Pak log-concavity and Bessenrodt-Ono multiplicative inequality for p(n)", C5, "Positivity & unimodality",
        (
            "The unrestricted partition function $p(n)$ satisfies strict **log-concavity** for all $n \\ge 26$ (failing at $n = 25$):\n\n"
            "$$p(n)^2 > p(n - 1)\\, p(n + 1) \\qquad (n \\ge 26),$$\n\n"
            "and the **Bessenrodt-Ono multiplicative inequality** for all integers $a, b > 1$ with $a + b > 9$:\n\n"
            "$$p(a)\\, p(b) > p(a + b),$$\n\n"
            "with equality at $(a, b) = (2, 7)$ since $p(2) p(7) = 2 \\cdot 15 = 30 = p(9)$."
        ),
        (
            "Both theorems are proved analytically from Rademacher's exact convergent series for $p(n)$ "
            "(in autocrank-qseries/threads/partition-asymptotics) coupled with Lehmer's explicit error bounds, reducing to finite "
            "verification below an explicit threshold (around $n \\le 26$ for log-concavity, previously proved asymptotically by Nicolas 1978, "
            "and small $(a,b)$ for Bessenrodt-Ono). Verified exhaustively for $n \\le 148$ and $a + b \\le 118$ (including the exact boundaries "
 "$n = 25$ and $(2, 7)$)."
        ),
        (
            "Primary source: S. DeSalvo and I. Pak, Log-concavity of the partition function, Ramanujan J. 38 (2015), 61-73 (arXiv:1310.7982), "
            "Theorem 1.1; C. Bessenrodt and K. Ono, Maximal multiplicative properties of partitions, Ann. Comb. 20 (2016), no. 1, 59-64 "
            "(arXiv:1403.3352), Theorem 2.1."
        ),
        ["log-concavity-partitions", "bessenrodt-ono-inequality", "desalvo-pak"],
    ),
    item(
        "mp-13", "theorem", "Griffin-Ono-Rolen-Zagier hyperbolicity of Jensen polynomials for p(n)", C5, "Positivity & unimodality",
        (
            "For integers $d \\ge 1$ and $n \\ge 0$, define the **Jensen polynomial** of degree $d$ and shift $n$ for $p(n)$ by\n\n"
            "$$J_p^{d, n}(X) := \\sum_{j=0}^d \\binom{d}{j} p(n + j) X^j.$$\n\n"
            "For every degree $d \\ge 1$, there exists a threshold $N(d)$ such that $J_p^{d, n}(X)$ is **hyperbolic** "
            "(has only real roots) for all $n \\ge N(d)$. Indeed, with $A_1(n), \\dots, A_d(n)$ from the asymptotic expansion "
            "$\\log(p(n + j)/p(n)) = \\sum_{i=1}^d A_i(n) j^i + o(\\delta(n)^d)$ with $\\delta(n) := \\sqrt{-2 A_2(n)} \\asymp n^{-3/4}$ "
            "and $A_i(n) = o(\\delta(n)^i)$ for $3 \\le i \\le d$, "
            "the rescaled polynomials\n\n"
            "$$\\widehat{J}_p^{d, n}(X) := \\frac{\\delta(n)^{-d}}{p(n)}\\, J_p^{d, n}\\!\\left((\\delta(n) X - 1) e^{-A_1(n)}\\right)$$\n\n"
            "converge uniformly on compacts as $n \\to \\infty$ to the $d$-th probabilist's Hermite polynomial "
            "$\\operatorname{He}_d(X) = (-1)^d e^{X^2/2} \\frac{d^d}{dX^d} e^{-X^2/2}$ (e.g., $\\operatorname{He}_2(X) = X^2 - 1$; "
            "using $\\delta(n) = \\sqrt{-A_2(n)}$ yields GORZ's convention $H_2(X) = X^2 - 2$), whose zeros are real and distinct. "
            "For small degrees, $N(2) = 25$ (corresponding to [[@self/mp-12|log-concavity]] at $n + 1 \\ge 26$) and $N(3) = 94$."
        ),
        (
            "Derived from a general criterion (GORZ 2019, Theorem 3) guaranteeing asymptotic Hermite limits whenever a sequence "
            "satisfies $\\log(a(n+j)/a(n)) = \\sum_{i=1}^d A_i(n) j^i + o(\\delta(n)^d)$ with $A_2(n) < 0$, $\\delta(n) = \\sqrt{-2 A_2(n)} \\to 0$, "
            "and $A_i(n) = o(\\delta(n)^i)$ for all $3 \\le i \\le d$; "
            "for $p(n)$, $\\log p(n) \\sim \\pi \\sqrt{2n/3}$ gives $A_1(n) \\sim \\pi/\\sqrt{6n}$, $\\delta(n) \\asymp n^{-3/4}$, "
            "and $A_i(n) = O(n^{1/2 - i}) = o(n^{-3i/4}) = o(\\delta(n)^i)$ for every $i \\ge 3$. "
            "Exact thresholds $N(2) = 25$ and $N(3) = 94$ (checked via the cubic discriminant up to $n = 129$) and direct convergence of "
            "$\\widehat{J}_p^{2, 1000}(X)$ to $\\operatorname{He}_2(X) = X^2 - 1$ were verified."
        ),
        (
            "Primary source: M. Griffin, K. Ono, L. Rolen, and D. Zagier, Jensen polynomials for the Riemann zeta function and other sequences, "
            "Proc. Natl. Acad. Sci. USA 116 (2019), no. 23, 11103-11110 (arXiv:1902.07321), Theorems 3 and 5."
        ),
        ["jensen-polynomials", "gorz-2019", "hyperbolicity-partitions"],
    ),

    # =========================================================================
    # Chapter 6: Quasimodular Forms, Partition q-Brackets & q-MZVs (13 items)
    # =========================================================================
    item(
        "qb-01", "definition", "Quasimodular forms ring and its sl₂-triple", C6, "Quasimodular forms",
        (
            "A holomorphic function $f : \\mathbb{H} \\to \\mathbb{C}$ is a **quasimodular form** "
            "of weight $k \\in \\mathbb{Z}_{\\ge 0}$ and depth $\\le p$ on $\\operatorname{SL}_2(\\mathbb{Z})$ if there exist holomorphic "
            "functions $f_0, f_1, \\dots, f_p$ on $\\mathbb{H}$, each holomorphic at $i\\infty$ (so every $f_r \\in \\mathbb{C}[[q]]$), "
            "such that for every $\\gamma = \\bigl(\\begin{smallmatrix}a & b\\\\ c & d\\end{smallmatrix}\\bigr) \\in \\operatorname{SL}_2(\\mathbb{Z})$,\n\n"
            "$$(c\\tau + d)^{-k} f\\!\\left(\\frac{a\\tau + b}{c\\tau + d}\\right) = \\sum_{r=0}^{p} f_r(\\tau) \\left(\\frac{c}{c\\tau + d}\\right)^r.$$\n\n"
            "The graded ring $\\widetilde{M}_*(\\operatorname{SL}_2(\\mathbb{Z})) = \\bigoplus_{k \\ge 0} \\widetilde{M}_k(\\operatorname{SL}_2(\\mathbb{Z}))$ "
            "is the polynomial ring $\\mathbb{C}[E_2, E_4, E_6]$, where $E_2(\\tau) = 1 - 24 \\sum_{n=1}^{\\infty} \\sigma_1(n) q^n$ has weight $2$ and depth $1$. "
            "Passing to the constant term in $1/y$ gives a canonical graded-ring isomorphism $\\widehat{M}_*(\\operatorname{SL}_2(\\mathbb{Z})) \\xrightarrow{\\sim} \\widetilde{M}_*(\\operatorname{SL}_2(\\mathbb{Z}))$ "
            "from almost holomorphic modular forms (polynomials in $E_2^*(\\tau) = E_2(\\tau) - \\frac{3}{\\pi y}$, $E_4$, $E_6$). "
            "The differential operator $D := q\\frac{d}{dq} = \\frac{1}{2\\pi i}\\frac{d}{d\\tau}$, the weight operator $W$ ($W(f) = k f$ for $f \\in \\widetilde{M}_k$), "
            "and the depth-lowering derivation $\\mathfrak{d} := -12 \\frac{\\partial}{\\partial E_2}$ form an $\\mathfrak{sl}_2$-triple:\n\n"
            "$$[D, \\mathfrak{d}] = W, \\qquad [W, D] = 2 D, \\qquad [W, \\mathfrak{d}] = -2 \\mathfrak{d}.$$"
        ),
        (
            "Closure under $D$ follows from Ramanujan's differential equations $D(E_2) = \\frac{E_2^2 - E_4}{12}$, "
            "$D(E_4) = \\frac{E_2 E_4 - E_6}{3}$, and $D(E_6) = \\frac{E_2 E_6 - E_4^2}{2}$. Applying $[D, -12\\frac{\\partial}{\\partial E_2}]$ "
            "to the three generators $E_2, E_4, E_6$ gives $2 E_2, 4 E_4, 6 E_6$ identically, and both sides are derivations on $\\mathbb{C}[E_2, E_4, E_6]$. "
            "Ramanujan's ODEs were verified to $O(q^{22})$ and the $\\mathfrak{sl}_2$ commutation relations were verified symbolically."
        ),
        (
            "Primary sources: M. Kaneko and D. Zagier, A generalized Jacobi theta function and quasimodular forms, in The Moduli Space of Curves, "
            "Progr. Math. 129, Birkhauser, 1995, pp. 165-172; R. Dijkgraaf, Mirror symmetry and elliptic curves, ibid., pp. 149-163; "
            "D. Zagier, 1-2-3 of Modular Forms, Springer, 2008, Section 5.3."
        ),
        ["quasimodular-forms", "kaneko-zagier", "sl2-triple-quasimodular"],
    ),
    item(
        "qb-02", "definition", "Partition q-bracket and shifted symmetric functions Λ*", C6, "Bloch-Okounkov theory",
        (
            "Let $\\mathcal{P}$ denote the set of all integer partitions. For any function $f : \\mathcal{P} \\to \\mathbb{C}$, "
            "its **partition $q$-bracket** (statistical expectation with Boltzmann weight $q^{|\\lambda|}$, convergent on $|q| < 1$ whenever "
            "$f$ has subexponential growth) is the formal power series\n\n"
            "$$\\langle f \\rangle_q := \\frac{\\sum_{\\lambda \\in \\mathcal{P}} f(\\lambda)\\, q^{|\\lambda|}}{\\sum_{\\lambda \\in \\mathcal{P}} q^{|\\lambda|}} "
            "= (q;q)_\\infty \\sum_{\\lambda \\in \\mathcal{P}} f(\\lambda)\\, q^{|\\lambda|} \\in \\mathbb{C}[[q]].$$\n\n"
            "The algebra of **shifted symmetric functions** $\\Lambda^*$ is the polynomial ring $\\mathbb{Q}[Q_2, Q_3, Q_4, \\dots]$ "
            "generated by $Q_0 := 1$ and the regularized shifted power sums ($k \\ge 1$):\n\n"
            "$$Q_k(\\lambda) := \\beta_k + \\frac{1}{(k - 1)!} \\sum_{i=1}^{\\infty} "
            "\\left[\\left(\\lambda_i - i + \\tfrac{1}{2}\\right)^{k-1} - \\left(-i + \\tfrac{1}{2}\\right)^{k-1}\\right],$$\n\n"
            "where $\\beta_k := [z^{k-1}]\\frac{1}{2\\sinh(z/2)} = [z^k]\\frac{z}{2\\sinh(z/2)} = (2^{1-k} - 1)\\frac{B_k}{k!}$ "
            "(so $Q_1 = 0$, $\\beta_2 = -\\frac{1}{24}$, $\\beta_4 = \\frac{7}{5760}$, and $Q_2(\\lambda) = |\\lambda| - \\frac{1}{24}$). "
            "Assigning weight $k$ to $Q_k$ makes $\\Lambda^*$ a graded algebra."
        ),
        (
            "Because $\\lambda_i = 0$ for all $i > \\ell(\\lambda)$, the sum defining $Q_k(\\lambda)$ is finite for every partition $\\lambda$. "
            "Using $\\lambda_i - i + \\frac{1}{2}$ places the Frobenius coordinates in symmetric half-integer form so that "
            "$Q_k(\\lambda^t) = (-1)^k Q_k(\\lambda)$ under partition conjugation (implying $\\langle Q_k \\rangle_q = 0$ for all odd $k$). "
            "Equivalently, $\\sum_{k=0}^{\\infty} Q_k(\\lambda) z^{k-1}$ is the regularized exponential sum $\\sum_{i=1}^{\\infty} e^{z(\\lambda_i - i + 1/2)}$."
        ),
        (
            "Primary sources: S. Bloch and A. Okounkov, The character of the infinite wedge representation, Adv. Math. 149 (2000), no. 1, "
            "1-60 (arXiv:alg-geom/9712009), Sections 0 and 1; D. Zagier, Partitions, quasimodular forms, and the Bloch-Okounkov theorem, "
            "Ramanujan J. 41 (2016), 345-368, Sections 1 and 3."
        ),
        ["q-bracket", "shifted-symmetric-functions", "bloch-okounkov-generators"],
    ),
    item(
        "qb-03", "theorem", "Bloch-Okounkov theorem on quasimodularity of q-brackets", C6, "Bloch-Okounkov theory",
        (
            "For every homogeneous [[@self/qb-02|shifted symmetric function]] $f \\in \\Lambda^*$ of weight $k \\ge 0$, its partition "
            "$q$-bracket $\\langle f \\rangle_q$ is a [[@self/qb-01|quasimodular form]] of weight $k$ on $\\operatorname{SL}_2(\\mathbb{Z})$:\n\n"
            "$$\\langle \\Lambda^*_k \\rangle_q \\subseteq \\widetilde{M}_k(\\operatorname{SL}_2(\\mathbb{Z})).$$\n\n"
            "Explicit low-weight evaluations are:\n\n"
            "$$\\langle Q_2 \\rangle_q = -\\frac{1}{24} E_2, \\qquad \\langle Q_3 \\rangle_q = 0, \\qquad "
            "\\langle Q_4 \\rangle_q = \\frac{1}{1152} E_2^2 + \\frac{1}{2880} E_4, \\qquad "
            "\\langle Q_2^2 \\rangle_q = -\\frac{1}{576} E_2^2 + \\frac{1}{288} E_4.$$"
        ),
        (
            "Bloch and Okounkov compute the $n$-point correlation function $\\langle \\prod_{j=1}^n Q(z_j) \\rangle_q$ in the infinite wedge "
            "(fermionic Fock space) representation, expressing it explicitly in terms of the Jacobi theta function $\\vartheta(z; \\tau)$ "
            "([[@self/mm-01|mm-01]]) and its derivatives; Zagier (2016) gave a self-contained elementary proof via elliptic transformations "
            "of the multivariable generating series. All four displayed evaluations were verified exact to $O(q^{22})$."
        ),
        (
            "Primary sources: S. Bloch and A. Okounkov, Adv. Math. 149 (2000), no. 1, 1-60 (arXiv:alg-geom/9712009), Theorem 0.5; "
            "D. Zagier, Ramanujan J. 41 (2016), 345-368, Theorem 1."
        ),
        ["bloch-okounkov-theorem", "quasimodular-q-brackets"],
    ),
    item(
        "qb-04", "theorem", "van Ittersum's sl₂-equivariance and modularity criterion for q-brackets", C6, "Bloch-Okounkov theory",
        (
            "Twisting the [[@self/qb-01|sl₂-triple]] $(D, W, \\mathfrak{d})$ on $\\widetilde{M}_*(\\operatorname{SL}_2(\\mathbb{Z}))$ by $\\eta(\\tau)^{-1}$ "
            "produces the $\\mathfrak{sl}_2$-triple $(D - \\frac{1}{24} E_2,\\ W - \\frac{1}{2},\\ \\mathfrak{d})$ (equivalently $(D, W, \\mathfrak{d})$ "
            "acting on the weight-$(k - \\frac{1}{2})$ space $\\eta^{-1}\\widetilde{M}_*$ via $f \\mapsto \\eta^{-1}\\langle f \\rangle_q = \\sum_\\lambda f(\\lambda) q^{|\\lambda| - 1/24}$). "
            "This triple lifts to $(Q_2,\\ W - \\frac{1}{2},\\ \\Delta)$ on [[@self/qb-02|shifted symmetric functions]] $\\Lambda^*$ "
            "(multiplication by $Q_2$, shifted weight grading $W - \\frac{1}{2}$, and a second-order differential lowering operator $\\Delta$ "
            "satisfying $[Q_2, \\Delta] = W - \\frac{1}{2}$) so that the [[@self/qb-03|Bloch-Okounkov $q$-bracket]] is $\\mathfrak{sl}_2$-equivariant:\n\n"
            "$$\\langle Q_2 f \\rangle_q = \\left(D - \\frac{1}{24} E_2\\right)\\langle f \\rangle_q, \\qquad \\langle \\Delta f \\rangle_q = \\mathfrak{d}\\langle f \\rangle_q \\qquad (f \\in \\Lambda^*).$$\n\n"
            "Consequently, $\\langle f \\rangle_q$ is a genuine **modular form** in $M_k^{\\mathbb{Q}}(\\operatorname{SL}_2(\\mathbb{Z}))$ whenever "
            "$f \\in \\ker(\\Delta) \\cap \\Lambda^*_k$ (harmonic shifted symmetric functions), with $\\langle \\ker(\\Delta) \\rangle_q = M_*^{\\mathbb{Q}}(\\operatorname{SL}_2(\\mathbb{Z}))$ "
            "(and $M_*(\\operatorname{SL}_2(\\mathbb{Z}))$ over $\\mathbb{C}$). In weight $4$, the harmonic combination $2 Q_4 + Q_2^2$ satisfies\n\n"
            "$$\\langle 2 Q_4 + Q_2^2 \\rangle_q = \\frac{1}{240} E_4 \\in M_4(\\operatorname{SL}_2(\\mathbb{Z})).$$"
        ),
        (
            "Differentiating $\\langle f \\rangle_q = (q;q)_\\infty \\sum_\\lambda f(\\lambda) q^{|\\lambda|}$ and using $D((q;q)_\\infty) = \\frac{E_2 - 1}{24}(q;q)_\\infty$ "
            "gives $D\\langle f \\rangle_q = \\langle Q_2 f \\rangle_q + \\frac{1}{24} E_2 \\langle f \\rangle_q$. Because "
            "$\\ker(\\mathfrak{d}) = \\ker(\\frac{\\partial}{\\partial E_2}) = \\mathbb{C}[E_4, E_6] = M_*(\\operatorname{SL}_2(\\mathbb{Z}))$, "
            "equivariance reduces modularity of $\\langle f \\rangle_q$ to vanishing of $\\Delta f$ modulo $\\ker(\\langle \\cdot \\rangle_q)$ "
            "(analogous to spherical harmonics in classical theta series). Both $\\langle Q_2 f \\rangle_q = (D - \\frac{1}{24} E_2)\\langle f \\rangle_q$ "
            "(for $f = 1, Q_2, Q_4$) and $\\langle 2 Q_4 + Q_2^2 \\rangle_q = \\frac{1}{240} E_4$ were verified exact to $O(q^{22})$."
        ),
        (
            "Primary source: J.-W. M. van Ittersum, When is the Bloch-Okounkov q-bracket modular?, Ramanujan J. 52 (2020), "
            "669-682 (arXiv:1810.06987), Proposition 1, Proposition 3, and Theorem 1."
        ),
        ["van-ittersum-modularity", "harmonic-shifted-symmetric", "sl2-equivariant-q-bracket"],
    ),
    item(
        "qb-05", "theorem", "Andrews-Rose MacMahon sums Uₐ(q) and Craig-van Ittersum-Ono prime detection", C6, "MacMahon sums & primes",
        (
            "For integers $a \\ge 1$, MacMahon's partition sum generating function is\n\n"
            "$$U_a(q) := \\sum_{n=1}^{\\infty} M_a(n)\\, q^n := \\sum_{0 < m_1 < m_2 < \\dots < m_a} "
            "\\frac{q^{m_1 + m_2 + \\dots + m_a}}{(1 - q^{m_1})^2 (1 - q^{m_2})^2 \\cdots (1 - q^{m_a})^2},$$\n\n"
            "where $M_a(n) = \\sum_{\\substack{0 < s_1 < \\dots < s_a \\\\ m_1, \\dots, m_a \\ge 1 \\\\ m_1 s_1 + \\dots + m_a s_a = n}} m_1 m_2 \\cdots m_a$. "
            "By Andrews and Rose (2013), every $U_a(q)$ is a mixed-weight [[@self/qb-01|quasimodular form]] of weight $\\le 2a$ on "
            "$\\operatorname{SL}_2(\\mathbb{Z})$ (interpreted via van Ittersum's symmetric Bloch-Okounkov $q$-brackets), with\n\n"
            "$$U_1(q) = \\frac{1 - E_2}{24}, \\qquad U_2(q) = \\frac{3}{640} - \\frac{1}{192} E_2 + \\frac{1}{1152} E_2^2 - \\frac{1}{2880} E_4.$$\n\n"
            "Using quasimodular relations among $M_a(n)$ and generalized MacMahonesque sums, Craig, van Ittersum, and Ono (2024) proved "
            "infinitely many partition-theoretic Diophantine characterizations of the primes; in particular, an integer $n \\ge 2$ is **prime** "
            "if and only if\n\n"
            "$$(3n^3 - 13n^2 + 18n - 8) M_1(n) + (12n^2 - 120n + 212) M_2(n) - 960 M_3(n) = 0,$$\n\n"
            "with the left-hand side strictly positive for all composite $n \\ge 4$."
        ),
        (
            "Andrews and Rose express $U_a(q)$ via derivatives of the Jacobi theta quotient $\\frac{\\vartheta_1'(0;\\tau)}{\\vartheta_1(z;\\tau)}$, "
            "identifying it with polynomials in $E_2, E_4, E_6$. Craig, van Ittersum, and Ono combine $M_1, M_2, M_3$ (and higher $M_{\\vec{a}}$) "
            "so that all divisor-sum terms cancel when $n$ has only the two divisors $1$ and $n$, while remaining strictly positive for composite $n$. "
            "The expressions for $U_1, U_2$ were verified exact to $O(q^{36})$, and the prime-detecting inequality was verified on all $n \\in [2, 35]$ "
            "(vanishing precisely on $\\{2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31\\}$)."
        ),
        (
            "Primary sources: G. E. Andrews and S. C. F. Rose, MacMahon's sum-of-divisors functions, Chebyshev polynomials, and quasi-modular forms, "
            "J. Reine Angew. Math. 676 (2013), 97-103 (arXiv:1010.5769); J.-W. M. van Ittersum, A symmetric Bloch-Okounkov theorem, "
            "Res. Math. Sci. 8 (2021), Article 19 (arXiv:2006.03401); W. Craig, J.-W. M. van Ittersum, and K. Ono, Integer partitions detect the primes, "
            "Proc. Natl. Acad. Sci. USA 121 (2024), no. 39, e2409417121 (arXiv:2405.06451)."
        ),
        ["andrews-rose-macmahon", "craig-van-ittersum-ono", "partitions-detect-primes"],
    ),
    item(
        "qb-06", "theorem", "Eskin-Okounkov quasimodularity of branched torus coverings", C6, "Enumerative applications",
        (
            "For fixed partitions $\\mu^{(1)}, \\dots, \\mu^{(r)}$ with all parts $\\ge 2$ encoding non-trivial ramification profiles over $r$ points "
            "of an elliptic curve $E$ (padded by $1^{d - |\\mu^{(j)}|}$ in $S_d$), "
            "let $H_d(\\mu^{(1)}, \\dots, \\mu^{(r)})$ be the weighted Hurwitz count of degree-$d$ (possibly disconnected) branched coverings "
            "of $E$. By Burnside's character formula, the generating function equals a [[@self/qb-02|partition $q$-bracket]] of central "
            "characters $f_{\\mu}(\\lambda) \\in \\Lambda^*$ (with $f_{\\mu}(\\lambda) = 0$ for $|\\lambda| < |\\mu|$, divided by $(q;q)_\\infty$):\n\n"
            "$$(q;q)_\\infty \\sum_{d=0}^{\\infty} H_d(\\mu^{(1)}, \\dots, \\mu^{(r)})\\, q^d = \\left\\langle \\prod_{j=1}^{r} f_{\\mu^{(j)}} \\right\\rangle_q "
            "\\in \\widetilde{M}_{\\le k}(\\operatorname{SL}_2(\\mathbb{Z})),$$\n\n"
            "where $k = \\sum_{j=1}^r (|\\mu^{(j)}| + \\ell(\\mu^{(j)}))$ (the total Bloch-Okounkov weight). "
            "For two simple branch points ($\\mu^{(1)} = \\mu^{(2)} = (2)$, where $f_{(2)}(\\lambda) = \\sum_{(i,j) \\in \\lambda} (j - i) = \\frac{1}{2}\\sum_i (\\lambda_i^2 - (2i-1)\\lambda_i)$),\n\n"
            "$$\\langle f_{(2)}^2 \\rangle_q = \\frac{1}{5184} E_2^3 - \\frac{1}{8640} E_2 E_4 - \\frac{1}{12960} E_6 \\in \\widetilde{M}_6(\\operatorname{SL}_2(\\mathbb{Z})).$$"
        ),
        (
            "Each central character $f_{\\mu}(\\lambda) = |C_{\\mu, 1^{|\\lambda|-|\\mu|}}| \\frac{\\chi^\\lambda(\\mu, 1^{|\\lambda|-|\\mu|})}{\\dim \\lambda}$ "
            "(for $\\mu$ having parts $\\ge 2$) lies in $\\Lambda^*$ of Bloch-Okounkov weight $|\\mu| + \\ell(\\mu)$ (polynomial degree $|\\mu|$ by the "
            "Kerov-Olshanski theorem), so quasimodularity follows directly from the [[@self/qb-03|Bloch-Okounkov theorem]]; connected coverings are "
            "extracted via $\\log$ in the branch-point fugacity variables (cumulants of $q$-brackets). The explicit two-simple-branch-point identity "
            "for $\\langle f_{(2)}^2 \\rangle_q$ was verified exact to $O(q^{22})$."
        ),
        (
            "Primary sources: A. Eskin and A. Okounkov, Asymptotics of numbers of branched coverings of a torus and volumes of moduli spaces of "
            "holomorphic differentials, Invent. Math. 145 (2001), no. 1, 59-103 (arXiv:math/0006171); P. Engel, Hurwitz theory of elliptic orbifolds, I, "
            "Geom. Topol. 25 (2021), 229-274 (arXiv:1706.06738)."
        ),
        ["eskin-okounkov", "torus-hurwitz-numbers"],
    ),
    item(
        "qb-07", "theorem", "Nekrasov-Okounkov hook-length formula", C6, "Hook-length q-brackets",
        (
            "For every complex parameter $z \\in \\mathbb{C}$ and $|q| < 1$, let $\\mathcal{H}(\\lambda)$ denote the multiset of hook lengths "
            "of the Young diagram of a partition $\\lambda \\in \\mathcal{P}$. Then\n\n"
            "$$\\sum_{\\lambda \\in \\mathcal{P}} q^{|\\lambda|} \\prod_{h \\in \\mathcal{H}(\\lambda)} \\left(1 - \\frac{z}{h^2}\\right) "
            "= \\prod_{n=1}^{\\infty} (1 - q^n)^{z - 1}.$$\n\n"
            "Equivalently, in terms of the [[@self/qb-02|partition $q$-bracket]], $\\left\\langle \\prod_{h \\in \\mathcal{H}(\\lambda)} (1 - z/h^2) \\right\\rangle_q = (q;q)_\\infty^z$. "
            "Specializations of the displayed sum $(q;q)_\\infty^{z - 1}$ recover Euler's partition generating function ($z = 0$), Euler's pentagonal "
            "number theorem ($z = 2$), Jacobi's $\\eta^3$ identity ($z = 4$), and Macdonald's $\\eta^{\\dim \\mathfrak{g}}$ identities at $z = \\dim \\mathfrak{g} + 1$ "
            "(equivalently $z = \\dim \\mathfrak{g}$ in the normalized $q$-bracket $(q;q)_\\infty^z$)."
        ),
        (
            "Originally proved by Nekrasov and Okounkov via Seiberg-Witten theory and random partitions (comparing the $4$d $\\mathcal{N}=2^*$ "
            "partition function with $\\eta$-powers), and proved directly via $t$-core / $t$-quotient bijections and Macdonald identities by Westbury (2006) "
            "and Han (2010). Verified as an exact polynomial identity in the indeterminate $z$ to $O(q^{15})$."
        ),
        (
            "Primary sources: N. A. Nekrasov and A. Okounkov, Seiberg-Witten theory and random partitions, in The Unity of Mathematics, "
            "Progr. Math. 244, Birkhauser, 2006, pp. 525-596 (arXiv:hep-th/0306238), Equation (6.12); G.-N. Han, The Nekrasov-Okounkov hook length "
            "formula: refinement, elementary proof, extension and applications, Ann. Inst. Fourier (Grenoble) 60 (2010), no. 1, 1-29 (arXiv:0805.1398)."
        ),
        ["nekrasov-okounkov-formula", "hook-length-eta-powers"],
    ),
    item(
        "qb-08", "theorem", "Bringmann-Ono-Wagner t-hook Eichler q-brackets", C6, "Hook-length q-brackets",
        (
            "For integers $t \\ge 1$ and $a \\in \\mathbb{Z}$, let $\\mathcal{H}_t(\\lambda) := \\{h \\in \\mathcal{H}(\\lambda) : t \\mid h\\}$ "
            "be the multiset of hook lengths of $\\lambda$ divisible by $t$, and define the weighted $t$-hook function\n\n"
            "$$f_{a, t}(\\lambda) := t^{a - 1} \\sum_{h \\in \\mathcal{H}_t(\\lambda)} \\frac{1}{h^a}.$$\n\n"
            "Then its [[@self/qb-02|partition $q$-bracket]] evaluates identically to the divisor-sum Eichler series\n\n"
            "$$\\langle f_{a, t} \\rangle_q = \\sum_{n=1}^{\\infty} \\sigma_{1 - a}(n)\\, q^{t n},$$\n\n"
            "where $\\sigma_r(n) = \\sum_{d \\mid n} d^r$. Consequently:\n\n"
            "1. For **even $a \\le 0$**, $\\langle f_{a, t} \\rangle_q$ is (up to constant term) a weight-$(2 - a)$ quasimodular ($a = 0$: $\\frac{1 - E_2(t\\tau)}{24}$) "
            "or modular Eisenstein series ($a = -2$: $\\frac{E_4(t\\tau) - 1}{240}$).\n"
            "2. For **even $a \\ge 2$**, $\\langle f_{a, t} \\rangle_q$ is the holomorphic part of a weight-$(2 - a)$ sesquiharmonic Maass form "
            "at $a = 2$ (specifically $-\\log(q^t; q^t)_\\infty = -\\log \\eta(t\\tau) + \\frac{\\pi i t \\tau}{12}$, up to the linear term $\\frac{\\pi i t \\tau}{12}$ and constant) "
            "or a weight-$(2 - a)$ [[@self/mm-06|harmonic weak Maass form]] for even $a \\ge 4$ (Eichler integral of $G_a(t\\tau)$, up to constant).\n"
            "3. For **odd $a \\le -1$**, $\\langle f_{a, t} \\rangle_q$ is a weight-$(2 - a)$ holomorphic [[@self/qm-01|quantum modular form]] on $\\mathbb{H}$."
        ),
        (
            "Expanding the logarithmic derivative of Han's $t$-hook refinement of the [[@self/qb-07|Nekrasov-Okounkov formula]] extracts the "
            "generating series of $\\sum_{h \\in \\mathcal{H}_t(\\lambda)} h^{-a}$ directly as $\\sum_{m, d \\ge 1} d^{1-a} q^{t d m} = \\sum_{n \\ge 1} \\sigma_{1-a}(n) q^{tn}$. "
            "Verified exact to $O(q^{22})$ across $(t, a) \\in \\{1, 2, 3\\} \\times \\{2, 3, 4\\}$ as well as $a = 0, -2$ ($t = 1$)."
        ),
        (
            "Primary source: K. Bringmann, K. Ono, and I. Wagner, Eichler integrals of Eisenstein series as q-brackets of weighted t-hook functions "
            "on partitions, Ramanujan J. 61 (2023), 279-293 (arXiv:2009.07236), Theorems 1.1, 1.2, 1.3, and 1.6."
        ),
        ["bringmann-ono-wagner", "t-hook-eichler-integrals"],
    ),
    item(
        "qb-09", "definition", "Bachmann-Kühn multiple divisor-sum brackets MD", C6, "Multiple divisor sums & q-MZVs",
        (
            "For positive integers $s_1, \\dots, s_l \\ge 1$ (depth $l$, weight $k = s_1 + \\dots + s_l$), the **Bachmann-Kühn bracket** "
            "(generating function of multiple divisor sums) is the formal $q$-series\n\n"
            "$$[s_1, \\dots, s_l] := \\frac{1}{(s_1 - 1)! \\cdots (s_l - 1)!} \\sum_{\\substack{u_1 > \\dots > u_l > 0 \\\\ v_1, \\dots, v_l > 0}} "
            "v_1^{s_1 - 1} \\cdots v_l^{s_l - 1}\\, q^{u_1 v_1 + \\dots + u_l v_l} \\in \\mathbb{Q}[[q]]$$\n\n"
            "(often augmented by explicit Bernoulli constant terms so that depth $1$ reproduces the normalized Eisenstein series "
            "$G_{2k}(\\tau) = -\\frac{B_{2k}}{2 (2k)!} + [2k]$ for $k \\ge 1$, e.g., $[2] = \\frac{1 - E_2}{24}$ and $[4] = \\frac{E_4 - 1}{1440}$). "
            "The $\\mathbb{Q}$-vector space spanned by $1$ and all $[s_1, \\dots, s_l]$ is denoted $\\mathcal{MD}$ and carries a weight-depth filtration "
            "$\\operatorname{Fil}_{k, l}^{W, L}(\\mathcal{MD})$."
        ),
        (
            "The coefficients of $[s_1, \\dots, s_l]$ count weighted partitions into $l$ distinct part sizes $u_1 > \\dots > u_l > 0$ with "
            "multiplicities $v_1, \\dots, v_l > 0$, directly generalizing MacMahon's sums $U_a(q) = [2, 2, \\dots, 2]$ ([[@self/qb-05|qb-05]]) "
            "and arising as the $q$-series parts of Fourier expansions of multiple Eisenstein series."
        ),
        (
            "Primary source: H. Bachmann and U. Kuhn, The algebra of generating functions for multiple divisor sums and applications to multiple "
            "zeta values, Ramanujan J. 40 (2016), no. 3, 605-648 (arXiv:1309.3920), Section 2 (Definition 2.1)."
        ),
        ["bachmann-kuhn-brackets", "multiple-divisor-sums"],
    ),
    item(
        "qb-10", "theorem", "Quasi-shuffle algebra and q d/dq-closure of Bachmann-Kühn brackets", C6, "Multiple divisor sums & q-MZVs",
        (
            "The space $\\mathcal{MD}$ of [[@self/qb-09|Bachmann-Kühn brackets]] is a filtered $\\mathbb{Q}$-algebra under ordinary $q$-series "
            "multiplication (governed by a quasi-shuffle / stuffle product whose diagonal collision terms express products of negative-index "
            "polylogarithms as rational linear combinations of brackets of lower or equal weight), and is closed under the Ramanujan differential "
            "operator $D = q\\frac{d}{dq}$:\n\n"
            "$$D\\!\\left(\\operatorname{Fil}_{k, l}^{W, L}(\\mathcal{MD})\\right) \\subseteq \\operatorname{Fil}_{k + 2, l + 1}^{W, L}(\\mathcal{MD}).$$\n\n"
            "In particular, $\\widetilde{M}_*^{\\mathbb{Q}}(\\operatorname{SL}_2(\\mathbb{Z})) = \\mathbb{Q}[E_2, E_4, E_6] \\subset \\mathcal{MD}$ as a differential subalgebra. "
            "Explicit weight-$4$ identities are:\n\n"
            "$$[2]^2 = 2[2, 2] + [4] - \\frac{1}{6}[2], \\qquad D([2]) = \\frac{1}{2}[2] + 3[4] - 4[2, 2].$$"
        ),
        (
            "Multiplying $[s_1][s_2]$ splits the summation over $(u_1, u_2)$ into $u_1 > u_2$, $u_2 > u_1$, and $u_1 = u_2$; on the diagonal "
            "$u_1 = u_2$, expanding the product $\\operatorname{Li}_{1-s_1}(x)\\operatorname{Li}_{1-s_2}(x)$ (e.g., $(x/(1-x)^2)^2 = \\sum_{v \\ge 1} \\frac{v^3 - v}{6} x^v$) "
            "yields $[4] - \\frac{1}{6}[2]$. Combining $D([2]) = \\frac{E_4 - E_2^2}{288}$ with $[2]^2$ produces $D([2]) = \\frac{1}{2}[2] + 3[4] - 4[2, 2]$. "
            "Both identities were verified exact to $O(q^{30})$."
        ),
        (
            "Primary source: H. Bachmann and U. Kuhn, Ramanujan J. 40 (2016), no. 3, 605-648 (arXiv:1309.3920), Theorems 1.3 and 1.7."
        ),
        ["md-quasi-shuffle", "md-differential-closure"],
    ),
    item(
        "qb-11", "theorem", "Bradley-Zhao multiple q-zeta values, q-duality, and cyclic q-MZSV sums", C6, "Multiple divisor sums & q-MZVs",
        (
            "For integers $s_1 \\ge 2$ and $s_2, \\dots, s_l \\ge 1$, the **Bradley-Zhao multiple $q$-zeta value** ($q$-MZV) and its non-strict "
            "star companion ($q$-MZSV) are defined using $[n]_q := \\frac{1 - q^n}{1 - q}$ by\n\n"
            "$$\\zeta_q(s_1, \\dots, s_l) := \\sum_{n_1 > \\dots > n_l > 0} \\frac{q^{(s_1 - 1)n_1 + \\dots + (s_l - 1)n_l}}{[n_1]_q^{s_1} \\cdots [n_l]_q^{s_l}}, "
            "\\qquad \\zeta_q^\\star(s_1, \\dots, s_l) := \\sum_{n_1 \\ge \\dots \\ge n_l \\ge 1} \\frac{q^{(s_1 - 1)n_1 + \\dots + (s_l - 1)n_l}}{[n_1]_q^{s_1} \\cdots [n_l]_q^{s_l}}.$$\n\n"
            "As $q \\to 1^-$, $\\zeta_q(\\mathbf{s}) \\to \\zeta(\\mathbf{s})$ recovers classical Euler-Zagier MZVs. "
            "Bradley (2005) proved that $\\zeta_q$ satisfies exact **$q$-duality** $\\zeta_q(\\mathbf{s}) = \\zeta_q(\\mathbf{s}^*)$ "
            "(matching the classical MZV duality involution on admissible words; e.g., $\\zeta_q(3) = \\zeta_q(2, 1)$, implying the Bradley-Zhao "
            "weight-$3$ star identity $\\zeta_q^\\star(2, 1) = 2\\,\\zeta_q^\\star(3) + (1 - q)\\,\\zeta_q^\\star(2)$). "
            "In the single-numerator model $z_q^{\\mathrm{OOZ},\\star}(s_1, \\dots, s_l) := \\sum_{n_1 \\ge \\dots \\ge n_l \\ge 1} \\frac{q^{n_1}}{[n_1]_q^{s_1} \\cdots [n_l]_q^{s_l}}$, "
            "Ohno, Okuda, and Zudilin (2012) established the **cyclic $q$-MZSV sum formula** "
            "(e.g., in weight $3$, $z_q^{\\mathrm{OOZ},\\star}(2, 1) = 2\\,z_q^{\\mathrm{OOZ},\\star}(3) - (1 - q)\\,z_q^{\\mathrm{OOZ},\\star}(2)$)."
        ),
        (
            "Bradley proves $q$-duality via $q$-Jackson iterated integrals (matching the $q$-analogue of Kontsevich's iterated integral for MZVs). "
            "In the Bradley-Zhao model, separating $n_1 > n_2$ from $n_1 = n_2$ in $\\zeta_q^\\star(2,1)$ and using $\\zeta_q(2,1) = \\zeta_q(3)$ gives "
            "$\\zeta_q^\\star(2,1) - 2\\zeta_q^\\star(3) = \\sum_{n \\ge 1} \\frac{q^n(1 - q^n)}{[n]_q^3} = (1 - q)\\sum_{n \\ge 1} \\frac{q^n}{[n]_q^2} = (1 - q)\\zeta_q^\\star(2)$. "
            "In the Ohno-Okuda-Zudilin model (single outer $q^{n_1}$), the analogous cyclic sum carries the opposite sign $-(1 - q)\\,z_q^{\\mathrm{OOZ},\\star}(2)$ "
            "(both models specialize to $\\zeta^\\star(2, 1) = 2\\zeta(3)$ as $q \\to 1^-$). "
            "All three identities ($\\zeta_q(3) = \\zeta_q(2, 1)$, the Bradley-Zhao weight-$3$ star identity, and the OOZ cyclic identity) were verified exact to $O(q^{28})$."
        ),
        (
            "Primary sources: D. M. Bradley, Multiple q-zeta values, J. Algebra 283 (2005), no. 2, 752-798 (arXiv:math/0402093), Theorem 5 and Corollary 3; "
            "J. Zhao, q-Multiple zeta functions and q-multiple polylogarithms, Ramanujan J. 14 (2007), 189-221 (arXiv:math/0304448); "
            "Y. Ohno, J. Okuda, and W. Zudilin, Cyclic q-MZSV sum, J. Number Theory 132 (2012), no. 1, 144-155 (MPIM Preprint 2008-31)."
        ),
        ["bradley-zhao-q-mzv", "q-duality", "ohno-okuda-zudilin"],
    ),
    item(
        "qb-12", "theorem", "Okounkov's Hilbert-scheme q-MZV algebra and partition q-bracket bridge", C6, "Multiple divisor sums & q-MZVs",
        (
            "Motivated by cohomological Chern-character intersection integrals on Hilbert schemes of points $\\operatorname{Hilb}^n(S)$ of smooth projective surfaces $S$, "
            "Okounkov (2014) introduced the $q$-MZV algebra $\\mathcal{Z}_q$ spanned over $\\mathbb{Q}$ by $1$ ($l = 0$) and\n\n"
            "$$Z_q(s_1, \\dots, s_l) := \\sum_{n_1 > \\dots > n_l > 0} \\prod_{j=1}^{l} \\frac{q^{\\lfloor s_j/2 \\rfloor n_j} (1 + q^{n_j})^{\\mathbf{1}_{s_j \\text{ odd}}}}{(1 - q^{n_j})^{s_j}} "
            "\\qquad (s_1, \\dots, s_l \\ge 2).$$\n\n"
            "$\\mathcal{Z}_q$ is a $\\mathbb{Q}$-algebra under the stuffle product and contains $\\widetilde{M}_*^{\\mathbb{Q}}(\\operatorname{SL}_2(\\mathbb{Z})) = \\mathbb{Q}[E_2, E_4, E_6]$ "
            "(with $Z_q(2) = [2] = \\frac{1 - E_2}{24}$ and $Z_q(4) = [4] - \\frac{1}{6}[2]$); Okounkov conjectured that $\\mathcal{Z}_q$ is closed "
            "under $q\\frac{d}{dq}$ and contains the normalized cohomological Chern-character generating series of tautological bundles on $\\operatorname{Hilb}^n(S)$ "
            "(Conjectures 1 and 2 of Okounkov 2014). "
            "Bachmann and van Ittersum (2024) constructed an explicit algebra of polynomial functions on partitions $\\mathcal{P}$ whose "
            "[[@self/qb-02|partition $q$-brackets]] realize the full $q$-MZV / [[@self/qb-09|Bachmann-Kühn]] algebra $\\mathcal{MD}$, "
            "lifting MZV and $q$-MZV linear relations directly to identities among partition functions and bridging the Bloch-Okounkov and $q$-MZV theories."
        ),
        (
            "Closure of $\\mathcal{Z}_q$ under multiplication follows from the stuffle product on Okounkov's palindromic numerators "
            "(e.g., $Z_q(2)^2 = 2 Z_q(2, 2) + Z_q(4)$), while in depth $1$, $Z_q(2k)$ expands in $[2], [4], \\dots, [2k]$; "
            "$Z_q(2) = [2]$, $Z_q(4) = [4] - \\frac{1}{6}[2]$, and $Z_q(2)^2 = 2 Z_q(2, 2) + Z_q(4)$ were verified exact to $O(q^{28})$. "
            "Bachmann and van Ittersum identify $\\langle \\cdot \\rangle_q$ on an enlarged algebra of functions on partitions "
            "(containing $\\Lambda^*$ as the quasimodular subalgebra) with the space of $q$-MZVs."
        ),
        (
            "Primary sources: A. Okounkov, Hilbert schemes and multiple q-zeta values, Funct. Anal. Appl. 48 (2014), no. 2, 138-144 (arXiv:1404.3873); "
            "H. Bachmann and J.-W. M. van Ittersum, Partitions, multiple zeta values and the q-bracket, Selecta Math. (N.S.) 30 (2024), Article 3 (arXiv:2203.09165)."
        ),
        ["okounkov-q-mzv", "bachmann-van-ittersum", "q-bracket-mzv-bridge"],
    ),
    item(
        "qb-13", "theorem", "Bachmann's bi-brackets, partition relation, and unified q-MZV double shuffle", C6, "Multiple divisor sums & q-MZVs",
        (
            "For $s_1, \\dots, s_l \\ge 1$ and $r_1, \\dots, r_l \\ge 0$, Bachmann's **bi-bracket** generalizes [[@self/qb-09|Bachmann-Kühn brackets]] "
            "by weighting both part sizes $u_j$ and multiplicities $v_j$:\n\n"
            "$$g\\binom{s_1, \\dots, s_l}{r_1, \\dots, r_l} := \\sum_{\\substack{u_1 > \\dots > u_l > 0 \\\\ v_1, \\dots, v_l > 0}} "
            "\\prod_{j=1}^{l} \\frac{u_j^{r_j}}{r_j!} \\frac{v_j^{s_j - 1}}{(s_j - 1)!}\\, q^{u_1 v_1 + \\dots + u_l v_l}$$\n\n"
            "(recovering $[s_1, \\dots, s_l] = g\\binom{s_1, \\dots, s_l}{0, \\dots, 0}$). Conjugating the underlying partition "
            "$n = u_1 v_1 + \\dots + u_l v_l$ yields the **partition relation** on generating series "
            "$G\\binom{X_1, \\dots, X_l}{Y_1, \\dots, Y_l} := \\sum g\\binom{s_1, \\dots, s_l}{r_1, \\dots, r_l} \\prod_j X_j^{s_j - 1} Y_j^{r_j}$:\n\n"
            "$$G\\binom{X_1, \\dots, X_l}{Y_1, \\dots, Y_l} = G\\binom{Y_1 + \\dots + Y_l, \\dots, Y_1 + Y_2, Y_1}{X_l, X_{l-1} - X_l, \\dots, X_1 - X_2}.$$\n\n"
            "Combining the stuffle product of bi-brackets with the partition involution yields two distinct product expressions, providing a "
            "unified $q$-analogue of the double-shuffle relations for MZVs (and for $l = 1$, $g\\binom{s}{r} = g\\binom{r + 1}{s - 1}$; "
            "for $l = 2$, $g\\binom{2, 1}{0, 0} = g\\binom{1, 1}{0, 1}$ and $g\\binom{2, 2}{0, 0} = g\\binom{1, 1}{1, 1} - 2 g\\binom{1, 1}{0, 2}$)."
        ),
        (
            "Writing $u_j = a_1 + \\dots + a_{l+1-j}$ ($a_i > 0$) and $b_i = v_1 + \\dots + v_{l+1-i}$ ($b_1 > \\dots > b_l > 0$) satisfies "
            "$\\sum u_j v_j = \\sum a_i b_i$ identically (Ferrers conjugation of a partition with $l$ distinct part sizes), immediately transforming "
            "the exponential weight $\\exp(\\sum (X_j v_j + Y_j u_j))$ into the right-hand generating series. "
            "The explicit $l = 1$ and $l = 2$ partition relations were verified exact to $O(q^{25})$."
        ),
        (
            "Primary sources: H. Bachmann, The algebra of bi-brackets and regularized multiple Eisenstein series, J. Number Theory 200 (2019), "
            "260-294 (arXiv:1504.08138), Theorems 2.3 and 3.1; B. Brindle, A unified approach to qMZVs, Integers 24 (2024), Paper A6 (arXiv:2111.00051)."
        ),
        ["bachmann-bi-brackets", "partition-relation-q-mzv", "q-double-shuffle"],
    ),

    # =========================================================================
    # Chapter 7: Enumerative Geometry & 3D Partition q-Series (4 items)
    # =========================================================================
    item(
        "enum-01", "definition", "MacMahon box-counting, 3D Young diagrams, and the ORV crystal", C7, "3D partitions & crystal melting",
        (
            "A **3D partition** (plane partition) with fixed asymptotic boundary partitions $(\\lambda, \\mu, \\nu)$ along the three coordinate "
            "axes is a stack of unit cubes in $\\mathbb{Z}_{\\ge 0}^3$ containing the three infinite legs of cross-sections $\\lambda, \\mu, \\nu$ "
            "plus finitely many additional boxes (counted by its renormalized volume $|\\pi|$). "
            "When all three boundaries are empty ($\\lambda = \\mu = \\nu = \\emptyset$), MacMahon's box-counting formula gives\n\n"
            "$$M(q) := \\sum_{\\pi} q^{|\\pi|} = \\prod_{n=1}^{\\infty} \\frac{1}{(1 - q^n)^n} "
            "= 1 + q + 3 q^2 + 6 q^3 + 13 q^4 + 24 q^5 + 48 q^6 + 86 q^7 + O(q^8).$$\n\n"
            "Okounkov, Reshetikhin, and Vafa (2006) identified this statistical-mechanical **crystal melting** model (equivalently a dimer model "
            "on the hexagonal lattice / Schur process) with the A-model topological string / Donaldson-Thomas partition function of $\\mathbb{C}^3$, "
            "normalized for arbitrary boundaries $(\\lambda, \\mu, \\nu)$ by $P_{\\lambda\\mu\\nu}(q) = \\sum_{\\pi \\text{ asymp } (\\lambda,\\mu,\\nu)} q^{|\\pi|}$."
        ),
        (
            "Slicing a 3D partition diagonally by $x - y = t \\in \\mathbb{Z}$ produces a sequence of interlacing 2D partitions governed by "
            "vertex operators $\\Gamma_\\pm(z)$ on the fermionic Fock space (the same infinite wedge space as [[@self/qb-02|qb-02]]); "
            "commuting $\\Gamma_+$ past $\\Gamma_-$ generates $\\prod_{n \\ge 1} (1 - q^n)^{-n}$. "
            "Direct enumeration of 3D plane partitions for $n = 0, \\dots, 9$ matched $M(q)$ identically."
        ),
        (
            "Primary source: A. Okounkov, N. Reshetikhin, and C. Vafa, Quantum Calabi-Yau and classical crystals, in The Unity of Mathematics, "
            "Progr. Math. 244, Birkhauser, 2006, pp. 597-618 (arXiv:hep-th/0309208), Sections 2-3. "
            "Extends classical MacMahon plane partitions in autocrank-qseries/threads/plane-and-vector-partitions to 3-leg boundaries and CY3 geometry."
        ),
        ["orv-crystal", "3d-young-diagrams", "macmahon-box-counting"],
    ),
    item(
        "enum-02", "theorem", "Topological vertex and skew Schur representation", C7, "3D partitions & crystal melting",
        (
            "Let $\\rho := (-\\frac{1}{2}, -\\frac{3}{2}, -\\frac{5}{2}, \\dots)$ and $\\kappa(\\mu) := \\sum_{i \\ge 1} \\mu_i(\\mu_i - 2i + 1) = 2\\sum_{(i,j)\\in\\mu}(j-i)$. "
            "The normalized **topological vertex** $C_{\\lambda\\mu\\nu}(q)$ (governing the [[@self/enum-01|ORV crystal]] partition function "
            "$P_{\\lambda\\mu\\nu}(q)$ up to $M(q)$ and framing factors) admits the exact skew-Schur representation\n\n"
            "$$C_{\\lambda\\mu\\nu}(q) = q^{\\frac{\\kappa(\\mu)}{2}}\\, s_{\\nu^t}(q^{-\\rho}) \\sum_{\\eta} "
            "s_{\\lambda^t / \\eta}(q^{-\\nu - \\rho})\\, s_{\\mu / \\eta}(q^{-\\nu^t - \\rho}),$$\n\n"
            "where $q^{-\\nu - \\rho} := (q^{i - 1/2 - \\nu_i})_{i \\ge 1}$ and the sum runs over all partitions $\\eta \\subseteq \\lambda^t \\cap \\mu$. "
            "Despite its asymmetric presentation, $C_{\\lambda\\mu\\nu}(q)$ is **cyclically symmetric**:\n\n"
            "$$C_{\\lambda\\mu\\nu}(q) = C_{\\mu\\nu\\lambda}(q) = C_{\\nu\\lambda\\mu}(q),$$\n\n"
            "with base specializations $C_{\\emptyset\\emptyset\\emptyset}(q) = 1$, $C_{(1)\\emptyset\\emptyset}(q) = \\frac{q^{1/2}}{1 - q}$, "
            "and $C_{(1)(1)\\emptyset}(q) = 1 + \\frac{q}{(1 - q)^2}$."
        ),
        (
            "Derived in the fermionic transfer-matrix formalism of Okounkov-Reshetikhin-Vafa (2006) by slicing the 3D crystal along the $\\nu$-axis "
            "and applying the Cauchy identity for skew Schur functions; cyclic symmetry reflects the $3$-fold rotational symmetry of the corner of "
            "$\\mathbb{Z}_{\\ge 0}^3$. Gluing vertices along edges of a toric web diagram computes the all-genus Gromov-Witten / Donaldson-Thomas "
            "amplitudes of any toric Calabi-Yau threefold (Aganagic-Klemm-Mariño-Vafa 2005). "
            "Cyclic symmetry on $((2,1), (1), (2))$ was verified numerically to error $3.6 \\times 10^{-38}$ along with the exact $(1),\\emptyset,\\emptyset$ "
            "and $(1),(1),\\emptyset$ formulas."
        ),
        (
            "Primary sources: M. Aganagic, A. Klemm, M. Marino, and C. Vafa, The topological vertex, Comm. Math. Phys. 254 (2005), 425-478 "
            "(arXiv:hep-th/0305132); A. Okounkov, N. Reshetikhin, and C. Vafa, Progr. Math. 244 (2006), 597-618 (arXiv:hep-th/0309208), Section 3.4."
        ),
        ["topological-vertex", "akmv-vertex", "skew-schur-vertex"],
    ),
    item(
        "enum-03", "theorem", "MNOP degree-0 Donaldson-Thomas theorem and DT/PT wall-crossing", C7, "Donaldson-Thomas theory",
        (
            "Let $X$ be a smooth projective Calabi-Yau threefold with topological Euler characteristic $\\chi(X)$, and let "
            "$Z_{\\mathrm{DT}}(X; q, \\beta) := \\sum_{n \\in \\mathbb{Z}} \\mathrm{DT}_{n, \\beta}(X)\\, q^n$ be the Donaldson-Thomas generating "
            "series counting ideal sheaves of curve class $\\beta \\in H_2(X, \\mathbb{Z})$ and holomorphic Euler characteristic $n$. "
            "In curve class $\\beta = 0$ (Hilbert schemes $\\operatorname{Hilb}^n(X)$ of $n$ points), the **degree-0 MNOP formula** "
            "(conjectured by Maulik-Nekrasov-Okounkov-Pandharipande 2006; proved independently by Behrend-Fantechi, Li, and Levine-Pandharipande) states:\n\n"
            "$$Z_{\\mathrm{DT}}(X; q, 0) = M(-q)^{\\chi(X)} = \\prod_{n=1}^{\\infty} \\left(1 - (-q)^n\\right)^{-n\\,\\chi(X)},$$\n\n"
            "where $M(q)$ is the [[@self/enum-01|MacMahon function]]. For every curve class $\\beta$, Bridgeland (2011) proved the "
            "unconditional Behrend-weighted **DT/PT wall-crossing identity** (following Toda's 2010 proof of the Euler-characteristic version "
            "and conditional Behrend-weighted version) relating DT invariants to Pandharipande-Thomas stable-pair invariants $Z_{\\mathrm{PT}}(X; q, \\beta)$:\n\n"
            "$$Z_{\\mathrm{DT}}(X; q, \\beta) = M(-q)^{\\chi(X)}\\, Z_{\\mathrm{PT}}(X; q, \\beta).$$"
        ),
        (
            "For toric $X$, torus localization decomposes $\\operatorname{Hilb}^n(X)$ into torus-fixed 3D partitions at the $\\chi(X)$ fixed points, "
            "each weighted by $(-1)^n$ from the parity of the Zariski tangent space at a monomial ideal in $\\mathbb{C}^3$, yielding $M(-q)^{\\chi(X)}$. "
            "For general $X$, algebraic cobordism (Levine-Pandharipande) reduces to toric threefolds, while Bridgeland proves DT/PT wall-crossing "
            "using motivic Hall algebra identities in the derived category $D^b(\\operatorname{Coh}(X))$."
        ),
        (
            "Primary sources: D. Maulik, N. Nekrasov, A. Okounkov, and R. Pandharipande, Gromov-Witten theory and Donaldson-Thomas theory, I, "
            "Compos. Math. 142 (2006), 1263-1285 (arXiv:math/0312059); J. Li, Zero dimensional Donaldson-Thomas invariants of threefolds, "
            "Geom. Topol. 10 (2006), 2117-2171 (arXiv:math/0604490); K. Behrend and B. Fantechi, Symmetric obstruction theories and Hilbert schemes of points "
            "on threefolds, Algebra Number Theory 2 (2008), 313-345 (arXiv:math/0512556); M. Levine and R. Pandharipande, Invent. Math. 176 (2009), 63-130 "
            "(arXiv:math/0605196); R. Pandharipande and R. P. Thomas, Invent. Math. 178 (2009), 407-447 (arXiv:0707.2348); "
            "Y. Toda, Curve counting theories via stable objects I. DT/PT correspondence, J. Amer. Math. Soc. 23 (2010), no. 4, 1119-1157 (arXiv:0902.4371); "
            "T. Bridgeland, Hall algebras and curve-counting invariants, J. Amer. Math. Soc. 24 (2011), 969-998 (arXiv:1002.4374)."
        ),
        ["mnop-degree-0", "dt-pt-wall-crossing", "donaldson-thomas-macmahon"],
    ),
    item(
        "enum-04", "theorem", "Behrend-Bryan-Szendrői motivic Donaldson-Thomas invariant of 𝔸³", C7, "Donaldson-Thomas theory",
        (
            "Let $\\mathbb{L} = [\\mathbb{A}^1]$ be the Lefschetz motive in the localized Grothendieck ring of varieties "
            "$\\mathcal{M}_{\\mathbb{C}}[\\mathbb{L}^{-1/2}]$, and let $[\\operatorname{Hilb}^n(\\mathbb{A}^3)]^{\\mathrm{vir}}$ denote the "
            "Behrend-Bryan-Szendrői virtual motive of the Hilbert scheme of $n$ points on $\\mathbb{A}^3$ (realized via the Denef-Loeser "
            "motivic vanishing cycle of the superpotential $W = \\operatorname{Tr}(A[B,C])$ on the noncommutative Hilbert scheme). "
            "Its generating function is the **refined (motivic) MacMahon product**\n\n"
            "$$Z_{\\operatorname{Hilb}(\\mathbb{A}^3)}^{\\mathrm{mot}}(q) := \\sum_{n=0}^{\\infty} [\\operatorname{Hilb}^n(\\mathbb{A}^3)]^{\\mathrm{vir}}\\, q^n "
            "= \\prod_{m=1}^{\\infty} \\prod_{k=0}^{m-1} \\left(1 - \\mathbb{L}^{k + 2 - m/2} (-q)^m\\right)^{-1}.$$\n\n"
            "Low-degree virtual motives are $[\\operatorname{Hilb}^1(\\mathbb{A}^3)]^{\\mathrm{vir}} = -\\mathbb{L}^{3/2}$ and "
            "$[\\operatorname{Hilb}^2(\\mathbb{A}^3)]^{\\mathrm{vir}} = \\mathbb{L}^3 + \\mathbb{L}^2 + \\mathbb{L}$, and under the Euler-characteristic "
            "specialization $\\mathbb{L}^{1/2} \\mapsto 1$ the product collapses identically to $M(-q)$ in [[@self/enum-03|the MNOP degree-0 theorem]]."
        ),
        (
            "Realizing $\\operatorname{Hilb}^n(\\mathbb{A}^3)$ as the critical locus of $\\operatorname{Tr}(A[B,C])$ on a smooth framed quiver variety "
            "and using torus localization on the commuting variety computes the motivic nearby fiber explicitly in terms of $\\mathbb{L}$-deformed "
            "MacMahon factors (extending to any smooth threefold $X$ via the motivic exponential of $[X]$). "
            "Expanded symbolically through $q^5$, confirming $[\\operatorname{Hilb}^1]^{\\mathrm{vir}} = -\\mathbb{L}^{3/2}$, "
            "$[\\operatorname{Hilb}^2]^{\\mathrm{vir}} = \\mathbb{L}^3 + \\mathbb{L}^2 + \\mathbb{L}$, and exact specialization to $M(-q)$ at $\\mathbb{L}^{1/2} = 1$."
        ),
        (
            "Primary source: K. Behrend, J. Bryan, and B. Szendroi, Motivic degree zero Donaldson-Thomas invariants, "
            "Invent. Math. 192 (2013), no. 1, 111-160 (arXiv:0909.5088), Theorem 1.1 and Section 2."
        ),
        ["behrend-bryan-szendroi", "motivic-dt", "refined-macmahon"],
    ),
]


SELF_LINK_RE = re.compile(r"\[\[@self/([A-Za-z0-9._:-]+)(?:\|[^\]]*)?\]\]")
ARXIV_RE = re.compile(r"arXiv:([A-Za-z0-9./-]+)")
VALID_ARXIV_RE = re.compile(r"^(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5}(?:v\d+)?)$")

PROSE_LEAKS = [
    r"\footnote{", r"{\it ", r"{\bf ", r"\emph{", r"\textit{", r"\textbf{",
    r"\ref{", r"\eqref{", r"\hyperref[", r"\label{", r"\cite{",
    r"\begin{itemize}", r"\begin{enumerate}",
]


def assert_acyclic(deps: set[tuple[str, str]]) -> None:
    adj: dict[str, list[str]] = {}
    for u, v in sorted(deps):
        adj.setdefault(u, []).append(v)
    color: dict[str, int] = {}

    def dfs(u: str, path: list[str]) -> None:
        color[u] = 1
        for v in adj.get(u, []):
            if color.get(v, 0) == 1:
                idx = path.index(v)
                raise ValueError(f"Dependency cycle detected in deps: {' -> '.join(path[idx:] + [v])}")
            if color.get(v, 0) == 0:
                dfs(v, path + [v])
        color[u] = 2

    for node in sorted(adj):
        if color.get(node, 0) == 0:
            dfs(node, [node])


def strip_math(text: str) -> str:
    out = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
            i += 2
            continue
        if text[i] == "$":
            disp = i + 1 < n and text[i + 1] == "$"
            dlen = 2 if disp else 1
            j = i + dlen
            found = None
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if disp and j + 1 < n and text[j:j + 2] == "$$":
                    found = j
                    break
                if not disp and text[j] == "$":
                    found = j
                    break
                j += 1
            if found is None:
                raise ValueError(f"Unbalanced math delimiter in: {text[:120]!r}")
            out.append(" ")
            i = found + dlen
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def main():
    ids = {it["id"] for it in ITEMS}
    assert len(ids) == len(ITEMS), "Duplicate item IDs detected"

    # Validate manifest bibtex hygiene
    bib = MANIFEST.get("bibtex", "")
    assert bib and not re.search(r"(?<!\\)[&%]", bib), "Invalid or unescaped manifest.bibtex"
    assert "@preamble" not in bib.lower() and "@string" not in bib.lower(), "Forbidden BibTeX directive"

    # Validate symbols
    for sym in SCOPE["symbols"]:
        assert re.match(r"^[A-Za-z0-9_][A-Za-z0-9_-]{0,63}$", sym["stem"]), sym["stem"]

    records = [MANIFEST, SCOPE]
    deps: set[tuple[str, str]] = set()
    links: list[dict] = []
    ext_refs: set[tuple[str, str, str]] = set()

    for it in ITEMS:
        assert re.match(r"^[A-Za-z0-9._:-]+$", it["id"]) and ".." not in it["id"], it["id"]
        extra_deps = it.pop("_extra_deps", [])
        for field_name in ("title", "statement", "proof", "notes"):
            txt = it[field_name]
            prose = strip_math(txt)
            for leak in PROSE_LEAKS:
                if leak in prose:
                    raise ValueError(f"{it['id']}.{field_name} contains prose leak {leak!r}")
            for m in SELF_LINK_RE.finditer(txt):
                target = m.group(1)
                if target not in ids:
                    raise ValueError(f"{it['id']}.{field_name} links to unknown target {target!r}")
                if target == it["id"]:
                    continue
                rel = "statement_ref" if field_name == "statement" else ("proof_ref" if field_name == "proof" else "see_also")
                links.append({
                    "record": "link",
                    "from_id": it["id"],
                    "to_id": target,
                    "relation": rel,
                    "anchor_text": target,
                })
                if field_name == "statement":
                    deps.add((it["id"], target))
        for m in ARXIV_RE.finditer(it["notes"]):
            ref_key = m.group(1).rstrip(".,);:")
            if not VALID_ARXIV_RE.match(ref_key):
                raise ValueError(f"{it['id']}.notes has malformed arXiv ID {ref_key!r}")
            ext_refs.add((it["id"], "arxiv", ref_key))
        for d in extra_deps:
            assert d in ids, f"Unknown extra dep {d}"
            deps.add((it["id"], d))
        records.append(it)

    assert_acyclic(deps)

    for from_id, to_id in sorted(deps):
        records.append({"record": "dep", "from_id": from_id, "to_id": to_id})

    seen_links = set()
    for lk in links:
        key = (lk["from_id"], lk["to_id"], lk["relation"])
        if key not in seen_links:
            seen_links.add(key)
            records.append(lk)

    for item_id, authority, ref_key in sorted(ext_refs):
        records.append({
            "record": "external_ref",
            "item_id": item_id,
            "authority": authority,
            "ref_key": ref_key,
        })

    with JSONL_PATH.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(
        f"Wrote {JSONL_PATH}: {len(ITEMS)} items, {len(deps)} deps, "
        f"{len(seen_links)} links, {len(ext_refs)} external_refs, {len(SCOPE['symbols'])} scope symbols "
        f"({len(VERIFY_RESULTS)} verification groups already PASS)"
    )


if __name__ == "__main__":
    main()
