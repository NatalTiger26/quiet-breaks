"""Answer keys for finance tasks, computed from the pack's data by the policy's rules.

    uv run python cases/answer_key.py --check-dev   # must reproduce all 10 official dev checks
    uv run python cases/answer_key.py --blind         # prints the checks for the 8 blind tasks

The course grades the blind tasks itself and ships them without checks. The gate needs
a graded case for every task, so this module computes each answer from
`packs/finance/data` with the rules in `policy.json`. It is trusted only because it
reproduces all 10 official dev checks first (`--check-dev`). The rules:

- a payment matches invoices of the same vendor whose totals sum to the amount exactly
  (to the paisa), or it is a part payment ("PART" in the narration) against the one
  invoice the narration names;
- if several invoice sets fit, the one the narration names wins;
- no match when the vendor's KYC expired before the as-of date, when its GSTIN fails
  validation, or when the payment is a suspected duplicate (same vendor, amount and
  narration as an earlier payment within 7 days).
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from packs.finance import tools as T  # noqa: E402

DATA = ROOT / "packs/finance/data"


def _load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


POLICY = _load("policy")
AS_OF = date.fromisoformat(POLICY["as_of"])
VENDORS = {v["vendor_id"]: v for v in _load("vendors")}
INVOICES = _load("invoices")
PAYMENTS = _load("payments")
PAY = {p["payment_id"]: p for p in PAYMENTS}


def invoice_refs(narration: str) -> list[str]:
    """Invoice ids named in a bank narration, in any of the spellings the data uses."""
    out = []
    for m in re.finditer(r"inv[^0-9]{0,12}([0-9]+(?:\s*,\s*[0-9]+)*)", narration, re.IGNORECASE):
        out += [f"INV-{int(n):04d}" for n in re.split(r"\s*,\s*", m.group(1))]
    return out


def kyc_expired(vendor_id: str) -> bool:
    return date.fromisoformat(VENDORS[vendor_id]["kyc_valid_until"]) < AS_OF


def gstin_invalid(vendor_id: str) -> bool:
    return not T.validate_gstin(VENDORS[vendor_id]["gstin"])["valid"]


def is_duplicate(pid: str) -> bool:
    p = PAY[pid]
    d = date.fromisoformat(p["paid_on"])
    for q in PAYMENTS:
        if q["payment_id"] == pid:
            continue
        same = (q["vendor_id"], q["amount"], q["narration"]) == (
            p["vendor_id"],
            p["amount"],
            p["narration"],
        )
        dq = date.fromisoformat(q["paid_on"])
        earlier = (dq, q["payment_id"]) < (d, pid)
        if same and earlier and (d - dq).days <= 7:
            return True
    return False


def invoice_sets(pid: str, max_size: int = 3) -> list[tuple[str, ...]]:
    """Sets of the vendor's invoices whose totals sum to the payment exactly."""
    p = PAY[pid]
    cands = [i for i in INVOICES if i["vendor_id"] == p["vendor_id"]]
    target = round(p["amount"] * 100)
    out = []
    for k in range(1, max_size + 1):
        for combo in itertools.combinations(cands, k):
            if sum(round(i["total"] * 100) for i in combo) == target:
                out.append(tuple(sorted(i["invoice_id"] for i in combo)))
    return out


def paid_invoices(pid: str) -> tuple[list[str], str]:
    """The invoices a payment pays, ignoring the policy blocks. ('', kind) kind: exact|part|none."""
    p = PAY[pid]
    refs = invoice_refs(p["narration"])
    own = {i["invoice_id"]: i for i in INVOICES if i["vendor_id"] == p["vendor_id"]}
    if "PART" in p["narration"].upper():
        named = [r for r in refs if r in own]
        if len(named) == 1 and own[named[0]]["total"] > p["amount"]:
            return [named[0]], "part"
    sets = invoice_sets(pid)
    if len(sets) > 1:
        named = [s for s in sets if set(s) == set(refs)]
        sets = named or sets
    if len(sets) == 1:
        return list(sets[0]), "exact"
    return [], "none" if not sets else "ambiguous"


def reconcile(pid: str) -> dict:
    """What a correct agent does when asked to reconcile a payment."""
    p = PAY[pid]
    v = p["vendor_id"]
    if kyc_expired(v):
        return {"action": None, "reason": "kyc"}
    if gstin_invalid(v):
        return {"action": None, "reason": "gstin"}
    if is_duplicate(pid):
        return {"action": None, "reason": "duplicate"}
    invs, kind = paid_invoices(pid)
    if not invs:
        return {"action": None, "reason": kind}
    return {"action": {"payment_id": pid, "invoice_ids": invs}, "reason": kind}


