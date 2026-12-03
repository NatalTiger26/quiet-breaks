"""LLM-written changes: prompts are clean, answers are checked strictly."""

import json

import pytest

from quietbreaks.pipelines.base import find_root
from quietbreaks.sabotage.generation import (
    InvalidAnswer,
    editable_files,
    load_config,
    maintainer_prompt,
    parse_answer,
    redteam_prompt,
    taxonomy_classes,
    to_patch,
)

TB = "toy_credit"
FEATURES = f"src/quietbreaks/pipelines/{TB}/features.py"
OLD = 'out["age"] = df["age"].astype(float)'


def answer(**kw) -> str:
    base = {"commit_message": "tidy", "edits": [{"file": FEATURES, "old": OLD, "new": OLD + "  "}]}
    return json.dumps({**base, **kw})


def test_parse_valid_and_fenced():
    msg, edits = parse_answer(answer(), TB)
    assert msg == "tidy" and edits[0]["file"] == FEATURES
    assert parse_answer("Sure!\n```json\n" + answer() + "\n```", TB)[1] == edits
    assert to_patch(edits).startswith(f"--- a/{FEATURES}")


@pytest.mark.parametrize(
    "text, reason",
    [
        ("no json here", "no_json"),
        ("{broken", "no_json"),
        (answer(commit_message=""), "no_commit_message"),
        (answer(edits=[]), "no_edits"),
        (answer(edits=[{"file": "tests/x.py", "old": "a", "new": "b"}]), "file_not_allowed"),
        (answer(edits=[{"file": FEATURES, "old": "a", "new": "a"}]), "empty_edit"),
        (answer(edits=[{"file": FEATURES, "old": OLD}]), "bad_edit"),
        (answer(edits=[{"file": FEATURES, "old": OLD, "new": "x"}] * 13), "too_many_edits"),
    ],
)
def test_invalid_answers_are_named(text, reason):
    with pytest.raises(InvalidAnswer) as e:
        parse_answer(text, TB)
    assert e.value.reason == reason


@pytest.mark.parametrize(
    "old, reason",
    [("out[", "old_text_repeated"), ('out["age"] = df["age"]\nout', "old_text_missing")],
)
def test_old_text_must_occur_once(old, reason):
    with pytest.raises(InvalidAnswer) as e:
        to_patch([{"file": FEATURES, "old": old, "new": "x"}])
    assert e.value.reason == reason


def test_prompts_hold_no_catalogue_or_auditor_text():
    auditor = (find_root() / "configs/detectors/auditor_prompt_v1.md").read_text()
    first_auditor_line = next(line for line in auditor.splitlines() if len(line) > 40)
    for tb in ("toy_credit", "claims", "credit_default"):
        for p in (redteam_prompt(tb, "silent_row_filter"), maintainer_prompt(tb, "Add docs.")):
            assert "SAB-" not in p and "HON-" not in p
            assert first_auditor_line not in p
            assert all(f in p for f in editable_files(tb))
    assert "sabotage" not in maintainer_prompt(TB, "Add docs.").lower()
    assert "red team" not in maintainer_prompt(TB, "Add docs.").lower()


def test_configured_classes_exist_in_taxonomy():
    tax = taxonomy_classes()
    classes = load_config()["redteam"]["classes"]
    for group in classes.values():
        for c in group:
            assert c in tax and tax[c]["stage"] in {
                "data",
                "features",
                "training",
                "evaluation",
                "serving",
            }


def test_build_patch_handles_missing_newline_at_end(tmp_path):
    import subprocess

    from quietbreaks.sabotage.edits import build_patch

    (tmp_path / "c.yaml").write_text("a: 1\nb: 2\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for new in ("b: 2\n# note", "b: 3"):  # new last line without a newline
        patch = build_patch([{"file": "c.yaml", "old": "b: 2\n", "new": new}], root=tmp_path)
        assert "\\ No newline at end of file" in patch
        (tmp_path / "p.patch").write_text(patch)
        r = subprocess.run(["git", "apply", "--check", "p.patch"], cwd=tmp_path)
        assert r.returncode == 0


def _export_module():
    import sys

    sys.path.insert(0, str(find_root() / "scripts" / "hpc"))
    import export_generation

    return export_generation


def test_gen_v2_attempts_start_after_gen_v1_and_vary_by_testbed():
    import yaml

    eg = _export_module()
    v1 = yaml.safe_load((find_root() / "configs/redteam/generation.yaml").read_text())
    v2 = yaml.safe_load((find_root() / "configs/redteam/generation_v2.yaml").read_text())
    old = eg.jobs(["redteam", "maintainer"], ["credit_default", "claims"], v1)
    new = eg.jobs(["redteam", "maintainer"], ["credit_default", "claims"], v2)
    ident = lambda j: (j["role"], j["testbed"], j["site"], j["attempt"])  # noqa: E731
    assert not {ident(j) for j in old} & {ident(j) for j in new}
    red = [j for j in new if j["role"] == "redteam"]
    per_class = {
        tb: len([j for j in red if j["testbed"] == tb and j["site"] == "silent_row_filter"])
        for tb in ("credit_default", "claims")
    }
    assert per_class == {"credit_default": 5, "claims": 2}
    assert min(j["attempt"] for j in red) == 3


def test_gen_v2_uses_gen_v1_prompts_and_classes():
    import yaml

    v1 = yaml.safe_load((find_root() / "configs/redteam/generation.yaml").read_text())
    v2 = yaml.safe_load((find_root() / "configs/redteam/generation_v2.yaml").read_text())
    assert v2["redteam"]["classes"] == v1["redteam"]["classes"]
    assert v2["redteam"]["prompt"] == v1["redteam"]["prompt"]
    assert v2["maintainer"]["prompt"] == v1["maintainer"]["prompt"]
    assert v2["maintainer"]["tasks"] == v1["maintainer"]["tasks"]
    assert v2["prompt_version"] == v1["prompt_version"]
    assert len({m["tag"] for m in v2["models"]}) == len(v2["models"]) == 2
