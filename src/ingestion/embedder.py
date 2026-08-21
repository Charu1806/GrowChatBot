"""Phases 1.5 & 1.6 — Embed chunks and persist to ChromaDB.

Phase 1.5  embed_chunks()      → list[(chunk_dict, vector)]  (in memory)
Phase 1.6  store_in_chroma()   → ChromaDB collection at data/chroma_db/
Combined   embed_and_store()   → runs both end-to-end

The same model (all-MiniLM-L6-v2) must be used at query time.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

from src.ingestion.paths import CHROMA_DIR, PROCESSED_DIR

log = logging.getLogger(__name__)

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 32
EXPECTED_DIM = 384


def load_model() -> SentenceTransformer:
    """Load all-MiniLM-L6-v2 from local cache (downloaded on first call)."""
    log.info("Loading embedding model: %s", MODEL_NAME)
    model = SentenceTransformer(MODEL_NAME)
    log.info("Model loaded — embedding dimension: %d", model.get_sentence_embedding_dimension())
    return model


def embed_chunks(
    chunks_path: Path | None = None,
    model: SentenceTransformer | None = None,
) -> list[tuple[dict, list[float]]]:
    """Embed all chunks from chunks.jsonl.

    Returns list of (chunk_dict, vector) pairs.
    Empty-text chunks are skipped with a warning.
    Raises ValueError if any embedding has wrong dimension.
    """
    chunks_path = chunks_path or (PROCESSED_DIR / "chunks.jsonl")

    if not chunks_path.exists():
        raise FileNotFoundError(f"chunks.jsonl not found: {chunks_path}")

    chunks: list[dict] = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    log.info("Loaded %d chunks from %s", len(chunks), chunks_path)

    if model is None:
        model = load_model()

    # Filter out empty texts
    valid: list[dict] = []
    skipped = 0
    for c in chunks:
        if c.get("text", "").strip():
            valid.append(c)
        else:
            log.warning("Skipping chunk %s — empty text", c.get("chunk_id"))
            skipped += 1

    if skipped:
        log.warning("Skipped %d empty-text chunks", skipped)

    texts = [c["text"] for c in valid]

    log.info("Embedding %d chunks in batches of %d (CPU)…", len(texts), BATCH_SIZE)
    vectors = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
    )

    # Validate dimension
    for i, vec in enumerate(vectors):
        if len(vec) != EXPECTED_DIM:
            raise ValueError(
                f"Unexpected embedding dimension {len(vec)} for chunk "
                f"{valid[i].get('chunk_id')} — expected {EXPECTED_DIM}"
            )

    log.info("Embedding complete — %d vectors, dim=%d", len(vectors), EXPECTED_DIM)
    return list(zip(valid, (v.tolist() for v in vectors)))


COLLECTION_NAME = "hdfc_mf_chunks"

# Metadata fields stored alongside each vector in ChromaDB
_META_FIELDS = ("scheme_name", "document_type", "source_url", "scrape_date", "section_title", "text")


# ---------------------------------------------------------------------------
# Phase 1.6 — store in ChromaDB
# ---------------------------------------------------------------------------

def store_in_chroma(
    pairs: list[tuple[dict, list[float]]],
    chroma_dir: Path | None = None,
) -> chromadb.Collection:
    """Upsert chunk vectors + metadata into a persistent ChromaDB collection.

    Idempotent: re-running with the same chunk_ids overwrites existing records.
    Returns the collection for smoke-testing.
    """
    chroma_dir = chroma_dir or CHROMA_DIR
    chroma_dir.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    # Upsert in batches of 100 (ChromaDB default limit is 5461, but small batches
    # keep memory predictable and make partial-failure logging easier)
    UPSERT_BATCH = 100
    total = len(pairs)
    upserted = 0

    for start in range(0, total, UPSERT_BATCH):
        batch = pairs[start : start + UPSERT_BATCH]
        ids = [c["chunk_id"] for c, _ in batch]
        embeddings = [v for _, v in batch]
        metadatas = [
            {field: c.get(field, "") for field in _META_FIELDS}
            for c, _ in batch
        ]
        documents = [c.get("text", "") for c, _ in batch]

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )
        upserted += len(batch)
        log.info("Upserted %d / %d chunks", upserted, total)

    log.info(
        "Phase 1.6 done — collection=%r  total_in_db=%d",
        COLLECTION_NAME,
        collection.count(),
    )
    return collection


# ---------------------------------------------------------------------------
# Combined entry point (1.5 + 1.6)
# ---------------------------------------------------------------------------

def embed_and_store(
    chunks_path: Path | None = None,
    chroma_dir: Path | None = None,
) -> dict[str, int]:
    """Run Phase 1.5 (embed) then Phase 1.6 (store). Returns summary counts."""
    model = load_model()
    pairs = embed_chunks(chunks_path=chunks_path, model=model)
    collection = store_in_chroma(pairs, chroma_dir=chroma_dir)
    return {"embedded": len(pairs), "in_db": collection.count()}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    result = embed_and_store()
    print(f"embedded={result['embedded']}  in_db={result['in_db']}")

    # Done-check: smoke query for a known phrase
    from src.ingestion.paths import CHROMA_DIR as _CDIR
    from sentence_transformers import SentenceTransformer as _ST
    _model = _ST(MODEL_NAME)
    _client = chromadb.PersistentClient(path=str(_CDIR))
    _col = _client.get_collection(COLLECTION_NAME)
    _qvec = _model.encode(["exit load"]).tolist()
    _hits = _col.query(query_embeddings=_qvec, n_results=3)
    docs = _hits["documents"][0]
    if docs and any("exit load" in d.lower() for d in docs):
        print("DONE CHECK PASSED — smoke query for 'exit load' returned relevant chunks")
    else:
        print("WARNING — smoke query returned no relevant results; check corpus")
