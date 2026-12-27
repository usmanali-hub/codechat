"""Extractive answering: top chunks with citations, or abstention.

There is no generation. An answer is the ranked chunks themselves, each
with its ``path#Lstart-Lend`` citation, so every claim a reader takes
from it can be checked against the exact lines. When the best chunk
scores too low or covers too few of the question's terms, the system
abstains instead of pointing at the least-bad match.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .chunking import Chunk, chunk_sources, load_sources
from .retrieval import BM25Index, Hit
from .tokenize import query_terms


@dataclass
class Answer:
    question: str
    hits: list[Hit] = field(default_factory=list)
    abstained: bool = False
    reason: str = ""

    def render(self, *, max_lines: int = 12) -> str:
        if self.abstained:
            return (f"I don't have enough evidence in this codebase to "
                    f"answer that. ({self.reason})")
        parts = []
        for hit in self.hits:
            chunk = hit.chunk
            body = chunk.text.splitlines()
            shown = body[:max_lines]
            if len(body) > max_lines:
                shown = shown + [f"    ... ({len(body) - max_lines} more lines)"]
            parts.append(
                f"{chunk.symbol} ({chunk.kind}) — {chunk.citation} "
                f"[score {hit.score:.2f}]\n" + "\n".join(shown)
            )
        return "\n\n".join(parts)


class CodeChat:
    def __init__(self, chunks: list[Chunk], *, min_score: float = 2.0,
                 min_coverage: float = 0.4) -> None:
        self.chunks = list(chunks)
        self.index = BM25Index(self.chunks)
        self.min_score = min_score
        self.min_coverage = min_coverage

    @classmethod
    def from_sources(cls, sources: dict[str, str], **kwargs) -> "CodeChat":
        return cls(chunk_sources(sources), **kwargs)

    @classmethod
    def from_directory(cls, root: str, **kwargs) -> "CodeChat":
        return cls.from_sources(load_sources(root), **kwargs)

    def search(self, question: str, k: int = 3) -> list[Hit]:
        return self.index.search(question, k=k)

    def ask(self, question: str, k: int = 3) -> Answer:
        terms = query_terms(question)
        hits = self.search(question, k=k)
        if not hits:
            return Answer(question, [], True, "no chunk matched any term")
        best = hits[0]
        coverage = len(best.matched_terms) / len(terms) if terms else 0.0
        if best.score < self.min_score:
            return Answer(question, [], True,
                          f"best score {best.score:.2f} < {self.min_score}")
        if coverage < self.min_coverage:
            return Answer(
                question, [], True,
                f"best chunk covers {coverage:.0%} of question terms "
                f"(< {self.min_coverage:.0%})")
        return Answer(question, hits, False)
