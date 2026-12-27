"""Hand-written Okapi BM25 over code chunks.

Symbol and path tokens are repeated in the indexed token list (symbol
x3, path x2) so a question naming a function or module ranks that
symbol's chunk above chunks that merely mention the words in passing.
That weighting is the only field-boost trick; everything else is plain
BM25 with k1=1.5, b=0.75.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from .chunking import Chunk
from .tokenize import query_terms, tokenize

SYMBOL_WEIGHT = 3
PATH_WEIGHT = 2


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    matched_terms: tuple[str, ...] = ()

    @property
    def citation(self) -> str:
        return self.chunk.citation


def chunk_tokens(chunk: Chunk) -> list[str]:
    tokens = tokenize(chunk.text)
    tokens.extend(tokenize(chunk.symbol) * SYMBOL_WEIGHT)
    tokens.extend(tokenize(chunk.path) * PATH_WEIGHT)
    return tokens


class BM25Index:
    def __init__(self, chunks: list[Chunk], *, k1: float = 1.5,
                 b: float = 0.75) -> None:
        self.chunks = list(chunks)
        self.k1 = k1
        self.b = b
        token_lists = [chunk_tokens(c) for c in self.chunks]
        self._tf = [Counter(t) for t in token_lists]
        self._lengths = [len(t) for t in token_lists]
        self.avg_length = (
            sum(self._lengths) / len(self._lengths) if self._lengths else 0.0
        )
        df: Counter[str] = Counter()
        for tokens in token_lists:
            df.update(set(tokens))
        n = len(self.chunks)
        self.idf = {
            term: math.log(1.0 + (n - count + 0.5) / (count + 0.5))
            for term, count in df.items()
        }

    def __len__(self) -> int:
        return len(self.chunks)

    def search(self, question: str, k: int = 3) -> list[Hit]:
        terms = query_terms(question)
        if not terms or not self.chunks or self.avg_length == 0:
            return []
        scored: list[Hit] = []
        for index, chunk in enumerate(self.chunks):
            tf = self._tf[index]
            norm = 1.0 - self.b + self.b * (
                self._lengths[index] / self.avg_length
            )
            score = 0.0
            matched = []
            for term in terms:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                matched.append(term)
                score += self.idf.get(term, 0.0) * (
                    freq * (self.k1 + 1.0)
                ) / (freq + self.k1 * norm)
            if score > 0:
                scored.append(Hit(chunk, score, tuple(matched)))
        scored.sort(key=lambda h: (-h.score, h.chunk.path,
                                   h.chunk.start_line))
        return scored[:k]
