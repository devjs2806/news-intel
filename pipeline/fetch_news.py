"""
NewsData.io fetcher.

Handles:
- Pagination via the `nextPage` token returned by the API.
- Retries with exponential backoff on transient errors (5xx, 429, network).
- Per-article validation (must have title and link) and field normalization.
- Deduplication via SHA-256 of the canonical URL — done at insert time using
  the UNIQUE constraint on url_hash so we don't have to scan the table.

The free NewsData.io tier returns 10 articles per page and limits how many
pages of historical results you can request, so we stop early if pagination
exhausts.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlencode

import requests

# Allow running this file as a script from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.db import get_conn, init_db  # noqa: E402

logger = logging.getLogger(__name__)

NEWSDATA_BASE_URL = "https://newsdata.io/api/1/latest"
DEFAULT_TIMEOUT = 20
MAX_RETRIES = 4
BACKOFF_BASE = 1.5  # seconds


# ---------- Helpers ----------------------------------------------------------

def _hash_url(url: str) -> str:
    """Stable dedup key. We lowercase and strip trailing slashes for stability."""
    canonical = url.strip().rstrip("/").lower()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _join_list(value: Any) -> str | None:
    """NewsData returns lists for fields like creator/country/category. Join to a string."""
    if value is None:
        return None
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if v)
    return str(value)


def _validate_article(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Return a normalized dict if the article has the minimum required fields, else None."""
    title = (raw.get("title") or "").strip()
    link = (raw.get("link") or "").strip()
    if not title or not link:
        return None

    return {
        "url_hash": _hash_url(link),
        "article_id": raw.get("article_id"),
        "title": title,
        "link": link,
        "description": (raw.get("description") or "").strip() or None,
        "content": (raw.get("content") or "").strip() or None,
        "source_id": raw.get("source_id"),
        "source_name": raw.get("source_name"),
        "source_url": raw.get("source_url"),
        "creator": _join_list(raw.get("creator")),
        "pub_date": raw.get("pubDate"),
        "image_url": raw.get("image_url"),
        "language": raw.get("language"),
        "country": _join_list(raw.get("country")),
        "category": _join_list(raw.get("category")),
        "keywords_raw": _join_list(raw.get("keywords")),
    }


# ---------- API client -------------------------------------------------------

class NewsDataClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("NEWSDATA_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "NEWSDATA_API_KEY is not set. Add it to your .env file."
            )
        self.session = requests.Session()

    def _request(self, params: dict[str, Any]) -> dict[str, Any]:
        """One GET with retry/backoff for transient failures."""
        params = {"apikey": self.api_key, **params}
        url = f"{NEWSDATA_BASE_URL}?{urlencode(params)}"

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = self.session.get(url, timeout=DEFAULT_TIMEOUT)
                # Retry on rate limit / server errors
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise requests.RequestException(f"HTTP {resp.status_code}")
                resp.raise_for_status()
                data = resp.json()
                if data.get("status") != "success":
                    raise requests.RequestException(
                        f"NewsData API error: {data.get('results') or data}"
                    )
                return data
            except (requests.RequestException, ValueError) as e:
                if attempt == MAX_RETRIES:
                    logger.error("Giving up after %d attempts: %s", attempt, e)
                    raise
                wait = BACKOFF_BASE ** attempt
                logger.warning("Attempt %d failed (%s). Retrying in %.1fs", attempt, e, wait)
                time.sleep(wait)
        raise RuntimeError("unreachable")

    def fetch(
        self,
        query: str | None = None,
        country: str | None = None,
        category: str | None = None,
        language: str = "en",
        max_pages: int = 5,
    ) -> Iterator[dict[str, Any]]:
        """Yield validated, normalized article dicts across paginated results."""
        params: dict[str, Any] = {"language": language}
        if query:
            params["q"] = query
        if country:
            params["country"] = country
        if category:
            params["category"] = category

        next_page: str | None = None
        for page_num in range(max_pages):
            if next_page:
                params["page"] = next_page

            logger.info("Fetching page %d (token=%s)", page_num + 1, next_page or "<initial>")
            data = self._request(params)

            for raw in data.get("results", []):
                norm = _validate_article(raw)
                if norm:
                    yield norm

            next_page = data.get("nextPage")
            if not next_page:
                logger.info("No more pages.")
                break


# ---------- Persistence ------------------------------------------------------

INSERT_SQL = """
INSERT OR IGNORE INTO articles (
    url_hash, article_id, title, link, description, content,
    source_id, source_name, source_url, creator, pub_date, image_url,
    language, country, category, keywords_raw
) VALUES (
    :url_hash, :article_id, :title, :link, :description, :content,
    :source_id, :source_name, :source_url, :creator, :pub_date, :image_url,
    :language, :country, :category, :keywords_raw
)
"""


def store_articles(articles: Iterator[dict[str, Any]]) -> tuple[int, int]:
    """Insert articles, ignoring duplicates. Returns (seen, inserted)."""
    seen = inserted = 0
    with get_conn() as conn:
        for art in articles:
            seen += 1
            cur = conn.execute(INSERT_SQL, art)
            if cur.rowcount > 0:
                inserted += 1
    return seen, inserted


# ---------- CLI entrypoint ---------------------------------------------------

def main() -> None:
    import argparse
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    parser = argparse.ArgumentParser(description="Fetch news from NewsData.io")
    parser.add_argument("--query", help="Search keyword (e.g. 'AI')")
    parser.add_argument("--country", help="Country code, e.g. 'us', 'in'")
    parser.add_argument("--category", help="e.g. business, technology, sports")
    parser.add_argument("--language", default="en")
    parser.add_argument("--max-pages", type=int, default=5)
    args = parser.parse_args()

    init_db()
    client = NewsDataClient()
    seen, inserted = store_articles(
        client.fetch(
            query=args.query,
            country=args.country,
            category=args.category,
            language=args.language,
            max_pages=args.max_pages,
        )
    )
    logger.info("Done. Seen=%d  Inserted=%d  Duplicates skipped=%d",
                seen, inserted, seen - inserted)


if __name__ == "__main__":
    main()