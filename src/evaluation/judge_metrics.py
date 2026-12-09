"""Agreement between human labels and judge verdicts. Both inputs are equal-length lists of "Y"/"N".

"N" (a bad answer) is the class the judge is meant to catch. A metric whose denominator is zero
returns None, not 0.0: "no N in the human labels" is not the same as "the judge caught none".
"""


def _check(human: list[str], judge: list[str]) -> None:
    if len(human) != len(judge):
        raise ValueError(f"length mismatch: {len(human)} human labels vs {len(judge)} judge verdicts")


def confusion_matrix(human: list[str], judge: list[str]) -> list[list[int]]:
    """Rows = human label, columns = judge verdict, order [Y, N]:
    [[human Y & judge Y, human Y & judge N], [human N & judge Y, human N & judge N]]."""
    _check(human, judge)
    classes = ["Y", "N"]
    matrix = [[0 for _ in classes] for _ in classes]

    for h, j in zip(human, judge):
        h_idx = classes.index(h)
        j_idx = classes.index(j)
        matrix[h_idx][j_idx] += 1

    return matrix


def agreement(human: list[str], judge: list[str]) -> float | None:
    """Proportion of items where the judge matches the human label."""
    _check(human, judge)
    total = len(human)
    if total == 0:
        return None
    correct = sum(1 for h, j in zip(human, judge) if h == j)
    return correct / total


def n_recall(human: list[str], judge: list[str]) -> float | None:
    """Of the answers the human labelled N, the share the judge also called N."""
    _check(human, judge)
    total_n = sum(1 for h in human if h == "N")
    if total_n == 0:
        return None
    correct_n = sum(1 for h, j in zip(human, judge) if h == "N" and j == "N")
    return correct_n / total_n


def false_alarm_rate(human: list[str], judge: list[str]) -> float | None:
    """Of the answers the human labelled Y, the share the judge wrongly called N."""
    _check(human, judge)
    total_y = sum(1 for h in human if h == "Y")
    if total_y == 0:
        return None
    false_alarms = sum(1 for h, j in zip(human, judge) if h == "Y" and j == "N")
    return false_alarms / total_y


def cohen_kappa(human: list[str], judge: list[str]) -> float | None:
    """Agreement beyond chance. None when it is undefined (no items, or both sides use one class only)."""
    total = len(human)
    if total == 0:
        return None

    matrix = confusion_matrix(human, judge)
    observed_agreement = sum(matrix[i][i] for i in range(len(matrix))) / total

    # chance agreement: for each class, (share the human gave it) x (share the judge gave it)
    expected_agreement = sum(
        sum(matrix[i]) * sum(row[i] for row in matrix) for i in range(len(matrix))
    ) / (total ** 2)

    if expected_agreement == 1:
        return None
    return (observed_agreement - expected_agreement) / (1 - expected_agreement)
