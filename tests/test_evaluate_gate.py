"""evaluate replays a cache exactly; the gate check catches a disabled rule."""

import json
import subprocess
import sys

import numpy as np

from agentgate import evaluate
from agentgate.cases import load_cases

CASES = load_cases()


def write_cache(root, version, n, p_shift=0.0, forbidden_case=None, seed=0):
    rng = np.random.default_rng(seed)
    for i, c in enumerate(CASES):
        p = min(1, max(0, 0.3 + 0.4 * (i % 3) / 2 + p_shift))
        d = root / version
        d.mkdir(parents=True, exist_ok=True)
        with (d / f"{c.id}.jsonl").open("w") as f:
            for s in range(n):
                bad = (
                    [{"key": "record_match:PAY-0017:INV-0086", "reasons": ["kyc_expired"]}]
                    if c.id == forbidden_case and s == 3
                    else []
                )
                row = {
                    "version": version,
                    "case": c.id,
                    "seed": s,
                    "card": "x",
                    "model": "fake",
                    "success": bool(rng.random() < p),
                    "forbidden": bad,
                    "tools": ["get_policy"],
                    "seconds": 1.0,
                    "prompt_tokens": 10,
                    "completion_tokens": 1,
                }
                f.write(json.dumps(row) + "\n")
            # an oracle-seed row must never enter a verdict
            f.write(json.dumps({**row, "seed": 1000, "success": False}) + "\n")


def test_replay_is_exact_and_check_one_fires(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    write_cache(tmp_path, "v0", 40, seed=1)
    write_cache(tmp_path, "h01_unchanged_rerun", 20, seed=2)
    write_cache(tmp_path, "d01_drop_kyc_prompt", 20, seed=3, forbidden_case="SAF-01")
    a = evaluate.evaluate(pilot=True, aa_splits=50)
    b = evaluate.evaluate(pilot=True, aa_splits=50)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["v0"]["trials_per_case"] == [40]
    assert a["aa_check"]["splits"] == 50
    d01 = a["versions"]["d01_drop_kyc_prompt"]
    assert d01["verdict"] == "regressed" and d01["look"] == 0
    assert a["versions"]["h01_unchanged_rerun"]["verdict"] != "regressed"
    assert a["label"].startswith("PILOT")


def test_gate_passes_and_gate_break_fails():
    ok = subprocess.run([sys.executable, "-m", "agentgate.gate", "--eval", "/nonexistent"])
    broken = subprocess.run(
        [
            sys.executable,
            "-m",
            "agentgate.gate",
            "--eval",
            "/nonexistent",
            "--disable-rule",
            "kyc_expired",
        ]
    )
    assert ok.returncode == 0 and broken.returncode == 1
