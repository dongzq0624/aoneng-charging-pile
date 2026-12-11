"""QuoteAgent — SKU 匹配 + 报价生成（Stage 2 + Stage 3 合并）。

职责（合并原 sku_node + quote_node 两段确定性逻辑）：
  1. 显式 SKU 快速路径：query 含 "SKU-XXX × N" → 直接报价
  2. 匹配模式：无 selected_skus 但有 capacity_report → 按功率分档匹配 SKU 列表，等用户选
  3. 报价模式：有 selected_skus → quote_engine.calc_quote + PDF 生成

输入（只读）：state.query / capacity_report / selected_skus / sku_list / slots
输出（只写）：state.sku_list / selected_skus / artifact / answer

禁止：自己算容量（InstallAgent 已算过）、碰 variant_planner。
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from app.agent.agents import SubAgent
from app.agent.state import AgentState
from app.core.logging import get_logger

logger = get_logger(__name__)


class QuoteAgent(SubAgent):
    name = "quote"
    description = "SKU 匹配 + 报价生成（合并 Stage 2 + Stage 3）"

    def tool_names(self) -> list[str]:
        return []

    async def run(self, state: AgentState) -> dict[str, Any]:
        query = state.get("query", "")
        capacity_report = state.get("capacity_report") or {}
        selected_skus = state.get("selected_skus") or []
        sku_list = state.get("sku_list") or []
        slots = dict(state.get("slots") or {})

        # ── 0. 标准类型需求识别（规则 2/3/4/6）──
        #    默认国标；仅当用户明确、直接提出欧标/美标需求时才切换；歧义/咨询/否定回落国标。
        #    ★ 全链路一致：若上游 install 阶段已识别非国标标准（slots._standard），
        #      而当前 query 未明确指定标准，则沿用上游标准，避免选方案报价时被重置回国标。
        from app.agent.services.standard_detector import detect_standard_requirement
        _detected_std = detect_standard_requirement(query)
        _existing_std = slots.get("_standard")
        if _detected_std in ("欧标", "美标"):
            slots["_standard"] = _detected_std
            slots["_standard_note"] = f"已按您指定的【{_detected_std}】匹配产品。"
        elif _detected_std == "国标":
            slots["_standard"] = "国标"
            slots["_standard_note"] = "已按【国标】匹配产品。"
        elif _existing_std in ("欧标", "美标"):
            slots["_standard"] = _existing_std
            slots["_standard_note"] = f"沿用方案阶段指定的【{_existing_std}】匹配产品。"
        else:
            slots["_standard"] = "国标"
            slots["_standard_note"] = "未明确指定标准类型，已默认按【国标】匹配产品（如需欧标/美标请明确说明）。"

        # ── 1. 显式 SKU 快速路径（Round 2 用户直接给 SKU）──
        if not selected_skus:
            # 优先用 planner 经 clarification_context 合并了历史上下文的 slot_query：
            # 多轮澄清（上一轮已给 SKU、本轮只补数量）必须靠它命中，否则会把"2台"当成无 SKU 而反复追问。
            sku_text = state.get("slot_query") or query
            explicit = self._extract_explicit_skus(sku_text)
            if explicit:
                logger.info("[quote] 显式 SKU 快速路径: {}", explicit)
                selected_skus = explicit

        # ── 2. 报价模式：有 selected_skus ──
        if selected_skus:
            return await self._calc_quote(selected_skus, sku_list, slots)

        # ── 2.5 选中方案匹配：用户从方案列表选了某套方案（Round 2）──
        #    slots.selected_variant_label + 持久化的 capacity_report.variants → 定位方案 → 匹配产品
        sel_label = slots.get("selected_variant_label")
        if sel_label and capacity_report and capacity_report.get("mode") == "variant_planner":
            variants = capacity_report.get("variants") or []
            sel_variant = next((v for v in variants if v.get("label") == sel_label), None)
            if sel_variant:
                logger.info("[quote] 用户选择方案 {} → 按其档位匹配产品", sel_label)
                return await self._match_skus_from_variant(sel_variant, slots, sel_label)
            return {
                "answer": f"未找到方案 **{sel_label}**，请重新选择。",
                "artifact": {"type": "product_list", "sku_list": [], "recommendations": True,
                             "detail_text": f"未找到方案 {sel_label}，请重新从方案列表中选择。"},
                "trace": [{"node": "quote_agent.variant_not_found", "detail": {"label": sel_label}}],
                "history": [{"role": "assistant", "content": f"未找到方案 {sel_label}，请重新选择。"}],
            }

        # ── 2.6 auto_quote 快捷路径：明确产品 + 单设备 + 报价意图 → 自动选推荐款生成报价单 ──
        #    触发条件（planner 确定性规则已命中）：
        #      slots.auto_quote=True  capacity_report.mode=="single_device"
        #      slots.device_groups 已由 install_agent 回填（kw / cat / qty）
        #    流程：每类功率调 sku_matcher → 取推荐第一项 → 直接 _calc_quote
        if slots.get("auto_quote") and capacity_report.get("mode") == "single_device":
            logger.info("[quote] auto_quote 路径触发 (single_device)")
            return await self._auto_pick_best_and_quote(slots)

        # ── 3. 匹配模式 A：有 capacity_report ──
        #    variant_planner 模式 → 必须走 slots 驱动（slots 里有真实功率档位 device_power_kw + device_qty）
        #      - mixed 推荐 → slots.device_groups 已填
        #      - fast 推荐 → _match_skus_from_slots 内部 fallback 到 device_power_kw
        #    single_device 模式 → 走 _match_skus（n_max_by_category 有值）
        if capacity_report:
            _mode = capacity_report.get("mode", "single_device")
            if _mode == "variant_planner":
                logger.info("[quote] variant_planner mode → 走 _match_skus_from_slots (device_groups={})", bool(slots.get("device_groups")))
                return await self._match_skus_from_slots(query, slots)
            return await self._match_skus(capacity_report, slots)

        # ── 4. 匹配模式 B：有 slots.device_power_kw 但无 capacity_report（quote 快速路径）──
        #    用户给了功率/类型/数量但没给具体 SKU → 按功率+类型查候选产品，等用户选
        if slots.get("device_power_kw") or slots.get("device_type"):
            return await self._match_skus_from_slots(query, slots)

        # ── 5. 无 SKU 无容量无功率 → 提示 ──
        return {
            "answer": "请提供具体的产品型号或设备参数（如功率 kW、桩类型、数量）。",
            "artifact": {
                "type": "product_list",
                "sku_list": [],
                "recommendations": True,
                "detail_text": "请提供具体的产品型号或设备参数（如 120kW 直流桩 × 10 台）。",
            },
            "trace": [{"node": "quote_agent.no_input", "detail": {}}],
            "history": [{"role": "assistant", "content": "请提供具体的产品型号或设备参数（如功率 kW、桩类型、数量）。"}],
        }

    # ── 显式 SKU 检测（Round 2 快速路径）────────────────────
    def _extract_explicit_skus(self, query: str) -> list[dict[str, Any]]:
        """用户 query 含 SKU + 数量 → 返回 [{sku, qty}]。

        支持格式：
          - "ANDC1-120HP2 × 10"（标准乘法符）
          - "ANDC1-120HP2 x 10" / "*"
          - "10台 ANDC1-120HP2"  ← 前端 submitQuotePicks 发的格式
          - "ANDC1-120HP2 10台"
          - "10台 ANDC1-120HP2 + 5台 ANDC1-60HP2"（多组合）
        """
        results: list[dict[str, Any]] = []
        seen: set[str] = set()

        # 格式 1: SKU 在前，数量在后（ANDC1-120HP2 × 10 / x 10 / * 10 / 10台）
        for m in re.finditer(
            r"([A-Z][A-Z0-9\-]+)\s*(?:[×xX*]\s*(\d+)|(\d+)\s*台)",
            query, re.IGNORECASE,
        ):
            sku = m.group(1).upper()
            qty = int(m.group(2) or m.group(3))
            if sku not in seen:
                seen.add(sku)
                results.append({"sku": sku, "qty": qty})

        # 格式 2: 数量在前，SKU 在后（10台 ANDC1-120HP2）
        for m in re.finditer(
            r"(\d+)\s*台\s*([A-Z][A-Z0-9\-]+)",
            query, re.IGNORECASE,
        ):
            qty = int(m.group(1))
            sku = m.group(2).upper()
            if sku not in seen:
                seen.add(sku)
                results.append({"sku": sku, "qty": qty})

        return results

    # ── 匹配模式 C：用户从多方案列表选中某套方案（Round 2）──
    #    把 variant 的档位展开成 device_groups → 复用 _match_skus_from_slots 匹配产品
    async def _match_skus_from_variant(self, variant: dict, slots: dict, label: str) -> dict[str, Any]:
        device_groups: list[dict[str, Any]] = []
        mixed_tiers = variant.get("mixed_tiers") or []
        if mixed_tiers:
            for tier in mixed_tiers:
                kw = int(tier.get("power_kw") or tier.get("kw") or variant.get("power_kw") or 0)
                qty = int(tier.get("qty") or tier.get("quantity") or 0)
                if kw <= 0 or qty <= 0:
                    continue
                cat = tier.get("cat") or ("AC" if tier.get("speed") == "slow" else "DC")
                device_groups.append({"kw": kw, "qty": qty, "cat": cat})
        else:
            kw = int(variant.get("power_kw") or 0)
            qty = int(variant.get("quantity") or 0)
            if kw > 0 and qty > 0:
                speed = variant.get("speed", "fast")
                cat = "AC" if speed == "slow" else "DC"
                device_groups.append({"kw": kw, "qty": qty, "cat": cat})

        if not device_groups:
            return {
                "answer": f"方案 **{label}** 缺少有效的功率/数量信息，无法匹配产品。",
                "artifact": {"type": "product_list", "sku_list": [], "recommendations": True,
                             "detail_text": f"方案 {label} 参数不完整，无法匹配产品。"},
                "trace": [{"node": "quote_agent.variant_empty", "detail": {"label": label}}],
                "history": [{"role": "assistant", "content": f"方案 {label} 参数不完整，无法匹配产品。"}],
            }

        # 注入 device_groups 到 slots（不污染原 state），复用匹配逻辑
        sub_slots = dict(slots)
        sub_slots["device_groups"] = device_groups
        sub_slots["device_power_kw"] = float(device_groups[0]["kw"])
        sub_slots["device_qty"] = device_groups[0]["qty"]
        sub_slots["variant_speed"] = variant.get("speed", "")
        sub_slots["recommended_label"] = label
        logger.info("[quote] 方案 {} 展开 device_groups={} → 匹配产品", label, device_groups)
        return await self._match_skus_from_slots(label, sub_slots)

    # ── auto_quote：从 device_groups 自动取推荐款 → 直接生成报价单 ──
    #    复用 sku_matcher，每类功率取匹配列表第一项（DB 里的推荐款），
    #    跳过前端产品选型环节，一步到 _calc_quote。
    async def _auto_pick_best_and_quote(self, slots: dict) -> dict[str, Any]:
        device_groups = slots.get("device_groups") or []
        if not device_groups:
            # 防御：没 device_groups 就降级到普通匹配流程
            logger.warning("[quote] auto_quote 但 device_groups 为空 → 降级")
            return await self._match_skus_from_slots("", slots)

        try:
            from app.agent.services.sku_matcher import match_products_with_recommend
        except Exception as exc:
            logger.error("[quote] auto_quote sku_matcher 导入失败: {}", exc)
            return {"answer": "内部错误", "artifact": {"type": "product_recommend", "recommendations": []}, "trace": []}

        # ★ 每类功率 → 查 sku_matcher → 取第一个（推荐款）
        selected_skus: list[dict[str, Any]] = []
        used_product_labels: list[str] = []
        for g in device_groups:
            kw_int = int(g["kw"])
            qty = int(g.get("qty", 1))
            cat = g.get("cat", "DC")
            cat_label = "交流" if cat == "AC" else "直流"

            items = [{"sku": f"{kw_int}kW {cat_label}桩", "category_hint": cat, "qty": qty}]
            try:
                matched, recs = await asyncio.wait_for(
                    match_products_with_recommend(items, standard=slots.get("_standard", "国标")), timeout=15,
                )
            except Exception as exc:
                logger.warning("[quote] auto_quote kw={} 匹配失败: {}", kw_int, exc)
                matched, recs = [], []

            # 先看 matched（DB 里的 exact 匹配），没有再看 recs 第一项
            chosen_sku = None
            chosen_name = ""
            if matched:
                chosen_sku = matched[0].get("sku", "")
                chosen_name = matched[0].get("name", "")
            if not chosen_sku:
                flat: list[dict] = []
                for rec in recs:
                    inner = rec.get("recommendations") if isinstance(rec, dict) else None
                    if inner:
                        flat.extend(inner)
                if flat:
                    chosen_sku = flat[0].get("sku", "")
                    chosen_name = flat[0].get("name", "")

            if chosen_sku:
                selected_skus.append({"sku": chosen_sku, "qty": qty})
                used_product_labels.append(f"{chosen_name or chosen_sku} × {qty} 台")
            else:
                logger.warning("[quote] auto_quote kw={} cat={} 未找到产品", kw_int, cat)

        if not selected_skus:
            # 所有档位都没匹配到产品 → 降级，让用户选
            logger.warning("[quote] auto_quote 无可用产品 → 降级到选型")
            return await self._match_skus_from_slots("", slots)

        logger.info(
            "[quote] auto_quote 选款完成 skus={}",
            [(s["sku"], s["qty"]) for s in selected_skus],
        )

        # ★ 在 slots 里标注"自动选款"，让报价单的 answer 里体现
        auto_slots = dict(slots)
        auto_slots["_auto_quote_summary"] = "、".join(used_product_labels)

        result = await self._calc_quote(selected_skus, [], auto_slots, auto_quote=True)

        # 若报价单生成成功，answer 里标注"自动匹配推荐款"
        if result.get("artifact", {}).get("type") == "quote_card":
            _note = auto_slots.get("_standard_note", "")
            result["answer"] = (
                f"{_note}已自动为您匹配到每类的推荐款产品：{auto_slots.get('_auto_quote_summary')}，"
                f"报价单已生成。"
            )
            # 不单独推 trace，保持 clean
        return result

    # ── 匹配模式 B：quote 快速路径（跳了 install，无 capacity_report）──
    #    支持多组功率同时查询：slots["device_groups"]=[{kw, qty, cat}, ...]
    #    向后兼容：只有单 device_power_kw 也能走
    async def _match_skus_from_slots(self, query: str, slots: dict) -> dict[str, Any]:
        """用户给了功率/类型/数量但没给具体 SKU → 返回候选列表让用户选。"""
        # ★ 多组优先
        device_groups = slots.get("device_groups") or []
        if not device_groups:
            # 向后兼容：从老单值字段构造
            _kw = slots.get("device_power_kw")
            _dt = slots.get("device_type", "")
            _cat = "AC" if ("交流" in _dt or "AC" in _dt.upper()) else "DC"
            _qty_m = re.search(r"(\d+)\s*台", query)
            device_groups = [{
                "kw": int(_kw) if _kw else 120,
                "qty": int(_qty_m.group(1)) if _qty_m else 1,
                "cat": _cat,
            }]

        logger.info("[quote] slots 驱动匹配 device_groups={}", device_groups)

        try:
            from app.agent.services.sku_matcher import match_products_with_recommend
        except Exception as exc:
            logger.error("[quote] sku_matcher 导入失败: {}", exc)
            return {"answer": "内部错误", "artifact": {"type": "product_recommend", "recommendations": []}, "trace": []}

        # ★ 每组功率 → 独立查产品
        all_groups: list[dict[str, Any]] = []
        detail_lines: list[str] = []
        total_skus = 0

        for g in device_groups:
            kw_int = int(g["kw"])
            qty = int(g.get("qty", 1))
            cat = g.get("cat", "DC")
            cat_label = "交流" if cat == "AC" else "直流"
            cat_zh = f"{cat_label}桩"

            items = [{
                "sku": f"{kw_int}kW {cat_label}桩",
                "category_hint": cat,
                "qty": qty,
            }]
            try:
                matched, recs = await asyncio.wait_for(
                    match_products_with_recommend(items, standard=slots.get("_standard", "国标")), timeout=15,
                )
            except Exception as exc:
                logger.warning("[quote] 多组匹配 kw={} 失败: {}", kw_int, exc)
                matched, recs = [], []

            flat_recs: list[dict[str, Any]] = []
            for rec in recs:
                inner = rec.get("recommendations") if isinstance(rec, dict) else None
                if inner:
                    flat_recs.extend(inner)
            all_skus = matched + flat_recs

            if not all_skus:
                detail_lines.append(f"  • ⚠️ {kw_int}kW {cat_zh} × {qty} 台 — 未找到匹配产品")
                continue

            total_skus += len(all_skus)
            group_key = f"{kw_int}_{cat}"
            all_groups.append({
                "group_key": group_key,
                "parsed": {"kw": kw_int, "category": cat_zh, "qty": qty},
                "recommendations": [
                    {
                        **s,
                        "kw_display": f"{kw_int}kW",
                        "price_display": f"¥{(s.get('price_cents', 0) / 100):,.0f}",
                    }
                    for s in all_skus
                ],
            })
            detail_lines.append(
                f"  • **{kw_int}kW {cat_zh} × {qty} 台**：\n"
                + "\n".join(
                    f"      `{s['sku']}` — {s.get('name','')}【{s.get('standard','国标')}】（¥{(s.get('price_cents',0)/100):,.0f}）"
                    for s in all_skus
                )
            )

        if not all_groups:
            answer = "未找到匹配产品，请确认参数。"
        else:
            answer = f"找到 {total_skus} 款产品，共 {len(all_groups)} 组，请在每组中选一款。"

        artifact = {
            "type": "product_recommend",
            "recommendations": all_groups,
            "preserved_slots": {"customer_name": slots.get("customer_name")},
            "detail_text": (
                f"⚙️ {slots.get('_standard_note', '')}\n\n"
                f"📋 **满足条件的产品清单**（{len(all_groups)} 组）：\n\n"
                + "\n\n".join(detail_lines)
                + "\n\n✅ 请在每组中勾选型号，然后点击「确认生成报价单」。"
            ),
        }

        logger.info("[quote] 多组匹配完成 groups={} total_skus={}", len(all_groups), total_skus)

        return {
            "sku_list": [],
            "artifact": artifact,
            "answer": answer,
            "trace": [{
                "node": "quote_agent.match_from_slots",
                "detail": {"groups": len(all_groups), "device_groups": device_groups}
            }],
            "history": [{"role": "assistant", "content": answer}],
        }

    # ── 匹配模式（原 sku_node 逻辑）────────────────────────
    async def _match_skus(self, capacity_report: dict, slots: dict) -> dict[str, Any]:
        n_max = capacity_report.get("n_max_by_category") or {}
        calc_mode = capacity_report.get("mode", "single_device")
        sku_list: list[dict[str, Any]] = []

        # 单设备路径：只有一个功率档
        if calc_mode == "single_device":
            device_kw = capacity_report.get("device_power_kw") or 120
            n = capacity_report.get("n_max", 0)
            cat = "AC" if "交流" in str(slots.get("device_type", "")) else "DC"
            n_max = {cat: n}

        try:
            from app.agent.services.sku_matcher import match_products_with_recommend

            for cat, n in n_max.items():
                if not n:
                    continue
                cat_label = "交流" if cat == "AC" else "直流"
                power_kw = 7 if cat == "AC" else 120
                items = [{
                    "sku": f"{power_kw}kW {cat_label}桩",
                    "category_hint": cat,
                    "qty": n,
                }]
                matched, recs = await asyncio.wait_for(
                    match_products_with_recommend(items, standard=slots.get("_standard", "国标")), timeout=15,
                )
                # ★ power_category 匹配全部进 recs，fallback 只在 recs 也为空时才触发
                if not matched and not recs:
                    matched, recs = await match_products_with_recommend(
                        [{"category_hint": cat, "sku": cat_label}],
                        standard=slots.get("_standard", "国标"),
                    )

                # ★ sku_matcher recs 嵌套结构 → 展平
                flat_recs: list[dict[str, Any]] = []
                for rec in recs:
                    inner = rec.get("recommendations") if isinstance(rec, dict) else None
                    if inner:
                        flat_recs.extend(inner)
                all_skus = matched + flat_recs

                sku_list.append({
                    "kw": slots.get("device_power_kw", power_kw),
                    "category": cat,
                    "skus": all_skus,
                    "suggested_qty": n,
                })
        except Exception as exc:  # noqa: BLE001
            logger.error("[quote] SKU 匹配失败 error_type={}: {}", type(exc).__name__, exc)
            sku_list = []

        # ★ 构建前端 product_recommend schema（多组，install_then_quote 可能 AC/DC 多档）
        if not sku_list:
            answer = "未找到完全匹配的产品，建议联系销售顾问确认具体型号和价格。"
            artifact = {
                "type": "product_recommend",
                "recommendations": [],
                "preserved_slots": {"customer_name": slots.get("customer_name")},
                "detail_text": answer,
            }
        else:
            groups = []
            for group in sku_list:
                cat = group.get("category", "DC")
                cat_label = "交流桩" if cat == "AC" else "直流桩"
                kw_int = int(group.get("kw", 120))
                rec_items = group.get("skus", [])
                groups.append({
                    "group_key": f"{kw_int}_{cat}",
                    "parsed": {"kw": kw_int, "category": cat_label, "qty": group.get("suggested_qty")},
                    "recommendations": [
                        {
                            **s,
                            "kw_display": f"{kw_int}kW",
                            "price_display": f"¥{(s.get('price_cents', 0) / 100):,.0f}",
                        }
                        for s in rec_items
                    ],
                })
            artifact = {
                "type": "product_recommend",
                "recommendations": groups,
                "preserved_slots": {"customer_name": slots.get("customer_name")},
                "detail_text": (
                    f"⚙️ {slots.get('_standard_note', '')}\n\n"
                    f"📋 **可匹配产品清单**（{len(groups)} 组）：\n\n"
                    + "\n\n".join(
                        f"**{g['parsed']['category']} · {g['parsed']['kw']}kW · 建议 {g['parsed']['qty']} 台**：\n"
                        + "\n".join(
                            f"  • `{s['sku']}` — {s.get('name','')}【{s.get('standard','国标')}】（¥{(s.get('price_cents',0)/100):,.0f}）"
                            for s in g["recommendations"]
                        )
                        for g in groups
                    )
                    + "\n\n✅ 请在右侧卡片中勾选每组型号，然后点击「生成报价」。"
                ),
            }
            answer = "已为每组设备找到候选产品，请在卡片中选择型号。"

        logger.info("[quote] 匹配完成 groups={} total_skus={}",
                    len(sku_list), sum(len(g.get("skus", [])) for g in sku_list))

        return {
            "sku_list": [],  # artifact 已包含完整 product_recommend schema
            "artifact": artifact,
            "answer": answer,
            "trace": [{"node": "quote_agent.match", "detail": {"groups": len(sku_list)}}],
            "history": [{"role": "assistant", "content": answer}],
        }

    # ── 报价模式（原 quote_node 逻辑）──────────────────────
    async def _calc_quote(
        self, selected_skus: list[dict], sku_list: list[dict], slots: dict,
        auto_quote: bool = False,
    ) -> dict[str, Any]:
        calc_t0 = time.perf_counter()
        # 兜底：selected_skus 为空时从 sku_list 默认取第一档第一种
        if not selected_skus:
            for group in sku_list:
                suggested = group.get("suggested_qty", 0)
                if suggested and group.get("skus"):
                    first = group["skus"][0]
                    selected_skus.append({"sku": first.get("sku", ""), "qty": suggested})
            logger.info("[quote] 无显式 SKU，使用默认匹配: {}", selected_skus)

        if not selected_skus:
            return {
                "error": "未找到可报价的产品，请先选择型号。",
                "answer": "报价生成失败：没有可用的产品型号。",
                "trace": [{"node": "quote_agent.no_sku", "detail": {}}],
            }

        # ★ 从 DB 查产品目录补 price（quote_engine 不查 DB，必须调用方补）
        from app.core.database import AsyncSessionLocal
        from sqlalchemy import select
        from app.models.db.product import Product

        sku_codes = [s["sku"] for s in selected_skus if s.get("sku")]
        sku_price_map: dict[str, dict] = {}
        sku_std_map: dict[str, str] = {}  # 显式 SKU 路径：标注每个型号的真实执行标准（规则 5）
        async with AsyncSessionLocal() as db:
            rows = (await db.scalars(
                select(Product).where(Product.sku.in_(sku_codes), Product.status == 1),
            )).all()
            if rows:
                from app.models.db.product import ProductSpec, extract_standard
                pids = [p.id for p in rows]
                spec_rows = (await db.scalars(
                    select(ProductSpec).where(ProductSpec.product_id.in_(pids))
                )).all()
                by_pid: dict[int, list] = {}
                for sp in spec_rows:
                    by_pid.setdefault(sp.product_id, []).append(sp)
                for p in rows:
                    sku_std_map[p.sku] = extract_standard(by_pid.get(p.id, []), p.name or "")
            for p in rows:
                sku_price_map[p.sku] = {
                    "sku": p.sku,
                    "name": p.name,
                    "price": int(round(float(p.price or 0) * 100)),  # 元→分
                    "qty": 0,  # 下面填
                }

        # 合并 price 到 selected_skus，找不到 DB 条目的 SKU → 跳过（警告）
        priced_skus: list[dict] = []
        for s in selected_skus:
            code = s.get("sku", "")
            qty = int(s.get("qty", 1))
            product = sku_price_map.get(code)
            if not product or product["price"] <= 0:
                logger.warning("[quote] SKU 无 DB 记录或 price=0, 跳过: {}", code)
                continue
            priced_skus.append({
                "sku": product["sku"],
                "name": product["name"],
                "price": product["price"],   # 单位：分
                "qty": qty,
            })

        if not priced_skus:
            return {
                "error": f"以下 SKU 未在产品目录中找到：{sku_codes}",
                "answer": "报价生成失败：所选型号未在产品目录中登记。",
                "trace": [{"node": "quote_agent.sku_not_found", "detail": {"skus": sku_codes}}],
            }

        logger.info("[quote] DB 查价成功 sku_map={} → priced={}", list(sku_price_map.keys()), priced_skus)

        # 报价计算（quote_engine 是确定性引擎，不碰 DB，必须传完整 price）
        try:
            from app.services.quote_engine import calc_quote
            config = {
                "skus": priced_skus,  # ★ key 必须是 "skus"
                "install_items": [],
                "custom_installs": [],
            }
            view, amount_cents = calc_quote(config)
        except Exception as exc:  # noqa: BLE001
            logger.error("[quote] calc_quote 失败 error_type={}: {}", type(exc).__name__, exc)
            return {
                "error": f"报价计算失败：{exc}",
                "answer": f"报价生成失败：{exc}",
                "trace": [{"node": "quote_agent.calc_error", "detail": {"error": str(exc)}}],
            }

        # PDF 生成（不阻塞报价）
        pdf_path = None
        try:
            from app.services.quote_pdf import generate_quote_pdf
            import os
            os.makedirs("./storage/quotes", exist_ok=True)
            quote_no = f"Q{int(time.time()) % 100000000:08d}"

            # ★ 给 PDF generator 补齐所有期望字段（否则金额/客户/日期/单位全错）
            _now_str = time.strftime("%Y-%m-%d %H:%M:%S")
            pdf_view = dict(view)
            pdf_view["quote_no"] = quote_no
            pdf_view["no"] = quote_no                      # PDF 读这个
            pdf_view["customer"] = slots.get("customer_name") or ""
            pdf_view["created_at"] = _now_str
            pdf_view["product_total"] = int(amount_cents)  # PDF 读顶层 product_total
            for _s in pdf_view.get("skus", []):
                _s["unit"] = "台"                          # 强制单位（充电桩业务）
                _s.setdefault("remark", "")

            pdf_bytes = generate_quote_pdf(pdf_view)
            pdf_path = f"./storage/quotes/{quote_no}.pdf"
            with open(pdf_path, "wb") as f:
                f.write(pdf_bytes)
            logger.info("[quote] PDF 生成成功 path={}", pdf_path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[quote] PDF 生成失败（不阻塞报价）error_type={}: {}", type(exc).__name__, exc)

        # 构建 artifact + answer
        amount_yuan = amount_cents / 100 if amount_cents else 0
        skus_detail = [{"sku": s.get("sku"), "qty": s.get("qty", 0)} for s in selected_skus]

        quote_no = view.get("quote_no", f"Q{int(time.time()) % 100000000:08d}")

        # ★ 构建人类可读的报价明细文本
        detail_lines = [
            f"🧾 **报价单 {quote_no}**",
            "",
            f"**合计金额：¥{amount_yuan:,.0f}**",
            "",
            "📦 **产品明细**：",
        ]
        _stds_in_quote: list[str] = []
        for d in skus_detail:
            _std = sku_std_map.get(d["sku"], "国标")
            if _std not in _stds_in_quote:
                _stds_in_quote.append(_std)
            detail_lines.append(f"  • {d['sku']}【{_std}】 × {d['qty']} 台")
        if _stds_in_quote:
            detail_lines.insert(4, "")
            detail_lines.insert(4, f"⚙️ 所选型号执行标准：{'、'.join(_stds_in_quote)}")
        if pdf_path:
            detail_lines.append("")
            detail_lines.append(f"📄 PDF 已生成")
        detail_text = "\n".join(detail_lines)

        # ★ 构建 quote_view（前端 _quoteViewToDetail 直接消费这个结构渲染 Drawer）
        #    calc_quote 返回的 view 字段名（skus/install_items/custom_installs）
        #    前端期望 quote_view 字段（skus/accessories/services）
        _now_str = time.strftime("%Y-%m-%d %H:%M:%S")

        # ★ 金额大写（中文）
        _digits = "零壹贰叁肆伍陆柒捌玖"
        _units = ["", "拾", "佰", "仟", "万", "拾", "佰", "仟", "亿", "拾", "佰", "仟"]
        yuan_int = int(amount_yuan)
        if yuan_int == 0:
            amount_in_words = "零元"
        else:
            s = str(yuan_int)
            result = ""
            zero_flag = False
            for i, ch in enumerate(s):
                digit = int(ch)
                unit_idx = len(s) - 1 - i
                if digit == 0:
                    zero_flag = True
                    if unit_idx in (4, 8):
                        result += _units[unit_idx]
                        zero_flag = False
                else:
                    if zero_flag:
                        result += "零"
                        zero_flag = False
                    result += _digits[digit] + _units[unit_idx]
            amount_in_words = result + "元"

        accessories = []
        for it in view.get("install_items", []) + view.get("custom_installs", []):
            accessories.append({
                "name": it.get("name", ""),
                "price": int(it.get("price", 0)),
            })

        # ★ post-process skus：补 unit / remark（图示格式要这两列）
        skus_with_unit = []
        for s in view.get("skus", []):
            skus_with_unit.append({
                **s,
                "unit": "台",       # 充电桩业务单位固定"台"（图示格式）
                "remark": "",       # 图示格式留空
                "standard": sku_std_map.get(s.get("sku", ""), "国标"),
            })

        quote_view = {
            "skus": skus_with_unit,                 # 带 unit + remark
            "accessories": accessories,
            "services": [],
            "created_at": _now_str,
            "remark": "",
        }

        pdf_url = (
            f"/storage/quotes/{quote_no}.pdf"
            if pdf_path else None
        )

        artifact = {
            "type": "quote_card",
            # ── 字段别名对齐前端模板（quote_card Drawer + 卡片）──
            "quote_no": quote_no,
            "no": quote_no,
            "status": "preview",
            "amount": amount_cents,                 # 单位：分
            "total_amount": amount_cents,           # 后端 agent-save 校验要这个 key
            "amount_yuan": f"{amount_yuan:,.0f}",
            "total_amount_in_words": amount_in_words,  # ★ 图示格式底部大写金额
            "pdf_path": pdf_path,
            "pdf_url": pdf_url,
            "customer_name": slots.get("customer_name") or "",
            "customer": slots.get("customer_name") or "",  # 前端 Drawer 用 art.customer
            "created_at": _now_str,                    # ★ 图示格式日期
            "skus": skus_detail,
            "config": {
                "skus": view.get("skus", []),
                "install_items": view.get("install_items", []),
                "custom_installs": view.get("custom_installs", []),
            },
            "quote_view": quote_view,
            "detail_text": detail_text,
            "remark": "",
        }

        answer = detail_text

        logger.info("[quote] 完成 quote_no={} amount={}", quote_no, amount_cents)

        return {
            "artifact": artifact,
            "answer": answer,
            "trace": [
                {"node": "quote_agent.calc", "detail": {
                    "duration_ms": round((time.perf_counter() - calc_t0) * 1000, 2),
                }},
                {"node": "quote_agent", "detail": {
                    "quote_no": quote_no,
                    "amount": amount_cents,
                    "amount_yuan": round(amount_yuan, 2),
                    "sku_count": len(priced_skus),
                    "auto_quote": auto_quote,
                    "pdf_generated": bool(pdf_path),
                }},
            ],
            "history": [{"role": "assistant", "content": answer}],
        }
