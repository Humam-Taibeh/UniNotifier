"""The web app: pairing a device, the server's guards, what the screens are fed, and the app's own files."""

import http.client
import io
import json
import os
import re
import tempfile
import threading
import time
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode


def app_js() -> str:
    from support import app_js as joined
    return joined()


def _isolated_auth(tmp: str):
    from uninotifier.web import auth
    keep = auth.STATE_FILE
    auth.STATE_FILE = Path(tmp) / "web_auth.json"
    auth._cache.update(mtime=None, state=None)
    return auth, keep


def test_a_pairing_link_works_once_and_only_for_a_while():
    """The link is the key: it works once, for PAIR_SECONDS; looking at it spends nothing; a wrong or reused one
    opens nothing; only hashes are kept on disk; a device unseen for SESSION_IDLE, signed out, or pushed out by
    MAX_SESSIONS newer ones is out; a device in use is renewed (at most every SEEN_EVERY)."""
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        try:
            code = auth.new_pairing(now=1000)
            assert auth.pairing_open(code, now=1001) and auth.pairing_open(code, now=1002), "looking spends nothing"
            assert not auth.pairing_open("wrong", now=1001) and not auth.pairing_open("", now=1001)
            assert not auth.pairing_open(code, now=1000 + auth.PAIR_SECONDS + 1)
            assert auth.redeem("wrong", now=1001) is None and auth.redeem("", now=1001) is None
            token = auth.redeem(code, "iPhone Safari", now=1002)
            assert token and auth.check(token, now=1003) == auth.OK and auth.check("forged", now=1003) is None
            assert auth.check(None) is None and not auth.pairing_open(code, now=1004)
            assert auth.redeem(code, now=1004) is None, "a link works once"
            saved = auth.STATE_FILE.read_text(encoding="utf-8")
            assert token not in saved and code not in saved, "only hashes are kept"
            assert auth.devices()[0]["device"] == "iPhone Safari"
            assert auth.check(token, now=1002 + auth.SEEN_EVERY + 1) == auth.RENEW, "in use: renewed"
            assert auth.check(token, now=1002 + auth.SEEN_EVERY + 2) == auth.OK, "renewed at most once an hour"

            late = auth.new_pairing(now=2000)
            assert auth.redeem(late, now=2000 + auth.PAIR_SECONDS + 1) is None
            assert auth.redeem(late, now=2001) is None, "an expired link is spent too"

            assert auth.check(token, now=1002 + auth.SEEN_EVERY + 1 + auth.SESSION_IDLE + 1) is None, "idle: pair again"
            fresh = auth.redeem(auth.new_pairing(now=3000), now=3000)
            assert auth.sign_out(fresh) and auth.check(fresh, now=3001) is None and not auth.sign_out(fresh)
            assert not auth.sign_out(None)

            tokens = [auth.redeem(auth.new_pairing(now=4000 + n), now=4000 + n) for n in range(auth.MAX_SESSIONS + 2)]
            assert auth.check(tokens[0], now=4100) is None and auth.check(tokens[1], now=4100) is None
            assert auth.check(tokens[-1], now=4100) and len(auth.devices()) == auth.MAX_SESSIONS

            # an unreadable file is never taken as empty: nothing is decided, nothing is wiped
            good = auth.STATE_FILE.read_text(encoding="utf-8")
            auth.STATE_FILE.write_text("not json", encoding="utf-8")
            assert auth.check(tokens[-1], now=4100) is None and auth.devices() == []
            assert auth.redeem("anything") is None and not auth.sign_out(tokens[-1]) and not auth.pairing_open("x")
            try:
                auth.new_pairing()
                raise AssertionError("a pairing written over an unreadable file would sign every device out")
            except auth.Unreadable:
                pass
            assert auth.STATE_FILE.read_text(encoding="utf-8") == "not json"
            auth.STATE_FILE.write_text("[1]", encoding="utf-8")
            assert auth.check(tokens[-1], now=4100) is None
            auth.STATE_FILE.write_text(good, encoding="utf-8")
            assert auth.check(tokens[-1], now=4100), "readable again: every device is still there"

            # odd values in the file count as long ago, never a crash
            state = json.loads(good)
            next(iter(state["sessions"].values()))["seen"] = "soon"
            state["pairing"] = {"hash": "x", "expires": None}
            auth.STATE_FILE.write_text(json.dumps(state), encoding="utf-8")
            assert len(auth.devices()) == auth.MAX_SESSIONS and not auth.pairing_open("x")
            auth.STATE_FILE.write_text(json.dumps({"sessions": "broken"}), encoding="utf-8")
            assert auth.devices() == []
        finally:
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


class _Server:
    """The real server on a free port of this PC, for one test."""

    def __init__(self):
        from uninotifier.web import server
        self.httpd = server.make_server(0)
        self.port = self.httpd.server_address[1]
        self.origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def ask(self, method, path, host=None, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", host or f"127.0.0.1:{self.port}")
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            if body is not None and "Content-Length" not in (headers or {}):
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body)
            resp = conn.getresponse()
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
        finally:
            conn.close()

    def pair(self, code, host=None, origin=None):
        form = {"Content-Type": "application/x-www-form-urlencoded", **(origin or self.origin)}
        return self.ask("POST", "/pair", host=host, headers=form, body=urlencode({"code": code}).encode())

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def test_the_server_queues_a_burst_of_connections():
    """The tunnel opens a dozen connections at once for the app's files; the base class's queue of 5 refused the rest
    on Windows (a 502 for the last scripts, and a page stuck on its spinner)."""
    from uninotifier.web import server
    assert server.Server.request_queue_size >= 64


