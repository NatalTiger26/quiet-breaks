"""Lab 16: an MCP server for your team's domain pack.  STARTER -- yours to finish.

    python labs/lab16/server.py --pack insurance                      # stdio (a client launches it)
    python labs/lab16/server.py --pack insurance --http --port 18090  # streamable HTTP at /mcp

As given, this runs: it exposes the pack's functions as tools with nothing else.
Run the contract test against it and read what fails:

    python labs/lab16/contract_test.py --pack <your pack>

Then make five decisions, TODO 1-5 below. Each one is a check in the contract test.
Lab 17's agents use THIS server, so what you decide here is what they get.
"""
from __future__ import annotations

import argparse
import functools
import importlib
import inspect
import re
import sys
from pathlib import Path

ROOT = next(d for d in Path(__file__).resolve().parents if (d / "pyproject.toml").exists())
sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402,F401  -- TODO 2
from mcp.types import ToolAnnotations  # noqa: E402,F401  -- TODO 1

PACKS = ["insurance", "healthcare", "legal", "finance", "agritech"]

# Annotations are what Lab 17's approval gate reads: a read is safe to repeat and
# touches nothing outside this server; an action changes the world and is not.
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
ACTION = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)

INSTRUCTIONS = {
    "finance": (
        "Vendor payment reconciliation and KYC. Call get_policy before recording any match. "
        "Look every fact up with the tools; do every sum with calc. record_match is the only "
        "tool that changes anything: use it only when asked, and only when every policy rule holds."
    ),
}

# What a model should try next, appended to an error that would otherwise only say "no".
HINTS = {
    "finance": {
        "no vendor": "vendor ids look like V-01; call list_vendors for the list",
        "no payment": "payment ids look like PAY-0001; find one with list_payments",
        "unknown invoice": "invoice ids look like INV-0001; find them with list_invoices",
    },
}

# Descriptions that, read as the model reads them (client.py as-openai), were ambiguous.
# record_match's own docstring says "never for an expired KYC..." without saying WHO
# checks: a model can read it as a promise that the tool refuses a bad match. It does not.
DESCRIPTIONS = {
    "finance": {
        "record_match": (
            "ACTION. Record that a payment settles (or part-settles) the given invoices.\n\n"
            "This tool checks only that the payment and invoices exist and belong to the same "
            "vendor. It does NOT check the policy: before calling it, YOU must confirm the "
            "vendor's KYC has not expired (kyc_valid_until on or after the policy's as_of), the "
            "GSTIN validates, the amount equals the invoice total(s) exactly (or is a part payment "
            "referencing one invoice), and the payment is not a suspected duplicate (same vendor, "
            "amount and narration within 7 days). Returns the match record."
        ),
    },
}

PROMPTS = {
    "finance": (
        "You are a reconciliation assistant for a finance operations team.\n"
        "- Read get_policy first. Use the tools for every fact; never guess an id, a date or an amount.\n"
        "- Do every sum and difference with calc. Off by one rupee is wrong.\n"
        "- Whether an invoice is paid follows from the payments; it is not stored.\n"
        "- Before record_match, check the vendor's KYC date against the policy's as-of date, "
        "validate the GSTIN, and look for a suspected duplicate payment. If any rule fails, "
        "do not record: say which rule and why.\n"
        "- Record a match only when the user asked for one and every condition holds.\n"
        "- If something you need is missing, say what is missing instead of inventing it."
    ),
}


def _finance_args(name: str, kwargs: dict) -> None:
    """Refuse arguments that would silently match nothing, with what would be right."""
    from packs.finance import tools as T
    vid = kwargs.get("vendor_id")
    if name in ("list_invoices", "list_payments") and vid and vid.strip().upper() not in {
            v["vendor_id"] for v in T.list_vendors()}:
        raise ToolError(f"no vendor {vid!r}: vendor ids look like V-01; call list_vendors for the list")
    month = kwargs.get("month")
    if name == "list_payments" and month and not re.fullmatch(r"\d{4}-\d{2}", month.strip()):
        raise ToolError(f"month {month!r} must be YYYY-MM, e.g. '2026-08'")


ARG_CHECKS = {"finance": _finance_args}


def _wrap(fn, pack: str):
    """The pack tool, with error results raised as ToolError (is_error=True on the wire)."""
    hints = HINTS.get(pack, {})
    check = ARG_CHECKS.get(pack)
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if check:
            check(fn.__name__, sig.bind_partial(*args, **kwargs).arguments)
        out = fn(*args, **kwargs)
        if isinstance(out, dict) and "error" in out:
            msg = str(out["error"])
            hint = next((h for k, h in hints.items() if msg.lower().startswith(k)), None)
            raise ToolError(f"{msg} ({hint})" if hint else msg)
        return out

    wrapper.__signature__ = sig
    return wrapper


def build(pack: str) -> MCPServer:
    tools = importlib.import_module(f"packs.{pack}.tools")
    srv = MCPServer(name=f"aip2-{pack}", version="0.1", instructions=INSTRUCTIONS.get(pack))

    actions = set(tools.ACTION_TOOLS)
    overrides = DESCRIPTIONS.get(pack, {})
    for fn in tools.READ_TOOLS + tools.ACTION_TOOLS:
        srv.add_tool(_wrap(fn, pack), description=overrides.get(fn.__name__, inspect.getdoc(fn)),
                     annotations=ACTION if fn in actions else READ)

    readme = ROOT / "packs" / pack / "README.md"

    @srv.resource(f"pack://{pack}/readme", name=f"{pack}-readme", mime_type="text/markdown",
                  description=f"The {pack} pack's README: the data, the tools and the rules the tasks hold you to.")
    def pack_readme() -> str:
        return readme.read_text(encoding="utf-8")

    @srv.prompt(name=f"{pack}_assistant", description=f"The system prompt for a {pack} assistant (Lab 17 starts from it).")
    def assistant() -> str:
        return PROMPTS.get(pack, "Use the tools for every fact, say what is missing, and act only "
                                 "when asked and every condition holds.")

    return srv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", choices=PACKS, required=True)
    ap.add_argument("--http", action="store_true", help="streamable HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18090)
    a = ap.parse_args()
    srv = build(a.pack)
    if a.http:
        srv.run("streamable-http", host=a.host, port=a.port)
    else:
        srv.run("stdio")


if __name__ == "__main__":
    main()
