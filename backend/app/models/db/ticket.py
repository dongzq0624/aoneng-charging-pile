"""工单 ORM 模型。创建工单为写操作，需人审确认（方案 6.2）。"""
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
    handler_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contact: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)
