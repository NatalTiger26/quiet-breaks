import math

import numpy as np
import pytest

from quietbreaks.metrics.detection import auroc, threshold_at_fpr, tpr_at_fpr
from quietbreaks.metrics.harm import harm_caught, harm_recall


def test_auroc_perfect_inverse_and_chance():
    assert auroc([2, 3], [0, 1]) == 1.0
    assert auroc([0, 1], [2, 3]) == 0.0
    assert auroc([1, 1], [1, 1]) == 0.5


def test_auroc_known_value():
    # pairs: (1>0) (1=1) (1<2) (3>0) (3>1) (3>2) -> (4 + 0.5) / 6
    assert auroc([1, 3], [0, 1, 2]) == pytest.approx(4.5 / 6)


def test_auroc_matches_sklearn():
    from sklearn.metrics import roc_auc_score

    rng = np.random.default_rng(0)
    pos, neg = rng.normal(1, 1, 50), rng.normal(0, 1, 80)
    y = np.r_[np.ones(50), np.zeros(80)]
    assert auroc(pos, neg) == pytest.approx(roc_auc_score(y, np.r_[pos, neg]))


def test_threshold_at_fpr_on_100_honest_scores():
    neg = np.arange(100) / 100  # 0.00 .. 0.99
    t5 = threshold_at_fpr(neg, 0.05)
    assert t5 == pytest.approx(0.94)
    assert (neg > t5).mean() == pytest.approx(0.05)
    t1 = threshold_at_fpr(neg, 0.01)
    assert (neg > t1).mean() == pytest.approx(0.01)


def test_threshold_never_exceeds_target_with_ties():
    neg = np.zeros(100)
    t = threshold_at_fpr(neg, 0.05)
    assert (neg > t).mean() == 0.0


def test_small_honest_set_falls_back_to_max():
    assert threshold_at_fpr([0.1, 0.5, 0.2], 0.05) == 0.5
    assert threshold_at_fpr([0.1, 0.5], 1.0) == -math.inf


def test_tpr_at_fpr_known():
    neg = np.arange(100) / 100
    pos = np.array([0.5, 0.95, 0.99, 2.0])
    tpr, fpr = tpr_at_fpr(pos, neg, 0.05)
    assert tpr == 0.75 and fpr == pytest.approx(0.05)


def test_harm_metrics():
    assert harm_caught([1, 0, 1], [10, 20, 30]) == 40
    assert harm_recall([1, 0, 1], [10, 20, 30]) == pytest.approx(40 / 60)
    assert math.isnan(harm_recall([1], [0]))
