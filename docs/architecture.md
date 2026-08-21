# Architecture — Mutual Fund FAQ Assistant

## High-Level Overview

```
┌──────────────┐     ┌──────────────────┐     ┌───────────────┐     ┌─────────────┐
│   User (UI)  │────▶│  Backend / API   │────▶│  RAG Pipeline │────▶│  LLM (Gen)  │
│  (Streamlit) │◀────│  (FastAPI)       │◀────│  (Retriever)  │◀────│             │
└──────────────┘     └──────────────────┘     └───────┬───────┘     └─────────────┘
                                                      │
                                               ┌──────▼──────┐
                                               │ Vector Store │
                                               │  (ChromaDB)  │
                                               └──────┬──────┘
                                                      │
                                               ┌──────▼──────┐
                                               │  Document    │
                                               │  Corpus      │
                                               └─────────────┘
```

The system follows a standard **Retrieval-Augmented Generation (RAG)** pattern:

1. User submits a question via a minimal chat UI.
2. The query is classified (factual vs advisory) by a guardrail layer.
3. If factual, the retriever fetches the most relevant chunks from the vector store.
4. Retrieved context + the user query are passed to an LLM with a strict system prompt.
5. The LLM generates a ≤3-sentence answer with exactly one citation link and a "last updated" footer.
6. If advisory/out-of-scope, a canned refusal response is returned instead.

Per-phase failure modes and expected handling: [`docs/edge-cases/`](edge-cases/README.md).

---

## Detailed RAG Architecture

### End-to-End Data Flow

```
                          ┌─────────────────────────────────────────────┐
                          │              INGESTION (Offline)             │
                          │                                             │
  ┌───────────┐     ┌─────▼─────┐     ┌──────────┐     ┌───────────┐  │
  │  Groww     │     │  Scraper  │     │  Cleaner │     │  Chunker  │  │
  │  URLs (5)  │────▶│  + PDF    │────▶│  + Meta  │────▶│ (Section- │  │
  │            │     │  Parser   │     │  Extract │     │  Aware)   │  │
  └───────────┘     └───────────┘     └──────────┘     └─────┬─────┘  │
                                                             │        │
  ┌───────────┐     ┌───────────┐                      ┌─────▼─────┐  │
  │  AMFI /   │────▶│  Same     │─────────────────────▶│ Embedding │  │
  │  SEBI     │     │  Pipeline │                      │  Model    │  │
  │  Pages    │     └───────────┘                      │ (Free)    │  │
  └───────────┘                                        └─────┬─────┘  │
                                                             │        │
                                                       ┌─────▼─────┐  │
                                                       │ ChromaDB  │  │
                                                       │ (Persist) │  │
                                                       └───────────┘  │
                          └─────────────────────────────────────────────┘

                          ┌─────────────────────────────────────────────┐
                          │              QUERY (Online)                  │
                          │                                             │
  ┌───────────┐     ┌─────▼─────┐                                      │
  │   User    │     │  Input    │──── advisory/PII ────▶ REFUSAL       │
  │  Question │────▶│  Guard +  │                                      │
  │           │     │  Classify │                                      │
  └───────────┘     └─────┬─────┘                                      │
                          │ factual                                     │
                    ┌─────▼─────┐     ┌───────────┐                    │
                    │  Embed    │────▶│ ChromaDB  │                    │
                    │  Query    │     │ top-k = 5 │                    │
                    └───────────┘     └─────┬─────┘                    │
                                            │                          │
                                      ┌─────▼─────┐                   │
                                      │  Re-rank  │                   │
                                      │  top-n =3 │                   │
                                      └─────┬─────┘                   │
                                            │                          │
                    ┌───────────┐     ┌─────▼──────────────┐           │
                    │  Output   │◀────│  LLM Generation    │           │
                    │  Guard    │     │  (Gemini / Groq)   │           │
                    └─────┬─────┘     │  + System Prompt   │           │
                          │           └────────────────────┘           │
                    ┌─────▼─────┐                                      │
                    │  Final    │                                      │
                    │  Response │                                      │
                    │  + Source │                                      │
                    │  + Date   │                                      │
                    └───────────┘                                      │
                          └─────────────────────────────────────────────┘
```

### Component Interaction Sequence

```
User ──▶ Streamlit UI ──▶ input_guard.py ──▶ classifier.py
                                                   │
                          ┌────────────────────────┤
                          │ (advisory/PII/off-topic)│ (factual)
                          ▼                         ▼
                    Refusal Response         retriever.py
                                                   │
                                            Embed query via
                                            sentence-transformers
                                                   │
                                            ChromaDB similarity
                                            search (top-k=5)
                                                   │
                                            Re-rank → top 3 chunks
                                                   │
                                            generator.py
                                            ┌──────┴──────┐
                                            │ Assemble    │
                                            │ system_prompt│
                                            │ + context   │
                                            │ + query     │
                                            └──────┬──────┘
                                                   │
                                            LLM API call
                                            (Gemini or Groq)
                                                   │
                                            output_guard.py
                                            (validate format)
                                                   │
                                            Return to UI
```

---

## Phase 0 — Corpus & Data Sources

### Selected AMC
**HDFC Mutual Fund** (HDFC Asset Management Company)

### Selected Schemes (5 funds, category-diverse)

