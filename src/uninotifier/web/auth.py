"""
Who may open the web app: the owner, on the devices they paired — nobody else.

  pairing   `python -m uninotifier.web pair` makes a one-time link (PAIR_SECONDS, single use). The link opens a
            page with a Pair button: only that press (a POST from the app's own origin) spends the code, so a
            link preview or a scanner that fetches the link cannot use it up or take the session.
  sessions  a long random token in an HttpOnly, SameSite=Strict cookie, renewed while the device is used. Only a
            SHA-256 of each code and token is kept (data/web_auth.json): the file alone opens nothing. A session
            ends after SESSION_IDLE without a visit, when signed out, or when MAX_SESSIONS newer ones push it out.
  the file  written by the bot and by the pair command (another process): every change is one read-modify-write
            under fileio.write_lock. A file that exists but cannot be read is never taken as empty (that would
            sign every device out): the change is refused and checks answer "no" until it reads again. Reads
            are cached until the file's modification time changes.
  devices   Settings lists them by a public id (the start of a token's hash: it opens nothing), with the name you
            may give each. Signing another device out (forget) deletes its session: it must pair again with a new
            link from this PC. Its phone notifications stop with it (push.py drops what that session subscribed).

No password is ever asked or stored here: the link is the key, and it is shown only on the owner's own PC.
"""

import hashlib
import hmac
import json
import re
import secrets
import threading
import time

from uninotifier import fileio, paths

STATE_FILE = paths.DATA / "web_auth.json"
COOKIE = "uninotifier_session"
SECURE_COOKIE = "__Host-uninotifier_session"      # the name behind https (the browser then insists on Secure, Path=/)
PAIR_SECONDS = 10 * 60             # a pairing link works this long, once
SESSION_IDLE = 90 * 24 * 3600      # a device not seen this long must pair again
SEEN_EVERY = 3600                  # "last seen" is written (and the cookie renewed) at most this often
MAX_SESSIONS = 10                  # the oldest device is signed out beyond this many
DEVICE_LIMIT = 80                  # characters of the browser's name kept to tell devices apart
NAME_LIMIT = 30                    # characters of a name you give a device ("My iPhone")
ID_LENGTH = 16                     # hex characters of a device's public id (the start of its token's hash)
_ID = re.compile(r"[0-9a-f]{%d}" % ID_LENGTH)

FRESH_SECONDS = 2                  # a file changed this recently is always read again (not trusted to the cache)
OK, RENEW = "ok", "renew"          # check(): a live session; one whose cookie should be sent again

_lock = threading.Lock()
_cache: dict = {"mtime": None, "state": None}


class Unreadable(Exception):
    """data/web_auth.json exists but cannot be read: nothing is decided from it."""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0                 # a bad value counts as long ago: expired


def _load() -> dict:
    """The state (a fresh copy). Missing file: empty. Unreadable or not an object: Unreadable."""
    try:
        info = STATE_FILE.stat()
    except FileNotFoundError:
        return {"sessions": {}}
    except OSError as e:
        raise Unreadable(type(e).__name__) from e
    mtime = (info.st_mtime_ns, info.st_size)
    fresh = time.time() - info.st_mtime < FRESH_SECONDS     # Windows' clock ticks ~15 ms: two quick writes look alike
    cached = dict(_cache)                       # taken once: another thread's save may empty it meanwhile
    if cached["mtime"] != mtime or fresh:
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"sessions": {}}
        except (OSError, ValueError) as e:
            raise Unreadable(type(e).__name__) from e
        if not isinstance(state, dict):
            raise Unreadable("not an object")
        if not isinstance(state.get("sessions"), dict):
            state["sessions"] = {}
        cached = {"mtime": mtime, "state": state}
        _cache.update(cached)
    return json.loads(json.dumps(cached["state"]))


def _save(state: dict) -> None:
    fileio.write_json_atomic(STATE_FILE, state)
    _cache.update(mtime=None, state=None)


def new_pairing(now: float | None = None) -> str:
    """A fresh one-time code (it replaces any earlier one that was not used). Raises Unreadable."""
    now = time.time() if now is None else now
    code = secrets.token_urlsafe(24)
    with _lock, fileio.write_lock(STATE_FILE):
        state = _load()
        state["pairing"] = {"hash": _hash(code), "expires": now + PAIR_SECONDS}
        _save(state)
    return code


def pairing_open(code: str, now: float | None = None) -> bool:
    """Whether a code would pair now — without spending it (the page with the Pair button)."""
    now = time.time() if now is None else now
    try:
        pairing = _load().get("pairing")
    except Unreadable:
        return False
    return (isinstance(pairing, dict) and bool(code) and now <= _number(pairing.get("expires"))
            and hmac.compare_digest(_hash(code), str(pairing.get("hash", ""))))


