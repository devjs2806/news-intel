"""
Database module — shared by the pipeline and the API backend.

Schema design notes
-------------------
We use SQLite for zero-config local demos. The schema is portable to Postgres
(only the AUTOINCREMENT keyword would need to change). All AI-derived fields
are stored alongside the source article so the API can serve a single row per
request without joins.

Key design choices:
- `url_hash` (sha256 of the canonical URL) is UNIQUE — this is our deduplication
  key. Hashing avoids storing very long URLs in an index.
- `insights` and `keywords` are stored as JSON-encoded TEXT. SQLite's JSON1
  extension lets us query into them if needed, and Postgres has native JSONB.
- `processed_at` is NULL until the AI enrichment step runs, which lets the
  pipeline run fetching and AI processing as separable stages.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

# Default location: project_root/data/news.db
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "news.db"
DB_PATH = Path(os.getenv("DB_PATH", DEFAULT_DB_PATH))


SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    url_hash        TEXT    NOT NULL UNIQUE,
    article_id      TEXT,                       -- NewsData's article_id, kept as a secondary identifier
    title           TEXT    NOT NULL,
    link            TEXT    NOT NULL,
    description     TEXT,
    content         TEXT,
    source_id       TEXT,
    source_name     TEXT,
    source_url      TEXT,
    creator         TEXT,                       -- comma-joined list
    pub_date        TEXT,                       -- ISO 8601
    image_url       TEXT,
    language        TEXT,
    country         TEXT,                       -- comma-joined list
    category        TEXT,                       -- comma-joined list
    keywords_raw    TEXT,                       -- comma-joined keywords from NewsData

    -- AI-derived fields
    summary         TEXT,
    sentiment       TEXT,                       -- 'positive' | 'negative' | 'neutral'
    sentiment_score REAL,                       -- -1.0 to 1.0
    insights        TEXT,                       -- JSON array of strings

    fetched_at      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_articles_pub_date     ON articles(pub_date DESC);
CREATE INDEX IF NOT EXISTS idx_articles_sentiment    ON articles(sentiment);
CREATE INDEX IF NOT EXISTS idx_articles_category     ON articles(category);
CREATE INDEX IF NOT EXISTS idx_articles_processed_at ON articles(processed_at);
"""


def init_db(db_path: Path = DB_PATH) -> None:
    """Create tables and indexes if they don't exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.commit()


@contextmanager
def get_conn(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a connection with row_factory set to dict-like."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a Row to a plain dict and decode JSON-stored fields."""
    d = dict(row)
    if d.get("insights"):
        try:
            d["insights"] = json.loads(d["insights"])
        except (json.JSONDecodeError, TypeError):
            d["insights"] = []
    else:
        d["insights"] = []
    return d