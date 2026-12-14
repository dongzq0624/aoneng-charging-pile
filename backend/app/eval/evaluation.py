"""Single-pass RAG evaluation: retrieval metrics and generation share contexts."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from datetime import datetime, timezone

from app.eval.metadata import mean_ci, run_metadata


def _generation_evidence_context(chunks: list[dict]) -> str:
    """Rebuild the same retrieved evidence window used by generate.py for judging."""
    from app.core.config import settings

    degraded = any(chunk.get("degraded") for chunk in chunks)
    prefix = ("【注意】以下检索片段为模糊匹配结果，可能不完全准确。请将此点告知用户。\n\n"
              if degraded else "")
    parts = []
    for chunk in chunks[:settings.RERANK_TOP_K]:
        parent = chunk.get("context", "")
        if parent and chunk.get("using_parent_context"):
            content = parent
            highlight = chunk.get("highlight", "")
            if highlight and highlight in parent:
                content = parent.replace(highlight, f"**{highlight}**", 1)
            section = chunk.get("parent_section") or chunk.get("section")
            if section:
                content = f"【章节：{section}】\n{content}"
        else:
            content = chunk.get("content", "")
        parts.append(f"来源：{chunk.get('doc', '未知文档')}\n{content}")
    return (prefix + "\n\n".join(parts))[:settings.CONTEXT_MAX_CHARS]


async def run_rag_evaluation(dataset_path: str | None = None, *, limit: int | None = None,
                             run_id: str | None = None, concurrency: int = 8) -> dict:
    run_started = datetime.now(timezone.utc)
    from app.agent.nodes.generate import generate_node
    from app.eval.gen_eval import _judge
    from app.eval.run_eval import compact_chunk, run_eval
    from app.rag.pipeline import retrieve

    path = Path(dataset_path) if dataset_path else Path(__file__).parent / "dataset" / "sample.json"
    samples = json.loads(path.read_text(encoding="utf-8"))
    if limit:
        samples = samples[:limit]
    from app.eval.dataset_validation import load_manifest, validate_dataset
    validation = validate_dataset(samples)
    if not validation["valid"]:
        return {"status": "failed", "metadata": run_metadata(path, runner="single_pass_rag"),
                "validation": validation, "error": "dataset schema validation failed",
                "retrieval": {"status": "failed", "total": len(samples), "metrics": {}, "per_query": [], "bad_cases": []},
                "generation": {"status": "failed", "total": len(samples), "metrics": {}, "per_query": [], "bad_cases": []}}
    retrieval_map: dict[str, list[dict]] = {}
    retrieval_errors: dict[str, str] = {}
    generated_rows: list[dict] = []
    semaphore = asyncio.Semaphore(concurrency)

    async def one(sample: dict) -> None:
        qid, query = str(sample.get("id", "")), sample.get("query", "")
        async with semaphore:
            try:
                chunks = await retrieve(query, top_k=5, fast_mode=False)
                retrieval_map[qid] = chunks
            except Exception as exc:  # noqa: BLE001
                retrieval_map[qid] = []
                retrieval_errors[qid] = f"{type(exc).__name__}: {exc}"
            chunks = retrieval_map[qid]
            answer = ""
            citations = []
            citation_quality = None
            error = retrieval_errors.get(qid)
            if not error:
                try:
                    state = {"query": query, "intent": "knowledge_qa", "reranked_chunks": chunks,
                             "relevance_passed": True, "history": []}
                    generation_result = await generate_node(state)
                    answer = generation_result.get("answer", "").strip()
                    citations = generation_result.get("citations") or []
                    from app.agent.nodes.generate import _validate_citation_effectiveness
                    citation_quality = _validate_citation_effectiveness(answer, citations)
                except Exception as exc:  # noqa: BLE001
                    error = f"generate:{type(exc).__name__}: {exc}"
            context = _generation_evidence_context(chunks)
            is_abstain = sample.get("query_type") == "abstain"
            judge_result = (await _judge(query, answer, sample.get("answer", ""), context,
                                         sample.get("answer_key_facts") or [], is_abstain=is_abstain)
                            if not error else {"faithfulness": None, "answer_relevance": None,
                                               "answer_correctness": None, "facts_covered": [],
                                               "judge_status": "not_run"})
            judge_error = judge_result.get("judge_error")
            judge_parse_error = judge_result.get("judge_parse_error", False)
            row_status = ("failed" if error else "judge_failed" if judge_error or judge_parse_error else "ok")
            generated_rows.append({
                "id": qid, "category": sample.get("category", "unknown"),
                "difficulty": sample.get("difficulty", "medium"), "query_type": sample.get("query_type", "fact"),
                "query": query, "answer": answer, "reference": sample.get("answer", ""),
                "answer_key_facts": sample.get("answer_key_facts") or [],
                "retrieved_chunks": [compact_chunk(chunk) for chunk in chunks],
                "generation_evidence_context": context,
                "context_doc_names": [c.get("doc_name") or c.get("doc") or c.get("source") for c in chunks],
                "citations": citations, "citation_quality": citation_quality,
                "is_abstain": is_abstain, "status": row_status,
                "error": error or judge_error or ("invalid judge JSON" if judge_parse_error else None),
                **judge_result,
            })

    await asyncio.gather(*(one(sample) for sample in samples))
    order = {str(sample.get("id", "")): index for index, sample in enumerate(samples)}
    generated_rows.sort(key=lambda row: order.get(row["id"], len(order)))
    ret = await run_eval(samples_override=samples, retrieved_override=retrieval_map,
                         retrieval_errors=retrieval_errors)
    metrics = {}
    for key in ("faithfulness", "answer_relevance", "answer_correctness"):
        values = [r[key] for r in generated_rows if r["status"] == "ok" and isinstance(r.get(key), (int, float))]
        metrics[key] = round(sum(values) / len(values), 4) if values else 0.0
    citation_values = [r["citation_quality"]["effective_rate"] for r in generated_rows
        if r["status"] == "ok" and isinstance(r.get("citation_quality"), dict)
        and isinstance(r["citation_quality"].get("effective_rate"), (int, float))]
    metrics["citation_effective_rate"] = round(sum(citation_values) / len(citation_values), 4) if citation_values else 0.0
    gen = {"status": "partial" if any(r["status"] != "ok" for r in generated_rows) else "ok",
           "total": len(generated_rows), "metrics": metrics,
           "confidence_intervals": {key: mean_ci([r[key] for r in generated_rows
               if r["status"] == "ok" and isinstance(r.get(key), (int, float))]) for key in metrics},
           "per_query": generated_rows,
           "bad_cases": [r for r in generated_rows if r["status"] != "ok" or
                         (isinstance(r.get("faithfulness"), (int, float)) and r["faithfulness"] < 0.6) or
                         (isinstance(r.get("answer_correctness"), (int, float)) and r["answer_correctness"] < 0.6)]}
    gen["by_category"] = {}
    for row in generated_rows:
        gen["by_category"].setdefault(row["category"], []).append(row)
    gen["by_category"] = {category: {"count": len(rows), **{
        key: mean_ci([r[key] for r in rows if r["status"] == "ok" and isinstance(r.get(key), (int, float))])["mean"]
        for key in metrics}, "confidence_intervals": {
        key: mean_ci([r[key] for r in rows if r["status"] == "ok" and isinstance(r.get(key), (int, float))])
        for key in metrics}} for category, rows in gen["by_category"].items()}
    metadata = run_metadata(path, runner="single_pass_rag", parameters={
        "retrieval_mode": "production", "top_k": 5, "generation_concurrency": concurrency,
        "judge_temperature": 0, "run_id": run_id,
    })
    metadata["dataset_manifest"] = load_manifest(path)
    metadata["dataset_validation"] = validation
    metadata["started_at"] = run_started.isoformat()
    metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
    return {"status": "partial" if ret["status"] == "partial" or gen["status"] == "partial" else "ok",
            "metadata": metadata, "retrieval": ret, "generation": gen}
