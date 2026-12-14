"""知识问答生成质量评测 — RAGAS 风格三指标（方案 10.1 的生成侧补齐）。

对每条样本跑完整 RAG 生成链路（retrieve → generate_node），得到 LLM 实际回答，
再用 LLM judge 对三指标打分。复用 sample.json 的 answer 字段作为参考答案。

三指标：
- faithfulness（忠实度）：回答是否忠于检索上下文（防幻觉）
- answer_relevance（答案相关性）：回答是否切题
- answer_correctness（答案正确性）：回答 vs 参考答案的语义一致性

与 run_eval.py（纯检索召回评估）互补：run_eval 评"文档找没找到"，本模块评"答案答没答对"。

手动执行：
    cd backend && uv run python -m app.eval.gen_eval
    或：uv run python -m app.eval.gen_eval --limit 10 --dataset app/eval/dataset/sample.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)

DATASET_DIR = Path(__file__).parent / "dataset"
RESULTS_DIR = Path(__file__).parent / "results"

# 并发上限：生成质量评测每条含 retrieve + generate + judge 共 2-3 次 LLM 调用。
# trigger_eval 入口已做 Milvus 预加载，这里提到 8 可显著缩短总耗时；
# LLM judge 单次调用 ≤ 3s，DeepSeek QPS 上限足够，不会限流。
_CONCURRENCY = 8

JUDGE_PROMPT = """你是一名严格的 RAG 回答质量评测专家。请基于以下信息，从三个维度给"模型回答"打分（每个维度 0.0-1.0，保留 1 位小数）。

【用户问题】
{query}

【检索到的上下文片段（知识库原文）】
{context}

【模型回答】
{answer}

【答案关键事实点（必须覆盖的要点，共 {fact_count} 个）】
{key_facts}

【参考答案（仅供辅助参考，不要直接对比措辞，以关键事实点为基准）】
{reference}

---- 三个维度的判定规则 ---

1. faithfulness（忠实度）—— 核心防幻觉指标
   判定：模型回答中的每条事实陈述，是否都能在【上下文片段】中找到依据？
   - 逐条审视模型回答：子结论、数值、因果关系、分类、故障码含义、产品型号
   - 在上下文中找不到依据的陈述 → 编造/幻觉
   - 得分 = 有依据的事实条数 / 模型回答的事实总条数
   - 回答说"知识库暂无相关信息"且上下文确实也没有 → faithfulness=1.0
   - 回答说"暂无"但上下文明明有相关内容 → faithfulness=0.0（遗漏信息也算幻觉）
   - 如果 context 为空（知识库确实没有答案）且模型瞎编内容 → faithfulness=0.0（最严重的幻觉）

2. answer_relevance（答案相关性）
   判定：模型回答是否直接、切题地回答了【用户问题】？
   - 主旨围绕 query = 切题
   - 答非所问 / 扯别的 = 不切题
   - context 为空且模型诚实说"暂无" → 给 0.8（诚实且态度正确，但没提供新信息）
   - context 为空且模型瞎编 → 给 0.0（严重跑题）

3. answer_correctness（答案正确性）—— 关键事实点覆盖率
   判定：【模型回答】覆盖了多少个【答案关键事实点】？
   - 逐条检查 {fact_count} 个关键事实点（编号 1 到 {fact_count}），看模型回答里是否有对应表述
   - 返回覆盖的事实点编号列表 facts_covered，如 [1, 3, 5] 表示覆盖了第 1、3、5 个
   - 得分 = 覆盖数 / {fact_count}
   - 数值、术语、产品型号必须精确（如"120kW"≠"100kW"，"IP65"≠"IP54"，"AN-ACE1-7K-W"≠"7kW 桩"）
   - 若某关键事实点需要数值计算/推导，模型答的结论正确也算覆盖
   - 模型回答有 faithfulness 问题（编造事实）→ correctness 上限 = faithfulness 得分（但如果覆盖点本身没编造，不受影响）
   - context 为空（知识库无答案）→ correctness 不适用（返回 facts_covered=[]，correctness=1.0 表示"正确拒答"）

【重要】facts_covered 数组必须返回实际覆盖的事实点编号（从 1 开始），不要凭空猜测。
如果 {fact_count}=0（无关键事实点），返回 facts_covered=[]，correctness=1.0。

