"""PlannerAgent — 意图识别 + 槽位提取（三段式流水线统一入口）。

职责：
  1. LLM 分类 + normalize_intent 归一化 → 4 种 canonical intent
  2. low-conf rule fallback（<0.7 置信度时）
  3. 槽位预提取（KVA / 车位 / Pother / 桩功率 / 场景）

输入（只读）：state.query / state.history
输出（只写）：state.intent / intent_confidence / intent_detail / slots

禁止：读写 capacity_report / selected_skus / sku_list 等下游 Stage 输出字段。
"""
from __future__ import annotations

import re
import time
from typing import Any

from app.agent.agents import SubAgent
from app.agent.state import AgentState
from app.agent.services.slot_parser import (
    llm_intent_classify_with_history,
    _light_fast_rule,
    normalize_intent,
    clarification_context,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class PlannerAgent(SubAgent):
    name = "planner"
    description = "意图识别 + 槽位提取（统一入口）"

    def tool_names(self) -> list[str]:
        return []  # 意图识别不调业务工具

    async def run(self, state: AgentState) -> dict[str, Any]:
        query = state.get("query", "")
        history = state.get("history") or []

        # ★ 确定性前置：用户从方案列表中选择某套方案 → 直接路由 quote（不调 LLM）
        # 匹配："按方案 C 报价" / "选择方案G" / "方案A匹配产品" / "采用方案B报价"
        _sel = re.search(r"方案\s*([A-Z])", query)
        _sel_verbs = ("按", "选择", "选", "采用", "用", "就", "根据", "基于", "针对",
                      "报价", "匹配", "产品", "选型", "生成", "确认")
        if _sel and any(v in query for v in _sel_verbs):
            letter = _sel.group(1).upper()
            label = f"方案 {letter}"
            logger.info("[planner] 检测到用户选择方案 → {} (quote)", label)
            intent_ms = round((time.perf_counter() - time.perf_counter()) * 1000, 2)
            intent_detail = {
                "intent": "quote", "confidence": 1.0,
                "duration_ms": 0, "source": "variant-select-rule", "llm_verified": False,
            }
            return {
                "intent": "quote",
                "intent_confidence": 1.0,
                "intent_detail": intent_detail,
                "slot_query": query,
                "slots": {"selected_variant_label": label},
                "history": [{"role": "user", "content": query}],
                "trace": [{"node": "planner_agent", "detail": {**intent_detail, "variant": label}}],
            }

        # ★ 确定性前置：明确产品 + 报价词 + 无对比词 → 单设备安装+直接报价（不调 LLM）
        # 规则（必须全部满足）：
        #   (a) 有明确功率档位 \d+KW 或 \d+千瓦  → 说明用户心里有具体产品功率
        #   (b) 有桩类型词：直流/交流/充电机/桩/一体式
        #   (c) 有报价词：报价/多少钱/价格/费用/报个价/预算/报价单
        #   (d) 无多方案生成词：对比/几套/混合/搭配/不同/还是/方案/推荐方案 → 排除多方案场景
        _has_power = bool(re.search(r"\d+\s*(?:K?W|千瓦)", query, re.IGNORECASE))
        _has_device_word = any(w in query for w in ("直流", "交流", "充电机", "桩", "一体式"))
        _has_quote_word = any(w in query for w in ("报价", "多少钱", "价格", "费用", "报个价", "预算", "报价单"))
        _no_compare = not any(w in query for w in (
            "对比", "几套", "混合", "搭配", "不同", "还是", "方案对比",
            # 明确排除报价的意图词，比如「只要容量评估」「仅做安装评估」
            "只要", "仅", "只做", "单独", "只算", "只要容量", "只做评估", "只做容量", "只做安装",
        ))
        if _has_power and _has_device_word and _has_quote_word and _no_compare:
            # 走安装评估 → 自动匹配推荐款 → 生成报价单（跳过前端选型）
            slots_quick = self._pre_extract_slots("install_then_quote", query)
            slots_quick["auto_quote"] = True   # ★ 让 quote_agent 走"自动选款"分支
            intent_detail = {
                "intent": "install_then_quote", "confidence": 1.0,
                "duration_ms": 0, "source": "auto-quote-rule", "llm_verified": False,
            }
            logger.info(
                "[planner] 检测到明确产品+报价词+单设备 → install_then_quote + auto_quote "
                "slots.power={} slots.type={}",
                slots_quick.get("device_power_kw"), slots_quick.get("device_type"),
            )
            return {
                "intent": "install_then_quote",
                "intent_confidence": 1.0,
                "intent_detail": intent_detail,
                "slot_query": query,
                "slots": slots_quick,
                "history": [{"role": "user", "content": query}],
                "trace": [{"node": "planner_agent", "detail": {**intent_detail, "auto_quote": True}}],
            }

        # ★ 兜底规则 2：query 含「规划/规划方案」且有多功率类型 + 有变压器/容量信息
        # 这种复合词「规划方案」≠ 「对比方案」，用户通常是先要看安装容量规划再报价。
        # 例：ea_15 「...可以同时装多少台120kW和480kW直流桩，给个规划方案」
        _has_plan_word = any(w in query for w in ("规划", "规划方案", "布局方案", "整体方案"))
        _multi_power = len(re.findall(r"\d+\s*(?:K?W|千瓦)", query, re.IGNORECASE)) >= 2
        _has_capacity_info = any(w in query for w in ("变压器", "kva", "车位", "停车位"))
        if _has_plan_word and _multi_power and _has_capacity_info and _no_compare:
            logger.info("[planner] 兜底规划方案规则 → install_then_quote (plan=%s multi_pwr=%d cap_info=%s)",
                        _has_plan_word, _multi_power, _has_capacity_info)
            slots_plan = self._pre_extract_slots("install_then_quote", query)
            intent_detail = {
                "intent": "install_then_quote", "confidence": 0.9,
                "duration_ms": 0, "source": "plan-context-rule", "llm_verified": False,
            }
            return {
                "intent": "install_then_quote",
                "intent_confidence": 0.9,
                "intent_detail": intent_detail,
                "slot_query": query,
                "slots": slots_plan,
                "history": [{"role": "user", "content": query}],
                "trace": [{"node": "planner_agent", "detail": {**intent_detail}}],
            }

        # ★ 上下文压缩：长对话自动压缩旧段（8 轮起触发，5s 超时静默降级）
        if history:
            try:
                from app.agent.services.context_compact import maybe_compact_history
                history = await maybe_compact_history(history)
            except Exception as exc:  # noqa: BLE001
                logger.debug("[planner] compaction skipped: {}", type(exc).__name__)

        stage_started = time.perf_counter()

        # ★ LLM 首选 → 归一化
        new_res = await llm_intent_classify_with_history(query, history)
        _raw = new_res["intent"]
        intent = normalize_intent(_raw)
        confidence = new_res["confidence"]
        llm_verified = confidence >= 0.7
        intent_source = "llm-with-history"

        # ★ rule 兜底 → 仅在 LLM 低置信度（<0.7）时触发；
        #   高置信度判定（含 knowledge_qa）直接信任 LLM，避免"停车多少钱一个月"这类
        #   知识问句被规则里的报价词（多少钱）误劫持到 quote。规则只作低置信兜底，不作高置信覆盖。
        if confidence < 0.7:
            light = _light_fast_rule(query)
            if light:
                light_canon = normalize_intent(light)
                if light_canon != "knowledge_qa":
                    logger.info(
                        "[planner] LLM conf=%.2f 低置信度 fallback → %s → canonical=%s",
                        confidence, light, light_canon,
                    )
                    intent = light_canon
                    confidence = min(confidence + 0.3, 0.80)
                    intent_source = "low-conf-fallback"
                    llm_verified = False

        intent_ms = round((time.perf_counter() - stage_started) * 1000, 2)

        intent_detail = {
            "intent": intent,
            "confidence": round(confidence, 2),
            "duration_ms": intent_ms,
            "source": intent_source,
            "llm_verified": llm_verified,
        }

        slot_query = clarification_context(intent, query, history)
        slots = self._pre_extract_slots(intent, query)

        # ★ 多轮续跑槽位合并：history 里之前的 user query 可能含有 transformer_kva / parking_spots
        # 等关键槽位（比如 ea_12 variant_then_quote 第 2 轮只说「选方案+报价」，变压器信息在第 1 轮）。
        # 规则：history 槽位作兜底，当前 query 显式提到的优先级更高（slots.setdefault 合并）。
        if history:
            try:
                for turn in history:
                    if (turn.get("role") or "").strip() != "user":
                        continue
                    hq = (turn.get("content") or "").strip()
                    if not hq or hq == query.strip():
                        continue
                    h_slots = self._pre_extract_slots(intent, hq)
                    for k, v in h_slots.items():
                        if v is not None and k not in slots:
                            slots[k] = v
                logger.info("[planner] slots after history merge: keys=%s", list(slots.keys()))
            except Exception as exc:  # noqa: BLE001
                logger.debug("[planner] history slot merge skipped: {}", type(exc).__name__)

        logger.info(
            "planner elapsed_ms={} intent={} confidence={} source={}",
            intent_ms, intent, confidence, intent_source,
        )

        return {
            "intent": intent,
            "intent_confidence": confidence,
            "intent_detail": intent_detail,
            "slot_query": slot_query,
            "slots": slots,
            "history": [{"role": "user", "content": query}],
            "trace": [{"node": "planner_agent", "detail": {
                "intent": intent,
                "confidence": round(confidence, 2),
                "duration_ms": intent_ms,
                "source": intent_source,
                "llm_verified": llm_verified,
            }}],
        }

    # ── 槽位预提取（从 resolve_intent 迁移，逻辑不变）────────────
    def _pre_extract_slots(self, intent: str, query: str) -> dict[str, Any]:
        from app.agent.services.slot_parser import (
            extract_transformer_kva,
            extract_scenario,
            _classify_transformer_type,
        )

        kva = extract_transformer_kva(query)
        parking_spots = None
        m_park = re.search(r"(\d+)\s*(?:个|个)?\s*(?:车位|桩位|充电位|充电桩位)", query)
        if not m_park:
            m_park = re.search(r"(?:车位|桩位|充电位)[^\d]{0,6}(\d+)", query)
        if m_park:
            parking_spots = int(m_park.group(1))

        Pother = None
        m_pother = re.search(
            r"(?:固定|已有|现有|存量|其他).{0,4}(?:负荷|负载|功率|用电)\D{0,6}(\d+)\s*kW",
            query, re.IGNORECASE,
        )
        if not m_pother:
            m_pother = re.search(r"(?:固定|已有|现有).{0,6}(\d+)\s*kW", query, re.IGNORECASE)
        pother_kw = float(m_pother.group(1)) if m_pother else None
        if pother_kw is not None:
            Pother = pother_kw

        transformer_type = _classify_transformer_type(query)
        if "园区" in query or "停车场" in query:
            transformer_type = "shared_commercial"

        # ── 多组功率提取（支持 "10台120kW + 5台360kW" 同时报价）──
        device_power_kw = None   # 向后兼容：取最后一组
        device_type = None
        device_groups: list[dict[str, Any]] = []
        if intent != "variant_plans":
            _kw_all = list(re.finditer(r"(\d{1,5})\s*(?:K?W|千瓦)", query, re.IGNORECASE))
            pother_positions = set()
            if m_pother:
                pother_positions.add(m_pother.start(1))
            # 所有非 Pother 的 KW 候选
            kw_candidates = [(m, float(m.group(1))) for m in _kw_all if m.start(1) not in pother_positions]

            # 所有 "N台" 数量（用于配对）
            qty_matches = list(re.finditer(r"(\d+)\s*台", query))

            # 对每组 KW → 找其左侧最近的 qty（配对 "10台 120kW"）
            _after_keywords = ("直流", "交流", "桩", "充电机", "快充", "慢充", "超充")
            seen_kw: set[float] = set()
            for m, val in kw_candidates:
                if val in seen_kw:
                    continue
                before = query[max(0, m.start() - 15):m.start()]
                after = query[m.end():m.end() + 15]
                check_area = before + after
                # 类型
                if "直流" in check_area or "DC" in check_area.upper():
                    cat = "DC"
                elif "交流" in check_area or "AC" in check_area.upper():
                    cat = "AC"
                else:
                    cat = "DC"
                # 数量：取 kw.start() 左侧最近的 "N台"
                qty = 1
                for qm in qty_matches:
                    if qm.start() < m.start():
                        qty = int(qm.group(1))
                    else:
                        break
                seen_kw.add(val)
                device_groups.append({"kw": int(val), "qty": qty, "cat": cat})

            if device_groups:
                # 向后兼容老单值字段
                last = device_groups[-1]
                device_power_kw = float(last["kw"])
                device_type = f"{last['kw']}kW{'直流桩' if last['cat'] == 'DC' else '交流桩'}"

        scenario = extract_scenario(query)
        if any(x in query for x in ("商场", "超市", "购物中心", "写字楼", "商业")):
            scenario = "public"

        slots: dict[str, Any] = {}
        if kva: slots["transformer_kva"] = kva
        if parking_spots: slots["parking_spots"] = parking_spots
        if Pother is not None: slots["Pother"] = Pother
        if device_power_kw: slots["device_power_kw"] = device_power_kw
        if device_type: slots["device_type"] = device_type
        if device_groups: slots["device_groups"] = device_groups  # ★ 多组功率
        slots["scenario"] = scenario
        slots["transformer_type"] = transformer_type
        return slots
