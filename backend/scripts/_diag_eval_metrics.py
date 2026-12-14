"""跑一条 RAG eval 并打印完整响应，看检索侧 metrics 是 None 还是 0 还是缺字段。"""
import asyncio, sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

async def main():
    from app.eval.evaluation import run_rag_evaluation

    result = await run_rag_evaluation(limit=5, concurrency=4)
    ret = result.get("retrieval", {})
    gen = result.get("generation", {})
    rm = ret.get("metrics", {})
    gm = gen.get("metrics", {})

    print("=== Retrieval ===")
    print("  status:", ret.get("status"))
    print("  total:", ret.get("total"))
    print("  bad_cases:", len(ret.get("bad_cases", [])))
    print("  metrics:", json.dumps(rm, indent=2, ensure_ascii=False))

    print("\n=== Generation ===")
    print("  status:", gen.get("status"))
    print("  total:", gen.get("total"))
    print("  bad_cases:", len(gen.get("bad_cases", [])))
    print("  metrics:", json.dumps(gm, indent=2, ensure_ascii=False))

    # 检查数据库保存时用的字段
    recall_at_1 = rm.get("recall_at_1")
    mrr = rm.get("mrr")
    print(f"\n=== Fields to persist ===")
    print(f"  recall_at_1 = {recall_at_1}  type={type(recall_at_1).__name__}")
    print(f"  mrr = {mrr}  type={type(mrr).__name__}")

asyncio.run(main())
