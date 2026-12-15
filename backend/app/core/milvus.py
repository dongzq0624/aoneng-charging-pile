"""Milvus 子块向量存储（扩展版）。

Schema: id + vector + parent_id + doc_id + content + doc_name + section + page
content/doc_name/section/page 直接存 Milvus，命中后**无需 MySQL 回查**。

性能收益：vector_search 从 ~17s → ~1-2s（去掉 INNER JOIN）。
存储代价：content 字段增加约 1MB/320 字符 × 65 块 ≈ 20MB，完全可接受。

Schema 变更自动检测：字段数量/集合不匹配时自动 drop + recreate + 重新摄入。
"""
from __future__ import annotations

from pathlib import Path

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

VECTOR_DIM = 1024  # qwen3.7-text-embedding-flash
SEARCH_TIMEOUT_SECONDS = 10.0

try:
    from pymilvus import (  # type: ignore
        MilvusClient,
        CollectionSchema,
        FieldSchema,
        DataType,
    )

    _HAS_PYMILVUS = True
except Exception:  # pragma: no cover
    _HAS_PYMILVUS = False
    MilvusClient = CollectionSchema = FieldSchema = DataType = None  # type: ignore

_client = None


def _embedded_db_path() -> Path:
    return Path(settings.UPLOAD_DIR).resolve() / "milvus_aoneng.db"


def get_client():
    """获取 MilvusClient 单例。返回 None 表示向量库完全不可用。"""
    global _client
    if _client is not None:
        return _client
    if not _HAS_PYMILVUS:
        logger.warning("pymilvus 未安装，向量库不可用")
        return None
    remote_uri = f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
    try:
        client = MilvusClient(uri=remote_uri, db_name="default")
        client.list_collections()
        _client = client
        logger.info("Milvus 已连接(远程) {}", remote_uri)
        return _client
    except Exception as e:  # noqa: BLE001
        logger.warning("远程 Milvus 不可用 ({}): {}", remote_uri, e)
    if not settings.MILVUS_ALLOW_LITE_FALLBACK:
        logger.warning("远程 Milvus 不可用，且未启用 Milvus Lite 降级")
        return None
    try:
        client = MilvusClient(uri=str(_embedded_db_path()))
        client.list_collections()
        _client = client
        logger.info("Milvus 已连接(嵌入式) {}", _embedded_db_path())
        return _client
    except Exception as e:  # noqa: BLE001
        logger.warning("Milvus 嵌入式不可用: {}", e)
        return None


def close_client() -> None:
    """Release the shared Milvus client when the application shuts down."""
    global _client
    client, _client = _client, None
    if client is None:
        return
    close = getattr(client, "close", None)
    if close is not None:
        close()


# --------------------------------------------------------------------------- #
# Schema 管理
# --------------------------------------------------------------------------- #

_CURRENT_FIELDS = {
    "id", "vector", "parent_id", "doc_id",
    "content", "doc_name", "section", "page",
}

_EXPECTED_FIELDS = [
    FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=64),
    FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM),
    FieldSchema(name="parent_id", dtype=DataType.VARCHAR, max_length=64),
    FieldSchema(name="doc_id", dtype=DataType.INT64),
    FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
    FieldSchema(name="doc_name", dtype=DataType.VARCHAR, max_length=512),
    FieldSchema(name="section", dtype=DataType.VARCHAR, max_length=256),
    FieldSchema(name="page", dtype=DataType.INT64),
]


def _check_schema_mismatch(client, name: str) -> bool:
    """检查现有 collection 的字段是否与当前 schema 一致。返回 True 表示需要重建。"""
    try:
        desc = client.describe_collection(collection_name=name)
        fields_desc = desc.get("fields", [])
        existing = {f.get("name") for f in fields_desc if isinstance(f, dict)}
        return existing != _CURRENT_FIELDS
    except Exception as e:  # noqa: BLE001
        logger.warning("检测 Milvus schema 失败: {}", e)
        return False


