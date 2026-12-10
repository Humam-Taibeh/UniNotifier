"""
The feed: the last KEEP things the bot told you, for the web app's Inbox (and, later, its push notifications).

Only kept while the web app is on (WEB_APP=true): without it nothing new is written. Each entry is what the message
said, as plain text — {"id", "at", "kind", "title", "text", "url"}, and for a Moodle item the app can act on, "file"
(the saved file, relative to the archive: the app opens it) and "cmid" + "done" (its Mark as done) — never a password
or a code (those never become
messages in the first place). The scheduled check and the bot both add to it, so every change is one
read-modify-write under fileio.write_lock. Adding never raises: a feed that cannot be written is logged and the
message itself has already gone out.

State: data/web_feed.json — a list, oldest first.
"""

import logging
import re
import secrets
import time

from uninotifier import envcheck, fileio, paths

log = logging.getLogger("uninotifier")

FEED_FILE = paths.DATA / "web_feed.json"
KEEP = 200                     # entries kept (the oldest go first)
TEXT_LIMIT = 2500              # characters of a message's text kept (a longer one is cut at a word, with "…")
TITLE_LIMIT = 200
LOCK_WAIT = 2                  # seconds to wait for the file: an entry lost beats a notification run held up
KINDS = ("moodle", "message", "notification", "grade", "reminder", "lecture", "alert", "signin", "other")   # signin: entries kept before sign-ins were pushed straight (mfa._tell_app)
# alert: a problem of the bot itself (failsafe, a failed check): its picture only, red when it is bad news
# lecture: a lecture about to start: its meeting link and your attendance, nothing else
PICTURES = paths.DATA / "feed_pictures"          # the picture a message was sent with, one file per entry
PICTURE_MAX = 8 * 1024 * 1024
PICTURE_KINDS = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg"}
PICTURE_NAME = re.compile(r"[0-9a-f]{16}\.(?:png|jpg)")
ATTACH_WINDOW = 60             # seconds: a picture sent on its own belongs to the message just before it
LEADING_SYMBOLS = re.compile(r"^[^\w؀-ۿ]+")     # "💬 New Moodle Message" -> "New Moodle Message"


def enabled() -> bool:
    return envcheck.value("WEB_APP").lower() == "true"


def _load() -> list:
    try:
        entries = fileio.read_json_cached(FEED_FILE)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def clip(text: str, limit: int) -> str:
    """`text` whole when it fits in `limit` characters; else cut where a word ends (not past the limit, "…" counted),
    ending in "…" — never in the middle of a word, unless one word alone is longer than most of the limit."""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    end = max(cut.rfind(" "), cut.rfind("\n"))
    if end >= limit * 0.6 and not text[limit - 1].isspace():
        cut = cut[:end]
    return cut.rstrip(" \n\t·,;:-—") + "…"


def split(markdown: str) -> tuple[str, str]:
    """A chat message's (title, text) as plain words: the first line, then the rest."""
    from uninotifier import notifier
    lines = [line.strip() for line in notifier.plain_text(markdown or "").splitlines()]
    lines = [line for line in lines if line]
    # the app shows its own icon; a line that leads into what follows ("...the best one possible:") is a title alone
    title = LEADING_SYMBOLS.sub("", lines[0]).rstrip(" :") if lines else ""
    return title, "\n".join(lines[1:])


_CMID = re.compile(r"\d{1,12}")


def _extra(extra: dict | None) -> dict:
    """What the app can do with an entry: open its saved file (a relative path inside the archive, never absolute or
    climbing out) and tick its Mark as done (a Moodle id)."""
    kept = {}
    path = (extra or {}).get("file")
    if isinstance(path, str) and 0 < len(path) <= 400:
        path = path.replace("\\", "/")
        if not path.startswith("/") and ":" not in path and ".." not in path.split("/"):
            kept["file"] = path
    cmid = (extra or {}).get("cmid")
    if isinstance(cmid, (str, int)) and _CMID.fullmatch(str(cmid)):
        kept.update(cmid=str(cmid), done=bool((extra or {}).get("done")))
    if (extra or {}).get("danger") is True:
        kept["danger"] = True
    return kept


