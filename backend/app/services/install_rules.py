"""安装条件规则引擎 + 变压器容量估算（吸收奥能工程估算手册 4 张图）。
原有 install_rules 判定（电表/物业/接地/车位）保持不变。
"""
from __future__ import annotations

from typing import Any

# ============================================================================
# Part A — 原有安装条件判定（不变）
# ============================================================================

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

# ============================================================================
# Part B — 变压器容量估算（来自 4 张图的核心公式 + 场景表）
# ============================================================================

# 功率因数补偿后 cosφ = 0.95；长期负载上限 75%；充电设备效率 η = 0.94
COSFY = 0.95
LOAD_LIMIT = 0.75
DEVICE_EFFICIENCY = 0.94
DEFAULT_POTHER = 20.0  # 站内固定负荷默认值（照明/监控/消防/空调/控制柜）

# 场景同时系数 Kx — 严格取自图示「工程估算规则表」（中值法，范围两端取中）
# key = (scenario, device_speed_type)
# scenario 按图示场景名映射：
# residential(小区住宅) / residential_fast(小区配套快充)
# park(公园) / commercial(商场快充)
# public_hw(高速/路边公共快充站) / ridehailing(网约车/出租车场站)
# fleet(车队/公交场站) / factory(厂区员工固定)
# device_speed_type: fast(直流快充) / slow(交流慢充)
# 公式: N_max = floor(P_limit / (P_single × Kx))
# 其中 P_limit = S × 0.75 × 0.95 - Pother
KX_TABLE: dict[tuple[str, str], float] = {
 # —— 小区住宅（图示第 1、3 行）——
    ("residential", "slow"): 0.33,    # 小区交流慢充：范围 0.2~0.4 → 中值 0.33
    ("residential", "fast"): 0.40,    # 小区配套快充：范围 0.3~0.5 → 中值 0.40

 # —— 公园（图示第 2 行）——
    ("park", "slow"): 0.32,           # 公园交流慢充：范围 0.25~0.4 → 中值 0.32

 # —— 商场（图示第 4 行）——
    ("commercial", "fast"): 0.40,     # 商场快充：范围 0.3~0.5 → 中值 0.40
    ("commercial", "slow"): 0.35,     # 商场交流慢充（保守值）

 # —— 公共快充站（图示第 5 行：高速/路边）——
    ("public_hw", "fast"): 0.50,      # 高速/路边公共快充站：范围 0.4~0.6 → 中值 0.50
    ("public", "fast"): 0.45,         # 其他公共快充站（客流随机）：保守取 0.45

 # —— 网约车/出租车场站（图示第 6 行）——
    ("ridehailing", "fast"): 0.60,    # 网约车、出租车场站：范围 0.5~0.7 → 中值 0.60

 # —— 车队/公交场站（图示第 7 行）——
    ("fleet", "fast"): 0.82,          # 车队、公交场站：范围 0.7~0.95 → 中值 0.82
    ("fleet", "slow"): 0.70,          # 车队交流桩（保守值）

 # —— 厂区员工固定（图示外，工程手册补充）——
    ("factory", "fast"): 0.65,
    ("factory", "slow"): 0.60,

 # —— 缺省值：无法判定场景时使用保守值 ——
    ("default", "fast"): 0.50,
    ("default", "slow"): 0.35,
}

# 设备功率映射（kW）— 用于 quote 参数 → 估算工具透传
POWER_PER_DEVICE: dict[str, float] = {
    "7kW交流": 7, "7kW": 7,
    "11kW交流": 11, "11kW": 11,
    "22kW交流": 22, "22kW": 22,
    "60kW直流": 60, "60kW": 60,
    "120kW直流": 120, "120kW": 120,
    "180kW直流": 180, "180kW": 180,
    "240kW直流": 240, "240kW": 240,
}

def _device_speed_type(device_type: str) -> str:
    """从设备类型判定快慢充。"""
    t = device_type or ""
    if any(x in t for x in ("直流", "快", "DC", "超充")):
        return "fast"
    if any(x in t for x in ("交流", "慢", "AC")):
        return "slow"
    return "fast"  # 默认按快充保守估计

def _kx_for(scenario: str, device_type: str) -> float:
    """查同时系数。"""
    speed = _device_speed_type(device_type)
    key = (scenario, speed)
    if key in KX_TABLE:
        return KX_TABLE[key]
    return KX_TABLE[("default", speed)]

