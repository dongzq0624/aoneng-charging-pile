"""RAG 配置持久化服务（M9 2026-12-15）。

启动时从 DB 读 sys_rag_config 覆盖 Pydantic settings；
API 保存时先 upsert 到 DB 再 setattr settings，双写保证重启不丢。

降级：DB 不可用时静默跳过（进程内 setattr 照常即时生效，下次启动再尝试加载）。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.models.db.system_config import SystemConfig

logger = get_logger(__name__)

RAG_CONFIG_GROUP = "rag"


# 与 api/v1/system.py 里 RAG_CONFIG_FIELDS 保持一致的 settings attr 列表
# （这里用元组避免循环 import settings 不认识 RAG_CONFIG_FIELDS）
RAG_CONFIG_ATTRS: tuple[str, ...] = (
    "DEEPSEEK_CHAT_MODEL",
    "PARENT_CHUNK_TOKENS",
    "CHILD_CHUNK_TOKENS",
    "CHILD_CHUNK_OVERLAP",
    "EMBEDDING_BATCH_SIZE",
    "RERANK_TOP_K",
    "RAG_RELEVANCE_THRESHOLD",
    "RAG_MIN_QUERY_TERM_COVERAGE",
    "CONTEXT_MAX_CHARS",
    "HISTORY_MAX_TURNS",
    "LLM_TEMPERATURE",
    "LLM_MAX_TOKENS",
)


async def load_rag_config_from_db(db: AsyncSession) -> bool:
    """启动时调用：从 DB 读 sys_rag_config 覆盖 settings。返回 True=成功覆盖了至少一项。"""
    try:
        row = await db.scalar(
            select(SystemConfig).where(SystemConfig.group == RAG_CONFIG_GROUP)
        )
        if not row or not isinstance(row.payload, dict) or not row.payload:
            logger.info("[RagConfig] DB 无持久化配置，使用 .env 默认值")
            return False
        applied = 0
        for attr, val in row.payload.items():
            if attr in RAG_CONFIG_ATTRS and hasattr(settings, attr):
                try:
                    setattr(settings, attr, val)
                    applied += 1
                except Exception:
                    pass
        logger.info("[RagConfig] 启动加载完成，覆盖 {} 项", applied)
        return applied > 0
    except Exception as exc:  # noqa: BLE001
        logger.warning("[RagConfig] 启动加载失败（降级为 .env 默认）error_type={}", type(exc).__name__)
        return False


async def save_rag_config_to_db(db: AsyncSession, payload: dict) -> None:
    """保存 RAG 配置到 DB（upsert）。只存 RAG_CONFIG_ATTRS 白名单里的 attr。"""
    # 只保留白名单 attr
    filtered = {
        k: v for k, v in payload.items()
        if k in RAG_CONFIG_ATTRS
    }
    if not filtered:
        return

    row = await db.scalar(
        select(SystemConfig).where(SystemConfig.group == RAG_CONFIG_GROUP)
    )
    if row:
        row.payload = filtered
        row.description = f"updated {len(filtered)} fields"
    else:
        row = SystemConfig(
            group=RAG_CONFIG_GROUP,
            payload=filtered,
            description=f"initial save {len(filtered)} fields",
        )
        db.add(row)
    await db.commit()
    logger.info("[RagConfig] DB 已保存 {} 项", len(filtered))


async def get_rag_config_payload(db: AsyncSession) -> dict | None:
    """读当前 DB 里存的 RAG 配置 payload（供前端展示持久化状态）。"""
    try:
        row = await db.scalar(
            select(SystemConfig).where(SystemConfig.group == RAG_CONFIG_GROUP)
        )
        if row and isinstance(row.payload, dict):
            return row.payload
    except Exception:  # noqa: BLE001
        pass
    return None
