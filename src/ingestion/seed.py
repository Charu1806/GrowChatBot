"""Phase 1.1 — Corpus seed & URL allowlist.

Freeze the five HDFC schemes (Groww entry points) and reject non-official hosts
for ingest/cite. Groww is discovery-only; citations must be AMC / AMFI / SEBI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal, Mapping, Optional
from urllib.parse import urlparse

import yaml

EXPECTED_SCHEME_COUNT = 5

OFFICIAL_URL_SLOTS = (
    "factsheet",
    "kim",
    "sid",
    "faq",
    "amfi_sebi",
    "statement_guide",
)

# Hosts allowed for ingest + citation (official public sources).
OFFICIAL_HOST_SUFFIXES: tuple[str, ...] = (
    "hdfcfund.com",
    "amfiindia.com",
    "sebi.gov.in",
)

# Groww: scheme discovery / entry points only — not for sole citation.
DISCOVERY_HOST_SUFFIXES: tuple[str, ...] = (
    "groww.in",
)

# Explicit reject list (aggregators / blogs) — fail closed even if pattern slips.
BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (
    "moneycontrol.com",
    "valueresearchonline.com",
    "valueresearch.com",
    "economictimes.indiatimes.com",
    "livemint.com",
    "businesstoday.in",
    "forbes.com",
    "bankbazaar.com",
    "paisabazaar.com",
    "etmoney.com",
    "kuvera.in",
    "zerodha.com",
    "smallcase.com",
    "morningstar.in",
    "morningstar.com",
    "yahoo.com",
    "medium.com",
    "substack.com",
    "blogspot.com",
    "wordpress.com",
)

UrlRole = Literal["discovery", "ingest", "cite"]


class SeedError(ValueError):
    """Raised when the corpus seed is invalid or a URL fails allowlist checks."""


@dataclass(frozen=True)
class OfficialUrls:
    factsheet: Optional[str] = None
    kim: Optional[str] = None
    sid: Optional[str] = None
    faq: Optional[str] = None
    amfi_sebi: Optional[str] = None
    statement_guide: Optional[str] = None

    @classmethod
    def from_mapping(cls, data: Optional[Mapping[str, Any]]) -> OfficialUrls:
        data = data or {}
        return cls(**{slot: _optional_str(data.get(slot)) for slot in OFFICIAL_URL_SLOTS})

    def filled(self) -> dict[str, str]:
        return {
            slot: value
            for slot, value in (
                (s, getattr(self, s)) for s in OFFICIAL_URL_SLOTS
            )
            if value
        }


@dataclass(frozen=True)
class Scheme:
    id: str
    name: str
    category: str
    groww_url: str
    official_urls: OfficialUrls = field(default_factory=OfficialUrls)


@dataclass(frozen=True)
class CorpusSeed:
    amc: str
    schemes: tuple[Scheme, ...]

    def scheme_ids(self) -> list[str]:
        return [s.id for s in self.schemes]

    def groww_urls(self) -> list[str]:
        return [s.groww_url for s in self.schemes]


def default_seed_path() -> Path:
    """Repo-root-relative default: data/seed/urls.yaml."""
    return Path(__file__).resolve().parents[2] / "data" / "seed" / "urls.yaml"


def normalize_host(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        raise SeedError(f"Unsupported URL scheme (HTTPS required for fetch): {url!r}")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        # Allow bare host-like strings in tests; prefer full URLs in seed.
        if "://" not in url and "/" not in url.strip():
            host = url.strip().lower().rstrip(".")
        else:
            raise SeedError(f"URL has no host: {url!r}")
    if host.startswith("www."):
        host = host[4:]
    return host


def _host_matches(host: str, suffixes: Iterable[str]) -> bool:
    return any(host == suffix or host.endswith("." + suffix) for suffix in suffixes)


def is_blocked_host(url: str) -> bool:
    host = normalize_host(url)
    return _host_matches(host, BLOCKED_HOST_SUFFIXES)


def is_discovery_host(url: str) -> bool:
    return _host_matches(normalize_host(url), DISCOVERY_HOST_SUFFIXES)


def is_official_host(url: str) -> bool:
    return _host_matches(normalize_host(url), OFFICIAL_HOST_SUFFIXES)


def is_url_allowed(url: str, role: UrlRole = "ingest") -> bool:
    """Return True if URL may be used for the given role.

    - discovery: Groww entry points only
    - ingest / cite: AMC, AMFI, SEBI only (fail closed for everything else)
    """
    if is_blocked_host(url):
        return False
    if role == "discovery":
        return is_discovery_host(url)
    if role in ("ingest", "cite"):
        return is_official_host(url)
    raise SeedError(f"Unknown URL role: {role!r}")


def assert_url_allowed(url: str, role: UrlRole = "ingest") -> None:
    """Fail closed: raise SeedError if the URL is not allowed for the role."""
    if not is_url_allowed(url, role=role):
        host = normalize_host(url)
        raise SeedError(
            f"URL host {host!r} is not allowed for role={role!r}. "
            f"Ingest/cite hosts: {', '.join(OFFICIAL_HOST_SUFFIXES)}. "
            f"Discovery hosts: {', '.join(DISCOVERY_HOST_SUFFIXES)}."
        )


def load_seed(path: Optional[Path | str] = None) -> CorpusSeed:
    """Load and validate the corpus seed. Done check: exactly 5 schemes."""
    seed_path = Path(path) if path is not None else default_seed_path()
    if not seed_path.is_file():
        raise SeedError(f"Seed file not found: {seed_path}")

    with seed_path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    if not isinstance(raw, dict):
        raise SeedError("Seed file must be a mapping at the top level")

    amc = _required_str(raw, "amc")
    schemes_raw = raw.get("schemes")
    if not isinstance(schemes_raw, list):
        raise SeedError("Seed file must contain a 'schemes' list")

    schemes = tuple(_parse_scheme(item, index=i) for i, item in enumerate(schemes_raw))
    seed = CorpusSeed(amc=amc, schemes=schemes)
    validate_seed(seed)
    return seed


def validate_seed(seed: CorpusSeed) -> None:
    if len(seed.schemes) != EXPECTED_SCHEME_COUNT:
        raise SeedError(
            f"Expected exactly {EXPECTED_SCHEME_COUNT} schemes, got {len(seed.schemes)}"
        )

    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for scheme in seed.schemes:
        if scheme.id in seen_ids:
            raise SeedError(f"Duplicate scheme id: {scheme.id!r}")
        seen_ids.add(scheme.id)

        assert_url_allowed(scheme.groww_url, role="discovery")
        if scheme.groww_url in seen_urls:
            raise SeedError(f"Duplicate Groww URL: {scheme.groww_url!r}")
        seen_urls.add(scheme.groww_url)

        for slot, url in scheme.official_urls.filled().items():
            assert_url_allowed(url, role="ingest")


def _parse_scheme(item: Any, index: int) -> Scheme:
    if not isinstance(item, dict):
        raise SeedError(f"schemes[{index}] must be a mapping")
    scheme_id = _required_str(item, "id")
    name = _required_str(item, "name")
    category = _required_str(item, "category")
    groww_url = _required_str(item, "groww_url")
    official = OfficialUrls.from_mapping(item.get("official_urls"))
    return Scheme(
        id=scheme_id,
        name=name,
        category=category,
        groww_url=groww_url,
        official_urls=official,
    )


def _required_str(data: Mapping[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SeedError(f"Missing or invalid string field: {key!r}")
    return value.strip()


def _optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def main() -> None:
    seed = load_seed()
    print(f"AMC: {seed.amc}")
    print(f"Schemes: {len(seed.schemes)}")
    for scheme in seed.schemes:
        filled = scheme.official_urls.filled()
        print(
            f"  - {scheme.id}: {scheme.name} [{scheme.category}] "
            f"official_slots_filled={len(filled)}"
        )
        print(f"    groww: {scheme.groww_url}")
    print("Seed OK (exactly 5 schemes; Groww discovery URLs valid).")


if __name__ == "__main__":
    main()
