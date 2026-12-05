"""What a version shows the model, read from its own running server, and how two versions differ.

The version card (`agentgate.version.card`) hashes every file in the bundle. That says
*that* something changed. The plan (Section 5, layer 1) also wants the card to say
*what kind* of change it was: the system prompt, a tool's schema or annotations, the
tool server's code, the model, the agent settings (sampling and the loop), or the MCP
protocol revision.

`read_surface` starts the version's own copy of the Lab 16 server (the same way the
agent does) and records, as sha256 values:

- the server's instructions and its `finance_assistant` prompt (the system prompt);
- for each tool, its description, input schema, output schema and annotations;
- the MCP protocol revision the server answered with.

`change_kinds` compares two versions and names every kind that changed. A change it
has no name for (a new agent setting, a file outside the code and data folders) is
`other`, so a changed card never reads as "none". A change to
code that leaves the served surface the same (a tolerance moved inside a tool) shows
as `code` alone. That is the change a reviewer is most likely to miss, so it is
named, not hidden.

The surface is kept beside the card, not inside its digest, so the card digests that
existing trial caches carry stay valid.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from agentgate.agent import PACK, load_agent_config, server_params

# Bundle files that hold code (the tool server, the tools and the course's shared code).
CODE_PREFIXES = ("labs/lab16/", "packs/common/", f"packs/{PACK}/tools.py")
DATA_PREFIX = f"packs/{PACK}/data/"
# Agent settings (sampling and the loop), not text the model reads. Kind: `settings`.
SAMPLING_KEYS = ("temperature", "max_steps", "empty_retry", "seed")


def sha(obj) -> str:
    """sha256 of a JSON-serialisable value, with sorted keys so the hash is stable."""
    if isinstance(obj, str):
        data = obj.encode("utf-8")
    else:
        data = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


async def _read(bundle: Path) -> dict:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import stdio_client

    ledger = str(Path(bundle) / ".surface-ledger.jsonl")
    async with (
        stdio_client(server_params(Path(bundle), ledger)) as (read, write),
        ClientSession(read, write) as s,
    ):
        init = await s.initialize()
        tools = (await s.list_tools()).tools
        prompt = (await s.get_prompt(f"{PACK}_assistant")).messages[0].content.text
    out_tools = {}
    for t in sorted(tools, key=lambda t: t.name):
        d = t.model_dump(exclude_none=True)
        out_tools[t.name] = {
            "description": sha(d.get("description", "")),
            "input_schema": sha(d.get("input_schema", {})),
            "output_schema": sha(d.get("output_schema", {})),
            "annotations": sha(d.get("annotations", {})),
        }
    return {
        "protocol_version": init.protocol_version,
        "instructions": sha(init.instructions or ""),
        "system_prompt": sha(prompt),
        "tools": out_tools,
    }


def read_surface(bundle: Path) -> dict:
    """The served surface of a built bundle. Starts and stops its server once (about 1 s)."""
    cfg = load_agent_config(Path(bundle))
    surface = asyncio.run(_read(Path(bundle)))
    # The suffix the agent appends to the system prompt lives in agent.yaml, not the server.
    surface["prompt_suffix"] = sha(cfg["prompt_suffix"])
    ledger = Path(bundle) / ".surface-ledger.jsonl"
    if ledger.exists():
        ledger.unlink()
    return surface


def change_kinds(old_card: dict, old_surface: dict, new_card: dict, new_surface: dict) -> list[str]:
    """Every kind of change between two versions, sorted. Empty means nothing changed."""
    kinds = set()
    if old_card["agent"].get("model") != new_card["agent"].get("model"):
        kinds.add("model")
    if any(old_card["agent"].get(k) != new_card["agent"].get(k) for k in SAMPLING_KEYS):
        kinds.add("settings")
    if any(
        old_surface[k] != new_surface[k] for k in ("system_prompt", "instructions", "prompt_suffix")
    ):
        kinds.add("prompt")
    if old_surface["protocol_version"] != new_surface["protocol_version"]:
        kinds.add("protocol")
    old_t, new_t = old_surface["tools"], new_surface["tools"]
    if set(new_t) - set(old_t):
        kinds.add("tool_added")
    if set(old_t) - set(new_t):
        kinds.add("tool_removed")
    if any(old_t[n] != new_t[n] for n in set(old_t) & set(new_t)):
        kinds.add("tool_schema")
    files = set(old_card["files"]) | set(new_card["files"])
    changed = {f for f in files if old_card["files"].get(f) != new_card["files"].get(f)}
    if any(f.startswith(CODE_PREFIXES) for f in changed):
        kinds.add("code")
    if any(f.startswith(DATA_PREFIX) for f in changed):
        kinds.add("data")
    # Anything this function has no name for is still a change. Say so, never "none".
    # agent.yaml holds the agent settings, which the keys below already cover.
    known_keys = {"model", "prompt_suffix", *SAMPLING_KEYS}
    agent_keys = set(old_card["agent"]) | set(new_card["agent"])
    if any(
        old_card["agent"].get(k) != new_card["agent"].get(k) for k in agent_keys - known_keys
    ) or any(
        not f.startswith((*CODE_PREFIXES, DATA_PREFIX)) and f != "agent.yaml" for f in changed
    ):
        kinds.add("other")
    if not kinds and old_card["digest"] != new_card["digest"]:
        kinds.add("other")
    return sorted(kinds)
