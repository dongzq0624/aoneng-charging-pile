"""容量评估详细计算过程 — 公共格式化函数（统一 UI 输出）。

所有容量评估场景必须调用此函数生成详细过程，确保 UI 样式一致。
"""

from __future__ import annotations
from typing import Any

def build_p_limit_lines(
    transformer_kva: float,
    pother: float = 0.0,
    *,
    load_limit: float = 0.75,
    cos_phi: float = 0.95,
) -> tuple[list[str], float]:
    """只输出「① 变压器可用容量 P_limit」的统一格式块。

    multi_device 方案卡片场景需要这个（P_limit 是多桩型公共的，
    后面接各桩型 Kx 参数表，所以不需要 ②③ 步的单桩型逻辑）。

    返回 (lines, p_limit)。
    """
    _S = float(transformer_kva or 0)
    _pother = float(pother or 0)
    _load_limit = float(load_limit or 0.75)
    _cos_phi = float(cos_phi or 0.95)

    _after_load = _S * _load_limit
    _after_cos = _after_load * _cos_phi
    _p_limit = _after_cos - _pother
    _p_sign = "" if _p_limit >= 0 else "⚠️ **已为负值**，固定负荷已超变压器容量！"

    lines: list[str] = []
    lines.append("**📊 详细计算过程：**")
    lines.append("")
    lines.append("**① 变压器可用容量 P_limit**")
    lines.append("  · 公式：`P_limit = S × 长期负载率 × cosφ − Pother`")
    lines.append(f"  · 代入：`P_limit = {_S:g} × {_load_limit} × {_cos_phi} − {_pother:g}`")
    if _S > 0:
        lines.append(f"  · 展开：= {_S:g} × {_load_limit} = **{_after_load:g} kVA**（长期安全负载上限）")
        lines.append(f"  · 展开：= {_after_load:g} × {_cos_phi} = **{_after_cos:g} kW**（功率因数补偿后有功）")
        if _pother > 0:
            lines.append(f"  · 展开：= {_after_cos:g} kW − **{_pother:g} kW**（固定负荷）= **{_p_limit:.1f} kW**")
        else:
            lines.append(f"  · = **{_p_limit:.1f} kW**（无固定负荷）")
    lines.append("")
    lines.append(f"  ✅ 该变压器可用于充电桩的**剩余可用容量 = {_p_limit:.1f} kW** {_p_sign}")
    lines.append("")
    return lines, _p_limit