def test_the_server_serves_only_paired_devices():
    """Pages are a fixed list (no path reaches the disk); data needs a paired device; a foreign Host is refused
    (DNS rebinding); a POST must carry exactly the app's own origin; opening the link (GET or HEAD, as a link
    preview does) spends nothing; strict security headers on every answer; bad request sizes are refused."""
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        try:
            status, headers, body = srv.ask("GET", "/")
            assert status == 200 and b"<title>UniNotifier</title>" in body
            assert "script-src 'self'" in headers["content-security-policy"] and "frame-ancestors 'none'" in headers["content-security-policy"]
            assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff"
            assert headers["referrer-policy"] == "same-origin", "no-referrer would make every POST carry Origin: null"
            for path in ("/app.css", "/js/10-strings.js", "/js/95-frame.js", "/sw.js", "/manifest.webmanifest", "/icon.svg"):
                assert srv.ask("GET", path)[0] == 200, path
            assert srv.ask("HEAD", "/app.css")[2] == b""

            assert srv.ask("GET", "/", host="attacker.example")[0] == 421, "DNS rebinding: a foreign Host is refused"
            for path in ("/../.env", "/..%2f.env", "/static/app.js", "/app.js", "/js/../../.env", "/data/web_auth.json"):
                assert srv.ask("GET", path)[0] == 404, path

            status, _, body = srv.ask("GET", "/api/today")
            assert status == 401 and json.loads(body) == {"error": "not paired"}
            assert srv.ask("GET", "/api/today", headers={"Cookie": f"{auth.COOKIE}=forged"})[0] == 401
            assert srv.ask("GET", "/api/today", headers={"Cookie": "\x7fbroken"})[0] == 401

            # the link shows a Pair button; GET and HEAD (a link preview, a scanner) never spend the code
            code = auth.new_pairing()
            assert srv.ask("GET", "/pair?code=nope")[0] == 403
            status, _, page = srv.ask("GET", "/pair?code=" + code)
            assert status == 200 and f'value="{code}"'.encode() in page and b'action="/pair"' in page
            assert srv.ask("HEAD", "/pair?code=" + code)[0] == 200 and auth.pairing_open(code), "nothing spent"
            assert srv.pair(code, origin={"Origin": "https://evil.example"})[0] == 403 and auth.pairing_open(code)
            assert srv.pair("wrong")[0] == 403
            status, headers, _ = srv.pair(code)
            cookie = headers["set-cookie"]
            assert status == 303 and headers["location"] == "/" and not auth.pairing_open(code)
            assert cookie.startswith(auth.COOKIE + "=") and "HttpOnly" in cookie and "SameSite=Strict" in cookie
            assert "Secure" not in cookie
            assert srv.pair(code)[0] == 403, "once"
            jar = {"Cookie": cookie.split(";")[0]}
            status, headers, body = srv.ask("GET", "/api/today", headers=jar)
            today = json.loads(body)
            assert status == 200 and headers["cache-control"] == "no-store" and "set-cookie" not in headers
            assert {"now", "next", "today", "tasks", "task_count", "gpa"} <= set(today)
            assert srv.ask("GET", "/api/session", headers=jar)[0] == 200 and srv.ask("GET", "/api/nothing", headers=jar)[0] == 404
            assert "items" in json.loads(srv.ask("GET", "/api/inbox", headers=jar)[2])
            assert "available" in json.loads(srv.ask("GET", "/api/degree", headers=jar)[2])
            assert srv.ask("GET", "/api/inbox")[0] == 401 and srv.ask("GET", "/api/degree")[0] == 401

            # a device in use gets its cookie renewed (the session is idle-based, so is the cookie)
            state = json.loads(auth.STATE_FILE.read_text(encoding="utf-8"))
            for session in state["sessions"].values():
                session["seen"] -= auth.SEEN_EVERY + 5
            auth.STATE_FILE.write_text(json.dumps(state), encoding="utf-8")
            status, headers, _ = srv.ask("GET", "/api/session", headers=jar)
            assert status == 200 and headers["set-cookie"].startswith(jar["Cookie"])

            # POST: the exact origin (scheme, name and port), a sane body
            post = {**jar, **srv.origin}
            assert srv.ask("POST", "/api/sign-out", headers=jar)[0] == 403, "no Origin: refused"
            assert srv.ask("POST", "/api/sign-out", headers={**jar, "Origin": "https://evil.example"})[0] == 403
            assert srv.ask("POST", "/api/sign-out", headers={**jar, "Origin": "http://localhost:3000"})[0] == 403, \
                "another program on this PC, another port: refused"
            assert srv.ask("POST", "/api/sign-out", host="evil.example", headers=post)[0] == 421
            assert srv.ask("POST", "/api/sign-out", headers={**post, "Content-Length": "999999"})[0] == 413
            assert srv.ask("POST", "/api/sign-out", headers={**post, "Content-Length": "abc"})[0] == 400
            assert srv.ask("POST", "/api/sign-out", headers={**post, "Content-Length": "-1"})[0] == 400
            assert srv.ask("POST", "/api/other", headers=post)[0] == 404
            status, headers, _ = srv.ask("POST", "/api/sign-out", headers={**jar, "Origin": f"http://localhost:{srv.port}"})
            assert status == 200 and "Max-Age=0" in headers["set-cookie"]
            assert srv.ask("GET", "/api/today", headers=jar)[0] == 401, "signed out"
            assert srv.ask("POST", "/api/sign-out", headers=post)[0] == 401

            # behind the tunnel: its name is allowed, its https origin too, and the cookie is Secure (__Host-)
            os.environ["WEB_HOST"] = "app.example.invalid"
            try:
                tunnel = {"Origin": "https://app.example.invalid"}
                code = auth.new_pairing()
                status, headers, _ = srv.pair(code, host="app.example.invalid", origin=tunnel)
                assert status == 303 and headers["set-cookie"].startswith(auth.SECURE_COOKIE + "=")
                assert "Secure" in headers["set-cookie"] and "Path=/" in headers["set-cookie"]
                secure_jar = {"Cookie": headers["set-cookie"].split(";")[0]}
                assert srv.ask("GET", "/api/session", host="app.example.invalid", headers=secure_jar)[0] == 200
                assert srv.ask("GET", "/api/session", headers=secure_jar)[0] == 401, "the https cookie is not this PC's"
                status, headers, _ = srv.ask("GET", "/", host="app.example.invalid")
                assert status == 200 and headers["strict-transport-security"] == "max-age=31536000"
                assert "strict-transport-security" not in srv.ask("GET", "/")[1], "never on this PC's own http address"
            finally:
                del os.environ["WEB_HOST"]

            # a failing screen is reported (failsafe) and answers 500; so is any other failure inside a request
            from uninotifier.web import data, server
            reported, keep_today, keep_bug, keep_dir = [], data.today, server.failsafe.bug, server.STATIC_DIR
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            data.today = lambda: 1 / 0
            server.failsafe.bug = lambda *a, **k: reported.append(a[0])
            try:
                assert srv.ask("GET", "/api/today", headers=jar)[0] == 500 and reported == ["bot:web-today"]
                kept = srv.httpd.static
                srv.httpd.static = {}                            # a request that fails inside the server
                try:
                    srv.ask("GET", "/app.css")
                except (http.client.HTTPException, ConnectionError):
                    pass                                         # the request failed; the server goes on
                assert reported[-1] == "bot:web-request", reported
                srv.httpd.static = kept
                assert srv.ask("GET", "/app.css")[0] == 200
                server.STATIC_DIR = Path(tmp) / "nowhere"        # the app's files are read once, when it starts
                try:
                    server.make_server(0).server_close()
                    raise AssertionError("a server without its app must not start")
                except OSError:
                    pass
                server.STATIC_DIR = keep_dir
                srv.httpd.handle_error(None, None)                # nothing failed: no report, no crash
            finally:
                data.today, server.failsafe.bug, server.STATIC_DIR = keep_today, keep_bug, keep_dir
        finally:
            srv.close()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_the_web_app_is_off_unless_switched_on():
    """WEB_APP=true starts it; the port comes from WEB_PORT (a bad one falls back); the pair command prints the
    tunnel's https link when there is one, else this PC's own address and says so."""
    from uninotifier.web import __main__ as cli, server
    assert not server.enabled() and not server.start()
    assert server.host_name("[::1]:80") == "::1" and server.host_name("Example.ORG:443") == "example.org"
    assert server.host_name("[broken") == "" and server.host_name("") == ""
    out = io.StringIO()
    with redirect_stdout(out):
        assert cli.main([]) == 2 and cli.main(["pair"]) == 1
    assert "WEB_APP=true" in out.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        os.environ.update(WEB_APP="true", WEB_PORT="70000")
        try:
            assert server.enabled() and server.port() == server.DEFAULT_PORT
            os.environ["WEB_PORT"] = "abc"
            assert server.port() == server.DEFAULT_PORT
            os.environ["WEB_PORT"] = "9123"
            out = io.StringIO()
            with redirect_stdout(out):
                assert cli.main(["pair"]) == 0
            link = re.search(r"http://127\.0\.0\.1:9123/pair\?code=(\S+)", out.getvalue())
            assert link and auth.redeem(link.group(1)), "the printed link pairs a device"
            assert "this PC" in out.getvalue()
            os.environ["WEB_HOST"] = "app.example.invalid"
            out = io.StringIO()
            with redirect_stdout(out):
                assert cli.main(["pair"]) == 0
            assert re.search(r"https://app\.example\.invalid/pair\?code=\S+", out.getvalue())
            auth.STATE_FILE.write_text("not json", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                assert cli.main(["pair"]) == 1
            assert "cannot be read" in out.getvalue() and auth.STATE_FILE.read_text(encoding="utf-8") == "not json"
        finally:
            for name in ("WEB_APP", "WEB_PORT", "WEB_HOST"):
                os.environ.pop(name, None)
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_the_today_screen_data():
    """The lecture on now, else the next within a week (unreadable entries skipped); open tasks closest first; the GPA."""
    from uninotifier.web import data
    days = {"tue": [{"start": "18:00", "end": "19:15", "course": "Distributed Systems", "course_ar": "الأنظمة الموزعة",
                     "mode": "Online"}, {"start": "bad", "end": "10:00", "course": "Broken"}, "not a lecture"],
            "thu": [{"start": "09:30", "end": "11:00", "course": "Operations Research", "mode": "In-Person", "place": "Room 101"}]}
    tuesday = datetime(2026, 12, 1, 17, 18)                   # a Tuesday
    nxt = data.next_lecture(days, tuesday)
    assert nxt["course"] == "Distributed Systems" and nxt["in_minutes"] == 42 and not nxt["live"]
    assert nxt["course_ar"] == "الأنظمة الموزعة"
    assert data.next_lecture(days, datetime(2026, 12, 1, 18, 30))["live"]
    later = data.next_lecture(days, datetime(2026, 12, 1, 20, 0))
    assert later["course"] == "Operations Research" and later["place"] == "Room 101"
    assert data.next_lecture({}, tuesday) is None
    assert [lec["course"] for lec in data.lectures_on(days, tuesday)] == ["Distributed Systems"]

    with tempfile.TemporaryDirectory() as tmp:
        keep = data.STATE_FILE
        data.STATE_FILE = Path(tmp) / "saved_items.json"
        try:
            assert data._saved_state() == {}
            data.STATE_FILE.write_text("[1]", encoding="utf-8")
            assert data._saved_state() == {}
            now = datetime(2026, 12, 1, 12, 0).timestamp()
            deadlines = {f"assign-{n}": {"type": "assign", "name": f"Assignment {n}", "course": "Invented Course",
                                         "url": f"https://elearning.example.invalid/mod/assign/view.php?id={n}",
                                         "timestamp": now + n * 3600} for n in range(1, 11)}
            data.STATE_FILE.write_text(json.dumps({"deadlines": deadlines}), encoding="utf-8")
            screen = data.today(datetime(2026, 12, 1, 12, 0))
            assert screen["task_count"] == 10 and len(screen["tasks"]) == data.TASKS_SHOWN
            assert screen["tasks"][0]["name"] == "Assignment 1" and screen["tasks"][0]["due"] == now + 3600
            assert set(screen["gpa"]) == {"cumulative", "projected", "semester"}
            json.dumps(screen)                                       # all of it is JSON
        finally:
            data.STATE_FILE = keep


def test_the_app_moves_without_glitches():
    """What keeps the app smooth, where a browser is not needed to see it (web_smoke watches it move): text in the
    other language keeps the screen's side, in a form Chrome reads too (it drops a rule with match-parent alone);
    the tab bar is never shown empty; a redraw lets a switch or choice move from its old look; a Settings switch
    shows the asked state at once."""
    from uninotifier.web import server
    css = "".join((server.STATIC_DIR / name).read_text(encoding="utf-8") for name in server.STYLES)
    for rule in re.findall(r"[^{}]*\{[^{}]*match-parent[^{}]*\}", css):
        assert "-webkit-match-parent" in rule, rule.strip()
    assert re.search(r'\[dir="auto"\]:not\(input, textarea\)\)\s*\{\s*text-align: -webkit-match-parent; text-align: match-parent;', css)
    assert ".nav:empty { visibility: hidden; }" in css
    script = app_js()
    assert re.search(r"const moved = holdMoving\(main\);\s*main\.replaceChildren\(\.\.\.kids\);", script)
    assert "app.busy[name] = { on };" in script and "asked ? asked.on : s.on" in script
    # an older screen change never draws over a newer one; the wide screen's pill slides with the change
    assert "if (id !== navSeq || !navPending) return;" in script and "if (phoneBar()) renderNav();" in script
    assert 'NOT_DRAWN = new Set(["sheet"' in script, "an open sheet never redraws the screen behind it"
    assert "el.inert = true" in script, "a closing sheet is no longer usable"
    assert re.search(r"main\.replaceChildren\(\.\.\.kids\);\s*keepLists\(main\);", script), "a list stays as you left it"
    assert "function regReady(d)" in script and "if (regReady(d)) {" in script, "Register keeps its last look while it reads"
    assert script.count("renderSoft()") >= 2, "an answer that came by itself eases in"


def test_the_app_files_are_safe_and_complete():
    """No inline script or style (the CSP forbids them); no innerHTML, eval or document.write in the app, and no style
    set through setAttribute (the CSP would block it; the CSSOM is allowed); every page the server lists exists;
    the manifest is valid; every English string has its Arabic twin; the pairing page escapes the code."""
    from uninotifier.web import server
    static = server.STATIC_DIR
    for name, _ in server.STATIC.values():
        assert name == "app.css" or (static / name).is_file(), name
    for page in ((static / "index.html").read_text(encoding="utf-8"), server.PAIR_PAGE):
        assert not re.search(r"<script(?![^>]*\bsrc=)", page) and "<style" not in page and " style=" not in page
    assert server.PAIR_PAGE.count("{code}") == 1
    script = app_js()
    for banned in ("innerHTML", "outerHTML", "eval(", "document.write", "new Function", "insertAdjacentHTML",
                   'setAttribute("style"'):
        assert banned not in script, banned
    manifest = json.loads((static / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
    blocks = re.search(r"en: \{(.*?)\n  \},\n  ar: \{(.*?)\n  \},", script, re.S)
    english, arabic = (set(re.findall(r"\b(\w+): \"", block)) for block in blocks.groups())
    assert english and english == arabic, english ^ arabic
    friend = {key for key in english if key.endswith("_f")}
    assert friend and all(key[:-2] in english for key in friend), "a friend's wording (\"they\") stands in for one of yours"
    assert "/api/" in (static / "sw.js").read_text(encoding="utf-8"), "the service worker never caches data"
    # a tab's answer is stored under the tab that asked (switching tabs meanwhile must not mix them up)
    assert "async function loadTab(tab)" in script and "adopt(tab, extra)" in script and "api(EXTRA[tab])" in script
    assert "function adopt(key, value)" in script and "app[key] = value" in script, "kept under the key that asked"
    assert "app.failed[app.tab]" in script, "Inbox and Degree have an error state, and a loading one"
    # every address has a screen, the old ones (and a notification's link) still open the right place, every screen's
    # data is one the server serves, and the font the page asks for is one of its own files
    routes = re.search(r"const ROUTES = \{(.*?)\n\};", script, re.S).group(1)
    names = re.findall(r"^  (\w+): \{", routes, re.M)
    assert {"today", "week", "courses", "course", "updates", "me", "grades", "need", "plan", "reminders",
            "attendance", "record", "guest", "settings", "register"} == set(names)
    for name in names:
        assert name == "today" or f'app.tab === "{name}"' in script, name
    assert re.search(r'ALIASES = \{ inbox: "updates", tasks: "reminders", degree: "plan"', script)
    served = {path for path in server.SCREENS}
    for path in re.findall(r'"(/api/\w+)"', re.search(r"const EXTRA = \{(.*?)\};", script, re.S).group(1)):
        assert path in served, path
    from uninotifier.web import push
    assert '"url": "/#updates"' in Path(push.__file__).read_text(encoding="utf-8")
    assert "/fonts/ReadexPro.ttf" in server.STATIC and (static / "fonts" / "OFL.txt").is_file()


def feed_failsafe():
    from uninotifier import failsafe
    return failsafe


def _isolated_feed(tmp: str):
    from uninotifier import feed
    keep = feed.FEED_FILE
    feed.FEED_FILE = Path(tmp) / "web_feed.json"
    return feed, keep


def test_the_feed_keeps_what_was_told_only_while_the_app_is_on():
    """Nothing is kept unless WEB_APP=true; then each delivered message is kept once as plain text (its leading
    emoji dropped: the app shows its own icon), newest first, the last KEEP only; only https links; an unreadable
    feed reads as empty and is never overwritten."""
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep = _isolated_feed(tmp)
        try:
            assert not feed.add("moodle", "New file") and not feed.FEED_FILE.exists(), "off: nothing written"
            os.environ["WEB_APP"] = "true"
            assert not feed.add("moodle", "", "")
            assert feed.add_message("message", "💬 *New Moodle Message*\n\n👤 *From:* Dr\\_X\n\nHello", "https://m.example.invalid/1")
            assert feed.add("weird-kind", "🔔 Graded", "Quiz", "javascript:alert(1)", now=1)
            newest, oldest = feed.recent()
            assert newest["title"] == "New Moodle Message" and "From: Dr_X" in newest["text"] and newest["kind"] == "message"
            assert newest["url"] == "https://m.example.invalid/1"
            assert oldest["title"] == "Graded" and oldest["kind"] == "other" and oldest["url"] is None
            for n in range(feed.KEEP + 5):
                feed.add("moodle", f"Item {n}", now=1000 + n)
            assert len(json.loads(feed.FEED_FILE.read_text(encoding="utf-8"))) == feed.KEEP
            assert feed.recent(1)[0]["title"] == f"Item {feed.KEEP + 4}"
            assert feed.add("moodle", "Token xoxb-1234567890-abcdefghij")
            assert "xoxb-" not in feed.recent(1)[0]["title"], "redacted like every log line"
            feed.FEED_FILE.write_text("not json", encoding="utf-8")
            reported, keep_bug = [], feed_failsafe().bug
            feed_failsafe().bug = lambda *a, **k: reported.append(a[0])
            try:
                assert feed.recent() == [] and not feed.add("moodle", "x")
                assert reported == ["feed:unreadable"], "a feed that stopped is told, not silent"
            finally:
                feed_failsafe().bug = keep_bug
            assert feed.FEED_FILE.read_text(encoding="utf-8") == "not json", "never overwritten"
            feed.FEED_FILE.write_text('{"a": 1}', encoding="utf-8")
            assert feed.recent() == []
            feed.FEED_FILE.write_text('[{"at": "soon", "title": "odd"}, 5]', encoding="utf-8")
            assert [e["title"] for e in feed.recent()] == ["odd"]
        finally:
            os.environ.pop("WEB_APP", None)
            feed.FEED_FILE = keep


def test_delivered_messages_reach_the_feed():
    """The scheduled check's notifications (notify.deliver) and the Moodle Inbox Watch's messages are kept once
    they went out; one that failed to go out is not (it is sent again later)."""
    from uninotifier import inbox, notifier
    from uninotifier.monitor import notify
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep = _isolated_feed(tmp)
        os.environ["WEB_APP"] = "true"
        keep_send = notifier.send_long_message, notifier.send_message
        outcome = [True]
        notifier.send_long_message = lambda *a, **k: outcome[0]
        notifier.send_message = lambda *a, **k: outcome[0]
        try:
            assert notify.deliver("📄 *New File*", "Week 9", "https://moodle.example.invalid/f")
            outcome[0] = False
            assert not notify.deliver("📄 *Not sent*", "", None)
            assert [(e["kind"], e["title"]) for e in feed.recent()] == [("moodle", "New File")]
            outcome[0] = True
            assert inbox._send("💬 *New Moodle Message*\n\nHi", "https://moodle.example.invalid/m", "Open")
            assert inbox._send("🔔 *New Moodle Notification*\n\nGraded", "https://moodle.example.invalid/n", "Open")
            assert [e["kind"] for e in feed.recent()][:2] == ["notification", "message"]

            # keeping it can never make a delivered message look failed (it would be sent again)
            reported, keep_add, keep_bug = [], feed.add_message, feed_failsafe().bug
            feed.add_message = lambda *a, **k: 1 / 0
            feed_failsafe().bug = lambda *a, **k: reported.append(a[0])
            try:
                assert notify.deliver("📄 *New File*", "Week 10", None) and inbox._send("💬 *Hi*", "https://x.invalid/", "Open")
                assert reported == ["feed:record", "feed:record"]
            finally:
                feed.add_message, feed_failsafe().bug = keep_add, keep_bug
        finally:
            notifier.send_long_message, notifier.send_message = keep_send
            os.environ.pop("WEB_APP", None)
            feed.FEED_FILE = keep


def test_the_inbox_and_degree_screens():
    """The Inbox is the feed; Degree is the plan from the last transcript read, the way a student plans it — what is
    still to take after this term (a failed course first; an elective list says how many to pick), this term apart,
    the groups this term completes, the placement exams when they added hours. No transcript yet: not available."""
    from support import PLAN_CATEGORIES, _plan_html
    from uninotifier import degreeplan
    from uninotifier.web import data
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep_feed = _isolated_feed(tmp)
        keep = data.TRANSCRIPT_FILE
        data.TRANSCRIPT_FILE = Path(tmp) / "transcript.json"
        os.environ["WEB_APP"] = "true"
        try:
            feed.add("message", "Hello", now=5)
            assert [e["title"] for e in data.inbox()["items"]] == ["Hello"]

            assert data.degree() == {"available": False}
            data.TRANSCRIPT_FILE.write_text("broken", encoding="utf-8")
            assert data.degree() == {"available": False}
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 100, "result": {"data": {}}}), encoding="utf-8")
            assert data.degree() == {"available": False}

            pick = [list(c) for c in PLAN_CATEGORIES]
            pick[1] = ["متطلبات تخصص (اختيارية)", 9, 3, 6, [("مجتازة", "0900201", "تصميم الواجهات", 3),
                                                           ("قيد الدراسة", "0900202", "أمن الشبكات", 3),
                                                           ("راسب", "0900203", "الحوسبة السحابية", 3),
                                                           ("", "0900204", "تطوير الألعاب", 3)]]
            pick[3] = ["مواد استدراكية (اجبارية)", 9, 3, 6, [("مجتازة", "0900001", "اللغة الانجليزية الاستدراكية", 3),
                                                            ("قيد الدراسة", "0900002", "مهارات الحاسوب الاستدراكية", 3),
                                                            ("", "0900003", "مادة استدراكية أخرى", 3)]]
            plan = degreeplan.parse(_plan_html(pick))
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 100, "result": {"data": {"plan": plan}}}, ensure_ascii=False),
                                            encoding="utf-8")
            keep_state = data.STATE_FILE
            data.STATE_FILE = Path(tmp) / "saved_items.json"          # Moodle knows one of the courses, by its code
            data.STATE_FILE.write_text(json.dumps({"courses": {"7": {"name": "20261-Cloud Computing-AllSec-3",
                                                                     "code": "0900203_1"}}}), encoding="utf-8")
            try:
                d = data.degree()
            finally:
                data.STATE_FILE = keep_state
            assert d["available"] and d["read_at"] == 100
            cloud = next(c for g in d["groups"] for c in g["courses"] if c["code"] == "0900203")
            assert cloud["name_en"] == "Cloud Computing" and cloud["name_ar"] == "الحوسبة السحابية", "both names, by code"
            games = next(c for g in d["groups"] for c in g["courses"] if c["code"] == "0900204")
            assert games["name_en"] is None and games["name_ar"] == "تطوير الألعاب", "no English name is ever guessed"
            assert {e["subject_ar"] for e in d["placement"]["exams"]} >= {"اللغة الإنجليزية", "مهارات الحاسوب"}
            assert d["progress"]["after"] == degreeplan.progress(plan)["after"]
            assert d["progress"]["term_counted"] == d["progress"]["remaining"] - d["progress"]["after"]
            groups = {g["title"]: g for g in d["groups"]}
            elective = groups["Major · Elective"]
            assert elective["choice"] and elective["pick"] == 1 and elective["left"] == 3
            assert [c["status"] for c in elective["courses"]] == ["failed", "open"], "the failed choice first, nothing this term"
            compulsory = groups["Major · Compulsory"]
            assert not compulsory["choice"] and compulsory["pick"] is None and compulsory["courses"][0]["status"] == "failed"
            assert {c["name"] for c in d["this_term"]} == {"الكتابة الأكاديمية", "أمن الشبكات"}
            assert d["placement"]["extra"] == 9 and [e["subject"] for e in d["placement"]["exams"]] == [
                "English", "Computer Skills", "مادة استدراكية أخرى"]
            json.dumps(d)
            covered = degreeplan.parse(_plan_html())
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": covered}}}, ensure_ascii=False),
                                            encoding="utf-8")
            d = data.degree()
            assert [c["title"] for c in d["completes"]] == ["Major · Elective"] and d["placement"] is None
        finally:
            os.environ.pop("WEB_APP", None)
            data.TRANSCRIPT_FILE = keep
            feed.FEED_FILE = keep_feed


