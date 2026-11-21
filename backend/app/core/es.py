"""Elasticsearch 客户端（BM25 关键词召回，可选）。"""
from __future__ import annotations

from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    from elasticsearch import AsyncElasticsearch  # type: ignore
    _HAS_ES = True
except Exception:  # pragma: no cover
    _HAS_ES = False

_client: Optional["AsyncElasticsearch"] = None


def get_es():
    """获取 ES 异步客户端（惰性）。"""
    global _client
    if not _HAS_ES:
        logger.warning("elasticsearch 未安装，BM25 检索不可用（仅骨架模式）")
        return None
    if _client is None:
        _client = AsyncElasticsearch(settings.ES_HOSTS)
    return _client
