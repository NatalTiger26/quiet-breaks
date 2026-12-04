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
