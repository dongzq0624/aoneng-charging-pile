"""报价单 ORM 模型。报价金额由确定性引擎计算，LLM 仅生成文案（方案 6.5）。"""
from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class Quote(Base, TimestampMixin):
    __tablename__ = "biz_quote"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quote_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("sys_user.id"), index=True)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    # 结构化配置（产品 SKU / 数量 / 安装项 / 优惠）
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # 金额明细（由确定性引擎计算）
    amount_detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    total_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 单位：分
    # 状态: draft / pending_confirm / confirmed / expired
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    remark: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pdf_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
