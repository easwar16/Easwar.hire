"""Pipeline scheduler — runs the full job pipeline daily at 09:00."""

import logging
import time
from datetime import datetime, timezone

import schedule

from scraper.scraper import scrape_jobs
from tailor.tailor import tailor_resume
from outreach.outreach import run_outreach
from notify.telegram import notify
from tracker.db import insert_seen_job, insert_job, update_status

logging.basicConfig(
    filename='pipeline.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
)
logger = logging.getLogger(__name__)


def run_pipeline():
    """Scrape jobs, tailor resumes, notify via Telegram, track everything."""
    logger.info('Pipeline start')
    try:
        jobs = scrape_jobs()
    except Exception as e:
        logger.error(f'Scraper failed: {e}')
        return

    for job in jobs:
        if not insert_seen_job(job['job_id']):
            logger.info(f'Skipping already-seen job {job["job_id"]}')
            continue

        insert_job(job)

        try:
            paths = tailor_resume(job)
            update_status(
                job['job_id'],
                'tailored',
                resume_pdf_path=str(paths.get('resume_pdf_path', '')),
                cover_letter_pdf_path=str(paths.get('cover_letter_pdf_path', '')),
            )
        except Exception as e:
            logger.error(f'Tailor failed for {job["job_id"]}: {e}')
            update_status(job['job_id'], 'failed', notes=f'Tailor error: {e}')
            continue

        # Outreach — find contact and generate DM/email copy
        outreach = None
        try:
            outreach = run_outreach(job)
            update_status(
                job['job_id'],
                'tailored',
                contact_name=outreach.get('contact_name', ''),
                contact_linkedin=outreach.get('contact_linkedin', ''),
                contact_twitter=outreach.get('contact_twitter', ''),
                contact_email=outreach.get('contact_email', ''),
                linkedin_dm=outreach.get('linkedin_dm', ''),
                email_subject=outreach.get('email_subject', ''),
                email_body=outreach.get('email_body', ''),
            )
        except Exception as e:
            logger.error(f'Outreach failed for {job["job_id"]}: {e}')
            # Non-fatal — continue to notify even without outreach

        try:
            success = notify(
                job,
                resume_pdf_path=str(paths.get('resume_pdf_path', '')),
                cover_letter_pdf_path=str(paths.get('cover_letter_pdf_path', '')),
                outreach=outreach,
            )
            if success:
                update_status(
                    job['job_id'],
                    'notified',
                    notified_at=datetime.now(timezone.utc).isoformat(),
                )
            else:
                update_status(job['job_id'], 'failed', notes='Telegram notify returned False')
        except Exception as e:
            logger.error(f'Notify failed for {job["job_id"]}: {e}')
            update_status(job['job_id'], 'failed', notes=f'Notify error: {e}')

    logger.info('Pipeline complete')


if __name__ == '__main__':
    schedule.every().day.at('09:00').do(run_pipeline)
    logger.info('Scheduler started — runs daily at 09:00')
    print('Scheduler started — runs daily at 09:00. Press Ctrl+C to stop.')
    while True:
        schedule.run_pending()
        time.sleep(60)
