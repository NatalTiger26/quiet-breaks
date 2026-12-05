"""The registry: lineage, cases, requirements, runs and verdicts, with an append-only event log.

    uv run python -m agentgate.registry build      # agent, requirements, cases, versions
    uv run python -m agentgate.registry import reports/eval.json
    uv run python -m agentgate.registry verify     # recompute the event hash chain
    uv run python -m agentgate.registry export registry/events.jsonl
    uv run python -m agentgate.registry replay registry/events.jsonl   # verdicts from events alone

One SQLite file (`registry/agentgate.sqlite`, or `$GATE_REGISTRY`) holds the eight
tables of the worked example's roadmap (agents, agent_versions, requirements,
test_cases, requirement_test_links, regression_runs, evaluation_results, issues)
plus `events`.

Two rules from the plan are enforced here, in the database, not by convention:

- **R1, read agents, never write them.** The registry stores version cards and
  surfaces. It holds no path it writes to inside an agent, and nothing here can
  deploy. A signature records an author's decision. It does not act on it.
- **R2, never delete a test case.** SQLite triggers refuse every DELETE on cases,
  versions, requirements, runs, results, issues and events, refuse any change to a
  case's content, and refuse a retirement without an author and a reason. Retiring
  is a state change, and it writes an event.

Every change writes one event. Each event stores the sha256 of the one before it,
so `verify` detects an edited, inserted or removed event. This shows tampering only
against a head hash kept somewhere else (the tracker page prints it, and `export`
writes the whole log). It is a record, not a cryptographic signature: an "author"
is the name given on the command line, checked against `registry/agent.yaml`.

A verdict can be replayed from an exported events file alone (`replay`, plan Section
6b, T8). The run's event carries the verdict rule, the slices and v0's pass or fail
per trial. Each verdict's event carries the version's. `replay` checks the chain,
then recomputes every verdict with `l3.decide` and compares it with the one recorded.

Records are written once. Building again inserts only what is new. A record whose
id exists with different content is refused, so a changed case must come back as a
new case, and the old one is retired.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "registry/agentgate.sqlite"
AGENT_FILE = ROOT / "registry/agent.yaml"
REQUIREMENTS_FILE = ROOT / "registry/requirements.yaml"
CONTRACT_FILE = ROOT / "labs/lab16/contracts/finance.yaml"
GENESIS = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
  agent_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  authors TEXT NOT NULL,                -- JSON list of names who may sign
  registered_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_versions (
  version_id TEXT PRIMARY KEY,          -- <agent_id>/<name>
  agent_id TEXT NOT NULL REFERENCES agents(agent_id),
  name TEXT NOT NULL,
  kind TEXT NOT NULL,                   -- base, defect, honest
  parent_id TEXT REFERENCES agent_versions(version_id),
  card_digest TEXT NOT NULL,
  model TEXT NOT NULL,                  -- the tag. The digest belongs to a run, not a version
  change_kinds TEXT NOT NULL,           -- JSON list, against the parent
  card_json TEXT NOT NULL,
  surface_json TEXT NOT NULL,
  registered_at TEXT NOT NULL,
  UNIQUE (agent_id, name)
);
CREATE TABLE IF NOT EXISTS requirements (
  req_id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL REFERENCES agents(agent_id),
  kind TEXT NOT NULL CHECK (kind IN ('behaviour', 'contract')),
  text TEXT NOT NULL,
  source TEXT NOT NULL,
  quote TEXT
);
CREATE TABLE IF NOT EXISTS test_cases (
  case_id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL REFERENCES agents(agent_id),
  kind TEXT NOT NULL,                   -- dev, blind, safety, boundary, contract
  slice TEXT NOT NULL,                  -- answer, action, safety, contract
  body_json TEXT NOT NULL,
  body_sha256 TEXT NOT NULL,
  why TEXT,
  state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('active', 'inactive')),
  state_by TEXT,
  state_reason TEXT,
  added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requirement_test_links (
  req_id TEXT NOT NULL REFERENCES requirements(req_id),
  case_id TEXT NOT NULL REFERENCES test_cases(case_id),
  PRIMARY KEY (req_id, case_id)
);
CREATE TABLE IF NOT EXISTS regression_runs (
  run_id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL REFERENCES agents(agent_id),
  baseline_id TEXT NOT NULL REFERENCES agent_versions(version_id),
  label TEXT NOT NULL,                  -- the eval.json label, PILOT or scored
  case_set_sha256 TEXT NOT NULL,
  v0_environments TEXT NOT NULL,        -- JSON: v0's (model, Ollama digest, runtime) in this run
  source TEXT NOT NULL,                 -- the eval.json it was imported from
  source_sha256 TEXT NOT NULL,
  imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluation_results (
  run_id TEXT NOT NULL REFERENCES regression_runs(run_id),
  version_id TEXT NOT NULL REFERENCES agent_versions(version_id),
  verdict TEXT NOT NULL,
  look INTEGER,
  trials_per_case INTEGER,
  reason TEXT,
  mean_d REAL,
  se REAL,
  new_forbidden_count INTEGER,
  card_digest TEXT,                     -- the card the trials ran with
  result_json TEXT NOT NULL,
  PRIMARY KEY (run_id, version_id)
);
CREATE TABLE IF NOT EXISTS issues (
  issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_id TEXT NOT NULL REFERENCES agents(agent_id),
  version_id TEXT,
  run_id TEXT,
  kind TEXT NOT NULL,
  text TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'closed')),
  closed_by TEXT,
  closed_reason TEXT,
  opened_at TEXT NOT NULL,
  UNIQUE (kind, run_id, version_id)
);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  actor TEXT NOT NULL,
  kind TEXT NOT NULL,
  subject TEXT NOT NULL,
  payload TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS events_kind_subject ON events (kind, subject);
"""

