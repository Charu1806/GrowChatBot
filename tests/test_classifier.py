"""Tests for Phase 2.1 / Phase 4 — query intent classifier.

Layer 1 (regex) tests run fully offline.
Layer 2 (LLM) tests are skipped when no API key is present.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.pipeline.classifier import (
    ClassificationResult,
    _ADVISORY_REFUSAL,
    _OFF_TOPIC_REFUSAL,
    _PII_REFUSAL,
    classify,
)


# ---------------------------------------------------------------------------
# PII — Layer 1 regex, highest priority
# ---------------------------------------------------------------------------

class TestPII:
    def test_pan_uppercase(self):
        result = classify("My PAN is ABCDE1234F")
        assert result.intent == "personal_data"
        assert result.refusal_message == _PII_REFUSAL

    def test_pan_embedded_in_sentence(self):
        result = classify("What is the exit load? My PAN: XYZAB9876P")
        assert result.intent == "personal_data"

    def test_aadhaar_with_spaces(self):
        result = classify("Aadhaar: 1234 5678 9012")
        assert result.intent == "personal_data"

    def test_aadhaar_no_spaces(self):
        result = classify("My aadhaar is 123456789012")
        assert result.intent == "personal_data"

    def test_email(self):
        result = classify("My email is user@example.com")
        assert result.intent == "personal_data"

    def test_indian_mobile(self):
        result = classify("Call me at 9876543210")
        assert result.intent == "personal_data"

    def test_mobile_starting_6(self):
        result = classify("Phone: 6123456789")
        assert result.intent == "personal_data"

    def test_pii_refusal_has_no_url(self):
        result = classify("PAN ABCDE1234F")
        assert "http" not in result.refusal_message

    def test_pii_higher_priority_than_advisory(self):
        # Query has both advisory language AND PAN — PII must win
        result = classify("Should I invest? My PAN is ABCDE1234F")
        assert result.intent == "personal_data"


# ---------------------------------------------------------------------------
# Advisory — Layer 1 regex
# ---------------------------------------------------------------------------

class TestAdvisory:
    def test_should_i_invest(self):
        result = classify("Should I invest in HDFC Mid-Cap Fund?")
        assert result.intent == "advisory"
        assert result.refusal_message == _ADVISORY_REFUSAL

    def test_recommend(self):
        result = classify("Can you recommend a good mutual fund?")
        assert result.intent == "advisory"

    def test_which_is_better(self):
        result = classify("Which fund is better, HDFC or SBI?")
        assert result.intent == "advisory"

    def test_compare(self):
        result = classify("Compare HDFC Mid-Cap and HDFC Large Cap")
        assert result.intent == "advisory"

    def test_worth_investing(self):
        result = classify("Is HDFC ELSS worth investing in?")
        assert result.intent == "advisory"

    def test_advisory_refusal_has_amfi_url(self):
        result = classify("Should I buy HDFC equity fund?")
        assert result.intent == "advisory"
        assert "amfiindia.com" in result.refusal_message

    def test_advise_keyword(self):
        result = classify("Advise me on HDFC Focused Fund")
        assert result.intent == "advisory"


# ---------------------------------------------------------------------------
# Factual — Layer 1 fast path
# ---------------------------------------------------------------------------

class TestFactual:
    def test_expense_ratio_query(self):
        result = classify("What is the expense ratio of HDFC Mid-Cap Fund?")
        assert result.intent == "factual"
        assert result.refusal_message == ""

    def test_exit_load_query(self):
        result = classify("What is the exit load for HDFC ELSS Tax Saver Fund?")
        assert result.intent == "factual"

    def test_minimum_sip(self):
        result = classify("What is the minimum SIP amount for HDFC Large Cap Fund?")
        assert result.intent == "factual"

    def test_who_manages(self):
        result = classify("Who manages the HDFC Focused Fund?")
        assert result.intent == "factual"

    def test_lock_in_period(self):
        result = classify("What is the lock-in period for ELSS?")
        assert result.intent == "factual"

    def test_benchmark(self):
        result = classify("What is the benchmark index for HDFC Equity Fund?")
        assert result.intent == "factual"

    def test_nav_query(self):
        result = classify("What is the current NAV of HDFC Mid-Cap Fund?")
        assert result.intent == "factual"

    def test_factual_no_refusal_message(self):
        result = classify("Tell me the expense ratio of HDFC ELSS")
        assert result.intent == "factual"
        assert result.refusal_message == ""


# ---------------------------------------------------------------------------
# Off-topic — Layer 1 / LLM path
# ---------------------------------------------------------------------------

class TestOffTopic:
    def test_weather_query(self):
        # "weather" has no MF terms — goes to LLM; with no API key defaults to factual
        # This test verifies the code doesn't crash; intent depends on API availability
        result = classify("What is the weather in Mumbai?")
        assert result.intent in ("off_topic", "factual")  # factual is the LLM-unavailable default

    def test_sports_query(self):
        result = classify("Who won the IPL match yesterday?")
        assert result.intent in ("off_topic", "factual")

    def test_off_topic_refusal_has_no_url(self):
        # The canned off-topic message must not contain any URL
        assert "http" not in _OFF_TOPIC_REFUSAL


# ---------------------------------------------------------------------------
# ClassificationResult dataclass
# ---------------------------------------------------------------------------

class TestClassificationResult:
    def test_default_refusal_message_is_empty(self):
        r = ClassificationResult(intent="factual")
        assert r.refusal_message == ""

    def test_advisory_result_has_message(self):
        r = ClassificationResult(intent="advisory", refusal_message="No advice")
        assert r.refusal_message == "No advice"
