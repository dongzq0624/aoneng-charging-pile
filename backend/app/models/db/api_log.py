"""API 请求审计日志。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base


def _naive_now() -> datetime:
    """东八区 naive datetime（MySQL DATETIME 专用）。"""
    return datetime.now()


class ApiLog(Base):
    __tablename__ = "sys_api_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, default="匿名用户", index=True)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    # Python 端 naive default，避免 SQLAlchemy 把 aware 转 UTC，避免 MySQL func.now() 受会话时区影响
    request_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_naive_now, index=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    result: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(String(32), nullable=False, default="请求")
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
