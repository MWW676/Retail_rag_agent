"""Version history of the knowledge base documents and the prompts (the Library page).

Two append-only logs under data/library/, latest line wins, nothing is ever rewritten:
    docs.jsonl     one line per event on a document: doc, action (import/create/save/delete/recover), note, saved_at,
                   and for the first three the version number and the full text
    prompts.jsonl  one line per event on a prompt version: family (assistant/judge), version, action, note, saved_at,
                   and for a delete the texts that were removed

Documents: a saved version lives in the log only. The files under data/ (what the index, the runs and the labels were
built from) are never written here, so an edit cannot change a past result or a current answer. The version in use is
the one whose text equals the file on disk.
Prompts: a version is its files in src/prompts, as the runner expects. Saving writes new files under the next number and
never touches an existing one. A run keeps using the version its config names.
"""
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined, TemplateError, meta

from src.core.models import Chunk
from src.ingestion.loader import load_articles, load_policy
from src.utils.run_logger import log_run, read_records
from webapp.api import deps

POLICY = "policy.md"
DOC_NAME = re.compile(r"(policy|\d{2}_[a-z0-9_]{1,80})\.md")
TEXT_ACTIONS = ("import", "create", "save")


class LibraryError(ValueError):
    """The request cannot be done; the message is shown to the user."""


class Conflict(LibraryError):
    """Someone (another tab) saved a newer version in the meantime."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n")


# ---- documents -------------------------------------------------------------------------------------------------------

def _doc_path(name: str) -> Path:
    if not DOC_NAME.fullmatch(name):
        raise LibraryError(f"Not a document name: {name}")
    return deps.KB_DIR / name if name == POLICY else deps.KB_DIR / "help_articles" / name


def _disk_text(name: str) -> str | None:
    path = _doc_path(name)
    return _norm(path.read_text(encoding="utf-8")) if path.exists() else None


def _doc_lines() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for line in read_records(deps.LIBRARY_DOCS):
        out.setdefault(line["doc"], []).append(line)
    return out


def doc_names() -> list[str]:
    on_disk = {p.name for p in (deps.KB_DIR / "help_articles").glob("*.md")} | ({POLICY} if (deps.KB_DIR / POLICY).exists() else set())
    return sorted(on_disk | set(_doc_lines()), key=lambda n: (n != POLICY, n))


def parse_doc(name: str, text: str) -> list[dict]:
    """The sections the real loader makes of this text. Raises LibraryError when the loader cannot read it."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / name
        path.write_text(text, encoding="utf-8")
        try:
            docs = load_policy(path) if name == POLICY else load_articles(Path(d))
        except AttributeError:  # "Last updated:" with no date after it
            raise LibraryError('"Last updated:" must be followed by a date, like 2026-12-22.')
    return [{"section": s.section, "updated_at": s.updated_at} for s in docs]


def _meta(name: str, text: str) -> dict:
    title = re.search(r"^# +(.+)$", text, re.M)
    date = re.search(r"^Last updated:.*?(\d{4}-\d{2}-\d{2})", text, re.M)
    return {"title": title.group(1).strip() if title else name, "updated_at": date.group(1) if date else None}


def doc_history(name: str) -> dict:
    """Every version of one document, oldest first. A file on disk that matches no saved version (first use, or edited
    outside this page) is shown as one more version; `unlogged` marks it until the next write records it."""
    lines, disk = _doc_lines().get(name, []), _disk_text(name)
    if not lines and disk is None:
        raise LibraryError(f"No such document: {name}")
    versions = [{k: x.get(k) for k in ("version", "text", "note", "saved_at", "action")} for x in lines if x["action"] in TEXT_ACTIONS]
    if disk is not None and disk not in [v["text"] for v in versions]:
        versions.append({"version": len(versions) + 1, "text": disk, "note": "Found on disk", "saved_at": None,
                         "action": "import", "unlogged": True})
    in_use = max((v["version"] for v in versions if v["text"] == disk), default=None)
    for v in versions:
        v.update(_meta(name, v["text"]))
    state = [x["action"] for x in lines if x["action"] in ("delete", "recover")]
    latest = versions[-1]
    return {"name": name, "doc_type": "policy" if name == POLICY else "help_article", "title": latest["title"],
            "updated_at": latest["updated_at"], "latest": latest["version"], "in_use": in_use,
            "deleted": bool(state) and state[-1] == "delete", "versions": versions}


