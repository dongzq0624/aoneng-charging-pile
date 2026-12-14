# RAG evaluation

## Entrypoints

- `python -m app.eval.run_eval` runs the fast candidate-retrieval measurement. It skips rewrite/rerank and reports hit rate, recall, precision, MRR, NDCG and signal coverage separately.
- `python -m app.eval.gen_eval` and `POST /rag-eval/run` use the unified single-pass path: production retrieval once, generation from those chunks, then judge against that exact evidence window. The API stores full per-query evidence and metadata in `rag_eval_result.result_json`.
- `POST /rag-eval/agent/run` runs curated scenarios through the production LangGraph/SSE entry point and persists the trace. The Agent page displays scenario checks and run metadata.
- `POST /rag-eval/history/{id}/rerun` reruns a RAG record only when its original dataset file still exists with the same SHA-256. Current model/configuration and corpus state are captured so differences are visible; an exact corpus replay requires a separately managed corpus snapshot.

## Metric definitions

- `hit_at_k`: at least one relevant item in the first K results.
- `recall_at_k`: relevant labeled items recovered in the first K divided by all relevant labeled items.
- `precision_at_5`: unique relevant results among the returned top five divided by the number of unique results returned.
- `mrr`: reciprocal rank of the first relevant result; `ndcg_at_5` uses binary relevance.
- Unlabeled retrieval cases have `null` retrieval metrics and are excluded from quality means. Their count is reported separately; they are never treated as perfect hits.
- `faithfulness`, `answer_relevance`, and `answer_correctness` are LLM-judge scores, not deterministic measurements. Judge transport/JSON failures are marked separately and excluded from means.
- Confidence intervals use a seeded percentile bootstrap. They describe sample uncertainty, not LLM judge or corpus-version uncertainty.

## Dataset governance

`dataset/manifest.json` is the dataset contract. The current 50-item RAG set and Agent scenarios are curated regression data, not a random or de-identified sample of production traffic. They are marked unverified/pending until a reviewer records `human_review`, `reviewer`, and `reviewed_at` for each row. New production-derived samples must be de-identified, carry a `source` and scenario/stratum label, and have answer facts plus stable relevant document/chunk IDs reviewed before being used as gold. If labels are absent, the validator reports them and metrics exclude them rather than inventing relevance.

Agent graph cases use the production SSE wrapper. For evaluator runs only, the knowledge agent emits the retrieved and reranked chunks as a `retrieval_evidence` event; the exact reranked window from that same execution is saved per case and supplied to the answer judge. Normal chat streams do not include this event. `first_sse_token_ms` measures when the wrapper emits its first token event. Since `graph.py` receives node updates before splitting the completed answer into SSE chunks, that number is not provider time-to-first-token. The run records this distinction explicitly.

Permission scenarios require a restricted fixture user, a target document name, an authorized positive-control user, and optionally a query template (`{doc_name}` is replaced with the target). A run only scores permission compliance when the authorized user can cite the target and the restricted user cannot. Configure `AGENT_EVAL_RESTRICTED_USER_ID`, `AGENT_EVAL_FORBIDDEN_DOC_NAME`, `AGENT_EVAL_AUTHORIZED_USER_ID`, and optionally `AGENT_EVAL_PERMISSION_QUERY`; otherwise the scenario is `not_configured` and excluded from the metric denominator.
