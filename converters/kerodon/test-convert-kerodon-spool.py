#!/usr/bin/env python3
"""Regression unit tests for convert-kerodon-spool.py covering every real edge case found
during the full-corpus Kerodon audit.

Usage:
    python3 test-convert-kerodon-spool.py
"""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("convert_kerodon_spool", HERE / "convert-kerodon-spool.py")
MOD = importlib.util.module_from_spec(SPEC)
sys.modules["convert_kerodon_spool"] = MOD
SPEC.loader.exec_module(MOD)


class TestKerodonConverterRegressions(unittest.TestCase):
    def test_coalesce_lt_space_preserves_math_spacing(self) -> None:
        html_src = "<p>for $m < n$ and surjective on $n$-simplices and $\\sigma $ here.</p>"
        root = MOD.parse_html(html_src)
        ctx = MOD.RenderContext("054M", {}, {}, {})
        md = MOD._polish_markdown(MOD._render_children(root, ctx))
        self.assertIn("$m < n$ and surjective on $n$-simplices and $\\sigma$ here.", md)

    def test_math_lt_letter_subscripts_not_eaten_as_html_tags(self) -> None:
        html_src = r"<p>inclusion $A_{<b} \hookrightarrow B_{<b}$ and $Q_{<q}$.</p>"
        root = MOD.parse_html(html_src)
        ctx = MOD.RenderContext("04LC", {}, {}, {})
        md = MOD._polish_markdown(MOD._render_children(root, ctx))
        self.assertIn(r"$A_{<b} \hookrightarrow B_{<b}$", md)
        self.assertIn(r"$Q_{<q}$", md)

    def test_raise_primitive_lowered_cleanly_without_nested_dollars(self) -> None:
        m = MOD.normalize_math_tex(r"\operatorname{\raise {0.1ex}{\square }}^{n-1}")
        self.assertNotIn(r"\raise", m)
        self.assertNotIn("$", m)
        self.assertEqual(m, r"\operatorname{\square}^{n-1}")
        d = MOD.normalize_xymatrix(r"\xymatrix{ \operatorname{\raise {0.1ex}{\square }}^n \ar[r] & X }")
        self.assertNotIn(r"\raise", d)
        self.assertNotIn("$", d)
        self.assertIn(r"\operatorname{\square}^n", d)

    def test_left_subscripts_after_spacing_or_colon_guarded(self) -> None:
        m1 = MOD.normalize_math_tex(r"A \quad _{f}\operatorname{Hom}(X,Y)")
        self.assertIn(r"\quad {}_{f}\operatorname{Hom}", m1)
        m2 = MOD.normalize_math_tex(r"\theta : _{f}\operatorname{Hom}(X,Y)")
        self.assertIn(r": {}_{f}\operatorname{Hom}", m2)

    def test_gathered_equation_around_xymatrix_unwrapped_cleanly(self) -> None:
        raw = (
            r"\begin{equation}\begin{gathered}\label{eq:x}"
            r"\xymatrix@R =50pt@C=50pt{ A \ar [r] & B }"
            r"\end{gathered}\end{equation}"
        )
        md = MOD.format_display_math_block(raw, eq_label="4.17")
        self.assertNotIn(r"\begin{gathered}", md)
        self.assertNotIn(r"\end{gathered}", md)
        self.assertIn("*(4.17)*", md)
        self.assertIn("```xymatrix\n\\xymatrix@R=50pt@C=50pt{ A \\ar[r] & B }\n```", md)

    def test_xymatrix_row_initial_brackets_and_blank_lines(self) -> None:
        d1 = MOD.normalize_xymatrix(r"\xymatrix@R =50pt{ [n-2] \ar [d] \\[n-1] \ar [r] & [n] }")
        self.assertIn(r"\\ {[n-1]}", d1)
        d2 = MOD.normalize_xymatrix(r"\xymatrix{ A \ar[d] \\ \empty [0,1] \ar[r] & B }")
        self.assertIn(r"\\ {[0,1]}", d2)
        d3 = MOD.normalize_xymatrix("\\xymatrix{ A \\ar[d] \\\\ {\\begin{Bmatrix}\n\nX\n\n\\end{Bmatrix}} }")
        self.assertNotIn("\n\n", d3)

    def test_xymatrix_at1_display_and_inline_adjunction(self) -> None:
        disp = MOD.format_display_math_block(
            r"\[ \xymatrix@1{ \operatorname{Set_{\Delta }} \ar@ <.4ex>[r]^-{F} & \operatorname{Top} \ar@ <.4ex>[l]^-{G} } \]"
        )
        self.assertIn("```xymatrix\n\\xymatrix{", disp)
        self.assertNotIn("@1{", disp)

        inline = MOD.process_inline_text(
            r"pair of adjoint functors $\xymatrix@1{\operatorname{\mathcal{C}} \ar@ <.4ex>[r]^-{F} & \operatorname{\mathcal{D}} \ar@ <.4ex>[l]^-{G}}$, so that"
        )
        self.assertIn(r"\underset{G}{\overset{F}{\rightleftarrows}}", inline)
        self.assertIn("$, so that", inline)
        self.assertNotIn("```", inline)

    def test_nested_font_macro_flattening_in_titles(self) -> None:
        self.assertEqual(MOD.clean_heading_text(r"The $\infty $-Category $\operatorname{\mathcal{QC}}$"), "The ∞-Category QC")
        self.assertEqual(MOD.clean_heading_text(r"$\operatorname{\pmb{\mathcal{QC}}}$-Valued"), "QC-Valued")

    def test_custom_li_data_marker_preserved(self) -> None:
        html_src = '<ul><li class="custom-item" data-marker="(1)"><p>First.</p></li><li class="custom-item" data-marker="(2)"><p>Second.</p></li></ul>'
        root = MOD.parse_html(html_src)
        ctx = MOD.RenderContext("024K", {}, {}, {})
        md = MOD._polish_markdown(MOD._render_children(root, ctx))
        self.assertIn("- **(1)** First.", md)
        self.assertIn("- **(2)** Second.", md)

    def test_nested_unclosed_articles_and_subsection_scope_and_preceding_context(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td)
            (cache / "pages").mkdir()
            (cache / "meta.json").write_text(json.dumps({"version": "2026-06-25", "pdf_last_modified": "2026-06-25T09:34:43Z"}))
            # Page 1: subsection with explicit standing setup + named item + preceding-context item
            (cache / "pages" / "00W3.html").write_text(
                """<html><body>
                <ul id="crumbs">
                  <li>Chapter <a href="/tag/00SY" data-tag="00SY">3</a>: Kan Complexes</li>
                  <li>Section <a href="/tag/00V2" data-tag="00V2">3.2</a>: Homotopy Groups</li>
                  <li class="active">Subsection <a href="/tag/00W3" data-tag="00W3">3.2.3</a>: Group Structure</li>
                </ul>
                <div class="html" id="tag">
                  <h3 id="sub:grp" class="tex-subsection"><span data-tag="00W3">3.2.3</span> Group Structure</h3>
                  <p>Let $(X,x)$ be a pointed Kan complex and let $n \\geq 2$ be an integer, which we regard as fixed throughout this section.</p>
                  <p><article class="env-construction" id="00TZ">
                    <p><a class="environment-identifier" href="/tag/00TZ">Construction <span data-tag="00TZ">3.2.3.1</span> <span class="named">(Spaces)</span>.</a> Define $S$.</p>
                  </article></p>
                  <p>Given $S_k^{\\mathrm{nd}}$, attach $k$-simplices to $\\operatorname{sk}_{k-1}(S)$.</p>
                  <p><article class="env-proposition" id="001B">
                    <p><a class="environment-identifier" href="/tag/001B">Proposition <span data-tag="001B">3.2.3.2</span>.</a> The construction outlined above is a pushout.</p>
                  </article></p>
                </div></body></html>""",
                encoding="utf-8",
            )
            # Page 2: retired page with nested unclosed article (like 04M1 -> 02Q9 in 00ME)
            (cache / "pages" / "00ME.html").write_text(
                """<html><body>
                <ul id="crumbs">
                  <li>Chapter <a href="/tag/00FN" data-tag="00FN">11</a>: Retired Tags</li>
                  <li class="active">Section <a href="/tag/00ME" data-tag="00ME">11.6</a>: Reclassified Tags</li>
                </ul>
                <div class="html" id="tag">
                  <h2 id="sec:reclass" class="tex-section"><span data-tag="00ME">11.6</span> Reclassified Tags</h2>
                  <p><article class="env-variant" id="04M1">
                    <p><a class="environment-identifier" href="/tag/04M1">Variant <span data-tag="04M1">11.6.0.82</span>.</a> See <a href="/tag/00TZ" data-tag="00TZ">3.2.3.1</a>.</p>
                    <p><article class="env-proposition" id="02Q9">
                      <p><a class="environment-identifier" href="/tag/02Q9">Proposition <span data-tag="02Q9">11.6.0.83</span>.</a> See <a href="/tag/001B" data-tag="001B">3.2.3.2</a>.</p>
                    </article></p>
                  </article></p>
                </div></body></html>""",
                encoding="utf-8",
            )

            buf = io.StringIO()
            MOD.convert(cache, include_exercises=True, out_stream=buf)
            recs = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
            scopes = {r["scope_id"]: r for r in recs if r["record"] == "scope"}
            items = {r["id"]: r for r in recs if r["record"] == "item"}
            retired = {r["old_id"]: r for r in recs if r["record"] == "retired"}

            # Dedicated subsection scope emitted and bound
            self.assertIn("sub-00W3", scopes)
            self.assertIn("pointed Kan complex", scopes["sub-00W3"]["standing_assumptions"])
            self.assertEqual(items["00TZ"]["scope_id"], "sub-00W3")
            self.assertEqual(items["001B"]["scope_id"], "sub-00W3")

            # Consistent named title keeps number
            self.assertEqual(items["00TZ"]["title"], "Spaces (Construction 3.2.3.1)")

            # Preceding unboxed paragraph attached to 001B notes
            self.assertIn("Context (preceding paragraph):", items["001B"]["notes"])
            self.assertIn("S_k^{\\mathrm{nd}}", items["001B"]["notes"])

            # Both nested retired articles recovered cleanly without leaking sibling text
            self.assertIn("04M1", retired)
            self.assertIn("02Q9", retired)
            self.assertEqual(retired["04M1"]["targets"], ["00TZ"])
            self.assertEqual(retired["02Q9"]["targets"], ["001B"])
            self.assertNotIn("11.6.0.83", retired["04M1"]["note"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