def _log_doc(name: str, action: str, **fields) -> None:
    log_run({"doc": name, "action": action, "saved_at": _now(), **fields}, deps.LIBRARY_DOCS)


def _record_disk_version(history: dict) -> None:
    v = history["versions"][-1]
    if v.get("unlogged"):
        _log_doc(history["name"], "import", version=v["version"], text=v["text"], note=v["note"])


def required_sections(name: str) -> dict[str, list[str]]:
    """{section: [golden ids]} for the golden questions whose required facts come from this document."""
    out: dict[str, list[str]] = {}
    for g in deps.golden_items():
        for f in g.required_facts:
            if f.source.source == name and g.id not in out.setdefault(f.source.section, []):
                out[f.source.section].append(g.id)
    return out


def check_doc(name: str | None, text: str) -> dict:
    """Problems that stop a save (errors) and ones worth a look (warnings)."""
    text, errors, warnings = _norm(text), [], []
    if not re.search(r"^# +\S", text, re.M):
        errors.append('The document needs a title line, like "# Refund timing".')
    if name != POLICY and not re.search(r"^Last updated:", text, re.M):
        errors.append('The document needs a "Last updated: YYYY-MM-DD" line: the assistant uses it to pick the newest article.')
    if not errors:
        try:
            sections = [s["section"] for s in parse_doc(name or "00_new.md", text)]
        except LibraryError as e:
            return {"errors": [str(e)], "warnings": []}
        if not sections:
            errors.append("The document has no text under its title.")
        if name:
            for section, ids in required_sections(name).items():
                if not any(s == section or s.startswith(section + ">") for s in sections):
                    warnings.append(f'The heading "{section.split(">")[-1]}" is gone or renamed. {len(ids)} golden question'
                                    f'{"s" if len(ids) > 1 else ""} look for it by name ({", ".join(ids)}).')
            latest = doc_history(name)["versions"][-1]
            if name != POLICY and text != latest["text"] and _meta(name, text)["updated_at"] == latest["updated_at"]:
                warnings.append(f'"Last updated" is still {latest["updated_at"]}. The assistant uses this date when articles conflict.')
    return {"errors": errors, "warnings": warnings}


def _require_valid(name: str | None, text: str) -> None:
    errors = check_doc(name, text)["errors"]
    if errors:
        raise LibraryError(" ".join(errors))


def save_doc(name: str, text: str, note: str, base: int) -> dict:
    history, text = doc_history(name), _norm(text)
    if history["deleted"]:
        raise LibraryError("This document is deleted. Recover it first.")
    if base != history["latest"]:
        raise Conflict(f"A newer version (v{history['latest']}) was saved while you were editing v{base}. Copy your text, reload, and apply it again.")
    if text == history["versions"][-1]["text"]:
        raise LibraryError("Nothing changed.")
    _require_valid(name, text)
    _record_disk_version(history)
    _log_doc(name, "save", version=history["latest"] + 1, text=text, note=note.strip())
    return doc_history(name)


def create_doc(text: str, note: str) -> dict:
    text = _norm(text)
    _require_valid(None, text)
    slug = re.sub(r"[^a-z0-9]+", "_", _meta("", text)["title"].lower().replace("'", "")).strip("_")[:60].strip("_")
    if not slug:
        raise LibraryError("The title needs at least one letter or digit (a-z, 0-9).")
    names = doc_names()
    if any(n[3:-3] == slug for n in names):
        raise LibraryError("A document with this title already exists (it may be deleted; recover it instead).")
    number = max((int(n[:2]) for n in names if n[:2].isdigit()), default=0) + 1
    if number > 99:
        raise LibraryError("Document numbers run out at 99.")
    name = f"{number:02d}_{slug}.md"
    _log_doc(name, "create", version=1, text=text, note=note.strip())
    return doc_history(name)


