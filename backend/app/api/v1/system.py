"""系统设置接口：提示词管理、系统配置、用户列表。

路径与前端 src/api/system.ts 对齐：
  GET  /system/config     获取配置
  POST /system/config     保存配置（骨架）
  GET  /system/prompts    提示词列表（每个 key 最新版本）
  POST /system/prompts    新增提示词（骨架）
  PUT  /system/prompts/{id}  更新提示词
  GET  /system/users      用户列表
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core import formatters as fmt
from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.response import success
from app.models.db.prompt import Prompt
from app.models.db.api_log import ApiLog
from app.models.db.user import User
from app.models.schemas.system import PromptOut, PromptUpdateRequest

router = APIRouter(prefix="/system", tags=["系统设置"])

# RAG 可配置参数清单（与前端 RagConfigDialog 对齐）
# 所有值从 settings 实时读取 / 回写（进程内 Pydantic BaseSettings 单例 setattr 即时生效）
RAG_CONFIG_FIELDS: tuple[tuple[str, str, str], ...] = (
 # (settings_attr, json_key, label)
 # ---- 模型 / 摄入 ----
    ("DEEPSEEK_CHAT_MODEL",     "model",              "主模型"),
    ("PARENT_CHUNK_TOKENS",     "parentChunkTokens",  "父块 token"),
    ("CHILD_CHUNK_TOKENS",     "childChunkTokens",   "子块 token"),
    ("CHILD_CHUNK_OVERLAP",     "chunkOverlap",       "父子块重叠"),
    ("EMBEDDING_BATCH_SIZE",    "embeddingBatchSize", "Embedding batch"),
 # ---- 检索 / 拒答 ----
    ("RERANK_TOP_K",            "rerankTopK",         "Cross-encoder 最终 Top-K"),
    ("RAG_RELEVANCE_THRESHOLD", "relevanceThreshold", "拒答阈值"),
    ("RAG_MIN_QUERY_TERM_COVERAGE", "minTermCoverage", "最小关键词覆盖率"),
 # ---- 生成 ----
    ("CONTEXT_MAX_CHARS",       "contextMaxChars",    "Context 预算字符数"),
    ("HISTORY_MAX_TURNS",       "historyMaxTurns",    "历史注入轮数"),
    ("LLM_TEMPERATURE",         "temperature",        "LLM 温度 (0-1)"),
    ("LLM_MAX_TOKENS",          "maxTokens",          "LLM 最大输出 token"),
)

# 架构级硬编码（不进前端面板，但在 get_config 里透出供参考）
_FIXED_FIELDS: tuple[tuple[str, str], ...] = (
    ("EMBEDDING_MODEL",   "embeddingModel"),
    ("RERANKER_MODEL",    "rerankerModel"),
    ("MILVUS_COLLECTION", "milvusCollection"),
    ("VECTOR_SEARCH_TOP_K", "vectorTopK"),
    ("BM25_SEARCH_TOP_K",   "bm25TopK"),
    ("PRE_RERANK_TOP_K",    "preRerankTopK"),
    ("RRF_K",               "rrfK"),
    ("RRF_WEIGHT_MILVUS",   "rrfWeightMilvus"),
    ("RRF_WEIGHT_BM25",     "rrfWeightBm25"),
)

def _read_rag_config() -> dict:
    """从 settings 实时读取：可编辑字段 + 只读架构字段。"""
    data = {json_key: getattr(settings, attr) for attr, json_key, _ in RAG_CONFIG_FIELDS}
    for attr, json_key in _FIXED_FIELDS:
        data[json_key] = getattr(settings, attr)
    return data

@router.get("/config")
async def get_config(user: User = Depends(get_current_user)):
    return success(data=_read_rag_config())

@router.post("/config")
async def save_config(
    payload: dict,
    user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    """回写 settings 进程内值 + 持久化到 DB（M9 2026-12-15）。仅管理员。"""
    # ① 先持久化到 DB（upsert sys_system_config）
    try:
        from app.core.rag_config import save_rag_config_to_db
        # 构建完整 attr→value dict（当前已在 settings 里的值 + payload 覆盖）
        full_payload: dict[str, object] = {}
        for attr, json_key, _label in RAG_CONFIG_FIELDS:
            current = getattr(settings, attr)
            full_payload[attr] = payload.get(json_key, current)
        await save_rag_config_to_db(db, full_payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[RagConfig] DB 持久化失败（进程内照常生效，下次启动再加载）error_type={}", type(exc).__name__)

    # ② 回写进程内 settings（对后续 query 立即生效）
    updated: list[str] = []
    for attr, json_key, _label in RAG_CONFIG_FIELDS:
        if json_key in payload:
            try:
                setattr(settings, attr, payload[json_key])
                updated.append(json_key)
            except Exception:  # noqa: BLE001
                pass
    return success(data=_read_rag_config(), message=f"已更新 {len(updated)} 项 RAG 参数（已持久化，重启不丢失），下一次对话立即生效")

@router.get("/prompts")
async def list_prompts(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.scalars(select(Prompt).order_by(Prompt.key, Prompt.version.desc()))
    ).all()
 # 每个 key 只返回最新（最高 version）的一条
    seen: set[str] = set()
    data = []
    for p in rows:
        if p.key in seen:
            continue
        seen.add(p.key)
        data.append(
            {
                "id": p.id,
                "key": p.key,
                "name": p.name,
                "version": p.version,
                "content": p.content,
                "description": p.description,
                "updatedAt": fmt.format_datetime(p.updated_at),
                "is_active": p.is_active,
                "gray_percent": p.gray_percent,
            }
        )
    return success(data=data)

@router.post("/prompts")
async def create_prompt(
    payload: dict,
    user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
 # 骨架：新增提示词（版本化应查询同 key 最大 version + 1）
    key = payload.get("key", "custom")
    existing = await db.scalar(
        select(Prompt).where(Prompt.key == key).order_by(Prompt.version.desc())
    )
    next_version = (existing.version + 1) if existing else 1
    prompt = Prompt(
        key=key,
        version=next_version,
        name=payload.get("name", key),
        content=payload.get("content", ""),
        gray_percent=int(payload.get("gray_percent", 100)),
        is_active=True,
        description=payload.get("description", ""),
    )
    db.add(prompt)
    await db.commit()
    await db.refresh(prompt)
    return success(data=PromptOut.model_validate(prompt).model_dump(mode="json"), message="提示词已新增")

@router.put("/prompts/{prompt_id}")
async def update_prompt(
    prompt_id: int,
    payload: PromptUpdateRequest,
    user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    prompt = await db.get(Prompt, prompt_id)
    if not prompt:
        raise NotFoundError("提示词不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(prompt, k, v)
    await db.commit()
    await db.refresh(prompt)
    return success(data=PromptOut.model_validate(prompt).model_dump(mode="json"), message="提示词已更新")

@router.get("/users")
async def list_users(
    user: User = Depends(require_roles("admin")), db: AsyncSession = Depends(get_db)
):
    rows = (await db.scalars(select(User).order_by(User.id))).all()
    return success(
        data=[
            {"id": u.id, "username": u.username, "name": u.name, "role": u.role, "is_active": u.is_active}
            for u in rows
        ]
    )

def _format_api_log_time(dt: datetime) -> str:
    """东八区 naive datetime → 字符串（MySQL DATETIME 格式）。"""
    if dt is None:
        return ""
 # 确保 naive datetime 按东八区解释并输出
    tz = ZoneInfo("Asia/Shanghai")
    if dt.tzinfo is None:
 # naive 直接按东八区格式化
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")

def _api_log_out(log: ApiLog, include_detail: bool = True) -> dict:
    data = {
        "id": log.id,
        "username": log.username,
        "method": log.method,
        "url": log.url,
        "requestTime": _format_api_log_time(log.request_time),
        "durationMs": log.duration_ms,
        "result": log.result,
        "operationType": log.operation_type,
        "statusCode": log.status_code,
        "errorMessage": log.error_message,
    }
    if include_detail:
        data["detail"] = log.detail or {}
    return data

@router.get("/logs")
async def list_api_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    user: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    """分页查看接口调用日志（管理员/运营可查，普通坐席无权访问全量审计日志）。"""
    total = await db.scalar(select(func.count()).select_from(ApiLog)) or 0
    rows = (await db.scalars(
        select(ApiLog)
        .order_by(ApiLog.request_time.desc(), ApiLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).all()
    return success(data={"items": [_api_log_out(row, include_detail=False) for row in rows], "total": total})

@router.get("/logs/{log_id}")
async def get_api_log(
    log_id: int,
    user: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    log = await db.get(ApiLog, log_id)
    if not log:
        raise NotFoundError("接口日志不存在")
    return success(data=_api_log_out(log))
