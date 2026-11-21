"""FastAPI 入口：路由挂载、中间件、SSE、生命周期。

启动：uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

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

    try:
        await init_db()
    except Exception as e:  # noqa: BLE001
        logger.error("数据库初始化失败: {}", e)
    logger.info("应用就绪，监听 {}:{}", settings.APP_HOST, settings.APP_PORT)
    logger.info("=" * 60)
    yield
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
