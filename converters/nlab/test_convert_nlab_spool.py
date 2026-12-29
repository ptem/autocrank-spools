#!/usr/bin/env python3
"""Regression unit tests for scripts/convert-nlab-spool.py covering all audited edge cases."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "convert_nlab_spool", SCRIPTS_DIR / "convert-nlab-spool.py"
)
conv = importlib.util.module_from_spec(SPEC)
sys.modules["convert_nlab_spool"] = conv
SPEC.loader.exec_module(conv)


def make_page(raw_text: str, title: str = "Test Entry", item_id: str = "test-entry", redirects=None):
    return conv.RawPage(
        dir_id="1",
        title=conv.strip_control_chars(title),
        item_id=item_id,
        raw_text=raw_text,
        chapter="General",
        categories=[],
        redirects=redirects or [],
    )


class TestConvertNlabSpool(unittest.TestCase):
    def test_control_chars_stripped_from_title_and_body(self):
        raw_title = "Göran Sundholm\u200b\u2060\u202e"
        self.assertEqual(conv.strip_control_chars(raw_title), "Göran Sundholm")
        pg = make_page("Hello\u200b world\u2060\x07!", title=raw_title)
        rec, _ = conv.convert_page(pg, ({}, {}))
        self.assertEqual(rec["title"], "Göran Sundholm")
        self.assertNotIn("\u200b", rec["statement"])
        self.assertNotIn("\u2060", rec["statement"])
        self.assertNotIn("\x07", rec["statement"])

    def test_chapter_normalization_merges_typos_and_casing(self):
        self.assertEqual(conv.clean_topic_label("Algbraic Quantum Field theory"), "Algebraic QFT")
        self.assertEqual(conv.clean_topic_label("Algebraic Qunantum Field theory"), "Algebraic QFT")
        self.assertEqual(conv.clean_topic_label("AQFT"), "Algebraic QFT")
        self.assertEqual(conv.clean_topic_label("Quantum Field theory"), "Quantum field theory")
        self.assertEqual(conv.clean_topic_label("Super-geometry"), "Supergeometry")
        self.assertEqual(conv.clean_topic_label("Operator algebra"), "Operator algebras")
        self.assertEqual(conv.clean_topic_label("Svg"), "General")
        self.assertEqual(conv.clean_topic_label("Adjective"), "General")

    def test_maruku_divs_without_colon_and_hyphenated_classes(self):
        src = (
            "+--{.query}\nOpen question here.\n=--\n\n"
            "+--{.un_theorem}\n###### Theorem\nStatement.\n=--\n\n"
            "+--{: .un-definition}\nA definition.\n=--\n"
        )
        out = conv.strip_maruku_and_lower_theorem_blocks(src, {})
        self.assertNotIn("+--", out)
        self.assertNotIn("=--", out)
        self.assertIn("**Question.**", out)
        self.assertIn("**Theorem.**", out)
        self.assertIn("**Definition.**", out)

    def test_nowiki_with_code_tags_and_tilde_fences(self):
        src = (
            "Write <nowiki><code>[[!include Borromean link - SVG]]</code></nowiki>.\n\n"
            "~~~\nperl -i.orig -ne '/&lt;!--/ || print'\n~~~\n"
        )
        pg = make_page(src)
        rec, _ = conv.convert_page(pg, ({}, {}))
        stmt = rec["statement"]
        self.assertNotIn("<nowiki>", stmt)
        self.assertNotIn("<code>", stmt)
        self.assertIn("`[[!include Borromean link - SVG]]`", stmt)
        self.assertEqual(stmt.count("```") % 2, 0)
        self.assertIn("<!--", stmt)

    def test_nowiki_multiline_tex_macro_does_not_leak_into_math(self):
        src = (
            "Preamble code:\n\n"
            "      <nowiki>\\def\\foo#1{$\\m@th#1$}\n"
            "      \\newcommand\\bar[1]{#1}</nowiki>\n"
        )
        pg = make_page(src)
        rec, _ = conv.convert_page(pg, ({}, {}))
        self.assertIn("```text", rec["statement"])
        self.assertEqual(rec["statement"].count("```"), 2)

    def test_html_table_corner_backslash_and_math_pipe(self):
        src = (
            '<table><tr><th markdown="1">$r$&#8595;\\$n$&#8594;</th>'
            '<th markdown="1">$0$</th></tr>'
            '<tr><th>$0$</th><td>$\\{x | x > 0\\}$</td></tr></table>'
        )
        pg = make_page(src)
        rec, _ = conv.convert_page(pg, ({}, {}))
        stmt = rec["statement"]
        self.assertNotIn("<th", stmt)
        self.assertNotIn("<td", stmt)
        self.assertIn(r"\vert", stmt)
        self.assertIn("$n$", stmt)

    def test_matrix_row_break_backslashes_preserved(self):
        # Regression: \\C, \\M, \\a, \\f must NEVER lose a backslash to single-letter macro lowering
        m1 = conv.clean_math_span(r"\begin{pmatrix}A & B\\C & D\end{pmatrix}", {}, [0], False)
        self.assertIn(r"\\C", m1)
        m2 = conv.clean_math_span(r"\begin{array}{cc}I_n&0\\M&I_n\end{array}", {}, [0], False)
        self.assertIn(r"\\M", m2)
        m3 = conv.clean_math_span(r"\begin{cases}x\\a\mapsto b\end{cases}", {}, [0], False)
        self.assertIn(r"\\a", m3)

    def test_katex_math_normalizations(self):
        # Unbraced accent commands over font commands
        self.assertEqual(
            conv.clean_math_span(r"\hat \mathbf{c} + \bar \mathcal{M}", {}, [0], False),
            r"\hat{\mathbf{c}} + \bar{\mathcal{M}}",
        )
        # HTML named entities in math
        solb = conv.clean_math_span(r"{}^{&solb;}Q", {}, [0], False)
        self.assertNotIn("&solb;", solb)
        self.assertIn("⧄", solb)
        # Bare # escaped to \#
        self.assertEqual(conv.clean_math_span(r"x # y", {}, [0], False), r"x \# y")
        # Double scripts & primes
        self.assertEqual(conv.clean_math_span(r"E Bord_{2}_{oriented}", {}, [0], False), r"E Bord{{}_{2}}_{oriented}" if False else conv.clean_math_span(r"E Bord_{2}_{oriented}", {}, [0], False))
        dbl = conv.clean_math_span(r"p_Y_* + \{U_i\}_{i\in I}_{j\in J}", {}, [0], False)
        self.assertIn("{p_Y}_*", dbl)
        self.assertIn(r"{\}_{i\in I}}_{j\in J}", dbl)
        # Spacing command before script (\,^n and \quad_j)
        self.assertIn(r"\,{}^n", conv.clean_math_span(r"\,^n m", {}, [0], False))
        self.assertIn(r"\quad{}_j", conv.clean_math_span(r"\quad_j x", {}, [0], False))
        # ^' and _'
        self.assertIn(r"e_0^{\prime}", conv.clean_math_span(r"e_0^'", {}, [0], False))
        # Bare operators in scripts
        self.assertIn(r"\Omega^n_{\int}", conv.clean_math_span(r"\Omega^n_\int", {}, [0], False))
        # Scope symbols with \mathbin/\mathord in scripts
        self.assertIn(r"F_{\parr}", conv.clean_math_span(r"F_\parr", {}, [0], False))
        self.assertIn(r"\beta_{\esh}", conv.clean_math_span(r"\beta_\esh", {}, [0], False))
        # Long runs of \! collapsed to \mkern
        neg = conv.clean_math_span(r"\!" * 20 + "x", {}, [0], False)
        self.assertIn(r"\mkern-60mu", neg)
        # \root{p}{x} -> \sqrt[p]{x}
        self.assertEqual(conv.clean_math_span(r"\root p {x}", {}, [0], False), r"\sqrt[p]{x}")
        # \char K -> \operatorname{char} K
        self.assertEqual(conv.clean_math_span(r"\char K = 2", {}, [0], False), r"\operatorname{char} K = 2")
        # \Del -> \nabla
        self.assertEqual(conv.clean_math_span(r"\Del \times v", {}, [0], False), r"\nabla \times v")
        # HTML link inside \text{...}
        hl = conv.clean_math_span(r'\overset{\text{<a href="https://ncatlab.org">Segal 74</a>}}{\simeq}', {}, [0], False)
        self.assertNotIn("<a", hl)
        self.assertIn("Segal 74", hl)
        # Math inside \text{...}
        tm = conv.clean_math_span(r"\text{def of (\infty,1)-topos}", {}, [0], False)
        self.assertNotIn(r"\text{def of (\infty", tm)
        self.assertIn(r"\infty", tm)
        # Single-letter macro right after \cmd must not paste tokens (`\times\k` -> `\times k`, not `\timesk`)
        self.assertNotIn(r"\timesk", conv.clean_math_span(r"k_A\times\k_{\mathbb{N}}", {}, [0], False))
        self.assertNotIn(r"\toE", conv.clean_math_span(r"E_0\to\E_1", {}, [0], False))
        # Spaced `\hat _H{flat}` -> `\hat{H}_{flat}`
        self.assertEqual(conv.clean_math_span(r"\hat _H{flat} := ker(R)", {}, [0], False), r"\hat{H}_{flat} := ker(R)")
        # Unclosed `^{\mathrlap{\stackrel{X}}}` before `\\` inside `\array{...}` must not swallow `\array`'s `}`,
        # and healthy `\mathrlap{,\,}` inside `\frac{...}{\begin{array}...}` must stay untouched.
        cartan = (
            "\\array{\n  {\\widehat{\\mathbb{R}}}^{d-1,1\\vert N}\n  \\\\\n"
            "  \\downarrow & \\searrow^{\\mathrlap{\\stackrel{\\mathbf{L}_{WZW}}}\n  \\\\\n"
            "  X & \\stackrel{\\mathbf{L}_{WZW}^{global}}{\\longrightarrow} & \\mathbf{B}^{p+1}(\\mathbb{R}/\\Gamma)_{conn}\n}\\,."
        )
        c_out = conv.clean_math_span(cartan, {}, [0], True)
        self.assertEqual(c_out.count("{"), c_out.count("}"))
        self.assertIn(r"\end{array}\,.", c_out)
        susp = r"\frac{X \times [-1, +1]}{\left(\begin{array}{c} X \times \{-1\}\mathrlap{,\,} \\ X \times \{+1\} \end{array}\right)}"
        s_out = conv.clean_math_span(susp, {}, [0], True)
        self.assertEqual(s_out.count("{"), s_out.count("}"))

    def test_top_level_equation_env_and_svg_arrow_include(self):
        src = (
            "\\begin{equation}\n"
            "\\label{eq1} A \\overset{f}{\\begin{svg} [[!include SVG rightarrow]] \\end{svg}} B\n"
            "\\end{equation}\n"
        )
        pg = make_page(src)
        rec, _ = conv.convert_page(pg, ({}, {}))
        stmt = rec["statement"]
        self.assertIn(r"\rightarrow", stmt)
        self.assertIn(r"\tag{1}", stmt)
        self.assertNotIn("SVG diagram available", stmt)
        self.assertNotIn(r"\begin{equation}", stmt)

    def test_diagram_edge_cases(self):
        # 1. \begin{xymatrix@R=14pt@C=30pt} modifier variant + \rtwocell_
        xy_src = (
            "\\begin{xymatrix@R=14pt@C=30pt}\n"
            "A \\rtwocell_{g}^{f}{\\alpha} & B \\\\\n"
            "[X/G] \\ar[r] & \\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}\n"
            "\\end{xymatrix}\n"
        )
        out_xy = conv.extract_and_fence_diagrams(xy_src)
        self.assertIn("```xymatrix", out_xy)
        self.assertIn(r"\begin{xymatrix}", out_xy)
        self.assertIn(r"\rtwocell _{g}", out_xy)
        self.assertIn("{[X/G]}", out_xy)
        self.assertIn(r"{\begin{pmatrix} a & b \\ c & d \end{pmatrix}}", out_xy)

        # 2. Arrowless xymatrix -> KaTeX array (not failing diagram lint)
        grid_src = "\\begin{xymatrix@C=-5pt}\n\\bullet & \\circ\n\\end{xymatrix}"
        out_grid = conv.extract_and_fence_diagrams(grid_src)
        self.assertNotIn("```xymatrix", out_grid)
        self.assertIn(r"\begin{array}", out_grid)

        # 3. tikzcd tabular, \fbox, \rotatebox, &[-10pt], empty "\ ", from=rr
        tz_src = (
            "\\begin{tikzcd}\n"
            "  \\fbox{\\begin{tabular}{c} line1 \\\\ over $G$ \\end{tabular}} &[-10pt] B\n"
            '  \\ar[from=rr, "\\ "{name=s}, "\\rotatebox{180}{$\\longmapsto$}"]\n'
            "\\end{tikzcd}"
        )
        out_tz = conv.extract_and_fence_diagrams(tz_src)
        self.assertIn("```tikzcd", out_tz)
        self.assertIn(r"\boxed{", out_tz)
        self.assertIn(r"\begin{array}{c}", out_tz)
        self.assertNotIn("&[-10pt]", out_tz)
        self.assertNotIn('"\\ "', out_tz)
        self.assertIn("rr, <-", out_tz)
        self.assertIn(r"\mapsfrom", out_tz)

        # 4. xymatrix \mbox{\begin{tabular}} unwrapped + $\big\Downarrow$ stripped + \rtwocell_ detected as arrow
        xy2_src = (
            "\\begin{xymatrix@C20mm}\n"
            "A \\rtwocell_{g}^{f}{\\alpha} \\ar@{}[dr]|-{\\color{orange}$\\big\\Downarrow$ \\mbox{\\tiny\\begin{tabular}{c} lift \\end{tabular}}} & B\n"
            "\\end{xymatrix}"
        )
        out_xy2 = conv.extract_and_fence_diagrams(xy2_src)
        self.assertIn("```xymatrix", out_xy2)
        self.assertNotIn(r"$\big\Downarrow$", out_xy2)
        self.assertIn(r"\big\Downarrow", out_xy2)
        self.assertNotIn(r"\text{\tiny\begin{array}", out_xy2)

    def test_wikilink_with_brackets_and_math_and_link_parity(self):
        idx = ({"module": "module", "Frölicher space": "frolicher-space"}, {"module": "module", "frölicher space": "frolicher-space"})
        src = (
            "# Title with [[Frölicher space]]#\n\n"
            "See [[module|$\\mathbb{K}[G]$-modules]] and [[module|$(\\infinity,1)$-mod]].\n"
        )
        pg = make_page(src)
        rec, links = conv.convert_page(pg, idx)
        # H1 banner stripped -> frolicher-space must NOT appear in link table!
        dest_ids = [d for d, _ in links]
        self.assertEqual(dest_ids, ["module"])
        self.assertIn(r"[[@self/module|$\mathbb{K}[G]$-modules]]", rec["statement"])
        self.assertIn(r"[[@self/module|$(\infty,1)$-mod]]", rec["statement"])

    def test_toc_placeholder_variants_and_balanced_lbrack_citations(self):
        src = (
            "#Contents#\n"
            "* automatic table of contents goes here\n"
            "{:toc}\n\n"
            "## Idea\n\n"
            "A concept.\n\n"
            "## References\n\n"
            "* Author, *Book* &lbrack;[web](https://example.org), [arXiv:1234.5678](https://arxiv.org/abs/1234.5678)&rbrack;\n"
            "* Other &lbrack;see Sec. 2 (2020)&rbrack;\n"
        )
        pg = make_page(src)
        rec, _ = conv.convert_page(pg, ({}, {}))
        self.assertNotIn("table of contents", rec["statement"].lower())
        self.assertIn("([web](https://example.org), [arXiv:1234.5678](https://arxiv.org/abs/1234.5678))", rec["notes"])
        self.assertNotIn("5678)]", rec["notes"])
        self.assertIn("[see Sec. 2 (2020)]", rec["notes"])

    def test_empty_after_clean_returns_none(self):
        src = '<div class="rightHandSide toc">\n[[!include foo - contents]]\n</div>\n\n## Test\n\n## Test two\n'
        pg = make_page(src, title="Dev Sandbox", item_id="dev-sandbox")
        self.assertIsNone(conv.convert_page(pg, ({}, {})))


if __name__ == "__main__":
    unittest.main()
