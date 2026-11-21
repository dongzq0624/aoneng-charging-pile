"""会话 / 消息 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ChatSessionOut(BaseModel):
    id: int
    title: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    citations: Optional[list[Any]] = None
    agent_trace: Optional[list[Any]] = None
    feedback: Optional[dict] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SendMessageRequest(BaseModel):
    session_id: Optional[int] = None
    content: str = Field(..., min_length=1)
    # 是否启用流式（SSE）
    stream: bool = True


class FeedbackRequest(BaseModel):
    message_id: int
    rating: str = Field(..., pattern="^(up|down)$")
    comment: Optional[str] = None
