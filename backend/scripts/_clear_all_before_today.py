"""删除 2026-12-11 之前的所有 RAG 质量相关记录。"""
import asyncio, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    CUTOFF = "2026-12-11 00:00:00"

    async with AsyncSessionLocal() as db:
        RAG_URLS = "(url LIKE '/api/chat%' OR url LIKE '/api/agent%' OR url LIKE '/api/rag%' OR url LIKE '/api/knowledge%')"

        print("=== Before (created_at / request_time < 2026-12-11) ===")
        for t, c in [("chat_message","created_at"),("rag_eval_result","created_at"),("sys_dashboard_stat","created_at")]:
            r = await db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE {c} < '{CUTOFF}'"))
            print(f"  {t}: {r.scalar()}")
        r = await db.execute(text(f"SELECT COUNT(*) FROM sys_api_log WHERE request_time < '{CUTOFF}' AND {RAG_URLS}"))
        print(f"  sys_api_log (RAG paths): {r.scalar()}")

        print("\n=== Deleting ===")
        await db.execute(text(f"DELETE FROM chat_message WHERE created_at < '{CUTOFF}'")); print("  ✅ chat_message")
        await db.execute(text(f"DELETE FROM rag_eval_result WHERE created_at < '{CUTOFF}'")); print("  ✅ rag_eval_result")
        await db.execute(text(f"DELETE FROM sys_api_log WHERE request_time < '{CUTOFF}' AND {RAG_URLS}")); print("  ✅ sys_api_log (RAG paths)")
        await db.execute(text(f"DELETE FROM sys_dashboard_stat WHERE created_at < '{CUTOFF}'")); print("  ✅ sys_dashboard_stat")
        await db.commit()

        print("\n=== After ===")
        for t, c in [("chat_message","created_at"),("rag_eval_result","created_at"),("sys_dashboard_stat","created_at")]:
            r = await db.execute(text(f"SELECT COUNT(*) FROM {t} WHERE {c} < '{CUTOFF}'"))
            print(f"  {t}: {r.scalar()}")
        r = await db.execute(text(f"SELECT COUNT(*) FROM sys_api_log WHERE request_time < '{CUTOFF}' AND {RAG_URLS}"))
        print(f"  sys_api_log (RAG paths): {r.scalar()}")

        print("\n✅ 清理完成。保留了 2026-12-11 及之后的数据。")

asyncio.run(main())
