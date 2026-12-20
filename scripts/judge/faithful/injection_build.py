"""Build the injected-hallucination samples from the hand-written injection list.

    python -m scripts.judge.faithful.injection_build --split dev

Reads data/eval/injection/injections_<split>.yaml and the label sheet, writes
data/eval/injection/injected_<split>.jsonl, prints a summary and every warning (read them before using the file).
No model is called."""
import argparse
import json
from collections import Counter

from src.core.paths import INJECTION_DIR
from src.evaluation.injection import build_injected_rows, load_injections
from src.evaluation.label_store import load_label_rows



def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()

    entries = load_injections(INJECTION_DIR / f"injections_{args.split}.yaml")
    def chunk_text(size):
        from src.storage.vector_store import ChromaStore
        return {c.chunk_id: c.text for c in ChromaStore(chunk_size=size).get_all()}
    sheet_rows = load_label_rows(chunk_text=chunk_text)  # the context text is what the support warnings compare against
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
