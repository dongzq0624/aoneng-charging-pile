"""安装/增值服务价目表 ORM（biz_install_item）。"""
from __future__ import annotations

from sqlalchemy import BIGINT, DECIMAL, INTEGER, JSON, SmallInteger, VARCHAR, TEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class InstallItem(Base, TimestampMixin):
    __tablename__ = "biz_install_item"

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(VARCHAR(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(VARCHAR(128), nullable=False)
    category: Mapped[str] = mapped_column(VARCHAR(32), nullable=False, index=True)  # 基础安装/电缆/土建/网络/运维
    unit: Mapped[str] = mapped_column(VARCHAR(16), nullable=False, default="项")  # 项/米/个
    price: Mapped[float] = mapped_column(DECIMAL(10, 2), nullable=False, default=0)  # 元
    applicable_products: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=lambda: ["*"])  # ["*"] 或 ["SKU1","SKU2"]
    description: Mapped[str] = mapped_column(TEXT, nullable=False, default="")
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)  # 1启用/0停用
