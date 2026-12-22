"""Read cached LLM-judge verdicts (read-only). The cache files are written by scripts/judge/judge_eval.py;
nothing here calls a model or scores anything."""
import json

from src.core.paths import JUDGE_DIR

JUDGE_MODEL = "gemini-3.5-flash-lite"
# The prompt version shown first for one answer; an answer that version has not judged falls back to an older one.
PREFERRED = {"correct": "v3", "faithful": "v3"}


def _rows(path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def judge_verdicts(sample_id: str | None, split: str | None) -> dict | None:
    """{"model", "correct": {...}|None, "faithful": {...}|None} for one labelled sample, or None."""
    if not sample_id or not split:
        return None
    out: dict = {"model": JUDGE_MODEL}
    for kind, want in PREFERRED.items():
        versions = [want] + [v for v in ("v3", "v2", "v1") if v != want]
        out[kind] = None
        for version in versions:
            hit = next((r for r in _rows(JUDGE_DIR / f"judge_{split}_{JUDGE_MODEL}_{version}.jsonl")
                        if r.get("sample_id") == sample_id and r.get("judge") == kind and r.get("status") == "SUCCESS"), None)
            if hit:
                out[kind] = {"verdict": hit["verdict"], "reason": hit["reason"], "prompt": hit["prompt_version"]}
                break
    return out if (out["correct"] or out["faithful"]) else None
