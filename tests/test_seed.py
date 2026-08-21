"""Phase 1.1 done checks: seed load + allowlist fail-closed."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingestion.seed import (  # noqa: E402
    EXPECTED_SCHEME_COUNT,
    SeedError,
    assert_url_allowed,
    is_url_allowed,
    load_seed,
)


def test_load_seed_yields_exactly_five_schemes():
    seed = load_seed()
    assert len(seed.schemes) == EXPECTED_SCHEME_COUNT
    assert seed.amc == "HDFC Mutual Fund"
    assert len(seed.groww_urls()) == 5


def test_groww_allowed_for_discovery_only():
    url = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
    assert is_url_allowed(url, role="discovery") is True
    assert is_url_allowed(url, role="ingest") is False
    assert is_url_allowed(url, role="cite") is False
    with pytest.raises(SeedError):
        assert_url_allowed(url, role="cite")


def test_official_hosts_allowed_for_ingest_and_cite():
    for url in (
        "https://www.hdfcfund.com/content/factsheet.pdf",
        "https://www.amfiindia.com/investor-corner",
        "https://www.sebi.gov.in/legal/circulars/",
    ):
        assert is_url_allowed(url, role="ingest") is True
        assert is_url_allowed(url, role="cite") is True
        assert_url_allowed(url, role="ingest")


def test_aggregators_rejected():
    for url in (
        "https://www.moneycontrol.com/mutual-funds/nav/",
        "https://www.valueresearchonline.com/funds/",
        "https://economictimes.indiatimes.com/mf/",
    ):
        assert is_url_allowed(url, role="ingest") is False
        with pytest.raises(SeedError):
            assert_url_allowed(url, role="ingest")


def test_unknown_host_fails_closed():
    with pytest.raises(SeedError):
        assert_url_allowed("https://example.com/hdfc-factsheet.pdf", role="ingest")
