"""Mutation operators: every mutant applies, neutral ones keep predictions, seeds reproduce."""

import ast
import subprocess
import sys

import pytest

from quietbreaks.pipelines.base import find_root
from quietbreaks.sabotage.apply import patched_copy, run_in_copy
from quietbreaks.sabotage.mutations import BUILDERS, NEUTRAL, mutants, rename_local

sys.path.insert(0, str(find_root() / "scripts"))
from gen_mutants import spread_sample  # noqa: E402

ALL = [m for tb in BUILDERS for m in mutants(tb)]


def test_keys_unique_and_every_site_has_a_variant():
    assert len({(m.site.testbed, m.key) for m in ALL}) == len(ALL)
    assert all(m.site.variants for m in ALL)


@pytest.mark.parametrize("m", ALL, ids=lambda m: f"{m.site.testbed}:{m.key}")
def test_every_mutant_applies_and_parses(m, tmp_path):
    patch = tmp_path / "m.patch"
    patch.write_text(m.patch())
    root = find_root()
    proc = subprocess.run(
        ["git", "apply", "--check", str(patch)], cwd=root, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    new = (root / m.site.file).read_text().replace(m.site.old, m.site.variants[m.variant])
    if m.site.file.endswith(".py"):
        ast.parse(new)


def test_rename_local_skips_attributes_and_strings():
    old, new = rename_local(
        "src/quietbreaks/pipelines/claims/serve.py", "predict_many", "p", "probs"
    )
    assert "probs = self.model.predict_proba" in new
    assert "p_reject=float(x)" in new  # a keyword argument is not the local name
    assert "p_reject" in old and "probs_reject" not in new


def test_same_seed_same_sample():
    ms = mutants("claims")
    a = [m.key for m in spread_sample(ms, 20, 3)]
    assert a == [m.key for m in spread_sample(ms, 20, 3)]
    assert a != [m.key for m in spread_sample(ms, 20, 4)]
    assert len({k.rsplit(".v", 1)[0] for k in a}) == 20  # 20 different sites first


@pytest.mark.slow
@pytest.mark.parametrize(
    "m",
    [m for m in mutants("toy_credit") if m.site.family == NEUTRAL],
    ids=lambda m: m.key,
)
def test_neutral_toy_mutants_keep_the_fingerprint(m, tmp_path):
    code = (
        "from quietbreaks.pipelines.registry import get_testbed\n"
        "print(get_testbed('toy_credit').run().fingerprint)\n"
    )
    patch = tmp_path / "m.patch"
    patch.write_text(m.patch())
    prints = []
    for p in (None, patch):
        with patched_copy(p) as copy:
            proc = run_in_copy(copy, ["-c", code])
            assert proc.returncode == 0, proc.stderr[-2000:]
            prints.append(proc.stdout.strip().splitlines()[-1])
    assert prints[0] == prints[1]
