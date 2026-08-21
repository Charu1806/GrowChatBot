"""Phase 2.3 — Response generation.

Assembles retrieved chunks into a prompt and calls the LLM.

Provider chain:
    Primary  → Gemini gemini-2.0-flash
    Fallback → Groq   llama-3.1-70b-versatile
    Static   → canned "service unavailable" message
"""

from __future__ import annotations

import logging
import os

from src.pipeline.retriever import RetrievedChunk

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompts (per architecture.md)
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a facts-only mutual fund FAQ assistant for HDFC Mutual Fund schemes listed on Groww.
Follow these rules strictly:

1. Answer ONLY using the provided context. Do not use prior knowledge.
2. Keep your answer to a MAXIMUM of 3 sentences.
3. Include EXACTLY ONE source citation link from the context metadata.
4. End every answer with: "Last updated from sources: <scrape_date>"
5. If the context does not contain the answer, say exactly:
   "I don't have verified information on this topic."
   Do not add any URL or footer in this case.
6. NEVER provide investment advice, opinions, comparisons, or recommendations.
7. NEVER ask for or acknowledge personal information (PAN, Aadhaar, etc.).\
"""

_NO_INFO_FALLBACK = "I don't have verified information on this topic."

_SERVICE_UNAVAILABLE = (
    "The answer service is temporarily unavailable. "
    "Please check the official HDFC MF website: https://www.hdfcfund.com"
)


# ---------------------------------------------------------------------------
# Prompt assembly
# ---------------------------------------------------------------------------

def _build_user_prompt(query: str, chunks: list[RetrievedChunk]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        parts.append(
            f"[{i}] {chunk.text}\n"
            f"[Source: {chunk.source_url} | Section: {chunk.section_title} | Date: {chunk.scrape_date}]"
        )
    context = "\n\n".join(parts)
    return f"Context:\n---\n{context}\n---\n\nQuestion: {query}"


# ---------------------------------------------------------------------------
# LLM callers
# ---------------------------------------------------------------------------

def _call_gemini(user_prompt: str) -> str | None:
    from src.config import GEMINI_API_KEY_ENV, GEMINI_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS

    api_key = os.environ.get(GEMINI_API_KEY_ENV)
    if not api_key:
        log.warning("GEMINI_API_KEY not set — skipping Gemini")
        return None
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=_SYSTEM_PROMPT)
        resp = model.generate_content(
            user_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=LLM_TEMPERATURE,
                max_output_tokens=LLM_MAX_TOKENS,
            ),
        )
        return resp.text.strip()
    except Exception:
        log.warning("Gemini generation failed", exc_info=True)
        return None


def _call_groq(user_prompt: str) -> str | None:
    from src.config import GROQ_API_KEY_ENV, GROQ_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS

    api_key = os.environ.get(GROQ_API_KEY_ENV)
    if not api_key:
        log.warning("GROQ_API_KEY not set — skipping Groq")
        return None
    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=LLM_TEMPERATURE,
            max_tokens=LLM_MAX_TOKENS,
        )
        text = resp.choices[0].message.content.strip()
        return text or None  # treat empty string as None so fallback logic kicks in
    except Exception:
        log.warning("Groq generation failed", exc_info=True)
        return None


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate(query: str, chunks: list[RetrievedChunk]) -> str:
    """Generate a response from the query and retrieved chunks.

    Returns the LLM answer text, or a static fallback if all providers fail.
    Returns the no-info message immediately if chunks is empty.
    """
    if not chunks:
        log.info("No chunks retrieved — returning no-info fallback")
        return _NO_INFO_FALLBACK

    user_prompt = _build_user_prompt(query, chunks)

    # Groq is primary (faster, generous free tier); Gemini is fallback
    response = _call_groq(user_prompt)

    if response is None:
        response = _call_gemini(user_prompt)

    if response is None:
        # Chunks exist but both providers returned nothing — context likely lacked the answer.
        # Return no-info rather than service-unavailable (which implies an outage).
        log.warning("Both LLM providers returned empty — returning no-info fallback")
        return _NO_INFO_FALLBACK

    return response
