import sys, asyncio, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.eval.agent_eval import run_agent_eval

async def main():
    result = await run_agent_eval(concurrency=2, judge_enabled=False)
    # 模拟 rag_eval.py API 层的保存逻辑
    api_result = {"status": result.get("status"), "evaluation_type": "agent_graph_sse",
                  "agent_evaluation": result}
    print(f"status={result.get('status')}, total={result.get('total')}")
    print(f"metrics keys: {list(result.get('metrics', {}).keys())}")
    print(f"metadata keys: {list(result.get('metadata', {}).keys())}")
    
    # 尝试完整 JSON 序列化
    try:
        serialized = json.dumps(api_result, default=str, ensure_ascii=False)
        print(f"\n✅ JSON 序列化成功，大小 {len(serialized)} 字符")
    except TypeError as e:
        print(f"\n❌ JSON 序列化失败: {e}")
        # 找出哪个字段不能序列化
        def walk(obj, path=""):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    walk(v, f"{path}.{k}")
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{path}[{i}]")
            elif not isinstance(obj, (str, int, float, bool, type(None))):
                try:
                    json.dumps(obj)
                except TypeError:
                    print(f"  BAD: {path} = {type(obj).__name__}: {repr(obj)[:200]}")
        walk(api_result)

asyncio.run(main())
