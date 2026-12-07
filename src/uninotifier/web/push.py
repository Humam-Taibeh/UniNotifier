"""
Push notifications for the web app (Web Push): what the bot tells you reaches the phone even when the app is closed.

  the key        a P-256 key of this PC (data/web_push_key.pem, made once). Its public half is given to the browser when
                 it subscribes; a push is signed with it (VAPID, RFC 8292), so the push service knows it is this server.
  subscriptions  each device that switched notifications on gives an address at its push service (Apple, Google,
                 Mozilla, Microsoft) and two keys (data/web_push.json). Only those services' addresses are accepted, so a
                 subscription can never make the bot send requests anywhere else.
  each push      encrypted for that device alone (RFC 8291, aes128gcm): the push service carries it but cannot read it.
                 A device the service says is gone (404, 410) is forgotten.
  what is sent   every entry of the feed (feed.py) — what the chat got — sent by the bot's push thread a few seconds
                 later, oldest first; the first look only remembers where the feed is (no flood of old messages).
  quiet hours    off until switched on (Settings; 23:00–07:00 by default). Inside them only a reminder, or a Microsoft
                 sign-in that waits for you, is pushed; the rest waits and comes as ONE notification when they end (a
                 single one as itself). The chat is unchanged.

The private key never leaves data/, never reaches a log or a message. Requests have a timeout. Never raises out of loop().
"""

import base64
import hashlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from uninotifier import envcheck, failsafe, feed, fileio, paths

log = logging.getLogger("uninotifier")

KEY_FILE = paths.DATA / "web_push_key.pem"
STATE_FILE = paths.DATA / "web_push.json"
PUSH_HOSTS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
TIMEOUT = (5, 10)                  # seconds to reach a push service, then to get its answer
TICK_BUDGET = 30                   # seconds one look may spend sending (an unreachable service is skipped after that)
MAX_AGE = 3600                     # a feed entry older than this is not pushed by itself (after the bot was off) ...
MISSED_AGE = 24 * 3600             # ... but as one "you missed" notification, up to a day old (older: Updates only)
KEEP_PUSHED = 400                  # ids of pushed entries remembered (each entry is pushed once)
TTL = 24 * 3600                    # a push the phone does not take within a day is dropped by the service
TICK = 1                           # seconds between looks at the feed (a look only reads two files' times)
SLOW_TICK = 5                      # ... while no push service answers, or quiet hours hold something
PER_TICK = 5                       # at most this many feed entries are pushed in one look (the rest the next)
PAYLOAD_MAX = 3800                 # bytes of a notification's content: a push service takes 4096 once encrypted (the
                                   # content + 103), so the whole message goes, cut at a word only when it cannot
TITLE_LIMIT = 120                  # characters of a notification's title
MAX_DEVICES = 10

_lock = threading.Lock()
_key_lock = threading.Lock()


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ------------------------------------------------------------------ the server's key (VAPID)

_key_cache: dict = {}


def private_key() -> ec.EllipticCurvePrivateKey:
    """This PC's push key, made on first use (data/ is your Windows account's only), then kept in memory. A key file
    that cannot be read raises ValueError (never replaced on its own: every device would have to subscribe again)."""
    with _key_lock:
        if _key_cache.get("path") == KEY_FILE:
            return _key_cache["key"]
        try:
            key = serialization.load_pem_private_key(KEY_FILE.read_bytes(), password=None)
        except FileNotFoundError:
            key = ec.generate_private_key(ec.SECP256R1())
            KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
            fileio.write_text_atomic(KEY_FILE, key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode("ascii"))
        _key_cache.update(path=KEY_FILE, key=key)
        return key