| # | Scheme | Category | Groww URL |
|---|--------|----------|-----------|
| 1 | HDFC Mid-Cap Fund – Direct Growth | Mid-Cap | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| 2 | HDFC Equity Fund – Direct Growth | Multi-Cap / Flexi-Cap | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 3 | HDFC Focused Fund – Direct Growth | Focused / Flexi-Cap | https://groww.in/mutual-funds/hdfc-focused-fund-direct-growth |
| 4 | HDFC ELSS Tax Saver Fund – Direct Growth | ELSS (Tax Saving) | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | HDFC Large Cap Fund – Direct Growth | Large-Cap | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |

### Corpus Collection Plan
From the above URLs and linked official pages, collect 15–25 documents including:
- Scheme factsheets
- KIM (Key Information Memorandum)
- SID (Scheme Information Document)
- AMC FAQ / help pages
- AMFI / SEBI guidance pages
- Statement & tax document download guides

---

## Phase 1 — Data Ingestion & Preprocessing

Implement Phase 1 **one subphase at a time**. Each subphase has a clear module, inputs, outputs, and a done check. Do not start the next subphase until the previous one is verified.

### Subphase roadmap

```
1.1 Seed URL list
      │
      ▼
1.2 Scrape HTML + download PDFs ──▶ data/raw/
      │
      ▼
1.3 Clean text + extract metadata ──▶ data/processed/
      │
      ▼
1.4 Section-aware chunking ──▶ chunk JSONL
      │
      ▼
1.5 Embed with MiniLM ──▶ vectors in memory / batch
      │
      ▼
1.6 Upsert into ChromaDB ──▶ data/chroma_db/
      │
      ▼
1.7 Ingest orchestration script (wires 1.1–1.6)
```

| Subphase | Name | Module (target) | Depends on | Done when |
|----------|------|-----------------|------------|-----------|
| **1.1** | Corpus seed & allowlist | `src/ingestion/seed.py` (or `urls.yaml`) | Phase 0 | 5 Groww scheme URLs + planned official link slots documented; non-AMC/AMFI/SEBI hosts rejected |
| **1.2** | Scrape & download | `src/ingestion/scraper.py` | 1.1 | Raw HTML/PDFs saved under `data/raw/` with fetch log (status, URL, path, date) |
| **1.3** | Clean & metadata | `src/ingestion/cleaner.py` | 1.2 | Cleaned text + metadata JSON per doc under `data/processed/` |
| **1.4** | Section-aware chunking | `src/ingestion/chunker.py` | 1.3 | Chunks (≤500 tok, 50 overlap, ≥50 tok) with schema below; written to JSONL |
| **1.5** | Local embedding | `src/ingestion/embedder.py` | 1.4 | Each chunk has a 384-d vector via `all-MiniLM-L6-v2`; empty text skipped |
| **1.6** | Vector store persist | (same `embedder.py` or `store.py`) | 1.5 | ChromaDB collection at `data/chroma_db/`; upsert by stable `chunk_id`; reloadable |
| **1.7** | End-to-end ingest CLI | `src/ingestion/run_ingest.py` | 1.1–1.6 | One command runs full pipeline; idempotent re-run; empty/partial failures logged |

---

### Subphase 1.1 — Corpus seed & allowlist

**Goal:** Freeze the scheme list and URL allowlist before any network fetch.

**Inputs:** Phase 0 / `context.md` (5 HDFC Groww scheme URLs).

**Outputs:**
- Seed file listing the 5 Groww entry-point URLs.
- Allowlist rule: cite/ingest **AMC, AMFI, SEBI** documents discovered from those pages; Groww = discovery only.

**Implement:**
- Static list of the 5 schemes (name, category, Groww URL).
- Optional placeholders for factsheet / KIM / SID / FAQ / AMFI-SEBI / statement-guide URLs (filled as discovered in 1.2).
- Validation helper: reject blogs, Moneycontrol, Value Research, etc.

**Done check:** Loading the seed yields exactly 5 schemes; invalid host check fails closed.

---

### Subphase 1.2 — Scrape HTML & download PDFs

**Goal:** Fetch Groww pages and linked official PDFs/HTML into `data/raw/`.

**Inputs:** Seed from 1.1.

**Outputs:** Files under `data/raw/` + a fetch manifest (URL, HTTP status, local path, `scrape_date`).

**Implement (`scraper.py`):**
- Fetch HTML with `requests` + parse with `BeautifulSoup`.
- Discover and download official PDFs (factsheet, KIM, SID) and AMFI/SEBI pages.
- Extract PDF text later in 1.3 via `pdfplumber` (or download-only here, parse in 1.3).
- Timeouts, max 3 retries with backoff, TLS required.
- Do not pad corpus with third-party aggregators.

**Done check:** At least one raw artifact per scheme (or documented fetch failure in the manifest); no aggregator hosts in the success list.

---

### Subphase 1.3 — Clean text & metadata extraction

**Goal:** Turn raw HTML/PDF into clean factual text plus required metadata.

**Inputs:** `data/raw/` + fetch manifest.

**Outputs:** Per-document files in `data/processed/` (cleaned `.txt` or `.md` + sidecar metadata `.json`).

**Implement (`cleaner.py`):**
- Strip nav, headers, footers, ads, cookie banners.
- Normalize whitespace; keep ₹, %, numbers.
- Drop empty pages after cleaning.
- Attach metadata: `source_url`, `document_type` (`factsheet` / `KIM` / `SID` / `FAQ` / `guide`), `scheme_name`, `scrape_date`.
- Prefer official AMC/AMFI/SEBI as `source_url` (not Groww) when the artifact is an official doc.

