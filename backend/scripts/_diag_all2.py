import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    result = await run_agent_eval(limit=20, concurrency=1, judge_enabled=False)
    for q in result.get("per_query", []):
        sid = q.get("id", "")
        status = q.get("status", "")
        if status == "passed":
            print(f"  ✅ {sid}")
        else:
            print(f"  ❌ {sid} — status={status}, intent={q.get('intent')}, actual={q.get('actual_nodes')}")
            checks = q.get("checks", {})
            for name, detail in checks.items():
                if isinstance(detail, dict):
                    res = detail.get("result", "")
                    ev = str(detail.get("evidence", ""))[:300]
                    print(f"     {name}: {res} | {ev}")
                elif isinstance(detail, str):
                    print(f"     {name}: {detail}")

asyncio.run(main())
