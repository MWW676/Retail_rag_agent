"""Compare continuous RAGAS scores with binary labels (pure functions; stage 2, day 7, optional RAGAS comparison).

A row is flagged as bad (N) when its score is below a threshold. "Positive" below means a bad row: an injected answer
for faithfulness, a human N label for correctness."""


def auc_low_is_bad(bad_scores: list[float], good_scores: list[float]) -> float | None:
    """Chance that a randomly chosen bad row scores lower than a randomly chosen good row (ties count half).
    0.5 = no better than chance, 1.0 = every bad row is below every good row. None when either list is empty."""
    if not bad_scores or not good_scores:
        return None
    wins = sum((b < g) + 0.5 * (b == g) for b in bad_scores for g in good_scores)
    return wins / (len(bad_scores) * len(good_scores))


def sweep(bad_scores: list[float], good_scores: list[float], thresholds: list[float]) -> list[dict]:
    """For each threshold (flag a row when score < threshold): bad rows caught and good rows wrongly flagged."""
    return [{"threshold": t,
             "caught": sum(s < t for s in bad_scores), "bad_total": len(bad_scores),
             "false_alarm": sum(s < t for s in good_scores), "good_total": len(good_scores)}
            for t in thresholds]
