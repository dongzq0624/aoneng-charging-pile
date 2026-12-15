"""FastAPI 入口：路由挂载、中间件、SSE、生命周期。

启动：uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from sqlalchemy import text

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.observability import (
    init_observability, render_metrics, new_trace_id,
    http_requests_total, http_request_duration, http_active_connections,
)
from app.core.rate_limit import RateLimitMiddleware
from app.core.response import success
from app.core.api_logging import ApiLogMiddleware
from app.core.security_headers import SecurityHeadersMiddleware

logger = get_logger(__name__)

# 就绪探针各依赖的探测超时（秒），避免探针被僵死连接拖挂
_PROBE_TIMEOUT = 2.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动初始化 / 关闭释放。"""
    setup_logging()
    logger.info("=" * 60)
    logger.info("启动 {} (env={})", settings.APP_NAME, settings.APP_ENV)
    init_observability()

    # ★ M3-2 2026-12-15：在 lifespan（运行中事件循环）里预初始化 LangGraph checkpoint saver。
    # 此前 graph.py 内部用 loop.run_until_complete(aiosqlite.connect()) 在运行中事件循环下抛
    # RuntimeError 并静默回退 InMemorySaver，导致 checkpoint 实际不生效。
    # 现在用 asyncio await 直接连，AsyncSqliteSaver 真正持久化到 SQLite 文件。
    checkpoint_conn = None
    checkpoint_saver = None
    try:
        import aiosqlite
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        _db_path = "./aoneng_agent_checkpoint.db"
        checkpoint_conn = await aiosqlite.connect(_db_path)
        await checkpoint_conn.execute("PRAGMA journal_mode=WAL;")
        await checkpoint_conn.execute("PRAGMA synchronous=NORMAL;")
        checkpoint_saver = AsyncSqliteSaver(checkpoint_conn)
        logger.info("LangGraph checkpoint 初始化成功 (AsyncSqliteSaver WAL)")
    except Exception as exc:  # noqa: BLE001
        logger.warning("LangGraph checkpoint 初始化失败，回退内存 saver error_type={}", type(exc).__name__)
        checkpoint_conn = None
        checkpoint_saver = None

    # ★ M3-3 2026-12-15：编译 graph 存 app.state，消除模块级单例，支持多副本
    from app.agent.graph import build_compiled_graph
    app.state.compiled_graph = build_compiled_graph(checkpointer=checkpoint_saver)
    app.state.checkpoint_conn = checkpoint_conn

    # 建表 + 种子数据（骨架开箱即用；生产用 Alembic 迁移）
    from app.core.database import init_db

    database_ready = False
    try:
        await init_db()
        database_ready = True
    except Exception as e:  # noqa: BLE001
        logger.error("数据库初始化失败: {}", e)

    # ★ M9 2026-12-15：启动时从 DB 加载持久化 RAG 配置覆盖 settings
    # （必须在 _warmup_rag 之前，让 RAG 预热用正确的模型/BatchSize 等）
    if database_ready:
        try:
            from app.core.rag_config import load_rag_config_from_db
            from app.core.database import AsyncSessionLocal
            async with AsyncSessionLocal() as _rag_db:
                await load_rag_config_from_db(_rag_db)
        except Exception as e:  # noqa: BLE001
            logger.warning("[RagConfig] 启动加载失败（降级为 .env 默认）error_type={}", type(e).__name__)

    logger.info("应用就绪，监听 {}:{}", settings.APP_HOST, settings.APP_PORT)
    logger.info("=" * 60)

    # ★ 关键修复 2026-12-15：embed warmup 必须阻塞完成
    # _get_model() 首次加载 bge-m3 约 68s。如果 fire-and-forget，首个请求碰到
    # embed → 等模型加载 → retriever timeout 15s 先到 → 空 chunks → 拒答。
    # 这里同步等待 embed 模型就绪；reranker warmup 继续后台（不阻塞主链路）。
    try:
        from app.llm.embedding import _get_model
        logger.info("等待 Embedding 模型加载（首次约 60s，后续秒级）...")
        await asyncio.wait_for(asyncio.to_thread(_get_model), timeout=120.0)
        logger.info("Embedding 模型已就绪")
    except Exception as e:  # noqa: BLE001
        logger.warning("Embedding 预热失败（不阻塞启动，首个请求会重试）: {}", e)

    # Milvus collection 确保就绪（同步，毫秒级）
    try:
        from app.core import milvus as _mv
        _mv.ensure_collection()
    except Exception as e:  # noqa: BLE001
        logger.debug("Milvus 预热失败: {}", e)

    # reranker warmup 继续后台（不阻塞，超时降级是正常策略）
    async def _bg_reranker_warmup():
        try:
            from app.rag.reranker import warmup
            await warmup()
        except Exception as e:  # noqa: BLE001
            logger.debug("Reranker 预热失败: {}", e)

    warmup_task = asyncio.create_task(_bg_reranker_warmup())
    worker_stop = asyncio.Event()
    worker_task = None
    health_task = None
    if database_ready:
        from app.tasks.knowledge import run_knowledge_worker

        worker_task = asyncio.create_task(run_knowledge_worker(worker_stop))
        # RAG 健康巡检后台循环（N2：此前 loop() 无调用方，定时巡检实际不运行）
        from app.rag.health import loop as rag_health_loop

        health_task = asyncio.create_task(rag_health_loop())
    try:
        yield
    finally:
        if worker_task:
            worker_stop.set()
            await worker_task
        if health_task:
            health_task.cancel()
            await asyncio.gather(health_task, return_exceptions=True)
        if not warmup_task.done():
            warmup_task.cancel()
            await asyncio.gather(warmup_task, return_exceptions=True)
        # ★ M3-2: 关闭 checkpoint aiosqlite connection
        _ckpt_conn = getattr(app.state, "checkpoint_conn", None)
        if _ckpt_conn is not None:
            try:
                await _ckpt_conn.close()
                logger.info("LangGraph checkpoint connection 已关闭")
            except Exception as exc:  # noqa: BLE001
                logger.warning("关闭 checkpoint connection 失败 error_type={}", type(exc).__name__)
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


