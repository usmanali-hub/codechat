import unittest

from codechat import CodeChat
from codechat.baselines import GrepBaseline
from codechat.chunking import chunk_sources
from codechat.retrieval import BM25Index
from codechat.synthetic import FIXTURE_SOURCES, QUESTIONS, UNANSWERABLE


class TestRetrieval(unittest.TestCase):
    def setUp(self):
        self.chat = CodeChat.from_sources(FIXTURE_SOURCES)

    def test_top_hit_for_invoice_question(self):
        hits = self.chat.search("How is the invoice total calculated with sales tax?")
        self.assertEqual(hits[0].chunk.symbol, "calculate_invoice_total")
        self.assertEqual(hits[0].chunk.path, "shop/billing.py")

    def test_identifier_query_matches_split_tokens(self):
        hits = self.chat.search("expire password reset tokens")
        self.assertEqual(hits[0].chunk.symbol, "expire_password_reset_tokens")

    def test_exact_identifier_query(self):
        hits = self.chat.search("calculate_invoice_total")
        self.assertEqual(hits[0].chunk.symbol, "calculate_invoice_total")

    def test_scores_descending_and_positive(self):
        hits = self.chat.search("session token user login", k=5)
        scores = [h.score for h in hits]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(s > 0 for s in scores))

    def test_k_limits_results(self):
        self.assertLessEqual(len(self.chat.search("user", k=2)), 2)

    def test_no_match_returns_empty(self):
        self.assertEqual(self.chat.search("kubernetes helm chart"), [])

    def test_empty_index(self):
        index = BM25Index([])
        self.assertEqual(len(index), 0)
        self.assertEqual(index.search("anything"), [])

    def test_matched_terms_recorded(self):
        hits = self.chat.search("invoice tax total")
        self.assertIn("invoice", hits[0].matched_terms)

    def test_method_chunk_retrievable(self):
        hits = self.chat.search("revoke session token log out")
        self.assertEqual(hits[0].chunk.symbol, "SessionStore.revoke_session")


class TestAsk(unittest.TestCase):
    def setUp(self):
        self.chat = CodeChat.from_sources(FIXTURE_SOURCES)

    def test_answer_has_citation_and_code(self):
        answer = self.chat.ask("How is a customer credit card charged?")
        self.assertFalse(answer.abstained)
        rendered = answer.render()
        self.assertIn("shop/billing.py#L", rendered)
        self.assertIn("charge_credit_card", rendered)

    def test_citation_range_contains_definition(self):
        answer = self.chat.ask("How is stock reserved for an order so it is not sold twice?")
        top = answer.hits[0].chunk
        lines = FIXTURE_SOURCES[top.path].splitlines()
        self.assertTrue(
            lines[top.start_line - 1].startswith("def reserve_stock"))

    def test_unanswerable_questions_abstain(self):
        for question in UNANSWERABLE:
            self.assertTrue(self.chat.ask(question).abstained, question)

    def test_abstention_render_explains(self):
        answer = self.chat.ask("How are database migrations rolled back?")
        self.assertIn("enough evidence", answer.render())

    def test_weak_coverage_abstains(self):
        # One shared word ("password") out of many content terms.
        answer = self.chat.ask(
            "Where do we stop someone signing in after too many "
            "wrong passwords?")
        self.assertTrue(answer.abstained)

    def test_thresholds_are_parameters(self):
        lenient = CodeChat.from_sources(FIXTURE_SOURCES, min_score=0.0,
                                        min_coverage=0.0)
        answer = lenient.ask("password kubernetes zebra")
        self.assertFalse(answer.abstained)


class TestGrepBaseline(unittest.TestCase):
    def setUp(self):
        self.grep = GrepBaseline(FIXTURE_SOURCES)

    def test_returns_scan_order_hits(self):
        hits = self.grep.search("password reset token", k=3)
        self.assertTrue(hits)
        # auth.py sorts before emailer.py, so its hits come first.
        self.assertEqual(hits[0].chunk.path, "shop/auth.py")

    def test_hit_cites_single_line(self):
        hits = self.grep.search("invoice total tax", k=3)
        for hit in hits:
            self.assertEqual(hit.chunk.start_line, hit.chunk.end_line)

    def test_never_abstains_on_weak_match(self):
        hits = self.grep.search("user kubernetes", k=3)
        self.assertTrue(hits)  # "user" matches; no abstention concept

    def test_dedupes_by_symbol(self):
        hits = self.grep.search("token", k=10)
        keys = [(h.chunk.path, h.chunk.symbol) for h in hits]
        self.assertEqual(len(keys), len(set(keys)))


class TestFixtureIntegrity(unittest.TestCase):
    def test_fixture_shape(self):
        self.assertGreaterEqual(len(FIXTURE_SOURCES), 6)
        self.assertGreaterEqual(len(QUESTIONS), 30)
        self.assertGreaterEqual(len(UNANSWERABLE), 4)

    def test_every_gold_symbol_exists(self):
        symbols = {(c.path, c.symbol)
                   for c in chunk_sources(FIXTURE_SOURCES)}
        for labelled in QUESTIONS:
            self.assertIn((labelled.path, labelled.symbol), symbols,
                          labelled.question)


if __name__ == "__main__":
    unittest.main()
