"""Phase 1.3 — Clean text & metadata extraction.

Reads fetch_manifest.json, processes each successful ingest entry (HTML or PDF),
writes cleaned .txt + sidecar .json to data/processed/.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from pathlib import Path

from bs4 import BeautifulSoup

import pdfplumber

from src.ingestion.paths import FETCH_MANIFEST_PATH, PROCESSED_DIR, RAW_DIR, REPO_ROOT

log = logging.getLogger(__name__)

# Map raw manifest document_type -> canonical document_type for the schema
_DOC_TYPE_MAP: dict[str, str] = {
    "factsheet": "factsheet",
    "kim": "KIM",
    "sid": "SID",
    "faq": "FAQ",
    "amfi_sebi": "FAQ",
    "statement_guide": "guide",
}

# HTML tags whose entire subtree should be removed before text extraction
_STRIP_TAGS = {
    "script", "style", "noscript", "nav", "header", "footer",
    "aside", "iframe", "form", "button", "svg", "img",
}

# CSS selectors for cookie/banner noise (best-effort)
_NOISE_SELECTORS = [
    "[class*=cookie]", "[id*=cookie]",
    "[class*=banner]", "[id*=banner]",
    "[class*=popup]", "[id*=popup]",
    "[class*=modal]",
    "[class*=ad-]", "[class*=advertisement]",
    "[role=dialog]",
    "[aria-label*=cookie]",
]


# ---------------------------------------------------------------------------
# Text normalisation
# ---------------------------------------------------------------------------

def _normalise(text: str) -> str:
    """Collapse whitespace, keep ₹ % numbers, strip control chars."""
    # Normalise unicode to NFC (keeps ₹ intact)
    text = unicodedata.normalize("NFC", text)
    # Replace tabs and non-breaking spaces with regular spaces
    text = text.replace("\t", " ").replace("\xa0", " ")
    # Collapse runs of spaces within lines
    text = re.sub(r" {2,}", " ", text)
    # Collapse runs of blank lines to at most two newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# HTML cleaner
# ---------------------------------------------------------------------------

def _clean_html(raw_path: Path) -> str:
    with open(raw_path, encoding="utf-8", errors="replace") as fh:
        soup = BeautifulSoup(fh.read(), "lxml")

    # Remove noise subtrees
    for tag_name in _STRIP_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()

    for selector in _NOISE_SELECTORS:
        try:
            for el in soup.select(selector):
                el.decompose()
        except Exception:
            pass

    # Try to find a meaningful content container
    main = (
        soup.find("main")
        or soup.find("article")
        or soup.find(id=re.compile(r"content|main", re.I))
        or soup.find(class_=re.compile(r"content|main", re.I))
        or soup.body
    )

    text = (main or soup).get_text(separator="\n", strip=True)
    return _normalise(text)


# ---------------------------------------------------------------------------
# PDF cleaner
# ---------------------------------------------------------------------------

def _clean_pdf(raw_path: Path) -> str:
    pages: list[str] = []
    with pdfplumber.open(raw_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                pages.append(page_text.strip())

    text = "\n\n".join(pages)
    return _normalise(text)


# ---------------------------------------------------------------------------
# Per-document processor
# ---------------------------------------------------------------------------

def _process_entry(entry: dict, out_dir: Path) -> bool:
    """Clean one manifest entry and write outputs. Returns True on success."""
    if entry.get("http_status") != 200 or not entry.get("local_path"):
        log.info("Skipping %s — fetch failed (status %s)", entry.get("url"), entry.get("http_status"))
        return False

    raw_rel = entry["local_path"]
    raw_path = REPO_ROOT / raw_rel
    if not raw_path.exists():
        log.warning("Raw file missing: %s", raw_path)
        return False

    suffix = raw_path.suffix.lower()
    try:
        if suffix in (".html", ".htm"):
            text = _clean_html(raw_path)
        elif suffix == ".pdf":
            text = _clean_pdf(raw_path)
        else:
            log.warning("Unknown file type %s — skipping %s", suffix, raw_path.name)
            return False
    except Exception as exc:
        log.error("Failed to extract text from %s: %s", raw_path.name, exc)
        return False

    if not text:
        log.warning("Empty text after cleaning — skipping %s", raw_path.name)
        return False

    # Canonical document_type
    raw_dtype = entry.get("document_type", "").lower()
    doc_type = _DOC_TYPE_MAP.get(raw_dtype, raw_dtype)

    metadata = {
        "source_url": entry["url"],
        "document_type": doc_type,
        "scheme_name": entry.get("scheme_name", ""),
        "scrape_date": entry.get("scrape_date", ""),
        "scheme_id": entry.get("scheme_id", ""),
    }

    # Write outputs under out_dir / scheme_id /
    scheme_dir = out_dir / entry.get("scheme_id", "unknown")
    scheme_dir.mkdir(parents=True, exist_ok=True)

    stem = raw_path.stem  # filename without final extension
    txt_path = scheme_dir / f"{stem}.txt"
    meta_path = scheme_dir / f"{stem}.json"

    txt_path.write_text(text, encoding="utf-8")
    meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    log.info("Wrote %s  (%d chars) + metadata", txt_path.name, len(text))
    return True


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def clean_corpus(
    manifest_path: Path | None = None,
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
) -> dict[str, int]:
    """Process all successful ingest entries in the fetch manifest.

    Returns a summary dict with keys: processed, skipped, failed.
    """
    manifest_path = manifest_path or FETCH_MANIFEST_PATH
    processed_dir = processed_dir or PROCESSED_DIR

    if not manifest_path.exists():
        raise FileNotFoundError(f"Fetch manifest not found: {manifest_path}")

    entries: list[dict] = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Only process official ingest docs (role=ingest), not discovery-only Groww pages
    ingest_entries = [e for e in entries if e.get("role") == "ingest"]

    processed_dir.mkdir(parents=True, exist_ok=True)

    counts = {"processed": 0, "skipped": 0, "failed": 0}
    for entry in ingest_entries:
        if entry.get("http_status") != 200:
            counts["skipped"] += 1
            continue
        ok = _process_entry(entry, processed_dir)
        if ok:
            counts["processed"] += 1
        else:
            counts["failed"] += 1

    log.info(
        "Phase 1.3 done — processed=%d  skipped=%d  failed=%d",
        counts["processed"], counts["skipped"], counts["failed"],
    )
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = clean_corpus()
    print(result)
