"""首页大屏统计快照 ORM 模型。

图表类历史数据（近 7 日趋势、意图分布、RAG 命中率、工单状态分布）以
key-value JSON 快照存储，避免每次请求做重聚合；实时指标（今日会话数等）
由 dashboard 接口即时聚合。
"""
from __future__ import annotations

from sqlalchemy import JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class DashboardStat(Base, TimestampMixin):
    __tablename__ = "sys_dashboard_stat"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stat_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    stat_value: Mapped[dict | list] = mapped_column(JSON, nullable=False, default=dict)
    remark: Mapped[str] = mapped_column(String(255), nullable=False, default="")
