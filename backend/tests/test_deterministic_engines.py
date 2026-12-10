"""核心确定性引擎单元测试 — 纯数学，零依赖，零 mock。

覆盖：
  1. install_rules.evaluate_capacity    — 变压器容量估算
  2. variant_planner.generate_variant_plans — 小区多方案对比
  3. generate._redact_sensitive          — 输出脱敏
  4. KX_TABLE 场景同时系数查表正确性
"""
from __future__ import annotations

import math
import re

import pytest


# ─────────────────────────────────────────────────────────
# Part 1: KX_TABLE 场景同时系数查表
# ─────────────────────────────────────────────────────────

from app.services.install_rules import KX_TABLE, _kx_for, _device_speed_type, _device_power_kw


class TestKxTable:
    def test_all_7_scenarios_have_fast(self):
        """7 种工程场景（除 park 外）都必须有 fast 同时系数。
        park 场景只有 slow（公园/景区通常装交流慢充）。"""
        for scenario in ["residential", "commercial", "public_hw", "ridehailing", "fleet", "factory"]:
            assert (scenario, "fast") in KX_TABLE, \
                f"{scenario} 缺少 fast Kx"

    def test_kx_values_in_valid_range(self):
        """所有 Kx 值必须在 0.2 ~ 0.95 工程合理区间。"""
        for (scenario, speed), kx in KX_TABLE.items():
            assert 0.20 <= kx <= 0.95, f"KX_TABLE[({scenario},{speed})]={kx} 超出合理范围"

    def test_device_speed_type_detection(self):
        assert _device_speed_type("120kW直流") == "fast"
        assert _device_speed_type("60kW快") == "fast"
        assert _device_speed_type("DC 240kW") == "fast"
        assert _device_speed_type("超充") == "fast"
        assert _device_speed_type("7kW交流") == "slow"
        assert _device_speed_type("22kW慢充") == "slow"
        assert _device_speed_type("AC 11kW") == "slow"
        assert _device_speed_type("") == "fast"  # 空值兜底

    def test_device_power_extraction(self):
        assert _device_power_kw("120kW直流") == 120.0
        assert _device_power_kw("60kW") == 60.0
        assert _device_power_kw("22kW交流") == 22.0
        assert _device_power_kw("7kW") == 7.0
        assert _device_power_kw("未知类型") == 0.0

    def test_kx_for_residential_slow(self):
        # 小区住宅慢充必须是 0.33（来自图示工程估算）
        kx = _kx_for("residential", "7kW交流慢充桩")
        assert kx == 0.33

    def test_kx_for_fleet_fast(self):
        # 车队快充必须是 0.82（图示最大值附近）
        kx = _kx_for("fleet", "120kW直流快充")
        assert kx == 0.82


# ─────────────────────────────────────────────────────────
# Part 2: evaluate_capacity — 变压器容量估算核心公式
# ─────────────────────────────────────────────────────────

from app.services.install_rules import evaluate_capacity, COSFY, LOAD_LIMIT


