"""关键词检索：优先 Elasticsearch BM25，不可用时降级到内存 BM25。

对外接口保持 bm25_search(query, top_k) -> list[dict] 不变，
让上游 pipeline 无感切换到更强的检索实现。

ES 索引由 ingest 链路在摄入/更新父块时同步写入，
详见 app.core.es.bulk_index_parent_chunks。
"""
from __future__ import annotations

import asyncio
import math
import re
from collections import Counter

from app.core.logging import get_logger

logger = get_logger(__name__)

# --------------------------------------------------------------------------- #
# 统一入口：ES 优先，降级内存 BM25
# --------------------------------------------------------------------------- #

async def bm25_search(
    query: str,
    top_k: int = 20,
    doc_ids: list[int] | None = None,
    must_tokens: list[str] | None = None,
) -> list[dict]:
    """关键词检索入口：ES → 内存 BM25 → 空结果。

    must_tokens: precision_query 的 hard_tokens —— ES MUST clause 强制命中；
    内存 fallback 路径做 ilike 过滤（必须至少命中一个 token 才算有效候选）。
    """
    query = (query or "").strip()
    if not query or top_k <= 0:
        return []

 # 1) 优先走 ES
    try:
        from app.core.es import bm25_search as _es_search, is_available

        if is_available():
            results = await _es_search(query, top_k=top_k, doc_ids=doc_ids, must_tokens=must_tokens)
            if results:
                return results
            logger.warning("ES BM25 无结果，降级到内存 BM25")
    except Exception as e:  # noqa: BLE001
        logger.warning("ES BM25 不可用，降级内存 BM25: {}", e)

 # 2) 降级：MySQL 取候选 + 内存 BM25 打分
    return await _memory_bm25_fallback(query, top_k, doc_ids=doc_ids, must_tokens=must_tokens)

# --------------------------------------------------------------------------- #
# 内存 BM25 降级路径（仅用于 ES 完全不可用时）
# --------------------------------------------------------------------------- #

_TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._/-]*|[\u4e00-\u9fff]+")
_CANDIDATE_LIMIT = 2000
_MAX_QUERY_TERMS = 48

def _tokens(text: str) -> list[str]:
    """Tokenize Latin identifiers as words and Chinese runs as overlapping bigrams."""
    output: list[str] = []
    for match in _TOKEN_RE.findall((text or "").lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", match):
            if len(match) == 1:
                output.append(match)
            else:
                output.extend(match[i : i + 2] for i in range(len(match) - 1))
        else:
            output.append(match)
    return output

async def _memory_bm25_fallback(
    query: str,
    top_k: int,
    doc_ids: list[int] | None = None,
    must_tokens: list[str] | None = None,
) -> list[dict]:
    from sqlalchemy import or_, select

    from app.core.database import AsyncSessionLocal
    from app.models.db.knowledge import KnowledgeChunk, KnowledgeDoc

    query_terms = _tokens(query)
    if not query_terms:
        return []

    unique_terms = list(dict.fromkeys(query_terms))[:_MAX_QUERY_TERMS]
    scoring_terms = query_terms[:_MAX_QUERY_TERMS]
    predicates = [
        column.ilike(
            f"%{term.replace('!', '!!').replace('%', '!%').replace('_', '!_')}%",
            escape="!",
        )
        for term in unique_terms
        for column in (KnowledgeChunk.content, KnowledgeChunk.section, KnowledgeDoc.name)
    ]

    # must_tokens 过滤：候选必须至少命中一个 hard_token
    must_tokens = [t for t in (must_tokens or []) if t and len(t.strip()) >= 3]
    if must_tokens:
        escaped_tokens = [
            t.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            for t in must_tokens
        ]
        must_predicates = [
            or_(
                KnowledgeChunk.content.ilike(f"%{et}%", escape="!"),
                KnowledgeChunk.section.ilike(f"%{et}%", escape="!"),
                KnowledgeDoc.name.ilike(f"%{et}%", escape="!"),
            )
            for et in escaped_tokens
        ]

    async with AsyncSessionLocal() as db:
        stmt = (
            select(KnowledgeChunk, KnowledgeDoc)
            .join(KnowledgeDoc, KnowledgeDoc.id == KnowledgeChunk.doc_id)
            .where(
                KnowledgeDoc.status == "ready",
                KnowledgeDoc.enabled.is_(True),
                or_(*predicates),
            )
        )
        # must_tokens 过滤：候选必须至少命中一个 hard_token
        if must_tokens:
            stmt = stmt.where(or_(*must_predicates))
        if doc_ids:
            stmt = stmt.where(KnowledgeDoc.id.in_(doc_ids))
        stmt = stmt.order_by(KnowledgeChunk.id).limit(_CANDIDATE_LIMIT)
        rows = (await db.execute(stmt)).all()

    return await asyncio.to_thread(_score_candidates, rows, scoring_terms, top_k)

def _score_candidates(rows, query_terms: list[str], top_k: int) -> list[dict]:
    if not rows:
        return []
    documents: list[tuple] = []
    document_frequency: Counter[str] = Counter()
    total_length = 0
    for chunk, doc in rows:
        tokens = _tokens(f"{chunk.content} {chunk.section} {doc.name}")
        documents.append((chunk, doc, tokens))
        document_frequency.update(set(tokens))
        total_length += len(tokens)

    average_length = total_length / max(1, len(documents))
    query_frequency = Counter(query_terms)
    scored: list[dict] = []
    for chunk, doc, tokens in documents:
        frequencies = Counter(tokens)
        length_norm = 1.5 * (1 - 0.75 + 0.75 * len(tokens) / max(1.0, average_length))
        score = 0.0
        for term, qtf in query_frequency.items():
            tf = frequencies.get(term, 0)
            if not tf:
                continue
            df = document_frequency[term]
            idf = math.log(1 + (len(documents) - df + 0.5) / (df + 0.5))
            score += qtf * idf * (tf * 2.5) / (tf + length_norm)
        if score <= 0:
            continue
        scored.append(
            {
                "id": chunk.parent_id,
                "parent_id": chunk.parent_id,
                "doc_id": doc.id,
                "doc": doc.name,
                "section": chunk.section,
                "page": chunk.page,
                "content": chunk.content,
                "score": score,
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]
