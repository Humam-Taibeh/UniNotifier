"""
What the bot tells you, kept for the app: every message goes to the app's feed (feed.py) with its picture, and the
phone is told by a notification (web/push.py). Nothing leaves the PC here.

Also the log files, and redact(): no secret ever reaches a log line, a traceback or an alert.
"""

import logging
import logging.handlers
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, quote_plus

from dotenv import dotenv_values

from uninotifier import paths

log = logging.getLogger("uninotifier")


# ------------------------------------------------------------------ redaction
#
# What must never reach a log line, a traceback or an alert: the secrets that have a shape
# (Moodle's session key and cookie, a healthchecks.io ping address, a session token) and every
# value in .env, whatever its shape (passwords, usernames, ids, paths) — also URL-encoded, as
# it appears inside a request. .env is read again when it changes. Values shorter than
# MIN_SECRET_LENGTH are left alone: a setting such as AUTO_CHECK_IN=true is no secret, and
# masking every "true" would make the logs unreadable.

SECRETS_FILE = paths.ENV_FILE
MIN_SECRET_LENGTH = 6
SECRETS_RECHECK_SECONDS = 30

_SHAPES = [
    (re.compile(r"""(sesskey["']?\s*[=:]\s*["']?)[A-Za-z0-9]+""", re.I), r"\1<redacted>"),
    (re.compile(r"""(MoodleSession\w*["']?\s*[=:]\s*["']?)[^\s;,"'&)]+""", re.I), r"\1<redacted>"),
    (re.compile(r"""(hc-ping\.com/)[^\s"'<>)]+""", re.I), r"\1<redacted>"),
    # a JWT / bearer token (header.payload[.signature], base64url): Gigya's getJWT, any "Bearer eyJ…"
    (re.compile(r"eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}(?:\.[A-Za-z0-9_-]*)?"), "<redacted>"),
    # Cambridge One's session cookies (c1_sid, Gigya's glt_… / gig_loginToken_…), the portal's JSESSIONID
    (re.compile(r"""((?:c1_sid|glt_[\w-]+|gig_loginToken_[\w-]+|JSESSIONID)["']?\s*[=:]\s*["']?)[^\s;,"'&)]+"""), r"\1<redacted>"),
]
_secrets: dict = {"checked": None, "mtime": None, "regex": None, "names": {}}


def _env_secrets() -> tuple[re.Pattern | None, dict[str, str]]:
    """(one pattern matching every .env value, value -> its key), rebuilt when .env changes."""
    now = time.monotonic()
    if _secrets["checked"] is not None and now - _secrets["checked"] < SECRETS_RECHECK_SECONDS:
        return _secrets["regex"], _secrets["names"]
    _secrets["checked"] = now
    try:
        mtime = Path(SECRETS_FILE).stat().st_mtime
    except OSError:
        mtime = None
    if mtime == _secrets["mtime"] and _secrets["regex"] is not None:
        return _secrets["regex"], _secrets["names"]
    _secrets["mtime"] = mtime
    names: dict[str, str] = {}
    for key, value in (dotenv_values(SECRETS_FILE) if mtime is not None else {}).items():
        for candidate in {value or "", os.getenv(key) or ""}:          # the file's value, and the one loaded
            candidate = candidate.strip()
            if len(candidate) >= MIN_SECRET_LENGTH:
                for form in {candidate, quote(candidate, safe=""), quote_plus(candidate)}:
                    names.setdefault(form, key)
    _secrets["names"] = names
    _secrets["regex"] = (re.compile("|".join(re.escape(v) for v in sorted(names, key=len, reverse=True)))
                         if names else None)
    return _secrets["regex"], names


def reset_secrets() -> None:
    """Read .env again on the next redact() (tests; a changed SECRETS_FILE)."""
    _secrets.update(checked=None, mtime=None, regex=None, names={})


def redact(text: str) -> str:
    """`text` without any secret: shaped ones become "<redacted>", .env values "<KEY>"."""
    text = text or ""
    for pattern, replacement in _SHAPES:
        text = pattern.sub(replacement, text)
    try:
        regex, names = _env_secrets()
    except Exception:            # redaction must never break the logging or the alert that called it
        return text
    return regex.sub(lambda m: f"<{names[m.group(0)]}>", text) if regex else text


