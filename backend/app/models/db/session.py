"""会话与消息 ORM 模型。"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin

class ChatSession(Base, TimestampMixin):
    __tablename__ = "chat_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="新会话")
 # 状态: active / closed
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    assigned_agent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_message"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("chat_session.id"), index=True)
 # 角色: user / assistant / system
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
 # 引用来源 / Agent 执行链路 / Agent 结构化产物 / 反馈等扩展字段
    citations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    agent_trace: Mapped[list | None] = mapped_column(JSON, nullable=True)
    artifacts: Mapped[list | None] = mapped_column(JSON, nullable=True)   # Agent 结构化产物（报价单卡片等）
    feedback: Mapped[dict | None] = mapped_column(JSON, nullable=True)
