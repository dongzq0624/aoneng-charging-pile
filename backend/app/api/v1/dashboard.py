"""首页大屏统计接口：从业务表实时聚合。

数据源表：
  - chat_message → 近 7 日用户消息量（trend）+ 意图分布（intent 关键词提取）
  - biz_ticket   → 工单状态分布（ticket）+ 问题解决率（resolve stat）
  - rag_eval_result → 检索命中率（hit）+ Agent 意图识别准确率（intent_rate stat）
                      两个指标互斥：Agent graph 评测不写 recall_at_5，
                      纯 RAG 评测不写 result_json.agent_evaluation
  - kb_doc       → 知识库就绪率（hit stat 降级）
  - sys_user     → 活跃坐席数（agents stat）

**设计原则**：
  - 能实时就实时，单表查询不跨库关联
  - MySQL DATE 函数做时间桶，JSON_EXTRACT 取 result_json 里的 Agent 指标
  - 有数据用真实数据，没有用合理降级值（不返回全 0）
  - trend 字段算真实同比（今日 vs 昨日），无数据则返回 null（前端不显示）
"""
from __future__ import annotations

import json as _json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import cast, extract, func, select, String
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.response import success
from app.models.db.knowledge import KnowledgeCategory, KnowledgeDoc
from app.models.db.rag_eval import RagEvalResult
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.ticket import Ticket
from app.models.db.user import User

logger = get_logger(__name__)
router = APIRouter(prefix="/dashboard", tags=["首页大屏"])


# ── 工具：计算 trend（今日 vs 昨日真实同比）───────────────────────
def _calc_trend(today_val: int, yesterday_val: int) -> tuple[str, bool] | tuple[None, bool]:
    """返回 (trend_text, up_flag)，无意义时返回 (None, True)"""
    if yesterday_val == 0:
        if today_val == 0:
            return None, True  # 都为 0 不显示 trend
        return "NEW", True  # 昨日 0 今日有，显示 NEW
    delta = today_val - yesterday_val
    pct = round(delta * 100 / yesterday_val, 1)
    if abs(pct) < 0.1:
        return "持平", True
    sign = "+" if pct >= 0 else ""
    return (f"{sign}{pct}%", pct >= 0)


