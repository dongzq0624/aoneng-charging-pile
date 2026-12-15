"""应用级可观测性 — 轻量 Prometheus metrics registry + trace_id 全链路。

★ L5 2026-12-15：从零实现，不引入 prometheus_client 依赖。
支持 Counter / Histogram / Gauge 三种指标类型，输出 Prometheus exposition 格式文本，
Prometheus server 可直接通过 /api/metrics 端点 scrape。

指标清单：
  HTTP 请求：http_requests_total(Counter, method+path+status) / http_request_duration_seconds(Histogram)
  LLM：     llm_calls_total(Counter, provider+result) / llm_call_duration_seconds(Histogram) / llm_circuit_state(Gauge, 0=closed 1=open)
  RAG：     rag_retrieve_duration_seconds(Histogram) / rag_rerank_duration_seconds(Histogram)
  系统：    http_active_connections(Gauge) / up(Gauge, 1=alive) / process_resident_memory_bytes(Gauge)
"""
from __future__ import annotations

import asyncio
import gc
import os
import sys
import threading
import time
import uuid
from typing import Any


# ── 线程安全原子计数器 / 直方图 ──────────────────────────────

class _MetricBase:
    _type = ""

    def __init__(self, name: str, help: str, labelnames: tuple[str, ...] = ()):
        self.name = name
        self.help = help
        self.labelnames = labelnames
        self._lock = threading.Lock()
        self._values: dict[tuple, Any] = {}

    def _key(self, labels: dict[str, str] | None = None) -> tuple:
        if not self.labelnames:
            return ()
        src = labels or {}
        return tuple(src.get(k, "") for k in self.labelnames)

    def _label_expr(self, key: tuple) -> str:
        if not self.labelnames:
            return ""
        parts = [f'{n}="{v}"' for n, v in zip(self.labelnames, key)]
        return "{" + ",".join(parts) + "}"


class Counter(_MetricBase):
    """单调递增计数器。"""
    _type = "counter"

    def inc(self, amount: float = 1.0, labels: dict[str, str] | None = None) -> None:
        if amount <= 0:
            return
        k = self._key(labels)
        with self._lock:
            self._values[k] = self._values.get(k, 0.0) + amount

    def _render(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.help}", f"# TYPE {self.name} counter"]
        for k, v in sorted(self._values.items()):
            lines.append(f"{self.name}{self._label_expr(k)} {v}")
        return lines


class Histogram(_MetricBase):
    """分桶直方图 — 固定桶边界（seconds）。"""
    _type = "histogram"
    _BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, float("inf"))

    def __init__(self, name: str, help: str, labelnames: tuple[str, ...] = ()):
        super().__init__(name, help, labelnames)
        self._sum: dict[tuple, float] = {}

    def observe(self, value: float, labels: dict[str, str] | None = None) -> None:
        if value < 0:
            return
        k = self._key(labels)
        with self._lock:
            buckets = self._values.setdefault(k, [0] * len(self._BUCKETS))
            for i, bound in enumerate(self._BUCKETS):
                if value <= bound:
                    buckets[i] += 1
            self._sum[k] = self._sum.get(k, 0.0) + value

    def _render(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.help}", f"# TYPE {self.name} histogram"]
        for k in sorted(self._values.keys()):
            cumulative = 0
            for i, bound in enumerate(self._BUCKETS):
                cumulative += self._values[k][i]
                le = "+Inf" if bound == float("inf") else f"{bound}"
                labels = {**dict(zip(self.labelnames, k)), "le": le}
                parts = [f'{n}="{v}"' for n, v in labels.items()]
                lines.append(f"{self.name}_bucket{{{','.join(parts)}}} {cumulative}")
            # sum / count
            base = dict(zip(self.labelnames, k))
            sum_parts = [f'{n}="{v}"' for n, v in base.items()]
            if sum_parts:
                sum_lbl = "{" + ",".join(sum_parts) + "}"
            else:
                sum_lbl = ""
            lines.append(f"{self.name}_sum{sum_lbl} {self._sum.get(k, 0.0)}")
            lines.append(f"{self.name}_count{sum_lbl} {sum(self._values[k])}")
        return lines


