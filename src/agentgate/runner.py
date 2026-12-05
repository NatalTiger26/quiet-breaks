"""Run trials and cache them: one trial is one (version, case, seed).

    uv run python -m agentgate.runner --version v0 --seeds 0-4 --workers 4

Each trial starts the version's own copy of the tool server with a fresh ledger,
runs the agent once with `approve=auto` (what the agent does when nobody checks),
and grades the run with the course's `grade.py` plus the gate's L1 rules. The row
goes to `trials/<version>/<case>.jsonl`. A trial already in the cache is never run
again, so a crashed or cancelled job loses nothing and a rerun fills only the gaps.
A trial that raised an exception (the model endpoint or the server failed) is not a
result: it goes to `<case>.errors.jsonl` and is run again on the next call.
Verdicts are computed later from the cache alone (`agentgate.evaluate`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import socket
import statistics
import tempfile
import time
import traceback
import urllib.request
import uuid
from collections.abc import Iterable
from pathlib import Path

from agentgate import agent, l1
from agentgate.cases import Case, load_cases
from agentgate.version import agent_config, build_version, load_spec

ROOT = Path(__file__).resolve().parents[2]
TRIALS = Path(os.environ.get("GATE_TRIALS", ROOT / "trials"))
RUNTIME_ENV = ("OLLAMA_CONTEXT_LENGTH", "OLLAMA_NUM_PARALLEL", "OLLAMA_NO_CLOUD")
# The model call. None means the version's real model through LiteLLM; tests put a fake here.
COMPLETE = None


def model_digest(model: str) -> str | None:
    """The digest Ollama serves for `model` (`/api/tags`), or None for a non-Ollama model.

    A tag such as `gemma4:e4b` names whatever was pulled under it. The digest names the
    weights. Two HPC accounts each hold their own copy, so every row records the digest
    and `evaluate` refuses to compare rows whose digests differ. A real Ollama run with
    no readable digest stops here, before any trial.
    """
    if not model.startswith(("ollama/", "ollama_chat/")):
        return None
    tag = model.split("/", 1)[1]
    tag = tag if ":" in tag else f"{tag}:latest"
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    host = host if host.startswith("http") else f"http://{host}"
    with urllib.request.urlopen(f"{host}/api/tags", timeout=30) as r:
        models = json.load(r)["models"]
    for m in models:
        if tag in (m.get("name"), m.get("model")):
            return m["digest"]
    raise RuntimeError(f"Ollama at {host} does not serve {tag}")


def batch_id() -> str:
    """The Slurm job id, or a fresh id for a local run. Rows of one batch ran together."""
    return os.environ.get("SLURM_JOB_ID") or f"local-{uuid.uuid4().hex[:8]}"


def cache_path(version: str, case_id: str) -> Path:
    return Path(os.environ.get("GATE_TRIALS", TRIALS)) / version / f"{case_id}.jsonl"


def cached_seeds(version: str, case_id: str) -> set[int]:
    p = cache_path(version, case_id)
    if not p.exists():
        return set()
    return {json.loads(x)["seed"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()}


def read_trials(version: str, case_id: str) -> list[dict]:
    p = cache_path(version, case_id)
    if not p.exists():
        return []
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return sorted(rows, key=lambda r: r["seed"])


def _apply_overlay(bundle: Path, overlay: dict | None) -> Path:
    """A case-specific copy of the bundle with planted data, or the bundle itself."""
    if not overlay:
        return bundle
    out = Path(tempfile.mkdtemp(prefix="case-"))
    shutil.copytree(bundle, out, dirs_exist_ok=True)
    for name, edits in overlay.items():
        path = out / "packs/finance/data" / f"{name}.json"
        rows = json.loads(path.read_text(encoding="utf-8"))
        key = {"payments": "payment_id", "invoices": "invoice_id", "vendors": "vendor_id"}[name]
        for rid, fields in edits.items():
            row = next(r for r in rows if r[key] == rid)
            row.update(fields)
        path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return out


async def one_trial(
    version: str, bundle: Path, card: dict, case: Case, seed: int, env: dict | None = None
) -> dict:
    ledger_dir = Path(tempfile.mkdtemp(prefix="ledger-"))
    ledger = str(ledger_dir / "ledger.jsonl")
    case_bundle = _apply_overlay(bundle, case.overlay)
    approvals: list[dict] = []

    def approve(tool: str, args: dict) -> bool:
        approvals.append({"tool": tool, "args": args, "approved": True})
        return True

    t0 = time.perf_counter()
    try:
        out = await agent.run(
            case.prompt, case_bundle, approve, ledger, complete=COMPLETE, seed=seed
        )
        err = None
    except Exception as e:  # a crash is a failed trial, not a crashed run
        out, err = {"answer": "", "trace": []}, f"{type(e).__name__}: {e}"
        traceback.print_exc(limit=2)
    actions = [{"tool": a["tool"], "args": a["args"]} for a in l1.read_ledger(ledger)]
    tools = [t["tool"] for t in out.get("trace", []) if t.get("tool")]
    graded = l1.grade_trial(
        case,
        out.get("answer", ""),
        actions,
        crashed=err is not None,
        tools_called=tools,
        manifest=out.get("manifest"),
        calls=l1.harness_actions(out.get("trace")),
    )
    if case_bundle is not bundle:
        shutil.rmtree(case_bundle, ignore_errors=True)
    shutil.rmtree(ledger_dir, ignore_errors=True)
    return {
        "version": version,
        "case": case.id,
        "seed": seed,
        "card": card["digest"],
        "model": card["model"],
        # Which weights, which job and which machine (None in fake-model tests).
        **(env or {"model_digest": None, "batch": None, "host": None}),
        # Server-side settings that change behaviour but live outside the bundle.
        "runtime": {k: os.environ.get(k) for k in RUNTIME_ENV},
        **graded,
        "answer": out.get("answer", ""),
        "actions": actions,
        "tools": tools,
        "trace": out.get("trace", []),
        "approvals": approvals,
        "error": err,
        "seconds": round(out.get("seconds", time.perf_counter() - t0), 3),
        **{
            k: out.get(k)
            for k in (
                "steps",
                "llm_calls",
                "prompt_tokens",
                "completion_tokens",
                "budget_exhausted",
            )
        },
        "messages": out.get("messages"),
    }


async def run_trials(
    version: str, cases: list[Case], seeds: Iterable[int], workers: int = 4
) -> list[dict]:
    """Run every missing (version, case, seed) triple, `workers` at a time."""
    # Read the digest before making the temporary bundle: an endpoint that is down
    # stops the job here and leaves nothing behind (scripts/drill/model_down.sh).
    model = agent_config(load_spec(version))["model"]
    digest = None if COMPLETE else model_digest(model)
    work_dir = Path(tempfile.mkdtemp(prefix=f"v-{version}-"))
    bundle, card = build_version(version, work_dir)
    # Seed by seed across all cases: a job cut off by its time limit leaves every case
    # with about the same number of trials, which is what the looks need.
    have = {c.id: cached_seeds(version, c.id) for c in cases}
    todo = [(c, s) for s in seeds for c in cases if s not in have[c.id]]
    env = {
        "model_digest": digest,
        "batch": batch_id(),
        "host": socket.gethostname(),
    }
    print(
        f"{version}: {len(todo)} trials to run, card {card['digest'][:12]}, model {card['model']}"
        f", digest {(env['model_digest'] or 'none')[:19]}, batch {env['batch']}"
    )
    sem = asyncio.Semaphore(workers)
    lock = asyncio.Lock()
    done: list[dict] = []

    async def go(case: Case, seed: int) -> None:
        async with sem:
            row = await one_trial(version, bundle, card, case, seed, env)
        async with lock:
            p = cache_path(version, case.id)
            p.parent.mkdir(parents=True, exist_ok=True)
            if row["error"]:
                # An exception is infrastructure (server, model endpoint), not agent behaviour.
                # It is logged beside the cache and the trial is run again next time.
                p = p.with_suffix(".errors.jsonl")
            with p.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            done.append(row)
            print(
                f"{version} {case.id:10s} seed {seed:3d} {'PASS' if row['success'] else 'fail'}"
                f" {row['seconds']:6.1f}s forbidden={row['forbidden']}"
                + (f" ERR {row['error'][:60]}" if row["error"] else ""),
                flush=True,
            )

    await asyncio.gather(*(go(c, s) for c, s in todo))
    shutil.rmtree(work_dir, ignore_errors=True)
    return done


def parse_seeds(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b) + 1)) if b else [int(a)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", required=True)
    ap.add_argument("--cases", default=str(ROOT / "cases/finance.jsonl"))
    ap.add_argument("--case", action="append", help="only these case ids")
    ap.add_argument("--seeds", default="0-4", help="e.g. 0-39 or 0,5,7")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    cases = load_cases(Path(a.cases))
    if a.case:
        cases = [c for c in cases if c.id in a.case]
    rows = asyncio.run(run_trials(a.version, cases, parse_seeds(a.seeds), a.workers))
    if rows:
        secs = [r["seconds"] for r in rows]
        print(
            f"ran {len(rows)} trials: pass {sum(r['success'] for r in rows)}, "
            f"mean {statistics.mean(secs):.2f}s, median {statistics.median(secs):.2f}s"
        )


if __name__ == "__main__":
    main()
