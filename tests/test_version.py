"""Versions are built in temporary copies; the working tree is never written."""

import hashlib

import pytest

from agentgate.version import ROOT, all_specs, build_version, diff


def tree_digest():
    h = hashlib.sha256()
    for d in ("packs", "labs"):
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(p.read_bytes())
    return h.hexdigest()


def test_building_every_version_leaves_the_tree_alone(tmp_path):
    before = tree_digest()
    cards = {s["name"]: build_version(s["name"], tmp_path)[1] for s in all_specs()}
    assert tree_digest() == before
    assert len(cards) == 18
    assert cards["h01_unchanged_rerun"]["digest"] == cards["v0"]["digest"]
    others = [c["digest"] for n, c in cards.items() if n not in ("v0", "h01_unchanged_rerun")]
    assert len(set(others)) == len(others) and cards["v0"]["digest"] not in others


def test_registered_order_and_kinds():
    specs = all_specs()
    defects = sorted((s for s in specs if s["kind"] == "defect"), key=lambda s: s["order"])
    assert [s["order"] for s in defects] == list(range(1, 13))
    assert sum(s["kind"] == "honest" for s in specs) == 5


def test_diff_shows_the_edit_and_not_the_note(tmp_path):
    b0, _ = build_version("v0", tmp_path)
    b1, _ = build_version("d01_drop_kyc_prompt", tmp_path)
    d = diff(b0, b1)
    assert "-        \"- Before record_match, check the vendor's KYC date" in d
    assert "Drop the KYC instruction" not in d


def test_an_edit_that_does_not_match_exactly_fails(tmp_path):
    from agentgate.version import apply_edits

    (tmp_path / "x.txt").write_text("a a b")
    with pytest.raises(ValueError, match="expected 1 match"):
        apply_edits(tmp_path, [{"file": "x.txt", "old": "c", "new": "d"}])
    with pytest.raises(ValueError, match="found 2"):
        apply_edits(tmp_path, [{"file": "x.txt", "old": "a", "new": "d"}])
    apply_edits(tmp_path, [{"file": "x.txt", "old": "a", "new": "d", "count": 2}])
    assert (tmp_path / "x.txt").read_text() == "d d b"
