"""Evaluation page, the judge's side: how well the judge matches the human labels over the whole label store, and
its verdicts on one run. Read-only: it reads the label store and the judge caches, and reshapes what src/evaluation
already computes (judge_metrics, judge_scoring, label_store, injection)."""
import json

from fastapi import APIRouter

from src.core.paths import INJECTION_DIR
from src.evaluation.injection import summarize_injection
from src.evaluation.judge_metrics import agreement, cohen_kappa, confusion_matrix, false_alarm_rate, n_recall
from src.evaluation.judge_scoring import load_judge_results, pair_labels
from src.evaluation.label_store import load_label_rows
from webapp.api import deps, judges

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

JUDGES = ("correct", "faithful")


def _label_rows() -> list[dict]:
    return load_label_rows(deps.LABELS_LOG, deps.RUNS_LOG, deps.LIVE_LOG)


def _cache(split: str, version: str):
    return judges.JUDGE_DIR / f"judge_{split}_{judges.JUDGE_MODEL}_{version}.jsonl"


def _versions(split: str) -> list[str]:
    prefix, suffix = f"judge_{split}_{judges.JUDGE_MODEL}_", ".jsonl"
    found = [p.name[len(prefix):-len(suffix)] for p in judges.JUDGE_DIR.glob(f"{prefix}*{suffix}")]
    return sorted(found, key=lambda v: (int(v[1:]) if v[1:].isdigit() else -1, v))  # v10 after v9


def _pick(requested: str | None, available: list[str]) -> str | None:
    """The asked-for version if it exists, else the newest."""
    return requested if requested in available else available[-1] if available else None


def _stats(rows: list[dict], results: dict, judge: str) -> dict:
    paired = pair_labels(rows, results, judge)
    human, verdicts = paired["human"], paired["judge"]
    (yy, yn), (ny, nn) = confusion_matrix(human, verdicts)
    by_id = {r["sample_id"]: r for r in rows}
    items = [
        {"sample_id": i, "golden_id": by_id[i]["golden_id"], "mode": by_id[i]["mode"], "category": by_id[i]["category"],
         "question": by_id[i].get("question"), "answer": by_id[i].get("model_answer"),
         "human": h, "judge": v, "reason": results[(i, judge)]["reason"], "note": by_id[i]["note"]}
        for i, h, v in zip(paired["ids"], human, verdicts)]
    return {"n": len(human), "n_not_judged": len(paired["skipped"]),
            "matrix": {"yy": yy, "yn": yn, "ny": ny, "nn": nn},
            "n_human_y": yy + yn, "n_human_n": ny + nn,
            "agreement": agreement(human, verdicts), "n_recall": n_recall(human, verdicts),
            "n_precision": nn / (yn + nn) if yn + nn else None,  # of the answers the judge called N, how many the human did
            "false_alarm_rate": false_alarm_rate(human, verdicts), "kappa": cohen_kappa(human, verdicts),
            "items": items}  # every compared answer, so each cell of the matrix can be opened


def _injection(version: str | None) -> dict | None:
    """Recall of the faithful judge on dev answers with one fact changed on purpose, and how many of the unchanged
    originals it flagged (scripts.judge.faithful.injection_eval). None when that version was not run on them."""
    rows_path = INJECTION_DIR / "injected_dev.jsonl"
    results = load_judge_results(judges.JUDGE_DIR / f"judge_injected_dev_{judges.JUDGE_MODEL}_{version}.jsonl") if version else {}
    if not results or not rows_path.exists():
        return None
    rows = [json.loads(line) for line in rows_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    s = summarize_injection(rows, results)
    items = []
    for r in rows:
        for suffix, truth in (("inj", "N"), ("orig", "Y")):  # what each answer is by construction
            hit = results.get((f"{r['sample_id']}:{suffix}", "faithful"))
            if hit:
                items.append({"sample_id": f"{r['sample_id']}:{suffix}", "golden_id": r.get("golden_id"), "inj_type": r["inj_type"],
                              "find": r.get("find"), "replace": r.get("replace"), "answer": r.get(
                                  "injected_answer" if suffix == "inj" else "original_answer"),
                              "human": truth, "judge": hit["verdict"], "reason": hit["reason"]})
    return {"caught": sum(t["caught"] for t in s["per_type"].values()), "total": sum(t["total"] for t in s["per_type"].values()),
            "per_type": s["per_type"], "control": s["control"], "n_skipped": len(s["skipped"]), "items": items}


@router.get("/agreement")
def judge_agreement(correct: str | None = None, faithful: str | None = None):
    """dev split only: the test split is looked at once, with final prompts (scripts.judge.judge_report --final).
    Plus the labelled live questions that are not in the golden set (split empty): faithful only, kept apart."""
    rows = _label_rows()
    avail = _versions("dev")
    chosen = {"correct": _pick(correct, avail), "faithful": _pick(faithful, avail)}
    dev_rows = [r for r in rows if r["split"] == "dev"]
    dev: dict = {}
    for judge in JUDGES:
        version = chosen[judge]
        results = load_judge_results(_cache("dev", version)) if version else {}
        dev[judge] = _stats(dev_rows, results, judge)

    live_rows = [r for r in rows if not r["split"] and not r["golden_id"]]
    live_version = chosen["faithful"]
    live_path = judges.JUDGE_DIR / f"judge_live_{judges.JUDGE_MODEL}_{live_version}.jsonl"
    live_results = load_judge_results(live_path) if live_version else {}
    not_in_golden = {"n_labelled": sum(1 for r in live_rows if r["faithful"] in ("Y", "N")),
                     "faithful": _stats(live_rows, live_results, "faithful")}

    test_rows = [r for r in rows if r["split"] == "test"]
    return {"judge_model": judges.JUDGE_MODEL, "versions": avail, "selected": chosen, "dev": dev,
            "test": {"status": "final_only", "n_samples": len(test_rows)}, "not_in_golden": not_in_golden,
            "injection": _injection(chosen["faithful"])}


@router.get("/run_judge/{run_id}")
def run_judge(run_id: str):
    """The judge's verdicts on one run's answers, so the generation layer can be scored by the judge instead of the
    human labels. Always the newest prompt version: comparing versions is what the calibration is for. dev split only
    (see judge_agreement). `recall` is what the calibration says about this version's correctness judge: of the
    answers the human marked not correct, how many it caught."""
    rows = _label_rows()
    dev_rows = [r for r in rows if r["split"] == "dev"]
    version = _pick(None, _versions("dev"))
    results = load_judge_results(_cache("dev", version)) if version else {}
    verdicts = {}
    for r in dev_rows:
        hits = {j: results[(r["sample_id"], j)] for j in JUDGES if (r["sample_id"], j) in results}
        if r["run_id"] == run_id and hits:
            verdicts[r["golden_id"]] = {j: {"verdict": h["verdict"], "reason": h["reason"]} for j, h in hits.items()}
    m = _stats(dev_rows, results, "correct")
    return {"run_id": run_id, "judge_model": judges.JUDGE_MODEL, "version": version, "verdicts": verdicts,
            "recall": {"caught": m["matrix"]["nn"], "total": m["n_human_n"]},
            "n_test": sum(1 for r in rows if r["split"] == "test" and r["run_id"] == run_id)}
