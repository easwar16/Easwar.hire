"""Outreach orchestrator — wires finder and writer together."""

import logging

from outreach.finder import find_contact
from outreach.writer import write_outreach

logger = logging.getLogger(__name__)


def run_outreach(job: dict) -> dict:
    """Find a contact for the job's company and generate outreach copy.

    Returns a combined dict with contact info and outreach messages.
    """
    company = job.get("company", "Unknown")
    title = job.get("title", "Unknown")
    job_id = job.get("job_id", "unknown")

    logger.info("Running outreach for %s at %s (job_id=%s)", title, company, job_id)

    contact = find_contact(company, title)
    messages = write_outreach(job, contact)

    return {
        "contact_name": contact.get("name", "Unknown"),
        "contact_linkedin": contact.get("linkedin_url"),
        "contact_twitter": contact.get("twitter_handle"),
        "contact_email": contact.get("email"),
        "email_confidence": contact.get("email_confidence", "none"),
        "linkedin_dm": messages["linkedin_dm"],
        "email_subject": messages["email_subject"],
        "email_body": messages["email_body"],
        "job_id": job_id,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    sample_job = {
        "job_id": "test_001",
        "company": "Acme Corp",
        "title": "Senior Frontend Engineer",
        "description": (
            "Looking for a Senior Frontend Engineer with React, Next.js, TypeScript."
        ),
    }

    result = run_outreach(sample_job)
    for k, v in result.items():
        print(f"  {k}: {v}")
