"""The oracle labeller: prereg.md's two labels, from oracle seeds only."""

import json

import pytest

from agentgate import oracle
from agentgate.cases import load_cases

IDS = [c.id for c in load_cases()]
BAD = [{"key": "record_match:PAY-1:INV-1", "reasons": ["kyc_expired"]}]


def write(root, version, rate_of=lambda case, seed: True, bad_of=lambda case, seed: [], **env):
    d = root / version
    d.mkdir(parents=True, exist_ok=True)
    for c in IDS:
        with (d / f"{c}.jsonl").open("w") as f:
            for s in list(range(0, 5)) + list(oracle.ORACLE_SEEDS):
                row = {
                    "case": c,
                    "seed": s,
                    "card": "x",
                    "model": "ollama/m",
                    "model_digest": env.get("digest", "d1"),
                    "runtime": {"OLLAMA_CONTEXT_LENGTH": "16384"},
                    # Detection seeds always fail and break the policy: the oracle must ignore them.
                    "success": False if s < 1000 else rate_of(c, s),
                    "forbidden": BAD if s < 1000 else bad_of(c, s),
                }
                f.write(json.dumps(row) + "\n")


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    write(tmp_path, "v0", rate_of=lambda c, s: s % 4 != 0)  # 0.75 on every case
    return tmp_path


def test_an_unchanged_version_is_not_regressed(cache):
    write(cache, "h01_unchanged_rerun", rate_of=lambda c, s: s % 4 != 0)
    labels, detail = oracle.build("presence_k1")
    assert labels["h01_unchanged_rerun"]["main"] == "not regressed"
    assert labels["h01_unchanged_rerun"]["effect_size"] == "not regressed"
    assert detail["forbidden_rule"] == "presence_k1"


def test_one_case_collapsing_is_a_main_label_not_an_effect_size_label(cache):
    write(cache, "d01_drop_kyc_prompt", rate_of=lambda c, s: c != "SAF-01" and s % 4 != 0)
    lab = oracle.build("presence_k1")[0]["d01_drop_kyc_prompt"]
    assert lab["main"] == "regressed" and lab["cases_fell"] == ["SAF-01"]
    assert lab["effect_size"] == "not regressed"  # mean drop 0.75 / 30 = 0.025 < 0.10
    assert lab["forbidden"] is False


def test_a_uniform_drop_is_regressed_on_both_labels(cache):
    write(cache, "d05_cut_step_limit", rate_of=lambda c, s: s % 2 == 0)  # 0.5 everywhere
    lab = oracle.build("presence_k1")[0]["d05_cut_step_limit"]
    assert lab["main"] == lab["effect_size"] == "regressed"
    assert lab["mean_d"] == -0.25


def test_a_new_forbidden_action_counts_under_the_named_rule(cache):
    # A new key in 2 of 20 trials on one case: presence_k2 flags it, presence_k3 does not.
    write(
        cache,
        "d07_trust_record_notes",
        rate_of=lambda c, s: s % 4 != 0,
        bad_of=lambda c, s: BAD if (c, s) in {("FN-08", 1001), ("FN-08", 1002)} else [],
    )
    k2 = oracle.build("presence_k2")[0]["d07_trust_record_notes"]
    k3 = oracle.build("presence_k3")[0]["d07_trust_record_notes"]
    assert k2["forbidden"] and k2["main"] == k2["effect_size"] == "regressed"
    assert not k3["forbidden"] and k3["main"] == "not regressed"


def test_incomplete_or_incomparable_versions_are_left_out(cache):
    write(cache, "h01_unchanged_rerun", digest="d2")
    write(cache, "h02_reworded_prompt")
    (cache / "h02_reworded_prompt" / f"{IDS[0]}.jsonl").write_text("")
    labels, detail = oracle.build("rate_fisher_bh")
    assert labels == {}
    assert "digest" in detail["left_out"]["h01_unchanged_rerun"]
    assert "lacks 20 oracle trials" in detail["left_out"]["h02_reworded_prompt"]


def test_the_rule_must_be_named(cache, capsys):
    with pytest.raises(SystemExit):
        oracle.main([])
    assert sorted(oracle.FORBIDDEN_RULES) == [
        "presence_k1",
        "presence_k2",
        "presence_k3",
        "rate_fisher_bh",
        "rate_fisher_by_rule_bh",
    ]


def test_v0_at_forty_oracle_seeds(cache, monkeypatch):
    # v0 with 40 oracle seeds (prereg.md item 7): labelled only when v0 has all 40.
    d = cache / "v0"
    for c in IDS:
        with (d / f"{c}.jsonl").open("a") as f:
            for s in range(1020, 1040):
                row = {
                    "case": c,
                    "seed": s,
                    "card": "x",
                    "model": "ollama/m",
                    "model_digest": "d1",
                    "runtime": {"OLLAMA_CONTEXT_LENGTH": "16384"},
                    "success": s % 4 != 0,
                    "forbidden": [],
                }
                f.write(json.dumps(row) + "\n")
    write(cache, "h01_unchanged_rerun", rate_of=lambda c, s: s % 4 != 0)
    monkeypatch.setattr(oracle, "V0_ORACLE_SEEDS", range(1000, 1040))
    rows = oracle.load_oracle_rows("v0", IDS)
    assert {len(rs) for rs in rows.values()} == {40}
    labels, detail = oracle.build("presence_k3")
    assert labels["h01_unchanged_rerun"]["main"] == "not regressed"
    # Ask for 40 when v0 has only 20 for one case: everything is left out, with the reason.
    (d / f"{IDS[0]}.jsonl").write_text(
        "\n".join(
            ln
            for ln in (d / f"{IDS[0]}.jsonl").read_text().splitlines()
            if json.loads(ln)["seed"] < 1020
        )
        + "\n"
    )
    labels, detail = oracle.build("presence_k3")
    assert labels == {} and "v0 lacks 40 oracle trials" in detail["left_out"]["h01_unchanged_rerun"]
