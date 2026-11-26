from __future__ import annotations

import json

import pytest

from app.agent.graph import _extract_tool_slots, run_agent_stream
from app.core.sse import format_sse


def _events(raw_events: list[str]) -> list[tuple[str, dict]]:
    parsed = []
    for raw in raw_events:
        event = "message"
        data = {}
        for line in raw.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        parsed.append((event, data))
    return parsed


async def _collect(query: str, mode: str, history: list[dict] | None = None) -> list[tuple[str, dict]]:
    return _events([event async for event in run_agent_stream(query, mode=mode, history=history)])


@pytest.mark.asyncio
async def test_knowledge_mode_does_not_autoroute_parking_price_to_quote(monkeypatch):
    from app.agent.nodes import generate, rerank, retrieve

    seen = {"retrieve": False}

    async def fake_retrieve(state):
        seen["retrieve"] = True
        return {"retrieved_chunks": [{"content": "停车费按知识库制度执行。", "score": 0.9}], "trace": state["trace"]}

    async def fake_rerank(state):
        return {
            "reranked_chunks": [{"content": "停车费按知识库制度执行。", "doc": "员工指引", "score": 0.9}],
            "relevance_passed": True,
            "trace": state["trace"],
        }

    async def fake_stream_generate(state):
        state["answer"] = "停车费用请以员工指引为准。"
        state["citations"] = []
        yield state["answer"]

    monkeypatch.setattr(retrieve, "retrieve_node", fake_retrieve)
    monkeypatch.setattr(rerank, "rerank_node", fake_rerank)
    monkeypatch.setattr(generate, "stream_generate_node", fake_stream_generate)

    events = await _collect("停车多少钱一个月？", "knowledge_qa")

    assert seen["retrieve"]
    assert any(event == "token" and "停车费用" in data.get("delta", "") for event, data in events)
    assert any(event == "agent_trace" and data.get("detail", {}).get("intent") == "knowledge_qa" for event, data in events)


@pytest.mark.asyncio
async def test_install_eval_requests_all_required_facts_when_missing():
    events = await _collect("帮我做安装评估", "install_eval")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "电表容量" in text
    assert "固定或租赁固定车位" in text
    assert "物业是否许可" in text
    assert "可靠接地" in text


@pytest.mark.asyncio
async def test_order_query_requires_order_number():
    events = await _collect("帮我查一下订单进度", "order_query")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "提供订单号" in text
    assert not any(event == "agent_trace" and data.get("node") == "tool_call" for event, data in events)


@pytest.mark.asyncio
async def test_order_query_calls_tool_when_number_is_provided():
    events = await _collect("帮我查订单 BJ20261119001 的进度", "order_query")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "BJ20261119001" in text
    assert "设备配送中" in text
    assert any(event == "agent_trace" and data.get("node") == "tool_call" for event, data in events)


@pytest.mark.asyncio
async def test_quote_mode_uses_selected_tool_and_parsed_product_quantity():
    events = await _collect("AEV-7K 2台", "quote")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "AEV-7K × 2 台" in text
    assert "¥5,998.00" in text
    assert any(event == "agent_trace" and data.get("node") == "tool_call" for event, data in events)


@pytest.mark.asyncio
async def test_quote_mode_can_fill_missing_slot_from_direct_clarification_followup():
    history = [
        {"role": "user", "content": "AEV-7K"},
        {"role": "assistant", "content": "请补充以下信息：\n- 购买数量（台/套）"},
    ]
    events = await _collect("2台", "quote", history=history)
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "AEV-7K × 2 台" in text
    assert "¥5,998.00" in text


def test_tool_slot_parser_handles_plain_quantity_and_negative_install_facts():
    quote_slots = _extract_tool_slots("quote", "AEV-7K\n2")
    install_slots = _extract_tool_slots(
        "install_eval", "7kW，固定车位，物业不许可且没有可靠接地"
    )

    assert quote_slots["product_model"] == "AEV-7K"
    assert quote_slots["quantity"] == 2
    assert install_slots["meter_capacity_kw"] == 7
    assert install_slots["parking_type"] == "fixed"
    assert install_slots["has_property_permit"] is False
    assert install_slots["has_grounding"] is False
