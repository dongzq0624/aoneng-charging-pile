"""报价 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class QuoteOut(BaseModel):
    id: int
    quote_no: str
    customer_name: str
    config: dict[str, Any]
    amount_detail: dict[str, Any]
    total_amount: int
    status: str
    remark: str
    pdf_url: str
    created_at: datetime

    model_config = {"from_attributes": True}


class QuoteCreateRequest(BaseModel):
    customer_name: str = ""
    config: dict[str, Any] = {}
    remark: str = ""
