"""
The web app's server: a small threaded HTTP server inside the bot (Python's own http.server, no new package),
listening on this PC only (127.0.0.1:WEB_PORT). It is the way in: always on while the bot runs.

  pages     a fixed list of files from web/static (STATIC): no path from a request ever reaches the disk.
  data      /api/... needs a paired device's session (auth.py); without one: 401, nothing else said.
  pairing   GET /pair?code=... only shows a page with a Pair button (a link preview or a scanner fetching the
            link spends nothing); its POST turns the one-time code into a session cookie.
  guards    the Host header must be this PC (or WEB_HOST, the tunnel's https name — the tunnel must pass the
            original Host on) so a web page elsewhere cannot reach it through DNS rebinding; a POST must carry
            exactly one of the app's own origins; every answer has a strict Content-Security-Policy, no framing,
            no referrer; a request body is at most MAX_BODY.
  slow      a silent connection is dropped after TIMEOUT, and a whole request has REQUEST_SECONDS to arrive. Only a
  senders   request that is all here takes one of the MAX_CONNECTIONS places, and gives it back before its answer is
            sent; at most MAX_ARRIVING are being read, the longest one let go for a newer. So a sender that never
            finishes keeps nobody waiting.
  cookies   HttpOnly, SameSite=Strict; behind WEB_HOST also Secure under the __Host- name. Renewed while in use.
  speed     the pages go gzipped to a browser that takes it, each with an ETag (a copy it has: 304, no body); sw.js
            names its cache after a hash of the other pages (BUILD_MARK), so a new version is a new service worker.
  logs      no request line is logged (a pairing code travels in one); a failure inside a request is logged
            redacted and reported through failsafe, never printed raw.
"""

import contextlib
import gzip
import hashlib
import html
import io
import json
import logging
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from uninotifier import envcheck, failsafe, notifier
from uninotifier.web import auth, data
from uninotifier.web import arabic

log = logging.getLogger("uninotifier")

DEFAULT_PORT = 8765
BIND = "127.0.0.1"
TIMEOUT = 15                                   # seconds a connection may stay silent
REQUEST_SECONDS = 20                           # seconds a whole request (line, headers, body) has to arrive
LOOK_EVERY = 0.25                              # seconds a read waits before it looks whether it was let go
STATIC_DIR = Path(__file__).resolve().parent / "static"
STYLES = ("css/10-tokens.css", "css/20-frame.css", "css/30-page.css", "css/40-today-courses.css", "css/50-me-grades-plan.css",
          "css/60-sheets-motion.css", "css/70-register.css", "css/80-desktop.css")      # the app's styles, served as one /app.css in this order
SCRIPTS = ("js/10-strings.js", "js/20-routes.js", "js/22-core.js", "js/30-data.js", "js/40-sheets.js", "js/45-sidebar.js", "js/50-today.js", "js/60-courses.js", "js/70-me.js", "js/72-guest.js", "js/80-settings.js", "js/90-register.js", "js/91-register-courses.js", "js/92-register-week.js", "js/93-register-rules.js", "js/94-register-schedule.js", "js/95-frame.js")   # the app's scripts, in the order the page runs them
STATIC = {                                     # the request path -> (the file in web/static, its media type)
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/icon-180.png": ("icon-180.png", "image/png"),          # the iPhone's Home Screen icon (it takes no SVG)
    "/icon-192.png": ("icon-192.png", "image/png"),          # notifications, Android
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/fonts/ReadexPro.ttf": ("fonts/ReadexPro.ttf", "font/ttf"),    # Readex Pro (SIL OFL 1.1, fonts/OFL.txt)
}
STATIC.update({"/" + name: (name, "text/javascript; charset=utf-8") for name in SCRIPTS})
PACKED = {"index.html", "app.css", *SCRIPTS, "sw.js", "manifest.webmanifest", "icon.svg", "fonts/ReadexPro.ttf"}  # gzipped
BUILD_MARK = "__BUILD__"            # in sw.js: replaced by a hash of the other pages (a new version: a new worker)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
       "object-src 'none'")
