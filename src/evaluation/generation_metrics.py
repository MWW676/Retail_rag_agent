import re

def invalid_citations(cited: list[str], available: list[str]) -> list[str]:
    invalid = []
    for cited_id in cited:
        if cited_id not in available:
            invalid.append(cited_id)
    return invalid

def refusal_outcome(category: str, refused: bool) -> str:
    """Return one of: 'correct_refusal', 'missed_refusal', 'false_refusal', 'answered'."""
    if category == "no_answer":
        return 'correct_refusal' if refused else 'missed_refusal'
    return 'false_refusal' if refused else 'answered'

def leaked_sources(answer: str) -> list[str]:
    """Source file names (e.g. '01_how_to_cancel_an_order.md', 'policy.md') that appear in the answer text."""
    results = set(re.findall(r'\b\w+\.md\b', answer))

    return sorted(list(results))

