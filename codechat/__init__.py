"""codechat: chat with a codebase, answers with file links.

Standard library only. Python files are chunked by function/class with
``ast``, chunks are ranked with hand-written BM25 over identifier-aware
tokens, and answers are the top chunks with ``path#Lstart-Lend``
citations — or an explicit abstention when the evidence is weak.
"""

from .chunking import Chunk, chunk_source, chunk_sources, load_sources
from .qa import Answer, CodeChat
from .retrieval import BM25Index, Hit

__all__ = [
    "Answer",
    "BM25Index",
    "Chunk",
    "CodeChat",
    "Hit",
    "chunk_source",
    "chunk_sources",
    "load_sources",
]

__version__ = "0.1.0"
