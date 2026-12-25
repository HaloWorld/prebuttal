"""Review stage notifications and their terminal display."""

import os
import threading
import time
from contextlib import contextmanager
from itertools import cycle


def _ignore(_message):
    pass


class Progress:
    """Plain callbacks receive stage names and notes. The terminal also records outcomes."""

    def __init__(self, start=None, *, finish=None, note=None, branch=None):
        self.start = start if start is not None else _ignore
        self.finish = finish if finish is not None else _ignore
        self.note = note if note is not None else self.start
        self._branch = branch
        self.before_submit = None

    def branch(self):
        """Give concurrent work its own live stage in a terminal."""
        return self._branch() if self._branch else self


def _columns(stream):
    try:
        return os.get_terminal_size(stream.fileno()).columns or 80
    except (AttributeError, OSError):
        return 80


@contextmanager
def cli_progress(stream, quiet=False):
    if quiet:
        yield Progress()
        return
    if not stream.isatty() or os.environ.get("TERM") == "dumb" or _columns(stream) < 20:
        yield Progress(lambda message: print(message, file=stream, flush=True))
        return

    outcomes = {
        "done": ("32", "✓ Done"),
        "withheld": ("33", "! Withheld"),
        "failed": ("31", "× Failed"),
        "interrupted": ("33", "! Interrupted"),
    }
    use_color = not os.environ.get("NO_COLOR")
    frames = cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")
    stop = threading.Event()
    lock = threading.Lock()
    active = {}

    def color(code, label):
        return f"\033[{code}m{label}\033[0m" if use_color else label

    def move_to_top():
        # The cursor rests on the last live row. Never erase the rows before
        # writing their replacements, even on a line-buffered stderr.
        up = f"\033[{len(active) - 1}A" if len(active) > 1 else ""
        return up + "\r" if active else ""

    def timers(now):
        frame = next(frames)
        return [color("36", f"{frame} {now - started:6.1f}s") for _, started in active.values()]

    def update(key, outcome, *, start=None, note=None):
        with lock:
            if key not in active and start is None and note is None:
                return
            top = move_to_top()
            now = time.monotonic()
            rows = []
            if key in active:
                message, started = active.pop(key)
                status = color(*outcomes[outcome])
                rows.append(f"{status}  {message}  {now - started:.1f}s")
            if note is not None:
                rows.append(f"  · {note}")
            if start is not None:
                active[key] = (start, now)
            # Keep live rows to one line. Completed entries retain their full text.
            width = max(1, _columns(stream) - 12)
            for timer, (message, _) in zip(timers(now), active.values(), strict=True):
                label = message if len(message) <= width else message[:width - 1] + "…"
                rows.append(f"{timer}  {label}")
            stream.write(top + "\n".join(row + "\033[K" for row in rows) + ("" if active else "\n"))
            stream.flush()

    def branch():
        key = object()
        return Progress(
            lambda message: update(key, "done", start=message),
            finish=lambda outcome: update(key, outcome),
            note=lambda message: update(key, "done", note=message),
            branch=branch,
        )

    def animate():
        while not stop.wait(0.12):
            with lock:
                if active:
                    # Only overwrite the fixed-width spinner and timer. Moving
                    # down within the live region never emits a scrolling newline.
                    stream.write(move_to_top() + "\033[1B\r".join(timers(time.monotonic())))
                    stream.flush()

    spinner = threading.Thread(target=animate, daemon=True)
    spinner.start()
    outcome = "done"
    try:
        yield branch()
    except KeyboardInterrupt:
        outcome = "interrupted"
        raise
    except BaseException:
        outcome = "failed"
        raise
    finally:
        stop.set()
        spinner.join()
        for key in list(active):
            update(key, outcome)