def picture_kind(data) -> str | None:
    """"png" / "jpg" when the bytes are such a picture of a sane size, else None (never kept, never served)."""
    if not isinstance(data, (bytes, bytearray)) or not 0 < len(data) <= PICTURE_MAX:
        return None
    return next((ext for magic, ext in PICTURE_KINDS.items() if bytes(data[:len(magic)]) == magic), None)


def _keep_picture(entry: dict, picture) -> None:
    """Write the picture beside the feed and name it in the entry (inside the lock: one writer at a time)."""
    ext = picture_kind(picture)
    if ext is None:
        return
    name = f"{entry['id']}.{ext}"
    PICTURES.mkdir(parents=True, exist_ok=True)
    fileio.write_bytes_atomic(PICTURES / name, bytes(picture))
    entry["picture"] = name


def _prune_pictures(entries: list) -> None:
    """A picture whose entry has left the feed goes too."""
    kept = {e.get("picture") for e in entries}
    try:
        for path in PICTURES.glob("*"):
            if path.name not in kept:
                path.unlink(missing_ok=True)
    except OSError as e:
        log.warning("Feed: an old picture could not be removed (%s)", type(e).__name__)


def picture_path(entry_id):
    """The picture of one entry, by the entry's id; never a path from the request. None when there is none."""
    entry = find(entry_id)
    name = (entry or {}).get("picture")
    if not isinstance(name, str) or not PICTURE_NAME.fullmatch(name):
        return None
    path = PICTURES / name
    return path if path.is_file() else None


def attach_picture(picture, now: float | None = None) -> bool:
    """A picture sent on its own (after its message): kept with the newest entry when that came in the last
    ATTACH_WINDOW seconds and has no picture yet. Never raises."""
    if not enabled() or picture_kind(picture) is None or not FEED_FILE.exists():
        return False
    now = time.time() if now is None else now
    try:
        with fileio.write_lock(FEED_FILE, wait=LOCK_WAIT):
            entries = _load()
            last = max(entries, key=_when, default=None)
            if last is None or last.get("picture") or now - _when(last) > ATTACH_WINDOW:
                return False
            _keep_picture(last, picture)
            fileio.write_json_atomic(FEED_FILE, entries)
    except (OSError, ValueError, TimeoutError) as e:
        log.warning("Feed: a picture was not kept (%s)", type(e).__name__)
        return False
    return True


HELD_MERGE = 30                # seconds: a message held from the paused chat and the sender's own entry are one


def add(kind: str, title: str, text: str = "", url: str | None = None, now: float | None = None,
        extra: dict | None = None, held: bool = False, picture=None) -> bool:
    """Keep one entry. Returns whether it was kept (False when the web app is off or the file is busy/unreadable).
    `held`: a message the paused chat did not send (notifier.held keeps every one, so none is lost). When its sender
    then keeps it too (the same title, within HELD_MERGE), the two become one entry with the sender's kind and link."""
    if not enabled() or not (title or text):
        return False
    from uninotifier.notifier import redact
    entry = {"id": secrets.token_hex(8), "at": time.time() if now is None else now,
             "kind": kind if kind in KINDS else "other", "title": clip(redact(LEADING_SYMBOLS.sub("", str(title))), TITLE_LIMIT),
             "text": clip(redact(str(text or "")), TEXT_LIMIT),
             "url": url if isinstance(url, str) and url.startswith("https://") else None, **_extra(extra)}
    if held:
        entry["held"] = True
    try:
        with fileio.write_lock(FEED_FILE, wait=LOCK_WAIT):
            entries = _load()
            same = None if held else next((e for e in reversed(entries) if e.get("held") and e.get("title") == entry["title"]
                                           and abs(entry["at"] - _when(e)) < HELD_MERGE), None)
            if same is not None:
                same.update({k: v for k, v in entry.items() if k not in ("id", "at")})
                same.pop("held", None)
                if picture is not None and not same.get("picture"):
                    _keep_picture(same, picture)
            else:
                if picture is not None:
                    _keep_picture(entry, picture)
                entries.append(entry)
            fileio.write_json_atomic(FEED_FILE, entries[-KEEP:])
            if len(entries) > KEEP or picture is not None:
                _prune_pictures(entries[-KEEP:])
    except ValueError as e:                           # the file is there but unreadable: the feed has stopped
        from uninotifier import failsafe
        failsafe.bug("feed:unreadable", "The web app's Inbox stopped recording", e,
                     f"{FEED_FILE.name} cannot be read. Delete it (in data\\) and the Inbox starts again, empty.")
        return False
    except (OSError, TimeoutError) as e:
        log.warning("Feed: not kept (%s)", type(e).__name__)
        return False
    if not held:                                      # a held one waits for its sender's entry (merged), or the next look
        _wake_push()
    return True


