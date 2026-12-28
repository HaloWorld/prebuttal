"""Read the installed CLI's synthetic reports in a real browser."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check_report(page):
    page.goto(Path("pdf/report.html").resolve().as_uri())
    expect(page.locator("header.mast .caption")).to_contain_text("Introduction protocol en-v1")
    expect(page.locator("#overview")).to_contain_text("English scoring prompt has not been validated")
    expect(page.get_by_role("heading", name="What to check first")).to_be_visible()
    nav_links = page.locator("nav a").all()
    assert len({link.bounding_box()["y"] for link in nav_links}) == 1
    expect(page.get_by_text("Weakest area", exact=True)).to_have_count(0)
    claims = page.locator("#claims > summary")
    y = claims.bounding_box()["y"]
    claims.click()
    assert abs(claims.bounding_box()["y"] - y) < 1
    expect(page.locator("#claims h3").first).to_contain_text("Selected separately")
    page.locator("#target-1 summary").click()
    expect(page.locator("#target-1 blockquote")).to_contain_text("listening test for speech quality")
    claims.click()
    page.locator("#scores summary").click()
    accepted = page.get_by_role("checkbox", name="Accepted", exact=True)
    accepted.uncheck()
    expect(page.locator("#note-accepted")).to_be_hidden()
    accepted.check()
    expect(page.locator("#note-accepted")).to_be_visible()
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    expect(page.get_by_role("dialog")).to_contain_text("English scoring instructions")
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

    # A reader arriving from another report should see the evidence for a
    # positive finding immediately, including the nested disclosure.
    page.goto("about:blank")
    page.goto(Path("pdf/report.html").resolve().as_uri() + "#risk-comparators_cost-1")
    kept = page.locator("#risk-comparators_cost-1")
    expect(kept).to_be_in_viewport()
    expect(kept.locator(".risk-action")).to_be_visible()
    expect(kept.locator("blockquote").first).to_be_visible()

    page.goto(Path("tex/report.html").resolve().as_uri())
    expect(page.get_by_text("too short", exact=False).first).to_be_visible()
    page.get_by_role("link", name="See why the body review is incomplete").click()
    expect(page.get_by_text("Resolve the introduction input issue", exact=False).first).to_be_in_viewport()
    expect(page.locator("[data-expand]")).to_be_disabled()
    expect(page.locator("[data-expand]")).to_be_hidden()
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

    page.goto(Path("codex/report.html").resolve().as_uri())
    expect(page.locator("header.mast .caption")).to_contain_text("Codex CLI")
    first = page.locator("#priorities li a").first
    target = page.locator(first.get_attribute("href"))
    first.click()
    expect(target.locator("blockquote")).to_contain_text("tested on a single recording environment")
    page.get_by_role("link", name="Audit", exact=True).click()
    audit = page.locator("#audit")
    expect(audit).to_contain_text("API pricing does not apply")
    total = audit.get_by_role("row").filter(has_text="New Codex usage reported")
    expect(total).to_contain_text("600 (cache reads 42, writes 18)")
    expect(total).to_contain_text("150")
    expect(audit).not_to_contain_text("$")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_read_comparison(page):
    page.goto(Path("transfer/report.html").resolve().as_uri())
    score = page.locator("#scores")
    expect(score.locator("summary")).to_contain_text("Introduction mean (4 valid reads)")
    expect(score.locator(".standing")).to_be_hidden()
    score.locator("summary").click()
    expect(score.locator(".standing")).to_contain_text(
        "In the historical sample, 211 of 254 accepted papers scored below this mean."
    )
    expect(score.locator(".standing")).to_contain_text("one read, scored in half-point steps")
    expect(page.locator(".read-comparison")).to_have_count(4)
    page.get_by_role("link", name="Check intro sources").click()
    support = page.locator("#intro-support")
    expect(support).to_be_in_viewport()
    expect(support.locator(".citations")).to_contain_text("We did not test noisy rooms.")
    expect(support.locator(".citations blockquote").first).to_be_visible()
    expect(support.locator(".action")).to_contain_text("Limit the transfer claim to the two quiet rooms tested.")
    expect(support.locator(".boundary-warning")).to_contain_text("3.5 / 2.5 / 3 / 2.5")
    grading = support.locator(".grading")
    grading.locator("summary").click()
    expect(grading.locator("li.current b")).to_have_text("3")
    expect(grading.locator("li.current span")).to_contain_text("The scope, matching comparison")
    grading.locator("summary").click()
    drawer = support.locator(".read-comparison")
    headings = drawer.get_by_role("heading", level=4)
    expect(drawer.locator(".edit").first).to_be_hidden()
    expect(support.locator(".citations blockquote")).to_have_count(3)
    page.get_by_role("link", name="③ Evidence · 2.5–3.5 / 4").click()
    expect(drawer.locator(":scope > summary")).to_be_in_viewport()
    assert drawer.bounding_box()["y"] >= page.locator("nav").bounding_box()["height"] - 1
    expect(headings).to_have_text([
        "Read 1 · 3.5 / 4", "Read 2 · 2.5 / 4", "Read 3 · 3 / 4 · Representative", "Read 4 · 2.5 / 4"
    ])
    expect(drawer.get_by_text("Both tests used quiet rooms.")).to_be_hidden()
    expect(drawer.locator(".edit")).to_have_count(4)
    drawer.locator("details summary").nth(1).press("Enter")
    drawer.locator("details summary").nth(3).click()
    expect(drawer.get_by_text("Both tests used quiet rooms.")).to_be_visible()
    expect(drawer.get_by_text("Two rooms give limited coverage.")).to_be_visible()
    passage = support.locator(".citations figure").filter(has_text="I0003")
    expect(passage.locator("blockquote")).to_have_text("We did not test noisy rooms.")
    expect(passage.locator("figcaption")).to_contain_text("Reads 2, 3")
    support.locator(".citations summary").click()
    expect(passage).to_be_hidden()
    drawer.locator("details").nth(1).get_by_role("link", name="I0003", exact=True).click()
    expect(passage).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_role("button", name="Expand evidence").click()
    expect(passage).to_be_visible()
    page.get_by_role("button", name="Collapse evidence").click()
    expect(passage).to_be_hidden()
    drawer.locator(":scope > summary").press("Enter")
    expect(passage).to_be_hidden()
    drawer.locator("details summary").nth(1).press("Enter")
    drawer.locator("details").nth(1).get_by_role("link", name="I0003", exact=True).click()
    expect(passage).to_be_visible()


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        for width, height in [(1600, 950), (1280, 900), (768, 1024), (375, 812), (320, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            errors = []
            page.on("pageerror", lambda error, log=errors: log.append(str(error)))
            check_report(page)
            check_read_comparison(page)
            assert not errors, errors
            print(f"Passed at {width}x{height}. Checked navigation, read comparisons, evidence, costs and recovery.")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
