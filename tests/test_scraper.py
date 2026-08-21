"""Phase 1.2 scraper tests (mocked network)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingestion.scraper import (  # noqa: E402
    classify_document_type,
    discover_official_links,
    fetch_bytes,
    scrape_corpus,
)
from ingestion.seed import load_seed  # noqa: E402


GROWW_HTML = """
<html><body>
<a href="https://www.hdfcfund.com/docs/midcap-factsheet.pdf">Factsheet PDF</a>
<a href="https://www.hdfcfund.com/docs/midcap-sid.pdf">Scheme Information Document</a>
<a href="https://www.moneycontrol.com/mf/foo">Moneycontrol (blocked)</a>
<a href="https://www.amfiindia.com/investor-corner">AMFI investor corner</a>
</body></html>
"""


def test_classify_document_type():
    assert classify_document_type("https://x/a/factsheet.pdf") == "factsheet"
    assert classify_document_type("https://x/kim.pdf", "KIM") == "kim"
    assert classify_document_type("https://x/sid.pdf") == "sid"


def test_discover_official_links_filters_aggregators():
    found = discover_official_links(GROWW_HTML, "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth")
    assert "factsheet" in found
    assert "sid" in found
    assert "amfi_sebi" in found
    assert all("moneycontrol" not in u for u in found.values())


def test_fetch_bytes_rejects_http():
    status, body, ctype, err = fetch_bytes("http://www.hdfcfund.com/x.pdf")
    assert status == 0
    assert body == b""
    assert err and "HTTPS" in err


def test_scrape_corpus_writes_manifest(tmp_path, monkeypatch):
    seed = load_seed()
    scheme = seed.schemes[0]

    def fake_fetch(url, session=None, timeout=30, max_retries=3):
        if "groww.in" in url:
            return 200, GROWW_HTML.encode("utf-8"), "text/html", None
        if url.endswith(".pdf") or "hdfcfund.com" in url or "amfiindia.com" in url:
            return 200, b"%PDF-1.4 fake", "application/pdf", None
        return 404, b"", "text/plain", "HTTP 404"

    monkeypatch.setattr("ingestion.scraper.fetch_bytes", fake_fetch)

    raw_dir = tmp_path / "raw"
    result = scrape_corpus(seed=seed, raw_dir=raw_dir, scheme_ids=[scheme.id])

    assert any(r.ok and r.role == "discovery" for r in result.records)
    assert any(r.ok and r.role == "ingest" and r.document_type == "factsheet" for r in result.records)
    assert not any(r.ok and "moneycontrol" in r.url for r in result.records)

    manifest = raw_dir / "fetch_manifest.json"
    assert manifest.is_file()
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    assert len(rows) >= 1
    assert any(r.get("local_path") for r in rows)

    # Artifacts on disk
    scheme_files = list((raw_dir / scheme.id).glob("*"))
    assert len(scheme_files) >= 1
