"""Labelling workbench: queue, item view, blind labelling and the judge reveal. Same fakes as the live tests."""
import pytest

from src.evaluation.label_store import load_label_rows, load_labels
from tests.test_webapp_live import _generate, _retrieve, client  # noqa: F401  (the fixture and helpers)
from webapp.api import deps


@pytest.fixture
def asked(client, tmp_path, monkeypatch):
    monkeypatch.setattr(deps, "LABELS_LOG", tmp_path / "labels.jsonl")
    ret = _retrieve(client)
    _generate(client, ret)
    return ret["live_id"]


def test_new_question_waits_in_the_queue(client, asked):
    q = client.get("/api/workbench/queue").json()
    assert q["counts"] == {"unlabelled": 1, "labelled": 0}
    assert q["unlabelled"][0]["live_id"] == asked and q["unlabelled"][0]["question"] == "Can I cancel?"
    assert q["unlabelled"][0]["judge"] is None  # the verdict is not shown before a label


def test_item_shows_answer_and_cited_chunk_but_no_judge_before_a_label(client, asked):
    client.post("/api/live/judge", json={"live_id": asked})  # the verdict already exists from the Ask page
    item = client.get(f"/api/workbench/item/{asked}").json()
    assert item["answer"]["answer"].startswith("Yes") and item["label"] is None and item["judge"] is None
    assert [c["is_cited"] for c in item["retrieved"]] == [False, True, False]


def test_label_is_saved_then_judge_is_revealed(client, asked):
    out = client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y", "note": "ok"}).json()
    assert out["label"]["faithful"] == "Y" and out["judge"]["faithful"]["verdict"] == "Y"
    assert load_labels(deps.LABELS_LOG)[f"live-{asked}"]["source"] == "live"
    item = client.get(f"/api/workbench/item/{asked}").json()
    assert item["label"]["note"] == "ok" and item["judge"]["faithful"]["verdict"] == "Y"
    assert client.get("/api/workbench/queue").json()["counts"] == {"unlabelled": 0, "labelled": 1}
    assert client.get("/api/workbench/queue").json()["labelled"][0]["judge"] == "Y"


def test_relabelling_keeps_history_and_latest_wins(client, asked):
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y"})
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "N", "note": "changed my mind"})
    assert client.get(f"/api/workbench/item/{asked}").json()["label"]["faithful"] == "N"
    assert len(deps.LABELS_LOG.read_text().splitlines()) == 2


def test_label_becomes_a_row_without_golden_id_or_split(client, asked):
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "N"})
    rows = load_label_rows(deps.LABELS_LOG, deps.RUNS_LOG, deps.LIVE_LOG, golden={})
    assert [(r["sample_id"], r["faithful"], r["correct"], r["golden_id"], r["split"]) for r in rows] == \
           [(f"live-{asked}", "N", "", "", "")]


def test_bad_requests(client, asked):
    assert client.post("/api/workbench/label", json={"live_id": asked, "faithful": "maybe"}).status_code == 400
    assert client.post("/api/workbench/label", json={"live_id": "nope", "faithful": "Y"}).status_code == 404
    assert client.get("/api/workbench/item/nope").status_code == 404


def test_label_is_kept_when_there_is_no_api_key(client, asked, monkeypatch):
    monkeypatch.setattr(deps, "live_available", lambda: False)
    out = client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y"}).json()
    assert out["label"]["faithful"] == "Y" and out["judge"]["status"] == "UNAVAILABLE"


class RefusingLLM:
    def generate_text(self, user_msg, sys_instructions="", temperature=1.0):
        result = {"answer": "I can't help with that.", "cited_chunk_ids": [], "refused": True}
        return {"status": "SUCCESS", "result": result, "metadata": {"token_used": {}}}


def test_refusals_are_not_judged_and_take_na(client, tmp_path, monkeypatch):
    from webapp.api import routes_live
    monkeypatch.setattr(deps, "LABELS_LOG", tmp_path / "labels.jsonl")
    monkeypatch.setattr(routes_live, "_llm", lambda model: RefusingLLM())
    ret = _retrieve(client)
    _generate(client, ret)
    live_id = ret["live_id"]
    assert client.post("/api/live/judge", json={"live_id": live_id}).json()["status"] == "NOT_APPLICABLE"
    item = client.get(f"/api/workbench/item/{live_id}").json()
    assert item["faithful_applicable"] is False
    assert client.post("/api/workbench/label", json={"live_id": live_id, "faithful": "Y"}).status_code == 400
    out = client.post("/api/workbench/label", json={"live_id": live_id, "faithful": "N/A"}).json()
    assert out["label"]["faithful"] == "N/A" and out["judge"] is None
    assert client.get("/api/workbench/queue").json()["counts"] == {"unlabelled": 0, "labelled": 1}


