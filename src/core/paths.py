"""Where things live. Every script and module takes its paths from here, so a path is spelled once."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIGS_DIR = ROOT / "configs"
DATA_DIR = ROOT / "data"
RUNS_PATH = DATA_DIR / "runs" / "runs.jsonl"
LIVE_PATH = DATA_DIR / "runs" / "live.jsonl"
GOLDEN_SET_PATH = DATA_DIR / "eval" / "golden_set.yaml"
LABELS_DIR = DATA_DIR / "eval" / "labels"
LABELS_PATH = LABELS_DIR / "labels.jsonl"
JUDGE_DIR = DATA_DIR / "eval" / "judge"
INJECTION_DIR = DATA_DIR / "eval" / "injection"
CONTEXT_EDIT_DIR = DATA_DIR / "eval" / "context_edit"
RAGAS_DIR = DATA_DIR / "eval" / "ragas"
