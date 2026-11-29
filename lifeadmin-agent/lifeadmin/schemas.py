from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Item(BaseModel):
    kind: Literal["bill", "renewal", "travel", "grocery", "other"]
    vendor: str | None = Field(default=None, max_length=120)
    amount: float | None = Field(default=None, ge=0, le=10_000_000)
    currency: str | None = Field(default=None, max_length=8)
    due_date: date | None = None          # due date, renewal date, or travel date
    reference: str | None = Field(default=None, max_length=80)
    payee_account: str | None = Field(default=None, max_length=80)  # account named IN the document
    groceries: list[str] = Field(default_factory=list, max_length=100)
    summary: str = Field(default="", max_length=300)
    suspicious: bool = False
    suspicion_reasons: list[str] = Field(default_factory=list)


class Extraction(BaseModel):
    items: list[Item] = Field(default_factory=list, max_length=20)
