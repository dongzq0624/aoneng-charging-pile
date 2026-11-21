"""系统设置 / 提示词 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class PromptOut(BaseModel):
    id: int
    key: str
    version: int
    name: str
    content: str
    gray_percent: int
    is_active: bool
    description: str
    variables: Optional[list] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class PromptUpdateRequest(BaseModel):
    name: Optional[str] = None
    content: Optional[str] = None
    description: Optional[str] = None
    gray_percent: Optional[int] = Field(None, ge=0, le=100)
    is_active: Optional[bool] = None


class SystemConfigOut(BaseModel):
    """前端系统设置页展示的配置项（非敏感）。"""
    app_name: str
    app_env: str
    llm_model: str
    embedding_model: str
    reranker_model: str
    rate_limit_per_minute: int
