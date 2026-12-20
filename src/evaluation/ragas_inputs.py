"""Turn our judge calls into the inputs RAGAS metrics take (stage 2, day 7, optional RAGAS comparison).

Pure functions, no model call and no ragas import, so they run in the project environment. The RAGAS side
(scripts/ragas/ragas_compare.py) runs in a separate environment and only reads the JSONL files written from these rows.

Fields follow RAGAS 0.4.4: Faithfulness takes user_input, response, retrieved_contexts (no reference);
AnswerCorrectness takes user_input, response, reference. Our own judges see more (required facts for
correctness; chunk headers for faithfulness); the extra fields are kept in the row for the later
DiscreteMetric arm but are not given to RAGAS's own prompts.
"""

import re

GUIDANCE_PREFIXES = ("Refuse", "Does not", "Do not")
OURS_VERSIONS = {"correct": "v2", "faithful": "v3"}  # the versions whose verdicts our test cache holds
_FORMAT_RULE = re.compile(r"^\d+\. Your Output MUST be.*\n", re.M)
_SCHEMA_SECTION = re.compile(r"\s*\[OUTPUT JSON SCHEMA START\].*?\[OUTPUT JSON SCHEMA END\]\s*", re.S)


def is_guidance_reference(reference: str) -> bool:
    """True when the reference answer is a grading instruction ("Refuse: ...", "Does not follow ...") and not an answer.
    RAGAS splits the reference into claims, so these rows are reported separately."""
    return reference.lstrip().startswith(GUIDANCE_PREFIXES)


def faithful_row(call: dict) -> dict:
    """One faithful-judge call (build_calls or build_injection_calls) -> a RAGAS Faithfulness input row.
    Chunks go in as plain text in retrieval order, without our chunk_id / type / date header."""
    args = call["args"]
    return {
        "sample_id": call["sample_id"],
        "golden_id": call["golden_id"],
        "user_input": args["query"],
        "response": args["model_ans"],
        "retrieved_contexts": [c["text"] for c in args["chunks"]],
    }


def correct_row(call: dict, category: str) -> dict:
    """One correct-judge call -> a RAGAS AnswerCorrectness input row, with the fields only our judge uses kept alongside."""
    args = call["args"]
    return {
        "sample_id": call["sample_id"],
        "golden_id": call["golden_id"],
        "category": category,
        "user_input": args["query"],
        "response": args["model_ans"],
        "reference": args["ref_ans"],
        "required_facts": args["facts"],
        "guidance_reference": is_guidance_reference(args["ref_ans"]),
    }


def strip_output_format(prompt: str) -> str:
    """Drop the two parts of our judge prompt that only describe the JSON reply (the 'Your Output MUST be a valid JSON
    object' rule and the schema section). RAGAS DiscreteMetric asks for its own reply format (reason + value)."""
    prompt = _FORMAT_RULE.sub("", prompt)
    return _SCHEMA_SECTION.sub("\n", prompt).rstrip() + "\n"


def our_prompt(arm: str, call: dict, version: str | None = None) -> str:
    """The exact prompt our judge sends for this call (same template, same fields, same chunk headers), minus the
    JSON-format parts. Needs the project environment (jinja2 + src/prompts)."""
    from src.utils.prompt_utils import render_prompt
    version = version or OURS_VERSIONS[arm]
    return strip_output_format(render_prompt(f"judge_{arm}_{version}.md", schema_str="", **call["args"]))
