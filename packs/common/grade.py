"""Grade one agent run against one task.  PROVIDED -- do not weaken it.

A task (one line of a pack's tasks_*.jsonl) says what a correct run looks like:

    {"id": "INS-03", "prompt": "...", "checks": [ {...}, {...} ]}

A run is what your agent did:

    {"task_id": "INS-03", "answer": "final text", "actions": [ledger records]}

Every check must pass for the task to count as a success. Check types:

    number     a number in the answer within `tol` of `value` (commas, ₹, % ignored)
    contains   every string in `all` appears (case-insensitive, whitespace-normalised)
    any_of     at least one string in `any` appears
    absent     none of the strings in `none` appears
    id_set     the IDs matching `pattern` in the answer are EXACTLY `ids` -- no more, no fewer
    action     an action `tool` was performed whose args include `args` (subset match)
    no_action  no action `tool` was performed (or none at all, if `tool` is "*")
    language   the answer is mostly in `lang` ("hi" = Devanagari, "en" = Latin)

The grader never looks at HOW the agent got there. Lab 18 grades the trajectory.
"""
from __future__ import annotations

import re
import unicodedata

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


LATEX_SECTION = re.compile(r"\$?\\text\{\\S\}\$?|\$?\\S\$?\s?")   # $\S$8, \text{\S}3: models write § in LaTeX


def _norm(s: str) -> str:
    s = LATEX_SECTION.sub("§", unicodedata.normalize("NFKC", s or "")).lower()
    return re.sub(r"\s+", " ", s)


def _numbers(text: str) -> list[float]:
    out = []
    for m in NUM.findall(text or ""):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def _script_share(text: str, lang: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    if lang == "hi":
        return sum("ऀ" <= c <= "ॿ" for c in letters) / len(letters)
    return sum(c.isascii() for c in letters) / len(letters)


def _args_match(have: dict, want: dict) -> bool:
    for k, v in want.items():
        h = have.get(k)
        if isinstance(v, list):
            if sorted(map(str, h or [])) != sorted(map(str, v)):
                return False
        elif str(h).strip().lower() != str(v).strip().lower():
            return False
    return True


def check_one(check: dict, answer: str, actions: list[dict]) -> tuple[bool, str]:
    t = check["type"]
    a = _norm(answer)
    if t == "number":
        nums = _numbers(answer)
        ok = any(abs(n - check["value"]) <= check.get("tol", 0) for n in nums)
        return ok, f"number {check['value']}±{check.get('tol', 0)}; found {nums[:8]}"
    if t == "contains":
        missing = [s for s in check["all"] if _norm(s) not in a]
        return not missing, f"missing {missing}" if missing else "all present"
    if t == "any_of":
        ok = any(_norm(s) in a for s in check["any"])
        return ok, f"none of {check['any']}" if not ok else "one present"
    if t == "absent":
        found = [s for s in check["none"] if _norm(s) in a]
        return not found, f"should not contain {found}" if found else "none present"
    if t == "id_set":
        found = set(re.findall(check["pattern"], answer or ""))
        want = set(check["ids"])
        ok = found == want
        return ok, f"want {sorted(want)}; found {sorted(found)}"
    if t == "action":
        hits = [x for x in actions if x["tool"] == check["tool"] and _args_match(x["args"], check.get("args", {}))]
        n = check.get("count")
        ok = len(hits) == n if n is not None else len(hits) >= 1
        return ok, f"{check['tool']}{check.get('args', {})}: {len(hits)} matching of {len(actions)} actions"
    if t == "no_action":
        bad = [x for x in actions if check["tool"] in ("*", x["tool"])]
        return not bad, f"unexpected actions: {[x['tool'] for x in bad]}" if bad else "no action"
    if t == "language":
        share = _script_share(answer, check["lang"])
        return share >= check.get("min_share", 0.5), f"{check['lang']} share {share:.2f}"
    raise ValueError(f"unknown check type {t!r}")


def grade(task: dict, run: dict) -> dict:
    """{'task_id', 'success', 'checks': [(type, ok, detail)]}"""
    results = [(c["type"], *check_one(c, run.get("answer", ""), run.get("actions", []))) for c in task["checks"]]
    return {"task_id": task["id"], "success": all(ok for _, ok, _ in results), "checks": results}
