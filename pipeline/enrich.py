"""
AI enrichment pipeline.

For each unprocessed article, we generate:
  1. A 1-2 sentence summary
  2. A sentiment classification (positive / negative / neutral) with a confidence-style score
  3. 3-5 key insights (bullet-style facts/takeaways)

We use Groq's API (https://console.groq.com) with Llama 3.1 8B by default — it's
free-tier friendly and very fast. The client speaks the OpenAI-compatible API,
so swapping to OpenAI/Anthropic/Together is a one-line change.

Single-call design
------------------
We ask the model for all three outputs in one JSON response. This is ~3x cheaper
and faster than three separate calls, and the model is reliable enough at this
task that schema violations are rare. We validate and gracefully fall back if
JSON parsing fails.

Heuristic fallback
------------------
If GROQ_API_KEY is missing OR the LLM call fails repeatedly, we fall back to a
keyword-based heuristic so the demo still works end-to-end without any API key.
The fallback flags itself in logs so you can tell it apart.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.db import get_conn, init_db  # noqa: E402

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")

PROMPT_TEMPLATE = """You are a news analyst. Read the article below and respond with ONLY a JSON object — no prose, no markdown fences.

The JSON must have exactly these keys:
- "summary": a 1-2 sentence neutral summary (string)
- "sentiment": one of "positive", "negative", "neutral" (string)
- "sentiment_score": a number from -1.0 (very negative) to 1.0 (very positive)
- "insights": an array of 3 to 5 short strings, each a distinct key takeaway

Article title: {title}

Article content:
{content}

Respond with the JSON object now."""


# ---------- LLM call ---------------------------------------------------------

def _call_groq(title: str, content: str, api_key: str, model: str) -> dict[str, Any]:
    """Single LLM call. Raises on failure."""
    # Truncate content — Llama 3.1 8B handles plenty, but news articles can be huge
    # and we don't want to burn tokens on long tails.
    content = (content or "")[:6000]
    prompt = PROMPT_TEMPLATE.format(title=title, content=content or "(no body content available)")

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "max_tokens": 600,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_BASE_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    body = resp.json()
    text = body["choices"][0]["message"]["content"]
    return json.loads(text)


# ---------- Heuristic fallback ----------------------------------------------

POSITIVE_WORDS = {
    "gain", "gains", "growth", "rise", "rises", "surge", "boost", "win", "wins",
    "success", "record", "high", "profit", "profits", "breakthrough", "agree",
    "deal", "rally", "soar", "exceed", "strong", "improve", "improved",
}
NEGATIVE_WORDS = {
    "loss", "losses", "fall", "falls", "drop", "drops", "decline", "crash",
    "crisis", "fail", "fails", "failure", "low", "deficit", "concern", "concerns",
    "warn", "warns", "warning", "fear", "fears", "risk", "risks", "violence",
    "attack", "attacks", "killed", "dies", "death", "deaths", "war", "conflict",
    "scandal", "fraud", "weak",
}


def _heuristic_enrich(title: str, content: str) -> dict[str, Any]:
    text = f"{title} {content or ''}".lower()
    pos = sum(1 for w in POSITIVE_WORDS if w in text)
    neg = sum(1 for w in NEGATIVE_WORDS if w in text)

    if pos > neg + 1:
        sentiment = "positive"
        score = min(1.0, (pos - neg) / 10)
    elif neg > pos + 1:
        sentiment = "negative"
        score = max(-1.0, -(neg - pos) / 10)
    else:
        sentiment = "neutral"
        score = 0.0

    # Build a summary from the first sentences of content (or fall back to title).
    body = content or title
    sentences = re.split(r"(?<=[.!?])\s+", body.strip())
    summary = " ".join(sentences[:2])[:300] or title

    # Build 3 insights from the longest distinct sentences.
    long_sentences = sorted(
        {s.strip() for s in sentences if 30 < len(s) < 220},
        key=len,
        reverse=True,
    )
    insights = long_sentences[:3] or [title]

    return {
        "summary": summary,
        "sentiment": sentiment,
        "sentiment_score": round(score, 2),
        "insights": insights,
    }


# ---------- Validation -------------------------------------------------------

def _coerce_result(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerce arbitrary LLM output into our schema, defensively."""
    summary = str(raw.get("summary", "")).strip()[:1000] or "Summary unavailable."

    sent = str(raw.get("sentiment", "neutral")).strip().lower()
    if sent not in {"positive", "negative", "neutral"}:
        sent = "neutral"

    try:
        score = float(raw.get("sentiment_score", 0.0))
        # Reject NaN/inf which silently pass float() and break min/max comparisons
        if score != score or score in (float("inf"), float("-inf")):
            raise ValueError("non-finite")
        score = max(-1.0, min(1.0, score))
    except (TypeError, ValueError):
        score = 0.0

    insights_raw = raw.get("insights", [])
    if not isinstance(insights_raw, list):
        insights_raw = [str(insights_raw)]
    insights = [str(i).strip() for i in insights_raw if str(i).strip()][:5]
    if len(insights) < 3:
        insights += ["No additional insight extracted."] * (3 - len(insights))

    return {
        "summary": summary,
        "sentiment": sent,
        "sentiment_score": round(score, 2),
        "insights": insights,
    }


