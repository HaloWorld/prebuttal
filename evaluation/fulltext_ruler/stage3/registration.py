"""Local registration path for an offline confirmation with no public Issue."""
from . import common as c

LOCK_HASH = "24e8ace188d1821ef1b63cea3f6dd555ac4c441e827529f0079cfeac328c7c88"
PROPOSAL_HASH = "b7a6309e037a9d109798eae3db35ff211727cf0def8d48a20c3f29b1db416f95"


def registered():
    c.offline()
    record = c.read(c.OUT / "registration.json")
    if record.get("github_issue_created"):
        return c.unlock()
    if not (record["number"] == 1 and record["scope"] == "private offline preregistration"
            and record["sha256"] == c.verify_seal() == LOCK_HASH
            and record["proposal_sha256"] == c.digest(c.OUT / "experiment-01.md") == PROPOSAL_HASH):
        raise ValueError("private registration integrity failure")
    plan = c.read(c.LOCK)
    for relative, expected in plan["files"].items():
        if c.digest(c.ROOT / relative) != expected:
            raise ValueError("frozen source drift: " + relative)
    c._SEALED = False
    return plan
