"""Agent 状态定义（LangGraph StateGraph 的 state schema）。

对应方案 6.1 状态机的全部中间字段。
"""
from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # 输入
    query: str
    requested_mode: str
    session_id: str
    user_id: int | str
    history: list[dict]

    # 意图识别
    intent: str
    intent_confidence: float

    # 检索
    rewritten_queries: list[str]
    retrieved_chunks: list[dict]
    fused_chunks: list[dict]
    reranked_chunks: list[dict]
    relevance_passed: bool

    # 槽位
    slots: dict[str, Any]
    slots_complete: bool
    clarifying_question: str

    # 工具调用
    tool_name: str
    tool_args: dict[str, Any]
    tool_result: dict[str, Any]

    # 人审确认（写操作）
    needs_confirm: bool
    confirmed: bool

    # 生成
    answer: str
    citations: list[dict]

    # 转人工
    transferred: bool
    transfer_reason: str

    # 执行链路（前端时间线渲染）
    trace: list[dict]
    error: str
