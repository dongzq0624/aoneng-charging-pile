"""知识库文档 / 父块 / 子块元数据 ORM 模型。

父块文本单一存储于 MySQL（方案 9.2），子块向量存 Milvus，子块元数据存本表便于溯源。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db.base import Base, TimestampMixin


class KnowledgeCategory(Base, TimestampMixin):
    """知识库目录（支持父子树结构 + 目录级权限隔离）。"""

    __tablename__ = "kb_category"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#13c2c2")
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class KnowledgeDoc(Base, TimestampMixin):
    __tablename__ = "kb_doc"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="未分类")
    file_type: Mapped[str] = mapped_column(String(32), nullable=False, default="pdf")
    file_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    # 状态: pending / processing / ready / failed
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class KnowledgeChunk(Base, TimestampMixin):
    """父块（上下文块）文本单一存储。子块元数据以 parent_id 关联。"""

    __tablename__ = "kb_chunk"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(Integer, ForeignKey("kb_doc.id"), index=True)
    parent_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    section: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    page: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)


class KnowledgeIngestJob(Base, TimestampMixin):
    """持久化文档索引任务，服务重启后可继续执行。"""

    __tablename__ = "kb_ingest_job"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("kb_doc.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class KnowledgeCleanupJob(Base, TimestampMixin):
    """Durable compensation for vectors/files removed outside the MySQL transaction."""

    __tablename__ = "kb_cleanup_job"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    file_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    delete_file: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
