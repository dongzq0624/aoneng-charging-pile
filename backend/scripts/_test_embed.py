"""Direct embed timing - is model hot or still loading?"""
import asyncio, time, sys
sys.path.insert(0, ".")

async def main():
    from app.llm.embedding import embed

    print("[TEST] embed 1 text...", flush=True)
    t0 = time.time()
    vecs = await embed(["充电桩安装规范问答手册 44kW 交流桩电缆截面"])
    t1 = time.time()
    print(f"  ✅ embed 1 text: {t1-t0:.3f}s → {len(vecs[0])} dims", flush=True)

    print("[TEST] embed 32 texts (batch)...", flush=True)
    texts = [f"充电桩技术参数 {i}" for i in range(32)]
    t2 = time.time()
    vecs = await embed(texts)
    t3 = time.time()
    print(f"  ✅ embed 32: {t3-t2:.3f}s → {len(vecs)} vectors", flush=True)

    print(f"\nPer-vector: {(t3-t2)/32*1000:.1f}ms", flush=True)

asyncio.run(main())
