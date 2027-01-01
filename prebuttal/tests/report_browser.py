"""Read the installed CLI's synthetic reports in a real browser."""

import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check_report(page):
    page.goto(Path("pdf/report.html").resolve().as_uri() + "#full")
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

    page.goto(Path("tex/report.html").resolve().as_uri() + "#full")
    expect(page.get_by_text("too short", exact=False).first).to_be_visible()
    page.get_by_role("link", name="See why the body review is incomplete").click()
    expect(page.get_by_text("Resolve the introduction input issue", exact=False).first).to_be_in_viewport()
    expect(page.locator("[data-expand]")).to_be_disabled()
    expect(page.locator("[data-expand]")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.goto(Path("nested/report.html").resolve().as_uri() + "#full")
    page.get_by_role("button", name="Expand evidence").click()
    expect(page.locator("#intro-advance blockquote").first).to_contain_text(
        "We match the recording budget across environments."
    )
    page.get_by_role("link", name="Audit", exact=True).click()
    expect(page.locator("#audit")).to_contain_text("Only the words visible around redaction markers")
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_contain_text("accepts 1–3 sentences")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.goto(Path("codex/report.html").resolve().as_uri() + "#full")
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
    page.goto(Path("transfer/report.html").resolve().as_uri() + "#full")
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
    page.goto(Path("ordinary/report.html").resolve().as_uri() + "#full")
    original = page.locator("#overview").bounding_box()
    page.goto(Path("reading/report.html").resolve().as_uri() + "#full")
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
    expect(page.locator(".fr-legend span")).to_have_text(["2 questions", "1 assumption", "2 updates"])
    expect(page.locator("nav")).to_be_hidden()
    expect(page.locator("#first-read details, #first-read button, [data-preview]")).to_have_count(0)
    expect(page.locator(".fr-note")).to_have_count(3)
    expect(page.locator("#note-01 .update")).to_have_count(0)
    expect(page.locator("#note-02 .update h4")).to_have_text("Corrected in P03")
    expect(page.locator("#note-03 .related")).to_have_text("Related to 01")
    expect(page.locator("#note-03 .update h4")).to_have_text("Resolved in P05")
    records = json.loads(Path("reading/report.json").read_bytes())["first_read"]["records"]
    assert page.locator(".fr-unit").all_text_contents() == [r["text"] for r in records]
    width = page.viewport_size["width"]
    for label, unit, kind, trigger in (
        ("01", "P01", "question", "unseen recording conditions"),
        ("02", "P02", "assumption", "balance the panel"),
        ("03", "P04", "question", "transfer rate"),
    ):
        passage = page.locator(f'[data-unit="{unit}"]')
        note = page.locator(f"#{unit} #note-{label}.{kind}")
        span = passage.locator(f"#source-{label}.{kind}")
        expect(note).to_be_visible()
        expect(span).to_have_text(trigger)
        expect(span).to_have_attribute("aria-describedby", "note-" + label)
        expect(span.locator(".pin")).to_have_attribute("data-badge", label)
        if width <= 830:
            assert note.bounding_box()["y"] >= passage.bounding_box()["y"] + passage.bounding_box()["height"]
            assert passage.evaluate("p => p.nextElementSibling.className") == "margin-notes"
        else:
            assert note.bounding_box()["x"] >= passage.bounding_box()["x"] + passage.bounding_box()["width"]
            assert passage.evaluate("p => getComputedStyle(p, '::before').whiteSpace") == "nowrap"
            note.hover()
            assert span.evaluate("el => el.classList.contains('focus')")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.locator(".fr-unit").all_text_contents() == [r["text"] for r in records]
    reading.press("ArrowLeft")
    expect(scores).to_be_focused()
    expect(page.locator("#claims h3").first).to_be_visible()
    expect(page.locator("#note-accepted")).to_be_hidden()
    page.get_by_role("button", name="Rubric and evidence").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Audit", exact=True).click()
    expect(page.locator("#audit")).to_contain_text("First Read P05")
    expect(page.locator("#audit")).not_to_contain_text("Editorial review")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.goto(Path("partial/report.html").resolve().as_uri() + "#full")
    page.get_by_role("tab", name="First Read").click()
    expect(page.locator(".fr-status")).to_contain_text("First Read incomplete")
    expect(page.locator(".reader-meta")).to_contain_text("4 of 5 units")
    expect(page.locator(".fr-note")).to_have_count(3)
    expect(page.locator("#note-03 .update")).to_have_count(0)
    expect(page.locator(".fr-legend span")).to_have_text(["2 questions", "1 assumption", "1 update"])


def check_layout(page):
    page.goto(Path("illustrated/report.html").resolve().as_uri() + "#first-read")
    image = page.locator("#P02 .fr-illustration")
    expect(image).to_be_visible()
    assert image.evaluate("el => el.complete && el.naturalWidth === 36")
    expect(page.locator("#first-read math")).to_have_count(4)
    expect(page.locator("#P03 .fr-result")).to_be_visible()
    expect(page.locator("#P04 th").first).to_contain_text("Device & setting")
    expect(page.locator("#P04 tbody tr")).to_have_count(2)
    expect(page.locator("#P04 td")).to_have_count(4)
    expect(page.locator("#P04 td #source-01")).to_have_text("Headset")
    if page.viewport_size["width"] <= 375:
        expect(page.locator("#P04 td").first).to_have_css("display", "grid")
    records = json.loads(Path("illustrated/report.json").read_bytes())["first_read"]["records"]
    assert page.locator(".fr-unit").all_text_contents() == [r["text"] for r in records]
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_long_notes(page):
    page.goto(Path("long-notes/report.html").resolve().as_uri() + "#first-read")
    expect(page.locator(".reader-meta")).to_contain_text("5 of 5 units")
    expect(page.locator("#first-read")).to_be_visible()
    expect(page.locator("#note-02 math msup")).to_have_count(1)
    expect(page.locator("#source-04 math mfrac")).to_have_count(1)
    assert r"$r_i=\frac{m_i}{n_i}$" in page.locator("#source-04").text_content()
    expect(page.locator("#P03 .understanding")).to_contain_text("Revised in P05")
    expect(page.locator("#P02 .fr-note")).to_have_count(2)
    for label in ("02", "03"):
        note = page.locator("#note-" + label)
        text = page.locator("#source-" + label)
        note.evaluate("el => el.scrollIntoView({block: 'center'})")
        if page.viewport_size["width"] > 830:
            expect(text).to_be_in_viewport()
            y = text.bounding_box()["y"] + text.bounding_box()["height"] / 2
            assert abs(y - page.viewport_size["height"] / 2) < page.viewport_size["height"] / 3
    boxes = [note.bounding_box() for note in page.locator(".fr-note").all()]
    assert all(a["y"] + a["height"] <= b["y"] for a, b in zip(boxes, boxes[1:]))
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_reader(page, lang, scheme):
    page.goto(Path("reading/report.html").resolve().as_uri())
    root = page.locator("html")
    expect(root).to_have_attribute("lang", lang)
    expect(root).to_have_attribute("data-theme", scheme)
    expect(root).to_have_attribute("data-mode", "auto")
    expect(page.locator("#desk .task").first).to_be_in_viewport()
    expect(page.locator("#means .meter")).to_have_count(3)
    expect(page.locator("#desk .result blockquote")).to_contain_text("Listeners can verify")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.locator('[data-do="compare"]').click()
    expect(page.locator("[data-group]")).to_have_count(6)
    expect(page.locator("[data-group]:checked")).to_have_count(2)
    page.locator('[data-group="2"]').check()
    expect(page.locator("#plot .meter").first.locator("em")).to_have_count(3)
    page.keyboard.press("Escape")
    expect(page.locator("#means .meter")).to_have_count(4)
    page.locator("#desk .task").first.click()
    expect(page.locator("#rail")).to_contain_text("1 / 3")
    expect(page.locator(".paragraph:has(.marker.chosen) .margin-id")).to_be_in_viewport(ratio=1)
    expect(page.locator(".detail .thought")).to_contain_text("Check the conditions")
    page.locator('[data-do^="evidence-"]').click()
    expect(page.locator("#passages mark")).to_have_text("tested on a single recording environment")
    page.keyboard.press("Escape")
    page.locator("#reviewed").check()
    page.locator('[data-do="draft"]').click()
    page.locator("#draft-text").fill("<em>Temporary edit</em>")
    page.keyboard.press("Escape")
    page.locator('[data-do="next"]').click()
    expect(page.locator("#rail")).to_contain_text("2 / 3")
    expect(page.locator(".paragraph:has(.marker.chosen) .margin-id")).to_be_in_viewport(ratio=1)
    expect(page.locator(".detail")).to_contain_text("B0001")
    page.locator('[data-do="prev"]').click()
    expect(page.locator("#reviewed")).to_be_checked()
    page.locator('[data-do="draft"]').click()
    expect(page.locator("#draft-text")).to_have_value("<em>Temporary edit</em>")
    page.keyboard.press("Escape")

    alternate = "dark" if scheme == "light" else "light"
    page.emulate_media(color_scheme=alternate)
    expect(root).to_have_attribute("data-theme", alternate)
    page.locator('[data-do="help"]').click()
    page.locator('[data-do="mode-light"]').click()
    page.emulate_media(color_scheme="dark")
    expect(root).to_have_attribute("data-theme", "light")
    marker = page.locator(".marker.chosen")
    before = marker.bounding_box()["y"]
    page.locator('[data-do="language"]').click()
    expect(root).to_have_attribute("lang", "en" if lang == "zh-CN" else "zh-CN")
    expect(page.locator("#reviewed")).to_be_checked()
    assert abs(marker.bounding_box()["y"] - before) < 2
    page.reload()
    expect(root).to_have_attribute("data-mode", "light")
    expect(page.locator("#reviewed")).to_be_checked()
    page.locator('[data-do="help"]').click()
    page.locator('[data-do="mode-auto"]').click()
    expect(root).to_have_attribute("data-theme", "dark")
    page.locator('[data-do="language"]').click()
    page.emulate_media(color_scheme=scheme)
    page.locator('a[href="#home"]').last.click()
    page.locator('a[href="#paper"]').click()
    page.locator("#paper-scroll").evaluate("p => p.scrollTop = 0")
    expect(page.locator(".detail")).to_have_count(1)
    assert page.locator(".passage .ink").first.evaluate(
        "el => getComputedStyle(el).backgroundColor !== 'rgba(0, 0, 0, 0)'")
    page.locator("#pin-0").click()
    expect(page.locator(".detail")).to_contain_text("unfamiliar rooms")
    expect(page.locator("#rail")).to_contain_text("1 / 6")
    page.locator('[data-do="next"]').click()
    expect(page.locator(".detail")).to_contain_text("equal numbers of judgments")
    expect(page.locator(".detail")).to_contain_text("The unit of balance is a person.")
    page.locator('[data-do="follow"]').click()
    page.locator("#paper-scroll").evaluate("p => p.scrollTop = p.scrollHeight")
    expect(page.locator(".marker.chosen.revision")).to_have_count(1)
    expect(page.locator("#place")).to_have_text("B0003")
    expect(page.locator(".detail .badge")).to_have_text("3")
    page.locator("#paper-scroll").evaluate("p => p.scrollTop = 0")
    expect(page.locator("#pin-0")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#paper-scroll").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator('#reader-head [data-do="find"]').click()
    page.locator("#find-text").fill("unfamiliar rooms")
    page.locator("#matches button").first.click()
    expect(page.locator("#pin-0")).to_be_in_viewport()
    records = json.loads(Path("reading/report.json").read_bytes())["first_read"]["records"]
    assert page.locator(".passage").all_text_contents()[:5] == [r["text"] for r in records]
    page.emulate_media(media="print")
    expect(page.locator("#reader")).to_be_hidden()
    for selector in ["#overview", "#first-read", "#audit"]:
        expect(page.locator(selector)).to_be_visible()
    page.emulate_media(media="screen")
    page.locator('a[href="#full"]').click()
    expect(page.locator('[data-profile="A"]')).to_be_checked()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check_feedback_languages(page):
    page.goto(Path("both/report.html").resolve().as_uri())
    toggle = page.locator('#reader-head [data-do="language"]')
    expect(page.locator("#desk .result blockquote")).to_have_text("Listeners can verify the results independently.")
    score = page.locator("#desk .total strong").text_content()
    toggle.click()
    expect(page.locator("#desk .result blockquote")).to_have_text("听众可以独立核实结果。")
    expect(page.locator("#desk .task").first).to_contain_text("这项主张适用于哪些条件？")
    expect(page.locator("#desk .total strong")).to_have_text(score)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#desk .task").first.click()
    page.locator("#reviewed").check()
    page.locator('[data-do="draft"]').click()
    page.locator("#draft-text").fill("保留试改")
    page.keyboard.press("Escape")
    expect(page.locator(".detail .thought")).to_have_text("请核对论文中界定的适用条件。")
    before = page.locator(".marker.chosen").bounding_box()["y"]
    toggle.click()
    expect(page.locator(".detail .thought")).to_have_text("Check the conditions defined in the manuscript.")
    assert abs(page.locator(".marker.chosen").bounding_box()["y"] - before) < 2
    expect(page.locator("#reviewed")).to_be_checked()
    page.locator('[data-do="draft"]').click()
    expect(page.locator("#draft-text")).to_have_value("保留试改")
    page.keyboard.press("Escape")
    page.locator('[data-do^="evidence-"]').click()
    expect(page.locator("#passages mark")).to_have_text("tested on a single recording environment")
    page.keyboard.press("Escape")
    toggle.click()
    page.locator('#reader-head [data-do="find"]').click()
    page.locator("#find-text").fill("听众人数")
    page.locator("#matches button").first.click()
    expect(page.locator(".detail .thought")).to_have_text("我原以为各地点的判断次数相同。")
    expect(page.locator(".detail .update-row p")).to_have_text("各地点保持一致的是听众人数。")
    expect(page.locator(".detail .update-row button")).to_have_text("已纠正 · P03")
    expect(page.locator("#unit-1 .ink").first).to_have_text("balance the panel")
    toggle.click()
    expect(page.locator(".detail .update-row p")).to_have_text("The unit of balance is a person.")
    expect(page.locator(".detail .update-row button")).to_have_text("Corrected in P03")
    page.locator('a[href="#full"]').first.click()
    toggle.click()
    expect(page.locator("#reads-support")).to_contain_text("引言说明了研究对象和测量方式。")
    expect(page.locator("#reads-support")).to_contain_text("评分理由")
    expect(page.locator("#reads-support")).not_to_contain_text("The introduction specifies")
    expect(page.locator("#target-1 summary")).to_contain_text("这项比较涵盖多个录音环境。")
    expect(page.locator(".clear-entry .risk-action")).to_contain_text("请核对论文中界定的适用条件。")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.emulate_media(media="print")
    expect(page.locator("#note-02")).to_contain_text("我原以为各地点的判断次数相同。")
    page.emulate_media(media="screen")
    page.goto(Path("zh/report.html").resolve().as_uri())
    toggle.click()
    expect(page.locator("#desk .result blockquote")).to_have_text("听众可以独立核实结果。")
    expect(page.locator("#desk .task").first).to_contain_text("这项主张适用于哪些条件？")


def check_shared_passage(page):
    page.goto(Path("long-notes/report.html").resolve().as_uri() + "#paper")
    shared = page.locator(".ink .ink.revision").first
    expect(shared).to_have_text("test for speech quality")
    shared.click()
    expect(page.locator("#stream .detail")).to_have_count(2)
    expect(page.locator(".marker.chosen")).to_have_count(2)
    page.locator("#unit-0 .marker.revision").click()
    expect(page.locator(".detail")).to_have_count(1)
    expect(page.locator(".detail")).to_contain_text("Which conditions")
    page.locator("#unit-0 .marker.question").click()
    expect(page.locator(".detail")).to_have_count(1)
    expect(page.locator(".detail")).to_contain_text("unfamiliar rooms")
    page.goto(Path("illustrated/report.html").resolve().as_uri() + "#paper")
    expect(page.locator(".passage math")).to_have_count(3)
    expect(page.locator(".passage .fr-illustration")).to_have_count(1)
    expect(page.locator(".passage td .ink")).to_have_text("Headset")
    page.locator(".passage td .ink").click()
    expect(page.locator("#stream math")).to_have_count(1)
    page.goto(Path("partial/report.html").resolve().as_uri())
    expect(page.locator('#desk a[href="#first-read"]')).to_contain_text("4 of 5")
    page.goto(Path("ordinary/report.html").resolve().as_uri() + "#paper")
    expect(page.locator(".paper-title").first).to_contain_text("Introduction excerpts")
    page.goto(Path("tex/report.html").resolve().as_uri())
    expect(page.locator("#desk .total")).to_contain_text("too short")
    expect(page.locator("#desk .task")).to_have_count(0)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        for width, height in [(1600, 950), (1280, 900), (831, 740), (768, 1024), (375, 812), (320, 640)]:
            page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
            errors = []
            page.on("pageerror", lambda error, log=errors: log.append(str(error)))
            check_report(page)
            check_read_comparison(page)
            check_first_read(page)
            check_layout(page)
            check_long_notes(page)
            assert not errors, errors
            print(f"Passed at {width}x{height}. Checked navigation, read comparisons, evidence, First Read notes, costs and recovery.")
            page.close()
        for width, height in [(1366, 900), (390, 844), (320, 640)]:
            for lang in ["en", "zh-CN"]:
                for scheme in ["light", "dark"]:
                    page = browser.new_page(viewport={"width": width, "height": height}, offline=True,
                                            locale=lang, color_scheme=scheme)
                    errors = []
                    page.on("pageerror", lambda error, log=errors: log.append(str(error)))
                    check_reader(page, lang, scheme)
                    if lang == "en" and scheme == "light":
                        check_shared_passage(page)
                        check_feedback_languages(page)
                    assert not errors, errors
                    print(f"Reader passed at {width}x{height}, {lang}, {scheme}.")
                    page.close()
        page = browser.new_page(offline=True, java_script_enabled=False)
        page.goto(Path("reading/report.html").resolve().as_uri())
        expect(page.locator("#overview")).to_be_visible()
        expect(page.locator("#first-read")).to_be_visible()
        expect(page.locator("#note-02")).to_contain_text("a person")
        page.close()
        browser.close()


if __name__ == "__main__":
    main()
