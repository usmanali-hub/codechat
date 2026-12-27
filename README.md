# codechat

Chat with a codebase: ask a question, get the exact functions that answer it with `path#Lstart-Lend` file links — or an explicit abstention when the evidence is weak. Python standard library only.

## How it works

1. **Chunk by symbol** (`codechat/chunking.py`) — Python files are parsed with `ast`: one chunk per top-level function, per class (header, docstring, class-level statements; method bodies excluded), per method, plus one module-level chunk for imports and constants. A chunk's line range is exactly the symbol's range, decorators included, so the citation lands on the definition. Non-Python text files and unparseable Python fall back to 40-line windows, labelled `kind="text"`.
2. **Tokenize like code** (`codechat/tokenize.py`) — identifiers are split on snake_case, camelCase, acronym boundaries (`HTTPResponse` → `http`, `response`), and letter/digit transitions, with a crude trailing-`s` stem and stopword removal. The whole identifier is kept as an extra token, so "how are invoices parsed" and `parse_invoice` both match `parse_invoice`.
3. **Retrieve** (`codechat/retrieval.py`) — hand-written Okapi BM25 (k1=1.5, b=0.75) over chunks. Symbol tokens are indexed ×3 and path tokens ×2, so a question naming a function or module ranks that symbol above chunks that merely mention the words.
4. **Answer extractively** (`codechat/qa.py`) — the answer is the top chunks themselves, each headed by its symbol, kind, `path#Lstart-Lend` citation, and score. No generation, so nothing in the answer can state more than the cited lines do.
5. **Abstain** — if the best chunk scores below `min_score` (default 2.0) or covers less than `min_coverage` (default 0.4) of the question's distinct terms, the system says it does not have enough evidence instead of pointing at the least-bad match.

## Results

Labelled evaluation on a synthetic fixture codebase written in code (`codechat/synthetic.py`): 8 shop modules (auth, billing, cache, email, inventory, reports, scheduler, search), 53 chunks, 44 questions with a gold file+symbol — 38 phrased with normal vocabulary overlap and 6 deliberate paraphrases with little shared vocabulary ("How do we give money back to a buyer?" → `refund_payment`) — plus 6 unanswerable questions. Vocabulary overlaps across modules (tokens, users, orders) so first-match search fails by construction. Baseline: **grep substring** (scan files alphabetically, any query word as substring, first matches in scan order, single-line citations, no ranking, no abstention). Citation correctness = right file and the cited range contains the gold symbol's definition line.

| System | Recall@1 (44 Q) | Recall@3 (44 Q) | Citation@1 (44 Q) | Abstention on unanswerable (6 Q) | Latency (ms/query) |
|---|---|---|---|---|---|
| **codechat (AST chunks + BM25)** | **90.9%** (40/44) | **93.2%** (41/44) | **90.9%** (40/44) | **100.0%** (6/6) | ~0.1 |
| grep substring (first match) | 0.0% (0/44) | 18.2% (8/44) | 0.0% (0/44) | never | ~0.2 |

Scale benchmark on a generated corpus of 500 Python files (3,500 chunks, 10 queries × 5 repeats after warmup). The grep baseline here is a full `grep -rn`-style scan of every line per query, returning all matches unranked; it builds no index.

| | Index build | Query mean | Query p95 |
|---|---|---|---|
| **codechat** | ~0.7–1.0 s | ~3.9 ms | ~4.9 ms |
| grep full scan | 0 (no index) | ~23 ms | ~27 ms |

Reading the numbers honestly:

- The fixture is small, clean, and authored alongside the system; 90.9% here means the pipeline (chunk → rank → cite → abstain) is wired correctly, **not** that recall on a real codebase will be 90.9%. Real code has longer functions, weaker docstrings, and questions that paraphrase.
- The paraphrase questions are where it breaks, as designed: all 4 recall misses are paraphrases, and the abstention gate refuses 11.4% (5/44) of answerable questions — every refusal is a paraphrase. That is the lexical-retrieval ceiling showing, and the refusal is the honest version of the failure: it says "not enough evidence" instead of citing the wrong function.
- Grep's 0% citation score is structural, not bad luck: a single matched line almost never contains the definition line, so grep output tells you a word occurs somewhere, not which symbol answers the question. Its 18.2% recall@3 is what scan order gets you when vocabulary overlaps.
- The index pays for itself after roughly 40 queries at this corpus size (~0.85 s build ÷ ~19 ms saved per query); for a one-off search, grep's zero build time wins. Absolute latencies are one machine under varying load — treat them as order-of-magnitude; the ~6× query gap is the stable part.
- BM25 search here is a linear scan over chunk term counters (3,500 chunks), not an inverted index with posting lists. It is fast enough at this size and would need posting lists well before 100k chunks.