GOLDEN_HEAD = """# header comment
items:
  - id: g001
    question: "Existing question?"
    category: direct
    reference_answer: >
      Yes.
    required_facts:
      - fact: "f"
        source: {source: doc.md, section: Sec}
    origin: "test"
"""


@pytest.fixture
def golden(tmp_path, monkeypatch):
    from src.evaluation import golden_set_loader as gsl
    path = tmp_path / "golden_set.yaml"
    path.write_text(GOLDEN_HEAD, encoding="utf-8")
    monkeypatch.setattr(gsl, "GOLDEN_SET_PATH", path)
    return path


ENTRY = {"category": "direct", "reference_answer": "Yes, within 24 hours.\nAsk support.", "correct": "Y",
         "required_facts": [{"fact": "24 hour window", "source": "doc.md", "section": "Sec"}]}


def test_promotion_appends_the_item_a_run_copy_and_the_label(client, asked, golden):
    from src.evaluation.golden_set_loader import golden_set_loader
    from src.utils.run_logger import load_latest_records, read_records
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y"})
    out = client.post("/api/workbench/golden", json={"live_id": asked, **ENTRY}).json()
    assert out["golden_id"] == "g002" and out["split"] in ("dev", "test")
    text = golden.read_text()
    assert text.startswith("# header comment") and "- id: g001" in text  # earlier content untouched
    item = golden_set_loader()[-1]
    assert (item.id, item.question, item.category, item.reference_answer) == ("g002", "Can I cancel?", "direct", "Yes, within 24 hours.\nAsk support.")
    assert item.required_facts[0].source.section == "Sec" and item.added_at
    copy = load_latest_records(deps.RUNS_LOG, "live")["g002"]
    assert copy["answer"] == "Yes, within 24 hours." and copy["promoted_from"] == asked
    assert [r.get("golden_id") for r in read_records(deps.LIVE_LOG)] == [None]  # the live record itself is never edited
    row = load_label_rows(deps.LABELS_LOG, deps.RUNS_LOG, deps.LIVE_LOG)[0]
    assert (row["golden_id"], row["faithful"], row["correct"], row["split"], row["reference_answer"]) == \
           ("g002", "Y", "Y", out["split"], "Yes, within 24 hours.\nAsk support.")
    assert client.get(f"/api/workbench/item/{asked}").json()["label"]["golden_id"] == "g002"
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "N"})  # a later edit keeps the promotion
    row = load_label_rows(deps.LABELS_LOG, deps.RUNS_LOG, deps.LIVE_LOG)[0]
    assert (row["golden_id"], row["correct"], row["faithful"]) == ("g002", "Y", "N")


def test_promotion_rules(client, asked, golden):
    post = lambda **kw: client.post("/api/workbench/golden", json={"live_id": asked, **{**ENTRY, **kw}})
    assert post().status_code == 409  # no faithful label yet
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y"})
    assert post(category="no_answer").status_code == 400  # no_answer takes no facts
    assert post(required_facts=[]).status_code == 400  # other categories need one
    assert post(required_facts=[{"fact": "x", "source": "doc.md", "section": "Nope"}]).status_code == 400
    assert post(reference_answer="  ").status_code == 400 and post(correct="maybe").status_code == 400
    assert golden.read_text() == GOLDEN_HEAD  # every refusal left the file alone
    assert post().status_code == 200
    assert post().status_code == 409  # already promoted


def test_a_failure_after_the_file_write_restores_the_golden_file(client, asked, golden, monkeypatch):
    from webapp.api import routes_workbench
    client.post("/api/workbench/label", json={"live_id": asked, "faithful": "Y"})
    monkeypatch.setattr(routes_workbench, "log_run", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        client.post("/api/workbench/golden", json={"live_id": asked, **ENTRY})
    assert golden.read_text() == GOLDEN_HEAD
