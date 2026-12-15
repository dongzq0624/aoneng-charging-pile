"""端到端检索编排（方案 A+B：QueryPlanner + 自适应早停）。

主流程：
  query → QueryPlanner（结构化检索计划）
       → [可选] Semantic Cache 命中 → 直接返回
       → 单路 Milvus + BM25（precision query 加 BM25 MUST clause）
       → 自适应早停：召回质量差才触发 rewrite 第二波
       → 自适应去冗余（parent 聚类 + cosine 阈值）
       → 动态 RRF 融合（按 query_type 调权重）
       → Cross-encoder 预筛选（PRE_RERANK_TOP_K）
       → Cross-encoder 精排（early_stop 分批早停）
       → Cross-encoder 门控（top1 < MIN_TOP1_SCORE + hard_tokens 旁路豁免）
       → MySQL 父块回查
       → [可选] Semantic Cache 写入
       → 返回 reranked

与旧版的核心差异：
  - 旧：3 variants × 2 路 = 6 个并行请求 → 高度冗余
  - 新：1 variants × 2 路 = 2 个并行请求 → 只在召回质量差时才扩（~30% query）
  - 旧：Cross-encoder 门控 binary 判定，精确型号 chunk 可能被误杀
  - 新：门控带 hard_tokens 旁路，精确命中的 chunk 不被卡
"""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict

from app.core.logging import get_logger

logger = get_logger(__name__)

# LangSmith trace 装饰器（可选导入，不可用时降级为空装饰器）
try:
    from langsmith import traceable as _traceable
except Exception:  # noqa: BLE001
    def _traceable(*a, **kw):
        def deco(fn):
            return fn
        return deco

async def _timed_stage(name: str, operation):
    started_at = time.perf_counter()
    try:
        result = await operation()
    except Exception as exc:
        logger.warning(
            "RAG stage failed stage={} elapsed_ms={} error_type={}",
            name,
            round((time.perf_counter() - started_at) * 1000, 2),
            type(exc).__name__,
        )
        raise
    logger.info("RAG stage complete stage={} elapsed_ms={}", name, round((time.perf_counter() - started_at) * 1000, 2))
    return result

# ============================================================================
# 辅助：自适应早停判断（召回质量门控）
# ============================================================================

async def _should_expand_recall(milvus_hits: list[dict], bm25_hits: list[dict]) -> bool:
    """判断当前召回质量是否够，不够再花 LLM rewrite 的钱。

    Returns:
        False → 够了，直接进 RRF（省 rewrite 延迟 + LLM 调用）
        True  → 触发 rewrite 第二波扩召回
    """
    from app.core.config import settings

    if not milvus_hits or not bm25_hits:
        return True  # 完全没命中，必须扩

    milvus_top5 = [h.get("score", 0.0) for h in milvus_hits[:5]]
    bm25_top5 = [h.get("score", 0.0) for h in bm25_hits[:5]]

    milvus_good = sum(
        1 for m in milvus_top5 if m >= settings.RECALL_EXPAND_MILVUS_GOOD_SCORE
    )
    bm25_good = sum(
        1 for b in bm25_top5 if b >= settings.RECALL_EXPAND_BM25_GOOD_SCORE
    )

    milvus_ok = milvus_good >= settings.RECALL_EXPAND_TRIGGER_MILVUS_TOP5_GOOD
    bm25_ok = bm25_good >= settings.RECALL_EXPAND_TRIGGER_BM25_TOP5_GOOD

    # 至少一路 OK 就认为够了（通常 precision query 时 BM25 会 OK，coverage 时 Milvus 会 OK）
    should_stop = milvus_ok or bm25_ok

    if should_stop:
        logger.info(
            "自适应早停：召回质量够（milvus_good={} bm25_good={}），跳过 rewrite 第二波",
            milvus_good, bm25_good,
        )
    else:
        logger.info(
            "自适应早停：召回质量差（milvus_good={}/{} bm25_good={}/{}），触发 rewrite 扩召回",
            milvus_good, settings.RECALL_EXPAND_TRIGGER_MILVUS_TOP5_GOOD,
            bm25_good, settings.RECALL_EXPAND_TRIGGER_BM25_TOP5_GOOD,
        )

    return not should_stop

