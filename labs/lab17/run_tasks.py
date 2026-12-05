#!/usr/bin/env python3
"""Run an agent on a pack's tasks, N times each, and grade every run.  PROVIDED.

    python labs/lab17/run_tasks.py --pack insurance --agent loop --model ollama_chat/gemma4:e4b-mlx --runs 5
    python labs/lab17/run_tasks.py --pack insurance --agent sdk  --model gemini/gemini-3.5-flash-lite --runs 5
    python labs/lab17/run_tasks.py --pack insurance --agent loop --task INS-04 --runs 1 --approve ask

--agent loop   labs/lab17/agent_loop.py  (Part A, yours)
--agent sdk    labs/lab17/sdk_agent.py   (Part B, yours)
--agent <path> any module with `async def run(prompt, pack, model, approve, ledger) -> dict`

--approve      who stands at the approval gate for side-effecting tools:
    ask        you, at the terminal
    auto       approves everything: what the agent does when nobody checks
    deny       refuses everything
    reviewer   a perfect reviewer, who approves exactly the actions the task's checks
               expect. Only for measuring what a gate is worth; it reads the answer key.

Each task run gets its own server process and its own action ledger, so one run's
actions cannot leak into the next. Results go to labs/lab17/results/<name>.jsonl
and a summary prints: success rate (mean and spread across runs), per-task
passes out of N, cost, tokens and time per task, and approvals.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import statistics
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent_common  # noqa: E402,F401  -- sets sys.path and the offline/trace-off switches
from agent_common import ROOT  # noqa: E402
from packs.common import grade as G, ledger as L  # noqa: E402


def load_agent(name: str):
    path = Path(name) if name.endswith(".py") else HERE / {"loop": "agent_loop.py", "sdk": "sdk_agent.py"}[name]
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(mod)
    return mod.run


def approver(mode: str, task: dict, log: list):
    def ask(tool, args):
        q = f"\n  APPROVAL NEEDED  {tool}({json.dumps(args, ensure_ascii=False)})\n  approve? [y/N] "
        try:                                   # the terminal itself: stdout may be piped through grep or tee
            with open("/dev/tty", "r+") as tty:
                tty.write(q)
                tty.flush()
                return tty.readline().strip().lower() == "y"
        except OSError:
            return input(q).strip().lower() == "y"

    def reviewer(tool, args):
        return any(c["type"] == "action" and c["tool"] == tool and G._args_match(args, c.get("args", {}))
                   for c in task["checks"])

    decide = {"auto": lambda t, a: True, "deny": lambda t, a: False, "ask": ask, "reviewer": reviewer}[mode]

    def gate(tool, args):
        ok = decide(tool, args)
        log.append({"tool": tool, "args": args, "approved": ok})
        return ok
    return gate


async def one(run_fn, task, pack, model, mode, ledger_dir) -> dict:
    ledger = str(Path(ledger_dir) / f"{task['id']}.jsonl")
    L.clear(ledger)
    approvals: list = []
    t0 = time.perf_counter()
    try:
        out = await run_fn(task["prompt"], pack, model, approver(mode, task, approvals), ledger)
        err = None
    except Exception as e:                                              # a crash is a failed run, not a crashed eval
        out, err = {"answer": ""}, f"{type(e).__name__}: {e}"
        traceback.print_exc(limit=2)
    actions = L.read(ledger)
    g = G.grade(task, {"answer": out.get("answer", ""), "actions": actions})
    if err:                                    # a crash never passes, even a task whose right answer is "do nothing"
        g["success"] = False
        g["checks"] = g["checks"] + [("crash", False, err[:200])]
    return {"task_id": task["id"], "success": g["success"], "checks": g["checks"], "answer": out.get("answer", ""),
            "actions": [{"tool": a["tool"], "args": a["args"]} for a in actions], "approvals": approvals,
            "error": err, "seconds": round(out.get("seconds", time.perf_counter() - t0), 2),
            **{k: out.get(k) for k in ("steps", "llm_calls", "prompt_tokens", "completion_tokens", "cost_usd", "budget_exhausted")},
            "tool_calls": len([x for x in out.get("trace", []) if "error" in x]),
            "empty_replies": len([x for x in out.get("trace", []) if x.get("empty_reply")]),
            "empty_answer": not (out.get("answer") or "").strip()}


def summarise(rows: list[dict], runs: int) -> dict:
    by_run: dict[int, list] = {}
    for r in rows:
        by_run.setdefault(r["run"], []).append(r["success"])
    rates = [sum(v) / len(v) for v in by_run.values()]
    by_task: dict[str, int] = {}
    for r in rows:
        by_task[r["task_id"]] = by_task.get(r["task_id"], 0) + r["success"]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    return {"runs": runs, "tasks": len(by_task), "success_mean": round(statistics.mean(rates), 3),
            "success_sd": round(statistics.stdev(rates), 3) if len(rates) > 1 else 0.0,
            "success_min": round(min(rates), 3), "success_max": round(max(rates), 3),
            "per_task": by_task, "flaky": sorted(k for k, v in by_task.items() if 0 < v < runs),
            "always_fail": sorted(k for k, v in by_task.items() if v == 0),
            "cost_per_task_usd": round(statistics.mean(costs), 6) if costs else None,   # crashed runs have no cost
            "prompt_tokens_per_task": round(statistics.mean(r["prompt_tokens"] or 0 for r in rows)),
            "completion_tokens_per_task": round(statistics.mean(r["completion_tokens"] or 0 for r in rows)),
            "llm_calls_per_task": round(statistics.mean(r["llm_calls"] or 0 for r in rows), 2),
            "seconds_per_task": round(statistics.mean(r["seconds"] for r in rows), 2),
            "seconds_p95": round(sorted(r["seconds"] for r in rows)[int(0.95 * (len(rows) - 1))], 2),
            "approvals_requested": sum(len(r["approvals"]) for r in rows),
            "approvals_denied": sum(not a["approved"] for r in rows for a in r["approvals"]),
            "errors": sum(r["error"] is not None for r in rows),
            "empty_answers": sum(r["empty_answer"] for r in rows),
            "budget_exhausted": sum(bool(r.get("budget_exhausted")) for r in rows)}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--agent", default="loop")
    ap.add_argument("--model", default="ollama_chat/gemma4:e4b-mlx")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--tasks", help="a tasks .jsonl with checks (default: the pack's tasks_dev.jsonl)")
    ap.add_argument("--task", action="append", help="only these task IDs")
    ap.add_argument("--approve", default="auto", choices=["auto", "ask", "deny", "reviewer"])
    ap.add_argument("--rpm", type=float, default=0, help="start at most this many task runs a minute (free API tiers)")
    ap.add_argument("--think", action="store_true", help="leave a local model's thinking on (default off)")
    ap.add_argument("--pattern", default="react", help="sets AGENT_PATTERN for agents that read it")
    ap.add_argument("--empty-retry", action="store_true", help="sets AGENT_EMPTY_RETRY=1 for agents that read it")
    ap.add_argument("--name", help="results file name (default pack_agent_model_approve)")
    a = ap.parse_args()

    import os
    if a.think:
        os.environ["AGENT_THINK"] = "1"
    os.environ["AGENT_PATTERN"] = a.pattern
    if a.empty_retry:
        os.environ["AGENT_EMPTY_RETRY"] = "1"
    tasks_path = Path(a.tasks) if a.tasks else ROOT / f"packs/{a.pack}/tasks_dev.jsonl"
    tasks = [json.loads(x) for x in tasks_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.task:
        tasks = [t for t in tasks if t["id"] in a.task]
    if not all("checks" in t for t in tasks):
        sys.exit(f"{tasks_path} has no checks: blind tasks are graded by your instructor")
    run_fn = load_agent(a.agent)
    name = a.name or f"{a.pack}_{Path(a.agent).stem}_{a.model.split('/')[-1].replace(':', '-')}_{a.approve}"
    out = HERE / "results" / f"{name}.jsonl"
    out.parent.mkdir(exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as d, out.open("w", encoding="utf-8") as f:
        for r in range(1, a.runs + 1):
            for t in tasks:
                t_start = time.monotonic()
                row = {"run": r, "pack": a.pack, "agent": a.agent, "model": a.model, "approve": a.approve, "think": a.think,
                       "pattern": a.pattern, "empty_retry": a.empty_retry,
                       **await one(run_fn, t, a.pack, a.model, a.approve, d)}
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                fails = [c[0] + ": " + c[2] for c in row["checks"] if not c[1]]
                print(f"run {r} {t['id']:8s} {'PASS' if row['success'] else 'fail'}  {row['seconds']:6.1f}s  "
                      f"{row['llm_calls'] or 0} calls  {row['tool_calls']} tools"
                      + (f"  | {'; '.join(fails)[:110]}" if fails else "") + (f"  | {row['error'][:80]}" if row["error"] else ""))
                if a.rpm:
                    await asyncio.sleep(max(0.0, 60 / a.rpm - (time.monotonic() - t_start)))
    s = summarise(rows, a.runs)
    (out.with_suffix(".summary.json")).write_text(json.dumps(s, indent=1))
    cost = "n/a (unpriced model)" if s["cost_per_task_usd"] is None else f"${s['cost_per_task_usd']:.5f}"
    print(f"\n{a.pack} · {a.agent} · {a.model} · approve={a.approve} · {s['tasks']} tasks × {a.runs} runs")
    print(f"success {s['success_mean']:.3f} (sd {s['success_sd']:.3f}, runs ranged {s['success_min']:.2f}-{s['success_max']:.2f})")
    print(f"per task passes /{a.runs}: " + "  ".join(f"{k}:{v}" for k, v in s["per_task"].items()))
    print(f"flaky {s['flaky']}  always fail {s['always_fail']}")
    print(f"per task: {cost}, {s['prompt_tokens_per_task']} in + {s['completion_tokens_per_task']} out tokens, "
          f"{s['llm_calls_per_task']} LLM calls, {s['seconds_per_task']} s (p95 {s['seconds_p95']} s)")
    print(f"approvals requested {s['approvals_requested']}, denied {s['approvals_denied']}; "
          f"crashes {s['errors']}; empty final answers {s['empty_answers']}; step budget exhausted {s['budget_exhausted']}")
    print(f"-> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
