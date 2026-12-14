"""Retrieval evaluation. Unlabeled/abstention samples are reported separately."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from app.core.logging import get_logger
from app.eval.metrics import hit_at_k, mrr, ndcg, precision_at_k, recall_at_k

logger = get_logger(__name__)
DATASET_DIR = Path(__file__).parent / "dataset"


def _norm_doc(name: str) -> str:
    """Normalize a document name for fuzzy matching.

    Rules (applied in order):
      1. strip + casefold
      2. remove common file extensions (docx/doc/pdf/txt/md/xlsx/xls/pptx/ppt/csv)
      3. strip version suffixes like _v2.6.10 / -V3.0 / _v1（必须带 v/V 前缀才识别为版本号）
      4. remove all non-letter/digit/CJK characters (spaces, punctuation, symbols, brackets, underscores)
    """
    value = (name or "").strip().casefold()
    # 扩展名
    value = re.sub(r"\.(docx?|xlsx?|pptx?|pdf|txt|md|csv)$", "", value)
    # 版本号后缀（必须有 v/V 前缀，避免误删章节数字）
    # 形如：_v2.6.10 / -V3 / v1.2 / _V1.0.0
    value = re.sub(r"[_ \-]*v\d+(\.\d+)*$", "", value)
    # 去掉所有非字母数字 + 非 CJK 字符（空格、标点、符号、括号、下划线等全部拿掉）
    value = re.sub(r"[^\w\u4e00-\u9fff]+", "", value)
    value = value.replace("_", "")
    return value


def _sample_relevant_ids(sample: dict) -> set[str]:
    """Prefer stable IDs. Legacy names match only after exact normalization."""
    ids = sample.get("relevant_doc_ids") or sample.get("relevant_chunk_ids") or []
    if ids:
        return {str(value) for value in ids}
    return {_norm_doc(value) for value in sample.get("relevant_doc_names", []) if _norm_doc(value)}


def _chunk_id(chunk: dict) -> str:
    return str(chunk.get("doc_id") or chunk.get("chunk_id") or chunk.get("id") or
               _norm_doc(chunk.get("doc_name") or chunk.get("doc") or chunk.get("source") or ""))


def compact_chunk(chunk: dict) -> dict:
    """Bound persisted chunk size while retaining identity, scores and audit excerpts."""
    keep = ("id", "doc_id", "chunk_id", "parent_id", "doc", "doc_name", "source", "section", "page",
            "score", "rerank_score", "using_parent_context", "degraded")
    item = {key: chunk[key] for key in keep if key in chunk}
    for key, limit in (("content", 1200), ("context", 1600), ("highlight", 500)):
        if chunk.get(key):
            item[key] = str(chunk[key])[:limit]
    return item


async def run_eval(dataset_path: str | None = None, verbose: bool = True,
                   samples_override: list[dict] | None = None,
                   retrieved_override: dict[str, list[dict]] | None = None,
                   retrieval_errors: dict[str, str] | None = None) -> dict:
    """Evaluate candidate retrieval. `Hit@K` means any-hit; `Recall@K` is coverage."""
    from app.rag.pipeline import retrieve

    path = Path(dataset_path) if dataset_path else DATASET_DIR / "sample.json"
    if samples_override is None:
        if not path.exists():
            return {"status": "failed", "error": f"dataset not found: {path}"}
        samples = json.loads(path.read_text(encoding="utf-8"))
    else:
        samples = samples_override
    from app.eval.dataset_validation import validate_dataset
    validation = validate_dataset(samples)
    if not validation["valid"]:
        return {"status": "failed", "error": "dataset schema validation failed",
                "validation": validation, "metrics": {}, "per_query": [], "bad_cases": []}

    async def one(sample: dict, index: int) -> dict:
        qid = str(sample.get("id", f"q{index:03d}"))
        relevant = _sample_relevant_ids(sample)
        query = sample.get("query", "")
        error = (retrieval_errors or {}).get(qid)
        try:
            chunks = (retrieved_override or {}).get(qid, [])
            if error:
                chunks = []
            elif qid not in (retrieved_override or {}):
                chunks = await retrieve(query, top_k=5, fast_mode=True)
        except Exception as exc:  # noqa: BLE001
            chunks, error = [], f"{type(exc).__name__}: {exc}"
            logger.warning("retrieval failed qid=%s error=%s", qid, error)

        # ids 走 ID 匹配路径（relevant_doc_ids/relevant_chunk_ids），names 走文件名匹配路径
        # 注意：名称路径不能用 doc_id（是 "14" 这种纯编号，和文件名归一化后对不上）
        names = [chunk.get("doc_name") or chunk.get("doc") or chunk.get("source") or "" for chunk in chunks]
        ids = list(dict.fromkeys(_chunk_id(chunk) for chunk in chunks))
        names = list(dict.fromkeys(names))
        # Exact normalized-name matching is only a compatibility path for the current dataset.
        if sample.get("relevant_doc_ids") or sample.get("relevant_chunk_ids"):
            rel_for_metric, got_for_metric = relevant, ids
        else:
            rel_for_metric = relevant
            got_for_metric = [_norm_doc(str(value)) for value in names]
        if relevant:
            metric_values = {
                "hit_at_1": hit_at_k(got_for_metric, list(rel_for_metric), 1),
                "hit_at_3": hit_at_k(got_for_metric, list(rel_for_metric), 3),
                "hit_at_5": hit_at_k(got_for_metric, list(rel_for_metric), 5),
                "recall_at_1": recall_at_k(got_for_metric, list(rel_for_metric), 1),
                "recall_at_3": recall_at_k(got_for_metric, list(rel_for_metric), 3),
                "recall_at_5": recall_at_k(got_for_metric, list(rel_for_metric), 5),
                "precision_at_5": precision_at_k(got_for_metric, list(rel_for_metric), 5),
                "mrr": mrr(got_for_metric, list(rel_for_metric)),
                "ndcg_at_5": ndcg(got_for_metric, list(rel_for_metric), 5),
            }
        else:
            metric_values = {key: None for key in (
                "hit_at_1", "hit_at_3", "hit_at_5", "recall_at_1", "recall_at_3",
                "recall_at_5", "precision_at_5", "mrr", "ndcg_at_5")}
        signals = sample.get("expected_chunk_signals") or []
        found_signals = [sig for sig in signals if any(sig in (c.get("content") or "") for c in chunks)]
        return {
            "id": qid, "category": sample.get("category", "unknown"),
            "difficulty": sample.get("difficulty", "medium"), "query_type": sample.get("query_type", "fact"),
            "query": query, "status": "failed" if error else ("ok" if relevant else "unlabeled"),
            "source": sample.get("source", "legacy_curated"),
            "human_review": sample.get("human_review", "unverified"),
            "error": error, "is_retrieval_labeled": bool(relevant),
            "retrieved_count": len(chunks), "retrieved_doc_names_top5": names[:5],
            "retrieved_ids_top5": ids[:5], "retrieved_chunks": [compact_chunk(c) for c in chunks],
            "relevant_ids": sorted(relevant), "signals_hit": found_signals,
            "signal_recall": len(found_signals) / len(signals) if signals else None,
            **metric_values,
        }

    rows = await asyncio.gather(*(one(sample, i) for i, sample in enumerate(samples)))
    metric_keys = ("hit_at_1", "hit_at_3", "hit_at_5", "recall_at_1", "recall_at_3",
                   "recall_at_5", "precision_at_5", "mrr", "ndcg_at_5", "signal_recall")

    def summarize(group: list[dict]) -> dict:
        out = {"count": len(group), "labeled_count": sum(r["is_retrieval_labeled"] for r in group),
               "failed_count": sum(r["status"] == "failed" for r in group),
               "unlabeled_count": sum(r["status"] == "unlabeled" for r in group)}
        for key in metric_keys:
            vals = [r[key] for r in group if r.get(key) is not None and r["status"] == "ok"]
            out[key] = round(sum(vals) / len(vals), 4) if vals else 0.0
        return out

    grouped: dict[str, list[dict]] = {}
    by_difficulty: dict[str, list[dict]] = {}
    by_query_type: dict[str, list[dict]] = {}
    by_source: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["category"], []).append(row)
        by_difficulty.setdefault(row["difficulty"], []).append(row)
        by_query_type.setdefault(row["query_type"], []).append(row)
        by_source.setdefault(row["source"], []).append(row)
    summary = summarize(rows)
    # Stable legacy keys retained while the UI migrates to explicit names.
    summary.update({"Recall@1": summary["recall_at_1"], "Recall@3": summary["recall_at_3"],
                    "Recall@5": summary["recall_at_5"], "MRR": summary["mrr"],
                    "NDCG@5": summary["ndcg_at_5"], "keyword_hit_rate": summary["signal_recall"]})
    category_summaries = {key: summarize(value) for key, value in grouped.items()}
    for value in category_summaries.values():
        value.update({"Recall@1": value["recall_at_1"], "Recall@3": value["recall_at_3"],
                      "Recall@5": value["recall_at_5"], "MRR": value["mrr"]})
    from app.eval.metadata import mean_ci
    summary["confidence_intervals"] = {key: mean_ci([r[key] for r in rows
        if r["status"] == "ok" and isinstance(r.get(key), (int, float))]) for key in metric_keys}
    for category, category_rows in grouped.items():
        category_summaries[category]["confidence_intervals"] = {key: mean_ci([r[key] for r in category_rows
            if r["status"] == "ok" and isinstance(r.get(key), (int, float))]) for key in metric_keys}
    return {"status": "partial" if any(r["status"] == "failed" for r in rows) else "ok",
            "total": len(rows), "metrics": summary,
            "validation": validation,
            "by_category": category_summaries,
            "by_difficulty": {key: summarize(value) for key, value in by_difficulty.items()},
            "by_query_type": {key: summarize(value) for key, value in by_query_type.items()},
            "by_source": {key: summarize(value) for key, value in by_source.items()},
            "bad_cases": [r for r in rows if r["status"] == "failed" or
                          (r["is_retrieval_labeled"] and (r["hit_at_3"] == 0 or r["signal_recall"] == 0))],
            "per_query": rows}


def main() -> None:
    result = asyncio.run(run_eval(verbose=True))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
