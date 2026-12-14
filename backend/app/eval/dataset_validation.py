"""Dataset schema and annotation provenance checks used before every run."""
from __future__ import annotations

import json
from pathlib import Path


def validate_dataset(samples: list[dict], *, strict: bool = False) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    review_counts: dict[str, int] = {}
    for index, row in enumerate(samples):
        prefix = f"row[{index}]"
        qid = row.get("id")
        if not qid:
            errors.append(f"{prefix}: missing id")
        elif str(qid) in seen:
            errors.append(f"{prefix}: duplicate id {qid}")
        else:
            seen.add(str(qid))
        for field in ("query", "answer", "category", "difficulty", "query_type"):
            if not row.get(field):
                errors.append(f"{prefix}: missing {field}")
        if not isinstance(row.get("answer_key_facts", []), list):
            errors.append(f"{prefix}: answer_key_facts must be an array")
        review = row.get("human_review", "unverified")
        review_counts[review] = review_counts.get(review, 0) + 1
        if review not in ("approved", "reviewed"):
            warnings.append(f"{prefix}: annotation is {review}")
        if row.get("query_type") != "abstain" and not row.get("relevant_doc_ids") and not row.get("relevant_chunk_ids") and not row.get("relevant_doc_names"):
            warnings.append(f"{prefix}: retrieval relevance is unlabeled")
    if strict and warnings:
        errors.extend(warnings)
    return {"valid": not errors, "count": len(samples), "errors": errors,
            "warnings": warnings, "human_review_counts": review_counts}


def load_manifest(dataset_path: str | Path) -> dict:
    path = Path(dataset_path)
    manifest = path.parent / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
