"""系统全局配置 ORM（M9 2026-12-15）。

key-value 形式，单条 JSON 存所有可编辑配置项。启动时读一次覆盖 Pydantic settings，
保存时写 DB + setattr 双写，保证重启不丢失。

仅 sys_rag_config 一张表（预留扩展其他配置组的能力）。
"""
from __future__ import annotations

from sqlalchemy import Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class SystemConfig(Base, TimestampMixin):
    __tablename__ = "sys_system_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 配置组名，当前仅 rag
    group: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    # JSON 载荷：{"DEEPSEEK_CHAT_MODEL": "xxx", "RERANK_TOP_K": 5, ...}
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    description: Mapped[str] = mapped_column(String(256), nullable=False, default="")
