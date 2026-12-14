"""诊断本地 bge-reranker-large 加载失败原因。"""
import sys, time
sys.path.insert(0, ".")

print("=== 1. use_fp16=True (当前) ===")
t0 = time.time()
try:
    from FlagEmbedding import FlagReranker
    m = FlagReranker("models/bge-reranker-large", use_fp16=True)
    print(f"  ✅ 加载成功 elapsed={time.time()-t0:.2f}s")
    s = m.compute_score([["测试查询", "测试文档"]], normalize=True)
    print(f"  ✅ 推理成功 score={s}")
except Exception as e:
    print(f"  ❌ 加载失败: {e} (type={type(e).__name__})")
print()

print("=== 2. use_fp16=False ===")
t0 = time.time()
try:
    from FlagEmbedding import FlagReranker
    m = FlagReranker("models/bge-reranker-large", use_fp16=False)
    print(f"  ✅ 加载成功 elapsed={time.time()-t0:.2f}s")
    s = m.compute_score([["测试查询", "测试文档"]], normalize=True)
    print(f"  ✅ 推理成功 score={s}")
except Exception as e:
    print(f"  ❌ 加载失败: {e} (type={type(e).__name__})")
