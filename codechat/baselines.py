"""Naive grep-style baseline: substring scan, first matches win.

This mimics reaching for ``grep -rn <word>``: files are scanned in
alphabetical order, a line matches if it contains any content word of
the question as a substring, and hits come back in scan order with no
ranking and no abstention. Each hit cites the single matched line, the
way grep output does. The enclosing symbol is attached only so the
evaluation can score recall the same way it scores codechat; the
baseline itself does not use it.
"""

from __future__ import annotations

from .chunking import Chunk, chunk_sources
from .retrieval import Hit
from .tokenize import query_terms


class GrepBaseline:
    def __init__(self, sources: dict[str, str]) -> None:
        self.sources = dict(sources)
        self._chunks = chunk_sources(sources)

    def _enclosing(self, path: str, line: int) -> Chunk | None:
        best = None
        for chunk in self._chunks:
            if chunk.path == path and chunk.contains(line):
                if best is None or (chunk.end_line - chunk.start_line) < (
                    best.end_line - best.start_line
                ):
                    best = chunk
        return best

    def search(self, question: str, k: int = 3) -> list[Hit]:
        terms = [t for t in query_terms(question) if len(t) > 2]
        hits: list[Hit] = []
        seen: set[tuple[str, str]] = set()
        for path in sorted(self.sources):
            for lineno, line in enumerate(
                self.sources[path].splitlines(), start=1
            ):
                lowered = line.lower()
                if not any(term in lowered for term in terms):
                    continue
                enclosing = self._enclosing(path, lineno)
                symbol = enclosing.symbol if enclosing else "<text>"
                key = (path, symbol)
                if key in seen:
                    continue
                seen.add(key)
                chunk = Chunk(path, symbol, "text", lineno, lineno, line)
                hits.append(Hit(chunk, 0.0))
                if len(hits) >= k:
                    return hits
        return hits
