"""测 embed([query]) 的实际耗时——bge-m3 CPU 推理。"""
import asyncio, sys, time
sys.path.insert(0, ".")

async def main():
    from app.llm.embedding import embed

    # warmup（可能后台已经预热了，但以防万一）
    print("=== Warmup ===")
    t0 = time.time()
    v = await embed(["warmup query"])
    print(f"  warmup done {time.time()-t0:.2f}s  dim={len(v[0])}")

    queries = [
        "有序充电与负荷控制如何接入",
        "充电桩安装需要什么条件",
        "11kW 和 22kW 有什么区别",
        "ANDCE1-240-LC 型号参数",
    ]

    print("\n=== Embed Benchmark ===")
    for q in queries:
        t0 = time.time()
        v = await embed([q])
        dt = time.time() - t0
        print(f"  {dt*1000:.0f}ms  query={q}")

    # 批量 encode 模拟 ingest 场景（之前 ingest 卡住的是 batch）
    print("\n=== Batch encode Benchmark (batch=8) ===")
    batch = ["有序充电接入方案", "负荷控制接线图", "充电站能源管理系统", "充电桩接入电网要求",
             "有序充电控制器", "负荷调控策略", "V2G 放电", "智能配电"]
    t0 = time.time()
    vs = await embed(batch)
    dt = time.time() - t0
    print(f"  batch=8  done in {dt:.2f}s  ({dt/8*1000:.0f}ms/q)")

asyncio.run(main())
