"""Central config: model names, thresholds, provider settings."""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Embedding (same model at ingest + query time)
# ---------------------------------------------------------------------------
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384

# ---------------------------------------------------------------------------
# ChromaDB
# ---------------------------------------------------------------------------
CHROMA_COLLECTION = "hdfc_mf_chunks"

# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
RETRIEVAL_TOP_K = 7      # initial candidates from ChromaDB (wider with scheme filter)
RETRIEVAL_TOP_N = 3      # kept after re-rank
SCORE_THRESHOLD = 0.65   # minimum cosine similarity (= 1 - cosine distance)

# Added to cosine similarity before re-ranking; breaks ties in favour of
# more precise / more current document types.
DOC_TYPE_BOOST: dict[str, float] = {
    "factsheet": 0.05,   # most current (monthly)
    "KIM": 0.02,         # concise & regulatory
    "SID": 0.0,          # authoritative but verbose
    "FAQ": -0.05,        # AMFI navigation pages; low factual density
}

# Scheme keyword → canonical scheme_name stored in ChromaDB metadata.
# Longer keys are matched first to avoid partial collisions.
SCHEME_MAP: dict[str, str] = {
    "mid-cap":   "HDFC Mid-Cap Fund – Direct Growth",
    "mid cap":   "HDFC Mid-Cap Fund – Direct Growth",
    "midcap":    "HDFC Mid-Cap Fund – Direct Growth",
    "equity":    "HDFC Equity Fund – Direct Growth",
    "flexi cap": "HDFC Equity Fund – Direct Growth",
    "flexi-cap": "HDFC Equity Fund – Direct Growth",
    "focused":   "HDFC Focused Fund – Direct Growth",
    "elss":      "HDFC ELSS Tax Saver Fund – Direct Growth",
    "tax saver": "HDFC ELSS Tax Saver Fund – Direct Growth",
    "taxsaver":  "HDFC ELSS Tax Saver Fund – Direct Growth",
    "large cap": "HDFC Large Cap Fund – Direct Growth",
    "large-cap": "HDFC Large Cap Fund – Direct Growth",
    "largecap":  "HDFC Large Cap Fund – Direct Growth",
}

# ---------------------------------------------------------------------------
# LLM  (Groq primary → Gemini fallback)
# ---------------------------------------------------------------------------
GROQ_MODEL = "openai/gpt-oss-120b"         # primary (llama-3.1-70b-versatile decommissioned 2026-08)
GEMINI_MODEL = "gemini-2.0-flash"          # fallback
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 256

GROQ_API_KEY_ENV = "GROQ_API_KEY"
GEMINI_API_KEY_ENV = "GEMINI_API_KEY"
