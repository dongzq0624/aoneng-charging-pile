"""FastAPI 入口：路由挂载、中间件、SSE、生命周期。

启动：uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import orjson
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.response import success
from app.core.api_logging import ApiLogMiddleware
from app.core.rate_limit import RateLimitMiddleware

logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动初始化 / 关闭释放。"""
    setup_logging()
    logger.info("=" * 60)
    logger.info("启动 {} (env={})", settings.APP_NAME, settings.APP_ENV)
 # 建表 + 种子数据（骨架开箱即用；生产用 Alembic 迁移）
    from app.core.database import init_db

    database_ready = False
    try:
        await init_db()
        database_ready = True
 # Prompt 模板种子：把 BUILTIN_PROMPTS 写入 DB（is_active=True）
        try:
            from app.core.database import AsyncSessionLocal
            from app.llm.prompt_manager import seed_builtin_prompts
            async with AsyncSessionLocal() as _db:
                await seed_builtin_prompts(_db)
            logger.info("PromptManager 内置模板已种子化到 DB")
        except Exception as _exc:  # noqa: BLE001
            logger.debug("PromptManager 种子化失败（非致命）: {}", _exc)
 # PromptManager Pub/Sub 订阅（热更新通知）
        try:
            from app.llm.prompt_manager import _subscribe_pubsub
            await _subscribe_pubsub()
        except Exception as _exc:  # noqa: BLE001
            logger.debug("PromptManager Pub/Sub 订阅失败（降级为内存缓存）: {}", _exc)
 # RBAC 种子化：sys_role / sys_menu / sys_department + 迁移旧 User.role
        try:
            from app.core.rbac_seed import seed_rbac
            async with AsyncSessionLocal() as _db:
                await seed_rbac(_db)
            logger.info("RBAC 权限体系已种子化")
        except Exception as _exc:  # noqa: BLE001
            logger.debug("RBAC 种子化失败（非致命）: {}", _exc)
    except Exception as e:  # noqa: BLE001
            logger.error("数据库初始化失败: {}", e)

 # LangGraph AsyncSqliteSaver checkpoint 初始化（必须在 async context 里创建 aiosqlite.Connection）
    try:
        import aiosqlite
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        _db_path = "./aoneng_agent_checkpoint.db"
        _chk_conn = await aiosqlite.connect(_db_path)
 # 开启 WAL 模式：缓解多连接并发写锁冲突（SQLite 默认 journal=DELETE 是单写者锁）
        await _chk_conn.execute("PRAGMA journal_mode=WAL;")
        await _chk_conn.execute("PRAGMA synchronous=NORMAL;")
        _checkpointer = AsyncSqliteSaver(_chk_conn)
 # 挂到 app.state 上
        app.state.checkpointer = _checkpointer
 # 预编译 LangGraph 单例（传入 checkpointer）
        from app.agent.graph import get_compiled_graph
        _compiled = get_compiled_graph(checkpointer=_checkpointer)
        app.state.agent_graph = _compiled
        logger.info("LangGraph AsyncSqliteSaver checkpoint 就绪 (path={}, WAL mode) ", _db_path)
        logger.info("LangGraph 预编译完成 nodes={}", list(_compiled.nodes))
    except Exception as e:  # noqa: BLE001
        logger.warning("LangGraph AsyncSqliteSaver 初始化失败: {}，降级 InMemorySaver", e)
        app.state.checkpointer = None
        app.state.agent_graph = None

    logger.info("应用就绪，监听 {}:{}", settings.APP_HOST, settings.APP_PORT)
    logger.info("=" * 60)

 # 后台预热：异步加载 embedding 模型 + 确保 Milvus 集合就绪，不阻塞启动与请求
    async def _warmup_rag():
        try:
            from app.core import milvus as _mv

            _mv.ensure_collection()
        except Exception as e:  # noqa: BLE001
            logger.debug("Milvus 预热失败: {}", e)
        try:
            from app.llm.embedding import warmup

            await warmup()
        except Exception as e:  # noqa: BLE001
            logger.debug("Embedding 预热失败: {}", e)
        try:
            from app.rag.reranker import warmup

            await warmup()
        except Exception as e:  # noqa: BLE001
            logger.debug("Reranker 预热失败: {}", e)

    warmup_task = asyncio.create_task(_warmup_rag())
    worker_stop = asyncio.Event()
    worker_task = None
    if database_ready:
        from app.tasks.knowledge import run_knowledge_worker

        worker_task = asyncio.create_task(run_knowledge_worker(worker_stop))

 # RAG 健康检查后台循环（每小时一次，首次等 60s）
    health_task = None
    try:
        from app.rag import health as _health

        health_task = asyncio.create_task(_health.loop())
    except Exception as e:  # noqa: BLE001
        logger.debug("RAG 健康检查循环启动失败: {}", e)

    try:
        yield
    finally:
        if health_task:
            health_task.cancel()
            await asyncio.gather(health_task, return_exceptions=True)
        if worker_task:
            worker_stop.set()
            await worker_task
        if not warmup_task.done():
            warmup_task.cancel()
            await asyncio.gather(warmup_task, return_exceptions=True)
        from app.core.database import engine
        from app.core.milvus import close_client as close_milvus_client
        from app.core.redis import close_redis

        await close_redis()

        try:
            await close_milvus_client()
            logger.info("Milvus 客户端已关闭")
        except Exception as exc:  # noqa: BLE001
            logger.warning("关闭 Milvus 客户端失败 error_type={}", type(exc).__name__)
        await engine.dispose()
        logger.info("应用关闭")

