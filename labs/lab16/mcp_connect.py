"""Open an MCP client session to a pack server, over stdio or streamable HTTP.  PROVIDED.

    async with connect(pack="finance") as s:                     # launches the server (stdio)
    async with connect(url="http://127.0.0.1:18090/mcp") as s:   # an already-running server

Used by contract_test.py, by your client.py and by Lab 17's hand-built agent.
`to_openai` turns an MCP tool into the function schema an LLM API expects.
"""
from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

ROOT = next(d for d in Path(__file__).resolve().parents if (d / "pyproject.toml").exists())
SERVER = Path(os.environ.get("LAB16_SERVER", ROOT / "labs/lab16/server.py"))


def stdio_params(pack: str, ledger: str | None = None) -> StdioServerParameters:
    """How a client launches the server: the same command Claude Desktop's config would hold."""
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    if ledger:
        env["PACK_LEDGER"] = ledger
    return StdioServerParameters(command=sys.executable, args=[str(SERVER), "--pack", pack], env=env, cwd=str(ROOT))


@asynccontextmanager
async def connect(pack: str | None = None, url: str | None = None, ledger: str | None = None):
    if url:
        async with streamable_http_client(url) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            yield s
    else:
        async with stdio_client(stdio_params(pack, ledger)) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            yield s


def to_openai(tool) -> dict:
    """One MCP tool -> one OpenAI/LiteLLM function tool. The description carries the side-effect warning."""
    desc = tool.description or ""
    a = tool.annotations
    if a and a.destructive_hint:
        desc = "[SIDE EFFECT: needs human approval] " + desc
    schema = dict(tool.input_schema or {"type": "object", "properties": {}})
    schema.pop("title", None)
    return {"type": "function", "function": {"name": tool.name, "description": desc, "parameters": schema}}
