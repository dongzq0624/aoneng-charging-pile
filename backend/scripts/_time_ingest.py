"""Synchronous full ingest timing for doc_id=15, with per-stage logs."""
import asyncio, time, sys
sys.path.insert(0, ".")

async def main():
    from app.core.database import AsyncSessionLocal
    from app.models.db.knowledge import KnowledgeDoc
    from pathlib import Path
    from app.core.document import extract_document_segments
    from app.rag.ingest import ingest_document

    async with AsyncSessionLocal() as db:
        doc = await db.get(KnowledgeDoc, 15)
        print(f"[Doc] {doc.name} type={doc.file_type} url={doc.file_url}")

    fp = Path("uploads/15_充电桩各型号安装规范问答手册.docx")
    doc_id = 15

    print(f"\n=== START timed ingest doc_id={doc_id} ===\n")
    t0 = time.time()

    # Stage 1: parse (sync, to_thread)
    print("[1/3] parse (to_thread)...", flush=True)
    t1 = time.time()
    segments = await asyncio.to_thread(extract_document_segments, str(fp), "docx")
    t2 = time.time()
    print(f"      ✅ {t2-t1:.2f}s → {len(segments)} segments, {sum(len(s['text']) for s in segments)} chars", flush=True)

    # Stage 2: ingest (chunk + embed + Milvus + MySQL + ES)
    print("[2/3] ingest (chunk+embed+Milvus)...", flush=True)
    t3 = time.time()
    result = await ingest_document(doc_id, segments)
    t4 = time.time()
    print(f"      ✅ {t4-t3:.2f}s → {result}", flush=True)

    print(f"\n=== TOTAL {t4-t0:.2f}s ===", flush=True)

asyncio.run(main())