# 全局默认 orjson 响应（经验教训：在 app 层统一设置，避免各处手动构造）
# 自定义序列化：naive datetime 一律视为东八区，输出带 +08:00 的 ISO 8601 格式
from datetime import date, datetime
from zoneinfo import ZoneInfo

_SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")

def _east8_default(obj):
    """ORJSON 自定义 default：naive datetime 补东八区后输出 ISO 字符串。

    OPT_PASSTHROUGH_DATETIME 让 datetime 传给 default，
    default 必须返回字符串（不能再返回 datetime，否则递归）。
    """
    if isinstance(obj, datetime):
        if obj.tzinfo is None:
            obj = obj.replace(tzinfo=_SHANGHAI_TZ)
        return obj.isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

class _East8ORJSONResponse(ORJSONResponse):
    """全局统一东八区时间的 ORJSON 响应。

    naive datetime → +08:00 ISO 格式
    aware datetime → 保持原始 tzinfo（UTC 带 +00:00，东八区带 +08:00）
    """

    def render(self, content):
        return orjson.dumps(
            content,
            default=_east8_default,
            option=orjson.OPT_NON_STR_KEYS | orjson.OPT_PASSTHROUGH_DATETIME,
        )

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    debug=settings.DEBUG,
    default_response_class=_East8ORJSONResponse,
    lifespan=lifespan,
)

# CORS：允许前端开发域
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(ApiLogMiddleware)
app.add_middleware(RateLimitMiddleware)  # SSE 速率限制（60 req/min/session）

# 统一异常处理
register_exception_handlers(app)

# 业务路由（前端 baseURL=/api，故挂载到 /api）
app.include_router(api_router, prefix="/api")

# PDF / 静态资源（Agent 生成的报价单 PDF 存 backend/storage/quotes/）
_storage_root = Path(__file__).resolve().parent.parent / "storage"
_quotes_dir = _storage_root / "quotes"
_quotes_dir.mkdir(parents=True, exist_ok=True)
app.mount("/storage", StaticFiles(directory=str(_storage_root)), name="storage")

@app.get("/health", tags=["系统"])
async def health():
    return success(data={"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV})

@app.get("/", tags=["系统"])
async def root():
    return success(
        data={
            "app": settings.APP_NAME,
            "docs": "/docs",
            "api": "/api",
            "health": "/health",
        }
    )
