#!/usr/bin/env python3
"""Unit and regression tests for convert-theorem-search-spool.py."""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "convert_theorem_search_spool", HERE / "convert-theorem-search-spool.py"
)
assert SPEC is not None and SPEC.loader is not None
mod = importlib.util.module_from_spec(SPEC)
sys.modules["convert_theorem_search_spool"] = mod
SPEC.loader.exec_module(mod)


class ConvertTheoremSearchTests(unittest.TestCase):
    def test_infer_kind(self) -> None:
        self.assertEqual(mod.infer_kind("Theorem 4.2"), "theorem")
        self.assertEqual(mod.infer_kind("Lemma A.1"), "lemma")
        self.assertEqual(mod.infer_kind("Proposition 2.3"), "proposition")
        self.assertEqual(mod.infer_kind("Corollary 1"), "corollary")
        self.assertEqual(mod.infer_kind("Definition 1.1"), "definition")
        self.assertEqual(mod.infer_kind("Conjecture"), "conjecture")
        self.assertEqual(mod.infer_kind("Fact 2"), "proposition")
        self.assertEqual(mod.infer_kind("Axiom ZFC"), "definition")
        self.assertEqual(mod.infer_kind("Main Result"), "theorem")

    def test_sanitize_item_id(self) -> None:
        self.assertEqual(mod.sanitize_item_id("2501.01234v2", 42), "2501.01234v2:42")
        self.assertEqual(mod.sanitize_item_id("math/0301234..x", 7), "math_0301234.x:7")
        self.assertEqual(mod.sanitize_item_id("   ", 1), "doc:1")
        long_id = mod.sanitize_item_id("a" * 150, 9)
        self.assertTrue(long_id.endswith(":9"))
        self.assertLessEqual(len(long_id), 99)

    def test_bidi_control_chars_stripped(self) -> None:
        # Regression for arXiv 1508.01731v1:21544754 containing hidden bidi override
        stmt = mod.clean_statement("Let $x > 0$\u202e be positive.", {}, "p:1", [])
        self.assertNotIn("\u202e", stmt)
        self.assertEqual(stmt, "Let $x > 0$ be positive.")

    def test_diagrams_and_display_envs(self) -> None:
        raw = (
            r"Consider \[\begin{tikzcd} A \arrow[r] & B \end{tikzcd}\] "
            r"and \begin{align*} x &= 1 \label{eq:1} \\ y &= 2 \end{align*}."
        )
        out = mod.clean_statement(raw, {}, "p:1", [])
        self.assertIn("```tikzcd\nA \\arrow[r] & B\n```", out)
        self.assertIn("\\begin{aligned}\nx &= 1 \\\\ y &= 2\n\\end{aligned}", out)
        self.assertNotIn(r"\label{eq:1}", out)

        raw_xy = r"$$\xymatrix{ X \ar[r] & Y }$$"
        out_xy = mod.clean_statement(raw_xy, {}, "p:1", [])
        self.assertIn("```xymatrix\nX \\ar[r] & Y\n```", out_xy)

    def test_unbalanced_dollars_and_nonascii_scripts(self) -> None:
        self.assertEqual(mod.clean_statement("Price is $5.", {}, "p:1", []), r"Price is \$5.")
        self.assertEqual(mod.clean_statement("Let $x_α = 1$.", {}, "p:1", []), "Let $x_{α} = 1$.")

    def test_intra_paper_ref_resolution_and_flush(self) -> None:
        rows = [
            {
                "theorem_id": 10,
                "paper_id": "2501.00001v1",
                "name": "Lemma 1.1",
                "body": r"For all $n \ge 1$, $a_n > 0$.",
                "label": "lem:pos",
                "title": "Positivity of $a_n$",
                "authors": "['Ada Lovelace', 'Carl Gauss']",
                "primary_category": "math.NT",
                "categories": "['math.NT', 'math.CO']",
                "source": "arXiv",
                "license": "CC-BY-4.0",
                "slogan": "Sequence a_n stays positive.",
                "paper_link": "https://arxiv.org/abs/2501.00001",
                "citations": 5,
            },
            {
                "theorem_id": 11,
                "paper_id": "2501.00001v1",
                "name": "Theorem 1.2",
                "body": r"By \ref{lem:pos} and \eqref{eq:missing}, see \cite[Thm 2]{Foo20}.",
                "label": "thm:main",
                "title": "Positivity of $a_n$",
                "authors": "['Ada Lovelace', 'Carl Gauss']",
                "primary_category": "math.NT",
                "categories": "['math.NT', 'math.CO']",
                "source": "arXiv",
                "license": "CC-BY-4.0",
                "slogan": "Main consequence of Lemma 1.1.",
                "paper_link": "https://arxiv.org/abs/2501.00001",
                "citations": 5,
            },
        ]
        lines = [json.dumps(r) for r in rows]
        emitted: list[dict] = []
        stats = mod.convert_stream(
            lines,
            lambda s: emitted.append(json.loads(s)),
            name="theorem-search",
            cite_key="TheoremSearch",
            citation="Test Citation",
            version="test-v1",
        )
        self.assertEqual(stats, {"items": 2, "skipped": 0, "links": 1})
        records_by_type: dict[str, list[dict]] = {}
        for rec in emitted:
            records_by_type.setdefault(rec["record"], []).append(rec)
        self.assertEqual(len(records_by_type["manifest"]), 1)
        self.assertEqual(len(records_by_type["scope"]), 1)
        self.assertEqual(len(records_by_type["item"]), 2)
        self.assertEqual(len(records_by_type["link"]), 1)

        thm = records_by_type["item"][1]
        self.assertIn("[[@self/2501.00001v1:10|Lemma 1.1]]", thm["statement"])
        self.assertIn("(`eq:missing`)", thm["statement"])
        self.assertIn("[Foo20, Thm 2]", thm["statement"])
        self.assertEqual(thm["locator"], "arXiv:2501.00001v1 · math.NT › Theorem 1.2")

        link = records_by_type["link"][0]
        self.assertEqual(link["from_id"], "2501.00001v1:11")
        self.assertEqual(link["to_id"], "2501.00001v1:10")
        self.assertEqual(link["anchor_text"], "Lemma 1.1")

    def test_build_duckdb_query_validation(self) -> None:
        q_all = mod.build_duckdb_query(Path("/tmp/ts"), Path("/tmp/out.ndjson"))
        self.assertNotIn("WHERE", q_all)
        self.assertIn("ORDER BY t.paper_id, t.theorem_id", q_all)

        q_nt = mod.build_duckdb_query(Path("/tmp/ts"), Path("/tmp/out.ndjson"), category="math.NT")
        self.assertIn("p.primary_category = 'math.NT'", q_nt)

        with self.assertRaises(ValueError):
            mod.build_duckdb_query(Path("/tmp/ts"), Path("/tmp/out.ndjson"), category="math.NT'; DROP TABLE x;--")


if __name__ == "__main__":
    unittest.main(verbosity=2)
