# Edge Cases — Phase 1: Data Ingestion & Preprocessing

Scope: scraper, cleaner, metadata, section-aware chunker, MiniLM embeddings, ChromaDB persist.

## Scraping & PDF parse

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P1-01 | HTTP 429 / rate limit | Groww or AMC throttles | Exponential backoff, max 3 retries, then skip URL and log. Do not hammer the site. |
| P1-02 | HTTP 403 / bot block | Cloudflare / WAF | Fail clearly. Do not use unofficial scrape proxies that violate ToS. Manual download into `data/raw/` is allowed if the file is still the official PDF. |
| P1-03 | Timeout / flaky network | 30s hang | Per-request timeout. Partial HTML is discarded. |
| P1-04 | HTML is JS-rendered | Groww SPA with empty initial HTML | Use documented fetch strategy (static HTML if available). If empty, fail the page rather than ingesting a skeleton. |
| P1-05 | PDF is password-protected | Encrypted SID | Skip; log. Do not store password or attempt cracking. |
| P1-06 | Corrupt PDF | `pdfplumber` exception | Skip file; do not write empty chunks. |
| P1-07 | Multi-column factsheet layout | Tables split across columns | Prefer table extraction. If columns interleave sentences, keep row-wise table text; do not merge unrelated cells. |
| P1-08 | Headers/footers repeated every page | “HDFC Mutual Fund \| Page 12” | Strip repeating headers/footers in cleaner. |
| P1-09 | Mixed content types | HTML page + linked PDF | Store as two documents with distinct `document_type` and URLs. |

## Cleaning & metadata

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P1-10 | Empty after cleaning | Page is only nav/cookie banner | Do not embed. Log “no factual content.” |
| P1-11 | Boilerplate disclaimer dominates | Long “mutual fund investments are subject to market risk” block | Remove as boilerplate for retrieval text; do not treat as scheme facts. |
| P1-12 | Missing required metadata | No `source_url` or `scrape_date` | Reject the document at upsert. |
| P1-13 | Wrong scheme tagged | Mid-cap text stored as Large Cap | Fail corpus QA (keyword/title check). Re-tag or drop. |
| P1-14 | Unicode / special chars | ₹, %, em-dash, NBSP | Normalize whitespace; keep ₹ and % in facts. |
| P1-15 | Tables as HTML | Expense ratio in `<table>` | Convert to readable lines, e.g. `Direct Plan: 0.7%`. |

## Chunking

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P1-16 | No markdown headings | Plain PDF text | Fall back to recursive split on `\n\n`, `\n`, `. `. Set `section_title` to `"unknown"` or first line. |
| P1-17 | Section larger than 500 tokens | Long SID “Investment Strategy” | Recursive split with 50-token overlap. Same `section_title` on all sub-chunks. |
| P1-18 | Fact split across boundary | “Exit load is 1% if redeemed” / next chunk “within 1 year” | Overlap 50 tokens should keep the clause intact. QA: search “exit load” chunks must contain the full rule. |
| P1-19 | Chunk below 50 tokens | Heading-only fragment | Discard. |
| P1-20 | Two facts in one 500-token chunk | Expense ratio + exit load in same section | Allowed. Retrieval still works; generator must answer only the asked fact. |
| P1-21 | Overlap duplicates nearly identical chunks | High overlap on short section | Deduplicate near-identical text before embed (hash/normalized text). |
| P1-22 | Table row vs paragraph | SIP min 100 vs 500 in different rows (Direct vs Regular) | Keep plan labels in the same chunk as the number. |

## Embedding & ChromaDB

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P1-23 | Empty string embed | Cleaner left `""` | Skip; MiniLM on empty text is useless. |
| P1-24 | Very long chunk slipped through | >500 tokens | Re-chunk; do not silently truncate embeddings. |
| P1-25 | Model load failure | No disk / no `sentence-transformers` cache | Fail ingestion with a clear error. Do not switch to a paid embedding API. |
| P1-26 | CPU memory pressure | Large batch embed | Batch size 16–32. Process per document. |
| P1-27 | Dimension mismatch | Mixing MiniLM-L6 (384) with mpnet (768) | One model per collection. Recreate collection if model changes. |
| P1-28 | Re-ingest duplicates IDs | Same `chunk_id` upserted twice | Upsert by stable `chunk_id`. Re-run is idempotent. |
| P1-29 | Chroma persist path missing | `data/chroma_db/` deleted | Recreate directory; require full re-ingest. App should error if collection empty. |
| P1-30 | Concurrent ingest | Two scripts writing Chroma | Single-writer. Lock or sequential runs only. |
| P1-31 | Special tokens / numbers only | Chunk is `0.70%` with no words | Keep if metadata has section title; otherwise attach surrounding sentence so retrieval can match “expense ratio.” |

## Pipeline-level

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P1-32 | Partial ingest crash | Embedder dies after 3/20 docs | Resume from last successful document; do not leave half-written collection without a status file. |
| P1-33 | Clock / scrape_date wrong | System date in the future | Use scrape timestamp captured at fetch time, ISO date. |