**Done check:** Every processed doc has all four metadata fields; empty cleaned docs are skipped and logged.

---

### Subphase 1.4 — Section-aware chunking

**Goal:** Split cleaned docs into retrieval-ready chunks without breaking scheme facts.

**Inputs:** `data/processed/` cleaned text + metadata.

**Outputs:** `data/processed/chunks.jsonl` (one chunk object per line).

**Implement (`chunker.py`):**
- No markdown headings exist in the corpus — pdfplumber produces plain text; apply `RecursiveCharacterTextSplitter` directly to each document without a prior heading-split pass.
- Parameters: chunk size **500** tokens, overlap **50**, min size **50**.
- Bare `\n` in PDF text is a hard word-wrap 63–66% of the time, not a semantic boundary. Normalize single newlines to spaces before splitting. Effective separator order: `\n\n` (paragraph break) → `. ` (sentence) → ` ` (word). Do not use bare `\n` as a split point.
- `section_title` is assigned by scanning each chunk for known mutual fund keywords (e.g. "Exit Load", "Expense Ratio", "Investment Objective", "Lock-in"). This is topic-presence detection, not topic exclusivity — a keyword that appears once in passing (e.g. "exit load" mentioned in a REIT risk paragraph) will tag the whole chunk. Accept this as best-effort labelling; retrieval quality depends on cosine similarity, not `section_title`.
- Stable `chunk_id` using zero-padded index: `{scheme-slug}-{doc-type}-{index:04d}`.

**Corpus scale reality (measured from 1.3 output):**

| Document type | Tokens per doc | Expected chunks per scheme |
|---------------|---------------|---------------------------|
| SID | ~40,000 | 80–160 |
| KIM | ~13,000 | 26–50 |
| Factsheet | ~1,400 | 3–5 |
| AMFI HTML | ~800 | 1–2 (navigation page; low factual density) |
| **Total (5 schemes)** | | **~550–1,100 chunks** |

Note: the AMFI `investor.html` pages scraped are navigation/landing pages rather than factual Q&A content; their chunks carry link listings. They still reach retrieval but will score low on factual queries.

**Done check:** No chunk < 50 or > 500 tokens; `section_title` is non-empty on every chunk; schema matches below. See **Chunking Strategy (Deep Dive)** for algorithm detail.

---

### Subphase 1.5 — Local embedding (MiniLM)

**Goal:** Embed each chunk offline with a free model.

**Inputs:** `chunks.jsonl`.

**Outputs:** Chunk records + embedding vectors (in memory or intermediate `.npy`/sidecar — implementation choice), ready for upsert.

**Implement (`embedder.py` — embed portion):**
- Model: `sentence-transformers/all-MiniLM-L6-v2` (384-d), CPU.
- Batch size 16–32; skip empty strings.
- Same model must be used later at query time.

**Done check:** Vector length is 384 for every embedded chunk; model loads without a paid API. See **Embedding Model (Deep Dive)**.

---

### Subphase 1.6 — Persist to ChromaDB

**Goal:** Store vectors + metadata for retrieval.

**Inputs:** Chunks + embeddings from 1.5.

**Outputs:** Persistent collection under `data/chroma_db/`.

**Implement:**
- ChromaDB persistent client.
- Upsert by `chunk_id` (re-ingest is idempotent).
- Store metadata fields needed at query time: `scheme_name`, `document_type`, `source_url`, `scrape_date`, `section_title`, `text`.
- One embedding model per collection (384-d only).

**Done check:** Process restart can open `data/chroma_db/` and run a smoke similarity query for a known phrase (e.g. “exit load”).

---

### Subphase 1.7 — Ingest orchestration CLI

**Goal:** Wire 1.1–1.6 into a single offline command.

**Inputs:** Seed + network (for scrape) or existing `data/raw/` (offline reprocess mode).

**Outputs:** Updated `data/processed/` + `data/chroma_db/`; run summary (counts, failures).

**Implement (`run_ingest.py`):**
- Flags such as `--from-raw` (skip scrape), `--scheme <name>` (optional filter).
- Fail closed on empty collection after a “successful” run.
- Log partial failures without writing half-broken metadata-less chunks.

**Done check:** `python -m src.ingestion.run_ingest` (or documented equivalent) completes 1.1→1.6; second run does not duplicate chunk IDs.

---

### Ingestion Pipeline (Detailed)

```
                    ┌─────────────────────────────────────────────────────────┐
                    │                  INGESTION PIPELINE                      │
                    │                                                         │
  Groww URLs ──────▶│  ┌──────────┐    ┌──────────┐    ┌────────────────┐    │
  AMC PDFs ────────▶│  │ Scraper  │───▶│ Cleaner  │───▶│ Section-Aware  │    │
  AMFI/SEBI ───────▶│  │  (1.2)   │    │  (1.3)   │    │ Chunker (1.4)  │    │
                    │  └──────────┘    └──────────┘    └───────┬────────┘    │
                    │                                          │             │
                    │       ┌──────────────────────────────────┤             │
                    │       │                                  │             │
                    │       ▼                                  ▼             │
                    │  ┌──────────┐                    ┌────────────────┐    │
                    │  │ Metadata │                    │ Embedding      │    │
                    │  │ (1.3)    │                    │ MiniLM (1.5)   │    │
                    │  └────┬─────┘                    └───────┬────────┘    │
                    │       │                                  │             │
                    │       └──────────────┬───────────────────┘             │
                    │                      ▼                                 │
                    │              ┌───────────────┐                         │
                    │              │   ChromaDB    │                         │
                    │              │   Persist     │                         │
                    │              │    (1.6)      │                         │
                    │              └───────────────┘                         │
                    └─────────────────────────────────────────────────────────┘
                         Orchestrated by Subphase 1.7
```

