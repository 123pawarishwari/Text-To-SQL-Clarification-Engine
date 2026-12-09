"""Pydantic models: the 'contracts' passed between layers."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------- What the user sends ----------
class ClarificationAnswer(BaseModel):
    ambiguity_id: str = Field(max_length=60)
    term: str = Field(max_length=80)
    value: str = Field(max_length=60, description="Option id, e.g. 'revenue'")
    label: str = Field(max_length=200, description="Human-readable choice")


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    answers: list[ClarificationAnswer] = Field(default_factory=list, max_length=5)
    provider: str | None = None
    use_clarification: bool = True


# ---------- Intent and clarification ----------
class TimeRange(BaseModel):
    label: str
    start: date
    end: date  # exclusive


class Intent(BaseModel):
    action: Literal["count", "sum", "average", "rank", "list"]
    entities: list[str]
    time_range: TimeRange | None = None
    is_write_request: bool = False


class Option(BaseModel):
    value: str
    label: str


class Clarification(BaseModel):
    ambiguity_id: str
    term: str
    ambiguity: str
    question: str
    options: list[Option]
    source: Literal["rules", "ai"]


# ---------- Structured output requested from the AI model ----------
# (No defaults here: strict structured output wants every field filled.)
class AIAmbiguityCheck(BaseModel):
    needs_clarification: bool
    term: str
    ambiguity: str
    question: str
    options: list[str]


class SQLDraft(BaseModel):
    can_answer: bool
    interpreted_intent: str
    sql: str
    explanation: str
    assumptions: list[str]
    summary_template: str


# ---------- What the API returns ----------
class QueryResult(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    elapsed_ms: float


class QueryResponse(BaseModel):
    status: Literal["needs_clarification", "success", "rejected", "error"]
    question: str
    provider: str
    clarification_required: bool = False
    clarification: Clarification | None = None
    interpreted_intent: str | None = None
    sql: str | None = None
    explanation: str | None = None
    assumptions: list[str] = []
    tables_used: list[str] = []
    result: QueryResult | None = None
    summary: str | None = None
    error_type: str | None = None  # input | ai | validation | database
    error: str | None = None
