"""RAG evaluation API with persisted per-run metadata and per-query outcomes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select

from app.api.deps import get_current_user, require_roles
from app.core.database import AsyncSessionLocal, get_db
from app.core.response import success
from app.core.timezone import format_iso as fmt_time
from app.eval.evaluation import run_rag_evaluation
from app.eval.agent_eval import run_agent_eval
from app.eval.metadata import run_metadata
from app.eval.metadata import sha256_file
from app.models.db.rag_eval import RagEvalResult
from app.models.db.user import User

router = APIRouter(prefix="/rag-eval", tags=["evaluation"])


@router.post("/agent/run")
async def trigger_agent_eval(
    concurrency: int = Query(2, ge=1, le=8),
    judge: bool = Query(True),
    current_user: User = Depends(require_roles("admin", "operator")),
):
    """Run the separate graph/SSE scenario suite through the production entry point."""
    try:
        result = await run_agent_eval(concurrency=concurrency, judge_enabled=judge)
    except Exception as exc:  # noqa: BLE001
        result = {"status": "failed", "total": 0, "error": f"{type(exc).__name__}: {exc}",
                  "metrics": {}, "per_query": [], "metadata": run_metadata(None, runner="agent_graph_sse")}
    result["trigger_by"] = current_user.username if current_user else None
    async with AsyncSessionLocal() as db:
        row = RagEvalResult(
            trigger_by=result["trigger_by"], total_queries=result.get("total", 0),
            config_fingerprint=(result.get("metadata") or {}).get("config_sha256"),
            result_json={"status": result.get("status"), "evaluation_type": "agent_graph_sse",
                         "agent_evaluation": result},
            remark=f"Agent graph/SSE evaluation ({result.get('status')})",
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        result["record_id"] = row.id
    return success(result)


@router.post("/run")
async def trigger_eval(remark: str | None = None,
                       concurrency: int = Query(8, ge=1, le=24),
                       current_user: User = Depends(require_roles("admin", "operator"))):
    try:
        evaluation = await run_rag_evaluation(concurrency=concurrency)
    except Exception as exc:  # noqa: BLE001
        evaluation = {"status": "failed", "metadata": run_metadata(None, runner="single_pass_rag"),
                      "error": f"{type(exc).__name__}: {exc}",
                      "retrieval": {"status": "failed", "metrics": {}, "bad_cases": [], "per_query": []},
                      "generation": {"status": "failed", "metrics": {}, "bad_cases": [], "per_query": []}}
    def _fnum(v): return 0.0 if v is None else float(v)

    ret, gen = evaluation["retrieval"], evaluation["generation"]
    rm, gm = ret.get("metrics", {}), gen.get("metrics", {})
    async with AsyncSessionLocal() as db:
        row = RagEvalResult(
            trigger_by=current_user.username if current_user else None,
            total_queries=ret.get("total", 0),
            recall_at_1=_fnum(rm.get("recall_at_1")), recall_at_3=_fnum(rm.get("recall_at_3")),
            recall_at_5=_fnum(rm.get("recall_at_5")), mrr=_fnum(rm.get("mrr")),
            ndcg_at_5=_fnum(rm.get("ndcg_at_5")), keyword_hit_rate=_fnum(rm.get("signal_recall")),
            bad_case_count=len(ret.get("bad_cases", [])),
            faithfulness=_fnum(gm.get("faithfulness")),
            answer_relevance=_fnum(gm.get("answer_relevance")),
            answer_correctness=_fnum(gm.get("answer_correctness")),
            gen_bad_case_count=len(gen.get("bad_cases", [])),
            config_fingerprint=(evaluation.get("metadata") or {}).get("config_sha256"),
            result_json={"status": evaluation["status"], "evaluation_type": "rag",
                         "metadata": evaluation.get("metadata"),
                         "error": evaluation.get("error"), "retrieval": ret, "generation": gen},
            remark=remark,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    # 只返回前端需要的显式字段，不把整个 rm/gm（含 confidence_intervals 等内部结构）透传
    retrieval_out = {
        "Recall@1": _fnum(rm.get("recall_at_1")), "Recall@3": _fnum(rm.get("recall_at_3")),
        "Recall@5": _fnum(rm.get("recall_at_5")), "MRR": _fnum(rm.get("mrr")),
        "NDCG@5": _fnum(rm.get("ndcg_at_5")), "keyword_hit_rate": _fnum(rm.get("signal_recall")),
    }
    generation_out = {
        "faithfulness": _fnum(gm.get("faithfulness")),
        "answer_relevance": _fnum(gm.get("answer_relevance")),
        "answer_correctness": _fnum(gm.get("answer_correctness")),
    }
    return success({"id": row.id, "status": evaluation["status"], "total_queries": row.total_queries,
                    "retrieval_metrics": retrieval_out, "generation_metrics": generation_out,
                    "bad_case_count": row.bad_case_count, "gen_bad_case_count": row.gen_bad_case_count,
                    "config_fingerprint": row.config_fingerprint, "metadata": evaluation.get("metadata"),
                    "remark": remark, "created_at": fmt_time(row.created_at)})


@router.get("/history")
async def list_history(limit: int = Query(20, ge=1, le=100),
                       current_user: User = Depends(get_current_user), db=Depends(get_db)):
    rows = (await db.execute(select(RagEvalResult).order_by(desc(RagEvalResult.created_at)).limit(limit))).scalars().all()
    def _fn(v): return 0.0 if v is None else v
    return success({"items": [{
        "id": r.id, "trigger_by": r.trigger_by, "total_queries": r.total_queries,
        "recall_at_1": _fn(r.recall_at_1), "recall_at_3": _fn(r.recall_at_3),
        "recall_at_5": _fn(r.recall_at_5), "mrr": _fn(r.mrr),
        "bad_case_count": r.bad_case_count,
        "faithfulness": _fn(r.faithfulness), "answer_relevance": _fn(r.answer_relevance),
        "answer_correctness": _fn(r.answer_correctness),
        "gen_bad_case_count": r.gen_bad_case_count, "config_fingerprint": r.config_fingerprint,
        "status": (r.result_json or {}).get("status", "legacy"), "remark": r.remark,
        "evaluation_type": (r.result_json or {}).get("evaluation_type", "rag"),
        "created_at": fmt_time(r.created_at),
    } for r in rows], "total": len(rows)})


@router.get("/history/{eval_id}")
async def get_history_detail(eval_id: int,
                             current_user: User = Depends(get_current_user), db=Depends(get_db)):
    row = (await db.execute(select(RagEvalResult).where(RagEvalResult.id == eval_id))).scalar_one_or_none()
    if not row:
        return success({"error": "evaluation record not found"}, code=404)
    full = row.result_json or {}
    ret = full.get("retrieval") if isinstance(full.get("retrieval"), dict) else full
    gen = full.get("generation") if isinstance(full.get("generation"), dict) else {}
    rm, gm = ret.get("metrics", {}), gen.get("metrics", {})
    def _fn(v): return 0.0 if v is None else v

    def _safe_category(raw: dict) -> dict:
        """确保分场景指标里每个数值字段都不是 None，避免前端渲染炸。"""
        if not isinstance(raw, dict):
            return {}
        num_keys = {"hit_at_1", "hit_at_3", "hit_at_5", "recall_at_1", "recall_at_3",
                    "recall_at_5", "precision_at_5", "mrr", "ndcg_at_5", "signal_recall",
                    "Recall@1", "Recall@3", "Recall@5", "MRR", "NDCG@5",
                    "keyword_hit_rate", "count", "labeled_count", "failed_count", "unlabeled_count",
                    "faithfulness", "answer_relevance", "answer_correctness",
                    "citation_effective_rate"}
        out = {}
        for k, v in raw.items():
            if k in num_keys:
                out[k] = _fn(v)
            elif isinstance(v, dict):
                out[k] = _safe_category(v)
            elif isinstance(v, list):
                out[k] = [_safe_category(i) if isinstance(i, dict) else i for i in v]
            else:
                out[k] = v
        return out

    ret_cat = _safe_category(ret.get("by_category", {}))
    gen_cat = _safe_category(gen.get("by_category", {}))
    # 注意：只返回前端展示需要的字段，不要 **rm / **gm 把内部字段（confidence_intervals/count 等）混进去
    return success({"id": row.id, "total_queries": row.total_queries,
        "created_at": fmt_time(row.created_at), "remark": row.remark,
        "config_fingerprint": row.config_fingerprint, "status": full.get("status", "legacy"),
        "metadata": full.get("metadata"), "error": full.get("error"),
        "agent_evaluation": full.get("agent_evaluation"),
        "retrieval_metrics": {
            "Recall@1": _fn(row.recall_at_1), "Recall@3": _fn(row.recall_at_3),
            "Recall@5": _fn(row.recall_at_5), "MRR": _fn(row.mrr),
            "NDCG@5": _fn(row.ndcg_at_5), "keyword_hit_rate": _fn(row.keyword_hit_rate),
        },
        "by_category": ret_cat, "per_query": ret.get("per_query", []),
        "bad_cases": ret.get("bad_cases", []), "bad_case_count": row.bad_case_count,
        "generation_metrics": {
            "faithfulness": _fn(row.faithfulness),
            "answer_relevance": _fn(row.answer_relevance),
            "answer_correctness": _fn(row.answer_correctness),
        },
        "gen_by_category": gen_cat, "gen_per_query": gen.get("per_query", []),
        "gen_bad_cases": gen.get("bad_cases", []), "gen_bad_case_count": row.gen_bad_case_count})


@router.post("/history/{eval_id}/rerun")
async def rerun_history(eval_id: int,
                        current_user: User = Depends(require_roles("admin", "operator")),
                        db=Depends(get_db)):
    previous = (await db.execute(select(RagEvalResult).where(RagEvalResult.id == eval_id))).scalar_one_or_none()
    if not previous:
        return success({"error": "evaluation record not found"}, code=404)
    metadata = ((previous.result_json or {}).get("metadata") or {})
    if (previous.result_json or {}).get("evaluation_type") == "agent_graph_sse":
        dataset_path = metadata.get("dataset_path")
        expected_hash = metadata.get("dataset_sha256")
        reference_path = metadata.get("reference_dataset_path")
        reference_hash = metadata.get("reference_dataset_sha256")
        if (not dataset_path or not expected_hash or sha256_file(dataset_path) != expected_hash
                or not reference_path or not reference_hash or sha256_file(reference_path) != reference_hash):
            return success({"error": "Agent scenario snapshot is unavailable or has changed; exact rerun is not possible."}, code=409)
        parameters = metadata.get("parameters") or {}
        evaluation = await run_agent_eval(
            dataset_path=dataset_path,
            concurrency=int(parameters.get("concurrency", 2)),
            judge_enabled=bool(parameters.get("judge_enabled", True)),
        )
        new_metadata = evaluation.get("metadata") or {}
        new_metadata["replay_of"] = eval_id
        new_metadata["dataset_hash_matches"] = new_metadata.get("dataset_sha256") == expected_hash
        replay = RagEvalResult(
            trigger_by=current_user.username if current_user else None,
            total_queries=evaluation.get("total", 0),
            config_fingerprint=new_metadata.get("config_sha256"),
            result_json={"status": evaluation.get("status"), "evaluation_type": "agent_graph_sse",
                         "agent_evaluation": evaluation},
            remark=f"Agent replay of #{eval_id}",
        )
        db.add(replay)
        await db.commit()
        await db.refresh(replay)
        return success({**evaluation, "record_id": replay.id, "replay_of": eval_id,
                        "dataset_hash_matches": new_metadata["dataset_hash_matches"]})
    dataset_path = metadata.get("dataset_path")
    expected_hash = metadata.get("dataset_sha256")
    if not dataset_path or not expected_hash or sha256_file(dataset_path) != expected_hash:
        return success({"error": "dataset snapshot is unavailable or has changed; exact rerun is not possible"}, code=409)
    evaluation = await run_rag_evaluation(
        dataset_path=dataset_path,
        concurrency=int((metadata.get("parameters") or {}).get("generation_concurrency", 8)),
    )
    new_metadata = evaluation.get("metadata") or {}
    new_metadata["replay_of"] = eval_id
    new_metadata["dataset_hash_matches"] = new_metadata.get("dataset_sha256") == expected_hash
    ret, gen = evaluation["retrieval"], evaluation["generation"]
    rm, gm = ret.get("metrics", {}), gen.get("metrics", {})
    replay = RagEvalResult(trigger_by=current_user.username if current_user else None,
        total_queries=ret.get("total", 0), recall_at_1=rm.get("recall_at_1"),
        recall_at_3=rm.get("recall_at_3"), recall_at_5=rm.get("recall_at_5"),
        mrr=rm.get("mrr"), ndcg_at_5=rm.get("ndcg_at_5"), keyword_hit_rate=rm.get("signal_recall"),
        bad_case_count=len(ret.get("bad_cases", [])), faithfulness=gm.get("faithfulness"),
        answer_relevance=gm.get("answer_relevance"), answer_correctness=gm.get("answer_correctness"),
        gen_bad_case_count=len(gen.get("bad_cases", [])), config_fingerprint=new_metadata.get("config_sha256"),
        result_json={"status": evaluation["status"], "metadata": new_metadata,
                     "retrieval": ret, "generation": gen}, remark=f"Replay of #{eval_id}")
    db.add(replay)
    await db.commit()
    await db.refresh(replay)
    return success({"id": replay.id, "replay_of": eval_id, "status": evaluation["status"],
                    "dataset_hash_matches": new_metadata["dataset_hash_matches"],
                    "metadata": new_metadata})


@router.get("/compare")
async def compare_two(id_a: int = Query(...), id_b: int = Query(...),
                      current_user: User = Depends(get_current_user), db=Depends(get_db)):
    rows = (await db.execute(select(RagEvalResult).where(RagEvalResult.id.in_([id_a, id_b])))).scalars().all()
    if len(rows) != 2:
        return success({"error": "evaluation record not found"}, code=404)
    a, b = next(r for r in rows if r.id == id_a), next(r for r in rows if r.id == id_b)
    keys = ["recall_at_1", "recall_at_3", "recall_at_5", "mrr", "ndcg_at_5", "keyword_hit_rate",
            "faithfulness", "answer_relevance", "answer_correctness"]
    diff = {key: round((getattr(b, key) or 0) - (getattr(a, key) or 0), 4) for key in keys}
    hash_a = ((a.result_json or {}).get("metadata") or {}).get("dataset_sha256")
    hash_b = ((b.result_json or {}).get("metadata") or {}).get("dataset_sha256")
    comparable = bool(hash_a and hash_b and hash_a == hash_b)
    return success({"a": _summary(a), "b": _summary(b), "diff": diff, "same_dataset": comparable})


def _summary(row: RagEvalResult) -> dict:
    def _fn(v): return 0.0 if v is None else v
    return {"id": row.id, "trigger_by": row.trigger_by,
        "metrics": {"Recall@1": _fn(row.recall_at_1), "Recall@3": _fn(row.recall_at_3),
                    "Recall@5": _fn(row.recall_at_5), "MRR": _fn(row.mrr),
                    "NDCG@5": _fn(row.ndcg_at_5),
                    "keyword_hit_rate": _fn(row.keyword_hit_rate),
                    "bad_case_count": row.bad_case_count or 0},
        "generation_metrics": {"faithfulness": _fn(row.faithfulness),
            "answer_relevance": _fn(row.answer_relevance),
            "answer_correctness": _fn(row.answer_correctness),
            "gen_bad_case_count": row.gen_bad_case_count or 0},
        "bad_case_count": row.bad_case_count, "gen_bad_case_count": row.gen_bad_case_count,
        "config_fingerprint": row.config_fingerprint, "remark": row.remark,
        "created_at": fmt_time(row.created_at)}
