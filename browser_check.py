"""Browser integration checks. Run with Playwright and a local Chrome installation."""
from pathlib import Path
import json
import subprocess
import sys
from playwright.sync_api import sync_playwright, expect
from preview import traces


def check(page, records, live):
    options = page.locator("#examples")
    expect(options.locator("option")).to_have_count(len(records))
    for question, response in records.items():
        options.select_option(label=question)
        expect(page.locator(".answer").first).to_have_text(response["answer"])
        expect(page.locator(".source")).to_have_count(len(response["evidence"]))
        page.locator("summary").click()
        trace = json.loads(page.locator("details pre").inner_text())
        assert trace == response["trace"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if live:
        page.locator("input").fill(next(iter(records)))
        page.locator("button").click()
        expect(page.locator(".answer").first).to_have_text(next(iter(records.values()))["answer"])


def main():
    root = Path(__file__).resolve().parent
    records = traces()
    errors = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((root / "index.html").as_uri())
        check(page, records, False)
        page.set_viewport_size({"width": 1440, "height": 900})
        with subprocess.Popen([sys.executable, "app.py", "serve", "--port", "0"],
                              stdout=subprocess.PIPE, text=True, cwd=root) as process:
            try:
                url = process.stdout.readline().strip().split()[-1]
                assert url.startswith("http://127.0.0.1:")
                page.goto(url)
                check(page, records, True)
            finally:
                process.terminate()
                process.wait(timeout=10)
        browser.close()
    assert not errors, errors


if __name__ == "__main__":
    main()
