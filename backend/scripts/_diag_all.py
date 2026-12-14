import sys, asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    result = await run_agent_eval(concurrency=2, judge_enabled=False)
    
    total = result.get("total", 0)
    passed = result.get("passed", 0)
    failed = result.get("failed", 0)
    print(f"\n=== Agent Eval: {passed}/{total} passed ({result.get('pass_rate', 0):.1%}) ===")
    
    for q in result.get("per_query", []):
        sid = q.get("id", "")
        status = q.get("status", "")
        if status != "passed":
            failed_reasons = []
            checks = q.get("checks", {})
            for name, detail in checks.items():
                if isinstance(detail, dict) and detail.get("result") != "pass":
                    failed_reasons.append(f"{name}: {detail.get('evidence', detail.get('result'))}")
                elif isinstance(detail, str) and detail != "pass":
                    failed_reasons.append(f"{name}: {detail}")
            print(f"  ❌ {sid} — {status}")
            for r in failed_reasons:
                print(f"     - {r}")
        else:
            print(f"  ✅ {sid}")

asyncio.run(main())
