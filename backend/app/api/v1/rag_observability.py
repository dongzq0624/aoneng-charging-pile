"""RAG 观测看板统计接口。

从 api_log / chat_message / chat_session / kb_doc / kb_chunk 聚合
RAG 全链路的调用链、指标、耗时、效果数据，供前端观测看板消费。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, cast, func, label, select
from sqlalchemy.dialects.mysql import JSON as MySQLJSON

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.response import success
from app.core.timezone import format_iso as fmt_time
from app.models.db.api_log import ApiLog
from app.models.db.knowledge import KnowledgeChunk, KnowledgeDoc
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.user import User

router = APIRouter(prefix="/rag-observability", tags=["RAG观测看板"])


def _json_extract_first(sqlalchemy_stmt, path: str):
    """JSON 字段第一个元素的 text 提取（MySQL 用 JSON_EXTRACT + JSON_UNQUOTE）。"""
    return func.json_unquote(func.json_extract(sqlalchemy_stmt, path))


# --------------------------------------------------------------------------- #
# 1. 顶部统计卡片：总对话数、平均检索耗时、平均生成耗时、引用覆盖率
# --------------------------------------------------------------------------- #

@router.get("/overview")
async def rag_overview(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    days: int = Query(default=7, ge=1, le=30, description="统计窗口天数"),
):
    since = datetime.now() - timedelta(days=days)
    # 实际路由挂载在 prefix="/api"（无 /v1），chat stream 路径为 /api/chat/stream
    chat_endpoint = "/api/chat/stream"

    # Chat API 调用统计
    api_total = await db.scalar(
        select(func.count(ApiLog.id)).where(
            ApiLog.url.like(f"%{chat_endpoint}%"),
            ApiLog.request_time >= since,
        )
    )
    api_success = await db.scalar(
        select(func.count(ApiLog.id)).where(
            ApiLog.url.like(f"%{chat_endpoint}%"),
            ApiLog.request_time >= since,
            ApiLog.result == "成功",
        )
    )
    api_avg_ms = await db.scalar(
        select(func.avg(ApiLog.duration_ms)).where(
            ApiLog.url.like(f"%{chat_endpoint}%"),
            ApiLog.request_time >= since,
        )
    ) or 0

    # Chat 消息统计（assistant）
    msg_total = await db.scalar(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= since,
        )
    )
    msg_with_trace = await db.scalar(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= since,
            ChatMessage.agent_trace.isnot(None),
        )
    )
    msg_with_citations = await db.scalar(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= since,
            ChatMessage.citations.isnot(None),
        )
    )

    # 知识库体量
    doc_count = await db.scalar(select(func.count(KnowledgeDoc.id)))
    chunk_count = await db.scalar(select(func.count(KnowledgeChunk.id)))
    ready_doc = await db.scalar(
        select(func.count(KnowledgeDoc.id)).where(KnowledgeDoc.status == "ready")
    )

    return success(
        data={
            "window_days": days,
            "api": {
                "total": int(api_total or 0),
                "success": int(api_success or 0),
                "success_rate": round((api_success or 0) / max(1, api_total or 1), 4),
                "avg_ms": round(float(api_avg_ms or 0), 1),
            },
            "messages": {
                "total": int(msg_total or 0),
                "with_trace": int(msg_with_trace or 0),
                "with_citations": int(msg_with_citations or 0),
                "citation_rate": round((msg_with_citations or 0) / max(1, msg_total or 1), 4),
            },
            "knowledge": {
                "docs_total": int(doc_count or 0),
                "docs_ready": int(ready_doc or 0),
                "chunks": int(chunk_count or 0),
            },
        }
    )


# --------------------------------------------------------------------------- #
# 2. RAG 各阶段真实耗时（从 ChatMessage.agent_trace JSON 的 detail.duration_ms 提取）
#    + 质量指标（rerank top_score 分布 / groundedness 分布 / citation 覆盖率）
# --------------------------------------------------------------------------- #

def _percentile(sorted_vals: list[float], pct: float) -> float:
    """简单分位数：pct ∈ [0,100]，返回对应位置的值。"""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = int(round(pct / 100.0 * (len(sorted_vals) - 1)))
    return round(sorted_vals[idx], 2)


@router.get("/stage-latency")
async def rag_stage_latency(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    days: int = Query(default=7, ge=1, le=30),
):
    """RAG 各阶段真实耗时 + 质量指标。

    从 ChatMessage.agent_trace JSON 提取各节点 detail.duration_ms，
    统计 avg / p50 / p95 / max / count。
    """
    since = datetime.now() - timedelta(days=days)

    rows = (
        (
            await db.execute(
                select(ChatMessage.agent_trace, ChatMessage.citations).where(
                    ChatMessage.role == "assistant",
                    ChatMessage.created_at >= since,
                    ChatMessage.agent_trace.isnot(None),
                ).limit(2000)
            )
        ).all()
    )

    # 各阶段耗时收集
    stage_durations: dict[str, list[float]] = {}
    rerank_scores: list[float] = []
    groundedness_scores: list[float] = []
    groundedness_passed_count = 0
    groundedness_total_count = 0
    citation_count = 0
    message_count = len(rows)

    for trace, citations_json in rows:
        if not trace or not isinstance(trace, list):
            continue
        for entry in trace:
            if not isinstance(entry, dict):
                continue
            node = entry.get("node")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict):
                continue

            # meta entry 跳过（不是实际 pipeline stage）
            if node == "meta":
                continue

            # 耗时
            dur = detail.get("duration_ms")
            if dur is not None and isinstance(dur, (int, float)):
                stage_durations.setdefault(node, []).append(float(dur))

            # rerank top_score
            if node == "rerank":
                score = detail.get("top_score")
                if score is not None and isinstance(score, (int, float)):
                    rerank_scores.append(float(score))

            # groundedness
            if node == "groundedness":
                gscore = detail.get("score")
                if gscore is not None and isinstance(gscore, (int, float)):
                    groundedness_scores.append(float(gscore))
                    groundedness_total_count += 1
                    if detail.get("passed"):
                        groundedness_passed_count += 1

        # citation 计数
        if citations_json is not None:
            citation_count += 1

    # 汇总各阶段
    STAGE_ORDER = ["intent", "retrieve", "rerank", "generate", "groundedness", "tool_call", "slot_filling", "transfer"]
    stage_summary: list[dict] = []
    for node in STAGE_ORDER:
        vals = sorted(stage_durations.get(node, []))
        if not vals:
            continue
        n = len(vals)
        stage_summary.append({
            "node": node,
            "count": n,
            "avg_ms": round(sum(vals) / n, 2),
            "p50_ms": _percentile(vals, 50),
            "p95_ms": _percentile(vals, 95),
            "max_ms": vals[-1],
        })

    # 端到端：各阶段耗时之和（单条消息内）
    e2e_times: list[float] = []
    for trace, _ in rows:
        if not trace or not isinstance(trace, list):
            continue
        total = 0.0
        for entry in trace:
            if not isinstance(entry, dict):
                continue
            detail = entry.get("detail") or {}
            if isinstance(detail, dict):
                dur = detail.get("duration_ms")
                if dur is not None and isinstance(dur, (int, float)):
                    total += float(dur)
        if total > 0:
            e2e_times.append(total)
    e2e_times.sort()

    # rerank top_score 分布（分桶 + 趋势）
    rerank_buckets = {"<0.5": 0, "0.5-0.7": 0, "0.7-0.9": 0, "0.9-1.0": 0}
    for s in rerank_scores:
        if s < 0.5:
            rerank_buckets["<0.5"] += 1
        elif s < 0.7:
            rerank_buckets["0.5-0.7"] += 1
        elif s < 0.9:
            rerank_buckets["0.7-0.9"] += 1
        else:
            rerank_buckets["0.9-1.0"] += 1

    # 每日趋势：从 ApiLog 取
    trend_rows = (
        (
            await db.execute(
                select(
                    func.date(ApiLog.request_time).label("day"),
                    func.count(ApiLog.id).label("count"),
                    func.avg(ApiLog.duration_ms).label("avg_ms"),
                ).where(
                    ApiLog.url.like("%/chat/stream%"),
                    ApiLog.request_time >= since,
                ).group_by(func.date(ApiLog.request_time)).order_by("day")
            )
        ).all()
    )
    trend = [
        {"day": str(r.day), "count": int(r.count or 0), "avg_ms": round(float(r.avg_ms or 0), 1)}
        for r in trend_rows
    ]

    return success(
        data={
            "window_days": days,
            "message_count": message_count,
            "stages": stage_summary,
            "e2e": {
                "count": len(e2e_times),
                "avg_ms": round(sum(e2e_times) / max(1, len(e2e_times)), 2) if e2e_times else 0,
                "p50_ms": _percentile(e2e_times, 50),
                "p95_ms": _percentile(e2e_times, 95),
                "max_ms": e2e_times[-1] if e2e_times else 0,
            },
            "quality": {
                "rerank_top_score": {
                    "count": len(rerank_scores),
                    "avg": round(sum(rerank_scores) / max(1, len(rerank_scores)), 4) if rerank_scores else 0,
                    "buckets": rerank_buckets,
                },
                "groundedness": {
                    "count": groundedness_total_count,
                    "passed_count": groundedness_passed_count,
                    "pass_rate": round(groundedness_passed_count / max(1, groundedness_total_count), 4),
                    "avg_score": round(sum(groundedness_scores) / max(1, len(groundedness_scores)), 4) if groundedness_scores else 0,
                },
                "citation_rate": round(citation_count / max(1, message_count), 4),
            },
            "trend": trend,
        }
    )


# --------------------------------------------------------------------------- #
# 3. 知识库摄入任务状态
# --------------------------------------------------------------------------- #

@router.get("/knowledge-jobs")
async def rag_knowledge_jobs(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    limit: int = Query(default=20, ge=5, le=100),
):
    from app.models.db.knowledge import KnowledgeDoc

    rows = (
        (
            await db.execute(
                select(
                    KnowledgeDoc.id,
                    KnowledgeDoc.name,
                    KnowledgeDoc.status,
                    KnowledgeDoc.enabled,
                    KnowledgeDoc.uploaded_at,
                )
                .order_by(KnowledgeDoc.uploaded_at.desc())
                .limit(limit)
            )
        ).all()
    )

    # 状态汇总
    status_rows = (
        (
            await db.execute(
                select(KnowledgeDoc.status, func.count(KnowledgeDoc.id))
                .group_by(KnowledgeDoc.status)
            )
        ).all()
    )

    return success(
        data={
            "docs": [
                {
                    "id": r.id,
                    "name": r.name,
                    "status": r.status,
                    "enabled": bool(r.enabled),
                    "uploaded_at": fmt_time(r.uploaded_at),
                }
                for r in rows
            ],
            "status_summary": [
                {"status": s, "count": int(c or 0)} for s, c in status_rows
            ],
        }
    )


# --------------------------------------------------------------------------- #
# 4. 日志链路：最近 N 次 Chat API 调用（关联 ApiLog + ChatMessage）
# --------------------------------------------------------------------------- #

@router.get("/recent-calls")
async def rag_recent_calls(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    severity: str = Query(default="all", description="异常类型过滤：all/rejected/hallucination/low_recall/slow"),
):
    """RAG 异常调用排查列表（仅显示有问题的对话，正常对话去 Langfuse 看）。

    异常判定（满足任一）：
      - rejected: rerank top_score < 0.5 触发拒答
      - hallucination: groundedness score < 0.5（可能幻觉）
      - low_recall: rerank top_score < 0.6 但未拒答（召回质量低）
      - slow: 端到端耗时 > 8000ms
      - failed: 无 generate 节点或 generate 标注 llm_failed
    每条附带 RAG 层字段：query / top1_rerank_score / groundedness_score / e2e_ms / langfuse_trace_id
    """
    ALLOWED_SIZES = {10, 20, 50, 100}
    if size not in ALLOWED_SIZES:
        size = 10

    # 异常阈值（与 config.py 阈值对齐）
    LOW_RECALL_THRESHOLD = 0.60
    HALLUCINATION_THRESHOLD = 0.50
    SLOW_MS = 8000.0

    # 扫描最近 300 条 assistant 消息（窗口内，有 agent_trace）
    since = datetime.now() - timedelta(days=30)
    scan_rows = (
        (
            await db.execute(
                select(
                    ChatMessage.id,
                    ChatMessage.session_id,
                    ChatMessage.content,
                    ChatMessage.agent_trace,
                    ChatMessage.created_at,
                )
                .where(
                    ChatMessage.role == "assistant",
                    ChatMessage.created_at >= since,
                    ChatMessage.agent_trace.isnot(None),
                )
                .order_by(ChatMessage.created_at.desc())
                .limit(300)
            )
        ).all()
    )

    def _extract(trace: list) -> dict:
        """从 agent_trace 提取 RAG 层指标 + 异常标记。"""
        top_score = None
        rerank_passed = True
        groundedness_score = None
        groundedness_passed = True
        has_generate = False
        llm_failed = False
        e2e_ms = 0.0
        langfuse_trace_id = None
        for entry in trace or []:
            if not isinstance(entry, dict):
                continue
            node = entry.get("node")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict):
                continue
            if node == "meta":
                langfuse_trace_id = detail.get("langfuse_trace_id")
            elif node == "rerank":
                top_score = detail.get("top_score")
                if isinstance(top_score, (int, float)):
                    top_score = float(top_score)
                rerank_passed = detail.get("passed", True)
            elif node == "groundedness":
                groundedness_score = detail.get("score")
                if isinstance(groundedness_score, (int, float)):
                    groundedness_score = float(groundedness_score)
                groundedness_passed = detail.get("passed", True)
            elif node == "generate":
                has_generate = True
                llm_failed = bool(detail.get("llm_failed"))
            dur = detail.get("duration_ms")
            if isinstance(dur, (int, float)):
                e2e_ms += float(dur)
        return {
            "top_score": top_score,
            "rerank_passed": rerank_passed,
            "groundedness_score": groundedness_score,
            "groundedness_passed": groundedness_passed,
            "has_generate": has_generate,
            "llm_failed": llm_failed,
            "e2e_ms": e2e_ms,
            "langfuse_trace_id": langfuse_trace_id,
        }

    abnormal: list[dict] = []
    session_ids: set[int] = set()
    for row in scan_rows:
        m = _extract(row.agent_trace)
        issues: list[str] = []
        if not m["has_generate"] or m["llm_failed"]:
            issues.append("failed")
        if not m["rerank_passed"]:
            issues.append("rejected")
        elif m["top_score"] is not None and m["top_score"] < LOW_RECALL_THRESHOLD:
            issues.append("low_recall")
        if not m["groundedness_passed"] or (
            m["groundedness_score"] is not None
            and m["groundedness_score"] < HALLUCINATION_THRESHOLD
        ):
            issues.append("hallucination")
        if m["e2e_ms"] > SLOW_MS:
            issues.append("slow")

        if not issues:
            continue
        if severity != "all" and severity not in issues:
            continue

        abnormal.append({
            "id": row.id,
            "session_id": row.session_id,
            "answer": (row.content or "")[:120],
            "created_at": fmt_time(row.created_at),
            "issues": issues,
            "top_score": round(m["top_score"], 4) if m["top_score"] is not None else None,
            "groundedness_score": round(m["groundedness_score"], 4) if m["groundedness_score"] is not None else None,
            "e2e_ms": round(m["e2e_ms"], 1),
            "langfuse_trace_id": m["langfuse_trace_id"],
            "query": "",  # 下面批量填充
        })
        session_ids.add(row.session_id)

    # 批量查这些 session 的 user 消息，取每条 assistant 之前最近的一条作为 query
    if session_ids:
        user_rows = (
            (
                await db.execute(
                    select(
                        ChatMessage.session_id,
                        ChatMessage.content,
                        ChatMessage.created_at,
                    )
                    .where(
                        ChatMessage.role == "user",
                        ChatMessage.session_id.in_(list(session_ids)),
                    )
                    .order_by(ChatMessage.created_at.desc())
                )
            ).all()
        )
        user_by_session: dict[int, list[tuple]] = {}
        for ur in user_rows:
            user_by_session.setdefault(ur.session_id, []).append((ur.content, ur.created_at))

        # assistant 消息按时间拿对应 query
        for ab in abnormal:
            candidates = user_by_session.get(ab["session_id"], [])
            if candidates:
                ab["query"] = (candidates[0][0] or "")[:120]

    total = len(abnormal)
    offset = (page - 1) * size
    page_items = abnormal[offset : offset + size]

    return success(
        data={
            "items": page_items,
            "total": total,
            "page": page,
            "size": size,
            "pages": (total + size - 1) // size,
            "abnormal_total": total,
        }
    )


# --------------------------------------------------------------------------- #
# 4. RAG 自动健康检查（后台每小时跑一次，读 Redis 缓存；?force=1 触发立即检查）
# --------------------------------------------------------------------------- #

@router.get("/health")
async def rag_health(
    user: User = Depends(get_current_user),
    force: bool = Query(default=False),
):
    """RAG 自动健康检查结果（后台定时任务写入 Redis）。

    - 默认读 Redis 缓存（最多 2h 前的结果）
    - force=1 触发一次立即检查并返回（会跑 Milvus/ES/预热 query，耗时 ~2-5s）
    """
    from app.rag import health as _health

    if force:
        data = await _health.run_and_cache()
    else:
        data = await _health.read_cached()

    if data is None:
        return success(
            data={
                "status": "unknown",
                "message": "健康检查尚未执行（后台循环启动后 60s 首次执行）。可 ?force=1 立即触发。",
            }
        )

    return success(data=data)


# --------------------------------------------------------------------------- #
# 5. Langfuse 配置状态（前端提示是否启用）— 无需认证，纯公共只读信息
# --------------------------------------------------------------------------- #

@router.get("/config-status")
async def rag_config_status():
    from app.core.config import settings

    return success(
        data={
            "langfuse_enabled": settings.LANGFUSE_ENABLED,
            "langfuse_host": settings.LANGFUSE_HOST,
            "reranker_provider": settings.RERANKER_PROVIDER,
            "embedding_provider": settings.EMBEDDING_PROVIDER,
            "llm_fallback_enabled": settings.LLM_FALLBACK_ENABLED,
            "elasticsearch_configured": bool(
                settings.ES_HOSTS and settings.ES_HOSTS != "http://localhost:9200"
            ),
            "milvus_allow_lite": settings.MILVUS_ALLOW_LITE_FALLBACK,
        }
    )
