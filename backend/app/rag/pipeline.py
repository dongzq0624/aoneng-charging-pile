"""端到端检索编排：查询改写 → 向量召回 → BM25 召回 → RRF 融合 → Rerank → 聚父块（方案 7.1）。

骨架在 Milvus/ES 不可用时返回 mock 召回片段，保证 Agent 链路可跑通。
"""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)

# 骨架 mock 召回片段（覆盖产品/安装/故障场景）
_MOCK_CHUNKS = [
    {
        "id": "c1",
        "parent_id": "p1",
        "doc": "充电桩安装指南.pdf",
        "section": "3.2 电表容量要求",
        "page": 12,
        "content": "安装 7kW 交流充电桩要求入户电表容量不低于 7kW，建议 10kW 及以上以预留余量。",
        "score": 0.82,
    },
    {
        "id": "c2",
        "parent_id": "p2",
        "doc": "充电桩安装指南.pdf",
        "section": "3.3 接地与保护",
        "page": 14,
        "content": "充电桩必须可靠接地，接地电阻不大于 4Ω，并配备漏电保护装置。",
        "score": 0.71,
    },
    {
        "id": "c3",
        "parent_id": "p3",
        "doc": "故障码手册.pdf",
        "section": "2.1 常见故障码 E01",
        "page": 5,
        "content": "故障码 E01 表示急停按钮被按下或急停回路断开，请检查急停按钮是否复位。",
        "score": 0.66,
    },
    {
        "id": "c4",
        "parent_id": "p4",
        "doc": "产品规格书-V2.pdf",
        "section": "技术参数",
        "page": 5,
        "content": "AEV-7K 型交流充电桩额定功率 7kW，输入电压 220V，最大电流 32A。",
        "score": 0.58,
    },
]


async def retrieve(query: str, top_k: int = 5) -> list[dict]:
    """检索入口。生产环境调用 query_rewrite → vector + bm25 → fusion → reranker。"""
    # 尝试真实检索管线；任一环节失败则降级为 mock
    try:
        from app.rag.query_rewrite import rewrite
        from app.rag.retrievers.bm25 import bm25_search
        from app.rag.retrievers.vector import vector_search
        from app.rag.fusion import rrf_fuse
        from app.rag.reranker import rerank

        queries = await rewrite(query)
        vec = await vector_search(queries[0], top_k=20)
        kw = await bm25_search(queries[0], top_k=20)
        fused = rrf_fuse(vec, kw)
        reranked = await rerank(query, fused, top_k=top_k)
        if reranked:
            return reranked
    except Exception as e:  # noqa: BLE001
        logger.debug("真实检索不可用，降级 mock: {}", e)

    # mock：按关键词简单打分
    q = (query or "").lower()
    scored = []
    for c in _MOCK_CHUNKS:
        text = (c["content"] + c["section"] + c["doc"]).lower()
        overlap = sum(1 for ch in q if ch and ch in text)
        score = min(0.95, 0.3 + overlap * 0.06)
        scored.append({**c, "score": round(score, 4)})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
