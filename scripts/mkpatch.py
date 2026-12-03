"""Build a catalogue patch from exact text replacements, without touching the working tree.

    uv run python scripts/mkpatch.py catalogue/sabotages/SAB-0002.patch < edits.yaml

edits.yaml is a list of {file, old, new}. Each `old` must occur exactly once in
the current file. The patch is a unified diff with a/ and b/ paths, so
`git apply` and `patched_copy` can use it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from quietbreaks.sabotage.edits import build_patch as build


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