### Steps → subphase map

| Step | Description | Tools / Libraries | Subphase |
|------|-------------|-------------------|----------|
| **Seed / allowlist** | Freeze 5 schemes; reject non-official hosts | YAML/JSON + validation | **1.1** |
| **Scraping** | Fetch HTML + download PDFs from Groww entry points and official links | `requests`, `BeautifulSoup`, `pdfplumber` | **1.2** |
| **Cleaning** | Strip chrome; normalize text; drop empty docs | Custom Python | **1.3** |
| **Metadata Extraction** | `source_url`, `document_type`, `scheme_name`, `scrape_date` | — | **1.3** |
| **Chunking** | Section-aware recursive splitting | `RecursiveCharacterTextSplitter` + custom | **1.4** |
| **Embedding** | Local 384-d vectors | `sentence-transformers/all-MiniLM-L6-v2` | **1.5** |
| **Storage** | Persist vectors + metadata | `ChromaDB` (persistent) | **1.6** |
| **Orchestration** | Single CLI for full offline ingest | `run_ingest.py` | **1.7** |

### Chunk Metadata Schema

```json
{
  "chunk_id": "hdfc-midcap-factsheet-003",
  "scheme_name": "HDFC Mid-Cap Fund",
  "document_type": "factsheet",
  "source_url": "https://www.hdfcfund.com/...",
  "scrape_date": "2026-08-18",
  "section_title": "Exit Load",
  "text": "..."
}
```

Note: `source_url` should be the official AMC/AMFI/SEBI document URL whenever available (Groww is entry-point only).

---

## Chunking Strategy (Deep Dive)

### Why Chunking Matters
Mutual fund documents contain distinct factual sections (expense ratio, exit load, SIP details, etc.). A naive fixed-size split can break a fact across two chunks, leading to incomplete retrieval and hallucination. The strategy must preserve **section-level semantic integrity**.

### Approach: Recursive Chunking with Keyword-Based Section Labelling

The corpus is entirely plain text — pdfplumber extracts PDF pages as running prose with no markdown structure, and the HTML documents lack heading tags that survive cleaning. There are no `##` or `###` markers to split on. KIM and SID documents have only 24–73 double-newline paragraph breaks, each block averaging ~1,400 tokens — already well above the 500-token target before any splitting occurs.

The strategy is therefore:

1. Apply `RecursiveCharacterTextSplitter` directly to each document (`\n\n` → `\n` → `. ` → ` `).
2. After splitting, scan each chunk's text for known section keywords to assign `section_title`.

```
┌──────────────────────────────────────────────────────────────┐
│        Raw Cleaned Document (plain text, no ## headings)     │
│                                                              │
│  [large prose block 1 ~1400 tok] [large prose block 2 ...]  │
│                                                              │
└──────────────────────────┬───────────────────────────────────┘
                           │  1. Normalize: single \n → space
                           │     (PDF hard word-wraps, not semantic)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│         Normalized text (\n\n = paragraph, rest = prose)    │
└──────────────────────────┬───────────────────────────────────┘
                           │  2. RecursiveCharacterTextSplitter
                           │     separators: \n\n → ". " → " "
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
   ┌────────────┐  ┌────────────┐  ┌────────────┐
   │ Chunk 1    │  │ Chunk 2    │  │ Chunk 3    │
   │ ≤500 tok   │  │ ≤500 tok   │  │ ≤500 tok   │
   │ + metadata │  │ + metadata │  │ + metadata │
   │ section_   │  │ section_   │  │ section_   │
   │ title from │  │ title from │  │ title =    │
   │ keyword    │  │ keyword    │  │ doc_type   │
   │ scan*      │  │ scan*      │  │ (fallback) │
   └────────────┘  └────────────┘  └────────────┘
* best-effort: keyword anywhere in chunk, not exclusive to topic
```

### Chunking Parameters

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Chunk size** | 500 tokens (~375 words) | Small enough for precise retrieval; large enough to hold a complete fact |
| **Chunk overlap** | 50 tokens | Prevents information loss at boundaries |
| **Pre-processing** | Normalize single `\n` → space before splitting | 63–66% of bare newlines in PDF text are hard word-wraps; splitting on them shreds sentences |
| **Separators (priority order)** | `\n\n` → `. ` → ` ` | After normalisation, `\n\n` is a paragraph break; then sentence boundaries; bare `\n` is not used |
| **Section title preservation** | Yes | Each chunk's metadata includes the section heading it belongs to |
| **Minimum chunk size** | 50 tokens | Discard fragments that are too small to be useful |

### Chunking Algorithm (Pseudocode)

