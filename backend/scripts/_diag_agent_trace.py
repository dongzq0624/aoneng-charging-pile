import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 找任意 Agent 流程的消息（install / quote / clarify）
        r = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message "
            "WHERE DATE(created_at) >= CURDATE() - INTERVAL 30 DAY "
            "AND agent_trace IS NOT NULL "
            "ORDER BY id DESC LIMIT 30"
        ))
        rows = r.fetchall()
        print(f"=== 扫描 {len(rows)} 条 agent_trace ===\n")

        # 收集所有出现过的 node 名
        all_nodes = {}
        for msg_id, trace_json in rows:
            trace = json.loads(trace_json) if isinstance(trace_json, str) else trace_json
            for entry in trace:
                if not isinstance(entry, dict): continue
                node = entry.get("node", "?")
                detail = entry.get("detail") or {}
                if node not in all_nodes:
                    all_nodes[node] = set()
                for k in detail.keys():
                    all_nodes[node].add(k)

        print("=== trace 节点 → detail 字段 ===\n")
        for node in sorted(all_nodes.keys()):
            keys = sorted(all_nodes[node])
            print(f"  {node}:")
            for k in keys:
                print(f"    · {k}")

asyncio.run(main())
