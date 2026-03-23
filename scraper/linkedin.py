"""LinkedIn job scraper — Playwright headless Chromium with stealth mode."""

import logging
import random
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import quote_plus

import yaml
from playwright.sync_api import sync_playwright

from scraper import is_excluded_title
from scraper.user_agents import USER_AGENTS

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = PROJECT_ROOT / "pipeline.log"
logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DB_PATH = PROJECT_ROOT / "tracker" / "jobs.db"
MAX_JOBS_PER_RUN = 30
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
LOGIN_URL = "https://www.linkedin.com/login"
JOBS_SEARCH_URL = "https://www.linkedin.com/jobs/search/?keywords={keywords}&location={location}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_config() -> dict:
    """Load pipeline configuration from config.yaml."""
    logger.info("Loading config from %s", CONFIG_PATH)
    with open(CONFIG_PATH, "r") as fh:
        return yaml.safe_load(fh)


def _random_delay(low: float = 2.0, high: float = 5.0) -> None:
    """Sleep for a random duration between *low* and *high* seconds."""
    delay = random.uniform(low, high)
    time.sleep(delay)


def _is_job_seen(job_id: str) -> bool:
    """Return True if *job_id* already exists in the seen_jobs table."""
    try:
        if not DB_PATH.exists():
            return False
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.execute(
            "SELECT 1 FROM seen_jobs WHERE job_id = ? LIMIT 1", (job_id,)
        )
        found = cursor.fetchone() is not None
        conn.close()
        return found
    except Exception as exc:
        logger.warning("Could not check seen_jobs for %s: %s", job_id, exc)
        return False


def _natural_scroll(page, scrolls: int = 3) -> None:
    """Scroll down the page a few times to mimic human behaviour."""
    for _ in range(scrolls):
        page.mouse.wheel(0, random.randint(300, 700))
        _random_delay(0.8, 1.5)


def _determine_apply_type(page, description: str) -> str:
    """Determine apply type: easy_apply, email_in_desc, or external."""
    try:
        easy_apply_btn = page.query_selector(
            "button.jobs-apply-button, "
            "button[aria-label*='Easy Apply'], "
            "button:has-text('Easy Apply')"
        )
        if easy_apply_btn:
            return "easy_apply"
    except Exception:
        pass

    if EMAIL_REGEX.search(description):
        return "email_in_desc"

    return "external"


def _extract_job_id(page):
    """Extract the LinkedIn job ID from the current URL or page attributes."""
    try:
        url = page.url
        # URLs look like /jobs/view/1234567890/
        match = re.search(r"/jobs/view/(\d+)", url)
        if match:
            return match.group(1)

        # Fallback: look at the currently selected job card's data attribute
        selected = page.query_selector(
            ".jobs-search-results-list__list-item--active, "
            ".job-card-container--clicked"
        )
        if selected:
            data_id = selected.get_attribute("data-job-id")
            if data_id:
                return data_id

        # Second fallback: currentJobId param in URL
        match = re.search(r"currentJobId=(\d+)", url)
        if match:
            return match.group(1)
    except Exception as exc:
        logger.warning("Failed to extract job_id: %s", exc)
    return None


# ---------------------------------------------------------------------------
# Main scraping logic
# ---------------------------------------------------------------------------