def _risk_checklist(params: dict, n_actual: int, n_max: int) -> list[str]:
    """来自第 4 张图的补充边界风险清单。"""
    warnings: list[str] = []
    scenario = params.get("scenario", "public")
    device_type = params.get("device_type", "")

 # 1. 电网负载率更严
    grid_limit = params.get("grid_load_limit")
    if grid_limit and grid_limit < 0.75:
        factor = 0.75 / grid_limit
        adjusted = int(n_max / factor)
        warnings.append(f"⚠️ 当地电网负载率要求 {grid_limit*100:.0f}%（严于默认 75%），建议桩数不超过 {adjusted} 台")

 # 2. 大功率快充谐波/无功补偿
    speed = _device_speed_type(device_type)
    if speed == "fast" and _device_power_kw(device_type) >= 120 and n_actual >= 3:
        warnings.append("⚠️ 多台大功率直流快充（≥120kW × 3 台）需额外校验谐波、无功补偿、直流侧扩容")

 # 3. 有序充电提示
    if scenario in ("public", "fleet"):
        warnings.append("💡 启用有序充电（功率调度）可降低等效同时系数，同容量下可多放桩，但调度上限仍不能突破变压器安全容量")

 # 4. 存量改造提示
    if params.get("is_retrofit"):
        warnings.append("⚠️ 存量改造不能只看变压器铭牌容量，需先实测现有实际负荷，再算剩余容量")

 # 5. 小区额外约束
    if scenario == "residential":
        warnings.append("⚠️ 居民小区还需考虑配电房容量、进线电缆原有负荷，不能只看变压器容量")

 # 6. 电缆/低压柜/母排瓶颈
    if n_actual >= n_max:
        warnings.append("⚠️ 电缆载流量、低压柜、母排通流量往往比变压器更早成为瓶颈，需单独核算")

    return warnings

def _device_power_kw(device_type: str) -> float:
    """智能提取设备功率 kW。"""
    if device_type in POWER_PER_DEVICE:
        return POWER_PER_DEVICE[device_type]
 # 尝试从字符串里抓数字
    import re
    m = re.search(r"(\d{1,4})\s*(?:K?W|千瓦)", device_type or "", re.IGNORECASE)
    if m:
        return float(m.group(1))
    return 0.0