class TestEvaluateCapacity:
    def test_formula_core(self):
        """核心公式正确性：P_limit = S × 0.75 × 0.95 - Pother；N_max = floor(P_limit/(P×Kx))。"""
        import asyncio
        result = asyncio.run(evaluate_capacity({
            "transformer_kva": 2000,
            "device_power_kw": 120,
            "scenario": "residential",
            "transformer_type": "dedicated",
            "Pother": 0,
        }))
        assert result["ok"]
        # P_limit = 2000 × 0.75 × 0.95 - 0 = 1425
        expected_plimit = 2000 * LOAD_LIMIT * COSFY - 0
        assert abs(result["P_limit_kW"] - expected_plimit) < 1
        # Kx(residential, fast) = 0.40
        kx = result["simultaneous_coefficient_Kx"]
        assert kx == 0.40
        # N_max = floor(1425 / (120 × 0.40)) = floor(29.6875) = 29
        expected_nmax = int(expected_plimit / (120 * 0.40))
        assert result["N_max"] == expected_nmax == 29

    def test_pother_zero_is_preserved(self):
        """Pother=0（专用变压器）必须保留 0，不能被 DEFAULT_POTHER=20 覆盖。"""
        import asyncio
        result = asyncio.run(evaluate_capacity({
            "transformer_kva": 1000,
            "device_power_kw": 60,
            "Pother": 0,
        }))
        assert result["P_limit_kW"] == 1000 * LOAD_LIMIT * COSFY  # 无 Pother 扣减

    def test_missing_kva_error(self):
        """缺 transformer_kva 必须返回 ok=False。"""
        import asyncio
        result = asyncio.run(evaluate_capacity({"device_power_kw": 120}))
        assert result["ok"] is False

    def test_missing_device_power_error(self):
        """缺 device_power_kw 且 device_type 无法识别功率时必须 ok=False。"""
        import asyncio
        result = asyncio.run(evaluate_capacity({
            "transformer_kva": 1000,
            "device_type": "未知设备",
        }))
        assert result["ok"] is False

    def test_over_capacity_detection(self):
        """parallel_count > N_max 时 over_capacity=True。"""
        import asyncio
        result = asyncio.run(evaluate_capacity({
            "transformer_kva": 200,
            "device_power_kw": 240,
            "scenario": "fleet",
            "parallel_count": 5,
            "Pother": 0,
        }))
        assert result["ok"]
        assert result["over_capacity"] is True  # N_max 很小，5 台肯定超

    def test_all_device_speed_paths(self):
        """device_type 文本 → speed 判定必须正确。"""
        import asyncio
        for dtype, expected_speed in [
            ("120kW直流", "fast"), ("60kW快充", "fast"), ("DC 240kW", "fast"),
            ("7kW交流", "slow"), ("22kW慢充", "slow"), ("AC 11kW", "slow"),
        ]:
            r = asyncio.run(evaluate_capacity({
                "transformer_kva": 500, "device_type": dtype, "Pother": 0,
            }))
            assert r["device_speed"] == expected_speed, f"{dtype} speed 判定错误"


# ─────────────────────────────────────────────────────────
# Part 3: variant_planner — 小区多方案对比
# ─────────────────────────────────────────────────────────

from app.services.variant_planner import generate_variant_plans


