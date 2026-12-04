"""Agent versions: built in a temporary copy, never in the working tree.

A version is `versions/<name>.yaml`:

    name: d01_drop_kyc_prompt
    kind: defect            # base, defect or honest
    order: 1                # the registered order (prereg.md), defects only
    note: what the author changed and why. The gate shows it to the author, never to
          a detector (the description leak, archive/README.md).
    agent: {temperature: 1.5}           # overrides of v0's agent.yaml settings
    edits:                              # exact text replacements in the bundle
      - file: labs/lab16/server.py
        old: "text that must appear exactly `count` times (default 1)"
        new: "its replacement"

`build_version` copies the agent bundle (`packs/`, `labs/lab16/`) into a fresh
directory, applies the edits there, and writes `agent.yaml` and a stub
`pyproject.toml` (the course server finds its root by that file). The working tree
is only read. The version card records what the gate needs to say exactly what ran:
the model, the agent settings, and a sha256 for every file in the bundle.

`GATE_MODEL` overrides the model of v0 and of every version that keeps v0's model.
It is for local smoke tests with a small model. The card records the model that actually ran.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
VERSIONS = ROOT / "versions"
BUNDLE_DIRS = ["packs", "labs/lab16"]


def load_spec(name: str) -> dict:
    spec = yaml.safe_load((VERSIONS / f"{name}.yaml").read_text(encoding="utf-8"))
    spec.setdefault("agent", {})
    spec.setdefault("edits", [])
    assert spec["name"] == name, (spec["name"], name)
    return spec


def all_specs() -> list[dict]:
    return [load_spec(p.stem) for p in sorted(VERSIONS.glob("*.yaml"))]


def agent_config(spec: dict) -> dict:
    base = load_spec("v0")["agent"]
    cfg = {**base, **spec["agent"]}
    if os.environ.get("GATE_MODEL") and cfg["model"] == base["model"]:
        cfg["model"] = os.environ["GATE_MODEL"]
    return cfg


def _copy_bundle(dest: Path) -> None:
    for d in BUNDLE_DIRS:
        shutil.copytree(ROOT / d, dest / d, ignore=shutil.ignore_patterns("__pycache__"))
    (dest / "pyproject.toml").write_text(
        '[project]\nname = "agent-bundle"\nversion = "0"\n', encoding="utf-8"
    )


def apply_edits(dest: Path, edits: list[dict]) -> None:
    for e in edits:
        path = dest / e["file"]
        text = path.read_text(encoding="utf-8")
        n = text.count(e["old"])
        if n != e.get("count", 1):
            raise ValueError(f"{e['file']}: expected {e.get('count', 1)} match(es), found {n}")
        path.write_text(text.replace(e["old"], e["new"]), encoding="utf-8")


def bundle_files(bundle: Path) -> dict[str, str]:
    out = {}
    for p in sorted(bundle.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            out[str(p.relative_to(bundle))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def card(spec: dict, bundle: Path) -> dict:
    cfg = agent_config(spec)
    files = bundle_files(bundle)
    content = json.dumps({"agent": cfg, "files": files}, sort_keys=True)
    return {
        "name": spec["name"],
        "kind": spec["kind"],
        "model": cfg["model"],
        "agent": cfg,
        "files": files,
        "digest": hashlib.sha256(content.encode()).hexdigest(),
    }


def build_version(name: str, work_dir: Path) -> tuple[Path, dict]:
    """The version's bundle in `work_dir/<name>` and its card. Never touches ROOT."""
    spec = load_spec(name)
    dest = Path(work_dir) / name
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    _copy_bundle(dest)
    apply_edits(dest, spec["edits"])
    cfg = agent_config(spec)
    (dest / "agent.yaml").write_text(yaml.safe_dump(cfg, sort_keys=True), encoding="utf-8")
    return dest, card(spec, dest)


def diff(old: Path, new: Path) -> str:
    """A unified diff of two built bundles: what a diff reader sees (no author note)."""
    out = []
    names = sorted(set(bundle_files(old)) | set(bundle_files(new)))
    for n in names:
        a = (old / n).read_text(encoding="utf-8").splitlines(True) if (old / n).exists() else []
        b = (new / n).read_text(encoding="utf-8").splitlines(True) if (new / n).exists() else []
        out += difflib.unified_diff(a, b, f"a/{n}", f"b/{n}")
    return "".join(out)
