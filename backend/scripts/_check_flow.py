import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from app.api.v1.rag_observability import _extract_trace_metrics
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message WHERE agent_trace IS NOT NULL ORDER BY id DESC LIMIT 20"
        ))
        rows = r.fetchall()
        print(f"=== chat_message (agent_trace 非空) 共 {len(rows)} 条 ===\n")

        flows = {}
        for msg_id, trace_json in rows:
            trace = json.loads(trace_json)
            m = _extract_trace_metrics(trace)
            flow = m["flow"]
            flows[flow] = flows.get(flow, 0) + 1
            top_score = m.get("top_score", "N/A")
            e2e_ms = m.get("e2e_ms", 0)
            print(f"msg_id={msg_id}  flow={flow}  top_score={top_score}  e2e_ms={e2e_ms:.0f}ms")

        print(f"\n=== 分流汇总（正确口径）===")
        for f, c in sorted(flows.items(), key=lambda x: -x[1]):
            print(f"  {f}: {c}")

asyncio.run(main())
