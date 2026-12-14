import asyncio, sys
sys.path.insert(0, ".")
async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 用 agent-overview 的原始查询口径模拟（含 flow 过滤）
        r = await db.execute(text(
            "SELECT agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace IS NOT NULL "
            "AND DATE(created_at) = CURDATE() LIMIT 2000"
        ))
        rows = r.fetchall()
        print(f"=== agent-overview 原始查询: {len(rows)} 条 ===")

        # 看看 agent_trace 在 DB 里到底是 str 还是 list
        import json
        from app.api.v1.rag_observability import _extract_trace_metrics
        rag_count = agent_count = 0
        for (trace_raw,) in rows:
            # DB 里存的是 JSON 字符串还是已经反序列化？
            trace = trace_raw if isinstance(trace_raw, list) else json.loads(trace_raw) if isinstance(trace_raw, str) else []
            if not trace:
                continue
            flow = _extract_trace_metrics(trace).get("flow", "")
            if flow == "知识问答(RAG)":
                rag_count += 1
            elif flow in ("容量评估", "报价", "容量评估+报价", "澄清追问"):
                agent_count += 1
            else:
                print(f"  other flow={flow}")

        print(f"\n  rag_count={rag_count}")
        print(f"  agent_count={agent_count}")
        print(f"  agent-overview message_count 应该返回: {agent_count}")

asyncio.run(main())
