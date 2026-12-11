"""Who may use the bot, what never leaves the PC, and the test run's own isolation."""

from support import _fresh_failsafe, GUARD_HITS, _HOME, OUTBOX, portal_sections, REPO_PATH

import importlib
import json
import logging
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

from uninotifier import failsafe
from uninotifier import notifier
from uninotifier import paths
from uninotifier import schedule

def test_no_personal_values_in_the_code():
    """Anyone can run it: paths, student ID and semester come from .env / schedule.json."""
    from uninotifier import archive
    project = Path(__file__).resolve().parents[1]
    code = list((project / "src").rglob("*.py")) + list(project.glob("*.py"))
    # your own IDs, read from .env (so they are never written in this file either); a value still
    # copied from .env.example (what install.bat leaves before you fill it in) is nobody's
    from dotenv import dotenv_values
    from uninotifier import envcheck
    env = dotenv_values(project / ".env") if (project / ".env").is_file() else {}
    own_ids = {v.strip() for v in (env.get("STUDENT_ID"), env.get("PORTAL_USERNAME"),
                                   (env.get("ZUJ_USERNAME") or "").split("@")[0])
               if v and len(v.strip()) >= 6 and not envcheck._PLACEHOLDER.search(v.strip())}
    assert len(code) > 30, code
    for path in code:
        text = path.read_text(encoding="utf-8")
        for personal in ("Humam", "Year_04", *own_ids):
            assert personal not in text, (path.name, personal)
    for path in [*(project / "scripts").glob("*.ps1"), project / ".env.example", project / "schedule.example.json",
                 *project.glob("*.md"), *(project / "docs").glob("*.md")]:      # what a new student reads and runs
        text = path.read_text(encoding="utf-8").replace(REPO_PATH, "")      # the project's own public address is fine
        text = text.replace("(https://github.com/Humam-Taibeh)", "")        # ... and the "back to profile" link
        for personal in ("Humam", "Taibeh", "Year_04", *own_ids):
            assert personal not in text, (path.name, personal)
    for path in (project / "tests").glob("*.py"):           # the tests use a made-up ID, never the real one
        text = path.read_text(encoding="utf-8")
        for personal in own_ids:
            assert personal not in text, (path.name, "the real student ID")
    example = (project / ".env.example").read_text(encoding="utf-8")
    assert "\nARCHIVE_ROOT=\n" in example and "\nSTUDENT_ID=\n" in example, "optional settings are empty: off until filled in"
    assert archive.ARCHIVE_ROOT.is_absolute()
    assert set(portal_sections()) == {"transcript", "grades", "balance", "home", "registration"}, "a new portal page is a decision (home: the timetable)"

def test_secrets_never_reach_logs_or_alerts():
    """Every .env value (also URL-encoded, as inside a request), Moodle's session key and cookie and a
    healthchecks.io address are masked in log lines, tracebacks and alerts. .env is read again when it
    changes; short settings (WEB_PORT=20) are not secrets."""
    from uninotifier import maintenance

    password = "Hunter2!x y_z"
    token = "123456789:AAH" + "x" * 32
    keep = (notifier.SECRETS_FILE, notifier.SECRETS_RECHECK_SECONDS)
    with tempfile.TemporaryDirectory() as tmp:
        env = Path(tmp) / ".env"
        env.write_text(f'ZUJ_PASSWORD="{password}"\nCAMBRIDGE_PASSWORD={token}\nPORTAL_USERNAME=student4711\n'
                       "WEB_PORT=20\nHEALTHCHECK_URL=https://hc-ping.com/0f1e2d3c-aaaa-bbbb\n", encoding="utf-8")
        notifier.SECRETS_FILE, notifier.SECRETS_RECHECK_SECONDS = env, 0
        notifier.reset_secrets()
        _fresh_failsafe()
        try:
            leaky = (f"POST /login password={password} user=student4711 encoded=Hunter2%21x%20y_z plus=Hunter2%21x+y_z "
                     f"https://example.invalid/hook/{token}/send "
                     "HTTPSConnectionPool(host='elearning.zuj.edu.jo'): Max retries exceeded with url: "
                     "/lib/ajax/service.php?sesskey=AbC123xyz&info=core_course "
                     '{"sesskey":"Zz9Yy8"} Cookie: MoodleSession=k3y5ecret; MoodleSessionzuj=0ther '
                     "{'MoodleSession': 'pyrepr'} ping https://hc-ping.com/5a5a5a5a-1111-2222/fail "
                     "timeout 20 s")
            clean = notifier.redact(leaky)
            for secret in (password, "Hunter2%21x%20y_z", "Hunter2%21x+y_z", "student4711", token, "AbC123xyz",
                           "Zz9Yy8", "k3y5ecret", "0ther", "pyrepr", "5a5a5a5a", "0f1e2d3c"):
                assert secret not in clean, (secret, clean)
            assert "<ZUJ_PASSWORD>" in clean and "<PORTAL_USERNAME>" in clean and "timeout 20 s" in clean, clean
            assert "sesskey=<redacted>" in clean and "hc-ping.com/<redacted>" in clean

            # a traceback in the log file
            try:
                raise ConnectionError(f"login as student4711 with {password} refused")
            except ConnectionError:
                record = logging.LogRecord("uninotifier", logging.ERROR, __file__, 1, "Sign-in failed for %s",
                                           ("student4711",), sys.exc_info())
            line = notifier.RedactingFormatter("%(message)s").format(record)
            assert "Traceback" in line and password not in line and "student4711" not in line, line

            # an alert: headline, detail and the exception line
            failsafe.report("test:secret", "Sign-in as student4711 failed", detail=f"used {password}",
                            exc=RuntimeError(f"key {token} sesskey=AbC123xyz"))
            assert len(OUTBOX) == 1 and all(s not in OUTBOX[0] for s in ("student4711", password, token, "AbC123xyz"))
            # the portal's "can't sign in" reason shown in the app
            error = maintenance.unavailable(None, "portal", TimeoutError("page.goto timed out: ...?u=student4711"))
            assert "student4711" not in error.detail

            # .env changed: the new value is masked from then on
            env.write_text(env.read_text(encoding="utf-8") + "PORTAL_PASSWORD=Brand-New-Secret\n", encoding="utf-8")
            os.utime(env, (time.time() + 5, time.time() + 5))
            assert "Brand-New-Secret" not in notifier.redact("pw Brand-New-Secret")
        finally:
            notifier.SECRETS_FILE, notifier.SECRETS_RECHECK_SECONDS = keep
            notifier.reset_secrets()

