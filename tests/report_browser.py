"""Read the installed CLI's synthetic reports in a real browser."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check_report(page):
    page.goto(Path("pdf/report.html").resolve().as_uri())
    expect(page.get_by_role("heading", name="What to check first")).to_be_visible()
    expect(page.get_by_text("Weakest area", exact=True)).to_have_count(0)
    accepted = page.get_by_role("checkbox", name="Accepted", exact=True)
    accepted.uncheck()
    expect(page.locator("#note-accepted")).to_be_hidden()
    accepted.check()
    expect(page.locator("#note-accepted")).to_be_visible()
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden()

    first = page.locator("#priorities li a").first
    target = page.locator(first.get_attribute("href"))
    first.click()
    expect(target).to_be_in_viewport()
    assert target.bounding_box()["y"] >= page.locator("nav").bounding_box()["height"] - 1
    expect(target.get_by_text("What to check", exact=True)).to_be_visible()
    expect(target.locator("blockquote")).to_contain_text("tested on a single recording environment")
    page.get_by_role("button", name="Expand evidence").click()
    expect(page.locator("#intro-advance blockquote").first).to_be_visible()
    page.get_by_role("button", name="Collapse evidence").click()
    expect(page.locator("#intro-advance blockquote").first).to_be_hidden()
    page.get_by_role("link", name="Audit", exact=True).click()
    expect(page.get_by_role("row").filter(has_text="New charges this run")).to_contain_text("$0.00")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.goto(Path("tex/report.html").resolve().as_uri())
    expect(page.get_by_text("too short", exact=False).first).to_be_visible()
    page.get_by_role("link", name="See why the body review is incomplete").click()
    expect(page.get_by_text("Resolve the introduction input issue", exact=False).first).to_be_in_viewport()
    expect(page.get_by_role("button", name="Expand evidence")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.goto(Path("nested/report.html").resolve().as_uri())
    page.get_by_role("button", name="Expand evidence").click()
    expect(page.locator("#intro-advance blockquote").first).to_contain_text(
        "We match the recording budget across environments."
    )
    page.get_by_role("link", name="Audit", exact=True).click()
    expect(page.locator("#audit")).to_contain_text("Only the words visible around redaction markers")
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_contain_text("accepts 1–3 sentences")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        for width, height in [(1280, 900), (375, 812), (320, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            check_report(page)
            assert not errors, errors
            print(f"Passed at {width}x{height}. Checked navigation, evidence, costs and recovery.")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
