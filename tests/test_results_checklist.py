"""docs/results_checklist.md keeps up with the docs that wait on the scored run."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKLIST = (ROOT / "docs/results_checklist.md").read_text(encoding="utf-8")
# Docs whose "pending" is not a result the scored run fills: the session log, a cost
# model's "pending review", and the checklist itself.
NOT_RESULTS = {"docs/agent_log.md", "docs/decisions.md", "docs/results_checklist.md"}


def test_every_doc_that_waits_on_a_result_is_in_the_checklist():
    waiting = set()
    for p in sorted((ROOT / "docs").rglob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        if rel not in NOT_RESULTS and re.search(r"\bpending\b", p.read_text("utf-8"), re.I):
            waiting.add(rel)
    # The search still finds a known one. The demo script filled its last pending line
    # when #59 merged (a scored trial read by hand), so the poster talk is the check.
    assert "docs/demo_day/poster_talk.md" in waiting
    missing = sorted(w for w in waiting if f"`{w}`" not in CHECKLIST)
    assert not missing, f"add these to docs/results_checklist.md: {missing}"


def test_every_command_in_the_checklist_is_a_make_target():
    targets = set(re.findall(r"^([\w-]+):", (ROOT / "Makefile").read_text("utf-8"), re.M))
    named = set(re.findall(r"`(?:time )?make ([\w-]+)", CHECKLIST))
    assert {"scored-reports", "registry", "eval"} <= named
    assert named <= targets, sorted(named - targets)