async def evaluate_capacity(params: dict[str, Any]) -> dict[str, Any]:
    """变压器容量估算 — 来自 4 张图的核心公式。

    参数:
      transformer_kva (int): 变压器视在容量 kVA 【必填】
      device_power_kw (float): 单台充电桩功率 kW 【首要优先级】
      device_type (str): "120kW直流" / "7kW交流" / ... 【第二优先级：用于推导功率+判定快慢】
      parallel_count (int): 想装几台 【可选：不传则只算 N_max 上限，不传 requested_parallel 对比】
      scenario (str): public / fleet / residential / factory，默认 public
      Pother (float): 固定负荷 kW，默认 20
      grid_load_limit (float): 电网负载率限制，默认 0.75
      is_retrofit (bool): 是否存量改造

    优化后核心变化：
      1) parallel_count 不再默认 1 → 用户没指定时只输出 N_max 上限
      2) device_power_kw 优先于 device_type 解析（用户明确给的功率最可信）
      3) 移除 "小区默认慢充" 预设 → residential/factory/public/fleet 都支持交/直流两类 Kx
      4) 无 parallel_count 时不做超额对比，只给确定性 N_max 上限 + 公式
    公式:
      P_limit = S × 0.75 × 0.95 - Pother
      N_max = floor(P_limit / (P_single × Kx))
    """
    S = float(params.get("transformer_kva") or 0)
    if S <= 0:
        return {"ok": False, "error": "缺少 transformer_kva（变压器容量 kVA）"}

 # ① 设备功率：优先用户显式传的 device_power_kw，其次从 device_type 推导
    P_single = float(params.get("device_power_kw") or 0)
    device_type = params.get("device_type") or ""
    if P_single <= 0:
        P_single = _device_power_kw(device_type)
    if P_single <= 0:
        return {"ok": False, "error": "无法识别设备功率，请提供 device_power_kw 或 device_type（如 60kW直流）"}

 # ② parallel_count：不再默认 1，用户没指定时只算上限
    parallel_count_raw = params.get("parallel_count")
    parallel_count = int(parallel_count_raw) if parallel_count_raw not in (None, "") else None
    scenario = params.get("scenario") or "public"
 # Pother：显式传了就用（包括 0），没传才用默认 20
 # 注意：dedicated 专用变压器时 install.py 会主动传 Pother=0，必须保留 0
    _pother_raw = params.get("Pother")
    Pother = float(_pother_raw) if _pother_raw is not None else DEFAULT_POTHER
    load_limit = float(params.get("grid_load_limit") or LOAD_LIMIT)

 # ③ 设备速度类型：优先 device_type 文本判断，兜底用功率（≥30kW 判快充）
    if device_type:
        speed = _device_speed_type(device_type)
    else:
        speed = "fast" if P_single >= 30 else "slow"

    Kx = _kx_for(scenario, device_type or ("快充" if speed == "fast" else "慢充"))
    P_limit = S * load_limit * COSFY - Pother
    N_max = int(P_limit / (P_single * Kx))

    scenario_label = {
        "residential": "小区住宅",
        "park": "公园/景区",
        "commercial": "商场/商业体",
        "public_hw": "高速/路边公共快充站",
        "public": "公共快充站",
        "ridehailing": "网约车/出租车场站",
        "fleet": "车队/公交场站",
        "factory": "厂区员工固定",
    }.get(scenario, scenario)
    speed_label = "直流快充" if speed == "fast" else "交流慢充"

 # ④ 风险清单：只有当用户指定了 parallel_count 才做超额对比
    warnings = _risk_checklist(
        {**params, "grid_load_limit": load_limit},
        parallel_count if parallel_count is not None else N_max,
        N_max,
    )

    capacity_warning = ""
    if parallel_count is not None and parallel_count > N_max:
        capacity_warning = f"⚠️ 您申请装 {parallel_count} 台，超过变压器最大承载 {N_max} 台，建议缩减或增容变压器"
    elif parallel_count is not None and parallel_count == N_max:
        capacity_warning = f"✅ 申请 {parallel_count} 台刚好在容量上限内，建议留 1 台裕量应对未来扩容"

 # ⑤ 构建 answer 文本（generate.py fast_path 消费这个结构，不在此处输出）
    transformer_type = params.get("transformer_type", "unknown")
    transformer_type_label = {
        "dedicated": "充电桩独立专用变压器",
        "shared_residential": "小区共用变压器",
        "shared_commercial": "商场/商业体共用变压器",
        "shared_public_station": "公共充电站共用变压器",
        "shared_unknown": "共用变压器（类型待确认）",
        "unknown": "变压器",
    }.get(transformer_type, "变压器")

    result = {
        "ok": True,
        "transformer_kva": int(S),
        "device_power_kw": P_single,
        "device_type": device_type or f"{P_single}kW{'直流' if speed == 'fast' else '交流'}",
        "device_speed": speed,
        "scenario": scenario,
        "scenario_label": scenario_label,
        "speed_label": speed_label,
        "transformer_type": transformer_type,
        "transformer_type_label": transformer_type_label,
        "Pother": Pother,           # ★ 新增：固定负荷 kW（给前端展示详细过程用）
        "load_limit": load_limit,   # ★ 新增：变压器长期负载率上限（默认 0.75）
        "cos_phi": COSFY,           # ★ 新增：功率因数补偿后 cosφ（默认 0.95）
        "simultaneous_coefficient_Kx": Kx,
        "P_limit_kW": round(P_limit, 1),
        "N_max": N_max,
        "requested_parallel": parallel_count,   # None = 用户没指定
        "over_capacity": parallel_count is not None and parallel_count > N_max,
        "formula": (
            f"P_limit = {S} × {load_limit} × {COSFY} - {Pother} = {round(P_limit, 1)} kW；"
            f" N_max = floor({round(P_limit, 1)} / ({P_single} × {Kx})) = {N_max}"
        ),
        "capacity_warning": capacity_warning,
        "risk_warnings": warnings,
        "citation": "奥能电源工程估算手册 v2.0（变压器容量估算公式 + 场景同时系数表）",
    }
    return result
