"""对比阿里云正常 vs 欠费时 RAG 各阶段耗时。

拉两类数据：
  1. 欠费前的老消息（msg_id < 1950，2026-12-10 及更早）——阿里云应该正常
  2. 当前欠费消息（msg_id >= 1970，今天修复前）——阿里云欠费 + reranker bug 跳过本地
"""
import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        # 欠费前：拉 msg_id < 1950 有 knowledge_agent trace 的
        old = await db.execute(text(
            "SELECT id, created_at, agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace LIKE '%knowledge_agent%' AND id < 1950 "
            "ORDER BY id DESC LIMIT 8"
        ))
        # 欠费后：拉最近的
        new = await db.execute(text(
            "SELECT id, created_at, agent_trace FROM chat_message "
            "WHERE role='assistant' AND agent_trace LIKE '%knowledge_agent%' AND id >= 1970 "
            "ORDER BY id ASC LIMIT 8"
        ))

        def parse(row):
            tid, t, trace = row
            if isinstance(trace, bytes): trace = trace.decode('utf-8')
            if not trace: return None
            trace = json.loads(trace)
            top = {}  # node → duration（去重取 max）
            subs = {}
            groundedness_ms = 0
            for e in trace:
                if not isinstance(e, dict): continue
                node = e.get("node", "?")
                d = e.get("detail") or {}
                dur = d.get("duration_ms")
                if not isinstance(dur, (int, float)): continue
                dur = round(float(dur), 1)
                is_top = isinstance(node, str) and node.endswith("_agent") and "status" in d
                if is_top:
                    top[node] = max(top.get(node, 0), dur)
                elif node == "groundedness":
                    groundedness_ms += dur
                else:
                    subs[node] = subs.get(node, 0) + dur
            e2e = sum(top.values())
            ret = subs.get("retrieve", 0)
            rr = subs.get("rerank", 0)
            gen = subs.get("generate", 0)
            return {
                "id": tid, "time": str(t)[:16], "e2e": e2e,
                "retrieve": ret, "rerank": rr, "generate": gen,
                "groundedness": groundedness_ms, "top_nodes": list(top.keys()),
            }

        print("=" * 100)
        print("场景 A：阿里云正常（欠费前老数据）")
        print("-" * 100)
        old_rows = [parse(r) for r in old.fetchall()]
        old_rows = [r for r in old_rows if r]
        if old_rows:
            for r in old_rows:
                pct_e2e = r['e2e']
                print(f"  msg_id={r['id']}  {r['time']}")
                print(f"    e2e={r['e2e']:.0f}ms  retrieve={r['retrieve']:.0f}ms  rerank={r['rerank']:.0f}ms  "
                      f"generate={r['generate']:.0f}ms  groundedness={r['groundedness']:.0f}ms")
            avg = lambda k: sum(r[k] for r in old_rows) / len(old_rows)
            print(f"  --- AVERAGE (n={len(old_rows)}) ---")
            print(f"    e2e={avg('e2e'):.0f}ms  retrieve={avg('retrieve'):.0f}ms  rerank={avg('rerank'):.0f}ms  "
                  f"generate={avg('generate'):.0f}ms  groundedness={avg('groundedness'):.0f}ms")
        else:
            print("  (欠费前无数据)")

        print()
        print("=" * 100)
        print("场景 B：阿里云欠费（今天修复前，reranker bug 跳过本地）")
        print("-" * 100)
        new_rows = [parse(r) for r in new.fetchall()]
        new_rows = [r for r in new_rows if r]
        if new_rows:
            for r in new_rows:
                print(f"  msg_id={r['id']}  {r['time']}")
                print(f"    e2e={r['e2e']:.0f}ms  retrieve={r['retrieve']:.0f}ms  rerank={r['rerank']:.0f}ms  "
                      f"generate={r['generate']:.0f}ms  groundedness={r['groundedness']:.0f}ms")
            avg = lambda k: sum(r[k] for r in new_rows) / len(new_rows)
            print(f"  --- AVERAGE (n={len(new_rows)}) ---")
            print(f"    e2e={avg('e2e'):.0f}ms  retrieve={avg('retrieve'):.0f}ms  rerank={avg('rerank'):.0f}ms  "
                  f"generate={avg('generate'):.0f}ms  groundedness={avg('groundedness'):.0f}ms")
        else:
            print("  (暂无数据)")

asyncio.run(main())
