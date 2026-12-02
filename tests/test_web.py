"""The web app: pairing a device, the server's guards, what the screens are fed, and the app's own files."""

import http.client
import io
import json
import os
import re
import tempfile
import threading
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode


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
            assert headers["referrer-policy"] == "no-referrer"
            for path in ("/app.css", "/app.js", "/sw.js", "/manifest.webmanifest", "/icon.svg"):
                assert srv.ask("GET", path)[0] == 200, path
            assert srv.ask("HEAD", "/app.css")[2] == b""

            assert srv.ask("GET", "/", host="attacker.example")[0] == 421, "DNS rebinding: a foreign Host is refused"
            for path in ("/../.env", "/..%2f.env", "/static/app.js", "/app.js/../../.env", "/data/web_auth.json"):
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
                assert srv.ask("GET", "/", host="app.example.invalid")[0] == 200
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
                server.STATIC_DIR = Path(tmp) / "nowhere"
                try:
                    srv.ask("GET", "/app.css")
                except (http.client.HTTPException, ConnectionError):
                    pass                                         # the request failed; the server goes on
                assert reported[-1] == "bot:web-request", reported
                server.STATIC_DIR = keep_dir
                assert srv.ask("GET", "/app.css")[0] == 200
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


def test_the_app_files_are_safe_and_complete():
    """No inline script or style (the CSP forbids them); no innerHTML, eval or document.write in the app, and no style
    set through setAttribute (the CSP would block it; the CSSOM is allowed); every page the server lists exists;
    the manifest is valid; every English string has its Arabic twin; the pairing page escapes the code."""
    from uninotifier.web import server
    static = server.STATIC_DIR
    for name, _ in server.STATIC.values():
        assert (static / name).is_file(), name
    for page in ((static / "index.html").read_text(encoding="utf-8"), server.PAIR_PAGE):
        assert not re.search(r"<script(?![^>]*\bsrc=)", page) and "<style" not in page and " style=" not in page
    assert server.PAIR_PAGE.count("{code}") == 1
    script = (static / "app.js").read_text(encoding="utf-8")
    for banned in ("innerHTML", "outerHTML", "eval(", "document.write", "new Function", "insertAdjacentHTML",
                   'setAttribute("style"'):
        assert banned not in script, banned
    manifest = json.loads((static / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
    blocks = re.search(r"en: \{(.*?)\n  \},\n  ar: \{(.*?)\n  \},", script, re.S)
    english, arabic = (set(re.findall(r"\b(\w+): \"", block)) for block in blocks.groups())
    assert english and english == arabic, english ^ arabic
    assert "/api/" in (static / "sw.js").read_text(encoding="utf-8"), "the service worker never caches data"