SCREENS = {"/api/today": "today", "/api/inbox": "inbox", "/api/degree": "degree",       # the path -> data.<function>
           "/api/settings": "settings", "/api/tasks": "tasks_screen", "/api/week": "week",
           "/api/finals": "finals_screen", "/api/courses": "courses_screen",
           "/api/grades": "grades_screen", "/api/record": "record", "/api/guest": "guest",
           "/api/portal-code": "portal_code", "/api/signin": "microsoft_signin", "/api/register": "register_screen"}
ACTIONS = ("/api/settings", "/api/check", "/api/reminders", "/api/absences", "/api/finals-check",
           "/api/attend-day", "/api/marks", "/api/gpa-plan", "/api/guest", "/api/portal-code", "/api/signin", "/api/done", "/api/update",
           "/api/push/subscribe", "/api/push/unsubscribe", "/api/push/test",
           "/api/register", "/api/record", "/api/lectures")   # POST: web/actions.py
FILES = {"/api/registration.png": ("registration", "image/png"),     # the registration page as the last look saw it
         "/api/photo": ("photo", ""),                               # your photo (its type read from its bytes)
         "/api/timetable.png": ("png", "image/png"),                # the weekly timetable (data.timetable_file)
         "/api/timetable.pdf": ("pdf", "application/pdf")}
SAVED_TYPES = {".pdf": ("application/pdf", "inline"), ".png": ("image/png", "inline"),   # a saved lecture file: how
               ".jpg": ("image/jpeg", "inline"), ".jpeg": ("image/jpeg", "inline"),     # it opens (the rest downloads)
               ".gif": ("image/gif", "inline"), ".webp": ("image/webp", "inline")}
