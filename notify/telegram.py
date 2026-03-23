"""Telegram notifier for job pipeline matches."""

import html
import logging
from pathlib import Path

import requests
import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def _load_config() -> dict:
    """Load pipeline configuration from config.yaml."""
    with CONFIG_PATH.open("r") as f:
        return yaml.safe_load(f)


def _build_message(
    job: dict,
    resume_pdf_path=None,
    cover_letter_pdf_path=None,
    outreach=None,
) -> str:
    """Build the Telegram notification message text.

    All job-sourced values are HTML-escaped to prevent injection.
    """
    title = html.escape(str(job.get("title", "N/A")))
    company = html.escape(str(job.get("company", "N/A")))
    location = html.escape(str(job.get("location", "N/A")))
    posted_date = html.escape(str(job.get("posted_date", "N/A")))
    url = html.escape(str(job.get("url", "N/A")))

    resume_display = html.escape(str(resume_pdf_path)) if resume_pdf_path else "N/A"
    cover_display = html.escape(str(cover_letter_pdf_path)) if cover_letter_pdf_path else "N/A"

    msg = (
        "\U0001f195 New Job Match\n"
        "\n"
        f"Role: {title} at {company}\n"
        f"Location: {location}\n"
        f"Posted: {posted_date}\n"
        "\n"
        f"Apply here: {url}\n"
    )

    if outreach:
        contact_name = html.escape(str(outreach.get("contact_name", "Unknown")))
        linkedin = html.escape(str(outreach.get("contact_linkedin") or "Not found"))
        twitter = outreach.get("contact_twitter")
        twitter_display = html.escape(f"@{twitter}") if twitter else "Not found"
        email = html.escape(str(outreach.get("contact_email") or "Not found"))
        confidence = html.escape(str(outreach.get("email_confidence", "none")))
        dm = html.escape(str(outreach.get("linkedin_dm", "")))
        email_subject = html.escape(str(outreach.get("email_subject", "")))
        email_body = html.escape(str(outreach.get("email_body", "")))

        msg += (
            "\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
            f"\U0001f464 Contact found: {contact_name}\n"
            f"LinkedIn: {linkedin}\n"
            f"Twitter: {twitter_display}\n"
            f"Email: {email} ({confidence} confidence)\n"
            "\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
            f"\U0001f4ac LinkedIn DM to send:\n{dm}\n"
            "\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
            f"\U0001f4e7 Email to send:\nSubject: {email_subject}\n\n{email_body}\n"
            "\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n"
        )

    msg += (
        f"Resume ready: {resume_display}\n"
        f"Cover letter ready: {cover_display}"
    )

    return msg


def _send_text_message(bot_token: str, chat_id: str, text: str) -> bool:
    """Send a text message via Telegram Bot API. Returns True on success."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    resp = requests.post(url, data=payload, timeout=30)
    if resp.status_code != 200:
        logger.error("Telegram sendMessage failed: %s %s", resp.status_code, resp.text)
        return False
    return True


def _send_document(bot_token: str, chat_id: str, file_path: Path) -> bool:
    """Send a document attachment via Telegram Bot API. Returns True on success."""
    url = f"https://api.telegram.org/bot{bot_token}/sendDocument"
    with file_path.open("rb") as f:
        files = {"document": (file_path.name, f, "application/pdf")}
        data = {"chat_id": chat_id}
        resp = requests.post(url, data=data, files=files, timeout=60)
    if resp.status_code != 200:
        logger.error("Telegram sendDocument failed: %s %s", resp.status_code, resp.text)
        return False
    return True


def notify(
    job: dict,
    resume_pdf_path=None,
    cover_letter_pdf_path=None,
    outreach=None,
) -> bool:
    """Send a Telegram notification for a matched job.

    Sends the formatted message text and, if provided, attaches the resume PDF.
    On failure the full message is logged to pipeline.log as a fallback.

    Returns True when the text message was sent successfully, False otherwise.
    """
    log_path = PROJECT_ROOT / "pipeline.log"
    logging.basicConfig(
        filename=str(log_path),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        config = _load_config()
        bot_token: str = config["telegram"]["bot_token"]
        chat_id: str = config["telegram"]["chat_id"]
    except Exception:
        logger.exception("Failed to load Telegram config from %s", CONFIG_PATH)
        return False

    message_text = _build_message(job, resume_pdf_path, cover_letter_pdf_path, outreach)

    try:
        text_ok = _send_text_message(bot_token, chat_id, message_text)
        if not text_ok:
            raise RuntimeError("sendMessage returned non-200")
    except Exception:
        logger.exception("Telegram text message failed. Logging message as fallback.")
        logger.info("FALLBACK MESSAGE:\n%s", message_text)
        return False

    # Attach the resume PDF if a path was provided and the file exists.
    if resume_pdf_path:
        pdf_path = Path(resume_pdf_path).expanduser()
        if pdf_path.is_file():
            try:
                _send_document(bot_token, chat_id, pdf_path)
            except Exception:
                logger.exception("Failed to send resume PDF attachment: %s", pdf_path)
        else:
            logger.warning("Resume PDF not found at %s — skipping attachment.", pdf_path)

    return True


if __name__ == "__main__":
    sample_job = {
        "title": "Senior Backend Engineer",
        "company": "Acme Corp",
        "location": "Remote",
        "posted_date": "2026-03-23",
        "url": "https://example.com/jobs/12345",
        "apply_type": "External",
    }

    success = notify(
        job=sample_job,
        resume_pdf_path="~/job-pipeline/resumes/sample_resume.pdf",
        cover_letter_pdf_path="~/job-pipeline/resumes/sample_cover.pdf",
    )
    print(f"Notification sent: {success}")
