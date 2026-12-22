"""Library page: version history of documents and prompts. Every path points at a temporary copy."""
import json
import shutil
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from webapp.api import deps
from webapp.api.main import app

V1 = "# Gift cards\n\nLast updated: 2026-11-01\n\nCards never expire.\n\n## Balance\n\nAsk us.\n"
V2 = V1.replace("never expire", "expire in a year").replace("2026-11-01", "2026-12-01")
DOC = "/api/library/docs/06_gift_cards.md"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    kb = tmp_path / "data"
    (kb / "help_articles").mkdir(parents=True)
    (kb / "policy.md").write_text("# Policy\n\nBe kind.\n", encoding="utf-8")
    (kb / "help_articles" / "06_gift_cards.md").write_text(V1, encoding="utf-8")
    real_prompts, prompts, configs, judge = deps.PROMPTS, tmp_path / "prompts", tmp_path / "configs", tmp_path / "judge"
    prompts.mkdir(), configs.mkdir(), judge.mkdir()
    for stem in ("system", "user", "judge_correct", "judge_faithful"):
        for v in (1, 2):
            shutil.copy(real_prompts / f"{stem}_v{v}.md", prompts)
    (configs / "retrieved.yaml").write_text("prompt_version: v2\n", encoding="utf-8")
    (tmp_path / "runs.jsonl").write_text(json.dumps({"config": {"prompt_version": "v1"}}) + "\n", encoding="utf-8")
    (judge / "judge_dev_m_v1.jsonl").write_text("{}\n", encoding="utf-8")
    fact = SimpleNamespace(source=SimpleNamespace(source="06_gift_cards.md", section="Gift cards>Balance"))
    monkeypatch.setattr(deps, "golden_items", lambda: [SimpleNamespace(id="g001", required_facts=[fact, fact])])
    for name, value in {"KB_DIR": kb, "LIBRARY_DOCS": tmp_path / "docs.jsonl", "LIBRARY_PROMPTS": tmp_path / "prompts.jsonl",
                        "PROMPTS": prompts, "CONFIGS": configs, "JUDGE_CACHE": judge, "RUNS_LOG": tmp_path / "runs.jsonl",
                        "LIVE_LOG": tmp_path / "live.jsonl"}.items():
        monkeypatch.setattr(deps, name, value)
    return SimpleNamespace(c=TestClient(app), kb=kb, prompts=prompts, tmp=tmp_path)


def test_a_file_without_history_is_v1_in_use_and_reading_writes_nothing(lib):
    d = lib.c.get(DOC).json()
    assert (d["latest"], d["in_use"], d["title"], d["updated_at"], d["golden_ids"]) == (1, 1, "Gift cards", "2026-11-01", ["g001"])
    assert [x["name"] for x in lib.c.get("/api/library/docs").json()["docs"]] == ["policy.md", "06_gift_cards.md"]
    assert not deps.LIBRARY_DOCS.exists()


def test_saving_adds_a_version_and_never_touches_the_file(lib):
    d = lib.c.post(f"{DOC}/versions", json={"text": V2, "note": "new rule", "base": 1}).json()
    assert (d["latest"], d["in_use"]) == (2, 1) and [v["note"] for v in d["versions"]] == ["Found on disk", "new rule"]
    assert (lib.kb / "help_articles" / "06_gift_cards.md").read_text(encoding="utf-8") == V1
    back = lib.c.post(f"{DOC}/versions", json={"text": V1, "note": "Restored from v1", "base": 2}).json()
    assert (back["latest"], back["in_use"]) == (3, 3)  # same text as the file, so v3 is what the assistant reads


def test_saving_over_a_newer_version_or_without_a_change_is_refused(lib):
    lib.c.post(f"{DOC}/versions", json={"text": V2, "base": 1})
    assert lib.c.post(f"{DOC}/versions", json={"text": V1, "base": 1}).status_code == 409
    assert lib.c.post(f"{DOC}/versions", json={"text": V2, "base": 2}).status_code == 400


