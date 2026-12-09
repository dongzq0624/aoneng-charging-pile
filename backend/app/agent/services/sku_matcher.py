"""SKU 智能匹配器：将 LLM/用户自然语言 → 权威 SKU + 价格（分单位）。

匹配优先级：
1) SKU 精确匹配: "ANDC1-C640" → biz_product.sku == input
2) 功率 + 类型组合: "640kW 直流" → biz_product.category='直流桩' AND 规格含 640kW
3) 纯类型关键词: "超充桩" → biz_product.category='超充桩'
4) 无法匹配 → None（让 slot_filling 追问）

价格必须从 biz_product.price 取（元→分 ×100），禁止 LLM 输出 price。
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.models.db.product import Product, ProductSpec, extract_standard

# canonical 标准值（与 standard_detector / 数据层 extract_standard 对齐）
_STANDARD_GB = "国标"
_STANDARD_EU = "欧标"
_STANDARD_US = "美标"
_VALID_STANDARDS = frozenset({_STANDARD_GB, _STANDARD_EU, _STANDARD_US})

logger = get_logger(__name__)

# ---- 额定功率解析：从 spec 值或 SKU 编码提取数值 kW（精确匹配，避免 "7" 误命中 "720"） ----
# spec 值样例: "7 kW" / "2×7 kW" / "120 kW" / "720 kW" / "9.6 kW" / "240 kW（充电）/ 125 kW（储能）"
_KW_SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:kW|KW|千瓦)", re.IGNORECASE)
# SKU 编码样例: S7K→7, H7K→7, 2X7K→7, T11K→11, 120HP2→120, 720K→720, 30KW→30
_KW_SKU_RE = re.compile(r"(\d{1,4})(?:K|KW|HP)\b", re.IGNORECASE)

# spec 里"额定功率"可能的 label 写法
_RATED_POWER_LABELS = ("额定功率", "额定功率(kW)", "额定功率 千瓦")
_RATED_POWER_GROUP = "电气系统"

def _extract_rated_kw(spec_value: str | None, sku: str = "") -> float | None:
    """提取产品额定功率 kW（数值）。spec 值优先，SKU 编码兜底。

    返回 float 便于精确比较（abs(a-b)<0.01）。无法识别返回 None。
    """
    if spec_value:
        m = _KW_SPEC_RE.search(spec_value)
        if m:
            return float(m.group(1))
 # 兜底：从 SKU 编码里解析（覆盖无 spec 条目的产品，如 AN-ACE1-H7K-W）
    m = _KW_SKU_RE.search(sku or "")
    if m:
        return float(m.group(1))
    return None


# ---- 产品标准批量判定 + 统一简报构造（规则 1 / 5）----
async def _standard_for_products(db, products) -> dict[int, str]:
    """批量查产品 specs → {product_id: standard}，复用数据层权威 extract_standard。"""
    pids = [p.id for p in products if p.id]
    if not pids:
        return {}
    rows = (await db.scalars(
        select(ProductSpec).where(ProductSpec.product_id.in_(pids))
    )).all()
    by_pid: dict[int, list] = {}
    for s in rows:
        by_pid.setdefault(s.product_id, []).append(s)
    return {
        p.id: extract_standard(by_pid.get(p.id, []), p.name or "")
        for p in products if p.id
    }


def _normalize_standard(standard: str | None) -> str | None:
    """归一化 standard 入参：合法值原样返回，None 表示不过滤，非法值回落国标。"""
    if standard is None:
        return None
    if standard in _VALID_STANDARDS:
        return standard
    return _STANDARD_GB


def _product_brief(p, price_cents: int, standard: str) -> dict:
    """统一产品简报 dict（含 standard 标注，规则 5）。"""
    return {
        "sku": p.sku,
        "name": p.name,
        "category": p.category,
        "price_cents": price_cents,
        "image": p.image or "",
        "standard": standard,
    }

# ---- category 同义词映射（必须与 biz_product.category 表中实际值完全一致）----
# 当前 DB 5 类: 交流桩 / 直流桩 / 大功率柔性群充 / 移动充储机器人 / 智慧储充车
_CATEGORY_ALIASES: dict[str, str] = {
 # ① 交流桩
    "交流": "交流桩",
    "交流桩": "交流桩",
 # ② 直流桩
    "直流": "直流桩",
    "直流桩": "直流桩",
    "一体机": "直流桩",
 # ③ 大功率柔性群充（原"超充桩"，ANDCQ/ANDCL 系列）
    "超充": "大功率柔性群充",
    "超充桩": "大功率柔性群充",
    "群充": "大功率柔性群充",
    "液冷": "大功率柔性群充",
    "风冷": "大功率柔性群充",
    "柔性群充": "大功率柔性群充",
    "大功率群充": "大功率柔性群充",
 # ④ 移动充储机器人（当前 DB 暂无此类产品，先占位）
    "移动充储": "移动充储机器人",
    "充储机器人": "移动充储机器人",
 # ⑤ 智慧储充车（原"储充系统"，ANDCE1-ESS261）
    "储充": "智慧储充车",
    "储充系统": "智慧储充车",
    "智慧储充": "智慧储充车",
    "智慧储充车": "智慧储充车",
    "储能": "智慧储充车",
    "便携": "直流桩",   # 便携桩归入直流桩（无独立 category）
    "便携桩": "直流桩",
}

def _extract_kw(text: str) -> dict[str, Any]:
    """从产品描述里提取 sku / 功率kW / category / qty."""
    t = text.upper().strip()

 # SKU: 支持 AN-ACE1-H7K-W（三段连字符）、ANDC1-C640、ANDCE1-120K 等完整格式
 # \bA[A-Z]+\d*\b 匹配 AN- / ANDC1- / ANDCE1- 这类前缀
 # 后面允许 1~2 段 "-[A-Z0-9]+" 后缀（支持 -H7K-W 这种双后缀）
    sku_match = re.search(r"\b([A]{1,3}[A-Z]+\d*[-\w]+)\b", t)
    sku = sku_match.group(1) if sku_match else None

 # 功率: 640kW / 640 KW / 640千瓦 / 64000W / 7kW
    kw_match = re.search(r"(\d{1,5})\s*(?:K?W|千瓦|KWH)", t)
    kw = int(kw_match.group(1)) if kw_match else None

 # 数量: ×2 / × 2 / ×20 / 两台 / 2 台
    qty_match = re.search(r"[×xX*]\s*(\d+)", t)
    if not qty_match:
        qty_match = re.search(r"(\d+)\s*(?:台|套|个|根)", t)
    qty = int(qty_match.group(1)) if qty_match else None

 # category 关键词
    cat = None
    for alias, std in _CATEGORY_ALIASES.items():
        if alias in t or alias.lower() in text:
            cat = std
            break

    return {"sku": sku, "kw": kw, "category": cat, "qty": qty}

async def _load_catalog_by_skus(db, sku_list: list[str], standard: str | None = _STANDARD_GB) -> dict[str, dict]:
    """批量查 SKU → {sku, name, category, price_cents, image, standard}。

    standard: None=不过滤（显式 SKU 路径，尊重用户选型）；默认"国标"（规则 2/4）。
    """
    if not sku_list:
        return {}
    rows = (await db.scalars(select(Product).where(Product.sku.in_(sku_list), Product.status == 1))).all()
    target = _normalize_standard(standard)
    std_map = await _standard_for_products(db, rows) if rows else {}
    result: dict[str, dict] = {}
    for p in rows:
        std = std_map.get(p.id, _STANDARD_GB)
        if target is not None and std != target:
            continue
        price_cents = int(round(float(p.price or 0) * 100))
        result[p.sku] = _product_brief(p, price_cents, std)
    return result

async def _load_catalog_by_power(db, kw: int, category: str | None = None, standard: str | None = _STANDARD_GB) -> dict[str, dict]:
    """按额定功率 + category **精确数值匹配**查产品目录。

    修复点（vs 旧 LIKE 实现）：
    - 旧代码 `value.ilike("%7%")` 会把 "720 kW" 当成 7kW 命中 → 跨功率串数据
    - 现在用 `_extract_rated_kw` 解析出数值后做 `abs(a-b)<0.01` 精确比较
    - 功率来源：ProductSpec 额定功率值优先；**无 spec 条目时从 SKU 编码兜底**（如 AN-ACE1-H7K-W）
    - category 过滤在候选集阶段就生效，杜绝跨 category 混入
    """
    target = float(kw)

 # ★ 2025-12-07 fix: category 别名翻译 — variant_planner 传的是 "AC"/"DC" 简写
 # 但 DB category 是 "交流桩"/"直流桩"/"大功率柔性群充" 等中文，
 # 直接 Product.category == "DC" 会查不到任何产品
    if category and category not in ("交流桩", "直流桩", "大功率柔性群充", "移动充储机器人", "智慧储充车"):
        _aliases_inv = {
            "AC": "交流桩", "ac": "交流桩", "交流": "交流桩",
            "DC": "直流桩", "dc": "直流桩", "直流": "直流桩",
            "超充": "大功率柔性群充", "群充": "大功率柔性群充",
            "储充": "智慧储充车", "充储": "移动充储机器人",
        }
        category = _aliases_inv.get(category, category)

 # 1) 候选产品：先按 category 过滤（杜绝跨类型混入）
    stmt = select(Product).where(Product.status == 1)
    if category:
        stmt = stmt.where(Product.category == category)
    products = (await db.scalars(stmt)).all()
    if not products:
        return {}

 # 2) 批量查这些产品的"额定功率"spec（一次查询，避免 N+1）
    pids = [p.id for p in products]
    spec_stmt = select(ProductSpec).where(
        ProductSpec.product_id.in_(pids),
        ProductSpec.group_name == _RATED_POWER_GROUP,
        ProductSpec.label.in_(_RATED_POWER_LABELS),
    )
    spec_map = {s.product_id: s.value for s in (await db.scalars(spec_stmt)).all()}
    target_std = _normalize_standard(standard)
    std_map = await _standard_for_products(db, products) if products else {}

 # 3) 逐个精确匹配额定功率数值，并按 standard 过滤（规则 2/4）
    result: dict[str, dict] = {}
    for p in products:
        rated = _extract_rated_kw(spec_map.get(p.id), p.sku)
        if rated is None:
            continue
 # 数值精确比较（容忍浮点误差），7 ≠ 720 ≠ 17 ≠ 27
        if abs(rated - target) >= 0.01:
            continue
        std = std_map.get(p.id, _STANDARD_GB)
        if target_std is not None and std != target_std:
            continue
        price_cents = int(round(float(p.price or 0) * 100))
        result[p.sku] = _product_brief(p, price_cents, std)
    return result

async def match_product(item: str | dict, standard: str | None = _STANDARD_GB) -> dict | None:
    """单条匹配：输入字符串或 dict，返回标准产品 dict 或 None.

    输入样例:
        "ANDC1-C640"                       → 精确 SKU
        "2台 640kW 直流桩"                  → 功率 + 类型
        {"sku": "ANDC1-C640", "qty": 2}    → 结构化输入
    输出样例:
        {"sku": "ANDC1-C640", "name": "640kW 直流桩",
         "category": "直流桩", "price_cents": 6450000, "image": "xxx",
         "qty": 2, "match_method": "sku_exact"}
    """
 # 解析输入
    sku_hint = None
    category_hint = None
    if isinstance(item, dict):
        sku_hint = item.get("sku") or item.get("sku_hint")
        category_hint = item.get("category_hint")
        qty = int(item.get("qty") or 1)
        text = str(item.get("name") or item.get("description") or sku_hint or "")
    else:
        qty = 1
        text = str(item)

    parsed = _extract_kw(text)
    if sku_hint and isinstance(sku_hint, str):
        parsed["sku"] = sku_hint
    if category_hint and not parsed.get("category"):
        parsed["category"] = category_hint
    if parsed["qty"]:
        qty = parsed["qty"]

    async with AsyncSessionLocal() as db:
 # ---- 策略 1: SKU 精确匹配 ----
        if parsed["sku"]:
            catalog = await _load_catalog_by_skus(db, [parsed["sku"]], standard=None)
            if parsed["sku"] in catalog:
                p = catalog[parsed["sku"]]
                return {**p, "qty": qty, "match_method": "sku_exact"}

 # ---- 策略 2: 功率 + category 组合 ----
        if parsed["kw"]:
            catalog = await _load_catalog_by_power(db, parsed["kw"], parsed["category"], standard=standard)
            if catalog:
 # 精确 category 匹配优先
                exact = [v for v in catalog.values() if v["category"] == parsed["category"]] if parsed["category"] else []
                candidates = exact[:1] or list(catalog.values())[:1]
                if candidates:
                    p = candidates[0]
                    return {**p, "qty": qty, "match_method": "power_category"}

 # ---- 策略 3: 纯 category 关键词（无法唯一定位，返回 None 让 slot_filling 追问）----
 # （不自动选第一个产品，避免 Agent 幻觉）

    logger.info("sku_match miss input=%r parsed=%r", text, parsed)
    return None

async def _load_recommendations(db, kw: int | None, category: str | None, text_hint: str = "", standard: str | None = _STANDARD_GB) -> list[dict]:
    """产品推荐：按功率 + 类型过滤 + 文本关键词兜底（最多返回 5 条）。

    优先级：
    1. exact 功率 + exact category → 高置信候选
    2. 近似功率（±20%）+ exact category
    3. exact 功率 + 任何 category
    4. category 纯关键词（无功率）
    5. 文本关键词在 name 里 like 匹配
    """
    candidates: dict[str, dict] = {}
    target_std = _normalize_standard(standard)
    if kw:
        exact = await _load_catalog_by_power(db, kw, category, standard=standard)
        for sku, v in exact.items():
            v["score"] = 100
            v["kw"] = kw
            candidates[sku] = v

 # 近似 ±20% (最小 10kW)
        for delta in (int(kw * 0.2), int(kw * 0.5)):
            if delta == 0:
                delta = 10
            for dkw in (kw - delta, kw + delta):
                if dkw <= 0 or dkw == kw:
                    continue
                approx = await _load_catalog_by_power(db, dkw, category, standard=standard)
                for sku, v in approx.items():
                    if sku not in candidates:
                        v["score"] = 60 - delta  # 偏离越大分越低
                        v["kw"] = dkw
                        candidates[sku] = v

    if category and not kw:
        rows = (await db.scalars(
            select(Product).where(Product.category == category, Product.status == 1),
        )).all()
        std_map = await _standard_for_products(db, rows) if rows else {}
        for p in rows:
            std = std_map.get(p.id, _STANDARD_GB)
            if target_std is not None and std != target_std:
                continue
            if p.sku not in candidates:
                candidates[p.sku] = {
                    **_product_brief(p, int(round(float(p.price or 0) * 100)), std),
                    "score": 40, "kw": None,
                }

    if not candidates and text_hint:
        like = f"%{text_hint[:6]}%"
        rows = (await db.scalars(
            select(Product).where(Product.name.ilike(like), Product.status == 1).limit(10),
        )).all()
        std_map = await _standard_for_products(db, rows) if rows else {}
        for p in rows:
            std = std_map.get(p.id, _STANDARD_GB)
            if target_std is not None and std != target_std:
                continue
            candidates[p.sku] = {
                **_product_brief(p, int(round(float(p.price or 0) * 100)), std),
                "score": 20, "kw": None,
            }

    result = sorted(candidates.values(), key=lambda x: -x["score"])[:5]
    for r in result:
        r["price_display"] = f"¥{r['price_cents'] / 100:,.0f}"
        r["kw_display"] = f"{r['kw']}kW" if r.get("kw") else ""
    return result

async def match_products_with_recommend(items: list[str | dict], standard: str | None = _STANDARD_GB) -> tuple[list[dict], list[dict]]:
    """批量匹配 + 推荐：返回 (matched_list, recommend_list)。

    关键行为：
    - **唯一精确匹配**（kw+category 命中恰好 1 款产品）→ matched，直接可用
    - **多精确匹配**（kw+category 命中 ≥2 款）→ 移到 recommend 让用户选
    - **完全未匹配**（没有 SKU / 没有 kw）→ recommend 从 category 或文本关键词兜底找
    """
    matched: list[dict] = []
    recs: list[dict] = []
    async with AsyncSessionLocal() as db:
        for item in items:
            text = str(item.get("sku") or item.get("name") or item) if isinstance(item, dict) else str(item)
            qty = int(item.get("qty") or 1) if isinstance(item, dict) else 1
            cat_hint = item.get("category_hint") if isinstance(item, dict) else None

            parsed = _extract_kw(text)
            if cat_hint and not parsed.get("category"):
                parsed["category"] = cat_hint

            exact_matches: list[dict] = []
 # 策略 1: SKU 精确匹配 → 如果 SKU 命中直接用（不存在多 SKU 冲突）
            if parsed["sku"]:
                catalog = await _load_catalog_by_skus(db, [parsed["sku"]], standard=None)
                if parsed["sku"] in catalog:
                    p = catalog[parsed["sku"]]
                    exact_matches = [{**p, "qty": qty, "match_method": "sku_exact"}]

 # 策略 2: 功率 + category 组合
            if not exact_matches and parsed["kw"]:
                power_catalog = await _load_catalog_by_power(db, parsed["kw"], parsed["category"], standard=standard)
                if power_catalog:
 # 精确 category 匹配优先
                    if parsed["category"]:
                        exact_cat = [v for v in power_catalog.values() if v["category"] == parsed["category"]]
                    else:
                        exact_cat = list(power_catalog.values())
                    exact_matches = [
                        {**v, "qty": qty, "match_method": "power_category"}
                        for v in exact_cat
                    ]

            if len(exact_matches) >= 1:
 # sku_exact → 用户显式给了 SKU 型号 → 放进 matched，route_slots 会直接 complete
                sku_exact = [m for m in exact_matches if m.get("match_method") == "sku_exact"]
                if sku_exact:
                    matched.extend(sku_exact)
                else:
 # power_category → 功率描述（"7kW 交流桩"）→ 全部当 recs，让用户确认型号
                    for m in exact_matches:
                        m["score"] = 100
                    recs.append({
                        "original": text,
                        "parsed": parsed,
                        "recommendations": exact_matches,
                    })
            else:
 # 0 精确匹配 → recommend 兜底（功率近似 ±20% / category 纯词 / 文本 like）
                rec_list = await _load_recommendations(db, parsed.get("kw"), parsed.get("category"), text, standard=standard)
                if rec_list:
                    recs.append({
                        "original": text,
                        "parsed": parsed,
                        "recommendations": rec_list,
                    })
 # 完全没找到也不报错，graph.py quote 分支会合并 recs 一起 emit artifact
    return matched, recs

async def match_products(items: list[str | dict], standard: str | None = _STANDARD_GB) -> tuple[list[dict], list[str]]:
    """批量匹配，返回 (成功匹配列表, 未匹配原文列表)."""
    matched: list[dict] = []
    unmatched: list[str] = []
    for item in items:
        text = str(item.get("sku") or item.get("name") or item) if isinstance(item, dict) else str(item)
        result = await match_product(item, standard=standard)
        if result:
            matched.append(result)
        else:
            unmatched.append(text)
    return matched, unmatched
