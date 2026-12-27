import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from codechat.__main__ import main as cli_main
from codechat.baselines import GrepBaseline
from codechat.benchmark import (
    evaluate,
    generate_large_corpus,
    grep_scan,
    scale_benchmark,
)
from codechat.qa import CodeChat
from codechat.synthetic import FIXTURE_SOURCES


class TestEvaluate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chat = CodeChat.from_sources(FIXTURE_SOURCES)
        cls.codechat = evaluate(
            cls.chat.search, system="codechat",
            abstains=lambda q: cls.chat.ask(q).abstained, repeats=2)
        cls.grep = evaluate(GrepBaseline(FIXTURE_SOURCES).search,
                            system="grep", repeats=2)

    def test_codechat_recall_beats_grep(self):
        self.assertGreater(self.codechat.recall_at_1, self.grep.recall_at_1)
        self.assertGreater(self.codechat.recall_at_3, self.grep.recall_at_3)

    def test_codechat_recall_floor(self):
        # Measured 90.9% / 93.2%; floor guards against silent regressions
        # without pinning the exact number.
        self.assertGreaterEqual(self.codechat.recall_at_1, 0.85)
        self.assertGreaterEqual(self.codechat.recall_at_3, 0.90)

    def test_citation_correctness(self):
        self.assertGreaterEqual(self.codechat.citation_at_1, 0.85)
        # Single-line grep citations almost never contain the def line.
        self.assertLess(self.grep.citation_at_1, 0.2)

    def test_abstention_reported(self):
        self.assertEqual(self.codechat.abstention, 1.0)
        self.assertIsNone(self.grep.abstention)
        self.assertIsNotNone(self.codechat.refused_answerable)


class TestScale(unittest.TestCase):
    def test_generated_corpus_shape(self):
        sources = generate_large_corpus(20)
        self.assertEqual(len(sources), 20)
        self.assertTrue(all(p.endswith(".py") for p in sources))

    def test_generated_corpus_is_deterministic(self):
        self.assertEqual(generate_large_corpus(5), generate_large_corpus(5))

    def test_grep_scan_counts_all_matches(self):
        sources = {"a.py": "invoice here\nnothing\ninvoice again\n",
                   "b.py": "invoice too\n"}
        self.assertEqual(grep_scan(sources, "invoice"), 3)

    def test_scale_benchmark_small(self):
        result = scale_benchmark(n_files=30, repeats=1)
        self.assertEqual(result.n_files, 30)
        self.assertGreater(result.n_chunks, 30)
        self.assertGreater(result.build_seconds, 0)
        self.assertGreater(result.codechat_query_ms, 0)
        self.assertGreater(result.grep_query_ms, 0)


class TestCli(unittest.TestCase):
    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli_main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_ask_over_directory(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "billing.py"), "w") as fh:
                fh.write(FIXTURE_SOURCES["shop/billing.py"])
            code, out, _ = self._run(
                [root, "--ask", "How is the invoice total calculated?"])
        self.assertEqual(code, 0)
        self.assertIn("billing.py#L", out)
        self.assertIn("calculate_invoice_total", out)

    def test_stats_mode(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "auth.py"), "w") as fh:
                fh.write(FIXTURE_SOURCES["shop/auth.py"])
            code, out, _ = self._run([root])
        self.assertEqual(code, 0)
        self.assertIn("chunks", out)

    def test_empty_directory_errors(self):
        with tempfile.TemporaryDirectory() as root:
            code, _, err = self._run([root])
        self.assertEqual(code, 1)
        self.assertIn("no indexable files", err)


if __name__ == "__main__":
    unittest.main()