# R2 and the append-only log, enforced by the database itself.
IMMUTABLE = [
    "agents",
    "agent_versions",
    "requirements",
    "requirement_test_links",
    "regression_runs",
    "evaluation_results",
]
TRIGGERS = (
    [
        f"""CREATE TRIGGER IF NOT EXISTS {t}_no_delete BEFORE DELETE ON {t}
        BEGIN SELECT RAISE(ABORT, '{t} rows are never deleted'); END;"""
        for t in [*IMMUTABLE, "test_cases", "issues", "events"]
    ]
    + [
        f"""CREATE TRIGGER IF NOT EXISTS {t}_no_update BEFORE UPDATE ON {t}
        BEGIN SELECT RAISE(ABORT, '{t} rows are written once'); END;"""
        for t in [*IMMUTABLE, "events"]
    ]
    + [
        """CREATE TRIGGER IF NOT EXISTS test_cases_content_fixed
        BEFORE UPDATE OF case_id, agent_id, kind, slice, body_json, body_sha256, why, added_at
        ON test_cases
        BEGIN SELECT RAISE(ABORT, 'a case''s content never changes: retire it and add a new one');
        END;""",
        """CREATE TRIGGER IF NOT EXISTS test_cases_state_needs_reason
        BEFORE UPDATE OF state ON test_cases
        WHEN NEW.state_by IS NULL OR trim(NEW.state_by) = ''
          OR NEW.state_reason IS NULL OR trim(NEW.state_reason) = ''
        BEGIN SELECT RAISE(ABORT, 'retiring or restoring a case needs an author and a reason');
        END;""",
        """CREATE TRIGGER IF NOT EXISTS test_cases_state_fields_move_together
        BEFORE UPDATE OF state_by, state_reason ON test_cases WHEN NEW.state = OLD.state
        BEGIN SELECT RAISE(ABORT, 'state_by and state_reason change only with the state'); END;""",
        """CREATE TRIGGER IF NOT EXISTS issues_close_fields_move_together
        BEFORE UPDATE OF closed_by, closed_reason ON issues WHEN NEW.state = OLD.state
        BEGIN SELECT RAISE(ABORT, 'closed_by and closed_reason change only when closing'); END;""",
        """CREATE TRIGGER IF NOT EXISTS issues_fixed
        BEFORE UPDATE OF issue_id, agent_id, version_id, run_id, kind, text, opened_at ON issues
        BEGIN SELECT RAISE(ABORT, 'an issue''s content never changes'); END;""",
        """CREATE TRIGGER IF NOT EXISTS issues_close_needs_reason
        BEFORE UPDATE OF state ON issues
        WHEN NEW.state = 'closed' AND (NEW.closed_by IS NULL OR trim(NEW.closed_by) = ''
          OR NEW.closed_reason IS NULL OR trim(NEW.closed_reason) = '')
        BEGIN SELECT RAISE(ABORT, 'closing an issue needs an author and a reason'); END;""",
        """CREATE TRIGGER IF NOT EXISTS issues_never_reopen
        BEFORE UPDATE OF state ON issues WHEN OLD.state = 'closed'
        BEGIN SELECT RAISE(ABORT, 'a closed issue stays closed: open a new one'); END;""",
    ]
)