def set_doc_deleted(name: str, deleted: bool, note: str = "") -> dict:
    history = doc_history(name)
    if deleted and name == POLICY:
        raise LibraryError("The policy cannot be deleted: the assistant cannot run without it.")
    if history["deleted"] != deleted:
        _record_disk_version(history)
        _log_doc(name, "delete" if deleted else "recover", note=note.strip())
    return doc_history(name)


# ---- prompts -----------------------------------------------------------------------------------------------------------

# kind -> family (kinds of one family share version numbers: the judge scripts take one version for both judges),
# and per part the file stem and the variables the code passes in.
KINDS = {
    "assistant": {"family": "assistant", "parts": {
        "system": ("system", {"schema_str"}), "user": ("user", {"query", "chunks"})}},
    "correct": {"family": "judge", "parts": {
        "prompt": ("judge_correct", {"schema_str", "query", "facts", "ref_ans", "model_ans"})}},
    "faithful": {"family": "judge", "parts": {
        "prompt": ("judge_faithful", {"schema_str", "query", "chunks", "model_ans"})}},
}
_CHUNK = Chunk(chunk_id="doc.md-Title-0", text="Sample text", source="doc.md", section="Title", doc_type="policy", updated_at=None)
_SAMPLE = {"schema_str": "{}", "query": "q", "chunks": [_CHUNK], "facts": ["a fact"], "ref_ans": "r", "model_ans": "m"}


def _stems(family: str) -> list[str]:
    return [stem for k in KINDS.values() if k["family"] == family for stem, _ in k["parts"].values()]


def _file(stem: str, version: int) -> Path:
    return deps.PROMPTS / f"{stem}_v{version}.md"


def _on_disk(family: str) -> list[int]:
    first = _stems(family)[0]
    return sorted(int(m.group(1)) for p in deps.PROMPTS.glob(f"{first}_v*.md") if (m := re.fullmatch(rf"{first}_v(\d+)", p.stem)))


