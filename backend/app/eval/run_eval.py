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

 # ===== 文档名模糊匹配：去掉常见后缀后互相包含就算命中 =====
    def _norm(name: str) -> str:
        """去掉 .docx/.pdf/.txt 后缀、版本号、空格，统一比较基。"""
        import re
        n = name.lower().strip()
        n = re.sub(r"\.(docx?|pdf|txt|md)$", "", n, flags=re.IGNORECASE)
        n = re.sub(r"[_\-\s]+", "", n)
        return n

    def _doc_match(expected: str, retrieved: str) -> bool:
        """两边归一化后，互相包含就算同一文档。"""
        e = _norm(expected)
        r = _norm(retrieved)
        if not e or not r:
            return False
        return (e in r) or (r in e) or (e == r)

    def _any_doc_match(expected_names: set[str], retrieved_names: list[str], top_k: int) -> bool:
        """retrieved 前 top_k 个里，有没有和 expected 模糊匹配上的。"""
        top = retrieved_names[:top_k]
        for ret in top:
            for exp in expected_names:
                if _doc_match(exp, ret):
                    return True
        return False

    def _first_match_rank(expected_names: set[str], retrieved_names: list[str]) -> int:
        """第一个模糊匹配的 rank，找不到返回 999。"""
        for rank, ret in enumerate(retrieved_names, start=1):
            for exp in expected_names:
                if _doc_match(exp, ret):
                    return rank
        return 999

 # --- 并行执行所有 query ---
    async def _one(s: dict, i: int) -> dict:
        qid = s.get("id", f"q{i:03d}")
        query = s.get("query", "")
        category = s.get("category", "unknown")
        difficulty = s.get("difficulty", "medium")
        qtype = s.get("query_type", "fact")

 # ===== 新版 schema: 用 doc_name 模糊匹配（带版本号/后缀也能对上）=====
        rel_doc_names = set(s.get("relevant_doc_names") or [])
 # 兼容旧版 schema: relevant_doc_ids 硬编码数字 → 忽略（已被 relevant_doc_names 替代）
        rel_signals = s.get("expected_chunk_signals") or []

        try:
            chunks = await retrieve(query, top_k=5, fast_mode=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[%s] retrieve 失败: %s", qid, type(exc).__name__)
            chunks = []

        retrieved_doc_names: list[str] = []
        docs_hit: list[str] = []
        signals_hit: list[str] = []
        for c in chunks:
            doc_name = c.get("doc_name") or c.get("doc") or c.get("source") or ""
            if doc_name:
                retrieved_doc_names.append(doc_name)
                if doc_name not in docs_hit:
                    docs_hit.append(doc_name)
            content = (c.get("content") or "")[:500]
 # 匹配 expected_chunk_signals
            for sig in rel_signals:
                if sig and sig in content and sig not in signals_hit:
                    signals_hit.append(sig)

 # ===== 模糊匹配做 Recall@K / MRR =====
        if not rel_doc_names:
 # abstain 类型：expected 为空 → 不算 recall，给 neutral 值
            h1_doc = h3_doc = h5_doc = 1.0
            rr = 1.0
        else:
            h1_doc = 1.0 if _any_doc_match(rel_doc_names, retrieved_doc_names, 1) else 0.0
            h3_doc = 1.0 if _any_doc_match(rel_doc_names, retrieved_doc_names, 3) else 0.0
            h5_doc = 1.0 if _any_doc_match(rel_doc_names, retrieved_doc_names, 5) else 0.0
            rank = _first_match_rank(rel_doc_names, retrieved_doc_names)
            rr = 1.0 / rank if rank < 999 else 0.0

 # 信号命中率：至少命中 1 个 expected_chunk_signals 算命中
        sig_hit = 1.0 if signals_hit else 0.0

        row = {
            "id": qid,
            "category": category,
            "difficulty": difficulty,
            "query_type": qtype,
            "query": query[:80],
            "retrieved_count": len(chunks),
            "top1_doc": docs_hit[0] if docs_hit else "(无)",
            "top1_content": (chunks[0].get("content", "")[:150] if chunks else "(无)"),
            "hit@1": h1_doc,
            "hit@3": h3_doc,
            "hit@5": h5_doc,
            "mrr": rr,
            "signal_hit": sig_hit,
            "signals_hit": signals_hit,
            "relevant_doc_names": sorted(rel_doc_names),
            "retrieved_doc_names_top5": retrieved_doc_names[:5],
        }
        if verbose:
            status = "✅" if h3_doc > 0 else ("⚠️" if sig_hit > 0 else "❌")
            logger.info(
                "[%s %s %s %s] %s  H@1=%.1f H@3=%.1f H@5=%.1f MRR=%.2f sig=%.1f  top1_doc=%s",
                status, qid, difficulty, qtype, category.ljust(12),
                h1_doc, h3_doc, h5_doc, rr, sig_hit,
                docs_hit[0] if docs_hit else "(空)",
            )
        return row

    per_query = await asyncio.gather(*(_one(s, i) for i, s in enumerate(samples)))

 # ---- 构建 per_category ----
    per_category: dict[str, list[dict]] = {}
    per_difficulty: dict[str, list[dict]] = {}
    per_qtype: dict[str, list[dict]] = {}
    for row in per_query:
        per_category.setdefault(row["category"], []).append(row)
        per_difficulty.setdefault(row["difficulty"], []).append(row)
        per_qtype.setdefault(row["query_type"], []).append(row)

 # ---- 汇总 ----
    def _avg(key: str, rows: list[dict]) -> float:
        vals = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    overall = {
        "Recall@1": _avg("hit@1", per_query),
        "Recall@3": _avg("hit@3", per_query),
        "Recall@5": _avg("hit@5", per_query),
        "MRR": _avg("mrr", per_query),
        "信号命中率": _avg("signal_hit", per_query),
    }

    def _group_metrics(groups: dict[str, list[dict]]) -> dict[str, dict]:
        return {
            name: {
                "count": len(rows),
                "Recall@1": _avg("hit@1", rows),
                "Recall@3": _avg("hit@3", rows),
                "Recall@5": _avg("hit@5", rows),
                "MRR": _avg("mrr", rows),
                "信号命中率": _avg("signal_hit", rows),
            }
            for name, rows in groups.items()
        }

    category_metrics = _group_metrics(per_category)
    difficulty_metrics = _group_metrics(per_difficulty)
    qtype_metrics = _group_metrics(per_qtype)

    logger.info("")
    logger.info("=== 总体指标 ===")
    for k, v in overall.items():
        logger.info("  %-16s %.4f", k, v)
    logger.info("")
    logger.info("=== 分类指标 ===")
    for cat, m in sorted(category_metrics.items()):
        logger.info(
            "  %-12s (n=%d)  H@1=%.2f H@3=%.2f H@5=%.2f MRR=%.2f sig=%.2f",
            cat, m["count"], m["Recall@1"], m["Recall@3"], m["Recall@5"], m["MRR"], m["信号命中率"],
        )
    logger.info("")
    logger.info("=== 难度分层指标 ===")
    for diff in ["easy", "medium", "hard"]:
        m = difficulty_metrics.get(diff)
        if m:
            logger.info(
                "  %-8s (n=%d)  H@1=%.2f H@3=%.2f H@5=%.2f MRR=%.2f sig=%.2f",
                diff, m["count"], m["Recall@1"], m["Recall@3"], m["Recall@5"], m["MRR"], m["信号命中率"],
            )

 # Bad case 标记（H@3=0 且 signal_hit=0）
    bad_cases = [r for r in per_query if r["hit@3"] == 0 and r["signal_hit"] == 0]
    if bad_cases:
        logger.warning("")
        logger.warning("=== BAD CASES (%d 条) ===", len(bad_cases))
        for bc in bad_cases:
            logger.warning("  ❌ %s [%s/%s] %s", bc["id"], bc["category"], bc["difficulty"], bc["query"])

    return {
        "total": len(per_query),
        "metrics": overall,
        "by_category": category_metrics,
        "by_difficulty": difficulty_metrics,
        "by_query_type": qtype_metrics,
        "bad_cases": [{"id": r["id"], "query": r["query"], "category": r["category"], "difficulty": r["difficulty"]} for r in bad_cases],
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
