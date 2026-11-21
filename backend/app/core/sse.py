"""SSE 流式输出工具：事件格式化 + 心跳保活。

方案 5.2：每 15s 发送注释行 `: ping` 防代理断连；消息带 id 支持断线续推。
"""
from __future__ import annotations

import json
import time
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
    """为生成器叠加心跳：空闲超过 interval 秒发送 `: ping`。"""
    last = time.monotonic()
    async for chunk in gen:
        now = time.monotonic()
        while now - last >= interval:
            yield PING
            last += interval
        yield chunk
        last = time.monotonic()
    # 结束前再补一个心跳周期
    yield PING
