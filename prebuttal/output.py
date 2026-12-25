"""Stage a CLI report and keep previous reports together across reruns."""

import shutil
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from filelock import FileLock

FILES = ("report.json", "report.md", "report.html")


def existing_files(out):
    lock = out / ".prebuttal.lock"
    if lock.is_symlink() or (lock.exists() and not lock.is_file()):
        raise ValueError(f"Cannot lock {out}. Choose another directory with -o.")
    existing = []
    for name in FILES:
        path = out / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"Cannot replace {path}. Choose another directory with -o.")
        if path.is_file():
            existing.append(name)
    history = out / "history"
    if existing and (history.is_symlink() or (history.exists() and not history.is_dir())):
        raise ValueError(f"Cannot store earlier reports in {history}. Choose another directory with -o.")
    return existing


@contextmanager
def stage_reports(out, manuscript):
    """Check the destination before a billable read and stage on the same volume."""
    created = not out.exists()
    if not created and not out.is_dir():
        raise ValueError(f"{out} is not a directory. Use -o with a directory path.")
    try:
        out.mkdir(parents=True, exist_ok=True)
        previous = existing_files(out)
        if previous:
            # A long inline introduction or URL need not be a valid filesystem path.
            with suppress(OSError):
                path = Path(manuscript.strip()).expanduser()
                if path.is_file() and any(path.samefile(out / name) for name in previous):
                    raise ValueError("The report would replace the input file. Choose another directory with -o.")
        if previous and (out / "history").exists():
            with TemporaryDirectory(dir=out / "history"):
                pass
        with TemporaryDirectory(dir=out, prefix=".prebuttal-") as tmp:
            yield Path(tmp)
    finally:
        if created:
            with suppress(OSError):
                out.rmdir()  # Only if no report or other files appeared.


def publish(staged, out):
    """Serialize writers. Copy the entire earlier set before replacing any file."""
    with FileLock(out / ".prebuttal.lock"):
        previous = existing_files(out)
        if len(previous) == len(FILES) and all(
            (out / name).read_bytes() == (staged / name).read_bytes() for name in FILES
        ):
            return None
        backup = None
        if previous:
            history = out / "history"
            history.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-")
            backup = Path(mkdtemp(prefix=stamp, dir=history))
            try:
                for name in previous:
                    shutil.copy2(out / name, backup / name)
            except (OSError, KeyboardInterrupt):
                shutil.rmtree(backup)
                raise
        try:
            for name in FILES:
                (staged / name).replace(out / name)
        except (OSError, KeyboardInterrupt):
            for name in FILES:
                if (staged / name).exists():
                    continue
                if backup is not None and name in previous:
                    (backup / name).replace(out / name)
                else:
                    (out / name).unlink()
            if backup:
                # Remove only the copies of files that were never replaced.
                shutil.rmtree(backup)
            raise
        return backup
