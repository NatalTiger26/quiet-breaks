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

# Calls that write, delete, move or copy files, or create a database file.
WRITES = {
    "write_text",
    "write_bytes",
    "unlink",
    "remove",
    "rmtree",
    "rmdir",
    "copytree",
    "copy",
    "copy2",
    "copyfile",
    "move",
    "mkdir",
    "makedirs",
    "mkdtemp",
    "rename",
    "touch",
    "connect",  # sqlite3.connect creates the file
}
# (module, function) -> why it cannot write an agent in the working tree.
# "<module>" is code outside any function.
ALLOWED_WRITES = {
    ("check1", "main"): "reports/pilot/check1_candidates.csv and its seeds CSV",
    ("cachecheck", "main"): "the --json report the user names",
    ("cachecheck", "merge"): "a merged trial cache, in a new directory, outside the agent",
    ("chart", "main"): "reports/scorecard.svg, or the --out file the user names",
    ("contract", "main"): "a temporary directory for bundles, and reports/contract.csv",
    ("contract", "_with_gate_test"): "a temporary copy of a built bundle, never the agent",
    ("contract", "run_contract"): "removes that temporary copy",
    ("demo", "__init__"): "the demo's own temporary directory, outside the repo",
    ("demo", "close"): "removes the demo's temporary directory",
    ("demo", "live_trial"): "a temporary bundle for one live trial, then removes it",
    ("demo", "prepare"): "the demo's registry copy, in its temporary directory",
    ("demo", "reset"): "copies the pristine registry over the demo's working copy (temp dir)",
    ("evaluate", "main"): "reports/eval.json and eval.md",
    ("inbox", "main"): "reports/tracker.html",
    ("l1_read", "main"): "reports/l1_read/tally.json and tally.md",
    ("l1_read", "write_sheet"): "reports/l1_read/sheet.md and sheet.csv",
    ("oracle", "main"): "reports/oracle.json and its _detail.json",
    ("registry", "__init__"): "the registry's own directory and database",
    ("registry", "build"): "a temporary directory for bundles, removed at the end",
    ("registry", "export"): "the events file the user names",
    ("redteam", "gate_attacks"): "an edited copy of the case file, in a temporary directory",
    ("redteam", "main"): "reports/redteam_gate.json and redteam_gate.md",
    ("redteam", "tamper_probe"): "a temporary directory for bundles and ledgers, then removed",
    ("redteam_agent", "main"): "reports/redteam_agent.json and redteam_agent.md",
    ("report", "main"): "reports/final_report.md, or reports/pilot/report.md with --pilot",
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
# Modules that may start a process, and why. The MCP client starts the tool server
# as a child process (`stdio_client`), so its users are listed too.
ALLOWED_PROCESS = {
    "agent": "starts the version's own Lab 16 server from its temporary bundle (stdio)",
    "contract": "runs the course contract test inside a temporary bundle",
    "redteam": "starts the Lab 16 server from temporary bundles (stdio) for the tamper probe",
    "surface": "starts the version's own Lab 16 server to read its surface (stdio)",
}
PROCESS_NAMES = {"stdio_client", "StdioServerParameters", "system", "popen", "execv", "spawnv"}
PROCESS_MODULES = {"subprocess", "multiprocessing"}


def _enclosing(tree):
    """Map every node to the name of the function that holds it, or "<module>"."""
    owner = {}

    def visit(node, name):
        for child in ast.iter_child_nodes(node):
            inner = (
                child.name if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef) else name
            )
            owner[child] = inner
            visit(child, inner)

    visit(tree, "<module>")
    return owner


def _is_write(n: ast.Call) -> bool:
    f = n.func
    name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
    if name in WRITES:
        return True
    if name == "replace":  # os.replace(a, b) and Path.replace(b) write. str.replace(a, b) does not.
        on_os = isinstance(f, ast.Attribute) and getattr(f.value, "id", None) == "os"
        return on_os or len(n.args) == 1
    if name == "open":
        mode_args = n.args[1:] if isinstance(f, ast.Name) else n.args
        modes = [*mode_args, *(k.value for k in n.keywords if k.arg == "mode")]
        return any(
            isinstance(a, ast.Constant) and isinstance(a.value, str) and set(a.value) & set("wax+")
            for a in modes
        )
    return False


def _write_sites():
    found = set()
    for p in sorted(SRC.rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        owner = _enclosing(tree)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and _is_write(n):
                found.add((p.stem, owner[n]))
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
            if any(m.split(".")[0] in PROCESS_MODULES for m in mods):
                found.add(p.stem)
            name = getattr(n, "attr", None) or getattr(n, "id", None)
            if isinstance(n, ast.Attribute | ast.Name) and name in PROCESS_NAMES:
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
