import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace IS NOT NULL AND agent_trace != '' "
            "ORDER BY id DESC LIMIT 15"
        ))
        rows = r.fetchall()
        print(f"有 agent_trace 的消息 {len(rows)} 条\n")

        planner_count = 0
        for msg_id, trace_str in rows:
            try:
                trace = json.loads(trace_str) if isinstance(trace_str, str) else trace_str
            except: trace = []
            nodes = [(t.get("node"), t.get("detail", {})) for t in trace if isinstance(t, dict)]
            print(f"msg_id={msg_id}")
            for node, detail in nodes:
                if node == "planner_agent":
                    planner_count += 1
                    print(f"  ✅ planner_agent  detail keys={list(detail.keys())}")
                    print(f"     intent={detail.get('intent')}  confidence={detail.get('confidence')}")
                    print(f"     intent_detail={json.dumps(detail, ensure_ascii=False)[:200]}")
                else:
                    print(f"  {node}")
            print()

        print(f"\n共 {planner_count} 条含 planner_agent")

asyncio.run(main())
