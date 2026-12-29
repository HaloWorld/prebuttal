"""A local executable for testing the CLI boundary with synthetic inputs only."""

import json
import os
import shlex
import sys
from pathlib import Path
from uuid import uuid4


def install(folder, replies, *, login="ChatGPT", fail=None):
    folder.mkdir(exist_ok=True)
    script = shlex.quote(str(Path(__file__).resolve()))
    exe = folder / "codex"
    exe.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {script} "$0" "$@"\n')
    exe.chmod(0o700)
    (folder / "fixture.json").write_text(json.dumps({"replies": replies, "login": login, "fail": fail}))


def calls(folder):
    return [json.loads(line) for line in (folder / "calls.jsonl").read_text().splitlines()]


def main(executable, *args):
    root = Path(executable).parent
    fixture = json.loads((root / "fixture.json").read_bytes())
    assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL"} & os.environ.keys()
    log = root / "calls.jsonl"
    if args == ("login", "status"):
        with log.open("a") as f:
            print('{"stage":"login"}', file=f)
        print("Logged in using " + fixture["login"], file=sys.stderr)
        return

    def option(name):
        return args[args.index(name) + 1]

    assert args[0] == "exec" and args[-1] == "-"
    assert {"--ephemeral", "--skip-git-repo-check", "--json", "--ignore-user-config"} <= set(args)
    assert option("--sandbox") == "read-only" and option("--model") == "gpt-6.2-sol"
    assert {'forced_login_method="chatgpt"', 'model_reasoning_effort="medium"', 'web_search="disabled"'} <= set(args)
    assert "shell_tool" in args and "--no-subagents" in args
    assert not Path(".env").exists() and not Path(".git").exists()
    schema = json.loads(Path(option("--output-schema")).read_bytes())
    props = schema["properties"]
    stage = ("v1" if "judgments" in props else "claims" if "claims" in props else
             "risks" if "items" in props else "risk_citations")
    if "understanding" in props or "annotations" in props:
        stage = "first_read" if "understanding" in props else "editorial"
        home = Path(os.environ["CODEX_HOME"]).resolve()
        assert not (home / "AGENTS.md").exists()
        assert home.parent == Path.cwd().parent and home != Path.cwd()
    instructions = Path("instructions.md").read_text()
    payload = sys.stdin.buffer.read().decode()
    assert payload not in " ".join(args) and payload not in instructions
    with log.open("a") as f:
        print(json.dumps({
            "stage": stage, "schema": schema, "instructions": instructions,
            "payload": payload, "cwd": str(Path.cwd()),
        }), file=f)
    print("SENSITIVE-DIAGNOSTIC", file=sys.stderr)
    if stage == fixture["fail"]:
        print('{"type":"error","message":"SENSITIVE-ERROR"}')
        raise SystemExit(1)
    answer = json.dumps(fixture["replies"][stage])
    print(json.dumps({"type": "thread.started", "thread_id": str(uuid4())}))
    print('{"type":"turn.started"}')
    print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": answer}}))
    print(json.dumps({"type": "turn.completed", "usage": {
        "input_tokens": 100, "cached_input_tokens": 7, "cache_write_input_tokens": 3,
        "output_tokens": 25, "reasoning_output_tokens": 8,
    }}))
    Path(option("--output-last-message")).write_text(answer)


if __name__ == "__main__":
    main(*sys.argv[1:])
