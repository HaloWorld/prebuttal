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


def check_first_read(page):
    page.goto(Path("ordinary/report.html").resolve().as_uri())
    original = page.locator("#overview").bounding_box()
    page.goto(Path("reading/report.html").resolve().as_uri())
    overview = page.locator("#overview").bounding_box()
    assert (overview["x"], overview["width"]) == (original["x"], original["width"])
    scores = page.get_by_role("tab", name="Introduction score")
    reading = page.get_by_role("tab", name="First Read")
    expect(scores).to_have_attribute("aria-selected", "true")

    def header_layout():
        return [element.bounding_box() for element in page.locator(
            ".mast, .mast h1, .mast .caption, [role=tablist], [role=tab]"
        ).all()]

    initial = header_layout()
    reading.click()
    expect(page.locator("#first-read")).to_be_visible()
    assert header_layout() == initial
    scores.click()
    assert header_layout() == initial
    scores.press("ArrowRight")
    expect(reading).to_be_focused()
    assert header_layout() == initial
    reading.press("ArrowLeft")
    assert header_layout() == initial

    page.locator("#claims > summary").click()
    page.locator("#scores summary").click()
    page.get_by_role("checkbox", name="Accepted", exact=True).uncheck()
    reading.click()
    legend = page.locator(".fr-legend span")
    expect(legend).to_have_text(["Edit range", "Flagged text"])
    expect(legend.first).to_have_css("text-decoration-line", "underline")
    expect(legend.last).to_have_css("background-color", "rgb(255, 237, 187)")
    expect(page.locator("nav")).to_be_hidden()
    expect(page.locator("#first-read details")).to_have_count(0)
    expect(page.locator(".fr-note")).to_have_count(2)
    expect(page.locator(".fr-note").first).to_contain_text("Results · B0002")
    expect(page.locator(".fr-note").first).to_contain_text("No resolution recorded")
    expect(page.locator(".fr-note").last).to_contain_text("Resolved · P05")
    expect(page.locator(".fr-note").last).to_contain_text("agreement across microphones")
    width = page.viewport_size["width"]
    for label, unit, original, trigger, extra in (
        ("01", "P01", "under unseen recording conditions", "unseen recording conditions",
         "in a single recording environment"),
        ("02", "P04", "a transfer rate for unseen conditions", "transfer rate", "across microphones"),
    ):
        passage = page.locator(f'[data-unit="{unit}"]')
        note = page.locator("#fr-note-" + label)
        span = passage.locator("#range-" + label)
        expect(span).to_have_text(original)
        expect(span).to_have_css("text-decoration-line", "underline")
        expect(span.locator("mark")).to_have_text(trigger)
        expect(span.locator("mark")).to_have_css("background-color", "rgb(255, 237, 187)")
        expect(span).to_have_attribute("aria-describedby", "fr-note-" + label)
        before = passage.inner_text()
        if width <= 830:
            assert note.bounding_box()["y"] >= passage.bounding_box()["y"] + passage.bounding_box()["height"]
            assert passage.evaluate("p => p.nextElementSibling.tagName") == "ASIDE"
        else:
            assert note.bounding_box()["x"] >= passage.bounding_box()["x"] + passage.bounding_box()["width"]
            assert passage.evaluate("p => getComputedStyle(p, '::before').whiteSpace") == "nowrap"
        note.get_by_role("button", name="Preview edit " + str(int(label))).click()
        expect(span.locator("mark")).to_have_text(extra)
        expect(span.locator("mark")).to_have_css("background-color", "rgb(214, 239, 230)")
        expect(span).to_have_text(note.locator(".fr-wording").inner_text())
        assert extra in passage.inner_text()
        note.get_by_role("button", name="Restore original " + str(int(label))).click()
        assert passage.inner_text() == before
        expect(span.locator("mark")).to_have_text(trigger)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    first, last = (note.bounding_box() for note in page.locator(".fr-note").all())
    assert first["y"] + first["height"] < last["y"]
    reading.press("ArrowLeft")
    expect(scores).to_be_focused()
    expect(page.locator("#claims h3").first).to_be_visible()
    expect(page.locator("#note-accepted")).to_be_hidden()
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Audit", exact=True).click()
    expect(page.locator("#audit")).to_contain_text("First Read P05")
    expect(page.locator("#audit")).to_contain_text("Editorial review")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.goto(Path("partial/report.html").resolve().as_uri())
    page.get_by_role("tab", name="First Read").click()
    expect(page.locator(".fr-status")).to_contain_text("First Read withheld")
    expect(page.locator(".fr-limit")).to_contain_text("No full-paper verification")
    expect(page.locator(".fr-note")).to_have_count(0)


def check_long_notes(page):
    page.goto(Path("long-notes/report.html").resolve().as_uri())
    page.get_by_role("tab", name="First Read").click()
    expect(page.locator(".fr-coverage")).to_contain_text("5 of 5 introduction units")
    note = page.locator("#fr-note-02")
    text = page.locator("#range-02")
    expect(note.locator("math msup")).to_have_count(1)
    original = text.text_content()
    assert r"$r_i=\frac{m_i}{n_i}$" in original
    for action in ("Preview edit 2", "Restore original 2"):
        note.evaluate("el => el.scrollIntoView({block: 'center'})")
        if page.viewport_size["width"] > 830:
            expect(text.locator("mark").first).to_be_in_viewport()
            y = text.bounding_box()["y"] + text.bounding_box()["height"] / 2
            assert abs(y - page.viewport_size["height"] / 2) < page.viewport_size["height"] / 3
        expect(text.locator("math mfrac")).to_have_count(1)
        note.get_by_role("button", name=action).click()
    assert text.text_content() == original
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        for width, height in [(1600, 950), (1280, 900), (768, 1024), (375, 812), (320, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            errors = []
            page.on("pageerror", lambda error, log=errors: log.append(str(error)))
            check_report(page)
            check_read_comparison(page)
            check_first_read(page)
            check_long_notes(page)
            assert not errors, errors
            print(f"Passed at {width}x{height}. Checked navigation, read comparisons, evidence, First Read previews, costs and recovery.")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