def _prompt_usage(family: str) -> tuple[dict[int, str], set[int]]:
    """({version: where it was used}, versions in use now)."""
    used: dict[int, str] = {}
    if family == "assistant":
        counts: dict[int, int] = {}
        for r in deps.read_run_log() + read_records(deps.LIVE_LOG):
            v = str(r.get("config", {}).get("prompt_version", ""))
            if re.fullmatch(r"v\d+", v):
                counts[int(v[1:])] = counts.get(int(v[1:]), 0) + 1
        used = {v: f"{n} saved answer{'s' if n > 1 else ''}" for v, n in counts.items()}
        named = set()
        for p in deps.CONFIGS.glob("*.yaml"):
            v = str((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("prompt_version", ""))
            if re.fullmatch(r"v\d+", v):
                named.add(int(v[1:]))
        return used, named
    judged = set()
    for p in deps.JUDGE_CACHE.glob("judge_*.jsonl"):
        if m := re.search(r"_v(\d+)$", p.stem):
            v = int(m.group(1))
            used[v] = "saved judge verdicts"
            if p.stem.startswith("judge_dev_"):
                judged.add(v)
    return used, {max(judged)} if judged else set()  # the Evaluation page scores with the newest judged version


def prompt_versions(kind: str) -> dict:
    if kind not in KINDS:
        raise LibraryError(f"Unknown prompt: {kind}")
    family, parts = KINDS[kind]["family"], KINDS[kind]["parts"]
    log = {x["version"]: x for x in read_records(deps.LIBRARY_PROMPTS) if x["family"] == family and x["action"] != "delete"}
    used, in_use = _prompt_usage(family)
    versions = []
    for v in _on_disk(family):
        entry = log.get(v, {})
        versions.append({"version": v, "parts": {k: _norm(_file(stem, v).read_text(encoding="utf-8")) for k, (stem, _) in parts.items()},
                         "note": (entry.get("notes") or {}).get(kind) or entry.get("note") or "", "saved_at": entry.get("saved_at"),
                         "in_use": v in in_use, "used_by": used.get(v), "can_delete": v not in used and v not in in_use})
    return {"kind": kind, "versions": versions, "latest": versions[-1]["version"] if versions else None, "next": _next_version(family),
            "variables": {k: sorted(names) for k, (_, names) in parts.items()}}


def check_prompt(kind: str, parts: dict[str, str]) -> dict:
    """A prompt that misses a variable, names an unknown one or does not render would only fail at run time."""
    spec, errors = KINDS[kind]["parts"], []
    if set(parts) != set(spec):
        return {"errors": [f"Expected the parts {', '.join(spec)}."], "warnings": []}
    env = Environment(undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)  # as in prompt_utils.render_prompt
    for key, (_, names) in spec.items():
        label = f"{key.capitalize()} prompt: " if len(spec) > 1 else ""
        try:
            found = meta.find_undeclared_variables(env.parse(parts[key]))
        except TemplateError as e:
            errors.append(f"{label}the template does not parse: {e}")
            continue
        if missing := sorted(names - found):
            errors.append(f"{label}missing {', '.join(missing)}. Without it the model does not receive that input.")
        if unknown := sorted(found - names):
            errors.append(f"{label}unknown variable {', '.join(unknown)}. The code does not provide it.")
        if not missing and not unknown:
            try:
                env.from_string(parts[key]).render(**{n: _SAMPLE[n] for n in names})
            except (TemplateError, TypeError) as e:
                errors.append(f"{label}the template does not render: {e}")
    return {"errors": errors, "warnings": []}


def _next_version(family: str) -> int:
    logged = [x["version"] for x in read_records(deps.LIBRARY_PROMPTS) if x["family"] == family]
    return max([0, *_on_disk(family), *logged]) + 1  # a deleted number is never given out again


def save_prompt(kind: str, parts: dict[str, str], note: str, base: int) -> dict:
    """The next version, started from `base`. For a judge the other judge's prompt is carried over from `base` unchanged."""
    current = {v["version"]: v for v in prompt_versions(kind)["versions"]}
    if base not in current:
        raise LibraryError(f"There is no v{base} to start from.")
    parts = {k: _norm(t) for k, t in parts.items()}
    if parts == current[base]["parts"]:
        raise LibraryError("Nothing changed.")
    errors = check_prompt(kind, parts)["errors"]
    if errors:
        raise LibraryError(" ".join(errors))
    family = KINDS[kind]["family"]
    new = _next_version(family)
    texts = {stem: _file(stem, base).read_text(encoding="utf-8") for stem in _stems(family)}
    texts |= {stem: parts[k] for k, (stem, _) in KINDS[kind]["parts"].items()}
    for stem, text in texts.items():
        with open(_file(stem, new), "x", encoding="utf-8") as f:
            f.write(text)
    notes = {k: note.strip() if k == kind else f"Same as v{base}" for k, s in KINDS.items() if s["family"] == family}
    log_run({"family": family, "version": new, "action": "save", "based_on": base, "notes": notes, "saved_at": _now()}, deps.LIBRARY_PROMPTS)
    return prompt_versions(kind)


def delete_prompt(kind: str, version: int) -> dict:
    """Only a version nothing was ever run with. The text stays in the log."""
    found = next((v for v in prompt_versions(kind)["versions"] if v["version"] == version), None)
    if found is None:
        raise LibraryError(f"There is no v{version}.")
    if not found["can_delete"]:
        raise LibraryError(f"v{version} cannot be deleted: {'it is in use' if found['in_use'] else 'it has ' + found['used_by']}.")
    family = KINDS[kind]["family"]
    files = [_file(stem, version) for stem in _stems(family)]
    log_run({"family": family, "version": version, "action": "delete", "saved_at": _now(),
             "files": {p.name: p.read_text(encoding="utf-8") for p in files}}, deps.LIBRARY_PROMPTS)
    for p in files:
        p.unlink()
    return prompt_versions(kind)