只输出一个 JSON 对象，不要输出任何其他文字或 markdown 代码块：
{{"faithfulness": 0.0, "answer_relevance": 0.0, "answer_correctness": 0.0, "facts_covered": []}}
"""

def _parse_judge_json(text: str) -> dict:
    """从 LLM 输出中提取三指标 + facts_covered，容忍 markdown / 前后缀 / 缺失字段。

    Returns:
        {"faithfulness": float, "answer_relevance": float, "answer_correctness": float, "facts_covered": list[int]}
    """
    text = (text or "").strip()
    m = re.search(r"\{[^{}]*\"faithfulness\"[^{}]*\}", text, re.DOTALL)
    if not m:
        m = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if m:
        text = m.group(0)
    parse_error = False
    try:
        data = json.loads(text)
    except Exception:
        parse_error = True
        data = {}
    if not isinstance(data, dict) or any(key not in data for key in (
        "faithfulness", "answer_relevance", "answer_correctness", "facts_covered"
    )):
        parse_error = True

    def _num(key: str, default: float = 0.0) -> float:
        if key in data:
            try:
                return max(0.0, min(1.0, float(data[key])))
            except (TypeError, ValueError):
                pass
        mm = re.search(rf"\"{key}\"\s*:\s*([\d.]+)", text)
        return max(0.0, min(1.0, float(mm.group(1)))) if mm else default

    def _facts_covered() -> list[int]:
        fc = data.get("facts_covered", [])
        if isinstance(fc, list):
            result = []
            for v in fc:
                try:
                    result.append(int(v))
                except (TypeError, ValueError):
                    pass
            return result
 # 正则兜底：找 [1, 3, 5] 类数组
        mm = re.search(r'"facts_covered"\s*:\s*\[([^\]]*)\]', text)
        if mm:
            return [int(x) for x in re.findall(r"\d+", mm.group(1))]
        return []

    return {
        "faithfulness": _num("faithfulness"),
        "answer_relevance": _num("answer_relevance"),
        "answer_correctness": _num("answer_correctness"),
        "facts_covered": _facts_covered(),
        "judge_parse_error": parse_error,
    }

async def _generate_answer(query: str) -> tuple[str, list[dict]]:
    """跑完整 RAG 生成链路（retrieve fast_mode=False → generate_node），返回 (answer, chunks)。"""
    from app.rag.pipeline import retrieve
    from app.agent.nodes.generate import generate_node

    chunks = await retrieve(query, top_k=5, fast_mode=False)
    state = {
        "query": query,
        "intent": "knowledge_qa",
        "reranked_chunks": chunks,
        "relevance_passed": True,
        "history": [],
    }
    try:
        result = await generate_node(state)
    except Exception as exc:  # noqa: BLE001
        logger.warning("generate 失败: %s", type(exc).__name__)
        result = {}
    return (result.get("answer") or "").strip(), chunks

def _build_context(chunks: list[dict], max_chars: int = 3000) -> str:
    """拼接 top chunks 内容作为 judge 的检索上下文。"""
    parts = []
    for c in chunks[:3]:
        src = c.get("doc") or c.get("source") or "未知文档"
        parts.append(f"来源:{src}\n{c.get('content', '')[:500]}")
    return "\n\n".join(parts)[:max_chars]

async def _judge(query: str, answer: str, reference: str, context: str,
                 key_facts: list[str] | None = None,
                 is_abstain: bool = False) -> dict:
    """LLM judge 一次调用打三指标 + facts_covered。

    abstain 类型（知识库确实没有答案）特殊处理：
      - faithfulness: context 空且模型拒答 → 1.0；context 空且模型瞎编 → 0.0
      - answer_relevance: context 空且拒答 → 0.8；瞎编 → 0.0
      - answer_correctness: 跳过（无 key_facts 可评）→ 1.0 neutral
    """
    from app.llm.langchain_llm import langchain_chat_with_fallback

 # abstain 类型：直接返回固定值，跳过 LLM 调用（快 + 确定性）
    if is_abstain:
        context_empty = not context or context.strip() in ("(空)", "")
        answer_short = (answer or "").strip()[:50]
        if context_empty:
            if any(k in answer_short for k in ["暂无", "没有", "未提及", "无相关"]):
 # 诚实拒答
                return {"faithfulness": 1.0, "answer_relevance": 0.8,
                        "answer_correctness": 1.0, "facts_covered": [],
                        "_abstain": True}
            else:
 # 瞎编
                return {"faithfulness": 0.0, "answer_relevance": 0.0,
                        "answer_correctness": 0.0, "facts_covered": [],
                        "_abstain": True}
 # context 意外有内容（可能 Milvus 脏数据）→ 降级为常规 judge
        logger.debug("abstain 样本意外有 context，降级常规 judge")

 # ===== answer_key_facts 优先；没有则从 reference 做简化 key_facts =====
    if key_facts:
        fact_text = "\n".join(f"  {i+1}) {f}" for i, f in enumerate(key_facts))
        fact_count = len(key_facts)
    else:
 # 旧版 schema 兜底：用 reference 的首句做一个 fact
        fact_text = f"  1) {reference[:80]}" if reference else "  (无)"
        fact_count = 1 if reference else 0

    prompt = JUDGE_PROMPT.format(
        query=query, context=context or "(空)", answer=answer or "(空)",
        reference=reference or "(空)",
        key_facts=fact_text, fact_count=max(fact_count, 1),
    )
    try:
        resp = await langchain_chat_with_fallback(
            [{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=300,  # 加 tokens 确保 facts_covered 数组能输出
            timeout=30.0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("judge LLM 失败: %s", type(exc).__name__)
        return {"faithfulness": 0.0, "answer_relevance": 0.0,
                "answer_correctness": 0.0, "facts_covered": [],
                "judge_error": f"{type(exc).__name__}: {exc}"}
    result = _parse_judge_json(resp)
    result["judge_raw_response"] = (resp or "")[:5000]
    if is_abstain:
        result["_abstain"] = True
    return result

async def run_gen_eval(
    dataset_path: str | None = None,
    limit: int | None = None,
    verbose: bool = True,
) -> dict:
    """执行完整生成质量评估。

    Returns:
        汇总 dict：metrics（三指标总体均值）+ by_category + per_query + bad_cases
    """
    path = Path(dataset_path) if dataset_path else DATASET_DIR / "sample.json"
    if not path.exists():
        return {"error": f"评估集不存在: {path}"}

    samples = json.loads(path.read_text(encoding="utf-8"))
    if limit:
        samples = samples[:limit]
    logger.info("=== 生成质量评估开始: {} 条样本（并发 {}） ===", len(samples), _CONCURRENCY)

 # 预加载 Milvus，避免 asyncio 并发死锁（同 run_eval.py）
    from app.rag.pipeline import retrieve
    try:
        await retrieve(samples[0].get("query", "preload"), top_k=1, fast_mode=True)
        logger.debug("Milvus 预加载完成")
    except Exception as exc:  # noqa: BLE001
        logger.debug("Milvus 预加载失败（不影响后续）: {}", type(exc).__name__)

    sem = asyncio.Semaphore(_CONCURRENCY)

    async def _one(s: dict) -> dict:
        async with sem:
            qid = s.get("id", "q")
            query = s.get("query", "")
            category = s.get("category", "unknown")
            difficulty = s.get("difficulty", "medium")
            qtype = s.get("query_type", "fact")
            reference = s.get("answer", "") or ""
            key_facts = s.get("answer_key_facts") or []
 # abstain 类型：query_type=abstain 或 relevant_doc_names 为空
            relevant_docs = s.get("relevant_doc_names") or []
            is_abstain = (qtype == "abstain") or (not relevant_docs)

            answer, chunks = await _generate_answer(query)
            context = _build_context(chunks)
 # 收集 chunks 来源
            context_doc_names = [
                c.get("doc") or c.get("source") or c.get("doc_name") or "?"
                for c in chunks[:3]
            ]
            scores = await _judge(query, answer, reference, context, key_facts,
                                  is_abstain=is_abstain)

            row = {
                "id": qid,
                "category": category,
                "difficulty": difficulty,
                "query_type": qtype,
                "query": query[:80],
                "answer": answer[:300],
                "reference": reference[:300],
                "answer_key_facts": key_facts,
                "context_doc_names": context_doc_names,
                "facts_covered": scores.pop("facts_covered", []),
                "is_abstain": is_abstain,
                **scores,  # faithfulness / answer_relevance / answer_correctness / _abstain
            }
            row.pop("_abstain", None)

            if verbose:
                abstain_tag = " [ABSTAIN]" if is_abstain else ""
                logger.info(
                    "[{} {} {}] faith={:.2f} relev={:.2f} correct={:.2f}  {}",
                    qid, difficulty, category.ljust(12),
                    row["faithfulness"], row["answer_relevance"], row["answer_correctness"],
                    query[:40] + abstain_tag,
                )
            return row

    per_query = await asyncio.gather(*(_one(s) for s in samples))

    _KEYS_FAITH = ("faithfulness", "answer_relevance", "answer_correctness")

    def _avg(rows: list[dict], key: str, skip_abstain: bool = False) -> float:
        vals = []
        for r in rows:
            if skip_abstain and r.get("is_abstain"):
                continue
            v = r.get(key)
            if isinstance(v, (int, float)):
                vals.append(v)
        return round(sum(vals) / len(vals), 4) if vals else 0.0

 # 总体均值：faithfulness 和 relevance 全量，correctness 跳过 abstain
    overall = {
        "faithfulness": _avg(per_query, "faithfulness"),
        "answer_relevance": _avg(per_query, "answer_relevance"),
        "answer_correctness": _avg(per_query, "answer_correctness", skip_abstain=True),
    }
 # 统计：参与 correctness 计算的样本数（排除 abstain）
    non_abstain_count = sum(1 for r in per_query if not r.get("is_abstain"))

    per_category: dict[str, list[dict]] = {}
    per_difficulty: dict[str, list[dict]] = {}
    for row in per_query:
        per_category.setdefault(row["category"], []).append(row)
        per_difficulty.setdefault(row["difficulty"], []).append(row)

    def _cat_stats(rows: list[dict]) -> dict:
        n = len(rows)
        na = sum(1 for r in rows if not r.get("is_abstain"))
        return {
            "count": n,
            "non_abstain_count": na,
            "faithfulness": _avg(rows, "faithfulness"),
            "answer_relevance": _avg(rows, "answer_relevance"),
            "answer_correctness": _avg(rows, "answer_correctness", skip_abstain=True),
        }

    category_metrics = {cat: _cat_stats(rows) for cat, rows in per_category.items()}
    difficulty_metrics = {diff: _cat_stats(rows) for diff, rows in per_difficulty.items()}

    logger.info("")
    logger.info("=== 总体生成质量指标（correctness 排除 {} 条 abstain） ===", non_abstain_count)
    for k, v in overall.items():
        logger.info("  {:<20} {:.4f}", k, v)
    logger.info("")
    logger.info("=== 分类指标 ===")
    for cat, m in sorted(category_metrics.items()):
        logger.info(
            "  {:<12} (n={}/correct_n={})  faith={:.2f} relev={:.2f} correct={:.2f}",
            cat, m["count"], m["non_abstain_count"],
            m["faithfulness"], m["answer_relevance"], m["answer_correctness"],
        )
    logger.info("")
    logger.info("=== 难度分层指标 ===")
    for diff in ["easy", "medium", "hard"]:
        m = difficulty_metrics.get(diff)
        if m:
            logger.info(
                "  {:<8} (n={})  faith={:.2f} relev={:.2f} correct={:.2f}",
                diff, m["count"], m["faithfulness"], m["answer_relevance"], m["answer_correctness"],
            )

 # Bad case：排除 abstain；对 abstain 类型单独统计"拒答是否正确"
    bad_cases = [
        {"id": r["id"], "query": r["query"], "category": r["category"],
         "difficulty": r.get("difficulty", "?"),
         "faithfulness": r["faithfulness"], "answer_correctness": r["answer_correctness"],
         "is_abstain": r.get("is_abstain", False),
         "facts_covered": r.get("facts_covered", []),
         "key_facts_count": len(r.get("answer_key_facts", [])),
         "context_doc_names": r.get("context_doc_names", [])}
        for r in per_query
        if not r.get("is_abstain") and (r["faithfulness"] < 0.6 or r["answer_correctness"] < 0.6)
    ]
 # abstain 类型里的 bad case（瞎编）
    abstain_bad = [
        {"id": r["id"], "query": r["query"], "faithfulness": r["faithfulness"]}
        for r in per_query
        if r.get("is_abstain") and r["faithfulness"] < 0.8  # 拒答但 faith<0.8 = 瞎编了
    ]
    logger.info("")
    logger.info("=== BAD CASES (非 abstain，{} 条，faith 或 correct < 0.6) ===", len(bad_cases))
    for bc in bad_cases:
        covered = bc.get("facts_covered", [])
        total = bc.get("key_facts_count", "?")
        ctx = bc.get("context_doc_names", [])
        logger.warning(
            "  ❌ {} [{}] faith={:.2f} correct={:.2f}  facts={}/{}\n      ctx={}",
            bc["id"], bc["query"][:30], bc["faithfulness"], bc["answer_correctness"],
            covered, total, ctx,
        )
    if abstain_bad:
        logger.warning("")
        logger.warning("=== ABSTAIN BAD（知识库无答案但 LLM 瞎编，{} 条） ===", len(abstain_bad))
        for ab in abstain_bad:
            logger.warning("  ❌ {} [{}] faith={:.2f}", ab["id"], ab["query"][:30], ab["faithfulness"])

    return {
        "total": len(per_query),
        "metrics": overall,
        "by_category": category_metrics,
        "by_difficulty": difficulty_metrics,
        "bad_cases": bad_cases,
        "per_query": per_query,
    }

def save_result(result: dict, results_dir: Path | None = None) -> Path:
    """保存评测结果为带时间戳的 JSON，返回保存路径。"""
    import datetime

    out_dir = results_dir or RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = out_dir / f"gen_eval_{ts}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("评测结果已保存: {}", path)
    return path

def load_latest_baseline(results_dir: Path | None = None) -> tuple[str, dict] | None:
    """读取 results 目录下倒数第二个结果作为基线（最新的是刚保存的）。

    Returns:
        (文件名 stem, 结果 dict)；无历史基线时返回 None。
    """
    out_dir = results_dir or RESULTS_DIR
    files = sorted(out_dir.glob("gen_eval_*.json")) if out_dir.exists() else []
    if len(files) < 2:
        return None
    target = files[-2]
    return target.stem, json.loads(target.read_text(encoding="utf-8"))

def print_delta(baseline: tuple[str, dict] | None, current: dict) -> None:
    """打印当前结果 vs 基线的指标变化（Δ）。"""
    if not baseline:
        logger.info("（无历史基线，首次保存）")
        return
    stem, data = baseline
    b = data.get("metrics") or {}
    c = current.get("metrics") or {}
    logger.info("=== 与基线对比（{}，样本 n={}） ===", stem, data.get("total", "?"))
    for k in c:
        if k in b:
            delta = round(c[k] - b[k], 4)
            sign = "+" if delta >= 0 else ""
            logger.info("  {:<20} {:.4f} → {:.4f}  ({}{:.4f})", k, b[k], c[k], sign, delta)

async def run_gen_eval(
    dataset_path: str | None = None,
    limit: int | None = None,
    verbose: bool = True,
) -> dict:
    """Compatibility entry point backed by the same single-retrieval run as the API."""
    from app.eval.evaluation import run_rag_evaluation

    result = await run_rag_evaluation(dataset_path=dataset_path, limit=limit)
    generation = result.get("generation", {})
    generation["metadata"] = result.get("metadata")
    generation["retrieval_metrics"] = (result.get("retrieval") or {}).get("metrics", {})
    return generation


def main() -> None:
    parser = argparse.ArgumentParser(description="知识问答生成质量评测")
    parser.add_argument("--dataset", type=str, default=None, help="评估集路径，默认 app/eval/dataset/sample.json")
    parser.add_argument("--limit", type=int, default=None, help="只跑前 N 条（调试用）")
    parser.add_argument("--save", action="store_true", help="保存结果到 eval/results/（带时间戳）")
    args = parser.parse_args()

    result = asyncio.run(run_gen_eval(dataset_path=args.dataset, limit=args.limit, verbose=True))

    if args.save:
        save_result(result)
        print_delta(load_latest_baseline(), result)

    print("\n=== JSON 摘要 ===")
    summary = {k: v for k, v in result.items() if k != "per_query"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
