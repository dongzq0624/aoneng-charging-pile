import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace, artifacts, created_at FROM chat_message "
            "WHERE role='assistant' AND DATE(created_at) = CURDATE() "
            "AND (agent_trace IS NOT NULL AND agent_trace != '') "
            "ORDER BY id DESC LIMIT 8"
        ))
        rows = r.fetchall()
        print(f"今日 {len(rows)} 条有 trace\n")

        for msg_id, trace_str, artifacts_str, ts in rows:
            try:
                trace = json.loads(trace_str) if isinstance(trace_str, str) else trace_str
            except: trace = []
            try:
                artifacts = json.loads(artifacts_str) if artifacts_str else []
            except: artifacts = []

            nodes = [(t.get("node"), list((t.get("detail") or {}).keys())) if isinstance(t, dict) else (str(t), []) for t in trace]
            print(f"msg_id={msg_id} ts={ts}")
            print(f"  nodes: {[n[0] for n in nodes]}")
            for node, keys in nodes:
                print(f"    {node}: keys={keys}")
                d = trace[[t.get("node") for t in trace].index(node)].get("detail", {}) if isinstance(trace[[t.get("node") for t in trace].index(node)], dict) else {}
                if isinstance(d, dict):
                    for k in d:
                        v = d[k]
                        if isinstance(v, str) and len(v) > 60: v = v[:60] + "..."
                        print(f"      {k} = {v}")

            print(f"  artifacts count = {len(artifacts)}")
            for a in artifacts:
                if isinstance(a, dict):
                    print(f"    artifact keys = {list(a.keys())[:6]}")
            print()

asyncio.run(main())
