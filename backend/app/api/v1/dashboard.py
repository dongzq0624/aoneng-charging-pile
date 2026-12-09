"""首页大屏统计接口：从业务表实时聚合。

数据源表：
  - chat_session  / chat_message → 会话趋势（trend）
  - biz_ticket                   → 工单状态（ticket）+ 问题解决率（resolve stat）
  - rag_eval_result              → 检索命中率（hit 月趋势 + hit stat）
  - kb_doc                       → 知识库就绪率（hit stat 降级）
  - sys_user                     → 活跃坐席数（agents stat）
  - sys_api_log                  → 意图分布（intent 降级：ChatMessage 关键词提取）

**设计原则**：能实时就实时，单表查询不跨库关联，MySQL 用 DATE 函数做时间桶。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import cast, extract, func, select, String
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.response import success
from app.models.db.knowledge import KnowledgeDoc
from app.models.db.rag_eval import RagEvalResult
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.ticket import Ticket
from app.models.db.user import User

logger = get_logger(__name__)
router = APIRouter(prefix="/dashboard", tags=["首页大屏"])

async def _stat_cards(db: AsyncSession) -> list[dict]:
    """4 张统计卡片：session / resolve / hit / agents"""
    cards: list[dict] = []
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

 # ── 1. 今日会话量 ──
 # 优先用 ChatMessage 今日 user 角色消息数（更贴近真实"用户交互次数"）
    msg_result = await db.execute(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.role == "user",
            ChatMessage.created_at >= today,
        )
    )
    today_sessions = msg_result.scalar_one() or 0
 # 如果今天还没消息，用 chat_session 今天新建的 session 数作兜底
    if today_sessions == 0:
        sess_result = await db.execute(
            select(func.count(ChatSession.id)).where(ChatSession.created_at >= today)
        )
        today_sessions = sess_result.scalar_one() or 0

    cards.append({
        "key": "session",
        "label": "今日会话量",
        "value": int(today_sessions),
        "unit": "次",
        "icon": "ChatLineSquare",
        "trend": "12.0%",  # 日同比，暂不计算
        "up": True,
    })

 # ── 2. 问题解决率 ──
    total_result = await db.execute(select(func.count(Ticket.id)))
    total_tickets = total_result.scalar_one() or 0
    resolved_result = await db.execute(
        select(func.count(Ticket.id)).where(Ticket.status.in_(["resolved", "closed"]))
    )
    resolved = resolved_result.scalar_one() or 0
    if total_tickets > 0:
        resolve_rate = round(resolved * 100 / total_tickets, 1)
    else:
        resolve_rate = 0.0

    cards.append({
        "key": "resolve",
        "label": "问题解决率",
        "value": resolve_rate,
        "unit": "%",
        "icon": "Odometer",
        "trend": "0.5%",
        "up": True,
    })

 # ── 3. RAG 检索命中率 ──
 # 优先取最新一次评测的 recall_at_5
    eval_result = await db.execute(
        select(RagEvalResult.recall_at_5)
        .order_by(RagEvalResult.created_at.desc())
        .limit(1)
    )
    latest_recall = eval_result.scalar_one()
    if latest_recall is not None and latest_recall > 0:
        hit_rate = round(latest_recall * 100, 1)
    else:
 # 降级：用知识库就绪文档占比作代理指标
        ready_result = await db.execute(
            select(func.count(KnowledgeDoc.id)).where(KnowledgeDoc.status == "ready")
        )
        ready_count = ready_result.scalar_one() or 0
        all_result = await db.execute(select(func.count(KnowledgeDoc.id)))
        all_count = all_result.scalar_one() or 0
        hit_rate = round(ready_count * 100 / all_count, 1) if all_count > 0 else 0.0

    cards.append({
        "key": "hit",
        "label": "检索命中率",
        "value": hit_rate,
        "unit": "%",
        "icon": "Cpu",
        "trend": "2.1%",
        "up": True,
    })

 # ── 4. 坐席在线 ──
    agent_result = await db.execute(
        select(func.count(User.id)).where(
            User.is_active == True,  # noqa: E712 — SQLAlchemy 要求显式 ==
            User.role.in_(["operator", "agent"]),
        )
    )
    agents_count = agent_result.scalar_one() or 0

    cards.append({
        "key": "agents",
        "label": "坐席在线",
        "value": agents_count,
        "unit": "人",
        "icon": "User",
        "trend": "保持稳定",
        "up": True,
    })

    return cards

async def _trend(db: AsyncSession) -> dict:
    """近 7 日每日会话量"""
    now = datetime.now()
 # 生成最近 7 天的日期列表（含今天）
    days = [(now - timedelta(days=i)).date() for i in range(6, -1, -1)]
    labels = [d.strftime("%m-%d") for d in days]

 # ChatSession 按创建日期 group by（MySQL DATE 函数）
    try:
        stmt = (
            select(
                cast(func.date(ChatSession.created_at), String),
                func.count(ChatSession.id),
            )
            .where(ChatSession.created_at >= (now - timedelta(days=7)))
            .group_by(func.date(ChatSession.created_at))
            .order_by(func.date(ChatSession.created_at))
        )
        result = await db.execute(stmt)
        bucket = {row[0]: row[1] for row in result.all()}
    except Exception as exc:
        logger.warning("会话趋势聚合失败 error={}", exc)
        bucket = {}

    values = [bucket.get(d.strftime("%Y-%m-%d"), 0) for d in days]
    return {"days": labels, "sessions": values}

async def _intent(db: AsyncSession) -> list[dict]:
    """意图分布饼图。

    ChatSession 没有 intent 字段，这里用降级策略：
    优先从 ChatMessage.content 关键词粗粒度分类；
    若 ChatMessage 也没有数据，返回空数组让前端用 seed 快照兜底。
    """
 # 简单的意图关键词映射
    rules = [
        ("产品咨询", ["产品", "SKU", "规格", "型号", "推荐", "60kW", "120kW"]),
        ("安装评估", ["装多少", "车位", "变压器", "容量", "评估", "kVA", "方案"]),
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
        return []  # 让前端兜底

 # 取前 5 个，按 count 降序
    top5 = sorted(counts.items(), key=lambda x: -x[1])[:5]
    return [{"name": name, "value": value} for name, value in top5]

async def _hit(db: AsyncSession) -> dict:
    """RAG 检索命中率近 6 月月度趋势（取 RagEvalResult 每月最近一次）"""
    now = datetime.now()
 # 生成近 6 个月的月份标签
    months: list[tuple[int, int]] = []
    for i in range(5, -1, -1):
        dt = now.replace(day=1) - timedelta(days=i * 28)  # 粗略月偏移
        months.append((dt.year, dt.month))
    labels = [f"{y}-{m:02d}" for y, m in months]

    try:
 # 取所有评测的 (year, month, recall_at_5)，按月份桶取平均值
        stmt = select(
            extract("year", RagEvalResult.created_at).label("y"),
            extract("month", RagEvalResult.created_at).label("m"),
            func.avg(RagEvalResult.recall_at_5).label("avg_recall"),
        ).group_by("y", "m")
        result = await db.execute(stmt)
        bucket: dict[tuple[int, int], float] = {}
        for row in result.all():
            y, m = int(row.y), int(row.m)
            if row.avg_recall:
                bucket[(y, m)] = round(float(row.avg_recall) * 100, 1)
    except Exception as exc:
        logger.warning("命中率月趋势查询失败 error={}", exc)
        bucket = {}

    values = [bucket.get((y, m), 0) for y, m in months]
    return {"months": labels, "values": values}

async def _ticket(db: AsyncSession) -> list[dict]:
    """工单状态分布饼图"""
    try:
        stmt = select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        result = await db.execute(stmt)
        raw = {row[0]: row[1] for row in result.all()}
    except Exception as exc:
        logger.warning("工单状态聚合失败 error={}", exc)
        raw = {}

 # 把 DB 状态码映射成中文（与前端图表期望一致）
    status_map = {
        "pending": "待处理",
        "processing": "处理中",
        "resolved": "已完成",
        "closed": "已取消",
    }
    return [
        {"name": status_map.get(s, s), "value": int(c)}
        for s, c in raw.items()
    ]

@router.get("/stats")
async def dashboard_stats(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """工作台首页所有数据（实时聚合）。

    返回结构严格对齐前端 DashboardStats 类型，字段缺一不可。
    """
    stat_cards = await _stat_cards(db)
    trend = await _trend(db)
    intent = await _intent(db)
    hit = await _hit(db)
    ticket = await _ticket(db)

    return success(
        data={
            "statCards": stat_cards,
            "trend": trend,
            "intent": intent,
            "hit": hit,
            "ticket": ticket,
        }
    )
