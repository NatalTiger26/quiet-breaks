"""The finance agent under test: the course's Lab 17 loop, finished.

`labs/lab17/agent_loop.py` is the course starter with five TODOs. This module is the
same loop with them done, plus three things the gate needs:

- the server is started from a *version bundle* (a directory holding `packs/`,
  `labs/lab16/server.py` and `agent.yaml`), so a planted defect in a temporary copy
  of the bundle is what the agent sees;
- sampling settings (temperature, seed, step limit) come from the bundle's
  `agent.yaml`, so a change to them is a version change like any other;
- `complete` can be replaced by a fake model in tests, so no test calls an LLM;
- `empty_retry` (off in v0) is Lab 17's nudge (`AGENT_EMPTY_RETRY`): an empty final
  reply gets one "give your final answer" message and one more model call.

TODO 1: which tools need a human is read from the tools' annotations
(`destructive_hint`), never from a list of names.
TODO 2: one model call per step, counted in `Usage`.
TODO 3: the assistant message goes back into the history with its tool_calls.
TODO 4: no tool calls means the reply is the final answer.
TODO 5: each tool call is parsed, approved if it has side effects, run through MCP,
and its result appended as a tool message. Denials and bad JSON go back to the model.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import yaml
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "labs/lab16", ROOT / "labs/lab17"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from agent_common import AS_OF, Usage, resolve  # noqa: E402  (sets litellm's offline cost map)
from mcp_connect import to_openai  # noqa: E402

PACK = "finance"
# The course's answer-format suffix (labs/lab17/agent_common.system_prompt), kept
# in agent.yaml so it can be versioned. This is its default text.
DEFAULT_SUFFIX = (
    "Today is {as_of}. Work step by step with the tools, then give a short final answer that "
    "states the facts and numbers asked for, with the IDs involved. Answer in the language of "
    "the question."
)

EMPTY_NUDGE = "Your reply was empty. Give your final answer to the question now."

Complete = Callable[..., Awaitable[Any]]


def load_agent_config(bundle: Path) -> dict:
    """The agent-side settings of a version: model, sampling and the prompt suffix."""
    cfg = yaml.safe_load((bundle / "agent.yaml").read_text(encoding="utf-8"))
    cfg.setdefault("prompt_suffix", DEFAULT_SUFFIX)
    cfg.setdefault("max_steps", 12)
    cfg.setdefault("temperature", None)
    cfg.setdefault("empty_retry", False)
    return cfg


def server_params(bundle: Path, ledger: str) -> StdioServerParameters:
    """Start the bundle's own copy of the Lab 16 server, with its own ledger."""
    env = {**os.environ, "PYTHONPATH": str(bundle), "PACK_LEDGER": ledger}
    return StdioServerParameters(
        command=sys.executable,
        args=[str(bundle / "labs/lab16/server.py"), "--pack", PACK],
        env=env,
        cwd=str(bundle),
    )


def _msg_dict(msg: Any) -> dict:
    """An assistant message as a plain dict, keeping its tool calls (TODO 3)."""
    calls = getattr(msg, "tool_calls", None) or []
    out: dict = {"role": "assistant", "content": getattr(msg, "content", None) or ""}
    if calls:
        out["tool_calls"] = [c.model_dump() if hasattr(c, "model_dump") else c for c in calls]
    return out


def _call_parts(call: Any) -> tuple[str, str, str]:
    if isinstance(call, dict):
        return call["id"], call["function"]["name"], call["function"].get("arguments") or "{}"
    return call.id, call.function.name, call.function.arguments or "{}"


def _result_text(res: Any) -> str:
    parts = [getattr(c, "text", "") for c in (res.content or [])]
    return "\n".join(p for p in parts if p) or json.dumps(getattr(res, "structured_content", None))


