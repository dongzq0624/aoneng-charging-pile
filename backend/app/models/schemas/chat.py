"""会话 / 消息 schema。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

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
    artifacts: Optional[list[Any]] = None   # Agent 结构化产物（报价单卡片等）
    feedback: Optional[dict] = None
    created_at: datetime

    model_config = {"from_attributes": True}

class SendMessageRequest(BaseModel):
    session_id: Optional[int] = None
    content: str = Field(..., min_length=1, max_length=8000)
 # 是否启用流式（SSE）
    stream: bool = True
 # 可选显式指定意图（前端点"智能助手"下拉时传）；不传/空 时走 fast_intent + LLM 自动识别
    mode: Optional[Literal[
        "quote", "install", "variant_plans", "install_then_quote", "knowledge_qa",
    ]] = None

class CreateChatSessionRequest(BaseModel):
    title: str = Field(default="新会话", min_length=1, max_length=255)

class FeedbackRequest(BaseModel):
    message_id: int
    rating: str = Field(..., pattern="^(up|down)$")
    comment: Optional[str] = None
