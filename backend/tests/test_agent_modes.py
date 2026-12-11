from __future__ import annotations

import json

import pytest
import pytest_asyncio

from app.agent.graph import run_agent_stream
from app.agent.services.slot_parser import extract_tool_slots
from app.core.sse import format_sse


@pytest_asyncio.fixture(autouse=True)
async def _agent_modes_test_db():
    """确保测试库表存在 + 幂等灌入报价测试所需的种子产品（AEV-7K ¥5998）。

    run_agent_stream 不经过 client 夹具，必须自行 init_db；否则 quote_agent
    查询 biz_product 会抛 OperationalError，被 _make_agent_node 吞成“处理出错”。
    """
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal, init_db
    from app.models.db.product import Product

    await init_db()
    async with AsyncSessionLocal() as db:
        exists = await db.scalar(select(Product).where(Product.sku == "AEV-7K"))
        if not exists:
            db.add(Product(
                sku="AEV-7K", name="AEV-7K 交流充电桩", category="交流桩",
                price=5998.00, status=1,
            ))
            await db.commit()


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


def _mock_knowledge_pipeline(monkeypatch, answer: str, intent: str = "knowledge_qa", confidence: float = 0.9):
    """让知识路径测试确定化、快速：mock planner 意图分类 + retrieve/rerank/generate。

    真实知识链路依赖 ES / Embedding（本环境阿里云欠费会降级，慢且输出不稳定），
    契约测试只需验证“路由到 knowledge + 产出知识式回答”这一约定。
    groundedness 已改为在 generate 之后执行（校验最终 answer），这里一并 mock 掉避免真实 LLM 调用。
    """
    from app.agent.agents import planner_agent
    from app.agent.nodes import generate, groundedness, rerank, retrieve

    async def fake_classify(query, history=None, active_intent="", last_missing_slots=None):
        return {"intent": intent, "confidence": confidence, "is_slot_fill": False, "reason": "mock"}

    async def fake_retrieve(state):
        return {"retrieved_chunks": [], "trace": state.get("trace", [])}

    async def fake_rerank(state):
        return {"reranked_chunks": [], "relevance_passed": False, "trace": state.get("trace", [])}

    async def fake_generate(state):
        return {"answer": answer, "citations": [], "trace": state.get("trace", [])}

    async def fake_groundedness(state):
        return {
            "groundedness_score": 1.0, "groundedness_passed": True, "groundedness_method": "mock",
            "trace": [{"node": "groundedness", "detail": {"score": 1.0, "passed": True, "method": "mock", "duration_ms": 1.0}}],
        }

    monkeypatch.setattr(planner_agent, "llm_intent_classify_with_history", fake_classify)
    monkeypatch.setattr(retrieve, "retrieve_node", fake_retrieve)
    monkeypatch.setattr(rerank, "rerank_node", fake_rerank)
    monkeypatch.setattr(generate, "generate_node", fake_generate)
    monkeypatch.setattr(groundedness, "groundedness_node", fake_groundedness)


@pytest.mark.asyncio
async def test_knowledge_mode_does_not_autoroute_parking_price_to_quote(monkeypatch):
    """知识问句式的“多少钱”不应被规则劫持到 quote；应走 knowledge RAG 链路。"""
    from app.agent.agents import planner_agent
    from app.agent.nodes import generate, groundedness, rerank, retrieve

    seen = {"retrieve": False}

    async def fake_classify(query, history=None, active_intent="", last_missing_slots=None):
        return {"intent": "knowledge_qa", "confidence": 0.9, "is_slot_fill": False, "reason": "mock"}

    async def fake_retrieve(state):
        seen["retrieve"] = True
        return {"retrieved_chunks": [{"content": "停车费按知识库制度执行。", "score": 0.9}], "trace": state.get("trace", [])}

    async def fake_rerank(state):
        return {
            "reranked_chunks": [{"content": "停车费按知识库制度执行。", "doc": "员工指引", "score": 0.9}],
            "relevance_passed": True,
            "trace": state.get("trace", []),
        }

    async def fake_generate(state):
        return {"answer": "停车费用请以员工指引为准。", "citations": [], "trace": state.get("trace", [])}

    async def fake_groundedness(state):
        return {
            "groundedness_score": 1.0, "groundedness_passed": True, "groundedness_method": "mock",
            "trace": [{"node": "groundedness", "detail": {"score": 1.0, "passed": True, "method": "mock", "duration_ms": 1.0}}],
        }

    monkeypatch.setattr(planner_agent, "llm_intent_classify_with_history", fake_classify)
    monkeypatch.setattr(retrieve, "retrieve_node", fake_retrieve)
    monkeypatch.setattr(rerank, "rerank_node", fake_rerank)
    monkeypatch.setattr(generate, "generate_node", fake_generate)
    monkeypatch.setattr(groundedness, "groundedness_node", fake_groundedness)

    events = await _collect("停车多少钱一个月？", "knowledge_qa")

    assert seen["retrieve"]
    assert any(event == "token" and "停车费用" in data.get("delta", "") for event, data in events)
    assert any(
        event == "agent_trace" and data.get("detail", {}).get("intent") == "knowledge_qa"
        for event, data in events
    )


