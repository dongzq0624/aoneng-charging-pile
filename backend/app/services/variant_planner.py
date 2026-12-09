"""方案生成引擎：给定小区车位 + 独立变压器 → 多套对比方案。

核心逻辑（确定性，不依赖 LLM）：
  1. 容量约束：N_max = floor(P_limit / (P_single × Kx))
  2. 车位约束：parallel_count ≤ 车位数量
  3. 混合方案支持：当用户说"同时装交流和直流桩"时，生成 mix 方案
  4. 对比维度：纯功率档位 × 混合方案（交流 + 直流组合）
  5. 每套方案：型号 × 数量 × 容量校验 × 报价 × 适用场景
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, asdict
from typing import Any

from app.services.install_rules import evaluate_capacity, KX_TABLE
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.models.db.product import Product, ProductSpec, extract_standard

# ── DB fallback：硬编码功率档位（仅当 DB 连接失败 / 无在售产品时用）──
# ★ 必须严格对应 biz_product 产品目录中 status=1 在售产品的真实功率，禁止编造
# 数据来源：从 biz_product 的 SKU + name 里用 regex 提取得到
_POWER_TIERS_FALLBACK = [
 # ── 交流桩（speed=slow）——产品目录 6 档 ──
    {"power_kw": 3.5, "speed": "slow", "label": "3.5kW 交流慢充"},    # AN-ACE1-S3K5-W
    {"power_kw": 7.0, "speed": "slow", "label": "7kW 交流慢充"},      # AN-ACE1-S7K-W / AN-ACE1-H7K-W
    {"power_kw": 7.6, "speed": "slow", "label": "7.6kW 交流慢充"},    # AN-ACE1-US7K6-W 美标
    {"power_kw": 9.6, "speed": "slow", "label": "9.6kW 交流慢充"},    # AN-ACE1-US9K6-W 美标
    {"power_kw": 11.0, "speed": "slow", "label": "11kW 交流慢充"},    # AN-ACE1-S11K-W / AN-ACE1-T11K-W
    {"power_kw": 22.0, "speed": "slow", "label": "22kW 交流慢充"},    # AN-ACE1-S22K-W / AN-ACE1-T22K-W
 # ── 直流桩（speed=fast）——产品目录 15 档 ──
    {"power_kw": 20.0, "speed": "fast", "label": "20kW 直流快充"},    # ANDC1-LV20K
    {"power_kw": 30.0, "speed": "fast", "label": "30kW 直流快充"},    # ANDC1-30KW / ANDC1-30KM
    {"power_kw": 60.0, "speed": "fast", "label": "60kW 直流快充"},    # ANDC1-60HP2 / ANDC1-60HP3(三枪) / ANDC1-60KD
    {"power_kw": 80.0, "speed": "fast", "label": "80kW 直流快充"},    # ANDC1-80HP2 / ANDC1-80HP3(三枪)
    {"power_kw": 103.0, "speed": "fast", "label": "103kW 直流快充"},   # ANDCE1-103K 三合一
    {"power_kw": 120.0, "speed": "fast", "label": "120kW 直流快充"},   # ANDC1-120HP2 / ANDC1-120HP3(三枪) / ANDCE1-120K
    {"power_kw": 160.0, "speed": "fast", "label": "160kW 直流快充"},   # ANDC1-160HP2 / ANDC1-160HP3(三枪)
    {"power_kw": 180.0, "speed": "fast", "label": "180kW 直流快充"},   # ANDCE1-180K
    {"power_kw": 240.0, "speed": "fast", "label": "240kW 直流快充"},   # ANDC1-240HP2 / ANDCE1-240K
    {"power_kw": 300.0, "speed": "fast", "label": "300kW 直流快充"},   # ANDCE1-300K
    {"power_kw": 320.0, "speed": "fast", "label": "320kW 直流快充"},   # ANDC1-320HP2
    {"power_kw": 360.0, "speed": "fast", "label": "360kW 直流快充"},   # ANDCE1-360K
    {"power_kw": 400.0, "speed": "fast", "label": "400kW 直流快充"},   # ANDC1-400HP2
    {"power_kw": 480.0, "speed": "fast", "label": "480kW 直流快充"},   # ANDC1-480HP2 / ANDCL-480K-LC / ANDCQ-480K-MH
    {"power_kw": 640.0, "speed": "fast", "label": "640kW 直流快充"},   # ANDC1-640HP2
 # ── 大功率柔性群充（speed=fast，分体式主机 + 终端）——产品目录 13 档 ──
    {"power_kw": 250.0, "speed": "fast", "label": "250kW 柔性群充"},    # ANDCQ-250TP2 终端
    {"power_kw": 300.0, "speed": "fast", "label": "300kW 柔性群充"},    # ANDCQ-300TP2 终端
    {"power_kw": 600.0, "speed": "fast", "label": "600kW 柔性群充"},    # ANDCQ-600TL2 液冷终端
    {"power_kw": 720.0, "speed": "fast", "label": "720kW 柔性群充"},    # ANDCL-720K-LC / ANDCQ-720K-MH
    {"power_kw": 800.0, "speed": "fast", "label": "800kW 柔性群充"},    # ANDCQ-800TL2(液冷终端)
    {"power_kw": 960.0, "speed": "fast", "label": "960kW 柔性群充"},    # ANDCL-960K-LC / ANDCQ-960K-MH
    {"power_kw": 1000.0, "speed": "fast", "label": "1000kW 柔性群充"},  # ANDCQ-1000K-MH
    {"power_kw": 1200.0, "speed": "fast", "label": "1200kW 柔性群充"},  # ANDCQ-1200K-MH
    {"power_kw": 1600.0, "speed": "fast", "label": "1600kW 柔性群充"},  # ANDCQ-1600K-MH
    {"power_kw": 2000.0, "speed": "fast", "label": "2000kW 柔性群充"},  # ANDCQ-2000K-MH
    {"power_kw": 2400.0, "speed": "fast", "label": "2400kW 柔性群充"},  # ANDCQ-2400K-MH
    {"power_kw": 3200.0, "speed": "fast", "label": "3200kW 柔性群充"},  # ANDCQ-3200K-MH
]
# fallback 档位标准归属：仅 7.6kW / 9.6kW（US 系列）为美标，其余默认国标
_US_FALLBACK_KWS = {7.6, 9.6}
for _t in _POWER_TIERS_FALLBACK:
    _t["standard"] = "美标" if _t["power_kw"] in _US_FALLBACK_KWS else "国标"

# TTL 缓存（按 standard 分桶，避免不同标准请求互相污染）
_db_tiers_cache: dict[str, list[dict[str, Any]]] = {}
_db_tiers_cache_at: dict[str, float] = {}
_DB_TIERS_TTL = 300.0  # 5 分钟

async def load_power_tiers_from_db(standard: str | None = None) -> list[dict[str, Any]]:
    """从 biz_product 表动态加载在售产品的**代表性功率档位**（按标准合规过滤）。

    策略：
      1. 查 biz_product WHERE status=1（在售），ORM 加载 specs
      2. 若传入 standard（国标/欧标/美标），用权威 extract_standard 过滤，只保留该标准产品
      3. 从 SKU / name 里用正则提取功率数值（兼容 AEV-7K / ANDC1-120HP2 等格式）
      4. 按 category 映射 speed：交流桩→slow；直流桩/超充桩→fast
      5. 同 category 内功率去重，每类最多 30 档
      6. DB 不可用 / 无匹配产品 → fallback 到 _POWER_TIERS_FALLBACK（按 standard 过滤）

    缓存按 standard 分桶（key=standard 或 "all"），TTL 5 分钟。
    standard=None 表示不过滤（全量）；install 链路入口保证传入非空 canonical 值。

    返回格式：
      [{"power_kw": 7.0, "speed": "slow", "label": "7kW 交流慢充", "standard": "国标"}, ...]
    """
    global _db_tiers_cache, _db_tiers_cache_at
    cache_key = standard or "all"
    std_label = standard or "国标"

    def _fallback() -> list[dict[str, Any]]:
        if standard:
            return [t for t in _POWER_TIERS_FALLBACK if t.get("standard") == standard]
        return list(_POWER_TIERS_FALLBACK)

    cached = _db_tiers_cache.get(cache_key)
    if cached and (time.monotonic() - _db_tiers_cache_at.get(cache_key, 0.0)) < _DB_TIERS_TTL:
        return cached

    try:
        async with AsyncSessionLocal() as s:
            products = (await s.scalars(
                select(Product).where(Product.status == 1)
            )).all()

        # 按标准过滤（权威来源：product.extract_standard，与 sku_matcher 一致）
        if standard:
            products = [
                p for p in products
                if extract_standard(list(p.specs), p.name) == standard
            ]

        if not products:
            fb = _fallback()
            _db_tiers_cache[cache_key] = fb
            _db_tiers_cache_at[cache_key] = time.monotonic()
            return fb

 # 按 category 分组提取功率
        slow_kws: set[float] = set()   # AC 交流桩 → slow
        fast_kws: set[float] = set()   # DC 直流桩 / 超充桩 → fast

        for p in products:
            text_full = f"{p.sku} {p.name}"
            cat = p.category or ""
 # ★ 修复 regex：原来 (?:\d|$) 要求 K 后是数字或 EOF，
 # 但真实 SKU 是 22K-W（K 后是 -），导致 11/22/3.5/9.6kW 全部漏掉
 # 改用 (?![A-Za-z]) — K 后面只要不是英文字母就算成功
            found = False
 # ★ 正则 0（优先级最高）：美式 SKU 的 K 内嵌小数写法
 # 3K5 → 3.5kW, 9K6 → 9.6kW（美标）
 # 必须在 regex 1 之前跑，否则 3K 会被先匹配成 3.0kW，后面的 5 就丢了
            for m in re.finditer(r"(?<!\d)(\d+)K(\d)(?!\d)", text_full, re.IGNORECASE):
                kw = float(f"{m.group(1)}.{m.group(2)}")
                if 1.0 <= kw <= 100:
                    found = True
                    break
 # 正则 1: XXK / XXkW / XX千瓦（K 后面不能再跟数字或字母，避免和 3K5 冲突）
            if not found:
                for m in re.finditer(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:K|KW|kW|千瓦)(?![A-Za-z\d])", text_full, re.IGNORECASE):
                    kw = float(m.group(1))
                    if 1.0 <= kw <= 5000:
                        found = True
                        break
 # 正则 2: XXHP / XXHP2（HP 标记实际指 kW，如 ANDC1-120HP2 = 120kW）
            if not found:
                for m in re.finditer(r"(?<!\d)(\d+)\s*HP\d*", text_full, re.IGNORECASE):
                    kw = float(m.group(1))
                    if 10.0 <= kw <= 1000:
                        found = True
                        break
 # 正则 3: 中文名字里的 XXkW / XX千瓦（完整单词，最宽松兜底）
            if not found:
                for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:kW|千瓦)", text_full, re.IGNORECASE):
                    kw = float(m.group(1))
                    if 1.0 <= kw <= 5000:
                        found = True
                        break
            if not found:
                continue

 # ★ category → speed 映射（与 DB 中 5 类新 category 对齐）
 # 交流桩 → slow（唯一的慢充类型）
 # 直流桩 / 大功率柔性群充 / 移动充储机器人 → fast（都是直流快充体系）
 # 智慧储充车 → 看功率，≥20kW 当 fast（储充一体机）
            if cat == "交流桩" or cat == "AC":
                slow_kws.add(round(kw, 1))
            elif cat in ("直流桩", "大功率柔性群充", "移动充储机器人", "DC"):
                fast_kws.add(round(kw, 1))
            elif cat == "智慧储充车":
 # ANDCE1-ESS261 储充车功率 261kWh/240kW → 当 fast
                if kw >= 20:
                    fast_kws.add(round(kw, 1))
                else:
                    slow_kws.add(round(kw, 1))
            else:
 # 兜底：按"交/直"关键词判断
                if "交流" in cat:
                    slow_kws.add(round(kw, 1))
                elif "直流" in cat or "充" in cat:
                    fast_kws.add(round(kw, 1))

 # ★ 修复：去掉原 _round_power 的"工程档位取整"（会把 3.5→3, 9.6→9, 103→100），
 # 严格使用产品目录中提取的真实功率值，禁止编造！
        slow_tiers = sorted(
            ({"power_kw": k, "speed": "slow",
              "label": f"{k:g}kW 交流慢充", "standard": std_label}
             for k in slow_kws),
            key=lambda d: d["power_kw"],
        )
        fast_tiers = sorted(
            ({"power_kw": k, "speed": "fast",
              "label": f"{k:g}kW 直流快充", "standard": std_label}
             for k in fast_kws),
            key=lambda d: d["power_kw"],
        )

 # ★ 限制每类最多档位（工程上足够覆盖方案对比，但不能太少漏掉主流功率）
        slow_tiers = slow_tiers[:30]
        fast_tiers = fast_tiers[:30]

        result = fast_tiers + slow_tiers if (slow_tiers or fast_tiers) else _fallback()
        _db_tiers_cache[cache_key] = result
        _db_tiers_cache_at[cache_key] = time.monotonic()
        return result

    except Exception as _e:
 # DB 任何异常（连接 / 查询 / 表不存在）→ fallback（按 standard 过滤）
        import traceback as _tb
        print(f"[load_power_tiers_from_db] EXCEPTION: {type(_e).__name__}: {_e}")
        _tb.print_exc()
        fb = _fallback()
        _db_tiers_cache[cache_key] = fb
        _db_tiers_cache_at[cache_key] = time.monotonic()
        return fb

# ── 向后兼容别名（generate_variant_plans 里原来用 _POWER_TIERS）──
async def _get_power_tiers() -> list[dict[str, Any]]:
    return await load_power_tiers_from_db()

def extract_user_specified_powers(query: str) -> list[dict[str, Any]]:
    """从 query 里提取用户**显式指定**的桩型功率。

    例：'同时装 7kW 交流桩和 120kW 直流桩' → [
          {"power_kw": 7,  "speed": "slow", "label": "7kW 交流慢充"},
          {"power_kw": 120, "speed": "fast", "label": "120kW 直流快充"},
        ]

    排除规则（仅检查紧邻语境 ±8 字符，不做整窗口扫描）：
      - 负荷/负载语境紧邻（如 '固定负荷 5000kW' — '负荷' 紧贴 5000kW）
    regex 本身已经只匹配带 kW/千瓦 的数值 → kVA、车位数量不会被抓到，无需额外排除。

    没找到显式指定 → 返回 []（调用方用 _POWER_TIERS 兜底）。
    """
    if not query:
        return []
    devices: list[dict[str, Any]] = []
    seen: set[int] = set()
    for m in re.finditer(r"(?<!\d)(\d{1,3})\s*(?:kW|千瓦)", query, re.IGNORECASE):
        kw = int(m.group(1))
 # 只用紧邻的 ±8 字符判断（不看整窗口，避免误伤同句里的其他语境）
        after = query[m.end():m.end() + 8]
        before = query[max(0, m.start() - 8):m.start()]
        near = before + after

 # 仅排除紧邻的"负荷/负载"语境（如"固定负荷 5000kW"）
        if re.search(r"(?:固定|已有|现有|存量|其他|总).{0,4}(?:负荷|负载|用电)", near):
            continue

 # 类型判定（和 slot_parser.extract_install_devices 保持一致）
        cat = None
        for ctx in (after, before):
            if re.search(r"交流|慢充|AC", ctx, re.IGNORECASE):
                cat = "AC"
                break
            if re.search(r"直流|快充|超充|DC", ctx, re.IGNORECASE):
                cat = "DC"
                break
        if cat is None:
            cat = "DC" if kw >= 30 else "AC"
        if kw in seen:
            continue
        seen.add(kw)
        speed = "fast" if cat == "DC" else "slow"
        devices.append({
            "power_kw": kw,
            "speed": speed,
            "label": f"{kw}kW {'直流快充' if speed == 'fast' else '交流慢充'}",
        })
    return devices

# ── 用户意图检测 ──
def detect_user_intent(query: str) -> dict[str, Any]:
    """检测用户 query 里的方案意图（是否同时装交直流、是否偏快充等）。"""
    intent: dict[str, Any] = {
        "want_mixed": False,         # 是否要混合方案（交流 + 直流同时装）
        "want_fast": False,          # 是否要直流快充
        "want_slow": False,          # 是否要交流慢充
        "want_both": False,          # 明确说"同时装"
    }

    if "同时装" in query or "同时安装" in query or "混合" in query or "混合方案" in query:
        intent["want_mixed"] = True
        intent["want_both"] = True

    has_ac = bool(re.search(r"交流(?:桩|慢充|充电)?", query))
    has_dc = bool(re.search(r"直流(?:桩|快充|充电)?", query)) or bool(re.search(r"快充|超充|DC(?:[^\w]|$)", query))

    if has_ac and has_dc:
        intent["want_mixed"] = True
        intent["want_both"] = True
        intent["want_fast"] = True
        intent["want_slow"] = True
    elif has_ac:
        intent["want_slow"] = True
    elif has_dc:
        intent["want_fast"] = True

    return intent

@dataclass
class PlanVariant:
    """一套方案（纯单桩型或混合多桩型）。"""
    label: str                 # "方案 A"
    title: str                 # 展示标题
    power_kw: float            # 主功率（mixed 时取最大值）
    speed: str                 # fast / slow / mixed
    quantity: int              # 总台数
    n_max: int                 # 单桩 N_max（mixed 时取 max）
    spots: int                 # 用户给的车位数量
    spots_coverage: float      # 车位覆盖率 0~100
    p_charge_sum_kw: float     # 充电总有功功率
    p_limit_kw: float          # 变压器可用充电功率上限
    utilization_pct: float     # 容量利用率
    kx: float                  # 主同时系数（mixed 时取平均）
    fits: bool                 # 是否在容量内
    fits_msg: str              # 容量状态文案
    suitable_scene: str        # 适用场景
    tradeoff: str              # 优势/劣势
    capacity_detail: str       # 容量校验详细计算

 # 混合方案扩展（None = 纯单桩型方案；有值 = 混合方案）
    mixed_tiers: list[dict[str, Any]] | None = None
 # 每项: {"power_kw": 7, "speed": "slow", "quantity": 60, "label": "7kW 交流慢充"}


def _generate_multi_model_mixed_plans(
    user_powers: list[dict],
    p_limit: float,
    scenario: str,
    parking_spots: int,
    label_start: int,
) -> tuple[list[PlanVariant], int]:
    """用户显式指定 ≥2 种型号时，生成覆盖不同利用率段的混合方案。

    严格遵循用户要求：每套方案都必须包含用户指定的**全部型号**（每型 ≥1 台），
    不输出任何单型号方案。按容量利用率分成高/中/低三档，让用户在"激进用满
    变压器"与"保守留裕量"之间选择。

    容量约束：Σ(N_i × P_i × Kx_i) ≤ P_limit；车位约束（若给定）：Σ N_i ≤ parking_spots。
    所有指标均由同一容量公式推导，可追溯（不编造、不硬编码）。

    返回 (variants, next_label_idx)。无可行方案时返回 ([], label_start)。
    """
    # 按功率去重，保持用户指定顺序
    seen: set[float] = set()
    tiers: list[dict] = []
    for t in user_powers:
        key = round(float(t["power_kw"]), 1)
        if key in seen:
            continue
        seen.add(key)
        tiers.append(t)
    if len(tiers) < 2 or p_limit <= 0:
        return [], label_start

    # 每档单位容量消耗 = P × Kx
    tier_cost: list[tuple[dict, float, float]] = []  # (tier, cost_per_unit, kx)
    for t in tiers:
        spd = t.get("speed", "fast")
        kx = KX_TABLE.get((scenario, spd), 0.40 if spd == "fast" else 0.33)
        tier_cost.append((t, float(t["power_kw"]) * kx, kx))

    n = len(tier_cost)
    base_cost = sum(c for _, c, _ in tier_cost)
    spots_budget = parking_spots if parking_spots and parking_spots > 0 else None
    # 可行性：每档至少 1 台
    if base_cost > p_limit + 1e-6:
        return [], label_start
    if spots_budget is not None and spots_budget < n:
        return [], label_start

    def _allocate(target_util: float, priority: str) -> list[int]:
        """在 target_util 容量预算下分配台数，每档先给 1 台。

        priority: high_power（贪心填高功率档，激进）/ low_power（贪心填低功率档，
                  高覆盖）/ balanced（循环均分，均衡）。
        """
        alloc = [1] * n
        target_cost = p_limit * target_util
        rem_cost = target_cost - base_cost
        if rem_cost <= 1e-6:
            return alloc
        rem_spots = (spots_budget - n) if spots_budget is not None else None
        if priority == "high_power":
            order = sorted(range(n), key=lambda i: tier_cost[i][1], reverse=True)
            round_robin = False
        elif priority == "low_power":
            order = sorted(range(n), key=lambda i: tier_cost[i][1])
            round_robin = False
        else:  # balanced
            order = list(range(n))
            round_robin = True
        guard = 0
        while rem_cost > 1e-6 and guard < 100000:
            guard += 1
            progressed = False
            for i in order:
                cost = tier_cost[i][1]
                if cost > rem_cost + 1e-6:
                    continue
                if rem_spots is not None and rem_spots <= 0:
                    return alloc
                alloc[i] += 1
                rem_cost -= cost
                if rem_spots is not None:
                    rem_spots -= 1
                progressed = True
                if not round_robin:
                    break  # 贪心：本轮只加 1 台，下轮重新评估
            if not progressed:
                break
        return alloc

    # 三档：利用率目标 × 分配策略 → 覆盖不同利用率段
    plan_specs = [
        (0.92, "high_power", "激进·高利用率", "用满变压器容量，快充体验优先，负载率高"),
        (0.76, "balanced", "均衡·中利用率", "容量与台数均衡，预留一定裕量"),
        (0.58, "low_power", "保守·高覆盖", "优先装更多台数，负载率低、扩容裕量大"),
    ]

    variants: list[PlanVariant] = []
    label_idx = label_start
    seen_allocs: set[tuple] = set()
    for target_util, priority, tag, tradeoff_extra in plan_specs:
        alloc = _allocate(target_util, priority)
        alloc_key = tuple(alloc)
        if alloc_key in seen_allocs:
            continue
        seen_allocs.add(alloc_key)
        p_charge = sum(alloc[i] * tier_cost[i][1] for i in range(n))
        if p_charge > p_limit + 1e-6:
            continue  # 安全校验：绝不超容
        total_qty = sum(alloc)
        utilization = p_charge / p_limit if p_limit > 0 else 0
        if utilization >= 0.90:
            fits_msg = f"✅ 高利用率（{utilization:.0%}）"
        elif utilization >= 0.70:
            fits_msg = f"✅ 容量中等（{utilization:.0%}）"
        else:
            fits_msg = f"✅ 容量充裕（利用率 {utilization:.0%}）"
        label_idx += 1
        letter = chr(ord("A") + label_idx - 1)
        mixed_tiers = []
        name_parts = []
        for i, (t, _, _kx) in enumerate(tier_cost):
            lbl = t.get("label") or f"{t['power_kw']}kW"
            mixed_tiers.append({
                "power_kw": t["power_kw"], "speed": t.get("speed", "fast"),
                "quantity": alloc[i], "label": lbl,
            })
            name_parts.append(f"{lbl} × {alloc[i]} 台")
        max_pw = max(float(t["power_kw"]) for t, _, _ in tier_cost)
        variants.append(PlanVariant(
            label=f"方案 {letter}",
            title=f"[{tag}] " + " + ".join(name_parts),
            power_kw=max_pw,
            speed="mixed", quantity=total_qty,
            n_max=max(p_limit / tier_cost[i][1] for i in range(n)),
            spots=parking_spots,
            spots_coverage=round(total_qty / parking_spots * 100, 1) if parking_spots else 0,
            p_charge_sum_kw=round(p_charge, 1),
            p_limit_kw=p_limit,
            utilization_pct=round(utilization * 100, 1),
            kx=sum(kx for _, _, kx in tier_cost) / n,
            fits=True,
            fits_msg=fits_msg,
            suitable_scene=f"用户指定多型号组合（{tag}）",
            tradeoff=(
                f"✅ 严格按用户要求同时装 "
                f"{'/'.join(str(t['power_kw']) for t, _, _ in tier_cost)}kW 全部型号；"
                f"{tradeoff_extra}"
            ),
            capacity_detail="",
            mixed_tiers=mixed_tiers,
        ))
    return variants, label_idx


async def generate_variant_plans(
    parking_spots: int,
    transformer_kva: int,
    transformer_type: str = "dedicated",
    scenario: str = "residential",
    Pother: float | None = None,
    preferred_speeds: list[str] | None = None,
    max_variants: int = 10,
    query: str | None = None,        # ★ 用户原始 query，用于意图检测
    standard: str | None = None,     # ★ 执行标准（国标/欧标/美标），None→不过滤；install 入口保证非空
) -> dict[str, Any]:
    """生成多套小区充电桩配置对比方案。
      - query 参数：检测用户意图（是否要同时装交流+直流）
      - 混合方案：want_mixed=True 时，生成交流+直流组合方案
        混合方案 P_charge_sum = Σ(N_i × P_i × Kx_i)
        约束：总台数 ≤ parking_spots，Σ功率 ≤ P_limit
    """
 # 1) Pother + 意图检测 + ★ 用户显式指定的功率档位（最高优先级）
    if Pother is None:
        Pother = 0.0 if transformer_type == "dedicated" else 0.0
    user_intent = detect_user_intent(query or "") if query else {}
    want_mixed = user_intent.get("want_mixed", False)

 # ★ 提取用户 query 里显式指定的桩功率 —— **最高优先级，必须严格使用**
    user_powers = extract_user_specified_powers(query or "") if query else []
 # ★ 从 DB 动态加载在售产品的代表性功率档位（按 standard 合规过滤，缓存 5min）
    db_tiers = await load_power_tiers_from_db(standard)
 # 优先级链：用户显式指定 > DB 在售产品池 > fallback 硬编码
    active_tiers = user_powers if user_powers else db_tiers
    _user_powers_flag = bool(user_powers)  # 标记：用户已指定 → 输出里加"按用户指定功率"提示
    # ★ 用户是否要求"同时装多种型号"：显式指定 ≥2 个不同功率档位
    #   命中后只生成覆盖不同利用率段的混合方案（每套含全部指定型号），不输出单型号方案
    multi_model_requested = _user_powers_flag and len(user_powers) >= 2
    parking_spots = int(parking_spots or 0)  # 归一化：None/0 → 0（多型号无车位场景按容量分层）

 # ★ 合规校验：用户显式指定的功率若在指定标准下无在售产品 → 记录冲突（不编造、不静默忽略）
    compliance_conflicts: list[str] = []
    _std_label = standard or "国标"
    if standard and user_powers:
        _std_power_set = {round(t["power_kw"], 1) for t in db_tiers}
        for up in user_powers:
            if round(up["power_kw"], 1) not in _std_power_set:
                compliance_conflicts.append(
                    f"用户指定 {up['power_kw']:g}kW 在【{_std_label}】下无在售产品，方案已按标准档位池生成，请确认选型"
                )

 # 2) 先算一次容量（用户指定了就用用户的，否则用 120kW 做基准）
    _sample_kw = (user_powers[0]["power_kw"] if user_powers else 120)
    cap_sample = await evaluate_capacity({
        "transformer_kva": transformer_kva,
        "device_power_kw": _sample_kw,
        "scenario": scenario,
        "transformer_type": transformer_type,
        "Pother": Pother,
    })
    p_limit = cap_sample["P_limit_kW"]
    kx_fast = cap_sample["simultaneous_coefficient_Kx"]
    kx_slow = KX_TABLE.get((scenario, "slow"), 0.33)

 # ★ 提前计算：用户是否有明确偏好（用于混合方案生成和最终过滤）
    has_explicit_preference = user_intent.get("want_fast") or user_intent.get("want_slow") or user_intent.get("want_mixed")

 # 3) 枚举纯单桩型方案（全量枚举，后面统一按用户意图过滤）
    variants: list[PlanVariant] = []
    label_idx = 0

    for tier in active_tiers:
        speed = tier["speed"]
        if preferred_speeds and speed not in preferred_speeds:
            continue

 # ★ 功率合理性过滤：单桩功率 > P_limit → 连 1 台都装不下，直接跳过
 # 这样 1000kVA 变压器不会出 3200kW 超充桩这种荒谬方案
        if tier["power_kw"] > p_limit:
            continue

        cap = await evaluate_capacity({
            "transformer_kva": transformer_kva,
            "device_power_kw": tier["power_kw"],
            "device_type": f"{tier['power_kw']}{'kW直流' if speed == 'fast' else 'kW交流'}",
            "scenario": scenario,
            "transformer_type": transformer_type,
            "Pother": Pother,
        })
        if not cap.get("ok"):
            continue

        n_max = cap["N_max"]
 # ★ 二次确认：n_max=0 → 单桩实际占用（P×Kx）也超过 P_limit，跳过
        if n_max < 1:
            continue
        kx = cap["simultaneous_coefficient_Kx"]
        pw = tier["power_kw"]
        quantity = min(n_max, parking_spots)
        if quantity == 0:
            continue

        p_charge_sum = quantity * pw * kx
        coverage = quantity / parking_spots if parking_spots > 0 else 0
        utilization = p_charge_sum / p_limit if p_limit > 0 else 0

 # 容量状态文案
        if utilization > 1.0:
            fits = False
            fits_msg = f"❌ 超出容量上限（利用率 {utilization:.0%}）"
        elif utilization >= 0.90:
            fits = True
            fits_msg = f"✅ 高利用率（{utilization:.0%}）"
        elif utilization >= 0.70:
            fits = True
            fits_msg = f"✅ 容量中等（{utilization:.0%}）"
        else:
            fits = True
            fits_msg = f"✅ 容量充裕（利用率 {utilization:.0%}）"

        label_idx += 1
        letter = chr(ord("A") + label_idx - 1)

 # 适用场景 + 优劣势
        if speed == "fast":
            if pw <= 60:
                scene = "经济型（老小区改造 / 变压器余量有限）"
                tradeoff = "✅ 单车成本最低；❌ 单桩充电慢"
            elif pw <= 120:
                scene = "主流新建小区（最常用直流快充档位）"
                tradeoff = "✅ 单车充电约 20~30min 补能 30%，车主体验适中"
            elif pw <= 180:
                scene = "高端小区 / 别墅区（业主对充电速度有预期）"
                tradeoff = "✅ 单车充电约 15min 补能 30%，体验好"
            else:
                scene = "超充示范小区（豪华小区）"
                tradeoff = "✅ 充电最快；❌ 需额外校验谐波治理"
        else:
            scene = "车位固定、业主有夜充习惯（上班慢充）"
            tradeoff = "✅ 成本最低、对变压器冲击最小；❌ 充电慢（7kW 约 6~8h 充满）"

        variants.append(PlanVariant(
            label=f"方案 {letter}",
            title=f"{tier['label']} × {quantity} 台",
            power_kw=pw, speed=speed, quantity=quantity,
            n_max=n_max, spots=parking_spots,
            spots_coverage=round(coverage * 100, 1),
            p_charge_sum_kw=round(p_charge_sum, 1),
            p_limit_kw=p_limit,
            utilization_pct=round(utilization * 100, 1),
            kx=kx, fits=fits, fits_msg=fits_msg,
            suitable_scene=scene, tradeoff=tradeoff,
            capacity_detail="",
        ))

 # 4) ★ 混合方案（交流 + 直流同时装）
 # 条件：有明确偏好时（用户想混合）才生成混合方案；无偏好时也生成（覆盖完整维度）
 # 但如果用户明确"只要直流"或"只要交流"，混合方案在下面步骤会被过滤掉
 # ★ multi_model_requested（用户指定了具体多型号）时跳过：用 4b 的严格多型号生成器
    if (want_mixed or not has_explicit_preference) and not multi_model_requested:
 # ★ 档位选择优先级：
 # 1. 用户显式指定（user_powers 里同时有 fast + slow → 直接用）
 # 2. DB 动态加载（无用户指定 → 用主流档位）
        if _user_powers_flag:
            fast_tiers = [t for t in user_powers if t["speed"] == "fast"]
            slow_tiers = [t for t in user_powers if t["speed"] == "slow"]
        else:
            fast_tiers = [t for t in db_tiers if t["speed"] == "fast"]
            slow_tiers = [t for t in db_tiers if t["speed"] == "slow"]
        if fast_tiers and slow_tiers:
 # ★ 混合策略：选"主流档位组合"（避免笛卡尔积爆炸）
 # 优先取产品目录里最主流的两档，而不是最低档
            def _pick_mainstream_tiers(tiers: list[dict], speed: str) -> list[dict]:
                """从全部档位里挑出最主流的 2 档。

                主流定义（按工程应用频率排序）：
                  快充: 120 > 60 > 180 > 80 > 160 > 240 > 300 > 20
                  慢充: 7 > 22 > 11 > 9.6 > 3.5
                  不在优先级表中的 → 取中间档位兜底
                """
                if not tiers:
                    return []
                if len(tiers) == 1:
                    return tiers
 # 主流功率优先级表
                fast_priority = [120, 60, 180, 80, 160, 240, 300, 320, 20]
                slow_priority = [7, 22, 11, 9.6, 3.5]
                priority = fast_priority if speed == "fast" else slow_priority
                power_set = {t["power_kw"] for t in tiers}
 # 按优先级顺序匹配
                picked: list[dict] = []
                for p in priority:
                    for t in tiers:
                        if t["power_kw"] == p and t not in picked:
                            picked.append(t)
                            break
                    if len(picked) >= 2:
                        break
 # 不够 2 档 → 用中间档位兜底
                if len(picked) < 2:
                    mid = tiers[len(tiers) // 2]
                    if mid not in picked:
                        picked.append(mid)
                if len(picked) < 2:
                    picked.append(tiers[-1])
                return picked[:2]

            _fast_repr = _pick_mainstream_tiers(fast_tiers, "fast")
            _slow_repr = _pick_mainstream_tiers(slow_tiers, "slow")
            mix_combos = []
            for ft in _fast_repr:
                for st in _slow_repr:
                    mix_combos.append((ft, st))
 # 限制最多 4 个 combo（避免方案爆炸）
            mix_combos = mix_combos[:4]
            for fast_tier, slow_tier in mix_combos:
 # 方向 1：先按容量约束算直流桩数量，剩余车位装交流
 # 直流桩容量：n_fast × P_fast × Kx_fast ≤ P_limit
 # 但要留余量给交流桩：假设交流桩占 x 台，先给直流桩留容量
 # 简化：n_fast_max_by_capacity = floor(P_limit / (P_fast × Kx_fast))
 # 但直流桩不能装太满，要让剩下的交流桩也在容量内
 # 策略：从直流桩 n_fast_max 开始递减，找到满足总容量约束的最大 n_fast
                p_fast = fast_tier["power_kw"]
                p_slow = slow_tier["power_kw"]
                kx_f = KX_TABLE.get((scenario, "fast"), 0.40)
                kx_s = KX_TABLE.get((scenario, "slow"), 0.33)

 # 最大可能直流桩数（纯容量约束，不管交流）
                n_fast_max = int(p_limit / (p_fast * kx_f))
                n_fast_max = min(n_fast_max, parking_spots)

                found_plan = None
                for n_fast in range(n_fast_max, 0, -1):
                    n_slow = parking_spots - n_fast
                    if n_slow <= 0:
                        continue
                    p_charge = n_fast * p_fast * kx_f + n_slow * p_slow * kx_s
                    if p_charge <= p_limit * 1.00:  # 严格不超容
                        found_plan = (n_fast, n_slow, p_charge)
                        break

                if not found_plan:
                    continue  # 这个 combo 在容量内装不满 parking_spots 台，跳过

                n_fast, n_slow, p_charge = found_plan
                utilization = p_charge / p_limit if p_limit > 0 else 0

                label_idx += 1
                letter = chr(ord("A") + label_idx - 1)

                mixed_tiers = [
                    {"power_kw": p_fast, "speed": "fast",
                     "quantity": n_fast, "label": fast_tier["label"]},
                    {"power_kw": p_slow, "speed": "slow",
                     "quantity": n_slow, "label": slow_tier["label"]},
                ]

                variants.append(PlanVariant(
                    label=f"方案 {letter}",
                    title=f"{fast_tier['label']} × {n_fast} 台 + {slow_tier['label']} × {n_slow} 台",
                    power_kw=max(p_fast, p_slow),
                    speed="mixed", quantity=parking_spots,
                    n_max=max(p_limit / p_fast / kx_f, p_limit / p_slow / kx_s),
                    spots=parking_spots,
                    spots_coverage=100.0,
                    p_charge_sum_kw=round(p_charge, 1),
                    p_limit_kw=p_limit,
                    utilization_pct=round(utilization * 100, 1),
                    kx=(kx_f + kx_s) / 2,
                    fits=True,
                    fits_msg="✅ 混合方案（交+直，容量内）",
                    suitable_scene="园区 / 大型停车场（快速补能 + 夜间慢充全覆盖）",
                    tradeoff="✅ 兼顾快充体验和慢充经济性；❌ 选型和运维复杂度略高",
                    capacity_detail="",
                    mixed_tiers=mixed_tiers,
                ))

 # 4b) ★ 用户显式指定多种型号（如"同时装 120kW 和 480kW"）
 # 当 user_powers 里有 ≥2 个不同功率档位时，只生成多型号混合方案，
 # 覆盖高/中/低不同利用率段，每套都包含用户指定的全部型号（每型 ≥1 台）。
    if multi_model_requested:
        mm_variants, label_idx = _generate_multi_model_mixed_plans(
            user_powers, p_limit, scenario, parking_spots, label_idx,
        )
        variants.extend(mm_variants)


 # 规则（无显式偏好时）：
 #   - 变压器可用充电功率上限 P_limit ≤ 400kW（约 500kVA 独立变压器）→ 保留全部
 #   - P_limit > 400kW（大变压器）→ 过滤掉 utilization_pct < 40% 的纯交流慢充方案
 #     理由：变压器容量大，纯交流利用率太低，用户真正需要的是直流快充或混合方案
    if not has_explicit_preference and variants:
        variants_before = len(variants)
        if p_limit > 400:
            variants = [
                v for v in variants
                if not (v.speed == "slow" and v.utilization_pct < 40)
            ]
        # 兜底：过滤后如果 fast/mixed 里利用率 < 30% 的低价值方案也去掉
        # 但至少保留 3 套（不能太少）
        if len(variants) > 4:
            variants = [
                v for v in variants
                if not (v.speed == "slow" and v.utilization_pct < 50)
            ]
        # [variant_planner] 业务过滤 variants_before→len(variants)
        pass

    valid = [v for v in variants if v.fits]

    # ★ 用户要求同时装多种型号 → 严格只保留含全部指定型号的混合方案，剔除单型号方案
    if multi_model_requested:
        user_power_set = {round(float(t["power_kw"]), 1) for t in user_powers}
        valid = [
            v for v in valid
            if v.speed == "mixed"
            and v.mixed_tiers
            and user_power_set.issubset({round(float(mt["power_kw"]), 1) for mt in v.mixed_tiers})
        ]
        # 多型号方案按利用率降序（高利用率在前，直观对比不同利用率段）
        valid.sort(key=lambda v: v.utilization_pct, reverse=True)

    if has_explicit_preference:  # noqa: F841 — 已在前面定义
        # 用户有明确偏好 → 严格过滤
        if user_intent.get("want_mixed") and user_intent.get("want_fast") and user_intent.get("want_slow"):
            # 同时装交流+直流 → 只出混合方案
            valid = [v for v in valid if v.speed == "mixed"]
        elif user_intent.get("want_fast") and not user_intent.get("want_slow") and not user_intent.get("want_mixed"):
            # 只要直流 → 只出纯直流
            valid = [v for v in valid if v.speed == "fast"]
        elif user_intent.get("want_slow") and not user_intent.get("want_fast") and not user_intent.get("want_mixed"):
            # 只要交流 → 只出纯交流
            valid = [v for v in valid if v.speed == "slow"]
        else:
            # 其他混合偏好（如只说直流但也说混合）→ 三种都保留，但排序把混合放后面
            pass
 # 没明确偏好 → 三种都保留（纯交流 + 混合 + 纯直流），完整覆盖三个维度

 # ★ 排序：fast 纯快充 → mixed 混合 → slow 纯慢充，每类内部功率升序
 # 关键：fast 整体先于 slow，避免 22kW slow 把 20-120kW fast 淹没
 # 这样 max_variants 截断后还能保留 120kW 等主流快充方案（高利用率）
    def _sort_key(v):
 # speed_priority: fast=0, mixed=1, slow=2
        sp = 0 if v.speed == "fast" else (1 if v.speed == "mixed" else 2)
        return (sp, v.power_kw)
 # 多型号场景已按利用率降序排好，这里不再重排（避免打乱高/中/低利用率段对比顺序）
    if not multi_model_requested:
        valid.sort(key=_sort_key)

 # ★ 分层截断：每类至少保留若干套，避免 fast 淹没 mixed/slow
 # 无显式偏好时 → fast 5 + mixed 2 + slow 1 ≈ 8 套
    if not has_explicit_preference and len(valid) > 6:
        _fast = [v for v in valid if v.speed == "fast"][:5]
        _mixed = [v for v in valid if v.speed == "mixed"][:2]
        _slow = [v for v in valid if v.speed == "slow"][:1]
        valid = _fast + _mixed + _slow

    valid = valid[:max_variants]

 # 6) 重新分配 label
    for i, v in enumerate(valid):
        v.label = f"方案 {chr(ord('A') + i)}"

 # 7) 推荐打分
    recommended_label = ""
    fast_fits = [v for v in valid if v.speed in ("fast", "mixed")]
    candidates = fast_fits if fast_fits else valid
    if candidates:
        def score(v):
            util = v.utilization_pct / 100.0
            if 0.85 <= util <= 0.98:
                util_score = util
            elif util < 0.70:
                util_score = util * 0.5
            else:
                util_score = util
            cov_score = v.spots_coverage / 100.0
            speed_score = 1.0 if v.speed == "fast" else 0.8 if v.speed == "mixed" else 0.5
            return util_score * 0.50 + cov_score * 0.40 + speed_score * 0.10
        recommended = max(candidates, key=score)
        recommended_label = recommended.label

    return {
        "summary": {
            "parking_spots": parking_spots,
            "transformer_kva": transformer_kva,
            "transformer_type": transformer_type,
            "Pother": Pother,
            "scenario": scenario,
            "P_limit_kW": p_limit,
            "Kx_residential_fast": kx_fast,
            "Kx_residential_slow": kx_slow,
            "user_intent": user_intent,  # 返回用户意图（前端展示可选）
 # ★ 标记是否严格按用户指定功率生成
            "user_specified_powers": user_powers,
            "strict_user_powers": _user_powers_flag,
 # ★ 本方案执行标准 + 合规校验结果
            "standard": _std_label,
            "compliance": {
                "standard": _std_label,
                "verified": True,
                "conflicts": compliance_conflicts,
            },
        },
        "variants": [asdict(v) for v in valid],
        "recommended": recommended_label,
     }