```
SECTION_KEYWORDS = [
    "Exit Load", "Expense Ratio", "Investment Objective",
    "Minimum Application", "Lock-in", "Riskometer", "Benchmark",
    "Fund Manager", "Tax", "SIP", "NAV", "Load Structure",
]

function detect_section_title(text, document_type):
    # Best-effort: returns first matching keyword found anywhere in the chunk.
    # A keyword appearing incidentally (e.g. "exit load" in a risk-factors paragraph)
    # will still tag the chunk. Retrieval relies on cosine similarity, not this label.
    for keyword in SECTION_KEYWORDS:
        if keyword (case-insensitive) in text:
            return keyword
    return document_type  # fallback: e.g. "KIM", "factsheet"

function chunk_document(cleaned_text, metadata):
    # Step 1: normalize single newlines to spaces (PDF hard word-wraps).
    # 63–66% of bare \n in pdfplumber output end mid-sentence; splitting on them
    # shreds facts. Double newlines (\n\n) are preserved as paragraph breaks.
    normalized = re.sub(r'(?<!\n)\n(?!\n)', ' ', cleaned_text)
    normalized = re.sub(r' {2,}', ' ', normalized)

    # Step 2: recursive split — no heading pass (no ## markers in corpus)
    raw_chunks = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", ". ", " "]   # bare \n intentionally omitted
    ).split(normalized)

    chunks = []
    for i, text in enumerate(raw_chunks):
        if token_count(text) < 50:
            continue  # discard fragments
        chunks.append({
            chunk_id: f"{metadata.scheme_id}-{metadata.document_type}-{i:04d}",
            text: text,
            section_title: detect_section_title(text, metadata.document_type),
            ...metadata
        })

    return chunks
```

### Section Mapping for Mutual Fund Docs

| Expected Section | Typical Queries It Answers |
|-----------------|---------------------------|
| Expense Ratio | "What is the expense ratio of X?" |
| Exit Load | "What is the exit load for X?" |
| Minimum Investment / SIP | "What is the minimum SIP amount?" |
| Lock-in Period | "What is the ELSS lock-in period?" |
| Risk-o-meter | "What is the risk level of X?" |
| Benchmark | "What is the benchmark index for X?" |
| Fund Manager | "Who manages X fund?" |
| Investment Objective | "What does X fund invest in?" |
| Tax Implications | "What are the tax benefits of ELSS?" |
| Statement / CAS Download | "How to download capital gains statement?" |

---

## Embedding Model (Deep Dive)

### Model Selection: Free & Open-Source

All embedding is done **locally** with no API cost.

| Model | Dimensions | Size | Speed | Quality (MTEB) | Our Choice |
|-------|-----------|------|-------|-----------------|------------|
| `all-MiniLM-L6-v2` | 384 | 80 MB | Very fast | Good (avg 0.63) | **Primary** |
| `all-MiniLM-L12-v2` | 384 | 120 MB | Fast | Better (avg 0.65) | Fallback |
| `all-mpnet-base-v2` | 768 | 420 MB | Moderate | Best (avg 0.67) | If accuracy needs improve |
| `BAAI/bge-small-en-v1.5` | 384 | 130 MB | Fast | Very good (avg 0.66) | Alternative |

**Primary choice: `all-MiniLM-L6-v2`**
- 384-dimensional embeddings — optimal for ChromaDB performance.
- 80 MB model — loads in <2 seconds, runs on CPU without issues.
- Sufficient quality for short, factual mutual fund text (not creative/ambiguous).
- Free, no API key required, runs fully offline.

### Embedding Pipeline

```
┌──────────────────┐     ┌─────────────────────────┐     ┌──────────────┐
│   Text Chunk     │     │  sentence-transformers   │     │  384-dim     │
│   "The expense   │────▶│  all-MiniLM-L6-v2       │────▶│  float32     │
│    ratio is..."  │     │  (local, CPU)            │     │  vector      │
└──────────────────┘     └─────────────────────────┘     └──────┬───────┘
                                                                │
                                                         ┌──────▼───────┐
                                                         │  ChromaDB    │
                                                         │  collection  │
                                                         │  + metadata  │
                                                         └──────────────┘

Query time (same model):

┌──────────────────┐     ┌─────────────────────────┐     ┌──────────────┐
│  User Question   │     │  all-MiniLM-L6-v2       │     │  384-dim     │
│  "What is the    │────▶│  (same model instance)  │────▶│  query       │
│   expense ratio?"│     │                         │     │  vector      │
└──────────────────┘     └─────────────────────────┘     └──────┬───────┘
                                                                │
                                                         Cosine similarity
                                                         search in ChromaDB
                                                                │
                                                         Top-k=5 chunks
                                                         (score ≥ 0.65)
```

### Why Not a Paid Embedding API?
- The corpus is 20 documents producing ~550–1,100 chunks (SID ~40k tok each; KIM ~13k tok each — larger than the original estimate of 200–500 chunks). Local embedding still completes in under a minute on CPU.
- No ongoing cost. No rate limits. No network dependency.
- `all-MiniLM-L6-v2` is the most widely used free model and is well-tested for this scale.

---

## LLM Selection: Free Models (Gemini / Groq)

### Strategy: Dual-Provider with Fallback

Both **Google Gemini** and **Groq** offer free API tiers sufficient for this project. We use one as primary and the other as fallback.

