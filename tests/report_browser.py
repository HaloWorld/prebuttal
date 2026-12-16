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


def check_read_comparison(page):
    page.goto(Path("transfer/report.html").resolve().as_uri())
    expect(page.locator(".score-head")).to_contain_text("Introduction mean (4 valid reads)")
    expect(page.locator(".standing")).to_have_text(
        "In the historical sample, 211 of 254 accepted papers scored below this mean."
    )
    expect(page.locator(".hero-score .standing-note")).to_contain_text("one read, scored in half-point steps")
    expect(page.locator(".read-comparison")).to_have_count(1)
    support = page.locator("#intro-support")
    expect(support.locator(".action")).to_contain_text("Limit the transfer claim to the two quiet rooms tested.")
    expect(support.locator(".boundary-warning")).to_contain_text("3.5 / 2.5 / 3 / 2.5")
    drawer = support.locator(".read-comparison")
    headings = drawer.get_by_role("heading", level=4)
    expect(drawer.locator("blockquote").first).to_be_hidden()
    page.get_by_role("link", name="③ Evidence · 2.5–3.5 / 4").click()
    expect(drawer.locator("summary")).to_be_in_viewport()
    assert drawer.bounding_box()["y"] >= page.locator("nav").bounding_box()["height"] - 1
    expect(headings).to_have_text([
        "Read 1 · 3.5 / 4", "Read 2 · 2.5 / 4", "Read 3 · 3 / 4 · Representative", "Read 4 · 2.5 / 4"
    ])
    expect(drawer.get_by_text("Both tests used quiet rooms.")).to_be_visible()
    expect(drawer.get_by_text("Two rooms give limited coverage.")).to_be_visible()
    passage = drawer.locator("figure").filter(has_text="I0003").first
    expect(passage.locator("blockquote")).to_have_text("We did not test noisy rooms.")
    passage.scroll_into_view_if_needed()
    expect(passage).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_role("button", name="Expand evidence").click()
    expect(passage).to_be_visible()
    page.get_by_role("button", name="Collapse evidence").click()
    expect(passage).to_be_hidden()
    drawer.locator("summary").press("Enter")
    expect(passage).to_be_visible()


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        for width, height in [(1280, 900), (375, 812), (320, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            check_report(page)
            check_read_comparison(page)
            assert not errors, errors
            print(f"Passed at {width}x{height}. Checked navigation, read comparisons, evidence, costs and recovery.")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
