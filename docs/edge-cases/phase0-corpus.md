# Edge Cases — Phase 0: Corpus & Data Sources

Scope: aligned with [`docs/context.md`](../context.md) — HDFC AMC, the 5 Groww scheme URLs as the scheme allowlist, then 15–25 official docs (factsheet, KIM, SID, AMC FAQ, AMFI/SEBI, statement guides).

**Source rule from context.md:** ingest/cite **AMC, AMFI, SEBI** only. The 5 Groww links define *which schemes* are in scope (product context + discovery); they are not a waiver of the no-aggregator citation rule.

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P0-01 | Groww URL is in context.md but is an aggregator, not AMC/AMFI/SEBI | Any of the 5 Groww scheme URLs in context.md (e.g. Mid-Cap Direct Growth) | Keep the URL as a **scheme entry point / allowlist key** only. Collect facts from linked official pages (AMC factsheet, KIM, SID, AMFI/SEBI). **Citation link in answers must be AMC/AMFI/SEBI**, not Groww, when an official document exists. |
| P0-02 | Scheme name mismatch across sources | Groww “HDFC Equity Fund” vs AMC “HDFC Flexi Cap Fund” (rename) | Map aliases in corpus metadata (`scheme_name` + `aliases`). Retrieval must match either name. Do not invent a new scheme. |
| P0-03 | Direct vs Regular plan mixed | User asks about Direct Growth; corpus only has Regular factsheet | Keep plan type in metadata. If Direct facts are missing, say verified Direct data is unavailable; do not substitute Regular numbers. |
| P0-04 | Growth vs IDCW / dividend option | Query about dividend payout on a Growth page | Answer only if the corpus has that option; otherwise “no verified information” + official scheme page. |
| P0-05 | Fewer than 15 URLs collected | Broken links, paywalled PDFs | Log missing docs. Do not pad corpus with blogs or third-party aggregators. Ship with a known-limitations note. |
| P0-06 | More than 25 URLs | Over-collection | Prefer one canonical URL per document type per scheme. Drop duplicates (same SID hosted in two places). |
| P0-07 | Duplicate documents | Same SID on AMC site and Groww-hosted download | Keep one canonical `source_url` (**prefer AMC** per context.md). Deduplicate before embedding. Do not cite Groww if AMC URL exists. |
| P0-08 | Stale vs new factsheet | July and August factsheets both present | Keep latest scrape; store `scrape_date` / document date. Footer uses the date of the cited chunk. |
| P0-09 | URL 404 or redirect to homepage | AMC restructures paths | Mark URL failed; retry once; if still dead, exclude from corpus and list in limitations. |
| P0-10 | HTTPS / TLS failure | Certificate error on AMC site | Do not skip TLS. Fail the fetch; do not ingest unverified HTTP copies from unofficial mirrors. |
| P0-11 | Category diversity incomplete | All large-cap except one | Already selected 5 schemes (mid-cap, equity/flexi, focused, ELSS, large-cap). If a scheme is merged/closed, replace with same category from HDFC only. |
| P0-12 | ELSS-specific docs missing | No lock-in / tax section in SID extract | Add AMFI/SEBI ELSS guidance pages so lock-in/tax process questions still have an official source. |
| P0-13 | Performance tables in factsheet | Returns, CAGR, ranking | Ingest for completeness but **do not answer performance queries with numbers**. Route those to factsheet link only (content restriction). |
| P0-14 | Non-HDFC scheme accidentally included | Nippon / SBI URL in seed list | Reject at corpus validation. Scheme allowlist = the **5 Groww URLs in context.md** only; document allowlist = official docs linked from those + AMFI/SEBI. |
| P0-15 | Third-party “official-looking” PDF | Value Research / Moneycontrol / other aggregators | Reject. Matches context.md: AMC, AMFI, SEBI only (Groww = discovery / scheme keys, not citation source). |
| P0-16 | Language / bilingual PDF | Hindi + English SID | Prefer English sections for chunking. If only Hindi, skip or store with `language` metadata; do not machine-translate as a new fact. |
| P0-17 | Very large SID (100+ pages) | Full SID PDF | Ingest targeted sections (load, expense, SIP, lock-in, risk, benchmark, tax, how to invest/statements). Do not require every appendix. |
| P0-18 | Image-only factsheet | Scanned PDF with no text layer | OCR is optional. If no text, skip embedding and note “document not machine-readable.” Do not guess numbers from screenshots. |
| P0-19 | Statement/tax guide is process-only | CAS download steps with no scheme facts | Keep as `document_type: guide`. Use for process queries; do not use as expense-ratio source. |
| P0-20 | AMFI/SEBI page is generic | “What is ELSS?” not scheme-specific | Allowed for educational refusals and generic lock-in/tax process. Citation must still be that official page. |

## Validation checklist

- [ ] Schemes match the 5 Groww URLs in `docs/context.md` (or documented replacements).
- [ ] Answer citations are AMC, AMFI, or SEBI (not Groww / blogs / other aggregators).
- [ ] Groww pages used only as entry points to discover linked official docs.
- [ ] Each chunk has `source_url`, `document_type`, `scheme_name`, `scrape_date`.
- [ ] Direct vs Regular and Growth vs IDCW are not mixed in answers.
