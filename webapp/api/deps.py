"""Shared paths and helpers for the web API. Nothing here computes metrics: it only locates files
and builds the same components that main.py builds (embedder, store, retriever, llm)."""
import json
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from src.storage import vector_store

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RUNS_LOG = DATA / "runs" / "runs.jsonl"
LABELS_LOG = DATA / "eval" / "labels" / "labels.jsonl"  # human labels, the only copy (src/evaluation/label_store.py)
LIVE_LOG = DATA / "runs" / "live.jsonl"  # live questions: separate inbox, never read by the metric scripts
KB_DIR = DATA  # policy.md and help_articles/: what the index and every saved run were built from
LIBRARY_DOCS = DATA / "library" / "docs.jsonl"  # version history written by the Library page (library_store.py)
LIBRARY_PROMPTS = DATA / "library" / "prompts.jsonl"
JUDGE_CACHE = DATA / "eval" / "judge"
CONFIGS = ROOT / "configs"
PROMPTS = ROOT / "src" / "prompts"
SNAPSHOTS = ROOT / "webapp" / "snapshots"

load_dotenv(ROOT / ".env")

# Optional: point the API at a copy of the Chroma folder (for example when the folder is on a
# mount that SQLite cannot lock). The store class reads this module-level path when it is built.
if os.getenv("RAG_CHROMA_PATH"):
    vector_store.collection_path = Path(os.environ["RAG_CHROMA_PATH"])


def api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY")


def live_available() -> bool:
    return bool(api_key())


def parse_collection_name(name: str) -> tuple[int | None, bool]:
    """'policy_cs300_h' -> (300, True); 'policy_cs_full' -> (None, False)."""
    prefix = name.endswith("_h")
    core = name[:-2] if prefix else name
    tail = core.removeprefix("policy_cs")
    return (None if tail == "_full" else int(tail)), prefix


@lru_cache(maxsize=1)
def golden_items():
    from src.evaluation.golden_set_loader import golden_set_loader
    return golden_set_loader()


def read_run_log() -> list[dict]:
    if not RUNS_LOG.exists():
        return []
    out = []
    with open(RUNS_LOG, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                out.append(json.loads(line))
    return out


def run_mode(config: dict) -> str:
    """Old logs call it policy_mode; newer ones context_mode."""
    return config.get("context_mode") or config.get("policy_mode") or "unknown"
