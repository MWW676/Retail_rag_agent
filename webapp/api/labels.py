"""Read the human labels (read-only), rebuilt from the label store, the run logs and the golden set."""
from src.evaluation.label_store import load_label_rows


def read_labels() -> list[dict]:
    return load_label_rows()


def labels_for_run(run_id: str) -> dict[str, dict]:
    return {r["golden_id"]: r for r in read_labels() if r.get("run_id") == run_id}


def summarize_labels(rows: list[dict]) -> dict:
    out: dict = {"n_rows": len(rows), "by_mode": {}}
    for mode in sorted({r["mode"] for r in rows}):
        sub = [r for r in rows if r["mode"] == mode]
        counts = {}
        for field in ("faithful", "correct"):
            vals = [r[field] for r in sub]
            counts[field] = {v: vals.count(v) for v in sorted(set(vals))}
        splits = {s: sum(1 for r in sub if r["split"] == s) for s in sorted({r["split"] for r in sub})}
        out["by_mode"][mode] = {"n": len(sub), "counts": counts, "splits": splits,
                                "run_ids": sorted({r["run_id"] for r in sub})}
    return out