@pytest.mark.asyncio
async def test_install_eval_requests_all_required_facts_when_missing():
    """缺事实时 install 路径追问变压器容量。

    当前契约：安装评估基于变压器 kVA 模型；旧的“电表容量/车位/物业/接地”四要素模型已移除。
    """
    events = await _collect("帮我做安装评估", "install_eval")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "变压器容量" in text


@pytest.mark.asyncio
async def test_order_query_falls_back_to_knowledge_when_no_number(monkeypatch):
    """order_query 能力已从 canonical intent 移除 → 订单查询走 knowledge 兜底，不再追问订单号工具。"""
    _mock_knowledge_pipeline(
        monkeypatch, "订单进度请通过奥能充电 App「历史订单」或官方客服渠道查询。",
    )
    events = await _collect("帮我查一下订单进度", "order_query")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "订单" in text
    assert any(
        event == "agent_trace" and data.get("detail", {}).get("intent") == "knowledge_qa"
        for event, data in events
    )


@pytest.mark.asyncio
async def test_order_query_with_number_does_not_fabricate_status(monkeypatch):
    """给了订单号也不会伪造配送状态；当前契约下订单查询走 knowledge 兜底。"""
    _mock_knowledge_pipeline(
        monkeypatch, "知识库暂无此订单的进度信息，请通过官方渠道查询。",
    )
    events = await _collect("帮我查订单 BJ20261119001 的进度", "order_query")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "订单" in text
    assert "设备配送中" not in text  # 不再伪造订单状态
    assert any(
        event == "agent_trace" and data.get("detail", {}).get("intent") == "knowledge_qa"
        for event, data in events
    )


@pytest.mark.asyncio
async def test_quote_mode_uses_selected_tool_and_parsed_product_quantity():
    """已知 SKU + 数量 → 直接报价；明细含型号与台数，合计金额 = 5998 × 2 = 11996。"""
    events = await _collect("AEV-7K 2台", "quote")
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "AEV-7K" in text
    assert "× 2 台" in text
    assert "¥11,996" in text
    assert any(
        event == "agent_trace" and data.get("detail", {}).get("intent") == "quote"
        for event, data in events
    )


@pytest.mark.asyncio
async def test_quote_mode_can_fill_missing_slot_from_direct_clarification_followup():
    """多轮澄清：上一轮已给 SKU（AEV-7K）、本轮只补数量（2台）→ 合并历史槽位生成报价。"""
    history = [
        {"role": "user", "content": "AEV-7K"},
        {"role": "assistant", "content": "请补充以下信息：\n- 购买数量（台/套）"},
    ]
    events = await _collect("2台", "quote", history=history)
    text = "".join(data.get("delta", "") for event, data in events if event == "token")

    assert "AEV-7K" in text
    assert "× 2 台" in text
    assert "¥11,996" in text


def test_tool_slot_parser_handles_plain_quantity_and_negative_install_facts():
    """quote 解析纯型号+数量；install_eval 电表容量来自 kVA（7kW 是桩功率不计入），负向事实正确识别。"""
    quote_slots = extract_tool_slots("quote", "AEV-7K\n2")
    install_slots = extract_tool_slots(
        "install_eval", "变压器 700kVA，固定车位，物业不许可且没有可靠接地"
    )

    assert quote_slots["product_model"] == "AEV-7K"
    assert quote_slots["quantity"] == 2
    assert install_slots["meter_capacity_kw"] == 700   # 电表容量从 kVA 提取（当前契约）
    assert install_slots["parking_type"] == "fixed"
    assert install_slots["has_property_permit"] is False
    assert install_slots["has_grounding"] is False