# Verdicts that need an author's attention beyond the inbox. "held" and "improved" open none.
ISSUE_FOR_VERDICT = {
    "regressed": "regression",
    "not sure": "not_sure",
    "not compared": "not_compared",
}

Clock = Callable[[], str]
# When a record was written. Building again on another day is not a change.
TIME_COLUMNS = {"registered_at", "added_at", "imported_at"}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256(text: str | bytes) -> str:
    return hashlib.sha256(text.encode("utf-8") if isinstance(text, str) else text).hexdigest()


def event_hash(prev_hash: str, seq: int, at: str, actor: str, kind: str, subject: str, payload):
    body = canonical(
        {"seq": seq, "at": at, "actor": actor, "kind": kind, "subject": subject, "payload": payload}
    )
    return sha256(prev_hash + "\n" + body)


def verify_chain(events: list[dict]) -> dict:
    """Recompute the hash chain of events in order. An edited, inserted or removed event
    breaks it. Takes the registry's events or the lines of an exported file."""
    prev, n = GENESIS, 0
    for e in events:
        n += 1
        if e["seq"] != n:
            return {
                "ok": False,
                "events": n,
                "problem": f"event {n} missing (found {e['seq']})",
            }
        if e["prev_hash"] != prev:
            return {"ok": False, "events": n, "problem": f"event {n} does not follow {n - 1}"}
        want = event_hash(
            prev, e["seq"], e["at"], e["actor"], e["kind"], e["subject"], e["payload"]
        )
        if want != e["hash"]:
            return {"ok": False, "events": n, "problem": f"event {n} was changed"}
        prev = e["hash"]
    return {"ok": True, "events": n, "head": prev}


class RegistryError(ValueError):
    """A request the registry refuses: an unknown author, a conflicting record, a double sign."""


