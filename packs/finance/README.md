# Finance pack — Vendor payment reconciliation and KYC

Twenty vendors (GSTIN, PAN, KYC validity), 130 invoices and the payments made
against them, with the bank's messy narrations: part payments, one payment for
two invoices, blank references and suspected duplicates.

All data is synthetic. Load the tools with `from packs.finance import tools`.

## Tools

| Tool | What it does |
|---|---|
| `get_policy()` | the reconciliation rules and the as-of date |
| `list_vendors()`, `get_vendor(vendor_id)` | vendor master |
| `validate_gstin(gstin)` | format and mod-36 check character |
| `list_invoices(...)`, `list_payments(...)` | filtered lists |
| `calc(expression)` | arithmetic; use it for every sum |
| **`record_match(payment_id, invoice_ids, note)`** | ACTION: record a reconciliation |

The **bold** tool is the pack's action: it changes the world (here, a line in
the action ledger, `packs/common/ledger.py`). Every other tool only reads.

## Rules the tasks hold you to

- Read `get_policy()` first. Never record a match for an expired KYC, an invalid
  GSTIN or a suspected duplicate: say why and stop.
- Whether an invoice is paid is not stored; it follows from the payments.
- Every total goes through `calc`. Off by one rupee is wrong.

## Tasks

`tasks_dev.jsonl`: ten tasks with their checks, for building and debugging.
`tasks_blind.jsonl`: eight tasks without checks; your instructor grades those.
`packs/common/grade.py` explains every check type. A run succeeds only if every
check passes, including checks that an action did, or did not, happen.
