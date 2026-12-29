"""Unit and regression tests for `scripts/convert-stacks-spool.py`."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parent / "convert-stacks-spool.py"
_SPEC = importlib.util.spec_from_file_location("convert_stacks_spool", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


class ConvertStacksSpoolTests(unittest.TestCase):
    def _conv(self, tex: str, chapter: str = "algebra", tags: dict[str, str] | None = None) -> tuple[str, list[tuple[str, str]]]:
        l2t = tags or {}
        refs: list[tuple[str, str]] = []
        out = mod.tex_to_markdown(tex, chapter, l2t, set(l2t.values()), refs)
        return out, refs

    def test_prose_accents_romannumeral_href_cite_section_escape(self) -> None:
        tex = (
            r"The {\v C}ech complex is {\it fid\`element plat} about 50\% of the time. "
            r"See \cite[$\mathsection 4.1$]{DS18} and \cite[\S 4, Remarques]{Beauville-Laszlo}. "
            r"Conditions (\romannumeral1) and (\romannumeral4) hold; email "
            r"\href{mailto:stacks.project@gmail.com}{stacks.project@gmail.com}."
        )
        out, _ = self._conv(tex)
        self.assertIn("Čech complex", out)
        self.assertIn("*fidèlement plat*", out)
        self.assertIn("50%", out)
        self.assertIn(r"[DS18, $\S 4.1$]", out)
        self.assertIn("[Beauville-Laszlo, § 4, Remarques]", out)
        self.assertIn("(i) and (iv)", out)
        self.assertIn("stacks.project@gmail.com", out)
        self.assertNotIn(r"\href", out)
        self.assertNotIn(r"\cite", out)
        self.assertNotIn(r"\romannumeral", out)
        self.assertNotIn(r"\v C", out)

    def test_math_linebreak_kerning_script_and_etale_typo(self) -> None:
        tex = (
            r"Let $\tau \in \{fpqc, \linebreak[0] fppf, \linebreak[0] \etale\}$, "
            r"$\NL_{A^\wedge/\!_\varphi B^\wedge}^\wedge$, $S_{affine, \'etale}$, "
            r"and $\{\text{schemes } X \text{ \'etale over } S\}$."
        )
        out, _ = self._conv(tex)
        self.assertNotIn(r"\linebreak", out)
        self.assertIn(r"\!{}_\varphi", out)
        self.assertIn(r"S_{affine, \etale}", out)
        self.assertIn(r"\text{ \'etale over }", out)

    def test_display_math_top_level_newline_wrapped_in_gathered(self) -> None:
        tex = "$$\na = b \\\\\n\\geq c.\n$$"
        out, _ = self._conv(tex)
        self.assertIn(r"\begin{gathered}", out)
        self.assertIn(r"\end{gathered}", out)

    def test_eqnarray_normalized_to_two_column_align(self) -> None:
        tex = (
            "\\begin{eqnarray*}\n"
            "w & \\mapsto & h_x(w) \\nonumber \\\\\n"
            "& = & h_y(w)\n"
            "\\end{eqnarray*}"
        )
        out, _ = self._conv(tex)
        self.assertIn(r"\begin{align*}", out)
        self.assertNotIn(r"\nonumber", out)
        self.assertIn(r"w & \mapsto h_x(w)", out)
        self.assertIn(r"& = h_y(w)", out)

    def test_embedded_xymatrix_equalizer_align_and_rectilinear_grid(self) -> None:
        tex_eq = (
            "\\begin{align*}\n"
            "A & = \\text{Equalizer}\\left(\n"
            "\\xymatrix{ X \\ar@<1ex>[r] \\ar@<-1ex>[r] & Y }\n"
            "\\right) \\\\\n"
            "& = B\n"
            "\\end{align*}"
        )
        out_eq, _ = self._conv(tex_eq)
        self.assertNotIn("```xymatrix", out_eq)
        self.assertIn(r"X \rightrightarrows Y", out_eq)
        self.assertIn(r"\begin{align*}", out_eq)
        self.assertIn(r"\left(", out_eq)
        self.assertIn(r"\right)", out_eq)

        tex_grid = (
            "$$\n"
            "\\left\\{\n"
            "\\vcenter{\\xymatrix{\n"
            "X' \\ar[d] & Y' \\ar[d] \\ar[l] \\ar[r] & Y \\ar[d] \\\\\n"
            "U & V \\ar[l] \\ar[r] & S\n"
            "}}\n"
            "\\right\\}\n"
            "$$"
        )
        out_grid, _ = self._conv(tex_grid)
        self.assertNotIn("```xymatrix", out_grid)
        self.assertIn(r"\begin{matrix}", out_grid)
        self.assertIn(r"\leftarrow", out_grid)
        self.assertIn(r"\downarrow", out_grid)

    def test_standalone_left_paren_vcenter_xymatrix_unwrapped(self) -> None:
        tex = "$$\n\\left(\n\\vcenter{\n\\xymatrix{ a & b \\ar[dl] \\\\ c & d }\n}\n\\right).\n$$"
        out, _ = self._conv(tex)
        self.assertIn("```xymatrix", out)
        self.assertNotIn(r"\left(", out)
        self.assertNotIn(r"\right)", out)

    def test_diagram_edge_cases_row_brackets_twocell_hops_turns_and_kern(self) -> None:
        tex = (
            "$$\n\\xymatrix{\n"
            "\\,_V^u\\mathcal{I} \\ar@<1ex>^{f}[r] \\ar'[d][dd] & [n] \\\\\n"
            "[U/R] \\ar[r] & A \\ar `r[d] `d[l] `l[llld] `d[dll] [dll] \\\\\n"
            "[0] \\rrlowertwocell_{F}{t} & & B\n"
            "}\n$$"
        )
        out, _ = self._conv(tex)
        self.assertIn("```xymatrix", out)
        self.assertIn(r"\,{}_V^u\mathcal{I}", out)
        self.assertIn(r"\ar@<1ex>[r]^{f}", out)
        self.assertIn(r"\ar[dd]", out)
        self.assertNotIn(r"\ar'[d]", out)
        self.assertIn("{[U/R]}", out)
        self.assertIn("{[0]}", out)
        self.assertIn(r"\ar@/_1.5pc/[dll]", out)
        self.assertIn(r"\rrlowertwocell _{F}{t}", out)

    def test_stateful_enumerate_setcounter_and_nested_lists(self) -> None:
        tex = (
            "Then\n"
            "\\begin{enumerate}\n"
            "\\setcounter{enumi}{6}\n"
            "\\item First with $x = 1$.\n"
            "\\item Second:\n"
            "\\begin{enumerate}\n"
            "\\item[(\\romannumeral1)] Sub one.\n"
            "\\item[(\\romannumeral2)] Sub two.\n"
            "\\end{enumerate}\n"
            "\\end{enumerate}\n"
        )
        out, _ = self._conv(tex)
        self.assertNotIn(r"\setcounter", out)
        self.assertIn("7. First with $x = 1$.", out)
        self.assertIn("\n\n8. Second:", out)
        self.assertIn("   - (i) Sub one.", out)
        self.assertIn("   - (ii) Sub two.", out)

    def test_parse_chapter_captures_gap_proof_inter_prose_and_multi_proof(self) -> None:
        sample_tex = (
            "\\section{Demo}\n"
            "\\begin{theorem}[Main theorem]\n"
            "\\label{theorem-main}\n"
            "Every $A$ is good.\n"
            "\\end{theorem}\n\n"
            "\\noindent\n"
            "Warning: uses Lemma \\ref{lemma-aux}.\n\n"
            "\\begin{proof}[First proof]\n"
            "First argument.\n"
            "\\end{proof}\n\n"
            "\\begin{proof}[Second proof]\n"
            "Second argument.\n"
            "\\end{proof}\n\n"
            "\\begin{lemma}\n"
            "\\label{lemma-aux}\n"
            "Helper.\n"
            "\\end{lemma}\n"
        )
        l2t = {"demo-theorem-main": "0AAA", "demo-lemma-aux": "0AAB"}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.tex"
            p.write_text(sample_tex, encoding="utf-8")
            items, deps, links, _, _ = mod.parse_chapter(
                p, "demo", "Demo", l2t, set(l2t.values()), include_exercises=False
            )
        self.assertEqual(len(items), 2)
        thm = items[0]
        self.assertEqual(thm["id"], "0AAA")
        self.assertIn("**First proof.** First argument.", thm["proof"])
        self.assertIn("**Second proof.** Second argument.", thm["proof"])
        self.assertIn("Note: Warning: uses [[@self/0AAB|Lemma 0AAB]].", thm["notes"])
        self.assertTrue(any(lk["from_id"] == "0AAA" and lk["to_id"] == "0AAB" and lk["relation"] == "note_ref" for lk in links))

    def test_bibtex_has_no_unescaped_specials(self) -> None:
        bib = mod.build_stacks_bibtex("2026-12-16T19:54:51-05:00")
        self.assertIn("@misc{stacks-project,", bib)
        self.assertIn("year         = {2026}", bib)
        self.assertNotIn("&", bib)
        self.assertNotIn("%", bib)
        self.assertNotIn("@preamble", bib.lower())
        self.assertNotIn("@string", bib.lower())


if __name__ == "__main__":
    unittest.main()
