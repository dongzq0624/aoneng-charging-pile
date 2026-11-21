"""工单 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class TicketOut(BaseModel):
    id: int
    ticket_no: str
    type: str
    title: str
    description: str
    status: str
    priority: str
    contact: str
    extra: Optional[dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TicketCreateRequest(BaseModel):
    type: str = Field("after_sales", pattern="^(install|after_sales|complaint)$")
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")
    contact: str = ""
    extra: Optional[dict[str, Any]] = None
