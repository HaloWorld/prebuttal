"""Offline checks and replay for the registered private experiment. No submit mode."""
import argparse
import gzip
import json
from pathlib import Path

from . import admission, billing, inventory, protocol, report
from .common import OUT, ROOT, digest, read, sha, verify_seal, wire
from .optical import blind, pdf, roster
from .prepare import opt_path, packet_path, version
from .registration import registered


def verify(plan):
    summary=read(OUT/"summary.json")
    if summary["registration"]["protocol_sha256"]!=verify_seal():
        raise ValueError("unexpected lock")
    for name,expected in summary["integrity"].items():
        if digest(OUT/name)!=expected:
            raise ValueError(f"changed artifact {name}")
    for name,expected in summary["study_code"].items():
        if digest(Path(__file__).with_name(name))!=expected:
            raise ValueError(f"changed study code {name}")
    if protocol.reference_check()!=plan["stage1b_controls"]:
        raise ValueError("protocol drift")
    if (summary["formal_repeat_sample"] is not None or summary["model_calls"] or
            summary["paid_usd"] or summary["stage3b_authorized"]):
        raise ValueError("outside Stage 3A scope")
    n=report.validate_budget(plan,summary["admission"],summary["billing"])
    print(wire({"protocol_sha256":verify_seal(),"offline":True,"scenarios":3,"requests_per_scenario":n}))


def replay():
    from ..stage1.bootstrap import environment
    from .replay import dev_replay
    environment()
    plan=registered()
    verify(plan)
    inventory.inventory()
    expected=version()
    for p in roster():
        k=blind(p)
        a=read(OUT/"intake"/(k+".json"))
        optical=[digest(opt_path(k,n)) for n in range(1,a["optical_pages"]+1)]
        if (a["pipeline_sha256"]!=expected or digest(pdf(p))!=a["source_sha256"]
                or a["optical_sha256"]!=sha(wire(optical).encode()) or digest(packet_path(k))!=a["packet_sha256"]):
            raise ValueError("invalid cached inputs")
    admission.census()
    dev_replay(plan)
    billing.run()
    report.generate()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["verify","replay"],nargs="?",default="verify")
    action=parser.parse_args().action
    plan=registered()
    if action=="verify":
        verify(plan)
    else:
        replay()


if __name__=="__main__":
    main()
