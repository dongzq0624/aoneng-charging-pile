"""会话中心接口：会话列表、消息、SSE 流式对话、反馈上报。

SSE 契约（与前端 fetch-event-source 对齐）：
  POST /api/chat/stream   Content-Type: text/event-stream
  事件流：start → agent_trace → token* → citations → done / error
  心跳：: ping（每 15s）
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import formatters as fmt
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.response import success
from app.core.sse import format_sse, with_heartbeat
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.user import User
from app.models.schemas.chat import (
    ChatMessageOut,
    ChatSessionOut,
    FeedbackRequest,
    SendMessageRequest,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["会话中心"])


@router.get("/sessions")
async def list_sessions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .order_by(ChatSession.created_at.desc())
            .limit(50)
        )
    ).all()
    return success(
        data=[
            {
                "id": s.id,
                "title": s.title,
                "time": fmt.format_time(s.created_at),
                "resolved": s.status == "closed",
                "status": s.status,
            }
            for s in rows
        ]
    )


@router.get("/sessions/{session_id}/messages")
async def list_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
        )
    ).all()
    return success(
        data=[
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "citations": m.citations or [],
                "trace": m.agent_trace or [],
            }
            for m in rows
        ]
    )


@router.post("/feedback")
async def feedback(
    payload: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    msg = await db.get(ChatMessage, payload.message_id)
    if msg:
        msg.feedback = {"rating": payload.rating, "comment": payload.comment, "user_id": user.id}
        await db.commit()
    return success(message="反馈已记录")


async def _mock_stream(content: str) -> AsyncIterator[str]:
    """骨架降级流式：模拟 LangGraph stream_mode=updates 的事件序列。

    生产环境替换为 agent.graph.run_stream()（双轨制：编排器优先，失败回退此处）。
    """
    session_id = f"skel-{int(time.time())}"
    yield format_sse({"session_id": session_id}, event="start")
    # Agent 执行链路（前端 AgentTrace 时间线）
    for node, detail in [
        ("intent", {"intent": "knowledge_qa", "confidence": 0.92}),
        ("retrieve", {"chunks": 3, "top_score": 0.78}),
        ("rerank", {"top_score": 0.71, "passed": True}),
        ("generate", {"model": "deepseek-chat"}),
    ]:
        yield format_sse({"node": node, "detail": detail, "ts": time.time()}, event="agent_trace")
        await asyncio.sleep(0.15)
    # 流式 token
    for i in range(0, len(content), 4):
        yield format_sse({"delta": content[i : i + 4]}, event="token")
        await asyncio.sleep(0.03)
    # 引用来源
    yield format_sse(
        {
            "citations": [
                {"doc": "充电桩安装指南.pdf", "section": "3.2 电表容量要求", "page": 12},
                {"doc": "产品规格书-V2.pdf", "section": "技术参数", "page": 5},
            ]
        },
        event="citations",
    )
    yield format_sse({"done": True}, event="done")


@router.post("/stream")
async def stream_chat(payload: SendMessageRequest, user: User = Depends(get_current_user)):
    """SSE 流式对话端点。"""
    answer = (
        f"您好，关于「{payload.content}」，根据知识库检索结果："
        "建议您先确认车位电表容量不低于 7kW，再核查物业许可与接地条件。"
        "以上信息来源于安装指南与产品规格书，供参考。"
    )

    async def event_gen() -> AsyncIterator[str]:
        # 双轨制：优先调用真实 Agent 编排，失败/未安装时降级为 mock 流
        try:
            from app.agent.graph import run_agent_stream  # 延迟导入，避免骨架启动强依赖

            async for evt in run_agent_stream(payload.content, user_id=user.id):
                yield evt
            return
        except Exception as e:  # noqa: BLE001
            logger.warning("Agent 编排不可用，降级为 mock 流: {}", e)
        async for evt in _mock_stream(answer):
            yield evt

    return StreamingResponse(
        with_heartbeat(event_gen()),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
