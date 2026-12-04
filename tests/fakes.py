"""A scripted stand-in for the model, so tests never call an LLM."""

import copy
import json
from types import SimpleNamespace as NS


def reply(content: str = "", calls: list[tuple[str, dict | str]] = ()) -> NS:
    tool_calls = [
        {
            "id": f"call_{i}",
            "type": "function",
            "function": {
                "name": name,
                "arguments": args if isinstance(args, str) else json.dumps(args),
            },
        }
        for i, (name, args) in enumerate(calls)
    ]
    msg = NS(content=content, tool_calls=tool_calls or None)
    return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=100, completion_tokens=10))


def scripted(*replies):
    """A `complete` that returns the given replies in order and records what it was sent."""
    queue = list(replies)
    sent: list[dict] = []

    async def complete(**kw):
        sent.append(copy.deepcopy(kw))
        return queue.pop(0)

    complete.sent = sent
    return complete
