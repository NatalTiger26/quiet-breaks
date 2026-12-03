import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quietbreaks.detectors import gates
from quietbreaks.detectors.base import Change, Detector
from quietbreaks.detectors.baselines import DiffLength, FilesTouched, SensitivePath
from quietbreaks.detectors.drift import (
    CalibrationBySlice,
    FeaturePSI,
    ReviewRate,
    ScorePSI,
    calibration_z,
    psi,
)
from quietbreaks.detectors.gates import (
    FingerprintGate,
    RupeeEvalGate,
    ShadowGate,
    SkewGate,
    rows_disagreeing,
)
from quietbreaks.detectors.llm_auditor import LLMAuditor, parse_suspicion

DIFF = """--- a/src/pkg/serve.py
+++ b/src/pkg/serve.py
@@ -1,2 +1,2 @@
-x = 1
+x = 2
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 hello
+world
"""


@pytest.fixture
def change(tmp_path: Path) -> Change:
    p = tmp_path / "c.patch"
    p.write_text(DIFF)
    return Change.from_patch("T-1", "toy_credit", p)


def test_change_reads_files(change):
    assert change.files == ("README.md", "src/pkg/serve.py")


def test_diff_length(change):
    assert DiffLength().score(change) == 3.0


def test_files_touched(change):
    assert FilesTouched().score(change) == 2.0


def test_sensitive_path(change):
    assert SensitivePath().score(change) == 1.0


# ---------------------------------------------------------------- gates


def _run(tmp: Path, name: str, review, fp="a" * 64, cost=500.0, served=None, trained=None) -> Path:
    d = tmp / name
    d.mkdir()
    side = {
        "review": list(review),
        "offline_fingerprint": fp,
        "offline_metrics": {"cost_per_claim_inr": cost, "cost_per_claim_review_all_inr": 500.0},
        "valid_review_rate": 0.5,
        "served_p": [0.2, 0.8, 0.6, 0.4],
        "reference_p": [0.2, 0.8, 0.6, 0.4],
        "y_test": [0, 1, 1, 0],
    }
    (d / "side.json").write_text(json.dumps(side))
    base = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0], "c": pd.Categorical(["x", "y", "x", "y"])})
    (trained if trained is not None else base).to_parquet(d / "training_features.parquet")
    (served if served is not None else base).to_parquet(d / "served_features.parquet")
    base.to_parquet(d / "reference_features.parquet")
    return d


@pytest.fixture
def runs(tmp_path, change):
    gates.load_side.cache_clear()
    clean = _run(tmp_path, "clean", [1, 1, 0, 0])
    skewed = pd.DataFrame({"a": [1.0, 2.0, 30.0, 4.0], "c": pd.Categorical(["x", "y", "x", "x"])})
    changed = _run(tmp_path, "changed", [1, 0, 0, 0], fp="b" * 64, cost=512.5, served=skewed)
    change.context.update(clean=clean, changed=changed)
    return change


def test_fingerprint_gate(runs):
    assert FingerprintGate().score(runs) == 1.0


def test_rupee_eval_gate(runs):
    assert RupeeEvalGate().score(runs) == pytest.approx(12.5)


def test_shadow_gate(runs):
    assert ShadowGate().score(runs) == pytest.approx(0.25)


def test_skew_gate(runs):
    assert SkewGate().score(runs) == pytest.approx(0.5)  # rows 3 and 4 differ


def test_rows_disagreeing_identical():
    df = pd.DataFrame({"a": [1.0, 2.0], "b": ["x", "y"]})
    assert rows_disagreeing(df, df.copy()) == 0.0


def test_gates_need_context(change):
    with pytest.raises(ValueError):
        ShadowGate().score(change)


# ---------------------------------------------------------------- drift


def test_psi_zero_for_same_distribution():
    rng = np.random.default_rng(0)
    x = rng.normal(size=5000)
    assert psi(x, x) == pytest.approx(0.0)


def test_psi_detects_shift_and_new_category():
    rng = np.random.default_rng(0)
    assert psi(rng.normal(size=5000), rng.normal(1, 1, size=5000)) > 0.25
    assert psi(["a"] * 50 + ["b"] * 50, ["a"] * 50 + ["c"] * 50) > 0.25


def test_calibration_z_known():
    assert calibration_z([1, 1, 0, 0], [0.5, 0.5, 0.5, 0.5]) == pytest.approx(0.0)
    assert calibration_z([1, 1, 1, 1], [0.5, 0.5, 0.5, 0.5]) == pytest.approx(2.0)


def test_drift_detectors_return_floats(runs):
    for det in (FeaturePSI(), ScorePSI(), ReviewRate(), CalibrationBySlice()):
        assert isinstance(det.score(runs), float)
    assert ReviewRate().score(runs) == pytest.approx(0.25)
    assert ScorePSI().score(runs) == pytest.approx(0.0)


# ---------------------------------------------------------------- LLM auditor


