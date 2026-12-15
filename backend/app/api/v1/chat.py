"""会话中心 API：MySQL 会话/消息持久化与 Agent SSE 流。"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.database import AsyncSessionLocal, get_db
from app.core.exceptions import BizError, NotFoundError
from app.core.logging import get_logger
from app.core.response import success
from app.core.timezone import format_iso as _iso
from app.core.sse import format_sse, with_heartbeat
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.user import User
from app.models.schemas.chat import (
    CreateChatSessionRequest,
    FeedbackRequest,
    SendMessageRequest,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["会话中心"])

# ---- 过期数据清理：每小时最多跑一次，fire-and-forget ----
_LAST_CLEANUP_TS = 0.0

async def _periodic_cleanup() -> None:
    """清理过期数据，避免 DB / 磁盘占用持续增长。

    清理策略：
    1. 纯消息 >30 天的 ChatMessage（保留有 artifacts / feedback 的）
    2. 空壳会话：ChatSession 没任何 ChatMessage 且 >7 天没更新
    3. 孤立 PDF：storage/quotes/ 里有 .pdf 文件但 biz_quote.pdf_url 全表无引用
    """
    global _LAST_CLEANUP_TS
    now = time.time()
    if now - _LAST_CLEANUP_TS < 3600:  # 节流：1h 最多一次
        return
    _LAST_CLEANUP_TS = now

    try:
        from pathlib import Path
        from sqlalchemy import func

        from datetime import timedelta

        async with AsyncSessionLocal() as db:
            cutoff_30d = datetime.utcnow() - timedelta(days=30)

 # 1. 删除 30 天前无价值的老消息（没有 artifacts 也没有 feedback 也没有 citations 的纯文本）
            old_msgs = (await db.scalars(
                select(ChatMessage).where(
                    ChatMessage.created_at < cutoff_30d,
                    ChatMessage.artifacts.is_(None),
                    ChatMessage.citations.is_(None),
                    ChatMessage.feedback.is_(None),
                )
            )).all()
            if old_msgs:
                ids = [m.id for m in old_msgs]
                await db.execute(delete(ChatMessage).where(ChatMessage.id.in_(ids)))
                logger.info("清理过期 ChatMessage %d 条", len(ids))

 # 2. 删除空壳会话（7 天没更新且没有任何消息）
            cutoff_7d = datetime.utcnow() - timedelta(days=7)
            stmt = (
                select(ChatSession.id)
                .outerjoin(ChatMessage, ChatMessage.session_id == ChatSession.id)
                .where(ChatSession.updated_at < cutoff_7d)
                .group_by(ChatSession.id)
                .having(func.count(ChatMessage.id) == 0)
            )
            empty_sessions = (await db.execute(stmt)).all()
            empty_ids = [row[0] for row in empty_sessions]
            if empty_ids:
                await db.execute(delete(ChatSession).where(ChatSession.id.in_(empty_ids)))
                logger.info("清理空壳 ChatSession %d 条", len(empty_ids))

            await db.commit()

 # 3. 孤立 PDF 清理（不在 DB 的 biz_quote.pdf_url 里引用的 .pdf 文件）
        pdf_dir = Path(__file__).resolve().parent.parent.parent.parent / "storage" / "quotes"
        if pdf_dir.exists():
            from sqlalchemy import text as _text
            async with AsyncSessionLocal() as db:
                result = await db.execute(_text("SELECT DISTINCT pdf_url FROM biz_quote WHERE pdf_url IS NOT NULL AND pdf_url != ''"))
                referenced = {row[0] for row in result.fetchall()}
            all_pdfs = {p.name for p in pdf_dir.glob("Q*.pdf")}
            orphan = all_pdfs - {Path(u).name for u in referenced if u}
            for fname in orphan:
                try:
                    (pdf_dir / fname).unlink()
                except OSError:
                    pass
            if orphan:
                logger.info("清理孤立 PDF %d 个", len(orphan))

    except Exception as exc:  # noqa: BLE001 — 清理不应该影响主链路
        logger.warning("定时清理跳过 error_type={}", type(exc).__name__)

def _maybe_trigger_cleanup() -> None:
    """在高频接口上 fire-and-forget 触发清理。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(_periodic_cleanup())