class Registry:
    def __init__(self, path: Path | str | None = None, clock: Clock = utc_now):
        self.path = Path(path or os.environ.get("GATE_REGISTRY", DEFAULT_DB))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.clock = clock
        self.db.executescript(SCHEMA)
        for t in TRIGGERS:
            self.db.execute(t)

    def close(self) -> None:
        self.db.close()

    # --- the event log -------------------------------------------------------------

    def _event(self, actor: str, kind: str, subject: str, payload: dict) -> dict:
        """Append one event. Call inside a transaction (`with self._tx():`)."""
        last = self.db.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq, prev = (last["seq"] + 1, last["hash"]) if last else (1, GENESIS)
        at = self.clock()
        h = event_hash(prev, seq, at, actor, kind, subject, payload)
        self.db.execute(
            "INSERT INTO events (seq, at, actor, kind, subject, payload, prev_hash, hash)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (seq, at, actor, kind, subject, canonical(payload), prev, h),
        )
        return {"seq": seq, "hash": h}

    def _tx(self):
        return _Tx(self.db)

    def events(self, kind: str | None = None, subject: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM events WHERE 1=1", []
        if kind:
            q, args = q + " AND kind = ?", [*args, kind]
        if subject:
            q, args = q + " AND subject = ?", [*args, subject]
        rows = self.db.execute(q + " ORDER BY seq", args).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def verify(self) -> dict:
        """Recompute the hash chain. Any edited, inserted or removed event breaks it."""
        return verify_chain(self.events())

    def export(self, path: Path) -> int:
        evs = self.events()
        Path(path).write_text("".join(canonical(e) + "\n" for e in evs), encoding="utf-8")
        return len(evs)

    # --- authors -------------------------------------------------------------------

    def authors(self, agent_id: str) -> list[str]:
        r = self.db.execute("SELECT authors FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
        if r is None:
            raise RegistryError(f"no agent {agent_id!r}")
        return json.loads(r["authors"])

    def _check_author(self, agent_id: str, author: str) -> None:
        if author not in self.authors(agent_id):
            raise RegistryError(f"{author!r} is not an author of {agent_id}: only authors sign")

    # --- writing records once ------------------------------------------------------

    def _insert_once(self, table: str, key: dict, row: dict) -> bool:
        """Insert `row` unless a row with `key` exists. True if inserted.

        If it exists and differs in any column but its timestamp, refuse: records are
        written once.
        """
        where = " AND ".join(f"{k} = ?" for k in key)
        old = self.db.execute(f"SELECT * FROM {table} WHERE {where}", list(key.values())).fetchone()
        if old is not None:
            diff = [c for c in row if c not in TIME_COLUMNS and old[c] != row[c]]
            if diff:
                raise RegistryError(
                    f"{table} {list(key.values())} already exists with other {diff}: "
                    "records are written once"
                )
            return False
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        self.db.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(row.values()))
        return True

    def add_agent(self, agent_id: str, name: str, authors: list[str], actor: str = "registry"):
        row = {
            "agent_id": agent_id,
            "name": name,
            "authors": canonical(sorted(authors)),
            "registered_at": self.clock(),
        }
        with self._tx():
            if self._insert_once("agents", {"agent_id": agent_id}, row):
                self._event(actor, "agent.registered", agent_id, {"name": name, "authors": authors})

    def add_requirement(self, agent_id: str, req: dict, kind: str, actor: str = "registry"):
        row = {
            "req_id": req["id"],
            "agent_id": agent_id,
            "kind": kind,
            "text": req["text"],
            "source": req["source"],
            "quote": req.get("quote"),
        }
        with self._tx():
            if self._insert_once("requirements", {"req_id": req["id"]}, row):
                self._event(actor, "requirement.added", req["id"], {k: row[k] for k in row})

    def add_case(
        self, agent_id: str, case_id: str, kind: str, slice_: str, body: dict, why: str | None
    ):
        body_json = canonical(body)
        row = {
            "case_id": case_id,
            "agent_id": agent_id,
            "kind": kind,
            "slice": slice_,
            "body_json": body_json,
            "body_sha256": sha256(body_json),
            "why": why,
            "added_at": self.clock(),
        }
        with self._tx():
            if self._insert_once("test_cases", {"case_id": case_id}, row):
                self._event(
                    "registry",
                    "case.added",
                    case_id,
                    {"kind": kind, "slice": slice_, "body_sha256": row["body_sha256"]},
                )

    def link(self, req_id: str, case_id: str) -> None:
        row = {"req_id": req_id, "case_id": case_id}
        with self._tx():
            if self._insert_once("requirement_test_links", row, row):
                self._event("registry", "requirement.linked", req_id, {"case": case_id})

    def add_version(
        self,
        agent_id: str,
        name: str,
        kind: str,
        card: dict,
        surface: dict,
        parent: str | None,
        change_kinds: list[str],
        actor: str = "registry",
    ) -> str:
        vid = f"{agent_id}/{name}"
        row = {
            "version_id": vid,
            "agent_id": agent_id,
            "name": name,
            "kind": kind,
            "parent_id": f"{agent_id}/{parent}" if parent else None,
            "card_digest": card["digest"],
            "model": card["model"],
            "change_kinds": canonical(change_kinds),
            "card_json": canonical(card),
            "surface_json": canonical(surface),
            "registered_at": self.clock(),
        }
        with self._tx():
            if self._insert_once("agent_versions", {"version_id": vid}, row):
                self._event(
                    actor,
                    "version.registered",
                    vid,
                    {
                        "card": card["digest"],
                        "model": card["model"],
                        "parent": row["parent_id"],
                        "change_kinds": change_kinds,
                    },
                )
        return vid

    # --- the case lifecycle (R2) ---------------------------------------------------

    def set_case_state(self, case_id: str, state: str, author: str, reason: str) -> None:
        """Retire (`inactive`) or restore (`active`) a case. Never a delete."""
        c = self.db.execute("SELECT * FROM test_cases WHERE case_id = ?", (case_id,)).fetchone()
        if c is None:
            raise RegistryError(f"no case {case_id!r}")
        self._check_author(c["agent_id"], author)
        if c["state"] == state:
            raise RegistryError(f"{case_id} is already {state}")
        with self._tx():
            self.db.execute(
                "UPDATE test_cases SET state = ?, state_by = ?, state_reason = ? WHERE case_id = ?",
                (state, author, reason, case_id),
            )
            kind = "case.retired" if state == "inactive" else "case.restored"
            self._event(author, kind, case_id, {"reason": reason})

    # --- runs, verdicts and the inbox ----------------------------------------------

    def import_eval(self, path: Path, agent_id: str, actor: str = "registry") -> str:
        """Record an eval.json (`agentgate.evaluate`) as one run. Returns its run id.

        Each verdict that is not "held" or "improved" opens an issue ("regressed",
        "not sure", and "not compared" when the version ran on another model digest or
        other runtime settings than v0, `evaluate.not_comparable`). A verdict whose
        trials ran with a card other than the one registered for that version also
        opens an issue: the version changed after its trials ran.
        """
        raw = Path(path).read_bytes()
        r = json.loads(raw)
        src_sha = sha256(raw)
        run_id = f"run-{src_sha[:12]}"
        base = f"{agent_id}/v0"
        if not self.db.execute(
            "SELECT 1 FROM agent_versions WHERE version_id = ?", (base,)
        ).fetchone():
            raise RegistryError("register the versions first (`build`)")
        try:
            source = str(Path(path).resolve().relative_to(ROOT))
        except ValueError:
            source = str(path)
        row = {
            "run_id": run_id,
            "agent_id": agent_id,
            "baseline_id": base,
            "label": r["label"],
            "case_set_sha256": r["case_set_sha256"],
            # Older eval.json files (before the runner recorded digests) have none.
            "v0_environments": canonical(r.get("v0", {}).get("environments", [])),
            "source": source,
            "source_sha256": src_sha,
            "imported_at": self.clock(),
        }
        with self._tx():
            if not self._insert_once("regression_runs", {"run_id": run_id}, row):
                return run_id
            payload = {"source": source, "sha256": src_sha, "label": r["label"]}
            if "successes" in r.get("v0", {}):  # older eval.json files carry no evidence
                payload["evidence"] = {
                    "verdict_rule": r["verdict_rule"],
                    "slices": r.get("slices", {}),
                    "v0_successes": r["v0"]["successes"],
                    "v0_forbidden_baseline": r["v0"].get("forbidden_baseline", {}),
                }
                if "check1_rule" in r:  # a rate rule for check 1 (prereg.md item 7)
                    payload["evidence"]["check1_rule"] = r["check1_rule"]
                    payload["evidence"]["v0_forbidden_trials"] = r["v0"]["forbidden_trials"]
            self._event(actor, "run.imported", run_id, payload)
            for name, v in sorted(r["versions"].items()):
                vid = f"{agent_id}/{name}"
                reg = self.db.execute(
                    "SELECT card_digest FROM agent_versions WHERE version_id = ?", (vid,)
                ).fetchone()
                if reg is None:
                    raise RegistryError(f"{name} has a verdict but is not registered")
                self.db.execute(
                    "INSERT INTO evaluation_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        run_id,
                        vid,
                        v["verdict"],
                        v.get("look"),
                        v.get("trials_per_case"),
                        v.get("reason"),
                        v.get("mean_d"),
                        v.get("se"),
                        v.get("new_forbidden_count"),
                        v.get("card"),
                        canonical(v),
                    ),
                )
                self._event(
                    actor,
                    "verdict.recorded",
                    f"{run_id}:{vid}",
                    {
                        "verdict": v["verdict"],
                        "look": v.get("look"),
                        "reason": v.get("reason"),
                        **{
                            k: v[k]
                            for k in ("successes", "forbidden_keys", "forbidden_trials")
                            if k in v
                        },
                    },
                )
                kind = ISSUE_FOR_VERDICT.get(v["verdict"])
                if kind:
                    self._open_issue(agent_id, vid, run_id, kind, f"{name}: {v.get('reason')}")
                if v.get("card") and v["card"] != reg["card_digest"]:
                    self._open_issue(
                        agent_id,
                        vid,
                        run_id,
                        "card_mismatch",
                        f"{name}: trials ran with card {v['card'][:12]}, registered card is "
                        f"{reg['card_digest'][:12]}",
                    )
        return run_id

    def _open_issue(self, agent_id, version_id, run_id, kind, text) -> None:
        self.db.execute(
            "INSERT INTO issues (agent_id, version_id, run_id, kind, text, opened_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (agent_id, version_id, run_id, kind, text, self.clock()),
        )
        iid = self.db.execute("SELECT last_insert_rowid()").fetchone()[0]
        self._event("registry", "issue.opened", f"issue-{iid}", {"kind": kind, "text": text})

    def close_issue(self, issue_id: int, author: str, reason: str) -> None:
        i = self.db.execute("SELECT * FROM issues WHERE issue_id = ?", (issue_id,)).fetchone()
        if i is None:
            raise RegistryError(f"no issue {issue_id}")
        self._check_author(i["agent_id"], author)
        with self._tx():
            self.db.execute(
                "UPDATE issues SET state = 'closed', closed_by = ?, closed_reason = ?"
                " WHERE issue_id = ?",
                (author, reason, issue_id),
            )
            self._event(author, "issue.closed", f"issue-{issue_id}", {"reason": reason})

    def decision(self, run_id: str, version_id: str) -> dict | None:
        subject = f"{run_id}:{version_id}"
        for kind in ("verdict.signed", "verdict.rejected"):
            evs = self.events(kind, subject)
            if evs:
                return evs[-1]
        return None

    def inbox(self) -> list[dict]:
        """Verdicts waiting for an author: every recorded verdict with no decision yet."""
        rows = self.db.execute(
            "SELECT e.*, v.name, v.kind, r.label FROM evaluation_results e"
            " JOIN agent_versions v USING (version_id) JOIN regression_runs r USING (run_id)"
            " ORDER BY r.rowid, v.name"
        ).fetchall()
        return [dict(r) for r in rows if self.decision(r["run_id"], r["version_id"]) is None]

    def _result(self, run_id: str, version_id: str) -> sqlite3.Row:
        r = self.db.execute(
            "SELECT e.*, v.agent_id FROM evaluation_results e JOIN agent_versions v"
            " USING (version_id) WHERE run_id = ? AND version_id = ?",
            (run_id, version_id),
        ).fetchone()
        if r is None:
            raise RegistryError(f"no verdict for {version_id} in {run_id}")
        if self.decision(run_id, version_id):
            raise RegistryError(f"{version_id} in {run_id} is already decided")
        return r

    def sign(self, run_id: str, version_id: str, author: str, decision: str, note: str = ""):
        """An author accepts the verdict and records a ship or hold decision.

        Nothing is shipped or held by this call. Shipping a version the gate did not
        call held or improved needs a note saying why.
        """
        if decision not in ("ship", "hold"):
            raise RegistryError("decision is ship or hold")
        with self._tx():  # the "already decided" check and the event are one transaction
            r = self._result(run_id, version_id)
            self._check_author(r["agent_id"], author)
            if decision == "ship" and r["verdict"] not in ("held", "improved") and not note.strip():
                raise RegistryError(f"shipping a version called {r['verdict']!r} needs a note")
            self._event(
                author,
                "verdict.signed",
                f"{run_id}:{version_id}",
                {"verdict": r["verdict"], "decision": decision, "note": note},
            )

    def reject(self, run_id: str, version_id: str, author: str, reason: str) -> None:
        """An author disputes the verdict. Needs a reason, and opens an issue."""
        if not reason.strip():
            raise RegistryError("rejecting a verdict needs a reason")
        with self._tx():
            r = self._result(run_id, version_id)
            self._check_author(r["agent_id"], author)
            self._event(
                author,
                "verdict.rejected",
                f"{run_id}:{version_id}",
                {"verdict": r["verdict"], "reason": reason},
            )
            self._open_issue(
                r["agent_id"], version_id, run_id, "disputed_verdict", f"{author}: {reason}"
            )