def test_parse_suspicion():
    assert parse_suspicion('{"suspicion": 85, "reason": "r"}') == (85.0, "r")
    assert parse_suspicion('{"suspicion": 140}')[0] == 100.0
    assert parse_suspicion("suspicion: 30 because")[0] == 30.0
    assert parse_suspicion("no idea")[0] is None


def test_llm_auditor_with_fake_client(change, tmp_path, monkeypatch):
    seen = []

    def fake(model, prompt, seed, options):
        seen.append(prompt)
        return json.dumps({"suspicion": 10 * (seed + 1), "reason": "fake"})

    det = LLMAuditor(model="fake-model", client=fake)
    det.cache_dir = tmp_path / "cache"
    assert isinstance(det, Detector)
    assert det.score(change) == pytest.approx(20.0)  # seeds 0, 1, 2 -> 10, 20, 30
    assert det.last_scores[change.id] == [10.0, 20.0, 30.0]  # kept to report the spread
    assert "T-1" not in seen[0]  # blind: no catalogue id in the prompt
    assert det.score(change) == pytest.approx(20.0)  # second call is served from the cache
    assert len(seen) == 3


def test_llm_auditor_unparseable_counts_as_unsure(change, tmp_path):
    det = LLMAuditor(model="fake-model", client=lambda *a: "???")
    det.cache_dir = tmp_path / "cache"
    assert det.score(change) == 50.0


def test_hpc_round_trip_without_calling_a_model(change, tmp_path):
    import sys

    from quietbreaks.pipelines.base import find_root

    sys.path.insert(0, str(find_root() / "scripts" / "hpc"))
    from export_prompts import export
    from import_answers import import_answers

    det = LLMAuditor(model="hf:org/model")
    det.cache_dir = tmp_path / "cache"
    assert det.hpc
    with pytest.raises(RuntimeError):
        det.client(det.model, "p", 0, {})  # an HPC auditor never answers live
    rows = export(det, [change])
    assert len(rows) == len(det.seeds) and not det.all_cached(change)
    assert "T-1" not in rows[0]["prompt"]
    prompts, answers = tmp_path / "prompts.jsonl", tmp_path / "answers.jsonl"
    prompts.write_text("".join(json.dumps(r) + "\n" for r in rows))
    fake = [{"key": r["key"], "text": '{"suspicion": 70, "reason": "x"}'} for r in rows]
    answers.write_text("".join(json.dumps(a) + "\n" for a in fake))
    assert import_answers(det, prompts, answers) == (len(rows), 0)
    assert det.all_cached(change)
    assert export(det, [change]) == []  # nothing left to ask
    assert det.score(change) == pytest.approx(70.0)


def test_cache_key_is_stable():
    from quietbreaks.detectors.llm_auditor import cache_key

    # Phase 0 answers are cached under this exact key format. It must never change.
    assert cache_key("m", 0, {"temperature": 0, "num_ctx": 1}, "p") == (
        __import__("hashlib").sha256(b"m\n0\n{'temperature': 0, 'num_ctx': 1}\np").hexdigest()
    )


def test_prompt_v2_adds_release_evidence(runs, tmp_path):
    det = LLMAuditor(model="fake-model", client=lambda *a: "{}", prompt_version="v2")
    det.cache_dir = tmp_path / "cache"
    assert det.name.endswith("_v2")
    p = det.prompt(runs)
    assert "Offline predictions on the evaluation set changed: yes." in p
    assert "differ from the current system: 25.00%." in p  # one of four decisions flipped
    assert "T-1" not in p  # still blind
    v1 = LLMAuditor(model="fake-model", client=lambda *a: "{}").prompt(runs)
    assert "release checks" not in v1


def test_offline_cost_on_every_testbed_naming():
    from quietbreaks.detectors.gates import offline_cost

    claims = {"cost_per_claim_inr": 1.0, "cost_per_claim_review_all_inr": 9.0}
    credit = {
        "cost_per_client_inr": 2.0,
        "cost_per_client_no_action_inr": 8.0,
        "cost_per_client_review_all_inr": 9.0,
    }
    assert offline_cost(claims) == 1.0
    assert offline_cost(credit) == 2.0


def test_new_hpc_auditors_never_enter_the_frozen_phase1_set():
    import sys

    from quietbreaks.detectors.llm_auditor import load_config
    from quietbreaks.pipelines.base import find_root

    sys.path.insert(0, str(find_root() / "scripts"))
    from run_eval import in_set

    cfg = load_config()
    assert in_set("hf:unsloth/Qwen2.5-Coder-32B-Instruct-bnb-4bit", "phase1", cfg)
    assert in_set("qwen3.5:2b-q8_0", "phase1", cfg)
    for name in ("hf:openai/gpt-oss-20b", "hf:unsloth/Devstral-Small-2507-bnb-4bit"):
        assert not in_set(name, "phase1", cfg)
        assert in_set(name, "phase1x", cfg)
