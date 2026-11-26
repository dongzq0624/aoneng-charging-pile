"""提示词版本管理 / 灰度 / 回滚 / A/B（方案 8.2）。

v2 升级（2026-11-25）：
- Redis 本地内存缓存（进程内 dict，TTL 60s，替代每次查 DB）
- Redis Pub/Sub 热更新通知：DB 写 prompt 后 publish → 所有进程收到 → 立即清缓存
- get_prompt() 同步接口（generate.py 从 pipeline 调用是同步的，不想每个 prompt_get 多一个 db session）
- 保留 DB 二次校验（DB 空时回退 BUILTIN_PROMPTS）
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from sqlalchemy import select

from app.core.config import settings
from app.core.logging import get_logger
from app.llm.prompts.default import BUILTIN_PROMPTS
from app.models.db.prompt import Prompt

logger = get_logger(__name__)

# ---------- 进程内缓存 ----------
_cache: dict[str, tuple[str, float]] = {}  # key → (content, expire_at)
_CACHE_TTL = 60.0  # 秒
_lock = threading.Lock()

# ---------- Pub/Sub 通知 ----------
_PUBSUB_CHANNEL = "aoneng:prompt:changed"
_pubsub_subscribed = False


def _now() -> float:
    return time.monotonic()


def _cache_get(key: str) -> str | None:
    with _lock:
        entry = _cache.get(key)
        if entry and entry[1] > _now():
            return entry[0]
        return None


def _cache_set(key: str, content: str, ttl: float = _CACHE_TTL) -> None:
    with _lock:
        _cache[key] = (content, _now() + ttl)


def _cache_invalidate(key: str | None = None) -> None:
    """清缓存。key=None 时全部清（收到 Pub/Sub 通知时）。"""
    with _lock:
        if key is None:
            _cache.clear()
        else:
            _cache.pop(key, None)


async def _subscribe_pubsub() -> None:
    """后台订阅 Redis Pub/Sub 通知。DB 写 prompt → publish → 清本地缓存。"""
    global pubsub_subscribed
    if pubsub_subscribed:
        return
    pubsub_subscribed = True
    try:
        from app.core.redis import get_redis

        r = get_redis()
        pubsub = r.pubsub()
        await pubsub.subscribe(_PUBSUB_CHANNEL)
        logger.info("PromptManager 已订阅 Redis Pub/Sub channel={}", _PUBSUB_CHANNEL)
        async for msg in pubsub.listen():
            if msg["type"] == "message":
                try:
                    data = json.loads(msg.get("data") or "{}")
                    key = data.get("key")
                    _cache_invalidate(key)
                    logger.info("PromptManager 收到变更通知 key={}", key or "<all>")
                except Exception:  # noqa: BLE001
                    _cache_invalidate()
    except Exception as exc:  # noqa: BLE001
        logger.debug("PromptManager Pub/Sub 订阅失败（降级为轮询）error={}", exc)
        pubsub_subscribed = False


async def notify_prompt_changed(key: str | None = None) -> None:
    """DB 写 prompt 后调用：publish 通知所有进程清缓存。"""
    _cache_invalidate(key)  # 自己也清
    try:
        from app.core.redis import get_redis

        r = get_redis()
        await r.publish(_PUBSUB_CHANNEL, json.dumps({"key": key}))
    except Exception as exc:  # noqa: BLE001
        logger.debug("PromptManager publish 失败 error={}", exc)


async def get_prompt(key: str, db: Any | None = None) -> str:
    """获取当前生效提示词：Redis 缓存 → DB 激活版本 → 内置兜底。

    db 可选：传了就用 AsyncSession 查 DB；不传则直接查内置兜底。
    generate.py 调时会传 db（从 pipeline.retrieve 的 session）。
    """
    # 1. 进程内缓存
    cached = _cache_get(key)
    if cached is not None:
        return cached

    # 2. DB 激活版本
    content: str | None = None
    if db is not None:
        try:
            from sqlalchemy import select

            row = await db.scalar(
                select(Prompt)
                .where(Prompt.key == key, Prompt.is_active.is_(True))
                .order_by(Prompt.version.desc())
            )
            if row and row.content:
                content = row.content
        except Exception as exc:  # noqa: BLE001
            logger.debug("PromptManager 查 DB 失败 key={}: {}", key, type(exc).__name__)

    # 3. 内置兜底
    if not content:
        content = BUILTIN_PROMPTS.get(key, "")

    _cache_set(key, content)
    return content


async def list_prompts(db: Any) -> list[dict[str, Any]]:
    """列出所有模板 key 的当前激活版本。"""
    from sqlalchemy import select

    rows = (await db.scalars(select(Prompt).order_by(Prompt.key, Prompt.version.desc()))).all()
    # 按 key 取最新
    seen: dict[str, Prompt] = {}
    for r in rows:
        if r.key not in seen:
            seen[r.key] = r
    result = []
    for key in sorted(set(list(BUILTIN_PROMPTS.keys()) + list(seen.keys()))):
        active = seen.get(key)
        result.append({
            "key": key,
            "name": active.name if active else key,
            "version": active.version if active else 0,
            "is_active": active.is_active if active else False,
            "description": active.description if active else "",
            "source": "db" if active and active.is_active else "builtin",
            "preview": (active.content if active and active.is_active else BUILTIN_PROMPTS.get(key, ""))[:200],
        })
    return result


async def save_prompt(
    db: Any,
    key: str,
    content: str,
    name: str | None = None,
    description: str | None = None,
    activate: bool = True,
) -> Prompt:
    """保存新版本 + 可选设为激活 + 发布变更通知。"""
    from app.models.db.prompt import Prompt

    # 计算新版本号
    existing = (await db.scalars(
        select(Prompt).where(Prompt.key == key).order_by(Prompt.version.desc())
    )).first()
    new_version = (existing.version + 1) if existing else 1

    # 新版本
    row = Prompt(
        key=key,
        version=new_version,
        name=name or existing.name if existing else key,
        content=content,
        gray_percent=100 if activate else 0,
        is_active=activate,
        description=description or (existing.description if existing else ""),
        variables=["context", "query"],
    )
    db.add(row)

    # 激活旧版本下线（避免多版本同时激活）
    if activate:
        await db.execute(
            Prompt.__table__.update()  # type: ignore[attr-defined]
            .where(Prompt.key == key, Prompt.is_active.is_(True), Prompt.id != row.id)
            .values(is_active=False)
        )

    await db.commit()
    await db.refresh(row)

    # 通知所有进程清缓存
    await notify_prompt_changed(key)
    logger.info("PromptManager 保存新版本 key={} version={} activate={}", key, new_version, activate)
    return row


async def seed_builtin_prompts(db: Any) -> None:
    """启动时把 BUILTIN_PROMPTS 写入 DB（is_active=False，作为可回滚基线）。"""
    from sqlalchemy import select

    existing_keys = set(
        (await db.scalars(select(Prompt.key).distinct())).all()
    )
    for key, content in BUILTIN_PROMPTS.items():
        if key not in existing_keys:
            db.add(Prompt(
                key=key,
                version=1,
                name=key,
                content=content,
                gray_percent=100,
                is_active=True,  # 首次启动设为激活
                description="内置默认模板",
                variables=["context", "query"],
            ))
            existing_keys.add(key)
    await db.commit()
