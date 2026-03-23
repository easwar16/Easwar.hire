"""One-time manual LinkedIn login to save session cookies.

Opens a visible browser window for you to log in manually.
After login, cookies are saved so the scraper can reuse them.

Usage:
    python scraper/save_session.py
"""

import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COOKIE_FILE = PROJECT_ROOT / "linkedin_cookies.json"


def save_session():
    print("Opening LinkedIn login page in a visible browser...")
    print("Log in manually (handle any CAPTCHAs or verifications).")
    print("Once you see the LinkedIn feed, press Enter here.\n")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()
        page.goto("https://www.linkedin.com/login")

        input(">>> Press Enter after you've logged in successfully...")

        # Verify we're logged in
        current_url = page.url
        if "/feed" in current_url or "/jobs" in current_url or "linkedin.com" in current_url:
            context.storage_state(path=str(COOKIE_FILE))
            print(f"\nSession cookies saved to: {COOKIE_FILE}")
            print("The scraper will now use these cookies automatically.")
        else:
            print(f"\nWarning: Current URL is {current_url}")
            print("You may not be logged in. Try again.")

        browser.close()


if __name__ == "__main__":
    save_session()
