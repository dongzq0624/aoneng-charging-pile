"""QueryPlanner：结构化检索计划生成（方案 A）。

替代 query_rewrite 的自由改写 —— 先规则提取 hard_tokens，再轻量 LLM 做 query_type 分类，
生成面向 BM25 的 rewrite，确保精确信号不丢失。

失败时全规则降级（query_type 用 hard_tokens 数量推断）。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from app.core.logging import get_logger

logger = get_logger(__name__)

# --------------------------------------------------------------------------- #
# 数据结构
# --------------------------------------------------------------------------- #

@dataclass
class QueryPlan:
    """结构化检索计划 —— pipeline.py 的唯一检索输入。"""

    query_type: str                  # "precision" | "coverage" | "hybrid"
    hard_tokens: list[str] = field(default_factory=list)   # 精确 token（型号/硬数字/标准号）
    rewrite: str = ""                # 面向 BM25 的 rewrite（保留全部 hard_tokens）
    vector_weight: float = 0.6       # RRF 向量路权重（BM25 = 1 - vector_weight）
    is_rule_fallback: bool = False   # True = 全规则降级（LLM 不可用或失败）

    def to_dict(self) -> dict:
        return {
            "query_type": self.query_type,
            "hard_tokens": self.hard_tokens,
            "rewrite": self.rewrite,
            "vector_weight": self.vector_weight,
            "is_rule_fallback": self.is_rule_fallback,
        }

# --------------------------------------------------------------------------- #
# Rule 层：hard_tokens 提取 + query_type 规则推断
# --------------------------------------------------------------------------- #

# 充电桩场景硬数字正则（与 generate.py _extract_hard_facts 一致）
_HARD_TOKEN_PATTERNS = [
    re.compile(r"[A-Z]{2,}\d{1,}[A-Z0-9-]*"),                             # ANDCE1-240-LC / ANDCE2-360-DC
    re.compile(r"\d+(?:\.\d+)?\s*(?:kW|kWh|kW[·.]h|KWH)", re.IGNORECASE),  # 240kW / 60kWh
    re.compile(r"GB\s*/?\s*T?\s*\d+(?:\.\d+)?\s*(?:-20\d{2})?"),          # GB/T 27930
    re.compile(r"\d{3,}\s*[Vv]"),                                           # 380V / 220V
    re.compile(
        r"(?:¥|￥)\s*\d+(?:[.,]\d+)?\s*(?:万|k|K)?(?:元)?(?:\s*/\s*台|\s*/\s*桩)?",
        re.IGNORECASE,
    ),  # ¥12 万 / ¥8000/台
]

def _extract_hard_tokens(query: str) -> list[str]:
    """规则提取精确 token（型号/硬数字/标准号）。去重、去空串、≤ 50 字符。"""
    tokens: list[str] = []
    for pat in _HARD_TOKEN_PATTERNS:
        for m in pat.finditer(query or ""):
            t = m.group(0).strip()
            if t and len(t) <= 50 and t not in tokens:
                tokens.append(t)
    return tokens

def _infer_query_type_by_rules(query: str, hard_tokens: list[str]) -> str:
    """规则推断 query_type（LLM 不可用时的降级）。

    heuristic：
    - hard_tokens ≥ 2 → precision（有多个精确信号，大概率是参数/型号查询）
    - hard_tokens = 1 且 query 含"参数/规格/技术/价格/报价/安装" → precision
    - query 含"选型/对比/推荐/适合/哪种" → coverage
    - 其他 → hybrid
    """
    q = query or ""
    if len(hard_tokens) >= 2:
        return "precision"
    _PRECISION_HINTS = ("参数", "规格", "技术", "价格", "报价", "安装", "型号", "SKU", "尺寸", "重量")
    _COVERAGE_HINTS = ("选型", "对比", "推荐", "适合", "哪种", "选哪个", "有什么", "怎么选")
    if len(hard_tokens) == 1 and any(h in q for h in _PRECISION_HINTS):
        return "precision"
    if any(h in q for h in _COVERAGE_HINTS):
        return "coverage"
    if hard_tokens:
        return "hybrid"
    return "coverage"  # 无 hard_tokens → 开放式选型

def _rule_rewrite(query: str, hard_tokens: list[str]) -> str:
    """规则 rewrite：原 query + hard_tokens 补全（确保 BM25 MUST clause 命中）。"""
    q = (query or "").strip()
    if not hard_tokens:
        return q
    # 如果原 query 已包含 hard_tokens（的核心部分），不重复加
    extras = [t for t in hard_tokens if t not in q]
    if extras:
        # 追加到 query 尾部，用空格分隔
        return f"{q} {' '.join(extras)}"
    return q

# --------------------------------------------------------------------------- #
# LLM 层：query_type 分类 + rewrite 优化（可选，失败降级到全规则）
# --------------------------------------------------------------------------- #

_QUERY_PLANNER_PROMPT = """你是充电桩知识库的检索规划器。分析用户 query，输出 JSON 格式的检索计划。

