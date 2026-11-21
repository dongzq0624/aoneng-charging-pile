"""Pydantic 请求/响应 schema 聚合导出。"""
from app.models.schemas.common import PageParams, PageResult, ApiResponse
from app.models.schemas.auth import LoginRequest, UserInfo, LoginData, TokenRefresh
from app.models.schemas.chat import (
    ChatSessionOut,
    ChatMessageOut,
    SendMessageRequest,
    FeedbackRequest,
)
from app.models.schemas.knowledge import (
    KnowledgeDocOut,
    KnowledgeChunkOut,
    DocCreateRequest,
)
from app.models.schemas.quote import QuoteOut, QuoteCreateRequest
from app.models.schemas.ticket import TicketOut, TicketCreateRequest
from app.models.schemas.system import PromptOut, PromptUpdateRequest, SystemConfigOut

__all__ = [
    "PageParams",
    "PageResult",
    "ApiResponse",
    "LoginRequest",
    "UserInfo",
    "LoginData",
    "TokenRefresh",
    "ChatSessionOut",
    "ChatMessageOut",
    "SendMessageRequest",
    "FeedbackRequest",
    "KnowledgeDocOut",
    "KnowledgeChunkOut",
    "DocCreateRequest",
    "QuoteOut",
    "QuoteCreateRequest",
    "TicketOut",
    "TicketCreateRequest",
    "PromptOut",
    "PromptUpdateRequest",
    "SystemConfigOut",
]
