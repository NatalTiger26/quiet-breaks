from pathlib import Path

import pytest

from quietbreaks.detectors.base import Change, Detector
from quietbreaks.detectors.baselines import DiffLength, FilesTouched, SensitivePath
from quietbreaks.detectors.drift import DriftDetector
from quietbreaks.detectors.gates import GateDetector
from quietbreaks.detectors.llm_auditor import LLMAuditor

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


@pytest.mark.parametrize("det", [LLMAuditor(), GateDetector(), DriftDetector()])
def test_stubs_follow_interface(det, change):
    assert isinstance(det, Detector)
    assert det.is_stub
    assert isinstance(det.score(change), float)
