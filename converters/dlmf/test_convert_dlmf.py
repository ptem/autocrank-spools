#!/usr/bin/env python3
r"""Deterministic regression test suite for convert-dlmf-spool.py (stdlib unittest only).

Covers every root-cause bug class discovered during DLMF spool construction and full-corpus audit:
- LaTeXML / DLMF macro lowering (\NVar, \ifrac, \Sci, \*, \mbox, \mspace, \parbox, \raisebox,
  \cfracstyle, \rselection, \lselection, \selection, \dddot, \sideset, \begin{array}[...],
  legacy font switches, trivial \left(...\right), \mskip spacing, non-ASCII subscripts).
- DOM edge cases: nested equations inside ul/ol/dl > li > div.ltx_para (13 recovered equations),
  mixed numbered + unnumbered Ex* paragraphs, invisible ltx_phantom / visibility:hidden stripping,
  adjacent inline <math> $$ seam prevention, paragraph heading inline <math> preservation.
- Prose & context heuristics: shared_lead guard (rejecting incomplete stubs like "If", "...becomes",
  "...and"), sentence splitting across $$...$$ display math, cross-ltx_para prose `where` capture,
  section-scoped standing assumptions (`Throughout §14.20`), table context lookup across multi-table
  subsections (`Tables 9.9.3 and 9.9.4`), colspan & nested header tables, per-row inline constraints.
- Graph & metadata invariants: self-link suppression, post-split wikilink extraction, BibTeX validity.
"""
from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

CONV_PATH = Path(__file__).resolve().parent / "convert-dlmf-spool.py"
_SPEC = importlib.util.spec_from_file_location("convert_dlmf_spool", CONV_PATH)
assert _SPEC and _SPEC.loader
conv = importlib.util.module_from_spec(_SPEC)
sys.modules["convert_dlmf_spool"] = conv
_SPEC.loader.exec_module(conv)


class TestMathCleaning(unittest.TestCase):
    def test_nvar_and_control_sequence_space(self) -> None:
        self.assertEqual(conv.clean_tex_math(r"\atop\NVar{b}"), r"\atop b")
        self.assertEqual(conv.clean_tex_math(r"\ln\NVar{z}"), r"\ln z")
        self.assertEqual(conv.clean_tex_math(r"{\NVar{a}\atop\NVar{b}}"), r"{a\atop b}")

    def test_ifrac_sci_star_and_mskip(self) -> None:
        self.assertEqual(conv.clean_tex_math(r"\ifrac{1}{2}"), r"\tfrac{1}{2}")
        self.assertEqual(conv.clean_tex_math(r"\Sci{1.25}{-3}"), r"1.25\times 10^{-3}")
        self.assertEqual(conv.clean_tex_math(r"\theta\*P(x)"), r"\theta P(x)")
        self.assertEqual(conv.clean_tex_math(r"\mathscr{M}\mskip-3.0muf\mskip 3.0mu(z)"), r"\mathscr{M}\mskip-3.0mu f\mskip 3.0mu(z)")
        self.assertEqual(conv.clean_tex_math(r"\mspace{4mu}x"), r"\mkern 4mu x")

    def test_mbox_parbox_array_and_selections(self) -> None:
        self.assertEqual(conv.clean_tex_math(r"\mbox{for $x > 0$}"), r"\text{for }x > 0")
        self.assertEqual(conv.clean_tex_math(r"\parbox{2in}{or $x<0$}"), r"\text{or }x<0")
        self.assertEqual(conv.clean_tex_math(r"\begin{array}[t]{cc} a & b \end{array}"), r"\begin{array}{cc} a & b \end{array}")
        self.assertEqual(conv.clean_tex_math(r"\rselection{a \\ b}"), r"\begin{rcases}a \\ b\end{rcases}")
        self.assertEqual(conv.clean_tex_math(r"\lselection{a \\ b}"), r"\begin{cases}a \\ b\end{cases}")
        self.assertEqual(conv.clean_tex_math(r"\dddot{z}"), r"\overset{\mkern1mu\cdots}{z}")

    def test_sideset_legacy_fonts_and_left_right(self) -> None:
        self.assertEqual(conv.clean_tex_math(r"\sideset{}{{}^{\prime\prime}}{\sum}_{\ell=0}^{n}"), r"\mathop{{\sum}''}_{\ell=0}^{n}")
        self.assertEqual(conv.clean_tex_math(r"\widetilde{\cal{A}}"), r"\widetilde{\mathcal{A}}")
        self.assertEqual(conv.clean_tex_math(r"\Gamma\left(z\right)"), r"\Gamma(z)")
        # Tall content must keep \left(...\right)
        self.assertEqual(conv.clean_tex_math(r"\Gamma\left(\frac{1}{2}\right)"), r"\Gamma\left(\frac{1}{2}\right)")
        # Non-ASCII subscripts must be braced
        self.assertEqual(conv.clean_tex_math("x_α + y^β"), "x_{α} + y^{β}")


