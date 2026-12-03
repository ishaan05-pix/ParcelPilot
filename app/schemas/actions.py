from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class ActionConfirmRequest(BaseModel):
    user_id: str
    confirmation: Literal["yes"]


class ActionCancelRequest(BaseModel):
    user_id: str