class RedactingFormatter(logging.Formatter):
    """Masks every secret wherever it appears in a log line or traceback (request URLs inside network exceptions
    can carry one)."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


LOG_MAX_BYTES = 2 * 1024 * 1024        # a log file starts a new one at this size ...
LOG_BACKUPS = 4                        # ... and the last four are kept (monitor.log.1 is the newest): ~10 MB per log


class RotatingLogFile(logging.handlers.RotatingFileHandler):
    """A log file that stays small. Windows will not rename a file another process has open (the bot
    while `cambridge --check` writes to the same log, two monitor runs side by side): the roll then
    waits for the next record instead of failing the one being logged."""

    def doRollover(self):
        try:
            super().doRollover()
        except OSError:
            if self.stream is None:
                self.stream = self._open()


def setup_logging(log_file: Path) -> logging.Logger:
    formatter = RedactingFormatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(),
                RotatingLogFile(log_file, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")]
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=handlers)
    return logging.getLogger("uninotifier")


def escape_md(text: str) -> str:
    """Escape the characters that are special in legacy Markdown."""
    return re.sub(r"([_*`\[])", r"\\\1", text or "")


# --------------------------------------------- Markdown as plain text

_LINK_OR_URL = re.compile(r"(?<!\\)\[((?:[^\]\\]|\\.)*)\]\(([^)\s]+)\)|https?://\S+")


_CODE_SPAN = re.compile(r"(?<!\\)`([^`\n]*)(?<!\\)`")


def _unmark(text: str) -> str:
    """Legacy Markdown -> plain text: the *, _ and ` markers go, escaped characters stay. Between two ` marks every
    character is itself: the "_" of a folder or file name is part of the name."""
    parts = _CODE_SPAN.split(text)                  # the odd parts stood between ` marks
    for n in range(0, len(parts), 2):
        parts[n] = re.sub(r"\\([_*`\[])", r"\1", re.sub(r"(?<!\\)[*_`]", "", parts[n]))
    return "".join(parts)


def plain_text(text: str) -> str:
    """What a Markdown message says, as plain text: [label](url) becomes "label (url)", addresses
    are kept exactly as they are (an "_" in a URL is not a marker)."""
    out, last = [], 0
    for match in _LINK_OR_URL.finditer(text or ""):
        out.append(_unmark(text[last:match.start()]))
        out.append(f"{_unmark(match.group(1))} ({match.group(2)})" if match.group(2) else match.group(0))
        last = match.end()
    out.append(_unmark((text or "")[last:]))
    return "".join(out)


# ------------------------------------------------------------------ to the app
#
# A message is light Markdown: its first line the title (*bold*), then what it says. feed.add_message keeps it (its
# sender may keep the same message too, with its kind and link: the two become one entry), and the phone is told.
# A message that cannot be kept (the feed busy or unreadable) counts as not delivered: its sender tries again later.

def _picture(picture):
    """`picture` as bytes, when it is a picture the app can show: callers may hand a function that reads it, so nothing
    is read unless it is kept. None otherwise. Never raises."""
    from uninotifier import feed
    try:
        data = picture() if callable(picture) else picture
    except Exception:
        log.warning("A picture for the app could not be read", exc_info=True)
        return None
    return data if isinstance(data, bytes) and feed.picture_kind(data) else None


def send_message(text: str, picture=None) -> bool:
    """Keep `text` for the app, with `picture` (bytes, or a function that reads them) beside it. Words alone, or a
    picture alone: a picture without words belongs to the message kept just before it (feed.attach_picture). True when kept. Never raises; a failure is logged only (a report would be
    one more message, kept here again). The Microsoft sign-in's number never comes here: the phone is told it by its
    own encrypted push (mfa._tell_app), never kept."""
    words = str(text or "")
    try:
        from uninotifier import feed
        if not words.strip():
            shown = _picture(picture)
            if shown is not None:
                feed.attach_picture(shown)
            return True
        if feed.add_message("other", words, held=True, picture=_picture(picture)):
            return True
        log.warning("A message for the app could not be kept (the feed is busy); tried again later")
    except Exception:
        log.warning("A message for the app could not be kept; tried again later", exc_info=True)
    return False


def clock12(hour: int, minute: int, second: int | None = None) -> str:
    """12-hour clock with am/pm: (14, 5) -> '2:05 PM'."""
    secs = f":{second:02d}" if second is not None else ""
    return f"{hour % 12 or 12}:{minute:02d}{secs} {'AM' if hour < 12 else 'PM'}"


def hhmm12(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    return clock12(h, m)


def format_timestamp(ts: float) -> str:
    """'Thu 3 Dec, 11:59 PM': how a date is said in a message; the year only when it is not this one."""
    try:
        dt = datetime.fromtimestamp(ts)
        year = "" if dt.year == datetime.now().year else f" {dt.year}"
        return f"{dt:%a} {dt.day} {dt:%b}{year}, {clock12(dt.hour, dt.minute)}"
    except (OverflowError, OSError, ValueError):
        return "?"


def audit_timestamp(ts: float | None = None) -> str:
    """When something happened (now by default), said the same way."""
    return format_timestamp(time.time() if ts is None else ts)
