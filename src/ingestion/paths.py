"""Shared paths for Phase 1 ingestion."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
SEED_DIR = DATA_DIR / "seed"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CHROMA_DIR = DATA_DIR / "chroma_db"
SEED_URLS_PATH = SEED_DIR / "urls.yaml"
DISCOVERED_URLS_PATH = SEED_DIR / "discovered_urls.yaml"
FETCH_MANIFEST_PATH = RAW_DIR / "fetch_manifest.json"
