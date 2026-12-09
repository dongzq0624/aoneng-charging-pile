"""查询改写：LLM 生成同义改写 + Redis 缓存 + 硬编码别名降级。

策略：
- 缓存命中 → 直接返回 variants
- 缓存未命中 → 调 LLM 生成 2-3 个改写（含子问题分解）
- LLM 失败 → 降级到硬编码别名扩展
- 始终保证 variants 包含原 query 作为兜底

改写设计目标：
- 同义改写：覆盖充电桩专属术语别名（380V/三相电/GMT充电口等）
- 子问题分解：把复合问法拆成 2-3 个独立检索子查询，提升召回
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Optional

from app.core.logging import get_logger

logger = get_logger(__name__)

CACHE_KEY_PREFIX = "rag:query_rewrite:"
CACHE_TTL_SECONDS = 24 * 60 * 60  # 24h，改写结果稳定

# --------------------------------------------------------------------------- #
# 硬编码别名（LLM 不可用时降级）
# --------------------------------------------------------------------------- #

_ALIAS_GROUPS = (
    ("上班时间", "工作时间", "作息时间", "上下班时间"),
    ("停车费用", "停车费", "停车收费", "停车收费标准"),
    ("入职", "新员工", "新人入职", "员工入职"),
    ("充电桩", "充电设备", "充电机"),
    ("充电口", "插口", "接口", "充电枪"),
    ("三相电", "380V", "三相电标准", "工业用电"),
    ("单相电", "220V", "家庭用电", "民用电压"),
)

async def _alias_expansions(query: str) -> list[str]:
    """Deterministic alias expansion without LLM."""
    original = (query or "").strip()
    if not original:
        return []
    variants = [original]
    for group in _ALIAS_GROUPS:
        matched = next(
            (phrase for phrase in sorted(group, key=len, reverse=True) if phrase in original),
            None,
        )
        if not matched:
            continue
        for alias in group:
            if alias == matched or alias in original:
                continue
            candidate = original.replace(matched, alias, 1)
            if candidate not in variants:
                variants.append(candidate)
            if len(variants) >= 3:
                return variants
    return variants

# --------------------------------------------------------------------------- #
# 缓存读写
# --------------------------------------------------------------------------- #

def _cache_key(query: str) -> str:
    raw = (query or "").strip().lower().encode("utf-8")
    digest = hashlib.sha1(raw).hexdigest()[:12]
    return f"{CACHE_KEY_PREFIX}{digest}"

async def _cache_get(query: str) -> Optional[list[str]]:
    try:
        from app.core.redis import get_redis

        client = get_redis()
        raw = await client.get(_cache_key(query))
        if raw:
            data = json.loads(raw)
            if isinstance(data, list) and data:
                return data
    except Exception as e:  # noqa: BLE001
        logger.debug("查询改写缓存读取失败: {}", e)
    return None

async def _cache_set(query: str, variants: list[str]) -> None:
    try:
        from app.core.redis import get_redis

        client = get_redis()
        await client.setex(
            _cache_key(query),
            CACHE_TTL_SECONDS,
            json.dumps(variants, ensure_ascii=False),
        )
    except Exception as e:  # noqa: BLE001
        logger.debug("查询改写缓存写入失败: {}", e)

# --------------------------------------------------------------------------- #
# LLM 改写
# --------------------------------------------------------------------------- #

_REWRITE_SYSTEM_PROMPT = (
    "你是充电桩智能客服的查询改写助手。"
    "用户的原始问题可能过于简略、使用口语化表达、或者包含充电桩行业的专有缩写。"
    "请基于原始问题，生成 2-3 个改写后的检索查询，每个单独一行，不要编号，不要解释。"
    "改写时可以：\n"
    "- 把口语化表达换成专业术语（如'安规要求'→'国家安全规范 GB/T 标准'）\n"
    "- 把复合提问拆成独立子问题（如'充电桩价格和安装条件'→拆为两条）\n"
    "- 补充充电桩行业常用的关键词（如'380V'、'三相电'、'GB/T'、'充电枪'）\n"
    "但不要添加原始问题中完全没有提到的概念。"
)

async def _llm_rewrite(query: str) -> list[str]:
    """调用 DeepSeek 生成 2-3 个改写，失败抛异常由上层降级。"""
    from app.llm.langchain_llm import langchain_chat_with_fallback

    messages = [
        {"role": "system", "content": _REWRITE_SYSTEM_PROMPT},
        {"role": "user", "content": f"原始问题：{query}\n改写查询："},
    ]
    result = await langchain_chat_with_fallback(messages, max_tokens=256)
    variants: list[str] = []
    for line in (result or "").splitlines():
        v = line.strip().strip(".-*·【】[]()（）#").strip()
        if v and v != query and v not in variants and len(v) <= 120:
            variants.append(v)
    return variants[:3]

# --------------------------------------------------------------------------- #
# 统一入口
# --------------------------------------------------------------------------- #

async def rewrite(query: str) -> list[str]:
    """Return original + up to 2 LLM-rewritten variants (cache + alias fallback)."""
    original = (query or "").strip()
    if not original:
        return []

 # 1) 缓存命中
    cached = await _cache_get(original)
    if cached:
        if original not in cached:
            cached = [original] + cached
        return cached[:3]

    started_at = time.perf_counter()
    variants = [original]

 # 2) LLM 改写
    llm_ok = False
    try:
        rewritten = await _llm_rewrite(original)
        for r in rewritten:
            if r and r != original and r not in variants:
                variants.append(r)
                if len(variants) >= 3:
                    break
        llm_ok = len(variants) > 1
    except Exception as e:  # noqa: BLE001
        logger.warning("LLM 查询改写失败，降级到别名扩展: {}", e)

 # 3) LLM 无结果时，硬编码别名兜底
    if not llm_ok:
        aliases = await _alias_expansions(original)
        for a in aliases:
            if a and a != original and a not in variants:
                variants.append(a)
                if len(variants) >= 3:
                    break

    variants = variants[:3]

 # 4) 仅当有非原 query 的改写时才缓存（避免缓存单条原 query）
    if len(variants) > 1:
        await _cache_set(original, variants)

    logger.info(
        "查询改写完成 elapsed_ms={} original={} variants_count={}",
        round((time.perf_counter() - started_at) * 1000, 2),
        original[:40],
        len(variants),
    )
    return variants
