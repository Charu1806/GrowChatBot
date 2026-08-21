"""Phase 4 — Output guardrails.

Validates and patches LLM responses before they reach the UI:

  1. Advisory leak detection  — catches advice language that slipped through generation
  2. Sentence-count cap       — truncate to max 3 sentences (body only, not footer)
  3. Citation count check     — ensure exactly 1 URL from approved domains
  4. Footer guarantee         — append "Last updated…" if LLM omitted it

Response format expected from generator.py:

    <answer body — 1-3 sentences>

    Source: <url>
    Last updated from sources: <scrape_date>

Lines starting with "Source:" or "Last updated" are the footer block.
Everything before those lines is the body.
"""

from __future__ import annotations

import logging
import re

from src.pipeline.retriever import RetrievedChunk

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Advisory leak
# ---------------------------------------------------------------------------

_ADVISORY_LEAK = re.compile(
    r'\b(i recommend|you should invest|better fund|i suggest you|'
    r'you should buy|you should sell|best fund|would recommend|'
    r'good investment|bad investment|worth investing)\b',
    re.I,
)

_ADVISORY_FALLBACK = (
    "I can only provide factual information about mutual fund schemes.\n"
    "For investment guidance, please visit: https://www.amfiindia.com/investor-corner\n\n"
    "Facts-only. No investment advice."
)

# ---------------------------------------------------------------------------
# Sentence splitter — splits on ". ", "! ", "? " followed by capital or quote.
# Avoids splitting on "p.a." or mid-sentence decimals like "1.5%".
# ---------------------------------------------------------------------------

_SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[A-Z"\'])')

# ---------------------------------------------------------------------------
# URL extraction & approved domains
# ---------------------------------------------------------------------------

_URL_RE = re.compile(r'https?://[^\s\])\'">,]+')

_APPROVED_DOMAINS = (
    "hdfcfund.com",
    "amfiindia.com",
    "sebi.gov.in",
    "groww.in",
)


def _is_approved_url(url: str) -> bool:
    return any(domain in url for domain in _APPROVED_DOMAINS)


def _pick_best_url(chunks: list[RetrievedChunk]) -> str:
    """Return the best source URL from retrieved chunks (highest-ranked first)."""
    for chunk in chunks:
        if chunk.source_url and _is_approved_url(chunk.source_url):
            return chunk.source_url
    # fallback to first non-empty URL in chunks even if domain is unexpected
    for chunk in chunks:
        if chunk.source_url:
            return chunk.source_url
    return "https://www.hdfcfund.com"


# ---------------------------------------------------------------------------
# Response parser / reassembler
# ---------------------------------------------------------------------------

# Strip citation markers like 【1】【2】 or [1] [2] that some models emit
_CITATION_MARKER = re.compile(r'\s*[【\[]\d+[】\]]')

# Strip inline "Last updated from sources: ..." that some models embed mid-sentence
_INLINE_FOOTER = re.compile(r'\s*Last updated from sources:\s*[\d\-]+', re.I)

# Strip inline [Source: ...] blocks that some models embed in body text
_INLINE_SOURCE = re.compile(r'\s*\[Source:[^\]]*\]', re.I)


def _parse_response(response: str) -> tuple[str, str, str]:
    """Split response into (body, source_line, footer_line).

    Looks for lines beginning with "Source:" and "Last updated" to identify
    the footer block.  Everything above is the answer body.
    Also strips inline citation markers and embedded footers from the body.
    """
    lines = response.strip().splitlines()
    body_lines: list[str] = []
    source_line = ""
    footer_line = ""

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Source:"):
            source_line = stripped
        elif stripped.startswith("Last updated from sources:"):
            footer_line = stripped
        elif stripped == "" and (source_line or footer_line):
            continue
        else:
            body_lines.append(line)

    body = "\n".join(body_lines).strip()
    # Remove inline noise that some models embed in body or footer text
    body = _CITATION_MARKER.sub("", body)
    body = _INLINE_SOURCE.sub("", body)
    body = _INLINE_FOOTER.sub("", body).strip()
    footer_line = _CITATION_MARKER.sub("", footer_line).strip()
    return body, source_line, footer_line


def _truncate_to_sentences(text: str, max_sentences: int = 3) -> str:
    """Return at most max_sentences sentences from text."""
    sentences = _SENTENCE_END.split(text)
    if len(sentences) <= max_sentences:
        return text
    truncated = " ".join(sentences[:max_sentences])
    # Ensure the last sentence ends with punctuation
    if truncated and truncated[-1] not in ".!?":
        truncated += "."
    log.info("Body truncated from %d to %d sentences", len(sentences), max_sentences)
    return truncated


def _fix_citation(body_and_source: str, source_line: str, chunks: list[RetrievedChunk]) -> str:
    """Ensure exactly one approved-domain URL appears in the source line.

    Scans the full response text (body + source line) for URLs.
    - 0 URLs found  → inject best URL from chunks
    - 1 approved URL → keep it
    - >1 URLs       → keep only the first approved one; strip the rest
    """
    combined = f"{body_and_source} {source_line}"
    found_urls = _URL_RE.findall(combined)
    approved = [u for u in found_urls if _is_approved_url(u)]

    if len(approved) == 1:
        # Already correct — ensure it lives on the Source: line, not buried in body
        if not source_line:
            source_line = f"Source: {approved[0]}"
        return source_line

    if len(approved) == 0:
        # No citation — inject from retrieved chunks
        best = _pick_best_url(chunks)
        log.info("No citation found — injecting: %s", best)
        return f"Source: {best}"

    # Multiple URLs — keep only the first approved one
    log.info("Multiple citations found (%d) — keeping first", len(approved))
    return f"Source: {approved[0]}"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def guard_output(response: str, chunks: list[RetrievedChunk]) -> str:
    """Validate and patch LLM response before display.

    Args:
        response: Raw LLM output (or no-info / service-unavailable fallback).
        chunks:   Retrieved chunks used to generate the response (empty = no-info case).

    Returns:
        Cleaned, validated response string ready to display.
    """
    # 1. Advisory language that slipped through the system prompt
    if _ADVISORY_LEAK.search(response):
        log.warning("Advisory leak detected in LLM output — replacing with refusal")
        return _ADVISORY_FALLBACK

    # 2. No chunks, or generator returned the no-info / service-unavailable sentinel —
    #    do not attach a citation (misleading when the answer is unknown).
    _NO_INFO_SENTINEL = "I don't have verified information on this topic."
    if not chunks or response.startswith(_NO_INFO_SENTINEL) or response.startswith("The answer service is"):
        return response

    # 3. Parse into body + footer components
    body, source_line, footer_line = _parse_response(response)

    # 4. Truncate body to max 3 sentences
    body = _truncate_to_sentences(body, max_sentences=3)

    # 5. Citation: ensure exactly 1 approved URL on the Source: line
    source_line = _fix_citation(body, source_line, chunks)

    # 6. Footer: guarantee "Last updated from sources: <date>"
    if not footer_line:
        footer_line = f"Last updated from sources: {chunks[0].scrape_date}"
        log.info("Footer missing — appended with date %s", chunks[0].scrape_date)

    # 7. Reassemble
    return f"{body}\n\n{source_line}\n{footer_line}"