MAX_FILE = 25 * 1024 * 1024         # bytes of a saved file the app opens (a phone holds it whole; a bigger one: Moodle)
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
MAX_BODY = 16 * 1024
SLOW_SCREEN = 1.0                  # seconds: a screen's data slower than this is logged (to find what makes the app wait)
PAIR_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Pair this device · UniNotifier</title><link rel="stylesheet" href="/app.css"></head>
<body><main class="main"><section class="pair">
<h1 class="display">Pair this device</h1>
<p class="muted">UniNotifier will open on this device from now on. Only press it on your own phone or computer.</p>
<p class="muted" lang="ar" dir="rtl">اكبس الزر عشان تربط هالجهاز. اكبسه بس على تلفونك أو كمبيوترك.</p>
<p class="muted">Opened inside WhatsApp or another app? Open this page in Safari (iPhone) or Chrome first: the link works once.</p>
<p class="muted" lang="ar" dir="rtl">فاتح من جوّا واتساب أو تطبيق تاني؟ افتح الصفحة بسفاري (آيفون) أو كروم قبل ما تكبس: الرابط بشتغل مرة وحدة.</p>
<form method="post" action="/pair"><input type="hidden" name="code" value="{code}">
<button class="btn primary" type="submit">Pair this device · اربط</button></form>
</section></main></body></html>"""


def port() -> int:
    try:
        value = int(envcheck.value("WEB_PORT") or DEFAULT_PORT)
    except ValueError:
        return DEFAULT_PORT
    return value if 1024 <= value <= 65535 else DEFAULT_PORT


def public_host() -> str:
    return envcheck.value("WEB_HOST").strip().lower()


def allowed_hosts() -> set[str]:
    return LOCAL_HOSTS | ({public_host()} if public_host() else set())


def host_name(header: str) -> str:
    """'127.0.0.1:8765' -> '127.0.0.1'; '[::1]:80' -> '::1'."""
    header = (header or "").strip().lower()
    if header.startswith("["):
        return header[1:header.find("]")] if "]" in header else ""
    return header.rsplit(":", 1)[0] if ":" in header else header


PAIR_FAILS = 10                # wrong pairing codes a minute before the next ones are turned away
MAX_CONNECTIONS = 32           # requests worked on at once; more wait
MAX_ARRIVING = 64              # requests being read at once; one more lets the longest one go
_pair_failed: list = []
_pair_lock = threading.Lock()


def _pair_blocked() -> bool:
    """True when too many wrong codes came in the last minute (a guess costs a file read and a lock)."""
    now = time.time()
    with _pair_lock:
        _pair_failed[:] = [t for t in _pair_failed if now - t < 60]
        return len(_pair_failed) >= PAIR_FAILS


def _pair_fail() -> None:
    with _pair_lock:
        _pair_failed.append(time.time())


class _Arriving(io.RawIOBase):
    """A request as it arrives, with one deadline for all of it: TIMEOUT only bounds a silence, so a sender of
    one byte now and then would keep its place for ever."""

    def __init__(self, sock):
        super().__init__()
        self.sock, self.since, self.dropped = sock, time.monotonic(), False

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        until = min(time.monotonic() + TIMEOUT, self.since + REQUEST_SECONDS)
        try:
            while not self.dropped:
                left = until - time.monotonic()
                if left <= 0:
                    raise TimeoutError("the request took too long to arrive")
                # short waits: being let go is noticed here (Windows does not wake a waiting read)
                self.sock.settimeout(min(LOOK_EVERY, left))
                with contextlib.suppress(TimeoutError):
                    return self.sock.recv_into(buffer)
            raise ConnectionAbortedError("let go for a newer request")
        finally:
            self.sock.settimeout(TIMEOUT)          # the answer's own limit


class Handler(BaseHTTPRequestHandler):
    server_version = "UniNotifier"
    sys_version = ""
    timeout = TIMEOUT
    working = False                                # holding one of the server's places

    def setup(self):
        super().setup()
        self.rfile.close()
        self.arriving = _Arriving(self.connection)
        self.rfile = io.BufferedReader(self.arriving)
        self.server.admit(self.arriving)

    def _arrived(self) -> None:
        """The whole request is here: it takes one of the places for those being worked on."""
        self.server.arriving.discard(self.arriving)
        self.server.places.acquire()
        self.working = True

    def _worked(self) -> None:
        """The answer is ready: a slow reader of it holds no place."""
        if self.working:
            self.working = False
            self.server.places.release()

    def finish(self):
        self.server.arriving.discard(self.arriving)
        self._worked()
        super().finish()

    def log_message(self, format, *args):             # noqa: A002 - the base class's name
        pass                                          # a pairing code travels in the request line

    # ---------------------------------------------------------------- answers

    def _send(self, status: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8",
              extra: list | None = None, cache: str = "no-store") -> None:
        self._worked()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if status != 304:                             # a 304's length would be taken as the file's (RFC 9110 8.6)
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")   # "no-referrer" makes a browser send Origin: null on a POST
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if self._secure():                            # behind the tunnel's https name: https only, from now on
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for name, value in extra or []:
            self.send_header(name, value)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (ConnectionError, TimeoutError):     # the page closed or moved on before the answer came (as handle_error)
            log.info("Web app: the page left before its answer was sent")
            self.close_connection = True

    def _json(self, status: int, payload, extra: list | None = None) -> None:
        headers = getattr(self, "headers", None)                 # none yet on a request that could not be read
        if headers is not None and headers.get("X-Language") == "ar" and isinstance(payload, dict):
            payload = arabic.answer(payload)
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", extra=extra)

    def _secure(self) -> bool:
        """The tunnel's https name: Secure cookies. This PC's own http address cannot carry them."""
        return bool(public_host()) and host_name(self.headers.get("Host", "")) == public_host()

    def _cookie_name(self) -> str:
        return auth.SECURE_COOKIE if self._secure() else auth.COOKIE

    def _token(self) -> str | None:
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie") or "")
        except cookies.CookieError:
            return None
        morsel = jar.get(self._cookie_name())
        return morsel.value if morsel else None

    def _set_cookie(self, token: str) -> tuple[str, str]:
        flags = f"; HttpOnly; SameSite=Strict; Path=/; Max-Age={auth.SESSION_IDLE}" + ("; Secure" if self._secure() else "")
        return "Set-Cookie", f"{self._cookie_name()}={token}{flags}"

    def _host_ok(self) -> bool:
        return host_name(self.headers.get("Host", "")) in allowed_hosts()

    def _origin_ok(self) -> bool:
        """Exactly one of the app's own origins (scheme, name and port): another site, or another program on
        this PC serving a page from a different port, is refused."""
        own = {f"http://127.0.0.1:{self.server.server_address[1]}", f"http://localhost:{self.server.server_address[1]}"}
        if public_host():
            own.add(f"https://{public_host()}")
        return (self.headers.get("Origin") or "").strip().lower() in own

    def _body(self) -> bytes | None:
        """The request body (at most MAX_BODY); None after answering a bad or too large one."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._json(400, {"error": "bad length"})
            return None
        if length < 0:
            self._json(400, {"error": "bad length"})
            return None
        if length > MAX_BODY:
            self._json(413, {"error": "too large"})
            return None
        return self.rfile.read(length) if length else b""

    # ---------------------------------------------------------------- routes

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._arrived()
        if not self._host_ok():
            return self._send(421, b"Unknown host")
        url = urlsplit(self.path)
        if url.path == "/pair":                        # shows the button; never spends the code
            code = parse_qs(url.query).get("code", [""])[0]
            if not auth.pairing_open(code):
                return self._send(403, "This pairing link is not valid any more. Make a new one on your PC.".encode())
            return self._send(200, PAIR_PAGE.replace("{code}", html.escape(code, quote=True)).encode("utf-8"),
                              "text/html; charset=utf-8")
        if url.path.startswith("/api/"):
            state = auth.check(self._token())
            if not state:
                return self._json(401, {"error": "not paired"})
            renew = [self._set_cookie(self._token())] if state == auth.RENEW else None
            if url.path in FILES:
                return self._file(*FILES[url.path], renew or [])
            if url.path.startswith("/api/file/"):
                return self._saved_file(url.path[len("/api/file/"):], renew or [])
            if url.path.startswith("/api/picture/"):
                return self._feed_picture(url.path[len("/api/picture/"):], renew or [])
            screen = SCREENS.get(url.path)
            if screen:
                started = time.monotonic()
                try:
                    payload = getattr(data, screen)()
                except Exception as e:                # one unreadable file must not leave the app blank
                    log.exception("Web app: the %s data failed", screen)
                    failsafe.bug(f"bot:web-{screen}", f"The web app's {screen.title()} screen is failing", e,
                                 "The rest of the app works; this screen shows an error until it is fixed.")
                    return self._json(500, {"error": "unavailable"})
                if screen == "settings":                   # which of the devices listed is the one asking
                    payload = {**payload, "this_device": auth.session_id(self._token())}
                took = time.monotonic() - started
                if took > SLOW_SCREEN:                     # our own name in the log, never the request's
                    log.info("Web app: the %s screen took %.1f s", screen, took)
                return self._json(200, payload, extra=renew)      # a browser gone meanwhile is no bug (handle_error)
            if url.path == "/api/session":
                return self._json(200, {"paired": True}, extra=renew)
            return self._json(404, {"error": "not found"})
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            cache = "no-cache"          # the ETag answers 304: a new build is never mixed with old scripts
            tag = self.server.etags[name]
            extra = [("ETag", tag), ("Vary", "Accept-Encoding")]
            if tag in [t.strip() for t in self.headers.get("If-None-Match", "").split(",")]:
                return self._send(304, b"", kind, extra=extra, cache=cache)      # the browser's own copy is this one
            body = self.server.static[name]
            if name in self.server.packed and "gzip" in self.headers.get("Accept-Encoding", "").lower():
                body = self.server.packed[name]
                extra.append(("Content-Encoding", "gzip"))
            return self._send(200, body, kind, extra=extra, cache=cache)
        return self._send(404, b"Not found")

    def do_POST(self):
        if not self._host_ok():
            return self._send(421, b"Unknown host")
        if not self._origin_ok():
            return self._json(403, {"error": "cross-site request"})
        body = self._body()
        if body is None:
            return None
        self._arrived()
        path = urlsplit(self.path).path
        if path == "/pair":
            code = parse_qs(body.decode("utf-8", "replace")).get("code", [""])[0]
            if _pair_blocked() and not auth.pairing_open(code):      # a stranger's guesses never lock the owner out
                return self._send(429, b"Too many tries. Wait a minute.")
            token = auth.redeem(code, self.headers.get("User-Agent", ""))
            if not token:
                _pair_fail()
                return self._send(403, "This pairing link is not valid any more. Make a new one on your PC.".encode())
            return self._send(303, b"", extra=[("Location", "/"), self._set_cookie(token)])
        token = self._token()
        if not auth.check(token):
            return self._json(401, {"error": "not paired"})
        if path == "/api/sign-out":
            auth.sign_out(token)
            self._forget_push(auth.session_id(token))
            gone = f"{self._cookie_name()}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0" + ("; Secure" if self._secure() else "")
            return self._json(200, {"signed_out": True}, extra=[("Set-Cookie", gone)])
        if path == "/api/devices":                     # another device: sign it out for good, or name it
            request = self._json_request(body)
            if request is None:
                return None
            return self._devices(request, token)
        if path == "/api/timing":                      # how long this opening took on the device: numbers, logged
            request = self._json_request(body)
            if request is None:
                return None
            log.info("Web app: opened on a device in %s", _opening(request))
            return self._json(200, {"saved": True})
        if path in ACTIONS:
            request = self._json_request(body)
            if request is None:
                return None
            return self._act(path, request, token)
        return self._json(404, {"error": "not found"})

    def _json_request(self, body: bytes) -> dict | None:
        """A JSON object sent by the app; None after answering anything else (an HTML form cannot send JSON)."""
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            self._json(415, {"error": "json only"})
            return None
        try:
            request = json.loads(body or b"{}")
        except ValueError:
            request = None
        if not isinstance(request, dict):
            self._json(400, {"error": "bad json"})
            return None
        return request

    def _forget_push(self, session: str) -> None:
        """A signed-out device gets no more notifications. A failure here is reported, never stops the sign-out."""
        try:
            from uninotifier.web import push
            push.forget_session(session)
        except Exception as e:
            log.exception("Web app: the notifications of a signed-out device could not be dropped")
            failsafe.bug("bot:web-push-forget", "A signed-out device's notifications could not be dropped", e,
                         "Switch notifications off on that device, or pair again and sign it out.")

    def _devices(self, request: dict, token: str | None) -> None:
        """POST /api/devices {action: "forget" | "rename", id, name}: answers the Settings data, this device marked."""
        from uninotifier.web import actions
        action, device = request.get("action"), request.get("id")
        if action == "forget":
            problem = auth.forget(device, token)
            if not problem:
                self._forget_push(device)
                log.info("Web app: a device was signed out from another one")
        elif action == "rename":
            problem = auth.rename(device, request.get("name"))
        else:
            problem = "Unknown action."
        if problem:
            return self._json(400, {"error": problem})
        try:
            return self._json(200, {**actions.state(), "this_device": auth.session_id(token)})
        except Exception as e:                      # done all the same: never "failed" (the app reloads Settings)
            log.exception("Web app: the Settings data failed after a device change")
            failsafe.bug("bot:web-settings", "The web app's Settings screen is failing", e, "The device change itself was saved.")
            return self._json(200, {"saved": True})

    def _act(self, path: str, request: dict, token: str | None = None) -> None:
        from uninotifier.web import actions                 # the bot's own Settings and its actions
        try:
            if path == "/api/settings":
                saved, note = actions.switch(request.get("name"), request.get("on"))
                if not saved:
                    return self._json(400, {"error": note or "Not saved."})
                return self._json(200, {**actions.state(), "note": note})     # saved; a note says what still blocks it
            if path.startswith("/api/push/"):
                from uninotifier.web import push
                if path == "/api/push/subscribe":
                    problem = push.subscribe(request.get("endpoint"), request.get("keys"), self.headers.get("User-Agent", ""),
                                             session=auth.session_id(token))
                    return self._json(400, {"error": problem}) if problem else self._json(200, {"devices": push.devices()})
                if path == "/api/push/unsubscribe":
                    push.unsubscribe(request.get("endpoint"))
                    return self._json(200, {"devices": push.devices()})
                return self._json(200, {"sent": push.test()})
            if path == "/api/record":                   # Transcript & balance → Read from the portal
                started, problem = actions.record_read()
                return self._json(200, {"started": True}) if started else self._json(409, {"error": problem})
            if path == "/api/finals-check":
                started, problem = actions.finals_check()
                return self._json(200, {"started": True}) if started else self._json(409, {"error": problem})
            if path == "/api/lectures":                 # "I have finished my lectures", and back
                done, problem = actions.lectures(request)
                if not done:
                    return self._json(400, {"error": problem})
                return self._after_change("today", "The choice itself was saved.")
            if path == "/api/absences":
                done, problem = actions.absence(request)
                if not done:
                    return self._json(400, {"error": problem})
                try:
                    return self._json(200, data.week())
                except Exception as e:                  # changed all the same: never "failed" (a retry would count twice)
                    log.exception("Web app: the week screen failed after an absence change")
                    failsafe.bug("bot:web-week", "The web app's Week screen is failing", e, "The absence itself was saved.")
                    return self._json(200, {"saved": True})
            if path == "/api/attend-day":
                done, problem = actions.attend_day(request)
                if not done:
                    return self._json(400, {"error": problem})
                return self._after_change("week", "The absences themselves were saved.")
            if path == "/api/marks":
                done, problem = actions.marks(request)
                if not done:
                    return self._json(400, {"error": problem})
                return self._after_change("grades_screen", "The mark itself was saved.")
            if path == "/api/portal-code":              # YOUR sign-in's verification code: handed over, never kept
                from uninotifier.bot import portal_flow
                if portal_flow.code_waiting() is None:
                    return self._json(409, {"error": "The portal is not waiting for a code now."})
                if not portal_flow.submit_code(request.get("code")):
                    return self._json(400, {"error": "Type the code the portal sent you."})
                return self._json(200, {"sent": True})
            if path == "/api/done":                     # Mark as done on Moodle, pressed in Updates
                answer, status = actions.mark_done(request)
                return self._json(status, answer)
            if path == "/api/update":                   # a new version: look, or install the one looked at
                answer, status = actions.update(request)
                return self._json(status, answer)
            if path == "/api/signin":                   # the Microsoft sign-in: a code or "text me": handed over, never kept
                from uninotifier import mfa
                waits = mfa.waiting()
                if waits is None:
                    return self._json(409, {"error": "No Microsoft sign-in is waiting now."})
                if request.get("choice") == "sms":
                    if not mfa.ask_for_sms():
                        return self._json(409, {"error": "This sign-in no longer takes a text message."})
                    return self._json(200, {"sent": True})
                if waits["expects"] != "code":
                    return self._json(409, {"error": "This sign-in is not waiting for a code."})
                if not mfa.submit_code(request.get("code")):
                    return self._json(400, {"error": "Type the code Microsoft sent you."})
                return self._json(200, {"sent": True})
            if path == "/api/guest":                    # another student's record, once (web/guest.py)
                from uninotifier.web import guest
                answer, problem = guest.act(request)
                return self._json(200, answer) if answer else self._json(400, {"error": problem})
            if path == "/api/register":                 # the registration helper's page (web/register.py)
                from uninotifier.web import register
                answer, problem = register.act(request)
                return self._json(200, answer) if answer else self._json(400, {"error": problem})
            if path == "/api/gpa-plan":
                answer, problem = actions.gpa_plan(request)
                return self._json(200, answer) if answer else self._json(400, {"error": problem})
            if path == "/api/reminders":
                done, problem = actions.reminder(request)
                if not done:
                    return self._json(400, {"error": problem})
                try:
                    return self._json(200, data.tasks_screen())
                except Exception as e:                  # saved all the same: never "failed" (a retry would add it twice)
                    log.exception("Web app: the tasks screen failed after a reminder change")
                    failsafe.bug("bot:web-tasks", "The web app's Tasks screen is failing", e, "The reminder itself was saved.")
                    return self._json(200, {"saved": True})
            started = actions.check_now()
            return self._json(200 if started else 409, {"started": started})
        except Exception as e:
            known = next((p for p in ACTIONS if p == path), "an action")   # our own text in the log, never the request's
            log.exception("Web app: %s failed", known)
            failsafe.bug("bot:web-action", f"The web app's {known} failed", e, "The rest of the app works.")
            return self._json(500, {"error": "unavailable"})


    def _file(self, kind: str, media: str, extra: list) -> None:
        """A file the app shows or saves: its path comes from data.timetable_file, never from the request."""
        try:
            found = data.timetable_file(kind)
            body = found.read_bytes() if found else None
        except Exception as e:
            log.exception("Web app: the timetable %s failed", kind)
            failsafe.bug("bot:web-timetable", "The web app's timetable picture is failing", e,
                         "The timetable's PDF may still open.")
            return self._json(500, {"error": "unavailable"})
        if body is None:
            return self._json(404, {"error": "no timetable"})
        if kind == "photo":
            from uninotifier import profile
            media = profile.kind(body)
            if media is None:
                return self._json(404, {"error": "no photo"})
        # the app keeps a copy (its own store, never the browser's cache: no-store) and asks with its tag: the same
        # picture answers 304, with no body, so it opens at once from the copy
        tag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
        extra = [("ETag", tag), *extra]
        if tag in [t.strip() for t in self.headers.get("If-None-Match", "").split(",")]:
            return self._send(304, b"", media, extra=extra)
        name = "Photo" if kind == "photo" else "Registration.png" if kind == "registration" else "Weekly Timetable." + kind
        return self._send(200, body, media, extra=[("Content-Disposition", f'inline; filename="{name}"'), *extra])

    def _feed_picture(self, entry_id: str, extra: list) -> None:
        """The picture an Updates entry was sent with, named by the entry: the path comes from the feed, never from
        the request, and it is served only when its bytes are a picture."""
        from uninotifier import feed
        try:
            found = feed.picture_path(entry_id)
            body = found.read_bytes() if found else None
        except OSError:
            body = None
        ext = feed.picture_kind(body)
        if ext is None:
            return self._json(404, {"error": "no picture"})
        return self._send(200, body, "image/png" if ext == "png" else "image/jpeg",
                          extra=[("Content-Disposition", f'inline; filename="Picture.{ext}"'), *extra])

    def _saved_file(self, entry_id: str, extra: list) -> None:
        """A file a Moodle notification saved, named by its Updates entry: the path comes from the feed and must be a
        file inside the archive, never from the request. Pictures and PDFs open in place; anything else (a web page
        too) is only ever downloaded."""
        from uninotifier import archive, feed
        entry = feed.find(entry_id)
        found = body = None
        try:
            if entry and entry.get("file"):
                found = archive.ensure_inside_archive(archive.ARCHIVE_ROOT / entry["file"])
                if found.is_file() and found.stat().st_size > MAX_FILE:
                    return self._json(413, {"error": "This file is too big for the app. Open it on Moodle."})
                if found.is_file():
                    body = found.read_bytes()
        except (OSError, archive.ArchiveBoundaryError):
            body = None
        if body is None:
            return self._json(404, {"error": "This file is no longer on the PC."})
        suffix = found.suffix.lower()
        kind, shown = SAVED_TYPES.get(suffix, ("application/octet-stream", "attachment"))
        return self._send(200, body, kind, cache="private, no-store", extra=[
            ("Content-Disposition", f"{shown}; filename*=UTF-8''{quote(found.name)}"), *extra])

    def _after_change(self, screen: str, saved: str) -> None:
        """A change was saved: answer with the screen it shows on. A screen that fails to build is reported, and the
        answer is still a success (the change is in; a retry would make it twice)."""
        try:
            return self._json(200, getattr(data, screen)())
        except Exception as e:
            log.exception("Web app: the %s screen failed after a change", screen)
            failsafe.bug(f"bot:web-{screen}", f"The web app's {screen} screen is failing", e, saved)
            return self._json(200, {"saved": True})