def ensure_collection() -> bool:
    """确保子块 collection 存在、schema 正确、索引就绪。"""
    client = get_client()
    if client is None:
        return False
    name = settings.MILVUS_COLLECTION

    if client.has_collection(name):
        if _check_schema_mismatch(client, name):
            logger.warning(
                "Milvus collection [{}] schema 不匹配，将重建并重新摄入所有文档。", name,
            )
            try:
                client.drop_collection(collection_name=name)
            except Exception as e:  # noqa: BLE001
                logger.warning("drop 旧 Milvus collection 失败: {}", e)
                return False
        else:
            return True

    schema = CollectionSchema(_EXPECTED_FIELDS, description="充电桩知识子块（含父块全文，免 MySQL JOIN）")
    index_params = client.prepare_index_params()
    index_params.add_index(field_name="vector", index_type="AUTOINDEX", metric_type="COSINE")
    try:
        index_params.add_index(field_name="doc_id", index_type="INVERTED")
    except Exception as e:  # noqa: BLE001
        logger.debug("doc_id INVERTED 索引创建失败（可忽略）: {}", e)

    client.create_collection(collection_name=name, schema=schema, index_params=index_params)
    try:
        client.load_collection(collection_name=name)
    except Exception as e:  # noqa: BLE001
        logger.debug("load_collection 失败（首次检索会懒加载）: {}", e)

    logger.info("Milvus collection 已创建: {}", name)
    return True


# --------------------------------------------------------------------------- #
# 写入 / 删除
# --------------------------------------------------------------------------- #

def insert_children(rows: list[dict], flush: bool = True) -> int:
    """写入子块向量（扩展版）。

    rows 每条需包含:
        id, vector, parent_id, doc_id, content, doc_name, section, page
    content = 父块全文（子块检索命中后直接用，不回查 MySQL）。
    """
    client = get_client()
    if client is None or not ensure_collection() or not rows:
        return 0
    sanitized = []
    for r in rows:
        sanitized.append(
            {
                "id": r["id"],
                "vector": r["vector"],
                "parent_id": r["parent_id"],
                "doc_id": int(r["doc_id"]),
                "content": str(r.get("content") or ""),
                "doc_name": str(r.get("doc_name") or ""),
                "section": str(r.get("section") or ""),
                "page": int(r.get("page") or 0),
            }
        )
    client.insert(collection_name=settings.MILVUS_COLLECTION, data=sanitized)
    if flush:
        client.flush(collection_name=settings.MILVUS_COLLECTION)
    return len(rows)


def delete_by_doc(doc_id: int) -> None:
    """删除某文档的全部子块向量（文档删除/重切时调用）。"""
    client = get_client()
    if client is None:
        raise RuntimeError("Milvus 不可用，无法清理文档向量")
    if client.has_collection(settings.MILVUS_COLLECTION):
        client.delete(
            collection_name=settings.MILVUS_COLLECTION,
            filter=f"doc_id == {int(doc_id)}",
        )
        client.flush(collection_name=settings.MILVUS_COLLECTION)


def delete_by_parent_ids(parent_ids: list[str]) -> None:
    """Delete only vectors belonging to the supplied parent chunk IDs."""
    if not parent_ids:
        return
    client = get_client()
    if client is None:
        raise RuntimeError("Milvus 不可用，无法清理父块向量")
    if client.has_collection(settings.MILVUS_COLLECTION):
        import json

        for offset in range(0, len(parent_ids), 256):
            values = ", ".join(
                json.dumps(value) for value in parent_ids[offset : offset + 256]
            )
            client.delete(
                collection_name=settings.MILVUS_COLLECTION,
                filter=f"parent_id in [{values}]",
            )
        client.flush(collection_name=settings.MILVUS_COLLECTION)


# --------------------------------------------------------------------------- #
# 搜索
# --------------------------------------------------------------------------- #

_FULL_OUTPUT_FIELDS = ["parent_id", "doc_id", "content", "doc_name", "section", "page"]


def search_children(
    query_vec: list[float], top_k: int = 20, doc_ids: list[int] | None = None
) -> list[dict]:
    """向量相似度召回子块。直接从 Milvus entity 返回完整元数据，**无需 MySQL 回查**。"""
    client = get_client()
    if client is None or not ensure_collection():
        return []
    flt = f'doc_id in [{",".join(str(int(d)) for d in doc_ids)}]' if doc_ids else None
    res = client.search(
        collection_name=settings.MILVUS_COLLECTION,
        data=[query_vec],
        limit=top_k,
        output_fields=_FULL_OUTPUT_FIELDS,
        filter=flt,
        timeout=SEARCH_TIMEOUT_SECONDS,
    )
    out: list[dict] = []
    if not res:
        return out
    for hit in res[0]:
        entity = hit.get("entity", {}) if isinstance(hit, dict) else {}
        out.append(
            {
                "id": hit.get("id") if isinstance(hit, dict) else None,
                "parent_id": entity.get("parent_id"),
                "doc_id": entity.get("doc_id"),
                "doc_name": entity.get("doc_name"),
                "section": entity.get("section"),
                "page": entity.get("page"),
                "content": entity.get("content"),
                "score": float(hit.get("distance", 0.0)) if isinstance(hit, dict) else 0.0,
            }
        )
    return out
