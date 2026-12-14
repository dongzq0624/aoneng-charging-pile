import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.agent.graph import build_compiled_graph
    from langchain_core.messages import HumanMessage

    g = build_compiled_graph()
    config = {"configurable": {"thread_id": "test-diag"}}
    initial = {
        "messages": [HumanMessage(content="我有40个车位，装120kW直流桩，变压器1000kVA，能装多少台？")],
        "history": [],
        "trace": [],
    }

    planner_seen = False
    intent_detail = None
    trace_collected = []

    try:
        async for node_updates in g.astream(initial, stream_mode="updates", config=config):
            for node_name, state_dict in node_updates.items():
                print(f"\n=== node={node_name} ===")
                if not isinstance(state_dict, dict):
                    print(f"  (非 dict)")
                    continue
                print(f"  state keys: {list(state_dict.keys())}")

                if node_name == "planner_agent":
                    planner_seen = True
                    intent_detail = state_dict.get("intent_detail", {})
                    print(f"  ✅ PLANNER! intent_detail={json.dumps(intent_detail, ensure_ascii=False)[:300]}")

                # 看 trace 累积
                if "trace" in state_dict:
                    t = state_dict["trace"]
                    names = [e.get("node") if isinstance(e, dict) else str(e) for e in t]
                    trace_collected.extend(t)
                    print(f"  trace entries: {names}")

    except Exception as e:
        import traceback
        traceback.print_exc()

    print(f"\n\n=== 结果 ===")
    print(f"planner_agent 被 LangGraph 发出: {planner_seen}")
    if intent_detail:
        print(f"intent_detail: {json.dumps(intent_detail, ensure_ascii=False, indent=2)}")
    print(f"最终 trace 累积数: {len(trace_collected)}")
    if trace_collected:
        print(f"trace nodes: {[e.get('node') if isinstance(e, dict) else str(e) for e in trace_collected]}")

asyncio.run(main())