async def _expand_recall_with_rewrite(
    original_query: str,
    existing_milvus: list[dict],
    existing_bm25: list[dict],
    plan_hard_tokens: list[str],
    allowed_doc_ids: list[int] | None,
) -> tuple[list[dict], list[dict]]:
    """触发 rewrite 第二波：生成 2 个改写变体，跑 Milvus + BM25 并联到已有结果。"""
    from app.core.config import settings

    if not settings.QUERY_REWRITE_ENABLED:
        return existing_milvus, existing_bm25

    try:
        from app.rag.query_rewrite import rewrite
        from app.rag.retrievers.bm25 import bm25_search
        from app.rag.retrievers.vector import vector_search

        variants = await rewrite(original_query)
        rewrite_variants = [v for v in variants if v != original_query][:2]
        if not rewrite_variants:
            return existing_milvus, existing_bm25

        logger.info("自适应扩召回：rewrite_variants={}", rewrite_variants)

        # 并行跑 Milvus + BM25（对每个 rewrite variant）
        extra_milvus = []
        extra_bm25 = []

        async def _run_variant(v):
            if not v or v == original_query:
                return
            try:
                mv = await _timed_stage(
                    "milvus_expand",
                    lambda: vector_search(
                        v,
                        top_k=settings.VECTOR_SEARCH_TOP_K,
                        doc_ids=allowed_doc_ids,
                    ),
                )
                bv = await _timed_stage(
                    "bm25_expand",
                    lambda: bm25_search(
                        v,
                        top_k=settings.BM25_SEARCH_TOP_K,
                        doc_ids=allowed_doc_ids,
                        must_tokens=plan_hard_tokens or None,
                    ),
                )
                extra_milvus.extend(mv or [])
                extra_bm25.extend(bv or [])
            except Exception as e:  # noqa: BLE001
                logger.debug("rewrite variant 扩展失败 variant={} error={}", v, type(e).__name__)

        await asyncio.gather(*(_run_variant(v) for v in rewrite_variants))

        # 合并（按 parent_id 去重，保留最高分）
        _merge = lambda a, b: _merge_hits_by_parent(a + b)
        merged_milvus = _merge(existing_milvus, extra_milvus)
        merged_bm25 = _merge(existing_bm25, extra_bm25)
        logger.info(
            "自适应扩召回完成 milvus={} bm25={} → merged_milvus={} merged_bm25={}",
            len(existing_milvus), len(existing_bm25),
            len(merged_milvus), len(merged_bm25),
        )
        return merged_milvus, merged_bm25

    except Exception as e:  # noqa: BLE001
        logger.warning("自适应扩召回整体失败，保留原始 hits: {}", e)
        return existing_milvus, existing_bm25

def _merge_hits_by_parent(hits: list[dict]) -> list[dict]:
    """按 parent_id 去重，保留最高分的那条。"""
    best: dict[str, dict] = {}
    for h in hits:
        pid = h.get("parent_id") or h.get("id") or ""
        curr = best.get(pid)
        if curr is None or (h.get("score", 0) > curr.get("score", 0)):
            best[pid] = h
    return list(best.values())

# ============================================================================
# 辅助：自适应去冗余（parent 聚类 + cosine 阈值）
# ============================================================================

async def _dedup_by_parent_similarity(
    hits: list[dict],
    sim_threshold: float = 0.8,
    max_keep: int | None = None,
) -> list[dict]:
    """RRF 后去冗余：先按 parent_id 聚类取最高分，再跨 parent 做 cosine 去重。

    比原来的 `best: dict[parent_id]` 更激进——如果两个 parent 块语义也高度相似（cosine > threshold），
    只留一个。充电桩场景下"ANDCE1-240-LC 技术参数"和"ANDCE1 系列参数"经常语义重叠。
    """
    from app.core.config import settings

    if not hits:
        return []

    # Step 1: 按 parent_id 聚类，每组取最高分（轻量）
    parent_groups: dict[str, list[dict]] = defaultdict(list)
    for h in hits:
        pid = h.get("parent_id") or h.get("id") or ""
        parent_groups[pid].append(h)

    per_parent = [
        max(group, key=lambda x: x.get("score", 0))
        for group in parent_groups.values()
    ]
    per_parent.sort(key=lambda x: x.get("score", 0), reverse=True)

    # Step 2: 跨 parent cosine 去重（只用 content 前 512 字符，轻量）
    if len(per_parent) <= (max_keep or settings.PRE_RERANK_TOP_K):
        return per_parent

    try:
        from app.llm.embedding import embed
        import numpy as np

        # 批量 embedding（一次调用，省时间）
        contents = [c.get("content", "")[:512] for c in per_parent]
        embs = await embed(contents)
        embs_arr = np.array(embs, dtype=np.float32)

        kept = []
        kept_idx = []
        for i, c in enumerate(per_parent):
            if not kept_idx:
                kept.append(c)
                kept_idx.append(i)
                continue
            # 算和已选的最大 cosine
            sims = embs_arr[kept_idx] @ embs_arr[i]
            max_sim = float(np.max(sims)) if sims.size > 0 else 0.0
            if max_sim < sim_threshold:
                kept.append(c)
                kept_idx.append(i)
            if max_keep and len(kept) >= max_keep:
                break

        logger.info(
            "自适应去冗余: before={} after={} sim_threshold={}",
            len(per_parent), len(kept), sim_threshold,
        )
        return kept

    except Exception as e:  # noqa: BLE001
        logger.warning("自适应去冗余 embedding 不可用，降级到 parent_id 聚类 only: {}", e)
        return per_parent[: max_keep or settings.PRE_RERANK_TOP_K]

