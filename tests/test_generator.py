from unittest.mock import MagicMock
import pytest
import logging
from src.core.models import Answer
from src.generation.generator import build_prompt, generate_answer

@pytest.fixture
def fake_llm():
    return MagicMock()

def test_build_prompt(sample_chunks):
    query = "Test question"
    _, user_msg = build_prompt(query, sample_chunks, "v1")
    assert query in user_msg, "Missing question in returned user prompt."

    chunk_ids = [chunk.chunk_id for chunk,_ in sample_chunks]
    for id in chunk_ids:
        assert id in user_msg

def test_schema_validation_success(fake_llm, sample_chunks):
    fake_llm.generate_text.return_value = {
        "status": "SUCCESS",
        "result": {"answer": "ok", "cited_chunk_ids": ["test_1"], "refused": False},
        "metadata": {}
    }
    resp = generate_answer("q", sample_chunks, fake_llm, "v1", 0)
    assert resp["status"] == "SUCCESS", resp.get("error")
    assert isinstance(resp["answer"], Answer)

def test_schema_validation_error(fake_llm, sample_chunks):
    fake_llm.generate_text.return_value = {
        "status": "SUCCESS",
        "result": {"answer": "ok", "cited_chunk_ids": []},
        "metadata": {}
    }
    resp = generate_answer("q", sample_chunks, fake_llm, "v1", 0)
    assert resp["status"] == "ERROR"

def test_unrelated_chunk_id_returned_warning(fake_llm, sample_chunks, caplog):
    wrong_id = "test123"
    fake_llm.generate_text.return_value = {
        "status": "SUCCESS",
        "result": {"answer": "ok", "cited_chunk_ids": [wrong_id], "refused": False},
        "metadata": {}
    }
    resp = generate_answer("q", sample_chunks, fake_llm, "v1", 0)

    assert resp["status"] == "SUCCESS", resp.get("error")
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert caplog.records[0].message == f"Chunk_id outside reference: {wrong_id}"

def test_llm_error(fake_llm, sample_chunks):
    fake_llm.generate_text.return_value = {
        "status": "ERROR",
        "error": "503 Server error."
    }

    resp = generate_answer("q", sample_chunks, fake_llm, "v1", 0)
    assert resp["status"] == "ERROR"
    assert resp["error"] == "503 Server error."