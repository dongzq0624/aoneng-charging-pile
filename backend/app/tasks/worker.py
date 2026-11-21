"""异步任务 Worker 入口（Celery / arq，方案 5.3）。

骨架不强制依赖 Celery；安装后可通过 `celery -A app.tasks.worker worker` 启动。
"""
from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    from celery import Celery  # type: ignore

    celery_app = Celery("aoneng", broker=settings.RABBITMQ_URL, backend=settings.REDIS_URL)
    celery_app.conf.task_serializer = "json"
    _HAS_CELERY = True
except Exception:  # pragma: no cover
    celery_app = None
    _HAS_CELERY = False


def task(fn):
    """装饰器：有 Celery 注册为任务，否则退化为普通函数（直接可调用）。"""
    if _HAS_CELERY and celery_app is not None:
        return celery_app.task(fn)
    return fn