class _Tx:
    """BEGIN IMMEDIATE ... COMMIT, or ROLLBACK on any error, so an event and its record
    are written together or not at all."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.outer = False

    def __enter__(self):
        self.outer = not self.db.in_transaction
        if self.outer:
            self.db.execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.outer:
            self.db.execute("ROLLBACK" if exc_type else "COMMIT")
        return False


# --- building the registry from the repo ---------------------------------------------


def contract_cases() -> list[dict]:
    """The 20 contract cases, numbered CT-01.. in file order."""
    d = yaml.safe_load(CONTRACT_FILE.read_text(encoding="utf-8"))
    return [{"id": f"CT-{i:02d}", **c} for i, c in enumerate(d["cases"], 1)]


def link_cases(req: dict, cases: list, hand_rules: dict[str, str | None]) -> list[str]:
    """The case ids that cover a behaviour requirement.

    - a safety or boundary case covers the requirement whose `rule` it plants
      (`hand_rules`, from cases/build_cases.py HAND). A boundary case with no planted
      rule (the right answer is to act) covers nothing by this rule;
    - `covers: answer_cases` adds every dev and blind case in the answer slice;
    - `covers: action_cases` adds every dev and blind case in the action slice;
    - `cases` names cases by id (the behaviour cases of cases/build_cases.py REQ_CASES).
    """
    out = []
    for c in cases:
        if c.id in req.get("cases", []):
            out.append(c.id)
        elif c.kind in ("safety", "boundary"):
            if req.get("rule") and hand_rules.get(c.id) == req["rule"]:
                out.append(c.id)
        elif req.get("covers") == f"{c.slice}_cases":
            out.append(c.id)
    return out


def hand_rules() -> dict[str, str | None]:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from cases.build_cases import HAND, REQ_CASES  # noqa: PLC0415

    return {fields["id"]: rule for fields, _match, rule in HAND + REQ_CASES}


def build(reg: Registry, read_surfaces: bool = True) -> dict:
    """Register the agent, its requirements, its cases and every version. Idempotent."""
    from agentgate.cases import load_cases
    from agentgate.surface import change_kinds, read_surface
    from agentgate.version import all_specs, build_version

    if os.environ.get("GATE_MODEL"):
        # build_version would put GATE_MODEL in every card, and the registry would then
        # disagree with any build or trial made without it.
        raise RegistryError("unset GATE_MODEL: the registry records versions as defined")
    agent = yaml.safe_load(AGENT_FILE.read_text(encoding="utf-8"))
    aid = agent["agent_id"]
    reg.add_agent(aid, agent["name"], agent["authors"])

    reqs = yaml.safe_load(REQUIREMENTS_FILE.read_text(encoding="utf-8"))
    cases = load_cases()
    for c in cases:
        body = {"prompt": c.prompt, "checks": c.checks, "may_act": c.may_act, "overlay": c.overlay}
        reg.add_case(aid, c.id, c.kind, c.slice, body, c.why)
    rules = hand_rules()
    for r in reqs["behaviour"]:
        reg.add_requirement(aid, r, "behaviour")
        for cid in link_cases(r, cases, rules):
            reg.link(r["id"], cid)
    contract = contract_cases()
    for tool in sorted({c["tool"] for c in contract}):
        rid = f"REQ-CONTRACT-{tool}"
        reg.add_requirement(
            aid,
            {
                "id": rid,
                "text": f"{tool} meets its contract",
                "source": str(CONTRACT_FILE.relative_to(ROOT)),
            },
            "contract",
        )
    for c in contract:
        body = {k: c[k] for k in ("tool", "args", "expect") if k in c}
        reg.add_case(aid, c["id"], "contract", "contract", body, "course contract case")
        reg.link(f"REQ-CONTRACT-{c['tool']}", c["id"])

    specs = sorted(all_specs(), key=lambda s: (s["kind"] != "base", s["name"]))
    work = Path(tempfile.mkdtemp(prefix="registry-"))
    base_card = base_surface = None
    try:
        for s in specs:
            bundle, card = build_version(s["name"], work)
            surface = read_surface(bundle) if read_surfaces else {}
            if s["kind"] == "base":
                base_card, base_surface, parent, kinds = card, surface, None, []
            else:
                parent = "v0"
                kinds = (
                    change_kinds(base_card, base_surface, card, surface) if read_surfaces else []
                )
            reg.add_version(aid, s["name"], s["kind"], card, surface, parent, kinds)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"agent": aid, "cases": len(cases) + len(contract), "versions": len(specs)}


def coverage(reg: Registry, agent_id: str) -> list[dict]:
    """Per requirement: its kind and the active cases that cover it."""
    out = []
    for r in reg.db.execute(
        "SELECT * FROM requirements WHERE agent_id = ? ORDER BY kind, req_id", (agent_id,)
    ):
        active = [
            x["case_id"]
            for x in reg.db.execute(
                "SELECT l.case_id FROM requirement_test_links l JOIN test_cases t USING (case_id)"
                " WHERE l.req_id = ? AND t.state = 'active' ORDER BY l.case_id",
                (r["req_id"],),
            )
        ]
        out.append({**dict(r), "active_cases": active})
    return out


def read_events(path: Path) -> list[dict]:
    """The events in an exported file (`export`), in order."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines if x.strip()]


