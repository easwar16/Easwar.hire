"""SQLite job tracker for the hiring pipeline."""

import csv
import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "jobs.db"

STATUSES = ("seen", "tailored", "notified", "failed")


def _get_connection() -> sqlite3.Connection:
    """Return a connection with Row factory enabled."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


_EXTRA_COLUMNS = [
    ("contact_name", "TEXT"),
    ("contact_linkedin", "TEXT"),
    ("contact_twitter", "TEXT"),
    ("contact_email", "TEXT"),
    ("linkedin_dm", "TEXT"),
    ("email_subject", "TEXT"),
    ("email_body", "TEXT"),
    ("source", "TEXT"),
]


def _migrate_extra_columns(conn: sqlite3.Connection) -> None:
    """Add new columns to the jobs table if they don't exist yet."""
    cursor = conn.execute("PRAGMA table_info(jobs)")
    existing = {row[1] for row in cursor.fetchall()}
    for col_name, col_type in _EXTRA_COLUMNS:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_type}")
            logger.info("Added column %s to jobs table", col_name)


def init_db() -> None:
    """Create the seen_jobs and jobs tables if they do not exist."""
    conn = _get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen_jobs (
                job_id TEXT PRIMARY KEY,
                first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT UNIQUE,
                title TEXT,
                company TEXT,
                location TEXT,
                url TEXT,
                description TEXT,
                posted_date TEXT,
                apply_type TEXT,
                status TEXT DEFAULT 'seen',
                resume_pdf_path TEXT,
                cover_letter_pdf_path TEXT,
                notified_at TIMESTAMP,
                notes TEXT,
                contact_name TEXT,
                contact_linkedin TEXT,
                contact_twitter TEXT,
                contact_email TEXT,
                linkedin_dm TEXT,
                email_subject TEXT,
                email_body TEXT,
                source TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        _migrate_extra_columns(conn)
        conn.commit()
        logger.info("Database initialised at %s", DB_PATH)
    except sqlite3.Error:
        logger.exception("Failed to initialise database")
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def insert_seen_job(job_id: str) -> bool:
    """Insert a job_id into seen_jobs.

    Returns True if the row was inserted (new job), False if it already existed.
    """
    conn = _get_connection()
    try:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO seen_jobs (job_id) VALUES (?)", (job_id,)
        )
        conn.commit()
        return cursor.rowcount == 1
    except sqlite3.Error:
        logger.exception("Error inserting seen job %s", job_id)
        raise
    finally:
        conn.close()


def insert_job(job_dict: dict) -> None:
    """Insert a job record from a dictionary.

    Keys in *job_dict* should match column names in the jobs table.
    """
    columns = [
        "job_id",
        "title",
        "company",
        "location",
        "url",
        "description",
        "posted_date",
        "apply_type",
        "status",
        "resume_pdf_path",
        "cover_letter_pdf_path",
        "notified_at",
        "notes",
        "contact_name",
        "contact_linkedin",
        "contact_twitter",
        "contact_email",
        "linkedin_dm",
        "email_subject",
        "email_body",
        "source",
    ]
    present = {k: job_dict[k] for k in columns if k in job_dict}
    col_names = ", ".join(present.keys())
    placeholders = ", ".join("?" for _ in present)
    values = tuple(present.values())

    conn = _get_connection()
    try:
        conn.execute(
            f"INSERT OR IGNORE INTO jobs ({col_names}) VALUES ({placeholders})",
            values,
        )
        conn.commit()
        logger.info("Inserted job %s", present.get("job_id"))
    except sqlite3.Error:
        logger.exception("Error inserting job %s", present.get("job_id"))
        raise
    finally:
        conn.close()


def update_status(job_id: str, status: str, **kwargs) -> None:
    """Update the status (and any extra fields) for a given job_id."""
    fields = {"status": status, **kwargs}
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = tuple(fields.values()) + (job_id,)

    conn = _get_connection()
    try:
        conn.execute(
            f"UPDATE jobs SET {set_clause} WHERE job_id = ?",
            values,
        )
        conn.commit()
        logger.info("Updated job %s → %s", job_id, status)
    except sqlite3.Error:
        logger.exception("Error updating job %s", job_id)
        raise
    finally:
        conn.close()


def get_all_jobs(limit: int = 100) -> list:
    """Return a list of dicts for all jobs, newest first."""
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.Error:
        logger.exception("Error fetching jobs")
        raise
    finally:
        conn.close()


def get_stats() -> dict:
    """Return a dict with the count of jobs per status value."""
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
        ).fetchall()
        counts = {row["status"]: row["cnt"] for row in rows}
        return {s: counts.get(s, 0) for s in STATUSES}
    except sqlite3.Error:
        logger.exception("Error fetching stats")
        raise
    finally:
        conn.close()


def export_csv(path: str) -> None:
    """Export all jobs to a CSV file at the given path."""
    dest = Path(path)
    jobs = get_all_jobs(limit=10_000)
    if not jobs:
        logger.warning("No jobs to export")
        return

    fieldnames = list(jobs[0].keys())
    try:
        with dest.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(jobs)
        logger.info("Exported %d jobs to %s", len(jobs), dest)
    except OSError:
        logger.exception("Error writing CSV to %s", dest)
        raise


# Initialise tables on import
init_db()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    init_db()

    test_job = {
        "job_id": "test-001",
        "title": "Senior Python Engineer",
        "company": "Acme Corp",
        "location": "Remote",
        "url": "https://example.com/jobs/test-001",
        "description": "Build cool stuff.",
        "posted_date": "2026-03-20",
        "apply_type": "easy_apply",
        "status": "seen",
    }

    is_new = insert_seen_job(test_job["job_id"])
    print(f"Seen job inserted (new={is_new})")

    insert_job(test_job)
    print("Job inserted")

    stats = get_stats()
    print(f"Stats: {stats}")
