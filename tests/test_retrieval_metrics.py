import pytest
from src.evaluation.retrieval_metrics import hit_at_k, coverage_at_k, reciprocal_rank

@pytest.fixture
def sample_golden():
    return {("source0", "section0"), ("source1", "section1"), ("source2", "section2"), ("source3", "section3")}

def test_hit_at_first_position(sample_golden):
    ranked = [("source1", "section1"), ("source4", "section4")]
    assert hit_at_k(ranked, sample_golden, 1) is True

def test_hit_at_over_k_position(sample_golden):
    ranked = [("source4", "section4"), ("source1", "section1")]
    assert hit_at_k(ranked, sample_golden, 1) is False
    assert hit_at_k(ranked, sample_golden, 2) is True

def test_no_hit(sample_golden):
    ranked = [("source4", "section4"), ("source5", "section5")]
    assert hit_at_k(ranked, sample_golden, 1) is False
    assert hit_at_k(ranked, sample_golden, 100) is False

def test_coverage_at_k(sample_golden):
    ranked = [("source0", "section0"),("source10", "section10"), ("source1", "section1")]
    assert coverage_at_k(ranked, sample_golden, 1) == 0.25
    assert coverage_at_k(ranked, sample_golden, 3) == 0.5

def test_golden_deduplication_in_coverage(sample_golden):
    ranked = [("source0", "section0"), ("source0", "section0"), ("source1", "section1")]
    assert coverage_at_k(ranked, sample_golden, 4) == 0.5

def test_source_match_section_mismatch(sample_golden):
    ranked = [("source0", "sectionX"), ("source1", "sectionY")]
    assert coverage_at_k(ranked, sample_golden, 4) == 0.0

@pytest.mark.parametrize("ranked, expected", [
    ([("source0", "section0"), ("source1", "section1"), ("source2", "section2")], 1.0 / 1),
    ([("source4", "section4"), ("source1", "section1"), ("source5", "section5")], 1.0 / 2),
    ([("source4", "section4"), ("source5", "section5"), ("source6", "section6")], 0.0),
    ([("source4", "section4"), ("source1", "section1"), ("source5", "section5"), ("source0", "section0")], 1.0 / 2)
])
def test_reciprocal_rank(sample_golden, ranked, expected):
    assert reciprocal_rank(ranked, sample_golden) == expected

def test_empty_golden_raise_error():
    ranked = [("source0", "section0"), ("source1", "section1")]
    with pytest.raises(ValueError):
        reciprocal_rank(ranked, set())

def test_hit_0_k_raise_error(sample_golden):
    ranked = [("source0", "section0"), ("source1", "section1")]
    with pytest.raises(ValueError):
        hit_at_k(ranked, sample_golden, 0)

def test_coverage_0_k_raise_error(sample_golden):
    ranked = [("source0", "section0"), ("source1", "section1")]
    with pytest.raises(ValueError):
        coverage_at_k(ranked, sample_golden, 0)


def test_parent_section_does_not_match_child_section():
    parent = ("policy.md", "Retail agent policy")
    child = ("policy.md", "Retail agent policy>Cancel pending order")
    assert hit_at_k([child], {parent}, 1) is False
    assert hit_at_k([parent], {child}, 1) is False