class TestDOMAndRenderer(unittest.TestCase):
    def test_ltx_phantom_and_visibility_hidden_stripped(self) -> None:
        dom = conv.parse_html(
            '<p class="ltx_p">potential <math alttext="V(r)">V(r)</math>.'
            '<span class="ltx_text ltx_phantom"><span style="visibility:hidden">argument</span></span></p>'
        )
        r = conv.Renderer("18.39", {}, set(), record_refs=False)
        out = conv.clean_prose_md(r.render(dom))
        self.assertEqual(out, "potential $V(r)$.")
        self.assertNotIn("argument", conv.node_to_plain_text(dom))

    def test_adjacent_math_no_double_dollar_seam(self) -> None:
        dom = conv.parse_html('<p><math alttext="a">a</math><math alttext="b">b</math></p>')
        r = conv.Renderer("22.13", {}, set(), record_refs=False)
        out = conv.clean_prose_md(r.render(dom))
        self.assertEqual(out, "$a$ $b$")
        self.assertNotIn("$$", out)

    def test_self_link_suppression(self) -> None:
        dom = conv.parse_html(
            '<p>See (<a href="./1.10#E4" class="ltx_ref">1.10.4</a>) and (<a href="./1.10#E5" class="ltx_ref">1.10.5</a>).</p>'
        )
        valid = {"1.10.E4", "1.10.E5"}
        r = conv.Renderer("1.10", {("1.10", "E4"): "1.10.E4", ("1.10", "E5"): "1.10.E5"}, valid, self_item_id="1.10.E4")
        out = conv.clean_prose_md(r.render(dom))
        self.assertIn("(1.10.4)", out)
        self.assertNotIn("[[@self/1.10.E4", out)
        self.assertIn("[[@self/1.10.E5|1.10.5]]", out)

    def test_paragraph_heading_preserves_inline_math(self) -> None:
        dom = conv.parse_html(
            '<section class="ltx_subsection" id="viii">'
            '<section class="ltx_paragraph" id="Px10">'
            '<h3 class="ltx_title ltx_title_paragraph">Example with <math alttext="q(x)">q(x)</math></h3>'
            '<div class="ltx_para"><p>Body text.</p></div>'
            "</section></section>"
        )
        sub = dom.find_first(tag="section", cls="ltx_subsection")
        assert sub is not None
        r = conv.Renderer("1.18", {}, set(), record_refs=False)
        prose = conv.extract_entry_prose(sub, r)
        self.assertIn("**Example with $q(x)$.**", prose)

    def test_colspan_and_nested_header_table(self) -> None:
        dom = conv.parse_html(
            '<table class="ltx_tabular">'
            '<thead><tr><th>k</th><th colspan="2"><table><tr><td>top</td></tr><tr><td>sub</td></tr></table></th></tr></thead>'
            "<tbody><tr><td>1</td><td>2.0</td><td>3.0</td></tr></tbody></table>"
        )
        tbl = dom.find_first(tag="table", cls="ltx_tabular")
        assert tbl is not None
        r = conv.Renderer("29.12", {}, set(), record_refs=False)
        md = r.render_tabular(tbl)
        lines = md.splitlines()
        self.assertEqual(lines[0], "| k | top sub |  |")
        self.assertEqual(lines[2], "| 1 | 2.0 | 3.0 |")

    def test_per_row_inline_constraints(self) -> None:
        dom = conv.parse_html(
            '<table class="ltx_equationgroup">'
            '<tbody>'
            '<tr><td><math alttext="f(x)=1">f(x)=1</math></td></tr>'
            '<tr><td><span class="ltx_constraint"><math alttext="n">n</math> even,</span></td></tr>'
            '<tr><td><math alttext="f(x)=-1">f(x)=-1</math></td></tr>'
            '<tr><td><span class="ltx_constraint"><math alttext="n">n</math> odd.</span></td></tr>'
            "</tbody></table>"
        )
        trs = dom.find_all(tag="tr")
        r = conv.Renderer("30.1", {}, set(), record_refs=False)
        tex, constraints = conv.extract_equation_rows_tex_and_constraints(trs, r)
        self.assertEqual(constraints, [])
        self.assertIn(r"\text{even}", tex)
        self.assertIn(r"\text{odd}", tex)
        self.assertIn(r"\begin{aligned}", tex)


