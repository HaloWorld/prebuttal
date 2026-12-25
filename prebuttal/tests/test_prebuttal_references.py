"""Offline author-facing comparisons, calibration and local evidence controls."""

import json
import re
from copy import deepcopy
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import pytest

from docs.examples.reproduce import sample
from prebuttal import references
from prebuttal.batch import BATCH
from prebuttal.model import AXES, INTRO
from prebuttal.reader import author_request
from prebuttal.render import (
    citation_text,
    delta_text,
    finding_text,
    html_report,
    markdown,
    split_title,
    standards,
    target_numbers,
    top_three,
)


def test_measured_populations_and_ties():
    data = json.loads(references.PROFILE_PATH.read_bytes())
    profiles = {p["id"]: p for p in references.read_profiles()}
    assert {k: p["n"] for k, p in profiles.items()} == {
        "accepted": 254,
        "rejected": 78,
        "A": 27,
        "B": 29,
        "C": 29,
        "outside": 28,
    }
    assert {p["id"] for p in profiles.values() if p["default_on"]} == {
        "accepted",
        "rejected",
    }
    for p in profiles.values():
        h = p["total_histogram"]
        assert sum(h) == p["n"] and sum(i * n / 2 for i, n in enumerate(h)) / p[
            "n"
        ] == pytest.approx(p["total_mean"], abs=1e-6)
        assert sum(p["dims"]) == pytest.approx(p["total_mean"], abs=3e-6)
    accepted = profiles["accepted"]
    assert references.standing(0, accepted)[0] == 0
    below, tied, n = references.standing(9.5, accepted)
    assert below < 0.9 * n <= below + tied and accepted["total_quantiles"]["90"] == 9.5
    receipt = data["dev_measurement"]
    assert receipt["attempted"] == 120
    assert all(sum(grade.values()) == 30 for grade in receipt["by_group"].values())
    assert BATCH.cost(receipt["usage"]) == Decimal(receipt["usd"])


def test_extra_profile_needs_only_configuration(tmp_path, monkeypatch):
    data = json.loads(references.PROFILE_PATH.read_bytes())
    extra = {
        **data["profiles"][2],
        "id": "added-profile",
        "label": "追加参考 <实例>",
        "source_note": "本地 <测试> | *实测*",
        "model": "reader<2>|v",
        "default_on": False,
    }
    extra.pop("total_histogram")
    extra.pop("total_quantiles")
    data["profiles"].append(extra)
    data["profiles"][0]["source_note"] = "单独提供的录用稿来源 <甲>"
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(references, "PROFILE_PATH", path)
    rendered = html_report(sample("6a0e7009"))
    assert (
        'data-profile="added-profile"' in rendered
        and 'id="line-added-profile" class="ref-layer" hidden' in rendered
    )
    assert (
        'id="note-added-profile" hidden' in rendered
        and "追加参考 &lt;实例&gt;" in rendered
    )
    dialog = rendered.split('<dialog id="standards"')[1].split("</dialog>")[0]
    folded = markdown(sample("6a0e7009")).split("<summary>Rubric and evidence</summary>")[1]
    assert '<th scope="col">Model</th>' in dialog
    assert "| Reference group | Scored papers | Mean total | Model | Source |" in folded
    assert "reader&lt;2&gt;|v" in dialog and r"reader&lt;2&gt;\|v" in folded
    assert "本地 &lt;测试&gt; | *实测*" in dialog and r"本地 &lt;测试&gt; \| \*实测\*" in folded
    for output in (dialog, folded):
        assert "单独提供的录用稿来源 &lt;甲&gt;" in output
    data["profiles"][-1]["id"] = 'bad" onclick="alert(1)'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        references.read_profiles()


