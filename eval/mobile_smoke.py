"""Real-browser local viewport smoke; run with Playwright and Chromium installed.

Start the app on localhost with AI disabled. Does not contact external providers.
"""

import argparse
import re
from playwright.sync_api import expect, sync_playwright

from ops_copilot.custom import SAMPLE_CSV, SAMPLE_LOGS


def widths(page):
    result = page.evaluate("""() => {
        const main = document.querySelector('[data-testid="stMain"]');
        return {viewport: window.innerWidth, document: document.documentElement.scrollWidth,
                main: main ? main.clientWidth : 0, scroll: main ? main.scrollWidth : 0};
    }""")
    assert result["document"] <= result["viewport"] + 1, result
    assert result["scroll"] <= result["main"] + 1, result
    return result


def wait_for_upload(page, filename):
    page.get_by_text(filename, exact=True).wait_for(timeout=30000)
    # Streamlit displays a file chip before the upload-triggered server rerun finishes.
    expect(page.get_by_test_id("stFileChipIconSpinner")).to_have_count(0, timeout=30000)
    expect(page.get_by_test_id("stStatusWidgetRunningIcon")).to_have_count(0, timeout=30000)
    # Allow the completed widget-state update to reach the browser before another rerun.
    page.wait_for_timeout(600)


def custom_smoke(page, width):
    sidebar = page.get_by_test_id("stSidebar")
    open_button = page.get_by_test_id("stExpandSidebarButton")
    if open_button.is_visible():
        open_button.click()
    sidebar.get_by_text("Custom incident", exact=True).click()
    page.get_by_role("heading", name="Custom incident", exact=True).wait_for(timeout=30000)
    if width < 640:
        collapse = page.get_by_test_id("stSidebarCollapseButton")
        if collapse.is_visible():
            collapse.click()
    page.get_by_role("button", name="Load example incident").click()
    expect(page.get_by_role("textbox", name="Incident title")).to_have_value(
        re.compile("^Checkout"), timeout=30000
    )
    page.get_by_text("Upload log file", exact=True).click()
    page.locator("input[type=file]").set_input_files(
        {"name": "sample.log", "mimeType": "text/plain", "buffer": SAMPLE_LOGS.encode()}
    )
    wait_for_upload(page, "sample.log")
    page.get_by_text("Upload CSV / JSON", exact=True).click()
    page.locator("input[type=file]").nth(1).set_input_files(
        {"name": "metrics.csv", "mimeType": "text/csv", "buffer": SAMPLE_CSV.encode()}
    )
    wait_for_upload(page, "metrics.csv")
    page.get_by_text(
        "I confirm that I am authorized to use these inputs and that they contain no confidential or personal data.",
        exact=True,
    ).click()
    submit = page.get_by_role("button", name="Investigate custom incident")
    expect(submit).to_be_enabled(timeout=30000)
    expect(page.get_by_test_id("stStatusWidgetRunningIcon")).to_have_count(0, timeout=30000)
    submit.click()
    try:
        page.get_by_role("heading", name="Custom incident overview").wait_for(timeout=30000)
    except Exception:
        # Synthetic CI input only, useful to distinguish app validation errors from a UI race.
        print("Custom workflow DOM on failure:\n", page.get_by_test_id("stMain").inner_text(), flush=True)
        raise
    page.get_by_text("Database connection pool saturation", exact=True).wait_for(timeout=30000)
    page.get_by_role("tab", name="Recovery review").click()
    page.get_by_role("button", name="Approve simulation").click()
    page.get_by_text("Reviewer approved the simulated recommendation. No real system was modified.").wait_for(
        timeout=30000
    )
    assert page.get_by_role("button", name="Download incident JSON").is_visible()
    measured = widths(page)
    page.get_by_role("button", name="Clear custom workspace").click()
    page.get_by_text(
        "Enter observations or load the example to begin. No real infrastructure is accessed."
    ).wait_for(timeout=30000)
    expect(page.get_by_role("textbox", name="Incident title")).to_have_value("", timeout=30000)
    expect(page.get_by_role("textbox", name="Sanitized log text (optional)")).to_have_value("", timeout=30000)
    # Confirm re-opening file input does not restore the previous upload.
    page.get_by_text("Upload log file", exact=True).click()
    expect(page.locator("input[type=file]")).to_have_count(1, timeout=30000)
    expect(page.get_by_text("sample.log", exact=True)).to_have_count(0, timeout=30000)
    return measured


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
            practice_widths = widths(page)
            custom_widths = custom_smoke(page, width)
            results.append(
                {
                    "viewport": f"{width}x{height}",
                    "investigation_approval": "pass",
                    "widths": practice_widths,
                    "custom_upload_investigation_review_reset": "pass",
                    "custom_widths": custom_widths,
                }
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
