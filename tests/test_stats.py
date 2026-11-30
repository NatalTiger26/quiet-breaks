import numpy as np
import pytest

from quietbreaks.metrics.detection import auroc
from quietbreaks.metrics.stats import bootstrap_mean, bootstrap_two_sample


def test_bootstrap_is_seeded():
    x = np.arange(20.0)
    assert bootstrap_mean(x, seed=1) == bootstrap_mean(x, seed=1)


def test_constant_data_gives_zero_width():
    ci = bootstrap_mean(np.full(30, 7.0))
    assert ci.point == ci.low == ci.high == 7.0


def test_mean_ci_covers_point_and_shrinks_with_n():
    rng = np.random.default_rng(0)
    small = bootstrap_mean(rng.normal(0, 1, 20))
    large = bootstrap_mean(rng.normal(0, 1, 2000))
    assert small.low <= small.point <= small.high
    assert (large.high - large.low) < (small.high - small.low)


def test_mean_ci_close_to_normal_theory():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1, 400)
    ci = bootstrap_mean(x, n_boot=4000)
    half = 1.96 * x.std(ddof=1) / np.sqrt(x.size)
    assert (ci.high - ci.low) / 2 == pytest.approx(half, rel=0.1)


def test_two_sample_perfect_separation():
    ci = bootstrap_two_sample(auroc, [5, 6, 7], [0, 1, 2], n_boot=200)
    assert ci.point == ci.low == ci.high == 1.0
