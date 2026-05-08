"""
Seed the database with sample articles in NewsData.io's response format.

Useful for:
  - Local development without a NewsData.io API key
  - CI / smoke tests
  - Demo recordings

Run: python -m pipeline.seed_sample
"""

from __future__ import annotations

import logging

from backend.db import init_db
from pipeline.enrich import enrich_pending
from pipeline.fetch_news import _validate_article, store_articles


SAMPLE_ARTICLES = [
    {
        "article_id": "sample-001",
        "title": "Global AI Investment Hits Record $200 Billion in 2025",
        "link": "https://example.com/news/ai-investment-record",
        "description": "Venture capital investment in artificial intelligence companies surged to an all-time high, with infrastructure and enterprise applications leading the way.",
        "content": "Global venture capital investment in artificial intelligence companies reached a record $200 billion in 2025, according to a new industry report. The figure represents a 60% increase over the previous year, driven primarily by massive funding rounds for AI infrastructure providers and enterprise software companies. Major beneficiaries include data center operators, GPU specialists, and foundation model labs. Analysts say the surge reflects strong corporate demand for AI tools, although some warn that valuations have outpaced fundamentals in certain segments. Investors are now scrutinizing revenue growth more carefully, particularly for consumer-facing AI products. The report also highlighted a sharp increase in cross-border deals, with US firms accounting for 60% of investments and European startups securing record amounts of late-stage funding.",
        "pubDate": "2025-05-07 14:00:00",
        "image_url": "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=800",
        "source_id": "tech_review",
        "source_name": "Tech Review",
        "source_url": "https://example.com",
        "creator": ["Jane Smith"],
        "country": ["united states"],
        "category": ["technology", "business"],
        "language": "english",
        "keywords": ["AI", "venture capital", "investment"],
    },
    {
        "article_id": "sample-002",
        "title": "Major Earthquake Strikes Pacific Region, Tsunami Warnings Issued",
        "link": "https://example.com/news/pacific-earthquake",
        "description": "A magnitude 7.4 earthquake hit the Pacific region early today, prompting widespread evacuations and tsunami warnings across multiple countries.",
        "content": "A powerful magnitude 7.4 earthquake struck the Pacific region in the early hours of Friday morning, causing significant damage and prompting tsunami warnings across multiple coastal nations. Initial reports indicate that buildings have collapsed in several towns near the epicenter, with rescue teams already deployed. Authorities have ordered evacuations of low-lying coastal areas as a precaution. There are confirmed reports of injuries, but the full extent of casualties remains unclear. Power outages and communication disruptions are hampering rescue efforts in remote regions. The geological agency warns that aftershocks of significant magnitude are likely in the coming hours and days. International aid organizations are mobilizing resources to assist with disaster response, and several countries have offered assistance.",
        "pubDate": "2025-05-08 02:30:00",
        "image_url": "https://images.unsplash.com/photo-1583244532610-2a234b32b88f?w=800",
        "source_id": "world_news",
        "source_name": "World News Daily",
        "source_url": "https://example.com",
        "creator": ["Reuters Staff"],
        "country": ["japan", "philippines"],
        "category": ["world"],
        "language": "english",
        "keywords": ["earthquake", "tsunami", "disaster"],
    },
    {
        "article_id": "sample-003",
        "title": "Federal Reserve Holds Rates Steady, Signals Patience on Inflation",
        "link": "https://example.com/news/fed-rate-decision",
        "description": "The Federal Reserve kept its benchmark interest rate unchanged for the third straight meeting, citing the need for more data on inflation trends.",
        "content": "The Federal Reserve voted to leave its benchmark interest rate unchanged at the conclusion of its policy meeting on Wednesday, marking the third consecutive meeting without a change. Chair Jerome Powell, in his post-meeting press conference, emphasized that the committee wants to see sustained progress on inflation before considering rate cuts. Markets had largely anticipated the decision, and reaction was muted across major indexes. Powell noted that economic growth has remained resilient, while the labor market has come into better balance. He acknowledged that the path to 2% inflation has been bumpy but stressed the Fed's commitment to that target. Analysts now expect the first rate cut to come in the second half of the year, though the exact timing depends on incoming data. Bond yields edged slightly lower following the announcement.",
        "pubDate": "2025-05-06 19:00:00",
        "image_url": "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=800",
        "source_id": "biz_wire",
        "source_name": "Business Wire",
        "source_url": "https://example.com",
        "creator": ["Mark Johnson"],
        "country": ["united states"],
        "category": ["business", "economy"],
        "language": "english",
        "keywords": ["Federal Reserve", "interest rates", "inflation"],
    },
    {
        "article_id": "sample-004",
        "title": "Breakthrough Cancer Treatment Shows Promise in Phase 3 Trial",
        "link": "https://example.com/news/cancer-treatment-trial",
        "description": "A new immunotherapy treatment significantly improved survival rates for patients with advanced lung cancer, according to trial results presented today.",
        "content": "A novel immunotherapy treatment for advanced non-small cell lung cancer has shown remarkable results in a Phase 3 clinical trial, researchers announced at an oncology conference today. Patients receiving the new treatment showed a 40% improvement in two-year survival rates compared to those on standard chemotherapy. The treatment combines two existing immunotherapy approaches with a new targeted molecule that helps the immune system better recognize cancer cells. Side effects were generally manageable and consistent with existing immunotherapy regimens. Lead researcher Dr. Emily Chen called the results a significant advance for a disease that has long been difficult to treat. The pharmaceutical company plans to seek regulatory approval later this year, with potential market availability by mid-2026 if approved. Patient advocacy groups have welcomed the news.",
        "pubDate": "2025-05-07 16:45:00",
        "image_url": "https://images.unsplash.com/photo-1576091160550-2173dba999ef?w=800",
        "source_id": "health_today",
        "source_name": "Health Today",
        "source_url": "https://example.com",
        "creator": ["Sarah Patel"],
        "country": ["united states", "united kingdom"],
        "category": ["health", "science"],
        "language": "english",
        "keywords": ["cancer", "immunotherapy", "clinical trial"],
    },
    {
        "article_id": "sample-005",
        "title": "Tech Giant Announces 5,000 Layoffs Amid Restructuring",
        "link": "https://example.com/news/tech-layoffs",
        "description": "A major technology company announced plans to cut 5,000 jobs as part of a broader restructuring effort to focus on AI initiatives.",
        "content": "A leading technology company announced today that it will eliminate 5,000 positions globally, representing about 6% of its workforce, as part of a strategic restructuring. The CEO said the cuts are necessary to redirect resources toward artificial intelligence products and infrastructure. Affected employees will receive severance packages and outplacement support. The announcement comes as several tech giants have pursued similar moves, citing the need to refocus on AI amid a challenging macroeconomic environment. The company's stock rose 3% on the news, reflecting investor approval of the cost-cutting measures. Labor advocates criticized the decision, noting the company remains highly profitable. Most affected roles are in middle management, sales, and legacy product divisions. The restructuring is expected to be completed by the end of the third quarter.",
        "pubDate": "2025-05-05 09:15:00",
        "image_url": "https://images.unsplash.com/photo-1454165804606-c3d57bc86b40?w=800",
        "source_id": "tech_review",
        "source_name": "Tech Review",
        "source_url": "https://example.com",
        "creator": ["David Kim"],
        "country": ["united states"],
        "category": ["technology", "business"],
        "language": "english",
        "keywords": ["layoffs", "tech industry", "restructuring"],
    },
    {
        "article_id": "sample-006",
        "title": "Renewable Energy Surpasses Coal in Global Electricity Generation",
        "link": "https://example.com/news/renewables-surpass-coal",
        "description": "For the first time in history, renewable energy sources generated more electricity globally than coal, marking a major milestone in the energy transition.",
        "content": "Renewable energy sources, including solar, wind, and hydroelectric power, generated more electricity globally than coal for the first time on record, according to a new report from the International Energy Agency. The milestone reflects years of rapid growth in solar and wind capacity, particularly in China, the European Union, and the United States. Solar alone accounted for nearly half of all new electricity generation added last year. Coal use declined modestly as plants in advanced economies continued to retire, although demand remained strong in parts of Asia. The IEA called the shift a turning point but cautioned that the pace of change must accelerate further to meet climate targets. Energy storage and grid modernization remain key challenges. Investment in clean energy infrastructure reached a record high last year.",
        "pubDate": "2025-05-04 11:00:00",
        "image_url": "https://images.unsplash.com/photo-1466611653911-95081537e5b7?w=800",
        "source_id": "world_news",
        "source_name": "World News Daily",
        "source_url": "https://example.com",
        "creator": ["Anna Lopez"],
        "country": ["global"],
        "category": ["environment", "energy"],
        "language": "english",
        "keywords": ["renewable energy", "climate", "solar"],
    },
    {
        "article_id": "sample-007",
        "title": "Champions League Final Set After Dramatic Semifinal Victories",
        "link": "https://example.com/news/champions-league-final",
        "description": "Two of European football's biggest clubs will meet in the Champions League final after stunning comebacks in their semifinal matches.",
        "content": "The stage is set for what promises to be a thrilling Champions League final after both semifinal ties produced dramatic late comebacks. The first match saw a stoppage-time goal seal a 3-2 aggregate victory, while the second was decided on penalties after a 4-4 draw across two legs. Fans celebrated wildly in both cities as their teams secured their place in the final. The final, scheduled for the end of the month, will be played at a neutral venue with capacity for 80,000 spectators. Both managers praised their players' resilience but warned that the hardest test is still to come. Ticket demand has been described as unprecedented, with secondary market prices reaching new highs. The match is expected to draw a global television audience exceeding 400 million.",
        "pubDate": "2025-05-08 22:00:00",
        "image_url": "https://images.unsplash.com/photo-1522778119026-d647f0596c20?w=800",
        "source_id": "sports_net",
        "source_name": "Sports Network",
        "source_url": "https://example.com",
        "creator": ["Carlos Romero"],
        "country": ["spain", "united kingdom"],
        "category": ["sports"],
        "language": "english",
        "keywords": ["football", "Champions League", "soccer"],
    },
    {
        "article_id": "sample-008",
        "title": "New Privacy Law Takes Effect, Major Changes for Online Platforms",
        "link": "https://example.com/news/privacy-law",
        "description": "Sweeping privacy regulations went into effect today, requiring online platforms to make significant changes to data collection and user consent processes.",
        "content": "A comprehensive new privacy law takes effect today, marking the most significant overhaul of digital privacy regulations in years. The law requires online platforms to obtain explicit consent before collecting personal data and grants users new rights to access, correct, and delete their information. Companies face substantial fines for non-compliance, potentially reaching 4% of global annual revenue. Major platforms have spent months updating their interfaces, privacy policies, and internal systems to meet the new requirements. Critics argue the law creates compliance burdens for smaller businesses, while supporters say it represents a long-overdue rebalancing of power between users and platforms. Regulators have indicated they will focus initial enforcement on the largest platforms before turning to smaller ones. The law also includes specific provisions for children's data and AI-driven decision-making.",
        "pubDate": "2025-05-08 08:00:00",
        "image_url": "https://images.unsplash.com/photo-1555949963-aa79dcee981c?w=800",
        "source_id": "policy_watch",
        "source_name": "Policy Watch",
        "source_url": "https://example.com",
        "creator": ["Rachel Green"],
        "country": ["european union"],
        "category": ["politics", "technology"],
        "language": "english",
        "keywords": ["privacy", "regulation", "data protection"],
    },
]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    log = logging.getLogger("seed")

    init_db()

    normalized = (a for a in (_validate_article(s) for s in SAMPLE_ARTICLES) if a)
    seen, inserted = store_articles(normalized)
    log.info("Inserted sample articles: seen=%d inserted=%d", seen, inserted)

    log.info("Running enrichment...")
    processed, errors = enrich_pending(limit=100)
    log.info("Enrichment done: processed=%d errors=%d", processed, errors)


if __name__ == "__main__":
    main()