def test_the_degree_plan_shows_what_you_registered_for_next_term():
    """The courses registered on the portal for next term (Register's last look; nothing new is read) show as Next
    term, leave what is still to take, and a group they finish says so; a course taken now or passed is never next
    term (a look from this term's add and drop adds nothing); one in no open group still shows; no look, no section."""
    from support import PLAN_CATEGORIES, _plan_html
    from uninotifier import degreeplan
    from uninotifier.web import data, register
    pick = [list(c) for c in PLAN_CATEGORIES]
    pick[1] = ["متطلبات تخصص (اختيارية)", 9, 3, 6, [("مجتازة", "0900201", "تصميم الواجهات", 3),
                                                   ("قيد الدراسة", "0900202", "أمن الشبكات", 3),
                                                   ("راسب", "0900203", "الحوسبة السحابية", 3),
                                                   ("", "0900204", "تطوير الألعاب", 3)]]
    plan = degreeplan.parse(_plan_html(pick))
    names = data.Names(plan, {})
    row = lambda code, name, hours=3: {"code": code, "name": name, "hours": hours, "section": "1", "activity": "lecture"}
    held = {c: row(c, n) for c, n in (("0900204", "تطوير الألعاب"), ("0900302", "نظم التشغيل"), ("0900202", "أمن الشبكات"),
                                      ("0900201", "تصميم الواجهات"), ("0999999", "مادة مخترعة حرة"))}
    d = data.degree_of(plan, [], names, held)
    assert {c["code"] for c in d["next_term"]} == {"0900204", "0900302", "0999999"}, "never one taken now or passed"
    assert next(c for c in d["next_term"] if c["code"] == "0999999")["group"] == ""
    still = {c["code"] for g in d["groups"] for c in g["courses"]}
    assert "0900204" not in still and "0900302" not in still and {"0900301", "0900303"} <= still
    assert [c["title"] for c in d["completes_next"]] == ["Major · Elective"], "the elective group is done once next term is"
    assert "Major · Elective" not in {g["title"] for g in d["groups"]}
    assert d["progress"]["next"] == 6
    plain = data.degree_of(plan, [], names)
    assert plain["next_term"] == [] and plain["completes_next"] == [] and plain["progress"]["next"] == 0
    assert data.degree_of(plan, [], names, {"0900202": held["0900202"]})["next_term"] == [], "this term's own add and drop"
    twice = [list(c) for c in pick] + [["متطلبات حرة", 3, 0, 3, [("", "0900204", "تطوير الألعاب", 3)]]]
    again = data.degree_of(degreeplan.parse(_plan_html(twice)), [], names, held)
    assert [c["code"] for c in again["next_term"]].count("0900204") == 1, "a course in two groups is next term once"
    json.dumps(d)
    with tempfile.TemporaryDirectory() as tmp:                # through degree(): Register's look file, read as it is
        keep = (data.TRANSCRIPT_FILE, register.LOOK_FILE)
        data.TRANSCRIPT_FILE, register.LOOK_FILE = Path(tmp) / "transcript.json", Path(tmp) / "register_look.json"
        try:
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": plan}}}, ensure_ascii=False),
                                            encoding="utf-8")
            assert data.degree()["next_term"] == []
            register.LOOK_FILE.write_text(json.dumps({"at": time.time(), "rows": [row("0900204", "تطوير الألعاب"),
                                                               {**row("0900204", "تطوير الألعاب"), "activity": "lab"}]},
                                                     ensure_ascii=False), encoding="utf-8")
            assert [c["code"] for c in data.degree()["next_term"]] == ["0900204"], "a lab beside its lecture: one course"
            old = time.time() - (data.NEXT_TERM_DAYS + 1) * 86400
            register.LOOK_FILE.write_text(json.dumps({"at": old, "rows": [row("0900204", "تطوير الألعاب")]},
                                                     ensure_ascii=False), encoding="utf-8")
            assert data.degree()["next_term"] == [], "a look from an earlier registration is not next term"
            register.LOOK_FILE.write_text("broken", encoding="utf-8")
            assert data.degree()["next_term"] == []
        finally:
            data.TRANSCRIPT_FILE, register.LOOK_FILE = keep


def test_the_app_changes_the_same_settings_as_slack():
    """Settings and Check now go through Slack's own code (settings_flow.switch, exams_watch, checks.start_check):
    only a paired device, only a JSON POST from the app's origin (no HTML form can send one), only known switches."""
    from uninotifier import exams_watch
    from uninotifier.bot import checks, settings_flow
    from uninotifier.web import actions
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        switched, started = [], []
        keep_calls = (settings_flow.switch, exams_watch.set_enabled, checks.start_check, exams_watch.enabled)
        midterm = {"on": True}
        exams_watch.enabled = lambda state=None: midterm["on"]
        def fake_switch(name, on):                     # like the real one: saved, with a warning when it cannot act yet
            switched.append((name, on))
            os.environ[name] = "true" if on else "false"
            return "⚠️ Auto Check-In needs the portal login (`PORTAL_USERNAME`)." if name == "AUTO_CHECK_IN" and on else ""
        settings_flow.switch = fake_switch
        exams_watch.set_enabled = lambda on: switched.append(("MIDTERM_WATCH", on)) or midterm.update(on=on)
        checks.start_check = lambda message_id: started.append(message_id) or len(started) == 1
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            state = json.loads(srv.ask("GET", "/api/settings", headers=jar)[2])
            assert [s["name"] for s in state["switches"]] == list(actions.SWITCHES) and len(state["devices"]) == 1
            assert state["checking"] is False

            ask = lambda body, headers=post: srv.ask("POST", "/api/settings", headers=headers, body=json.dumps(body).encode())
            status, _, body = ask({"name": "AUTO_MARK_DONE", "on": True})
            assert status == 200 and "switches" in json.loads(body) and switched[-1] == ("AUTO_MARK_DONE", True)
            status, _, body = ask({"name": "AUTO_CHECK_IN", "on": True})
            answer = json.loads(body)
            assert status == 200, "saved with a warning is saved: the app must show it On, never Off"
            assert answer["note"].startswith("Auto Check-In needs") and "`" not in answer["note"], "Slack's own warning, plain"
            assert {s["name"]: s["on"] for s in answer["switches"]}["AUTO_CHECK_IN"] is True
            assert ask({"name": "AUTO_CHECK_IN", "on": False})[0] == 200
            assert ask({"name": "MIDTERM_WATCH", "on": False})[0] == 200 and switched[-1] == ("MIDTERM_WATCH", False)
            before = list(switched)
            assert ask({"name": "SLACK_BOT_TOKEN", "on": True})[0] == 400, "only the app's switches, never another setting"
            assert ask({"name": "AUTO_MARK_DONE", "on": "yes"})[0] == 400 and switched == before
            assert ask({"name": "AUTO_MARK_DONE", "on": True}, {**jar, **srv.origin})[0] == 415, "a form post: refused"
            assert ask({"name": "AUTO_MARK_DONE", "on": True}, {**jar, "Content-Type": "application/json"})[0] == 403
            assert ask({"name": "AUTO_MARK_DONE", "on": True}, {**srv.origin, "Content-Type": "application/json"})[0] == 401
            assert srv.ask("POST", "/api/settings", headers=post, body=b"not json")[0] == 400
            assert srv.ask("POST", "/api/settings", headers=post, body=b"[1]")[0] == 400
            assert switched == before

            assert srv.ask("POST", "/api/check", headers=post, body=b"{}")[0] == 200 and started == [None]
            assert srv.ask("POST", "/api/check", headers=post, body=b"{}")[0] == 409, "one check at a time"

            reported, keep_bug = [], srv_failsafe().bug
            srv_failsafe().bug = lambda *a, **k: reported.append(a[0])
            checks.start_check = lambda message_id: 1 / 0
            try:
                assert srv.ask("POST", "/api/check", headers=post, body=b"{}")[0] == 500 and reported == ["bot:web-action"]
            finally:
                srv_failsafe().bug = keep_bug
        finally:
            settings_flow.switch, exams_watch.set_enabled, checks.start_check, exams_watch.enabled = keep_calls
            for name in ("AUTO_CHECK_IN", "AUTO_MARK_DONE"):
                os.environ.pop(name, None)
            srv.close()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)
    # the real switch text, plain (no Markdown) and without its warning sign
    assert actions.switch("NOT_A_SWITCH", True) == (False, "That setting is not known.")

    # Slack and the app may switch at the same moment: one .env write at a time (no lost update)
    from uninotifier import setup
    inside, overlaps, keep_write = [0], [], setup.write_env

    def slow_write(values):
        inside[0] += 1
        overlaps.append(inside[0])
        time.sleep(0.05)
        inside[0] -= 1
    setup.write_env = slow_write
    try:
        workers = [threading.Thread(target=settings_flow.switch, args=(name, False)) for name in ("AUTO_CHECK_IN", "AUTO_MARK_DONE") * 2]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        assert overlaps and max(overlaps) == 1, overlaps
    finally:
        setup.write_env = keep_write
        for name in ("AUTO_CHECK_IN", "AUTO_MARK_DONE"):
            os.environ.pop(name, None)


def srv_failsafe():
    from uninotifier.web import server
    return server.failsafe


