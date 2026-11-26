from __future__ import annotations

import asyncio
import json
import threading
import time

import pytest

from app.agent.graph import run_agent_stream
from app.core.sse import PING, with_heartbeat


def _parse_event(raw: str) -> tuple[str, dict]:
    event = "message"
    data = {}
    for line in raw.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data = json.loads(line[5:].strip())
    return event, data


@pytest.mark.asyncio
async def test_knowledge_qa_keeps_route_and_reports_stage_timings(monkeypatch):
    from app.agent.nodes import generate, rerank, retrieve

    async def fake_retrieve(state):
        state["trace"].append({"node": "retrieve", "detail": {"chunks": 1}})
        return {"retrieved_chunks": [{"content": "员工工作时间以制度为准。", "score": 0.9}], "trace": state["trace"]}

    async def fake_rerank(state):
        state["trace"].append({"node": "rerank", "detail": {"passed": True}})
        return {
            "reranked_chunks": [{"content": "员工工作时间以制度为准。", "doc": "员工指引", "score": 0.9}],
            "relevance_passed": True,
            "trace": state["trace"],
        }

    async def fake_stream_generate(state):
        state["trace"].append({"node": "generate", "detail": {"citations": 1}})
        state["answer"] = "请以员工指引中的工作时间安排为准。"
        state["citations"] = []
        yield state["answer"]

    monkeypatch.setattr(retrieve, "retrieve_node", fake_retrieve)
    monkeypatch.setattr(rerank, "rerank_node", fake_rerank)
    monkeypatch.setattr(generate, "stream_generate_node", fake_stream_generate)

    started_at = time.perf_counter()
    events = [_parse_event(raw) async for raw in run_agent_stream("新员工上班时间是什么", mode="knowledge_qa")]
    elapsed_ms = (time.perf_counter() - started_at) * 1000

    trace = {data["node"]: data["detail"] for event, data in events if event == "agent_trace"}
    answer = "".join(data.get("delta", "") for event, data in events if event == "token")
    assert [trace[name]["intent"] for name in ("intent",)] == ["knowledge_qa"]
    assert all(isinstance(trace[name]["duration_ms"], (int, float)) for name in ("retrieve", "rerank", "generate"))
    assert answer == "请以员工指引中的工作时间安排为准。"
    assert elapsed_ms < 1000


