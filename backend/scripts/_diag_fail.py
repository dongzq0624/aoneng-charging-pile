import sys, asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    result = await run_agent_eval(limit=20, concurrency=1, judge_enabled=False)
    for q in result.get("per_query", []):
        sid = q.get("id", "")
        if sid not in ("ea_02_intent_route_quote", "ea_04_intent_edge_case_ambiguous"):
            continue
        status = q.get("status", "")
        if status == "passed":
            continue
        print(f"\n=== {sid} (status={status}) ===")
        print(f"  intent={q.get('intent')}, actual_nodes={q.get('actual_nodes')}")
        print(f"  traces={q.get('trace')}")
        print(f"  artifacts_count={len(q.get('artifacts', []))}")
        for a in q.get('artifacts', []):
            print(f"    artifact type={a.get('type')}, keys={list(a.keys())}")
        print(f"  checks:")
        for name, detail in q.get("checks", {}).items():
            if isinstance(detail, dict):
                res = detail.get("result", "")
                ev = str(detail.get("evidence", ""))[:500]
                print(f"    {name}: {res}")
                if ev:
                    print(f"      evidence: {ev}")
            elif isinstance(detail, str):
                print(f"    {name}: {detail}")

asyncio.run(main())
