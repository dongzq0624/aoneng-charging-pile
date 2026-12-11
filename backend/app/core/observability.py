"""应用级可观测性初始化（OpenTelemetry / Prometheus / Sentry 等）。

当前版本暂未接入外部 APM，init_observability 是空操作桩，
保留函数签名供后续接入时扩展。
"""
from __future__ import annotations


def init_observability() -> None:
    """启动时调用：初始化可观测性链路。

    当前无外部 APM 接入，占位实现，未来可在此挂载：
      - OpenTelemetry tracer provider
      - Prometheus metrics registry
      - Sentry error tracking
    """
    return None
