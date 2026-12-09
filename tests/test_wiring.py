import pytest
from src import wiring
from src.core.paths import RUNS_PATH, GOLDEN_SET_PATH, CONFIGS_DIR


def test_get_api_key_reads_env(monkeypatch):
    monkeypatch.setattr(wiring, "load_dotenv", lambda: None)
    monkeypatch.setenv("GEMINI_API_KEY", "abc")
    assert wiring.get_api_key() == "abc"


def test_get_api_key_missing_raises(monkeypatch):
    monkeypatch.setattr(wiring, "load_dotenv", lambda: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(EnvironmentError):
        wiring.get_api_key()


def test_shared_paths_point_at_real_files():
    assert GOLDEN_SET_PATH.exists() and CONFIGS_DIR.is_dir()
    assert RUNS_PATH.parent.name == "runs"
