"""Build the injected-hallucination samples from the hand-written injection list.

    python -m scripts.injection_build --split dev

Reads data/eval/injection/injections_<split>.yaml and the label sheet, writes
data/eval/injection/injected_<split>.jsonl, prints a summary and every warning (read them before using the file).
No model is called."""
import argparse
import csv
import json
from collections import Counter

from src.core.paths import INJECTION_DIR, LABELS_DIR
from src.evaluation.injection import build_injected_rows, load_injections

SHEET_PATH = LABELS_DIR / "label_sheet_labeled.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()

    entries = load_injections(INJECTION_DIR / f"injections_{args.split}.yaml")
    with open(SHEET_PATH, encoding="utf-8-sig", newline="") as f:
        sheet_rows = list(csv.DictReader(f))
    rows = build_injected_rows(entries, sheet_rows, args.split)

    out_path = INJECTION_DIR / f"injected_{args.split}.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"split={args.split}: {len(rows)} injected rows -> {out_path}")
    for t, n in sorted(Counter(r["inj_type"] for r in rows).items()):
        print(f"  {t}: {n}")
    flagged = [r for r in rows if r["warnings"]]
    print(f"warnings on {len(flagged)} row(s):")
    for r in flagged:
        for w in r["warnings"]:
            print(f"  {r['sample_id']}: {w}")


if __name__ == "__main__":
    main()
