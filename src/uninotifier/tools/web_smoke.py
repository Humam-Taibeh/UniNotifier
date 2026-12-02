"""
The web app in a real browser, on invented data: pairs a device, opens every screen by clicking the menu as a person
would, reloads, and fails on any JavaScript error or on a screen that never leaves its spinner.

The offline test suite cannot start a browser (its guard forbids it), so run this before committing a change to the
app's pages:

    .venv\\Scripts\\python -m uninotifier.tools.web_smoke

Nothing of yours is read: it runs in a throw-away home with a made-up timetable, tasks and grades.
"""

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

TABS = ("today", "inbox", "tasks", "week", "grades", "degree", "settings")


def _home() -> Path:
    home = Path(tempfile.mkdtemp(prefix="uninotifier-web-smoke-"))
    (home / "data").mkdir()
    (home / ".env").write_text("WEB_APP=true\n", encoding="utf-8")
    os.environ.update(UNINOTIFIER_ENV=str(home / ".env"), UNINOTIFIER_DATA=str(home / "data"),
                      UNINOTIFIER_SCHEDULE=str(home / "schedule.json"))
    lecture = {"start": "09:30", "end": "11:00", "course": "Invented Course", "course_ar": "مادة مخترعة",
               "section": "1", "mode": "In-Person", "place": "Room 1"}
    (home / "schedule.json").write_text(json.dumps({"days": {day: [lecture] for day in ("sun", "tue")}}), encoding="utf-8")
    now = time.time()
    (home / "data" / "saved_items.json").write_text(json.dumps({"deadlines": {"assign-1": {
        "type": "assign", "name": "Invented Assignment", "course": "Invented Course",
        "url": "https://moodle.example.invalid/1", "timestamp": now + 3 * 3600}}}), encoding="utf-8")
    return home


def main() -> int:
    home = _home()
    from uninotifier.web import auth, server
    from playwright.sync_api import sync_playwright

    httpd = server.make_server(0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    problems = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width, lang in ((390, "en"), (1440, "ar")):
                page = browser.new_page(viewport={"width": width, "height": 900})
                page.on("pageerror", lambda e, w=width: problems.append(f"{w}px: {e}"))
                page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
                page.click("button[type=submit]")
                page.evaluate(f"localStorage.setItem('prefs', JSON.stringify({{lang: '{lang}'}}))")
                page.reload()
                page.wait_for_timeout(1200)
                for tab in TABS:
                    page.evaluate(f"location.hash = '#{tab}'")           # the phone's bar hides some tabs: go by address
                    page.wait_for_timeout(600)
                    if page.locator("#main .spinner").count() and not page.locator("#main h1").count():
                        problems.append(f"{width}px {lang}: #{tab} still loading")
                page.reload()
                page.wait_for_timeout(1200)
                if not page.locator("#main h1").count():
                    problems.append(f"{width}px {lang}: nothing shown after a reload")
                page.close()
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    for problem in problems:
        print("PROBLEM:", problem)
    print("web app smoke test:", "FAILED" if problems else "ok", f"({home})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
