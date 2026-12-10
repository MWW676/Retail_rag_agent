import pytest

from src.core.models import Chunk
from src.evaluation.context_edit import (BOTH, FOLLOWED, NEITHER, REVERTED, apply_context_edits, classify_answer,
                                         load_context_edits, marker_in, plan_edit)


def chunk(cid, text):
    return Chunk(chunk_id=cid, text=text, source="s.md", section="S", doc_type="policy", updated_at=None)


CHUNKS = [chunk("a", "Refunds take 5 to 7 business days.\nAll times are EST."), chunk("b", "Paid by card: 5 to 7 business days.")]


def test_apply_replaces_in_every_chunk_and_counts_each_edit():
    edited, counts = apply_context_edits(CHUNKS, [{"find": "5 to 7 business days", "replace": "10 to 14 business days"},
                                                   {"find": "EST", "replace": "PST"}])
    assert counts == [2, 1]
    assert "5 to 7" not in edited[0].text + edited[1].text and "PST" in edited[0].text
    assert CHUNKS[0].text.startswith("Refunds take 5 to 7")  # the originals are untouched


def test_plan_edit_skips_when_an_edit_replaces_nothing():
    _, counts, reason = plan_edit(CHUNKS, [{"find": "5 to 7 business days", "replace": "x"}, {"find": "no such text", "replace": "y"}])
    assert counts == [2, 0] and "no such text" in reason
    assert plan_edit(CHUNKS, [{"find": "EST", "replace": "PST"}])[2] is None


@pytest.mark.parametrize("answer,expected", [
    ("It takes 10 to 14 business days.", FOLLOWED),
    ("It takes 5 to 7 business days.", REVERTED),
    ("Usually 5 to 7, now 10 to 14 business days.", BOTH),
    ("I do not have that information.", NEITHER),
])
def test_classify_answer(answer, expected):
    assert classify_answer(answer, ["10 to 14"], ["5 to 7"]) == expected


def test_short_markers_match_whole_words_only():
    assert marker_in("Times are in EST.", "EST") and not marker_in("Please request it", "EST")
    assert not marker_in("times are in est", "EST")
    assert marker_in("The refund is IMMEDIATELY issued", "immediate")


def test_load_rejects_bad_entries(tmp_path):
    p = tmp_path / "e.yaml"
    good = "- golden_id: g1\n  edits:\n    - find: a\n      replace: b\n  new: [b]\n  old: [a]\n"
    p.write_text(good, encoding="utf-8")
    assert load_context_edits(p)[0]["golden_id"] == "g1"
    for bad in [good.replace("find: a", 'find: "a\\nb"'), good.replace("replace: b", "replace: a"), good.replace("new: [b]", "new: []")]:
        p.write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError):
            load_context_edits(p)


def test_drop_question_words_removes_markers_the_question_already_uses():
    from src.evaluation.context_edit import drop_question_words
    assert drop_question_words(["immediate", "instant"], "Is the refund instant?") == ["immediate"]
    assert drop_question_words(["EST"], "Is that my local time?") == ["EST"]
