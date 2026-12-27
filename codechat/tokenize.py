"""Identifier-aware tokenization for code and questions.

Code identifiers pack several words into one token (``parse_invoice``,
``parseInvoice``, ``HTTPResponse``). A plain whitespace tokenizer would
never match the question "how are invoices parsed" against
``parse_invoice``, so identifiers are split on snake_case, camelCase,
acronym boundaries, and letter/digit transitions. The whole identifier
is kept as an extra token so an exact-name query still matches strongly.
"""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    """
    a an the and or of to in on for with is are was were be been being
    how what where when why which who whom does do did done can could
    should would i we you it its this that these those there here
    into from by at as if then than so such no not only own same
    """.split()
)

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*|[0-9]+")
# Split one identifier piece: acronym run, Capitalized word, lowercase run,
# or digit run. "HTTPResponse" -> ["HTTP", "Response"].
_PIECE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z][a-z]+|[A-Z]+|[a-z]+|[0-9]+")


def split_identifier(identifier: str) -> list[str]:
    """Split one identifier into lowercase word pieces.

    >>> split_identifier("parse_invoice")
    ['parse', 'invoice']
    >>> split_identifier("parseInvoiceXML")
    ['parse', 'invoice', 'xml']
    >>> split_identifier("HTTPResponse")
    ['http', 'response']
    """
    pieces: list[str] = []
    for part in identifier.split("_"):
        if not part:
            continue
        pieces.extend(m.group(0).lower() for m in _PIECE.finditer(part))
    return pieces


def _stem(token: str) -> str:
    """Crude trailing-s stem so 'invoices' matches 'invoice'.

    Deliberately tiny: it only strips a final 's' from longer tokens that
    do not end in 'ss'/'us'/'is' (so 'status', 'analysis' survive).
    """
    if len(token) > 3 and token.endswith("s") and not token.endswith(
        ("ss", "us", "is")
    ):
        return token[:-1]
    return token


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    """Tokenize code or a question into lowercase search terms.

    Each identifier contributes its split pieces (stemmed) plus, when it
    splits into more than one piece, the whole identifier lowercased.
    Stopwords are dropped unless ``keep_stopwords`` is set.
    """
    tokens: list[str] = []
    for match in _WORD.finditer(text):
        raw = match.group(0)
        pieces = split_identifier(raw)
        for piece in pieces:
            if keep_stopwords or piece not in STOPWORDS:
                tokens.append(_stem(piece))
        if len(pieces) > 1:
            whole = raw.lower()
            if keep_stopwords or whole not in STOPWORDS:
                tokens.append(whole)
    return tokens


def query_terms(question: str) -> list[str]:
    """Distinct content terms of a question, in first-seen order."""
    seen: dict[str, None] = {}
    for token in tokenize(question):
        seen.setdefault(token)
    return list(seen)
