"""Milvus 连接与 collection 管理。

pymilvus 为可选依赖；未安装时模块可正常导入，调用时抛出明确提示。
"""
from __future__ import annotations

from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    from pymilvus import connections, utility, Collection, FieldSchema, CollectionSchema, DataType  # type: ignore
    _HAS_MILVUS = True
except Exception:  # pragma: no cover
    _HAS_MILVUS = False

_connected = False


def ensure_milvus() -> bool:
    """连接 Milvus（惰性）。返回是否可用。"""
    global _connected
    if not _HAS_MILVUS:
        logger.warning("pymilvus 未安装，向量检索不可用（仅骨架模式）")
        return False
    if not _connected:
        try:
            connections.connect(
                alias="default",
                host=settings.MILVUS_HOST,
                port=settings.MILVUS_PORT,
            )
            _connected = True
            logger.info("Milvus 已连接 {}:{}", settings.MILVUS_HOST, settings.MILVUS_PORT)
        except Exception as e:
            logger.warning("Milvus 连接失败: {}", e)
            return False
    return True


def get_collection():
    """获取/创建默认子块 collection（骨架占位，具体字段由 ingest 模块定义）。"""
    if not ensure_milvus():
        return None
    if utility.has_collection(settings.MILVUS_COLLECTION):
        return Collection(settings.MILVUS_COLLECTION)
    # TODO: 按 RAG 父子分块策略定义完整 schema（id / vector / parent_id / doc_id / content / metadata）
    fields = [
        FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
        FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=1024),
        FieldSchema(name="parent_id", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="doc_id", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
    ]
    schema = CollectionSchema(fields, description="充电桩知识子块")
    coll = Collection(settings.MILVUS_COLLECTION, schema)
    logger.info("Milvus collection 已创建: {}", settings.MILVUS_COLLECTION)
    return coll
