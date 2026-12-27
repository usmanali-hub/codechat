"""Labelled evaluation and scale benchmark.

Evaluation: recall@1 / recall@3 (gold file+symbol among the top hits),
citation correctness at rank 1 (right file and the cited line range
contains the gold symbol's definition line), and abstention on
unanswerable questions. codechat is compared with the grep-style
substring baseline on the same labelled set.

Scale: a generated corpus of 500 Python files; index build time and
mean query latency vs a raw grep-style line scan of every file per
query (the baseline builds no index, so its build time is zero and its
per-query cost is the full scan).

Run: ``python3 -m codechat.benchmark``
"""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass

from .baselines import GrepBaseline
from .chunking import chunk_sources
from .qa import CodeChat
from .synthetic import FIXTURE_SOURCES, QUESTIONS, UNANSWERABLE
from .tokenize import query_terms


@dataclass
class EvalResult:
    system: str
    recall_at_1: float
    recall_at_3: float
    citation_at_1: float
    abstention: float | None  # None: system never abstains
    mean_latency_ms: float
    n_questions: int
    n_unanswerable: int
    refused_answerable: float | None = None


def _gold_ranges() -> dict[tuple[str, str], tuple[int, int]]:
    ranges = {}
    for chunk in chunk_sources(FIXTURE_SOURCES):
        ranges[(chunk.path, chunk.symbol)] = (chunk.start_line, chunk.end_line)
    return ranges


def evaluate(search, *, system: str, abstains=None,
             repeats: int = 20) -> EvalResult:
    """Score one search callable ``search(question, k) -> [Hit]``."""
    gold = _gold_ranges()
    hits_at_1 = hits_at_3 = citations = 0
    for labelled in QUESTIONS:
        hits = search(labelled.question, 3)
        keys = [(h.chunk.path, h.chunk.symbol) for h in hits]
        target = (labelled.path, labelled.symbol)
        if keys[:1] == [target]:
            hits_at_1 += 1
        if target in keys[:3]:
            hits_at_3 += 1
        if hits:
            top = hits[0].chunk
            gold_start, _ = gold[target]
            if top.path == labelled.path and top.contains(gold_start):
                citations += 1
    abstention = refused_answerable = None
    if abstains is not None:
        refused = sum(1 for q in UNANSWERABLE if abstains(q))
        abstention = refused / len(UNANSWERABLE)
        refused_answerable = (
            sum(1 for q in QUESTIONS if abstains(q.question)) / len(QUESTIONS))
    start = time.perf_counter()
    for _ in range(repeats):
        for labelled in QUESTIONS:
            search(labelled.question, 3)
    latency_ms = (time.perf_counter() - start) * 1000 / (
        repeats * len(QUESTIONS))
    n = len(QUESTIONS)
    return EvalResult(system, hits_at_1 / n, hits_at_3 / n, citations / n,
                      abstention, latency_ms, n, len(UNANSWERABLE),
                      refused_answerable)


_TOPICS = [
    ("invoice", "billing", "payment", "charge"),
    ("session", "token", "login", "password"),
    ("cache", "entry", "expiry", "evict"),
    ("order", "stock", "warehouse", "shipment"),
    ("email", "receipt", "newsletter", "bounce"),
    ("report", "revenue", "export", "summary"),
    ("search", "keyword", "index", "ranking"),
    ("backup", "schedule", "retry", "job"),
    ("product", "catalog", "price", "discount"),
    ("user", "account", "profile", "permission"),
]


def generate_large_corpus(n_files: int = 500,
                          functions_per_file: int = 6) -> dict[str, str]:
    """Deterministic generated corpus for timing (not for accuracy)."""
    sources: dict[str, str] = {}
    for i in range(n_files):
        topic = _TOPICS[i % len(_TOPICS)]
        lines = [f'"""Generated module {i} about {topic[0]} handling."""', ""]
        for j in range(functions_per_file):
            a, b, c, d = (topic[(j + t) % len(topic)] for t in range(4))
            lines += [
                f"def handle_{a}_{b}_{i}_{j}(record, options):",
                f'    """Process the {a} {b} and update the {c} {d}."""',
                f"    {a}_value = record.get('{a}', 0)",
                f"    {b}_total = {a}_value + options.get('{b}', 1)",
                f"    if {b}_total > 100:",
                f"        {c}_flag = True",
                "    else:",
                f"        {c}_flag = False",
                f"    return {{'{a}': {a}_value, '{b}': {b}_total,",
                f"            '{d}': {c}_flag}}",
                "",
                "",
            ]
        sources[f"pkg/module_{i:03d}.py"] = "\n".join(lines)
    return sources


