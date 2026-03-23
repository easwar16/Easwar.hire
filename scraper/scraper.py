"""Job scraper orchestrator — runs all scrapers concurrently via ThreadPoolExecutor.

LinkedIn runs in its own thread (Playwright, browser-based, slow).
RemoteOK, WeWorkRemotely, and Wellfound run in parallel threads (HTTP, fast).
Results are merged and deduplicated before returning.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml

from scraper.linkedin import scrape_linkedin
from scraper.remoteok import scrape_remoteok
from scraper.weworkremotely import scrape_weworkremotely
from scraper.wellfound import scrape_wellfound

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def _load_config() -> dict:
    with open(CONFIG_PATH, "r") as fh:
        return yaml.safe_load(fh) or {}


def _get_job_titles() -> list:
    """Read job titles from config.yaml."""
    config = _load_config()
    return config.get("linkedin", {}).get("job_titles", [])


def scrape_jobs() -> list:
    """Run all scrapers concurrently and return a merged, deduplicated job list.

    Each scraper runs in its own thread. Results are collected as they complete.
    Duplicate job_ids are dropped (first-seen wins).
    """
    job_titles = _get_job_titles()
    all_jobs = []
    seen_ids = set()

    # Define scraper tasks — each is a (name, callable) pair
    tasks = {
        "LinkedIn": lambda: scrape_linkedin(),
        "RemoteOK": lambda: scrape_remoteok(job_titles),
        "WeWorkRemotely": lambda: scrape_weworkremotely(job_titles),
        "Wellfound": lambda: scrape_wellfound(job_titles),
    }

    logger.info(
        "Starting concurrent scrape — %d scrapers, titles=%s",
        len(tasks),
        job_titles,
    )

    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        future_to_name = {
            executor.submit(fn): name for name, fn in tasks.items()
        }

        for future in as_completed(future_to_name):
            name = future_to_name[future]
            try:
                jobs = future.result()
                new_count = 0
                for job in jobs:
                    jid = job.get("job_id")
                    if jid and jid not in seen_ids:
                        seen_ids.add(jid)
                        # Tag the source if not already set
                        if "source" not in job:
                            job["source"] = name.lower()
                        all_jobs.append(job)
                        new_count += 1
                logger.info(
                    "%s: returned %d jobs (%d new after dedup)",
                    name,
                    len(jobs),
                    new_count,
                )
            except Exception as exc:
                logger.error("%s scraper failed: %s", name, exc)

    logger.info("All scrapers done — %d total unique jobs", len(all_jobs))
    return all_jobs


if __name__ == "__main__":
    import json

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    jobs = scrape_jobs()
    print(json.dumps(jobs[:5], indent=2, ensure_ascii=False))
    print(f"\nTotal jobs collected: {len(jobs)}")

    # Print breakdown by source
    sources = {}
    for j in jobs:
        src = j.get("source", "unknown")
        sources[src] = sources.get(src, 0) + 1
    print("\nBy source:")
    for src, count in sorted(sources.items()):
        print(f"  {src}: {count}")
