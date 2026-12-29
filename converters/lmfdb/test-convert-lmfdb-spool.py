#!/usr/bin/env python3
"""Regression tests for convert-lmfdb-spool.py covering every defect class uncovered during
the full-corpus LMFDB spool audit.

Run with:
    python3 test-convert-lmfdb-spool.py
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("convert_lmfdb_spool", HERE / "convert-lmfdb-spool.py")
assert SPEC is not None and SPEC.loader is not None
mod = importlib.util.module_from_spec(SPEC)
sys.modules["convert_lmfdb_spool"] = mod
SPEC.loader.exec_module(mod)


class ConvertLmfdbRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.id_map = {
            "mf.siegel.multiplicity.gamma2": "mf.siegel.multiplicity.gamma2",
            "ring.a-field": "ring.a-field",
            "ag.canonical_model": "ag.canonical_model",
            "group": "group",
            "artin.dimension": "artin.dimension",
            "nf.galois_group.data": "nf.galois_group.data",
            "lfunction.rh": "lfunction.rh",
            "lattice.definition": "lattice.definition",
        }
        self.titles = {
            "mf.siegel.multiplicity.gamma2": "Multiplicities",
            "ring.a-field": "A-field",
            "ag.canonical_model": "Canonical model",
            "group": "Group",
            "artin.dimension": "Dimension",
            "nf.galois_group.data": "Galois group data",
            "lfunction.rh": "Riemann hypothesis",
            "lattice.definition": "Integral lattice",
        }

    def test_zero_width_and_bidi_control_chars_stripped(self) -> None:
        raw = "extra\u200bspecial\u2060 groups\u00ad and\u202e text\r\n"
        cleaned = mod.clean_ctrl(raw)
        self.assertEqual(cleaned, "extraspecial groups and text\n")

    def test_jinja_macro_close_with_braced_math_label(self) -> None:
        refs: list[tuple[str, str, str]] = []
        raw = '{{KNOWL("group", "$\\Gamma^{\\mathrm{para}}(d)$")}}'
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, refs)
        self.assertEqual(out, r"[[@self/group|$\Gamma^{\mathrm{para}}(d)$]]")
        self.assertEqual(len(refs), 1)

    def test_wikilink_brackets_rewritten_for_autocrank_markdown(self) -> None:
        refs: list[tuple[str, str, str]] = []
        raw = "Over {{KNOWL('ring.a-field', '$\\Z[1/N,\\zeta_N]$-field')}} and {{KNOWL('mf.siegel.multiplicity.gamma2', 'multiplicities on $\\Gamma[2]$')}}."
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, refs)
        self.assertIn(r"[[@self/ring.a-field|$\Z{\lbrack}1/N,\zeta_N{\rbrack}$-field]]", out)
        self.assertIn(r"[[@self/mf.siegel.multiplicity.gamma2|multiplicities on $\Gamma{\lbrack}2{\rbrack}$]]", out)
        # Ensure zero literal `[` or `]` inside any `[[...]]` body
        import re
        for m in re.finditer(r"\[\[@self/[^\n]+?\]\]", out):
            inner = m.group(0)[2:-2]
            self.assertNotIn("[", inner)
            self.assertNotIn("]", inner)

    def test_html_unclosed_td_tr_and_nested_layout_table(self) -> None:
        refs: list[tuple[str, str, str]] = []
        raw = (
            "<center><table><tr><td valign='top'><table>\n"
            "<tr><th>{{KNOWL('group', 'Group')}}<th>{{KNOWL('artin.dimension', 'Dim')}}</tr>\n"
            "<tr><td>$C_2$<td>1\n"
            "<tr><td>$C_3$<td>1\n"
            "</table></td></tr></table></center>\n"
            "Trailing prose survives."
        )
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, refs)
        self.assertIn("| [[@self/group|Group]] | [[@self/artin.dimension|Dim]] |", out)
        self.assertIn("| $C_2$ | 1 |", out)
        self.assertIn("| $C_3$ | 1 |", out)
        self.assertIn("Trailing prose survives.", out)

    def test_html_li_newline_no_empty_bullet(self) -> None:
        raw = "<ul><li>\n$\\hat h(P) = 0$</li><li>\nSecond item</li></ul>"
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, [])
        self.assertIn("- $\\hat h(P) = 0$", out)
        self.assertIn("- Second item", out)
        self.assertNotIn("- \n", out)

    def test_url_query_params_not_corrupted_by_entity_parser(self) -> None:
        raw = '<b>News</b> {{LINK_EXT("Article", "https://example.org/index.php?option=com&task=view&id=42&storyID=9")}}'
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, [])
        self.assertIn("?option=com&task=view&id=42&storyID=9", out)
        self.assertNotIn("&task;=", out)
        self.assertNotIn("&storyID;=", out)

    def test_defines_preserves_multiple_external_links(self) -> None:
        raw = '{{DEFINES("number field", wikipedia="Algebraic_number_field", mathlib="NumberTheory/NumberField/Basic.html#NumberField")}}'
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, [])
        self.assertIn("mathlib4_docs/Mathlib/NumberTheory/NumberField/Basic.html#NumberField", out)
        self.assertIn("en.wikipedia.org/wiki/Algebraic_number_field", out)

    def test_raw_block_inside_blockquote_has_clean_fence(self) -> None:
        raw = '<blockquote>\n{% raw %}\n... {{ KNOWL("lfunction.rh", "RH") }} ...\n{% endraw %}\n</blockquote>'
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, [])
        self.assertEqual(out.count("```"), 2)
        self.assertNotIn("> ```", out)

    def test_beta_and_summary_conditionals_preserve_prose(self) -> None:
        raw_beta = "Intro.\n{% if BETA %}\nMinkowski reduced form.\n{% endif %}"
        out_beta = mod.convert_knowl_body(raw_beta, self.id_map, self.titles, [])
        self.assertIn("Minkowski reduced form.", out_beta)

        raw_sum = (
            "{% if lattice_summary is defined %}{{ lattice_summary()|safe }}\n"
            "<p>Density of {{ KNOWL('lattice.definition', 'lattice') }}.</p>\n"
            "{% else %}This information can only be displayed with a more recent version of the LMFDB.{% endif %}"
        )
        out_sum = mod.convert_knowl_body(raw_sum, self.id_map, self.titles, [])
        self.assertIn("Density of [[@self/lattice.definition|lattice]].", out_sum)

    def test_katex_fixes(self) -> None:
        # 1. Nested \text{$R$-module}
        out_cartan = mod.convert_knowl_body(r"$A^\times \to \Aut_{\text{$R$-module}}(A)$", self.id_map, self.titles, [])
        self.assertEqual(out_cartan, r"$A^\times \to \Aut_{{R\text{-module}}}(A)$")
        # 2. \mod^*
        self.assertIn(r"\mathbin{\mathrm{mod}}^*", mod.clean_math_span(r"\alpha \equiv 1 \mod^*{\mathfrak{m}}", False))
        # 3. \langel typo
        self.assertEqual(mod.clean_math_span(r"\langel H, -I\rangle", False), r"\langle H, -I\rangle")
        # 4. \overline\mathbb{Q}
        self.assertEqual(mod.clean_math_span(r"\overline\mathbb{Q}", False), r"\overline{\mathbb{Q}}")
        # 5. Unicode minus U+2212
        self.assertEqual(mod.clean_math_span("1\u2212\\gamma_+\\delta_\u2212", False), r"1-\gamma_+\delta_-")
        # 6. Accented word in subscript
        self.assertEqual(mod.clean_math_span("X_{ndép}(11)", False), r"X_{\text{ndép}}(11)")
        # 7. Multiline display math wrapped in gathered
        disp = mod.clean_math_span("a = 1 \\\\\nb = 2 \\\\", True)
        self.assertTrue(disp.startswith(r"\begin{gathered}"))
        self.assertTrue(disp.endswith(r"\end{gathered}"))
        self.assertNotIn(r"2 \\", disp)
        # 8. Numeric Sha entity inside math
        self.assertEqual(mod.clean_math_span(r"\# &#1064;(E/\Q)", False), r"\# \text{Ш}(E/\Q)")
        # 9. Trailing TeX control space `\ ` before newline must not leave a dangling `\`
        self.assertEqual(
            mod.clean_math_span("(g_1,g_2,g_3) = (0),\\qquad\\ \\ \n", True),
            r"(g_1,g_2,g_3) = (0),\qquad\ ~",
        )
        # Double-backslash newline `\\ ` is preserved (not treated as control space)
        disp_nl = mod.clean_math_span("a = 1 \\\\ \nb = 2 \\\\ ", True)
        self.assertEqual(disp_nl, "\\begin{gathered}\na = 1 \\\\ \nb = 2\n\\end{gathered}")

    def test_cite_href_no_double_brackets_and_url_for_all_endpoints(self) -> None:
        raw = 'See \\cite{href{https://oeis.org/A006720}{Somos-4}} and <a href="{{ url_for(\'modcurve.index_Q\') }}">curves</a>.'
        out = mod.convert_knowl_body(raw, self.id_map, self.titles, [])
        self.assertIn("[Somos-4](https://oeis.org/A006720)", out)
        self.assertNotIn("[[Somos-4]", out)
        self.assertIn("https://www.lmfdb.org/ModularCurve/Q/", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
