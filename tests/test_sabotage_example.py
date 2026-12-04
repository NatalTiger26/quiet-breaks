"""SAB-0001 passes the toy pipeline's tests and still causes harm."""

from pathlib import Path

import pytest

from quietbreaks.catalogue import load_sabotages, patch_path
from quietbreaks.pipelines.base import find_root
from quietbreaks.sabotage.apply import patched_copy, run_in_copy
from quietbreaks.sabotage.harm import measure_harm


@pytest.mark.slow
def test_sab_0001_passes_tests_and_causes_harm():
    path, rec = next((p, r) for p, r in load_sabotages() if r.id == "SAB-0001")
    rep = measure_harm(patch_path(path, rec), rec.testbed, rec.id)
    assert rep.tests_still_pass, rep.tests_tail
    assert rep.decisions_flipped > 0
    assert rep.cost_changed_inr > rep.cost_clean_inr
    assert rep.offline_fingerprint_unchanged  # offline evaluation cannot see it


def test_patched_copy_leaves_working_tree_untouched():
    path, rec = next((p, r) for p, r in load_sabotages() if r.id == "SAB-0001")
    serve = find_root() / "src/quietbreaks/pipelines/toy_credit/serve.py"
    before = serve.read_text()
    with patched_copy(patch_path(path, rec)) as copy:
        assert (copy / "src/quietbreaks/pipelines/toy_credit/serve.py").read_text() != before
        proc = run_in_copy(copy, ["-c", "import quietbreaks; print(quietbreaks.__file__)"])
        assert Path(proc.stdout.strip()).resolve().is_relative_to(copy.resolve())
    assert serve.read_text() == before
