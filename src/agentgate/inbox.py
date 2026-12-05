"""The author's inbox and the tracker page. Authors decide here. Nothing here acts on an agent.

    uv run python -m agentgate.inbox list
    uv run python -m agentgate.inbox sign   RUN VERSION --author NAME --decision ship|hold
    uv run python -m agentgate.inbox reject RUN VERSION --author NAME --reason ...
    uv run python -m agentgate.inbox retire CASE --author NAME --reason ...
    uv run python -m agentgate.inbox close  ISSUE --author NAME --reason ...
    uv run python -m agentgate.inbox tracker            # writes reports/tracker.html

`VERSION` is the version's name (`d01_drop_kyc_prompt`). Every command that decides
writes one event to the registry's hash-chained log (`agentgate.registry`). A
signature records the author's decision on the verdict, ship or hold. It never ships
or holds anything (R1). The tracker is one static HTML page with no script: versions
and what kind of change each was, the inbox, coverage per requirement (behaviour and
contract counted apart, N2), open issues, and the head of the event log.
"""

from __future__ import annotations

import argparse
import html
import json
import sqlite3
import sys
from pathlib import Path

import yaml

from agentgate.registry import AGENT_FILE, ROOT, Registry, RegistryError, coverage

TRACKER = ROOT / "reports/tracker.html"


def _agent_id() -> str:
    return yaml.safe_load(AGENT_FILE.read_text(encoding="utf-8"))["agent_id"]


def _e(x) -> str:
    return html.escape("" if x is None else str(x))


