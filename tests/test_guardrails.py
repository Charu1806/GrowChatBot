"""Tests for Phase 4 — input and output guardrails.

All tests are fully offline (no LLM API calls required).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.guardrails.input_guard import _MAX_QUERY_LEN, guard_input
from src.guardrails.output_guard import (
    _ADVISORY_FALLBACK,
    _fix_citation,
    _parse_response,
    _truncate_to_sentences,
    guard_output,
)
from src.pipeline.retriever import RetrievedChunk


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_chunk(
    source_url: str = "https://www.hdfcfund.com/factsheet.pdf",
    scrape_date: str = "2026-08-01",
    scheme_name: str = "HDFC Mid-Cap Fund – Direct Growth",
    document_type: str = "factsheet",
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="test-001",
        text="The exit load is 1% if redeemed within 1 year.",
        scheme_name=scheme_name,
        document_type=document_type,
        source_url=source_url,
        scrape_date=scrape_date,
        section_title="Exit Load",
        similarity=0.85,
    )


# ---------------------------------------------------------------------------
# INPUT GUARDRAILS
# ---------------------------------------------------------------------------

class TestInputGuardLength:
    def test_short_query_passes(self):
        result = guard_input("What is the expense ratio of HDFC Mid-Cap Fund?")
        assert result.intent == "factual"

    def test_query_at_limit_passes(self):
        query = "x" * _MAX_QUERY_LEN
        result = guard_input(query)
        # May be off_topic or factual — must not crash
        assert result.intent in ("off_topic", "factual", "advisory", "personal_data")

    def test_query_over_limit_refused(self):
        query = "What is the expense ratio? " + "x" * (_MAX_QUERY_LEN + 1)
        result = guard_input(query)
        assert result.intent == "off_topic"
        assert "500 characters" in result.refusal_message

    def test_very_long_query_no_url_in_refusal(self):
        query = "a" * 600
        result = guard_input(query)
        # Length refusal message should not contain external URLs
        if "http" in result.refusal_message:
            pytest.fail("Length refusal must not contain a URL")


class TestInputGuardPII:
    def test_pan_refused_before_classifier(self):
        result = guard_input("PAN is ABCDE1234F")
        assert result.intent == "personal_data"
        assert "http" not in result.refusal_message

    def test_email_refused(self):
        result = guard_input("My email is test@example.com")
        assert result.intent == "personal_data"

    def test_aadhaar_refused(self):
        result = guard_input("Aadhaar: 9876 5432 1098")
        assert result.intent == "personal_data"

    def test_mobile_refused(self):
        result = guard_input("Call me at 9123456789")
        assert result.intent == "personal_data"


class TestInputGuardUnicode:
    def test_unicode_normalization_fullwidth(self):
        # Full-width digits should normalise to ASCII — Aadhaar made of full-width chars
        # This tests that NFKC normalization runs without crashing
        query = "１２３４ ５６７８ ９０１２"
        result = guard_input(query)
        # Normalised to "1234 5678 9012" — matches Aadhaar pattern
        assert result.intent == "personal_data"

    def test_normal_factual_query(self):
        result = guard_input("What is the minimum SIP amount for HDFC Large Cap Fund?")
        assert result.intent == "factual"


class TestInputGuardAdvisory:
    def test_advisory_blocked(self):
        result = guard_input("Should I invest in HDFC Mid-Cap Fund?")
        assert result.intent == "advisory"
        assert "amfiindia.com" in result.refusal_message

    def test_factual_not_blocked(self):
        result = guard_input("What is the exit load for HDFC ELSS Tax Saver Fund?")
        assert result.intent == "factual"


# ---------------------------------------------------------------------------
# OUTPUT GUARDRAILS — unit helpers
# ---------------------------------------------------------------------------

class TestParseResponse:
    def test_well_formed_response(self):
        response = (
            "The exit load is 1% if redeemed within 12 months.\n\n"
            "Source: https://www.hdfcfund.com/page\n"
            "Last updated from sources: 2026-08-01"
        )
        body, source, footer = _parse_response(response)
        assert "exit load" in body
        assert source.startswith("Source:")
        assert "Last updated" in footer

    def test_response_without_footer(self):
        response = "The expense ratio is 0.85% per annum."
        body, source, footer = _parse_response(response)
        assert "expense ratio" in body
        assert source == ""
        assert footer == ""

    def test_response_with_only_body_and_source(self):
        response = "The lock-in period is 3 years.\n\nSource: https://www.hdfcfund.com"
        body, source, footer = _parse_response(response)
        assert "3 years" in body
        assert "Source:" in source
        assert footer == ""


class TestTruncateToSentences:
    def test_three_sentences_unchanged(self):
        text = "First sentence. Second sentence. Third sentence."
        result = _truncate_to_sentences(text, 3)
        assert result == text

    def test_four_sentences_truncated(self):
        text = "First. Second. Third. Fourth extra sentence that should be removed."
        result = _truncate_to_sentences(text, 3)
        assert "Fourth" not in result

    def test_one_sentence_unchanged(self):
        text = "The expense ratio is 0.85%."
        assert _truncate_to_sentences(text, 3) == text

    def test_truncated_ends_with_punctuation(self):
        text = "A sentence. B sentence. C sentence. D sentence that goes on and on."
        result = _truncate_to_sentences(text, 3)
        assert result[-1] in ".!?"


class TestFixCitation:
    def test_no_url_injects_from_chunks(self):
        chunks = [_make_chunk(source_url="https://www.hdfcfund.com/factsheet.pdf")]
        source = _fix_citation("The exit load is 1%.", "", chunks)
        assert "hdfcfund.com" in source

    def test_single_approved_url_kept(self):
        chunks = [_make_chunk()]
        source = _fix_citation(
            "Some body text",
            "Source: https://www.hdfcfund.com/factsheet.pdf",
            chunks,
        )
        assert "hdfcfund.com" in source

    def test_multiple_urls_keeps_first(self):
        chunks = [_make_chunk()]
        source = _fix_citation(
            "Body with https://www.hdfcfund.com/a and https://www.hdfcfund.com/b",
            "",
            chunks,
        )
        # Should contain exactly one URL
        urls = [w for w in source.split() if w.startswith("http")]
        assert len(urls) == 1

    def test_unapproved_url_triggers_chunk_fallback(self):
        chunks = [_make_chunk(source_url="https://www.hdfcfund.com/factsheet.pdf")]
        source = _fix_citation(
            "Body with https://www.random-site.com",
            "Source: https://www.random-site.com",
            chunks,
        )
        assert "hdfcfund.com" in source


# ---------------------------------------------------------------------------
# OUTPUT GUARDRAILS — guard_output integration
# ---------------------------------------------------------------------------

class TestGuardOutputAdvisoryLeak:
    def test_advisory_leak_replaced(self):
        response = "I recommend investing in HDFC Mid-Cap Fund for long term growth."
        result = guard_output(response, [_make_chunk()])
        assert result == _ADVISORY_FALLBACK

    def test_subtle_advisory_leak(self):
        response = "This is the best fund for your portfolio. Source: https://www.hdfcfund.com\nLast updated from sources: 2026-08-01"
        result = guard_output(response, [_make_chunk()])
        assert result == _ADVISORY_FALLBACK

    def test_no_leak_passes_through(self):
        response = (
            "The exit load is 1% if redeemed within 12 months.\n\n"
            "Source: https://www.hdfcfund.com/factsheet.pdf\n"
            "Last updated from sources: 2026-08-01"
        )
        result = guard_output(response, [_make_chunk()])
        assert "exit load" in result
        assert result != _ADVISORY_FALLBACK


class TestGuardOutputNoChunks:
    def test_no_info_response_unchanged(self):
        response = "I don't have verified information on this topic."
        result = guard_output(response, [])
        assert result == response

    def test_service_unavailable_unchanged(self):
        response = (
            "The answer service is temporarily unavailable. "
            "Please check the official HDFC MF website: https://www.hdfcfund.com"
        )
        result = guard_output(response, [])
        assert result == response


class TestGuardOutputSentenceCap:
    def test_four_sentence_body_truncated(self):
        chunks = [_make_chunk()]
        long_body = (
            "The exit load is 1% if redeemed within one year. "
            "This applies to all units. "
            "No exit load applies after one year. "
            "This fourth sentence should be removed from the response."
        )
        response = (
            f"{long_body}\n\n"
            "Source: https://www.hdfcfund.com/factsheet.pdf\n"
            "Last updated from sources: 2026-08-01"
        )
        result = guard_output(response, chunks)
        assert "fourth sentence should be removed" not in result

    def test_three_sentence_body_unchanged(self):
        chunks = [_make_chunk()]
        response = (
            "The exit load is 1%. It applies within one year. No load after that.\n\n"
            "Source: https://www.hdfcfund.com/factsheet.pdf\n"
            "Last updated from sources: 2026-08-01"
        )
        result = guard_output(response, chunks)
        assert "No load after that" in result


class TestGuardOutputFooter:
    def test_missing_footer_appended(self):
        chunks = [_make_chunk(scrape_date="2026-08-01")]
        response = "The expense ratio is 0.85% per annum.\n\nSource: https://www.hdfcfund.com/x"
        result = guard_output(response, chunks)
        assert "Last updated from sources: 2026-08-01" in result

    def test_existing_footer_preserved(self):
        chunks = [_make_chunk(scrape_date="2026-08-01")]
        response = (
            "The expense ratio is 0.85%.\n\n"
            "Source: https://www.hdfcfund.com/x\n"
            "Last updated from sources: 2026-07-15"
        )
        result = guard_output(response, chunks)
        assert "Last updated from sources:" in result


class TestGuardOutputCitation:
    def test_missing_citation_injected(self):
        chunks = [_make_chunk(source_url="https://www.hdfcfund.com/factsheet.pdf")]
        response = "The minimum SIP is ₹100 per month."
        result = guard_output(response, chunks)
        assert "hdfcfund.com" in result
        assert "Source:" in result

    def test_well_formed_response_structure(self):
        chunks = [_make_chunk()]
        response = (
            "The exit load is 1% if redeemed within 12 months.\n\n"
            "Source: https://www.hdfcfund.com/factsheet.pdf\n"
            "Last updated from sources: 2026-08-01"
        )
        result = guard_output(response, chunks)
        assert "Source:" in result
        assert "Last updated from sources:" in result
        assert "hdfcfund.com" in result
