"""Live questions: the three steps, the run-log record they leave behind, and that the record stays out of every run list.
No network: the retriever, the model client and the chunk lookup are replaced."""
import json

import pytest
from fastapi.testclient import TestClient

from src.core.models import Chunk
from src.utils.run_logger import load_latest_records, read_records
from webapp.api import deps, judges, routes_live
from webapp.api.main import app

CHUNKS = [Chunk(chunk_id=f"doc.md-Sec-{i}", text=f"text {i}", section="Sec", source="doc.md",
                doc_type="help_article", updated_at="2026-01-01") for i in range(3)]
LOOKUP = {c.chunk_id: c for c in CHUNKS}
USAGE = {"prompt_token_count": 100, "candidates_token_count": 20, "total_token_count": 150, "thoughts_token_count": None}


class FakeRetriever:
    def retrieve(self, question):
        return [(c, 0.9 - i * 0.1) for i, c in enumerate(CHUNKS)]


class FakeLLM:
    """Answers the generator (it passes a system instruction) and the judge (it does not)."""
    def __init__(self, verdict="Y"):
        self.verdict = verdict

    def generate_text(self, user_msg, sys_instructions="", temperature=1.0):
        if sys_instructions:
            result = {"answer": "Yes, within 24 hours.", "cited_chunk_ids": [CHUNKS[1].chunk_id], "refused": False}
        else:
            result = {"reason": "supported", "verdict": self.verdict}
        return {"status": "SUCCESS", "result": result, "metadata": {"token_used": USAGE}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(deps, "RUNS_LOG", tmp_path / "runs.jsonl")
    monkeypatch.setattr(deps, "LIVE_LOG", tmp_path / "live.jsonl")
    monkeypatch.setattr(deps, "live_available", lambda: True)
    monkeypatch.setattr(routes_live, "JUDGE_DIR", tmp_path / "judge")
    monkeypatch.setattr(routes_live, "_retriever", lambda cfg, app_cfg: FakeRetriever())
    monkeypatch.setattr(routes_live, "_llm", lambda model: FakeLLM())
    monkeypatch.setattr(routes_live, "_chunk_lookup", lambda size: LOOKUP)
    return TestClient(app)


def _retrieve(client, question="Can I cancel?"):
    r = client.post("/api/live/retrieve", json={"question": question})
    assert r.status_code == 200
    return r.json()


def _generate(client, ret):
    body = {"live_id": ret["live_id"], "question": ret["question"], "config": ret["config"],
            "retrieved": [[c["chunk_id"], c["score"]] for c in ret["retrieved"]], "retrieval_ms": ret["retrieval_ms"]}
    return client.post("/api/live/generate", json=body)


def test_retrieve_returns_ranked_chunks_and_an_id(client):
    ret = _retrieve(client)
    assert ret["status"] == "SUCCESS" and len(ret["live_id"]) == 12
    assert [c["rank"] for c in ret["retrieved"]] == [1, 2, 3]
    assert ret["retrieved"][0]["is_cited"] is False


def test_generate_logs_a_live_record_with_no_golden_id(client):
    ret = _retrieve(client)
    out = _generate(client, ret).json()
    assert out["status"] == "SUCCESS" and out["answer"]["answer"].startswith("Yes")
    assert [c["is_cited"] for c in out["retrieved"]] == [False, True, False]
    assert out["usage"] == {"input": 100, "output": 20, "total": 150, "thinking": 30}
    assert out["gold"] is None and out["label"] is None and out["judge"] is None
    rec = read_records(deps.LIVE_LOG)[0]
    assert rec["run_id"] == "live" and rec["golden_id"] is None and rec["source"] == "live"
    assert rec["live_id"] == ret["live_id"] and rec["retrieval_ms"] == ret["retrieval_ms"] and "generation_ms" in rec


def test_live_records_never_touch_the_run_log(client):
    _generate(client, _retrieve(client))
    assert not deps.RUNS_LOG.exists()  # the file every metric script reads
    assert load_latest_records(deps.RUNS_LOG, "live") == {}
    assert client.get("/api/runs").json() == {"runs": []}


def test_judge_returns_a_verdict_and_caches_it(client, tmp_path, monkeypatch):
    ret = _retrieve(client)
    _generate(client, ret)
    first = client.post("/api/live/judge", json={"live_id": ret["live_id"]}).json()
    assert first["faithful"]["verdict"] == "Y" and first["model"] == judges.JUDGE_MODEL
    # second call is served from the cache: even a model that would answer N is not asked
    monkeypatch.setattr(routes_live, "_llm", lambda model: FakeLLM(verdict="N"))
    again = client.post("/api/live/judge", json={"live_id": ret["live_id"]}).json()
    assert again["faithful"]["verdict"] == "Y"
    cache = tmp_path / "judge" / f"judge_live_{judges.JUDGE_MODEL}_v3.jsonl"
    rows = [json.loads(l) for l in cache.read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["sample_id"] == f"live-{ret['live_id']}" and rows[0]["golden_id"] is None


def test_judge_unknown_id_and_unanswered_record(client, monkeypatch):
    assert client.post("/api/live/judge", json={"live_id": "nope"}).status_code == 404
    bad = type("Bad", (), {"generate_text": lambda self, **k: {"status": "ERROR", "error": "boom", "error_type": "api"}})()
    monkeypatch.setattr(routes_live, "_llm", lambda model: bad)
    ret = _retrieve(client)
    out = _generate(client, ret).json()
    assert out["status"] == "ERROR" and out["answer"] is None
    assert client.post("/api/live/judge", json={"live_id": ret["live_id"]}).status_code == 409


def test_retrieval_failure_is_reported_not_raised(client, monkeypatch):
    class Boom:
        def retrieve(self, q):
            raise ValueError("Empty collection, please build index first.")
    monkeypatch.setattr(routes_live, "_retriever", lambda cfg, app_cfg: Boom())
    out = client.post("/api/live/retrieve", json={"question": "hi"}).json()
    assert out["status"] == "ERROR" and out["error_type"] == "retrieval"


def test_needs_a_key_and_a_question(client, monkeypatch):
    assert client.post("/api/live/retrieve", json={"question": "  "}).status_code == 400
    monkeypatch.setattr(deps, "live_available", lambda: False)
    assert client.post("/api/live/retrieve", json={"question": "hi"}).status_code == 503


def test_generate_rejects_chunks_missing_from_the_index(client):
    ret = _retrieve(client)
    body = {"live_id": "x", "question": "q", "config": ret["config"], "retrieved": [["gone.md-A-0", 0.5]], "retrieval_ms": 1}
    assert client.post("/api/live/generate", json=body).status_code == 409
