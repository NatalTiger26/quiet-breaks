"""What both Lab 17 agents share: the system prompt, model settings, usage and cost.  PROVIDED."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = next(d for d in Path(__file__).resolve().parents if (d / "pyproject.toml").exists())
for p in (ROOT, ROOT / "labs/lab16", ROOT / "labs/lab17"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")      # Lab 14: no phoning home on import
os.environ.setdefault("OPENAI_AGENTS_DISABLE_TRACING", "1")        # else the Agents SDK exports every run to
                                                                   # api.openai.com whenever OPENAI_API_KEY is set

AS_OF = "2026-09-30"

# US$ per million tokens (input, output). Gemini: Module 1's table, verified against
# ai.google.dev/gemini-api/docs/pricing on 2026-08-22. Output includes thinking tokens.
# A local model costs nothing at the margin: you own the hardware, so $0 is correct.
PRICES = {
    "gemini/gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini/gemini-3.5-flash": (1.50, 9.00),
    "gemini/gemini-3.7-flash": (0.75, 3.75),
}
LOCAL = ("ollama/", "ollama_chat/", "lm_studio/")


def resolve(model: str) -> tuple[str, dict]:
    """The model name you give -> what LiteLLM is called with.

    Local Ollama models go through Ollama's OpenAI-compatible endpoint (/v1), NOT
    LiteLLM's ollama_chat adapter: in LiteLLM 1.83 that adapter drops the assistant's
    tool_calls from the history, so the model never sees its own request and asks
    for the same tool again, forever (measured: 12 identical calls, step budget out).
    Thinking is off unless AGENT_THINK=1 (Lab 14's lesson, spelled for /v1).
    """
    if model.startswith(("ollama/", "ollama_chat/")):
        kw = {"api_base": os.environ.get("OLLAMA_HOST", "http://host.docker.internal:11434").rstrip("/") + "/v1",
              "api_key": "ollama"}
        if os.environ.get("AGENT_THINK") != "1":
            kw["extra_body"] = {"reasoning_effort": "none"}
        return "openai/" + model.split("/", 1)[1], kw
    return model, {"num_retries": 4}          # API free tiers answer 429 when busy: back off, don't fail the task


class Usage:
    def __init__(self, model: str):
        self.model, self.calls, self.inp, self.out = model, 0, 0, 0

    def add(self, response) -> None:
        u = getattr(response, "usage", None)
        self.calls += 1
        self.inp += getattr(u, "prompt_tokens", 0) or 0
        self.out += getattr(u, "completion_tokens", 0) or 0

    def add_counts(self, requests: int, inp: int, out: int) -> None:
        self.calls, self.inp, self.out = self.calls + requests, self.inp + inp, self.out + out

    def cost_usd(self) -> float | None:
        if self.model.startswith(LOCAL):
            return 0.0
        p = PRICES.get(self.model)
        return None if p is None else (self.inp * p[0] + self.out * p[1]) / 1e6

    def summary(self) -> dict:
        return {"llm_calls": self.calls, "prompt_tokens": self.inp, "completion_tokens": self.out, "cost_usd": self.cost_usd()}


async def system_prompt(session, pack: str) -> str:
    """The server's own prompt for this pack (an MCP prompt), plus the date and the answer format."""
    p = await session.get_prompt(f"{pack}_assistant")
    return (p.messages[0].content.text +
            f"\nToday is {AS_OF}. Work step by step with the tools, then give a short final answer that states the "
            f"facts and numbers asked for, with the IDs involved. Answer in the language of the question.")