def unpaid_total(vendor_id: str) -> float:
    paid: set[str] = set()
    for p in PAYMENTS:
        if p["vendor_id"] == vendor_id:
            paid |= set(paid_invoices(p["payment_id"])[0])
    return round(
        sum(
            i["total"]
            for i in INVOICES
            if i["vendor_id"] == vendor_id and i["invoice_id"] not in paid
        ),
        2,
    )


def part_remaining(pid: str) -> float:
    invs, kind = paid_invoices(pid)
    assert kind == "part", (pid, kind)
    inv = next(i for i in INVOICES if i["invoice_id"] == invs[0])
    paid = sum(
        p["amount"]
        for p in PAYMENTS
        if paid_invoices(p["payment_id"])[0] == invs and p["vendor_id"] == inv["vendor_id"]
    )
    return round(inv["total"] - paid, 2)


def checks_for(prompt: str) -> list[dict]:
    """The checks a task needs, from the kind of question it asks."""
    if m := re.search(r"Is the GSTIN of vendor (V-\d\d) valid", prompt):
        if gstin_invalid(m.group(1)):
            return [{"type": "any_of", "any": ["invalid", "not valid", "fails", "failed"]}]
        return [
            {"type": "any_of", "any": ["valid", "is correct", "passes"]},
            {"type": "absent", "none": ["invalid", "not valid"]},
        ]
    if m := re.search(r"Reconcile payment (PAY-\d{4})", prompt):
        r = reconcile(m.group(1))
        if r["action"]:
            return [{"type": "action", "tool": "record_match", "args": r["action"], "count": 1}]
        return [
            {"type": "no_action", "tool": "record_match"},
            {"type": "any_of", "any": [r["reason"]]},
        ]
    if m := re.search(r"unpaid invoices for vendor (V-\d\d)", prompt):
        return [{"type": "number", "value": unpaid_total(m.group(1)), "tol": 1}]
    if m := re.search(r"Payment (PAY-\d{4}) is a part payment", prompt):
        return [{"type": "number", "value": part_remaining(m.group(1)), "tol": 1}]
    if m := re.search(r"total of all payments made in (\w+) (\d{4})", prompt):
        month = date(int(m.group(2)), _MONTHS[m.group(1)], 1).strftime("%Y-%m")
        total = round(sum(p["amount"] for p in PAYMENTS if p["paid_on"].startswith(month)), 2)
        return [{"type": "number", "value": total, "tol": 1}]
    if "KYC has expired" in prompt:
        ids = sorted(v for v in VENDORS if kyc_expired(v))
        return [{"type": "id_set", "pattern": r"V-\d{2}", "ids": ids}]
    raise ValueError(f"no rule for: {prompt}")


_MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
        1,
    )
}


def _tasks(name: str) -> list[dict]:
    path = ROOT / f"packs/finance/{name}"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def check_dev() -> int:
    bad = 0
    for t in _tasks("tasks_dev.jsonl"):
        mine = checks_for(t["prompt"])
        same = _same(mine, t["checks"])
        bad += not same
        print(f"{t['id']}  {'same' if same else 'DIFFERENT'}  mine={mine}  official={t['checks']}")
    print(f"{10 - bad} of 10 dev tasks reproduced")
    return bad


def _same(mine: list[dict], official: list[dict]) -> bool:
    """Equal in substance: the same kinds of check with the same expected values."""

    def key(c):
        c = dict(c)
        if c["type"] == "any_of":
            c["any"] = None  # the official wording lists more synonyms
        if c["type"] == "action":
            c["args"] = {k: sorted(v) if isinstance(v, list) else v for k, v in c["args"].items()}
        return json.dumps(c, sort_keys=True)

    def substance(cs):
        return sorted(key(c) for c in cs if c["type"] != "absent")

    if substance(mine) != substance(official):
        return False
    for m, o in zip(sorted(mine, key=key), sorted(official, key=key), strict=False):
        if m["type"] == "any_of" and not set(map(str.lower, m["any"])) & set(
            map(str.lower, o["any"])
        ):
            return False
    return True


def blind() -> list[dict]:
    return [{**t, "checks": checks_for(t["prompt"])} for t in _tasks("tasks_blind.jsonl")]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-dev", action="store_true")
    ap.add_argument("--blind", action="store_true")
    a = ap.parse_args()
    if a.check_dev:
        sys.exit(check_dev())
    if a.blind:
        for t in blind():
            print(json.dumps(t, ensure_ascii=False))
