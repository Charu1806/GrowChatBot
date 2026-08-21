"""Phase 1.4 — Recursive chunking with keyword-based section labelling.

Strategy (per architecture.md):
- Normalize single \\n → space (PDF hard word-wraps) before splitting.
- RecursiveCharacterTextSplitter on \\n\\n → ". " → " " (no bare \\n).
- section_title via keyword scan of each chunk; falls back to document_type.
- Output: data/processed/chunks.jsonl
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.ingestion.paths import PROCESSED_DIR

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Token count approximation (word count × 1.3)
# ---------------------------------------------------------------------------

def _tok(text: str) -> int:
    return int(len(text.split()) * 1.3)


# ---------------------------------------------------------------------------
# Section keyword detection
# ---------------------------------------------------------------------------

_SECTION_KEYWORDS = [
    "Exit Load",
    "Expense Ratio",
    "Investment Objective",
    "Minimum Application",
    "Lock-in",
    "Riskometer",
    "Benchmark",
    "Fund Manager",
    "Tax",
    "SIP",
    "NAV",
    "Load Structure",
]

def _detect_section_title(text: str, document_type: str) -> str:
    """Return first matching keyword found anywhere in the chunk (case-insensitive).

    Best-effort: a keyword appearing incidentally still tags the chunk.
    Retrieval quality depends on cosine similarity, not this label.
    Falls back to document_type (e.g. "KIM", "factsheet") when no keyword matches.
    """
    lower = text.lower()
    for kw in _SECTION_KEYWORDS:
        if kw.lower() in lower:
            return kw
    return document_type


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    """Merge PDF hard word-wrap newlines; preserve paragraph breaks."""
    # Single \n → space (63-66% of bare \n in pdfplumber output are hard wraps)
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    # Collapse duplicate spaces introduced by the merge
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Splitter factory  (character-based, length_function = token approximation)
# ---------------------------------------------------------------------------

_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    length_function=_tok,
    separators=["\n\n", ". ", " "],
    is_separator_regex=False,
)


# ---------------------------------------------------------------------------
# Per-document chunker
# ---------------------------------------------------------------------------

def _chunk_document(text: str, metadata: dict, doc_index: int) -> list[dict]:
    """Return chunk dicts for one document."""
    normalized = _normalize(text)
    raw_chunks = _SPLITTER.split_text(normalized)

    chunks = []
    chunk_seq = 0
    scheme_id = metadata.get("scheme_id", "unknown")
    doc_type = metadata.get("document_type", "doc")

    for raw in raw_chunks:
        raw = raw.strip()
        if _tok(raw) < 50:
            continue
        chunk_id = f"{scheme_id}-{doc_type}-{doc_index:02d}-{chunk_seq:04d}"
        chunks.append({
            "chunk_id": chunk_id,
            "scheme_name": metadata.get("scheme_name", ""),
            "document_type": doc_type,
            "source_url": metadata.get("source_url", ""),
            "scrape_date": metadata.get("scrape_date", ""),
            "section_title": _detect_section_title(raw, doc_type),
            "text": raw,
        })
        chunk_seq += 1

    return chunks


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def chunk_corpus(
    processed_dir: Path | None = None,
    output_path: Path | None = None,
) -> dict[str, int]:
    """Chunk all processed documents and write chunks.jsonl.

    Returns summary: {documents, chunks, skipped}.
    """
    processed_dir = processed_dir or PROCESSED_DIR
    output_path = output_path or (processed_dir / "chunks.jsonl")

    all_chunks: list[dict] = []
    doc_index = 0
    skipped = 0

    # Walk scheme subdirectories; pair each .txt with its sidecar .json
    for scheme_dir in sorted(processed_dir.iterdir()):
        if not scheme_dir.is_dir():
            continue
        for txt_path in sorted(scheme_dir.glob("*.txt")):
            meta_path = txt_path.with_suffix(".json")
            if not meta_path.exists():
                log.warning("No sidecar metadata for %s — skipping", txt_path.name)
                skipped += 1
                continue

            text = txt_path.read_text(encoding="utf-8")
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))

            if not text.strip():
                log.warning("Empty text in %s — skipping", txt_path.name)
                skipped += 1
                continue

            chunks = _chunk_document(text, metadata, doc_index)
            if not chunks:
                log.warning("No chunks produced from %s — skipping", txt_path.name)
                skipped += 1
            else:
                log.info(
                    "%s → %d chunks (doc_index=%d)",
                    txt_path.name, len(chunks), doc_index,
                )
                all_chunks.extend(chunks)
            doc_index += 1

    # Write JSONL
    with open(output_path, "w", encoding="utf-8") as fh:
        for chunk in all_chunks:
            fh.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    counts = {
        "documents": doc_index,
        "chunks": len(all_chunks),
        "skipped": skipped,
    }
    log.info(
        "Phase 1.4 done — documents=%d  chunks=%d  skipped=%d",
        counts["documents"], counts["chunks"], counts["skipped"],
    )
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = chunk_corpus()
    print(result)
