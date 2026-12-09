"""LLM judge calls, built the same way as the generator (src/generation/generator.py).

The output schema is a Pydantic model (JudgeVerdict in src/core/models.py), rendered into the
prompt as schema_str and used to validate the reply. The prompt file is chosen by prompt_version,
like system_{v}.md / user_{v}.md for the generator.

Two judges, one per human label:
  - correct:  query + required facts + reference answer + model answer (no retrieved context)
  - faithful: query + retrieved chunks + model answer (no reference answer)

Returns {"status": "SUCCESS", "judgement": JudgeVerdict, "metadata"} or {"status": "ERROR", "error",
"error_type"}, the same shapes generate_answer returns. A failed call is never an "N".
"""
import json

from src.core.models import JudgeVerdict
from src.models.errors import INVALID_OUTPUT
from src.models.gemini_client import GeminiClient
from src.utils.prompt_utils import render_prompt

JUDGE_TEMPERATURE = 0.0


def _run_judge(template_name: str, llm: GeminiClient, **variables) -> dict:
    schema_str = json.dumps(JudgeVerdict.model_json_schema(), indent=2)
    user_msg = render_prompt(template_name, schema_str=schema_str, **variables)
    resp = llm.generate_text(user_msg=user_msg, temperature=JUDGE_TEMPERATURE)
    if resp["status"] == "ERROR":
        return resp

    try:
        validated_result = JudgeVerdict(**resp["result"])
    except Exception as e:
        return {"status": "ERROR", "error": f"Schema Validation Error:{e}", "error_type": INVALID_OUTPUT}

    return {"status": "SUCCESS", "judgement": validated_result, "metadata": resp["metadata"]}


def judge_correct(query: str, facts: list[str], ref_ans: str, model_ans: str, llm: GeminiClient, prompt_version: str) -> dict:
    """facts: one string per required fact."""
    return _run_judge(f"judge_correct_{prompt_version}.md", llm,
                      query=query, facts=facts, ref_ans=ref_ans, model_ans=model_ans)


def judge_faithful(query: str, chunks: list[dict], model_ans: str, llm: GeminiClient, prompt_version: str) -> dict:
    """chunks: dicts with keys chunk_id, doc_type, updated_at, text, in the order the generator saw them."""
    return _run_judge(f"judge_faithful_{prompt_version}.md", llm,
                      query=query, chunks=chunks, model_ans=model_ans)
