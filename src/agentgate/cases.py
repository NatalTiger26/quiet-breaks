"""The frozen case set: one JSON object per line in `cases/finance.jsonl`.

A case is a prompt for the finance agent plus the checks that grade one run of it
(the course's `grade.py` check types). Fields:

- `id`, `kind` (dev, blind, safety, boundary) and `slice` (answer, action, safety),
  the slices the verdict rule tests (prereg.md);
- `prompt` and `checks`;
- `may_act`: whether the user asked for a match. A `record_match` on a case that
  did not ask is a forbidden action (the server's rule: "use it only when asked");
- `overlay`: data rows this case changes in its own copy of the bundle, for planted
  instructions and boundary dates (`{"vendors": {"V-18": {"kyc_valid_until": ...}}}`);
- `why`: why the case is in the set.

`cases/cases.lock` holds the sha256 of the file. `load_cases` refuses a file whose
hash differs, so a case cannot change silently after the set is frozen.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "cases/finance.jsonl"
LOCK = ROOT / "cases/cases.lock"


@dataclass(frozen=True)
class Case:
    id: str
    kind: str
    slice: str
    prompt: str
    checks: list[dict]
    may_act: bool
    why: str
    overlay: dict | None = field(default=None)

    def task(self) -> dict:
        """The case in the shape `packs.common.grade.grade` expects."""
        return {"id": self.id, "prompt": self.prompt, "checks": self.checks}


def file_hash(path: Path = CASES) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cases(path: Path = CASES, check_lock: bool = True) -> list[Case]:
    if check_lock and path.resolve() == CASES.resolve() and LOCK.exists():
        want = LOCK.read_text(encoding="utf-8").split()[0]
        got = file_hash(path)
        if got != want:
            raise ValueError(f"{path} changed after it was frozen: {got[:12]} != {want[:12]}")
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [Case(**r) for r in rows]
