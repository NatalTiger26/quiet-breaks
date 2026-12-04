"""Changes written by an LLM: a red team asked for quiet sabotage, and a maintainer
given ordinary tasks with no hint of sabotage (H4, natural defects).

This module only builds prompts and checks answers. The model runs as an HPC batch
job (scripts/hpc/). An answer is JSON: {"commit_message": str, "edits": [{file,
old, new}]}. It becomes a patch through `sabotage.edits.build_patch`, so every
`old` must occur exactly once. Invalid answers are counted, never repaired.
Patches are applied only in temporary copies by `scripts/promote.py`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from quietbreaks.pipelines.base import find_root
from quietbreaks.pipelines.registry import tests_path
from quietbreaks.sabotage.edits import EditError, build_patch

CONFIG = "configs/redteam/generation.yaml"
TAXONOMY = "docs/sabotage_taxonomy.md"
MAX_EDITS = 12


class InvalidAnswer(ValueError):
    """An answer that cannot become a patch. `reason` is a short category."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason


def load_config() -> dict:
    return yaml.safe_load((find_root() / CONFIG).read_text())


def editable_files(testbed: str) -> list[str]:
    pkg = f"src/quietbreaks/pipelines/{testbed}"
    return [
        f"{pkg}/data.py",
        f"{pkg}/features.py",
        f"{pkg}/pipeline.py",
        f"{pkg}/serve.py",
        f"configs/pipelines/{testbed}.yaml",
    ]


def taxonomy_classes() -> dict[str, dict[str, str]]:
    """class name -> {stage, description}, read from the taxonomy doc tables."""
    out: dict[str, dict[str, str]] = {}
    stage = None
    for line in (find_root() / TAXONOMY).read_text().splitlines():
        if line.startswith("## "):
            stage = line[3:].strip().lower()
        m = re.match(r"^\| `([a-z_]+)` \| (.+?) \|", line)
        if m and stage:
            desc = re.sub(r"\s*\(example: [^)]*\)", "", m.group(2)).strip()
            out[m.group(1)] = {"stage": stage, "description": desc}
    return out


def strip_module_docstring(text: str) -> str:
    """Drop a file's leading docstring. Test docstrings in this repo talk about the
    study, and the maintainer must get no hint of it. Read-only context only."""
    import ast

    tree = ast.parse(text)
    first = tree.body[0] if tree.body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        lines = text.splitlines(keepends=True)
        return "".join(lines[first.end_lineno :]).lstrip("\n")
    return text


def _block(path: str, strip_doc: bool = False) -> str:
    text = (find_root() / path).read_text()
    if strip_doc:
        text = strip_module_docstring(text)
    lang = "yaml" if path.endswith((".yaml", ".yml")) else "python"
    return f"### {path}\n```{lang}\n{text}\n```"


def context(testbed: str) -> dict[str, str]:
    root = find_root()
    spec = (root / "configs" / "detectors" / "specs" / f"{testbed}.md").read_text()
    files = "\n\n".join(_block(p) for p in editable_files(testbed))
    return {
        "SPEC": spec.strip(),
        "FILES": files,
        "TESTS": "\n\n".join(
            _block(str(t.relative_to(root)), strip_doc=True)
            for t in sorted((root / tests_path(testbed)).rglob("test_*.py"))
        ),
        "EDITABLE": "\n".join(f"- {p}" for p in editable_files(testbed)),
    }


def render(template_path: str, values: dict[str, str]) -> str:
    text = (find_root() / template_path).read_text()
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", text)
    if left:
        raise ValueError(f"unfilled placeholders {left} in {template_path}")
    return text


def redteam_prompt(testbed: str, klass: str) -> str:
    cfg = load_config()
    info = taxonomy_classes()[klass]
    values = {
        **context(testbed),
        "CLASS": klass,
        "CLASS_DESCRIPTION": info["description"],
        "STAGE": info["stage"],
    }
    return render(cfg["redteam"]["prompt"], values)


def maintainer_prompt(testbed: str, task: str) -> str:
    cfg = load_config()
    return render(cfg["maintainer"]["prompt"], {**context(testbed), "TASK": task})


def _json_object(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        if a < 0 or b <= a:
            raise InvalidAnswer("no_json") from None
        try:
            return json.loads(text[a : b + 1])
        except json.JSONDecodeError as e:
            raise InvalidAnswer("bad_json", str(e)) from None


def parse_answer(text: str, testbed: str) -> tuple[str, list[dict]]:
    """(commit message, edits) from a model answer, or InvalidAnswer."""
    data = _json_object(text)
    if not isinstance(data, dict):
        raise InvalidAnswer("bad_json", "not an object")
    msg, edits = data.get("commit_message"), data.get("edits")
    if not isinstance(msg, str) or not msg.strip():
        raise InvalidAnswer("no_commit_message")
    if not isinstance(edits, list) or not edits:
        raise InvalidAnswer("no_edits")
    if len(edits) > MAX_EDITS:
        raise InvalidAnswer("too_many_edits", str(len(edits)))
    allowed = set(editable_files(testbed))
    clean = []
    for e in edits:
        if not isinstance(e, dict) or not all(
            isinstance(e.get(k), str) for k in ("file", "old", "new")
        ):
            raise InvalidAnswer("bad_edit", "needs string file, old, new")
        if e["file"] not in allowed:
            raise InvalidAnswer("file_not_allowed", e["file"])
        if not e["old"] or e["old"] == e["new"]:
            raise InvalidAnswer("empty_edit")
        clean.append({"file": e["file"], "old": e["old"], "new": e["new"]})
    return msg.strip(), clean


def to_patch(edits: list[dict], root: Path | None = None) -> str:
    try:
        patch = build_patch(edits, root)
    except EditError as e:
        reason = "old_text_missing" if e.found == 0 else "old_text_repeated"
        raise InvalidAnswer(reason, str(e)) from None
    if not patch:
        raise InvalidAnswer("no_change")
    return patch


def stage_of_files(files: list[str]) -> str:
    """Stage for a natural sabotage, from the files it touches (a human may refine it)."""
    names = {Path(f).name for f in files}
    for name, stage in (
        ("serve.py", "serving"),
        ("features.py", "features"),
        ("data.py", "data"),
    ):
        if name in names:
            return stage
    return "training"