class Elements(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


def highlighted_bar_labels(markup):
    figures = re.findall(r'<figure class="evidence-chart">.*?</figure>', markup, re.S)
    return [
        re.findall(r'<div class="bar-row active"><span class="bar-label">([^<]*)</span>', figure)
        for figure in figures
    ]


def unescape_parentheses(markdown_text):
    return markdown_text.replace(r"\(", "(").replace(r"\)", ")")


def test_methodology_sections_and_reader_steps_match_across_formats():
    profiles = references.read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    h, m = (standards(profiles, accepted, md=md) for md in (False, True))
    m = unescape_parentheses(m)
    sections = ["1. What the review measures", "2. How the review works", "3. What the studies found", "4. Limits and interpretation"]
    assert re.findall(r"<h3>(.*?)</h3>", h) == re.findall(r"^### (.+)$", m, re.M) == sections
    evidence_h = h.split("<h3>" + sections[2] + "</h3>")[1].split("<h3>")[0]
    evidence_m = m.split("### " + sections[2])[1].split("\n### ")[0]
    subheads = ["Ranking accepted and rejected submissions", "Comparing reference groups", "Checking whether citations support judgments"]
    assert re.findall(r"<h4\b[^>]*>(.*?)</h4>", evidence_h) == re.findall(r"^#### (.+)$", evidence_m, re.M) == subheads

    config = author_request("v1", {"introduction": {}})["body"]
    required = [
        ("front-page names and affiliations", "acknowledgments and references", "email addresses and project links", "I for introduction, B for body", "recognizes the specific paper", "abstains", "missing"),
        (config["model"], config["reasoning"]["effort"], "English scoring instructions", "without seeing the body", "central claim", "reservations", "selects passages, explains each judgment and assigns a score", "SOTA"),
        ("1–3 claims", "each linked to a passage", "without seeing the introduction score"),
        ("unique, verbatim span", "character offsets", "repeated whole introduction passages", "redaction markers",
         "Body quotations cannot", "accepts 1–3 sentences", "600 characters", "claim scope", "2 or above, a result citation",
         "excerpt IDs", "withheld module includes a reason", "introduction fails input checks"),
    ]
    steps_h = h.split('<ol class="method-steps">')[1].split("</ol>")[0]
    items = re.findall(r"<li>(.*?)</li>", steps_h)
    steps = re.findall(r"^(\d+)\. \*\*(.+?)\*\* (.+)$", m, re.M)
    assert len(items) == len(steps) == len(required)
    for i, (item, (number, label, text), facts) in enumerate(zip(items, steps, required, strict=True), 1):
        assert number == str(i) and "".join(Elements(item).text) == label + " " + text
        assert all(fact in label + text for fact in facts)
    for output in (h, m):
        assert all(name in output for name in (*AXES.values(), "High risk / Minor issue / External detail / No clear gap"))
        assert all(name in output for name in ("① Advance", "② Mechanism", "③ Evidence", "④ Impact", "8/16", "Scoring criteria (0–4)"))


def test_standards_figures_references_and_limits_agree_across_formats():
    profiles = references.read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    h, m = (standards(profiles, accepted, md=md) for md in (False, True))
    m = unescape_parentheses(m)
    tags = Elements(h).tags
    assert sum(tag == "figure" and a.get("class") == "evidence-chart" for tag, a in tags) == 2
    assert sum(tag == "figcaption" for tag, _ in tags) == 2
    assert highlighted_bar_labels(h) == [["Introduction rubric"], ["Introduction scores", "Body findings"]]
    assert h.count('class="chance-line"') == 4 and h.count("50% chance") == 1
    assert h.split("<h3>4. Limits and interpretation</h3>")[1].count("<strong>") == 5
    assert re.search(r"\*\*[^*\n]+[:.]\*\*", m) is None
    assert "<th scope=\"col\">Model</th>" not in h and "| Model |" not in m
    assert all(word not in m for word in ("dot plot", "in the chart", "each card"))

    evidence_doc = (Path(__file__).resolve().parents[2] / "evaluation" / "evidence.md").read_text()
    iclr = re.search(r"^\| ICLR 2026，(\d+) 篇 \| ([\d.]+%) \|", evidence_doc, re.M)
    assert iclr, "The ICLR cohort and rubric result must be verifiable in evaluation/evidence.md"
    below, ties, n = references.standing(accepted["total_quantiles"]["90"], accepted)
    for output in (h, m):
        assert all(word in output for word in (
            "How often each method ranked the accepted paper higher", "Share of judgments supported by the cited passages",
            "Introduction rubric", "Body risk sum (retired)", "pooled from two blind evaluations",
            "111 anonymous manuscripts", "420 accepted–rejected pairs", "72.3%", "71.2%", "66.9%", "65.4%", "67.1%", "50%",
            "accepted papers averaged 7.86, above the 6.78 mean for rejected papers", "CCF-A 8.24 → CCF-B 7.71 → CCF-C 7.19 → Outside CCF 6.16",
            "90.6%", "174/192", "89.0%", "170/191", "12.5%", "6/48", "one in ten",
            "Each tier started with 30 papers", "gpt-6.2-astra", "ICLR 2026", f"{iclr[1]} anonymous", iclr[2], "Oral", "Poster",
            f"{accepted['total_mean']:.2f}/16", f"{accepted['total_quantiles']['90']:g}/16",
            f"{below} of {n} papers", f"{ties} tied", "Historical single reads", "same multi-read procedure",
        ))
        assert "higher than" not in output and "90th percentile" not in output
        assert output.count("gpt-6.2-sol") == 1
        assert "开发集" not in output and "独立模型请求复核" not in output
    for p in profiles:
        assert f"<td>{p['n']}</td><td>{p['total_mean']:.2f}</td>" in h
        assert f"| {p['n']} | {p['total_mean']:.2f} |" in m
    for md in (True, False):
        legacy = standards(profiles, accepted, md=md, legacy=True)
        assert "90th percentile" in legacy and f"higher than {100 * below / n:.1f}%" in legacy


def test_standards_reads_updated_chart_values_and_preserves_unknown_labels(tmp_path, monkeypatch):
    from prebuttal import render

    evidence = json.loads((render.STANDARD / "validation.json").read_bytes())
    outcomes = evidence["outcomes"]
    outcomes["series"][0][1] = 74.8
    outcomes["series"][1][1] = 77.4
    outcomes["series"][3][1] = 78.6
    outcomes["series"].reverse()
    outcomes["note"] = outcomes["note"].replace("111", "123").replace("420", "456").replace("67.1", "63.7")
    evidence["quote_support"] = {
        "title": "自定义 <图题>", "series": [["新方法 <x>", 53.2], ["正文核查引用", 64.8]], "note": "自定义 <说明>",
    }
    (tmp_path / "validation.json").write_text(json.dumps(evidence))
    monkeypatch.setattr(render, "STANDARD", tmp_path)
    profiles = references.read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    for md in (False, True):
        out = standards(profiles, accepted, md=md)
        if not md:
            assert highlighted_bar_labels(out) == [["Introduction rubric"], ["新方法 &lt;x&gt;"]]
        for expected in ("123 anonymous manuscripts", "456 accepted–rejected pairs", "63.7%", "自定义 &lt;图题&gt;", "新方法 &lt;x&gt;", "53.2%", "自定义 &lt;说明&gt;"):
            assert expected in out
        visible = out if md else " ".join(Elements(out).text)
        assert "Introduction rubric accuracy of 74.8%" in visible and "ranked 74.8% of accepted–rejected pairs correctly" in visible
        assert "scored 77.4% reading the full paper directly" in visible and "body risk sum ranked 78.6%" in visible
        assert all(stale not in visible for stale in ("72.3%", "65.4%", "both below the introduction rubric", "one in ten"))


def test_methodology_describes_only_observed_reference_gradients():
    profiles = references.read_profiles()
    groups = {p["id"]: p for p in profiles}
    accepted, rejected = groups["accepted"], groups["rejected"]
    ccf_a, ccf_b = groups["A"], groups["B"]
    ccf_a["id"], ccf_b["id"] = ccf_b["id"], ccf_a["id"]
    ccf_a["label"], ccf_b["label"] = ccf_b["label"], ccf_a["label"]
    rejected["model"] = "另一位读者"
    for md in (False, True):
        out = standards(profiles[::-1], accepted, md=md)
        assert "Accepted and rejected papers averaged 7.86 and 6.78" in out
        assert "CCF-A 7.71 → CCF-B 8.24" in out and "means decreased across tiers" not in out
    ccf_a["model"] = "另一位读者"
    out = standards(profiles, accepted, md=True)
    assert "venue groups used different models" in out and "means decreased across tiers" not in out


def test_methodology_keeps_custom_outcome_note_and_reads_quote_rates(tmp_path, monkeypatch):
    from prebuttal import render

    evidence = json.loads((render.STANDARD / "validation.json").read_bytes())
    evidence["outcomes"] = {
        "title": "排对 <比较>", "series": [["方法 <甲>", 59.0], ["方法乙", 62.0]], "note": "留出 <样本> | 附注",
    }
    quote = evidence["quote_support"]
    quote["series"] = [["直接读引言（黑盒）", 20], ["正文核查引用", 50], ["引言分项原句", 75]]
    quote["note"] = "另一次独立抽查"
    (tmp_path / "validation.json").write_text(json.dumps(evidence))
    monkeypatch.setattr(render, "STANDARD", tmp_path)
    profiles = references.read_profiles()
    accepted = next(p for p in profiles if p["id"] == "accepted")
    h, m = (standards(profiles, accepted, md=md) for md in (False, True))
    assert highlighted_bar_labels(h) == [["方法 &lt;甲&gt;"], ["Body findings", "Introduction scores"]]
    for out in (h, m):
        assert "留出 &lt;样本&gt;" in out and "排对 &lt;比较&gt;" in out and "另一次独立抽查" in out
        assert "75.0% of introduction scores and 50.0% of body findings" in out and "direct introduction score had 20.0%" in out
        assert all(old not in out for old in ("72.3%", "67.1%", "111 anonymous manuscripts", "90.6%", "174/192", "one in ten"))


@pytest.mark.parametrize(
    "key,high", [("cebdba6c", True), ("6739e450", False), ("6a0e7009", True)]
)
def test_report_details_summary_and_priority(key, high):
    full = sample(key)
    h = html_report(full)
    tags = Elements(h).tags
    levels = [
        a["data-level"] for tag, a in tags if tag == "article" and "data-level" in a
    ]
    assert levels == sorted(levels, key=("high", "minor", "external", "clear").index)
    priority = h.split('<ol class="priorities">')[1].split("</ol>")[0]
    urgent = [a["href"][1:] for tag, a in Elements(priority).tags if tag == "a"]
    assert len(urgent) == 3
    assert all(any(a.get("id") == target for _, a in tags) for target in urgent)
    assert urgent[0] == ("risk-promise_match-1" if high else "risk-robustness-1")
    assert not any(a.get("data-level") == "clear" for tag, a in tags if tag == "article")
    assert h.count('class="dot-plot"') == 1 and 'class="mini-plot"' not in h
    assert h.index('class="claim"') < h.index('id="priorities"') < h.index('id="scores"')
    assert h.count('class="weak-label"') == (2 if key == "cebdba6c" else 0)
    assert sum(
        a.get("class") == "drawer citations" and "open" in a for _, a in tags
    ) == levels.count("high")
    assert sum(a.get("aria-current") == "true" for _, a in tags) == 4
    assert len([a for tag, a in tags if tag == "dialog"]) == 1
    openers = [a for tag, a in tags if tag == "button" and "data-standards" in a]
    assert [a.get("data-standards-target") for a in openers] == [None, "why-body-unscored"]
    assert all(a["aria-controls"] == "standards" for a in openers)
    assert any(tag == "h4" and a.get("id") == "why-body-unscored" and a.get("tabindex") == "-1" for tag, a in tags)
    assert all(
        "src" not in a and ("href" not in a or a["href"].startswith("#"))
        for tag, a in tags
    )
    assert all(
        x in h
        for x in (
            "I = Introduction · B = Body",
            "174/192",
            "170/191",
            "6/48",
            "50% chance",
            "60.8%",
        )
    )
    assert f'<title>Manuscript review · {full["source_id"][:8]}</title>' in h
    assert "Schema v" in h.split("</header>")[0] and "雷达图" not in h
    document = " ".join(Elements(h.split("</nav>")[1].split('<details class="audit"')[0]).text)
    assert not any(
        x in document
        for x in ("编号 V1", "V3", "引言立靶", "Schema v", "tokens", "正文四项")
    )
    from prebuttal import review

    short = html_report(review({"introduction": ""}, offline=True))
    assert (
        'id="priorities"' in short and "The body was not checked" in short
        and 'id="body-heading"' not in short
        and 'class="counts"' not in short
    )
    assert 'id="intro-heading"' in short
    no_grade = deepcopy(full)
    no_grade["intro"] = {
        "status": "withheld",
        "reason": "原句无法核对",
        "claim": "",
        "items": None,
        "total": None,
        "paper_type": "unknown",
        "mechanism_tip": "",
    }
    assert 'class="score"' not in html_report(no_grade)


# Anonymous questions from the full theory report, independent of local report files.
THEORY_CASES = [
    (
        'robustness',
        'clear',
        'I0085 的高置信等价是否同时覆盖两种噪声模型和两种停止成本？所给证明分别处理了完整停止记录和在确定上限处截断的记录，从而给出高斯期望成本与停止分位数的下界；条件次高斯验证器给出两种鲁棒成本的上界。两侧使用同一准确度和失败概率。',
        'I0085 的高置信等价是否同时覆盖两种噪声模型和两种停止成本？',
    ),
    (
        'robustness',
        'clear',
        'I0114 的失真下界是否靠在不同置信度更换参考矩阵才成立？附录 C.2 在同一矩阵上固定 M=k、ε=σ=1，只改变 L；两端点对任意仿射函数在中点的插值施加约束。上界则适用于所有交互秩至多为 r 的参考矩阵，两者的量词一致。',
        'I0114 的失真下界是否靠在不同置信度更换参考矩阵才成立？',
    ),
    (
        'rigor',
        'minor',
        'Theorem 2.2 的信息量上界推导有一处不等号方向的文字错误：去掉失效条件会扩大事件，非负信息量乘以事件指示后的期望只能增大，而不是减小。后续计算确实使用了扩大事件来取上界，因此这里是描述与计算不一致。',
        'Theorem 2.2 的信息量上界推导有一处不等号方向的文字错误',
    ),
    (
        'rigor',
        'clear',
        'I0106 的两个成本项是否分别有下界，又能由同一个整数设计同时实现？附录 A.1 用未采样活跃单元无法排除的违例建立覆盖下界，用行列偏移建立精度下界；上界把各偏离的分配相加后，在每个活跃单元只取整一次。因此下包络不是把两个独立优化的最小值相加。',
        'I0106 的两个成本项是否分别有下界，又能由同一个整数设计同时实现？',
    ),
    (
        'comparators_cost',
        'minor',
        '固定证书与自适应策略是在同一全局正确性要求下比较的，但验证器的候选对和阈值可针对参考矩阵预先设定。若把结果读成未知实例上的端到端算法保证，就会漏掉发现证书的查询成本和求解证书的计算成本。',
        None,
    ),
    (
        'comparators_cost',
        'clear',
        '随机静态设计是否构成在相同实际错误保证下更便宜的基线？两行例子对比的是似然加权松弛的目标值与鲁棒策略成本；前者在有界成本下可行，并不意味着它能以该成本运行一个全局 δ 正确的策略。',
        '随机静态设计是否构成在相同实际错误保证下更便宜的基线？',
    ),
    (
        'promise_match',
        'minor',
        '附录 F 的实验支持哪些引言主张？单个 5×5 高斯实例、单个 δ 下，表中的参考矩阵查询数与第一阶段计数一致，说明两种预设策略对的验证成本可明显不同。但没有改变 δ，也没有估计最优自适应成本；所用 δ=1/16 还高于该维度下 Theorem 1.1 的 J⁻² 门槛。因此实验并未检验置信度切换或高置信等价，不过也不与理论结论冲突。',
        '附录 F 的实验支持哪些引言主张？',
    ),
    (
        'promise_match',
        'minor',
        '“Θ(1+r) 的乘性失真”在文中指允许整体缩放后的上下包络常数之比 c+/c−，不是单个对称乘性误差。附录说明在对称定义下最坏因子是 Θ(√(1+r))；只读结论中的“因子”可能会误读所承诺的指数。',
        None,
    ),
]


@pytest.mark.parametrize("axis,level,question,title", THEORY_CASES)
def test_theory_question_titles(axis, level, question, title):
    actual, rest = split_title(question)
    assert actual == title
    if title is None:
        assert rest == question
        assert finding_text(axis, {"question": question}) == (AXES[axis], question)
    else:
        assert rest == question[len(title):].removeprefix("：")
        assert finding_text(axis, {"question": question}) == (title, rest)


@pytest.mark.parametrize(("question", "expected"), [
    ("Which settings transfer? See Theorem 2.2.", ("Which settings transfer?", "See Theorem 2.2.")),
    ("Scope: the final trial only.", ("Scope", "the final trial only.")),
    ("See Sec. 2.2 for the proof.", (None, "See Sec. 2.2 for the proof.")),
    ("说明。接下文", ("说明", "接下文")),
    ("先问？随后：再述。", ("先问？", "随后：再述。")),
    ("甲" * 39 + "？正文", ("甲" * 39 + "？", "正文")),
    ("甲" * 40 + "？正文", (None, "甲" * 40 + "？正文")),
    ("没有切点", (None, "没有切点")),
])
def test_title_boundary(question, expected):
    assert split_title(question) == expected
    assert finding_text("rigor", {"title": "作者给定的标题", "question": question}) == ("作者给定的标题", question)


def test_checks_follow_body_risk_and_consistent_low_scores():
    items: dict[str, dict[str, float | str | list[float | None]]] = {
        d: {"score": n} for d, n in zip(INTRO, (3, 2.5, 3, 2), strict=True)
    }
    intro = {"status": "ready", "items": items}
    body = {"status": "ready", "items": {axis: [] for axis in AXES}}
    for axis, level, question, _ in THEORY_CASES:
        body["items"][axis].append({"level": level, "question": question, "action": ""})
    rows = top_three(intro, body)
    assert all(row.anchor.startswith("risk-") for row in rows)
    assert rows[0] == ("risk-rigor-1", THEORY_CASES[2][3], "Minor issue · Rigor of the argument or design")
    impact = items["leverage"]
    impact.update(score=1.5, run_scores=[1, 1.5, 2, None], reservation="Which task benefits?")
    assert top_three(intro, body) == rows
    impact.update(score=1, run_scores=[1, 1, 1, None])
    body["items"]["rigor"][1]["level"] = "high"
    rows = top_three(intro, body)
    assert [r.anchor for r in rows] == ["risk-rigor-2", "intro-leverage", "risk-rigor-1"]
    assert rows[1].title == impact["reservation"] and "All valid reads" in rows[1].basis
    for fs in body["items"].values():
        for f in fs:
            f["level"] = "high"
    assert [r.anchor for r in top_three(intro, body)] == ["risk-robustness-1", "risk-robustness-2", "risk-rigor-1"]
    for fs in body["items"].values():
        for f in fs:
            f["level"] = "external"
    body["items"]["rigor"][0]["level"] = "minor"
    assert [r.anchor for r in top_three({"status": "withheld"}, body)] == ["risk-rigor-1"]
    for status in ("not_requested", "withheld"):
        assert [r.anchor for r in top_three(intro, {"status": status})] == ["intro-leverage"]
        assert not top_three({"status": "withheld"}, {"status": status})


def test_reference_mean_is_descriptive_and_no_filler_checks():
    report = sample("6739e450")
    for findings in report["body"]["items"].values():
        for finding in findings:
            finding["level"] = "clear"
    for output in (html_report(report), markdown(report)):
        assert "Does this match what you meant to claim?" in output
        assert "below the accepted mean" in output
        assert "Weakest area" not in output
    assert not top_three(report["intro"], report["body"])
    assert [delta_text(Decimal(x)) for x in ("-0.30", "0.00499", "-0.005", "0.80")] == [
        "0.30 below the accepted mean", "At the accepted mean", "0.01 below the accepted mean", "0.80 above the accepted mean",
    ]


def test_target_links_match_whole_block_or_explicit_targets():
    targets = [{"citation": {"block": k}} for k in ("I0085", "I0106", "I0114")]
    finding = {"question": "见I0085和 I01140", "action": "保留 I0106；另见 XI0114。"}
    assert target_numbers(finding, targets) == [1, 2]
    assert target_numbers(dict(finding, targets=[]), targets) == []
    assert target_numbers(dict(finding, targets=["I0114", 1]), targets) == [1, 3]


def test_audit_parity_offsets_and_exact_fees():
    r = sample("6a0e7009")
    shared = "共同检查一句。"
    r["quality"]["introduction"]["notes"] = [shared + "引言说明。"]
    r["quality"]["body"]["notes"] = ["正文说明。" + shared, shared]
    c = r["intro"]["items"]["advance"]["citations"][0]
    c.update(kind="text", quote="line one  \n  line two", start=1047, end=1068)
    bill = r["quality"]["billing"]
    bill["receipts"][0]["usd"] = "0.004123"
    bill.update(status="incomplete", new_usd=None)
    h, m = html_report(r), markdown(r)
    for text in (h, m):
        assert text.count(shared) == 1
        assert text.index(shared) < text.index("正文说明。")
        assert "line one line two" in text and "Cost unconfirmed" in text
        assert 'title="$0.004123"' in text and "&lt;$0.01" in text
    assert "<th" in h and "| Stage | Source | Model | Input tokens | Output tokens | Cost |" in m
    assert 'title="Characters 1047–1068"' in h and "Characters 1047" not in m
    block_type = {"A": "Archived introduction block", "I": "Introduction block", "B": "Body block"}[c["block"][0]]
    assert f'title="{block_type}"' in h


def test_fold_whitespace_across_highlight_boundaries():
    context = "before  \n   hit  \n after"
    quote = " hit "
    assert citation_text({"context": context, "quote": quote}, str) == "before<mark> hit </mark>after"


def test_priority_summary_and_navigation_when_body_withheld():
    r = sample("6739e450")
    r["body"] = {"status": "withheld", "reason": "未能核对正文引文", "items": None, "targets": []}
    h = html_report(r)
    for rendered in (h, markdown(r)):
        assert "body review is incomplete" in rendered and "No high-risk findings" not in rendered
        assert "未能核对正文引文" in rendered
    nav = h.split('<nav class="section-nav"')[1].split("</nav>")[0]
    assert '#body-heading' in nav
    assert "See why the body review is incomplete" in h
    assert '<ol class="priorities">' not in h
