"""Offline Chinese review comments for the listening study."""

import json

from author_cases import fake_transport
from first_read_cases import first_batch

CHINESE = {
    "Listeners can verify the results independently.": "听众可以独立核实结果。",
    "The measurement scope remains unclear.": "测量范围仍不明确。",
    "State the recording conditions and the baseline metric.": "请说明录音条件和基线指标。",
    "The introduction specifies the subject and measurement.": "引言说明了研究对象和测量方式。",
    "The comparison spans recording environments.": "这项比较涵盖多个录音环境。",
    "Which conditions does the claim cover?": "这项主张适用于哪些条件？",
    "Check the conditions defined in the manuscript.": "请核对论文中界定的适用条件。",
    "Listeners compare recordings.": "听众对录音进行比较。",
    "Does the test cover unfamiliar rooms?": "测试是否涵盖陌生的房间？",
    "The test uses several sites.": "测试在多个地点进行。",
    "I assumed equal numbers of judgments per site.": "我原以为各地点的判断次数相同。",
    "The panel sizes match.": "各组人数相同。",
    "The unit of balance is a person.": "各地点保持一致的是听众人数。",
    "The study reports transfer.": "研究报告了迁移效果。",
    "Which part of the recording setup changes?": "录音设置的哪个部分发生了变化？",
    "They vary the microphones.": "他们更换了麦克风。",
    "The variation is between microphones.": "变化的是麦克风。",
}


def feedback_batch(requests=None, translate=CHINESE.__getitem__, **kwargs):
    original = first_batch(requests=requests, **kwargs)

    def run(rows, cache):
        if rows[0]["body"]["text"]["format"]["name"] != "publication_translation":
            return original(rows, cache)
        [row] = rows
        if requests is not None:
            requests.append(row)
        comments = json.loads(row["body"]["input"][1]["content"])["comments"]
        answer = {"translations": {key: translate(text) for key, text in comments.items()}}
        return fake_transport({"translation": answer}, [])(rows, cache)

    return run
