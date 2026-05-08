"""
Smoke tests for the news intelligence platform.

Run from the project root:
    pytest tests/

These tests:
  - Verify schema creation
  - Verify validation/dedup logic in the fetcher
  - Verify heuristic AI enrichment
  - Verify all API endpoints with a fresh in-memory DB
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Set DB path to a temp file BEFORE any project imports
_tmp = tempfile.mkdtemp(prefix="news_intel_test_")
os.environ["DB_PATH"] = str(Path(_tmp) / "test.db")
# Make sure no real key is picked up so we test the heuristic path
os.environ.pop("GROQ_API_KEY", None)

import json
import pytest
from fastapi.testclient import TestClient

# Patch DB_PATH in already-imported modules if any
from backend import db as _db
from pathlib import Path as _P
_db.DB_PATH = _P(os.environ["DB_PATH"])

from backend.db import init_db, get_conn  # noqa: E402
from backend.main import app  # noqa: E402
from pipeline.enrich import _heuristic_enrich, _coerce_result, enrich_pending  # noqa: E402
from pipeline.fetch_news import _hash_url, _validate_article, store_articles  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    # Recreate the DB before each test
    p = Path(os.environ["DB_PATH"])
    if p.exists():
        p.unlink()
    init_db()
    yield


def _make_raw(title="Test Title", link="https://example.com/a", **extra):
    base = {"title": title, "link": link, "description": "desc", "content": "body content"}
    base.update(extra)
    return base


# ---------- Pipeline ---------------------------------------------------------

def test_url_hash_is_stable_and_canonical():
    h1 = _hash_url("https://Example.com/Article/")
    h2 = _hash_url("https://example.com/Article")
    # Trailing slash and case-insensitive host should not differ
    assert h1 == h2


def test_validation_rejects_missing_required_fields():
    assert _validate_article({"title": "", "link": "https://x"}) is None
    assert _validate_article({"title": "X", "link": ""}) is None
    norm = _validate_article(_make_raw())
    assert norm is not None
    assert norm["url_hash"]
    assert norm["title"] == "Test Title"


def test_dedup_via_unique_url_hash():
    a1 = _validate_article(_make_raw(title="A", link="https://example.com/x"))
    a2 = _validate_article(_make_raw(title="A again", link="https://example.com/x"))  # dup
    a3 = _validate_article(_make_raw(title="B", link="https://example.com/y"))
    seen, inserted = store_articles(iter([a1, a2, a3]))
    assert seen == 3
    assert inserted == 2  # dup skipped

    with get_conn() as conn:
        rows = conn.execute("SELECT title FROM articles ORDER BY id").fetchall()
    titles = [r["title"] for r in rows]
    assert "A" in titles and "B" in titles
    assert "A again" not in titles


# ---------- Heuristic enrichment --------------------------------------------

def test_heuristic_detects_negative_text():
    out = _heuristic_enrich("Earthquake kills dozens", "Many killed in disaster, deaths reported.")
    assert out["sentiment"] == "negative"
    assert out["sentiment_score"] < 0
    assert len(out["insights"]) >= 1


def test_heuristic_detects_positive_text():
    out = _heuristic_enrich("Stocks surge to record high", "Profits rise, growth strong, gains across the board.")
    assert out["sentiment"] == "positive"
    assert out["sentiment_score"] > 0


def test_coerce_handles_garbage():
    coerced = _coerce_result({"summary": None, "sentiment": "weird", "sentiment_score": "nan", "insights": "one"})
    assert coerced["sentiment"] == "neutral"
    assert coerced["sentiment_score"] == 0.0
    assert len(coerced["insights"]) >= 3  # padded


def test_enrich_pending_processes_all():
    a = _validate_article(_make_raw(title="Stocks surge to record high",
                                    content="Profits rise, growth strong, gains across the board."))
    b = _validate_article(_make_raw(title="Earthquake kills dozens",
                                    link="https://example.com/quake",
                                    content="Many killed in disaster, deaths reported."))
    store_articles(iter([a, b]))
    processed, errors = enrich_pending(limit=10)
    assert processed == 2
    assert errors == 0
    with get_conn() as conn:
        rows = conn.execute("SELECT sentiment, insights FROM articles").fetchall()
    sentiments = sorted(r["sentiment"] for r in rows)
    assert sentiments == ["negative", "positive"]
    for r in rows:
        ins = json.loads(r["insights"])
        assert isinstance(ins, list) and len(ins) >= 3


# ---------- API --------------------------------------------------------------

@pytest.fixture
def seeded_client():
    """Insert two enriched articles and return a TestClient."""
    a = _validate_article(_make_raw(title="Stocks surge to record high",
                                    content="Profits rise strong gains record."))
    b = _validate_article(_make_raw(title="Earthquake kills many",
                                    link="https://example.com/quake",
                                    content="Many killed in disaster, deaths."))
    store_articles(iter([a, b]))
    enrich_pending(limit=10)
    return TestClient(app)


def test_health(seeded_client):
    r = seeded_client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["articles_total"] == 2
    assert j["articles_processed"] == 2


def test_list_articles(seeded_client):
    r = seeded_client.get("/api/articles")
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 2
    assert len(j["items"]) == 2
    for item in j["items"]:
        assert "summary" in item
        assert "sentiment" in item
        assert isinstance(item["insights"], list)


def test_search_filter(seeded_client):
    r = seeded_client.get("/api/articles?q=earthquake")
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 1
    assert "Earthquake" in j["items"][0]["title"]


def test_sentiment_filter(seeded_client):
    r = seeded_client.get("/api/articles?sentiment=positive")
    j = r.json()
    assert all(i["sentiment"] == "positive" for i in j["items"])


def test_stats(seeded_client):
    r = seeded_client.get("/api/stats")
    j = r.json()
    assert j["total_processed"] == 2
    assert "by_sentiment" in j
    assert sum(j["by_sentiment"].values()) == 2


def test_404_on_missing_article(seeded_client):
    r = seeded_client.get("/api/articles/99999")
    assert r.status_code == 404


def test_invalid_sentiment_rejected(seeded_client):
    r = seeded_client.get("/api/articles?sentiment=happy")
    assert r.status_code == 422