"""Phase 4 — Input guardrails.

Wraps the classifier with:
- Unicode normalization (NFKC) before any processing
- Hard query-length cap (500 chars) — refuse oversized inputs at the boundary
- Explicit PII pre-check *before* any logging so personal data is never written
  to log files even transiently
"""

from __future__ import annotations

import logging
import unicodedata

from src.pipeline.classifier import ClassificationResult, classify

log = logging.getLogger(__name__)

_MAX_QUERY_LEN = 500

_TOO_LONG_REFUSAL = (
    "Your question is too long (max 500 characters). "
    "Please rephrase as a short, specific question about HDFC Mutual Fund schemes."
)

# PII patterns duplicated here so we can check *before* calling classify()
# (which itself logs the call site).  classify() also checks — belt-and-braces.
import re as _re

_PII_QUICK: list[_re.Pattern] = [
    _re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'),                            # PAN
    _re.compile(r'\b\d{4}\s?\d{4}\s?\d{4}\b'),                             # Aadhaar
    _re.compile(r'\b[6-9]\d{9}\b'),                                         # Indian mobile
    _re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b'), # email
]

_PII_REFUSAL = (
    "Please do not share personal information such as PAN, Aadhaar, phone, or email. "
    "I can only answer factual questions about HDFC Mutual Fund schemes."
)


def guard_input(query: str) -> ClassificationResult:
    """Sanitise and classify an incoming query.

    Processing order:
      1. Normalise unicode (NFKC) — handles lookalike characters / confusables
      2. Length check — oversized inputs refused before any logging
      3. PII boundary check — personal data refused before reaching classifier logging
      4. Delegate to classifier for advisory / off-topic / factual decision

    Returns ClassificationResult with:
      intent == "factual"       → proceed to retrieval
      intent == "advisory"      → refusal_message has AMFI link
      intent == "personal_data" → refusal_message has NO URL
      intent == "off_topic"     → refusal_message has NO URL
    """
    # 1. Normalise unicode to collapse homoglyphs and full-width chars
    query = unicodedata.normalize("NFKC", query).strip()

    # 2. Hard length cap — refuse before logging query content
    if len(query) > _MAX_QUERY_LEN:
        log.warning("Query exceeded max length (%d chars) — refusing", len(query))
        return ClassificationResult(intent="off_topic", refusal_message=_TOO_LONG_REFUSAL)

    # 3. Explicit PII boundary check — must NOT log the query text on match
    for pattern in _PII_QUICK:
        if pattern.search(query):
            log.warning("PII detected at input boundary — refusing (content not logged)")
            return ClassificationResult(intent="personal_data", refusal_message=_PII_REFUSAL)

    # 4. Full classification (regex fast-path + LLM fallback)
    return classify(query)
