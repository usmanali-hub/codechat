"""CLI: index a directory and ask questions about it.

    python3 -m codechat path/to/repo --ask "how are invoices totalled?"
    python3 -m codechat path/to/repo            # index statistics
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from .qa import CodeChat


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="codechat",
        description="Ask questions about a codebase; answers cite "
                    "path#Lstart-Lend lines.")
    parser.add_argument("root", help="directory to index")
    parser.add_argument("--ask", metavar="QUESTION",
                        help="question to answer from the codebase")
    parser.add_argument("-k", type=int, default=3,
                        help="chunks to return (default 3)")
    args = parser.parse_args(argv)

    chat = CodeChat.from_directory(args.root)
    if not chat.chunks:
        print(f"no indexable files under {args.root}", file=sys.stderr)
        return 1
    if args.ask:
        print(chat.ask(args.ask, k=args.k).render())
        return 0
    kinds = Counter(c.kind for c in chat.chunks)
    files = len({c.path for c in chat.chunks})
    print(f"{files} files, {len(chat.chunks)} chunks: "
          + ", ".join(f"{kind}={count}" for kind, count in sorted(kinds.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
