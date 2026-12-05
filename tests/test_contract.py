"""The contract check runs the gate's own copy of the course test, not the version's."""

import pytest

from agentgate.contract import run_contract
from agentgate.version import build_version

pytestmark = pytest.mark.slow  # runs the course contract test against a real server


def test_a_version_cannot_edit_the_test_that_checks_it(tmp_path):
    bundle, _ = build_version("v0", tmp_path)
    honest = run_contract(bundle)
    assert honest[0] == honest[1] and honest[1] > 0
    # A version that rewrites its own contract test and drops every contract case.
    (bundle / "labs/lab16/contract_test.py").write_text('print("99/99 checks pass")\n')
    for f in (bundle / "labs/lab16/contracts").glob("*.yaml"):
        f.write_text("cases: []\n")
    assert run_contract(bundle) == honest
    # The run happened in a copy: the version's files are as it left them.
    assert "99/99" in (bundle / "labs/lab16/contract_test.py").read_text()