def raw_public(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def public_key() -> str:
    """What the browser needs to subscribe (applicationServerKey)."""
    return b64(raw_public(private_key()))


def vapid_header(endpoint: str, now: float | None = None) -> str:
    """Authorization: a 12-hour ES256 token for the push service's origin, with this server's public key."""
    now = time.time() if now is None else now
    parts = urlsplit(endpoint)
    host = envcheck.value("WEB_HOST").strip().lower()
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(now) + 12 * 3600,
              "sub": f"https://{host}" if host else "https://localhost"}      # never a personal e-mail
    signing = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode()) + "." + \
        b64(json.dumps(claims, separators=(",", ":")).encode())
    key = private_key()
    r, s = decode_dss_signature(key.sign(signing.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    token = signing + "." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={token}, k={b64(raw_public(key))}"


# ------------------------------------------------------------------ one message, for one device (RFC 8291)

def _hkdf(salt: bytes, info: bytes, length: int, ikm: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def encrypt(payload: bytes, p256dh: str, auth: str, sender=None, salt: bytes | None = None) -> bytes:
    """The aes128gcm body for one device: salt, record size, the sender's public key, then the ciphertext.
    `sender` and `salt` are fresh for every message (fixed only by the RFC's test vector)."""
    ua_public = unb64(p256dh)
    auth_secret = unb64(auth)
    sender = sender or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    as_public = raw_public(sender)
    shared = sender.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = _hkdf(auth_secret, b"WebPush: info\x00" + ua_public + as_public, 32, shared)
    cek = _hkdf(salt, b"Content-Encoding: aes128gcm\x00", 16, ikm)
    nonce = _hkdf(salt, b"Content-Encoding: nonce\x00", 12, ikm)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)          # one record: the last-record delimiter
    return salt + (4096).to_bytes(4, "big") + bytes([len(as_public)]) + as_public + body


# ------------------------------------------------------------------ subscriptions

def allowed(endpoint) -> bool:
    if not isinstance(endpoint, str) or len(endpoint) > 1000:
        return False
    try:
        parts = urlsplit(endpoint)
        host = (parts.hostname or "").lower()
    except ValueError:                                  # "https://[" and the like
        return False
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in PUSH_HOSTS)


def _load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state = state if isinstance(state, dict) else {}
    if not isinstance(state.get("subs"), dict):
        state["subs"] = {}
    return state


def _save(state: dict) -> None:
    fileio.write_json_atomic(STATE_FILE, state)


def _id(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode("utf-8")).hexdigest()[:24]


def subscribe(endpoint, keys, device: str = "", now: float | None = None, session: str = "") -> str:
    """Keep a device's subscription: "" when kept, else why not. `session`: the public id of the signed-in device
    that subscribed (auth.session_id), so signing that device out stops its notifications too."""
    if not allowed(endpoint):
        return "That push address is not one of the known push services."
    p256dh, auth = (keys or {}).get("p256dh") if isinstance(keys, dict) else None, (keys or {}).get("auth") if isinstance(keys, dict) else None
    try:
        if not (isinstance(p256dh, str) and isinstance(auth, str)) or len(unb64(p256dh)) != 65 or len(unb64(auth)) != 16:
            return "The push keys are not valid."
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p256dh))
    except (ValueError, TypeError):
        return "The push keys are not valid."
    with _lock:
        state = _load()
        if not state["subs"]:                           # the first device: only what comes from now on
            state["pushed"], state["since"] = [], time.time() if now is None else now
        state["subs"][_id(endpoint)] = {"endpoint": endpoint, "p256dh": p256dh, "auth": auth, "key": public_key(),
                                        "device": (device or "")[:80], "created": time.time() if now is None else now,
                                        "session": session or ""}
        for old in sorted(state["subs"], key=lambda k: state["subs"][k].get("created", 0))[:-MAX_DEVICES]:
            del state["subs"][old]
        _save(state)
    return ""


def unsubscribe(endpoint) -> bool:
    if not isinstance(endpoint, str):
        return False
    with _lock:
        state = _load()
        found = state["subs"].pop(_id(endpoint), None)
        if found:
            _save(state)
    return found is not None


def devices() -> int:
    return len(_load()["subs"])


def sessions() -> list[str]:
    """The public ids of the signed-in devices that get notifications (Settings shows a bell beside them)."""
    return sorted({sub.get("session") for sub in _load()["subs"].values() if sub.get("session")})


def forget_session(session: str) -> int:
    """A device was signed out: drop what it subscribed. A subscription made before devices were named is left alone
    (it cannot be told whose it is, and dropping it could silence the phone you use); each device names its own the
    next time the app opens there, and the push service drops the rest once their device is gone."""
    if not session:
        return 0
    with _lock:
        state = _load()
        gone = [key for key, sub in state["subs"].items() if sub.get("session") == session]
        for key in gone:
            del state["subs"][key]
        if gone:
            _save(state)
    if gone:
        log.info("Push: %d subscription(s) of a signed-out device dropped", len(gone))
    return len(gone)