def scrape_linkedin() -> list:
    """Scrape LinkedIn job listings and return a list of job dicts.

    Returns a list of dicts with keys:
        job_id, title, company, location, url, description, posted_date, apply_type
    """
    config = _load_config()
    linkedin_cfg = config.get("linkedin", {})
    job_titles = linkedin_cfg.get("job_titles", [])
    locations = linkedin_cfg.get("locations", [])
    password = linkedin_cfg.get("password", "")
    email = linkedin_cfg.get("email", "easwarharikaran1610@gmail.com")
    COOKIE_FILE = PROJECT_ROOT / "linkedin_cookies.json"

    collected_jobs = []

    logger.info("Starting LinkedIn scrape run — max %d jobs", MAX_JOBS_PER_RUN)

    try:
        with sync_playwright() as pw:
            user_agent = random.choice(USER_AGENTS)
            logger.info("Launching browser with user-agent: %s", user_agent)

            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            # Use saved storage state if available (persistent cookies)
            storage_state = str(COOKIE_FILE) if COOKIE_FILE.exists() else None
            context = browser.new_context(
                user_agent=user_agent,
                viewport={"width": 1280, "height": 800},
                java_script_enabled=True,
                storage_state=storage_state,
            )
            # Remove webdriver flag to reduce detection
            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            page = context.new_page()

            # ---- Login ----
            if storage_state:
                logger.info("Using saved LinkedIn session cookies")
                page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
                _random_delay(2.0, 4.0)
                logged_in = "/feed" in page.url or "/jobs" in page.url
            else:
                logged_in = False

            if not logged_in:
                logger.info("Navigating to LinkedIn login page")
                page.goto(LOGIN_URL, wait_until="domcontentloaded")
                _random_delay()

                page.fill('input#username', email)
                _random_delay(0.5, 1.5)
                page.fill('input#password', password)
                _random_delay(0.5, 1.0)

                logger.info("Submitting login form")
                page.click('button[type="submit"]')
                _random_delay(3.0, 5.0)

                # Wait for the feed or jobs page to confirm login
                try:
                    page.wait_for_url("**/feed/**", timeout=15000)
                    logger.info("Login successful — landed on feed")
                    # Save cookies for future runs
                    context.storage_state(path=str(COOKIE_FILE))
                    logger.info("Session cookies saved to %s", COOKIE_FILE)
                except Exception:
                    logger.warning(
                        "Did not land on feed after login — current URL: %s", page.url
                    )
                    logger.warning(
                        "LinkedIn may require CAPTCHA or email verification. "
                        "Run 'python scraper/save_session.py' to log in manually."
                    )

            # ---- Search loop ----
            for title in job_titles:
                if len(collected_jobs) >= MAX_JOBS_PER_RUN:
                    break

                for location in locations:
                    if len(collected_jobs) >= MAX_JOBS_PER_RUN:
                        break

                    search_url = JOBS_SEARCH_URL.format(
                        keywords=quote_plus(title),
                        location=quote_plus(location),
                    )
                    logger.info("Searching: %s in %s", title, location)
                    logger.info("URL: %s", search_url)

                    try:
                        page.goto(search_url, wait_until="domcontentloaded")
                        _random_delay(3.0, 5.0)

                        # Wait for job cards to appear
                        page.wait_for_selector(
                            ".jobs-search-results__list-item, "
                            ".job-card-container, "
                            ".jobs-search-results-list__list-item",
                            timeout=15000,
                        )
                    except Exception as exc:
                        logger.warning(
                            "No job listings found for '%s' in '%s': %s",
                            title, location, exc,
                        )
                        continue

                    _natural_scroll(page)

                    # Gather job card elements
                    job_cards = page.query_selector_all(
                        ".jobs-search-results__list-item, "
                        ".job-card-container, "
                        ".jobs-search-results-list__list-item"
                    )
                    logger.info("Found %d job cards on page", len(job_cards))

                    for card in job_cards:
                        if len(collected_jobs) >= MAX_JOBS_PER_RUN:
                            break

                        try:
                            # Scroll card into view and click
                            card.scroll_into_view_if_needed()
                            _random_delay(1.0, 2.0)
                            card.click()
                            _random_delay(2.0, 4.0)

                            # --- Extract job_id ---
                            job_id = _extract_job_id(page)
                            if not job_id:
                                logger.warning("Could not extract job_id — skipping card")
                                continue

                            if _is_job_seen(job_id):
                                logger.info("Job %s already seen — skipping", job_id)
                                continue

                            # --- Extract basic fields ---
                            title_el = page.query_selector(
                                ".jobs-unified-top-card__job-title, "
                                ".job-details-jobs-unified-top-card__job-title, "
                                "h1.t-24, h2.t-24"
                            )
                            job_title = title_el.inner_text().strip() if title_el else title

                            if is_excluded_title(job_title):
                                logger.info("Skipping excluded title: %s", job_title)
                                continue

                            company_el = page.query_selector(
                                ".jobs-unified-top-card__company-name, "
                                ".job-details-jobs-unified-top-card__company-name, "
                                "a.jobs-unified-top-card__subtitle-primary-grouping-link"
                            )
                            company = company_el.inner_text().strip() if company_el else "Unknown"

                            location_el = page.query_selector(
                                ".jobs-unified-top-card__bullet, "
                                ".job-details-jobs-unified-top-card__bullet, "
                                "span.jobs-unified-top-card__subtitle-primary-grouping"
                            )
                            job_location = location_el.inner_text().strip() if location_el else location

                            # --- Extract description ---
                            desc_el = page.query_selector(
                                ".jobs-description__content, "
                                ".jobs-description-content, "
                                "#job-details"
                            )
                            description = desc_el.inner_text().strip() if desc_el else ""

                            # --- Posted date ---
                            date_el = page.query_selector(
                                ".jobs-unified-top-card__posted-date, "
                                "span.jobs-unified-top-card__subtitle-secondary-grouping time, "
                                "span.tvm__text"
                            )
                            posted_date = date_el.inner_text().strip() if date_el else "Unknown"

                            # --- Apply type ---
                            apply_type = _determine_apply_type(page, description)

                            job_url = f"https://www.linkedin.com/jobs/view/{job_id}/"

                            job_dict = {
                                "job_id": job_id,
                                "title": job_title,
                                "company": company,
                                "location": job_location,
                                "url": job_url,
                                "description": description,
                                "posted_date": posted_date,
                                "apply_type": apply_type,
                            }

                            collected_jobs.append(job_dict)
                            logger.info(
                                "Collected job %s — %s at %s (%s)",
                                job_id, job_title, company, apply_type,
                            )

                        except Exception as exc:
                            logger.error("Error processing a job card: %s", exc)
                            continue

            # ---- Cleanup ----
            browser.close()
            logger.info("Browser closed")

    except Exception as exc:
        logger.error("Fatal error during scrape run: %s", exc)

    logger.info("Scrape run complete — collected %d jobs", len(collected_jobs))
    return collected_jobs


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    jobs = scrape_linkedin()
    print(json.dumps(jobs, indent=2, ensure_ascii=False))
    print(f"\nTotal jobs collected: {len(jobs)}")