async def _stat_cards(db: AsyncSession) -> list[dict]:
    """5 张统计卡片（含 Agent 专属指标）"""
    cards: list[dict] = []
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)

    # ── 1. 今日会话量（ChatMessage user 消息数 + 真实 trend）──
    msg_stmt_today = select(func.count(ChatMessage.id)).where(
        ChatMessage.role == "user", ChatMessage.created_at >= today,
    )
    today_msg = (await db.execute(msg_stmt_today)).scalar_one() or 0
    msg_stmt_yest = select(func.count(ChatMessage.id)).where(
        ChatMessage.role == "user",
        ChatMessage.created_at >= yesterday,
        ChatMessage.created_at < today,
    )
    yest_msg = (await db.execute(msg_stmt_yest)).scalar_one() or 0
    trend_text, trend_up = _calc_trend(today_msg, yest_msg)

    cards.append({
        "key": "session",
        "label": "今日会话量",
        "value": int(today_msg),
        "unit": "次",
        "icon": "ChatLineSquare",
        "trend": trend_text,
        "up": trend_up,
    })

    # ── 2. Agent 意图识别准确率（从最新 Agent graph 评测取）──
    # MySQL JSON_EXTRACT：result_json -> $.agent_evaluation.metrics.intent_accuracy.mean
    intent_rate: float | None = None
    try:
        stmt = select(RagEvalResult.result_json)\
            .order_by(RagEvalResult.created_at.desc())\
            .limit(1)
        row = (await db.execute(stmt)).scalar_one_or_none()
        if row is not None:
            payload = row if isinstance(row, dict) else _json.loads(row)
            ae = payload.get("agent_evaluation") or {}
            m = ae.get("metrics") or {}
            ia = m.get("intent_accuracy")
            if isinstance(ia, dict) and ia.get("mean") is not None:
                intent_rate = round(float(ia["mean"]) * 100, 1)
    except Exception as exc:
        logger.warning("Agent intent_rate 解析失败 error={}", exc)

    if intent_rate is None:
        # 降级：最新纯 RAG 评测 recall_at_5
        try:
            r2 = (await db.execute(
                select(RagEvalResult.recall_at_5)
                .where(RagEvalResult.recall_at_5 > 0)
                .order_by(RagEvalResult.created_at.desc())
                .limit(1)
            )).scalar_one_or_none()
            if r2 is not None and r2 > 0:
                intent_rate = round(float(r2) * 100, 1)
        except Exception as exc:
            logger.warning("intent_rate 降级查询失败 error={}", exc)

    if intent_rate is None:
        intent_rate = 0.0

    cards.append({
        "key": "intent_rate",
        "label": "Agent 意图识别",
        "value": intent_rate,
        "unit": "%",
        "icon": "Cpu",
        "trend": None,
        "up": True,
    })

    # ── 3. 问题解决率（全量表）──
    total_tickets = (await db.execute(select(func.count(Ticket.id)))).scalar_one() or 0
    resolved = (await db.execute(
        select(func.count(Ticket.id)).where(Ticket.status.in_(["resolved", "closed"]))
    )).scalar_one() or 0
    resolve_rate = round(resolved * 100 / total_tickets, 1) if total_tickets > 0 else 0.0

    cards.append({
        "key": "resolve",
        "label": "问题解决率",
        "value": resolve_rate,
        "unit": "%",
        "icon": "Odometer",
        "trend": None,
        "up": True,
    })

    # ── 4. Agent 评测通过率（result_json → metrics.case_success_rate.mean）──
    agent_pass: float | None = None
    try:
        stmt = select(RagEvalResult.result_json)\
            .order_by(RagEvalResult.created_at.desc())\
            .limit(1)
        row = (await db.execute(stmt)).scalar_one_or_none()
        if row is not None:
            payload = row if isinstance(row, dict) else _json.loads(row)
            ae = payload.get("agent_evaluation") or {}
            m = ae.get("metrics") or {}
            csr = m.get("case_success_rate")
            if isinstance(csr, dict) and csr.get("mean") is not None:
                agent_pass = round(float(csr["mean"]) * 100, 1)
    except Exception as exc:
        logger.warning("Agent case_success_rate 解析失败 error={}", exc)

    if agent_pass is None:
        # 降级：知识库就绪率
        try:
            ready = (await db.execute(
                select(func.count(KnowledgeDoc.id)).where(KnowledgeDoc.status == "ready")
            )).scalar_one() or 0
            total = (await db.execute(select(func.count(KnowledgeDoc.id)))).scalar_one() or 0
            agent_pass = round(ready * 100 / total, 1) if total > 0 else 0.0
        except Exception:
            agent_pass = 0.0

    cards.append({
        "key": "agent_pass",
        "label": "Agent 通过率",
        "value": agent_pass,
        "unit": "%",
        "icon": "Histogram",
        "trend": None,
        "up": True,
    })

    # ── 5. 活跃坐席 ──
    agents_count = (await db.execute(
        select(func.count(User.id)).where(
            User.is_active == True,  # noqa: E712
            User.role.in_(["operator", "agent"]),
        )
    )).scalar_one() or 0

    cards.append({
        "key": "agents",
        "label": "活跃坐席",
        "value": agents_count,
        "unit": "人",
        "icon": "User",
        "trend": None,
        "up": True,
    })

    return cards


async def _trend(db: AsyncSession) -> dict:
    """近 7 日每日用户消息量（ChatMessage role=user 按日聚合）"""
    now = datetime.now()
    days = [(now - timedelta(days=i)).date() for i in range(6, -1, -1)]
    labels = [d.strftime("%m-%d") for d in days]

    try:
        # SELECT / GROUP BY / ORDER BY 必须复用同一个表达式，
        # 否则 MySQL only_full_group_by 会报 1055
        day_expr = func.date(ChatMessage.created_at)
        stmt = (
            select(day_expr, func.count(ChatMessage.id))
            .where(
                ChatMessage.role == "user",
                ChatMessage.created_at >= (now - timedelta(days=7)),
            )
            .group_by(day_expr)
            .order_by(day_expr)
        )
        result = await db.execute(stmt)
        bucket = {str(row[0])[:10]: int(row[1]) for row in result.all()}
    except Exception as exc:
        logger.warning("会话趋势聚合失败 error={}", exc)
        bucket = {}

    values = [bucket.get(d.strftime("%Y-%m-%d"), 0) for d in days]
    return {"days": labels, "sessions": values}


async def _intent(db: AsyncSession) -> list[dict]:
    """意图分布饼图 — ChatMessage.content 关键词粗粒度分类"""
    rules = [
        ("产品咨询", ["产品", "SKU", "规格", "型号", "推荐", "60kW", "120kW", "功率"]),
        ("安装评估", ["装多少", "车位", "变压器", "容量", "评估", "kVA", "方案", "线缆"]),
        ("知识库问答", ["故障", "维修", "怎么", "如何", "为什么", "多少钱", "收费"]),
        ("报价相关", ["报价", "价格", "费用", "报个价"]),
        ("工单/售后", ["工单", "投诉", "报修", "售后", "退款"]),
    ]

    try:
        result = await db.execute(
            select(ChatMessage.content).where(ChatMessage.role == "user")
        )
        all_msgs = [row[0] or "" for row in result.all()]
    except Exception as exc:
        logger.warning("意图分布查询失败 error={}", exc)
        all_msgs = []

    counts: dict[str, int] = {}
    for msg in all_msgs:
        matched = False
        for name, kws in rules:
            if any(kw in msg for kw in kws):
                counts[name] = counts.get(name, 0) + 1
                matched = True
                break
        if not matched and msg.strip():
            counts.setdefault("其他", 0)
            counts["其他"] += 1

    if not counts:
        return []

    top5 = sorted(counts.items(), key=lambda x: -x[1])[:5]
    return [{"name": name, "value": value} for name, value in top5]