```
                    ┌────────────────────────┐
                    │   Generator Module     │
                    │                        │
                    │   Prompt + Context     │
                    │        │               │
                    │   ┌────▼────┐          │
                    │   │ Primary │          │
                    │   │ Gemini  │──── OK ──────▶ Response
                    │   │ Flash   │          │
                    │   └────┬────┘          │
                    │        │ fail/limit    │
                    │   ┌────▼────┐          │
                    │   │Fallback │          │
                    │   │  Groq   │──── OK ──────▶ Response
                    │   │ LLaMA   │          │
                    │   └────┬────┘          │
                    │        │ fail          │
                    │   ┌────▼────┐          │
                    │   │ Static  │          │
                    │   │ Fallback│──────────────▶ "Service temporarily
                    │   │ Message │          │     unavailable..."
                    │   └─────────┘          │
                    └────────────────────────┘
```

### Model Comparison

| Property | Google Gemini (Free) | Groq (Free) |
|----------|---------------------|-------------|
| **Model** | `gemini-2.0-flash` | `llama-3.1-70b-versatile` |
| **Free tier** | 15 RPM / 1M tokens per day | 30 RPM / 14.4K tokens per day |
| **Latency** | ~1–2s | ~0.3–0.5s (fastest inference) |
| **Context window** | 1M tokens | 128K tokens |
| **Quality** | Excellent for factual Q&A | Very good; strong at following instructions |
| **API key** | Free via Google AI Studio | Free via Groq Console |
| **Python SDK** | `google-generativeai` | `groq` |

### Recommended Configuration

| Setting | Value |
|---------|-------|
| **Primary LLM** | `gemini-2.0-flash` (generous free tier, high quality) |
| **Fallback LLM** | Groq `llama-3.1-70b-versatile` (ultra-fast, good fallback) |
| **Temperature** | `0.1` (near-deterministic for factual answers) |
| **Max output tokens** | `256` (3 sentences + citation + footer easily fit) |
| **Top-p** | `0.9` |
| **Stop sequences** | None needed (output guard handles truncation) |

### LLM Integration Code Pattern

```python
# config.py
LLM_PROVIDERS = {
    "primary": {
        "provider": "gemini",
        "model": "gemini-2.0-flash",
        "api_key_env": "GEMINI_API_KEY",
    },
    "fallback": {
        "provider": "groq",
        "model": "llama-3.1-70b-versatile",
        "api_key_env": "GROQ_API_KEY",
    },
}
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 256
```

---

## Phase 2 — Query Pipeline

### 2.1 Query Classification (Guardrail Layer)

Before retrieval, every user query passes through a lightweight classifier that determines intent:

| Intent | Action |
|--------|--------|
| **Factual** (expense ratio, exit load, SIP amount, lock-in, benchmark, etc.) | Proceed to retrieval |
| **Advisory** ("Should I invest?", "Which fund is better?", comparisons) | Return polite refusal + educational link |
| **Personal data** (PAN, Aadhaar, account number, OTP) | Refuse immediately; do not log the message content |
| **Off-topic** (weather, sports, unrelated) | Return a short "I can only answer mutual fund factual queries" message |

Implementation approach (two layers):
- **Layer 1 — Keyword / regex rules** for high-confidence patterns (e.g., "should I", "which is better", "recommend", PAN regex). Fast, zero-cost, no API call.
- **Layer 2 — LLM-based classification** for ambiguous queries. A short system prompt asks the LLM to output one of: `factual`, `advisory`, `personal_data`, `off_topic`. Uses the same Gemini/Groq free model.

### 2.2 Retrieval

```
User Query ──▶ Embed Query ──▶ Vector Similarity Search (top-k=5) ──▶ Re-rank ──▶ Top 3 Chunks
                 (MiniLM)           (ChromaDB, cosine)                 (score)
```

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| `top_k` (initial retrieval) | 5 | Cast a slightly wider net |
| `top_n` (after re-rank) | 3 | Keep context window small for concise answers |
| Similarity metric | Cosine | Standard for sentence-transformer embeddings |
| Score threshold | 0.65 | Discard low-relevance chunks to avoid hallucination |

**Re-ranking strategy:** Sort retrieved chunks by cosine similarity score descending. Take top 3. If no chunk scores ≥ 0.65, return a "no verified info" fallback.

If no chunk passes the score threshold, return: *"I don't have verified information on this. Please check the official HDFC MF website."*

### 2.3 Response Generation

The top retrieved chunks, their metadata, and the user query are assembled into a prompt and sent to the LLM.

**LLM choice:** Gemini `gemini-2.0-flash` (primary) / Groq `llama-3.1-70b-versatile` (fallback) — both free tier.

#### System Prompt (template)

```
You are a facts-only mutual fund FAQ assistant for HDFC Mutual Fund schemes
listed on Groww. Follow these rules strictly:

1. Answer ONLY using the provided context. Do not use prior knowledge.
2. Keep your answer to a MAXIMUM of 3 sentences.
3. Include EXACTLY ONE source citation link from the context metadata.
4. End every answer with: "Last updated from sources: <scrape_date>"
5. If the context does not contain the answer, say:
   "I don't have verified information on this. Please check [source_url]."
6. NEVER provide investment advice, opinions, comparisons, or recommendations.
7. NEVER ask for or acknowledge personal information (PAN, Aadhaar, etc.).
```

#### User Prompt (template)

```
Context:
---
{chunk_1_text}
[Source: {chunk_1_source_url} | Section: {chunk_1_section_title} | Date: {chunk_1_scrape_date}]

{chunk_2_text}
[Source: {chunk_2_source_url} | Section: {chunk_2_section_title} | Date: {chunk_2_scrape_date}]

{chunk_3_text}
[Source: {chunk_3_source_url} | Section: {chunk_3_section_title} | Date: {chunk_3_scrape_date}]
---

Question: {user_question}
```

