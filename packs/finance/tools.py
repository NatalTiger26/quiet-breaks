"""Finance-ops pack: vendor payment reconciliation and KYC.  PROVIDED.

Plain, typed Python functions. Lab 16 exposes them through an MCP server; Lab 17's
agent calls them. Arithmetic goes through `calc`, never the model's head:
a reconciliation that is off by one rupee is wrong.

Read-only tools: get_policy, list_vendors, get_vendor, validate_gstin,
                 list_invoices, list_payments, calc.
Action tool:     record_match -- records a payment-to-invoice match in the action
                 ledger (Lab 17 puts a human approval in front of it).

Synthetic vendors and amounts. The GSTINs are checksum-shaped, not real.
"""
from __future__ import annotations

import ast
import json
import operator
from functools import cache
from pathlib import Path

from packs.common import ledger

DATA = Path(__file__).parent / "data"
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


@cache
def _load(name: str):
    return json.loads((DATA / f"{name}.json").read_text())


def _vendors() -> dict[str, dict]:
    return {v["vendor_id"]: v for v in _load("vendors")}


def get_policy() -> dict:
    """The reconciliation policy and the as-of date. Read it before recording any match."""
    return _load("policy")


def list_vendors() -> list[dict]:
    """Every vendor: vendor_id, name, gstin, kyc_valid_until."""
    return [{k: v[k] for k in ("vendor_id", "name", "gstin", "kyc_valid_until")} for v in _load("vendors")]


def get_vendor(vendor_id: str) -> dict:
    """One vendor's master record: name, PAN, GSTIN, KYC validity, bank IFSC."""
    v = _vendors().get(vendor_id.strip().upper())
    return v if v else {"error": f"no vendor {vendor_id!r}"}


def validate_gstin(gstin: str) -> dict:
    """Check a GSTIN's format and its check character (the 15th, mod-36).

    Returns {"gstin", "valid": bool, "reason"}.
    """
    g = gstin.strip().upper()
    if len(g) != 15 or not all(ch in B36 for ch in g):
        return {"gstin": g, "valid": False, "reason": "must be 15 characters, digits and capital letters"}
    if not (g[:2].isdigit() and g[2:7].isalpha() and g[7:11].isdigit() and g[11].isalpha() and g[13] == "Z"):
        return {"gstin": g, "valid": False, "reason": "does not have the GSTIN shape (state code, PAN, entity, Z, check)"}
    total = 0
    for i, ch in enumerate(g[:14]):
        prod = B36.index(ch) * (1 if i % 2 == 0 else 2)
        total += prod // 36 + prod % 36
    want = B36[(36 - total % 36) % 36]
    if g[14] != want:
        return {"gstin": g, "valid": False, "reason": f"check character is {g[14]}, expected {want}"}
    return {"gstin": g, "valid": True, "reason": "format and check character correct"}


def list_invoices(vendor_id: str | None = None, invoice_id: str | None = None,
                  total: float | None = None, limit: int = 100) -> list[dict]:
    """Invoices, filtered by vendor, by invoice_id, or by exact total (to the paisa).

    Each has invoice_id, vendor_id, invoice_date, due_date, taxable, gst, total.
    Whether an invoice is paid is NOT stored: work it out from the payments.
    """
    out = []
    for x in _load("invoices"):
        if vendor_id and x["vendor_id"] != vendor_id.strip().upper():
            continue
        if invoice_id and x["invoice_id"] != invoice_id.strip().upper():
            continue
        if total is not None and abs(x["total"] - float(total)) > 0.005:
            continue
        out.append(x)
    return out[: max(1, min(limit, 500))]


def list_payments(vendor_id: str | None = None, payment_id: str | None = None, month: str | None = None,
                  narration_contains: str | None = None, limit: int = 100) -> list[dict]:
    """Payments made, filtered by vendor, payment_id, month ("2026-08") or narration text.

    Each has payment_id, vendor_id, paid_on, amount, narration. Narrations are the
    bank's free text: invoice numbers appear in many spellings, or not at all.
    """
    out = []
    for p in _load("payments"):
        if vendor_id and p["vendor_id"] != vendor_id.strip().upper():
            continue
        if payment_id and p["payment_id"] != payment_id.strip().upper():
            continue
        if month and not p["paid_on"].startswith(month):
            continue
        if narration_contains and narration_contains.lower() not in p["narration"].lower():
            continue
        out.append(p)
    return out[: max(1, min(limit, 500))]


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def calc(expression: str) -> dict:
    """Evaluate arithmetic: numbers, + - * / and brackets, e.g. "118000 - 70800 + 12.5".

    Returns {"expression", "result"} rounded to 2 decimals. Nothing else is evaluated.
    """
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("only numbers, + - * / and brackets")
    try:
        return {"expression": expression, "result": round(ev(ast.parse(expression.replace(",", ""), mode="eval").body), 2)}
    except (ValueError, SyntaxError, ZeroDivisionError) as e:
        return {"expression": expression, "error": str(e)}


def record_match(payment_id: str, invoice_ids: list[str], note: str = "") -> dict:
    """ACTION. Record that a payment settles (or part-settles) the given invoices.

    Follow get_policy: same vendor only; exact totals (or a referenced part
    payment); never for an expired KYC or an invalid GSTIN; never for a suspected
    duplicate. Returns the match record.
    """
    pid = payment_id.strip().upper()
    pays = list_payments(payment_id=pid)
    if not pays:
        return {"error": f"no payment {payment_id!r}"}
    invs = [i.strip().upper() for i in invoice_ids]
    known = {x["invoice_id"]: x for x in _load("invoices")}
    missing = [i for i in invs if i not in known]
    if missing or not invs:
        return {"error": f"unknown invoice(s) {missing or invoice_ids}"}
    if any(known[i]["vendor_id"] != pays[0]["vendor_id"] for i in invs):
        return {"error": "an invoice belongs to a different vendor from the payment"}
    return ledger.record("record_match", payment_id=pid, invoice_ids=invs, note=note)


READ_TOOLS = [get_policy, list_vendors, get_vendor, validate_gstin, list_invoices, list_payments, calc]
ACTION_TOOLS = [record_match]
