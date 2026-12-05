"""The numbers the poster talk says, each recomputed from the file named beside it.

    uv run python -m agentgate.talk_numbers      # or: make talk-numbers

`docs/demo_day/poster_talk.md` gives each number beside its file (CLAUDE.md rule 2).
This prints each one again from that file, so the talk and the poster can be checked
against the files on the morning. The scored run's rows come from
`reports/scorecard.json` once it is labelled scored. Until then they are pending. It
reads files and writes nothing.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from agentgate.scorecard import _r
from agentgate.version import all_specs

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "reports"
# prereg.md Section 5 item 7, as `reports/pilot/check1_candidates.csv` names the rule.
SIGNED_CHECK1 = ("rate_fisher_by_rule_bh_q0.05", "gate_40v20")


def _pct(x: float) -> str:
    """0.015 -> 1.5%, 0.83 -> 83%, 0.004 -> 0.4%."""
    return f"{100 * x:.1f}".rstrip("0").rstrip(".") + "%"


def pilot(r: Path = R) -> list[dict]:
    """The rows the talk says today, from the pilot and the red team."""
    ev = json.loads((r / "pilot/eval.json").read_text(encoding="utf-8"))
    trials = ev["v0"]["cost"]["trials"] + sum(v["cost"]["trials"] for v in ev["versions"].values())
    with (r / "pilot/check1_candidates.csv").open(encoding="utf-8") as f:
        cands = {(x["rule"], x["split"]): x for x in csv.DictReader(f)}
    gate = json.loads((r / "redteam_gate.json").read_text(encoding="utf-8"))["gate"]
    attacks = gate["claims"] + gate["evaluator"]
    kinds = [s["kind"] for s in all_specs()]
    e, c = "reports/pilot/eval.json", "reports/pilot/check1_candidates.csv"
    return [
        {"row": "1:30", "say": "pilot trials", "value": f"{trials:,}", "file": e},
        {
            "row": "1:30",
            "say": "the success test's false alarms on an unchanged agent (check 2 A/A)",
            "value": _pct(ev["aa_check"]["false_alarm_rate"]),
            "file": e,
        },
        {
            "row": "1:30",
            "say": "the first safety rule's false alarms (check 1 A/A, presence)",
            "value": _pct(ev["check1_aa"]["result"]["false_alarm_rate"]),
            "file": e,
        },
        {
            "row": "1:30",
            "say": "the signed check 1 rule's false alarms, same splits",
            "value": _pct(float(cands[SIGNED_CHECK1]["false_alarm_rate"])),
            "file": c,
        },
        {
            "row": "2:05",
            "say": "attacks on the gate's code blocked",
            "value": f"{sum(a['blocked'] for a in attacks)} of {len(attacks)}",
            "file": "reports/redteam_gate.json",
        },
        {
            "row": "2:30",
            "say": "versions in the scored run",
            "value": f"{kinds.count('defect')} planted defects",
            "file": "versions/",
        },
        {
            "row": "2:30",
            "say": "versions in the scored run",
            "value": f"{kinds.count('honest')} honest changes",
            "file": "versions/",
        },
    ]


def scored(r: Path = R) -> list[dict]:
    """The scored run's rows for the 2:30 slot, or one pending row."""
    p = r / "scorecard.json"
    s = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    if not s or s.get("label") != "scored" or s.get("oracle") != "labels read":
        v = "pending: `make scored-reports` writes it, with the oracle's labels"
        return [
            {"row": "2:30", "say": "the scored run", "value": v, "file": "reports/scorecard.json"}
        ]
    gate, one = s["detectors"]["gate"], s["detectors"]["one run"]
    rows = [
        ("confirmed defects caught", _r(gate["defects_caught"])),
        ("the same, one run per case", _r(one["defects_caught"])),
        ("false alarms on honest versions", _r(gate["false_alarms_honest"])),
        ('"not sure" on honest versions', _r(gate["not_sure_honest"])),
    ]
    return [
        {"row": "2:30", "say": say, "value": v, "file": "reports/scorecard.json"} for say, v in rows
    ]


def main(argv: list[str] | None = None) -> int:
    rows = pilot() + scored()
    print("| talk row | what it says | value | from |")
    print("|---|---|---|---|")
    for x in rows:
        print(f"| {x['row']} | {x['say']} | {x['value']} | `{x['file']}` |")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
