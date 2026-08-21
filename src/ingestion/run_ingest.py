"""Phase 1.7 — End-to-end ingest orchestration CLI.

Wires subphases 1.1 → 1.6 into a single offline command:

    python -m src.ingestion.run_ingest               # full pipeline (scrape + process)
    python -m src.ingestion.run_ingest --from-raw    # skip scrape; reprocess existing raw/
    python -m src.ingestion.run_ingest --scheme hdfc-midcap  # filter scrape to one scheme

Exit codes:
    0 — all phases completed; ChromaDB collection non-empty
    1 — ChromaDB collection empty after a nominally-successful run (fail-closed),
        or a phase produced zero output (clean/chunk)
    2 — unhandled exception from a phase
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

log = logging.getLogger(__name__)


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
        force=True,
    )


def _banner(label: str) -> None:
    log.info("=" * 60)
    log.info("PHASE %s", label)
    log.info("=" * 60)


def run_pipeline(from_raw: bool, schemes: list[str] | None, verbose: bool) -> int:
    """Run the full ingestion pipeline. Returns exit code."""
    _configure_logging(verbose)
    t0 = time.monotonic()
    summary: dict[str, object] = {}

    # ------------------------------------------------------------------
    # Phase 1.2 — Scrape (skipped with --from-raw)
    # ------------------------------------------------------------------
    if from_raw:
        log.info("--from-raw: skipping Phase 1.2 (scrape); using existing data/raw/")
        summary["1.2_scrape"] = "skipped"
    else:
        _banner("1.2  Scrape HTML + download PDFs")
        try:
            from src.ingestion.scraper import scrape_corpus
            from src.ingestion.seed import load_seed

            seed = load_seed()
            result = scrape_corpus(seed=seed, scheme_ids=schemes)
            ok = len(result.successful())
            total = len(result.records)
            failed = total - ok
            summary["1.2_scrape"] = {"ok": ok, "total": total, "failed": failed}
            log.info("Phase 1.2 done — %d/%d fetches succeeded", ok, total)
            if failed:
                log.warning(
                    "Phase 1.2: %d fetch(es) failed — check fetch_manifest.json", failed
                )
            if ok == 0:
                log.error("Phase 1.2: zero successful fetches — aborting")
                return 1
        except Exception:
            log.exception("Phase 1.2: unhandled error during scrape")
            return 2

    # ------------------------------------------------------------------
    # Phase 1.3 — Clean text + metadata
    # ------------------------------------------------------------------
    _banner("1.3  Clean text + metadata")
    try:
        from src.ingestion.cleaner import clean_corpus

        clean_stats = clean_corpus()
        summary["1.3_clean"] = clean_stats
        log.info(
            "Phase 1.3 done — processed=%d  skipped=%d  failed=%d",
            clean_stats.get("processed", 0),
            clean_stats.get("skipped", 0),
            clean_stats.get("failed", 0),
        )
        if clean_stats.get("failed", 0):
            log.warning(
                "Phase 1.3: %d doc(s) failed cleaning — those docs will be absent from chunks",
                clean_stats["failed"],
            )
        if clean_stats.get("processed", 0) == 0:
            log.error("Phase 1.3: zero documents cleaned — aborting")
            return 1
    except Exception:
        log.exception("Phase 1.3: unhandled error during cleaning")
        return 2

    # ------------------------------------------------------------------
    # Phase 1.4 — Section-aware chunking
    # ------------------------------------------------------------------
    _banner("1.4  Section-aware chunking")
    try:
        from src.ingestion.chunker import chunk_corpus

        chunk_stats = chunk_corpus()
        summary["1.4_chunk"] = chunk_stats
        log.info(
            "Phase 1.4 done — documents=%d  chunks=%d  skipped=%d",
            chunk_stats.get("documents", 0),
            chunk_stats.get("chunks", 0),
            chunk_stats.get("skipped", 0),
        )
        if chunk_stats.get("chunks", 0) == 0:
            log.error("Phase 1.4: zero chunks produced — aborting")
            return 1
    except Exception:
        log.exception("Phase 1.4: unhandled error during chunking")
        return 2

    # ------------------------------------------------------------------
    # Phase 1.5 + 1.6 — Embed (MiniLM) + persist to ChromaDB
    # ------------------------------------------------------------------
    _banner("1.5 + 1.6  Embed (MiniLM) + persist to ChromaDB")
    try:
        from src.ingestion.embedder import embed_and_store

        embed_stats = embed_and_store()
        summary["1.5_1.6_embed"] = embed_stats
        log.info(
            "Phase 1.5+1.6 done — embedded=%d  in_db=%d",
            embed_stats.get("embedded", 0),
            embed_stats.get("in_db", 0),
        )
    except Exception:
        log.exception("Phase 1.5+1.6: unhandled error during embedding/storage")
        return 2

    # ------------------------------------------------------------------
    # Fail-closed: ChromaDB collection must be non-empty
    # ------------------------------------------------------------------
    in_db = embed_stats.get("in_db", 0)
    if in_db == 0:
        log.error(
            "FAIL-CLOSED: ChromaDB collection is empty after a nominally-successful run. "
            "Check embedder logs for details."
        )
        return 1

    elapsed = time.monotonic() - t0
    log.info("=" * 60)
    log.info("INGEST COMPLETE in %.1fs", elapsed)
    log.info("  Scrape : %s", summary.get("1.2_scrape"))
    log.info("  Clean  : %s", summary["1.3_clean"])
    log.info("  Chunk  : %s", summary["1.4_chunk"])
    log.info("  Embed  : %s", summary["1.5_1.6_embed"])
    log.info("  Vectors in ChromaDB: %d", in_db)
    log.info("=" * 60)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="GrowChatBot — Phase 1 end-to-end ingest pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  Full run (scrape → clean → chunk → embed):
    python -m src.ingestion.run_ingest

  Skip scrape; reprocess existing data/raw/:
    python -m src.ingestion.run_ingest --from-raw

  Filter scrape to one scheme:
    python -m src.ingestion.run_ingest --scheme hdfc-midcap

  Debug output:
    python -m src.ingestion.run_ingest --from-raw --verbose
""",
    )
    parser.add_argument(
        "--from-raw",
        action="store_true",
        help="Skip Phase 1.2 (scrape); reprocess existing data/raw/ files",
    )
    parser.add_argument(
        "--scheme",
        action="append",
        dest="schemes",
        metavar="SCHEME_ID",
        help="Limit scrape to this scheme ID (repeatable; Phase 1.2 only)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG-level logging",
    )
    args = parser.parse_args()

    sys.exit(
        run_pipeline(
            from_raw=args.from_raw,
            schemes=args.schemes,
            verbose=args.verbose,
        )
    )


if __name__ == "__main__":
    main()