def _session_view(session: ChatSession) -> dict:
    return {
        "id": session.id,
        "title": session.title,
        "time": fmt.format_time(session.updated_at),
        "resolved": session.status == "closed",
        "status": session.status,
    }

async def _owned_session(
    db: AsyncSession, session_id: int, user_id: int
) -> ChatSession:
    session = await db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
        )
    )
    if not session:
        raise NotFoundError("会话不存在")
    return session

@router.get("/sessions")
async def list_sessions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    _maybe_trigger_cleanup()  # 高频入口触发定期清理
    rows = (
        await db.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
            .limit(100)
        )
    ).all()
    return success(data=[_session_view(session) for session in rows])

@router.post("/sessions")
async def create_session(
    payload: CreateChatSessionRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    title = (payload.title if payload else "新会话").strip() or "新会话"
    session = ChatSession(user_id=user.id, title=title[:255], status="active")
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return success(data=_session_view(session), message="会话已创建")

@router.get("/sessions/{session_id}")
async def get_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _owned_session(db, session_id, user.id)
    return success(data=_session_view(session))

@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _owned_session(db, session_id, user.id)
    await db.execute(delete(ChatMessage).where(ChatMessage.session_id == session.id))
    await db.delete(session)
    await db.commit()
    return success(message="会话已删除")

@router.get("/sessions/{session_id}/messages")
async def list_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _owned_session(db, session_id, user.id)
    rows = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.asc())
        )
    ).all()
    return success(
        data=[
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "citations": message.citations or [],
                "trace": message.agent_trace or [],
                "artifacts": message.artifacts or [],   # Agent 结构化产物（报价单卡片等）
                "created_at": _iso(message.created_at),
            }
            for message in rows
        ]
    )