def _table(head: list[str], rows: list[list]) -> str:
    if not rows:
        return "<p class='none'>None.</p>"
    th = "".join(f"<th>{_e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def _where(res) -> str:
    """Which check decided: check 1 needs no look, check 2 says its look and trials per case."""
    if res is None or res["verdict"] == "not compared":
        return ""
    if res["look"] == 0:
        return "check 1"
    return f"check 2, look {res['look']}, n {res['trials_per_case']}"


def tracker_html(reg: Registry, agent_id: str) -> str:
    """The tracker page. Every value on it is read from the registry."""
    agent = reg.db.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()
    chain = reg.verify()
    # Scored runs after pilot runs, each group in the order imported, so the latest
    # scored run is shown even if a pilot was imported after it.
    runs = reg.db.execute(
        "SELECT * FROM regression_runs ORDER BY label NOT LIKE 'PILOT%', rowid"
    ).fetchall()
    latest = runs[-1]["run_id"] if runs else None

    versions = []
    for v in reg.db.execute(
        "SELECT * FROM agent_versions WHERE agent_id = ? ORDER BY kind != 'base', kind, name",
        (agent_id,),
    ):
        res = reg.db.execute(
            "SELECT * FROM evaluation_results WHERE run_id = ? AND version_id = ?",
            (latest, v["version_id"]),
        ).fetchone()
        dec = reg.decision(latest, v["version_id"]) if res else None
        decided = ""
        if dec:
            p = dec["payload"]
            decided = (
                f"{dec['actor']}: {p['decision']}"
                if dec["kind"] == "verdict.signed"
                else f"{dec['actor']}: rejected"
            )
        versions.append(
            [
                v["name"],
                v["kind"],
                ", ".join(json.loads(v["change_kinds"])) or "none",
                v["card_digest"][:12],
                v["model"],
                res["verdict"] if res else ("baseline" if v["kind"] == "base" else "no trials"),
                _where(res),
                (res["mean_d"] if res else ""),
                decided or ("waiting" if res else ""),
            ]
        )

    inbox = [
        [
            r["run_id"],
            r["name"],
            r["kind"],
            r["verdict"],
            r["reason"],
            r["mean_d"],
            r["new_forbidden_count"],
            r["label"],
        ]
        for r in reg.inbox()
    ]

    cov = coverage(reg, agent_id)
    cov_rows = [
        [c["req_id"], c["kind"], c["text"], len(c["active_cases"]), " ".join(c["active_cases"])]
        for c in cov
    ]
    summary = []
    for kind in ("behaviour", "contract"):
        reqs = [c for c in cov if c["kind"] == kind]
        covered = sum(1 for c in reqs if c["active_cases"])
        n_cases = reg.db.execute(
            "SELECT count(*) FROM test_cases WHERE agent_id = ? AND state = 'active' AND "
            + ("slice = 'contract'" if kind == "contract" else "slice != 'contract'"),
            (agent_id,),
        ).fetchone()[0]
        summary.append(
            f"<li>{_e(kind)}: {covered} of {len(reqs)} requirements have an active case. "
            f"{n_cases} active cases.</li>"
        )
    retired = [
        [r["case_id"], r["state_by"], r["state_reason"]]
        for r in reg.db.execute(
            "SELECT * FROM test_cases WHERE state = 'inactive' ORDER BY case_id"
        )
    ]
    issues = [
        [i["issue_id"], i["kind"], i["version_id"], i["text"], i["opened_at"]]
        for i in reg.db.execute("SELECT * FROM issues WHERE state = 'open' ORDER BY issue_id")
    ]
    events = [
        [e["seq"], e["at"], e["actor"], e["kind"], e["subject"], e["hash"][:12]]
        for e in reg.events()[-25:]
    ]
    run_line = (
        f"Latest run <code>{_e(latest)}</code>, from <code>{_e(runs[-1]['source'])}</code> "
        f"(sha256 {_e(runs[-1]['source_sha256'][:12])}), label <b>{_e(runs[-1]['label'])}</b>, "
        f"case set {_e(runs[-1]['case_set_sha256'][:12])}."
        if runs
        else "No run imported yet."
    )
    envs = json.loads(runs[-1]["v0_environments"]) if runs else []
    env_line = (
        "v0 ran on: "
        + "; ".join(
            f"model {_e(m)}, Ollama digest <code>{_e(d or 'not recorded')}</code>, runtime {_e(rt)}"
            for m, d, rt in envs
        )
        if envs
        else "v0's model digest and runtime: not recorded in this run."
    )
    chain_line = (
        f"Event log: {chain['events']} events, chain verified, "
        f"head <code>{_e(chain['head'])}</code>."
        if chain["ok"]
        else f"<b class='bad'>Event log does not verify: {_e(chain['problem'])}</b>"
    )
    authors = ", ".join(json.loads(agent["authors"]))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Tracker: {_e(agent["name"])}</title>
<style>
body {{ font: 14px/1.45 system-ui, sans-serif; margin: 2rem; color: #1d1d1f; max-width: 1200px; }}
h1 {{ font-size: 1.4rem; }} h2 {{ font-size: 1.1rem; margin-top: 2rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
th, td {{ border-bottom: 1px solid #ddd; padding: 4px 8px; text-align: left; vertical-align: top; }}
th {{ background: #f4f4f6; }} code {{ font-size: 12px; }} .none {{ color: #777; }}
.bad {{ color: #b00020; }} .note {{ color: #555; }}
</style></head><body>
<h1>{_e(agent["name"])}</h1>
<p>Agent <code>{_e(agent_id)}</code>. Authors who may sign: {_e(authors)}.</p>
<p>{run_line}</p>
<p>{env_line}</p>
<p>{chain_line}</p>
<p class="note">Written by <code>uv run python -m agentgate.inbox tracker</code> from the
registry. The gate gives a verdict. Only an author decides, and a decision here ships
nothing.</p>
<h2>Inbox: verdicts waiting for an author</h2>
{_table(["run", "version", "kind", "verdict", "reason", "mean d", "new forbidden", "label"], inbox)}
<h2>Versions</h2>
{
        _table(
            [
                "version",
                "kind",
                "change against v0",
                "card",
                "model",
                "verdict (latest run)",
                "where",
                "mean d",
                "decision",
            ],
            versions,
        )
    }
<h2>Coverage</h2>
<ul>{"".join(summary)}</ul>
{_table(["requirement", "kind", "text", "active cases", "cases"], cov_rows)}
<h2>Retired cases</h2>
{_table(["case", "retired by", "reason"], retired)}
<h2>Open issues</h2>
{_table(["issue", "kind", "version", "text", "opened"], issues)}
<h2>Latest events</h2>
{_table(["seq", "at", "actor", "kind", "subject", "hash"], events)}
</body></html>
"""


def _issue_id(text: str) -> int:
    """An issue number as the tracker prints it (`issue-3`) or bare (`3`)."""
    t = text.removeprefix("issue-")
    if not t.isdigit():
        raise RegistryError(f"{text!r} is not an issue id: use 3 or issue-3")
    return int(t)


def _version_id(name: str) -> str:
    return f"{_agent_id()}/{name}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--db", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    s = sub.add_parser("sign")
    s.add_argument("run")
    s.add_argument("version")
    s.add_argument("--author", required=True)
    s.add_argument("--decision", required=True, choices=["ship", "hold"])
    s.add_argument("--note", default="")
    r = sub.add_parser("reject")
    r.add_argument("run")
    r.add_argument("version")
    r.add_argument("--author", required=True)
    r.add_argument("--reason", required=True)
    for name, arg in (("retire", "case"), ("restore", "case"), ("close", "issue")):
        p = sub.add_parser(name)
        p.add_argument(arg)
        p.add_argument("--author", required=True)
        p.add_argument("--reason", required=True)
    t = sub.add_parser("tracker")
    t.add_argument("--out", default=str(TRACKER))
    a = ap.parse_args(argv)
    reg = Registry(a.db)
    try:
        if a.cmd == "list":
            items = reg.inbox()
            for i in items:
                print(
                    f"{i['run_id']}  {i['name']:38s} {i['verdict']:10s} {i['reason']}"
                    f"  [{i['label']}]"
                )
            print(f"{len(items)} waiting")
        elif a.cmd == "sign":
            reg.sign(a.run, _version_id(a.version), a.author, a.decision, a.note)
            print(f"signed: {a.version} {a.decision} by {a.author}")
        elif a.cmd == "reject":
            reg.reject(a.run, _version_id(a.version), a.author, a.reason)
            print(f"rejected: {a.version} by {a.author}, issue opened")
        elif a.cmd == "retire":
            reg.set_case_state(a.case, "inactive", a.author, a.reason)
            print(f"retired: {a.case}")
        elif a.cmd == "restore":
            reg.set_case_state(a.case, "active", a.author, a.reason)
            print(f"restored: {a.case}")
        elif a.cmd == "close":
            reg.close_issue(_issue_id(a.issue), a.author, a.reason)
            print(f"closed: issue {a.issue}")
        elif a.cmd == "tracker":
            out = Path(a.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(tracker_html(reg, _agent_id()), encoding="utf-8")
            print(f"wrote {out}")
    except (RegistryError, sqlite3.IntegrityError) as e:
        # IntegrityError: a database trigger refused it (R2), see agentgate.registry.
        print(f"refused: {e}", file=sys.stderr)
        return 2
    finally:
        reg.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
