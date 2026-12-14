import asyncio, sys
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 看 knowledge_agent（RAG 旁路）有没有 planner_agent
        r = await db.execute(text(
            "SELECT id, agent_trace, created_at FROM chat_message "
            "WHERE role='assistant' AND agent_trace LIKE '%planner_agent%' "
            "ORDER BY id DESC LIMIT 5"
        ))
        rows = r.fetchall()
        print(f"含 planner_agent 的消息 {len(rows)} 条")
        for msg_id, trace_str, ts in rows:
            print(f"  msg_id={msg_id} ts={ts}")

        # 看 RAG 消息（knowledge_agent）的 trace 结构
        r2 = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace LIKE '%knowledge_agent%' "
            "ORDER BY id DESC LIMIT 3"
        ))
        rows2 = r2.fetchall()
        print(f"\nRAG(knowledge_agent) 消息 {len(rows2)} 条")
        for msg_id, trace_str in rows2:
            import json
            try:
                trace = json.loads(trace_str)
                nodes = [t.get("node") if isinstance(t, dict) else str(t) for t in trace]
                print(f"  msg_id={msg_id}  nodes={nodes}")
            except: pass

asyncio.run(main())
