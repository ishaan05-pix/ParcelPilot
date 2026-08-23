from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.security import UserContext


@dataclass
class AgentState:
    """Serializable shape for a future graph/LLM adapter; deterministic execution fills the same concepts."""

    user_context: UserContext
    intent: str | None = None
    entities: dict[str, Any] = field(default_factory=dict)
    plan: list[str] = field(default_factory=list)
    tool_results: dict[str, Any] = field(default_factory=dict)
    retrieved_sources: list[dict[str, Any]] = field(default_factory=list)
    applicable_rules: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    confidence: str = "low"
    proposed_action: dict[str, Any] | None = None
    confirmation_required: bool = False
    final_answer: str | None = None

