import json, sys, asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.graph import run_agent_stream
from app.eval.agent_eval import run_agent_eval

async def main():
    # 跑单条 ea_02 看详细结果
    result = await run_agent_eval(limit=3, concurrency=1, judge_enabled=False)
    for q in result.get("per_query", []):
        sid = q.get("id", "")
        if sid != "ea_02_intent_route_quote":
            continue
        print(f"\n=== {sid} ===")
        print(f"  status: {q.get('status')}")
        print(f"  intent: {q.get('intent')}")
        print(f"  actual_nodes: {q.get('actual_nodes')}")
        print(f"  checks:")
        for name, detail in q.get("checks", {}).items():
            if isinstance(detail, dict):
                print(f"    {name}: {detail.get('result')} — {detail.get('evidence', '')[:200]}")
            else:
                print(f"    {name}: {detail}")

asyncio.run(main())
