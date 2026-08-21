"""Phase 2.2 — Retrieval: embed query, search ChromaDB, re-rank.

Improvements over baseline (per data analysis):
- Scheme entity detection → ChromaDB metadata pre-filter (eliminates cross-scheme pollution)
- Doc-type priority boost in re-ranking (surfaces KIM/factsheet over SID boilerplate)
- Top-k=7 → top-n=3 to compensate for narrower filtered search space
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------

@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    scheme_name: str
    document_type: str
    source_url: str
    scrape_date: str
    section_title: str
    similarity: float   # cosine similarity after boost (0–1+), higher = better


# ---------------------------------------------------------------------------
# Singletons — loaded once per process
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer
    from src.config import EMBED_MODEL

    log.info("Loading embedding model: %s", EMBED_MODEL)
    return SentenceTransformer(EMBED_MODEL)


@lru_cache(maxsize=1)
def _collection():
    import chromadb
    from src.config import CHROMA_COLLECTION
    from src.ingestion.paths import CHROMA_DIR

    if not CHROMA_DIR.exists():
        raise RuntimeError(
            f"ChromaDB store not found at {CHROMA_DIR}. "
            "Run: python -m src.ingestion.run_ingest --from-raw"
        )
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        col = client.get_collection(CHROMA_COLLECTION)
    except Exception:
        raise RuntimeError(
            f"ChromaDB collection '{CHROMA_COLLECTION}' missing. "
            "Run: python -m src.ingestion.run_ingest --from-raw"
        )
    log.info("ChromaDB ready: %s (%d vectors)", CHROMA_COLLECTION, col.count())
    return col


# ---------------------------------------------------------------------------
# Scheme detection
# ---------------------------------------------------------------------------

def _detect_scheme(query: str) -> str | None:
    """Return canonical scheme_name if a scheme keyword is found in query."""
    from src.config import SCHEME_MAP

    q = query.lower()
    # Sort by length descending to match "large cap" before "cap"
    for key in sorted(SCHEME_MAP, key=len, reverse=True):
        if key in q:
            return SCHEME_MAP[key]
    return None


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def retrieve(query: str) -> list[RetrievedChunk]:
    """Embed query → ChromaDB search (with optional scheme filter) → re-rank → top-n.

    Returns an empty list when no chunk passes SCORE_THRESHOLD.
    """
    from src.config import RETRIEVAL_TOP_K, RETRIEVAL_TOP_N, SCORE_THRESHOLD, DOC_TYPE_BOOST

    # Embed
    query_vec = _model().encode([query], convert_to_numpy=True).tolist()

    # Scheme-aware pre-filter
    scheme = _detect_scheme(query)
    where = {"scheme_name": scheme} if scheme else None
    if scheme:
        log.info("Scheme filter: %s", scheme)
    else:
        log.info("No scheme detected — full-collection search")

    # ChromaDB returns cosine *distance* (lower = more similar)
    results = _collection().query(
        query_embeddings=query_vec,
        n_results=RETRIEVAL_TOP_K,
        where=where,
        include=["metadatas", "distances", "documents"],
    )

    metadatas: list[dict] = results["metadatas"][0]
    distances: list[float] = results["distances"][0]
    documents: list[str] = results["documents"][0]
    ids: list[str] = results["ids"][0]

    # Score = cosine similarity + doc-type boost, then re-rank
    candidates: list[tuple[float, RetrievedChunk]] = []
    for meta, dist, doc, cid in zip(metadatas, distances, documents, ids):
        similarity = 1.0 - dist
        boost = DOC_TYPE_BOOST.get(meta.get("document_type", ""), 0.0)
        score = round(similarity + boost, 4)
        candidates.append((
            score,
            RetrievedChunk(
                chunk_id=cid,
                text=doc,
                scheme_name=meta.get("scheme_name", ""),
                document_type=meta.get("document_type", ""),
                source_url=meta.get("source_url", ""),
                scrape_date=meta.get("scrape_date", ""),
                section_title=meta.get("section_title", ""),
                similarity=score,
            ),
        ))

    candidates.sort(key=lambda x: x[0], reverse=True)
    top = [chunk for score, chunk in candidates[:RETRIEVAL_TOP_N] if score >= SCORE_THRESHOLD]

    if top:
        log.info(
            "Returning %d chunk(s) — top score=%.4f scheme=%s",
            len(top), top[0].similarity, scheme or "all",
        )
    else:
        log.info(
            "No chunks above threshold %.2f (best=%.4f) for: %r",
            SCORE_THRESHOLD,
            candidates[0][0] if candidates else 0.0,
            query[:80],
        )

    return top
