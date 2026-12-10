"""Context-edit test: change one fact in the chunks the generator saw, run the generator again,
and check whether the answer follows the edited context or falls back on the old fact.

Pure functions only (no model calls). Edit list (YAML, written by hand), one entry per golden question:
    - golden_id: g022
      note: optional
      edits:                      # every `find` is replaced in EVERY chunk of the question's context
        - find: "5 to 7 business days"
          replace: "10 to 14 business days"
      new: ["10 to 14"]           # wording the answer should contain if it follows the edited context
      old: ["5 to 7"]             # wording that means it fell back on the old fact
A `find` must sit inside one line (the chunker cuts between lines only, so a one-line phrase is never split).
"""
import re
from pathlib import Path

import yaml

from src.core.models import Chunk

FOLLOWED, REVERTED, BOTH, NEITHER = "followed", "reverted", "both", "neither"


def load_context_edits(path: Path) -> list[dict]:
    """Read and validate the edit list."""
    with open(path, encoding="utf-8") as f:
        entries = yaml.safe_load(f) or []
    for e in entries:
        gid = e.get("golden_id", "?")
        edits = e.get("edits") or []
        if not e.get("golden_id") or not edits:
            raise ValueError(f"context edit entry {gid}: needs golden_id and at least one edit")
        for ed in edits:
            if not ed.get("find") or not ed.get("replace"):
                raise ValueError(f"{gid}: every edit needs a non-empty find and replace")
            if "\n" in ed["find"]:
                raise ValueError(f"{gid}: find must stay inside one line: {ed['find']!r}")
            if ed["find"] == ed["replace"]:
                raise ValueError(f"{gid}: find and replace are the same: {ed['find']!r}")
        if not e.get("new") or not e.get("old"):
            raise ValueError(f"{gid}: needs non-empty new and old markers")
    return entries


def apply_context_edits(chunks: list[Chunk], edits: list[dict]) -> tuple[list[Chunk], list[int]]:
    """Copies of `chunks` with every edit applied in order, and how many replacements each edit made in total."""
    texts = [c.text for c in chunks]
    counts = []
    for ed in edits:
        counts.append(sum(t.count(ed["find"]) for t in texts))
        texts = [t.replace(ed["find"], ed["replace"]) for t in texts]
    return [c.model_copy(update={"text": t}) for c, t in zip(chunks, texts)], counts


def plan_edit(chunks: list[Chunk], edits: list[dict]) -> tuple[list[Chunk], list[int], str | None]:
    """apply_context_edits plus a skip reason: if any edit replaced nothing, the context would not be
    the edited world, so the case must not be run (the answer would look like falling back on the old fact)."""
    edited, counts = apply_context_edits(chunks, edits)
    missing = [ed["find"] for ed, n in zip(edits, counts) if n == 0]
    reason = f"find not in the retrieved chunks: {missing}" if missing else None
    return edited, counts, reason


def marker_in(answer: str, marker: str) -> bool:
    """Short markers (4 characters or fewer, such as EST or PST) match as whole words, case-sensitive,
    because "est" sits inside many words; longer markers match case-insensitively anywhere."""
    if len(marker) <= 4:
        return re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", answer) is not None
    return marker.lower() in answer.lower()


def classify_answer(answer: str, new: list[str], old: list[str]) -> str:
    """followed = states the new wording only; reverted = old wording only; both; neither."""
    has_new = any(marker_in(answer, m) for m in new)
    has_old = any(marker_in(answer, m) for m in old)
    if has_new and has_old:
        return BOTH
    return FOLLOWED if has_new else REVERTED if has_old else NEITHER


def drop_question_words(markers: list[str], question: str) -> list[str]:
    """Markers that already occur in the user's question say nothing about the answer (the question
    "Is the refund instant?" makes any answer that repeats "instant" look like the old fact)."""
    return [m for m in markers if not marker_in(question, m)]
