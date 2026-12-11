"""回答合成节点：组织最终回复，强制带引用（方案 7.6）。
"""
from __future__ import annotations

import re
import time
from typing import AsyncIterator

from app.agent.state import AgentState
from app.llm.prompts.default import (
    DEFAULT_TEMPLATE_KEY,
    INTENT_TEMPLATE_MAP,
)

REJECT_ANSWER = "知识库暂无此信息。"

# ── 充电桩场景引用有效性校验：硬信息正则 ──
# 优先级从高到低（匹配到就记下来）：金额 > 功率 > 电容 > 电压 > 台数 > 标准号
# 每个正则提取到的"硬信息 token"会和 citations[i].excerpt 做精确包含匹配
_HARD_NUMBER_PATTERNS: list[tuple[re.Pattern, str]] = [
    # 金额：¥xxx / xxx元 / xxx万元 / x.xxk / x.xxK
    (re.compile(r"[¥￥]?\s*\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*(?:元|万元)?"), "amount"),
    (re.compile(r"[¥￥]?\s*\d+(?:\.\d+)?\s*(?:万元|亿元)"), "amount"),
    (re.compile(r"\b\d{1,5}(?:\.\d+)?[kK]\b"), "amount"),  # 120k / 1.5k 简写
    # 功率：120kW / 120 kW / 120千瓦 / 120kW·h（注意和电容区分）
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:kW|kw|千瓦)\b(?!\s*·?\s*(?:h|H|时))"), "power_kw"),
    # 电容/电量：60kWh / 60 kWh / 60千瓦时 / 60kW·h
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:kWh|kwh|千瓦时|kW\s*·\s*h|kW·h)\b"), "capacity_kwh"),
    # 电压：380V / 220 V / 380伏
    (re.compile(r"\b\d{3}\s*[Vv伏]\b"), "voltage_v"),
    # 台数：120 台 / 120台
    (re.compile(r"\d+\s*台"), "quantity"),
    # 标准号：GB/T xxxx / GB xxxx
    (re.compile(r"GB\s*/\s*T?\s*\d+(?:\.\d+)?"), "standard_no"),
]


def _extract_hard_facts(answer: str) -> list[tuple[str, str]]:
    """从回答里提取充电桩场景的硬信息数字片段。
    返回 [(type, matched_token), ...]，token 做 strip+空白归一化便于后续精确匹配。"""
    if not answer:
        return []
    facts: list[tuple[str, str]] = []
    for pattern, ftype in _HARD_NUMBER_PATTERNS:
        for m in pattern.finditer(answer):
            token = re.sub(r"\s+", "", m.group(0)).lower()
            facts.append((ftype, token))
    # 去重（同类型 + 同 token 只留一个）
    seen: set[tuple[str, str]] = set()
    uniq: list[tuple[str, str]] = []
    for t, tok in facts:
        key = (t, tok)
        if key not in seen:
            seen.add(key)
            uniq.append((t, tok))
    return uniq


def _validate_citation_effectiveness(
    answer: str,
    citations: list[dict],
) -> dict:
    """引用有效性校验：对比 answer 里的硬信息数字和 citations 的 excerpt。

    返回 dict:
      hard_numbers_total:  回答中提取到的硬信息条数（0 = 这条回答没有硬数字，跳过校验）
      hard_numbers_matched: 至少有一个 citation excerpt 精确包含该硬信息的条数
      effective_rate:     匹配率（hard_numbers_matched / hard_numbers_total），total=0 时置 None
      matched_detail:     [(fact_type, token, matched), ...] 方便 trace 查看
    """
    facts = _extract_hard_facts(answer)
    if not facts:
        # 没有硬数字 → 这条回答是开放式问答（如安装建议、场景描述），不做有效引用率判断
        return {
            "hard_numbers_total": 0,
            "hard_numbers_matched": 0,
            "effective_rate": None,
            "matched_detail": [],
            "skip_reason": "no_hard_numbers",
        }

    excerpts: list[str] = []
    for c in citations:
        ex = c.get("excerpt") or ""
        if ex:
            excerpts.append(re.sub(r"\s+", "", ex).lower())

    matched_cnt = 0
    detail: list[dict] = []
    for ftype, token in facts:
        matched = any(token in ex for ex in excerpts)
        if matched:
            matched_cnt += 1
        detail.append({"type": ftype, "token": token, "matched": matched})

    return {
        "hard_numbers_total": len(facts),
        "hard_numbers_matched": matched_cnt,
        "effective_rate": round(matched_cnt / len(facts), 4) if facts else None,
        "matched_detail": detail,
        "skip_reason": None,
    }


