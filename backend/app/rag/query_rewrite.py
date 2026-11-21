"""查询改写：Multi-Query / HyDE（方案 7.5）。"""
from __future__ import annotations


async def rewrite(query: str) -> list[str]:
    """将用户问题改写为多个同义查询。骨架直接返回原 query。"""
    # TODO: 调用 deepseek-chat 生成 3~5 个改写查询 / HyDE 假设答案
    return [query]
