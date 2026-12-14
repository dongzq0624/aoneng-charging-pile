"""InstallAgent — 确定性容量评估。

职责：
  1. 槽位校验 — transformer_kva / parking_spots / Pother 等必需项检测
  2. 多方案 or 单设备确定性计算
  3. 调用 services.capacity_detail 生成人类可读的 Markdown 详细计算过程
  4. 构建 capacity_report artifact（含 detail_text）

输入（只读）：state.intent / state.slots
输出（只写）：state.capacity_report / missing_slots / artifact / answer
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from app.agent.agents import SubAgent
from app.agent.state import AgentState
from app.agent.services.standard_detector import detect_standard_requirement
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── 场景标签映射（install_rules 已有一份，这里保持一致）──────────
_SCENARIO_LABELS: dict[str, str] = {
    "residential": "小区住宅",
    "park": "公园/景区",
    "commercial": "商场/商业体",
    "public_hw": "高速/路边公共快充站",
    "public": "公共快充站",
    "ridehailing": "网约车/出租车场站",
    "fleet": "车队/公交场站",
    "factory": "厂区员工固定",
}

_DEVICE_TYPE_LABELS: dict[str, str] = {
    "dedicated": "充电桩独立专用变压器",
    "shared_residential": "小区共用变压器",
    "shared_commercial": "商场/商业体共用变压器",
    "shared_public_station": "公共充电站共用变压器",
    "shared_unknown": "共用变压器（类型待确认）",
    "unknown": "变压器",
}


# ── 必需槽位定义（严格 4 种 canonical intent）──────────
_REQUIRED_SLOTS_BY_INTENT: dict[str, list[str]] = {
    "install": ["transformer_kva"],
    # install_then_quote：正常路径需要 transformer_kva（缺了走 clarify），
    # 但 planner 的 auto_quote 路径（明确设备+报价词）会通过 slots.auto_quote 标记跳过
    "install_then_quote": ["transformer_kva"],
    "quote": ["transformer_kva", "device_power_kw"],
}


class InstallAgent(SubAgent):
    name = "install"
    description = "确定性容量评估（槽位校验 + 单设备/多方案计算）"

    def tool_names(self) -> list[str]:
        return []

    async def run(self, state: AgentState) -> dict[str, Any]:
        intent = state.get("intent", "knowledge_qa")
        query = state.get("query", "")
        slots = dict(state.get("slots") or {})

     # 整体计时（最终 install_agent 顶层 trace 用）
        agent_t0 = time.perf_counter()

     # ★ 识别执行标准（默认国标，用户明确指定欧标/美标才切换）—— 贯穿方案生成全链路
        standard = detect_standard_requirement(query) or "国标"
        slots["_standard"] = standard

     # ── 0. Round 2 快速路径：已有容量报告 + 用户已选 SKU → 跳过 ──
        existing_report = state.get("capacity_report")
        existing_skus = state.get("selected_skus") or []
        if existing_report and existing_skus:
            return {}  # 什么都不写，让 state 原样传递

     # ── 1. 槽位校验 ──
        t0 = time.perf_counter()
        missing = self._validate_slots(intent, slots)
        validate_ms = round((time.perf_counter() - t0) * 1000, 2)

        # ★ auto_quote 路径豁免：planner 检测到"明确设备+报价词"场景时，
        #   会在 slots 里写 auto_quote=True。此时即使缺 transformer_kva 也不卡在 clarify，
        #   而是用默认 1000kVA dedicated 估算容量后直接跑 install+quote。
        #   正常 install_then_quote 路径不豁免（比如 ea_04 模糊 query 仍会触发 clarify）
        if missing and slots.get("auto_quote") and missing == ["transformer_kva"]:
            missing = []
            logger.info("[install] auto_quote 路径，豁免 transformer_kva 缺失")

        if missing and not existing_report:
            logger.info("[install] 缺槽位: {}", missing)
            return {
                "missing_slots": missing,
                "trace": [{"node": "install_agent.validate", "detail": {
                    "missing": missing, "missing_count": len(missing), "intent": intent,
                    "duration_ms": validate_ms,
                }}],
            }

        # ── 1.5 槽位默认值填充（仅 auto_quote 路径）──
        if not slots.get("transformer_kva"):
            _default_kva = 1000
            slots["transformer_kva"] = _default_kva
            slots["transformer_type"] = slots.get("transformer_type") or "dedicated"
            logger.info("[install] auto_quote 路径，使用默认 {}kVA dedicated", _default_kva)

        # ── 2. 确定性计算 ──
        report: dict[str, Any]
        calc_mode: str
        t_engine = time.perf_counter()

        try:
            from app.agent.services.slot_parser import extract_install_devices
            # ★ 识别用户是否显式要求同时装多种型号（如"同时装120kW和480kW"）
            #   ≥2 个不同功率 → 必须走多型号混合规划，single_device 只能算单一型号，会丢失用户要求
            multi_model_requested = len(extract_install_devices(query)) >= 2
            # ★ variant_planner 触发条件：
            #   1) 槽位有多个车位（parking_spots > 1）→ 多方案
            #   2) 用户显式指定 ≥2 种型号 → 多型号混合方案（即使未提车位，也按容量分层）
            if (slots.get("parking_spots", 0) > 1 or multi_model_requested) and slots.get("transformer_kva"):
                # 多方案
                _out = await asyncio.wait_for(self._run_variant_planner(query, slots, standard), timeout=20)
                report = _out if isinstance(_out, dict) else {"plans": _out}
                calc_mode = "variant_planner"
            else:
                # 单设备（install / quote / install_then_quote 单台场景）
                _out = await asyncio.wait_for(self._run_single_device_evaluate(slots), timeout=10)
                report = _out if isinstance(_out, dict) else {}
                calc_mode = "single_device"
        except Exception as exc:  # noqa: BLE001
            logger.error("[install] 评估失败 error_type={}: {}", type(exc).__name__, exc)
            return {
                "error": f"容量评估失败：{exc}",
                "trace": [{"node": "install_agent.engine_error", "detail": {
                    "error": str(exc), "intent": intent,
                    "duration_ms": round((time.perf_counter() - t_engine) * 1000, 2),
                }}],
            }

        # ── 3. 构建 capacity_report 标准化结构 ──
        variants_list: list[dict[str, Any]] = []
        summary: dict[str, Any] = {}
        n_max_by_category: dict[str, Any] = {}

        if calc_mode == "variant_planner":
            # ★ variant_planner 返回 {summary, variants, recommended} —— 解析
            summary = report.get("summary") or {}
            variants_list = report.get("variants") or report.get("plans") or []
            # ★ p_limit_kW 在 summary 里，不在 report 顶层
            p_limit = summary.get("P_limit_kW", 0)
            capacity_ok = bool(variants_list)  # 有可用方案 → 容量 OK

            # n_max = 最快方案的 n_max（方案列表里的 quantity）
            n_max = 0
            if variants_list:
                _fast = [v for v in variants_list if v.get("speed") == "fast"]
                _ref = _fast[0] if _fast else variants_list[0]
                n_max = _ref.get("n_max", _ref.get("quantity", 0)) or 0

            # ★ 额外业务过滤：用户没说偏好时，纯交流低利用率方案（<50%）过滤掉
            user_intent = summary.get("user_intent", {})
            has_pref = any([
                user_intent.get("want_fast"), user_intent.get("want_slow"),
                user_intent.get("want_mixed"), user_intent.get("want_both"),
            ])
            if not has_pref and variants_list:
                before = len(variants_list)
                variants_list = [
                    v for v in variants_list
                    if not (v.get("speed") == "slow" and v.get("utilization_pct", 100) < 50)
                ]
                if len(variants_list) < 2:
                    # 过滤后只剩 0~1 套 → 保留前 2 套兜底
                    variants_list = report.get("variants") or []
                logger.info("[install] 业务过滤 纯交流低利用率 {} → {}", before, len(variants_list))
        else:
            # single_device：从 evaluate_capacity 结果取
            p_limit = report.get("P_limit_kW", report.get("p_limit_kW", 0))
            n_max = report.get("N_max", report.get("n_max", 0))
            # ★ capacity_ok：evaluate_capacity 的 ok 字段只有在 S<=0/P_single<=0 时才 False，
            #   P_limit<=0 / N_max<=0 / over_capacity 时也应该判 False
            _raw_ok = report.get("ok", True)
            _over = report.get("over_capacity", False)
            _n_max = report.get("N_max", 0)
            capacity_ok = _raw_ok and not _over and _n_max > 0

        # ★ 提取标准合规信息（variant_planner 在 summary 里写了 standard/compliance）
        report_standard = (summary or {}).get("standard") or slots.get("_standard") or "国标"
        report_compliance = (summary or {}).get("compliance") or {
            "standard": report_standard, "verified": True, "conflicts": [],
        }
        capacity_report: dict[str, Any] = {
            "mode": calc_mode,
            "transformer_kva": slots.get("transformer_kva"),
            "device_power_kw": slots.get("device_power_kw"),
            "p_limit_kW": p_limit,
            "n_max": n_max,
            "n_max_by_category": n_max_by_category,
            "capacity_ok": capacity_ok,
            "standard": report_standard,            # ★ 本方案执行标准
            "compliance": report_compliance,        # ★ 合规校验结果
            "summary": summary if calc_mode == "variant_planner" else None,
            "variants": variants_list if calc_mode == "variant_planner" else None,
            "recommended": (report.get("recommended") or "") if calc_mode == "variant_planner" else None,
            "raw": report,
        }

        # ── 4. 生成人类可读的详细计算过程 Markdown ──
        detail_text = self._build_detail_text(report, calc_mode, slots, variants_list=variants_list, summary=summary)

        # ★ 5.5 回填 slots（install_then_quote 路径自动用推荐方案 → skip clarify）
        # 让 graph 路由到 quote_agent 时，slots 里有功率档位 + 数量，直接做 SKU 匹配
        if calc_mode == "variant_planner" and variants_list:
            recommended_label = report.get("recommended") or ""
            rec_variant = None
            if recommended_label:
                rec_variant = next(
                    (v for v in variants_list if v.get("label") == recommended_label),
                    None,
                )
            if not rec_variant:
                rec_variant = next(
                    (v for v in variants_list if v.get("speed") == "fast"),
                    variants_list[0],
                )
            if rec_variant:
                # 回填：推荐方案的功率档位 + 数量
                slots["device_power_kw"] = rec_variant.get("power_kw")
                slots["device_qty"] = rec_variant.get("quantity")
                slots["variant_speed"] = rec_variant.get("speed", "fast")
                slots["recommended_label"] = rec_variant.get("label", "")
                # ★ device_groups：所有方案类型都填（让 quote_agent 直接用真实档位匹配）
                #   - mixed 方案 → 展开多组 DC + AC
                #   - fast 纯直流 → 1 组 DC
                #   - slow 纯交流 → 1 组 AC
                v_speed = rec_variant.get("speed", "fast")
                if v_speed == "mixed" and rec_variant.get("mixed_tiers"):
                    slots["device_groups"] = [
                        {
                            "kw": mt.get("power_kw"),
                            "cat": "DC" if mt.get("speed") == "fast" else "AC",
                            "qty": mt.get("quantity"),
                        }
                        for mt in rec_variant["mixed_tiers"]
                    ]
                else:
                    slots["device_groups"] = [{
                        "kw": rec_variant.get("power_kw"),
                        "cat": "DC" if v_speed == "fast" else "AC",
                        "qty": rec_variant.get("quantity"),
                    }]
        elif calc_mode == "single_device":
            # ★ single_device 模式：回填单组 device_groups（auto_quote 路径必需）
            _device_kw = report.get("device_power_kw") or slots.get("device_power_kw")
            _cat = "AC" if (slots.get("device_type") and "交流" in str(slots.get("device_type"))) else "DC"
            slots["device_power_kw"] = _device_kw
            slots["device_qty"] = n_max
            slots["device_groups"] = [{
                "kw": _device_kw,
                "cat": _cat,
                "qty": n_max,
            }]
            logger.info("[install] single_device 回填 slots.device_groups={}", slots["device_groups"])

        # ── 6. 构建 artifact + answer ──
        # ★ 顺序调整：结论放在 detail_text **末尾**（前端渲染 MarkdownContent），
        #   answer 置空 —— 不再在顶部 token 流里重复渲染。
        artifact = {
            "type": "capacity_report",
            "mode": capacity_report.get("mode"),
            "variants": capacity_report.get("variants"),
            "recommended": capacity_report.get("recommended"),
            "p_limit_kW": p_limit,
            "n_max": n_max,
            "n_max_by_category": n_max_by_category,
            "capacity_ok": capacity_ok,
            "standard": capacity_report.get("standard"),        # ★ 执行标准（前端展示）
            "compliance": capacity_report.get("compliance"),    # ★ 合规校验（前端展示冲突）
            "plans": capacity_report.get("plans"),
            "detail_text": detail_text,  # ★ 人类可读 Markdown 计算过程
        }

        # ★ 简短结论追加到 detail_text 末尾（"先过程后结论"的阅读顺序）
        conclusion_line = self._build_conclusion_line(capacity_ok, calc_mode, n_max)
        if conclusion_line:
            if artifact["detail_text"]:
                artifact["detail_text"] += "\n\n---\n\n" + conclusion_line
            else:
                artifact["detail_text"] = conclusion_line

        # answer 置空 —— 避免在顶部 token 流里渲染（artifact 已经包含了完整内容）
        answer = ""

        logger.info("[install] 完成 mode={} n_max={} capacity_ok={}", calc_mode, n_max, capacity_ok)

        return {
            "capacity_report": capacity_report,
            "artifact": artifact,
            "answer": answer,
            "slots": {**slots, "capacity_n_max": n_max},
            "trace": [
                {
                    "node": "install_agent.engine", "detail": {
                        "mode": calc_mode, "engine_ms": round((time.perf_counter() - t_engine) * 1000, 2),
                        "duration_ms": round((time.perf_counter() - t_engine) * 1000, 2),
                    },
                },
                {"node": "install_agent.report", "detail": {
                    "mode": calc_mode, "n_max": n_max, "capacity_ok": capacity_ok,
                    "variant_count": len(variants_list) if calc_mode == "variant_planner" else (1 if capacity_ok else 0),
                    "standard": report_standard,
                    "transformer_kva": slots.get("transformer_kva"),
                    "parking_spots": slots.get("parking_spots"),
                    "scenario": slots.get("scenario"),
                    "recommended": capacity_report.get("recommended"),
                    "duration_ms": round((time.perf_counter() - agent_t0) * 1000, 2),
                }},
            ],
            "history": [],  # 不再写 history（answer 为空）
        }

    def _build_conclusion_line(self, capacity_ok: bool, calc_mode: str, n_max: int) -> str:
        """构建简短结论 —— 放在 detail_text 末尾。"""
        if not capacity_ok:
            return f"**结论：** 当前场景可承载设备为 **0** 台，建议增容变压器或降低总功率。"
        if calc_mode == "variant_planner":
            # ★ 用户要求：多方案结论中不展示"多少台"，只提示选择方案后报价
            return "**结论：** 已生成多套配置方案，请选择其中一套后进行产品匹配与报价。"
        return f"**结论：** 容量评估完成 —— 可承载最多 **{n_max}** 台设备。"

    # ── 生成人类可读详细计算过程 ──────────────────────────────────
    def _build_detail_text(
        self, report: dict, calc_mode: str, slots: dict,
        variants_list: list | None = None, summary: dict | None = None,
    ) -> str:
        """生成详细计算过程。variant_planner 模式输出多方案对比 Markdown。"""
        if calc_mode == "variant_planner":
            return self._build_variant_detail_text(
                report, slots, variants_list or [], summary or {},
            )
        return self._build_single_device_detail_text(report, slots)

    def _build_variant_detail_text(
        self, report: dict, slots: dict,
        variants: list[dict], summary: dict,
    ) -> str:
        """多方案对比 Markdown（含详细计算过程，前端 MarkdownContent 消费）。"""
        if not variants:
            return "_当前条件下未生成可行方案，建议调整变压器容量或车位数量再试。_"

        from app.services.install_rules import KX_TABLE

        transformer_kva = slots.get("transformer_kva") or summary.get("transformer_kva", 0)
        parking_spots = slots.get("parking_spots") or summary.get("parking_spots", 0)
        scenario = slots.get("scenario") or summary.get("scenario") or "residential"
        transformer_type = summary.get("transformer_type") or slots.get("transformer_type", "dedicated")
        p_limit_kw = summary.get("P_limit_kW", 0)
        pother = summary.get("Pother", slots.get("Pother", 0))
        load_limit = summary.get("load_limit", 0.75)
        cos_phi = summary.get("cos_phi", 0.95)
        kx_fast = KX_TABLE.get((scenario, "fast"), 0.40)
        kx_slow = KX_TABLE.get((scenario, "slow"), 0.33)
        scenario_label = _SCENARIO_LABELS.get(scenario, scenario)
        tt_label = _DEVICE_TYPE_LABELS.get(transformer_type, "变压器")

        # ★ 多型号 + 无车位场景：方案按容量利用率分层，车位覆盖率无意义，展示需降级
        _usp = summary.get("user_specified_powers") or []
        is_multi_model = bool(summary.get("strict_user_powers")) and len(_usp) >= 2
        no_spots = not parking_spots

        lines: list[str] = []
        # ★ 执行标准（合规约束，默认国标）
        _std = summary.get("standard") or "国标"
        lines.append(f"## 执行标准：{_std}")
        lines.append("")
        _compliance = summary.get("compliance") or {}
        if _compliance.get("conflicts"):
            lines.append("> ⚠️ **合规提示**：以下用户指定项与【" + _std + "】在售产品不匹配，方案已按标准档位池生成：")
            for c in _compliance["conflicts"]:
                lines.append(f"> - {c}")
            lines.append("")
        # ── 1. 配置前提 ──
        lines.append("## 📐 配置前提")
        lines.append("")
        lines.append(f"- **变压器**：{transformer_kva} kVA（{tt_label}）")
        if is_multi_model and no_spots:
            lines.append("- **车位数量**：未指定（方案按变压器容量利用率分层，不受车位约束）")
        else:
            lines.append(f"- **车位数量**：{parking_spots} 个")
        lines.append(f"- **应用场景**：{scenario_label}")
        lines.append("")

        # ── 2. 详细计算过程 ──
        lines.append("## 🧮 容量计算过程")
        lines.append("")
        lines.append("**① 变压器可用充电功率上限：**")
        lines.append(
            f"> P_limit = S × {load_limit:g} × {cos_phi:g} − Pother  "
            f"= {transformer_kva} × {load_limit:g} × {cos_phi:g} − {pother:g}  "
            f"= **{p_limit_kw:.1f} kW**"
        )
        lines.append(f"> （{load_limit:g} = 变压器长期负载率上限，{cos_phi:g} = 功率因数 cosφ 补偿后）")
        lines.append("")
        lines.append("**② 同时系数 Kx（取自《场景同时系数表》中值法）：**")
        lines.append(f"> 直流快充 Kx_fast = **{kx_fast}**　|　交流慢充 Kx_slow = **{kx_slow}**")
        lines.append("")
        lines.append("**③ 单桩上限台数公式：**")
        lines.append("> N_max = ⌊ P_limit ÷ (P单桩 × Kx) ⌋")
        lines.append("")
        lines.append("**④ 容量校验规则：**")
        lines.append(f"> 充电总有功 p_charge_sum = Σ(N_i × P_i × Kx_i) ≤ P_limit（{p_limit_kw:.1f} kW）")
        lines.append("")

        # ── 3. 方案对比表 ──
        lines.append("## 📊 方案对比（按推荐度排序）")
        lines.append("")
        lines.append("| # | 方案 | 功率档位 | 数量 | 车位覆盖率 | 变压器利用率 | 场景适配 |")
        lines.append("|---|------|---------|------|-----------|-------------|---------|")
        for i, v in enumerate(variants):
            speed_tag = {"fast": "直流快充", "slow": "交流慢充", "mixed": "交直混合"}.get(v.get("speed", ""), "")
            label = v.get("label", f"方案 {chr(ord('A')+i)}")
            kw = v.get("power_kw", 0)
            qty = v.get("quantity", 0)
            cov = v.get("spots_coverage", 0)
            util = v.get("utilization_pct", 0)
            scene = v.get("suitable_scene", "")
            # 混合方案展示完整型号组合（120kW×7 + 480kW×8），而非只显最大档位
            if v.get("speed") == "mixed" and v.get("mixed_tiers"):
                gear = " + ".join(
                    f"{mt.get('power_kw', 0):g}kW×{mt.get('quantity', 0)}"
                    for mt in v["mixed_tiers"]
                )
            else:
                gear = f"{kw:g}kW {speed_tag}"
            cov_cell = "—" if (is_multi_model and no_spots) else f"{cov:.0f}%"
            lines.append(
                f"| {i+1} | **{label}** | {gear} | {qty}台 | "
                f"{cov_cell} | {util:.0f}% | {scene} |"
            )
        lines.append("")

        # ── 4. 逐方案详情（含容量校验公式展开）──
        recommended_label = report.get("recommended") or ""
        for v in variants:
            label = v.get("label", "")
            is_rec = label == recommended_label
            lines.append(f"### {label}{' ⭐ **推荐方案**' if is_rec else ''}")
            lines.append("")
            lines.append(f"**{v.get('title', '')}**")
            lines.append("")
            speed_tag = {"fast": "直流快充", "slow": "交流慢充", "mixed": "交直混合"}.get(v.get("speed", ""), "")
            util = v.get("utilization_pct", 0)
            cov = v.get("spots_coverage", 0)
            v_speed = v.get("speed", "")
            v_kx = v.get("kx", kx_fast if v_speed != "slow" else kx_slow)
            pcs = v.get("p_charge_sum_kw", 0)
            pl = v.get("p_limit_kw", p_limit_kw)
            qty = v.get("quantity", 0)
            pw = v.get("power_kw", 0)

            lines.append(f"- 类型：{speed_tag}")
            lines.append(f"- 数量：{qty} 台")
            if is_multi_model and no_spots:
                lines.append("- 车位覆盖率：—（未指定车位，按容量利用率分层）")
            else:
                lines.append(f"- 车位覆盖率：**{cov:.0f}%**（{v.get('spots', 0)} 个车位中覆盖 {qty} 台）")
            lines.append(f"- 容量利用率：**{util:.0f}%**")
            lines.append(f"- 容量状态：{v.get('fits_msg', '')}")
            lines.append("")

            # ★ 容量校验公式展开（核心：让用户看到怎么算的）
            if v_speed == "mixed" and v.get("mixed_tiers"):
                terms = []
                for mt in v["mixed_tiers"]:
                    mt_kx = kx_fast if mt.get("speed") == "fast" else kx_slow
                    terms.append(f"{mt.get('quantity', 0)}×{mt.get('power_kw', 0):g}×{mt_kx}")
                lines.append("  **容量校验：**")
                lines.append(f"  > p_charge_sum = {' + '.join(terms)} = **{pcs:.1f} kW**")
                lines.append(f"  > ≤ P_limit {pl:.1f} kW ✅（利用率 {util:.0f}%）")
                lines.append("")
                lines.append("  **混合组合明细：**")
                for mt in v["mixed_tiers"]:
                    sub_speed = "直流" if mt.get("speed") == "fast" else "交流"
                    lines.append(f"  - {sub_speed} {mt.get('power_kw', 0):g}kW × {mt.get('quantity', 0)} 台")
                lines.append("")
            else:
                lines.append("  **容量校验：**")
                lines.append(f"  > p_charge_sum = {qty} × {pw:g} × {v_kx} = **{pcs:.1f} kW**")
                lines.append(f"  > ≤ P_limit {pl:.1f} kW ✅（利用率 {util:.0f}%）")
                lines.append("")

            lines.append(f"- 适用场景：{v.get('suitable_scene', '')}")
            lines.append(f"- 优劣势：{v.get('tradeoff', '')}")
            lines.append("")

        # ── 5. 推荐说明 ──
        if recommended_label:
            lines.append("---")
            lines.append("")
            lines.append(f"### 💡 推荐：**{recommended_label}**")
            for v in variants:
                if v.get("label") == recommended_label:
                    lines.append("")
                    lines.append(
                        f"推荐理由：在容量利用率、车位覆盖率和充电体验之间取得了最佳平衡。"
                        f"{v.get('tradeoff', '')}"
                    )
                    break
            lines.append("")

        return "\n".join(lines)

    def _build_single_device_detail_text(self, report: dict, slots: dict) -> str:
        """单设备容量评估 Markdown（含详细计算过程）。"""
        S = report.get("transformer_kva", 0)
        P_single = report.get("device_power_kw", 0)
        scenario = report.get("scenario") or slots.get("scenario", "residential")
        transformer_type = report.get("transformer_type") or slots.get("transformer_type", "dedicated")
        p_limit = report.get("P_limit_kW", 0)
        n_max = report.get("N_max", 0)
        kx = report.get("simultaneous_coefficient_Kx", 0)
        pother = report.get("Pother", 0)
        load_limit = report.get("load_limit", 0.75)
        cos_phi = report.get("cos_phi", 0.95)
        speed = report.get("device_speed", "fast")
        speed_label = report.get("speed_label", ("直流快充" if speed == "fast" else "交流慢充"))
        scenario_label = report.get("scenario_label") or _SCENARIO_LABELS.get(scenario, scenario)
        tt_label = report.get("transformer_type_label") or _DEVICE_TYPE_LABELS.get(transformer_type, "变压器")
        requested = report.get("requested_parallel")
        warnings = report.get("risk_warnings") or []
        cap_warning = report.get("capacity_warning", "")

        lines: list[str] = []
        lines.append("## 📐 配置前提")
        lines.append("")
        lines.append(f"- **变压器**：{S} kVA（{tt_label}）")
        lines.append(f"- **设备**：{P_single:g}kW {speed_label}")
        lines.append(f"- **应用场景**：{scenario_label}")
        lines.append("")
        lines.append("## 🧮 容量计算过程")
        lines.append("")
        lines.append("**① 变压器可用充电功率上限：**")
        lines.append(
            f"> P_limit = S × {load_limit:g} × {cos_phi:g} − Pother  "
            f"= {S} × {load_limit:g} × {cos_phi:g} − {pother:g}  "
            f"= **{p_limit:.1f} kW**"
        )
        lines.append(f"> （{load_limit:g} = 变压器长期负载率上限，{cos_phi:g} = 功率因数 cosφ 补偿后）")
        lines.append("")
        lines.append("**② 同时系数 Kx：**")
        lines.append(f"> 场景「{scenario_label}」{speed_label} → Kx = **{kx}**")
        lines.append("")
        lines.append("**③ 最大可装台数：**")
        lines.append(
            f"> N_max = ⌊ P_limit ÷ (P单桩 × Kx) ⌋  "
            f"= ⌊ {p_limit:.1f} ÷ ({P_single:g} × {kx}) ⌋  "
            f"= **{n_max} 台**"
        )
        lines.append("")
        if requested is not None:
            over = report.get("over_capacity", False)
            tag = "❌ 超额" if over else "✅ 容量内"
            pcs = requested * P_single * kx
            lines.append("**④ 申请台数容量校验：**")
            lines.append(
                f"> p_charge_sum = {requested} × {P_single:g} × {kx} = {pcs:.1f} kW  "
                f"≤ P_limit {p_limit:.1f} kW → {tag}"
            )
            lines.append("")
        if cap_warning:
            lines.append(f"> ⚠️ {cap_warning}")
            lines.append("")
        if warnings:
            lines.append("**④ 工程风险提示：**")
            for w in warnings:
                lines.append(f"- {w}")
            lines.append("")
        lines.append(f"> 📚 依据：{report.get('citation', '奥能电源工程估算手册')}")
        return "\n".join(lines)

    # ── 槽位校验 ─────────────────────────────────────────
    def _validate_slots(self, intent: str, slots: dict) -> list[str]:
        required = _REQUIRED_SLOTS_BY_INTENT.get(intent, [])
        return [k for k in required if slots.get(k) in (None, "", [])]

    # ── 单设备评估 ───────────────────────────────────────
    async def _run_single_device_evaluate(self, slots: dict) -> dict[str, Any]:
        from app.services.install_rules import evaluate_capacity
        params = {
            "transformer_kva": slots.get("transformer_kva"),
            "transformer_type": slots.get("transformer_type", "shared_commercial"),
            "device_power_kw": slots.get("device_power_kw", 120.0),
            "parallel_count": slots.get("parallel_count") or slots.get("quantity", 1),
            "parking_spots": slots.get("parking_spots"),
            "Pother": slots.get("Pother", 20.0),
            "scenario": slots.get("scenario", "residential"),
        }
        return await evaluate_capacity(params)

    # ── 多方案生成 ───────────────────────────────────────
    async def _run_variant_planner(self, query: str, slots: dict, standard: str | None = None) -> dict[str, Any]:
        from app.services.variant_planner import generate_variant_plans
        # ★ 修复：generate_variant_plans 的签名是 (parking_spots, transformer_kva, ...)，
        #   不能直接传 (query, slots)，需按命名参数展开 slots。
        result = await generate_variant_plans(
            parking_spots=slots.get("parking_spots"),
            transformer_kva=slots.get("transformer_kva"),
            transformer_type=slots.get("transformer_type", "dedicated"),
            scenario=slots.get("scenario", "residential"),
            Pother=slots.get("Pother"),
            query=query,
            standard=standard or slots.get("_standard"),   # ★ 透传执行标准（合规过滤档位池）
        )
        return result
