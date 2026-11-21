"""知识库文档 / 分块 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class KnowledgeDocOut(BaseModel):
    id: int
    name: str
    category: str
    file_type: str
    file_url: str
    status: str
    chunk_count: int
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeChunkOut(BaseModel):
    id: int
    doc_id: int
    parent_id: str
    content: str
    section: str
    page: int
    token_count: int

    model_config = {"from_attributes": True}


class DocCreateRequest(BaseModel):
    name: str
    category: str = "未分类"
    file_type: str = "pdf"
    file_url: str = ""
