import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace, created_at FROM chat_message "
            "WHERE role='assistant' AND DATE(created_at) = CURDATE() "
            "AND (agent_trace IS NOT NULL AND agent_trace != '') "
            "ORDER BY id DESC LIMIT 10"
        ))
        rows = r.fetchall()
        print(f"今日有 agent_trace 的消息 {len(rows)} 条\n")

        for msg_id, trace_str, ts in rows:
            try:
                trace = json.loads(trace_str) if isinstance(trace_str, str) else trace_str
            except:
                print(f"msg_id={msg_id} parse fail")
                continue
            conf = None
            intent = None
            for t in trace:
                if isinstance(t, dict) and t.get("node") == "planner_agent":
                    d = t.get("detail", {})
                    # Try both field names
                    conf = d.get("confidence")
                    intent = d.get("intent")
                    print(f"msg_id={msg_id} ts={ts}")
                    print(f"  trace detail keys = {list(d.keys())}")
                    print(f"  intent = {intent}  confidence = {conf}  intent_confidence = {d.get('intent_confidence')}")
                    print()
                    break
            else:
                print(f"msg_id={msg_id} ts={ts}  没有 planner_agent 节点！trace nodes = {[t.get('node') if isinstance(t, dict) else t for t in trace]}")
                print()

asyncio.run(main())
