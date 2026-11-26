"""RAG 检索评估入口 — 调 pipeline.retrieve 跑 Recall@K / MRR / NDCG。

手动执行：
    cd backend && uv run python -m app.eval.run_eval
    或：uv run python eval_rag.py

评估集 20 条覆盖定义/品牌/故障/安装/对比 5 类，含 SOH/DOD/PCS 历史 bad case。
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.core.logging import get_logger
from app.eval.metrics import hit_at_k, mrr, ndcg

logger = get_logger(__name__)

DATASET_DIR = Path(__file__).parent / "dataset"


async def run_eval(dataset_path: str | None = None, verbose: bool = True) -> dict:
    """执行完整评估。

    50 条 query 并行跑 hybrid retrieval + RRF 融合（fast_mode），跳过 query rewrite 和 Cross-Encoder rerank，
    因为 Recall@K 衡量"正确文档是否被召回"，rerank 只是重排序不增加召回。
    串行跑原完整链路约 150s；并行 fast_mode 约 5-10s。

    Args:
        dataset_path: 自定义评估集路径，默认 app/eval/dataset/sample.json
        verbose: 每条 query 打印详细召回情况

    Returns:
        汇总 dict：metrics（Recall@1/3/5, MRR, NDCG@5）+ per_category + per_query
    """
    from app.rag.pipeline import retrieve

    path = Path(dataset_path) if dataset_path else DATASET_DIR / "sample.json"
    if not path.exists():
        return {"error": f"评估集不存在: {path}"}

    samples = json.loads(path.read_text(encoding="utf-8"))
    logger.info("=== RAG 评估开始: {} 条样本（fast_mode 并行） ===", len(samples))

    # --- 预加载 Milvus client（避免 asyncio.gather 并发死锁）---
    # pymilvus 内部 lazy import scipy.sparse._lil，scipy 用 _ModuleLock 做模块级锁。
    # asyncio.gather 50 个协程同时第一次调 Milvus → 50 个同时触发 import → _DeadlockError。
    # 在主协程里先跑一次 retrieve（不管成功与否），把 scipy.sparse 提前 import 完。
    try:
        await retrieve(samples[0].get("query", "preload"), top_k=1, fast_mode=True)
        logger.debug("Milvus 预加载完成")
    except Exception as exc:  # noqa: BLE001
        logger.debug("Milvus 预加载失败（不影响后续）: {}", type(exc).__name__)

    # --- 并行执行所有 query ---
    async def _one(s: dict, i: int) -> dict:
        qid = s.get("id", f"q{i:03d}")
        query = s.get("query", "")
        category = s.get("category", "unknown")
        rel_doc_ids = [str(x) for x in (s.get("relevant_doc_ids") or [])]
        rel_kw = s.get("relevant_section_keywords") or []

        try:
            chunks = await retrieve(query, top_k=5, fast_mode=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[%s] retrieve 失败: %s", qid, type(exc).__name__)
            chunks = []

        retrieved_ids: list[str] = []
        docs_hit: list[str] = []
        sections_hit: list[str] = []
        for c in chunks:
            did = str(c.get("doc_id") or c.get("parent_id") or c.get("id") or "")
            retrieved_ids.append(did)
            doc_name = c.get("doc") or c.get("source") or ""
            if doc_name and doc_name not in docs_hit:
                docs_hit.append(doc_name)
            section = c.get("section") or ""
            content = (c.get("content") or "")[:300]
            matched_kw = [kw for kw in rel_kw if kw and kw in content]
            if matched_kw:
                sections_hit.extend(matched_kw)

        h1 = hit_at_k(retrieved_ids, rel_doc_ids, k=1)
        h3 = hit_at_k(retrieved_ids, rel_doc_ids, k=3)
        h5 = hit_at_k(retrieved_ids, rel_doc_ids, k=5)
        mr = mrr(retrieved_ids, rel_doc_ids)
        nd5 = ndcg(retrieved_ids, rel_doc_ids, k=5)
        kw_hit = 1.0 if sections_hit else 0.0

        row = {
            "id": qid,
            "category": category,
            "query": query[:60],
            "retrieved_count": len(chunks),
            "top1_doc": docs_hit[0] if docs_hit else "(无)",
            "top1_content": (chunks[0].get("content", "")[:120] if chunks else "(无)"),
            "hit@1": h1,
            "hit@3": h3,
            "hit@5": h5,
            "mrr": mr,
            "ndcg@5": nd5,
            "kw_hit": kw_hit,
            "relevant_doc_ids": rel_doc_ids,
            "retrieved_doc_ids": retrieved_ids[:5],
        }
        if verbose:
            status = "✅" if h3 > 0 else ("⚠️" if kw_hit > 0 else "❌")
            logger.info(
                "[%s %s] %s  H@1=%.1f H@3=%.1f H@5=%.1f MRR=%.2f kw_hit=%.1f  top1=%s",
                status, qid, category.ljust(10), h1, h3, h5, mr, kw_hit,
                (chunks[0].get("content", "")[:50] if chunks else "(空)"),
            )
        return row

    per_query = await asyncio.gather(*(_one(s, i) for i, s in enumerate(samples)))

    # ---- 构建 per_category ----
    per_category: dict[str, list[dict]] = {}
    for row in per_query:
        per_category.setdefault(row["category"], []).append(row)

    # ---- 汇总 ----
    def _avg(key: str, rows: list[dict]) -> float:
        vals = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    overall = {
        "Recall@1": _avg("hit@1", per_query),
        "Recall@3": _avg("hit@3", per_query),
        "Recall@5": _avg("hit@5", per_query),
        "MRR": _avg("mrr", per_query),
        "NDCG@5": _avg("ndcg@5", per_query),
        "关键词命中率": _avg("kw_hit", per_query),
    }

    category_metrics = {
        cat: {
            "count": len(rows),
            "Recall@1": _avg("hit@1", rows),
            "Recall@3": _avg("hit@3", rows),
            "Recall@5": _avg("hit@5", rows),
            "MRR": _avg("mrr", rows),
            "关键词命中率": _avg("kw_hit", rows),
        }
        for cat, rows in per_category.items()
    }

    logger.info("")
    logger.info("=== 总体指标 ===")
    for k, v in overall.items():
        logger.info("  %-16s %.4f", k, v)
    logger.info("")
    logger.info("=== 分类指标 ===")
    for cat, m in sorted(category_metrics.items()):
        logger.info(
            "  %-10s (n=%d)  H@1=%.2f H@3=%.2f H@5=%.2f MRR=%.2f kw=%.2f",
            cat, m["count"], m["Recall@1"], m["Recall@3"], m["Recall@5"], m["MRR"], m["关键词命中率"],
        )

    # Bad case 标记（H@3=0 且 kw_hit=0）
    bad_cases = [r for r in per_query if r["hit@3"] == 0 and r["kw_hit"] == 0]
    if bad_cases:
        logger.warning("")
        logger.warning("=== BAD CASES (%d 条) ===", len(bad_cases))
        for bc in bad_cases:
            logger.warning("  ❌ %s [%s] %s", bc["id"], bc["category"], bc["query"])

    return {
        "total": len(per_query),
        "metrics": overall,
        "by_category": category_metrics,
        "bad_cases": [{"id": r["id"], "query": r["query"], "category": r["category"]} for r in bad_cases],
        "per_query": per_query,
    }


def main() -> None:
    """CLI 入口：python -m app.eval.run_eval"""
    result = asyncio.run(run_eval(verbose=True))
    print("\n=== JSON 摘要 ===")
    summary = {k: v for k, v in result.items() if k != "per_query"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