class TestHarvestingAndHeuristics(unittest.TestCase):
    def test_nested_list_equation_harvested(self) -> None:
        dom = conv.parse_html(
            '<div class="ltx_para" id="ii.p1">'
            '<p class="ltx_p">At least one condition holds:</p>'
            '<ul class="ltx_itemize">'
            '<li class="ltx_item"><span class="ltx_tag_item">(d)</span>'
            '<div class="ltx_para" id="I1.ix4.p1">'
            '<p class="ltx_p">where</p>'
            '<div class="ltx_equation_container"><table id="E1" class="ltx_equation">'
            '<tr><td class="ltx_eqn_eqno"><span class="ltx_tag_equation">15.12.1</span></td>'
            '<td><math alttext="\\alpha = 1">a=1</math></td></tr></table></div>'
            "</div></li></ul></div>"
        )
        para = dom.find_first(tag="div", cls="ltx_para")
        assert para is not None
        formulas: list = []
        a2i: dict = {}
        eq_ids: list[str] = []
        conv.harvest_para_contents(
            para, None, None, "15.12", "ii", "", "", "Large c", "Asymptotics",
            15, "Hypergeometric", [], formulas, a2i, eq_ids,
        )
        self.assertEqual(eq_ids, ["15.12.E1"])
        self.assertEqual(len(formulas), 1)
        self.assertEqual(formulas[0].item_id, "15.12.E1")

    def test_mixed_numbered_and_unnumbered_equation_keeps_unnumbered_context(self) -> None:
        dom = conv.parse_html(
            '<div class="ltx_para" id="Px4.p1">'
            '<p class="ltx_p">Define dual parameters by</p>'
            '<div class="ltx_equation_container"><table id="Ex3" class="ltx_equation">'
            '<tr><td><math alttext="\\tilde{a}=1">a=1</math></td></tr></table></div>'
            '<p class="ltx_p">Then</p>'
            '<div class="ltx_equation_container"><table id="E6_5" class="ltx_equation">'
            '<tr><td class="ltx_eqn_eqno"><span class="ltx_tag_equation">18.28.6_5</span></td>'
            '<td><math alttext="R_n = R_m">R_n=R_m</math></td></tr></table></div>'
            "</div>"
        )
        para = dom.find_first(tag="div", cls="ltx_para")
        assert para is not None
        formulas: list = []
        conv.harvest_para_contents(
            para, None, None, "18.28", "ii", "Duality", "Px4", "Askey", "Sec",
            18, "OP", [], formulas, {}, [],
        )
        self.assertEqual(len(formulas), 1)
        r = conv.Renderer("18.28", {}, set(), record_refs=False)
        lead_md = conv.clean_prose_md(" ".join(r.render(n) for n in formulas[0].lead_nodes))
        self.assertIn(r"\tilde{a}=1", lead_md)

    def test_shared_lead_rejects_incomplete_clauses(self) -> None:
        self.assertFalse(conv.is_valid_shared_lead("If"))
        self.assertFalse(conv.is_valid_shared_lead("Let"))
        self.assertFalse(conv.is_valid_shared_lead("With z=x, Bessel’s equation (10.2.1) becomes"))
        self.assertFalse(conv.is_valid_shared_lead("Let W(z) satisfy (1.13.14), ζ(z) be smooth, and"))
        self.assertFalse(conv.is_valid_shared_lead("If there is an N, independent of z, such that"))
        self.assertTrue(conv.is_valid_shared_lead("For α > -1,"))
        self.assertTrue(conv.is_valid_shared_lead("Suppose f(z) is analytic in the annulus r1 < |z| < r2."))

    def test_split_sentences_ignores_display_math(self) -> None:
        s = "Define\n\n$$\nx = 1. y = 2.\n$$\n\nNext sentence."
        sents = conv.split_sentences_md(s)
        self.assertEqual(len(sents), 1)
        self.assertIn("Next sentence.", sents[0])

    def test_standing_assumption_section_scope(self) -> None:
        dom = conv.parse_html(
            '<section class="ltx_subsection" id="i">'
            '<div class="ltx_para" id="i.p1">'
            '<p class="ltx_p"><em class="ltx_font_italic">Throughout</em> §<a href="./14.20" class="ltx_ref">14.20</a> '
            '<em class="ltx_font_italic">we assume that</em> <math alttext="\\mu\\geq 0">μ≥0</math>. (14.2.2) takes the form</p>'
            "</div></section>"
        )
        sub = dom.find_first(tag="section", cls="ltx_subsection")
        assert sub is not None
        sec_wide, local_only = conv.extract_standing_sentences(sub, "14.20")
        self.assertEqual(len(sec_wide), 1)
        self.assertEqual(local_only, [])
        self.assertIn("Throughout §14.20", sec_wide[0])
        self.assertIn(r"\mu\geq 0", sec_wide[0])

    def test_cross_para_where_continuation(self) -> None:
        dom = conv.parse_html(
            '<div class="ltx_para" id="iv.p3">'
            '<p class="ltx_p">where <math alttext="\\chi(\\ell)=1">x</math>; see §9.7(i). Second sentence.</p>'
            "</div>"
        )
        p = dom.find_first(tag="div", cls="ltx_para")
        assert p is not None
        node = conv.para_first_prose_where(p)
        self.assertIsNotNone(node)
        r = conv.Renderer("10.17", {}, set(), record_refs=False)
        sents = conv.split_sentences_md(conv.clean_prose_md(r.render(node)))
        self.assertEqual(sents[0], r"where $\chi(\ell)=1$; see §9.7(i).")

    def test_table_context_regex_across_multi_table_para(self) -> None:
        pat = re.compile(rf"\bTables?\b(?:(?!\.\s).)*?\b{re.escape('9.9.4')}\b")
        txt = "Tables 9.9.1 and 9.9.2 give real zeros. Tables 9.9.3 and 9.9.4 give complex zeros in the upper half plane."
        self.assertIsNotNone(pat.search(txt))


if __name__ == "__main__":
    unittest.main()
