from src.evaluation.ragas_scoring import auc_low_is_bad, sweep


def test_auc_perfect_chance_and_ties():
    assert auc_low_is_bad([0.1, 0.2], [0.8, 0.9]) == 1.0
    assert auc_low_is_bad([0.8, 0.9], [0.1, 0.2]) == 0.0
    assert auc_low_is_bad([0.5], [0.5]) == 0.5
    assert auc_low_is_bad([], [0.5]) is None


def test_sweep_counts_rows_below_threshold():
    out = sweep([0.2, 0.9], [0.95, 1.0, 0.6], [0.5, 1.0])
    assert out[0] == {"threshold": 0.5, "caught": 1, "bad_total": 2, "false_alarm": 0, "good_total": 3}
    assert out[1]["caught"] == 2 and out[1]["false_alarm"] == 2
