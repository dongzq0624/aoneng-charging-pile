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


class QuoteUpdateRequest(BaseModel):
    """报价单部分更新（仅允许编辑客户名称、备注、产品 SKU 配置）。

    编辑 SKU config 时，后端会自动用确定性引擎重新计算 amount_detail + total_amount。
    不可编辑字段：quote_no / user_id / status（状态流转用专门接口）。
    """
    customer_name: Optional[str] = None
    remark: Optional[str] = None
    config: Optional[dict[str, Any]] = None
