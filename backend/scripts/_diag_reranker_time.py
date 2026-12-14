"""模拟生产场景：12 candidates 分批推理，看每批耗时和总耗时。"""
import sys, time, asyncio
sys.path.insert(0, ".")

from FlagEmbedding import FlagReranker
print("=== 加载模型 use_fp16=False ===")
t0 = time.time()
m = FlagReranker("models/bge-reranker-large", use_fp16=False)
print(f"  加载完成 elapsed={time.time()-t0:.2f}s\n")

query = "充电桩安装需要什么条件"
docs = [
    "本产品安装需三相五线制电源、独立电表",
    "推荐安装在通风干燥、避免阳光直射的场所",
    "安装前请确认电表容量不小于40A",
    "如需固定车位请提前与物业沟通车位使用权",
    "壁挂式充电桩建议安装高度1.2-1.5米",
    "落地式充电桩需预留不小于60cm×60cm的地面空间",
    "接地电阻应小于4欧姆",
    "距离易燃易爆物品至少5米",
    "电缆截面积建议不小于6平方毫米",
    "请使用原厂配套的漏电保护开关",
    "安装完成后需进行绝缘电阻测试",
    "保修期内请保留安装凭证以备售后服务",
]
batch_size = 5
n = len(docs)
total_batches = (n + batch_size - 1) // batch_size

print(f"=== 推理 {n} candidates，分 {total_batches} 批（每批 {batch_size} pairs）===")
all_scores = []
t_start = time.time()
for bi in range(total_batches):
    s = bi * batch_size
    e = min(s + batch_size, n)
    pairs = [[query, docs[i]] for i in range(s, e)]
    t0 = time.time()
    scores = m.compute_score(pairs, normalize=True)
    dt = time.time() - t0
    if isinstance(scores, (int, float)):
        scores = [scores]
    all_scores.extend(scores)
    pairs_count = e - s
    print(f"  batch {bi+1}/{total_batches}: {pairs_count} pairs → {dt:.2f}s ({dt/pairs_count*1000:.0f}ms/pair)")

total = time.time() - t_start
print(f"\n总推理耗时: {total:.2f}s  (超时阈值: 15s/batch, 12s 总上限)")
print(f"{'⚠️  会超时！' if total > 15 else '✅ 不会超时'}")
print(f"\n各分数: {[round(s,3) for s in all_scores]}")