def test_reminders_from_the_app_use_the_bots_own_store():
    """Tasks & Reminders: every open task, the reminders to come, the quick times; a reminder is added, snoozed or
    deleted through reminders.py (the same store and delivery as Slack's). Only a note and a time ahead are taken,
    only from a paired device; two changes at the same moment (Slack and the app) are both kept."""
    from uninotifier import reminders
    from uninotifier.web import actions, data
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_file = reminders.STATE_FILE
        reminders.STATE_FILE = Path(tmp) / "reminders.json"
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            screen = json.loads(srv.ask("GET", "/api/tasks", headers=jar)[2])
            assert {"tasks", "reminders", "choices", "note_limit"} <= set(screen) and screen["reminders"] == []
            assert srv.ask("GET", "/api/tasks")[0] == 401

            ahead = time.time() + 3600
            ask = lambda body: srv.ask("POST", "/api/reminders", headers=post, body=json.dumps(body).encode())
            status, _, body = ask({"action": "add", "note": "Bring the lab report", "due": ahead})
            screen = json.loads(body)
            assert status == 200 and [r["note"] for r in screen["reminders"]] == ["Bring the lab report"]
            rid = screen["reminders"][0]["id"]
            assert reminders.get(rid)["due"] == ahead, "kept in the bot's own reminders.json"

            for bad in ({"action": "add", "note": " ", "due": ahead}, {"action": "add", "note": "x", "due": time.time() - 5},
                        {"action": "add", "note": "x", "due": "tomorrow"}, {"action": "add", "note": "x", "due": True},
                        {"action": "add", "note": "x" * (reminders.NOTE_LIMIT + 1), "due": ahead},
                        {"action": "add", "note": "x", "due": time.time() + actions.MAX_AHEAD + 60},
                        {"action": "delete", "id": "1"}, {"action": "delete", "id": True}, {"action": "drop", "id": rid},
                        {"action": "delete", "id": 999}):
                status, _, body = ask(bad)
                assert status == 400 and json.loads(body)["error"], bad
            assert len(reminders.pending()) == 1, "nothing bad was kept"

            status, _, body = ask({"action": "snooze", "id": rid})
            assert status == 200 and reminders.get(rid)["due"] == ahead + reminders.SNOOZE.total_seconds(), "an hour past its own time"
            # ✏️ change it (reminders.update, as Slack's Edit): a new time moves it; the same time keeps its notices
            status, _, body = ask({"action": "edit", "id": rid, "note": " Bring the lab report and the USB ", "due": ahead + 600})
            changed = reminders.get(rid)
            assert status == 200 and changed["note"] == "Bring the lab report and the USB" and changed["due"] == ahead + 600
            ask({"action": "edit", "id": rid, "note": "Only the words change", "due": ahead + 600})
            again = reminders.get(rid)
            assert again["note"] == "Only the words change" and again.get("stages_from") == changed.get("stages_from")
            for bad in ({"action": "edit", "id": rid, "note": " ", "due": ahead}, {"action": "edit", "id": rid, "note": "x", "due": time.time() - 5},
                        {"action": "edit", "id": rid, "note": "x", "due": None}, {"action": "edit", "id": 999, "note": "x", "due": ahead},
                        {"action": "edit", "id": True, "note": "x", "due": ahead}, {"action": "edit", "note": "x", "due": ahead}):
                status, _, body = ask(bad)
                assert status == 400 and json.loads(body)["error"], bad
            assert reminders.get(rid)["note"] == "Only the words change", "nothing bad was kept"

            status, _, body = ask({"action": "delete", "id": rid})
            assert status == 200 and json.loads(body)["reminders"] == [] and reminders.get(rid) is None

            # saved, but the screen cannot be built: still "saved" (never "failed": a retry would add it twice)
            reported, keep_screen, keep_bug = [], data.tasks_screen, srv_failsafe().bug
            data.tasks_screen = lambda: 1 / 0
            srv_failsafe().bug = lambda *a, **k: reported.append(a[0])
            try:
                status, _, body = ask({"action": "add", "note": "Once only", "due": ahead})
                assert status == 200 and json.loads(body) == {"saved": True} and reported == ["bot:web-tasks"]
            finally:
                data.tasks_screen, srv_failsafe().bug = keep_screen, keep_bug
            assert [r["note"] for r in reminders.pending()] == ["Once only"]
            reminders.remove(reminders.pending()[0]["id"])

            # Slack and the app at the same moment: both kept (one read-modify-write at a time)
            real_load, slow = reminders.load, []

            def slow_load():
                state = real_load()
                slow.append(1)
                time.sleep(0.05)
                return state
            reminders.load = slow_load
            try:
                workers = [threading.Thread(target=reminders.add, args=(f"note {n}", ahead)) for n in range(4)]
                for w in workers:
                    w.start()
                for w in workers:
                    w.join()
            finally:
                reminders.load = real_load
            assert sorted(r["note"] for r in reminders.pending()) == [f"note {n}" for n in range(4)]
            assert len({r["id"] for r in reminders.pending()}) == 4, "each its own id"
            assert data.tasks_screen()["note_limit"] == reminders.NOTE_LIMIT

            # Today lists every reminder still to come, not only the ones of today: a reminder set for another day
            # is on the screen too, so nothing the owner set is hidden
            for r in reminders.pending():
                reminders.remove(r["id"])
            moment = datetime(2026, 12, 1, 12, 0)
            reminders.add("Later one", moment.timestamp() + 3 * 86400)
            reminders.add("Same day", moment.timestamp() + 3600)
            today = data.today(moment)
            assert [r["note"] for r in today["reminders_today"]] == ["Same day"]
            assert [r["note"] for r in today["reminders_later"]] == ["Later one"]
        finally:
            srv.close()
            reminders.STATE_FILE = keep_file
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_the_week_and_absences_screen():
    """Week: the timetable Sunday first (today marked), and each counted course's absences as 🎒 Attendance shows them;
    one more or one fewer through attendance.adjust (only a counted course, only ±1). Two changes at once (the
    chat and the app) are both kept."""
    from uninotifier import attendance
    from uninotifier.web import actions, data
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_file = attendance.FILE
        attendance.FILE = Path(tmp) / "attendance.json"
        srv = _Server()
        try:
            week = data.week(datetime(2026, 12, 1, 10, 0))               # a Tuesday, the fixture timetable
            assert [d["day"] for d in week["days"]] == list(data.WEEK)
            assert [d["day"] for d in week["days"] if d["today"]] == ["tue"]
            assert any(d["lectures"] for d in week["days"]), "the fixture timetable has lectures"
            for day in week["days"]:
                starts = [data._minutes(lec["start"]) for lec in day["lectures"]]
                assert starts == sorted(starts), "each day in time order"
            counted = week["attendance"]
            assert counted and {"course", "count", "allowed", "left", "state", "kind"} <= set(counted[0])
            course = counted[0]["course"]

            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda body: srv.ask("POST", "/api/absences", headers=post, body=json.dumps(body).encode())
            assert srv.ask("GET", "/api/week")[0] == 401 and srv.ask("GET", "/api/week", headers=jar)[0] == 200
            status, _, body = ask({"course": course, "delta": 1})
            row = next(a for a in json.loads(body)["attendance"] if a["course"] == course)
            assert status == 200 and row["count"] == 1 and attendance.count(course) == 1
            assert ask({"course": course, "delta": -1})[0] == 200 and attendance.count(course) == 0
            assert ask({"course": course, "delta": -1})[0] == 200 and attendance.count(course) == 0, "never below 0"
            for bad in ({"course": "Not A Course", "delta": 1}, {"course": course, "delta": 2}, {"course": course, "delta": True},
                        {"course": course, "delta": "1"}, {"course": 5, "delta": 1}):
                status, _, body = ask(bad)
                assert status == 400 and json.loads(body)["error"], bad
            assert attendance.count(course) == 0

            real_load = attendance.load

            def slow_load():
                record = real_load()
                time.sleep(0.05)
                return record
            attendance.load = slow_load
            try:
                workers = [threading.Thread(target=attendance.adjust, args=(course, 1)) for _ in range(4)]
                for w in workers:
                    w.start()
                for w in workers:
                    w.join()
            finally:
                attendance.load = real_load
            assert attendance.count(course) == 4, "four at once, four counted"
            assert actions.absence({"course": course, "delta": -1}) == (True, "")
            # the allowed number is the owner's to set (an instructor may allow more, another course fewer); null: the rule's
            assert actions.absence({"course": course, "limit": 8}) == (True, "")
            assert attendance.status(course, attendance.kinds()[course])["allowed"] == 8
            assert actions.absence({"course": course, "limit": None}) == (True, "")
            assert attendance.status(course, attendance.kinds()[course])["allowed"] == attendance.ALLOWED[attendance.kinds()[course]]
            for bad in (0, 13, True, "3", 2.5):
                assert actions.absence({"course": course, "limit": bad})[0] is False, bad
            assert actions.absence({"course": "Not A Course", "limit": 3})[0] is False
        finally:
            srv.close()
            attendance.FILE = keep_file
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_finals_watch_and_the_registration_plan_in_the_app():
    """Grades: Finals Watch as the bot keeps it, switched on and off like /finals on|off, and Check Grades Now through
    finals_flow (one portal reading at a time). Degree: the Registration Plan from the last transcript — pure rules,
    never registering anything — with each reason as a code the app words in its language."""
    from support import _plan_html
    from uninotifier import degreeplan, finals, portal
    from uninotifier.bot import finals_flow, portal_flow
    from uninotifier.web import actions, data
    with tempfile.TemporaryDirectory() as tmp:
        keep = (finals.STATE_FILE, data.TRANSCRIPT_FILE, portal.credentials, finals_flow.run_finals_check)
        finals.STATE_FILE = Path(tmp) / "finals.json"
        data.TRANSCRIPT_FILE = Path(tmp) / "transcript.json"
        try:
            screen = data.finals_screen()
            assert screen["enabled"] is False and screen["courses"] == [] and screen["pass_mark"] == 50
            portal.credentials = lambda: None
            assert actions.switch("FINALS_WATCH", True) == (True, actions._finals_switch(True))
            assert "portal login" in actions.switch("FINALS_WATCH", True)[1], "on, and says what it still needs"
            assert finals.load()["enabled"] is True and finals.load()["last_check"] == 0 and data.finals_screen()["on"]
            assert actions.switch("FINALS_WATCH", False) == (True, "") and finals.load()["enabled"] is False
            assert actions.finals_check() == (False, "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env).")

            portal.credentials = lambda: ("user", "pw")
            ran = []
            finals_flow.run_finals_check = lambda manual, message_id: ran.append((manual, message_id)) or portal_flow._portal_lock.release()
            assert actions.finals_check() == (True, "")
            for _ in range(50):
                if ran:
                    break
                time.sleep(0.02)
            assert ran == [(True, None)] and not portal_flow._portal_lock.locked(), "the reading released the portal lock"
            portal_flow._portal_lock.acquire()
            try:
                assert actions.finals_check()[0] is False, "one portal reading at a time"
            finally:
                portal_flow._portal_lock.release()

            state = finals.load()
            state.update(term="First Semester", published=1, total=2,
                         courses=[{"code": "0900101", "name": "مهارات الدراسة", "mark": 81.0},
                                  {"code": "0900102", "name": "الكتابة الأكاديمية", "mark": None}])
            finals.save(state)
            screen = data.finals_screen()
            assert [c["mark"] for c in screen["courses"]] == [81.0, None] and screen["courses"][0]["name_ar"] == "مهارات الدراسة"

            # a reading keeps a switch made while it read (it used to put the old one back), and the code notice
            started = time.time()
            reading = finals.load()                      # what a reading loaded, before the owner's switch
            finals.set_enabled(True, now=started + 1)
            reading["enabled"], reading["last_check"] = False, started + 30
            finals.save_reading(reading, started)
            assert finals.load()["enabled"] is True and finals.load()["last_check"] == 0, "the switch survived the reading"
            assert finals.note_code_asked(now=started) and not finals.note_code_asked(now=started + 60)
            stale = finals.load()
            stale["code_notice"] = 0
            finals.save_reading(stale, time.time())
            assert finals.load()["code_notice"] == started, "the notice is not forgotten: no repeat every 15 min"
            finals.set_enabled(False)

            # off inside the timetable's finals window: paused for that window (on before, off after)
            sch = {"finals": {"from": "2026-01-01", "to": "2099-01-01"}}
            assert finals.active(state=finals.load(), sch=sch), "the window switches it on by itself"
            finals.set_enabled(False, sch=sch)
            assert not finals.active(state=finals.load(), sch=sch) and finals.load()["paused_for"] == "2026-01-01"
            finals.set_enabled(True, sch=sch)
            assert finals.active(state=finals.load(), sch=sch) and finals.load()["paused_for"] is None
            finals.set_enabled(False)

            assert data.registration_plan() == {"available": False}
            plan = degreeplan.parse(_plan_html())
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": plan, "semesters": []}}},
                                                       ensure_ascii=False), encoding="utf-8")
            advice = data.registration_plan()
            assert advice["available"] and advice["left"] > 0 and advice["proposals"]
            codes = {e["code"] for e in advice["entries"]}
            for offer in advice["proposals"]:
                assert set(offer["codes"]) <= codes and offer["total"] <= offer["hours"]
            assert all(e["reason"] in (None, "prereq", "senior", "military", "status") for e in advice["entries"])
            retake = next(e for e in advice["entries"] if e["kind"] == "retake")
            assert retake["name_ar"] == "هياكل البيانات"
            json.dumps(advice)
            no_prereqs = json.loads(json.dumps(plan))
            del no_prereqs["categories"][0]["courses"][0]["prereqs"]
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": no_prereqs}}}), encoding="utf-8")
            assert data.registration_plan() == {"available": False}, "a plan read before prerequisites were kept"
            odd = json.loads(json.dumps(plan))
            odd["categories"][0]["courses"] = [{"prereqs": []}]
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": odd}}}), encoding="utf-8")
            assert data.registration_plan() == {"available": False}, "an odd plan: none, never a crash"
        finally:
            finals.STATE_FILE, data.TRANSCRIPT_FILE, portal.credentials, finals_flow.run_finals_check = keep


def test_the_app_command_sends_a_one_time_link():
    """📱 /app (the word "app" on Slack): the web app off -> what to set; no tunnel name -> this PC's pair command;
    else a button with a one-time https link that only shows the Pair page (a link preview spends nothing)."""
    from uninotifier.bot import app as bot_app, web_flow
    assert ("app", "📱 Open the App on Your Phone") in bot_app.COMMANDS
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        try:
            text, rows = web_flow.view()
            assert "WEB_APP=true" in text and rows[-1] == web_flow.chat.BACK_ROW
            os.environ["WEB_APP"] = "true"
            text, rows = web_flow.view()
            assert "WEB_HOST" in text and "uninotifier.web pair" in text
            os.environ["WEB_HOST"] = "app.example.invalid"
            text, rows = web_flow.view()
            link = rows[0][0]["url"]
            assert link.startswith("https://app.example.invalid/pair?code=") and "once" in text
            code = link.split("code=", 1)[1]
            assert auth.pairing_open(code) and auth.redeem(code) and not auth.pairing_open(code)
            auth.STATE_FILE.write_text("not json", encoding="utf-8")
            assert "could not be made" in web_flow.view()[0]
        finally:
            for name in ("WEB_APP", "WEB_HOST"):
                os.environ.pop(name, None)
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def _isolated_term(tmp: str):
    """gpa.json, attendance.json, the feed, Moodle's saved state and the portal cache, all in `tmp`."""
    from uninotifier import attendance, feed, gpa
    from uninotifier.web import data
    keep = (gpa.STATE_FILE, attendance.FILE, feed.FEED_FILE, data.STATE_FILE, data.TRANSCRIPT_FILE)
    gpa.STATE_FILE = Path(tmp) / "gpa.json"
    attendance.FILE = Path(tmp) / "attendance.json"
    feed.FEED_FILE = Path(tmp) / "web_feed.json"
    data.STATE_FILE = Path(tmp) / "saved_items.json"
    data.TRANSCRIPT_FILE = Path(tmp) / "portal_cache" / "transcript.json"

    def restore():
        gpa.STATE_FILE, attendance.FILE, feed.FEED_FILE, data.STATE_FILE, data.TRANSCRIPT_FILE = keep
    return restore


def _a_counted_day(now: datetime):
    """A day of the last two weeks with lectures that count (the fixture timetable), and its courses."""
    from datetime import timedelta
    from uninotifier import attendance
    for back in range(1, 14):
        day = (now - timedelta(days=back)).date()
        if attendance.courses_on(day):
            return day, attendance.courses_on(day)
    raise AssertionError("the fixture timetable has counted lectures")