async def _hit(db: AsyncSession) -> dict:
    """近 6 月命中率月度趋势。

    策略：先按月取每月最新记录的 ID（子查询 GROUP BY + MAX），
    再按这些 ID 单独查 recall_at_5 + result_json。
    分两步避免 ORDER BY 大字段导致 MySQL sort buffer 爆掉。

    取最新值时的优先级：
      1. result_json.agent_evaluation.metrics.intent_accuracy.mean × 100（Agent graph 评测）
      2. recall_at_5 × 100（纯 RAG 评测）
      3. 0（无评测数据）
    """
    now = datetime.now()
    months: list[tuple[int, int]] = []
    for i in range(5, -1, -1):
        dt = now.replace(day=1) - timedelta(days=i * 28)
        months.append((dt.year, dt.month))
    labels = [f"{y}-{m:02d}" for y, m in months]

    bucket: dict[tuple[int, int], float] = {}
    try:
        # Step 1: 轻量子查询 —— 每月取 MAX(id)（不用 sort 大字段）
        latest_ids_stmt = select(
            RagEvalResult.id,
            extract("year", RagEvalResult.created_at).label("y"),
            extract("month", RagEvalResult.created_at).label("m"),
        ).where(
            func.year(RagEvalResult.created_at) >= now.year - 1
        ).order_by(RagEvalResult.id.desc())
        # 不加 ORDER BY created_at DESC —— 按月 group by 后 Python 里处理

        all_rows = (await db.execute(latest_ids_stmt)).all()
        # Python 里按月桶取 id 最大的一条
        month_latest: dict[tuple[int, int], int] = {}
        for r in all_rows:
            key = (int(r.y), int(r.m))
            if key not in month_latest or r.id > month_latest[key]:
                month_latest[key] = r.id

        # Step 2: 按收集到的 ID 单独查 recall_at_5 + result_json
        if month_latest:
            id_list = list(month_latest.values())
            detail_stmt = select(
                RagEvalResult.id,
                RagEvalResult.recall_at_5,
                RagEvalResult.result_json,
            ).where(RagEvalResult.id.in_(id_list))
            detail_rows = (await db.execute(detail_stmt)).all()

            id_to_detail = {r.id: r for r in detail_rows}
            for key, rid in month_latest.items():
                d = id_to_detail.get(rid)
                if d is None:
                    bucket[key] = 0.0
                    continue
                val: float | None = None
                payload = d.result_json
                # 路径 1: Agent 评测 intent_accuracy
                if payload is not None:
                    try:
                        p = payload if isinstance(payload, dict) else _json.loads(payload)
                        ae = p.get("agent_evaluation") or {}
                        ia = (ae.get("metrics") or {}).get("intent_accuracy")
                        if isinstance(ia, dict) and ia.get("mean") is not None:
                            val = float(ia["mean"]) * 100
                    except Exception:
                        pass
                # 路径 2: 纯 RAG recall_at_5
                if val is None and d.recall_at_5 is not None and d.recall_at_5 > 0:
                    val = float(d.recall_at_5) * 100
                bucket[key] = round(val, 1) if val is not None else 0.0
    except Exception as exc:
        logger.warning("命中率月趋势查询失败 error={}", exc)

    values = [bucket.get((y, m), 0.0) for y, m in months]
    return {"months": labels, "values": values}


async def _ticket(db: AsyncSession) -> list[dict]:
    """工单状态分布饼图"""
    try:
        stmt = select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        result = await db.execute(stmt)
        raw = {row[0]: int(row[1]) for row in result.all()}
    except Exception as exc:
        logger.warning("工单状态聚合失败 error={}", exc)
        raw = {}

    status_map = {
        "pending": "待处理",
        "processing": "处理中",
        "resolved": "已完成",
        "closed": "已取消",
    }
    return [
        {"name": status_map.get(s, s), "value": c}
        for s, c in raw.items()
    ]


