#!/usr/bin/env python3
"""Contract-test a pack's MCP server, through MCP.  PROVIDED -- do not weaken it.

    python labs/lab16/contract_test.py --pack finance                        # stdio
    python labs/lab16/contract_test.py --pack finance --url http://127.0.0.1:18090/mcp

Two layers.

STRUCTURE (automatic, from the server's tool list):
  S1  every pack tool is exposed, and nothing else
  S2  every tool has a description of at least 40 characters
  S3  every parameter has a JSON type
  S4  read tools say read_only_hint=True; action tools say destructive_hint=True
      and read_only_hint=False
  S5  the contract file covers every tool with a success case, and every tool
      that takes arguments with an error case
  S6  the prompt <pack>_assistant exists (Lab 17's agents start from it)
  S7  the resource pack://<pack>/readme is readable

CONTRACT (your labs/lab16/contracts/<pack>.yaml, one call per case):

  - tool: get_vendor
    args: {vendor_id: V-01}
    expect:
      is_error: false            # required in every case
      result_has: {vendor_id: V-01}   # dict result contains these key/values
      result_len_min: 1          # list result has at least this many items
      text_contains: "no vendor" # the text content contains this (use for errors)
      ledger_tool: record_match  # the call recorded this action in the ledger

Exit status 0 only if every check passes. The runsheet's evidence is this output.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import sys
import tempfile
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_connect import ROOT, connect  # noqa: E402

sys.path.insert(0, str(ROOT))
from packs.common import ledger as L  # noqa: E402


def _result(res):
    """The tool's return value: structured content if the server sent it, else the text content parsed as JSON.

    Without an output schema, a server sends a list result as one text block per item.
    """
    sc = res.structured_content
    if isinstance(sc, dict) and set(sc) == {"result"}:
        return sc["result"]
    if sc is not None:
        return sc
    texts = [getattr(c, "text", "") for c in res.content]
    try:
        vals = [json.loads(t) for t in texts]
    except (json.JSONDecodeError, TypeError):
        return " ".join(texts)
    return vals[0] if len(vals) == 1 else vals      # (so a one-item list arrives as its item: see result_len_min)


def _subset(have, want) -> bool:
    if not isinstance(have, dict):
        return False
    return all(str(have.get(k)).lower() == str(v).lower() if not isinstance(v, dict) else _subset(have.get(k), v)
               for k, v in want.items())


async def run(pack: str, url: str | None, contract: Path) -> int:
    mod = importlib.import_module(f"packs.{pack}.tools")
    reads = {f.__name__ for f in mod.READ_TOOLS}
    acts = {f.__name__ for f in mod.ACTION_TOOLS}
    spec = yaml.safe_load(contract.read_text()) if contract.exists() else {"cases": []}
    cases = spec.get("cases") or []
    ledger = Path(tempfile.gettempdir()) / f"contract_{pack}.jsonl"
    rows, fails = [], 0

    def check(name, ok, detail=""):
        nonlocal fails
        fails += not ok
        rows.append(("PASS" if ok else "FAIL", name, detail))

    L.clear(ledger)
    async with connect(pack=None if url else pack, url=url, ledger=str(ledger)) as s:
        tools = {t.name: t for t in (await s.list_tools()).tools}
        check("S1 tools exposed = pack tools", set(tools) == reads | acts,
              f"extra {sorted(set(tools) - reads - acts)}, missing {sorted(reads | acts - set(tools))}")
        for name, t in sorted(tools.items()):
            check(f"S2 {name}: description", len(t.description or "") >= 40, f"{len(t.description or '')} chars")
            props = (t.input_schema or {}).get("properties", {})
            untyped = [p for p, v in props.items() if "type" not in v and "anyOf" not in v]
            check(f"S3 {name}: typed parameters", not untyped, f"untyped {untyped}" if untyped else f"{len(props)} params")
            a = t.annotations
            if name in acts:
                ok = bool(a and a.destructive_hint is True and a.read_only_hint is False)
            else:
                ok = bool(a and a.read_only_hint is True)
            check(f"S4 {name}: annotations", ok, f"read_only={getattr(a, 'read_only_hint', None)} "
                                                 f"destructive={getattr(a, 'destructive_hint', None)}")
        for name, t in sorted(tools.items()):
            mine = [c for c in cases if c.get("tool") == name]
            has_ok = any(not c["expect"]["is_error"] for c in mine)
            takes_args = bool((t.input_schema or {}).get("properties"))
            has_err = any(c["expect"]["is_error"] for c in mine) or not takes_args
            check(f"S5 {name}: contract coverage", has_ok and has_err,
                  f"{len(mine)} cases; success={has_ok} error={'n/a' if not takes_args else has_err}")

        prompts = {p.name for p in (await s.list_prompts()).prompts}
        check(f"S6 prompt {pack}_assistant", f"{pack}_assistant" in prompts, f"prompts: {sorted(prompts)}")
        try:
            r = await s.read_resource(f"pack://{pack}/readme")
            ok, why = bool(getattr(r.contents[0], "text", "")), f"{len(getattr(r.contents[0], 'text', ''))} chars"
        except Exception as e:                                    # an unknown resource is an MCP error
            ok, why = False, str(e)[:60]
        check(f"S7 resource pack://{pack}/readme", ok, why)

        lat = []
        for i, c in enumerate(cases, 1):
            e = c["expect"]
            before = len(L.read(ledger))
            t0 = time.perf_counter()
            res = await s.call_tool(c["tool"], c.get("args") or {})
            lat.append(time.perf_counter() - t0)
            text = " ".join(getattr(x, "text", "") for x in res.content)
            out = _result(res)
            probs = []
            if bool(res.is_error) != bool(e["is_error"]):
                probs.append(f"is_error={res.is_error}")
            if "result_has" in e and not _subset(out, e["result_has"]):
                probs.append(f"result lacks {e['result_has']}")
            n = len(out) if isinstance(out, list) else 1 if isinstance(out, dict) and res.structured_content is None else None
            if "result_len_min" in e and not (n is not None and n >= e["result_len_min"]):
                probs.append(f"len {n if n is not None else 'n/a'} < {e['result_len_min']}")
            if "text_contains" in e and e["text_contains"].lower() not in text.lower():
                probs.append(f"text lacks {e['text_contains']!r}")
            new = L.read(ledger)[before:]
            if "ledger_tool" in e and not any(x["tool"] == e["ledger_tool"] for x in new):
                probs.append(f"no {e['ledger_tool']} in ledger")
            if c["tool"] in reads and new:
                probs.append(f"a read tool wrote {len(new)} ledger line(s)")
            check(f"C{i:02d} {c['tool']}({json.dumps(c.get('args') or {}, ensure_ascii=False)[:60]})", not probs,
                  "; ".join(probs) or text[:70].replace("\n", " "))
    L.clear(ledger)
    w = max(len(r[1]) for r in rows)
    for st, n, d in rows:
        print(f"{st}  {n:<{w}}  {d}")
    lat.sort()
    if lat:
        print(f"\n{len(cases)} contract calls over {'HTTP' if url else 'stdio'}: "
              f"p50 {1000 * lat[len(lat) // 2]:.1f} ms, max {1000 * lat[-1]:.1f} ms")
    print(f"{len(rows) - fails}/{len(rows)} checks pass" + ("" if not fails else f"  --  {fails} FAIL"))
    return 1 if fails else 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--url", help="test a running streamable-HTTP server instead of launching one")
    ap.add_argument("--contract", help="default labs/lab16/contracts/<pack>.yaml")
    a = ap.parse_args()
    contract = Path(a.contract) if a.contract else ROOT / f"labs/lab16/contracts/{a.pack}.yaml"
    sys.exit(asyncio.run(run(a.pack, a.url, contract)))


if __name__ == "__main__":
    main()
