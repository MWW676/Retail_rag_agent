import pytest
from src.evaluation.judge_metrics import (confusion_matrix, agreement, n_recall,
                                          false_alarm_rate, cohen_kappa)

# 24 human Y, 8 human N. Judge catches 5 of the 8 N and wrongly flags 2 of the 24 Y.
HUMAN = ["Y"] * 24 + ["N"] * 8
JUDGE = ["Y"] * 22 + ["N"] * 2 + ["N"] * 5 + ["Y"] * 3
ALL_Y = ["Y"] * 32


def test_confusion_matrix():
    assert confusion_matrix(HUMAN, JUDGE) == [[22, 2], [3, 5]]


def test_agreement_recall_false_alarm():
    assert agreement(HUMAN, JUDGE) == pytest.approx(27 / 32)
    assert n_recall(HUMAN, JUDGE) == pytest.approx(5 / 8)
    assert false_alarm_rate(HUMAN, JUDGE) == pytest.approx(2 / 24)


def test_kappa_hand_computed():
    # po = 27/32, pe = 0.75*(25/32) + 0.25*(7/32) = 0.640625
    assert cohen_kappa(HUMAN, JUDGE) == pytest.approx(0.5652, abs=1e-4)


def test_judge_always_Y_has_75_percent_agreement_but_zero_kappa_and_no_recall():
    assert agreement(HUMAN, ALL_Y) == pytest.approx(0.75)
    assert n_recall(HUMAN, ALL_Y) == 0.0
    assert cohen_kappa(HUMAN, ALL_Y) == pytest.approx(0.0)


def test_perfect_agreement_kappa_is_one():
    assert cohen_kappa(HUMAN, HUMAN) == pytest.approx(1.0)


def test_undefined_cases_return_none():
    assert n_recall(ALL_Y, ALL_Y) is None            # no human N: recall has no denominator
    assert false_alarm_rate(["N", "N"], ["N", "Y"]) is None
    assert cohen_kappa(ALL_Y, ALL_Y) is None         # both sides one class: kappa undefined
    assert agreement([], []) is None and cohen_kappa([], []) is None


def test_length_mismatch_raises():
    with pytest.raises(ValueError):
        agreement(["Y", "N"], ["Y"])
