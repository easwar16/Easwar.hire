"""RemoteOK scraper — uses their public JSON API, no login required."""

import hashlib
import logging
import time

import requests

from scraper import is_excluded_title
from scraper.user_agents import USER_AGENTS

logger = logging.getLogger(__name__)

API_URL = "https://remoteok.com/api"


def scrape_remoteok(job_titles: list) -> list:
    """Fetch remote jobs from RemoteOK matching any of the given titles.

    RemoteOK returns all recent jobs in one JSON array.
    We filter client-side by checking if any job_title appears in the
    position or description text.
    """
    logger.info("RemoteOK: fetching jobs for titles=%s", job_titles)

    try:
        resp = requests.get(
            API_URL,
            headers={"User-Agent": USER_AGENTS[0]},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.error("RemoteOK: fetch failed: %s", exc)
        return []

    # First element is metadata, skip it
    if data and isinstance(data[0], dict) and "legal" in data[0]:
        data = data[1:]

    title_keywords = [t.lower() for t in job_titles]
    collected = []

    for entry in data:
        position = entry.get("position", "")
        company = entry.get("company", "")
        description = entry.get("description", "")
        searchable = f"{position} {description}".lower()

        if not any(kw in searchable for kw in title_keywords):
            continue

        if is_excluded_title(position):
            continue

        job_id = f"rok_{entry.get('id', hashlib.md5(position.encode()).hexdigest()[:10])}"
        location = entry.get("location", "Remote")
        url = entry.get("url", f"https://remoteok.com/remote-jobs/{entry.get('slug', '')}")
        date = entry.get("date", "Unknown")
        # Trim date to just the date part if it's a full timestamp
        if "T" in str(date):
            date = str(date).split("T")[0]

        tags = ", ".join(entry.get("tags", []))

        collected.append({
            "job_id": job_id,
            "title": position,
            "company": company,
            "location": location or "Remote",
            "url": url,
            "description": description[:2000],
            "posted_date": date,
            "apply_type": "external",
            "source": "remoteok",
            "tags": tags,
        })

    logger.info("RemoteOK: collected %d jobs", len(collected))
    return collected


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    jobs = scrape_remoteok(["frontend", "react", "software developer"])
    print(json.dumps(jobs[:3], indent=2, ensure_ascii=False))
    print(f"\nTotal: {len(jobs)}")
