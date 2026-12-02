"""Build a catalogue patch from exact text replacements, without touching the working tree.

    uv run python scripts/mkpatch.py catalogue/sabotages/SAB-0002.patch < edits.yaml

edits.yaml is a list of {file, old, new}. Each `old` must occur exactly once in
the current file. The patch is a unified diff with a/ and b/ paths, so
`git apply` and `patched_copy` can use it.
"""

from __future__ import annotations

import difflib
import sys
from pathlib import Path

import yaml

from quietbreaks.pipelines.base import find_root


def build(edits: list[dict]) -> str:
    root = find_root()
    by_file: dict[str, str] = {}
    for e in edits:
        path = e["file"]
        text = by_file.get(path, (root / path).read_text())
        n = text.count(e["old"])
        if n != 1:
            raise SystemExit(f"{path}: expected the old text exactly once, found {n}")
        by_file[path] = text.replace(e["old"], e["new"])
    chunks = []
    for path, new_text in by_file.items():
        old_text = (root / path).read_text()
        chunks.append(
            "".join(
                difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=f"a/{path}",
                    tofile=f"b/{path}",
                )
            )
        )
    return "".join(chunks)


def main() -> None:
    out = Path(sys.argv[1])
    edits = yaml.safe_load(sys.stdin.read())
    patch = build(edits)
    if not patch:
        raise SystemExit("no change")
    out.write_text(patch)
    print(f"wrote {out} ({sum(1 for line in patch.splitlines() if line[:1] in '+-')} +/- lines)")


if __name__ == "__main__":
    main()
