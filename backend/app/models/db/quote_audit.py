"""Agent 报价单保存操作埋点 — 用于统计分析。"""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class QuoteAuditLog(Base):
    __tablename__ = "quote_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    session_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    quote_no: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(32))          # agent_save / agent_save_retry / click_preview ...
    status: Mapped[str] = mapped_column(String(16))          # success / failed / validated_invalid
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    payload_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # 快照（客户、SKU 计数、金额）
    error_msg: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
