"""Chunk a codebase into citable units.

Python files are chunked with :mod:`ast`: one chunk per top-level
function, per class (header, docstring, and class-level statements,
excluding method bodies), per method, plus one module-level chunk for
imports, constants, and other top-level statements. A chunk's line range
is exactly the symbol's range (decorators included), which is what makes
``path#Lstart-Lend`` citations land on the definition.

Non-Python text files and Python files that fail to parse fall back to
fixed line windows, labelled honestly as ``kind="text"``.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass

SKIP_DIRS = frozenset(
    {".git", "__pycache__", ".venv", "venv", "node_modules", ".tox",
     ".mypy_cache", ".pytest_cache", "dist", "build", ".eggs"}
)
TEXT_EXTENSIONS = frozenset(
    {".py", ".md", ".txt", ".rst", ".js", ".ts", ".java", ".c", ".h",
     ".cpp", ".go", ".rs", ".rb", ".sh", ".toml", ".yaml", ".yml"}
)
WINDOW_LINES = 40


@dataclass(frozen=True)
class Chunk:
    path: str          # repo-relative, forward slashes
    symbol: str        # "parse_invoice", "Invoice.total", "<module>"
    kind: str          # "function" | "method" | "class" | "module" | "text"
    start_line: int    # 1-based, inclusive
    end_line: int      # 1-based, inclusive
    text: str

    @property
    def citation(self) -> str:
        """GitHub-style link fragment: ``shop/billing.py#L10-L24``."""
        if self.start_line == self.end_line:
            return f"{self.path}#L{self.start_line}"
        return f"{self.path}#L{self.start_line}-L{self.end_line}"

    @property
    def location(self) -> str:
        """Plain ``path:start-end`` form."""
        return f"{self.path}:{self.start_line}-{self.end_line}"

    def contains(self, line: int) -> bool:
        return self.start_line <= line <= self.end_line


def _node_start(node: ast.AST) -> int:
    start = node.lineno  # type: ignore[attr-defined]
    for decorator in getattr(node, "decorator_list", []):
        start = min(start, decorator.lineno)
    return start


def _slice(lines: list[str], start: int, end: int) -> str:
    return "\n".join(lines[start - 1:end])


def _class_header_text(node: ast.ClassDef, lines: list[str]) -> str:
    """Class chunk text: header/docstring/class-level lines, no methods."""
    method_ranges = [
        (_node_start(child), child.end_lineno)
        for child in node.body
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    kept = []
    for lineno in range(_node_start(node), node.end_lineno + 1):
        if any(s <= lineno <= e for s, e in method_ranges):
            continue
        kept.append(lines[lineno - 1])
    return "\n".join(kept)


def chunk_python(path: str, source: str) -> list[Chunk]:
    """AST-chunk one Python source string. Raises SyntaxError if invalid."""
    tree = ast.parse(source)
    lines = source.splitlines()
    chunks: list[Chunk] = []
    module_lines: list[int] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start, end = _node_start(node), node.end_lineno
            chunks.append(Chunk(path, node.name, "function", start, end,
                                _slice(lines, start, end)))
        elif isinstance(node, ast.ClassDef):
            start, end = _node_start(node), node.end_lineno
            chunks.append(Chunk(path, node.name, "class", start, end,
                                _class_header_text(node, lines)))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    cstart, cend = _node_start(child), child.end_lineno
                    chunks.append(Chunk(
                        path, f"{node.name}.{child.name}", "method",
                        cstart, cend, _slice(lines, cstart, cend)))
        else:
            module_lines.extend(range(node.lineno, node.end_lineno + 1))

    if module_lines:
        start, end = min(module_lines), max(module_lines)
        text = "\n".join(lines[n - 1] for n in sorted(set(module_lines)))
        if text.strip():
            chunks.append(Chunk(path, "<module>", "module", start, end, text))
    if not chunks and source.strip():
        chunks.append(Chunk(path, "<module>", "module", 1, len(lines), source))
    chunks.sort(key=lambda c: (c.start_line, c.symbol))
    return chunks


def chunk_text(path: str, source: str,
               window: int = WINDOW_LINES) -> list[Chunk]:
    """Fixed line-window chunks for non-Python or unparseable files."""
    lines = source.splitlines()
    chunks = []
    for start in range(1, len(lines) + 1, window):
        end = min(start + window - 1, len(lines))
        text = _slice(lines, start, end)
        if text.strip():
            chunks.append(Chunk(path, "<text>", "text", start, end, text))
    return chunks


def chunk_source(path: str, source: str) -> list[Chunk]:
    if path.endswith(".py"):
        try:
            return chunk_python(path, source)
        except SyntaxError:
            return chunk_text(path, source)
    return chunk_text(path, source)


def load_sources(root: str) -> dict[str, str]:
    """Read text files under ``root`` as {repo-relative path: source}."""
    sources: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if os.path.splitext(name)[1].lower() not in TEXT_EXTENSIONS:
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            try:
                with open(full, encoding="utf-8") as handle:
                    sources[rel] = handle.read()
            except (OSError, UnicodeDecodeError):
                continue
    return sources


def chunk_sources(sources: dict[str, str]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(sources):
        chunks.extend(chunk_source(path, sources[path]))
    return chunks
