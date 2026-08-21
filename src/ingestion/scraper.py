"""Phase 1.2 — Scrape Groww entry pages and download official PDFs/HTML.

Outputs:
  - Files under data/raw/{scheme_id}/
  - data/raw/fetch_manifest.json
  - data/seed/discovered_urls.yaml (official slots filled when found)
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import requests
import yaml
from bs4 import BeautifulSoup

from ingestion.paths import (
    DISCOVERED_URLS_PATH,
    FETCH_MANIFEST_PATH,
    RAW_DIR,
    REPO_ROOT,
    SEED_URLS_PATH,
)
from ingestion.seed import (
    CorpusSeed,
    Scheme,
    is_blocked_host,
    is_discovery_host,
    is_official_host,
    is_url_allowed,
    load_seed,
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SEC = 30
MAX_RETRIES = 3
BACKOFF_BASE_SEC = 1.5
MIN_HTML_CHARS = 200
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

DOC_TYPE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("factsheet", re.compile(r"fact[\s_-]*sheet|monthly[\s_-]*portfolio|factsheet", re.I)),
    ("kim", re.compile(r"\bkim\b|key[\s_-]*information[\s_-]*memorandum", re.I)),
    ("sid", re.compile(r"\bsid\b|scheme[\s_-]*information[\s_-]*document", re.I)),
    ("faq", re.compile(r"\bfaq\b|help[\s_-]*centre|help[\s_-]*center|investor[\s_-]*faq", re.I)),
    ("statement_guide", re.compile(
        r"capital[\s_-]*gain|cas\b|account[\s_-]*statement|tax[\s_-]*statement|download",
        re.I,
    )),
    ("amfi_sebi", re.compile(r"amfi|sebi|investor[\s_-]*corner|investor[\s_-]*education", re.I)),
]


@dataclass
class FetchRecord:
    scheme_id: str
    scheme_name: str
    url: str
    role: str  # discovery | ingest
    document_type: str
    http_status: Optional[int]
    local_path: Optional[str]
    scrape_date: str
    content_type: Optional[str] = None
    error: Optional[str] = None
    bytes_written: int = 0

    @property
    def ok(self) -> bool:
        return self.error is None and self.local_path is not None and (self.http_status or 0) == 200


@dataclass
class ScrapeResult:
    records: list[FetchRecord] = field(default_factory=list)
    discovered: dict[str, dict[str, Optional[str]]] = field(default_factory=dict)

    def successful(self) -> list[FetchRecord]:
        return [r for r in self.records if r.ok]

    def validate_done_check(self, seed: CorpusSeed) -> None:
        """At least one raw artifact per scheme (or documented failure); no aggregators on success."""
        by_scheme: dict[str, list[FetchRecord]] = {s.id: [] for s in seed.schemes}
        for rec in self.records:
            by_scheme.setdefault(rec.scheme_id, []).append(rec)

        for scheme in seed.schemes:
            rows = by_scheme.get(scheme.id, [])
            if not rows:
                raise RuntimeError(f"No fetch attempts recorded for scheme {scheme.id}")
            if not any(r.ok for r in rows) and not any(r.error for r in rows):
                raise RuntimeError(f"Scheme {scheme.id} has neither success nor documented failure")

        for rec in self.successful():
            if is_blocked_host(rec.url):
                raise RuntimeError(f"Aggregator host in success list: {rec.url}")
            if rec.role == "ingest" and not is_official_host(rec.url):
                raise RuntimeError(f"Non-official ingest success: {rec.url}")
            if rec.role == "discovery" and not is_discovery_host(rec.url):
                raise RuntimeError(f"Non-discovery URL marked discovery: {rec.url}")


def default_raw_dir() -> Path:
    return RAW_DIR


def classify_document_type(url: str, anchor_text: str = "") -> str:
    blob = f"{url} {anchor_text}"
    for doc_type, pattern in DOC_TYPE_PATTERNS:
        if pattern.search(blob):
            return doc_type
    path = urlparse(url).path.lower()
    if path.endswith(".pdf"):
        return "unknown_pdf"
    return "unknown"


def _extension_for(url: str, content_type: Optional[str]) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(".pdf") or (content_type and "pdf" in content_type.lower()):
        return ".pdf"
    if content_type and "html" in content_type.lower():
        return ".html"
    if path.endswith((".htm", ".html")) or not path.endswith(".pdf"):
        return ".html"
    return ".bin"


def _safe_slug(text: str, max_len: int = 60) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", text).strip("-").lower()
    return (slug or "doc")[:max_len]


def fetch_bytes(
    url: str,
    session: Optional[requests.Session] = None,
    timeout: int = DEFAULT_TIMEOUT_SEC,
    max_retries: int = MAX_RETRIES,
) -> tuple[int, bytes, Optional[str], Optional[str]]:
    """Return (status, body, content_type, error). TLS verified. Retries with backoff."""
    if urlparse(url).scheme != "https":
        return 0, b"", None, "TLS/HTTPS required"

    sess = session or requests.Session()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    last_error: Optional[str] = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = sess.get(url, headers=headers, timeout=timeout, allow_redirects=True, verify=True)
            final_url = resp.url
            if urlparse(final_url).scheme != "https":
                return resp.status_code, b"", None, "Redirected to non-HTTPS URL"

            # Re-check host after redirects for ingest candidates later by caller.
            ctype = resp.headers.get("Content-Type")
            if resp.status_code == 429 or resp.status_code >= 500:
                last_error = f"HTTP {resp.status_code}"
                if attempt < max_retries:
                    time.sleep(BACKOFF_BASE_SEC ** attempt)
                    continue
                return resp.status_code, b"", ctype, last_error

            if resp.status_code == 403:
                return 403, b"", ctype, "HTTP 403 (bot block / forbidden)"

            if resp.status_code != 200:
                return resp.status_code, b"", ctype, f"HTTP {resp.status_code}"

            return 200, resp.content, ctype, None
        except requests.Timeout:
            last_error = f"timeout after {timeout}s"
        except requests.RequestException as exc:
            last_error = str(exc)

        if attempt < max_retries:
            time.sleep(BACKOFF_BASE_SEC ** attempt)

    return 0, b"", None, last_error or "fetch failed"


def extract_links(html: str, base_url: str) -> list[tuple[str, str]]:
    """Return (absolute_url, anchor_text) pairs from HTML."""
    soup = BeautifulSoup(html, "html.parser")
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for tag in soup.find_all("a", href=True):
        href = tag.get("href", "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        abs_url = urljoin(base_url, href)
        if abs_url in seen:
            continue
        seen.add(abs_url)
        text = tag.get_text(" ", strip=True)
        found.append((abs_url, text))
    return found


def discover_official_links(html: str, base_url: str) -> dict[str, str]:
    """Pick best official (AMC/AMFI/SEBI) URL per document slot from a Groww page."""
    best: dict[str, str] = {}
    for abs_url, text in extract_links(html, base_url):
        if is_blocked_host(abs_url):
            continue
        if not is_official_host(abs_url):
            continue
        if not is_url_allowed(abs_url, role="ingest"):
            continue
        doc_type = classify_document_type(abs_url, text)
        slot = _doc_type_to_slot(doc_type)
        if slot and slot not in best:
            best[slot] = abs_url
        elif doc_type in ("unknown_pdf", "unknown") and "factsheet" not in best:
            # Prefer first official PDF as factsheet candidate if unlabeled.
            if abs_url.lower().endswith(".pdf"):
                best.setdefault("factsheet", abs_url)
    return best


def _doc_type_to_slot(doc_type: str) -> Optional[str]:
    if doc_type in {
        "factsheet",
        "kim",
        "sid",
        "faq",
        "amfi_sebi",
        "statement_guide",
    }:
        return doc_type
    return None


def _write_artifact(
    raw_dir: Path,
    scheme_id: str,
    document_type: str,
    url: str,
    body: bytes,
    content_type: Optional[str],
) -> Path:
    scheme_dir = raw_dir / scheme_id
    scheme_dir.mkdir(parents=True, exist_ok=True)
    ext = _extension_for(url, content_type)
    name = f"{_safe_slug(document_type)}__{_safe_slug(Path(urlparse(url).path).name or 'index')}{ext}"
    path = scheme_dir / name
    # Avoid clobbering different URLs that slug the same.
    if path.exists():
        stem = path.stem
        path = scheme_dir / f"{stem}__{abs(hash(url)) % 10_000_000}{ext}"
    path.write_bytes(body)
    return path


def _save_record(
    records: list[FetchRecord],
    *,
    scheme: Scheme,
    url: str,
    role: str,
    document_type: str,
    status: Optional[int],
    body: bytes,
    content_type: Optional[str],
    error: Optional[str],
    raw_dir: Path,
    scrape_date: str,
) -> FetchRecord:
    local_path: Optional[str] = None
    nbytes = 0
    if error is None and status == 200:
        if role == "discovery" and document_type == "groww_page" and len(body) < MIN_HTML_CHARS:
            error = f"HTML too short ({len(body)} chars); likely JS shell — not ingested"
        else:
            path = _write_artifact(raw_dir, scheme.id, document_type, url, body, content_type)
            try:
                local_path = str(path.resolve().relative_to(REPO_ROOT))
            except ValueError:
                local_path = str(path)
            nbytes = len(body)

    rec = FetchRecord(
        scheme_id=scheme.id,
        scheme_name=scheme.name,
        url=url,
        role=role,
        document_type=document_type,
        http_status=status,
        local_path=local_path if error is None else None,
        scrape_date=scrape_date,
        content_type=content_type,
        error=error,
        bytes_written=nbytes if error is None else 0,
    )
    records.append(rec)
    return rec


def scrape_corpus(
    seed: Optional[CorpusSeed] = None,
    raw_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    scheme_ids: Optional[list[str]] = None,
) -> ScrapeResult:
    """Scrape Groww entry pages, discover official links, download allowlisted docs."""
    seed = seed or load_seed()
    raw_dir = raw_dir or default_raw_dir()
    raw_dir.mkdir(parents=True, exist_ok=True)
    sess = session or requests.Session()
    scrape_date = date.today().isoformat()
    result = ScrapeResult()

    schemes = seed.schemes
    if scheme_ids:
        wanted = set(scheme_ids)
        schemes = tuple(s for s in schemes if s.id in wanted)

    for scheme in schemes:
        discovered_slots: dict[str, Optional[str]] = {
            "factsheet": None,
            "kim": None,
            "sid": None,
            "faq": None,
            "amfi_sebi": None,
            "statement_guide": None,
        }
        # Start from any pre-filled seed official URLs.
        for slot, url in scheme.official_urls.filled().items():
            discovered_slots[slot] = url

        # 1) Fetch Groww discovery page
        status, body, ctype, err = fetch_bytes(scheme.groww_url, session=sess)
        groww_rec = _save_record(
            result.records,
            scheme=scheme,
            url=scheme.groww_url,
            role="discovery",
            document_type="groww_page",
            status=status,
            body=body,
            content_type=ctype,
            error=err,
            raw_dir=raw_dir,
            scrape_date=scrape_date,
        )

        if groww_rec.ok and body:
            try:
                html = body.decode("utf-8", errors="replace")
                found = discover_official_links(html, scheme.groww_url)
                for slot, url in found.items():
                    if not discovered_slots.get(slot):
                        discovered_slots[slot] = url
            except Exception as exc:  # noqa: BLE001 — log and continue scheme
                logger.warning("Link discovery failed for %s: %s", scheme.id, exc)

        # 2) Download official docs (ingest role)
        for slot, url in list(discovered_slots.items()):
            if not url:
                continue
            if not is_url_allowed(url, role="ingest"):
                result.records.append(
                    FetchRecord(
                        scheme_id=scheme.id,
                        scheme_name=scheme.name,
                        url=url,
                        role="ingest",
                        document_type=slot,
                        http_status=None,
                        local_path=None,
                        scrape_date=scrape_date,
                        error="URL failed allowlist (ingest)",
                    )
                )
                discovered_slots[slot] = None
                continue

            status, body, ctype, err = fetch_bytes(url, session=sess)
            # After redirect, ensure still official
            if err is None and status == 200 and not is_official_host(url):
                err = "Host not official after fetch"
            _save_record(
                result.records,
                scheme=scheme,
                url=url,
                role="ingest",
                document_type=slot,
                status=status,
                body=body,
                content_type=ctype,
                error=err,
                raw_dir=raw_dir,
                scrape_date=scrape_date,
            )

        result.discovered[scheme.id] = discovered_slots

    manifest_path = (
        FETCH_MANIFEST_PATH
        if raw_dir.resolve() == RAW_DIR.resolve()
        else raw_dir / "fetch_manifest.json"
    )
    write_manifest(result.records, manifest_path)
    if raw_dir.resolve() == RAW_DIR.resolve():
        write_discovered_urls(seed, result.discovered, DISCOVERED_URLS_PATH)
    result.validate_done_check(
        seed if not scheme_ids else CorpusSeed(amc=seed.amc, schemes=schemes)
    )
    return result


def write_manifest(records: list[FetchRecord], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(r) for r in records]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_discovered_urls(
    seed: CorpusSeed,
    discovered: dict[str, dict[str, Optional[str]]],
    path: Path,
) -> None:
    """Write filled official URL slots without mutating the frozen seed YAML."""
    path.parent.mkdir(parents=True, exist_ok=True)
    schemes_out: list[dict[str, Any]] = []
    for scheme in seed.schemes:
        slots = discovered.get(scheme.id, {})
        schemes_out.append(
            {
                "id": scheme.id,
                "name": scheme.name,
                "category": scheme.category,
                "groww_url": scheme.groww_url,
                "official_urls": {
                    k: slots.get(k) for k in (
                        "factsheet", "kim", "sid", "faq", "amfi_sebi", "statement_guide"
                    )
                },
            }
        )
    payload = {"amc": seed.amc, "schemes": schemes_out}
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    seed = load_seed(SEED_URLS_PATH)
    result = scrape_corpus(seed=seed)
    ok = result.successful()
    print(f"Fetch records: {len(result.records)} | successes: {len(ok)}")
    for scheme in seed.schemes:
        scheme_ok = [r for r in ok if r.scheme_id == scheme.id]
        scheme_fail = [r for r in result.records if r.scheme_id == scheme.id and r.error]
        print(
            f"  {scheme.id}: ok={len(scheme_ok)} fail={len(scheme_fail)} "
            f"discovered={ {k: v for k, v in result.discovered.get(scheme.id, {}).items() if v} }"
        )
    print(f"Manifest: {FETCH_MANIFEST_PATH}")
    print(f"Discovered URLs: {DISCOVERED_URLS_PATH}")


if __name__ == "__main__":
    main()
