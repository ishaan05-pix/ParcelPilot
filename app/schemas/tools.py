from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ToolResult(BaseModel):
    data: Any
    sources: list[dict[str, Any]] = []

