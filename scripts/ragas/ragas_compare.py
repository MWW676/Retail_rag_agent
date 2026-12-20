"""RAGAS comparison, standalone (stage 2, day 7, optional). Runs in an environment with ragas==0.4.4, NOT the project
environment: it imports only the standard library and ragas, and reads the files written by scripts/ragas/ragas_export.py.

Usage:
    python -I scripts/ragas/ragas_compare.py --arm faithful --inputs data/eval/ragas/ragas_inputs_faithful_dev.jsonl --dry_run
    python -I scripts/ragas/ragas_compare.py --arm correct --inputs data/eval/ragas/ragas_inputs_correct_dev.jsonl --dry_run --show 2
    ... --sample_id s002        # show one row

--dry_run prints the exact prompts RAGAS would send for the chosen rows, with no model call. Step 1 prompts are exact.
Step 2 prompts need the statements step 1 would return; here they are stand-ins (the sentences of the text), marked as such.

Live run (calls the model; start with --limit 1):
    python -I scripts/ragas/ragas_compare.py --arm faithful --split dev --limit 1
    python -I scripts/ragas/ragas_compare.py --arm faithful --split dev
    python -I scripts/ragas/ragas_compare.py --arm correct  --split dev
    (--split test needs --final: the test split is looked at once.)
Round B, our own prompts inside RAGAS (needs the files from `python -m scripts.ragas.ragas_export --arm ... --ours`):
    python -I scripts/ragas/ragas_compare.py --arm correct  --split dev --prompt ours --limit 1
    python -I scripts/ragas/ragas_compare.py --arm correct  --split dev --prompt ours
    python -I scripts/ragas/ragas_compare.py --arm faithful --split dev --prompt ours
The prompt is our judge prompt as the judge sends it (correct v2 / faithful v3, same fields and chunk headers), minus the
'reply as JSON' rule and schema; RAGAS's DiscreteMetric supplies its own reply format (reason + value Y/N). One call per row,
no splitting into statements, no embeddings.
Round A: RAGAS's own prompts, default settings except temperature 0. Each row's score and every model call (statements, verdicts,
reasons) go to data/eval/ragas/ragas_scores_<arm>_<split>_<model>.jsonl; a re-run only retries rows that failed.
"""
import argparse
import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAGAS_DIR = ROOT / "data" / "eval" / "ragas"
RETRYABLE = ("503", "504", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE", "timed out", "timeout")


def load_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def faithful_prompts(row: dict) -> list[tuple[str, str]]:
    from ragas.metrics.collections.faithfulness.util import (
        NLIStatementInput, NLIStatementPrompt, StatementGeneratorInput, StatementGeneratorPrompt)
    step1 = StatementGeneratorPrompt().to_string(
        StatementGeneratorInput(question=row["user_input"], answer=row["response"]))
    # Faithfulness joins the contexts with a newline (ragas/metrics/collections/faithfulness/metric.py).
    step2 = NLIStatementPrompt().to_string(
        NLIStatementInput(context="\n".join(row["retrieved_contexts"]), statements=sentences(row["response"])))
    return [("step 1: split the answer into statements", step1),
            ("step 2: judge each statement against the context [statements are stand-ins]", step2)]


def correct_prompts(row: dict) -> list[tuple[str, str]]:
    from ragas.metrics.collections.answer_correctness.util import (
        CorrectnessClassifierInput, CorrectnessClassifierPrompt, StatementGeneratorInput, StatementGeneratorPrompt)
    gen = StatementGeneratorPrompt()
    s_resp = gen.to_string(StatementGeneratorInput(question=row["user_input"], answer=row["response"]))
    s_ref = gen.to_string(StatementGeneratorInput(question=row["user_input"], answer=row["reference"]))
    cls = CorrectnessClassifierPrompt().to_string(CorrectnessClassifierInput(
        question=row["user_input"], answer=sentences(row["response"]), ground_truth=sentences(row["reference"])))
    return [("step 1a: split the model answer into statements", s_resp),
            ("step 1b: split the reference answer into statements", s_ref),
            ("step 2: classify TP / FP / FN [statements are stand-ins]", cls)]


def load_done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {r["sample_id"] for r in load_rows(path) if r["status"] == "SUCCESS"}


def make_tracing_llm(inner, min_interval: float = 2.2, max_attempts: int = 4):
    """Wrap a ragas LLM: space calls out (about 27 per minute, like our own client), retry transient errors, and record
    every call's prompt size and structured response, so statements / verdicts / reasons can be read afterwards."""
    from ragas.llms.base import InstructorBaseRagasLLM

    class TracingLLM(InstructorBaseRagasLLM):
        def __init__(self):
            self.trace: list[dict] = []
            self._last = 0.0
            self._lock = threading.Lock()

        def _call(self, prompt, response_model):
            for attempt in range(1, max_attempts + 1):
                with self._lock:
                    wait = min_interval - (time.time() - self._last)
                    if wait > 0:
                        time.sleep(wait)
                    self._last = time.time()
                try:
                    resp = inner.generate(prompt, response_model)
                    self.trace.append({"prompt_chars": len(prompt), "response": resp.model_dump()})
                    return resp
                except Exception as e:  # noqa: BLE001 - retry only transient service errors
                    if attempt == max_attempts or not any(k in str(e) for k in RETRYABLE):
                        raise
                    time.sleep(min(5 * 2 ** (attempt - 1), 30))

        def generate(self, prompt, response_model):
            return self._call(prompt, response_model)

        async def agenerate(self, prompt, response_model):
            return await asyncio.to_thread(self._call, prompt, response_model)

    return TracingLLM()


def build_metric(arm: str, llm, embeddings, prompt: str = "ragas"):
    if prompt == "ours":
        # The whole prompt is one placeholder, so braces inside our text are never parsed by str.format.
        from ragas.metrics import DiscreteMetric
        return DiscreteMetric(name=f"ours_{arm}", prompt="{our_prompt}", allowed_values=["Y", "N"])
    from ragas.metrics.collections import AnswerCorrectness, Faithfulness
    return Faithfulness(llm=llm) if arm == "faithful" else AnswerCorrectness(llm=llm, embeddings=embeddings)


def score_row(metric, arm: str, row: dict, prompt: str = "ragas", llm=None):
    if prompt == "ours":
        return asyncio.run(metric.ascore(llm=llm, our_prompt=row["our_prompt"])).value
    if arm == "faithful":
        coro = metric.ascore(user_input=row["user_input"], response=row["response"],
                             retrieved_contexts=row["retrieved_contexts"])
    else:
        coro = metric.ascore(user_input=row["user_input"], response=row["response"], reference=row["reference"])
    return asyncio.run(coro).value


def run_live(args, rows: list[dict], out_path: Path) -> None:
    import ragas
    from google import genai
    from ragas.embeddings import embedding_factory
    from ragas.llms import llm_factory

    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY is not set (put it in .env or the environment).")

    client = genai.Client(api_key=api_key)
    # temperature 0 like our judge; top_p and max_tokens set explicitly because ragas's own defaults are 0.1 and 1024.
    inner = llm_factory(args.model, provider="google", client=client, temperature=0.0, top_p=0.95, max_tokens=4096)
    llm = make_tracing_llm(inner)
    embeddings = embedding_factory("google", model=args.embedding_model, client=client, interface="modern") \
        if args.arm == "correct" and args.prompt == "ragas" else None
    metric = build_metric(args.arm, llm, embeddings, args.prompt)

    done = load_done(out_path)
    todo = [r for r in rows if r["sample_id"] not in done]
    print(f"{len(rows)} rows, {len(rows) - len(todo)} already scored, {len(todo)} to run -> {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = 0
    for n, row in enumerate(todo, 1):
        llm.trace.clear()
        rec = {"sample_id": row["sample_id"], "golden_id": row["golden_id"], "arm": args.arm, "prompt": args.prompt, "model": args.model,
               "ragas_version": ragas.__version__, "timestamp": time.time()}
        try:
            value = score_row(metric, args.arm, row, args.prompt, llm)
            rec.update(status="SUCCESS", score=None if value != value else value,  # NaN -> null
                       score_is_nan=value != value, calls=list(llm.trace), error=None, error_type=None)
            ok += 1
            shown = "nan" if value != value else (value if isinstance(value, str) else f"{value:.3f}")
        except Exception as e:  # noqa: BLE001 - a failed row is recorded, never scored
            rec.update(status="ERROR", score=None, score_is_nan=False, calls=list(llm.trace),
                       error=str(e)[:500], error_type=type(e).__name__)
            shown = f"ERROR {type(e).__name__}: {str(e)[:120]}"
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"[{n}/{len(todo)}] {row['sample_id']} -> {shown}")
    print(f"\nDone: {ok} SUCCESS, {len(todo) - ok} ERROR in this run. Re-run the same command to retry the failed rows.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", choices=["faithful", "correct"], required=True)
    ap.add_argument("--prompt", choices=["ragas", "ours"], default="ragas",
                    help="ragas: RAGAS's own metric and prompts (round A). ours: our judge prompt inside DiscreteMetric (round B).")
    ap.add_argument("--inputs", type=Path, default=None,
                    help="Default: data/eval/ragas/ragas_inputs_[ours_]<arm>_<split>.jsonl")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for a live run on --split test.")
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    ap.add_argument("--embedding_model", default="gemini-embedding-001")
    ap.add_argument("--limit", type=int, default=None, help="Live run: only the first N rows.")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--dry_run", action="store_true")
    ap.add_argument("--show", type=int, default=1, help="Dry run: how many rows to print in full.")
    ap.add_argument("--sample_id", default=None)
    args = ap.parse_args()
    if args.inputs is None:
        tag = "ours_" if args.prompt == "ours" else ""
        args.inputs = RAGAS_DIR / f"ragas_inputs_{tag}{args.arm}_{args.split}.jsonl"

    import ragas
    rows = load_rows(args.inputs)
    if not args.dry_run:
        if args.split == "test" and not args.final:
            raise SystemExit("The test split is looked at once. Add --final to confirm.")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", args.model)
        tag = "ours_" if args.prompt == "ours" else ""
        out = args.out or RAGAS_DIR / f"ragas_scores_{tag}{args.arm}_{args.split}_{safe}.jsonl"
        run_live(args, rows[:args.limit] if args.limit else rows, out)
        return
    if args.prompt == "ours":
        print(f"ragas {ragas.__version__}; {len(rows)} rows from {args.inputs.name} -> {len(rows)} model calls, no embedding calls")
        chosen = [r for r in rows if r["sample_id"] == args.sample_id] if args.sample_id else rows[:args.show]
        for row in chosen:
            print("\n" + "=" * 100 + f"\nrow {row['sample_id']}  ({row['golden_id']})  our prompt {row['our_prompt_version']}")
            print("\n--- the one prompt sent (RAGAS adds nothing around it; the reply format is its own reason + value Y/N) ---\n"
                  + build_metric(args.arm, None, None, "ours").prompt.format(our_prompt=row["our_prompt"]))
        return
    per_row = 2 if args.arm == "faithful" else 3
    print(f"ragas {ragas.__version__}; {len(rows)} rows from {args.inputs.name} -> {per_row * len(rows)} model calls"
          + (f" (+ {2 * len(rows)} embedding calls with the default weights 0.75/0.25)" if args.arm == "correct" else ""))
    if args.arm == "correct":
        print(f"{sum(r['guidance_reference'] for r in rows)} rows have a grading-instruction reference ('Refuse: ...'); report them separately.")

    chosen = [r for r in rows if r["sample_id"] == args.sample_id] if args.sample_id else rows[:args.show]
    build = faithful_prompts if args.arm == "faithful" else correct_prompts
    for row in chosen:
        print("\n" + "=" * 100 + f"\nrow {row['sample_id']}  ({row['golden_id']})")
        for title, prompt in build(row):
            print("\n--- " + title + " ---\n" + prompt)


if __name__ == "__main__":
    main()