def test_courses_grades_and_the_record_in_the_app():
    """Courses: each course of the term with its next lecture, absences, marks (gpa.json), open tasks and the updates
    that name it. Grades: the GPA and each course's marks. Record: every term and the balance from the portal answers
    the bot keeps — nothing is read from the portal. Each needs a paired device."""
    from uninotifier import gpa, schedule
    from uninotifier.web import data
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        restore = _isolated_term(tmp)
        srv = _Server()
        try:
            name = sorted({lec["course"] for day in schedule.load_schedule()["days"].values() for lec in day})[0]
            now = datetime(2026, 12, 1, 10, 0)
            state = gpa.load()
            state.update(cgpa=75.0, passed_hours=90)
            state["courses"] = {name: {**gpa.new_course(), "midterm": {"got": 20.0, "out_of": 30.0}},
                                "Course Not On The Timetable": {**gpa.new_course(), "grade": 50.0}}
            gpa.save(state)
            data.STATE_FILE.write_text(json.dumps({"deadlines": {"assign-1": {
                "type": "assign", "name": "Invented Report", "course": name,
                "url": "https://elearning.example.invalid/mod/assign/view.php?id=1", "timestamp": now.timestamp() + 7200}}}),
                encoding="utf-8")
            from uninotifier import feed
            feed.FEED_FILE.write_text(json.dumps([{"id": "1", "at": now.timestamp(), "kind": "moodle", "title": f"New file in {name}",
                                                   "text": "", "url": None}]), encoding="utf-8")

            screen = data.courses_screen(now)
            found = {c["name"]: c for c in screen["courses"]}
            assert name in found and "Course Not On The Timetable" in found, "the timetable's, then the rest of gpa.json"
            course = found[name]
            assert course["marks"]["midterm"] == {"got": 20.0, "out_of": 30.0} and course["marks"]["ceiling"] == 90.0
            assert course["marks"]["grade"] is None and course["marks"]["official"] is False
            assert course["marks"]["typed"] is False and found["Course Not On The Timetable"]["marks"]["typed"] is True,                 "a final mark typed by hand is told apart from the portal's"
            assert isinstance(course["teachers"], list), "the instructors are on the course"
            assert [t["name"] for t in course["tasks"]] == ["Invented Report"]
            assert [u["title"] for u in course["updates"]] == [f"New file in {name}"]
            assert course["next"] and course["next"]["starts"] > now.timestamp() and course["slots"]
            assert found["Course Not On The Timetable"]["next"] is None and not found["Course Not On The Timetable"]["tasks"]
            assert course["marks"]["key"] == name, "the marks sheet saves under gpa.json's own name"
            json.dumps(screen)
            assert data._owner({"title": "New file in Physics Lab"}, ["Physics", "Physics Lab"]) == "Physics Lab"
            assert data._owner({"title": "Physics quiz", "text": ""}, ["Physics", "Physics Lab"]) == "Physics"
            assert data._owner({"title": "Astrophysics news"}, ["Physics"]) is None, "whole words only"
            from uninotifier import lecturelinks
            keep_links = lecturelinks.LINKS_FILE
            lecturelinks.LINKS_FILE = Path(tmp) / "lecture_links.json"
            try:
                assert data._join_links() == {}
                lecturelinks.LINKS_FILE.write_text(json.dumps({
                    "Online Course": {"url": "https://teams.microsoft.com/l/meetup-join/invented"},
                    "Plain Course": {"url": "http://zoom.us/j/1"}, "Odd": "not an entry", "None": {"url": None}}), encoding="utf-8")
                assert data._join_links() == {"Online Course": "https://teams.microsoft.com/l/meetup-join/invented"}, "https only"
                lecturelinks.LINKS_FILE.write_text("[1]", encoding="utf-8")
                assert data._join_links() == {}
            finally:
                lecturelinks.LINKS_FILE = keep_links

            grades = data.grades_screen()
            assert grades["cumulative"] == 75.0 and grades["pass_mark"] == 50 and "finals" in grades
            assert {c["name"] for c in grades["courses"]} == {name, "Course Not On The Timetable"}
            assert {c["name"]: c["page"] for c in grades["courses"]}[name] == name, "a row opens its course page"

            assert data.record() == {"transcript": None, "balance": None, "pass_mark": 50.0}, "nothing read yet: none"
            data.TRANSCRIPT_FILE.parent.mkdir()
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 5, "result": {"figures": {"cgpa": 75.0, "passed_hours": 90},
                "data": {"semesters": [{"term": "First semester 2026/2027", "average": 80.5, "cumulative": 75.0,
                                        "courses": [{"code": "0900101", "name": "مادة", "hours": 3, "mark": 81,
                                                     "passed": True, "repeated": False}, "not a course"]}, "odd",
                                       {"term": "Second semester 2025/2026", "average": 60.0, "cumulative": 70.0,
                                        "courses": [{"code": "0900101", "name": "مادة", "hours": 3, "mark": 40,
                                                     "passed": False, "repeated": False}]}]}}}),
                encoding="utf-8")
            (data.TRANSCRIPT_FILE.parent / "balance.json").write_text(json.dumps({"at": 6, "result": {"figures": {"balance": 0.0}}}),
                                                                       encoding="utf-8")
            record = data.record()
            term = record["transcript"]["terms"][0]
            assert len(record["transcript"]["terms"]) == 2 and term["average"] == 80.5 and len(term["courses"]) == 1
            older = record["transcript"]["terms"][1]["courses"][0]
            assert older["passed"] is False and older["repeated"] is True, "retaken in a newer term, as Slack says"
            assert term["courses"][0]["name_ar"] == "مادة" and term["courses"][0]["mark"] == 81
            assert record["balance"] == {"at": 6.0, "total": 0.0}
            (data.TRANSCRIPT_FILE.parent / "balance.json").write_text("not json", encoding="utf-8")
            assert data.record()["balance"] is None

            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            for path in ("/api/courses", "/api/grades", "/api/record"):
                assert srv.ask("GET", path)[0] == 401, path
                status, _, body = srv.ask("GET", path, headers=jar)
                assert status == 200 and json.loads(body), path
        finally:
            srv.close()
            restore()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_marks_whole_days_and_gpa_targets_from_the_app():
    """The app types your marks before the final (as the GPA screen's Coursework on Slack), records a whole day's
    attendance at once (as the 🎒 question does: idempotent, only a recent day that had counted lectures, only its
    own lectures) and works out a GPA target (gpa.plan: changes nothing). Bad input is refused and changes nothing;
    a mark typed while the Midterm Watch saves waits for it (gpa.lock) instead of being lost."""
    from datetime import timedelta
    from uninotifier import attendance, gpa
    from uninotifier.web import actions, data
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        restore = _isolated_term(tmp)
        srv = _Server()
        try:
            state = gpa.load()
            state.update(cgpa=75.0, passed_hours=90)
            state["courses"] = {"Invented Course": gpa.new_course(), "Another Course": gpa.new_course()}
            gpa.save(state)
            assert actions.marks({"course": "Invented Course", "got": 42, "out_of": 60}) == (True, "")
            assert gpa.coursework(gpa.load()["courses"]["Invented Course"]) == (42.0, 60.0)
            before = json.dumps(gpa.load(), sort_keys=True)
            for bad in ({"course": "Not A Course", "got": 1, "out_of": 60}, {"course": "Invented Course", "got": 61, "out_of": 60},
                        {"course": "Invented Course", "got": 1, "out_of": 100}, {"course": "Invented Course", "got": True, "out_of": 60},
                        {"course": "Invented Course", "got": "42", "out_of": 60}, {"course": None}, {"course": "Invented Course", "got": -1, "out_of": 60}):
                done, problem = actions.marks(bad)
                assert not done and problem, bad
            assert json.dumps(gpa.load(), sort_keys=True) == before, "a refused mark changes nothing"
            assert actions.marks({"course": "Invented Course", "clear": True}) == (True, "")
            assert gpa.coursework(gpa.load()["courses"]["Invented Course"]) is None
            typed = gpa.load()
            typed["courses"]["Invented Course"]["grade"] = 50.0                       # a final mark typed by hand, taken back
            gpa.save(typed)
            assert actions.marks({"course": "Invented Course", "clear_grade": True}) == (True, "")
            assert gpa.load()["courses"]["Invented Course"]["grade"] is None

            gpa.lock.acquire()                                # the Midterm Watch is saving
            worker = threading.Thread(target=actions.marks, args=({"course": "Another Course", "got": 30, "out_of": 50},))
            try:
                worker.start()
                time.sleep(0.1)
                assert worker.is_alive(), "waits for the other save"
            finally:
                gpa.lock.release()
            worker.join(5)
            assert gpa.coursework(gpa.load()["courses"]["Another Course"]) == (30.0, 50.0)
            for writer, args in ((gpa.set_base, (76.0, 93)), (gpa.record_portal_grades, ({"Invented Course": 88.0},)),
                                 (gpa.sync_retakes, ({"Another Course": 40.0},))):      # the Finals Watch, /transcript
                gpa.lock.acquire()
                worker = threading.Thread(target=writer, args=args)
                try:
                    worker.start()
                    time.sleep(0.05)
                    assert worker.is_alive(), f"{writer.__name__} waits for the lock"
                finally:
                    gpa.lock.release()
                worker.join(5)
            saved = gpa.load()
            assert saved["cgpa"] == 76.0 and saved["courses"]["Invented Course"]["portal_grade"] == 88.0
            assert saved["courses"]["Another Course"]["old_grade"] == 40.0
            assert gpa.coursework(saved["courses"]["Another Course"]) == (30.0, 50.0), "the typed mark survived them all"
            state = gpa.load()
            state["courses"]["Invented Course"]["portal_grade"] = None
            state["courses"]["Another Course"].update(retake=False, old_grade=None, retake_source=None)
            gpa.save(state)

            answer, problem = actions.gpa_plan({"target": 80, "scope": "semester"})
            assert not problem and answer["status"] in ("secured", "reachable", "out_of_reach") and answer["needed"] is not None
            assert set(answer["each"]) == {"Invented Course", "Another Course"}, "both still without a grade"
            assert answer["ceilings"] == {"Invented Course": 100.0, "Another Course": 80.0}, "30 of 50 lost 20 already"
            for bad in ({"target": 0, "scope": "semester"}, {"target": 101, "scope": "cgpa"}, {"target": True, "scope": "cgpa"},
                        {"target": 80, "scope": "year"}, {}):
                assert actions.gpa_plan(bad)[0] is None, bad

            now = datetime.now()
            day, courses = _a_counted_day(now)
            stamp = day.isoformat()
            assert any(d["day"] == stamp for d in data.week(now)["recent"]), "a recent day can be recorded"
            assert actions.attend_day({"day": stamp, "absent": [courses[0]]}) == (True, "")
            assert attendance.count(courses[0]) == 1 and attendance.load()["answered"][stamp] in ("some", "none")
            assert actions.attend_day({"day": stamp, "absent": [courses[0], courses[0]]}) == (True, "")
            assert attendance.count(courses[0]) == 1, "the same day twice counts once"
            assert actions.attend_day({"day": stamp, "absent": []}) == (True, "")
            assert attendance.count(courses[0]) == 0 and attendance.load()["answered"][stamp] == "all", "answered again: replaced"
            before_class = datetime.combine(day, datetime.min.time()).timestamp() + 60
            done, problem = actions.attend_day({"day": stamp, "absent": []}, now=before_class)
            assert not done and "not started" in problem, "never a day whose lectures are still to come"
            future = (now + timedelta(days=2)).date().isoformat()
            for bad in ({"day": future, "absent": []}, {"day": "2020-01-01", "absent": []},
                        {"day": "not a day", "absent": []}, {"day": stamp, "absent": ["Not That Day"]},
                        {"day": stamp, "absent": "all"}, {"day": 5, "absent": []}):
                done, problem = actions.attend_day(bad)
                assert not done and problem, bad
            assert attendance.count(courses[0]) == 0

            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda path, body: srv.ask("POST", path, headers=post, body=json.dumps(body).encode())
            status, _, body = ask("/api/marks", {"course": "Invented Course", "got": 10, "out_of": 20})
            assert status == 200 and json.loads(body)["courses"], "answers with the Grades screen"
            assert ask("/api/marks", {"course": "Nope", "got": 1, "out_of": 2})[0] == 400
            status, _, body = ask("/api/gpa-plan", {"target": 70, "scope": "cgpa"})
            assert status == 200 and json.loads(body)["scope"] == "cgpa"
            assert ask("/api/gpa-plan", {"target": "x", "scope": "cgpa"})[0] == 400
            status, _, body = ask("/api/attend-day", {"day": stamp, "absent": courses[:1]})
            assert status == 200 and json.loads(body)["attendance"] and attendance.count(courses[0]) == 1
            assert ask("/api/attend-day", {"day": "2020-01-01", "absent": []})[0] == 400
            assert srv.ask("POST", "/api/marks", headers={**srv.origin, "Content-Type": "application/json"}, body=b"{}")[0] == 401
        finally:
            srv.close()
            restore()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_today_asks_about_attendance_once_the_day_is_over():
    """Today's "Did you attend?" comes once the day's last counted lecture is over (as Slack asks), and goes away once
    answered; today's reminders sit on the day's rail."""
    from datetime import timedelta
    from uninotifier import attendance, schedule
    from uninotifier.web import data
    with tempfile.TemporaryDirectory() as tmp:
        restore = _isolated_term(tmp)
        try:
            sched = schedule.load_schedule()
            day, courses = _a_counted_day(datetime.now())
            over = attendance.day_over_at(day, sched)
            names = data.Names()
            before = attendance.load()
            early = data.attend_question(over - timedelta(minutes=1), sched, before, names)
            assert early is None or early["day"] != day.isoformat(), "not before its last lecture is over"
            asked = data.attend_question(over, sched, before, names)
            assert asked["day"] == day.isoformat() and [c["course"] for c in asked["courses"]] == courses
            attendance.record_day(day, [])
            again = data.attend_question(over, sched, attendance.load(), names)
            assert again is None or again["day"] < day.isoformat(), "answered: not asked again (an older day may be)"
            screen = data.today(over)
            assert "attend" in screen and isinstance(screen["reminders_today"], list) and isinstance(screen["reminders"], int)
        finally:
            restore()


