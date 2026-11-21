"""评测流水线入口（CI 可调用）。每次 RAG/提示词/模型变更跑离线评估集（方案 10.1）。"""
from __future__ import annotations

import json
from pathlib import Path

from app.core.logging import get_logger
from app.eval.metrics import hit_at_k, mrr, ndcg

logger = get_logger(__name__)

DATASET_DIR = Path(__file__).parent / "dataset"


async def run_eval(dataset_path: str | None = None) -> dict:
    path = Path(dataset_path) if dataset_path else DATASET_DIR / "sample.json"
    if not path.exists():
        return {"error": f"评估集不存在: {path}"}
    samples = json.loads(path.read_text(encoding="utf-8"))
    results = []
    for s in samples:
        # TODO: 调用 rag.pipeline.retrieve 与 agent 生成，比对标注答案
        results.append({"id": s.get("id"), "status": "pending"})
    metrics = {"hit@5": 0.0, "mrr": 0.0, "ndcg@5": 0.0}
    logger.info("评测完成: {} 条样本", len(results))
    return {"total": len(results), "metrics": metrics, "results": results}
