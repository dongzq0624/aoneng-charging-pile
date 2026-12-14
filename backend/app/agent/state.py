"""Agent 状态定义（多 Agent DAG · 14 字段）。

LangGraph reducer 规则：
- 默认：节点返回的新值 **覆盖** 旧值（override）
- Annotated[list, operator.add]：节点返回的 list **追加** 到旧值（merge）
- total=False：TypedDict 字段可选，图初始化 state 时只填必需项即可

=== 5 Agent 拓扑 ===
planner_agent → 意图识别 + 槽位提取
install_agent → 确定性容量评估 → capacity_report
quote_agent   → SKU 匹配 + 报价生成 → product_list / quote_card
clarify_agent → 槽位缺失追问
knowledge_agent → RAG 旁路
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    # ── 输入（图初始化时必填）──────────────────────────────────────
    query: str
    session_id: str
    user_id: int | str
    history: Annotated[list[dict], operator.add]  # LangGraph append reducer
    disable_semantic_cache: bool
    include_eval_evidence: bool

    # ── 意图识别（planner_agent 写入）───────────────────────────────
    intent: str                       # 4 种 canonical：knowledge_qa / install / quote / install_then_quote
    intent_confidence: float
    intent_detail: dict[str, Any]

    # ── 槽位（planner_agent 预提取；各 Agent 校验/补充）───────────────
    slots: dict[str, Any]             # { transformer_kva, parking_spots, Pother, device_power_kw, ... }
    slot_query: str                   # planner 合并 history 后的槽位解析文本（供下游 quote 多轮补槽）
    missing_slots: list[str]          # 缺失槽位名（用于 clarify_node 追问）

    # ── InstallAgent 输出：容量评估报告 ─────────────────────────────
    capacity_report: dict[str, Any]   # { p_limit_kW, n_max_by_category, plans[], calc_process }

    # ── QuoteAgent 输出：可用 SKU 列表 ──────────────────────────────
    sku_list: list[dict[str, Any]]    # [{ kw, category, skus:[{sku,name,price_cents,qty}] }]

    # ── QuoteAgent 输入：用户确认的 SKU ─────────────────────────────
    selected_skus: list[dict[str, Any]]  # [{ sku:"xxx", qty:N }]

    # ── 结构化产物（各 Agent emit，SSE artifact 事件消费）──────────────
    artifact: dict[str, Any]          # type: capacity_report / product_list / quote_card / clarify

    # ── 生成（各 Agent generate 写入）───────────────────────────────
    answer: str
    retrieval_evidence: dict[str, Any]
    citations: list[dict]             # 仅 knowledge 有
    error: str                        # 异常兜底

    # ── 执行链路（LangGraph reducer 自动累加）────────────────────────
    trace: Annotated[list[dict], operator.add]