class TestVariantPlanner:
    def test_at_least_3_variants(self):
        """标准场景（20车位+2000kVA独立变压器）必须输出 ≥3 套方案。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=20,
            transformer_kva=2000,
            transformer_type="dedicated",
            scenario="residential",
            Pother=0,
            max_variants=6,
        ))
        variants = result["variants"]
        assert len(variants) >= 3, f"方案数={len(variants)} < 3"
        assert "recommended" in result
        assert "summary" in result

    def test_variants_power_ascending(self):
        """方案按 speed 分组（fast → mixed → slow）排列，每组内部功率升序。

        设计契约（variant_planner）：fast 整体先于 mixed/slow，避免小功率 slow
        把主流快充方案淹没；因此全局功率不一定严格升序，但每个 speed 分组内
        必须升序，且分组出现顺序固定为 fast → mixed → slow。
        """
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=20,
            transformer_kva=2000,
            Pother=0,
            max_variants=6,
        ))
        variants = result["variants"]

        # 1) 每个 speed 分组内功率必须升序
        by_speed: dict[str, list[float]] = {}
        for v in variants:
            by_speed.setdefault(v["speed"], []).append(v["power_kw"])
        for sp, pws in by_speed.items():
            assert pws == sorted(pws), f"{sp} 分组内功率未升序: {pws}"

        # 2) 分组出现顺序必须为 fast → mixed → slow（speed_priority 非降序）
        priority = {"fast": 0, "mixed": 1, "slow": 2}
        order = [priority.get(v["speed"], 99) for v in variants]
        assert order == sorted(order), \
            f"分组顺序错误（应为 fast→mixed→slow）: {[v['speed'] for v in variants]}"

    def test_no_variant_exceeds_capacity(self):
        """所有方案的 p_charge_sum 必须 ≤ p_limit_kw × 1.0（允许极小浮点误差）。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=20,
            transformer_kva=2000,
            Pother=0,
            max_variants=6,
        ))
        for v in result["variants"]:
            # 允许 0.5% 浮点误差
            assert v["p_charge_sum_kw"] <= v["p_limit_kw"] * 1.005, \
                f"方案 {v['label']} 超容: charge={v['p_charge_sum_kw']} > limit={v['p_limit_kw']}"

    def test_no_variant_exceeds_parking_spots(self):
        """所有方案的 quantity 必须 ≤ parking_spots。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=10,
            transformer_kva=5000,
            Pother=0,
            max_variants=6,
        ))
        for v in result["variants"]:
            assert v["quantity"] <= 10, \
                f"方案 {v['label']} 台数 {v['quantity']} 超过车位 10"

    def test_quantity_formula_correctness(self):
        """每个方案 quantity 必须等于 min(N_max, parking_spots)。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=15,
            transformer_kva=2000,
            Pother=0,
            max_variants=6,
        ))
        for v in result["variants"]:
            expected = min(v["n_max"], 15)
            assert v["quantity"] == expected, \
                f"方案 {v['label']} quantity={v['quantity']} != min({v['n_max']},15)={expected}"

    def test_high_utilization_present(self):
        """6 套方案中必须至少有 1 套利用率 ≥90%。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=30,
            transformer_kva=1000,
            Pother=0,
            max_variants=6,
        ))
        high_util = [v for v in result["variants"] if v["utilization_pct"] >= 90]
        assert len(high_util) >= 1, \
            f"利用率≥90% 的方案缺失，所有方案利用率: {[v['utilization_pct'] for v in result['variants']]}"

    def test_recommended_label_in_variants(self):
        """推荐方案必须存在于 variants 列表中。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=20,
            transformer_kva=2000,
            Pother=0,
            max_variants=6,
        ))
        labels = [v["label"] for v in result["variants"]]
        assert result["recommended"] in labels, \
            f"推荐={result['recommended']} 不在 {labels} 中"

    def test_pother_preserved(self):
        """Pother=0（专用变压器）必须在 summary 中保留 0。"""
        import asyncio
        result = asyncio.run(generate_variant_plans(
            parking_spots=10,
            transformer_kva=500,
            Pother=0,
        ))
        assert result["summary"]["Pother"] == 0


# ─────────────────────────────────────────────────────────
# Part 4: 输出脱敏
# ─────────────────────────────────────────────────────────

from app.agent.nodes.generate import _redact_sensitive


class TestRedactSensitive:
    def test_phone_redaction(self):
        text = "联系电话 13812345678 或者 13987654321"
        out = _redact_sensitive(text)
        assert "138****5678" in out
        assert "139****4321" in out
        assert "13812345678" not in out

    def test_idcard_redaction(self):
        text = "身份证 330102199001011234"
        out = _redact_sensitive(text)
        assert "3301***********1234" in out
        assert "330102199001011234" not in out

    def test_email_redaction(self):
        text = "邮箱 support@aoneng-charging.com"
        out = _redact_sensitive(text)
        assert "[EMAIL_REDACTED]" in out
        assert "support@aoneng-charging.com" not in out

    def test_normal_text_unchanged(self):
        text = "小区2000kVA变压器能装几台120kW直流桩？"
        out = _redact_sensitive(text)
        assert out == text  # 无敏感信息时原样

    def test_empty_text(self):
        assert _redact_sensitive("") == ""
        assert _redact_sensitive(None) is None or _redact_sensitive(None) == ""
