"""Clear today's RAG retrieval quality problem records (fixed column names)."""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        print("=== Before ===")
        for t in ["chat_message", "rag_eval_result", "sys_api_log", "sys_dashboard_stat"]:
            col = "created_at" if t != "sys_api_log" else "request_time"
            cnt = await db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE DATE({col}) = CURDATE()"))
            print(f"  {t} today: {cnt.scalar()} rows")

        print("\n=== Deleting ===")

        await db.execute(text("DELETE FROM chat_message WHERE DATE(created_at) = CURDATE()"))
        print("  ✅ chat_message")

        await db.execute(text("DELETE FROM rag_eval_result WHERE DATE(created_at) = CURDATE()"))
        print("  ✅ rag_eval_result")

        await db.execute(text(
            "DELETE FROM sys_api_log WHERE DATE(request_time) = CURDATE() "
            "AND (url LIKE '%/chat%' OR url LIKE '%/agent%' OR url LIKE '%/knowledge%')"
        ))
        print("  ✅ sys_api_log (RAG paths)")

        # Dashboard stat cache — just reset so observability API recalculates on next fetch
        await db.execute(text("DELETE FROM sys_dashboard_stat WHERE stat_key LIKE '%rag%' OR stat_key LIKE '%observ%'"))
        print("  ✅ sys_dashboard_stat (RAG cache)")

        await db.commit()

        print("\n=== After ===")
        for t in ["chat_message", "rag_eval_result", "sys_api_log", "sys_dashboard_stat"]:
            col = "created_at" if t != "sys_api_log" else "request_time"
            cnt = await db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE DATE({col}) = CURDATE()"))
            print(f"  {t} today: {cnt.scalar()} rows")

        print("\n✅ 清除完成。刷新观测面板即可重新开始测试。")

asyncio.run(main())
