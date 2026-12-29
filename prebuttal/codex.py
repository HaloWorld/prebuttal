"""Run one independent, non-interactive Codex turn per missing author read."""

import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from jsonschema import Draft202012Validator

from . import batch

# Only the CLI needs access to its saved login. In particular, CODEX_API_KEY
# would override that login for exec even if login status reported ChatGPT.
_ENV = (
    "PATH", "HOME", "CODEX_HOME", "USERPROFILE", "SYSTEMROOT", "APPDATA", "LOCALAPPDATA",
    "TMPDIR", "TMP", "TEMP", "LANG", "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy",
    "SSL_CERT_FILE", "SSL_CERT_DIR",
)
_OPTIONS = (
    "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--strict-config",
    "--sandbox", "read-only",
    "--no-subagents", "--disable", "shell_tool", "--disable", "apps", "--disable", "plugins",
    "--disable", "memories", "--disable", "hooks", "--disable", "image_generation",
    "--disable", "goals", "--disable", "browser_use", "--disable", "computer_use",
    "-c", 'approval_policy="never"', "-c", 'forced_login_method="chatgpt"',
    "-c", 'web_search="disabled"', "-c", "project_doc_max_bytes=0",
    "-c", "skills.include_instructions=false", "-c", 'model_instructions_file="instructions.md"',
    "--json", "--output-schema", "schema.json", "--output-last-message", "answer.json",
)


def _check_login(folder, env):
    try:
        result = subprocess.run(
            ["codex", "login", "status"], cwd=folder, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise batch.NotSubmitted("Cannot run codex login status. Check the Codex CLI installation and PATH.") from None
    if result.returncode or b"Logged in using ChatGPT" not in result.stdout.splitlines():
        raise batch.NotSubmitted(
            "Codex requires a ChatGPT login. Run codex login and verify it with codex login status."
        )


def check_receipt(record):
    """Reject a different transport or model even if a cache file was moved."""
    if record.get("route") != "Codex":
        raise ValueError("Unexpected Codex receipt.")
    if record.get("status") == "completed":
        thread = record.get("response_id")
        if record.get("model") != batch.MODEL or not isinstance(thread, str) or not re.fullmatch(
            r"codex:[A-Za-z0-9_-]{1,128}", thread
        ):
            raise ValueError("Invalid Codex model or thread ID.")
    if record.get("usage") is not None:
        batch.checked_usage(record["usage"])


def _metadata(events):
    """An ephemeral thread identifies one read, even when two answers are identical."""
    thread = completed = None
    for line in events.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        kind = event["type"]
        if kind == "thread.started":
            if thread is not None:
                raise ValueError
            thread = event["thread_id"]
        elif kind == "turn.completed":
            if not thread or completed is not None:
                raise ValueError
            completed = event
        elif kind in ("error", "turn.failed"):
            raise ValueError
        elif kind.startswith("item."):
            item = event["item"]
            if item["type"] not in ("agent_message", "reasoning") and not (
                item["type"] == "error" and item.get("severity") == "warning"
            ):
                # A tool-assisted answer is outside the supplied-text-only protocol.
                raise ValueError
    if completed is None or not isinstance(thread, str):
        raise ValueError
    usage = completed.get("usage")
    if usage is not None:
        usage = {
            "input_tokens": usage["input_tokens"],
            "cached_input_tokens": usage["cached_input_tokens"],
            "cache_write_tokens": usage.get("cache_write_input_tokens", 0),
            "output_tokens": usage["output_tokens"],
        }
    return "codex:" + thread, usage


def _turn(req, folder, env):
    body = req["body"]
    instructions, manuscript = body["input"]
    schema = body["text"]["format"]["schema"]
    (folder / "instructions.md").write_bytes(instructions["content"].encode())
    (folder / "schema.json").write_bytes(batch._json(schema).encode())
    try:
        result = subprocess.run(
            ["codex", "exec", *_OPTIONS, "--model", body["model"],
             "-c", "model_reasoning_effort=" + json.dumps(body["reasoning"]["effort"]), "-"],
            cwd=folder, env=env, input=manuscript["content"].encode(),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=300, check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Codex timed out. Check Codex usage before retrying.") from None
    if result.returncode:
        raise RuntimeError(
            f"Codex exec exited with status {result.returncode}. Check the CLI version, login and Codex limits."
        )
    try:
        thread, usage = _metadata(result.stdout)
        record = {
            "fingerprint": req["custom_id"], "route": "Codex", "model": body["model"],
            "response_id": thread, "usage": usage, "status": "completed",
        }
        check_receipt(record)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RuntimeError("Could not verify a single Codex turn without tools. Check Codex usage before retrying.") from None

    # Never store the event stream, diagnostics or a malformed final message.
    try:
        answer = batch.structured_answer((folder / "answer.json").read_bytes(), Draft202012Validator(schema))
    except (OSError, ValueError):
        answer = None
    if answer is None:
        record["status"] = "invalid_answer"
    return {**record, "answer": answer}


class Codex:
    """Check login lazily. Stop launching processes after a transport failure."""

    def __init__(self, *, isolated=False):
        self.isolated = isolated
        self.env = None
        self.stopped = None

    def __call__(self, req):
        if self.stopped:
            raise batch.NotSubmitted(self.stopped)
        try:
            with TemporaryDirectory(prefix="prebuttal-") as temp:
                folder = Path(temp)
                if self.isolated:
                    # A global AGENTS.md can survive --ignore-user-config. Give
                    # this turn a fresh home with only the CLI's login available.
                    home = folder / "home"
                    home.mkdir()
                    work = folder / "work"
                    work.mkdir()
                    env = {key: os.environ[key] for key in _ENV if key in os.environ}
                    login = Path(env.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
                    if login.is_file():
                        (home / "auth.json").symlink_to(login.absolute())
                    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(home))
                    _check_login(work, env)
                    return _turn(req, work, env)
                if self.env is None:
                    env = {key: os.environ[key] for key in _ENV if key in os.environ}
                    _check_login(folder, env)
                    self.env = env
                return _turn(req, folder, self.env)
        except OSError:
            self.stopped = "Could not start Codex. Check PATH and the temporary directory."
            raise batch.NotSubmitted(self.stopped) from None
        except RuntimeError as exc:
            self.stopped = str(exc)
            raise
