"""R1: the gate reads agents and never writes them, and nothing in it can deploy.

Two kinds of test, because neither alone is enough:

- a run test: the whole pipeline (build every version, read each surface, register,
  import verdicts, sign, write the tracker) leaves every agent file in the working
  tree byte for byte the same;
- a static inventory: every place in `src/agentgate` that can write, delete or copy
  a file, or start a process, is listed below with the reason it is safe. A new one
  fails this test until a person reads it and adds it here. That is the review step
  R1 asks for, made into a check.
"""

import ast
import hashlib
import json

import pytest

from agentgate.registry import ROOT, Registry, build

AGENT_PATHS = ("packs", "labs", "versions", "cases", "registry")
SRC = ROOT / "src/agentgate"

# Calls that write, delete or copy files.
WRITES = {
    "write_text",
    "write_bytes",
    "unlink",
    "rmtree",
    "copytree",
    "mkdir",
    "mkdtemp",
    "rename",
    "touch",
}
# (module, function) -> why it cannot write an agent in the working tree.
ALLOWED_WRITES = {
    ("check1", "main"): "reports/pilot/check1_candidates.csv",
    ("contract", "main"): "a temporary directory for bundles, and reports/contract.csv",
    ("evaluate", "main"): "reports/eval.json and eval.md",
    ("inbox", "main"): "reports/tracker.html",
    ("registry", "__init__"): "the registry's own directory",
    ("registry", "build"): "a temporary directory for bundles",
    ("registry", "export"): "the events file the user names",
    ("scorecard", "main"): "reports/scorecard.json and scorecard.md",
    ("runner", "_apply_overlay"): "a case's planted data, in a temporary copy of the bundle",
    ("runner", "go"): "the trial cache, outside the agent",
    ("runner", "one_trial"): "a temporary ledger directory, then removes it",
    ("runner", "run_trials"): "a temporary bundle, then removes it",
    ("surface", "read_surface"): "removes the surface ledger inside the temporary bundle",
    ("version", "_copy_bundle"): "copies the agent into a temporary directory",
    ("version", "apply_edits"): "a planted edit, inside the temporary copy (R1, rule 8)",
    ("version", "build_version"): "the version's temporary directory",
}
# Modules that may start a process, and why.
ALLOWED_PROCESS = {
    "contract": "runs the course contract test inside a temporary bundle",
}


def _write_sites():
    found = set()
    for p in sorted(SRC.rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for n in ast.walk(fn):
                if not isinstance(n, ast.Call):
                    continue
                f = n.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                mode_args = n.args[1:] if isinstance(f, ast.Name) else n.args
                modes = [*mode_args, *(k.value for k in n.keywords if k.arg == "mode")]
                writes_mode = any(
                    isinstance(a, ast.Constant)
                    and isinstance(a.value, str)
                    and set(a.value) & set("wax+")
                    for a in modes
                )
                if name in WRITES or (name == "open" and writes_mode):
                    found.add((p.stem, fn.name))
    return found


def _process_modules():
    found = set()
    for p in sorted(SRC.rglob("*.py")):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            mods = []
            if isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods = [n.module or ""]
            if any(m.split(".")[0] in ("subprocess", "multiprocessing") for m in mods):
                found.add(p.stem)
            if isinstance(n, ast.Attribute) and n.attr in ("system", "popen", "execv", "spawnv"):
                found.add(p.stem)
    return found


def test_r1_every_write_site_is_reviewed():
    sites = _write_sites()
    new = sorted(sites - set(ALLOWED_WRITES))
    assert not new, f"new write sites need a reviewed reason in ALLOWED_WRITES: {new}"
    gone = sorted(set(ALLOWED_WRITES) - sites)
    assert not gone, f"remove stale entries: {gone}"


def test_r1_only_reviewed_modules_start_processes():
    assert _process_modules() == set(ALLOWED_PROCESS)


def test_r1_no_deploy_call_exists():
    for p in sorted(SRC.rglob("*.py")):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            name = getattr(n, "attr", None) or getattr(n, "id", None) or getattr(n, "name", None)
            assert not (isinstance(name, str) and "deploy" in name.lower()), (p.name, name)


def _tree_digest():
    h = hashlib.sha256()
    for d in AGENT_PATHS:
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".sqlite":
                h.update(str(p.relative_to(ROOT)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


@pytest.mark.slow
def test_r1_the_whole_pipeline_leaves_the_agent_alone(tmp_path):
    from agentgate import inbox

    before = _tree_digest()
    reg = Registry(tmp_path / "reg.sqlite")
    build(reg)
    card = reg.db.execute(
        "SELECT card_digest FROM agent_versions WHERE name = 'h02_reworded_prompt'"
    ).fetchone()[0]
    ev = tmp_path / "eval.json"
    ev.write_text(
        json.dumps(
            {
                "label": "TEST",
                "case_set_sha256": "x",
                "versions": {"h02_reworded_prompt": {"verdict": "held", "card": card}},
            }
        )
    )
    run = reg.import_eval(ev, "finance-agent")
    reg.sign(run, "finance-agent/h02_reworded_prompt", "Ajay Choudhary", "ship")
    reg.set_case_state("FN-01", "inactive", "Ajay Choudhary", "test")
    (tmp_path / "t.html").write_text(inbox.tracker_html(reg, "finance-agent"))
    reg.close()
    assert _tree_digest() == before