@pytest.mark.asyncio
async def test_llm_timeout_returns_existing_fallback(monkeypatch):
    from app.llm import client as llm_client

    class HangingCompletions:
        async def create(self, **kwargs):
            await asyncio.Event().wait()

    class FakeClient:
        chat = type("Chat", (), {"completions": HangingCompletions()})()

    monkeypatch.setattr(llm_client, "_get_client", lambda: FakeClient())
    monkeypatch.setattr(llm_client.settings, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(llm_client, "LLM_REQUEST_TIMEOUT_SECONDS", 0.01)

    with pytest.raises(RuntimeError, match="LLM 调用失败"):
        await llm_client.chat([])


@pytest.mark.asyncio
async def test_llm_stream_yields_provider_deltas(monkeypatch):
    from app.llm import client as llm_client

    class Delta:
        def __init__(self, content):
            self.content = content

    class Choice:
        def __init__(self, content):
            self.delta = Delta(content)

    class Event:
        def __init__(self, content):
            self.choices = [Choice(content)]

    class FakeStream:
        def __aiter__(self):
            async def items():
                yield Event("首段")
                yield Event("尾段")

            return items()

        async def close(self):
            return None

    class Completions:
        async def create(self, **kwargs):
            assert kwargs["stream"] is True
            return FakeStream()

    fake = type("FakeClient", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    monkeypatch.setattr(llm_client, "_get_client", lambda: fake)
    monkeypatch.setattr(llm_client.settings, "DEEPSEEK_API_KEY", "test-key")

    parts = [part async for part in llm_client.stream_chat([])]

    assert parts == ["首段", "尾段"]


@pytest.mark.asyncio
async def test_unavailable_llm_does_not_emit_a_mock_knowledge_answer(monkeypatch):
    from app.agent.nodes import generate
    from app.llm import client as llm_client

    monkeypatch.setattr(llm_client, "_get_client", lambda: None)
    monkeypatch.setattr(llm_client.settings, "DEEPSEEK_API_KEY", "")
    state = {
        "query": "上班时间是什么",
        "relevance_passed": True,
        "reranked_chunks": [
            {"doc": "员工指引", "section": "考勤", "page": 1, "content": "早上九点上班。"}
        ],
        "trace": [],
    }

    answer = "".join([part async for part in generate.stream_generate_node(state)])

    assert answer == "知识库暂无此信息。"
    assert state["answer"] == answer
    assert "mock" not in answer.lower()


@pytest.mark.asyncio
async def test_rerank_fallback_accepts_rewritten_domain_alias_match():
    from app.agent.nodes.rerank import rerank_node

    result = await rerank_node(
        {
            "query": "新员工上班时间是什么",
            "retrieved_chunks": [
                {"content": "新员工工作时间为上午九点。", "score": 0.8}
            ],
            "trace": [],
        }
    )

    assert result["relevance_passed"] is True
    assert result["trace"][-1]["detail"]["mode"] == "term_coverage"


@pytest.mark.asyncio
async def test_sse_heartbeat_is_sent_while_agent_stage_is_waiting():
    async def slow_stream():
        yield "event: start\ndata: {}\n\n"
        await asyncio.sleep(0.04)
        yield "event: done\ndata: {}\n\n"

    events = [event async for event in with_heartbeat(slow_stream(), interval=0.01)]

    assert events[0].startswith("event: start")
    assert events.count(PING) >= 2
    assert any(event.startswith("event: done") for event in events)


@pytest.mark.asyncio
async def test_vector_and_keyword_retrieval_run_concurrently(monkeypatch):
    from app.rag import pipeline
    from app.rag import query_rewrite, reranker
    from app.rag.retrievers import bm25, vector

    started = {}

    async def fake_rewrite(query):
        return [query]

    async def fake_vector(query, top_k):
        started["vector"] = time.perf_counter()
        await asyncio.sleep(0.05)
        return [{"id": "chunk-1", "content": "工作时间以员工指引为准", "score": 0.8}]

    async def fake_bm25(query, top_k):
        started["bm25"] = time.perf_counter()
        await asyncio.sleep(0.05)
        return []

    async def fake_rerank(query, chunks, top_k):
        return chunks[:top_k]

    monkeypatch.setattr(query_rewrite, "rewrite", fake_rewrite)
    monkeypatch.setattr(vector, "vector_search", fake_vector)
    monkeypatch.setattr(bm25, "bm25_search", fake_bm25)
    monkeypatch.setattr(reranker, "rerank", fake_rerank)

    started_at = time.perf_counter()
    chunks = await pipeline.retrieve("新员工上班时间是什么")
    elapsed = time.perf_counter() - started_at

    assert chunks[0]["id"] == "chunk-1"
    assert abs(started["vector"] - started["bm25"]) < 0.025
    assert elapsed < 0.5


@pytest.mark.asyncio
async def test_pipeline_keeps_real_keyword_results_when_vector_fails(monkeypatch):
    from app.rag import pipeline, query_rewrite, reranker
    from app.rag.retrievers import bm25, vector

    async def rewrite(query):
        return [query]

    async def failed_vector(query, top_k):
        raise RuntimeError("Milvus is unavailable")

    async def real_keyword(query, top_k):
        return [{"id": "mysql-parent", "content": "真实索引文本", "score": 1.2}]

    async def no_rerank(query, chunks, top_k):
        return chunks[:top_k]

    monkeypatch.setattr(query_rewrite, "rewrite", rewrite)
    monkeypatch.setattr(vector, "vector_search", failed_vector)
    monkeypatch.setattr(bm25, "bm25_search", real_keyword)
    monkeypatch.setattr(reranker, "rerank", no_rerank)

    results = await pipeline.retrieve("真实问题")

    assert [item["id"] for item in results] == ["mysql-parent"]
    assert "mock" not in results[0].get("doc", "").lower()


@pytest.mark.asyncio
async def test_cross_encoder_scoring_runs_off_event_loop_and_empty_input_skips_load(monkeypatch):
    from app.rag import reranker

    loop_thread_id = threading.get_ident()
    worker_thread_ids = []

    class SlowModel:
        def compute_score(self, pairs, normalize):
            worker_thread_ids.append(threading.get_ident())
            time.sleep(0.05)
            return [0.7, 0.9]

    monkeypatch.setattr(reranker, "_model", SlowModel())
    chunks = [
        {"id": "first", "content": "A", "score": 0.8},
        {"id": "second", "content": "B", "score": 0.6},
    ]
    task = asyncio.create_task(reranker.rerank("query", chunks))
    ticks = 0
    while not task.done():
        ticks += 1
        await asyncio.sleep(0.005)
    ranked = await task

    assert worker_thread_ids and worker_thread_ids[0] != loop_thread_id
    assert ticks >= 2
    assert [chunk["id"] for chunk in ranked] == ["second", "first"]

    def unexpected_model_load():
        raise AssertionError("empty retrieval must not load the cross-encoder")

    monkeypatch.setattr(reranker, "_model", None)
    monkeypatch.setattr(reranker, "_get_model", unexpected_model_load)
    assert await reranker.rerank("query", []) == []


@pytest.mark.asyncio
async def test_slow_cross_encoder_load_uses_existing_order_fallback(monkeypatch):
    from app.rag import reranker

    def slow_model_load():
        time.sleep(0.05)
        return None

    monkeypatch.setattr(reranker, "_model", None)
    monkeypatch.setattr(reranker, "_model_load_task", None)
    monkeypatch.setattr(reranker, "_get_model", slow_model_load)
    monkeypatch.setattr(reranker, "RERANKER_LOAD_TIMEOUT_SECONDS", 0.005)
    chunks = [{"id": "first", "score": 0.8}, {"id": "second", "score": 0.6}]

    started_at = time.perf_counter()
    ranked = await reranker.rerank("query", chunks)
    elapsed = time.perf_counter() - started_at
    await asyncio.sleep(0.06)  # let the shared background loader finish cleanly

    assert ranked == chunks
    assert elapsed < 0.04


@pytest.mark.asyncio
async def test_slow_cross_encoder_scoring_uses_original_retrieval_order(monkeypatch):
    from app.rag import reranker

    class SlowModel:
        def compute_score(self, pairs, normalize):
            time.sleep(0.05)
            return [0.1, 0.99]

    monkeypatch.setattr(reranker, "_model", SlowModel())
    monkeypatch.setattr(reranker, "RERANKER_SCORE_TIMEOUT_SECONDS", 0.005)
    chunks = [
        {"id": "retrieval-first", "score": 0.8},
        {"id": "retrieval-second", "score": 0.6},
    ]

    started_at = time.perf_counter()
    ranked = await reranker.rerank("query", chunks)
    elapsed = time.perf_counter() - started_at
    await asyncio.sleep(0.06)  # let the uninterruptible worker finish

    assert [chunk["id"] for chunk in ranked] == ["retrieval-first", "retrieval-second"]
    assert elapsed < 0.04


@pytest.mark.asyncio
async def test_rag_node_bounds_a_stalled_retrieval(monkeypatch):
    from app.agent.nodes import retrieve
    from app.rag import pipeline

    async def hanging_retrieve(query):
        await asyncio.Event().wait()

    monkeypatch.setattr(pipeline, "retrieve", hanging_retrieve)
    monkeypatch.setattr(retrieve, "RAG_RETRIEVAL_TIMEOUT_SECONDS", 0.01)

    result = await retrieve.retrieve_node({"query": "新员工上班时间是什么", "trace": []})

    assert result["retrieved_chunks"] == []
    assert result["trace"][-1]["detail"]["chunks"] == len(result["retrieved_chunks"])


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["empty", "failure", "timeout"])
async def test_no_retrieval_result_produces_no_knowledge_answer(monkeypatch, scenario):
    from app.agent.nodes import retrieve
    from app.rag import query_rewrite
    from app.rag.retrievers import bm25, vector

    async def rewrite(query):
        return [query]

    async def search(query, top_k):
        if scenario == "failure":
            raise RuntimeError("retrieval unavailable")
        if scenario == "timeout":
            await asyncio.Event().wait()
        return []

    monkeypatch.setattr(query_rewrite, "rewrite", rewrite)
    monkeypatch.setattr(vector, "vector_search", search)
    monkeypatch.setattr(bm25, "bm25_search", search)
    monkeypatch.setattr(retrieve, "RAG_RETRIEVAL_TIMEOUT_SECONDS", 0.01)

    events = [_parse_event(raw) async for raw in run_agent_stream("新员工上班时间是什么")]
    answer = "".join(data.get("delta", "") for event, data in events if event == "token")
    citations = [data["citations"] for event, data in events if event == "citations"]

    assert answer == "知识库暂无此信息。"
    assert citations == [[]]


@pytest.mark.asyncio
async def test_vector_search_bounds_sync_milvus_without_blocking_event_loop(monkeypatch):
    from app.core import milvus
    from app.llm import embedding
    from app.rag.retrievers import vector

    loop_thread_id = threading.get_ident()
    search_thread_ids = []

    def slow_search(query_vec, top_k):
        search_thread_ids.append(threading.get_ident())
        time.sleep(0.05)
        return []

    monkeypatch.setattr(embedding, "embed", lambda texts: asyncio.sleep(0, result=[[0.0, 1.0]]))
    monkeypatch.setattr(milvus, "search_children", slow_search)
    monkeypatch.setattr(vector, "VECTOR_SEARCH_TIMEOUT_SECONDS", 0.005)

    started_at = time.perf_counter()
    with pytest.raises(TimeoutError):
        await vector.vector_search("query")
    elapsed = time.perf_counter() - started_at
    await asyncio.sleep(0.06)  # allow the uninterruptible synchronous client call to exit

    assert search_thread_ids and search_thread_ids[0] != loop_thread_id
    assert elapsed < 0.04


def test_llm_sdk_client_disables_implicit_retries_and_uses_bounded_timeout(monkeypatch):
    import openai

    from app.llm import client as llm_client

    captured = {}

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(openai, "AsyncOpenAI", FakeAsyncOpenAI)
    monkeypatch.setattr(llm_client, "_client", None)

    llm_client._get_client()

    assert captured["timeout"] == llm_client.LLM_REQUEST_TIMEOUT_SECONDS
    assert captured["max_retries"] == 0
