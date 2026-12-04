
SectionRef = tuple[str, str]

def hit_at_k(ranked: list[SectionRef], gold: set[SectionRef], k: int) -> bool:
    if k < 1:
        raise ValueError("k must be >= 1")
    if not len(gold):
        raise ValueError("gold set must not be empty")
    top_k = ranked[:k]
    return any((source, section) in gold for (source, section) in top_k)

def coverage_at_k(ranked: list[SectionRef], gold: set[SectionRef], k: int) -> float:
    if k < 1:
        raise ValueError("k must be >= 1")
    if not len(gold):
        raise ValueError("gold set must not be empty")
    top_k = ranked[:k]
    hits = sum(1 for (source, section) in gold if (source, section) in top_k)
    return hits / len(gold)

def reciprocal_rank(ranked: list[SectionRef], gold: set[SectionRef]) -> float:
    if not len(gold):
        raise ValueError("gold set must not be empty")
    for i, (source, section) in enumerate(ranked):
        if (source, section) in gold:
            return 1.0 / (i + 1)
    return 0.0