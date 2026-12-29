#!/usr/bin/env python3
"""Unit & regression tests for convert-symmetricfunctions-spool.py covering every
edge case surfaced during the full-corpus audit.
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

MOD_PATH = Path(__file__).resolve().parent / "convert-symmetricfunctions-spool.py"
spec = importlib.util.spec_from_file_location("conv", MOD_PATH)
assert spec and spec.loader
conv = importlib.util.module_from_spec(spec)
sys.modules["conv"] = conv
spec.loader.exec_module(conv)


def make_ctx(item_id: str = "cur", labels: dict | None = None, poly_map: dict | None = None):
    return conv.ConvertCtx(
        page_stem="test",
        item_id=item_id,
        label_to_item=labels or {},
        poly_map=poly_map or {},
        bib_entries={},
    )


class ConverterRegressionTests(unittest.TestCase):
    def test_weyl_lie_groups_text_with_nested_math_in_booktabs_array(self):
        ctx = make_ctx()
        src = (
            "\\begin{array}{lll}\n"
            "\\toprule\n"
            "\\text{Reflection group $W$} & \\text{Degrees} & \\text{Order} \\\\\n"
            "\\midrule\n"
            "A_{n-1} & 2,3,\\dotsc,n & n! \\\\\n"
            "\\bottomrule\n"
            "\\end{array}\n"
        )
        md = conv.finalize_markdown(src, ctx)
        self.assertIn("| Reflection group $W$ | Degrees | Order |", md)
        self.assertNotIn(r"\text{Reflection group$", md)

    def test_pipe_in_table_math_preserves_single_vs_double_bar(self):
        self.assertEqual(
            conv.escape_md_table_cell(r"$1|2|3$"),
            r"$1\vert 2\vert 3$",
        )
        self.assertEqual(
            conv.escape_md_table_cell(r"$s_{(\mu|\lambda)}$"),
            r"$s_{(\mu\vert \lambda)}$",
        )
        self.assertEqual(
            conv.escape_md_table_cell(r"$\|x\| + |y|$"),
            r"$\Vert x\Vert  + \vert y\vert $",
        )
        self.assertEqual(
            conv.escape_md_table_cell(r"foo | [[@self/bar]]"),
            r"foo \| [[@self/bar]]",
        )

    def test_iddots_kern_mu_normalized_to_mkern(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "assets").mkdir()
            (root / "assets" / "tex-init.js").write_text(
                'window.KATEX_MACROS = {"\\\\iddots": "{\\\\mathinner{\\\\kern{1.2mu}\\\\raisebox{2mu}{.}'
                '\\\\kern{3mu}\\\\raisebox{7.4mu}{.}}}"};\n',
                encoding="utf-8",
            )
            syms = conv.load_tex_init_symbols(root)
            self.assertEqual(len(syms), 1)
            self.assertNotIn(r"\kern{", syms[0]["tex"])
            self.assertIn(r"\mkern1.2mu", syms[0]["tex"])
            self.assertIn(r"\mkern3mu", syms[0]["tex"])

    def test_case_insensitive_id_uniqueness(self):
        used: set[str] = set()
        used_lower: set[str] = set()
        id1 = conv.make_valid_id("LLT", used, used_lower)
        id2 = conv.make_valid_id("llt", used, used_lower)
        self.assertEqual(id1, "LLT")
        self.assertEqual(id2, "llt-2")
        self.assertNotEqual(id1.lower(), id2.lower())

    def test_label_drop_before_punctuation_and_line_start(self):
        ctx = make_ctx()
        src = "also known as the \\defin{Nägelsbach--Kostka identity}\n\\label{nagelsbachKostkaIdentity}:\nnext"
        md = conv.finalize_markdown(src, ctx)
        self.assertIn("**Nägelsbach–Kostka identity**:", md)
        self.assertNotIn("**\n:", md)

        src2 = "\\defin{semistandard Young tableaux}\n\\label{ssyt} with shape $\\lambda$."
        md2 = conv.finalize_markdown(src2, ctx)
        self.assertNotIn("\n with shape", md2)

    def test_svgimg_long_alt_preserved_and_leading_space_stripped(self):
        ctx = make_ctx()
        long_alt = "A " + "very detailed description of a diagram " * 5
        src = f"  \\svgimg[width=0.7]{{svg-images/foo.svg}}{{{long_alt}}}"
        md = conv.finalize_markdown(src, ctx)
        self.assertTrue(md.startswith("*(Figure [foo.svg](https://www.symmetricfunctions.com/svg-images/foo.svg): "))
        self.assertIn("very detailed description", md)

    def test_polydata_no_self_link_clean_attrs_and_typo_macros(self):
        poly = {
            "id": "hallLittlewoodP",
            "meta": {"Name": "Hall--Littlewood P", "Symbol": r"$\whittaker_\lambda(\xvec)$"},
            "relations": [
                {
                    "type": "specializes_to",
                    "label": "Specializes to",
                    "target": "typeCUniversalCharacter",
                    "refs": ["Macdonald1995"],
                    "attrs": {"proof": "Cor.~30", "pairing": "canonical NSym--QSym pairing"},
                }
            ],
        }
        ctx = make_ctx(
            item_id="hallLittlewoodP",
            labels={"typeCUniversalCharacter": ("hallLittlewood", "hallLittlewoodP", "Hall–Littlewood P")},
            poly_map={"typeCUniversalCharacter": {"meta": {"Name": "Type $C$ universal characters"}}},
        )
        tbl = conv.format_polydata_section(poly, ctx)
        self.assertIn(r"$W_\lambda(\xvec)$", tbl)
        self.assertNotIn("[[@self/hallLittlewoodP]]", tbl)
        self.assertIn("Type $C$ universal characters", tbl)
        self.assertIn("proof=Cor. 30", tbl)
        self.assertIn("pairing=canonical NSym–QSym pairing", tbl)

    def test_untitled_definition_derives_title_from_defin(self):
        used: set[str] = set()
        used_lower: set[str] = set()
        body = (
            "\\begin{definition}[See \\cite{Huang2020}]\n"
            "A \\defin{cyclic descent map}\\label{cyclicDescentMap} is a map.\n"
            "\\end{definition}\n"
        )
        _, units = conv.extract_top_level_theorems(
            body, "parentSec", "Parent", "q-analogs", "Introductions", "q-analogs.htm · Introductions › Parent", used, used_lower
        )
        self.assertEqual(len(units), 1)
        self.assertEqual(units[0].unit_id, "cyclicDescentMap")
        self.assertEqual(units[0].title, "Cyclic descent map")
        self.assertEqual(units[0].parent_id, "parentSec")

    def test_arg_macros_expanded_inline_and_skipped_in_scope_symbols(self):
        ctx = make_ctx()
        self.assertEqual(
            conv.sanitize_math_inner(r"\qbinom{n-4}{2k-4} + \fallingFactorial{n}{k} + \abs{S}", ctx),
            r"\genfrac{[}{]}{0pt}{}{n-4}{2k-4} + (n \downharpoonright k) + \left\lvert S \right\rvert",
        )
        # Nested braces inside \qbinom
        self.assertEqual(
            conv.sanitize_math_inner(r"\qbinom{a_{1} + b}{c}", ctx),
            r"\genfrac{[}{]}{0pt}{}{a_{1} + b}{c}",
        )
        self.assertIn("qbinom", conv.SKIP_SYMBOLS)
        self.assertIn("fallingFactorial", conv.SKIP_SYMBOLS)
        self.assertIn("abs", conv.SKIP_SYMBOLS)

    def test_example_double_period_stripped(self):
        ctx = make_ctx()
        src = "\\begin{example*}[Macdonald polynomials for $|\\lambda|=4$.]\nBody.\n\\end{example*}"
        md = conv.finalize_markdown(src, ctx)
        self.assertIn("**Example (Macdonald polynomials for $|\\lambda|=4$).**", md)
        self.assertNotIn("$.).", md)

    def test_tableau_none_label_and_booktabs_math_array(self):
        self.assertEqual(conv.format_tableau_cell(r"\none 4"), "4")
        self.assertEqual(conv.format_tableau_cell(r"\none\vdots"), r"\vdots")
        self.assertEqual(conv.format_tableau_cell(r"\none"), "")
        self.assertEqual(conv.format_tableau_cell("1"), r"\boxed{1}")
        ctx = make_ctx()
        san = conv.sanitize_math_inner(r"\begin{array}{ll}\toprule a & b \\ \midrule 1 & 2 \\ \bottomrule\end{array}", ctx)
        self.assertNotIn(r"\toprule", san)
        self.assertEqual(san.count(r"\hline"), 3)

    def test_compound_cite_braces_unwrapped(self):
        ctx = make_ctx()
        src = "See {\\cite{A2020} and \\cite[Thm.~1]{B2021}}."
        md = conv.finalize_markdown(src, ctx)
        self.assertEqual(md, "See [A2020] and [B2021, Thm. 1].")

    def test_bib_formatting_math_spaces_vol_year_pages(self):
        self.assertEqual(
            conv.clean_bib_text(r"The $q,t$-{C}atalan numbers and $n!$ Conjecture"),
            "The $q,t$-Catalan numbers and $n!$ Conjecture",
        )
        self.assertEqual(conv.clean_bib_text(r"An\djela \v{S}arkovi\'c"), "Anđela Šarković")
        self.assertEqual(conv.clean_bib_text(r"\texttt{lrcalc}: Calculator"), "`lrcalc`: Calculator")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bibliography.bib").write_text(
                "@article{Foo2021,\n"
                "  author = {A. One and B. Two and C. Three and D. Four and E. Five},\n"
                "  title = {Categorification of $k$-{S}chur functions},\n"
                "  journal = {IMRN},\n"
                "  volume = {2021},\n"
                "  year = {2021},\n"
                "  pages = {105120}\n"
                "}\n",
                encoding="utf-8",
            )
            bib = conv.load_bibliography(root)
            self.assertIn("E. Five", bib["Foo2021"])
            self.assertIn("*Categorification of $k$-Schur functions*", bib["Foo2021"])
            self.assertNotIn("2021 (2021)", bib["Foo2021"])
            self.assertIn("p. 105120", bib["Foo2021"])

    def test_split_entry_avoids_colon_and_tiny_orphan_tail(self):
        p1 = "A" * 3380 + ":"
        p2 = "$$\nx = y\n$$"
        p3 = "Short trailing sentence."
        stmt, rest = conv.split_entry_statement_body(f"{p1}\n\n{p2}\n\n{p3}", limit=3400)
        self.assertIn("$$", stmt)
        self.assertEqual(rest, "")


if __name__ == "__main__":
    unittest.main()