# ── 指标中间件（trace_id + HTTP metrics）────────────────────────
# ★ L5 2026-12-15：纯 ASGI3 middleware，兼容 SSE streaming（不缓冲 response body）。
# 每个请求：注入 trace_id header / 记录请求数 / 直方图延迟 / 活跃连接计数。
# 注意：不用 BaseHTTPMiddleware —— 它会在 streaming response 上缓冲整个 body。
import re as _re
import time as _time
from starlette.types import ASGIApp, Scope, Receive, Send


class ObservabilityMiddleware:
    """ASGI3 middleware —— 零拷贝，对 streaming/SSE 完全透明。"""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # 只对 http 请求打点（跳过 websocket / lifespan）
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 跳过 metrics 自身，避免 scrape 循环污染指标
        path = scope.get("path", "/")
        if path in ("/metrics", "/api/metrics"):
            await self.app(scope, receive, send)
            return

        # trace_id：X-Trace-ID header 透传 / 自动生成
        headers_dict = dict(scope.get("headers", []))
        trace_id = headers_dict.get(b"x-trace-id", b"").decode() or new_trace_id()
        # 存到 scope state（FastAPI 下游可通过 request.state.trace_id 访问）
        scope.setdefault("state", {})
        scope["state"]["trace_id"] = trace_id

        t0 = _time.perf_counter()
        http_active_connections.inc()
        method = scope.get("method", "UNKNOWN")

        # 包装 send —— 拦截响应 start 事件（拿 status_code / 注入 X-Trace-ID header）
        response_started = False
        status_code = 0

        async def send_wrapper(message: dict) -> None:
            nonlocal response_started, status_code
            if message["type"] == "http.response.start" and not response_started:
                response_started = True
                status_code = message.get("status", 0)
                # 注入 X-Trace-ID header
                headers = list(message.get("headers", []))
                headers.append((b"x-trace-id", trace_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            dt = _time.perf_counter() - t0
            path_norm = _re.sub(r"/\d+", "/{id}", path)
            http_requests_total.inc(labels={"method": method, "path": path_norm, "status": "500"})
            http_request_duration.observe(dt, labels={"method": method, "path": path_norm})
            http_active_connections.dec()
            raise

        # app 正常返回后（或 response 已 complete 后）做计数
        if response_started:
            dt = _time.perf_counter() - t0
            path_norm = _re.sub(r"/\d+", "/{id}", path)
            http_requests_total.inc(labels={"method": method, "path": path_norm, "status": str(status_code)})
            http_request_duration.observe(dt, labels={"method": method, "path": path_norm})
        http_active_connections.dec()


# 全局默认 orjson 响应（经验教训：在 app 层统一设置，避免各处手动构造）
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    debug=settings.DEBUG,
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
)

# 中间件洋葱模型：后 add 的在最外层。
# 顺序（外→内）：Observability(trace+metrics) → CORS → 安全响应头(N3) → 限流(N1) → API 日志 → 路由
# Observability 置最外层，覆盖所有请求包括 CORS 预检、限流拒绝、健康检查
app.add_middleware(ObservabilityMiddleware)
app.add_middleware(ApiLogMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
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
    """兼容保留的静态健康检查（等价 liveness）。"""
    return success(data={"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV})


@app.get("/livez", tags=["系统"])
async def livez():
    """存活探针：进程能响应即存活，不检查任何外部依赖（K8s livenessProbe）。"""
    return ORJSONResponse(status_code=200, content={"status": "alive"})


async def _probe_mysql() -> dict:
    from app.core.database import engine

    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"ok": True}


async def _probe_redis() -> dict:
    from app.core.redis import get_redis

    pong = await get_redis().ping()
    return {"ok": bool(pong)}


async def _probe_es() -> dict:
    from app.core.es import get_client

    es = get_client()
    if es is None:
        return {"ok": False, "error": "elasticsearch client not initialized"}
    info = await es.info()
    return {"ok": True, "version": info.get("version", {}).get("number", "unknown")}


def _probe_milvus() -> dict:
    from app.core.milvus import get_client

    client = get_client()
    stats = client.describe_collection(settings.MILVUS_COLLECTION)
    return {"ok": True, "row_count": int(stats.get("row_count", 0))}


@app.get("/readyz", tags=["系统"])
async def readyz():
    """就绪探针（K8s readinessProbe，N2）。

    - MySQL 为硬依赖：探测失败返回 503，实例摘除流量
    - Redis / ES / Milvus 为可降级依赖：单项失败标记 degraded 但仍返回 200
    - 每项探测带 _PROBE_TIMEOUT 超时，避免探针被僵死连接拖挂
    """
    checks: dict[str, dict] = {}

    async def _run(name: str, probe, hard: bool = False) -> bool:
        try:
            checks[name] = await asyncio.wait_for(probe(), timeout=_PROBE_TIMEOUT)
            return True
        except Exception as exc:  # noqa: BLE001
            checks[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            logger.warning("就绪探针 {} 失败: {}", name, exc)
            return not hard

    mysql_ok = await _run("mysql", _probe_mysql, hard=True)
    await _run("redis", _probe_redis)
    await _run("elasticsearch", _probe_es)
    try:
        checks["milvus"] = await asyncio.wait_for(
            asyncio.to_thread(_probe_milvus), timeout=_PROBE_TIMEOUT
        )
    except Exception as exc:  # noqa: BLE001
        checks["milvus"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        logger.warning("就绪探针 milvus 失败: {}", exc)

    soft_ok = all(item.get("ok") for item in checks.values())
    if not mysql_ok:
        status_code, status = 503, "unavailable"
    elif not soft_ok:
        status_code, status = 200, "degraded"
    else:
        status_code, status = 200, "ok"
    return ORJSONResponse(
        status_code=status_code,
        content={"status": status, "checks": checks},
    )


@app.get("/", tags=["系统"])
async def root():
    return success(
        data={
            "app": settings.APP_NAME,
            "docs": "/docs",
            "api": "/api",
            "health": "/health",
            "livez": "/livez",
            "readyz": "/readyz",
            "metrics": "/metrics",
        }
    )


@app.get("/metrics", tags=["系统"])
async def metrics():
    """L5 2026-12-15：Prometheus metrics exposition endpoint。

    Prometheus server 直接 scrape 这个端点（纯文本 /text/plain; version=0.0.4）。
    包含 HTTP 请求计数+延迟、LLM 调用计数+延迟+熔断器状态、RAG 各阶段延迟、活跃连接数、进程内存等。
    """
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(
        render_metrics(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