# ============================================================================
# 主入口
# ============================================================================

@_traceable(run_type="retriever")
async def retrieve(
    query: str,
    top_k: int | None = None,
    session_id: str | None = None,
    allowed_doc_ids: list[int] | None = None,
    fast_mode: bool = False,
    disable_semantic_cache: bool = False,
) -> list[dict]:
    """检索入口（A+B 组合版）。

    allowed_doc_ids 为知识库目录级 RBAC 过滤白名单（None = 不做权限过滤）。
    fast_mode=True：离线评测快路径（跳 QueryPlanner LLM + 跳 Cross-encoder + 跳自适应扩召回）。
    """
    from app.core.config import settings

    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K

    # ===================================================================== #
    # Step 1: QueryPlanner 结构化检索计划
    # ===================================================================== #
    from app.rag.query_planner import plan_query, QueryPlan
    plan: QueryPlan = await plan_query(query, fast_mode=fast_mode)
    logger.info(
        "QueryPlanner 结果 query_type={} hard_tokens_count={} rewrite_preview={} vector_weight={} rule_fallback={}",
        plan.query_type, len(plan.hard_tokens),
        plan.rewrite[:60], plan.vector_weight, plan.is_rule_fallback,
    )

    # ===================================================================== #
    # Step 2: Semantic Cache 检查（命中直接返回）
    # ===================================================================== #
    if not fast_mode and not disable_semantic_cache and settings.SEMANTIC_CACHE_ENABLED:
        try:
            from app.rag.semantic_cache import try_get, ensure_redis
            await ensure_redis()
            cached = await try_get(query)
            if cached:
                logger.info("Semantic Cache 命中 query={}", query[:40])
                return cached
        except Exception as exc:  # noqa: BLE001
            logger.debug("[SemanticCache] early get skipped: {}", type(exc).__name__)

    # ===================================================================== #
    # Step 3: 单路并行召回（Milvus + BM25）
    # precision query → BM25 带 must_tokens MUST clause
    # ===================================================================== #
    try:
        from app.rag.retrievers.bm25 import bm25_search
        from app.rag.retrievers.vector import vector_search
        from app.rag.fusion import rrf_fuse

        # BM25 must_tokens：只对 precision query 生效，且 hard_tokens 非空
        must_tokens_for_bm25 = (
            plan.hard_tokens
            if plan.query_type == "precision" and plan.hard_tokens
            else None
        )

        # ── 单路并行（不是旧版的 3 variants × 2 路 = 6 路 ──）
        milvus_hits, bm25_hits = await asyncio.gather(
            _timed_stage(
                "milvus",
                lambda: vector_search(
                    plan.rewrite,
                    top_k=settings.VECTOR_SEARCH_TOP_K,
                    doc_ids=allowed_doc_ids,
                ),
            ),
            _timed_stage(
                "bm25",
                lambda: bm25_search(
                    plan.rewrite,
                    top_k=settings.BM25_SEARCH_TOP_K,
                    doc_ids=allowed_doc_ids,
                    must_tokens=must_tokens_for_bm25,
                ),
            ),
            return_exceptions=False,
        )

        logger.info(
            "单路召回完成 milvus={} bm25={} must_tokens={}",
            len(milvus_hits or []), len(bm25_hits or []),
            must_tokens_for_bm25 or "None",
        )

        # 空结果 → 直接 fuzzy fallback
        if not milvus_hits and not bm25_hits:
            logger.info("单路召回完全无结果，进入 fuzzy fallback")
            return await _fuzzy_fallback(query, top_k, allowed_doc_ids)

        # ===================================================================== #
        # Step 4: 自适应早停 → 召回质量差才触发 rewrite 第二波
        # ===================================================================== #
        if not fast_mode and settings.QUERY_REWRITE_ENABLED:
            need_expand = await _should_expand_recall(milvus_hits or [], bm25_hits or [])
            if need_expand:
                milvus_hits, bm25_hits = await _expand_recall_with_rewrite(
                    query, milvus_hits or [], bm25_hits or [],
                    plan.hard_tokens, allowed_doc_ids,
                )

        # ===================================================================== #
        # Step 5: 自适应去冗余
        # ===================================================================== #
        merged_all = (milvus_hits or []) + (bm25_hits or [])
        deduped = await _dedup_by_parent_similarity(
            merged_all,
            sim_threshold=settings.DEDUP_PARENT_SIMILARITY_THRESHOLD,
            max_keep=settings.PRE_RERANK_TOP_K * 3,  # RRF 前保留多一些
        )
        logger.info(
            "自适应去冗余完成 before={} after={} sim_threshold={}",
            len(merged_all), len(deduped),
            settings.DEDUP_PARENT_SIMILARITY_THRESHOLD,
        )

        # ===================================================================== #
        # Step 6: 动态 RRF 融合
        # ===================================================================== #
        n_lists = 0
        ranked_lists: list[list[dict]] = []
        if milvus_hits:
            ranked_lists.append(milvus_hits)
            n_lists += 1
        if bm25_hits:
            ranked_lists.append(bm25_hits)
            n_lists += 1

        if not ranked_lists:
            return await _fuzzy_fallback(query, top_k, allowed_doc_ids)

        # 动态权重：按 query_type
        # plan.vector_weight 来自 config：precision=0.4 / coverage=0.7
        weights = [plan.vector_weight] * (n_lists // 2) + [1 - plan.vector_weight] * ((n_lists + 1) // 2)
        # 简化：Milvus 路权重 = plan.vector_weight，BM25 路 = 1 - plan.vector_weight
        # 如果只有一路，权重全 1.0
        if n_lists == 1:
            weights = [1.0]

        fused = rrf_fuse(
            *ranked_lists,
            k=settings.RRF_K,
            weights=weights,
        )
        logger.info(
            "RRF 融合完成 candidates={} vector_weight={} query_type={}",
            len(fused), plan.vector_weight, plan.query_type,
        )

        # ===================================================================== #
        # Step 7: RBAC 兜底白名单过滤（defense-in-depth）
        # ===================================================================== #
        prefiltered = fused[:settings.PRE_RERANK_TOP_K]
        if allowed_doc_ids:
            allowed_set = set(allowed_doc_ids)
            prefiltered = [c for c in prefiltered if c.get("doc_id") in allowed_set]

        # ===================================================================== #
        # Step 8: Cross-encoder 精排（early_stop 分批早停）
        # ===================================================================== #
        if fast_mode or not settings.RERANKER_PROVIDER or settings.RERANKER_PROVIDER == "none":
            # FAST PATH：跳 Cross-encoder
            reranked = prefiltered[:eff_top_k]
        else:
            try:
                from app.rag.reranker import rerank
                reranked = await rerank(
                    query, prefiltered, top_k=eff_top_k, early_stop=True,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Cross-encoder rerank 失败，保留 prefiltered candidates error_type={}",
                    type(exc).__name__,
                )
                reranked = prefiltered[:eff_top_k]

        # ===================================================================== #
        # Step 9: Cross-encoder 拒答门控（带 hard_tokens 旁路豁免）
        # ===================================================================== #
        _MIN_TOP1 = settings.MIN_TOP1_SCORE
        if reranked and not fast_mode:
            top1_score = reranked[0].get("score", 0.0)
            if top1_score < _MIN_TOP1:
                # ── hard_tokens 旁路：reranked[:3] 里任何一个 chunk 精确包含 hard_tokens ──
                _has_exact_hit = False
                if plan.hard_tokens:
                    for c in reranked[:3]:
                        combined = (
                            (c.get("content") or "")
                            + " "
                            + (c.get("section") or "")
                            + " "
                            + (c.get("doc") or "")
                        )
                        for tok in plan.hard_tokens:
                            tok = (tok or "").strip()
                            if tok and tok in combined:
                                _has_exact_hit = True
                                logger.info(
                                    "Cross-encoder 拒答门控旁路豁免: top1_score={:.3f} < {} "
                                    "但命中精确 hard_token={}，放行 parent_id={}",
                                    top1_score, _MIN_TOP1, tok[:40], c.get("parent_id"),
                                )
                                break
                        if _has_exact_hit:
                            break

                if not _has_exact_hit:
                    logger.warning(
                        "Cross-encoder 拒答门控触发 top1_score={:.3f} < threshold={} "
                        "hard_tokens={} → 返回空让 LLM 拒答 query={}",
                        top1_score, _MIN_TOP1, plan.hard_tokens[:3], query[:40],
                    )
                    return []

        # ===================================================================== #
        # Step 10: MySQL 父块回查（保留现有）
        # ===================================================================== #
        if reranked:
            reranked = await _enrich_with_parent_chunks(reranked)

        # ===================================================================== #
        # Step 11: Semantic Cache 写入 + 返回
        # ===================================================================== #
        if reranked and not fast_mode and not disable_semantic_cache and settings.SEMANTIC_CACHE_ENABLED:
            try:
                from app.rag.semantic_cache import try_put, ensure_redis
                await ensure_redis()
                await try_put(query, reranked)
            except Exception as exc:  # noqa: BLE001
                logger.debug("[SemanticCache] put skipped: {}", type(exc).__name__)

        return reranked

    except Exception as e:  # noqa: BLE001
        logger.warning("主检索链路异常 error_type={}，尝试 fuzzy fallback", type(e).__name__)

    # 主链路异常 → fuzzy fallback
    return await _fuzzy_fallback(query, top_k, allowed_doc_ids)

# ============================================================================
# Fuzzy fallback（空结果或主链路异常时调用）
# ============================================================================

async def _fuzzy_fallback(
    query: str,
    top_k: int | None = None,
    allowed_doc_ids: list[int] | None = None,
) -> list[dict]:
    """空结果模糊匹配降级：单独跑一次 BM25 top 1。"""
    from app.core.config import settings
    eff_top_k = top_k if top_k is not None else settings.RERANK_TOP_K
    try:
        from app.rag.retrievers.bm25 import bm25_search as _bm25
        fuzzy = await _bm25(query, top_k=eff_top_k, doc_ids=allowed_doc_ids)
        if fuzzy:
            for f in fuzzy:
                f["degraded"] = True
                f["degrade_reason"] = "fuzzy_bm25_fallback"
            logger.info(
                "RAG fuzzy fallback hit count={}", len(fuzzy),
            )
            return fuzzy
    except Exception:  # noqa: BLE001
        logger.debug("Fuzzy fallback failed silently")
    return []

# ============================================================================
# 双层检索 —— MySQL 父块回查（保留现有，未修改）
# ============================================================================

async def _enrich_with_parent_chunks(chunks: list[dict]) -> list[dict]:
    """MySQL 父块回查（双层检索补全）。

    Milvus 子块高精度召回 → 回查 MySQL kb_chunk 拿完整章节父块
    给 LLM 的不再是 500 字碎片，而是父块完整章节文本 + 子块高亮位置
    """
    if not chunks:
        return chunks

    # 收集所有 parent_id（去重）
    parent_ids = list({c.get("parent_id") for c in chunks if c.get("parent_id")})
    if not parent_ids:
        return chunks  # 没有 parent_id → 跳过回查（老数据兼容）

    # 批量查 MySQL
    parent_map: dict[str, dict] = {}
    try:
        from sqlalchemy import select
        from app.core.database import AsyncSessionLocal
        from app.models.db.knowledge import KnowledgeChunk

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(KnowledgeChunk).where(
                    KnowledgeChunk.parent_id.in_(parent_ids)
                )
            )
            for row in result.scalars().all():
                parent_map[row.parent_id] = {
                    "content": row.content,
                    "section": row.section,
                    "doc_id": row.doc_id,
                }
        logger.info(
            "[parent_chunk] MySQL 回查成功 parent_ids={} found={}",
            len(parent_ids), len(parent_map),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[parent_chunk] MySQL 回查失败 error_type={} → 降级为子块直出",
            type(exc).__name__,
        )
        return chunks  # 查库失败 → 保持原样

    # 补全
    enriched = []
    for c in chunks:
        pid = c.get("parent_id")
        parent = parent_map.get(pid)
        if parent:
            c["context"] = parent["content"]
            c["highlight"] = c.get("content", "")
            c["parent_section"] = parent.get("section", "")
            c["using_parent_context"] = True
        enriched.append(c)

    return enriched
