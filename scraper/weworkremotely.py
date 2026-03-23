"""WeWorkRemotely scraper — parses their public RSS feed, no login required."""

import hashlib
import logging
import re
import xml.etree.ElementTree as ET

import requests

from scraper import is_excluded_title
from scraper.user_agents import USER_AGENTS

logger = logging.getLogger(__name__)

# WWR RSS feeds by category
RSS_FEEDS = {
    "programming": "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "frontend": "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "backend": "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "devops": "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
}


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string."""
    return re.sub(r"<[^>]+>", " ", text).strip()


def _parse_feed(feed_url: str, title_keywords: list) -> list:
    """Parse a single RSS feed and filter by title keywords."""
    try:
        resp = requests.get(
            feed_url,
            headers={"User-Agent": USER_AGENTS[0]},
            timeout=15,
        )
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("WWR: feed fetch failed for %s: %s", feed_url, exc)
        return []

    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError as exc:
        logger.warning("WWR: XML parse failed: %s", exc)
        return []

    items = root.findall(".//item")
    collected = []

    for item in items:
        title = item.findtext("title", "")
        link = item.findtext("link", "")
        description_raw = item.findtext("description", "")
        pub_date = item.findtext("pubDate", "Unknown")
        description = _strip_html(description_raw)
        searchable = f"{title} {description}".lower()

        if not any(kw in searchable for kw in title_keywords):
            continue

        if is_excluded_title(title):
            continue

        # Parse company from title — WWR uses "Company: Title" format
        company = "Unknown"
        if ":" in title:
            parts = title.split(":", 1)
            company = parts[0].strip()
            title = parts[1].strip()

        job_id = f"wwr_{hashlib.md5(link.encode()).hexdigest()[:10]}"

        # Clean up pubDate — take just the date portion
        date_clean = pub_date
        if "," in date_clean:
            # "Thu, 20 Mar 2026 12:00:00 +0000" → "20 Mar 2026"
            date_parts = date_clean.split(",", 1)[1].strip().split()
            if len(date_parts) >= 3:
                date_clean = f"{date_parts[0]} {date_parts[1]} {date_parts[2]}"

        collected.append({
            "job_id": job_id,
            "title": title,
            "company": company,
            "location": "Remote",
            "url": link,
            "description": description[:2000],
            "posted_date": date_clean,
            "apply_type": "external",
            "source": "weworkremotely",
        })

    return collected


def scrape_weworkremotely(job_titles: list) -> list:
    """Scrape all WWR RSS feeds and filter by job title keywords."""
    logger.info("WWR: scraping feeds for titles=%s", job_titles)
    title_keywords = [t.lower() for t in job_titles]
    collected = []
    seen_ids = set()

    for category, feed_url in RSS_FEEDS.items():
        logger.info("WWR: fetching %s feed", category)
        jobs = _parse_feed(feed_url, title_keywords)
        for job in jobs:
            if job["job_id"] not in seen_ids:
                seen_ids.add(job["job_id"])
                collected.append(job)

    logger.info("WWR: collected %d jobs total", len(collected))
    return collected


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    jobs = scrape_weworkremotely(["frontend", "react", "software developer", "next.js"])
    print(json.dumps(jobs[:3], indent=2, ensure_ascii=False))
    print(f"\nTotal: {len(jobs)}")