def test_your_portal_code_can_be_typed_in_the_app():
    """While YOUR portal sign-in waits for its verification code, the app shows it (Today's data and /api/portal-code)
    and takes the code — only then, only a code, only from a paired device — and hands it to the waiting sign-in, as
    a reply in the chat does. A guest's sign-in never shows there."""
    from uninotifier.bot import portal_flow
    from uninotifier.web import data
    bot = portal_flow.chat
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep_auth = _isolated_auth(tmp)
        keep = (bot.send_view, portal_flow.guest_flow.guest_send, portal_flow.PORTAL_WAIT_FOR_CODE)
        said = []
        bot.send_view = lambda text, rows=None, **k: said.append(text)
        portal_flow.guest_flow.guest_send = lambda text, rows=None: said.append(text)
        portal_flow.PORTAL_WAIT_FOR_CODE = 30         # the code comes at once; a slow machine never runs out of wait
        import logging
        logged = []
        catcher = type("Catch", (logging.Handler,), {"emit": lambda self, record: logged.append(self.format(record))})()
        logging.getLogger("uninotifier").addHandler(catcher)
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            send = lambda code: srv.ask("POST", "/api/portal-code", headers=post, body=json.dumps({"code": code}).encode())
            assert json.loads(srv.ask("GET", "/api/portal-code", headers=jar)[2]) == {"waiting": None}
            assert send("481516")[0] == 409, "nothing waits: no code is taken"
            assert srv.ask("GET", "/api/portal-code")[0] == 401
            assert srv.ask("POST", "/api/portal-code", headers={**srv.origin, "Content-Type": "application/json"},
                           body=b'{"code": "481516"}')[0] == 401

            got = []
            asker = threading.Thread(target=lambda: got.append(portal_flow.ask_portal_code(1, True)))
            asker.start()
            _wait_for(lambda: portal_flow.code_waiting() is not None, "your sign-in waits")
            shown = json.loads(srv.ask("GET", "/api/portal-code", headers=jar)[2])["waiting"]
            assert shown["rejected"] is True and shown["until"] > shown["since"]
            assert data.today()["code"] == shown, "Today's data says so too: the app opens the code sheet"
            for bad in ("", "abc", "12 34 56 78 90 12", None, 481516):
                status, _, body = send(bad)
                assert status == 400 and json.loads(body)["error"], bad
            assert send("481 516")[0] == 200
            asker.join(5)
            assert got == ["481516"] and portal_flow.code_waiting() is None, "handed to the waiting sign-in"
            assert not any("481516" in text or "481 516" in text for text in said), "never repeated in the chat"
            assert not any("481516" in line or "481 516" in line for line in logged), "never in a log line"

            # a guest's sign-in: its code is theirs, typed in the chat; the app never asks for it
            guest = threading.Thread(target=lambda: got.append(portal_flow.ask_portal_code(1, False, for_guest=True)))
            guest.start()
            _wait_for(lambda: portal_flow._portal_code is not None, "the guest's sign-in waits")
            assert portal_flow.code_waiting() is None and send("111111")[0] == 409
            portal_flow.submit_code("222222")
            guest.join(5)
            assert got[-1] == "222222"
        finally:
            logging.getLogger("uninotifier").removeHandler(catcher)
            srv.close()
            bot.send_view, portal_flow.guest_flow.guest_send, portal_flow.PORTAL_WAIT_FOR_CODE = keep
            auth.STATE_FILE = keep_auth
            auth._cache.update(mtime=None, state=None)


def test_the_timetable_picture_from_the_app():
    """The Week screen's Timetable picture: the same files as Slack's Weekly Timetable button — your own in assets/
    first, else the drawn one (never one of each) — only for a paired device; none: 404; a failure: reported, 500."""
    from uninotifier import paths, timetable_image
    from uninotifier.web import data, server
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep_auth = _isolated_auth(tmp)
        keep = (paths.SCHEDULE_IMAGE, paths.SCHEDULE_PDF, timetable_image.ensure, server.failsafe.bug)
        own_png, own_pdf = Path(tmp) / "own.png", Path(tmp) / "own.pdf"
        drawn = (Path(tmp) / "drawn.png", Path(tmp) / "drawn.pdf")
        drawn[0].write_bytes(b"\x89PNG drawn")
        drawn[1].write_bytes(b"%PDF drawn")
        paths.SCHEDULE_IMAGE, paths.SCHEDULE_PDF = own_png, own_pdf
        timetable_image.ensure = lambda sched, hours=None: drawn
        reported = []
        server.failsafe.bug = lambda *a, **k: reported.append(a[0])
        srv = _Server()
        try:
            assert data.timetable_file("png") == drawn[0] and data.timetable_file("pdf") == drawn[1]
            own_png.write_bytes(b"\x89PNG yours")
            assert data.timetable_file("png") == own_png and data.timetable_file("pdf") is None, "yours only: never mixed"
            assert srv.ask("GET", "/api/timetable.png")[0] == 401
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            status, headers, body = srv.ask("GET", "/api/timetable.png", headers=jar)
            assert status == 200 and body == b"\x89PNG yours" and headers["content-type"] == "image/png"
            assert "nosniff" in headers["x-content-type-options"] and headers["cache-control"] == "no-store"
            tag = headers["etag"]                     # the app's kept copy asks with its tag: the same picture, no body
            status, headers, body = srv.ask("GET", "/api/timetable.png", headers={**jar, "If-None-Match": tag})
            assert status == 304 and body == b"" and headers["etag"] == tag and headers["cache-control"] == "no-store"
            own_png.write_bytes(b"\x89PNG yours, changed")
            status, headers, body = srv.ask("GET", "/api/timetable.png", headers={**jar, "If-None-Match": tag})
            assert status == 200 and body == b"\x89PNG yours, changed" and headers["etag"] != tag, "a new picture comes whole"
            assert srv.ask("GET", "/api/timetable.pdf", headers=jar)[0] == 404
            own_png.unlink()
            timetable_image.ensure = lambda sched, hours=None: None
            assert srv.ask("GET", "/api/timetable.png", headers=jar)[0] == 404, "no class: no picture"
            timetable_image.ensure = lambda sched, hours=None: 1 / 0
            assert srv.ask("GET", "/api/timetable.png", headers=jar)[0] == 500 and reported == ["bot:web-timetable"]
            assert srv.ask("GET", "/api/timetable.gif", headers=jar)[0] == 404, "only the two files"
        finally:
            srv.close()
            paths.SCHEDULE_IMAGE, paths.SCHEDULE_PDF, timetable_image.ensure, server.failsafe.bug = keep
            auth.STATE_FILE = keep_auth
            auth._cache.update(mtime=None, state=None)


def test_when_the_degree_may_be_finished():
    """Expected to graduate, by the university's rules on hours with this term's courses counted as passed: a regular
    term takes 18, the graduation term up to 21; a summer 9, and 12 only when it is the last. 19 hours left after the
    first semester: the second one is the last. The terms ahead and the rules go to the app's planner; this term the
    last one, or the plan complete; none without a year to count from."""
    from uninotifier import registration
    from uninotifier.web import data
    sems = [{"term": "First semester 2026/2027"}, {"term": "Second semester 2025/2026"}]
    found = data.graduation({"after": 19, "term": 15}, sems)
    assert found["no_summer"] == {"term": "Second semester 2026/2027", "hours": [19.0]}, "21 in the graduation term"
    assert found["fastest"] == found["no_summer"] and found["left"] == 19.0
    assert [t["term"] for t in found["terms"][:4]] == ["Second semester 2026/2027", "Summer semester 2026/2027",
                                                       "First semester 2027/2028", "Second semester 2027/2028"]
    assert [t["kind"] for t in found["terms"][:3]] == ["regular", "summer", "regular"] and len(found["terms"]) == data.PLAN_TERMS
    assert found["rules"] == {"regular": [12, 15, 18], "regular_top": 21, "summer": [6, 9], "summer_top": 12}
    thirty = data.graduation({"after": 30, "term": 15}, sems)
    assert thirty["no_summer"] == {"term": "First semester 2027/2028", "hours": [18.0, 0.0, 12.0]}
    assert thirty["fastest"] == {"term": "Summer semester 2026/2027", "hours": [18.0, 12.0]}, "12 in a summer: the last one"
    forty = data.graduation({"after": 40, "term": 15}, sems)
    assert forty["fastest"] == {"term": "First semester 2027/2028", "hours": [18.0, 9.0, 13.0]}, "9 in a summer that is not the last"
    assert registration.SUMMER_HOURS == (6, 9), "a summer takes 6 or 9 (the owner's rule, 2026-12-03)"
    assert data.graduation({"after": 0, "term": 15}, sems)["done"] == "First semester 2026/2027", "this term is the last"
    complete = data.graduation({"after": 0, "term": 0}, sems)
    assert complete["done"] is None and complete["left"] == 0 and complete["no_summer"] is None, "the plan is complete"
    assert data.graduation({"after": 30, "term": 15}, []) is None
    assert data.graduation({"after": 30, "term": 15}, [{"term": "First semester"}]) is None, "no year to count from"
    assert data.plan_terms(500, found["terms"], True) is None, "longer than the terms laid out"


def test_free_together_from_two_timetables():
    """Free together: the stretches between 8 am and 8 pm when neither has a lecture (an online one counts as busy),
    marked on campus only between both people's campus lectures; the best time is the longest on campus, else a day
    off for both; the courses both take by code, and whether in the same section. Odd rows are left out, never a crash."""
    from uninotifier import freetime

    def lec(start, end, mode="In-Person"):
        return {"start": start, "end": end, "mode": mode}
    mine = freetime.week({"sun": [lec("08:00", "09:30"), lec("12:30", "14:00")], "tue": [lec("10:00", "11:30")],
                          "wed": [lec("18:00", "19:15", "Online")], "fri": [lec("09:00", "10:00")],
                          "mon": ["odd", lec("11:00", "10:00"), lec("x", "10:00"), {"start": "25:00", "end": "26:00"}]})
    theirs = freetime.week(freetime.from_slots([
        {"day": "sun", "start": "08:00", "end": "09:30", "mode": "In-Person"},
        {"day": "sun", "start": "11:00", "end": "12:30", "mode": "Blended"},
        {"day": "sun", "start": "14:00", "end": "15:30", "mode": "Online"},
        {"day": "tue", "start": "10:00", "end": "11:30", "mode": "Online"},
        {"day": "sat", "start": "10:00", "end": "11:30", "mode": "In-Person"}, "odd"]))
    assert mine["mon"] == [] and "fri" not in mine, "odd rows and days outside the week are left out"
    found = freetime.compare(mine, theirs, {"0900101": "1", "0900102": ""}, {"0900101": "1", "0900103": "2", "0900102": "3"})
    days = {d["day"]: d for d in found["days"]}
    assert [d["day"] for d in found["days"]] == ["sun", "mon", "tue", "wed", "thu"]
    assert {k: d["kind"] for k, d in days.items()} == {"sun": "both", "mon": "off", "tue": "one", "wed": "away", "thu": "off"}
    assert days["sun"]["free"] == [{"from": "09:30", "to": "11:00", "minutes": 90, "campus": True},
                                   {"from": "15:30", "to": "20:00", "minutes": 270, "campus": False}], \
        "after their last campus lecture (12:30) it is not time on campus together, however long"
    assert days["mon"]["free"] == [{"from": "08:00", "to": "20:00", "minutes": 720, "campus": False}]
    assert days["tue"]["free"][0] == {"from": "08:00", "to": "10:00", "minutes": 120, "campus": False}
    assert found["best"] == {"day": "sun", "from": "09:30", "to": "11:00", "minutes": 90, "campus": True, "why": "campus"}
    assert found["both_days"] == ["sun"] and found["off_days"] == ["mon", "thu"] and found["available"]
    assert found["shared"] == [{"code": "0900101", "same_section": True}, {"code": "0900102", "same_section": None}], \
        "an unknown section of yours: neither 'the same' nor 'another'"
    assert freetime.compare(mine, theirs, {"0900103": "1"}, {"0900103": "2"})["shared"][0]["same_section"] is False
    assert days["sun"]["theirs"][-1] == {"from": "14:00", "to": "15:30", "campus": False}

    # a gap shorter than MIN_GAP is no time to meet; no campus day together: the best is a day off for both
    tight = freetime.week({"sun": [lec("08:00", "10:00"), lec("10:20", "20:00")]})
    assert freetime.compare(tight, freetime.week({}))["days"][0]["free"] == []
    apart = freetime.compare(freetime.week({"sun": [lec("08:00", "09:00")]}), freetime.week({"mon": [lec("08:00", "09:00")]}))
    assert apart["both_days"] == [] and apart["best"] is None, "never on campus the same day: no time to meet (a day off is none)"
    assert apart["available"] and apart["days"][1]["theirs"], "theirs is there on Monday"
    # no gap on campus together, but one finishes and the other comes soon after: the short wait in between
    edge = freetime.compare(freetime.week({"sun": [lec("08:00", "09:30")]}), freetime.week({"sun": [lec("10:30", "12:00")]}))
    assert edge["best"] == {"day": "sun", "from": "09:30", "to": "10:30", "minutes": 60, "campus": False, "why": "edge"}
    far = freetime.compare(freetime.week({"sun": [lec("08:00", "09:30")]}), freetime.week({"sun": [lec("14:00", "15:30")]}))
    assert far["best"] is None, "more than EDGE_WAIT apart: no one waits that long"
    online = freetime.compare(freetime.week({"sun": [lec("08:00", "09:30"), lec("10:00", "10:30", "Online")]}),
                              freetime.week({"sun": [lec("10:30", "12:00")]}))
    assert online["best"] is None, "an online lecture in the wait: no time"
    activity = freetime.compare(freetime.week({"mon": [lec("09:30", "11:00", "Activity")]}), freetime.week({}))
    assert activity["days"][1]["kind"] == "off" and activity["days"][1]["free"][0]["minutes"] == 720, \
        "an activity slot is no class: the day stays free"
    full = {day: [lec("08:00", "20:00")] for day in freetime.DAYS}
    none = freetime.compare(freetime.week(full), freetime.week(full))
    assert none["best"] is None and all(d["free"] == [] for d in none["days"])
    assert freetime.compare(freetime.week(full), freetime.week({}))["available"] is False, "no timetable of theirs"


def _wait_for(check, what: str, seconds: float = 5.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.01)
    raise AssertionError(f"waited for: {what}")


