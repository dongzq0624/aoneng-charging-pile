"""FastAPI 入口：路由挂载、中间件、SSE、生命周期。

启动：uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.observability import init_observability
from app.core.response import success
from app.core.api_logging import ApiLogMiddleware

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动初始化 / 关闭释放。"""
    setup_logging()
    logger.info("=" * 60)
    logger.info("启动 {} (env={})", settings.APP_NAME, settings.APP_ENV)
    init_observability()
    # 建表 + 种子数据（骨架开箱即用；生产用 Alembic 迁移）
    from app.core.database import init_db

    database_ready = False
    try:
        await init_db()
        database_ready = True
    except Exception as e:  # noqa: BLE001
        logger.error("数据库初始化失败: {}", e)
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
            from app.llm.embedding import _get_model

            await asyncio.to_thread(_get_model)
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
    try:
        yield
    finally:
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
            await asyncio.to_thread(close_milvus_client)
        except Exception as exc:  # noqa: BLE001
            logger.warning("关闭 Milvus 客户端失败 error_type={}", type(exc).__name__)
        await engine.dispose()
        logger.info("应用关闭")


# 全局默认 orjson 响应（经验教训：在 app 层统一设置，避免各处手动构造）
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    debug=settings.DEBUG,
    default_response_class=ORJSONResponse,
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

# 统一异常处理
register_exception_handlers(app)

# 业务路由（前端 baseURL=/api，故挂载到 /api）
app.include_router(api_router, prefix="/api")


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