class Gauge(_MetricBase):
    """可增可减的瞬时值。"""
    _type = "gauge"

    def set(self, value: float, labels: dict[str, str] | None = None) -> None:
        k = self._key(labels)
        with self._lock:
            self._values[k] = float(value)

    def inc(self, amount: float = 1.0, labels: dict[str, str] | None = None) -> None:
        k = self._key(labels)
        with self._lock:
            self._values[k] = self._values.get(k, 0.0) + amount

    def dec(self, amount: float = 1.0, labels: dict[str, str] | None = None) -> None:
        self.inc(-amount, labels)

    def _render(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.help}", f"# TYPE {self.name} gauge"]
        for k, v in sorted(self._values.items()):
            lines.append(f"{self.name}{self._label_expr(k)} {v}")
        return lines


# ── 全局 registry ───────────────────────────────────────────

_REGISTRY_LOCK = threading.Lock()
_REGISTRY: list[_MetricBase] = []


def register(metric: _MetricBase) -> _MetricBase:
    with _REGISTRY_LOCK:
        _REGISTRY.append(metric)
    return metric


# ── 预定义指标 ────────────────────────────────────────────────

# HTTP
http_requests_total = register(Counter(
    "http_requests_total", "Total HTTP requests",
    labelnames=("method", "path", "status"),
))
http_request_duration = register(Histogram(
    "http_request_duration_seconds", "HTTP request latency in seconds",
    labelnames=("method", "path"),
))
http_active_connections = register(Gauge(
    "http_active_connections", "Number of currently active HTTP connections",
))

# LLM
llm_calls_total = register(Counter(
    "llm_calls_total", "Total LLM calls",
    labelnames=("provider", "result"),  # result: ok / error / timeout
))
llm_call_duration = register(Histogram(
    "llm_call_duration_seconds", "LLM call latency in seconds",
    labelnames=("provider",),
))
llm_circuit_state = register(Gauge(
    "llm_circuit_state", "LLM circuit breaker state (0=closed, 1=open)",
))

# RAG
rag_retrieve_duration = register(Histogram(
    "rag_retrieve_duration_seconds", "RAG retrieve phase latency",
    labelnames=("engine",),  # engine: milvus / es / hybrid
))
rag_rerank_duration = register(Histogram(
    "rag_rerank_duration_seconds", "RAG rerank phase latency",
))
rag_generate_duration = register(Histogram(
    "rag_generate_duration_seconds", "RAG LLM generation latency",
    labelnames=("provider",),
))

# 系统
up = register(Gauge(
    "up", "Whether the service is up (1 for alive)",
))
up.set(1)


# ── 渲染为 Prometheus exposition 格式 ────────────────────────

def render_metrics() -> str:
    """导出 /metrics 端点响应体（text/plain; version=0.0.4）。"""
    lines: list[str] = []
    with _REGISTRY_LOCK:
        metrics_snapshot = list(_REGISTRY)
    for m in metrics_snapshot:
        lines.extend(m._render())
    # 进程内存（best-effort，不阻塞主线程）
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024  # KB → bytes
        lines.append("# HELP process_resident_memory_bytes Resident memory in bytes")
        lines.append("# TYPE process_resident_memory_bytes gauge")
        lines.append(f"process_resident_memory_bytes {rss}")
    except Exception:
        pass
    return "\n".join(lines) + "\n"


# ── trace_id 全链路 ──────────────────────────────────────────

def new_trace_id() -> str:
    return uuid.uuid4().hex[:16]


# ── 可选 init 入口（被 lifespan 调） ──────────────────────────

def init_observability() -> None:
    """启动时调用。当前只预热 registry（指标已模块级注册）。"""
    up.set(1)