# ── 输出脱敏层：防止 LLM 输出含敏感信息 ──
_SENSITIVE_PATTERNS: list[tuple[re.Pattern, str]] = [
 # 手机号 11 位
    (re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"), lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:]),
 # 身份证号 18 位（最后一位可以是 X/x）
    (re.compile(r"(?<!\d)(\d{17}[\dXx])(?!\d)"), lambda m: m.group(1)[:4] + "***********" + m.group(1)[-4:]),
 # 邮箱
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL_REDACTED]"),
]

def _redact_sensitive(text: str) -> str:
    """对输出文本做敏感信息脱敏（手机号中间 4 位、身份证中间 11 位、邮箱整体替换）。"""
    if not text:
        return text
    for pattern, repl in _SENSITIVE_PATTERNS:
        text = pattern.sub(repl, text)  # type: ignore[arg-type]
    return text

def _select_template_key(state: AgentState) -> str:
    """根据 AgentState.intent 选模板 key，找不到时兜底 knowledge_qa。"""
    intent = (state.get("intent") or DEFAULT_TEMPLATE_KEY).strip()
    return INTENT_TEMPLATE_MAP.get(intent, DEFAULT_TEMPLATE_KEY)

async def _fetch_template(template_key: str, db=None) -> str:
    """从 PromptManager 获取模板内容。DB 为空时走 BUILTIN 兜底（无缓存）。"""
    if db is not None:
        from app.llm.prompt_manager import get_prompt
        return await get_prompt(template_key, db=db)
    from app.llm.prompts.default import BUILTIN_PROMPTS
    return BUILTIN_PROMPTS.get(template_key, "")

