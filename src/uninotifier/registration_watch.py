"""
Registration watch: the portal's e-registration page (التسجيل ← التسجيل الإلكتروني) says "غير مسموح التسجيل بهذه الفترة"
(registration is not allowed in this period) while registration is closed. The bot looks at it every INTERVAL_SECONDS
and tells you ONCE, with the screenshot, the moment that sentence is gone — so you can register the first minute.

State: data/registration_watch.json — {"open": the last state seen (True/False), "checked": when}.
A first look that finds it closed says nothing; one that finds it open tells you (you were not told before).
"""

import json
import time

from uninotifier import fileio, paths

STATE_FILE = paths.DATA / "registration_watch.json"
PICTURE_FILE = paths.DATA / "registration_watch.png"      # the registration page as the last look saw it (the app shows it)
INTERVAL_SECONDS = 60                    # one page, one pooled session: cheap enough to look every minute, all year
RETRY_SECONDS = 5 * 60                 # after a look that could not be made (portal down, a code asked): slower, then back to every minute


def load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    return state if isinstance(state, dict) else {}


def due(now: float | None = None) -> bool:
    return (time.time() if now is None else now) - float(load().get("checked") or 0) >= INTERVAL_SECONDS


def observe(is_open: bool, now: float | None = None) -> bool:
    """The state as just read. True when you are to be told: it is open now and was not seen open before."""
    state = load()
    tell = bool(is_open) and state.get("open") is not True
    when = time.time() if now is None else now
    state.update(open=bool(is_open), checked=when, seen=when)
    fileio.write_json_atomic(STATE_FILE, state)
    return tell


def keep_picture(png: bytes | None) -> None:
    """The page's screenshot from the last look, for the app (registration closed: what the portal says)."""
    if png:
        fileio.write_bytes_atomic(PICTURE_FILE, png)


def summary() -> dict:
    """What the app says about the watch: open or closed, when the page was last read, whether a picture is kept."""
    state = load()
    return {"open": state.get("open"), "seen": state.get("seen"), "picture": PICTURE_FILE.is_file()}


def skipped(now: float | None = None) -> None:
    """A look that could not read the page: the next one is in RETRY_SECONDS, not at once."""
    state = load()
    state["checked"] = (time.time() if now is None else now) + RETRY_SECONDS - INTERVAL_SECONDS
    fileio.write_json_atomic(STATE_FILE, state)
