"""Wellfound (AngelList) scraper — fetches startup jobs via HTML parsing."""

import hashlib
import logging
import re

import requests
from bs4 import BeautifulSoup

from scraper import is_excluded_title
from scraper.user_agents import USER_AGENTS

logger = logging.getLogger(__name__)

SEARCH_URL = "https://wellfound.com/role/r/{role_slug}"

# Map common titles to Wellfound's URL slug format
ROLE_SLUGS = {
    "software developer": "software-engineer",
    "frontend developer": "frontend-engineer",
    "react native developer": "mobile-developer",
    "mobile developer": "mobile-developer",
    "full stack developer": "full-stack-engineer",
}


def _slugify_role(title: str) -> str:
    """Convert a job title to a Wellfound role slug."""
    lower = title.lower().strip()
    if lower in ROLE_SLUGS:
        return ROLE_SLUGS[lower]
    # Fallback: convert spaces to hyphens
    return re.sub(r"\s+", "-", lower)


def scrape_wellfound(job_titles: list) -> list:
    """Scrape Wellfound for startup jobs matching the given titles."""
    logger.info("Wellfound: scraping for titles=%s", job_titles)
    collected = []
    seen_ids = set()

    for title in job_titles:
        slug = _slugify_role(title)
        url = SEARCH_URL.format(role_slug=slug)
        logger.info("Wellfound: fetching %s", url)

        try:
            resp = requests.get(
                url,
                headers={
                    "User-Agent": USER_AGENTS[0],
                    "Accept": "text/html",
                },
                timeout=20,
            )
            resp.raise_for_status()
        except Exception as exc:
            logger.warning("Wellfound: fetch failed for %s: %s", slug, exc)
            continue

        soup = BeautifulSoup(resp.text, "lxml")

        # Wellfound renders job cards as divs or list items — selectors may shift
        job_cards = soup.select(
            "[data-test='StartupResult'], "
            ".styles_component__ICDGk, "
            ".styles_result__rPRSS, "
            "div[class*='JobListing']"
        )

        if not job_cards:
            # Fallback: try to find any links that look like job postings
            job_links = soup.select("a[href*='/jobs/']")
            for link in job_links[:20]:
                href = link.get("href", "")
                if not href.startswith("http"):
                    href = f"https://wellfound.com{href}"

                job_id = f"wf_{hashlib.md5(href.encode()).hexdigest()[:10]}"
                if job_id in seen_ids:
                    continue
                seen_ids.add(job_id)

                text = link.get_text(strip=True)
                # Try to extract company and title from link text
                company = "Unknown"
                job_title = text or title

                if is_excluded_title(job_title):
                    continue

                collected.append({
                    "job_id": job_id,
                    "title": job_title,
                    "company": company,
                    "location": "Remote / Unknown",
                    "url": href,
                    "description": "",
                    "posted_date": "Unknown",
                    "apply_type": "external",
                    "source": "wellfound",
                })
            continue

        for card in job_cards:
            try:
                title_el = card.select_one(
                    "a[class*='title'], h2, [data-test='StartupName']"
                )
                company_el = card.select_one(
                    "[class*='company'], [data-test='StartupName']"
                )
                location_el = card.select_one(
                    "[class*='location'], span[title]"
                )
                link_el = card.select_one("a[href]")

                job_title = title_el.get_text(strip=True) if title_el else title
                if is_excluded_title(job_title):
                    continue
                company = company_el.get_text(strip=True) if company_el else "Unknown"
                location = location_el.get_text(strip=True) if location_el else "Remote"
                href = link_el.get("href", "") if link_el else ""
                if href and not href.startswith("http"):
                    href = f"https://wellfound.com{href}"

                job_id = f"wf_{hashlib.md5(href.encode()).hexdigest()[:10]}"
                if job_id in seen_ids:
                    continue
                seen_ids.add(job_id)

                collected.append({
                    "job_id": job_id,
                    "title": job_title,
                    "company": company,
                    "location": location,
                    "url": href,
                    "description": "",
                    "posted_date": "Unknown",
                    "apply_type": "external",
                    "source": "wellfound",
                })
            except Exception as exc:
                logger.warning("Wellfound: error parsing card: %s", exc)
                continue

    logger.info("Wellfound: collected %d jobs", len(collected))
    return collected


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    jobs = scrape_wellfound(["Software Developer", "Frontend Developer"])
    print(json.dumps(jobs[:3], indent=2, ensure_ascii=False))
    print(f"\nTotal: {len(jobs)}")
