import asyncio, sys, json
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from app.api.v1.rag_observability import _extract_trace_metrics
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 查今日所有 agent_trace 消息的 flow 分布
        r = await db.execute(text(
            "SELECT id, agent_trace, created_at FROM chat_message "
            "WHERE agent_trace IS NOT NULL AND DATE(created_at) = CURDATE() "
            "ORDER BY id DESC"
        ))
        rows = r.fetchall()
        print(f"=== 今日 chat_message (agent_trace 非空) 共 {len(rows)} 条 ===\n")

        flows = {}
        agent_msg_ids = []
        for msg_id, trace_json, ts in rows:
            trace = json.loads(trace_json)
            m = _extract_trace_metrics(trace)
            flow = m["flow"]
            flows[flow] = flows.get(flow, 0) + 1
            if flow != "知识问答(RAG)":
                agent_msg_ids.append(msg_id)
            print(f"  msg_id={msg_id}  flow={flow}  at={ts}")

        print(f"\n=== 分流汇总 ===")
        for f, c in sorted(flows.items(), key=lambda x: -x[1]):
            print(f"  {f}: {c}")

        if agent_msg_ids:
            print(f"\n=== 清理 {len(agent_msg_ids)} 条 Agent 流程消息 ===")
            ids_str = ",".join(str(i) for i in agent_msg_ids)
            await db.execute(text(f"DELETE FROM chat_message WHERE id IN ({ids_str})"))
            await db.execute(text(
                "DELETE FROM sys_api_log WHERE DATE(request_time) = CURDATE() "
                "AND (url LIKE '/api/chat%' OR url LIKE '/api/agent%')"
            ))
            await db.commit()
            print("✅ Agent 观测看板数据已清。")
        else:
            print("\n✅ Agent 观测看板已为空（无 install/quote/clarify 流程消息）。")

asyncio.run(main())