@router.post("/feedback")
async def feedback(
    payload: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    msg = await db.get(ChatMessage, payload.message_id)
    if not msg:
        raise NotFoundError("消息不存在")
    await _owned_session(db, msg.session_id, user.id)
    msg.feedback = {"rating": payload.rating, "comment": payload.comment, "user_id": user.id}
    await db.commit()
    return success(message="反馈已记录")

def _decode_sse(raw: str) -> tuple[str, dict]:
    event = "message"
    data: dict = {}
    for line in raw.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            try:
                data = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                data = {}
    return event, data

@router.post("/stream")
async def stream_chat(
    request: Request,
    payload: SendMessageRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """将用户消息先持久化，再调用现有 Agent 并持久化流式回复。"""
    content = payload.content.strip()
    if not content:
        raise BizError("消息内容不能为空")

    if payload.session_id is None:
        session = ChatSession(user_id=user.id, title=content[:48], status="active")
        db.add(session)
        await db.flush()
    else:
        session = await _owned_session(db, payload.session_id, user.id)
        if session.status == "closed":
            raise BizError("该会话已结束，请创建新会话继续咨询")

    if session.title == "新会话":
        session.title = content[:48]
    session.status = "active"
    user_message = ChatMessage(session_id=session.id, role="user", content=content)
    db.add(user_message)
    await db.flush()
    session_id = session.id
    user_message_id = user_message.id

    history_rows = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id, ChatMessage.id != user_message_id)
            .order_by(ChatMessage.id.desc())
            .limit(12)
        )
    ).all()
    history = [
        {"role": item.role, "content": item.content}
        for item in reversed(history_rows)
        if item.role in {"user", "assistant"}
    ]
    await db.commit()

    async def event_gen() -> AsyncIterator[str]:
        from app.core.task_registry import get_task_registry

        answer_parts: list[str] = []
        citations: list[dict] = []
        trace: list[dict] = []
        artifacts: list[dict] = []
        done_payload: dict = {"done": True}
        persisted = False
        reg = get_task_registry()
        current_task = asyncio.current_task()
        reg.register(str(session_id), current_task, user.id)

        async def persist_answer() -> int | None:
            nonlocal persisted
            if persisted:
                return None
            persisted = True
            answer = "".join(answer_parts).strip()
            # 只要有文字回复或结构化产物(artifacts)就持久化 assistant 消息。
            # install_agent 的 variant_planner 等模式只产出 artifact、answer 为空，
            # 若因 answer 为空而跳过持久化，用户已看到的方案卡片会在切会话/刷新后丢失。
            if not answer and not artifacts:
                return None
            if not answer:
                answer = "已为您生成配置方案，请查看下方卡片。"
            async with AsyncSessionLocal() as session_db:
                async with session_db.begin():
                    owned = await session_db.scalar(
                        select(ChatSession).where(
                            ChatSession.id == session_id,
                            ChatSession.user_id == user.id,
                        )
                    )
                    if not owned:
                        return None
                    message = ChatMessage(
                        session_id=session_id,
                        role="assistant",
                        content=answer,
                        citations=citations,
                        agent_trace=trace,
                        artifacts=artifacts if artifacts else None,
                    )
                    session_db.add(message)
                    owned.updated_at = datetime.now()
                    await session_db.flush()
                    return message.id

        yield format_sse(
            {"session_id": session_id, "user_message_id": user_message_id}, event="start"
        )
        try:
            from app.agent.graph import run_agent_stream

            compiled_graph = getattr(request.app.state, "compiled_graph", None)

            async for raw in run_agent_stream(
                content,
                user_id=user.id,
                session_id=session_id,
                history=history,
                mode=payload.mode,
                compiled_graph=compiled_graph,
            ):
                # ★ 每事件前检查跨实例取消信号
                if await reg.is_cancelled(str(session_id)):
                    raise asyncio.CancelledError()

                event, data = _decode_sse(raw)
                if event == "token":
                    answer_parts.append(str(data.get("delta") or ""))
                elif event == "citations":
                    citations = data.get("citations") or []
                elif event == "agent_trace":
                    trace.append({"node": data.get("node"), "detail": data.get("detail") or {}})
                elif event == "artifact":
                    artifacts.append(dict(data))   # 收集 Agent 结构化产物（报价单卡片）
                elif event == "done":
                    done_payload = data
                    # 合并 done payload 里的 trace（可能只有最后节点的增量），
                    # 保留 SSE agent_trace 事件已累积的完整 trace（含 planner_agent）
                    done_trace = data.get("trace")
                    if isinstance(done_trace, list):
                        existing = {t.get("node") for t in trace if isinstance(t, dict)}
                        for t in done_trace:
                            if isinstance(t, dict) and t.get("node") not in existing:
                                trace.append(t)
                    continue
                yield raw

            assistant_id = await persist_answer()
            done_payload["assistant_message_id"] = assistant_id
            yield format_sse(done_payload, event="done")
        except asyncio.CancelledError:
            await asyncio.shield(persist_answer())
            yield format_sse({"message": "已取消"}, event="error")
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("Agent 对话失败 session_id={}: {}", session_id, exc)
            # Do not store a partial provider stream as a complete assistant answer.
            answer_parts.clear()
            await persist_answer()
            yield format_sse({"message": "客服暂时无法回复，请稍后重试"}, event="error")
        finally:
            reg.unregister(str(session_id))

    return StreamingResponse(
        with_heartbeat(event_gen()),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/cancel")
async def cancel_stream(
    session_id: str = Query(..., description="要取消的会话 session_id"),
    user: User = Depends(get_current_user),
):
    """★ 2026-12-15：取消指定 session 的 SSE 流。

    跨实例工作（Redis cancel flag），本机 task 直接 cancel。
    Redis 不可用时降级为本机 cancel（手动部署单实例完全够用）。
    """
    from app.core.task_registry import get_task_registry

    reg = get_task_registry()
    ok = await reg.cancel(session_id, user_id=user.id)
    if ok:
        return success(message="已发送取消信号")
    raise BizError("无权取消此会话（或会话不属于当前用户）")
