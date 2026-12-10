"""充电桩产品目录 ORM 模型（biz_product + biz_product_spec）。"""
from __future__ import annotations

import re

from sqlalchemy import BIGINT, DECIMAL, INTEGER, SmallInteger, VARCHAR, TEXT, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.db.base import Base, TimestampMixin

class Product(Base, TimestampMixin):
    """充电桩产品主表（极简，规格参数独立到 biz_product_spec）。"""
    __tablename__ = "biz_product"

    # SQLite 仅对 INTEGER PRIMARY KEY 启用 rowid 自增；BIGINT 不会自增，
    # 会导致插入时 NOT NULL constraint failed: biz_product.id（dev/测试 SQLite 环境）。
    # MySQL 下 INTEGER 映射为 INT，对产品目录足够。
    id: Mapped[int] = mapped_column(INTEGER, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(VARCHAR(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(VARCHAR(128), nullable=False)
    category: Mapped[str] = mapped_column(VARCHAR(32), nullable=False, index=True)

 # 业务字段
    price: Mapped[float] = mapped_column(DECIMAL(10, 2), nullable=False, default=0)  # 元
    warranty_month: Mapped[int] = mapped_column(INTEGER, nullable=False, default=36)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, index=True)  # 1在售/0停产/2预售

 # 产品图片：相对路径（如 products/ac-h7k.png）或完整 URL，空则前端用占位图
    image: Mapped[str] = mapped_column(VARCHAR(255), nullable=False, default="")

    description: Mapped[str] = mapped_column(TEXT, nullable=False, default="")

 # 关联：规格参数一对多
    specs: Mapped[list["ProductSpec"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", lazy="selectin"
    )

class ProductSpec(Base, TimestampMixin):
    """充电桩规格参数表（3NF 拆分，按类别分组）。"""
    __tablename__ = "biz_product_spec"
    __table_args__ = (
        UniqueConstraint("product_id", "group_name", "label", name="uq_product_spec"),
        Index("ix_ps_product", "product_id"),
        Index("ix_ps_group", "group_name"),
    )

    id: Mapped[int] = mapped_column(INTEGER, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("biz_product.id", ondelete="CASCADE"), nullable=False)

 # 规格分组：电气系统 / 充电功能 / 安全认证 / 机械环境 / 线缆规格 / 其他
    group_name: Mapped[str] = mapped_column(VARCHAR(32), nullable=False)
    label: Mapped[str] = mapped_column(VARCHAR(64), nullable=False)
    value: Mapped[str] = mapped_column(VARCHAR(255), nullable=False, default="")
    sort_index: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)

    product: Mapped[Product] = relationship(back_populates="specs")


# ═══════════════════════════════════════════════════════════════════════
# 产品标准标识（国标 / 欧标 / 美标）— 全仓唯一权威提取函数
# ═══════════════════════════════════════════════════════════════════════
# 产品 API（app/api/v1/product.py）与智能助手匹配器（app/agent/services/sku_matcher.py）
# 必须共用此函数，避免标准判定逻辑漂移。
def extract_standard(specs: list, name: str = "") -> str:
    """提取产品执行的充电标准（国标 / 欧标 / 美标）。

    判定优先级：
      1. 显式维护的"充电标准"规格项（ProductSpec.label 含"充电标准"）→ 直接采用。
      2. 产品名称推断：含"美标"→美标；含"欧标"→欧标。
      3. 以上均未命中 → 默认"国标"（模糊需求兜底）。

    返回 canonical 值："国标" | "欧标" | "美标"。
    """
    for s in specs:
        if "充电标准" in (s.label or "") and s.value:
            return s.value
    if name:
        if "美标" in name:
            return "美标"
        if "欧标" in name:
            return "欧标"
    return "国标"
