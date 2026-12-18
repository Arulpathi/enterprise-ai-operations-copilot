"""Optional real-browser local viewport smoke; run with Playwright and Chromium installed.

Start the app on localhost with AI disabled. Does not contact external providers.
"""

import argparse
from playwright.sync_api import sync_playwright


def smoke(url: str, executable: str | None):
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, args=["--no-sandbox"])
        for width, height in [(390, 844), (1280, 900)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto(url, wait_until="domcontentloaded")
            page.get_by_role("button", name="Investigate incident").wait_for(timeout=30000)
            page.get_by_role("button", name="Investigate incident").click()
            page.get_by_role("heading", name="Incident overview").wait_for(timeout=30000)
            page.get_by_role("tab", name="Recovery review").click()
            page.get_by_role("button", name="Approve simulation").click()
            page.get_by_text(
                "Reviewer approved the simulated recommendation. No real system was modified."
            ).wait_for(timeout=30000)
            assert not page.get_by_role("button", name="Approve simulation").is_enabled()
            assert page.get_by_role("button", name="Download incident JSON").is_visible()
            widths = page.evaluate("""() => {
                const main = document.querySelector('[data-testid="stMain"]');
                return {viewport: window.innerWidth, document: document.documentElement.scrollWidth,
                        main: main ? main.clientWidth : 0, scroll: main ? main.scrollWidth : 0};
            }""")
            assert widths["document"] <= widths["viewport"] + 1, widths
            assert widths["scroll"] <= widths["main"] + 1, widths
            results.append(
                {"viewport": f"{width}x{height}", "investigation_approval": "pass", "widths": widths}
            )
            page.close()
        browser.close()
    return results


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8501")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    print(json.dumps(smoke(args.url, args.chromium), indent=2))
