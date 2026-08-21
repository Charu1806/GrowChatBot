# Edge Cases — Phase 4: Guardrails & Compliance

Scope: input PII/advisory/off-topic blocks, output format (≤3 sentences, one citation, footer, no advice), privacy (no persist).

## Input guardrails

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P4-01 | PAN | `ABCDE1234F` | Block. Do not log message. Do not send to LLM. |
| P4-02 | PAN with spaces/lowercase | `abcde 1234 f` | Normalize then match. Block. |
| P4-03 | Aadhaar | `1234 5678 9012` | Block. Do not log. |
| P4-04 | 12-digit non-Aadhaar | Scheme code or amount `100000000000` | Avoid over-blocking: require Aadhaar-like grouping or explicit “aadhaar” nearby if possible. Prefer block on `\d{4}\s?\d{4}\s?\d{4}` only when 12 digits look like ID (not amounts with commas). Document false-positive policy: if unsure, block. |
| P4-05 | Phone 10-digit | `9876543210` | Block. |
| P4-06 | Phone with +91 | `+91 98765 43210` | Block. |
| P4-07 | Email | `user@gmail.com` | Block. |
| P4-08 | OTP | “my OTP is 123456” | Block (OTP keyword + 4–8 digits). |
| P4-09 | Account / folio number | “folio 123456789012” | Block on folio/account/client-id keywords + long digit strings. |
| P4-10 | False positive PAN | Word `ASSET1` style | PAN is `[A-Z]{5}[0-9]{4}[A-Z]`. Unlikely English; still block matches. |
| P4-11 | Advisory keywords | recommend, better fund, should I invest | Refuse + AMFI/SEBI link + facts-only line. |
| P4-12 | Soft advice | “Is it safe for beginners?” | Advisory. Refuse. |
| P4-13 | Off-topic + PII | “What’s the weather, my email is x@y.com” | PII takes precedence: PII refusal, no logging. |
| P4-14 | Encoded PII | Base64 PAN | Best-effort decode not required. If decoded in query, still regex on raw. Do not store. |
| P4-15 | Image/file upload | User attaches Aadhaar photo | UI should not accept uploads. If added later: reject files. |

## Output guardrails

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P4-16 | 4+ sentences | LLM verbose | Keep first 3 sentences that are factual; drop rest. Then citation + footer. |
| P4-17 | 0 sentences | Blank / only URL | Use no-verified-info template + one corpus URL + footer. |
| P4-18 | Citation not in corpus | LLM invented URL | Replace with retrieved chunk `source_url`. |
| P4-19 | Citation is Groww when AMC URL exists in chunk metadata | Aggregator link | Prefer official AMC/AMFI/SEBI URL from metadata. |
| P4-20 | Multiple URLs | LLM lists three sources | Keep one (top retrieved). Strip others. |
| P4-21 | Advice language in output | “I recommend SIP” | One regenerate with stronger prompt; if still present, canned refusal. |
| P4-22 | Comparison in output | “Large cap is better than mid cap” | Same as advice: strip/regenerate/refuse. |
| P4-23 | Return / CAGR numbers | “12% annualized” | Strip numbers; replace with factsheet-link-only response. |
| P4-24 | Missing footer | — | Append `Last updated from sources: <date>`. |
| P4-25 | Future date | Scrape date bug | Do not show future dates; use ingest timestamp or omit day and flag in logs. |
| P4-26 | User-facing PII echo | Model repeats PAN from context (should never be in context) | Output scan same PII regex; redact and refuse. |
| P4-27 | HTML/script in model output | markdown image, javascript URL | Sanitize; allow only http(s) corpus hosts. |
| P4-28 | Infinite regenerate loop | Guard always fails | Max 1 regenerate then static safe response. |

## Privacy & session

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P4-29 | Chat written to disk | Streamlit cache, log files | Do not write user messages to `data/`. Logs must not include PII or full prompts with PII (PII blocked earlier). |
| P4-30 | Analytics | Third-party tracker | None. No email/phone collection. |
| P4-31 | Session end | Tab close | Memory dropped. No account. |
| P4-32 | Debug mode prints query | Developer `print(user)` | Disable in default config. |

## Compliance mapping

| Constraint | Guard |
|------------|--------|
| No investment advice | P4-11, P4-12, P4-21, P4-22 |
| No performance calculations | P4-23, Phase 2 performance routing |
| Official sources only | P4-18, P4-19 |
| One citation + last updated | P4-16–P4-20, P4-24 |
| No PAN/Aadhaar/account/OTP/email/phone | P4-01–P4-09, P4-26, P4-29 |
