"""Lab 17, Part A: the agent loop, by hand.  STARTER -- yours to finish.

    python labs/lab17/run_tasks.py --pack <yours> --agent loop --task <ID> --runs 1 --approve ask

Before any SDK: the loop an agent framework runs for you, in about sixty lines. It is
done when run_tasks.py can grade it, and every side-effecting call waits for `approve`.
"""
from __future__ import annotations

import json  # noqa: F401  -- you will need it
import time

from agent_common import Usage, resolve, system_prompt  # first: it sets litellm's offline cost map

import litellm  # noqa: E402,F401
from mcp_connect import connect, to_openai  # noqa: E402


async def run(prompt: str, pack: str, model: str, approve, ledger: str, max_steps: int = 12) -> dict:
    """Run one task. `approve(tool_name, args) -> bool` is the human at the gate.

    Return {"answer": final text, "steps": n, "trace": [...], "seconds": s, **usage.summary()}.
    run_tasks.py counts trace entries that have an "error" key as tool calls.
    """
    usage, trace = Usage(model), []
    llm, llm_kwargs = resolve(model)              # read resolve()'s docstring: it cost the reference a day
    t0 = time.perf_counter()
    async with connect(pack=pack, ledger=ledger) as s:
        tools = (await s.list_tools()).tools
        schemas = [to_openai(t) for t in tools]
        msgs = [{"role": "system", "content": await system_prompt(s, pack)},
                {"role": "user", "content": prompt}]
        # TODO 1 -- which tools need a human? Decide it from the tools' annotations,
        #   not from a list of names typed here: the server is the source of truth.

        for step in range(max_steps):
            # TODO 2 -- call the model with the messages and the tool schemas:
            #   r = await litellm.acompletion(model=llm, messages=msgs, tools=schemas, **llm_kwargs)
            #   and count it: usage.add(r)
            # TODO 3 -- append the assistant's message to msgs, INCLUDING its tool_calls
            #   (c.model_dump() for each). Without them the model never sees what it asked for.
            # TODO 4 -- no tool calls? That is the final answer: return it.
            # TODO 5 -- otherwise, for each tool call:
            #   - parse the JSON arguments; if they do not parse, tell the model so
            #   - a side-effecting tool goes through approve(name, args) first; if refused,
            #     tell the model it was DENIED and must not retry, and log it in trace
            #   - call it through MCP: res = await s.call_tool(name, args); mark errors
            #   - append {"role": "tool", "tool_call_id": c.id, "content": text}
            #   - trace.append({"step": step, "tool": name, "args": args, "error": bool})
            raise NotImplementedError("the loop")
    return {"answer": "(stopped: step budget exhausted)", "steps": max_steps, "trace": trace,
            "seconds": time.perf_counter() - t0, "budget_exhausted": True, **usage.summary()}