# ------------------------------------------------------------------ quiet hours

URGENT = ("message", "grade", "reminder", "signin")     # pushed at once by the service (Urgency: high)
QUIET_DEFAULT = {"on": False, "from": "23:00", "to": "07:00"}
QUIET_BYPASS = ("reminder", "signin")   # a reminder you set for the night still comes on time (a sign-in is pushed straight, mfa._tell_app)
_HHMM = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


def quiet(state: dict | None = None) -> dict:
    """Quiet hours as kept (off, 23:00–07:00 until changed): an unreadable value reads as the default."""
    kept = (state if state is not None else _load()).get("quiet")
    kept = kept if isinstance(kept, dict) else {}
    out = dict(QUIET_DEFAULT)
    if isinstance(kept.get("on"), bool):
        out["on"] = kept["on"]
    for key in ("from", "to"):
        if isinstance(kept.get(key), str) and _HHMM.fullmatch(kept[key]):
            out[key] = kept[key]
    return out


def set_quiet(on, start, end) -> str:
    """Switch quiet hours and set them: "" when kept, else why not."""
    if not isinstance(on, bool) or not all(isinstance(v, str) and _HHMM.fullmatch(v) for v in (start, end)):
        return "Pick a start and an end, like 23:00 and 07:00."
    if start == end:
        return "Quiet hours need a start and an end that differ."
    with _lock:
        state = _load()
        state["quiet"] = {"on": on, "from": start, "to": end}
        _save(state)
    _seen_files["retry"] = True                         # looked at again at once: what waited may go now
    return ""


def chat_paused() -> bool:
    """Settings → Pause Slack notifications: the bot's own notifications reach the app only (notifier.held). Only
    while the web app is on and a device gets notifications — never a pause that leaves you told nothing."""
    if envcheck.value("WEB_APP").lower() != "true":
        return False
    state = _load()
    return bool(state.get("chat_paused")) and bool(state.get("subs"))


def set_chat_paused(on) -> str:
    """Pause the chat's notifications for the phone, or bring them back: "" when kept, else why not."""
    if not isinstance(on, bool):
        return "Choose on or off."
    with _lock:
        state = _load()
        if on and not state.get("subs"):
            return "Turn on notifications on this device first, so nothing is missed."
        state["chat_paused"] = on
        _save(state)
    return ""


_wake = threading.Event()


def wake() -> None:
    """A feed entry was just kept in this process: look now, not at the next tick."""
    _wake.set()


def _minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def last_window(q: dict, now: float) -> tuple[float, float, bool]:
    """(start, end, inside): the quiet window now in, or the last one that ended (local time, across midnight)."""
    moment = datetime.fromtimestamp(now)
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    start_m, end_m = _minutes(q["from"]), _minutes(q["to"])
    length = (end_m - start_m) % (24 * 60)
    for back in (0, 1, 2):                              # the newest window that has started
        start = midnight - timedelta(days=back) + timedelta(minutes=start_m)
        if start <= moment:
            end = start + timedelta(minutes=length)
            return start.timestamp(), end.timestamp(), moment < end
    return 0.0, 0.0, False


def summary(entries: list[dict], title: str = "{n} updates while it was quiet") -> bytes:
    """One notification for what waited through quiet hours (or was missed while the bot was off)."""
    titles = [str(e.get("title") or "") for e in entries if e.get("title")]
    return _fitted(title.format(n=len(entries)), " · ".join(titles[:3]), "quiet")


# ------------------------------------------------------------------ sending

def _fitted(title: str, body: str, tag: str) -> bytes:
    """A notification's content as JSON, within PAYLOAD_MAX bytes: the body whole when it fits, else cut at a word
    with "…" (as much as fits); the title the same way, within TITLE_LIMIT."""
    from uninotifier.feed import clip
    title = clip(title, TITLE_LIMIT)
    limit = len(body)
    while True:
        payload = json.dumps({"title": title, "body": clip(body, limit), "url": "/#updates", "tag": tag},
                             ensure_ascii=False).encode("utf-8")
        if len(payload) <= PAYLOAD_MAX or limit <= 1:
            return payload
        limit = max(1, min(limit - 1, int(limit * PAYLOAD_MAX / len(payload))))     # bytes per character vary


