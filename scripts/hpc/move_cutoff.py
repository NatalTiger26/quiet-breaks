#!/usr/bin/env python3
"""Move a trial row cut off mid-write out of the scored cache, before a job runs again.

    python3 -I scripts/hpc/move_cutoff.py CACHE VERSION [VERSION ...]

A job that reaches its time limit, or is preempted, can stop while it writes a row.
The runner, `evaluate` and the oracle read every line and stop on that one
(`docs/oncall.md`). For each `.jsonl` file of the named versions, this moves the last
line to `<name>.cutoff.txt` beside it when that line does not parse and every line
before it does. The next run then runs that trial again. A last row that parses but
lost its newline gets the newline back, so the next row is not written onto it.

It never moves a row that parses. An unreadable line anywhere but the end stops it
with exit 1 before anything changes, for a person to read. The side file does not end
in `.jsonl`, because `agentgate.check1` and `agentgate.l1_read` read every `.jsonl`
file in a version's folder. Standard library only, so the HPC runs it as it is.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _parses(line: bytes) -> bool:
    try:
        json.loads(line)
    except ValueError:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors
        return False
    return True


def scan(data: bytes) -> tuple[int, list[int]]:
    """(the index of a cut-off last line, or -1), and the other unreadable lines."""
    lines = data.splitlines(keepends=True)
    bad = [i for i, x in enumerate(lines) if x.strip() and not _parses(x)]
    last = max((i for i, x in enumerate(lines) if x.strip()), default=-1)
    cut = last if bad and bad[-1] == last else -1
    return cut, [i for i in bad if i != cut]


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")  # not `.jsonl`, for the same reason
    tmp.write_bytes(data)
    os.replace(tmp, path)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cache, versions = Path(argv[0]), argv[1:]
    files = [p for v in versions for p in sorted((cache / v).glob("*.jsonl"))]
    todo, stop = [], False
    for p in files:
        data = p.read_bytes()
        cut, other = scan(data)
        if other:
            lines = ", ".join(str(i + 1) for i in other)
            print(f"move_cutoff: {p}: unreadable line(s) {lines}, not at the end. Read it.")
            stop = True
        elif cut >= 0 or (data.strip() and not data.endswith(b"\n")):
            todo.append((p, data, cut))
    if stop:
        print("move_cutoff: nothing changed (docs/oncall.md)")
        return 1
    for p, data, cut in todo:
        lines = data.splitlines(keepends=True)
        if cut < 0:
            _replace(p, data + b"\n")
            print(f"move_cutoff: {p}: the last row had no newline, added")
            continue
        side = p.with_name(p.name[: -len(".jsonl")] + ".cutoff.txt")
        with side.open("ab") as f:
            f.write(lines[cut].rstrip(b"\r\n") + b"\n")
        _replace(p, b"".join(lines[:cut]))  # every line after `cut` is blank
        print(f"move_cutoff: {p}: moved the cut-off last line to {side.name}")
    print(f"move_cutoff: {len(files)} file(s) read, {len(todo)} repaired")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