def test_the_run_is_isolated_from_your_files():
    """The run (and every process it starts) reads the made-up .env and writes the throw-away data
    folder — never your .env or data/. UNINOTIFIER_ENV / UNINOTIFIER_DATA are what make it so."""
    import subprocess

    from uninotifier.monitor import config
    real_root = Path(__file__).resolve().parents[1]
    assert paths.ENV_FILE == _HOME / ".env" and paths.DATA == _HOME / "data"
    assert not str(paths.DATA).startswith(str(real_root)), "state lives outside the project"
    assert (config.USERNAME, config.PASSWORD) == ("tester@example.invalid", "not-a-real-password"), \
        "only the made-up credentials are loaded"
    assert notifier.SECRETS_FILE == paths.ENV_FILE
    from uninotifier import gitsync
    assert not gitsync.enabled() and gitsync.STATE_REPO == paths.DATA, "a throw-away state folder is never a backup repository"
    child = subprocess.run(
        [sys.executable, "-c", "from uninotifier import paths; print(paths.DATA); print(paths.ENV_FILE)"],
        capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONPATH": str(real_root / "src")})
    assert child.stdout.split() == [str(_HOME / "data"), str(_HOME / ".env")], (child.stdout, child.stderr[-300:])


def test_the_guards_block_the_network_and_the_browser():
    """The suite-wide guards: a real request to any outside host is refused and recorded (even when
    the code would have swallowed the error), so is starting a browser; loopback keeps working for
    the tests' own servers. The project's own paths are guarded too — the monitor's Browser class."""
    import requests
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    scan = importlib.import_module("uninotifier.monitor.scan")
    try:
        for attempt in (lambda: requests.get("https://elearning.zuj.edu.jo/my/", timeout=5),
                        lambda: socket.create_connection(("93.184.216.34", 443), timeout=5)):
            try:
                attempt()
                raise AssertionError("an outside connection got through")
            except (requests.ConnectionError, OSError):
                pass
        assert any("elearning.zuj.edu.jo" in h for h in GUARD_HITS) and any("93.184.216.34" in h for h in GUARD_HITS), GUARD_HITS
        GUARD_HITS.clear()
        try:
            scan.Browser().page                                  # what the monitor does to start Chromium
            raise AssertionError("a browser got started")
        except RuntimeError:
            pass
        assert GUARD_HITS and "browser" in GUARD_HITS[0]
    finally:
        GUARD_HITS.clear()

    class Hello(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"hi")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Hello)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert requests.get(f"http://127.0.0.1:{server.server_port}/", timeout=5).text == "hi"
        assert not GUARD_HITS, "loopback is allowed"
    finally:
        server.shutdown()


def test_no_personal_files_are_tracked():
    """A clone gets the code and the examples — never someone's settings, tracker, timetable or session."""
    import subprocess
    project = Path(__file__).resolve().parents[1]
    if not (project / ".git").exists():
        print("  (skipped: not a git checkout)")
        return
    files = subprocess.run(["git", "ls-files"], cwd=project, capture_output=True, text=True).stdout.splitlines()
    assert files, "git ls-files returned nothing"
    personal = [f for f in files if f in (".env", "schedule.json") or f.startswith(("data/", "logs/", "assets/Weekly_"))]
    assert personal == [], personal
    for example in (".env.example", "schedule.example.json", "scripts/setup_tasks.ps1", "scripts/remove_tasks.ps1"):
        assert (project / example).is_file(), example
    ignored = subprocess.run(["git", "check-ignore", ".env", "schedule.json", "data/saved_items.json",
                              "assets/Weekly_Schedule.png"], cwd=project, capture_output=True, text=True).stdout.split()
    assert len(ignored) == 4, ignored
    assert schedule.validate(json.loads((project / "schedule.example.json").read_text(encoding="utf-8"))) == []