def message(entry: dict) -> bytes:
    """The notification's content (the service worker shows it): title, body, where a tap goes."""
    return _fitted(str(entry.get("title") or "UniNotifier"), str(entry.get("text") or ""), str(entry.get("id") or ""))


def send(sub: dict, payload: bytes, urgent: bool = False) -> int:
    """One push; returns the service's HTTP status (0 when it could not be reached)."""
    try:
        resp = requests.post(sub["endpoint"], data=encrypt(payload, sub["p256dh"], sub["auth"]), timeout=TIMEOUT,
                             allow_redirects=False,
                             headers={"Authorization": vapid_header(sub["endpoint"]), "TTL": str(TTL),
                                      "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
                                      "Urgency": "high" if urgent else "normal"})
    except requests.RequestException as e:
        log.info("Push: the push service could not be reached (%s)", type(e).__name__)
        return 0
    return resp.status_code


GONE = (401, 403, 404, 410)        # the device unsubscribed, or it subscribed with another key of this PC


def send_all(payload: bytes, urgent: bool = False, budget: float = TICK_BUDGET) -> tuple[int, int]:
    """Push to every device, within `budget` seconds; a device its service says is gone is forgotten.
    Returns (how many took it, how many could not be reached)."""
    sent, unreachable, gone = 0, 0, []
    deadline = time.monotonic() + budget
    current = public_key()
    from uninotifier.web import auth
    live = auth.live_ids()                              # None: the devices file cannot be read — nobody is cut off
    for key, sub in list(_load()["subs"].items()):
        if sub.get("key") not in (None, current):       # subscribed with a key this PC no longer has
            gone.append(key)
            continue
        if live is not None and sub.get("session") and sub["session"] not in live:
            gone.append(key)                            # its device was signed out, or unused past SESSION_IDLE
            continue
        if time.monotonic() > deadline:
            unreachable += 1
            continue
        status = send(sub, payload, urgent)
        if 200 <= status < 300:
            sent += 1
        elif status in GONE:
            gone.append(key)
        elif status:
            log.warning("Push: the push service answered %d", status)
        else:
            unreachable += 1
    if gone:
        with _lock:
            state = _load()
            for key in gone:
                state["subs"].pop(key, None)
            _save(state)
        log.info("Push: %d device(s) no longer subscribed — forgotten", len(gone))
        if not _load()["subs"]:
            log.warning("Push: no device is subscribed any more - nothing reaches a phone until one is paired again")
    return sent, unreachable


def _record(what: str, took: int, unreachable: int) -> None:
    """One line in bot.log for every notification: what it was and how many devices took it, so a notification that
    never arrived can be traced afterwards. One that no device took (the service refused it, or none is subscribed)
    is a warning and is told to the owner once (failsafe); the next one that arrives says it is fixed."""
    what = " ".join(str(what).split())[:80]          # one line: a title can never start a forged log line
    late = f", {unreachable} not reached" if unreachable else ""
    if took:
        log.info('Push: "%s" delivered to %d device(s)%s', what, took, late)
        failsafe.resolve("bot:push-nobody", "✅ Phone notifications reach your phone again.", wait=False)
    elif unreachable:
        log.info('Push: "%s" waits - no device reached (no internet?); tried again shortly', what)
    else:
        log.warning('Push: "%s" reached no device - none subscribed, or the push service refused it', what)
        failsafe.report("bot:push-nobody", "Phone notifications reach no device",
                        detail="Open UniNotifier on your phone: Me - Settings - Phone notifications. If it asks to be "
                               "paired, make a new link on the PC: .venv\\Scripts\\python -m uninotifier.web pair",
                        wait=False)


def test() -> int:
    return send_all(json.dumps({"title": "UniNotifier", "body": "Notifications are on for this device. 🎉",
                                "url": "/#settings", "tag": "test"}).encode("utf-8"), urgent=True, budget=20)[0]


_seen_files: dict = {}


def _changed() -> bool:
    """Whether the feed or the devices changed since the last look (files are read again only then)."""
    stamp = []
    for path in (feed.FEED_FILE, STATE_FILE):
        try:
            stamp.append(path.stat().st_mtime_ns)
        except OSError:
            stamp.append(None)
    if _seen_files.get("stamp") == stamp and not _seen_files.get("retry"):
        return False
    _seen_files["stamp"] = stamp
    return True


