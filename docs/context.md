# Project Context: Mutual Fund FAQ Assistant (Facts-Only Q&A)

## Purpose
Build a lightweight Retrieval-Augmented Generation (RAG) assistant for mutual fund FAQs in the Groww product context. The assistant must answer only objective, verifiable questions using official public sources, while strictly avoiding investment advice.

## Core Objective
Design and implement an assistant that:
- Answers factual mutual fund scheme queries.
- Uses a curated corpus of official documents.
- Returns concise, source-backed responses.

## Target Users
- Retail investors comparing mutual fund schemes.
- Customer support and content teams handling repetitive mutual fund questions.

## Scope of Work

### 1) Corpus Definition
- **AMC:** HDFC Mutual Fund
- **Schemes (5):**
  1. [HDFC Mid-Cap Fund – Direct Growth](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth)
  2. [HDFC Equity Fund – Direct Growth](https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth)
  3. [HDFC Focused Fund – Direct Growth](https://groww.in/mutual-funds/hdfc-focused-fund-direct-growth)
  4. [HDFC ELSS Tax Saver Fund – Direct Growth](https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth)
  5. [HDFC Large Cap Fund – Direct Growth](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth)
- Collect 15-25 official public URLs from the above and linked pages, including:
  - Scheme factsheets
  - KIM (Key Information Memorandum)
  - SID (Scheme Information Document)
  - AMC FAQ/help pages
  - AMFI/SEBI guidance pages
  - Statement/tax document download guides

### 2) Assistant Behavior Requirements
The assistant should answer facts-only questions such as:
- Expense ratio
- Exit load
- Minimum SIP amount
- ELSS lock-in period
- Riskometer classification
- Benchmark index
- Statement or capital gains report download process

Response format constraints:
- Maximum 3 sentences per response.
- Exactly one citation link per response.
- Mandatory footer: `Last updated from sources: <date>`.

### 3) Refusal Handling
For advisory or opinionated prompts (for example, "Should I invest?" or "Which fund is better?"), the assistant must:
- Refuse politely and clearly.
- Reinforce the facts-only boundary.
- Provide a relevant educational source link (AMFI or SEBI).

### 4) Minimal UI Requirements
- Welcome message.
- Three example questions.
- Visible disclaimer: `Facts-only. No investment advice.`

## Non-Negotiable Constraints

### Data & Source Policy
- Use only official public sources: AMC, AMFI, SEBI.
- Do not use third-party blogs or aggregator websites.

### Privacy & Security
Do not collect/store/process:
- PAN or Aadhaar numbers
- Account numbers
- OTPs
- Email addresses or phone numbers

### Content Restrictions
- No investment advice or recommendations.
- No performance comparisons or return calculations.
- For performance-related questions, provide official factsheet link only.

### Transparency Rules
- Answers must be short, factual, and verifiable.
- Every answer must include a source link and last-updated date.

## Expected Deliverables
1. README containing:
   - Setup instructions
   - Selected AMC and schemes
   - RAG architecture overview
   - Known limitations
2. Disclaimer snippet:
   - `Facts-only. No investment advice.`

## Success Criteria
- Accurate retrieval of factual mutual fund information.
- Strict facts-only compliance.
- Consistent valid source citation.
- Correct refusal of advisory questions.
- Clean, minimal, user-friendly interface.

## Guiding Principle
Prioritize trust, transparency, and compliance over conversational breadth. The assistant should provide only verified, source-backed information without advisory bias or speculation.