async def _rag(db: AsyncSession) -> dict:
    """RAG 知识问答：最近一次纯 RAG 评测的检索/生成指标 + 知识库规模 + 回答引用率"""
    def pct(v) -> float | None:
        return round(float(v) * 100, 1) if v is not None else None

    retrieval: list[dict] = []
    generation: list[dict] = []
    eval_info: dict | None = None
    try:
        # 纯 RAG 评测才写 recall_at_5；只取需要的列，不拉 result_json
        row = (await db.execute(
            select(
                RagEvalResult.id,
                RagEvalResult.total_queries,
                RagEvalResult.recall_at_1,
                RagEvalResult.recall_at_3,
                RagEvalResult.recall_at_5,
                RagEvalResult.mrr,
                RagEvalResult.keyword_hit_rate,
                RagEvalResult.faithfulness,
                RagEvalResult.answer_relevance,
                RagEvalResult.answer_correctness,
                RagEvalResult.bad_case_count,
                RagEvalResult.gen_bad_case_count,
                RagEvalResult.created_at,
            )
            .where(RagEvalResult.recall_at_5 > 0)
            .order_by(RagEvalResult.id.desc())
            .limit(1)
        )).first()
        if row is not None:
            retrieval = [
                {"key": "recall_at_1", "label": "Recall@1", "value": pct(row.recall_at_1)},
                {"key": "recall_at_3", "label": "Recall@3", "value": pct(row.recall_at_3)},
                {"key": "recall_at_5", "label": "Recall@5", "value": pct(row.recall_at_5)},
                {"key": "mrr", "label": "MRR", "value": pct(row.mrr)},
                {"key": "keyword_hit_rate", "label": "关键词命中率", "value": pct(row.keyword_hit_rate)},
            ]
            generation = [
                {"key": "faithfulness", "label": "忠实度", "value": pct(row.faithfulness)},
                {"key": "answer_relevance", "label": "回答相关性", "value": pct(row.answer_relevance)},
                {"key": "answer_correctness", "label": "回答正确性", "value": pct(row.answer_correctness)},
            ]
            evaluated_at = row.created_at
            # 该表 created_at 由列默认值 utcnow 写入，展示时转成本地时间
            if evaluated_at is not None:
                evaluated_at = evaluated_at.replace(tzinfo=timezone.utc).astimezone()
                evaluated_at = evaluated_at.strftime("%Y-%m-%d %H:%M")
            eval_info = {
                "id": row.id,
                "total_queries": int(row.total_queries or 0),
                "bad_case_count": int(row.bad_case_count or 0),
                "gen_bad_case_count": int(row.gen_bad_case_count or 0),
                "evaluated_at": evaluated_at,
            }
    except Exception as exc:
        logger.warning("RAG 评测指标读取失败 error={}", exc)

    kb: dict = {"docs": 0, "ready_docs": 0, "chunks": 0, "categories": 0, "file_types": []}
    citation: dict = {"total": 0, "cited": 0, "rate": 0.0}
    try:
        doc_rows = (await db.execute(
            select(KnowledgeDoc.status, func.count(KnowledgeDoc.id), func.sum(KnowledgeDoc.chunk_count))
            .group_by(KnowledgeDoc.status)
        )).all()
        for status, cnt, chunks in doc_rows:
            kb["docs"] += int(cnt)
            kb["chunks"] += int(chunks or 0)
            if status == "ready":
                kb["ready_docs"] = int(cnt)
        kb["categories"] = int((await db.execute(select(func.count(KnowledgeCategory.id)))).scalar_one() or 0)
        kb["file_types"] = [
            {"name": str(t).upper(), "value": int(c)}
            for t, c in (await db.execute(
                select(KnowledgeDoc.file_type, func.count(KnowledgeDoc.id))
                .group_by(KnowledgeDoc.file_type)
            )).all()
        ]

        # 引用率：带来源引用的助手回答 / 全部助手回答
        total = (await db.execute(
            select(func.count(ChatMessage.id)).where(ChatMessage.role == "assistant")
        )).scalar_one() or 0
        cited = (await db.execute(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.role == "assistant",
                func.json_length(ChatMessage.citations) > 0,
            )
        )).scalar_one() or 0
        citation = {
            "total": int(total),
            "cited": int(cited),
            "rate": round(cited * 100 / total, 1) if total else 0.0,
        }
    except Exception as exc:
        logger.warning("知识库/引用统计失败 error={}", exc)

    return {
        "retrieval": retrieval,
        "generation": generation,
        "evalInfo": eval_info,
        "kb": kb,
        "citation": citation,
    }


@router.get("/stats")
async def dashboard_stats(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """工作台首页所有数据（实时聚合）。"""
    stat_cards = await _stat_cards(db)
    trend = await _trend(db)
    intent = await _intent(db)
    hit = await _hit(db)
    ticket = await _ticket(db)
    rag = await _rag(db)

    return success(data={
        "statCards": stat_cards,
        "trend": trend,
        "intent": intent,
        "hit": hit,
        "ticket": ticket,
        "rag": rag,
    })
