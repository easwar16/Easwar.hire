"""Contact finder — locates founders/hiring managers via public web search."""

import logging
import random
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

import requests
import yaml
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _load_config() -> dict:
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r") as f:
                return yaml.safe_load(f) or {}
    except Exception as exc:
        logger.warning("Failed to load config: %s", exc)
    return {}


def _random_delay() -> None:
    """Sleep 1–3 seconds between requests to avoid rate limiting."""
    time.sleep(random.uniform(1.0, 3.0))


def _google_search(query: str, num_results: int = 3) -> list:
    """Fetch Google search results and parse snippets.

    Returns a list of dicts with keys: title, url, snippet.
    """
    encoded = quote_plus(query)
    url = f"https://www.google.com/search?q={encoded}&num={num_results}"

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Google search failed for %r: %s", query, exc)
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    for div in soup.select("div.g"):
        link_el = div.select_one("a[href]")
        snippet_el = div.select_one("div.VwiC3b") or div.select_one("span.st")
        if not link_el:
            continue
        href = link_el.get("href", "")
        title = link_el.get_text(strip=True)
        snippet = snippet_el.get_text(strip=True) if snippet_el else ""
        if href.startswith("http"):
            results.append({"title": title, "url": href, "snippet": snippet})
        if len(results) >= num_results:
            break

    return results


def _extract_name_from_snippet(snippet: str, title: str) -> str:
    """Try to extract a person's name from a Google snippet or title."""
    for text in [title, snippet]:
        # Match patterns like "John Smith - CEO" or "John Smith | Founder"
        match = re.match(r"^([A-Z][a-z]+ [A-Z][a-z]+)", text)
        if match:
            return match.group(1)
    return "Unknown"


def _guess_domain(company: str) -> Optional[str]:
    """Guess the company domain from its name."""
    clean = re.sub(r"[^a-zA-Z0-9]", "", company).lower()
    if clean:
        return f"{clean}.com"
    return None


def _search_linkedin(company: str, job_title: str) -> Optional[dict]:
    """Step 1: Search LinkedIn via Google for founder/hiring manager."""
    query = (
        f"site:linkedin.com/in {company} "
        f"founder OR CEO OR CTO OR engineering manager OR hiring manager"
    )
    logger.info("LinkedIn search: %s", query)
    results = _google_search(query)

    for result in results:
        url = result["url"]
        if "linkedin.com/in/" in url:
            name = _extract_name_from_snippet(result["snippet"], result["title"])
            return {
                "name": name,
                "linkedin_url": url,
                "source": "linkedin_google",
            }
    return None


def _search_twitter(company: str) -> Optional[dict]:
    """Step 2: Search Twitter/X via Google for company contacts."""
    query = f"site:twitter.com {company} founder OR CEO OR hiring OR engineer"
    logger.info("Twitter search: %s", query)
    _random_delay()
    results = _google_search(query)

    for result in results:
        url = result["url"]
        if "twitter.com/" in url or "x.com/" in url:
            name = _extract_name_from_snippet(result["snippet"], result["title"])
            handle_match = re.search(r"(?:twitter|x)\.com/(@?\w+)", url)
            handle = handle_match.group(1) if handle_match else None
            return {
                "name": name,
                "twitter_handle": handle,
                "twitter_url": url,
                "source": "twitter_google",
            }
    return None


def _search_hunter(company_domain: str) -> Optional[dict]:
    """Step 3: Search Hunter.io free tier for email addresses."""
    config = _load_config()
    hunter_key = config.get("outreach", {}).get("hunter_api_key", "")
    if not hunter_key:
        logger.info("Hunter.io API key not configured — skipping")
        return None

    url = (
        f"https://api.hunter.io/v2/domain-search"
        f"?domain={quote_plus(company_domain)}"
        f"&api_key={hunter_key}"
    )

    try:
        _random_delay()
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json().get("data", {})
    except requests.RequestException as exc:
        logger.warning("Hunter.io search failed: %s", exc)
        return None

    emails = data.get("emails", [])
    for email_entry in emails:
        email_type = email_entry.get("type", "")
        if email_type in ("personal", "generic"):
            return {
                "email": email_entry["value"],
                "email_confidence": "high",
                "name": (
                    f"{email_entry.get('first_name', '')} "
                    f"{email_entry.get('last_name', '')}"
                ).strip() or "Unknown",
                "source": "hunter_io",
            }

    return None


def _guess_emails(company_domain: str) -> dict:
    """Step 4: Guess common email patterns as a fallback."""
    return {
        "email": f"careers@{company_domain}",
        "email_confidence": "low",
        "source": "email_guess",
    }


def find_contact(company: str, job_title: str) -> dict:
    """Find the founder or hiring manager for a company.

    Tries LinkedIn, Twitter, Hunter.io, and email guessing in order.
    Stops and returns as soon as a contact is found, merging results.
    """
    contact = {
        "name": "Unknown",
        "linkedin_url": None,
        "twitter_handle": None,
        "email": None,
        "email_confidence": "none",
        "source": "none",
        "company": company,
        "company_domain": _guess_domain(company),
    }

    # Step 1 — LinkedIn
    linkedin_result = _search_linkedin(company, job_title)
    if linkedin_result:
        contact["name"] = linkedin_result.get("name", contact["name"])
        contact["linkedin_url"] = linkedin_result.get("linkedin_url")
        contact["source"] = linkedin_result["source"]
        logger.info("Found contact via LinkedIn: %s", contact["name"])

    # Step 2 — Twitter
    _random_delay()
    twitter_result = _search_twitter(company)
    if twitter_result:
        if contact["name"] == "Unknown":
            contact["name"] = twitter_result.get("name", contact["name"])
        contact["twitter_handle"] = twitter_result.get("twitter_handle")
        if contact["source"] == "none":
            contact["source"] = twitter_result["source"]
        logger.info("Found Twitter contact: %s", contact["twitter_handle"])

    # Step 3 — Hunter.io
    if contact["company_domain"]:
        hunter_result = _search_hunter(contact["company_domain"])
        if hunter_result:
            contact["email"] = hunter_result["email"]
            contact["email_confidence"] = hunter_result["email_confidence"]
            if contact["name"] == "Unknown":
                contact["name"] = hunter_result.get("name", contact["name"])
            if contact["source"] == "none":
                contact["source"] = hunter_result["source"]
            logger.info("Found email via Hunter.io: %s", contact["email"])

    # Step 4 — Guess emails as fallback
    if not contact["email"] and contact["company_domain"]:
        guess = _guess_emails(contact["company_domain"])
        contact["email"] = guess["email"]
        contact["email_confidence"] = guess["email_confidence"]
        if contact["source"] == "none":
            contact["source"] = guess["source"]
        logger.info("Guessed email: %s", contact["email"])

    return contact


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    result = find_contact("Zoho", "Software Developer")
    for k, v in result.items():
        print(f"  {k}: {v}")
