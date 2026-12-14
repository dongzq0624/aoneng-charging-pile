"""Reproducibility metadata and simple deterministic confidence intervals."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: str | Path | None) -> str | None:
    if path is None:
        return None
    target = Path(path)
    return hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None


def run_metadata(dataset_path: str | Path | None, *, runner: str, parameters: dict | None = None) -> dict:
    from app.core.config import settings

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True,
                                text=True, timeout=3).stdout.strip()
        code_roots = ["backend/app/eval", "backend/app/agent", "backend/app/rag",
                      "backend/app/llm", "backend/app/core/config.py"]
        worktree = subprocess.run(["git", "diff", "HEAD", "--", *code_roots],
                                  check=True, capture_output=True, timeout=5).stdout
        source_bytes = bytearray(worktree)
        project_root = Path(__file__).resolve().parents[3]
        for relative_root in code_roots:
            root = project_root / relative_root
            sources = [root] if root.is_file() else sorted(root.rglob("*.py")) if root.is_dir() else []
            for source in sources:
                source_bytes.extend(str(source.relative_to(project_root)).encode())
                source_bytes.extend(source.read_bytes())
        evaluator_sha = hashlib.sha256(source_bytes).hexdigest()
        worktree_status = subprocess.run(["git", "status", "--porcelain", "--", *code_roots], check=True, capture_output=True,
                                         text=True, timeout=3).stdout
        dirty = bool(worktree_status)
    except Exception:  # noqa: BLE001
        commit, evaluator_sha, dirty = None, None, None
    config = {
        "chunking": [settings.PARENT_CHUNK_TOKENS, settings.CHILD_CHUNK_TOKENS, settings.CHILD_CHUNK_OVERLAP],
        "top_k": [settings.VECTOR_SEARCH_TOP_K, settings.BM25_SEARCH_TOP_K,
                  settings.PRE_RERANK_TOP_K, settings.RERANK_TOP_K],
        "rrf_weights": [settings.RRF_WEIGHT_MILVUS, settings.RRF_WEIGHT_BM25],
        "embedding": [settings.EMBEDDING_PROVIDER, settings.EMBEDDING_MODEL, settings.ALIYUN_EMBED_MODEL],
        "reranker": [settings.RERANKER_PROVIDER, settings.RERANKER_MODEL, settings.ALIYUN_RERANK_MODEL],
        "generator": [settings.DEEPSEEK_CHAT_MODEL, settings.LLM_TEMPERATURE, settings.LLM_FALLBACK_MODEL],
        "judge": [settings.DEEPSEEK_CHAT_MODEL, settings.LLM_FALLBACK_MODEL, 0.0],
        "planner": [settings.QUERY_PLANNER_ENABLED, settings.QUERY_PLANNER_MODEL, settings.QUERY_PLANNER_TEMPERATURE],
        "cache_enabled": settings.SEMANTIC_CACHE_ENABLED,
        "rewrite_enabled": settings.QUERY_REWRITE_ENABLED,
        "milvus_collection": settings.MILVUS_COLLECTION,
    }
    config_hash = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()
    return {
        "run_id": str(uuid.uuid4()), "runner": runner,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(Path(dataset_path).resolve()) if dataset_path else None,
        "dataset_sha256": sha256_file(dataset_path),
        "git_commit": commit, "evaluator_worktree_sha256": evaluator_sha,
        "evaluator_worktree_dirty": dirty, "python": platform.python_version(),
        "evaluation_code_roots": ["backend/app/eval", "backend/app/agent", "backend/app/rag",
                                   "backend/app/llm", "backend/app/core/config.py"],
        "corpus_snapshot_id": None,
        "config": config, "config_sha256": config_hash,
        "parameters": parameters or {},
    }


def mean_ci(values: list[float], *, seed: int = 20261214, rounds: int = 2000) -> dict:
    """Percentile bootstrap CI; seeded to make persisted reports repeatable."""
    import random

    clean = [float(v) for v in values if isinstance(v, (int, float))]
    if not clean:
        return {"mean": None, "ci95": [None, None], "n": 0}
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(clean, k=len(clean))) / len(clean) for _ in range(rounds))
    return {"mean": round(sum(clean) / len(clean), 4),
            "ci95": [round(means[int(rounds * 0.025)], 4), round(means[min(rounds - 1, int(rounds * 0.975))], 4)],
            "n": len(clean), "method": "percentile_bootstrap", "seed": seed, "rounds": rounds}
