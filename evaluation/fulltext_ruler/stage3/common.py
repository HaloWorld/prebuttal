"""File boundaries for Stage 3A. The network is disabled even after registration."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / "local"
OUT = LOCAL / "fulltext-ruler-stage3a"
VAULT = LOCAL / "test600-work"
HISTORY = LOCAL / "fulltext-ruler-stage1b"
DEV = LOCAL / "fulltext-ruler-stage1a"
LOCK = OUT / "protocol.lock.json"
SEED = "fulltext-stage3a-20261212-v1"
_SEALED = True


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def wire(v):
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def read(p):
    return json.loads(p.read_bytes())


def put(name, data, *, seal=False):
    path = OUT / name
    if not path.resolve().is_relative_to(OUT) or path.is_symlink():
        raise ValueError("unregistered output")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    if seal and path.exists():
        if path.read_bytes() != data:
            raise ValueError("immutable artifact differs: " + name)
        return path
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp = Path(f.name)
    if seal:
        tmp.chmod(0o400)
        try:
            os.link(tmp, path)
        finally:
            tmp.unlink()
    else:
        tmp.replace(path)
    return path


def guard(event, args):
    if event in {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo",
                 "socket.gethostbyname", "socket.connect_ex"}:
        raise PermissionError("Stage 3A is offline")
    if event == "subprocess.Popen":
        if Path(args[0]).name not in {"git", "tesseract", "zstd"}:
            raise PermissionError("unregistered subprocess")
        return
    if event not in {"open", "os.listdir", "os.scandir", "os.rename", "os.remove", "os.link",
                     "os.mkdir", "os.rmdir", "os.symlink", "os.chmod", "os.truncate", "os.utime"}:
        return
    change = event not in {"open", "os.listdir", "os.scandir"} or (
        event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    )
    for obj in args[:2] if event in {"os.link", "os.rename", "os.symlink"} else args[:1]:
        if not isinstance(obj, (str, os.PathLike, bytes)):
            continue
        p = Path(os.path.abspath(os.fsdecode(obj)))
        if p.is_relative_to(LOCAL / "benchmark-pdfs") or (_SEALED and p.is_relative_to(VAULT)):
            raise PermissionError("sealed input")
        if change and p.is_relative_to(ROOT) and not p.is_relative_to(OUT):
            raise PermissionError("write outside the registered run")
        if change and p in (LOCK, OUT / "protocol.sha256", OUT / "registration.json") and p.exists():
            raise PermissionError("registration is immutable")


def offline():
    sys.dont_write_bytecode = True
    os.umask(0o077)
    for key in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "OPENAI_ORG_ID"):
        os.environ.pop(key, None)
    os.environ["OMP_THREAD_LIMIT"] = "1"
    sys.addaudithook(guard)


def verify_seal():
    wanted = (OUT / "protocol.sha256").read_text().split()[0]
    if digest(LOCK) != wanted or any(p.stat().st_mode & 0o222 for p in (LOCK, OUT / "protocol.sha256")):
        raise ValueError("missing or modified protocol")
    return wanted


def unlock():
    global _SEALED
    registration = read(OUT / "registration.json")
    if registration["sha256"] != verify_seal() or not registration["issue_url"].startswith(
        "https://github.com/HaloWorld/prebuttal/issues/"
    ):
        raise ValueError("missing preregistration")
    plan = read(LOCK)
    for name, expected in plan["files"].items():
        if digest(ROOT / name) != expected:
            raise ValueError("frozen implementation drifted: " + name)
    _SEALED = False
    return plan


def order(token, purpose):
    return sha(f"{SEED}|{purpose}|{token}".encode())
