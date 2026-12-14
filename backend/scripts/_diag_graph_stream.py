import asyncio, sys, os, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    # 1. 确认后端是否重启过（看最近的 API 请求里有没有 planner_agent trace）
    async with AsyncSessionLocal() as db:
        # 查 agent trace 事件日志——有没有 SSE agent_trace 事件包含 planner_agent
        r = await db.execute(text(
            "SELECT COUNT(*) FROM chat_message WHERE agent_trace LIKE '%planner_agent%'"
        ))
        print(f"全库含 planner_agent 的消息数: {r.fetchone()[0]}")

        # 查最近一条 agent 消息的时间 + trace 节点
        r2 = await db.execute(text(
            "SELECT id, created_at, JSON_LENGTH(agent_trace), agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace IS NOT NULL AND agent_trace != '' "
            "ORDER BY id DESC LIMIT 1"
        ))
        row = r2.fetchone()
        if row:
            msg_id, ts, trace_len, trace_str = row
            try:
                trace = json.loads(trace_str)
                nodes = [t.get("node") for t in trace if isinstance(t, dict)]
                print(f"\n最新消息 msg_id={msg_id} ts={ts}")
                print(f"  trace 条数: {trace_len}, 节点: {nodes}")
            except Exception as e:
                print(f"  trace 解析失败: {e}")

        # 2. 测试 ChatCompletions 的 stream 端点——模拟一条 agent 请求，看 SSE 事件
        print("\n--- 直接测试 graph streaming ---")
        from app.agent.graph import build_agent_graph
        from langchain_core.messages import HumanMessage

        g = build_agent_graph()
        config = {"configurable": {"thread_id": "test-diag-planner"}}
        initial = {
            "messages": [HumanMessage(content="我有40个车位，装120kW直流桩，变压器容量1000kVA，能装多少台？")],
            "history": [],
            "trace": [],
        }
        planner_seen = False
        intent_detail = None
        trace_entries = []
        try:
            async for node_updates in g.astream(initial, stream_mode="updates", config=config):
                for node_name, state_dict in node_updates.items():
                    print(f"  [stream] node_name={node_name}  keys={list(state_dict.keys()) if isinstance(state_dict, dict) else type(state_dict)}")
                    if node_name == "planner_agent":
                        planner_seen = True
                        intent_detail = state_dict.get("intent_detail", {})
                        print(f"    ✅ planner_agent 命中! intent_detail keys={list(intent_detail.keys()) if isinstance(intent_detail, dict) else intent_detail}")
                    # 看 trace 累积
                    if isinstance(state_dict, dict) and "trace" in state_dict:
                        t = state_dict["trace"]
                        print(f"    trace 条目: {[e.get('node') if isinstance(e, dict) else str(e) for e in t]}")
        except Exception as e:
            print(f"  stream 出错: {e}")

        print(f"\nplanner_agent 是否被 LangGraph 发出: {planner_seen}")
        if intent_detail:
            print(f"intent_detail 完整内容: {json.dumps(intent_detail, ensure_ascii=False, indent=2)}")

asyncio.run(main())