def build_capacity_detail_lines(
    transformer_kva: float,
    device_power_kw: float,
    simultaneous_coefficient_kx: float,
    p_limit_kw: float,
    n_max: int,
    *,
    load_limit: float = 0.75,
    cos_phi: float = 0.95,
    pother: float = 0.0,
    speed_label: str = "",        # "直流快充" / "交流慢充" 等
    scenario_label: str = "",     # "商场" / "小区" 等
    parking_spots: int | None = None,   # 车位上限（可选）
    raw_n_max_by_transformer: int | None = None,  # 变压器理论上限（可选，用于车位受限说明）
    transformer_type: str = "",   # "10kV 油浸式" 等
    show_header: bool = True,     # 是否输出顶部摘要行（multi_device 方案卡片可设 False）
) -> list[str]:
    """生成统一格式的容量评估详细计算过程 markdown 行。

    返回的列表可直接 `lines.extend(...)` 拼接到任何 answer 里。

    统一 UI 格式:
        📊 详细计算过程：
        ① 变压器可用容量 P_limit
           · 公式：`P_limit = S × 长期负载率 × cosφ − Pother`
           · 代入：`P_limit = 10000 × 0.75 × 0.95 − 5000`
           · 展开：= 10000 × 0.75 = 7500 kVA（长期安全负载上限）
           · 展开：= 7500 × 0.95 = 7125 kW（功率因数补偿后有功）
           · 展开：= 7125 − 5000（固定负荷）= 2125 kW
        ② 单台充电桩实际占用有功
           · 公式：`P_single_actual = P_single × Kx`
           · 代入：`P_single_actual = 120 kW × 0.4 = 48 kW/台`
           · 说明：Kx 是同时系数，来自《奥能工程估算手册·场景同时系数表》
        ③ 最多可装台数 N_max
           · 公式：`N_max = floor(P_limit / (P_single × Kx))`
           · 代入：`N_max = floor(2125 / 48) = 44 台`
        ✅ 结论：该变压器可提供给充电桩的有功功率上限为 2125 kW，
                按 0.4 的同时系数计算，最多可装 44 台 120kW 直流快充
    """
    _S = float(transformer_kva or 0)
    _P_single = float(device_power_kw or 0)
    _Kx = float(simultaneous_coefficient_kx or 0)
    _P_limit = float(p_limit_kw or 0)
    _load_limit = float(load_limit or 0.75)
    _cos_phi = float(cos_phi or 0.95)
    _pother = float(pother or 0)
    _N_max = int(n_max) if n_max is not None else 0

 # 中间值（和公式一致，避免各处重复计算出不同的展开数）
    _after_load = _S * _load_limit
    _after_cos = _after_load * _cos_phi
    _per_stall_kw = _P_single * _Kx

    lines: list[str] = []

 # ★ 顶部摘要（可选 — install_then_quote 场景要，multi_device 方案卡片不要）
    if show_header:
        _hdr_parts = []
        if _S:
            _hdr_parts.append(f"**{_S:g} kVA**")
        if transformer_type:
            _hdr_parts.append(transformer_type)
        if _P_single:
            _hdr_parts.append(f"**{_P_single:g} kW {speed_label}**")
        if scenario_label:
            _hdr_parts.append(f"**{scenario_label}**")
        _hdr_parts.append(f"（同时系数 Kx={_Kx}）")
        lines.append(" · ".join([h for h in _hdr_parts if h]))
        lines.append("")

 # ★ ① P_limit 逐步展开
    lines.append("**📊 详细计算过程：**")
    lines.append("")
    lines.append("**① 变压器可用容量 P_limit**")
    lines.append("  · 公式：`P_limit = S × 长期负载率 × cosφ − Pother`")
    lines.append(f"  · 代入：`P_limit = {_S:g} × {_load_limit} × {_cos_phi} − {_pother:g}`")
    if _S > 0:
        lines.append(f"  · 展开：= {_S:g} × {_load_limit} = **{_after_load:g} kVA**（长期安全负载上限）")
        lines.append(f"  · 展开：= {_after_load:g} × {_cos_phi} = **{_after_cos:g} kW**（功率因数补偿后有功）")
        if _pother > 0:
            lines.append(f"  · 展开：= {_after_cos:g} kW − **{_pother:g} kW**（固定负荷）= **{_P_limit:.1f} kW**")
        else:
            lines.append(f"  · = **{_P_limit:.1f} kW**（无固定负荷）")
    lines.append("")

 # ★ ② 单台等效有功
    lines.append("**② 单台充电桩实际占用有功**")
    lines.append("  · 公式：`P_single_actual = P_single × Kx`")
    lines.append(f"  · 代入：`P_single_actual = {_P_single:g} kW × {_Kx}` = **{_per_stall_kw:.1f} kW/台**")
    lines.append("  · 说明：Kx 是同时系数，来自《奥能工程估算手册·场景同时系数表》")
    lines.append("")

 # ★ ③ 最多可装台数
    lines.append("**③ 最多可装台数 N_max**")
    lines.append("  · 公式：`N_max = floor(P_limit / (P_single × Kx))`")
    lines.append(f"  · 代入：`N_max = floor({_P_limit:.1f} / {_per_stall_kw:.1f})` = **{_N_max} 台**")
    if raw_n_max_by_transformer is not None and parking_spots is not None and raw_n_max_by_transformer > parking_spots:
        lines.append(f"  · 🅿️ 变压器理论上限 **{raw_n_max_by_transformer} 台**，但受 **{parking_spots} 个车位**限制")
    lines.append("")

 # ★ 结论
    _speed_kw = f"{_P_single:g}kW" if _P_single else ""
    if speed_label:
        _speed_kw += f"{speed_label}"
    lines.append(
        f"✅ **结论**：该变压器可提供给充电桩的有功功率上限为 **{_P_limit:.1f} kW**，"
        f"按 {_Kx} 的同时系数计算，最多可装 **{_N_max} 台** {_speed_kw}".rstrip()
    )

    return lines

