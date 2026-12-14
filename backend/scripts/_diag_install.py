import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        r = await db.execute(text(
            "SELECT id, agent_trace FROM chat_message WHERE DATE(created_at)=CURDATE() AND agent_trace IS NOT NULL "
        ))
        rows = r.fetchall()
        print(f"今日共 {len(rows)} 条 agent_trace 消息\n")

        for msg_id, trace_json in rows:
            trace = json.loads(trace_json) if isinstance(trace_json, str) else trace_json
            install_nodes = [n for n in trace if isinstance(n, dict) and n.get("node") == "install_agent"]
            install_val_nodes = [n for n in trace if isinstance(n, dict) and n.get("node") == "install_agent.validate"]
            if install_nodes or install_val_nodes:
                print(f"msg_id={msg_id}:")
                for i, n in enumerate(trace):
                    if isinstance(n, dict):
                        print(f"  [{i}] node={n.get('node')}  detail_keys={list((n.get('detail') or {}).keys())}")
                print(f"  install_agent 出现次数: {len(install_nodes)}  install_agent.validate 出现次数: {len(install_val_nodes)}")
                for j, n in enumerate(install_nodes):
                    d = n.get("detail") or {}
                    print(f"  install_agent[{j}]: capacity_ok={d.get('capacity_ok')} n_max={d.get('n_max')} mode={d.get('mode')}")
                print()

asyncio.run(main())
