"""检查 DB 里最近的 agent_graph_sse 记录的数据完整性。"""
import sys, json, asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.database import AsyncSessionLocal
from app.models.db.rag_eval import RagEvalResult
from sqlalchemy import select

async def main():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(RagEvalResult).where(RagEvalResult.remark.like("%Agent%")).order_by(RagEvalResult.id.desc()).limit(5)
        )).scalars().all()
        
        for row in rows:
            print(f"\n=== #{row.id} ({row.created_at}) remark={row.remark} ===")
            rj = row.result_json or {}
            ae = rj.get("agent_evaluation") or {}
            print(f"  ae.status = {ae.get('status')}")
            print(f"  result_json keys: {list(rj.keys())}")
            print(f"  agent_evaluation keys: {list(ae.keys())}")
            
            # 检查完整 JSON 可序列化
            try:
                s = json.dumps(ae, default=str, ensure_ascii=False)
                print(f"  ✅ agent_evaluation JSON ok ({len(s)} chars)")
            except Exception as e:
                print(f"  ❌ agent_evaluation JSON FAIL: {e}")
            
            # 检查关键字段
            metrics = ae.get("metrics") or {}
            for key in ["case_success_rate", "intent_accuracy", "route_path_accuracy"]:
                v = metrics.get(key)
                if isinstance(v, dict):
                    print(f"    metrics.{key}.mean = {v.get('mean')!r}")
                else:
                    print(f"    metrics.{key} = {v!r}")
            
            # 检查 by_scenario / by_category
            bs = ae.get("by_scenario") or {}
            bc = ae.get("by_category") or {}
            print(f"  by_scenario keys: {list(bs.keys())}")
            print(f"  by_category keys: {list(bc.keys())}")
            
            per_query = ae.get("per_query") or []
            print(f"  per_query count: {len(per_query)}")
            
            status_counts = ae.get("status_counts")
            print(f"  status_counts: {status_counts}")

asyncio.run(main())
