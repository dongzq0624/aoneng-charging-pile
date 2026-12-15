"""RAG 观测看板统计接口。

从 api_log / chat_message / chat_session / kb_doc / kb_chunk 聚合
RAG 全链路的调用链、指标、耗时、效果数据，供前端观测看板消费。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, time

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.response import success
from app.core.timezone import format_iso as fmt_time
from app.models.db.api_log import ApiLog
from app.models.db.knowledge import KnowledgeChunk, KnowledgeDoc
from app.models.db.session import ChatMessage
from app.models.db.user import User

router = APIRouter(prefix="/rag-observability", tags=["观测看板"])

def _json_extract_first(sqlalchemy_stmt, path: str):
    """JSON 字段第一个元素的 text 提取（MySQL 用 JSON_EXTRACT + JSON_UNQUOTE）。"""
    return func.json_unquote(func.json_extract(sqlalchemy_stmt, path))


def _day_window_start(days: int) -> datetime:
    """自然日窗口起点：days=1 → 今日 00:00 起；days=N → 近 N 个自然日（含今日）。

    避免滑动 24h 窗口导致「今日」展示出昨天下午的数据。
    """
    today_start = datetime.combine(datetime.now().date(), time.min)
    return today_start - timedelta(days=max(0, days - 1))

# --------------------------------------------------------------------------- #
# 1. 顶部统计卡片：总对话数、平均检索耗时、平均生成耗时、引用覆盖率
# --------------------------------------------------------------------------- #

@router.get("/overview")
async def rag_overview(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    days: int = Query(default=7, ge=1, le=30, description="统计窗口天数"),
    module: str = Query(default="all", description="按流程分流过滤：all/rag/agent"),
):
    """顶部概览卡片。

    - all:   全量（兼容旧调用）
    - rag:   只统计 RAG 知识问答类消息
    - agent: 只统计 Agent 编排类消息（容量评估 / 报价 / 澄清）

    module 分流口径：基于 ChatMessage.agent_trace 的 flow 字段映射（知识问答(RAG) → rag；
    容量评估/报价/容量评估+报价/澄清追问 → agent；其他 → unknown）。
    """
    assert module in {"all", "rag", "agent"}, f"module must be all/rag/agent, got {module}"
    since = _day_window_start(days)
    trace_rows = (
        await db.execute(
            select(ChatMessage.agent_trace, ChatMessage.citations).where(
                ChatMessage.role == "assistant",
                ChatMessage.created_at >= since,
                ChatMessage.agent_trace.isnot(None),
            )
        )
    ).all()

    # ── 按 flow 分桶（与异常表口径一致） ──
    module_stats: dict[str, list[int]] = {"rag": [0, 0], "agent": [0, 0], "unknown": [0, 0]}
    per_module_citations: dict[str, int] = {"rag": 0, "agent": 0, "unknown": 0}
    for trace, citations_json in trace_rows:
        m = _extract_trace_metrics(trace)
        flow = m["flow"]
        ok = not (m["has_failure"] or m["llm_failed"])
        if flow == "知识问答(RAG)":
            bucket = "rag"
        elif flow in {"容量评估", "报价", "容量评估+报价", "澄清追问"}:
            bucket = "agent"
        else:
            bucket = "unknown"
        module_stats[bucket][0] += 1
        if ok:
            module_stats[bucket][1] += 1
        if citations_json is not None:
            per_module_citations[bucket] += 1

    # ── 决定当前返回哪个桶的数据 ──
    if module == "all":
        total = sum(v[0] for v in module_stats.values())
        succ_cnt = sum(v[1] for v in module_stats.values())
        with_citations = sum(per_module_citations.values())
    else:
        total = module_stats[module][0]
        succ_cnt = module_stats[module][1]
        with_citations = per_module_citations[module]

    # 知识库体量（全局，不按 module 分）
    doc_count = await db.scalar(select(func.count(KnowledgeDoc.id)))
    chunk_count = await db.scalar(select(func.count(KnowledgeChunk.id)))
    ready_doc = await db.scalar(
        select(func.count(KnowledgeDoc.id)).where(KnowledgeDoc.status == "ready")
    )

    return success(
        data={
            "window_days": days,
            "module": module,
            "api": {
                "total": total,
                "success": succ_cnt,
                "success_rate": round(succ_cnt / max(1, total), 4),
                # avg_ms：all 口径沿用 ApiLog 全局均值；rag/agent 暂无 module 级耗时口径，置 0
                "avg_ms": 0 if module != "all" else round(float(await db.scalar(
                    select(func.avg(ApiLog.duration_ms)).where(
                        ApiLog.url.like(f"%/api/chat/stream%"), ApiLog.request_time >= since
                    )
                ) or 0), 1),
            },
            "messages": {
                "total": total,       # 带 trace 的消息数（已按 module 过滤）
                "with_trace": total,
                "with_citations": with_citations,
                "citation_rate": round(with_citations / max(1, total), 4),
            },
            "knowledge": {
                "docs_total": int(doc_count or 0),
                "docs_ready": int(ready_doc or 0),
                "chunks": int(chunk_count or 0),
            },
            "api_by_module": {
                key: {
                    "total": val[0],
                    "success": val[1],
                    "success_rate": round(val[1] / max(1, val[0]), 4),
                }
                for key, val in module_stats.items()
            },
        }
    )

# --------------------------------------------------------------------------- #
# 2. RAG 各阶段真实耗时（从 ChatMessage.agent_trace JSON 的 detail.duration_ms 提取）
# + 质量指标（rerank top_score 分布 / citation 覆盖率）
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
    module: str = Query(default="all", description="按流程分流过滤：all/rag/agent"),
):
    """全链路各阶段真实耗时 + 质量指标（按 module 分流）。

    - rag:   knowledge_agent 主链路（retrieve / rerank / generate）
    - agent: planner → install / quote / clarify 内部子节点
    - all:   两者合并（保留以兼容旧调用）

    各阶段耗时从 ChatMessage.agent_trace JSON 的 detail.duration_ms 提取。
    """
    since = _day_window_start(days)
    assert module in {"all", "rag", "agent"}, f"module must be all/rag/agent, got {module}"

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

 # 两套固定顺序，保证前端指标稳定可见；缺失节点补 0
    RAG_STAGE_ORDER = [
        "retrieve", "rerank", "generate",
        "knowledge_agent",   # knowledge_agent 顶层整体耗时
    ]
    AGENT_STAGE_ORDER = [
        "planner_agent",
        "install_agent.validate", "install_agent.engine", "install_agent.report", "install_agent",
        "quote_agent.match_from_slots", "quote_agent.match", "quote_agent.calc", "quote_agent",
        "clarify_agent.text_gen", "clarify_agent",
    ]

    if module == "rag":
        STAGE_ORDER = RAG_STAGE_ORDER
    elif module == "agent":
        STAGE_ORDER = AGENT_STAGE_ORDER
    else:
        STAGE_ORDER = RAG_STAGE_ORDER + AGENT_STAGE_ORDER

 # 各阶段耗时收集
    stage_durations: dict[str, list[float]] = {}
    rerank_scores: list[float] = []
    low_recall_count = 0       # top_score < 0.6 且 ≥ 0.5（拒答邻区）
    reject_count = 0           # top_score < 0.5（拒答）
    citation_count = 0
    message_count = 0

 # ── 引用有效性聚合（generate 节点 trace 字段） ──
    cite_effective_rate_vals: list[float] = []   # 有效引用率（仅针对有硬数字的回答）
    cite_hard_total_sum = 0                       # 回答中硬数字总数（加权平均用分母）
    cite_hard_matched_sum = 0                     # 被引用匹配到的硬数字数
    cite_with_hard_numbers = 0                    # 有硬数字且做了校验的消息数
    cite_no_hard_numbers = 0                      # 跳过校验的消息数（开放式问答无硬数字）

    for trace, citations_json in rows:
        if not trace or not isinstance(trace, list):
            continue

     # 先用 _extract_trace_metrics 拿到 flow → 映射到 module 桶
        m = _extract_trace_metrics(trace)
        trace_module = _flow_to_module(m["flow"])
        if module != "all" and trace_module != module:
            continue

        message_count += 1

     # 遍历 trace 条目，累积当前这条消息的 duration，再按 node 聚合
        for entry in trace:
            if not isinstance(entry, dict):
                continue
            node = entry.get("node")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict):
                continue

            if node == "meta":
                continue

            dur = detail.get("duration_ms")
            if dur is not None and isinstance(dur, (int, float)):
                stage_durations.setdefault(node, []).append(float(dur))

            if node == "rerank":
                score = detail.get("top_score")
                if score is not None and isinstance(score, (int, float)):
                    s = float(score)
                    rerank_scores.append(s)
                    if s < 0.5:
                        reject_count += 1
                    elif s < 0.6:
                        low_recall_count += 1

            if node == "generate":
                # 引用有效性校验字段（generate.py 在 LLM 回答落定后追加）
                _eff = detail.get("citation_effective_rate")
                _ht = detail.get("citation_hard_numbers_total")
                _hm = detail.get("citation_hard_numbers_matched")
                if _ht is None and _eff is None:
                    continue  # fast-path / 旧 trace schema：跳过，不影响弱引用覆盖率
                if _ht and isinstance(_ht, (int, float)) and _ht > 0:
                    cite_hard_total_sum += int(_ht)
                    cite_hard_matched_sum += int(_hm or 0)
                    cite_with_hard_numbers += 1
                else:
                    cite_no_hard_numbers += 1
                if _eff is not None and isinstance(_eff, (int, float)):
                    cite_effective_rate_vals.append(float(_eff))

        if citations_json is not None:
            citation_count += 1

 # 汇总各阶段（按 STAGE_ORDER 固定顺序输出，缺失阶段 count=0）
    stage_summary: list[dict] = []
    for node in STAGE_ORDER:
        vals = sorted(stage_durations.get(node, []))
        if not vals:
            stage_summary.append({
                "node": node,
                "count": 0,
                "avg_ms": 0,
                "p50_ms": 0,
                "p95_ms": 0,
                "max_ms": 0,
            })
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

 # 端到端：只取 graph.py 顶层追加的 Agent 节点 duration_ms（真实 wall-clock）
    # 避免与子节点 trace（retrieve/rerank/generate）累加导致 double-counting
    # 识别特征：node 以 "_agent" 结尾 + detail 含 status 字段（graph.py L215 追加的签名）
    # 兼容：如果没有顶层 Agent trace（极老数据），降级为全部 duration_ms 求和
    e2e_times: list[float] = []
    E2E_SLOW_THRESHOLD_MS = 5000.0   # 充电桩场景：报价/容量评估是强等待任务
    slow_query_count = 0
    for trace, _ in rows:
        if not trace or not isinstance(trace, list):
            continue
        # ⚠️ 必须和上面 stage_durations 循环保持同口径的 module 过滤——
        # 否则 Agent 模块的 e2e_times 会混入 RAG knowledge_agent 的耗时（~2-4s），
        # 导致 Agent e2e 被严重高估（1.7s 实际应该是 0.88s）。
        if module != "all":
            _flow = _extract_trace_metrics(trace).get("flow", "")
            if _flow_to_module(_flow) != module:
                continue
        # 对顶层 _agent 节点按 node 名去重（取最大 duration_ms）。
        # 根因：graph.py L215 + knowledge_agent 自身可能各追加一条同名顶层 trace，
        # duration 几乎相同（差 <1ms），直接累加导致 e2e 翻倍。
        top_by_name: dict[str, float] = {}
        sub_total = 0.0
        for entry in trace:
            if not isinstance(entry, dict):
                continue
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict):
                continue
            dur = detail.get("duration_ms")
            if dur is None or not isinstance(dur, (int, float)):
                continue
            node = entry.get("node", "")
            if isinstance(node, str) and node.endswith("_agent") and "status" in detail:
                d = float(dur)
                if d > top_by_name.get(node, 0):
                    top_by_name[node] = d
            else:
                sub_total += float(dur)
        total = sum(top_by_name.values()) if top_by_name else sub_total
        if total > 0:
            e2e_times.append(total)
            if total > E2E_SLOW_THRESHOLD_MS:
                slow_query_count += 1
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
                "slow_count": slow_query_count,
                "slow_rate": round(slow_query_count / max(1, len(e2e_times)), 4),
                "slow_threshold_ms": E2E_SLOW_THRESHOLD_MS,
            },
            "quality": {
                "rerank_top_score": {
                    "count": len(rerank_scores),
                    "avg": round(sum(rerank_scores) / max(1, len(rerank_scores)), 4) if rerank_scores else 0,
                    "buckets": rerank_buckets,
                },
                "reject_rate": round(reject_count / max(1, len(rerank_scores)), 4),
                "low_recall_rate": round(low_recall_count / max(1, len(rerank_scores)), 4),
                "reject_count": reject_count,
                "low_recall_count": low_recall_count,
                # ── 引用覆盖率（弱口径：citations 字段非空即算） ──
                "citation_rate": round(citation_count / max(1, message_count), 4),
                # ── 有效引用率（强口径：回答中的硬数字是否被引用精确覆盖） ──
                # weighted_rate 以硬数字总条数为权重（比简单 avg 更准）
                "citation_effective": {
                    "validated_count": cite_with_hard_numbers,       # 做了校验的消息数（有硬数字）
                    "skipped_no_hard_numbers": cite_no_hard_numbers, # 跳过校验的消息数（开放式问答）
                    "hard_numbers_total": cite_hard_total_sum,
                    "hard_numbers_matched": cite_hard_matched_sum,
                    "weighted_rate": round(cite_hard_matched_sum / max(1, cite_hard_total_sum), 4) if cite_hard_total_sum else None,
                    "avg_rate": round(sum(cite_effective_rate_vals) / max(1, len(cite_effective_rate_vals)), 4) if cite_effective_rate_vals else None,
                },
            },
            "trend": trend,
        }
    )

# --------------------------------------------------------------------------- #
# 3. Agent 编排业务指标（意图分布 / 槽位填充 / 容量 / 报价成功率）
# --------------------------------------------------------------------------- #

@router.get("/agent-overview")
async def agent_overview(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    days: int = Query(default=7, ge=1, le=30),
):
    """Agent 层业务质量指标（从 ChatMessage.agent_trace 聚合）。

    - routing: 意图分布 / 平均置信度 / 判定来源 / LLM 校验通过率
    - slots: 澄清触发率 / 安装缺槽位率 / 缺失槽位频次 Top
    - capacity: 容量评估通过率 / 计算模式分布 / 平均可装台数 / 场景分布
    - quote: 报价尝试数 / 成功率 / 失败原因 / 自动报价率 / PDF 率 / 平均金额
    """
    since = _day_window_start(days)

    rows = (
        (
            await db.execute(
                select(ChatMessage.agent_trace).where(
                    ChatMessage.role == "assistant",
                    ChatMessage.created_at >= since,
                    ChatMessage.agent_trace.isnot(None),
                ).limit(2000)
            )
        ).all()
    )

    # ── 聚合器 ───────────────────────────────────────────────
    intent_counts: dict[str, int] = {}
    confidence_vals: list[float] = []
    source_counts: dict[str, int] = {}
    llm_verified_true = 0
    llm_verified_total = 0

    missing_slot_counts: dict[str, int] = {}
    install_flows = 0          # 走到 install_agent（validate 或 success）的消息数
    install_missing = 0        # 其中因缺槽位走 validate 的消息数
    clarify_msgs = 0           # 触发 clarify_agent 的消息数

    cap_evaluated = 0
    cap_ok = 0
    calc_mode_counts: dict[str, int] = {}
    n_max_vals: list[float] = []
    scenario_counts: dict[str, int] = {}
    # power_tier × scenario → n_max 分组（用于 N_max 分布柱图）
    n_max_by_power_scenario: dict[str, dict[str, list[float]]] = {}
    # utilization 利用率区间（4 档：超容 / 高 / 健康 / 充裕）
    util_buckets: dict[str, int] = {"over": 0, "high": 0, "healthy": 0, "low": 0}
    # variant_planner 方案推荐倾向
    variant_planner_msgs = 0
    recommended_label_counts: dict[str, int] = {}
    # 槽位热力图：transformer_kva 分段 × parking_spots 分段 → count
    heatmap_tf_bins: dict[str, int] = {}  # "1000-2000" → count
    heatmap_sp_bins: dict[str, int] = {}  # "40-80" → count
    heatmap_combo: dict[tuple, int] = {}  # (tf_bin, sp_bin) → count
    # capacity_pass_fail 详情
    cap_fail_reasons: dict[str, int] = {}

    # quote_agent.match / match_from_slots 是「返回产品推荐、等用户选型」的中间态，
    # 不算报价失败；只有终态失败才计入失败原因。
    QUOTE_PENDING = {"match", "match_from_slots"}
    quote_attempted_msgs = 0   # 触达报价流程的消息（任意 quote_agent* 条目）
    quote_success_msgs = 0     # 生成报价单成功（node 精确等于 quote_agent）
    quote_pending_msgs = 0     # 已返回产品推荐，待用户选型（非失败）
    quote_failed_msgs = 0      # 终态失败
    quote_fail_reasons: dict[str, int] = {}
    quote_amounts: list[float] = []
    quote_auto = 0
    quote_pdf = 0
    quote_sku_counts: list[float] = []

    message_count = 0

    for (trace_raw,) in rows:
        trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
        if not trace or not isinstance(trace, list):
            continue
        # 只统计 Agent 流程（install / quote / clarify），跳过纯 RAG 知识问答
        flow = _extract_trace_metrics(trace).get("flow", "")
        if flow == "知识问答(RAG)":
            continue
        message_count += 1

        # 消息级标记（一条消息内 quote_agent 只跑一次）
        msg_has_quote = False
        msg_quote_success = False
        msg_quote_fail: set[str] = set()
        msg_quote_amount = None
        msg_quote_auto = False
        msg_quote_pdf = False
        msg_quote_sku = None

        msg_has_install = False
        msg_install_missing = False
        msg_variant_planner = False   # variant_planner 消息级去重
        msg_has_clarify = False

        for entry in trace:
            if not isinstance(entry, dict):
                continue
            node = entry.get("node")
            detail = entry.get("detail") or {}
            if not isinstance(detail, dict):
                continue

            # planner_agent → 路由指标
            if node == "planner_agent":
                intent = detail.get("intent")
                if isinstance(intent, str):
                    intent_counts[intent] = intent_counts.get(intent, 0) + 1
                conf = detail.get("confidence")
                if isinstance(conf, (int, float)):
                    confidence_vals.append(float(conf))
                src = detail.get("source")
                if isinstance(src, str):
                    source_counts[src] = source_counts.get(src, 0) + 1
                if "llm_verified" in detail:
                    llm_verified_total += 1
                    if detail.get("llm_verified"):
                        llm_verified_true += 1

            # install 缺槽位
            elif node == "install_agent.validate":
                msg_has_install = True
                msg_install_missing = True
                for s in detail.get("missing") or []:
                    if isinstance(s, str):
                        missing_slot_counts[s] = missing_slot_counts.get(s, 0) + 1

            # install_agent 顶层节点：跳过 capacity_ok 判定
            # （顶层 detail 来自 run() 自身 trace 或 _make_agent_node 统一追加，
            #  都没有 capacity_ok 字段——capacity_ok 只存在于 install_agent.report 子节点里）
            # 但其他字段（mode / scenario / n_max）顶层可能也有，合并起来取有值的。
            elif node == "install_agent":
                msg_has_install = True
                # 不在这里计 cap_evaluated / cap_ok（避免和 report 双计数）
                mode = detail.get("mode")
                if isinstance(mode, str):
                    calc_mode_counts[mode] = calc_mode_counts.get(mode, 0) + 1
                nm = detail.get("n_max")
                if isinstance(nm, (int, float)):
                    n_max_vals.append(float(nm))
                sc = detail.get("scenario")
                if isinstance(sc, str):
                    scenario_counts[sc] = scenario_counts.get(sc, 0) + 1

            # install_agent.report：容量评估报告（含方案推荐、槽位、利用率等完整数据）
            elif node == "install_agent.report":
                # 容量通过率：report 层是最终结果
                co = detail.get("capacity_ok")
                if isinstance(co, bool):
                    cap_evaluated += 1
                    if co: cap_ok += 1
                    else: cap_fail_reasons["容量超限"] = cap_fail_reasons.get("容量超限", 0) + 1

                # transformer_kva + parking_spots → 热力图分段
                tf = detail.get("transformer_kva") or detail.get("S") or 0
                sp = detail.get("parking_spots") or 0
                mode = detail.get("mode")
                sc = detail.get("scenario") or "residential"
                nm = detail.get("n_max")

                # calc_mode 也在此记录（install_agent.engine 也会重复，没关系）
                if isinstance(mode, str):
                    calc_mode_counts[mode] = calc_mode_counts.get(mode, 0) + 1
                    if mode == "variant_planner":
                        msg_variant_planner = True

                # n_max 在此提取（顶层 install_agent detail 里没有 n_max）
                if isinstance(nm, (int, float)):
                    n_max_vals.append(float(nm))

                # scenario 分布（report 层更准确）
                scenario_counts[sc] = scenario_counts.get(sc, 0) + 1

                # recommended label 分布
                rec = detail.get("recommended")
                if isinstance(rec, str):
                    recommended_label_counts[rec] = recommended_label_counts.get(rec, 0) + 1

                # transformer_kva 分段（5 档）
                if isinstance(tf, (int, float)) and tf > 0:
                    if tf <= 500: tf_bin = "≤500"
                    elif tf <= 1000: tf_bin = "500-1000"
                    elif tf <= 2000: tf_bin = "1000-2000"
                    elif tf <= 5000: tf_bin = "2000-5000"
                    else: tf_bin = ">5000"
                    heatmap_tf_bins[tf_bin] = heatmap_tf_bins.get(tf_bin, 0) + 1
                else:
                    tf_bin = "未知"

                # parking_spots 分段（5 档）
                if isinstance(sp, (int, float)) and sp > 0:
                    if sp <= 20: sp_bin = "≤20"
                    elif sp <= 50: sp_bin = "21-50"
                    elif sp <= 100: sp_bin = "51-100"
                    elif sp <= 200: sp_bin = "101-200"
                    else: sp_bin = ">200"
                    heatmap_sp_bins[sp_bin] = heatmap_sp_bins.get(sp_bin, 0) + 1
                else:
                    sp_bin = "未知"

                heatmap_combo[(tf_bin, sp_bin)] = heatmap_combo.get((tf_bin, sp_bin), 0) + 1

            # install_agent.engine：容量引擎（mode 在此节点）
            elif node == "install_agent.engine":
                # engine 层也有 mode，用于 variant_planner 检测（消息级去重）
                mode = detail.get("mode")
                if isinstance(mode, str) and mode == "variant_planner":
                    msg_variant_planner = True

            elif node == "install_agent.engine_error":
                msg_has_install = True

            # clarify 追问
            elif node == "clarify_agent":
                msg_has_clarify = True
                for s in detail.get("missing") or []:
                    if isinstance(s, str):
                        missing_slot_counts[s] = missing_slot_counts.get(s, 0) + 1

            # quote 成功（node 精确等于 quote_agent）
            elif node == "quote_agent":
                msg_has_quote = True
                msg_quote_success = True
                amt = detail.get("amount_yuan")
                if isinstance(amt, (int, float)):
                    msg_quote_amount = float(amt)
                if detail.get("auto_quote"):
                    msg_quote_auto = True
                if detail.get("pdf_generated"):
                    msg_quote_pdf = True
                sk = detail.get("sku_count")
                if isinstance(sk, (int, float)):
                    msg_quote_sku = float(sk)

            # quote 子节点：只有明确失败原因才计入 msg_quote_fail
            elif isinstance(node, str) and node.startswith("quote_agent."):
                msg_has_quote = True
                reason = node.split(".", 1)[1]
                if reason in _QUOTE_FAILURE:
                    msg_quote_fail.add(reason)

        # ── 消息级汇总 ──
        if msg_has_install:
            install_flows += 1
            if msg_install_missing:
                install_missing += 1
            if msg_variant_planner:
                variant_planner_msgs += 1
        if msg_has_clarify:
            clarify_msgs += 1

        if msg_has_quote:
            quote_attempted_msgs += 1
            if msg_quote_success:
                quote_success_msgs += 1
                if msg_quote_amount is not None:
                    quote_amounts.append(msg_quote_amount)
                if msg_quote_auto:
                    quote_auto += 1
                if msg_quote_pdf:
                    quote_pdf += 1
                if msg_quote_sku is not None:
                    quote_sku_counts.append(msg_quote_sku)
            else:
                # 优先级：终态失败 > 待选型（中间态）
                failed_reasons = msg_quote_fail - QUOTE_PENDING
                pending_reasons = msg_quote_fail & QUOTE_PENDING
                if failed_reasons:
                    quote_failed_msgs += 1
                    for r in failed_reasons:
                        quote_fail_reasons[r] = quote_fail_reasons.get(r, 0) + 1
                elif pending_reasons:
                    quote_pending_msgs += 1

    def _rank(d: dict[str, int], top: int = 10) -> list[dict]:
        return [{"name": k, "count": v} for k, v in sorted(d.items(), key=lambda x: -x[1])[:top]]

    intent_total = sum(intent_counts.values())
    intent_dist = [
        {"intent": k, "count": v, "pct": round(v / max(1, intent_total), 4)}
        for k, v in sorted(intent_counts.items(), key=lambda x: -x[1])
    ]

    return success(
        data={
            "window_days": days,
            "message_count": message_count,
            "routing": {
                "intent_distribution": intent_dist,
                "confidence_avg": round(sum(confidence_vals) / max(1, len(confidence_vals)), 4) if confidence_vals else 0,
                "source_breakdown": _rank(source_counts),
                "llm_verified_rate": round(llm_verified_true / max(1, llm_verified_total), 4),
            },
            "slots": {
                "clarify_trigger_rate": round(clarify_msgs / max(1, message_count), 4),
                "install_missing_rate": round(install_missing / max(1, install_flows), 4),
                "missing_slot_top": _rank(missing_slot_counts, top=8),
            },
            "capacity": {
                "evaluated": cap_evaluated,
                "ok_count": cap_ok,
                "ok_rate": round(cap_ok / max(1, cap_evaluated), 4),
                "calc_mode": _rank(calc_mode_counts),
                "n_max_avg": round(sum(n_max_vals) / max(1, len(n_max_vals)), 2) if n_max_vals else 0,
                "n_max_p50": round(sorted(n_max_vals)[len(n_max_vals)//2], 1) if n_max_vals else 0,
                "n_max_p90": round(sorted(n_max_vals)[int(len(n_max_vals)*0.9)], 1) if n_max_vals else 0,
                "scenario_top": _rank(scenario_counts, top=8),
                "variant_planner_rate": round(variant_planner_msgs / max(1, cap_evaluated), 4),
                "recommended_distribution": _rank(recommended_label_counts),
                "fail_reasons": _rank(cap_fail_reasons),
                # transformer_kva 分段统计（槽位热力图 x 轴）
                "tf_bins": _rank(heatmap_tf_bins),
                # parking_spots 分段统计（槽位热力图 y 轴）
                "sp_bins": _rank(heatmap_sp_bins),
                # 槽位热力图数据：[{tf_bin, sp_bin, count}]
                "slot_heatmap": [
                    {"tf": tf, "sp": sp, "count": cnt}
                    for (tf, sp), cnt in sorted(heatmap_combo.items())
                ],
            },
            "quote": {
                "attempted": quote_attempted_msgs,
                "success": quote_success_msgs,
                "pending": quote_pending_msgs,
                "failed": quote_failed_msgs,
                # 成功率 = 成功 / (成功 + 终态失败)，排除「待选型」中间态
                "success_rate": round(quote_success_msgs / max(1, quote_success_msgs + quote_failed_msgs), 4),
                "failure_reasons": _rank(quote_fail_reasons),
                "auto_quote_rate": round(quote_auto / max(1, quote_success_msgs), 4),
                "pdf_rate": round(quote_pdf / max(1, quote_success_msgs), 4),
                "amount_avg_yuan": round(sum(quote_amounts) / max(1, len(quote_amounts)), 2) if quote_amounts else 0,
                "amount_total_yuan": round(sum(quote_amounts), 2),
                "sku_count_avg": round(sum(quote_sku_counts) / max(1, len(quote_sku_counts)), 2) if quote_sku_counts else 0,
            },
        }
    )

# --------------------------------------------------------------------------- #
# 4. 知识库摄入任务状态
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
                    KnowledgeDoc.created_at,
                )
                .order_by(KnowledgeDoc.created_at.desc())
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
                    "created_at": fmt_time(r.created_at),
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

# 失败判定只认「明确失败信号」，不认「没有 generate 节点」。
# 原因：Agent 流程（install / quote / clarify）不经过 RAG 的 generate 节点，
# 旧版 trace 还使用 agent_install / agent_quote / InstallAgent.* 等节点名，
# 用「有无 generate」判成功会把所有非 RAG 对话误标为失败。
# quote 待选型中间态（正常流程，非失败），与 agent-overview 语义保持一致
# quote/agent 子节点分类：
#   _QUOTE_NORMAL   = 正常执行子节点（不应触发 has_failure）
#   _QUOTE_FAILURE  = 明确失败原因（应触发 has_failure）
#   _QUOTE_PENDING  = 待选型中间态（暂不触发 has_failure）
_QUOTE_NORMAL = {"match", "match_from_slots", "calc"}
_QUOTE_FAILURE = {"no_input", "no_sku", "sku_not_found", "calc_error"}
_QUOTE_PENDING = {"pending", "need_selection"}
# install 正常子节点（不应触发 has_failure，只有 engine_error 才算失败）
_INSTALL_NORMAL_SUB = {"engine", "report", "validate"}
# 明确失败的 agent 执行状态（来自 _make_agent_node 的超时/异常降级）
_ERROR_STATUSES = {"error", "timeout"}


def _classify_flow(nodes: list[str]) -> str:
    """根据 trace 节点序列判断对话所属流程类型。

    兼容新旧两套 trace 节点命名：
      新：install_agent / quote_agent / clarify_agent / knowledge_agent
      旧：agent_install / agent_quote / InstallAgent.* / QuoteAgent.* / ClarifyAgent.*
    """
    def _is_install(n: str) -> bool:
        return (
            n in {"install_agent", "agent_install", "pre_install", "post_install"}
            or n.startswith("install_agent.")
            or n.startswith("InstallAgent")
        )

    def _is_quote(n: str) -> bool:
        return (
            n in {"quote_agent", "agent_quote", "pre_quote", "post_quote"}
            or n.startswith("quote_agent.")
            or n.startswith("QuoteAgent")
        )

    has_install = any(isinstance(n, str) and _is_install(n) for n in nodes)
    has_quote = any(isinstance(n, str) and _is_quote(n) for n in nodes)
    has_clarify = any(
        isinstance(n, str)
        and (n == "clarify_agent" or n == "agent_clarify" or n.startswith("ClarifyAgent"))
        for n in nodes
    )
    has_rag = any(
        isinstance(n, str)
        and (
            n in {"retrieve", "rerank", "generate", "generate.fast_path", "knowledge_agent"}
        )
        for n in nodes
    )
    if has_install and has_quote:
        return "容量评估+报价"
    if has_install:
        return "容量评估"
    if has_quote:
        return "报价"
    if has_clarify:
        return "澄清追问"
    if has_rag:
        return "知识问答(RAG)"
    return "其他"


def _extract_trace_metrics(trace: list) -> dict:
    """从 agent_trace 提取 RAG 层指标 + 失败标记 + 流程分类。

    返回字段：
      top_score / rerank_passed
      llm_failed / has_answer / has_failure / e2e_ms / flow
    """
    top_score = None
    rerank_passed = True
    llm_failed = False
    has_failure = False
    e2e_ms = 0.0
    nodes: list[str] = []

    top_e2e_by_name: dict[str, float] = {}  # 按 node 名去重，避免同名顶层 trace 翻倍
    for entry in trace or []:
        if not isinstance(entry, dict):
            continue
        node = entry.get("node")
        detail = entry.get("detail") or {}
        if not isinstance(detail, dict):
            detail = {}
        if isinstance(node, str):
            nodes.append(node)

        # RAG 层指标
        if node == "rerank":
            ts = detail.get("top_score")
            if isinstance(ts, (int, float)):
                top_score = float(ts)
            rerank_passed = detail.get("passed", True)
        elif node == "generate":
            if detail.get("llm_failed"):
                llm_failed = True

        # 明确失败信号
        if detail.get("status") in _ERROR_STATUSES:
            has_failure = True
        if node == "install_agent.engine_error":
            has_failure = True
        if isinstance(node, str) and node.startswith("install_agent."):
            reason = node.split(".", 1)[1]
            if reason not in _INSTALL_NORMAL_SUB and reason != "engine_error":
                # 未知 install 子节点，保守不算失败（只有明确 engine_error 才算）
                pass
        if isinstance(node, str) and node.startswith("quote_agent."):
            reason = node.split(".", 1)[1]
            if reason in _QUOTE_FAILURE:
                has_failure = True
            # normal / pending 一律不触发 failure

        # 端到端耗时：顶层 _agent 节点按 node 名去重（避免重复追加导致翻倍）
        dur = detail.get("duration_ms")
        if isinstance(dur, (int, float)):
            if isinstance(node, str) and node.endswith("_agent") and "status" in detail:
                d = float(dur)
                if d > top_e2e_by_name.get(node, 0):
                    top_e2e_by_name[node] = d

    e2e_ms = sum(top_e2e_by_name.values())

    return {
        "top_score": top_score,
        "rerank_passed": rerank_passed,
        "llm_failed": llm_failed,
        "has_failure": has_failure,
        "e2e_ms": e2e_ms,
        "flow": _classify_flow(nodes),
    }


def _flow_to_module(flow: str) -> str:
    """把 trace 流程映射到观测模块：rag / agent / unknown（与 api_by_module 口径一致）。"""
    if flow == "知识问答(RAG)":
        return "rag"
    if flow in {"容量评估", "报价", "容量评估+报价", "澄清追问"}:
        return "agent"
    return "unknown"


@router.get("/recent-calls")
async def rag_recent_calls(
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    severity: str = Query(default="all", description="异常类型过滤：all/rejected/low_recall/slow/failed"),
    module: str = Query(default="all", description="按流程分流过滤：all/rag/agent"),
    days: int = Query(default=7, ge=1, le=30, description="统计窗口天数"),
):
    """智能助手异常调用排查列表（仅显示有问题的对话，正常对话去 LangSmith 看）。

    覆盖 RAG 知识问答与 Agent（容量评估 / 报价 / 澄清追问）全流程。
    异常判定（满足任一）：
      - rejected:    rerank 未通过（相关性低于阈值，触发拒答）
      - low_recall:  rerank top_score < 0.6 但未拒答（召回质量低）
      - slow:        端到端耗时 > 8000ms
      - failed:      明确失败信号（install 引擎异常 / quote 终态失败 /
                     agent 超时或报错 / generate 标注 llm_failed）
    每条附带字段：query / flow / issues / top_score / e2e_ms
    """
    ALLOWED_SIZES = {10, 20, 50, 100}
    if size not in ALLOWED_SIZES:
        size = 10

 # 异常阈值（与 config.py 阈值对齐）
    LOW_RECALL_THRESHOLD = 0.60
    SLOW_MS = 8000.0

 # 扫描最近 N 条 assistant 消息（窗口内，有 agent_trace）
    since = _day_window_start(days)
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

    # 严重程度权重（分数越高越严重）
    _SEVERITY_WEIGHTS = {
        "failed": 3,       # Agent/LLM 明确失败
        "rejected": 3,     # Rerank 拒答
        "low_recall": 1,   # 检索弱相关但未拒答
        "slow": 1,         # 慢请求
    }

    abnormal: list[dict] = []
    session_ids: set[int] = set()
    for row in scan_rows:
        m = _extract_trace_metrics(row.agent_trace)
        issues: list[str] = []
        # 失败：仅认明确失败信号 / LLM 生成失败（避免把未知/旧 schema 的正常对话误标失败）
        if m["has_failure"] or m["llm_failed"]:
            issues.append("failed")
        # RAG 质量信号（仅当对应节点/分数存在时才会触发）
        if not m["rerank_passed"]:
            issues.append("rejected")
        elif m["top_score"] is not None and m["top_score"] < LOW_RECALL_THRESHOLD:
            issues.append("low_recall")
        if m["e2e_ms"] > SLOW_MS:
            issues.append("slow")

        if not issues:
            continue
        if severity != "all" and severity not in issues:
            continue
        if module != "all" and module != _flow_to_module(m["flow"]):
            continue

        # 计算严重程度分数
        severity_score = sum(_SEVERITY_WEIGHTS.get(i, 0) for i in issues)

        abnormal.append({
            "id": row.id,
            "session_id": row.session_id,
            "answer": (row.content or "")[:120],
            "created_at": fmt_time(row.created_at),
            "_raw_created": row.created_at,  # 内部用：配对 user query，配对完删除
            "issues": issues,
            "flow": m["flow"],
            "top_score": round(m["top_score"], 4) if m["top_score"] is not None else None,
            "e2e_ms": round(m["e2e_ms"], 1),
            "severity_score": severity_score,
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
 # assistant 与 user 精确配对：同一 session 内，user.created_at < assistant.created_at 的最近一条 user
 # 直接用 datetime 对象比较（_raw_created），不碰字符串解析，避免时区/格式坑
        user_index: dict[int, list[tuple]] = {}  # session_id -> [(created_at_asc, content)]
        for ur in user_rows:
            user_index.setdefault(ur.session_id, []).append((ur.created_at, ur.content))
        for sess in user_index:
            user_index[sess].sort(key=lambda x: x[0])  # asc（最早在前）

        for ab in abnormal:
            ab_created = ab.get("_raw_created")
            cands = user_index.get(ab["session_id"], [])
            best = None
            if ab_created is not None:
                for uc, ucontent in cands:
                    if uc < ab_created:
                        best = ucontent
                    else:
                        break
            if best is None and cands:
                best = cands[0][1]  # 兜底最早一条（assistant 早于所有 user 的边界情况）
            ab["query"] = (best or "")[:120]
            ab.pop("_raw_created", None)  # 清理内部字段，不泄露给前端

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
# 5. LangSmith 配置状态（前端提示是否启用）— 登录可读，避免系统配置未授权暴露（N4）
# --------------------------------------------------------------------------- #

@router.get("/config-status")
async def rag_config_status(user: User = Depends(get_current_user)):
    from app.core.config import settings

    return success(
        data={
            "langsmith_enabled": settings.LANGSMITH_TRACING,
            "langsmith_project": settings.LANGSMITH_PROJECT,
            "langsmith_url": settings.LANGSMITH_ENDPOINT,
            "langgraph_enabled": settings.USE_LANGGRAPH,
            "reranker_provider": settings.RERANKER_PROVIDER,
            "embedding_provider": settings.EMBEDDING_PROVIDER,
            "llm_fallback_enabled": settings.LLM_FALLBACK_ENABLED,
            "elasticsearch_configured": bool(
                settings.ES_HOSTS and settings.ES_HOSTS != "http://localhost:9200"
            ),
            "milvus_allow_lite": settings.MILVUS_ALLOW_LITE_FALLBACK,
        }
    )
