"""RAG 检索节点：调用检索管线（查询改写 → 混合检索 → 融合 → Rerank）。"""
from __future__ import annotations

import asyncio
import time

from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)
RAG_RETRIEVAL_TIMEOUT_SECONDS = 45.0  # 2026-12-15 15→45：rerank 本地 fallback 慢（CPU bge-reranker-large ~13s），15s 不够

async def _resolve_allowed_doc_ids(user_id: int | str) -> list[int] | None:
    """从 RBAC 解析用户可访问的文档 ID 白名单。

    - admin 角色 → 返回 None（不过滤，全量可见）
    - 其他角色 → 遍历所有 category 计算 view 权限 → 查 kb_doc where category in viewable
    - 任何异常 → 返回 None（降级不过滤，日志告警，避免阻塞正常查询）
    """
    try:
        from app.core.database import AsyncSessionLocal
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            from app.models.db.rbac import RoleCategoryPermission
            from app.models.db.knowledge import KnowledgeDoc, KnowledgeCategory
            from app.core.rbac_service import (
                get_user_roles, DEFAULT_KB_PERMS,
            )
            from app.core.security import ROLE_ADMIN

            if isinstance(user_id, str) and not user_id.isdigit():
                logger.debug("RBAC: user_id 非数字，跳过过滤 user_id={}", user_id)
                return None

            uid = int(user_id) if isinstance(user_id, str) else user_id

 # 1) 查用户角色（admin 短路）
            roles = await get_user_roles(uid, db)
            if not roles:
                return None
            role_codes = {r.code for r in roles}
            if ROLE_ADMIN in role_codes:
                logger.debug("RBAC: admin 角色跳过过滤 user_id={}", uid)
                return None

 # 2) 一次性拉所有 category + RoleCategoryPermission pairs
            all_cats = (await db.execute(select(KnowledgeCategory))).scalars().all()
            rcps = (await db.execute(
                select(RoleCategoryPermission).where(
                    RoleCategoryPermission.role_id.in_([r.id for r in roles])
                )
            )).scalars().all()
 # 按 (category_id, role_id) 索引
            rcp_map: dict[tuple[int, int], dict] = {(r.category_id, r.role_id): r.perm for r in rcps}

 # 3) 对每个 category 计算 view 权限
            viewable_cats: list[str] = []
            for cat in all_cats:
                view = False
                for role in roles:
                    rcp = rcp_map.get((cat.id, role.id))
                    if rcp is not None:
                        view = view or bool(rcp.get("view", False))
                    else:
                        default_perm = DEFAULT_KB_PERMS.get(role.code, DEFAULT_KB_PERMS["custom"])
                        view = view or bool(default_perm.get("view", False))
                if view:
                    viewable_cats.append(cat.code if hasattr(cat, 'code') else cat.name)

            if not viewable_cats:
                logger.debug("RBAC: 无可访问 category，返回空 user_id={}", uid)
                return []

 # 4) 查 doc_ids（KnowledgeDoc.category 是字符串，对应 KnowledgeCategory.code）
            doc_stmt = select(KnowledgeDoc.id).where(
                KnowledgeDoc.status == "ready",
                KnowledgeDoc.enabled.is_(True),
                KnowledgeDoc.category.in_(viewable_cats),
            )
            doc_ids = (await db.execute(doc_stmt)).scalars().all()

            logger.info(
                "RBAC resolve user_id={} role_codes={} viewable_categories={} doc_ids_count={}",
                uid, role_codes, len(viewable_cats), len(doc_ids),
            )
            return list(doc_ids)

    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "RBAC doc_id 解析失败，降级不过滤 error_type={} error={}",
            type(exc).__name__, str(exc)[:200],
        )
        return None

async def retrieve_node(state: AgentState) -> AgentState:
    node_t0 = time.perf_counter()
    query = state.get("query") or ""
    session_id = state.get("session_id")
    user_id = state.get("user_id", 0)

 # --- RBAC 权限过滤：解析 allowed_doc_ids ---
    stage_start = time.perf_counter()
    allowed_doc_ids = await _resolve_allowed_doc_ids(user_id)
    rbac_ms = round((time.perf_counter() - stage_start) * 1000, 2)
    if allowed_doc_ids is not None:
        logger.info(
            "RAG RBAC filter applied user_id={} doc_ids_count={} elapsed_ms={}",
            user_id, len(allowed_doc_ids), rbac_ms,
        )
    else:
        logger.debug("RAG RBAC skip filter user_id={} elapsed_ms={}", user_id, rbac_ms)

    chunks: list[dict] = []
    try:
        from app.rag.pipeline import retrieve

        chunks = await asyncio.wait_for(
            retrieve(query, session_id=session_id, allowed_doc_ids=allowed_doc_ids,
                     disable_semantic_cache=bool(state.get("disable_semantic_cache", False))),
            timeout=RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        logger.warning(
            "RAG 检索超时 timeout_seconds={}，本轮无检索结果",
            RAG_RETRIEVAL_TIMEOUT_SECONDS,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("RAG 检索失败 error_type={}", type(e).__name__)
        chunks = []
    node_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
    return {
        "retrieved_chunks": chunks,
        # delta 模式：只返回本节点新增条目，由 operator.add reducer 追加到 state.trace
        "trace": [{
            "node": "retrieve",
            "detail": {
                "chunks": len(chunks),
                "top_score": chunks[0]["score"] if chunks else 0,
                "rbac_elapsed_ms": rbac_ms,
                "rbac_docs_count": len(allowed_doc_ids) if allowed_doc_ids is not None else None,
                "duration_ms": node_elapsed,
            },
        }],
    }
