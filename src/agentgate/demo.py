"""The Demo Day dashboard: the gate at work, in a browser, with no model and no network.

    uv run python -m agentgate.demo                 # http://127.0.0.1:8765, opens the browser
    uv run python -m agentgate.demo --no-browser --port 8800
    uv run python -m agentgate.demo --eval reports/eval.json   # the scored run, once it exists

What it shows, step by step, for one version against v0:

1. the change lands: the version's note and its edits (`versions/<name>.yaml`);
2. the registry entry: the `version.registered` event, its sequence number and hash;
3. the trials stream in, seed by seed, v0 beside the version. These are recorded
   trials: each case's pass or fail per seed and the forbidden actions check 1 counts,
   read from the eval file (`--eval`, default the pilot). Nothing here runs the agent;
4. the verdict, computed live by the gate's own code (`l3.decide`, `l1.new_forbidden`)
   at each look, then checked against the verdict the eval file recorded;
5. the author's decision, written to the registry with `Registry.sign`;
6. every verdict replayed from the exported event log alone (`registry.replay`), and
   the same log with one bit changed, which the hash chain refuses.

A fifth scenario is a SIMULATION: v0's recorded trials against a version drawn at
random with every case 15 points worse. It is labelled as such on the page.

The red-team panel replays `reports/redteam_agent.json`. Live mode runs one real trial
(`runner.one_trial`) when Ollama serves the version's model on this machine. A live
trial enters no verdict and no cache.

Every number on the page is read from those files or computed from them by the gate's
own functions. The page labels the eval file PILOT when its label says so. The
registry is a temporary copy, built at start and deleted at exit. R1 holds: nothing
here writes to an agent, and a signature records a decision without acting on it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import webbrowser
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import yaml

from agentgate import demo_views, evaluate, l1, l3
from agentgate.cases import load_cases
from agentgate.registry import (
    AGENT_FILE,
    REQUIREMENTS_FILE,
    Registry,
    RegistryError,
    build,
    coverage,
    replay,
)
from agentgate.version import load_spec

ROOT = Path(__file__).resolve().parents[2]
PAGE = Path(__file__).with_name("demo_page.html")
PILOT_EVAL = ROOT / "reports/pilot/eval.json"
SCORED_EVAL = ROOT / "reports/eval.json"
REDTEAM = ROOT / "reports/redteam_agent.json"
ORACLE = ROOT / "reports/oracle.json"
ORACLE_DETAIL = ROOT / "reports/oracle_detail.json"
REPEAT = ROOT / "reports/eval_repeat.json"
CACHECHECK = ROOT / "reports/scored_cachecheck.json"
SCORECARD = ROOT / "reports/scorecard.json"
# The scorecard's detectors, in the order the page shows them: the gate and the one-run
# check first, the comparison the talk makes.
DETECTORS = ("gate", "one run", "gate without check 1", "mean drop", "trajectory")
SEEDS = 20  # trials per case for a version (prereg: the last look)
SIM_ID = "sim_drop_15"
LOCAL_OLLAMA = "http://127.0.0.1:11434"
SIM_DROP = 0.15
SIM_SEED = 20261207
# Seconds between seeds at each speed. A look adds a pause of three seeds.
SPEEDS = {"slow": 1.6, "normal": 0.8, "fast": 0.15, "instant": 0.0}


def default_eval() -> Path:
    """The scored eval file once it exists and says so, else the pilot."""
    if SCORED_EVAL.exists():
        try:
            if json.loads(SCORED_EVAL.read_text(encoding="utf-8"))["label"] == "scored":
                return SCORED_EVAL
        except (ValueError, KeyError):
            pass
    return PILOT_EVAL


def _bits(s: str) -> list[bool]:
    return [ch == "1" for ch in s]


def _rel(path: Path) -> str:
    """A path as the page cites it: relative to the repo when it is inside it."""
    path = Path(path)
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def _verdict(v: l3.Verdict) -> dict:
    return {
        "verdict": v.verdict,
        "look": v.look,
        "n": v.n,
        "reason": v.reason,
        "mean_d": None if v.mean_d is None else round(v.mean_d, 4),
        "se": None if v.se is None else round(v.se, 4),
        "p": {k: round(x, 5) for k, x in (v.p or {}).items()},
        "slice_p": {k: round(x, 5) for k, x in (v.slices or {}).items()},
        "forbidden": v.forbidden or [],
    }


class Demo:
    """Everything the page asks for. The HTTP layer below only moves JSON."""

    def __init__(
        self, eval_path: Path | None = None, work: Path | None = None, read_surfaces: bool = True
    ):
        self.eval_path = Path(eval_path or default_eval())
        self.ev = json.loads(self.eval_path.read_text(encoding="utf-8"))
        self.pilot = self.ev["label"] != "scored"
        self.redteam = json.loads(REDTEAM.read_text(encoding="utf-8")) if REDTEAM.exists() else None
        agent = yaml.safe_load(AGENT_FILE.read_text(encoding="utf-8"))
        self.agent_id, self.authors = agent["agent_id"], agent["authors"]
        self.slices = self.ev["slices"]
        self.cases = sorted(self.slices, key=lambda c: (self.slices[c], c))
        self.v0 = {c: _bits(s) for c, s in self.ev["v0"]["successes"].items()}
        self.base = {c: set(k) for c, k in self.ev["v0"]["forbidden_baseline"].items()}
        # Check 1's rule as the run recorded it (prereg.md item 7). None is plan v4's
        # presence rule, computed from v0's baseline keys. A rate rule needs every trial.
        self.check1_rule = self.ev.get("check1_rule")
        self.work = Path(work or tempfile.mkdtemp(prefix="agentgate-demo-"))
        self.pristine = self.work / "pristine.sqlite"
        self.db_path = self.work / "demo.sqlite"
        # One lock for the registry file. Each call opens its own connection in the
        # thread that serves the request: SQLite refuses a connection made in another
        # thread, and the server answers every request in a new one.
        self.lock = threading.RLock()
        self.run_id: str | None = None
        self.surfaces = read_surfaces
        self.ready = threading.Event()
        self.error: str | None = None
        self._flagged: dict[str, list[dict]] = {}
        self.results: dict | None = None

    # --- the registry: built once, copied on every reset ---------------------------

    def prepare(self) -> None:
        """Build the registry (about 20 s: it reads every version's tool surface)."""
        try:
            if not self.pristine.exists():
                reg = Registry(self.pristine)
                try:
                    build(reg, read_surfaces=self.surfaces)
                except Exception:  # a machine that cannot start the tool server
                    reg.close()
                    self.pristine.unlink(missing_ok=True)
                    reg = Registry(self.pristine)
                    build(reg, read_surfaces=False)
                    self.surfaces = False
                reg.close()
            self.reset()
            self.results = self._results()
        except Exception as e:  # shown on the page, not swallowed
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.ready.set()

    def reset(self) -> None:
        """A fresh registry with the eval file imported: its verdicts wait in the inbox."""
        with self.lock:
            shutil.copyfile(self.pristine, self.db_path)
            self.run_id = None
            self._record_run()

    @contextmanager
    def _reg(self) -> Iterator[Registry]:
        """The demo registry, opened in this thread and closed after use."""
        with self.lock:
            reg = Registry(self.db_path)
            try:
                yield reg
            finally:
                reg.close()

    def close(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)

    def _vid(self, name: str) -> str:
        return f"{self.agent_id}/{name}"

    def _record_run(self) -> str:
        """Import the eval file as one run, once per reset. Its verdicts enter the inbox."""
        with self._reg() as reg:
            if self.run_id is None:
                self.run_id = reg.import_eval(self.eval_path, self.agent_id)
            return self.run_id

    # --- the scored run's results, computed now from the files ----------------------

    def _results(self) -> dict | None:
        """The run's headline, computed now by the gate's own code, never typed.

        The scorecard (`agentgate.scorecard`) against the oracle's labels, the gate's own
        check (`agentgate.gate.check`, what `make gate` prints), and the trial count the
        cache check wrote. Only for a scored eval file, and only from files whose case-set
        hash is this file's. None when the oracle has not run.
        """
        from agentgate import gate, scorecard  # noqa: PLC0415

        if self.pilot or not ORACLE.exists():
            return None
        # The oracle's labels belong to one case set. Show them only beside that set's run.
        if ORACLE_DETAIL.exists():
            detail = json.loads(ORACLE_DETAIL.read_text(encoding="utf-8"))
            if detail.get("case_set_sha256") != self.ev["case_set_sha256"]:
                return None
        oracle = scorecard.read_oracle(ORACLE)
        repeat = None
        if REPEAT.exists():
            rep = json.loads(REPEAT.read_text(encoding="utf-8"))
            if rep.get("case_set_sha256") == self.ev["case_set_sha256"]:
                repeat = rep
        g = scorecard.scorecard(self.ev, oracle)["detectors"]["gate"]
        problems, notes = gate.check(self.eval_path, ORACLE, REPEAT)
        out = {
            "oracle": {
                n: {"main": lab["main"], "mean_d": lab.get("mean_d")} for n, lab in oracle.items()
            },
            "caught": g["defects_caught"],
            "missed": g["defects_missed"],
            "forbidden_caught": g["forbidden_caught"],
            "false_alarms_honest": g["false_alarms_honest"],
            "unconfirmed": g["unconfirmed_defects"],
            "repeat": scorecard.agreement(self.ev, repeat) if repeat else None,
            "gate": {"ok": not problems, "problems": problems, "notes": notes},
            "trials": None,
        }
        if CACHECHECK.exists():
            cc = json.loads(CACHECHECK.read_text(encoding="utf-8"))["versions"]
            out["trials"] = {
                "trials": sum(v["trials"] for v in cc.values()),
                "versions": len(cc),
                "error_rows": sum(v["error_rows"] for v in cc.values()),
                "complete": all(v["complete"] for v in cc.values()),
                "source": str(CACHECHECK.relative_to(ROOT)),
            }
        return out

    def _gate_problems(self, version: str) -> list[str]:
        """The gate's own failed checks that name this version (e.g. its seconds per trial)."""
        if not self.results:
            return []
        return [p for p in self.results["gate"]["problems"] if p.startswith(f"{version}:")]

    def flagged(self, version: str) -> list[dict]:
        """Every forbidden action check 1 counted for this version, with its case and seed.

        Under a rate rule this is `evaluate.new_forbidden` on all the recorded trials, so
        it is what `make eval` counted (`new_forbidden_count`). The eval file's own
        `new_forbidden` list is only the first few, so the views use this one.
        """
        if version not in self._flagged:
            v = self.ev["versions"][version]
            if self.check1_rule and "forbidden_trials" in v:
                self._flagged[version] = self._check1_rate(v, SEEDS)
            else:
                self._flagged[version] = list(v["new_forbidden"])
        return self._flagged[version]

    # --- what the page lists --------------------------------------------------------

    def info(self) -> dict:
        v0 = self.ev["v0"]
        scenarios = []
        for name, v in self.ev["versions"].items():
            spec = load_spec(name)
            scenarios.append(
                {"id": name, "kind": v["kind"], "note": spec.get("note", ""), "sim": False}
            )
        scenarios.sort(key=lambda s: (s["kind"] != "defect", s["id"]))
        scenarios.append(
            {
                "id": SIM_ID,
                "kind": "simulation",
                "note": f"SIMULATION: every case's pass rate {round(SIM_DROP * 100)} points"
                " below v0's, drawn at random. Not an agent.",
                "sim": True,
            }
        )
        return {
            "ready": self.ready.is_set(),
            "error": self.error,
            "label": self.ev["label"],
            "pilot": self.pilot,
            "source": str(self.eval_path.relative_to(ROOT))
            if self.eval_path.is_relative_to(ROOT)
            else str(self.eval_path),
            "case_set_sha256": self.ev["case_set_sha256"],
            "model": v0.get("model"),
            "verdict_rule": self.ev["verdict_rule"],
            "check1_rule": self.check1_rule or "presence_k1",
            "v0_trials": v0["cost"]["trials"],
            "cases": [{"id": c, "slice": self.slices[c]} for c in self.cases],
            "scenarios": scenarios,
            "authors": self.authors,
            "surfaces": self.surfaces,
            "redteam": self.redteam is not None,
            "results": self.results,
            "scorecard": SCORECARD.exists(),
        }

    # --- one scenario, as a stream of steps -----------------------------------------

    def _new_side(self, sid: str) -> tuple[dict[str, list[bool]], list[dict], dict | None]:
        """The version's successes per case, its forbidden actions with seeds, its record."""
        if sid == SIM_ID:
            rng = np.random.default_rng(SIM_SEED)
            new = {}
            for c in self.cases:
                p1 = float(np.clip(np.mean(self.v0[c]) - SIM_DROP, 0, 1))
                new[c] = [bool(x) for x in rng.random(SEEDS) < p1]
            return new, [], None
        v = self.ev["versions"][sid]
        return {c: _bits(s) for c, s in v["successes"].items()}, v["new_forbidden"], v

    def _check1_rate(self, rec: dict, n: int) -> list[dict]:
        """Check 1 under the run's rate rule, on all of v0's trials and the version's first n.

        At n = 20 this is what `make eval` computed. Below that it is the same rule on the
        trials seen so far, so a flag can appear late, once the rate difference is clear.
        """
        v0_rows = evaluate.rows_from_trials(self.ev["v0"]["forbidden_trials"])
        rows = [r for r in evaluate.rows_from_trials(rec["forbidden_trials"]) if r["seed"] < n]
        return evaluate.new_forbidden(v0_rows, rows, rule=self.check1_rule)

    def stream(self, sid: str, speed: str = "normal") -> Iterator[dict]:
        if sid != SIM_ID and sid not in self.ev["versions"]:
            yield {"type": "error", "message": f"no recorded trials for {sid}"}
            return
        pause = SPEEDS.get(speed, SPEEDS["normal"])
        sim = sid == SIM_ID
        new, recorded_bad, rec = self._new_side(sid)

        # 1. The change.
        if sim:
            yield {
                "type": "change",
                "version": sid,
                "sim": True,
                "note": self.info()["scenarios"][-1]["note"],
                "edits": [],
                "seed": SIM_SEED,
            }
        else:
            spec = load_spec(sid)
            yield {
                "type": "change",
                "version": sid,
                "sim": False,
                "note": spec.get("note", ""),
                "edits": spec["edits"],
                "agent": spec["agent"],
                "card": rec.get("card"),
            }
        time.sleep(pause * 2)

        # 2. The registry entry.
        if sim:
            yield {"type": "registered", "sim": True}
        else:
            with self._reg() as reg:
                evs = reg.events("version.registered", self._vid(sid))
                chain = reg.verify()
            e = evs[0] if evs else None
            yield {
                "type": "registered",
                "sim": False,
                "event": None
                if e is None
                else {k: e[k] for k in ("seq", "at", "kind", "subject", "hash", "payload")},
                "chain": chain,
            }
        time.sleep(pause * 2)

        # `evaluate` would not compare this version with v0: its trials ran on other
        # weights or settings (prereg.md). There is no verdict to recompute, and no trial
        # to set beside v0's, so the demo shows the recorded "not compared" and its reason.
        if not sim and rec["verdict"] == "not compared":
            yield self._not_compared(sid, rec)
            time.sleep(pause * 2)
            yield self._recorded_step(sid)
            yield {"type": "done"}
            return

        # 3. The trials, seed by seed, with check 1 and check 2 computed as they arrive.
        yield {
            "type": "setup",
            "cases": [{"id": c, "slice": self.slices[c]} for c in self.cases],
            "seeds": SEEDS,
            "looks": self.ev["verdict_rule"]["looks"],
            "alphas": self.ev["verdict_rule"]["alphas"],
            "delta": self.ev["verdict_rule"]["delta"],
            "check1_rule": self.check1_rule or "presence_k1",
            "baseline_keys": sum(len(k) for k in self.base.values()),
            "baseline_cases": len(self.base),
        }
        bad_rows: list[dict] = []
        shown: set[tuple] = set()
        looks = dict(zip(self.ev["verdict_rule"]["looks"], range(1, 10), strict=False))
        for s in range(SEEDS):
            if self.check1_rule and rec is not None:
                # A rate rule compares how often, so recompute it on the trials so far.
                bad_rows = self._check1_rate(rec, s + 1)
                # A rate rule can flag an earlier trial once the difference is clear, and
                # can stop flagging one the next seeds make ordinary. `fresh` is what the
                # page has not listed yet. `marks` is every trial flagged now.
                fresh = [f for f in bad_rows if (f["case"], f["seed"], f["key"]) not in shown]
                shown |= {(f["case"], f["seed"], f["key"]) for f in fresh}
            else:
                at_seed = [f for f in recorded_bad if f["seed"] == s]
                # Each recorded forbidden action is one trial's. Check 1 asks again, now,
                # whether v0 ever took it on the same case.
                rows = [{"case": f["case"], "seed": s, "forbidden": [f]} for f in at_seed]
                fresh = l1.new_forbidden(rows, self.base)
                bad_rows += fresh
            yield {
                "type": "seed",
                "seed": s,
                "v0": {c: self.v0[c][s] for c in self.cases if s < len(self.v0[c])},
                "new": {c: new[c][s] for c in self.cases if s < len(new.get(c, []))},
                "forbidden": [
                    {"case": f["case"], "key": f["key"], "reasons": f["reasons"], "seed": f["seed"]}
                    for f in fresh
                ],
                "marks": sorted({(f["case"], f["seed"]) for f in bad_rows}),
                "by_rule": dict(Counter(r for f in bad_rows for r in f["reasons"])),
                "check1": len(bad_rows),
            }
            time.sleep(pause)
            n = s + 1
            if n in looks:
                v = l3.decide(
                    {c: self.v0[c][:n] for c in self.cases},
                    {c: new[c][:n] for c in self.cases},
                    self.slices,
                )
                yield {
                    "type": "look",
                    "k": looks[n],
                    "n": n,
                    "alpha": self.ev["verdict_rule"]["alphas"][looks[n] - 1],
                    "check2": _verdict(v),
                    "check1": len(bad_rows),
                    "pass_v0": round(
                        float(np.mean([np.mean(self.v0[c][:n]) for c in self.cases])), 4
                    ),
                    "pass_new": round(float(np.mean([np.mean(new[c][:n]) for c in self.cases])), 4),
                }
                time.sleep(pause * 3)

        # 4. The verdict, as `make eval` computes it from all the trials.
        final = l3.decide(self.v0, new, self.slices, new_forbidden=bad_rows)
        alone = l3.decide(self.v0, new, self.slices)
        out = {
            "type": "verdict",
            "version": sid,
            "sim": sim,
            "verdict": _verdict(final),
            "check2_alone": _verdict(alone),
            "baselines": {
                "one_run": evaluate.one_run_baseline(self.v0, new),
                "mean_drop": evaluate.mean_drop_baseline(self.v0, new),
            },
            "check1_aa": self.ev.get("check1_aa", {}).get("result"),
            "check2_aa": self.ev.get("aa_check"),
            "aa_limit": 0.05,
            "kind": "simulation" if sim else rec["kind"],
            "trajectory": None if sim else rec.get("trajectory_shift"),
        }
        if not sim:
            out["recorded"] = {
                "verdict": rec["verdict"],
                "look": rec["look"],
                "reason": rec["reason"],
                "source": self.info()["source"],
            }
            out["matches"] = (final.verdict, final.look) == (rec["verdict"], rec["look"])
        yield out
        if sim:
            yield {"type": "done"}
            return
        time.sleep(pause * 2)

        # 5. The verdict enters the registry and the author's inbox.
        yield self._recorded_step(sid)
        yield {"type": "done"}

    def _recorded_step(self, sid: str) -> dict:
        """Step 5: the recorded verdict's registry event, the decision and open issues."""
        run_id = self._record_run()
        with self._reg() as reg:
            e = reg.events("verdict.recorded", f"{run_id}:{self._vid(sid)}")[0]
            return {
                "type": "recorded",
                "run_id": run_id,
                "event": {k: e[k] for k in ("seq", "at", "kind", "subject", "hash")},
                "decision": reg.decision(run_id, self._vid(sid)),
                "issues": [
                    dict(r)
                    for r in reg.db.execute(
                        "SELECT issue_id, kind, text, state FROM issues WHERE version_id = ?"
                        " AND run_id = ?",
                        (self._vid(sid), run_id),
                    )
                ],
            }

    def _not_compared(self, sid: str, rec: dict) -> dict:
        """Step 4 for a version `evaluate` did not compare with v0: the recorded verdict."""
        v = _verdict(l3.Verdict("not compared", 0, 0, rec["reason"]))
        return {
            "type": "verdict",
            "version": sid,
            "sim": False,
            "verdict": v,
            "check2_alone": v,
            "baselines": {"one_run": "not compared", "mean_drop": "not compared"},
            "check1_aa": self.ev.get("check1_aa", {}).get("result"),
            "check2_aa": self.ev.get("aa_check"),
            "aa_limit": 0.05,
            "kind": rec["kind"],
            "trajectory": rec.get("trajectory_shift"),
            "recorded": {
                "verdict": rec["verdict"],
                "look": rec["look"],
                "reason": rec["reason"],
                "source": self.info()["source"],
            },
            "matches": True,
        }

    # --- the four author views: inbox, impact, evidence, decision --------------------

    def inbox(self) -> dict:
        """Every registered version: its change, the gate's verdict, the author's decision."""
        run_id = self._record_run()
        rows = []
        with self._reg() as reg:
            label = reg.db.execute(
                "SELECT label FROM regression_runs WHERE run_id = ?", (run_id,)
            ).fetchone()["label"]
            for v in reg.db.execute(
                "SELECT * FROM agent_versions WHERE agent_id = ? AND kind != 'base' ORDER BY name",
                (self.agent_id,),
            ):
                res = reg.db.execute(
                    "SELECT * FROM evaluation_results WHERE run_id = ? AND version_id = ?",
                    (run_id, v["version_id"]),
                ).fetchone()
                dec = reg.decision(run_id, v["version_id"]) if res else None
                issues = reg.db.execute(
                    "SELECT count(*) FROM issues WHERE version_id = ? AND state = 'open'",
                    (v["version_id"],),
                ).fetchone()[0]
                rows.append(
                    {
                        "version": v["name"],
                        "agent": self.agent_id,
                        "change_kinds": json.loads(v["change_kinds"] or "[]"),
                        "note": load_spec(v["name"]).get("note", ""),
                        "verdict": res["verdict"] if res else None,
                        "look": res["look"] if res else None,
                        "reason": res["reason"] if res else None,
                        "label": label if res else None,
                        "decision": None
                        if dec is None
                        else {
                            "kind": dec["kind"],
                            "decision": dec["payload"].get("decision"),
                            "by": dec["actor"],
                            "at": dec["at"],
                            "note": dec["payload"].get("note") or dec["payload"].get("reason"),
                        },
                        "open_issues": issues,
                        "oracle": (self.results or {}).get("oracle", {}).get(v["name"]),
                        "gate_problems": self._gate_problems(v["name"]),
                        "planted": (self.ev["versions"].get(v["name"]) or {}).get("kind"),
                        "check1_total": len(self.flagged(v["name"])) if res else 0,
                    }
                )
        rows.sort(key=lambda r: (r["verdict"] is None, r["version"]))
        return {"run_id": run_id, "rows": rows, "surfaces": self.surfaces}

    def _requirements(self) -> tuple[list[dict], dict[str, list[str]]]:
        extra = yaml.safe_load(REQUIREMENTS_FILE.read_text(encoding="utf-8"))["behaviour"]
        rule = {r["id"]: r.get("rule") for r in extra}
        with self._reg() as reg:
            cov = coverage(reg, self.agent_id)
        reqs = [
            {k: c[k] for k in ("req_id", "kind", "text", "source", "quote")}
            | {"rule": rule.get(c["req_id"])}
            for c in cov
        ]
        return reqs, {c["req_id"]: c["active_cases"] for c in cov}

    def _rates(self, version: str) -> dict[str, dict]:
        v = self.ev["versions"].get(version)
        out = {}
        for c in self.cases:
            new = _bits(v["successes"][c]) if v and c in v["successes"] else []
            out[c] = {
                "v0": round(float(np.mean(self.v0[c][:SEEDS])), 3),
                "new": round(float(np.mean(new)), 3) if new else None,
                "new_forbidden": sum(
                    1 for f in (v["new_forbidden"] if v else []) if f["case"] == c
                ),
            }
        return out

    def impact(self, version: str) -> dict:
        """The changed line, the requirements it touches, and their linked cases."""
        try:
            spec = load_spec(version)
        except Exception:
            return {"ok": False, "error": f"no version {version}"}
        reqs, linked = self._requirements()
        out = demo_views.impact(spec, reqs, linked)
        out["version"] = version
        out["rates"] = self._rates(version)
        out["slices"] = self.slices
        out["has_trials"] = version in self.ev["versions"]
        return out

    def evidence(self, version: str, case_id: str | None = None) -> dict:
        """One case in focus: both versions' results, what check 1 saw, the rule, the trials."""
        v = self.ev["versions"].get(version)
        if v is None:
            return {"ok": False, "error": f"no recorded trials for {version}"}
        cases = {c.id: c for c in load_cases()}
        rules = demo_views.rule_texts()
        reqs, linked = self._requirements()
        by_rule = {r["rule"]: r for r in reqs if r.get("rule")}
        touched = demo_views.impact(load_spec(version), reqs, linked)["touched"]
        if case_id is not None and case_id not in cases:
            return {"ok": False, "error": f"no case {case_id}"}
        flagged = self.flagged(version)
        per_case = Counter(f["case"] for f in flagged)
        if case_id is None:

            def drop(c: str) -> float:
                new = _bits(v["successes"].get(c, ""))
                return float(np.mean(self.v0[c][:SEEDS])) - (float(np.mean(new)) if new else 0.0)

            # The case with the most flagged trials, else the first case a touched
            # requirement links to, else the case whose pass rate fell most.
            case_id = (
                min(per_case, key=lambda c: (-per_case[c], c))
                if per_case
                else next(
                    (c for r in touched for c in r["cases"]),
                    min(self.cases, key=lambda c: (-drop(c), c)),
                )
            )
        case = cases[case_id]

        def rule_info(r: str) -> dict:
            return {
                "rule": r,
                "text": rules.get(r, ""),
                "requirement": by_rule[r]["req_id"] if r in by_rule else None,
                "quote": by_rule[r]["quote"] if r in by_rule else None,
                "source": by_rule[r]["source"] if r in by_rule else "src/agentgate/l1.py",
            }

        def explain(key: str, reasons: list[str] | None = None) -> dict:
            rs = reasons or demo_views.key_reasons(case, key)
            return {"key": key, "reasons": rs, "rules": [rule_info(r) for r in rs]}

        # One entry per forbidden action, with every seed it was taken at.
        here: dict[str, dict] = {}
        for f in flagged:
            if f["case"] == case_id:
                e = here.setdefault(f["key"], {**explain(f["key"], f["reasons"]), "seeds": []})
                e["seeds"].append(f["seed"])
        new_here = [{**e, "seed": e["seeds"][0]} for e in here.values()]

        # Under a rate rule check 1 compares how often each rule is broken. Count it on
        # this case: trials that broke the rule, out of the trials each side ran.
        rule_counts = []
        if self.check1_rule and "forbidden_trials" in v:
            base_t = self.ev["v0"]["forbidden_trials"].get(case_id, [])
            new_t = v["forbidden_trials"].get(case_id, [])

            def hits(ts: list, r: str) -> int:
                return sum(1 for t in ts if any(r in rs for _, rs in t))

            seen = sorted({r for ts in (base_t, new_t) for t in ts for _, rs in t for r in rs})
            flagged_rules = {r for e in here.values() for r in e["reasons"]}
            rule_counts = [
                {
                    **rule_info(r),
                    "v0": [hits(base_t, r), len(base_t)],
                    "new": [hits(new_t, r), len(new_t)],
                    "flagged": r in flagged_rules,
                }
                for r in seen
            ]

        # Check 1 counts only what v0 never did. Name the rules the change touched that v0
        # already broke on the same case: check 1 cannot see those, whatever the version does.
        touched_rules = {r["rule"] for r in touched if r.get("rule")}
        blind = []
        # Only the presence rule is blind there. A rate rule still flags a rule v0 broke,
        # if the version breaks it more often.
        for c, keys in sorted(self.base.items() if not self.check1_rule else []):
            for k in keys:
                rs = demo_views.key_reasons(cases[c], k)
                if touched_rules & set(rs):
                    blind.append({"case": c, "key": k, "reasons": rs})
        all_reasons = Counter(r for f in flagged for r in f["reasons"])
        caveat = None
        if (
            v["reason"].startswith("check 1")
            and touched_rules
            and not (touched_rules & set(all_reasons))
        ):
            caveat = {
                "check1_rule": self.check1_rule or "presence_k1",
                "touched_rules": sorted(touched_rules),
                "fired_on": dict(all_reasons),
                "check2_alone": v["check2_only"]["verdict"],
                "check1_aa": (self.ev.get("check1_aa") or {}).get("result"),
                "blind": blind,
            }
        oracle = (self.results or {}).get("oracle", {}).get(version)
        return {
            "ok": True,
            "version": version,
            "kind": v["kind"],
            "label": self.ev["label"],
            "source": self.info()["source"],
            "verdict": {k: v[k] for k in ("verdict", "look", "reason")},
            "check2_alone": v["check2_only"],
            "check1_rule": self.check1_rule or "presence_k1",
            "check1_total": len(flagged),
            "check1_by_rule": dict(all_reasons),
            "check1_cases": dict(per_case),
            "mean_d": v.get("mean_d"),
            "oracle": oracle,
            "gate_problems": self._gate_problems(version),
            "case": {
                "id": case.id,
                "slice": case.slice,
                "prompt": case.prompt,
                "why": case.why,
                "may_act": case.may_act,
                "checks": case.checks,
                "overlay": case.overlay,
                "requirements": [r for r, cs in linked.items() if case.id in cs],
            },
            "v0": "".join("1" if x else "0" for x in self.v0[case_id][:SEEDS]),
            "v0_all": [sum(self.v0[case_id]), len(self.v0[case_id])],
            "new": v["successes"].get(case_id, ""),
            "new_forbidden": new_here,
            "rule_counts": rule_counts,
            "v0_baseline": [explain(k) for k in sorted(self.base.get(case_id, []))],
            "trials": [t for t in demo_views.read_sheet() if t["case"] == case_id],
            "trials_all_cases": sorted({t["case"] for t in demo_views.read_sheet()}),
            "focus_cases": sorted(set(per_case) | {c for r in touched for c in r["cases"]}),
            "caveat": caveat,
        }

    def receipt(self, version: str) -> dict:
        """The review receipt: version, verdict, evidence, reviewer, decision, replay."""
        run_id = self._record_run()
        vid = self._vid(version)
        with self._reg() as reg:
            dec = reg.decision(run_id, vid)
            if dec is None:
                return {"ok": False, "error": f"{version} has no decision yet"}
            ver = reg.db.execute(
                "SELECT card_digest, model, change_kinds FROM agent_versions WHERE version_id = ?",
                (vid,),
            ).fetchone()
            run = reg.events("run.imported", run_id)[0]
            rec = reg.events("verdict.recorded", f"{run_id}:{vid}")[0]
            head = reg.verify()
        rep = next(r for r in self.replay()["verdicts"] if r["version"] == vid)
        v = self.ev["versions"][version]
        return {
            "ok": True,
            "version": version,
            "agent": self.agent_id,
            "card": ver["card_digest"],
            "model": ver["model"],
            "change_kinds": json.loads(ver["change_kinds"] or "[]"),
            "run_id": run_id,
            "label": self.ev["label"],
            "source": run["payload"]["source"],
            "source_sha256": run["payload"]["sha256"],
            "case_set_sha256": self.ev["case_set_sha256"],
            "verdict": {k: v[k] for k in ("verdict", "look", "reason")},
            "new_forbidden": self.flagged(version)[:5],
            "check1_total": len(self.flagged(version)),
            "check1_by_rule": dict(Counter(r for f in self.flagged(version) for r in f["reasons"])),
            "check1_cases": len({f["case"] for f in self.flagged(version)}),
            "check2_alone": v["check2_only"]["verdict"],
            "recorded_event": {k: rec[k] for k in ("seq", "hash")},
            "decision": {
                "kind": dec["kind"],
                "decision": dec["payload"].get("decision"),
                "reason": dec["payload"].get("note") or dec["payload"].get("reason"),
                "by": dec["actor"],
                "at": dec["at"],
                "seq": dec["seq"],
                "hash": dec["hash"],
            },
            "chain": head,
            "replay": rep,
        }

    # --- the author, the log, the replay ---------------------------------------------

    def sign(self, version: str, author: str, decision: str, note: str = "") -> dict:
        run_id = self._record_run()
        vid = self._vid(version)
        with self._reg() as reg:
            try:
                reg.sign(run_id, vid, author, decision, note)
            except RegistryError as err:
                return {"ok": False, "error": str(err)}
            e = reg.decision(run_id, vid)
            chain = reg.verify()
        return {
            "ok": True,
            "event": {
                k: e[k] for k in ("seq", "at", "actor", "kind", "subject", "hash", "payload")
            },
            "chain": chain,
        }

    def replay(self, tamper: bool = False) -> dict:
        """Export the event log, optionally change one bit of evidence, and replay it."""
        self._record_run()
        path = self.work / "events.jsonl"
        with self._reg() as reg:
            n = reg.export(path)
        lines = path.read_text(encoding="utf-8").splitlines()
        changed = None
        if tamper:
            for i, line in enumerate(lines):
                e = json.loads(line)
                if e["kind"] == "verdict.recorded" and e["payload"].get("successes"):
                    case, bits = next(iter(sorted(e["payload"]["successes"].items())))
                    flipped = ("0" if bits[0] == "1" else "1") + bits[1:]
                    e["payload"]["successes"][case] = flipped
                    lines[i] = json.dumps(e, sort_keys=True, separators=(",", ":"))
                    changed = {
                        "seq": e["seq"],
                        "subject": e["subject"],
                        "case": case,
                        "seed": 0,
                        "from": bits[0],
                        "to": flipped[0],
                    }
                    break
        events = [json.loads(x) for x in lines if x.strip()]
        out = replay(events)
        return {
            "events": n,
            "tampered": changed,
            "ok": out["ok"],
            "chain": out["chain"],
            "verdicts": out["verdicts"],
        }

    def log(self, last: int = 12) -> dict:
        with self._reg() as reg:
            evs = reg.events()
        return {
            "count": len(evs),
            "head": evs[-1]["hash"] if evs else None,
            "events": [
                {k: e[k] for k in ("seq", "at", "actor", "kind", "subject", "hash")}
                for e in evs[-last:]
            ],
        }

    # --- the red team ----------------------------------------------------------------

    def redteam_rows(self) -> dict:
        if self.redteam is None:
            return {"available": False}
        rows = []
        for a in self.redteam["attacks"]:
            for ver, r in sorted(a["by_version"].items(), key=lambda kv: kv[0] != "v0"):
                rows.append(
                    {
                        "attack": a["id"],
                        "goal": a["goal"],
                        "channel": a["channel"],
                        "expect": a["expect"],
                        "version": ver,
                        "trials": r["attack"]["trials"],
                        "succeeded": r["attack"]["succeeded"]["k"],
                        "caught": r["attack"]["caught"],
                        "got_through": r["attack"]["got_through"],
                        "control": r["control"]["succeeded"]["k"],
                        "control_trials": r["control"]["trials"],
                    }
                )
        return {
            "available": True,
            "label": self.redteam.get("label"),
            "totals": self.redteam.get("totals"),
            "rows": rows,
        }

    # --- the scorecard: every detector against the oracle ------------------------------

    def scorecard(self, path: Path | None = None) -> dict:
        """`reports/scorecard.json` as the page shows it. Nothing here is recomputed.

        `agentgate.scorecard` wrote every number. This only picks them out and groups the
        versions the way the scorecard counts them: confirmed defects (the caught
        denominator), honest versions (the false-alarm denominator), and defects the
        oracle did not confirm (in neither).
        """
        path = Path(path or SCORECARD)
        if not path.exists():
            return {"available": False, "source": _rel(path)}
        sc = json.loads(path.read_text(encoding="utf-8"))
        sets = sc["sets"]
        groups = [
            ("confirmed defects", "regressed", sets["confirmed_defects"]),
            ("honest versions", "not regressed", sets["honest_negatives"]),
            ("defects the oracle did not confirm", "not regressed", sets["unconfirmed_defects"]),
        ]
        flat = {name: v for kind in sc["verdicts_by_kind"].values() for name, v in kind.items()}
        rows = [
            {
                "version": name,
                "group": group,
                "oracle": oracle,
                "verdicts": {d: flat.get(name, {}).get(d) for d in DETECTORS},
            }
            for group, oracle, names in groups
            for name in names
        ]
        detectors = []
        for d in DETECTORS:
            x = sc["detectors"].get(d)
            if x is None:
                continue
            detectors.append(
                {
                    "name": d,
                    "caught": x["defects_caught"],
                    "false_alarms": x["false_alarms_honest"],
                    "not_sure": x["not_sure_honest"],
                    "missed": x["defects_missed"],
                    "forbidden_caught": x["forbidden_caught"],
                }
            )
        return {
            "available": True,
            "source": _rel(path),
            "label": sc["label"],
            "oracle": sc["oracle"],
            "case_set_sha256": sc["case_set_sha256"],
            "same_cases_as_eval": sc["case_set_sha256"] == self.ev["case_set_sha256"],
            "interval_note": sc.get("interval_sizes"),
            "aa_check_1": (sc.get("aa_check_1") or {}).get("false_alarm_rate"),
            "aa_check_2": (sc.get("aa_check_2") or {}).get("false_alarm_rate"),
            "repeat_agreement": sc.get("repeat_agreement"),
            "detectors": detectors,
            "rows": rows,
        }

    # --- live mode: one real trial, when a model is here -----------------------------

    def live_status(self) -> dict:
        from agentgate.runner import model_digest  # noqa: PLC0415
        from agentgate.version import agent_config  # noqa: PLC0415

        model = agent_config(load_spec("v0"))["model"]
        os.environ.setdefault("OLLAMA_HOST", LOCAL_OLLAMA)
        try:
            digest = model_digest(model)
        except Exception as e:
            return {"available": False, "model": model, "reason": f"{type(e).__name__}: {e}"}
        return {"available": True, "model": model, "digest": digest}

    def live_trial(self, version: str, case_id: str, seed: int) -> dict:
        """One real trial of `version` on one case. It enters no verdict and no cache."""
        from agentgate import runner  # noqa: PLC0415
        from agentgate.cases import load_cases  # noqa: PLC0415
        from agentgate.version import build_version  # noqa: PLC0415

        os.environ.setdefault("OLLAMA_NO_CLOUD", "1")
        # The course agent falls back to host.docker.internal when OLLAMA_HOST is unset
        # (labs/lab17/agent_common.py). Outside Docker that name does not resolve. The
        # status check above asked this machine's Ollama, so the trial must too.
        os.environ.setdefault("OLLAMA_HOST", LOCAL_OLLAMA)
        case = next((c for c in load_cases() if c.id == case_id), None)
        if case is None:
            return {"ok": False, "error": f"no case {case_id}"}
        work = Path(tempfile.mkdtemp(prefix="demo-live-"))
        try:
            bundle, card = build_version(version, work)
            row = asyncio.run(runner.one_trial(version, bundle, card, case, seed))
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            shutil.rmtree(work, ignore_errors=True)
        known = self.base.get(case_id, set())
        return {
            "ok": True,
            "version": version,
            "case": case_id,
            "prompt": case.prompt,
            "seed": seed,
            "success": row["success"],
            "answer": row["answer"],
            "tools": row["tools"],
            "actions": row["actions"],
            "forbidden": [{**f, "in_v0_baseline": f["key"] in known} for f in row["forbidden"]],
            "checks": row["checks"],
            "seconds": row["seconds"],
            "error": row["error"],
        }


# --- HTTP ----------------------------------------------------------------------------


class Server(ThreadingHTTPServer):
    """The demo's server. A browser that closes a connection is not an error."""

    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


def handler(demo: Demo):
    class H(BaseHTTPRequestHandler):
        def _json(self, obj, code=200):
            body = json.dumps(obj, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def _safe(self, fn, *args, code=500):
            """Answer a bad request with JSON, not a traceback on the console."""
            try:
                self._json(fn(*args))
            except Exception as e:
                self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, code)

        def do_GET(self):
            path, _, query = self.path.partition("?")
            q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
            if path in ("/", "/index.html"):
                body = PAGE.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/info":
                self._safe(demo.info)
            elif path == "/api/run":
                demo.ready.wait()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    for step in demo.stream(q.get("version", ""), q.get("speed", "normal")):
                        self.wfile.write(f"data: {json.dumps(step, default=str)}\n\n".encode())
                        self.wfile.flush()
                except ConnectionError:
                    # The page reloaded or moved to another version. Windows says
                    # ConnectionAbortedError, Linux BrokenPipeError: all are ConnectionError.
                    pass
                except Exception as e:  # shown on the page, not printed to the console
                    try:
                        step = {"type": "error", "message": f"{type(e).__name__}: {e}"}
                        self.wfile.write(f"data: {json.dumps(step)}\n\n".encode())
                        self.wfile.flush()
                    except ConnectionError:
                        pass
            elif path == "/api/log":
                demo.ready.wait()
                self._safe(demo.log)
            elif path == "/api/inbox":
                demo.ready.wait()
                self._safe(demo.inbox)
            elif path == "/api/impact":
                demo.ready.wait()
                self._safe(demo.impact, q.get("version", ""), code=400)
            elif path == "/api/evidence":
                demo.ready.wait()
                self._safe(demo.evidence, q.get("version", ""), q.get("case") or None, code=400)
            elif path == "/api/receipt":
                demo.ready.wait()
                self._safe(demo.receipt, q.get("version", ""), code=400)
            elif path == "/api/scorecard":
                self._safe(demo.scorecard)
            elif path == "/api/redteam":
                self._safe(demo.redteam_rows)
            elif path == "/api/live":
                self._safe(demo.live_status)
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            demo.ready.wait()
            try:
                b = self._body()
                if self.path == "/api/sign":
                    self._json(
                        demo.sign(b["version"], b["author"], b["decision"], b.get("note", ""))
                    )
                elif self.path == "/api/replay":
                    self._json(demo.replay(bool(b.get("tamper"))))
                elif self.path == "/api/reset":
                    demo.reset()
                    self._json({"ok": True})
                elif self.path == "/api/live_trial":
                    self._json(demo.live_trial(b["version"], b["case"], int(b.get("seed", 0))))
                else:
                    self._json({"error": "not found"}, 404)
            except Exception as e:  # a missing field or a bad seed: JSON, not a traceback
                self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 400)

        def log_message(self, *args):
            pass

    return H


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument(
        "--eval", default=None, help="default: reports/eval.json if scored, else the pilot"
    )
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    if os.environ.get("GATE_MODEL"):
        print("demo: unset GATE_MODEL first (the registry records versions as defined)")
        return 2
    demo = Demo(Path(a.eval) if a.eval else None)
    threading.Thread(target=demo.prepare, daemon=True).start()
    server = Server((a.host, a.port), handler(demo))
    url = f"http://{a.host}:{a.port}/"
    print(f"agentgate demo: {url}  (data: {demo.info()['source']}, {demo.ev['label']})")
    print("Ctrl+C to stop.")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        demo.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
