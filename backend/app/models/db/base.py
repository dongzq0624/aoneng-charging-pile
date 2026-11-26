"""ORM 模型公共基类与混入。

时间戳统一用 **Python 端 naive datetime**，**不使用 server_default=func.now()**！

关键约束：
  - MySQL DATETIME 存本地时间，**不做时区转换**
  - SQLAlchemy 往 DATETIME 传 **aware datetime** 会自动转 UTC → 差 8 小时！
  - 所以 ORM default 必须传 naive datetime（= Python 进程本地时间 = 东八区）
  - 同时禁止 server_default=func.now()（MySQL NOW() 受会话时区影响）
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _naive_now() -> datetime:
    """东八区 naive datetime（MySQL DATETIME 专用，不能传 aware）。"""
    return datetime.now()  # Windows 本地时区=东八区，返回 naive


class TimestampMixin:
    """通用时间戳列（Python 端 naive default，不受 MySQL/SQLAlchemy 时区干扰）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_naive_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_naive_now, onupdate=_naive_now, nullable=False
    )


__all__ = ["Base", "TimestampMixin"]
