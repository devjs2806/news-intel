"""
Convenience runner: fetch + enrich in one command.

Usage:
    python -m pipeline.run_pipeline --query "AI" --max-pages 3
"""

from __future__ import annotations

import argparse
import logging

from dotenv import load_dotenv

from backend.db import init_db
from pipeline.enrich import enrich_pending
from pipeline.fetch_news import NewsDataClient, store_articles


def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    log = logging.getLogger("pipeline")

    parser = argparse.ArgumentParser()
    parser.add_argument("--query", default=None)
    parser.add_argument("--country", default=None)
    parser.add_argument("--category", default=None)
    parser.add_argument("--language", default="en")
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--enrich-limit", type=int, default=50)
    parser.add_argument("--skip-fetch", action="store_true")
    parser.add_argument("--skip-enrich", action="store_true")
    args = parser.parse_args()

    init_db()

    if not args.skip_fetch:
        log.info("=== Stage 1: fetch ===")
        client = NewsDataClient()
        seen, inserted = store_articles(client.fetch(
            query=args.query,
            country=args.country,
            category=args.category,
            language=args.language,
            max_pages=args.max_pages,
        ))
        log.info("Fetch complete: seen=%d inserted=%d", seen, inserted)

    if not args.skip_enrich:
        log.info("=== Stage 2: enrich ===")
        processed, errors = enrich_pending(limit=args.enrich_limit)
        log.info("Enrich complete: processed=%d errors=%d", processed, errors)


if __name__ == "__main__":
    main()