def _opening(request: dict) -> str:
    """An opening's times as the device measured them (ms since it began to open), told in our own words: only
    numbers in range and a real true reach the log, never a text from the request. -1: that part failed."""
    def took(name: str) -> str:
        value = request.get(name)
        if value == -1 and not isinstance(value, bool):
            return "failed"
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 600_000:
            return f"{value / 1000:.1f} s"
        return "-"
    worker = "yes" if request.get("worker") is True else "no"
    source = "the network" if request.get("fetched") is True else "the phone"
    origin = request.get("origin")                    # the device's clock when it began: how long ago, by ours
    ago = "-"
    if isinstance(origin, (int, float)) and not isinstance(origin, bool):
        since = time.time() * 1000 - origin
        ago = f"{since / 1000:.1f} s" if -600_000 < since < 3_600_000 else "-"
    return (f"page {took('page')}, app.js {took('script')}, app.css {took('css')}, font {took('font')}, "
            f"parsed {took('ready')}, script ran {took('boot')}, storage read {took('stored')}, "
            f"first screen {took('screen')}, "
            f"fresh data {took('fresh')} (worker {worker}, page from {source}; began {ago} ago by this PC's clock)")


def read_static(name: str) -> bytes:
    """One served file; app.css is its parts (STYLES) joined in order, so a page asks for one stylesheet."""
    if name == "app.css":
        return b"\n".join((STATIC_DIR / part).read_bytes().strip() for part in STYLES) + b"\n"
    return (STATIC_DIR / name).read_bytes()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128      # the base class waits for only 5: the tunnel opens a dozen connections at once (the app's
                                  # files), and on Windows the ones beyond the queue are refused, which the tunnel shows as 502

    def admit(self, request) -> None:
        """A new request is arriving. Past MAX_ARRIVING the one arriving longest is let go: the newest, the owner's
        own among them, is always read at once."""
        waiting = [r for r in list(self.arriving) if not r.dropped]
        self.arriving.add(request)
        if len(waiting) >= MAX_ARRIVING:
            min(waiting, key=lambda r: r.since).dropped = True

    def __init__(self, *args, **kwargs):
        self.places = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.arriving: set = set()                 # the requests not fully here yet (_Arriving)
        # the app's files, read once (before the port is taken): the pages a browser gets always match this server's
        # code — an app.js from a newer copy on disk would ask for screens this running server does not have yet
        self.static = {name: read_static(name) for name, _ in STATIC.values()}
        pages = hashlib.sha256()
        for name in sorted(n for n in self.static if n != "sw.js"):
            pages.update(name.encode() + b"\0" + self.static[name] + b"\0")
        self.build = pages.hexdigest()[:12]
        self.static["sw.js"] = self.static["sw.js"].replace(BUILD_MARK.encode(), self.build.encode())
        self.etags = {name: f'"{hashlib.sha256(body).hexdigest()[:16]}"' for name, body in self.static.items()}
        self.packed = {name: gzip.compress(self.static[name], 9, mtime=0) for name in PACKED}
        super().__init__(*args, **kwargs)

    def handle_error(self, request, client_address):
        """A request that failed: logged redacted and reported (the base class prints a raw traceback)."""
        import sys
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return                                    # the browser went away, or stayed silent: nothing to tell
        log.error("Web app: a request failed — %s", notifier.redact(f"{type(exc).__name__}: {exc}"))
        failsafe.bug("bot:web-request", "A web app request failed", exc, "The app may show an error once.")


def make_server(port_number: int | None = None) -> Server:
    return Server((BIND, DEFAULT_PORT if port_number is None else port_number), Handler)


def loop() -> None:
    """The bot's web thread: serves until the bot stops."""
    try:
        server = make_server(port())
    except OSError as e:
        log.warning("Web app: port %d is taken (%s) — set WEB_PORT in .env", port(), type(e).__name__)
        failsafe.report("bot:web-port", "The app could not start: its port is taken",
                        f"Port {port()} is used by another program. Set another WEB_PORT in .env and restart the bot.",
                        wait=False)
        return
    log.info("Web app: on http://%s:%d", BIND, server.server_address[1])
    try:
        server.serve_forever()
    except Exception as e:
        log.exception("Web app failed")
        failsafe.bug("bot:web", "The web app stopped", e, "Restart the bot to bring the app back.")


def start() -> threading.Thread:
    """The web thread, started; the bot's pulse watches it (bot/app.py: alive_beat)."""
    thread = threading.Thread(target=loop, name="web", daemon=True)
    thread.start()
    return thread