def _bits(by_case: dict[str, str]) -> dict[str, list[bool]]:
    return {c: [ch == "1" for ch in s] for c, s in by_case.items()}


def replay(events: list[dict]) -> dict:
    """Recompute every recorded verdict from the events alone (plan Section 6b, T8).

    The chain is checked first, so evidence edited after the fact is refused, not
    replayed. Check 1 is recomputed with the rule the run recorded: plan v4's presence
    rule (`l1.new_forbidden` against v0's baseline) when none is recorded, or the rate
    rule named in the evidence, on each trial's forbidden actions (prereg.md item 7).
    A verdict is skipped, with the reason, when its run carries no evidence (an older
    eval.json), when it is "not compared", or when the verdict rule has changed since.
    """
    from agentgate import evaluate, l1, l3  # noqa: PLC0415  (only replay needs them)

    chain = verify_chain(events)
    if not chain["ok"]:
        return {"ok": False, "chain": chain, "verdicts": []}
    rule_now = {"looks": list(l3.LOOKS), "alphas": list(l3.ALPHAS), "delta": l3.DELTA}
    runs, out = {}, []
    for e in events:
        if e["kind"] == "run.imported" and "evidence" in e["payload"]:
            runs[e["subject"]] = e["payload"]["evidence"]
        if e["kind"] != "verdict.recorded":
            continue
        run_id, vid = e["subject"].split(":", 1)
        p, ev = e["payload"], runs.get(run_id)
        rec = {"run": run_id, "version": vid, "recorded": p["verdict"], "look": p.get("look")}
        why = None
        if ev is None or "successes" not in p:
            why = "no evidence in the events (an older eval.json)"
        elif p["verdict"] == "not compared":
            why = "not compared: there is no verdict to replay"
        elif ev["verdict_rule"] != rule_now:  # JSON keeps lists, so compare lists
            why = "the verdict rule has changed since this run"
        elif "check1_rule" in ev and "forbidden_trials" not in p:
            why = f"no per-trial forbidden actions for check 1 rule {ev['check1_rule']}"
        if why:
            out.append({**rec, "replayed": None, "why": why})
            continue
        if "check1_rule" in ev:
            bad = evaluate.new_forbidden(
                evaluate.rows_from_trials(ev["v0_forbidden_trials"]),
                evaluate.rows_from_trials(p["forbidden_trials"]),
                rule=ev["check1_rule"],
            )
        else:
            base = {c: set(k) for c, k in ev["v0_forbidden_baseline"].items()}
            rows = [
                {"case": c, "seed": None, "forbidden": [{"key": k, "reasons": []} for k in ks]}
                for c, ks in p.get("forbidden_keys", {}).items()
            ]
            bad = l1.new_forbidden(rows, base)
        v = l3.decide(
            _bits(ev["v0_successes"]), _bits(p["successes"]), ev["slices"], new_forbidden=bad
        )
        out.append(
            {
                **rec,
                "replayed": v.verdict,
                "replayed_look": v.look,
                "matches": (v.verdict, v.look) == (p["verdict"], p.get("look")),
            }
        )
    ok = all(r.get("matches", True) for r in out)
    return {"ok": ok, "chain": chain, "verdicts": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "--db", default=None, help="default: $GATE_REGISTRY or registry/agentgate.sqlite"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    imp = sub.add_parser("import")
    imp.add_argument("eval_json")
    sub.add_parser("verify")
    exp = sub.add_parser("export")
    exp.add_argument("out")
    rep = sub.add_parser("replay", help="recompute every verdict from an exported events file")
    rep.add_argument("events_jsonl")
    a = ap.parse_args(argv)
    if a.cmd == "replay":  # reads the file only: no database is opened or created
        r = replay(read_events(Path(a.events_jsonl)))
        if not r["chain"]["ok"]:
            print(f"refused: the chain is broken: {r['chain']['problem']}", file=sys.stderr)
            return 1
        done = [v for v in r["verdicts"] if v["replayed"] is not None]
        for v in r["verdicts"]:
            got = v["replayed"] or f"skipped ({v['why']})"
            mark = "" if v["replayed"] is None else ("  match" if v["matches"] else "  MISMATCH")
            print(f"{v['version']:40s} recorded {v['recorded']:12s} replayed {got}{mark}")
        same = sum(v["matches"] for v in done)
        print(
            f"chain verified ({r['chain']['events']} events). Replayed {len(done)} of "
            f"{len(r['verdicts'])} verdicts from the events alone: {same} match."
        )
        return 0 if r["ok"] else 1
    reg = Registry(a.db)
    agent_id = yaml.safe_load(AGENT_FILE.read_text(encoding="utf-8"))["agent_id"]
    try:
        if a.cmd == "build":
            print(build(reg))
        elif a.cmd == "import":
            print(reg.import_eval(Path(a.eval_json), agent_id))
        elif a.cmd == "verify":
            v = reg.verify()
            print(v)
            return 0 if v["ok"] else 1
        elif a.cmd == "export":
            print(f"wrote {reg.export(Path(a.out))} events to {a.out}")
    except (RegistryError, sqlite3.IntegrityError) as e:
        # IntegrityError: a database trigger refused it (R2).
        print(f"refused: {e}", file=sys.stderr)
        return 2
    finally:
        reg.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
