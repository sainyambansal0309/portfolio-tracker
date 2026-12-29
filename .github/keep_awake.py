"""Open the live Jarvis site in a real browser, and wake it up if it's asleep.

GitHub runs this every 6 hours (see .github/workflows/keep-awake.yml).
If the site isn't up at the end, the run fails and GitHub emails the owner.
"""

import os
import sys
import time

from playwright.sync_api import Error, sync_playwright

URL = os.environ.get("APP_URL", "https://jarvis-sainyam.streamlit.app")
WAKE_BUTTON = "get this app back up"
READY_TEXT = "Continue with Google"  # a button on the landing page
WAIT_SECONDS = int(os.environ.get("WAIT_SECONDS", "300"))


def button_showing(page, text: str):
    """Find a visible button in the page or any frame inside it (Streamlit uses a frame)."""
    for frame in page.frames:
        try:
            button = frame.get_by_role("button", name=text).first
            if button.is_visible():
                return button
        except Error:
            pass  # the frame was reloading; we look again in a few seconds
    return None


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL"))
        page = browser.new_page()
        page.goto(URL, timeout=90_000, wait_until="domcontentloaded")

        clicked = False
        deadline = time.time() + WAIT_SECONDS
        while time.time() < deadline:
            if button_showing(page, READY_TEXT):
                page.wait_for_timeout(5_000)  # stay a moment, so it counts as a visit
                print("Jarvis was asleep, now awake." if clicked else "Jarvis is awake.")
                browser.close()
                return 0
            wake = button_showing(page, WAKE_BUTTON)
            if wake and not clicked:
                print("Asleep. Pressing the wake-up button...")
                try:
                    wake.click(timeout=10_000)
                    clicked = True
                except Error:
                    pass  # try again on the next round
            page.wait_for_timeout(3_000)

        print(f"Jarvis did not open within {WAIT_SECONDS} seconds.")
        browser.close()
        return 1


if __name__ == "__main__":
    sys.exit(main())