def tick(now: float | None = None) -> int:
    """Push the feed entries not pushed yet (oldest first), each once by its id: one up to MAX_AGE old by itself; older
    ones (the bot was off while the check sent them), up to MISSED_AGE, together as one "you missed" notification. An
    entry no device could be reached for is tried again next look. Returns how many entries were pushed."""
    now = time.time() if now is None else now
    if not _changed():
        return 0
    state = _load()
    if not state["subs"]:
        return 0
    if "since" not in state:                            # devices from before this rule: from now on only
        with _lock:
            state = _load()
            state["since"], state["pushed"] = now, [e.get("id") for e in feed.recent(feed.KEEP)]
            _save(state)
        return 0
    pushed = set(state.get("pushed") or [])
    since = float(state["since"])
    q = quiet(state)
    start, end, inside = last_window(q, now) if q["on"] else (0.0, 0.0, False)
    _seen_files["retry"] = False
    floor = max(since, now - MAX_AGE)
    if q["on"] and not inside and now - end < MAX_AGE:  # quiet hours just ended: what waited comes now, as one
        held = [e for e in feed.recent(feed.KEEP) if e.get("id") not in pushed and e.get("kind") not in QUIET_BYPASS
                and max(since, start) <= feed._when(e) < end]
        if len(held) > 1:
            took, unreachable = send_all(summary(held))
            _record(f"{len(held)} updates while it was quiet", took, unreachable)
            if not took and unreachable:
                _seen_files["retry"] = _seen_files["slow"] = True
                return 0
            _remember([e.get("id") for e in held])
            return len(held)
        floor = max(since, min(floor, start))           # a single one that waited goes as itself
    if not inside:                                      # the bot was off a while: what it never pushed comes now, as one
        missed = [e for e in feed.recent(feed.KEEP) if e.get("id") not in pushed
                  and max(since, now - MISSED_AGE) <= feed._when(e) < floor]
        if missed:
            took, unreachable = send_all(summary(missed, "{n} updates you missed") if len(missed) > 1
                                         else message(missed[0]))
            _record(f"{len(missed)} update(s) you missed", took, unreachable)
            if not took and unreachable:
                _seen_files["retry"] = _seen_files["slow"] = True
                return 0
            _remember([e.get("id") for e in missed])
            return len(missed)
    fresh = sorted((e for e in feed.recent(feed.KEEP) if e.get("id") not in pushed and feed._when(e) >= floor),
                   key=feed._when)
    if inside:                                          # quiet: only a reminder goes now, the rest waits
        fresh = [e for e in fresh if e.get("kind") in QUIET_BYPASS]
        if any(e.get("id") not in pushed and e.get("kind") not in QUIET_BYPASS and feed._when(e) >= max(since, start)
               for e in feed.recent(feed.KEEP)):
            _seen_files["retry"] = _seen_files["slow"] = True   # looked at again until the window ends (sent as one)
    fresh = fresh[:PER_TICK]
    done = 0
    for entry in fresh:
        took, unreachable = send_all(message(entry), urgent=entry.get("kind") in URGENT)
        _record(str(entry.get("title") or "UniNotifier")[:80], took, unreachable)
        if not took and unreachable:                    # nobody reached (no network): the next look tries again
            _seen_files["retry"] = _seen_files["slow"] = True
            break
        _remember([entry.get("id")])                    # remembered one by one: never sent twice
        done += 1
    if len(fresh) == PER_TICK:
        _seen_files["retry"] = True                     # more are waiting: look again at once
    return done


def _remember(ids: list) -> None:
    with _lock:
        state = _load()
        state["pushed"] = (list(state.get("pushed") or []) + list(ids))[-KEEP_PUSHED:]
        _save(state)


def loop() -> None:
    """The bot's push thread."""
    while True:
        try:
            tick()
        except Exception as e:
            log.exception("Push notifications failed")
            failsafe.bug("bot:push", "Phone notifications are failing", e, "Slack still gets every message.")
        _wake.wait(SLOW_TICK if _seen_files.pop("slow", False) else TICK)   # offline, or quiet: no need to hurry
        _wake.clear()


def start() -> bool:
    if envcheck.value("WEB_APP").lower() != "true":
        return False
    threading.Thread(target=loop, name="push", daemon=True).start()
    return True