def test_check_finds_what_would_break(lib):
    check = lambda text: lib.c.post("/api/library/check-doc", json={"name": "06_gift_cards.md", "text": text}).json()
    assert check(V2) == {"errors": [], "warnings": []}
    assert "title" in check("just text")["errors"][0]
    assert "date" in check(V1.replace("2026-11-01", "soon"))["errors"][0]
    renamed = check(V1.replace("## Balance", "## Amount left"))["warnings"]
    assert len(renamed) == 2 and "g001" in renamed[0] and "Last updated" in renamed[1]


def test_create_delete_recover(lib):
    new = lib.c.post("/api/library/docs", json={"text": "# What's new?\n\nLast updated: 2026-12-22\n\nHello.\n"}).json()
    assert new["name"] == "07_whats_new.md" and new["in_use"] is None and new["latest"] == 1
    assert lib.c.post("/api/library/docs", json={"text": "# Whats new\n\nLast updated: 2026-12-22\n\nHi.\n"}).status_code == 400
    gone = lib.c.post(f"{DOC}/delete").json()
    assert gone["deleted"] and gone["in_use"] == 1 and (lib.kb / "help_articles" / "06_gift_cards.md").exists()
    assert lib.c.post(f"{DOC}/versions", json={"text": V2, "base": 1}).status_code == 400
    assert not lib.c.post(f"{DOC}/recover").json()["deleted"]
    assert lib.c.post("/api/library/docs/policy.md/delete").status_code == 400
    assert lib.c.get("/api/library/docs/..%2Fsecret.md").status_code in (400, 404)


def test_prompt_versions_say_what_is_in_use_and_what_was_used(lib):
    a = {v["version"]: v for v in lib.c.get("/api/library/prompts/assistant").json()["versions"]}
    assert a[1]["used_by"] == "1 saved answer" and not a[1]["in_use"] and a[2]["in_use"] and set(a[1]["parts"]) == {"system", "user"}
    j = {v["version"]: v for v in lib.c.get("/api/library/prompts/correct").json()["versions"]}
    assert j[1]["in_use"] and not j[1]["can_delete"] and j[2]["can_delete"]
    assert lib.c.get("/api/library/prompts/nope").status_code == 400


def test_saving_a_judge_prompt_carries_the_other_judge_along(lib):
    base = lib.c.get("/api/library/prompts/correct").json()["versions"][-1]["parts"]["prompt"]
    out = lib.c.post("/api/library/prompts/correct", json={"parts": {"prompt": base + "\nBe strict."}, "note": "strict", "base": 2}).json()
    assert out["latest"] == 3 and out["versions"][-1]["note"] == "strict"
    assert (lib.prompts / "judge_correct_v2.md").read_text(encoding="utf-8").replace("\r\n", "\n") == base
    assert (lib.prompts / "judge_faithful_v3.md").read_text(encoding="utf-8") == (lib.prompts / "judge_faithful_v2.md").read_text(encoding="utf-8")
    assert lib.c.get("/api/library/prompts/faithful").json()["versions"][-1]["note"] == "Same as v2"
    # deleting it takes both files, and the number is not given out again
    left = lib.c.post("/api/library/prompts/correct/3/delete").json()
    assert (left["latest"], left["next"]) == (2, 4)
    assert not (lib.prompts / "judge_faithful_v3.md").exists()
    assert lib.c.post("/api/library/prompts/correct", json={"parts": {"prompt": base + "\nAgain."}, "base": 2}).json()["latest"] == 4
    assert lib.c.post("/api/library/prompts/correct/1/delete").status_code == 400


def test_a_prompt_that_would_fail_at_run_time_is_refused(lib):
    p = lib.c.get("/api/library/prompts/assistant").json()["versions"][-1]["parts"]
    post = lambda **k: lib.c.post("/api/library/prompts/assistant", json={"parts": {**p, **k}, "base": 2})
    assert "missing query" in post(user=p["user"].replace("{{ query }}", "")).json()["detail"]
    assert "unknown variable name" in post(system=p["system"] + "{{ name }}").json()["detail"]
    assert "does not parse" in post(system=p["system"] + "{% if %}").json()["detail"]
    assert "does not render" in post(user=p["user"].replace("c.doc_type", "c.kind")).json()["detail"]
    assert not (lib.prompts / "system_v3.md").exists()
