"""安装条件规则引擎（方案 6.5：有标准答案的判定由规则引擎完成，LLM 生成解释）。

规则示例：电表容量 ≥ 桩功率、需物业许可、需可靠接地等。
"""
from __future__ import annotations

from typing import Any

# 规则定义：(字段, 比较符, 阈值, 失败提示)
RULES = [
    ("meter_capacity_kw", ">=", 7, "电表容量需不低于 7kW"),
    ("has_property_permit", "==", True, "需取得物业安装许可"),
    ("has_grounding", "==", True, "需具备可靠接地条件"),
    ("parking_type", "in", ["fixed", "rented_fixed"], "需固定车位"),
]


def evaluate_install(params: dict[str, Any]) -> dict[str, Any]:
    """返回 {passed: bool, failed_rules: [...], suggestions: [...]}。"""
    passed = True
    failed = []
    for field, op, threshold, hint in RULES:
        val = params.get(field)
        ok = True
        if op == ">=":
            ok = val is not None and float(val) >= threshold
        elif op == "==":
            ok = val == threshold
        elif op == "in":
            ok = val in threshold
        if not ok:
            passed = False
            failed.append({"field": field, "reason": hint})
    return {
        "passed": passed,
        "failed_rules": failed,
        "suggestions": [f["reason"] for f in failed],
    }
