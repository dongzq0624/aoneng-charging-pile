"""工单 schema — 创建 / 更新 / 状态流转 / 列表查询 / 详情。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional, Literal

from pydantic import BaseModel, Field

# ===== 枚举常量 =====
TICKET_TYPES = {"install", "after_sales", "complaint"}
TICKET_PRIORITIES = {"low", "normal", "high", "urgent"}
TICKET_STATUSES = {"pending", "processing", "resolved", "closed"}
STATUS_TRANSITIONS: dict[str, set[str]] = {
 # 当前状态 → 可流转到的目标状态
    "pending": {"processing", "closed"},
    "processing": {"resolved", "pending"},
    "resolved": {"processing", "closed", "pending"},  # resolved 可重开
    "closed": {"processing", "pending"},                # closed 可重开
}

# ===== 请求 =====

class TicketCreateRequest(BaseModel):
    type: Literal["install", "after_sales", "complaint"] = "after_sales"
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    contact: str = Field(default="", max_length=128)
    location: str = Field(default="", max_length=255)
    device_info: str = Field(default="", max_length=255)
    handler_id: Optional[int] = Field(None, description="处理人 user_id")
    extra: Optional[dict[str, Any]] = None

class TicketUpdateRequest(BaseModel):
    """编辑工单 — 只能改业务字段，状态流转走专门接口。"""
    title: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = Field(None, max_length=5000)
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    contact: str | None = Field(None, max_length=128)
    location: str | None = Field(None, max_length=255)
    device_info: str | None = Field(None, max_length=255)
    handler_id: int | None = Field(None, description="处理人 user_id，可设 null 取消分配")

class TicketAssignRequest(BaseModel):
    """转派 / 分配处理人。"""
    handler_id: int | None = Field(None, description="处理人 user_id，null 表示取消分配")
    note: str = Field(default="", max_length=500)

class TicketStatusRequest(BaseModel):
    """状态流转（接单 / 解决 / 关闭 / 重开）。"""
    target_status: Literal["processing", "resolved", "closed", "pending"]
    note: str = Field(default="", max_length=500)

class TicketCommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    kind: Literal["reply", "note"] = "reply"

class TicketListQuery(BaseModel):
    """列表筛选参数 — 纯查询参数，不做复杂校验。"""
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)
    status: str | None = None
    type: str | None = None
    priority: str | None = None
    handler_id: int | None = None
    keyword: str | None = None  # 搜索 ticket_no / title / description

# ===== 响应 =====

class TicketHandlerOut(BaseModel):
    id: int
    name: str
    role: str

    model_config = {"from_attributes": True}

class TicketCommentOut(BaseModel):
    id: int
    content: str
    kind: str
    user: TicketHandlerOut | None = None
    created_at: datetime

    model_config = {"from_attributes": True}

class TicketAttachmentOut(BaseModel):
    id: int
    filename: str
    content_type: str
    size_bytes: int
    url: str  # 下载 URL
    uploader: TicketHandlerOut | None = None
    created_at: datetime

    model_config = {"from_attributes": True}

class TicketLogOut(BaseModel):
    id: int
    action: str
    detail: dict[str, Any] | None = None
    note: str
    operator: TicketHandlerOut | None = None
    created_at: datetime

    model_config = {"from_attributes": True}

class TicketOut(BaseModel):
    """列表项 — 精简字段。"""
    id: int
    ticket_no: str
    type: str
    type_label: str
    title: str
    status: str
    status_label: str
    priority: str
    handler: TicketHandlerOut | None = None
    contact: str | None = None
    location: str | None = None
    device_info: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

class TicketDetailOut(TicketOut):
    """详情 — 完整字段 + 关联列表。"""
    description: str | None = None
    closed_by_id: int | None = None
    extra: dict[str, Any] | None = None
    comments: list[TicketCommentOut] = []
    attachments: list[TicketAttachmentOut] = []
    logs: list[TicketLogOut] = []

class TicketListResponse(BaseModel):
    total: int
    items: list[TicketOut]
    page: int
    size: int

class TicketStatsOut(BaseModel):
    pending: int = 0
    processing: int = 0
    resolved: int = 0
    closed: int = 0
    total: int = 0
    mine_pending: int = 0
    mine_processing: int = 0
    mine_resolved: int = 0
