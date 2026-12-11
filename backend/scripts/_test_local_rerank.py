"""Reproduce: can bge-reranker-large actually load in-process?"""
import asyncio, sys, time
sys.path.insert(0, ".")

async def main():
    print("[TEST] Loading local bge-reranker-large (first time)...")
    t0 = time.time()
    from FlagEmbedding import FlagReranker
    model = FlagReranker("models/bge-reranker-large", use_fp16=True)
    t1 = time.time()
    print(f"  ✅ Loaded in {t1-t0:.2f}s")

    print("[TEST] compute_score 3 pairs...")
    pairs = [
        ["充电桩额定电压", "额定工作电压 AC 220V"],
        ["充电桩额定电压", "电缆截面 6mm²"],
        ["充电桩额定电压", "额定电流 32A"],
    ]
    t2 = time.time()
    scores = model.compute_score(pairs, normalize=True)
    t3 = time.time()
    print(f"  ✅ {scores} in {t3-t2:.2f}s")

asyncio.run(main())