# ---------- Orchestration ----------------------------------------------------

UPDATE_SQL = """
UPDATE articles
SET summary = :summary,
    sentiment = :sentiment,
    sentiment_score = :sentiment_score,
    insights = :insights,
    processed_at = :processed_at
WHERE id = :id
"""


def enrich_pending(limit: int = 50, retry_failed: bool = False) -> tuple[int, int]:
    """
    Process up to `limit` articles that don't yet have AI fields.
    Returns (processed, errors).
    """
    api_key = os.getenv("GROQ_API_KEY")
    use_llm = bool(api_key)
    if not use_llm:
        logger.warning("GROQ_API_KEY not set — using heuristic fallback for all articles.")

    processed = errors = 0
    where = "WHERE processed_at IS NULL" if not retry_failed else ""
    select_sql = f"""
        SELECT id, title, description, content
        FROM articles
        {where}
        ORDER BY id ASC
        LIMIT ?
    """

    with get_conn() as conn:
        rows = conn.execute(select_sql, (limit,)).fetchall()

    logger.info("Enriching %d articles (mode=%s)", len(rows), "llm" if use_llm else "heuristic")

    for row in rows:
        article_id = row["id"]
        title = row["title"] or ""
        # Prefer full content, fall back to description
        body = row["content"] or row["description"] or ""

        result: dict[str, Any] | None = None
        if use_llm:
            try:
                result = _call_groq(title, body, api_key, DEFAULT_MODEL)
            except Exception as e:
                logger.warning("LLM call failed for id=%s (%s) — falling back to heuristic", article_id, e)

        if result is None:
            result = _heuristic_enrich(title, body)

        try:
            coerced = _coerce_result(result)
        except Exception as e:
            logger.error("Could not coerce result for id=%s: %s", article_id, e)
            errors += 1
            continue

        with get_conn() as conn:
            conn.execute(UPDATE_SQL, {
                "id": article_id,
                "summary": coerced["summary"],
                "sentiment": coerced["sentiment"],
                "sentiment_score": coerced["sentiment_score"],
                "insights": json.dumps(coerced["insights"]),
                "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            })
        processed += 1

        # Be polite to the LLM API on free tier.
        if use_llm:
            time.sleep(0.3)

    return processed, errors


def main() -> None:
    import argparse
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = argparse.ArgumentParser(description="Run AI enrichment on stored articles")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--retry-failed", action="store_true",
                        help="Re-process articles even if processed_at is set")
    args = parser.parse_args()

    init_db()
    processed, errors = enrich_pending(limit=args.limit, retry_failed=args.retry_failed)
    logger.info("Done. Processed=%d  Errors=%d", processed, errors)


if __name__ == "__main__":
    main()