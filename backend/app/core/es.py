"""Elasticsearch BM25 关键词检索封装。

用于替换 MySQL ILIKE + 内存 BM25，提供毫秒级中文分词检索。
摄入时同步写 ES parent_chunk 索引（文档级），检索返回与向量路对齐的结构。
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_INDEX_NAME = "aoneng_parent_chunks"
_SEARCH_TIMEOUT_SECONDS = 5.0

# ik 分词插件可用性缓存：None=未探测, True=可用, False=不可用
_IK_AVAILABLE: bool | None = None

async def _probe_ik_analyzer(client) -> bool:
    """探测 ik_smart analyzer 是否可用（ES 启动时装了 ik 插件）。"""
    global _IK_AVAILABLE
    if _IK_AVAILABLE is not None:
        return _IK_AVAILABLE
    try:
        resp = await client.indices.analyze(
            analyzer="ik_smart", text="测试中文分词"
        )
        tokens = resp.get("tokens") or []
        _IK_AVAILABLE = len(tokens) > 0
    except Exception:
        _IK_AVAILABLE = False
    logger.info("ik_smart 分词探测结果: {}", "可用" if _IK_AVAILABLE else "不可用，降级 standard")
    return _IK_AVAILABLE

try:
    from elasticsearch import AsyncElasticsearch  # type: ignore
    _HAS_ES = True
except Exception:  # pragma: no cover
    _HAS_ES = False
    AsyncElasticsearch = None  # type: ignore

_client: AsyncElasticsearch | None = None
_client_lock = threading.Lock()

def get_client() -> AsyncElasticsearch | None:
    """获取 ES 异步客户端单例。"""
    global _client
    if _client is not None:
        return _client
    if not _HAS_ES:
        logger.debug("elasticsearch 客户端未安装")
        return None
    with _client_lock:
        if _client is not None:
            return _client
        try:
            _client = AsyncElasticsearch(
                settings.ES_HOSTS,
                request_timeout=_SEARCH_TIMEOUT_SECONDS,
                retry_on_timeout=True,
                max_retries=1,
                maxsize=30,
            )
            logger.info("ES 客户端已初始化 hosts={}", settings.ES_HOSTS)
        except Exception as e:  # noqa: BLE001
            logger.warning("ES 客户端初始化失败: {}", e)
            _client = None
    return _client

async def close_client() -> None:
    """应用关闭时释放连接池。"""
    global _client
    client, _client = _client, None
    if client is not None:
        try:
            await client.close()
        except Exception as e:  # noqa: BLE001
            logger.debug("关闭 ES 客户端失败: {}", e)

# --------------------------------------------------------------------------- #
# 索引管理
# --------------------------------------------------------------------------- #

async def ensure_index() -> bool:
    """确保 parent_chunk BM25 索引存在（ik_smart 中文分词，未装则降级 standard）。"""
    client = get_client()
    if client is None:
        return False
    try:
        exists = await client.indices.exists(index=_INDEX_NAME)
        if exists:
            return True
 # 探测 ik 分词
        ik_ok = await _probe_ik_analyzer(client)
        analyzer = "ik_smart" if ik_ok else "standard"
        mapping = {
            "mappings": {
                "properties": {
                    "parent_id": {"type": "keyword"},
                    "doc_id": {"type": "integer"},
                    "doc_name": {
                        "type": "text",
                        "analyzer": analyzer,
                        "fields": {"keyword": {"type": "keyword"}},
                    },
                    "section": {
                        "type": "text",
                        "analyzer": analyzer,
                        "fields": {"keyword": {"type": "keyword"}},
                    },
                    "page": {"type": "integer"},
                    "content": {
                        "type": "text",
                        "analyzer": analyzer,
                        "search_analyzer": analyzer,
                    },
                    "enabled": {"type": "boolean"},
                    "status": {"type": "keyword"},
                }
            },
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
            },
        }
        await client.indices.create(index=_INDEX_NAME, body=mapping)
        logger.info("ES 索引已创建: {}, analyzer={}", _INDEX_NAME, analyzer)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning("ES 索引创建失败: {}", e)
        return False

# --------------------------------------------------------------------------- #
# 文档写入 / 更新 / 删除
# --------------------------------------------------------------------------- #

async def bulk_index_parent_chunks(chunks: list[dict]) -> int:
    """批量写入/更新父块到 ES 索引。

    chunks 字段：parent_id / doc_id / doc / section / page / content / enabled / status
    """
    client = get_client()
    if client is None or not chunks:
        return 0
    try:
        await ensure_index()
        actions: list[dict] = []
        for c in chunks:
            parent_id = str(c.get("parent_id") or "")
            if not parent_id:
                continue
            actions.append({"index": {"_id": parent_id, "_index": _INDEX_NAME}})
            actions.append(
                {
                    "parent_id": parent_id,
                    "doc_id": int(c.get("doc_id") or 0),
                    "doc_name": str(c.get("doc") or ""),
                    "section": str(c.get("section") or ""),
                    "page": int(c.get("page") or 0),
                    "content": str(c.get("content") or ""),
                    "enabled": bool(c.get("enabled", True)),
                    "status": str(c.get("status") or "ready"),
                }
            )
        if not actions:
            return 0
        result = await client.bulk(operations=actions, refresh=False)
        if result.get("errors"):
            logger.warning("ES bulk 写入存在错误: {}", result.get("errors"))
 # 非阻塞 refresh，让后续搜索很快可见
        try:
            await asyncio.create_task(client.indices.refresh(index=_INDEX_NAME))
        except Exception:  # noqa: BLE001
            pass
        return len(chunks)
    except Exception as e:  # noqa: BLE001
        logger.warning("ES bulk 写入失败: {}", e)
        return 0

async def delete_by_doc(doc_id: int) -> int:
    """按 doc_id 删除 ES 中的全部父块。"""
    client = get_client()
    if client is None:
        return 0
    try:
        await ensure_index()
        result = await client.delete_by_query(
            index=_INDEX_NAME,
            query={"term": {"doc_id": int(doc_id)}},
            refresh=True,
        )
        return int(result.get("deleted") or 0)
    except Exception as e:  # noqa: BLE001
        logger.warning("ES delete_by_doc 失败 doc_id={}: {}", doc_id, e)
        return 0

async def delete_by_parent_ids(parent_ids: list[str]) -> int:
    """按 parent_id 列表删除 ES 中的父块。"""
    if not parent_ids:
        return 0
    client = get_client()
    if client is None:
        return 0
    try:
        await ensure_index()
        result = await client.delete_by_query(
            index=_INDEX_NAME,
            query={"ids": {"values": [str(pid) for pid in parent_ids]}},
            refresh=True,
        )
        return int(result.get("deleted") or 0)
    except Exception as e:  # noqa: BLE001
        logger.warning("ES delete_by_parent_ids 失败: {}", e)
        return 0

# --------------------------------------------------------------------------- #
# BM25 搜索
# --------------------------------------------------------------------------- #

async def bm25_search(
    query: str,
    top_k: int = 20,
    doc_ids: list[int] | None = None,
    must_tokens: list[str] | None = None,
) -> list[dict]:
    """ES BM25 关键词检索，返回结构对齐向量路：

    [{
        "id": parent_id, "parent_id", "doc_id", "doc", "section",
        "page", "content", "score"
    }]

    must_tokens: precision_query 的 hard_tokens，ES MUST clause 强制命中。
    例如 ANDCE1-240-LC / 240kW / GB/T 27930 —— 必须至少命中一个 hard_token 才算有效候选。
    """
    client = get_client()
    if client is None:
        return []
    query = (query or "").strip()
    if not query or top_k <= 0:
        return []
    try:
        await ensure_index()
        ik_ok = await _probe_ik_analyzer(client)
        analyzer = "ik_smart" if ik_ok else "standard"
        must_clauses: list[dict] = [
            {"term": {"enabled": True}},
            {"term": {"status": "ready"}},
        ]
        if doc_ids:
            must_clauses.append({"terms": {"doc_id": [int(d) for d in doc_ids]}})
        # precision_query hard_tokens: 强制命中，boost=10 拉高精确匹配分数
        if must_tokens:
            for tok in must_tokens:
                tok = (tok or "").strip()
                if not tok or len(tok) < 3:
                    continue
                must_clauses.append({
                    "bool": {
                        "should": [
                            {"match_phrase": {"content": {"query": tok, "boost": 10.0}}},
                            {"match_phrase": {"doc_name": {"query": tok, "boost": 10.0}}},
                            {"match_phrase": {"section": {"query": tok, "boost": 6.0}}},
                        ],
                        "minimum_should_match": 1,
                    }
                })

        body: dict[str, Any] = {
            "size": top_k,
            "_source": ["parent_id", "doc_id", "doc_name", "section", "page", "content"],
            "query": {
                "bool": {
                    "must": must_clauses,
                    "should": [
                        {
                            "multi_match": {
                                "query": query,
                                "fields": [
                                    "content^3",
                                    "section^2",
                                    "doc_name^1.5",
                                ],
                                "type": "best_fields",
                                "analyzer": analyzer,
                                "fuzziness": "AUTO",
                            }
                        },
                        {
                            "multi_match": {
                                "query": query,
                                "fields": ["content", "section", "doc_name"],
                                "type": "phrase",
                                "boost": 4.0,
                            }
                        },
                    ],
                    "minimum_should_match": 1,
                }
            },
        }
        resp = await client.search(index=_INDEX_NAME, body=body)
        hits = resp.get("hits", {}).get("hits", [])
        results: list[dict] = []
        for hit in hits:
            src = hit.get("_source", {})
            results.append(
                {
                    "id": src.get("parent_id"),
                    "parent_id": src.get("parent_id"),
                    "doc_id": src.get("doc_id"),
                    "doc": src.get("doc_name"),
                    "section": src.get("section"),
                    "page": src.get("page", 0),
                    "content": src.get("content"),
                    "score": float(hit.get("_score") or 0.0),
                }
            )
        return results
    except Exception as e:  # noqa: BLE001
        logger.warning("ES BM25 搜索失败: {}", e)
        return []

def is_available() -> bool:
    """快速判断 ES 客户端是否可用（已初始化且 elasticsearch 包已安装）。"""
    return get_client() is not None
