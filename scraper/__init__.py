"""Scraper package — shared utilities and filters."""

import re

# Titles containing these words get skipped (case-insensitive)
_EXCLUDE_PATTERNS = re.compile(
    r"\b(intern|interns|internship|trainee|apprentice|apprenticeship"
    r"|fresher|entry\s*level|junior\s*trainee|co-?op|practicum"
    r"|volunteer|unpaid)\b",
    re.IGNORECASE,
)


def is_excluded_title(title: str) -> bool:
    """Return True if a job title should be skipped (internships, trainee roles, etc.)."""
    return bool(_EXCLUDE_PATTERNS.search(title))
