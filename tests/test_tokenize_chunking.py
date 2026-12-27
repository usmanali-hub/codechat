import os
import tempfile
import unittest

from codechat.chunking import (
    chunk_python,
    chunk_source,
    chunk_sources,
    chunk_text,
    load_sources,
)
from codechat.tokenize import query_terms, split_identifier, tokenize

SAMPLE = '''\
"""Module docstring."""
import os

CONSTANT = 42


def alpha_function(x):
    """Alpha docstring."""
    return x + CONSTANT


@decorator
async def beta_function(y):
    return y


class Widget:
    """A widget class."""

    size = 3

    def render_widget(self):
        """Render it."""
        return "widget"

    def resize_widget(self, size):
        self.size = size
'''


class TestSplitIdentifier(unittest.TestCase):
    def test_snake_case(self):
        self.assertEqual(split_identifier("parse_invoice"),
                         ["parse", "invoice"])

    def test_camel_case(self):
        self.assertEqual(split_identifier("parseInvoice"),
                         ["parse", "invoice"])

    def test_acronym_boundary(self):
        self.assertEqual(split_identifier("HTTPResponse"),
                         ["http", "response"])

    def test_trailing_acronym(self):
        self.assertEqual(split_identifier("parseXML"), ["parse", "xml"])

    def test_digits(self):
        self.assertEqual(split_identifier("sha256_hash"),
                         ["sha", "256", "hash"])

    def test_single_word(self):
        self.assertEqual(split_identifier("invoice"), ["invoice"])

    def test_leading_underscore(self):
        self.assertEqual(split_identifier("_private_name"),
                         ["private", "name"])


class TestTokenize(unittest.TestCase):
    def test_question_words(self):
        self.assertEqual(tokenize("How are invoices parsed?"),
                         ["invoice", "parsed"])

    def test_identifier_pieces_and_whole(self):
        tokens = tokenize("parse_invoice")
        self.assertIn("parse", tokens)
        self.assertIn("invoice", tokens)
        self.assertIn("parse_invoice", tokens)

    def test_stopwords_dropped(self):
        self.assertNotIn("the", tokenize("the invoice and the total"))

    def test_keep_stopwords(self):
        self.assertIn("the", tokenize("the invoice", keep_stopwords=True))

    def test_stem_keeps_status(self):
        self.assertIn("status", tokenize("status"))
        self.assertIn("analysis", tokenize("analysis"))

    def test_query_terms_distinct_in_order(self):
        self.assertEqual(query_terms("invoice total invoice tax"),
                         ["invoice", "total", "tax"])

    def test_empty_text(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(query_terms("how does it work"), ["work"])


class TestChunkPython(unittest.TestCase):
    def setUp(self):
        self.chunks = chunk_python("pkg/sample.py", SAMPLE)
        self.by_symbol = {c.symbol: c for c in self.chunks}

    def test_symbols_found(self):
        for symbol in ("alpha_function", "beta_function", "Widget",
                       "Widget.render_widget", "Widget.resize_widget",
                       "<module>"):
            self.assertIn(symbol, self.by_symbol)

    def test_kinds(self):
        self.assertEqual(self.by_symbol["alpha_function"].kind, "function")
        self.assertEqual(self.by_symbol["Widget"].kind, "class")
        self.assertEqual(self.by_symbol["Widget.render_widget"].kind, "method")
        self.assertEqual(self.by_symbol["<module>"].kind, "module")

    def test_function_line_range(self):
        chunk = self.by_symbol["alpha_function"]
        lines = SAMPLE.splitlines()
        self.assertTrue(lines[chunk.start_line - 1].startswith("def alpha"))
        self.assertIn("return x", lines[chunk.end_line - 1])

    def test_decorator_included_in_range(self):
        chunk = self.by_symbol["beta_function"]
        self.assertEqual(SAMPLE.splitlines()[chunk.start_line - 1],
                         "@decorator")

    def test_async_function_chunked(self):
        self.assertIn("async def beta_function",
                      self.by_symbol["beta_function"].text)

    def test_class_chunk_excludes_method_bodies(self):
        text = self.by_symbol["Widget"].text
        self.assertIn("A widget class", text)
        self.assertIn("size = 3", text)
        self.assertNotIn("return \"widget\"", text)

    def test_class_range_covers_methods(self):
        widget = self.by_symbol["Widget"]
        method = self.by_symbol["Widget.render_widget"]
        self.assertLessEqual(widget.start_line, method.start_line)
        self.assertGreaterEqual(widget.end_line, method.end_line)

    def test_module_chunk_has_imports_and_constants(self):
        text = self.by_symbol["<module>"].text
        self.assertIn("import os", text)
        self.assertIn("CONSTANT = 42", text)
        self.assertNotIn("def alpha_function", text)

    def test_citation_format(self):
        chunk = self.by_symbol["alpha_function"]
        self.assertEqual(
            chunk.citation,
            f"pkg/sample.py#L{chunk.start_line}-L{chunk.end_line}")
        self.assertEqual(
            chunk.location,
            f"pkg/sample.py:{chunk.start_line}-{chunk.end_line}")

    def test_single_line_citation(self):
        chunk = chunk_text("a.txt", "only line")[0]
        self.assertEqual(chunk.citation, "a.txt#L1")

    def test_syntax_error_raises(self):
        with self.assertRaises(SyntaxError):
            chunk_python("bad.py", "def broken(:\n")


class TestChunkFallbacks(unittest.TestCase):
    def test_unparseable_python_falls_back_to_text(self):
        chunks = chunk_source("bad.py", "def broken(:\n    pass\n")
        self.assertTrue(chunks)
        self.assertEqual(chunks[0].kind, "text")

    def test_text_windows(self):
        source = "\n".join(f"line {i}" for i in range(1, 101))
        chunks = chunk_text("notes.md", source, window=40)
        self.assertEqual([(c.start_line, c.end_line) for c in chunks],
                         [(1, 40), (41, 80), (81, 100)])

    def test_empty_source_no_chunks(self):
        self.assertEqual(chunk_source("empty.py", ""), [])
        self.assertEqual(chunk_text("empty.md", "  \n\n"), [])

    def test_chunk_sources_sorted_by_path(self):
        chunks = chunk_sources({"b.py": "def bee():\n    pass\n",
                                "a.py": "def aye():\n    pass\n"})
        self.assertEqual([c.path for c in chunks], ["a.py", "b.py"])


class TestLoadSources(unittest.TestCase):
    def test_loads_text_skips_binary_and_vcs(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "pkg"))
            os.makedirs(os.path.join(root, ".git"))
            with open(os.path.join(root, "pkg", "mod.py"), "w") as fh:
                fh.write("def f():\n    pass\n")
            with open(os.path.join(root, "image.png"), "wb") as fh:
                fh.write(b"\x89PNG")
            with open(os.path.join(root, ".git", "config.py"), "w") as fh:
                fh.write("def g():\n    pass\n")
            sources = load_sources(root)
        self.assertEqual(list(sources), ["pkg/mod.py"])


if __name__ == "__main__":
    unittest.main()
