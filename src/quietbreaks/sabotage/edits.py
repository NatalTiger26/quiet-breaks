"""Build a unified diff from exact text replacements, without touching the working tree.

An edit is {file, old, new}. Each `old` must occur exactly once in the file as it
stands after the earlier edits to the same file. The diff has a/ and b/ paths, so
`git apply` and `patched_copy` can use it.
"""

from __future__ import annotations

import difflib
from pathlib import Path

from quietbreaks.pipelines.base import find_root

NO_EOL = "\n\\ No newline at end of file\n"


class EditError(ValueError):
    def __init__(self, message: str, found: int):
        super().__init__(message)
        self.found = found  # how often the old text occurred (0 or 2 and more)


def build_patch(edits: list[dict], root: Path | None = None) -> str:
    root = root or find_root()
    by_file: dict[str, str] = {}
    for e in edits:
        path = e["file"]
        text = by_file.get(path, (root / path).read_text())
        n = text.count(e["old"])
        if n != 1:
            raise EditError(f"{path}: expected the old text exactly once, found {n}", n)
        by_file[path] = text.replace(e["old"], e["new"])
    chunks = []
    for path, new_text in by_file.items():
        old_text = (root / path).read_text()
        lines = difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
        # difflib leaves a last line without "\n" as it is. git needs the marker.
        chunks += [ln if ln.endswith("\n") else ln + NO_EOL for ln in lines]
    return "".join(chunks)