Reproduce: `python3 -m codechat.benchmark`

## Failure modes

- **Extractive, not generative.** Answers are ranked code chunks, not explanations. "Why" questions, questions needing two symbols combined, and call-graph questions ("who calls this?") get the nearest chunks, not a synthesized answer.
- **Lexical retrieval misses paraphrase.** BM25 matches words, not meaning: "give money back to a buyer" shares no terms with `refund_payment` and is refused. There are no embeddings; a production version would add dense retrieval behind the same chunk/citation interface.
- **Python-only AST chunking.** Other languages get 40-line text windows, so citations point at a window, not a symbol, and symbol weighting does not apply. Nested functions are not separate chunks (they ride inside their parent), and dynamically defined functions (`exec`, metaclass-generated methods) are invisible to `ast`.
- **Synthetic fixture.** Gold labels are exact because the fixture was authored for the evaluation; it cannot measure performance on messy real repositories, and the thresholds (`min_score`, `min_coverage`) are tuned on it.
- **No incremental indexing.** The index is rebuilt from scratch per run; there is no file watching, caching, or persistence. At 500 files that is ~1 s; at 50k files it would dominate.
- **Abstention trade-off.** Coverage is a blunt instrument: a question can cover well and still ask for an absent attribute, and a good paraphrase gets refused. The thresholds are exposed as parameters for that reason.
- **Generated-corpus timing.** The 500-file corpus is templated code with uniform function sizes; real files vary more, and grep on a warm OS cache with a rare term can be much faster than the common-term queries used here.

## Design decisions

- **Standard library only.** `ast` for chunking, hand-written BM25, no dependencies to install or audit. The cost is the Python-only symbol chunking above.
- **Symbol as the chunk.** Finer chunks (lines, windows) destroy citation correctness, as the grep baseline shows; coarser chunks (whole files) would rank worse and cite uselessly wide ranges. The symbol is the unit a reader actually wants linked.
- **Class chunk excludes method bodies.** Otherwise every method question would also match its class chunk (which contains the method text), and the class range would "contain" every gold definition, inflating citation scores. Methods compete on their own text.
- **Identifier-aware tokenization over stemming libraries.** Splitting `parse_invoice`/`parseInvoice`/`HTTPResponse` is the single highest-value trick for code search with lexical retrieval; the stemmer is deliberately tiny (trailing `s`) so `status` and `analysis` survive.
- **Abstention as a first-class output.** For codebase QA a confident wrong file link wastes more time than an honest refusal, so weak evidence produces an explicit abstention with the reason and thresholds shown.
- **Paraphrase questions in the labelled set.** A benchmark where every question shares vocabulary with its answer measures tokenization, not retrieval. Including questions the system is expected to miss keeps the headline number honest.

## How to run

Requires Python 3.10+. No dependencies to install.

```bash
# Ask a question about a codebase
python3 -m codechat path/to/repo --ask "How is the invoice total calculated?"

# Index statistics
python3 -m codechat path/to/repo

# Labelled evaluation + scale benchmark vs grep baseline
python3 -m codechat.benchmark

# Tests (62)
python3 -m unittest discover -s tests
```

As a library:

```python
from codechat import CodeChat

chat = CodeChat.from_directory("path/to/repo")
print(chat.ask("How is the invoice total calculated with sales tax?", k=1).render())
# calculate_invoice_total (function) — shop/billing.py#L7-L10 [score 14.48]
# def calculate_invoice_total(line_items, tax_rate=TAX_RATE):
#     """Sum invoice line items and add sales tax to get the total."""
#     ...
```

## Layout

- `codechat/tokenize.py` — identifier-aware tokenization (snake/camel/acronym splitting)
- `codechat/chunking.py` — `ast` symbol chunking, text-window fallback, directory loading
- `codechat/retrieval.py` — hand-written BM25 with symbol/path weighting
- `codechat/qa.py` — extractive answering, citations, abstention
- `codechat/baselines.py` — grep-style substring baseline
- `codechat/synthetic.py` — synthetic fixture codebase + 44 labelled questions + 6 unanswerable
- `codechat/benchmark.py` — evaluation (recall/citation/abstention) and 500-file scale benchmark
- `tests/` — 62 unit tests (tokenization, chunking, retrieval, QA, baseline, benchmark, CLI)

## License

MIT — see [LICENSE](LICENSE).
