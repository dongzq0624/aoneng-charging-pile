"""RAG 评测中心 API。

提供触发评测、查询历史、对比两次评测结果三个接口。
评测执行是同步阻塞的（50 条 query 跑 hybrid retrieval + rerank 约 15-30s），
适合从前端按钮触发，不适合高频调用。
"""
from __future__ import annotations

import asyncio
import hashlib
import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.response import success
from app.core.timezone import format_iso as fmt_time
from app.eval.run_eval import run_eval
from app.models.db.rag_eval import RagEvalResult
from app.models.db.user import User

router = APIRouter(prefix="/rag-eval", tags=["RAG评测中心"])


def _config_fingerprint() -> str:
    """生成当前关键配置的 hash，用于对比评测结果时知道差异在哪。"""
    keys = [
        f"parent={settings.PARENT_CHUNK_TOKENS}",
        f"child={settings.CHILD_CHUNK_TOKENS}",
        f"overlap={settings.CHILD_CHUNK_OVERLAP}",
        f"rerank_top_k={settings.RERANK_TOP_K}",
        f"pre_rerank={settings.PRE_RERANK_TOP_K}",
        f"vector_top_k={settings.VECTOR_SEARCH_TOP_K}",
        f"bm25_top_k={settings.BM25_SEARCH_TOP_K}",
        f"rrf_milvus_w={settings.RRF_WEIGHT_MILVUS}",
        f"rrf_bm25_w={settings.RRF_WEIGHT_BM25}",
    ]
    raw = "|".join(keys)
    return hashlib.md5(raw.encode()).hexdigest()[:12] + "|" + ",".join(keys)


@router.post("/run")
async def trigger_eval(
    remark: str | None = None,
    current_user: User = Depends(get_current_user),
):
    """同步跑一次评测，存库返回完整结果。remark 可选手动备注。"""
    result = await run_eval(verbose=False)

    if "error" in result:
        return success({"error": result["error"]}, message="评测集不存在")

    db_data = result.get("metrics", {})
    fp = _config_fingerprint()

    async with AsyncSessionLocal() as db:
        row = RagEvalResult(
            trigger_by=current_user.username if current_user else None,
            total_queries=result.get("total", 0),
            recall_at_1=db_data.get("Recall@1", 0),
            recall_at_3=db_data.get("Recall@3", 0),
            recall_at_5=db_data.get("Recall@5", 0),
            mrr=db_data.get("MRR", 0),
            ndcg_at_5=db_data.get("NDCG@5", 0),
            keyword_hit_rate=db_data.get("关键词命中率", 0),
            bad_case_count=len(result.get("bad_cases", [])),
            config_fingerprint=fp,
            result_json=result,
            remark=remark,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)

    return success({
        "id": row.id,
        "total_queries": row.total_queries,
        "metrics": db_data,
        "bad_case_count": row.bad_case_count,
        "bad_cases": result.get("bad_cases", []),
        "config_fingerprint": fp,
        "remark": remark,
        "created_at": fmt_time(row.created_at),
    })


@router.get("/history")
async def list_history(
    limit: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
):
    """评测历史列表（简要指标，不含 per_query 详情）。"""
    rows = (await db.execute(
        select(RagEvalResult).order_by(desc(RagEvalResult.created_at)).limit(limit)
    )).scalars().all()

    items = []
    for r in rows:
        items.append({
            "id": r.id,
            "trigger_by": r.trigger_by,
            "total_queries": r.total_queries,
            "recall_at_1": r.recall_at_1,
            "recall_at_3": r.recall_at_3,
            "recall_at_5": r.recall_at_5,
            "mrr": r.mrr,
            "bad_case_count": r.bad_case_count,
            "config_fingerprint": r.config_fingerprint,
            "remark": r.remark,
            "created_at": fmt_time(r.created_at),
        })
    return success({"items": items, "total": len(items)})


@router.get("/history/{eval_id}")
async def get_history_detail(eval_id: int, db=Depends(get_db)):
    """单次评测详情（含 per_query + per_category）。"""
    row = (await db.execute(
        select(RagEvalResult).where(RagEvalResult.id == eval_id)
    )).scalar_one_or_none()
    if not row:
        return success({"error": "评测记录不存在"}, code=404)

    full = row.result_json or {}
    # result_json 可能被 MySQL JSON 存成 dict，per_query 完整返回给前端展示
    return success({
        "id": row.id,
        "metrics": {
            "Recall@1": row.recall_at_1,
            "Recall@3": row.recall_at_3,
            "Recall@5": row.recall_at_5,
            "MRR": row.mrr,
            "NDCG@5": row.ndcg_at_5,
            "关键词命中率": row.keyword_hit_rate,
        },
        "by_category": full.get("by_category", {}),
        "per_query": full.get("per_query", []),
        "bad_cases": full.get("bad_cases", []),
        "config_fingerprint": row.config_fingerprint,
        "remark": row.remark,
        "created_at": fmt_time(row.created_at),
    })


@router.get("/compare")
async def compare_two(
    id_a: int = Query(..., description="基线评测 ID"),
    id_b: int = Query(..., description="对比评测 ID"),
    db=Depends(get_db),
):
    """对比两次评测的核心指标（Recall@K / MRR / bad_cases 差异）。"""
    rows = (await db.execute(
        select(RagEvalResult).where(RagEvalResult.id.in_([id_a, id_b]))
    )).scalars().all()
    if len(rows) != 2:
        return success({"error": "评测记录不存在"}, code=404)

    def _s(id_: int):
        return next(r for r in rows if r.id == id_)

    a, b = _s(id_a), _s(id_b)
    out = {"a": _summary(a), "b": _summary(b), "diff": {}}
    for key in ["recall_at_1", "recall_at_3", "recall_at_5", "mrr", "keyword_hit_rate"]:
        va, vb = getattr(a, key, 0), getattr(b, key, 0)
        out["diff"][key] = round(vb - va, 4)
    out["diff"]["bad_case_count"] = b.bad_case_count - a.bad_case_count
    return success(out)


def _summary(r: RagEvalResult) -> dict:
    return {
        "id": r.id,
        "trigger_by": r.trigger_by,
        "metrics": {
            "Recall@1": r.recall_at_1,
            "Recall@3": r.recall_at_3,
            "Recall@5": r.recall_at_5,
            "MRR": r.mrr,
        },
        "bad_case_count": r.bad_case_count,
        "config_fingerprint": r.config_fingerprint,
        "remark": r.remark,
        "created_at": fmt_time(r.created_at),
    }
