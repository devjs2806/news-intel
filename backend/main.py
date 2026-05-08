"""
FastAPI backend.

Endpoints:
    GET  /api/health                — liveness check + DB stats
    GET  /api/articles              — paginated list with search & filters
    GET  /api/articles/{id}         — single article detail
    GET  /api/stats                 — aggregate counts (sentiment, top sources, categories)

Search & filter
---------------
The list endpoint supports:
    q:         full-text-ish match against title + summary + description
    sentiment: positive | negative | neutral
    category:  matches against category list
    source:    source_name match
    limit/offset for pagination
    sort: 'date' (default) | 'sentiment_desc' | 'sentiment_asc'

For a SQLite demo, LIKE-based search is fine. For production this would move
to FTS5 or Postgres tsvector — the API contract stays the same.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.db import get_conn, init_db, row_to_dict

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("Database initialized.")
    yield


app = FastAPI(
    title="News Intelligence API",
    description="AI-enriched news articles backed by NewsData.io",
    version="1.0.0",
    lifespan=lifespan,
)

# Permissive CORS so the Vite dev server (5173) and the production build can both reach us.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM articles").fetchone()["c"]
        processed = conn.execute(
            "SELECT COUNT(*) AS c FROM articles WHERE processed_at IS NOT NULL"
        ).fetchone()["c"]
    return {"status": "ok", "articles_total": total, "articles_processed": processed}


@app.get("/api/articles")
def list_articles(
    q: Optional[str] = Query(None, description="Search query"),
    sentiment: Optional[str] = Query(None, pattern="^(positive|negative|neutral)$"),
    category: Optional[str] = None,
    source: Optional[str] = None,
    sort: str = Query("date", pattern="^(date|sentiment_desc|sentiment_asc)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    where_clauses = ["processed_at IS NOT NULL"]
    params: dict[str, Any] = {}

    if q:
        where_clauses.append("(title LIKE :q OR summary LIKE :q OR description LIKE :q)")
        params["q"] = f"%{q}%"
    if sentiment:
        where_clauses.append("sentiment = :sentiment")
        params["sentiment"] = sentiment
    if category:
        where_clauses.append("category LIKE :category")
        params["category"] = f"%{category}%"
    if source:
        where_clauses.append("source_name LIKE :source")
        params["source"] = f"%{source}%"

    where_sql = " AND ".join(where_clauses)

    order_sql = {
        "date": "pub_date DESC, id DESC",
        "sentiment_desc": "sentiment_score DESC, pub_date DESC",
        "sentiment_asc": "sentiment_score ASC, pub_date DESC",
    }[sort]

    sql = f"""
        SELECT id, title, link, description, source_name, source_url, pub_date,
               image_url, category, country, summary, sentiment, sentiment_score,
               insights, processed_at
        FROM articles
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT :limit OFFSET :offset
    """
    count_sql = f"SELECT COUNT(*) AS c FROM articles WHERE {where_sql}"

    with get_conn() as conn:
        total = conn.execute(count_sql, params).fetchone()["c"]
        params_paged = {**params, "limit": limit, "offset": offset}
        rows = conn.execute(sql, params_paged).fetchall()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [row_to_dict(r) for r in rows],
    }


@app.get("/api/articles/{article_id}")
def get_article(article_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM articles WHERE id = ?", (article_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Article not found")
    return row_to_dict(row)


@app.get("/api/stats")
def stats() -> dict[str, Any]:
    with get_conn() as conn:
        sentiment_rows = conn.execute("""
            SELECT sentiment, COUNT(*) AS count
            FROM articles
            WHERE processed_at IS NOT NULL
            GROUP BY sentiment
        """).fetchall()

        top_sources = conn.execute("""
            SELECT source_name, COUNT(*) AS count
            FROM articles
            WHERE processed_at IS NOT NULL AND source_name IS NOT NULL
            GROUP BY source_name
            ORDER BY count DESC
            LIMIT 8
        """).fetchall()

        categories = conn.execute("""
            SELECT category, COUNT(*) AS count
            FROM articles
            WHERE processed_at IS NOT NULL AND category IS NOT NULL AND category != ''
            GROUP BY category
            ORDER BY count DESC
            LIMIT 12
        """).fetchall()

        total = conn.execute(
            "SELECT COUNT(*) AS c FROM articles WHERE processed_at IS NOT NULL"
        ).fetchone()["c"]

    return {
        "total_processed": total,
        "by_sentiment": {r["sentiment"]: r["count"] for r in sentiment_rows},
        "top_sources": [dict(r) for r in top_sources],
        "top_categories": [dict(r) for r in categories],
    }


# ---------- Optional static frontend hosting ---------------------------------
# If the frontend has been built (frontend/dist exists), serve it from the same
# origin so the whole app runs as a single process. Mount LAST so /api routes win.
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
    logger.info("Serving built frontend from %s", FRONTEND_DIST)