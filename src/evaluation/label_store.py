"""Human labels: one append-only JSONL file, the only place labels live.

A line is one labelling event for one sample:
    sample_id, source ("runs" | "live"), run_id (runs) or live_id (live), golden_id (null for live questions
    not in the golden set), faithful (Y/N/N/A/""), correct (Y/N/""), note, split (dev/test/""), labelled_at.
The latest line per sample_id wins; older lines stay as history. Nothing else is copied here: the question,
answer, retrieved chunks and (for golden items) reference answer and required facts are read from the run log,
live.jsonl and the golden set when rows are needed, so a label can never drift from the answer it was given to.

`load_label_rows` rebuilds one dict per labelled sample in the shape the old label sheet had, so the judge,
report and injection code keep working on rows.
"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from src.core.paths import LABELS_PATH, LIVE_PATH, RUNS_PATH
from src.utils.run_logger import load_latest_records, log_run, read_records

DEV_SHARE = 7  # of 10: dev 7 : test 3
NO_CONTEXT = "(full knowledge base, not labelled for faithfulness)"
NO_FACTS = "(none: no_answer item)"
LABEL_FIELDS = ("sample_id", "source", "run_id", "golden_id", "live_id", "faithful", "correct", "note", "split")


def append_label(label: dict, path: Path = LABELS_PATH) -> dict:
    """Append one labelling event. `label` carries the LABEL_FIELDS it knows; the rest default to empty."""
    if not label.get("sample_id") or label.get("source") not in ("runs", "live"):
        raise ValueError("a label needs a sample_id and source 'runs' or 'live'")
    line = {k: label.get(k) for k in LABEL_FIELDS}
    for k in ("faithful", "correct", "note", "split"):
        line[k] = line[k] or ""
    line["labelled_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    log_run(line, path)
    return line


def load_labels(path: Path = LABELS_PATH) -> dict[str, dict]:
    """Latest line per sample_id. Missing file -> {}."""
    return {r["sample_id"]: r for r in read_records(path)}


def split_for(golden_id: str) -> str:
    """dev or test from the golden id alone (md5 mod 10 < DEV_SHARE -> dev). The same question is always on the
    same side, a new golden item gets its side the moment it exists, and nothing is ever moved afterwards."""
    return "dev" if int(hashlib.md5(golden_id.encode()).hexdigest(), 16) % 10 < DEV_SHARE else "test"


def next_sample_id(labels: dict[str, dict]) -> str:
    numbers = [int(s[1:]) for s in labels if s[:1] == "s" and s[1:].isdigit()]
    return f"s{max(numbers, default=0) + 1:03d}"


def format_facts(golden_item) -> str:
    return "\n".join(f"- {rf.fact}" for rf in golden_item.required_facts) or NO_FACTS


def _mode(config: dict) -> str:
    return config.get("context_mode") or config.get("policy_mode") or "unknown"


def load_label_rows(labels_path: Path = LABELS_PATH, runs_path: Path = RUNS_PATH, live_path: Path = LIVE_PATH,
                    golden: dict | None = None, chunk_text=None) -> list[dict]:
    """One row per labelled sample (latest label), sorted by sample_id.

    golden: id -> GoldenItem (default: the golden set file).
    chunk_text: optional callable chunk_size -> {chunk_id: text}; fills `retrieved_context` for retrieved rows
        (only the injection code reads it, and it needs the index, so it is opt-in).
    Keys starting with "_" are the run record and the key chunk lookups are stored under; not part of the sheet."""
    if golden is None:
        from src.evaluation.golden_set_loader import golden_set_loader
        golden = {g.id: g for g in golden_set_loader()}
    runs: dict[str, dict] = {}
    live = {r["live_id"]: r for r in read_records(live_path) if r.get("live_id")}
    texts: dict[int, dict] = {}
    rows = []
    for label in sorted(load_labels(labels_path).values(), key=lambda r: r["sample_id"]):
        if label["source"] == "runs":
            run_id, gid = label["run_id"], label["golden_id"]
            if run_id not in runs:
                runs[run_id] = load_latest_records(runs_path, run_id, success_only=True)
            rec = runs[run_id].get(gid)
            if rec is None:
                raise ValueError(f"{label['sample_id']}: no SUCCESS record for {gid} in run {run_id}")
            g = golden[gid]
            facts = {"question": g.question, "reference_answer": g.reference_answer,
                     "required_facts": format_facts(g), "category": g.category}
            lookup_key = run_id
        else:
            rec = live.get(label["live_id"])
            if rec is None or rec.get("status") != "SUCCESS":
                raise ValueError(f"{label['sample_id']}: no SUCCESS live record {label['live_id']}")
            gid = label.get("golden_id")
            if gid:  # promoted: the golden item supplies the reference
                g = golden[gid]
                facts = {"question": rec["question"], "reference_answer": g.reference_answer,
                         "required_facts": format_facts(g), "category": g.category}
            else:
                facts = {"question": rec["question"], "reference_answer": "", "required_facts": "", "category": ""}
            run_id = "live"
            lookup_key = f"live:{rec['config'].get('chunk_size')}"
        mode = _mode(rec["config"])
        if mode == "retrieved" and chunk_text is not None:
            size = rec["config"]["chunk_size"]
            texts.setdefault(size, chunk_text(size))
            ctx = "\n\n".join(f"[{cid}]\n{texts[size].get(cid, '(chunk text not found)')}" for cid, _ in rec["retrieved"])
        else:
            ctx = NO_CONTEXT if mode != "retrieved" else ""
        rows.append({**facts, "sample_id": label["sample_id"], "model_answer": rec["answer"], "retrieved_context": ctx,
                     "faithful": label["faithful"], "correct": label["correct"], "note": label["note"],
                     "split": label["split"], "mode": mode, "golden_id": gid or "", "run_id": run_id,
                     "_record": rec, "_lookup_key": lookup_key})
    return rows


def chunk_lookups_for(rows: list[dict]) -> dict[str, dict]:
    """{row["_lookup_key"]: {chunk_id: Chunk}} for the retrieved-mode rows (reads the index, one per chunk size)."""
    from src.storage.vector_store import ChromaStore
    by_size: dict[int, dict] = {}
    out: dict[str, dict] = {}
    for r in rows:
        if r["mode"] != "retrieved" or r["_lookup_key"] in out:
            continue
        size = r["_record"]["config"]["chunk_size"]
        if size not in by_size:
            by_size[size] = {c.chunk_id: c for c in ChromaStore(chunk_size=size).get_all()}
        out[r["_lookup_key"]] = by_size[size]
    return out
