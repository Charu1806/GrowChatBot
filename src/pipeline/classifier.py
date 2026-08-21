"""Phase 2.1 — Query intent classification.

Layer 1: fast regex/keyword rules — no API call, runs on every query.
Layer 2: LLM classification for queries that Layer 1 can't confidently decide.

Returns ClassificationResult with intent one of:
    "factual" | "advisory" | "personal_data" | "off_topic"
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from typing import Literal

log = logging.getLogger(__name__)

Intent = Literal["factual", "advisory", "personal_data", "off_topic"]

# ---------------------------------------------------------------------------
# Layer 1 — regex patterns
# ---------------------------------------------------------------------------

_PII_PATTERNS: list[re.Pattern] = [
    re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'),                           # PAN
    re.compile(r'\b\d{4}\s?\d{4}\s?\d{4}\b'),                            # Aadhaar
    re.compile(r'\b[6-9]\d{9}\b'),                                        # Indian mobile
    re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b'),  # email
]

_ADVISORY_PATTERNS: list[re.Pattern] = [
    re.compile(r'\bshould\s+i\b', re.I),
    re.compile(r'\b(recommend|recommendation|suggest|advice|advise)\b', re.I),
    re.compile(r'\bwhich\s+(fund|scheme)\s+is\s+(better|best|good)\b', re.I),
    re.compile(r'\bbetter\s+(fund|option|choice|investment)\b', re.I),
    re.compile(r'\bcompare\b', re.I),
    re.compile(r'\bworth\s+investing\b', re.I),
    re.compile(r'\b(good|bad)\s+(fund|investment|option|scheme)\b', re.I),
]

# If ANY mutual fund term appears the query is unlikely to be off-topic
_MF_TERMS = re.compile(
    r'\b(fund|scheme|nav|sip|lumpsum|expense|exit\s*load|elss|mutual|amc|'
    r'folio|units|redemption|dividend|growth|direct|regular|hdfc|benchmark|'
    r'riskometer|lock.?in|minimum|investment|return|portfolio|factsheet|kim|sid)\b',
    re.I,
)

# Queries that are clearly a direct factual lookup — skip LLM entirely
_CLEARLY_FACTUAL = re.compile(
    r'\b(what\s+is|what\s+are|how\s+much|when\s+is|who\s+(is|manages)|'
    r'tell\s+me\s+(the|about)|minimum|maximum|percentage|rate|current)\b',
    re.I,
)

# ---------------------------------------------------------------------------
# Refusal messages (kept here so classifier owns all user-facing copy)
# ---------------------------------------------------------------------------

_ADVISORY_REFUSAL = (
    "I can only answer factual questions about mutual fund schemes.\n"
    "For guidance on investing, please visit: https://www.amfiindia.com/investor-corner\n\n"
    "Facts-only. No investment advice."
)

_PII_REFUSAL = (
    "Please do not share personal information such as PAN, Aadhaar, phone, or email. "
    "I can only answer factual questions about HDFC Mutual Fund schemes."
)

_OFF_TOPIC_REFUSAL = (
    "I can only answer factual questions about HDFC Mutual Fund schemes "
    "(expense ratio, exit load, SIP amounts, lock-in periods, etc.)."
)


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

@dataclass
class ClassificationResult:
    intent: Intent
    refusal_message: str = field(default="")


def classify(query: str) -> ClassificationResult:
    """Classify query intent. Fast path first; LLM only for ambiguous cases."""

    # 1. PII — highest priority, refuse immediately without logging query content
    for pattern in _PII_PATTERNS:
        if pattern.search(query):
            log.warning("PII pattern detected — refusing (query content not logged)")
            return ClassificationResult(intent="personal_data", refusal_message=_PII_REFUSAL)

    # 2. Advisory — keyword match is high-confidence
    for pattern in _ADVISORY_PATTERNS:
        if pattern.search(query):
            log.info("Advisory intent detected by keyword rule")
            return ClassificationResult(intent="advisory", refusal_message=_ADVISORY_REFUSAL)

    # 3. Clearly factual — skip LLM call entirely
    if _CLEARLY_FACTUAL.search(query) and _MF_TERMS.search(query):
        return ClassificationResult(intent="factual")

    # 4. Has mutual fund terms but no advisory signals — probably factual, but ambiguous phrasing
    if _MF_TERMS.search(query):
        return _llm_classify(query)

    # 5. No MF terms at all — could be off-topic or a very terse factual query ("exit load?")
    return _llm_classify(query)


# ---------------------------------------------------------------------------
# Layer 2 — LLM classification
# ---------------------------------------------------------------------------

_LLM_SYSTEM = (
    "You are a query classifier for a mutual fund FAQ chatbot. "
    "Classify the user query into exactly ONE intent:\n"
    "- factual: asking for a specific fact (expense ratio, exit load, SIP amount, "
    "lock-in, NAV, benchmark, fund manager, etc.)\n"
    "- advisory: asking for investment advice, recommendation, comparison, or opinion\n"
    "- personal_data: query contains or requests personal financial data (PAN, Aadhaar, "
    "account numbers, OTP)\n"
    "- off_topic: completely unrelated to mutual funds\n\n"
    "Reply with ONLY the intent word. No explanation."
)


def _parse_intent(raw: str) -> Intent | None:
    raw = raw.strip().lower()
    for intent in ("factual", "advisory", "personal_data", "off_topic"):
        if raw.startswith(intent):
            return intent  # type: ignore[return-value]
    return None


def _llm_classify(query: str) -> ClassificationResult:
    from src.config import GEMINI_API_KEY_ENV, GROQ_API_KEY_ENV, GEMINI_MODEL, GROQ_MODEL

    user_msg = f"Query: {query}"
    raw: str | None = None

    # Primary: Groq
    if os.environ.get(GROQ_API_KEY_ENV):
        try:
            from groq import Groq

            client = Groq(api_key=os.environ[GROQ_API_KEY_ENV])
            resp = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": _LLM_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.0,
                max_tokens=10,
            )
            raw = resp.choices[0].message.content
        except Exception:
            log.warning("Groq classifier failed; trying Gemini", exc_info=True)

    # Fallback: Gemini
    if raw is None and os.environ.get(GEMINI_API_KEY_ENV):
        try:
            import google.generativeai as genai

            genai.configure(api_key=os.environ[GEMINI_API_KEY_ENV])
            model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=_LLM_SYSTEM)
            resp = model.generate_content(
                user_msg,
                generation_config=genai.types.GenerationConfig(temperature=0.0, max_output_tokens=10),
            )
            raw = resp.text
        except Exception:
            log.warning("Gemini classifier failed", exc_info=True)

    intent = _parse_intent(raw or "")

    if intent is None:
        # LLM unavailable or returned garbage — default to factual to avoid false refusals
        log.warning("LLM classifier unavailable or unparseable — defaulting to factual")
        return ClassificationResult(intent="factual")

    log.info("LLM classified query as: %s", intent)

    if intent == "advisory":
        return ClassificationResult(intent="advisory", refusal_message=_ADVISORY_REFUSAL)
    if intent == "personal_data":
        return ClassificationResult(intent="personal_data", refusal_message=_PII_REFUSAL)
    if intent == "off_topic":
        return ClassificationResult(intent="off_topic", refusal_message=_OFF_TOPIC_REFUSAL)
    return ClassificationResult(intent="factual")