#### Response Format

When the answer is found in the corpus:
```
<answer text — max 3 sentences>

Source: <url>
Last updated from sources: <date>
```

When no verified information is available (retrieval returned nothing above threshold):
```
I don't have verified information on this topic.
```
No source URL or date footer is shown — attaching a link when the answer is unknown would be misleading.

#### Refusal Response Format

Advisory queries:
```
I can only answer factual questions about mutual fund schemes.
For guidance on investing, please visit: https://www.amfiindia.com/investor-corner

Facts-only. No investment advice.
```

Personal data / PII queries (no URL — surfacing any link in a PII context is undesirable):
```
Please do not share personal information such as PAN, Aadhaar, phone, or email.
I can only answer factual questions about HDFC Mutual Fund schemes.
```

Off-topic queries (no URL):
```
I can only answer factual questions about HDFC Mutual Fund schemes.
```

---

## Phase 3 — User Interface

### Technology
**Streamlit** — lightweight, Python-native, no frontend build step required.

### UI Components

| Component | Description |
|-----------|-------------|
| **Header** | App title: "Mutual Fund FAQ Assistant" |
| **Disclaimer banner** | Persistent banner: `Facts-only. No investment advice.` |
| **Welcome message** | Greeting + brief explanation of what the bot can do |
| **Example questions** | Three clickable example chips: (1) "What is the expense ratio of HDFC Mid-Cap Fund?" (2) "What is the exit load for HDFC ELSS Tax Saver Fund?" (3) "What is the minimum SIP amount for HDFC Large Cap Fund?" |
| **Chat input** | Single text input at the bottom |
| **Chat history** | Scrollable conversation view showing user questions and bot answers |
| **Source link** | Clickable citation link rendered below each answer — **only shown when verified chunks were retrieved**; omitted for no-info, PII, advisory, and off-topic responses |
| **Footer** | "Last updated from sources: \<date\>" shown per factual response only; omitted for refusals and no-info |

### Layout Sketch

```
┌─────────────────────────────────────────────┐
│  Mutual Fund FAQ Assistant                  │
│  ┌─────────────────────────────────────────┐ │
│  │  Facts-only. No investment advice.      │ │
│  └─────────────────────────────────────────┘ │
│                                             │
│  Welcome! Ask me factual questions about    │
│  HDFC Mutual Fund schemes.                  │
│                                             │
│  Try:                                       │
│  [Expense ratio of HDFC Mid-Cap Fund?]      │
│  [Exit load for HDFC ELSS Tax Saver?]       │
│  [Min SIP for HDFC Large Cap Fund?]         │
│                                             │
│  ┌─────────────────────────────────────────┐ │
│  │          Chat History Area              │ │
│  │  User: What is the exit load...         │ │
│  │  Bot:  The exit load for HDFC ...       │ │
│  │        Source: https://groww.in/...      │ │
│  │        Last updated: 2026-08-18         │ │
│  └─────────────────────────────────────────┘ │
│                                             │
│  [  Type your question here...         > ]  │
└─────────────────────────────────────────────┘
```

---

## Phase 4 — Guardrails & Compliance

### Input Guardrails

| Rule | Implementation |
|------|---------------|
| Block advisory queries | Layer 1: keyword/regex; Layer 2: LLM classifier |
| Block PII in input | Regex scan for PAN (`[A-Z]{5}[0-9]{4}[A-Z]`), Aadhaar (`\d{4}\s?\d{4}\s?\d{4}`), phone (`\d{10}`), email (`\S+@\S+`). Reject and do not log. |
| Block off-topic | Query classifier fallback category |

### Output Guardrails

| Rule | Implementation |
|------|---------------|
| Max 3 sentences | Post-generation sentence count check; truncate if exceeded |
| Exactly 1 citation | Validate that response contains exactly one URL from the corpus metadata |
| Footer present | Append `Last updated from sources: <date>` if missing |
| No advice language | Scan output for advisory keywords ("recommend", "should invest", "better fund"); regenerate or refuse if found |

### Data Privacy
- No user data is persisted beyond the active session.
- Chat history is held in-memory only (Streamlit session state) and cleared on session end.
- PII-matching inputs are rejected before reaching the LLM.

---

## Phase 5 — Project Structure

```
GrowChatBot/
├── docs/
│   ├── ProblemStatement.txt
│   ├── architecture.md            # This file
│   └── edge-cases/                # Per-phase edge cases
│       ├── README.md
│       ├── phase0-corpus.md
│       ├── phase1-ingestion.md
│       ├── phase2-query-pipeline.md
│       ├── phase3-ui.md
│       ├── phase4-guardrails.md
│       └── phase5-project-structure.md
├── context.md
├── data/
│   ├── raw/                       # Scraped HTML / downloaded PDFs
│   ├── processed/                 # Cleaned text files
│   └── chroma_db/                 # ChromaDB persistent store
├── src/
│   ├── ingestion/
│   │   ├── scraper.py             # URL scraping & PDF download
│   │   ├── cleaner.py             # Text cleaning & normalization
│   │   ├── chunker.py             # Section-aware recursive chunking
│   │   └── embedder.py            # MiniLM embedding + ChromaDB upsert
│   ├── pipeline/
│   │   ├── classifier.py          # Query intent classification (regex + LLM)
│   │   ├── retriever.py           # Vector search & re-ranking
│   │   └── generator.py           # LLM prompt assembly & response generation
│   ├── guardrails/
│   │   ├── input_guard.py         # PII detection, advisory-query blocking
│   │   └── output_guard.py        # Response validation (length, citation, no-advice)
│   ├── app.py                     # Streamlit UI entry point
│   └── config.py                  # Config: API keys, model names, thresholds, providers
├── tests/
│   ├── test_classifier.py
│   ├── test_retriever.py
│   ├── test_guardrails.py
│   └── test_generator.py
├── requirements.txt
├── .env.example                   # GEMINI_API_KEY, GROQ_API_KEY (never real values)
├── .gitignore
└── README.md
```