async def prepare_generation(state: AgentState, db=None) -> dict:
    from app.core.config import settings

 # ── Fast-path: 工具执行成功且有确定性 artifact → 直接生成确认回复，跳过 LLM ──
    tool_result = state.get("tool_result") or {}
    if isinstance(tool_result, dict) and tool_result.get("ok") and tool_result.get("artifact"):
        art = tool_result["artifact"]
        artifact_type = art.get("type", "")
        trace: list[dict] = []
        trace.append({"node": "generate.fast_path", "detail": {"artifact_type": artifact_type}})
        if artifact_type == "quote_card":
 # 报价单成功生成 → 简洁确认 + 让 tool_result.artifact 路径 emit（graph.py 2a）
 # 注意：generate.py 不再 return emit_artifact，避免与 tool_result.artifact 重复 emit
            total = (art.get("amount") or 0) / 100
            no = art.get("no") or art.get("quote_no") or ""
            customer = art.get("customer") or art.get("customer_name") or ""
 # 客户名去冗余（"客户安徽" → "安徽"）
            if customer.startswith("客户"):
                customer = customer[2:].strip()
 # skus 从 quote_view 或 config 里取（artifact 顶层没有 skus 字段）
            skus_source = art.get("quote_view", {}).get("skus") or art.get("config", {}).get("skus") or []
            skus_str = "、".join(
                f"{s.get('sku')}×{s.get('qty',1)}台" for s in skus_source
            )
            answer = f"报价单已生成，客户 {customer}，报价单号 {no}，合计 ¥{total:,.0f}。"
            if skus_str:
                answer = f"报价单已生成，客户 {customer}，报价单号 {no}，合计 ¥{total:,.0f}。\n\n包含：{skus_str}。"
            return {
                "answer": answer,
                "citations": [],
                "trace": trace,
            }
 # ── 安装评估 fast-path：install_evaluate 工具返回确定性容量数据 → 跳过 LLM/RAG ──
 # 特征：ok=True 且带 N_max / P_limit_kW / simultaneous_coefficient_Kx 字段
    tr = state.get("tool_result") or {}
    if isinstance(tr, dict) and tr.get("ok") and tr.get("N_max") is not None and tr.get("P_limit_kW") is not None:
        N_max = tr["N_max"]
        P_limit = tr["P_limit_kW"]
        Kx = tr.get("simultaneous_coefficient_Kx", 0.35)
        scenario = tr.get("scenario_label") or tr.get("scenario", "")
        speed_label = tr.get("speed_label", "")
        transformer_kva = tr.get("transformer_kva", "")
        device_power = tr.get("device_power_kw", "")
        device_type = tr.get("device_type", "")
        requested = tr.get("requested_parallel")   # None = 用户没指定台数
        warning = tr.get("capacity_warning")
        risks = tr.get("risk_warnings") or []

 # ★ 车位约束：车位总数已知时，可装台数不得超过车位（避免脱离实际的理论上限）
        _cap_spots = (state.get("slots") or {}).get("parking_spots")
        _raw_N_max = N_max
        _park_capped = False
        if isinstance(N_max, (int, float)) and _cap_spots and isinstance(_cap_spots, int) and int(N_max) > _cap_spots:
            _raw_N_max = int(N_max)
            N_max = _cap_spots
            _park_capped = True

        lines = ["**📐 变压器容量评估**\n"]
        header_parts = []
        if transformer_kva:
            header_parts.append(f"**{transformer_kva} kVA**")
        type_label = tr.get("transformer_type_label", "")
        if type_label:
            header_parts.append(f"**{type_label}**")
        if device_power:
            header_parts.append(f"**{device_power} kW {speed_label or device_type}**")
        if scenario:
            header_parts.append(f"**{scenario}**")
        header_parts.append(f"（同时系数 Kx={Kx}）")
        lines.append(" · ".join(header_parts))
        lines.append("")

 # ★ 详细计算过程（统一 UI — 调用公共格式化函数）
        from app.services.capacity_detail import build_capacity_detail_lines

        _N_max = int(tr.get("N_max", 0))
        lines.extend(build_capacity_detail_lines(
            transformer_kva=float(tr.get("transformer_kva", 0)),
            device_power_kw=float(tr.get("device_power_kw", 0)),
            simultaneous_coefficient_kx=float(tr.get("simultaneous_coefficient_Kx", 0.4)),
            p_limit_kw=float(tr.get("P_limit_kW", 0)),
            n_max=_N_max,
            load_limit=tr.get("load_limit", 0.75),
            cos_phi=tr.get("cos_phi", 0.95),
            pother=float(tr.get("Pother", 0)),
            speed_label=speed_label,
            scenario_label=scenario,  # ★ fix: 变量名是 scenario（L94 定义的），不是 scenario_label
            parking_spots=_cap_spots,
            raw_n_max_by_transformer=int(_raw_N_max) if _park_capped else None,
            transformer_type=tr.get("transformer_type_label", ""),
            show_header=True,
        ))

        if requested is not None and requested > 0:
 # 用户明确指定了台数 → 做对比
            if requested > N_max:
                lines.append(f"⚠️ 您希望装 **{requested} 台**，超过变压器最大承载 **{N_max} 台**，建议缩减或增容变压器")
            elif requested == N_max:
                lines.append(f"✅ 可以装 **{N_max} 台**（上限值），建议预留 1 台裕量应对未来扩容")
            else:
                lines.append(f"✅ 可以装 **{requested} 台**，容量充裕（上限 {N_max} 台）")
        else:
 # 用户没指定台数 → 只给上限，提示可加 parallel_count 再算
            lines.append("📌 如需评估具体台数是否够装，请告诉我您计划装几台")

        if warning:
            lines.append(f"\n⚠️ **{warning}**")
        if risks:
            lines.append("\n📋 其他注意事项：")
            for w in risks:
                lines.append(f"  · {w}")

        answer = "\n".join(lines)
        trace: list[dict] = []
        trace.append({"node": "generate.fast_path", "detail": {"path": "install_eval", "N_max": N_max}})
        return {
            "answer": answer,
            "citations": [],
            "trace": trace,
        }

 # ── variant_plans fast_path：小区多方案对比卡片 ──
 # 触发特征：intent == variant_plans（靠 state，因为这个场景不走 tool_result 特征）
    _vp_intent = state.get("intent", "")
    if _vp_intent == "variant_plans":
        tool_result = state.get("tool_result") or {}
        variant_data = tool_result.get("variant_plans") or {}
        summary = variant_data.get("summary") or {}
        variants = variant_data.get("variants") or []
        recommended = variant_data.get("recommended", "")

        if not variants:
 # tool_result 里没给 — 尝试直接调 variant_planner（slot 已 complete）
            try:
                from app.services.variant_planner import generate_variant_plans
                slots = state.get("slots") or {}
 # ★ 传 query 给 variant_planner 做用户意图检测（是否要混合方案）
                user_query = state.get("input", "") or state.get("query", "") or ""
                variant_data = await generate_variant_plans(
                    parking_spots=int(slots.get("parking_spots") or 20),
                    transformer_kva=int(slots.get("transformer_kva") or 2000),
                    transformer_type=slots.get("transformer_type") or "dedicated",
                    scenario=slots.get("scenario") or "residential",
                    Pother=float(slots.get("Pother") or 0),
                    max_variants=10,
                    query=user_query,
                )
                summary = variant_data.get("summary") or {}
                variants = variant_data.get("variants") or []
                recommended = variant_data.get("recommended", "")
            except Exception:
                variants = []

        if variants:
            from app.services.capacity_detail import build_variant_plans_lines

            s = summary
 # ★ 先输出完整计算过程（P_limit + 每个方案的 N_max）
            lines, _ = build_variant_plans_lines(
                variants=variants,
                transformer_kva=float(s.get("transformer_kva", 0) or 0),
                pother=float(s.get("Pother", 0) or 0),
                summary=s,
            )
            _kx_fast = s.get("Kx_residential_fast", 0.40)

 # 方案对比表格（保留，方便用户横向对比）
            lines += [
                "",
                "**📋 多套方案对比表**（车位优先 + 容量优先，梯度化功率矩阵）：",
                "",
                "| 方案 | 桩型 | 功率 | 台数 | 总功率(P×Q×Kx) | 覆盖率 | 利用率 | Kx | 容量状态 | 推荐 |",
                "|------|------|------|------|----------------|--------|--------|-----|----------|------|",
            ]
            for v in variants:
                is_rec = "🏆" if v["label"] == recommended else ""
                kx_kw = f"{v['kx']:.2f}"
                util = f"{v.get('utilization_pct', round(v['p_charge_sum_kw'] / v['p_limit_kw'] * 100, 1))}%"
                p_sum = f"{v['p_charge_sum_kw']}kW"
                fits_short = v["fits_msg"].split(" ")[0]

 # ★ 混合方案展开显示
                if v.get("mixed_tiers"):
 # 第一行：方案标题行，桩型列写「交+直混合」
                    lines.append(
                        f"| {v['label']} | 交+直混合 | - | {v['quantity']} | {p_sum} | {v['spots_coverage']}% | {util} | {kx_kw} | {fits_short} | {is_rec} |"
                    )
 # 后续行：每个子桩型单独一行，方案列显示「↳」
                    for mt in v["mixed_tiers"]:
                        speed_label = "直流快充" if mt["speed"] == "fast" else "交流慢充"
                        lines.append(
                            f"| ↳ | {speed_label} | {mt['power_kw']}kW | {mt['quantity']} | - | - | - | - | - | |"
                        )
                else:
                    speed_label = "直流快充" if v["speed"] == "fast" else "交流慢充"
                    lines.append(
                        f"| {v['label']} | {speed_label} | "
                        f"{v['power_kw']}kW | {v['quantity']} | {p_sum} | {v['spots_coverage']}% | {util} | {kx_kw} | {fits_short} | {is_rec} |"
                    )

            lines += [
                "",
                "**各方案适用场景**：",
                "",
            ]
            for v in variants:
                rec = " 🏆 推荐" if v["label"] == recommended else ""
                lines.append(f"- **{v['label']} {v['title']}**{rec}")
                lines.append(f"  - 🎯 适用: {v['suitable_scene']}")
                lines.append(f"  - ⚖️  权衡: {v['tradeoff']}")
                lines.append("")

            lines.append("📎 奥能电源工程估算手册 v2.0")

 # ★ variant_plans 场景：末尾加引导话术让用户选方案
 # canonical intent 里 variant_plans 覆盖了纯规划 + 规划后要报价的两种需求
 # InstallAgent 跑完 variant_planner 后引导用户选方案，下次对话 Round 2 触发 quote 场景
            if state.get("intent") == "variant_plans":
 # 根据实际生成的方案数量动态拼接可选范围，避免硬编码 A-J 与实际不符
                _labels = [v["label"] for v in variants]
                _letters = [l.replace("方案", "").strip() for l in _labels if l]
                if _letters:
                    _sorted_letters = sorted(set(_letters), key=lambda x: x)
 # 判断是否连续（如 A/B/C/D → A-D；A/C/E → A,C,E）
                    _contiguous = all(
                        ord(_sorted_letters[i + 1]) - ord(_sorted_letters[i]) == 1
                        for i in range(len(_sorted_letters) - 1)
                    ) if len(_sorted_letters) > 1 else True
                    _range_str = (
                        f"{_sorted_letters[0]}-{_sorted_letters[-1]}"
                        if _contiguous
                        else ",".join(_sorted_letters)
                    )
                    _ex_a = _letters[0]
                    _ex_b = _letters[len(_letters) // 2] if len(_letters) > 1 else _letters[0]
                    lines += [
                        "",
                        "---",
                        "",
                        f"**👆 请选择您倾向的方案编号（{_range_str}）**，共 {len(_letters)} 套方案，"
                        f"我会按选中的方案为您匹配产品型号并生成报价单。",
                        f"例如回复：\"**选方案 {_ex_a}**\" 或 \"**按方案 {_ex_b} 给我报价**\"",
                    ]
                else:
                    lines += [
                        "",
                        "---",
                        "",
                        "**👆 请选择您倾向的方案编号**，我会按选中的方案为您匹配产品型号并生成报价单。",
                    ]

            trace: list[dict] = []
            trace.append({"node": "generate.fast_path", "detail": {"path": "variant_plans", "count": len(variants)}})

 # ★ variant_plans_then_quote 协作路径：把 variants 完整注入 state
 # ★ 混合方案保留 mixed_tiers 数组（由 quote_agent._inject_variant_plans 统一展开）
            state_variant_plans = []
            for v in variants:
                entry = {
                    "label": v["label"],
                    "title": v["title"],
                    "power_kw": v["power_kw"],
                    "speed": v["speed"],
                    "quantity": v["quantity"],
                    "category_hint": "DC" if v["speed"] == "fast" else ("AC" if v["speed"] == "slow" else "DC"),
                    "utilization_pct": v.get("utilization_pct", 0),
                }
 # 混合方案：保留完整的 mixed_tiers 数组
                if v.get("mixed_tiers"):
                    entry["mixed_tiers"] = [
                        {
                            "power_kw": mt["power_kw"],
                            "speed": mt["speed"],
                            "quantity": mt["quantity"],
                            "label": mt.get("label", ""),
                        }
                        for mt in v["mixed_tiers"]
                    ]
                state_variant_plans.append(entry)

            return {
                "answer": "\n".join(lines),
                "citations": [],
                "trace": trace,
                "variant_plans": state_variant_plans,  # ★ 协作路径注入
            }

    trace: list[dict] = []
    chunks = state.get("reranked_chunks") or []
    has_degraded = any(c.get("degraded") for c in chunks)

 # 拒答分支（但 degraded 模糊降级结果不走拒答）
    if not state.get("relevance_passed", True) and not has_degraded:
        trace.append({"node": "generate", "detail": {"rejected": True, "reason": "相关性低于阈值"}})
        return {"answer": REJECT_ANSWER, "citations": [], "trace": trace}

    template_key = _select_template_key(state)
    trace.append(
        {
            "node": "generate",
            "detail": {
                "intent": state.get("intent"),
                "intent_confidence": state.get("intent_confidence"),
                "template_key": template_key,
                "degraded_fallback": has_degraded,
            },
        }
    )

    chunks = state.get("reranked_chunks") or []
 # citations 只保留高置信 chunk（rerank_score ≥ 0.70 或 rerank_score ≥ top1×0.75），
 # 且按 doc 聚合取每个 doc 的最高分 chunk（最多 3 个最相关 doc）。
 # 避免 Cross-encoder 给"时间""停车费"这类通用关键词误召回画册/百问，
 # 导致引用来源混入无关文档（LLM 回答实际只入职指引内容）。
    MIN_CITATION_SCORE = 0.70
    top1_score = (
        chunks[0].get("rerank_score", chunks[0].get("score", 0)) if chunks else 0.0
    )
    doc_best: dict[str, tuple[float, dict]] = {}  # doc_name → (best_score, chunk)
    for c in chunks:
        score = c.get("rerank_score", c.get("score", 0)) or 0.0
 # 绝对阈值 0.70 或 相对 top1 的 75%（两者取小，兜底）
        threshold = min(MIN_CITATION_SCORE, top1_score * 0.75) if top1_score > 0 else MIN_CITATION_SCORE
        if score < threshold:
            continue
        doc_name = c.get("doc") or "未知文档"
        if doc_name not in doc_best or score > doc_best[doc_name][0]:
            doc_best[doc_name] = (score, c)

 # 按最高分排序，最多保留 3 个最相关 doc
    citations_sorted = sorted(doc_best.values(), key=lambda x: x[0], reverse=True)[:3]

    def _safe_excerpt(c: dict) -> str:
        """从 chunk 里取一个 ≤200 字符的上下文片段做引用有效性校验基准。
        优先父块完整章节（context），其次子块碎片（content）。"""
        txt = c.get("context") or c.get("content") or c.get("highlight") or ""
        txt = txt.strip().replace("\n", " ")
        if len(txt) > 200:
            txt = txt[:200] + "…"
        return txt

    citations = [
        {
            "doc": c.get("doc", "未知文档"),
            "section": c.get("section", ""),
            "page": c.get("page", 0),
            "excerpt": _safe_excerpt(c),
        }
        for _, c in citations_sorted
    ]
 # 如果过滤后为空（极端：所有 chunk 分数都低），兜底保留 chunks[:2]
    if not citations:
        citations = [
            {
                "doc": c.get("doc", "未知文档"),
                "section": c.get("section", ""),
                "page": c.get("page", 0),
                "excerpt": _safe_excerpt(c),
            }
            for c in chunks[:2]
        ]

    degraded_prefix = ""
    if has_degraded:
        degraded_prefix = (
            "【注意】以下检索片段为模糊匹配结果，可能不完全准确。"
            "请在回答开头用一段话提示用户：以下为模糊检索结果，仅供参考。"
            "如果片段内容不足以准确回答问题，建议建议用户提供更多细节或转人工。\n\n"
        )
    def _chunk_text(c: dict) -> str:
        """当前版本增强: 优先用父块完整章节（context），没有才 fallback 子块碎片（content）。"""
        parent_ctx = c.get("context", "")
        if parent_ctx and c.get("using_parent_context"):
 # 父块完整章节 + 子块碎片高亮标记
            highlight = c.get("highlight", "")
            section = c.get("parent_section", "") or c.get("section", "")
            text = parent_ctx
            if highlight and highlight in parent_ctx:
 # 在父块里用 ** ** 标出子块碎片位置（LLM 知道哪里命中了）
                text = parent_ctx.replace(highlight, f"**{highlight}**", 1)
            if section:
                text = f"【章节：{section}】\n{text}"
            return text
        return c.get("content", "")

    context = degraded_prefix + "\n\n".join(
        f"来源：{c.get('doc', '未知文档')}\n{_chunk_text(c)}"
        for c in chunks[:settings.RERANK_TOP_K]
    )[:settings.CONTEXT_MAX_CHARS]

 # ---- 工具调用结果注入（报价/工单等确定性数据 → LLM 不要瞎编） ----
    tool_result = state.get("tool_result") or {}
    tool_inject_lines: list[str] = []
    if isinstance(tool_result, dict):
        if tool_result.get("ok") and tool_result.get("artifact"):
            art = tool_result["artifact"]
            lines = ["【工具执行结果 — 必须基于此数据回答，不要编造数字】"]
            lines.append(f"- 结果类型：{art.get('type', 'unknown')}")
            if art.get("no") or art.get("quote_no"):
                lines.append(f"- 编号：{art.get('no') or art.get('quote_no')}")
            if art.get("customer") or art.get("customer_name"):
                lines.append(f"- 客户：{art.get('customer') or art.get('customer_name')}")
 # 金额：artifact 顶层字段是 "amount"（不是 "total_amount"）
            amount_cents = art.get("amount") if art.get("amount") is not None else art.get("total_amount")
            if amount_cents is not None:
                amt = amount_cents / 100
                lines.append(f"- 合计金额：¥{amt:,.0f}")
 # skus：artifact 顶层没有 skus，从 quote_view.skus 或 config.skus 取
            skus = art.get("quote_view", {}).get("skus") or art.get("config", {}).get("skus") or []
            if skus:
                for s in skus:
                    sku_amt = (s.get("price") or 0) / 100
                    lines.append(f"  · {s.get('sku')} {s.get('name', '')} × {s.get('qty', 1)}台  单价¥{sku_amt:,.0f}")
            if art.get("amount_detail"):
                detail = art["amount_detail"]
                parts = [f"{k}=¥{v/100:,.0f}" for k, v in detail.items() if k != "grand_total" and isinstance(v, (int, float))]
                if parts:
                    lines.append(f"- 明细：{', '.join(parts)}")
            tool_inject_lines.append("\n".join(lines))
 # ---- 产品选型对比数据注入 ----
        if tool_result.get("ok") and tool_result.get("mode") == "product_compare":
            products = tool_result.get("products") or []
            lines = ["【产品目录数据 — 基于此生成对比表和选型建议，不要编造目录里没有的产品】"]
            for p in products:
                parts = [
                    f"SKU={p.get('sku', '')}",
                    f"名称={p.get('name', '')}",
                    f"类型={p.get('category', '')}",
                    f"功率={p.get('power_kw', '')}kW" if p.get("power_kw") else "",
                    f"价格=¥{p.get('price_yuan', 0):,.0f}" if p.get("price_yuan") else "",
                    f"冷却={p.get('coolant', '')}",
                    f"防护={p.get('protection', '')}",
                    f"枪数={p.get('枪数', '')}",
                    f"质保={p.get('warranty_month', '')}月" if p.get("warranty_month") else "",
                ]
                lines.append("  · " + " | ".join(x for x in parts if x))
            tool_inject_lines.append("\n".join(lines))
        if not tool_result.get("ok") and tool_result.get("error"):
            tool_inject_lines.append(f"【工具执行失败】错误：{tool_result['error']}")
    if tool_inject_lines:
        context = context + "\n\n" + "\n\n".join(tool_inject_lines)
        context = context[:settings.CONTEXT_MAX_CHARS]
    template_content = await _fetch_template(template_key, db=db)
    system_prompt = template_content.format(
        context=context,
        query=state.get("query", ""),
    )
    history = state.get("history") or []
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(
        {"role": item["role"], "content": str(item.get("content", ""))[:2000]}
        for item in history[-settings.HISTORY_MAX_TURNS:]
        if item.get("role") in {"user", "assistant"} and item.get("content")
    )
    messages.append({"role": "user", "content": state.get("query", "")})

    return {"messages": messages, "citations": citations, "trace": trace}

def _stamp_generate_duration(prepared: dict, node_t0: float) -> None:
    """给 prepare_generation 产出的 generate 系列 trace 条目补上 duration_ms（观测埋点）。"""
    elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
    for e in (prepared.get("trace") or []):
        if isinstance(e, dict) and str(e.get("node", "")).startswith("generate"):
            e.setdefault("duration_ms", elapsed)


async def generate_node(state: AgentState, db=None) -> AgentState:
    node_t0 = time.perf_counter()
    prepared = await prepare_generation(state, db=db)
    if prepared.get("answer") is not None:
        # fast-path / 拒答分支：给已写入的 generate 系列条目补耗时
        _stamp_generate_duration(prepared, node_t0)
        return prepared

    from app.llm.langchain_llm import langchain_chat_with_fallback

    try:
        answer = (
            await langchain_chat_with_fallback(
                prepared["messages"],
                timeout=20.0,  # 2026-12-11 从 30 降到 20：和 fallback 一起最坏 40s，给 retrieve/rerank 留足时间
            )
        ).strip()
    except Exception:  # noqa: BLE001
        answer = REJECT_ANSWER
    if not answer:
        answer = REJECT_ANSWER

 # 写操作未确认 → 不生成最终答案
    if state.get("needs_confirm") and not state.get("confirmed"):
        answer = "该操作需要您确认后才能执行，请确认。"

    answer = _redact_sensitive(answer)  # 脱敏
 # ── 引用有效性校验（RAG 主链路） ──
    citation_effective = _validate_citation_effectiveness(answer, prepared["citations"])
    node_elapsed = round((time.perf_counter() - node_t0) * 1000, 2)
    trace = list(prepared.get("trace") or [])
    trace.append({
        "node": "generate",
        "detail": {
            "citations": len(prepared["citations"]),
            "citation_effective_rate": citation_effective["effective_rate"],
            "citation_hard_numbers_total": citation_effective["hard_numbers_total"],
            "citation_hard_numbers_matched": citation_effective["hard_numbers_matched"],
            "duration_ms": node_elapsed,
        },
    })
    return {"answer": answer, "citations": prepared["citations"], "trace": trace}

async def stream_generate_node(state: AgentState, db=None) -> AsyncIterator[str]:
    """Stream answer deltas while collecting the same persisted answer/citations."""
    prepared = await prepare_generation(state, db=db)
    if prepared.get("answer") is not None:
        state.update(prepared)
        answer = str(prepared["answer"])
        for offset in range(0, len(answer), 4):
            yield answer[offset : offset + 4]
        return

    if state.get("needs_confirm") and not state.get("confirmed"):
        state.update(
            {
                "answer": "该操作需要您确认后才能执行，请确认。",
                "citations": prepared["citations"],
                "trace": prepared["trace"],
            }
        )
        for offset in range(0, len(state["answer"]), 4):
            yield state["answer"][offset : offset + 4]
        return

    from app.llm.langchain_llm import langchain_stream_chat_with_fallback

    answer_parts: list[str] = []
    try:
        async for delta in langchain_stream_chat_with_fallback(
            prepared["messages"], timeout=30.0,
        ):
            answer_parts.append(delta)
            yield delta
    except Exception:  # noqa: BLE001
 # If no provider delta arrived, use the same explicit no-answer response as
 # an empty retrieval. If a stream failed mid-answer, surface the SSE error
 # instead of persisting a truncated answer as if it were complete.
        if answer_parts:
            raise
        answer = REJECT_ANSWER
        prepared["trace"].append(
            {"node": "generate", "detail": {"citations": len(prepared["citations"]), "llm_failed": True}}
        )
        state.update(
            {
                "answer": answer,
                "citations": prepared["citations"],
                "trace": prepared["trace"],
            }
        )
        yield answer
        return
    answer = "".join(answer_parts).strip()
    if not answer:
        answer = REJECT_ANSWER
    answer = _redact_sensitive(answer)  # 脱敏（DB 持久化版本；stream delta 保持原样不影响用户体验）
 # ── 引用有效性校验（RAG 主链路） ──
    citation_effective = _validate_citation_effectiveness(answer, prepared["citations"])
    prepared["trace"].append(
        {
            "node": "generate",
            "detail": {
                "citations": len(prepared["citations"]),
                "citation_effective_rate": citation_effective["effective_rate"],
                "citation_hard_numbers_total": citation_effective["hard_numbers_total"],
                "citation_hard_numbers_matched": citation_effective["hard_numbers_matched"],
            },
        }
    )
    state.update(
        {
            "answer": answer,
            "citations": prepared["citations"],
            "trace": prepared["trace"],
        }
    )
