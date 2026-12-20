"""Hand-label in a spreadsheet, keep the labels in the label store (data/eval/labels/labels.jsonl).

    python -m scripts.judge.labels_csv export --run_id <id> [--run_id <id> ...] --out todo.csv
        Golden-set records of those runs that have no label yet, one CSV row each (question, reference answer,
        required facts, answer, retrieved context). Fill faithful (Y/N; N/A for full_kb is pre-filled),
        correct (Y/N), note and split (dev/test), save as CSV (UTF-8).
    python -m scripts.judge.labels_csv import --csv todo.csv [--dry_run]
        Append every row that has a faithful or correct label to the store. Rows identical to the latest
        label are skipped, so importing the same file twice changes nothing. Afterwards each row is checked
        against what the store rebuilds from the run log and the golden set (question, answer, mode, ...).
        A blank split is filled from the golden id (label_store.split_for, dev 7 : test 3).
    python -m scripts.judge.labels_csv resplit [--apply]
        Re-assign every labelled sample to the side split_for gives its golden id (dry run unless --apply);
        changed rows are appended as new label lines, so the old split stays in the history.
"""
import argparse
import csv
from pathlib import Path

from src.core.paths import RUNS_PATH
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.label_store import (LABELS_PATH, NO_CONTEXT, append_label, format_facts, load_label_rows,
                                        load_labels, next_sample_id, split_for)
from src.utils.run_logger import load_latest_records

CSV_FIELDS = ["sample_id", "question", "reference_answer", "required_facts", "model_answer", "retrieved_context",
              "faithful", "correct", "note", "split", "mode", "category", "golden_id", "run_id"]
CHECKED = ("question", "reference_answer", "required_facts", "model_answer", "category", "mode", "golden_id", "run_id")
VALID = {"faithful": ("Y", "N", "N/A", ""), "correct": ("Y", "N", ""), "split": ("dev", "test", "")}


def _norm(text: str) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def do_export(run_ids: list[str], out: Path, with_context: bool) -> None:
    golden = {g.id: g for g in golden_set_loader()}
    labels = load_labels()
    done = {(r["run_id"], r["golden_id"]) for r in labels.values() if r["source"] == "runs"}
    chunk_text = {}
    if with_context:
        from src.storage.vector_store import ChromaStore
    rows, ids = [], dict(labels)
    for run_id in run_ids:
        for gid, rec in sorted(load_latest_records(RUNS_PATH, run_id, success_only=True).items()):
            if (run_id, gid) in done or gid not in golden:
                continue
            g = golden[gid]
            mode = rec["config"].get("context_mode") or rec["config"].get("policy_mode")
            if mode == "retrieved" and with_context:
                size = rec["config"]["chunk_size"]
                if size not in chunk_text:
                    chunk_text[size] = {c.chunk_id: c.text for c in ChromaStore(chunk_size=size).get_all()}
                ctx = "\n\n".join(f"[{cid}]\n{chunk_text[size].get(cid, '(chunk text not found)')}" for cid, _ in rec["retrieved"])
            else:
                ctx = NO_CONTEXT if mode != "retrieved" else ""
            sid = next_sample_id(ids)
            ids[sid] = {}
            rows.append({"sample_id": sid, "question": g.question, "reference_answer": g.reference_answer,
                         "required_facts": format_facts(g), "model_answer": rec["answer"], "retrieved_context": ctx,
                         "faithful": "N/A" if mode != "retrieved" else "", "correct": "", "note": "", "split": "",
                         "mode": mode, "category": g.category, "golden_id": gid, "run_id": run_id})
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} unlabelled rows to {out}")


def do_import(csv_path: Path, dry_run: bool) -> None:
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    labels = load_labels()
    latest = {(r["run_id"], r["golden_id"]): r for r in labels.values() if r["source"] == "runs"}
    added = unchanged = unlabelled = 0
    problems = []
    for r in rows:
        for field, ok in VALID.items():
            if (r.get(field) or "") not in ok:
                problems.append(f"{r.get('sample_id')}: {field}={r.get(field)!r} is not one of {ok}")
        faithful, correct = r.get("faithful") or "", r.get("correct") or ""
        if (faithful in ("", "N/A") and not correct):
            unlabelled += 1
            continue
        key = (r["run_id"], r["golden_id"])
        old = latest.get(key)
        new = {"sample_id": (old or {}).get("sample_id") or r["sample_id"], "source": "runs", "run_id": r["run_id"],
               "golden_id": r["golden_id"], "faithful": faithful, "correct": correct,
               "note": r.get("note") or "", "split": r.get("split") or split_for(r["golden_id"])}
        if old and all((old.get(k) or "") == (new[k] or "") for k in ("faithful", "correct", "note", "split")):
            unchanged += 1
            continue
        if not dry_run:
            append_label(new)
        added += 1
    print(f"{len(rows)} rows: {added} to append{' (dry run, nothing written)' if dry_run else ''}, {unchanged} unchanged, "
          f"{unlabelled} without a label")
    for p in problems:
        print("  PROBLEM", p)
    if dry_run or problems:
        return
    rebuilt = {r["sample_id"]: r for r in load_label_rows()}
    mismatches = []
    for r in rows:
        got = rebuilt.get(r["sample_id"])
        if got is None:
            continue
        for k in CHECKED:
            if _norm(r.get(k)) != _norm(got[k]):
                mismatches.append(f"{r['sample_id']}.{k}")
    print(f"Check against run log + golden set: {len(mismatches)} differing fields" + (": " + ", ".join(mismatches[:20]) if mismatches else " (none)"))
    print(f"Store: {LABELS_PATH} now has {len(load_labels())} labelled samples.")


def do_resplit(apply: bool) -> None:
    labels = load_labels()
    moves = {}
    for r in labels.values():
        new = split_for(r["golden_id"]) if r.get("golden_id") else ""
        if new and new != r["split"]:
            moves[r["sample_id"]] = (r, new)
    kinds = {}
    for r, new in moves.values():
        kinds[f"{r['split'] or '-'}->{new}"] = kinds.get(f"{r['split'] or '-'}->{new}", 0) + 1
    print(f"{len(moves)} of {len(labels)} samples change side: {kinds}" + ("" if apply else "  (dry run, nothing written)"))
    if apply:
        for r, new in moves.values():
            append_label({**r, "split": new})
        side = {"dev": 0, "test": 0}
        for r in load_labels().values():
            side[r["split"]] = side.get(r["split"], 0) + 1
        print(f"Now: {side}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--run_id", action="append", required=True)
    ex.add_argument("--out", type=Path, required=True)
    ex.add_argument("--no_context", action="store_true", help="Leave retrieved_context empty (no index needed).")
    im = sub.add_parser("import")
    im.add_argument("--csv", type=Path, required=True)
    im.add_argument("--dry_run", action="store_true")
    rs = sub.add_parser("resplit")
    rs.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.cmd == "resplit":
        do_resplit(args.apply)
    elif args.cmd == "export":
        do_export(args.run_id, args.out, not args.no_context)
    else:
        do_import(args.csv, args.dry_run)


if __name__ == "__main__":
    main()