def test_a_friends_record_once_in_the_app():
    """Look up a friend: their student ID and password start ONE sign-in (the portal lock, as /guest); the code the
    portal sent them is typed in the app; their record shows with the target calculator of /guest. The password is
    never kept, never in an answer or an error; the record is forgotten at sign-out or FORGET_AFTER after it was read;
    signing out while it reads keeps nothing. Only a paired device reaches it."""
    from support import _guest_sem
    from uninotifier import guest, maintenance, portal
    from uninotifier.bot import portal_flow
    from uninotifier.web import data as web_data
    from uninotifier.web import guest as web_guest
    secret = "Invented-Pa55word"
    semesters = [
        _guest_sem("First semester 2026/2027", [("0101221", "جبر خطي (1)", 3, None), ("0135220", "قواعد البيانات", 3, None)]),
        _guest_sem("Second semester 2025/2026", [("0112212", "تراكيب البيانات", 3, 30), ("0135323", "تنقيب البيانات", 3, 72)], 51),
        _guest_sem("First semester 2025/2026", [("0142251", "قواعد البيانات", 3, 20), ("0112220", "برمجة كينونية", 3, 75)], 47),
    ]
    finance = [["", "الفصل الدراسي", "الحالة", "التخصص", "عدد الساعات", "الرصيد"],
               ["", "الفصل الأول 2026/2027", "منتظم", "نظم المعلومات", "18", "د.أ0"]]
    results = {"transcript": portal.Result("transcript", True, None, [], {"passed_hours": 6.0, "cgpa": 52.0,
                                                                          "record_cgpa": 52.4, "record_hours": 12.0},
                                           [], [], {"semesters": semesters, "status": "منتظم"}),
               "grades": portal.Result("grades", True, data={"results": [{"code": "0101221", "mark": 64.0}]}),
               "balance": portal.Result("balance", True, None, [finance], {"balance": 225.0}),
               "home": portal.Result("home", True, data={"timetable": [
                   {"code": "0101221", "name": "جبر خطي (1)", "section": "2", "time": "[ 09:30_11:00 ] ح (و) ث (ك)"}]})}
    calls, release = [], threading.Event()

    def fake_fetch(sections, ask_code, creds=None, keep_debug=True, extra=None):
        calls.append({"sections": sections, "creds": creds, "keep_debug": keep_debug})
        first = ask_code(1, False)
        calls[-1]["codes"] = [first]
        if first == "111111":
            calls[-1]["codes"].append(ask_code(2, True))          # the portal refused the first code
        if calls[-1]["codes"][-1] is None:
            raise portal.PortalError("No verification code arrived in time.")
        release.wait(5)
        return results

    keep = (portal.fetch_many, web_guest.failsafe.bug)
    scratch = tempfile.TemporaryDirectory()
    restore = _isolated_term(scratch.name)                       # Moodle's saved state (English names) is not yours
    portal.fetch_many = fake_fetch
    reported = []
    web_guest.failsafe.bug = lambda *a, **k: reported.append(a[0])
    web_guest.end()
    try:
        assert web_guest.state() == {"state": "idle", "forget_minutes": web_guest.FORGET_AFTER // 60}
        for user, password in (("", secret), ("12 34", secret), ("x" * 21, secret), (1234, secret), ("2024001", ""),
                               ("2024001", None), ("2024001", "p" * (web_guest.PASSWORD_MAX + 1))):
            answer, problem = web_guest.act({"action": "start", "user": user, "password": password})
            assert answer is None and problem, (user, password)
        assert web_guest.act({"action": "drop"})[0] is None and web_guest.state()["state"] == "idle"
        portal_flow._portal_lock.acquire()
        try:
            assert web_guest.start("2024001", secret) == "A portal request is already running — try again in a minute."
        finally:
            portal_flow._portal_lock.release()

        # sign in: the code is asked for, a wrong one is refused by the portal, the right one gets the record
        answer, problem = web_guest.act({"action": "start", "user": " 2024001 ", "password": secret})
        assert problem == "" and answer["state"] in ("signing", "code") and answer["user"] == "2024001"
        assert web_guest.start("2024002", secret) == "A guest look-up is already running."
        _wait_for(lambda: web_guest.state()["state"] == "code", "the code field")
        shown = web_guest.state()
        assert shown["rejected"] is False and shown["until"] > time.time()
        assert calls[0] == {"sections": ["transcript", "grades", "balance", "home"], "creds": ("2024001", secret),
                            "keep_debug": False}, "/guest's pages and their timetable, in the one sign-in"
        for bad in ("", "abc", "12 34 56 78 90 12", None, 123456):
            assert web_guest.code(bad), bad
        assert web_guest.act({"action": "code", "code": "111 111"})[1] == ""
        _wait_for(lambda: web_guest.state().get("rejected") is True, "the portal refused the first code")
        assert web_guest.act({"action": "code", "code": "222-222"})[1] == ""
        assert web_guest.code("333333") == "The sign-in is not waiting for a code."
        release.set()
        _wait_for(lambda: web_guest.state()["state"] == "done", "the record")
        assert calls[0]["codes"] == ["111111", "222222"] and not portal_flow._portal_lock.locked()

        shown = web_guest.state()
        r = shown["record"]
        assert secret not in json.dumps(shown, ensure_ascii=False) and secret not in repr(web_guest._session)
        assert r["cgpa"] == 52.4 and r["portal_cgpa"] == 52.0 and r["passed_hours"] == 6.0 and r["major"] == "نظم المعلومات"
        assert r["status"] == "Regular / Good Standing" and r["status_ar"] == "منتظم"
        assert r["fees"] == {"due": 225.0}, "what a friend owes is shown with their registration"
        assert [t["in_progress"] for t in r["terms"]] == [True, False, False]
        assert r["terms"][0]["courses"][0]["mark"] == 64.0, "this term's published mark fills in"
        assert r["terms"][2]["courses"][0]["repeated"] is True, "Databases is being retaken: the old attempt is replaced"
        owed = {c["code"]: c for c in r["owed"]}
        assert set(owed) == {"0112212", "0142251"} and owed["0142251"]["retaking"] and not owed["0112212"]["retaking"]
        assert shown["forget_at"] - web_guest._session["read_at"] == web_guest.FORGET_AFTER
        together = r["together"]
        assert together["available"] and [x for d in together["days"] for x in d["theirs"]] == [
            {"from": "09:30", "to": "11:00", "campus": True}, {"from": "09:30", "to": "11:00", "campus": False}], \
            "their timetable from their home page: Sunday on campus, Tuesday online"
        assert {"days", "best", "both_days", "off_days", "shared"} <= set(together)

        # their timetable unreadable, or Free together failing: the record still shows, without it
        assert web_guest._together(None, None) is None
        assert web_guest._together(portal.Result("home", False), None) is None

        # your side: your lanes from your schedule, the courses you share from its codes (a past term's class table
        # is not trusted for sections)
        from uninotifier import classtable, schedule
        keep_sched = (schedule.load_schedule, classtable.known, classtable.load)
        schedule.load_schedule = lambda: {"days": {"sun": [{"start": "08:00", "end": "09:00", "mode": "In-Person"}]},
                                          "course_codes": {"0101221": "Linear Algebra"}}
        classtable.load = lambda: {"slots": [{"code": "0101221", "section": "2"}]}
        try:
            classtable.known = lambda now=None: True
            mine = web_guest._together(results["home"], web_data.Names())
            assert mine["days"][0]["mine"] == [{"from": "08:00", "to": "09:00", "campus": True}]
            assert mine["shared"] == [{"code": "0101221", "same_section": True, "name_ar": "جبر خطي (1)",
                                       "name_en": mine["shared"][0]["name_en"]}]
            classtable.known = lambda now=None: False
            stale = web_guest._together(results["home"], web_data.Names())
            assert stale["shared"][0]["same_section"] is None, "a past term's section says nothing"
        finally:
            schedule.load_schedule, classtable.known, classtable.load = keep_sched

        # their degree from their own study plan, with graduation; no plan: none (the rest still shows)
        assert r["degree"] is None and r["registration"] == {"available": False}, "this invented transcript has no plan"
        from support import _plan_html
        from uninotifier import degreeplan
        plan = degreeplan.parse(_plan_html())
        names = web_data.Names(plan)
        degree = web_guest._degree(plan, semesters, names)
        assert degree["available"] and degree["progress"]["degree"] > 0 and "graduation" in degree
        assert web_guest._degree(None, semesters, names) is None and web_guest._degree({"categories": []}, [], names) is None

        # the target calculator: guest.trajectory's own numbers
        answer, problem = web_guest.act({"action": "target", "target": 70})
        expected = guest.trajectory(semesters, 70.0)
        assert problem == "" and answer["in_progress"] and answer["term_hours"] == expected["term_hours"]
        assert [(x["terms"], x["hours"], x["needed"], x["verdict"]) for x in answer["rows"]] == expected["rows"]
        for bad in (39, 101, "70", True, None):
            assert web_guest.target(bad)[0] is None, bad

        # forgotten FORGET_AFTER after it was read, and at once on sign-out
        read_at = web_guest._session["read_at"]
        assert web_guest.state(now=read_at + web_guest.FORGET_AFTER - 1)["state"] == "done"
        assert web_guest.state(now=read_at + web_guest.FORGET_AFTER + 1) == {"state": "idle", "forget_minutes": 15}
        assert web_guest._session == {} and web_guest.target(70) == (None, "This guest session has ended.")

        # signing out while the sign-in waits for its code: the reading stops, nothing is kept
        release.clear()
        assert web_guest.start("2024003", secret) == ""
        _wait_for(lambda: web_guest.state()["state"] == "code", "the code field")
        assert web_guest.act({"action": "end"})[0] == {"state": "idle", "forget_minutes": 15}
        _wait_for(lambda: not portal_flow._portal_lock.locked(), "the reading let go of the portal")
        assert web_guest.state()["state"] == "idle" and calls[-1]["codes"] == [None]

        # signing out while it reads: the record that arrives afterwards is dropped
        assert web_guest.start("2024004", secret) == ""
        _wait_for(lambda: web_guest.state()["state"] == "code", "the code field")
        web_guest.code("444444")
        _wait_for(lambda: web_guest.state()["state"] == "signing", "reading")
        web_guest.end()
        release.set()
        _wait_for(lambda: not portal_flow._portal_lock.locked(), "the reading let go of the portal")
        assert web_guest.state()["state"] == "idle" and web_guest._session == {}

        # failures: what the portal said (redacted, never the password), the portal down, a crash reported
        for raised, error in ((portal.PortalError(f"Wrong username or password ({secret})"), "refused"),
                              (maintenance.PortalUnavailable("portal", "timeout"), "down"),
                              (RuntimeError("boom"), "crashed")):
            portal.fetch_many = lambda *a, exc=raised, **k: (_ for _ in ()).throw(exc)
            assert web_guest.start("2024005", secret) == ""
            _wait_for(lambda: web_guest.state()["state"] == "failed", error)
            shown = web_guest.state()
            assert shown["error"] == error and secret not in json.dumps(shown), shown
            assert not portal_flow._portal_lock.locked()
        assert reported == ["bot:web-guest"], "only the crash is a bug to report"
        portal.fetch_many = lambda *a, **k: {"transcript": portal.Result("transcript", True)}
        assert web_guest.start("2024006", secret) == "", "a failed look-up can be tried again"
        _wait_for(lambda: web_guest.state()["state"] == "failed", "no courses read")
        assert web_guest.state()["error"] == "unreadable"
        keep_together = web_guest._together
        web_guest._together = lambda *a: 1 / 0
        try:
            view, _ = web_guest._view(results)
        finally:
            web_guest._together = keep_together
        assert view["together"] is None and view["cgpa"] == 52.4 and reported[-1] == "bot:web-guest-together"

        # forgotten on time even when no one looks again (a timer), a failed look-up and its student ID too
        keep_after = web_guest.FORGET_AFTER
        web_guest.FORGET_AFTER = 0.2
        try:
            assert web_guest.start("2024007", secret) == ""
            _wait_for(lambda: web_guest._session.get("state") == "failed", "the look-up ended")
            _wait_for(lambda: web_guest._session == {}, "forgotten by the timer, without a look")
        finally:
            web_guest.FORGET_AFTER = keep_after
    finally:
        portal.fetch_many, web_guest.failsafe.bug = keep
        release.set()
        web_guest.end()
        _wait_for(lambda: not portal_flow._portal_lock.locked(), "every reading ended")
        restore()
        scratch.cleanup()

    # only a paired device, only JSON from the app's own origin
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep_auth = _isolated_auth(tmp)
        srv = _Server()
        try:
            assert srv.ask("GET", "/api/guest")[0] == 401
            assert srv.ask("POST", "/api/guest", headers={**srv.origin, "Content-Type": "application/json"},
                           body=b'{"action": "end"}')[0] == 401
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            assert json.loads(srv.ask("GET", "/api/guest", headers=jar)[2])["state"] == "idle"
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            status, _, body = srv.ask("POST", "/api/guest", headers=post, body=json.dumps({"action": "start", "user": "no"}).encode())
            assert status == 400 and json.loads(body)["error"] == "Type their student ID (the portal username)."
            assert srv.ask("POST", "/api/guest", headers={**jar, "Origin": "https://elsewhere.example", "Content-Type": "application/json"},
                           body=b'{"action": "end"}')[0] == 403
        finally:
            srv.close()
            auth.STATE_FILE = keep_auth
            auth._cache.update(mtime=None, state=None)


def test_the_app_opens_from_the_phone_without_waiting():
    """The app's own files never wait on the network: the service worker answers them from the phone at once
    (cache first, filled fresh, never from the browser's own HTTP cache); a new version is a new worker (its cache name
    is a hash of the files this server serves), which takes over and reloads the app once, never while typing. Over
    the network the files go compressed, and a file the phone already has is answered 304 with no body."""
    import gzip
    from uninotifier.web import server
    static = server.STATIC_DIR
    worker = (static / "sw.js").read_text(encoding="utf-8")
    assert 'cache: "reload"' in worker, "the install fetches fresh files, not the browser's cached ones"
    handler = worker[worker.index('addEventListener("fetch"'):worker.index('addEventListener("push"')]
    assert handler.index("match(") < handler.index("fetch("), "the phone's copy answers first; the network only on a miss"
    assert server.BUILD_MARK in worker
    script = app_js()
    taking = 'addEventListener("controllerchange"'
    assert taking in script and "typing()" in script[script.index(taking):][:300], "never reloaded under your typing"
    waiting = script[script.index("function waitForNewVersion"):][:1500]
    assert "location.reload()" not in waiting.split("now.running !== before")[1][:300], \
        "a new version reloads once, when its worker takes over, never first on the old worker's files"
    # on the iPhone a localStorage read stopped the whole page for exactly 60 s at the Home Screen app's start: what
    # the device keeps is in IndexedDB, read with a time limit, and localStorage is only ever wiped (its old copy)
    assert not re.search(r"localStorage\.(getItem|setItem|key|length|clear)|localStorage\[", script), \
        "nothing reads or writes localStorage"
    assert "indexedDB.open(" in script and "STORE_WAIT" in script[script.index("refresh();", script.index("parseHash());")):]
    assert "if (!booted) return;" in script[script.index("function render()"):][:200]
    wipe = script[script.index("function wipeLegacy()"):][:400]
    assert "localStorage.removeItem" in wipe and "!document.hidden" in wipe, "the old copy goes only while the app is left"
    assert script.count("localStorage.removeItem") == 1, "nowhere else, never on the screen in use"
    boot = script[script.index("Promise.all([store.get(\"prefs\""):][:2000]
    early = boot[:boot.index('store.read("seenUpdates")')]
    assert 'store.set("seenUpdates"' not in early, "a slow store never marks everything since your last look as read"
    assert "app.seenMarked" in boot
    # the screens are kept as soon as Today's answer arrives (an app closed a moment later still opens at once next
    # time), and never before the start has merged the ones kept earlier (that would drop the other screens)
    today = script[script.index('const today = api("/api/today")'):][:700]
    assert "if (data && booted && app.paired) saveScreens();" in today
    assert "if (app.data && app.paired) saveScreens();" in boot[boot.index("loadSaved(saved);"):][:300]
    poster = script[script.index("async function post("):][:400]
    assert "signal" in poster and "POST_TIMEOUT" in poster, "a POST that hangs never holds the app either"
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        try:
            status, headers, served = srv.ask("GET", "/sw.js")
            assert status == 200 and server.BUILD_MARK.encode() not in served
            build = srv.httpd.build
            assert build and build.encode() in served, "the worker's cache is named after this server's files"
            for path in ("/", "/js/95-frame.js", "/app.css", "/fonts/ReadexPro.ttf"):
                status, plain_headers, plain = srv.ask("GET", path)
                status_gz, headers, packed = srv.ask("GET", path, headers={"Accept-Encoding": "gzip, deflate, br"})
                assert status == status_gz == 200 and "content-encoding" not in plain_headers
                assert headers["content-encoding"] == "gzip" and gzip.decompress(packed) == plain, path
                assert len(packed) < len(plain) and "accept-encoding" in headers["vary"].lower(), path
                tag = headers["etag"]
                assert tag == plain_headers["etag"] and tag.startswith('"')
                status, headers, body = srv.ask("GET", path, headers={"If-None-Match": tag})
                assert status == 304 and body == b"" and headers["etag"] == tag, path
                assert "content-length" not in headers, "a 304's length would be taken as the file's (RFC 9110)"
                assert srv.ask("GET", path, headers={"If-None-Match": '"old"'})[0] == 200
            assert "content-encoding" not in srv.ask("GET", "/icon-192.png", headers={"Accept-Encoding": "gzip"})[1]
            assert srv.ask("GET", "/api/today", headers={"Accept-Encoding": "gzip"})[0] == 401
        finally:
            srv.close()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_how_long_the_app_took_to_open_is_logged_as_numbers_only():
    """Each opening, the device tells the PC how long its parts took (the page, app.js, the first screen, the fresh
    data; a worker or not; the page from the network or not), so a slow opening on the phone is found in the log.
    Only a paired device; only numbers and yes/no reach the log, never a text from the request."""
    import logging
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        logged = []
        catcher = type("Catch", (logging.Handler,), {"emit": lambda self, record: logged.append(record.getMessage())})()
        logger = logging.getLogger("uninotifier")
        level = logger.level
        logger.setLevel(logging.INFO)
        logger.addHandler(catcher)
        logging.disable(logging.NOTSET)                 # the suite keeps INFO out of the logs (support.py); this reads it
        srv = _Server()
        try:
            timing = {"page": 140.5, "script": 210, "screen": 260, "fresh": 4321, "worker": True, "fetched": False,
                      "css": 1200, "font": 2600, "ready": 5100, "boot": 6200, "origin": time.time() * 1000 - 9000,
                      "stored": 7300}
            plain = {**srv.origin, "Content-Type": "application/json"}
            assert srv.ask("POST", "/api/timing", headers=plain, body=json.dumps(timing).encode())[0] == 401
            assert not logged, "a stranger's numbers are never logged"
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **plain}
            assert srv.ask("POST", "/api/timing", headers=post, body=json.dumps(timing).encode())[0] == 200
            line = [m for m in logged if "opened" in m][-1]
            assert "0.1 s" in line and "0.2 s" in line and "0.3 s" in line and "4.3 s" in line, line
            assert "worker yes" in line and "page from the phone" in line, line
            assert "app.css 1.2 s" in line and "font 2.6 s" in line and "parsed 5.1 s" in line, line
            assert "storage read 7.3 s" in line and "script ran 6.2 s" in line and re.search(r"began (8\.9|9\.\d) s ago", line), line
            evil = {"page": "<script>", "screen": -5, "fresh": -1, "script": 10 ** 12, "worker": "yes", "fetched": "x\nFAKE",
                    "origin": "FAKE2", "boot": True}
            assert srv.ask("POST", "/api/timing", headers=post, body=json.dumps(evil).encode())[0] == 200
            line = [m for m in logged if "opened" in m][-1]
            assert "<script>" not in line and "FAKE" not in line and "began - ago" in line and "script ran -" in line and "\n" not in line and "fresh data failed" in line, line
            assert "worker no" in line, "only a real true is a yes"
            assert 'post("/api/timing"' in app_js()
        finally:
            logging.disable(logging.INFO)
            logger.removeHandler(catcher)
            logger.setLevel(level)
            srv.close()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_the_arabic_app_says_updates_and_terms_in_arabic():
    """On the Arabic app, an entry in Updates is titled in Arabic when the bot's heading is one of its own fixed ones
    (the words after a colon, a course or a mark, stay as they are), and every term name reads in Arabic, the
    transcript's too. Every fixed heading that reaches Updates has its Arabic title."""
    from uninotifier import media
    script = app_js()
    table = re.search(r"const TITLES_AR = \{(.*?)\n\};", script, re.S).group(1)
    arabic = dict(re.findall(r'"([^"]+)": "([^"]+)"', table))
    headings = {re.sub(r"^[^\w]+", "", h).strip("*") for h in media.NEW_ITEM_HEADINGS.values()}
    headings |= {"New Content", "Content Updated", "Grade Posted", "Marks Detected", "New Forum Reply",
                 "New Forum Topic", "New Moodle Message", "New Moodle Notification", "Reminder"}
    assert headings <= set(arabic), headings - set(arabic)
    assert all(re.search("[\u0600-\u06ff]", v) for v in arabic.values()), "each title is Arabic"
    assert "function feedTitle(" in script and "rowText(e.title" not in script and "remindSheet(e.title)" not in script
    assert 'class: "feed-top" }, h("strong", { dir: "auto", text: feedTitle(e) })' in script, "Updates' own list"
    assert 'class: "grow", dir: "auto", text: termName(term.term)' in script, "the transcript's terms too"