JSON 输出格式（严格遵守，不要输出其他内容）：
{{
  "query_type": "precision" | "coverage" | "hybrid",
  "rewrite": "面向 BM25 的优化检索查询（保留原始 query 的全部精确 token，补充充电桩专业术语）"
}}

query_type 判断规则：
- precision: query 含精确型号/SKU/数字硬信息（如 ANDCE1-240-LC、120kW、GB/T 27930）
- coverage: 开放式选型/对比/推荐（如"帮我选直流桩"、"哪种好"）
- hybrid: 两者混合（如"ANDCE1-240-LC 和 360kW 桩对比"）

rewrite 规则：
- 保留原始 query 中的全部精确 token（型号、数字、标准号），不要简化
- 可以补充充电桩行业通用术语（如"超充桩"→"直流桩 快充桩"）
- 不要添加原始 query 中完全没有的概念
"""

async def _llm_plan(query: str, hard_tokens: list[str]) -> Optional[dict]:
    """轻量 LLM 生成 QueryPlan 的 query_type + rewrite。失败返回 None。"""
    from app.core.config import settings

    if not settings.QUERY_PLANNER_ENABLED:
        return None

    try:
        from app.llm.langchain_llm import langchain_chat_with_fallback

        # 把规则提取的 hard_tokens 作为上下文告诉 LLM
        context_hint = ""
        if hard_tokens:
            context_hint = f"\n已知精确 token（规则提取）：{', '.join(hard_tokens)}"

        messages = [
            {"role": "system", "content": _QUERY_PLANNER_PROMPT},
            {"role": "user", "content": f"原始 query：{query}{context_hint}\nJSON 输出："},
        ]
        raw = await langchain_chat_with_fallback(
            messages,
            max_tokens=256,
            temperature=settings.QUERY_PLANNER_TEMPERATURE,
        )
        # 尝试 JSON parse（先剥掉 ```json``` wrapper）
        text = (raw or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        data = json.loads(text)
        qt = str(data.get("query_type", "") or "").strip()
        rw = str(data.get("rewrite", "") or "").strip()
        if qt not in ("precision", "coverage", "hybrid"):
            return None
        if not rw:
            return None
        return {"query_type": qt, "rewrite": rw}
    except Exception as e:  # noqa: BLE001
        logger.warning("QueryPlanner LLM 失败，降级规则: {}", e)
        return None

# --------------------------------------------------------------------------- #
# 缓存（可选，24h —— 同一 query 的检索计划一天内稳定）
# --------------------------------------------------------------------------- #

async def _cache_get(query: str) -> Optional[QueryPlan]:
    try:
        from app.core.redis import get_redis
        client = get_redis()
        key = f"rag:query_plan:{hashlib.sha1((query or '').lower().encode()).hexdigest()[:12]}"
        raw = await client.get(key)
        if raw:
            data = json.loads(raw)
            return QueryPlan(**data)
    except Exception as e:  # noqa: BLE001
        logger.debug("QueryPlanner 缓存读取跳过: {}", e)
    return None

async def _cache_set(query: str, plan: QueryPlan) -> None:
    if plan.is_rule_fallback:
        return  # 规则结果不缓存（便宜且每次一致）
    try:
        from app.core.redis import get_redis
        client = get_redis()
        key = f"rag:query_plan:{hashlib.sha1((query or '').lower().encode()).hexdigest()[:12]}"
        await client.setex(key, 24 * 3600, json.dumps(plan.to_dict(), ensure_ascii=False))
    except Exception as e:  # noqa: BLE001
        logger.debug("QueryPlanner 缓存写入跳过: {}", e)

# --------------------------------------------------------------------------- #
# 统一入口
# --------------------------------------------------------------------------- #

async def plan_query(query: str, fast_mode: bool = False) -> QueryPlan:
    """主入口：返回 QueryPlan。fast_mode=True 时跳过 LLM 调用，全规则。"""
    from app.core.config import settings

    original = (query or "").strip()
    if not original:
        return QueryPlan(query_type="coverage", rewrite="", is_rule_fallback=True)

    # 缓存命中
    if not fast_mode:
        cached = await _cache_get(original)
        if cached:
            return cached

    started_at = time.perf_counter()

    # Step 1: 规则提取 hard_tokens（必须做，所有后续决策的基础）
    hard_tokens = _extract_hard_tokens(original)

    if fast_mode or not settings.QUERY_PLANNER_ENABLED:
        # fast_mode / 开关关闭 → 全规则
        qt = _infer_query_type_by_rules(original, hard_tokens)
        rewrite = _rule_rewrite(original, hard_tokens)
        plan = QueryPlan(
            query_type=qt,
            hard_tokens=hard_tokens,
            rewrite=rewrite or original,
            vector_weight=(
                settings.RRF_WEIGHT_VECTOR_PRECISION if qt == "precision"
                else settings.RRF_WEIGHT_VECTOR_COVERAGE
            ),
            is_rule_fallback=True,
        )
        return plan

    # Step 2: 轻量 LLM 规划
    llm_result = await _llm_plan(original, hard_tokens)

    if llm_result:
        qt = llm_result["query_type"]
        rewrite = llm_result["rewrite"]
        # 安全校验：LLM rewrite 不应丢失 hard_tokens（检查核心子串）
        for ht in hard_tokens:
            # 型号 ANDCE1-240-LC → 检查 ANDCE1 是否还在 rewrite 里
            core = re.match(r"([A-Z]+\d+)", ht)
            if core and core.group(1) not in rewrite and ht not in rewrite:
                logger.warning(
                    "QueryPlanner LLM rewrite 丢失 hard_token={} core={}，追加回去",
                    ht, core.group(1),
                )
                rewrite = f"{rewrite} {ht}"
        plan = QueryPlan(
            query_type=qt,
            hard_tokens=hard_tokens,
            rewrite=rewrite or original,
            vector_weight=(
                settings.RRF_WEIGHT_VECTOR_PRECISION if qt == "precision"
                else settings.RRF_WEIGHT_VECTOR_COVERAGE
            ),
            is_rule_fallback=False,
        )
    else:
        # LLM 失败 → 全规则降级
        qt = _infer_query_type_by_rules(original, hard_tokens)
        rewrite = _rule_rewrite(original, hard_tokens)
        plan = QueryPlan(
            query_type=qt,
            hard_tokens=hard_tokens,
            rewrite=rewrite or original,
            vector_weight=(
                settings.RRF_WEIGHT_VECTOR_PRECISION if qt == "precision"
                else settings.RRF_WEIGHT_VECTOR_COVERAGE
            ),
            is_rule_fallback=True,
        )

    # 缓存（非规则降级结果）
    await _cache_set(original, plan)

    logger.info(
        "QueryPlanner 完成 elapsed_ms={} query_type={} hard_tokens={} rule_fallback={}",
        round((time.perf_counter() - started_at) * 1000, 2),
        plan.query_type,
        hard_tokens[:3],
        plan.is_rule_fallback,
    )
    return plan