def redeem(code: str, device: str = "", now: float | None = None) -> str | None:
    """A session token for a valid, unexpired, unused code; None otherwise. The code is spent either way
    once it matched, so a link that leaked after use opens nothing."""
    now = time.time() if now is None else now
    if not code:
        return None
    try:
        with _lock, fileio.write_lock(STATE_FILE):
            state = _load()
            pairing = state.get("pairing")
            if not isinstance(pairing, dict) or not hmac.compare_digest(_hash(code), str(pairing.get("hash", ""))):
                return None
            del state["pairing"]
            if now > _number(pairing.get("expires")):
                _save(state)
                return None
            token = secrets.token_urlsafe(32)
            state["sessions"][_hash(token)] = {"created": now, "seen": now, "device": (device or "")[:DEVICE_LIMIT]}
            for old in sorted(state["sessions"], key=lambda k: _number(state["sessions"][k].get("seen")))[:-MAX_SESSIONS]:
                del state["sessions"][old]
            _save(state)
    except (Unreadable, TimeoutError):
        return None
    return token


def check(token: str | None, now: float | None = None) -> str | None:
    """None when a cookie's token is not a live session; OK when it is; RENEW when it is and its "last seen" was
    just moved on (the caller sends the cookie again, so a device in use never reaches the cookie's end)."""
    if not token:
        return None
    now = time.time() if now is None else now
    key = _hash(token)
    try:
        session = _load()["sessions"].get(key)
        if not isinstance(session, dict):
            return None
        seen = _number(session.get("seen"))
        if now - seen <= SEEN_EVERY:
            return OK
        with _lock, fileio.write_lock(STATE_FILE):
            state = _load()
            session = state["sessions"].get(key)
            if not isinstance(session, dict):
                return None
            if now - _number(session.get("seen")) > SESSION_IDLE:
                del state["sessions"][key]
                _save(state)
                return None
            session["seen"] = now
            _save(state)
        return RENEW
    except (Unreadable, TimeoutError):
        return None


def sign_out(token: str | None) -> bool:
    if not token:
        return False
    try:
        with _lock, fileio.write_lock(STATE_FILE):
            state = _load()
            found = state["sessions"].pop(_hash(token), None)
            if found is not None:
                _save(state)
    except (Unreadable, TimeoutError):
        return False
    return found is not None


def session_id(token: str | None) -> str:
    """A device's public name in the app: the start of its token's hash. It opens nothing (the hash itself does not)."""
    return _hash(token)[:ID_LENGTH] if token else ""


def _key_of(state: dict, device_id) -> str | None:
    """The session whose public id this is; None for anything else (a short or odd id never matches several)."""
    if not (isinstance(device_id, str) and _ID.fullmatch(device_id)):
        return None
    return next((key for key in state["sessions"] if key[:ID_LENGTH] == device_id), None)


def clean_name(name) -> str | None:
    """A name you give a device: printable text, at most NAME_LIMIT characters; "" clears it; None when not text."""
    if not isinstance(name, str):
        return None
    return " ".join("".join(ch for ch in name if ch.isprintable()).split())[:NAME_LIMIT]


def forget(device_id, current: str | None) -> str:
    """Sign another device out for good: its session is gone, so it must pair again with a new link made on this PC.
    "" when done, else why not (this device signs out with sign_out; an unknown id changes nothing)."""
    try:
        with _lock, fileio.write_lock(STATE_FILE):
            state = _load()
            key = _key_of(state, device_id)
            if key is None:
                return "That device is not signed in any more."
            if current and key == _hash(current):
                return "This is the device you are using: sign out of it below."
            del state["sessions"][key]
            _save(state)
    except (Unreadable, TimeoutError):
        return "The list of devices could not be read — nothing was changed."
    return ""


def rename(device_id, name) -> str:
    """Give a device your own name ("My iPhone"); "" clears it. "" when done, else why not."""
    name = clean_name(name)
    if name is None:
        return "Type a name for the device."
    try:
        with _lock, fileio.write_lock(STATE_FILE):
            state = _load()
            key = _key_of(state, device_id)
            if key is None:
                return "That device is not signed in any more."
            if name:
                state["sessions"][key]["name"] = name
            else:
                state["sessions"][key].pop("name", None)
            _save(state)
    except (Unreadable, TimeoutError):
        return "The list of devices could not be read — nothing was changed."
    return ""


def live_ids(now: float | None = None) -> set[str] | None:
    """The public ids of the devices still signed in (not idle past SESSION_IDLE); None when the file cannot be read."""
    now = time.time() if now is None else now
    try:
        sessions = _load()["sessions"]
    except Unreadable:
        return None
    return {key[:ID_LENGTH] for key, s in sessions.items()
            if isinstance(s, dict) and now - _number(s.get("seen")) <= SESSION_IDLE}


def devices() -> list[dict]:
    """The signed-in devices, most recently seen first: a public id (no token or hash leaves this module), the
    browser's own name, the name you gave it, when it paired and when it was last used."""
    try:
        sessions = _load()["sessions"]
    except Unreadable:
        return []
    return sorted(({"id": key[:ID_LENGTH], "device": s.get("device", ""), "name": clean_name(s.get("name")) or "",
                    "created": s.get("created"), "seen": s.get("seen")}
                   for key, s in sessions.items() if isinstance(s, dict)), key=lambda s: -_number(s["seen"]))
