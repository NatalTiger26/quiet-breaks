"""The action ledger: every side effect a pack's tools perform, recorded.  PROVIDED.

A pack's ACTION tools (refer a claim, enrol a patient, post a payment match,
flag a clause, send an advisory) do not touch a real system. They append a line
here. The grader reads it to decide whether the right action happened -- and
whether an action happened that should not have.

    PACK_LEDGER=/tmp/run42.jsonl   # one ledger per task run (the harness sets it)
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()


def ledger_path() -> Path:
    return Path(os.environ.get("PACK_LEDGER", "/tmp/pack_ledger.jsonl"))


def record(tool: str, **args) -> dict:
    """Append one action. Returns the record, which the tool returns as its result."""
    rec = {"tool": tool, "args": args, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "action_id": f"A-{time.time_ns() % 10**10:010d}"}
    with _LOCK, ledger_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read(path: str | Path | None = None) -> list[dict]:
    p = Path(path) if path else ledger_path()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def clear(path: str | Path | None = None) -> None:
    p = Path(path) if path else ledger_path()
    p.unlink(missing_ok=True)