LARGE_QUERIES = [
    "how is the invoice payment processed",
    "where are session tokens handled",
    "cache entry expiry eviction",
    "warehouse stock for an order shipment",
    "email receipt newsletter bounce",
    "revenue report export summary",
    "search keyword index ranking",
    "backup schedule retry job",
    "product catalog price discount",
    "user account profile permission",
]


def grep_scan(sources: dict[str, str], question: str, k: int = 3) -> int:
    """Raw grep-style scan: every line of every file, substring match.

    No early exit: like ``grep -rn``, the whole tree is scanned and all
    matches are returned for a human to sort through.
    """
    terms = [t for t in query_terms(question) if len(t) > 2]
    found = 0
    for path in sorted(sources):
        for line in sources[path].splitlines():
            lowered = line.lower()
            if any(term in lowered for term in terms):
                found += 1
    return found


@dataclass
class ScaleResult:
    n_files: int
    n_chunks: int
    build_seconds: float
    codechat_query_ms: float
    grep_query_ms: float
    codechat_p95_ms: float
    grep_p95_ms: float


def scale_benchmark(n_files: int = 500, repeats: int = 5) -> ScaleResult:
    sources = generate_large_corpus(n_files)
    start = time.perf_counter()
    chat = CodeChat.from_sources(sources)
    build = time.perf_counter() - start

    def time_queries(fn) -> tuple[float, float]:
        for query in LARGE_QUERIES:  # warmup, untimed
            fn(query)
        samples = []
        for _ in range(repeats):
            for query in LARGE_QUERIES:
                t0 = time.perf_counter()
                fn(query)
                samples.append((time.perf_counter() - t0) * 1000)
        samples.sort()
        p95 = samples[min(len(samples) - 1, int(0.95 * len(samples)))]
        return statistics.mean(samples), p95

    cc_mean, cc_p95 = time_queries(lambda q: chat.search(q, k=3))
    grep_mean, grep_p95 = time_queries(lambda q: grep_scan(sources, q))
    return ScaleResult(n_files, len(chat.chunks), build,
                       cc_mean, grep_mean, cc_p95, grep_p95)


def main() -> None:
    chat = CodeChat.from_sources(FIXTURE_SOURCES)
    grep = GrepBaseline(FIXTURE_SOURCES)
    results = [
        evaluate(chat.search, system="codechat (AST chunks + BM25)",
                 abstains=lambda q: chat.ask(q).abstained),
        evaluate(grep.search, system="grep substring (first match)"),
    ]
    n_files = len(FIXTURE_SOURCES)
    print(f"Labelled fixture: {n_files} files, {len(chat.chunks)} chunks, "
          f"{len(QUESTIONS)} questions, {len(UNANSWERABLE)} unanswerable")
    print(f"{'system':<34} {'R@1':>7} {'R@3':>7} {'cite@1':>7} "
          f"{'abstain':>8} {'ms/query':>9}")
    for r in results:
        abstain = f"{r.abstention:.1%}" if r.abstention is not None else "never"
        print(f"{r.system:<34} {r.recall_at_1:>7.1%} {r.recall_at_3:>7.1%} "
              f"{r.citation_at_1:>7.1%} {abstain:>8} "
              f"{r.mean_latency_ms:>9.3f}")
        if r.refused_answerable is not None:
            print(f"{'  answerable questions refused':<34} "
                  f"{r.refused_answerable:>7.1%}")
    scale = scale_benchmark()
    print(f"\nGenerated corpus: {scale.n_files} files, "
          f"{scale.n_chunks} chunks")
    print(f"codechat index build: {scale.build_seconds:.2f} s "
          f"(grep builds no index)")
    print(f"codechat query: mean {scale.codechat_query_ms:.2f} ms, "
          f"p95 {scale.codechat_p95_ms:.2f} ms")
    print(f"grep scan query: mean {scale.grep_query_ms:.2f} ms, "
          f"p95 {scale.grep_p95_ms:.2f} ms")


if __name__ == "__main__":
    main()
