"""提示词版本 ORM 模型（版本化 / 灰度 / 回滚 / A/B，方案 8.2）。"""
from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class Prompt(Base, TimestampMixin):
    __tablename__ = "sys_prompt"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 灰度比例 0~100，0=未启用，100=全量
    gray_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    variables: Mapped[list | None] = mapped_column(JSON, nullable=True)