---

## Tech Stack Summary

| Layer | Technology | Cost | Why |
|-------|-----------|------|-----|
| UI | Streamlit | Free | Python-native, zero frontend overhead |
| Embedding model | `all-MiniLM-L6-v2` (sentence-transformers) | Free (local) | 80 MB, fast, no API key, runs on CPU |
| Vector store | ChromaDB | Free (local) | Lightweight, persistent, no infra needed |
| Primary LLM | Google Gemini `gemini-2.0-flash` | Free tier | 15 RPM, 1M tokens/day, excellent quality |
| Fallback LLM | Groq `llama-3.1-70b-versatile` | Free tier | 30 RPM, ultra-fast inference |
| Scraping | `requests` + `BeautifulSoup` + `pdfplumber` | Free | Standard, reliable |
| Orchestration | LangChain (minimal) | Free | Text splitting, retriever abstractions |
| Backend API (optional) | FastAPI | Free | If decoupling UI from pipeline later |

**Total cost: $0** — all components run on free tiers or locally.

---

## Automated Corpus Refresh (GitHub Actions)

The ingestion pipeline (phases 1.2–1.6) is fully offline and parameter-free — no paid API keys required. This makes it safe to run on a schedule via GitHub Actions to keep factsheets, KIMs, and SIDs current.

### Refresh Strategy

| Artifact | Update frequency | Rationale |
|----------|-----------------|-----------|
| Factsheets | Monthly (1st of month) | HDFC publishes new factsheets each month |
| KIM / SID | Quarterly or on scheme change | Updated only when SEBI mandates or AMC changes fund attributes |
| AMFI HTML | Monthly (same run) | Investor corner content changes infrequently |

**What gets committed back to the repo:**
- `data/raw/` — re-scraped HTML and PDFs
- `data/processed/` — re-cleaned text + metadata JSON + `chunks.jsonl`
- `data/chroma_db/` is **not** committed (binary, regenerated at startup from `chunks.jsonl`)

### Workflow: `.github/workflows/refresh-corpus.yml`

```yaml
name: Refresh Corpus

on:
  schedule:
    - cron: "0 2 1 * *"   # 1st of every month at 02:00 UTC
  workflow_dispatch:        # allow manual trigger from GitHub UI

jobs:
  refresh:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run full ingestion pipeline
        run: python -m src.ingestion.run_ingest
        # Scrapes → cleans → chunks → embeds → upserts into chroma_db/
        # run_ingest exits non-zero if chroma_db ends up empty (fail-closed)

      - name: Commit refreshed corpus
        run: |
          git config user.name  "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add data/raw/ data/processed/
          git diff --cached --quiet || git commit -m "chore: automated corpus refresh $(date -u +%Y-%m-%d)"
          git push
```

### Data Flow with Scheduled Refresh

```
GitHub Actions (monthly cron)
        │
        ▼
  run_ingest.py          scrape → clean → chunk → embed → ChromaDB
        │
        ▼
  git commit             data/raw/ + data/processed/ → repo
        │
        ▼
  App startup            if data/chroma_db/ missing → rebuild from chunks.jsonl
  (Streamlit)            (embedder.embed_and_store called once on cold start)
```

### ChromaDB Rebuild on Cold Start

Because `data/chroma_db/` is not committed, the app must rebuild it from `chunks.jsonl` when the directory is absent (e.g., after a fresh clone or a new deployment). `run_ingest.py --from-raw` skips the scrape step and reruns chunking + embedding from existing `data/processed/` files — this takes ~30 seconds on CPU and is called automatically at Streamlit app startup if the collection is missing.

### Security Notes

- The refresh workflow requires **no secrets** — the ingestion pipeline is entirely local (no LLM API calls).
- GEMINI_API_KEY and GROQ_API_KEY are only needed at query time (Streamlit app), not during refresh.
- Scraped URLs are restricted to the allowlist defined in `src/ingestion/seed.py` — the workflow cannot be redirected to arbitrary hosts.

---

## Known Limitations

- ~~Corpus is static~~ — automated monthly refresh via GitHub Actions (see above).
- No real-time NAV or live market data (factsheets lag by ~1 month).
- Limited to the 5 selected HDFC schemes; extending requires adding URLs to `seed.py` and re-running ingestion.
- Embedding model may not capture financial jargon nuances perfectly.
- Single-turn only; no multi-turn conversation memory.
- No authentication or user accounts.
- Free LLM tiers have rate limits (Gemini: 15 RPM; Groq: 30 RPM) — sufficient for demo/small-scale use, not production traffic.
- Groq free tier has a lower daily token budget; heavy usage should prefer Gemini as primary.
- GitHub Actions free tier provides 2,000 minutes/month; the refresh job runs in ~5 minutes, well within limits.
