from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    user_id: str = "user-northstar-001"


class Source(BaseModel):
    filename: str
    document_type: str
    status: str
    authority_level: int
    applicability: str
    citation: str
    excerpt: str


class ToolTrace(BaseModel):
    tool: str
    status: Literal["success", "blocked", "error"]
    summary: str
    duration_ms: float = 0


class PendingAction(BaseModel):
    id: str
    type: str
    status: str
    target_id: str | None = None
    summary: str


class ChatResponse(BaseModel):
    answer: str
    confidence: Literal["high", "medium", "low"]
    sources: list[Source] = []
    tool_trace: list[ToolTrace] = []
    pending_action: PendingAction | None = None
    request_id: str
    account_context: dict[str, Any]