def _wake_push() -> None:
    """The bot's push thread looks at once, not at its next tick (in the scheduled check's process it changes nothing:
    the bot sees the file change within a second). Never fails the entry, which is kept already."""
    try:
        from uninotifier.web import push
        push.wake()
    except Exception as e:
        from uninotifier import failsafe
        failsafe.bug("feed:wake", "Phone notifications could not be woken", e, "They still go out within a second.")


def add_message(kind: str, markdown: str, url: str | None = None, extra: dict | None = None,
                held: bool = False, picture=None) -> bool:
    title, text = split(markdown)
    return add(kind, title, text, url, extra=extra, held=held, picture=picture)


def record(kind: str, markdown: str, url: str | None = None, extra: dict | None = None) -> bool:
    """add_message for a message that has ALREADY gone out: never raises, whatever happens, so keeping it can never
    make a delivered message look failed (and be sent again). Anything unexpected is reported through failsafe."""
    try:
        return add_message(kind, markdown, url, extra)
    except Exception as e:
        from uninotifier import failsafe
        log.exception("Feed: keeping a message failed")
        failsafe.bug("feed:record", "The web app's Inbox could not keep a message", e,
                     "The message itself went out; only the app's Inbox misses it.")
        return False


def find(entry_id) -> dict | None:
    """One entry by its id (the app names an entry, never a path or a Moodle id); None when it is gone."""
    if not isinstance(entry_id, str) or not re.fullmatch(r"[0-9a-f]{16}", entry_id):
        return None
    return next((e for e in recent(KEEP) if e.get("id") == entry_id), None)


def set_done(cmid: str, done: bool) -> bool:
    """Mark as done changed on Moodle: every entry of that activity says so. False when the web app is off or it could
    not be written; nothing is written when no entry changes."""
    if not enabled() or not FEED_FILE.exists():
        return False
    try:
        with fileio.write_lock(FEED_FILE, wait=LOCK_WAIT):
            entries = _load()
            changed = [e for e in entries if e.get("cmid") == cmid and e.get("done") != bool(done)]
            for entry in changed:
                entry["done"] = bool(done)
            if changed:
                fileio.write_json_atomic(FEED_FILE, entries)
    except (OSError, ValueError, TimeoutError) as e:
        log.warning("Feed: Mark as done not kept (%s)", type(e).__name__)
        return False
    return True


def recent(limit: int = 50) -> list[dict]:
    """The newest entries first. An unreadable feed reads as empty (the Inbox says so; nothing is overwritten)."""
    try:
        entries = _load()
    except (OSError, ValueError):
        return []
    return sorted(entries, key=lambda e: -_when(e))[:limit]


def _when(entry: dict) -> float:
    try:
        return float(entry.get("at") or 0)
    except (TypeError, ValueError):
        return 0.0
