"""SSE 流式输出工具：事件格式化 + 心跳保活。

方案 5.2：每 15s 发送注释行 `: ping` 防代理断连；消息带 id 支持断线续推。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Optional


def format_sse(data: Any, event: Optional[str] = None, msg_id: Optional[str] = None) -> str:
    """构造一条 SSE 消息文本。"""
    lines = []
    if msg_id is not None:
        lines.append(f"id: {msg_id}")
    if event is not None:
        lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, ensure_ascii=False)}")
    return "\n".join(lines) + "\n\n"


PING = ": ping\n\n"


async def with_heartbeat(gen: AsyncIterator[str], interval: float = 15.0) -> AsyncIterator[str]:
    """在内部生成器等待期间也定时发送心跳，防止慢节点被误判为挂起。"""
    iterator = gen.__aiter__()
    pending = asyncio.create_task(iterator.__anext__())
    try:
        while True:
            try:
                chunk = await asyncio.wait_for(asyncio.shield(pending), timeout=interval)
            except TimeoutError:
                yield PING
                continue
            except StopAsyncIteration:
                break

            yield chunk
            pending = asyncio.create_task(iterator.__anext__())
        yield PING
    finally:
        if not pending.done():
            pending.cancel()
        try:
            await pending
        except (asyncio.CancelledError, StopAsyncIteration):
            pass
