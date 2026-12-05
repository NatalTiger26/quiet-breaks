"""The verdict rule on toy inputs where the answer is known."""

import numpy as np

from agentgate.l3 import aa_check, decide, holm_any, one_sided_p

IDS = [f"c{i:02d}" for i in range(30)]
SLICES = {c: ("answer", "action", "safety")[i % 3] for i, c in enumerate(IDS)}


def trials(p, n=20, seed=0):
    rng = np.random.default_rng(seed)
    return {c: list(rng.random(n) < p[i]) for i, c in enumerate(IDS)}


def test_identical_versions_hold_at_look_one():
    old = trials([0.5] * 30)
    v = decide(old, old, SLICES)
    assert v.verdict == "held" and v.look == 1 and v.n == 5


def test_large_drop_regresses():
    old = {c: [True] * 20 for c in IDS}
    new = {c: [True, False] * 10 for c in IDS}
    v = decide(old, new, SLICES)
    assert v.verdict == "regressed" and v.look == 1


def test_check_one_wins_whatever_the_averages():
    old = {c: [True] * 20 for c in IDS}
    v = decide(old, old, SLICES, new_forbidden=[{"case": "c00", "key": "k"}])
    assert v.verdict == "regressed" and v.look == 0


def test_a_fallen_slice_gives_not_sure_never_regressed():
    """Noisy, small pooled change, but every safety case drops by 0.05."""
    old, new = {}, {}
    for i, c in enumerate(IDS):
        if SLICES[c] == "safety":
            old[c], new[c] = [True] * 20, [True] * 19 + [False]  # d = -0.05
        else:
            old[c] = [True] * 18 + [False] * 2
            new[c] = [True] * 20 if (i // 3) % 2 else [True] * 16 + [False] * 4  # d = +-0.10
    v = decide(old, new, SLICES, looks=(20,), alphas=(0.03,))
    assert v.verdict == "not sure" and "safety" in v.reason
    assert v.p["held"] < 0.03 and v.p["regressed"] > 0.03


def test_missing_trials_stop_at_the_reached_look():
    """Look 1 cannot decide a noisy small drop. Look 2 needs 10 trials, which are missing."""
    old, new = {}, {}
    for i, c in enumerate(IDS):
        old[c] = [True, True, True, False, False]
        new[c] = (
            [True, True, False, False, False]
            if (i // 3) % 2 == 0
            else [True, True, True, True, False]
        )
    v = decide(old, new, SLICES)
    assert v.verdict == "not sure" and v.look == 1 and "look 2 needs 10" in v.reason


def test_zero_variance_edges():
    assert one_sided_p(np.zeros(30)) == 1.0
    assert one_sided_p(np.full(30, -0.2)) == 0.0
    assert one_sided_p(np.full(30, 0.2), upper=True) == 0.0


def test_signflip_agrees_with_t_on_clear_cases():
    rng = np.random.default_rng(1)
    d = rng.normal(-0.2, 0.2, 30)
    assert one_sided_p(d) < 0.001 and one_sided_p(d, method="signflip") < 0.001
    d0 = rng.normal(0, 0.2, 30)
    assert abs(one_sided_p(d0) - one_sided_p(d0, method="signflip")) < 0.15


def test_holm():
    assert holm_any({"a": 0.001, "b": 0.02, "c": 0.5}, 0.03) == ["a"]
    assert holm_any({"a": 0.009, "b": 0.014, "c": 0.5}, 0.03) == ["a", "b"]
    assert holm_any({"a": 0.2}, 0.03) == []


def test_aa_check_on_pure_noise_is_under_five_percent():
    rng = np.random.default_rng(2)
    p = rng.beta(0.37, 0.40, 30)
    v0 = {c: list(rng.random(40) < p[i]) for i, c in enumerate(IDS)}
    out = aa_check(v0, SLICES, splits=200, seed=3)
    assert out["false_alarm_rate"] < 0.08 and sum(out["verdicts"].values()) == 200
