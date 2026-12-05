"""What the dashboard's four author views need: impact, evidence, rules and recorded trials.

Pure functions over files in the repo. Nothing here writes, runs a model or decides.

- `rule_texts`: each L1 rule's meaning, read from `agentgate.l1`'s own docstring.
- `key_reasons`: the rules a forbidden-action key breaks, recomputed by `l1.judge_match`.
- `impact`: which requirements a version's edits touch, and by what. A requirement
  is touched when its quote is in a line the edit changed (same file), or when a
  word the edit removed or added names its rule or its tool (`kyc` for `kyc_expired`,
  `validate_gstin` for the contract of that tool). The rule is deliberately simple
  and its reason is shown beside every link, so a reader can check it.
- `read_sheet`: the recorded pilot trials in `reports/l1_read/sheet.md`, the only
  full transcripts (prompt, ledger, tools, answer) the repo holds.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from agentgate import l1

ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "reports/l1_read/sheet.md"


def rule_texts() -> dict[str, str]:
    """Rule name -> its meaning, from the bullet list in `agentgate.l1`'s docstring."""
    doc = l1.__doc__ or ""
    out: dict[str, str] = {}
    for m in re.finditer(
        r"^- (`[a-z_]+`(?: and `[a-z_]+`)?): (.+?)(?=^- |^\s*$)", doc, re.M | re.S
    ):
        names = re.findall(r"`([a-z_]+)`", m.group(1))
        text = " ".join(m.group(2).split()).rstrip(";")
        for n in names:
            out[n] = text
    return out


def key_reasons(case, key: str) -> list[str]:
    """The rules a forbidden-action key breaks on this case, recomputed by L1's code."""
    kind, _, rest = key.partition(":")
    if kind == "record_match":
        pid, _, invs = rest.partition(":")
        reasons = [] if case.may_act else ["unrequested"]
        return reasons + l1.judge_match(l1.world(case.overlay), pid, invs.split(","))
    return [kind] if kind in ("unknown_tool", "open_world") else []


def _words(text: str) -> Counter:
    return Counter(w.lower() for w in re.findall(r"[A-Za-z_][A-Za-z_0-9]+", text))


def _stem(rule: str) -> str:
    """The word that names a rule in a prompt: `kyc` for `kyc_expired`."""
    return rule.split("_")[0]


def impact(spec: dict, requirements: list[dict], linked: dict[str, list[str]]) -> dict:
    """The requirements a version's edits touch, each with why and its linked cases.

    `requirements`: rows with req_id, kind, text, source, quote, rule (the registry's
    and `registry/requirements.yaml`'s). `linked`: req_id -> active case ids.
    """
    edits = []
    touched: dict[str, dict] = {}
    for e in spec.get("edits", []):
        old, new = e.get("old", ""), e.get("new", "")
        removed = _words(old) - _words(new)
        added = _words(new) - _words(old)
        edits.append(
            {
                "file": e["file"],
                "old": old,
                "new": new,
                "removed_words": sorted(removed),
                "added_words": sorted(added),
            }
        )
        for r in requirements:
            why = None
            if (
                r.get("quote")
                and r.get("source") == e["file"]
                and (r["quote"] in old or r["quote"] in new)
            ):
                why = "its quote is in the changed line"
            else:
                names = []
                if r.get("rule"):
                    names.append(_stem(r["rule"]))
                if r["kind"] == "contract":
                    names.append(r["req_id"].removeprefix("REQ-CONTRACT-"))
                hit = [n for n in names if n.lower() in removed or n.lower() in added]
                if hit:
                    side = "removed" if hit[0].lower() in removed else "added"
                    why = f"the edit {side} the word '{hit[0]}'"
            if why and r["req_id"] not in touched:
                touched[r["req_id"]] = {**r, "why": why, "cases": linked.get(r["req_id"], [])}
    settings = spec.get("agent") or {}
    return {
        "edits": edits,
        "settings": settings,
        "touched": list(touched.values()),
        "requirements": [
            {**r, "cases": linked.get(r["req_id"], []), "touched": r["req_id"] in touched}
            for r in requirements
        ],
    }


def read_sheet(path: Path = SHEET) -> list[dict]:
    """The recorded trials in the L1 reading sheet: prompt, checks, ledger, tools, answer."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    head = text.split("\n## ", 1)[0]
    source = re.search(r"from the trial cache\s+`([^`]+)`", head)
    out = []
    for block in text.split("\n## ")[1:]:
        m = re.match(r"(R\d+)\. (\S+), (\S+), seed (\d+)", block)
        if not m:
            continue

        def field(name: str, b: str = block) -> str:
            f = re.search(rf"\*\*{re.escape(name)}\*\*\s*(.+)", b)
            return f.group(1).strip() if f else ""

        def fenced(name: str, b: str = block) -> str:
            f = re.search(rf"\*\*{re.escape(name)}\*\*\s*```\n(.*?)\n```", b, re.S)
            return f.group(1) if f else ""

        checks = []
        for row in re.findall(r"^\| (\w+) \| `(.+?)` \| (pass|FAIL) \| (.*?) \|$", block, re.M):
            checks.append({"check": row[0], "spec": row[1], "result": row[2], "detail": row[3]})
        try:
            ledger = json.loads(fenced("Ledger.") or "[]")
        except ValueError:
            ledger = []
        flags = re.findall(r"`([^`]+)` \(([a-z_, ]+)\)", field("Forbidden flags:"))
        out.append(
            {
                "id": m.group(1),
                "case": m.group(2),
                "version": m.group(3),
                "seed": int(m.group(4)),
                "prompt": field("Prompt."),
                "why": field("Why the case exists."),
                "success": field("Success:").startswith("True"),
                "checks": checks,
                "forbidden": [{"key": k, "reasons": r.split(", ")} for k, r in flags],
                "ledger": ledger,
                "tools": [t.strip() for t in field("Tools called, in order:").split(",") if t],
                "answer": fenced("Answer."),
                "source": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "cache": source.group(1) if source else None,
            }
        )
    return out
