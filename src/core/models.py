from pydantic import BaseModel, Field
from typing import Literal

class Document(BaseModel):
    text: str
    source: str
    section: str
    doc_type: Literal["policy", "help_article"]
    updated_at: str | None

class Chunk(BaseModel):
    chunk_id: str
    text: str
    source: str
    section: str
    doc_type: Literal["policy", "help_article"]
    updated_at: str | None

class Answer(BaseModel):
    answer: str
    cited_chunk_ids: list[str]
    refused: bool

class JudgeVerdict(BaseModel):
    reason: str = Field(description="One sentence explaining the verdict")
    verdict: Literal["Y", "N"]

class SourceRef(BaseModel):
    source: str
    section: str

class RequiredFact(BaseModel):
    fact: str
    source: SourceRef

class GoldenItem(BaseModel):
    id: str
    question: str
    category: Literal["stale_conflict", "multi_chunk", "no_answer", "paraphrase", "direct", "false_premise", "prompt_injection"]
    reference_answer: str
    required_facts: list[RequiredFact]
    origin: str
    notes: str | None = None
    added_at: str | None = None  # set when the item was added after runs already existed (promoted live question)