def test_time_left_is_exact_days_hours_minutes():
    """Every task and reminder says how long is left: days and hours from a day on, hours and minutes under a day,
    minutes under an hour; never negative, never a bare date. The app's own function runs here, in node."""
    import shutil
    import subprocess
    script = app_js()
    source = re.search(r"function remaining\(seconds\) \{.*?\n\}\n", script, re.S).group(0)
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    cases = [(0, "1 min"), (59, "1 min"), (60, "1 min"), (12 * 60 + 5, "12 min"), (3600, "1 h"), (3600 + 60, "1 h 1 min"),
             (5 * 3600 + 20 * 60, "5 h 20 min"), (23 * 3600 + 59 * 60, "23 h 59 min"), (86400, "1 d"),
             (2 * 86400 + 5 * 3600, "2 d 5 h"), (3 * 86400 + 10, "3 d"), (-500, "1 min")]
    arabic = [(5 * 3600 + 20 * 60, "5 س و20 د"), (2 * 86400 + 5 * 3600, "2 يوم و5 س"), (90, "1 د")]
    program = (f"const prefs = {{ lang: 'en' }};\n{source}\nconst out = [];\n"
               + "".join(f"out.push(remaining({s}));\n" for s, _ in cases)
               + "prefs.lang = 'ar';\n" + "".join(f"out.push(remaining({s}));\n" for s, _ in arabic)
               + "console.log(JSON.stringify(out));\n")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    import json
    assert json.loads(done.stdout) == [w for _, w in cases] + [w for _, w in arabic], done.stdout
    assert "fmtLeft(r.due - now)" in script and "remaining(r.due - Date.now() / 1000)" in script, "reminders show it too"


def test_every_average_has_its_out_of_four_line():
    """The 100-point figure stays as it is; a small line under it says the same on the 4-point scale (value / 25), on
    Me, Courses, the target result, the transcript's terms and the guest's page. The app's own function runs in node."""
    import json
    import shutil
    import subprocess
    script = app_js()
    source = re.search(r"function ofFour\(value\) \{.*?\n\}\n", script, re.S).group(0)
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    program = ("const h = (tag, props) => props;\n" + source + "console.log(JSON.stringify([ofFour(100), ofFour(80), ofFour(66.6),"
               " ofFour(0), ofFour(null), ofFour(undefined)]));\n")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    got = [None if x is None else x["text"] for x in json.loads(done.stdout)]
    assert got == ["≈ 4.00 / 4", "≈ 3.20 / 4", "≈ 2.66 / 4", "≈ 0.00 / 4", None, None], got
    for place in ("ofFour(g.cumulative)", "ofFour(gr.cumulative)", "ofFour(r.cgpa)", "ofFour(term.average)",
                  "ofFour(term.cumulative)", "(Number(r.semester) / 25)", "(avg / 25)"):
        assert place in script, place


def test_no_manual_check_buttons_everything_is_looked_at_every_minute():
    """Moodle and the portal are looked at every minute by themselves: Settings has no Check now button or sheet, and the
    Register page has no portal button: it reads every course by itself while registration is open."""
    script = app_js()
    for gone in ("checkNow", "pollCheck", "sheetCheck", "regReadAll", 'kind: "check"'):
        assert gone not in script, gone
    assert 'action: "look", deep: true' in script, "the page reads every course by itself"
    assert "every minute" in script, "Settings says how often it looks"


def test_courses_without_sections_that_are_not_registered_by_timetable_go_under_cannot():
    """Graduation project, field training, project method and military science have no sections to choose from: after a
    full read they sit under the folded list of courses that cannot be taken, with a reason, never among the available."""
    import json
    import shutil
    import subprocess
    script = app_js()
    pattern = re.search(r"const NO_TIMETABLE = (/.*?/i);", script).group(1)
    node = shutil.which("node")
    assert node
    names = ["مشروع التخرج", "تدريب ميداني",
             "منهجية بناء مشروع", "العلوم العسكرية",
             "معالجة اللغات الطبيعية", "Data Structures"]
    done = subprocess.run([node, "-"], input=f"const r = {pattern}; console.log(JSON.stringify({json.dumps(names)}.map((n) => r.test(n))));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [True, True, True, True, False, False], done.stdout
    assert "look.deep && !c.sections.length" in script and "NO_TIMETABLE.test(c.name" in script


def test_today_says_the_term_is_finished_once_every_final_mark_is_in():
    """Today carries a term-finished card when Finals Watch has read every final mark, and not before; the registration
    banner does not depend on which term it is (summer, first or second)."""
    import tempfile
    from pathlib import Path
    from uninotifier import finals
    from uninotifier.web import data
    keep = finals.STATE_FILE
    with tempfile.TemporaryDirectory() as tmp:
        finals.STATE_FILE = Path(tmp) / "finals.json"
        try:
            assert data._term_done() is None, "nothing read yet"
            state = finals.load()
            state.update(complete=False, total=5, published=3, term="Summer 2027")
            finals.save(state)
            assert data._term_done() is None, "marks still missing"
            state.update(complete=True, published=5)
            finals.save(state)
            assert data._term_done() == {"term": "Summer 2027", "total": 5}
        finally:
            finals.STATE_FILE = keep
    script = app_js()
    assert "d.term_done ? enter(" in script and "termDoneTitle" in script
    import inspect
    from uninotifier import registration_watch
    assert "term" not in inspect.getsource(registration_watch.observe).lower(), "registration opening is not tied to a term name"


def test_the_app_is_split_into_small_scripts_in_the_order_the_page_runs_them():
    """No script is a wall: each stays under 600 lines (the strings table, one object, excepted), the page, the worker
    and the server list the same files in the same order, and nothing else lives in the static folder's js directory."""
    from uninotifier.web import server
    static = server.STATIC_DIR
    page = (static / "index.html").read_text(encoding="utf-8")
    worker = (static / "sw.js").read_text(encoding="utf-8")
    assert re.findall(r'<script src="/(js/[^"]+)" defer></script>', page) == list(server.SCRIPTS), "the page runs them in order"
    for name in server.SCRIPTS:
        assert f'"/{name}"' in worker, f"the worker keeps {name} for offline"
        count = len((static / name).read_text(encoding="utf-8").splitlines())
        assert count <= (600 if name != "js/10-strings.js" else 700), (name, count)
    assert sorted(p.name for p in (static / "js").glob("*.js")) == sorted(n.split("/")[1] for n in server.SCRIPTS), "every script is listed"
    assert not (static / "app.js").exists()
    assert [p.name for p in sorted((static / "css").glob("*.css"))] == [n.split("/")[1] for n in server.STYLES], "every style part is listed"
    assert not (static / "app.css").exists() and server.read_static("app.css").count(b"@font-face") == 1


def test_courses_use_a_wide_screen_without_stretching_the_switch():
    """On a wide screen the Courses / Marks / Absences switch stays a compact switch and the courses sit in two columns."""
    from support import app_css
    css = app_css()
    assert re.search(r"@media \(min-width: 960px\) \{\s*\.page > \.seg\.wide \{[^}]*align-self: flex-start", css)
    assert re.search(r"@media \(min-width: 1280px\) \{\s*\.card\.list\.courses-list \{ display: grid; grid-template-columns: 1fr 1fr", css)


def test_today_says_registration_is_open_only_while_the_watch_has_just_seen_it_open():
    """The Today banner follows registration_watch: shown while the last look (under ten minutes old) saw it open, gone
    when it closes or when the watch has gone quiet."""
    import tempfile
    from pathlib import Path
    from uninotifier import registration_watch
    from uninotifier.web import data
    keep = registration_watch.STATE_FILE
    with tempfile.TemporaryDirectory() as tmp:
        registration_watch.STATE_FILE = Path(tmp) / "registration_watch.json"
        try:
            now = 1_800_000_000.0
            assert data.registration_is_open(now) is False, "no look yet"
            registration_watch.observe(True, now=now - 30)
            assert data.registration_is_open(now) is True
            assert data.registration_is_open(now + data.REGISTRATION_STALE + 60) is False, "an old yes is not shown"
            registration_watch.observe(False, now=now)
            assert data.registration_is_open(now) is False, "closed"
        finally:
            registration_watch.STATE_FILE = keep


def test_courses_marks_and_absences_are_one_place_and_me_has_no_duplicates():
    """Courses, Marks and Absences are three views of one tab (a switch at the top of each); Reminders belongs to Today;
    Me holds the person (GPA, hours), Academic, Tools and Settings, with no second Settings button and no second way in
    to marks, absences or reminders."""
    script = app_js()
    routes = dict(re.findall(r'^  (\w+): \{ place: "(\w+)"', script, re.M))
    assert routes["courses"] == routes["grades"] == routes["attendance"] == routes["need"] == "courses", routes
    assert routes["reminders"] == "today" and routes["register"] == routes["settings"] == routes["plan"] == "me", routes
    for view in ("viewCourses", "viewGrades", "viewAttendance"):
        body = script[script.index(f"function {view}("):]
        assert "coursesSwitch()" in body[:body.index("\n}\n")], view
    me = script[script.index("function viewMe("):]
    me = me[:me.index("\n}\n")]
    assert '"grades"' not in me and '"attendance"' not in me and '"reminders"' not in me and 'icon("settings"' not in me
    assert me.count('"settings"') == 1, "one way to Settings"
