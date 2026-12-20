"""Turn a live question into a golden-set item.

The golden set file is edited by appending a text block (its header comments and every existing item stay as
they are). The new block is parsed back and compared with what was meant to be written; if anything differs the
file is restored. Nothing here touches the run logs or the labels; the caller does that.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import get_args

import yaml

from src.core.models import GoldenItem


CATEGORIES = list(get_args(GoldenItem.model_fields["category"].annotation))


def next_golden_id(items: list) -> str:
    numbers = [int(i.id[1:]) for i in items if re.fullmatch(r"g\d+", i.id)]
    return f"g{max(numbers, default=0) + 1:03d}"


def validate_entry(entry: dict, sections: set[tuple[str, str]], existing: list) -> None:
    """Raise ValueError with a sentence the user can act on."""
    if entry["category"] not in CATEGORIES:
        raise ValueError(f"category must be one of {', '.join(CATEGORIES)}.")
    if not entry["reference_answer"].strip():
        raise ValueError("Write the reference answer.")
    facts = entry["required_facts"]
    if entry["category"] == "no_answer" and facts:
        raise ValueError("A no_answer item has no required facts.")
    if entry["category"] != "no_answer" and not facts:
        raise ValueError("Add at least one required fact (only no_answer items have none).")
    for f in facts:
        if not f["fact"].strip():
            raise ValueError("Every required fact needs its text.")
        if (f["source"], f["section"]) not in sections:
            raise ValueError(f"'{f['source']} / {f['section']}' is not a section of the knowledge base.")
    same = [g.id for g in existing if g.question.strip().lower() == entry["question"].strip().lower()]
    if same:
        raise ValueError(f"This question is already in the golden set as {same[0]}.")


def _q(text: str) -> str:
    return json.dumps(text.strip(), ensure_ascii=False)  # a JSON string is a valid YAML double-quoted scalar


def render_item(item: dict) -> str:
    lines = [f"  - id: {item['id']}", f"    question: {_q(item['question'])}", f"    category: {item['category']}",
             f"    reference_answer: {_q(item['reference_answer'])}"]
    if item["required_facts"]:
        lines.append("    required_facts:")
        for f in item["required_facts"]:
            lines.append(f"      - fact: {_q(f['fact'])}")
            lines.append(f"        source: {{source: {_q(f['source'])}, section: {_q(f['section'])}}}")
    else:
        lines.append("    required_facts: []")
    lines.append(f"    origin: {_q(item['origin'])}")
    lines.append(f"    added_at: {_q(item['added_at'])}")
    return "\n".join(lines) + "\n"


def build_item(golden_id: str, entry: dict, origin: str) -> dict:
    return {"id": golden_id, "question": entry["question"], "category": entry["category"],
            "reference_answer": entry["reference_answer"], "origin": origin,
            "required_facts": [{"fact": f["fact"], "source": f["source"], "section": f["section"]} for f in entry["required_facts"]],
            "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def append_golden_item(path: Path, item: dict) -> str:
    """Append the item; return the original text so the caller can restore it if a later step fails."""
    original = path.read_text(encoding="utf-8")
    block = "\n  # --- added from a live question ---\n" + render_item(item)
    path.write_text(original.rstrip("\n") + "\n" + block, encoding="utf-8")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        parsed = GoldenItem(**data["items"][-1])
        want = GoldenItem(**{**item, "required_facts": [
            {"fact": f["fact"].strip(), "source": {"source": f["source"], "section": f["section"]}} for f in item["required_facts"]]})
        for field in ("id", "category", "origin", "added_at"):
            assert getattr(parsed, field) == getattr(want, field), field
        assert parsed.question == want.question.strip() and parsed.reference_answer == want.reference_answer.strip()
        assert [(f.fact, f.source.source, f.source.section) for f in parsed.required_facts] == \
               [(f.fact, f.source.source, f.source.section) for f in want.required_facts]
        assert len(data["items"]) == original.count("\n  - id: ") + 1
    except Exception as e:
        path.write_text(original, encoding="utf-8")
        raise ValueError(f"The golden set file was left unchanged: the new item did not read back correctly ({e!r}).")
    return original
