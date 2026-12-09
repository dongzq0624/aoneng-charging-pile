"""RAG 评测中心 API。

提供触发评测、查询历史、对比两次评测结果三个接口。
评测执行是同步阻塞的（50 条 query 跑 hybrid retrieval + rerank + gen_judge 约 3-5min），
适合从前端按钮触发，不适合高频调用。

同时覆盖两侧指标：
- 检索侧（run_eval）：Recall@1/3/5、MRR、NDCG@5、关键词命中率
- 生成侧（gen_eval）：faithfulness、answer_relevance、answer_correctness（RAGAS 风格三指标）
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.logging import get_logger
from app.core.response import success
from app.core.timezone import format_iso as fmt_time
from app.eval.gen_eval import run_gen_eval
from app.eval.run_eval import run_eval
from app.models.db.rag_eval import RagEvalResult
from app.models.db.user import User

logger = get_logger(__name__)

router = APIRouter(prefix="/rag-eval", tags=["评测中心"])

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
    """同步跑一次完整评测（检索 + 生成两侧并行），存库返回完整结果。

    检索侧（~20-30s）和生成侧（~2-3min）用 asyncio.gather 并行，
    总耗时 ≈ max(检索侧, 生成侧) ≈ 2-3min，前端 axios timeout 设 10min 保底。
    """
    import asyncio
    import traceback

 # ===== 先做一次 Milvus 预加载，避免两个 eval 并行时同时触发 client 初始化 =====
    from app.rag.pipeline import retrieve
    try:
        await retrieve("preload", top_k=1, fast_mode=True)
    except Exception:  # noqa: BLE001
        pass

 # ===== 两侧并行执行（任一失败都捕获，不让整体崩溃） =====
    try:
        ret_task = asyncio.create_task(run_eval(verbose=False))
        gen_task = asyncio.create_task(run_gen_eval(verbose=False))
        ret_result, gen_result = await asyncio.gather(ret_task, gen_task, return_exceptions=True)

 # 检查是否有异常
        if isinstance(ret_result, BaseException):
            logger.error(f"run_eval 失败: {ret_result}")
            ret_result = {"error": str(ret_result), "metrics": {}, "bad_cases": []}
        if isinstance(gen_result, BaseException):
            logger.error(f"run_gen_eval 失败: {gen_result}")
            gen_result = {"error": str(gen_result), "metrics": {}, "bad_cases": [], "per_query": [], "by_category": {}}

    except Exception as e:  # noqa: BLE001
        logger.error(f"asyncio.gather 失败: {e}\n{traceback.format_exc()}")
        ret_result = {"error": str(e), "metrics": {}, "bad_cases": []}
        gen_result = {"error": str(e), "metrics": {}, "bad_cases": [], "per_query": [], "by_category": {}}

    ret_metrics = ret_result.get("metrics", {}) if "error" not in ret_result else {}
    gen_metrics = gen_result.get("metrics", {}) if "error" not in gen_result else {}

    fp = _config_fingerprint()

    async with AsyncSessionLocal() as db:
        row = RagEvalResult(
            trigger_by=current_user.username if current_user else None,
            total_queries=ret_result.get("total", gen_result.get("total", 0)),
 # 检索侧
            recall_at_1=ret_metrics.get("Recall@1", 0),
            recall_at_3=ret_metrics.get("Recall@3", 0),
            recall_at_5=ret_metrics.get("Recall@5", 0),
            mrr=ret_metrics.get("MRR", 0),
            ndcg_at_5=ret_metrics.get("NDCG@5", 0),
            keyword_hit_rate=ret_metrics.get("关键词命中率", 0),
            bad_case_count=len(ret_result.get("bad_cases", [])) if "error" not in ret_result else 0,
 # 生成侧（RAGAS 三指标）
            faithfulness=gen_metrics.get("faithfulness", 0),
            answer_relevance=gen_metrics.get("answer_relevance", 0),
            answer_correctness=gen_metrics.get("answer_correctness", 0),
            gen_bad_case_count=len(gen_result.get("bad_cases", [])) if "error" not in gen_result else 0,
            config_fingerprint=fp,
 # 合并两侧完整结果 JSON
            result_json={
                "retrieval": ret_result,
                "generation": gen_result,
            },
            remark=remark,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)

    return success({
        "id": row.id,
        "total_queries": row.total_queries,
        "retrieval_metrics": ret_metrics,
        "generation_metrics": gen_metrics,
        "bad_case_count": row.bad_case_count,
        "gen_bad_case_count": row.gen_bad_case_count,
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
 # 检索侧
            "recall_at_1": r.recall_at_1,
            "recall_at_3": r.recall_at_3,
            "recall_at_5": r.recall_at_5,
            "mrr": r.mrr,
            "bad_case_count": r.bad_case_count,
 # 生成侧（RAGAS 三指标）
            "faithfulness": r.faithfulness,
            "answer_relevance": r.answer_relevance,
            "answer_correctness": r.answer_correctness,
            "gen_bad_case_count": r.gen_bad_case_count,
            "config_fingerprint": r.config_fingerprint,
            "remark": r.remark,
            "created_at": fmt_time(r.created_at),
        })
    return success({"items": items, "total": len(items)})

@router.get("/history/{eval_id}")
async def get_history_detail(eval_id: int, db=Depends(get_db)):
    """单次评测详情（含两侧完整数据）。"""
    row = (await db.execute(
        select(RagEvalResult).where(RagEvalResult.id == eval_id)
    )).scalar_one_or_none()
    if not row:
        return success({"error": "评测记录不存在"}, code=404)

    full = row.result_json or {}
 # 兼容旧数据：result_json 可能是纯检索侧结果（未分 retrieval/generation 子键）
    ret_block = full.get("retrieval") if isinstance(full.get("retrieval"), dict) else full
    gen_block = full.get("generation") if isinstance(full.get("generation"), dict) else {}

    return success({
        "id": row.id,
        "total_queries": row.total_queries,
        "created_at": fmt_time(row.created_at),
        "remark": row.remark,
        "config_fingerprint": row.config_fingerprint,

 # 检索侧
        "retrieval_metrics": {
            "Recall@1": row.recall_at_1,
            "Recall@3": row.recall_at_3,
            "Recall@5": row.recall_at_5,
            "MRR": row.mrr,
            "NDCG@5": row.ndcg_at_5,
            "关键词命中率": row.keyword_hit_rate,
        },
        "by_category": ret_block.get("by_category", {}),
        "per_query": ret_block.get("per_query", []),
        "bad_cases": ret_block.get("bad_cases", []),
        "bad_case_count": row.bad_case_count,

 # 生成侧（RAGAS 三指标）
        "generation_metrics": {
            "faithfulness": row.faithfulness,
            "answer_relevance": row.answer_relevance,
            "answer_correctness": row.answer_correctness,
        },
        "gen_by_category": gen_block.get("by_category", {}),
        "gen_per_query": gen_block.get("per_query", []),
        "gen_bad_cases": gen_block.get("bad_cases", []),
        "gen_bad_case_count": row.gen_bad_case_count,
    })

@router.get("/compare")
async def compare_two(
    id_a: int = Query(..., description="基线评测 ID"),
    id_b: int = Query(..., description="对比评测 ID"),
    db=Depends(get_db),
):
    """对比两次评测的核心指标（检索侧 Recall@K / MRR + 生成侧 RAGAS 三指标差异）。"""
    rows = (await db.execute(
        select(RagEvalResult).where(RagEvalResult.id.in_([id_a, id_b]))
    )).scalars().all()
    if len(rows) != 2:
        return success({"error": "评测记录不存在"}, code=404)

    def _s(id_: int):
        return next(r for r in rows if r.id == id_)

    a, b = _s(id_a), _s(id_b)
    out = {"a": _summary(a), "b": _summary(b), "diff": {}}
 # 检索侧 diff
    for key in ["recall_at_1", "recall_at_3", "recall_at_5", "mrr", "keyword_hit_rate"]:
        va, vb = getattr(a, key, 0), getattr(b, key, 0)
        out["diff"][key] = round(vb - va, 4)
 # 生成侧 diff（RAGAS 三指标）
    for key in ["faithfulness", "answer_relevance", "answer_correctness"]:
        va, vb = getattr(a, key, 0), getattr(b, key, 0)
        out["diff"][key] = round(vb - va, 4)
    out["diff"]["bad_case_count"] = b.bad_case_count - a.bad_case_count
    out["diff"]["gen_bad_case_count"] = b.gen_bad_case_count - a.gen_bad_case_count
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
        "generation_metrics": {
            "faithfulness": r.faithfulness,
            "answer_relevance": r.answer_relevance,
            "answer_correctness": r.answer_correctness,
        },
        "bad_case_count": r.bad_case_count,
        "gen_bad_case_count": r.gen_bad_case_count,
        "config_fingerprint": r.config_fingerprint,
        "remark": r.remark,
        "created_at": fmt_time(r.created_at),
    }