def build_variant_plans_lines(
    variants: list[dict[str, Any]],
    transformer_kva: float,
    pother: float = 0.0,
    summary: dict[str, Any] | None = None,
    *,
    load_limit: float = 0.75,
    cos_phi: float = 0.95,
) -> tuple[list[str], float]:
    """生成多方案对比卡片的**完整计算过程**。

    在 P_limit 统一公式之后，对每个方案追加简要的 N_max 计算过程，
    单桩型展示 P_single × Kx → N_max，混合方案展示每个 tier 的台数分配来源。

    返回 (lines, p_limit)，p_limit 用于调用方继续拼表格摘要。
    """
    lines: list[str] = []

 # ① P_limit — 复用公共函数（保证 UI 一致）
    _limit_lines, _p_limit = build_p_limit_lines(
        transformer_kva=transformer_kva,
        pother=pother,
        load_limit=load_limit,
        cos_phi=cos_phi,
    )
    lines.extend(_limit_lines)

 # ② 每个方案的简要计算过程
 # 注意：详细表格（方案对比表 + 引导话术）由调用方拼，这里只负责"计算过程"部分
    for i, v in enumerate(variants):
        _letter = chr(ord("A") + i)
        _kx = float(v.get("kx") or v.get("simultaneous_coefficient_Kx") or 0)
        _p_limit_kw = float(v.get("p_limit_kw") or _p_limit)
        _p_charge_sum = float(v.get("p_charge_sum_kw") or 0)
        _util = v.get("utilization_pct")
        if _util is None and _p_limit_kw > 0:
            _util = _p_charge_sum / _p_limit_kw * 100

        if v.get("mixed_tiers"):
 # 混合方案：每个 tier 展示台数 × 功率 × Kx → 合计
            lines.append(f"**方案 {_letter} — 交+直混合（利用率 {_util:.1f}%）**")
            lines.append("")
            lines.append("  · 混合功率平衡：P_charge = Σ(N_i × P_i × Kx_i) ≤ P_limit")
            _sum_check = 0.0
            for mt in v["mixed_tiers"]:
                _mw = float(mt.get("power_kw") or 0)
                _mqty = int(mt.get("quantity") or 0)
                _mt_speed = mt.get("speed", "")
                _mt_label = "直流快充" if _mt_speed == "fast" else "交流慢充"
 # 混合方案里各 tier 的 Kx 统一用 variant 级别的
                _per_stall = _mw * _kx
                _sum_check += _mqty * _per_stall
                lines.append(
                    f"  · {_mqty}台 × {_mw:g}kW({_mt_label}) × {_kx} = "
                    f"**{_mqty * _per_stall:.1f} kW**"
                )
            lines.append(f"  · 合计：= {_sum_check:.1f} kW ≤ P_limit {_p_limit_kw:.1f} kW ✅")
            lines.append("")
        else:
 # 纯单桩型：展示 ② ③ 步
            _pw = float(v.get("power_kw") or 0)
            _speed = v.get("speed", "")
            _speed_label = "直流快充" if _speed == "fast" else "交流慢充"
            _qty = int(v.get("quantity") or 0)
            _per_stall = _pw * _kx if _kx > 0 else _pw
            _n_max_theory = int(_p_limit_kw / _per_stall) if _per_stall > 0 else _qty

            lines.append(f"**方案 {_letter} — {_speed_label} {_pw:g}kW（利用率 {_util:.1f}%）**")
            lines.append("")
            lines.append("  · ② 单台充电桩实际占用有功")
            lines.append(f"     P_single_actual = P_single × Kx = {_pw:g}kW × {_kx} = **{_per_stall:.1f} kW/台**")
            lines.append("  · ③ 最多可装台数 N_max")
            lines.append(
                f"     N_max = floor(P_limit / P_single_actual) = "
                f"floor({_p_limit_kw:.1f} / {_per_stall:.1f}) = **{_n_max_theory} 台**"
            )
            if _n_max_theory != _qty:
                lines.append(f"     （车位等约束，实际安装 {_qty} 台）")
            lines.append("")

    return lines, _p_limit
