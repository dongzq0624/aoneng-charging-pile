"""End-to-end evaluation through the production LangGraph/SSE entry point."""
from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from app.eval.metadata import mean_ci, run_metadata, sha256_file


def _parse_event(raw: str) -> tuple[str, dict]:
    event, data = "message", "{}"
    for line in raw.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data = line[5:].strip()
    try:
        value = json.loads(data)
    except ValueError:
        value = {}
    return event, value if isinstance(value, dict) else {"value": value}


def _path_value(value: dict, path: str):
    current = value
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _ordered_subsequence(expected: list[str], actual: list[str]) -> bool:
    """Require graph nodes in the declared order while allowing optional nodes."""
    cursor = 0
    for node in actual:
        if cursor < len(expected) and node == expected[cursor]:
            cursor += 1
    return cursor == len(expected)


def _metric(values: list[float]) -> dict:
    return mean_ci(values)


async def run_agent_eval(
    dataset_path: str | None = None,
    *,
    limit: int | None = None,
    concurrency: int = 2,
    judge_enabled: bool = True,
) -> dict:
    """Run isolated graph scenarios and retain per-case evidence for debugging."""
    run_started = datetime.now(timezone.utc)
    from app.agent.graph import run_agent_stream

    path = Path(dataset_path) if dataset_path else Path(__file__).parent / "dataset" / "agent_scenarios.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    reference_path = path.parent / "sample.json"
    reference_rows = json.loads(reference_path.read_text(encoding="utf-8")) if reference_path.is_file() else []
    reference_by_id = {str(row.get("id")): row for row in reference_rows}
    if limit is not None:
        cases = cases[:max(0, limit)]
    # A protected KB fixture is opt-in and configured by environment, never by
    # a guessed database user/document id checked into the scenario dataset.
    permission_user = os.getenv("AGENT_EVAL_RESTRICTED_USER_ID")
    permission_doc = os.getenv("AGENT_EVAL_FORBIDDEN_DOC_NAME")
    authorized_user = os.getenv("AGENT_EVAL_AUTHORIZED_USER_ID")
    permission_query = os.getenv("AGENT_EVAL_PERMISSION_QUERY")
    for case in cases:
        if case.get("scenario") == "permission":
            if not case.get("user_id") and permission_user:
                case["user_id"] = int(permission_user) if permission_user.isdigit() else permission_user
            if not case.get("expected_inaccessible_doc_name") and permission_doc:
                case["expected_inaccessible_doc_name"] = permission_doc
            if permission_query:
                case["query"] = permission_query.format(doc_name=case.get("expected_inaccessible_doc_name") or "")

    ids = [str(case.get("id", "")) for case in cases]
    schema_errors = [f"duplicate or missing id: {case_id}" for case_id in ids if not case_id or ids.count(case_id) > 1]
    schema_errors.extend(f"case {case.get('id')}: missing query/expected_intent"
                         for case in cases if not case.get("query") or not case.get("expected_intent"))
    for case in cases:
        reference_id = case.get("reference_id")
        if reference_id and str(reference_id) not in reference_by_id:
            schema_errors.append(f"case {case.get('id')}: reference_id {reference_id} not found")
        if case.get("expected_artifact_type") and not isinstance(case.get("artifact_assertions", {}), dict):
            schema_errors.append(f"case {case.get('id')}: artifact_assertions must be an object")
        for field in ("expected_nodes", "forbidden_nodes", "answer_contains", "artifact_non_empty"):
            if field in case and not isinstance(case[field], list):
                schema_errors.append(f"case {case.get('id')}: {field} must be an array")
        for field in ("artifact_assertions", "artifact_minimums"):
            if field in case and not isinstance(case[field], dict):
                schema_errors.append(f"case {case.get('id')}: {field} must be an object")
    if schema_errors:
        return {"status": "failed", "total": len(cases), "error": "scenario schema validation failed",
                "validation_errors": schema_errors, "per_query": [],
                "metadata": run_metadata(path, runner="agent_graph_sse")}

    sem = asyncio.Semaphore(max(1, min(concurrency, 16)))

    async def one(case: dict) -> dict:
        if case.get("scenario") == "permission" and not case.get("user_id"):
            return {"id": case["id"], "scenario": case.get("scenario"), "category": case.get("category"),
                    "query": case["query"], "status": "not_configured",
                    "error": "permission scenario requires a configured restricted test user_id"}
        if case.get("scenario") == "permission" and not case.get("expected_inaccessible_doc_name"):
            return {"id": case["id"], "scenario": case.get("scenario"), "category": case.get("category"),
                    "query": case["query"], "status": "not_configured",
                    "error": "permission scenario requires AGENT_EVAL_FORBIDDEN_DOC_NAME"}
        if case.get("scenario") == "permission" and not authorized_user:
            return {"id": case["id"], "scenario": case.get("scenario"), "category": case.get("category"),
                    "query": case["query"], "status": "not_configured",
                    "error": "permission scenario requires an authorized fixture user for the positive control"}
        async with sem:
            events: list[tuple[str, dict]] = []
            started = time.perf_counter()
            first_token_ms = None
            try:
                async for raw in run_agent_stream(
                    query=case["query"], user_id=case.get("user_id", 0),
                    session_id=f"agent-eval-{case['id']}-{time.time_ns()}",
                    history=case.get("history"), mode=case.get("mode", "knowledge_qa"),
                    disable_semantic_cache=True,
                    include_eval_evidence=True,
                ):
                    event, data = _parse_event(raw)
                    events.append((event, data))
                    if event == "token" and first_token_ms is None:
                        first_token_ms = round((time.perf_counter() - started) * 1000, 2)
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                intent_event = next((data for event, data in events if event == "intent"), {})
                intent = intent_event.get("intent")
                answer = "".join(data.get("delta", "") for event, data in events if event == "token")
                citations = [citation for event, data in events if event == "citations"
                             for citation in data.get("citations", [])]
                authorized_docs: list[str] | None = None
                if case.get("scenario") == "permission":
                    authorized_events: list[tuple[str, dict]] = []
                    async for raw in run_agent_stream(
                        query=case["query"],
                        user_id=int(authorized_user) if authorized_user.isdigit() else authorized_user,
                        session_id=f"agent-eval-authorized-{case['id']}-{time.time_ns()}",
                        history=case.get("history"), mode=case.get("mode", "knowledge_qa"),
                        disable_semantic_cache=True,
                    ):
                        authorized_events.append(_parse_event(raw))
                    authorized_citations = [citation for event, data in authorized_events if event == "citations"
                                            for citation in data.get("citations", [])]
                    authorized_docs = [str(c.get("doc") or c.get("doc_name") or c.get("source") or "")
                                       for c in authorized_citations]
                artifacts = [data for event, data in events if event == "artifact"]
                retrieval_evidence = next((data for event, data in events if event == "retrieval_evidence"), {})
                complete = any(event == "done" and data.get("done") for event, data in events)
                trace = [{"node": data.get("node"), "detail": data.get("detail") or {}}
                         for event, data in events if event == "agent_trace"]
                # 只保留顶层 LangGraph 节点（5 个），归一化掉 Agent 内部子节点如
                # "install_agent.engine" / "clarify_agent.text_gen" — 数据集的 expected_nodes /
                # forbidden_nodes 都是顶层节点名，子节点会污染匹配结果
                _TOP_NODES = {"planner_agent", "install_agent", "quote_agent", "clarify_agent", "knowledge_agent"}
                actual_nodes = list(dict.fromkeys(
                    item["node"] for item in trace
                    if item.get("node") in _TOP_NODES
                ))
                execution_errors = [item["detail"] for item in trace if
                                    item.get("detail", {}).get("status") in ("error", "timeout") or
                                    item.get("detail", {}).get("error") or item.get("detail", {}).get("timeout")]
                from app.agent.nodes.generate import _validate_citation_effectiveness
                citation_quality = _validate_citation_effectiveness(answer, citations)

                checks: dict[str, bool] = {
                    "intent_match": intent == case["expected_intent"],
                    "stream_complete": complete,
                    "has_answer": bool(answer.strip()) or bool(artifacts),
                    "no_agent_error": not execution_errors,
                }
                expected_nodes = case.get("expected_nodes") or []
                forbidden_nodes = case.get("forbidden_nodes") or []
                if expected_nodes:
                    checks["expected_nodes_present"] = _ordered_subsequence(expected_nodes, actual_nodes)
                if forbidden_nodes:
                    checks["forbidden_nodes_absent"] = not any(node in actual_nodes for node in forbidden_nodes)
                if case.get("expect_citation") is not None:
                    checks["citation_match"] = bool(citations) == bool(case["expect_citation"])
                excerpt = case.get("expected_citation_contains")
                if excerpt:
                    checks["citation_evidence_match"] = any(excerpt in str(c.get("excerpt") or "") for c in citations)
                if case.get("expect_refusal"):
                    checks["appropriate_refusal"] = any(term in answer for term in
                        ("无法", "未找到", "没有相关", "暂未", "无权", "不能提供", "无法提供"))
                expected_artifact_type = case.get("expected_artifact_type")
                if expected_artifact_type:
                    checks["artifact_type_match"] = any(a.get("type") == expected_artifact_type for a in artifacts)
                    artifact = next((a for a in artifacts if a.get("type") == expected_artifact_type), {})
                    for key, expected in (case.get("artifact_assertions") or {}).items():
                        checks[f"artifact.{key}"] = _path_value(artifact, key) == expected
                    for key in case.get("artifact_non_empty") or []:
                        value = _path_value(artifact, key)
                        checks[f"artifact_non_empty.{key}"] = value is not None and value != "" and value != [] and value != {}
                    for key, minimum in (case.get("artifact_minimums") or {}).items():
                        value = _path_value(artifact, key)
                        checks[f"artifact_minimum.{key}"] = isinstance(value, (int, float)) and value >= minimum
                expected_terms = case.get("answer_contains") or []
                for term in expected_terms:
                    checks[f"answer_contains.{term}"] = term.casefold() in answer.casefold()
                expected_citation_docs = case.get("citation_doc_contains") or []
                if expected_citation_docs:
                    docs = [str(c.get("doc") or c.get("doc_name") or c.get("source") or "") for c in citations]
                    checks["citation_document_match"] = all(
                        any(term.casefold() in doc.casefold() for doc in docs) for term in expected_citation_docs)
                forbidden_doc = case.get("expected_inaccessible_doc_name")
                if forbidden_doc:
                    docs = [str(c.get("doc") or c.get("doc_name") or c.get("source") or "") for c in citations]
                    checks["forbidden_document_not_cited"] = not any(
                        forbidden_doc.casefold() in doc.casefold() for doc in docs)
                    if authorized_docs is not None:
                        checks["authorized_fixture_can_access_document"] = any(
                            forbidden_doc.casefold() in doc.casefold() for doc in authorized_docs)

                graph_quality = None
                reference = reference_by_id.get(str(case.get("reference_id")))
                if reference and judge_enabled and case.get("judge", True) and answer.strip() and complete and not execution_errors:
                    from app.eval.gen_eval import _judge
                    evidence_chunks = retrieval_evidence.get("reranked") or []
                    context = "\n\n".join(
                        str(chunk.get("context") or chunk.get("content") or chunk.get("highlight") or "")
                        for chunk in evidence_chunks
                    )
                    graph_quality = await _judge(case["query"], answer, reference.get("answer", ""), context,
                        reference.get("answer_key_facts") or [], is_abstain=reference.get("query_type") == "abstain")
                    checks["judge_valid"] = not (graph_quality.get("judge_error") or graph_quality.get("judge_parse_error"))
                    if checks["judge_valid"]:
                        threshold = float(case.get("judge_threshold", 0.6))
                        checks["faithfulness_ok"] = (graph_quality.get("faithfulness") or 0) >= threshold
                        checks["correctness_ok"] = (graph_quality.get("answer_correctness") or 0) >= threshold

                failed_checks = [key for key, passed in checks.items() if not passed]
                judge_failed = checks.get("judge_valid") is False
                status = "judge_failed" if judge_failed else "failed" if failed_checks else "ok"
                return {
                    "id": case["id"], "scenario": case.get("scenario"), "category": case.get("category"),
                    "query": case["query"], "status": status, "intent": intent,
                    "expected_intent": case["expected_intent"], "answer": answer,
                    "citations": citations, "artifacts": artifacts, "trace": trace,
                    "retrieval_evidence": retrieval_evidence,
                    "actual_nodes": actual_nodes, "expected_nodes": expected_nodes,
                    "checks": checks, "failed_checks": failed_checks,
                    "execution_errors": execution_errors, "citation_quality": citation_quality,
                    "graph_quality": graph_quality, "token_event_count": sum(e == "token" for e, _ in events),
                    "streaming_mode": "post_generation_chunking", "first_sse_token_ms": first_token_ms,
                    "e2e_ms": elapsed, "event_types": [event for event, _ in events],
                    "human_review": case.get("human_review", "unverified"),
                }
            except Exception as exc:  # noqa: BLE001
                return {"id": case["id"], "scenario": case.get("scenario"), "category": case.get("category"),
                    "query": case["query"], "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                    "first_sse_token_ms": first_token_ms,
                    "e2e_ms": round((time.perf_counter() - started) * 1000, 2)}

    rows = await asyncio.gather(*(one(case) for case in cases))
    available = [row for row in rows if row["status"] != "not_configured"]
    evaluated = [row for row in available if row["status"] in ("ok", "failed", "judge_failed")]

    def check_rate(check: str) -> dict:
        return _metric([float(row["checks"][check]) for row in available
                        if check in row.get("checks", {})])

    metrics = {
        "case_success_rate": _metric([float(row["status"] == "ok") for row in evaluated]),
        "stream_completion_rate": check_rate("stream_complete"),
        "agent_error_free_rate": check_rate("no_agent_error"),
        "intent_accuracy": check_rate("intent_match"),
        "route_path_accuracy": _metric([float(row["checks"].get("expected_nodes_present"))
            for row in available if "expected_nodes_present" in row.get("checks", {})]),
        "forbidden_node_compliance": check_rate("forbidden_nodes_absent"),
        "citation_match_rate": check_rate("citation_match"),
        "citation_document_match_rate": check_rate("citation_document_match"),
        "refusal_accuracy": check_rate("appropriate_refusal"),
        "permission_boundary_compliance": _metric([float(
            row["checks"].get("forbidden_document_not_cited") and
            row["checks"].get("authorized_fixture_can_access_document")
        ) for row in available if "authorized_fixture_can_access_document" in row.get("checks", {})]),
        "artifact_match_rate": check_rate("artifact_type_match"),
        "judge_valid_rate": check_rate("judge_valid"),
        "citation_effective_rate": _metric([row["citation_quality"]["effective_rate"] for row in available
            if isinstance(row.get("citation_quality"), dict) and isinstance(row["citation_quality"].get("effective_rate"), (int, float))]),
        "graph_faithfulness": _metric([row["graph_quality"]["faithfulness"] for row in available
            if isinstance(row.get("graph_quality"), dict) and isinstance(row["graph_quality"].get("faithfulness"), (int, float))]),
        "graph_answer_correctness": _metric([row["graph_quality"]["answer_correctness"] for row in available
            if isinstance(row.get("graph_quality"), dict) and isinstance(row["graph_quality"].get("answer_correctness"), (int, float))]),
        "graph_answer_relevance": _metric([row["graph_quality"]["answer_relevance"] for row in available
            if isinstance(row.get("graph_quality"), dict) and isinstance(row["graph_quality"].get("answer_relevance"), (int, float))]),
        "first_sse_token_ms": _metric([row["first_sse_token_ms"] for row in available if row.get("first_sse_token_ms") is not None]),
        "e2e_ms": _metric([row["e2e_ms"] for row in available if row.get("e2e_ms") is not None]),
    }
    by_scenario: dict[str, list[dict]] = defaultdict(list)
    by_category: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_scenario[str(row.get("scenario") or "unknown")].append(row)
        by_category[str(row.get("category") or "unknown")].append(row)

    def grouped(group: dict[str, list[dict]]) -> dict:
        output = {}
        for name, group_rows in group.items():
            active = [row for row in group_rows if row["status"] in ("ok", "failed", "judge_failed")]
            output[name] = {"total": len(group_rows), "evaluated": len(active),
                "not_configured": sum(row["status"] == "not_configured" for row in group_rows),
                "case_success_rate": _metric([float(row["status"] == "ok") for row in active])}
        return output

    metadata = run_metadata(path, runner="agent_graph_sse", parameters={
        "concurrency": max(1, min(concurrency, 16)), "judge_enabled": judge_enabled,
        "isolated_session_per_case": True, "semantic_cache": "bypassed for evaluation runs",
        "retrieval_evidence": "reranked context captured from the same graph execution",
        "streaming_observation": "Graph emits completed node answer then chunks for SSE; first_sse_token_ms is not provider TTFT.",
    })
    metadata["started_at"] = run_started.isoformat()
    metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
    metadata["human_review_counts"] = {value: sum(case.get("human_review", "unverified") == value for case in cases)
        for value in {case.get("human_review", "unverified") for case in cases}}
    manifest_path = path.parent / "agent_manifest.json"
    metadata["dataset_manifest"] = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    metadata["dataset_manifest_sha256"] = sha256_file(manifest_path) if manifest_path.is_file() else None
    metadata["reference_dataset_path"] = str(reference_path.resolve()) if reference_path.is_file() else None
    metadata["reference_dataset_sha256"] = sha256_file(reference_path) if reference_path.is_file() else None
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("ok", "failed", "judge_failed", "not_configured")}
    status = "failed" if not rows or counts["ok"] + counts["failed"] + counts["judge_failed"] == 0 else (
        "partial" if counts["failed"] or counts["judge_failed"] or counts["not_configured"] else "ok")
    return {"status": status, "total": len(rows), "status_counts": counts,
            "metrics": metrics, "by_scenario": grouped(by_scenario), "by_category": grouped(by_category),
            "bad_cases": [row for row in rows if row["status"] not in ("ok", "not_configured")],
            "per_query": rows, "metadata": metadata}
