"""工单 ORM 模型 + 关联表（评论 / 附件 / 操作日志）。

状态机：pending → processing → resolved → closed
        （任何状态都可 reopened → processing 或 resolved → pending）
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin

class Ticket(Base, TimestampMixin):
    __tablename__ = "biz_ticket"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
 # 类型: install / after_sales / complaint
    type: Mapped[str] = mapped_column(String(32), nullable=False, default="after_sales")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id"), index=True)
 # 状态: pending / processing / resolved / closed
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="normal", nullable=False)
    handler_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sys_user.id"), nullable=True)
    contact: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    device_info: Mapped[str] = mapped_column(String(255), nullable=False, default="")
 # closed_by / closed_at 用于审计谁关闭了工单
    closed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class TicketComment(Base, TimestampMixin):
    """工单评论 / 回复（处理人和发起人都能发）。"""
    __tablename__ = "biz_ticket_comment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(Integer, ForeignKey("biz_ticket.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id"), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
 # kind: note（内部备注，仅内部可见）/ reply（对外回复）
    kind: Mapped[str] = mapped_column(String(16), default="reply", nullable=False)

class TicketAttachment(Base, TimestampMixin):
    """工单附件（工单级 + 评论级都可挂）。"""
    __tablename__ = "biz_ticket_attachment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(Integer, ForeignKey("biz_ticket.id"), index=True, nullable=False)
    comment_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("biz_ticket_comment.id"), nullable=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)  # MinIO key 或本地路径

class TicketLog(Base, TimestampMixin):
    """操作日志（自动记录每次状态变更 / 转派 / 关闭等）。"""
    __tablename__ = "biz_ticket_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(Integer, ForeignKey("biz_ticket.id"), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("sys_user.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
