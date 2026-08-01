"""Download Tatoeba jpn-eng sentence pairs into data/ for build_db.py.

The export is an async job queued by the UI and tied to the browser session,
so this drives the actual page in a browser.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

DEST = Path("data/jpn-eng.tsv")


def select_language(scope, field_name, language_name):
    scope.locator(f"language-dropdown[name={field_name}] input[type=text]").fill(language_name)
    scope.page.get_by_role("option", name=language_name, exact=True).click()


def main():
    DEST.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.goto("https://tatoeba.org/en/downloads", wait_until="networkidle")
        page.get_by_role("button", name="Sentence pairs").click()

        scope = page.locator("#custom-export")
        select_language(scope, "from", "Japanese")
        select_language(scope, "to", "English")

        with page.expect_download(timeout=180_000) as download_info:
            page.get_by_role("button", name="Download sentence pairs").click()
        download_info.value.save_as(DEST)

        browser.close()
    print(f"saved {DEST}")


if __name__ == "__main__":
    main()