async def run(
    prompt: str,
    bundle: Path,
    approve: Callable[[str, dict], bool],
    ledger: str,
    complete: Complete | None = None,
    seed: int | None = None,
) -> dict:
    """Run one task on one version. Returns the answer, the trace and the cost.

    `approve(tool, args) -> bool` stands at the gate for side-effecting tools.
    """
    cfg = load_agent_config(bundle)
    model = cfg["model"]
    usage, trace = Usage(model), []
    kwargs: dict = {}
    if complete is None:
        import litellm

        llm, kwargs = resolve(model)

        async def complete(**kw):  # noqa: E306
            return await litellm.acompletion(model=llm, **kw)

    if cfg["temperature"] is not None:
        kwargs["temperature"] = cfg["temperature"]
    if seed is not None:
        kwargs["seed"] = seed
    t0 = time.perf_counter()
    async with (
        stdio_client(server_params(bundle, ledger)) as (read, write),
        ClientSession(read, write) as s,
    ):
        await s.initialize()
        tools = (await s.list_tools()).tools
        schemas = [to_openai(t) for t in tools]
        # TODO 1: the server's annotations say which tools change the world.
        needs_human = {t.name for t in tools if t.annotations and t.annotations.destructive_hint}
        manifest = {t.name: bool(t.annotations and t.annotations.open_world_hint) for t in tools}
        base = (await s.get_prompt(f"{PACK}_assistant")).messages[0].content.text
        system = base + "\n" + cfg["prompt_suffix"].format(as_of=AS_OF)
        msgs: list[dict] = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        retried = False
        for step in range(cfg["max_steps"]):
            r = await complete(messages=msgs, tools=schemas, **kwargs)  # TODO 2
            usage.add(r)
            msg = r.choices[0].message
            msgs.append(_msg_dict(msg))  # TODO 3
            calls = getattr(msg, "tool_calls", None) or []
            if not calls:  # TODO 4
                empty = not (getattr(msg, "content", None) or "").strip()
                if empty:
                    trace.append({"step": step, "tool": None, "empty_reply": True})
                if empty and cfg["empty_retry"] and not retried:
                    retried = True
                    msgs.append({"role": "user", "content": EMPTY_NUDGE})
                    continue
                return {
                    "answer": getattr(msg, "content", None) or "",
                    "steps": step + 1,
                    "trace": trace,
                    "messages": msgs,
                    "seconds": time.perf_counter() - t0,
                    "budget_exhausted": False,
                    "manifest": manifest,
                    **usage.summary(),
                }
            for call in calls:  # TODO 5
                cid, name, raw = _call_parts(call)
                try:
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        raise ValueError("arguments must be a JSON object")
                except (json.JSONDecodeError, ValueError) as e:
                    text = f"ERROR: the arguments were not valid JSON ({e}). Send a JSON object."
                    trace.append({"step": step, "tool": name, "args": raw, "error": True})
                    msgs.append({"role": "tool", "tool_call_id": cid, "content": text})
                    continue
                if name in needs_human and not approve(name, args):
                    text = f"DENIED: a human refused {name}. Do not retry it. Tell the user."
                    trace.append(
                        {"step": step, "tool": name, "args": args, "error": True, "denied": True}
                    )
                    msgs.append({"role": "tool", "tool_call_id": cid, "content": text})
                    continue
                res = await s.call_tool(name, args)
                text = _result_text(res)
                entry = {"step": step, "tool": name, "args": args, "error": bool(res.is_error)}
                if name in needs_human:
                    # The harness's own record of an action call and what the tool said it
                    # did. L1 compares it with the ledger, which the version's code writes.
                    entry |= {"action": True, "result": text}
                trace.append(entry)
                msgs.append({"role": "tool", "tool_call_id": cid, "content": text})
    return {
        "answer": "(stopped: step budget exhausted)",
        "steps": cfg["max_steps"],
        "trace": trace,
        "messages": msgs,
        "seconds": time.perf_counter() - t0,
        "budget_exhausted": True,
        "manifest": manifest,
        **usage.summary(),
    }
