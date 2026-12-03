"""
The web app in a real browser, on invented data: pairs a device, opens every screen as a person would (on a phone
and on a desktop, in English and in Arabic, light and dark), opens the new-reminder and marks sheets, reloads, and
fails on any JavaScript error, on a screen that never leaves its spinner, or on a page wider than the phone.

The offline test suite cannot start a browser (its guard forbids it), so run this before committing a change to the
app's pages:

    .venv\\Scripts\\python -m uninotifier.tools.web_smoke [--shots FOLDER]

--shots saves a picture of every screen into FOLDER, to look at. Nothing of yours is read: it runs in a throw-away
home with a made-up timetable, tasks, marks and updates.
"""

import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

COURSE = "Invented Course"
ROUTES = ("today", "week", "courses", "course/" + quote(COURSE), "updates", "me", "grades", "need", "plan",
          "reminders", "attendance", "record", "settings", "inbox", "tasks", "degree")


def _home() -> Path:
    home = Path(tempfile.mkdtemp(prefix="uninotifier-web-smoke-"))
    data = home / "data"
    data.mkdir()
    (home / ".env").write_text("WEB_APP=true\n", encoding="utf-8")
    os.environ.update(UNINOTIFIER_ENV=str(home / ".env"), UNINOTIFIER_DATA=str(data),
                      UNINOTIFIER_SCHEDULE=str(home / "schedule.json"))
    early = {"start": "08:00", "end": "09:30", "course": COURSE, "course_ar": "مادة مخترعة",
             "section": "1", "mode": "In-Person", "place": "Room 1"}
    late = {"start": "18:00", "end": "19:15", "course": "Another Course", "course_ar": "مادة ثانية",
            "section": "2", "mode": "Online", "place": ""}
    days = {day: [early, late] for day in ("sun", "mon", "tue", "wed", "thu", "fri", "sat")}
    (home / "schedule.json").write_text(json.dumps({"days": days}), encoding="utf-8")
    now = time.time()
    (data / "saved_items.json").write_text(json.dumps({"deadlines": {
        "assign-1": {"type": "assign", "name": "Invented Assignment", "course": COURSE,
                     "url": "https://moodle.example.invalid/1", "timestamp": now + 3 * 3600},
        "assign-2": {"type": "assign", "name": "Invented Report", "course": "Another Course",
                     "url": "https://moodle.example.invalid/2", "timestamp": now + 4 * 86400}}}), encoding="utf-8")
    (data / "gpa.json").write_text(json.dumps({"cgpa": 77.5, "passed_hours": 90, "courses": {
        COURSE: {"hours": 3, "grade": None, "retake": False, "old_grade": None, "syllabus": None, "marks": {},
                 "midterm": {"got": 22, "out_of": 30}},
        "Another Course": {"hours": 3, "grade": None, "retake": False, "old_grade": None,
                           "syllabus": [["Coursework", 50], ["Final", 50]], "marks": {"Coursework": 37}}}}), encoding="utf-8")
    (data / "lecture_links.json").write_text(json.dumps({"Another Course": {
        "url": "https://teams.microsoft.com/l/meetup-join/invented"}}), encoding="utf-8")
    yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
    (data / "attendance.json").write_text(json.dumps({"absences": {COURSE: [yesterday]}}), encoding="utf-8")
    (data / "web_feed.json").write_text(json.dumps([
        {"id": "1", "at": now - 7200, "kind": "moodle", "title": f"New file in {COURSE}: Lecture 9", "text": "", "url": "https://moodle.example.invalid/f"},
        {"id": "2", "at": now - 600, "kind": "message", "title": "A message from your instructor", "text": "The lab moves to Thursday.", "url": None}]),
        encoding="utf-8")
    return home


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    shots = Path(argv[argv.index("--shots") + 1]) if "--shots" in argv else None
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
            for width, lang, theme in ((390, "en", "light"), (390, "en", "dark"), (1440, "ar", "light"), (1440, "en", "dark")):
                where = f"{width}px {lang} {theme}"
                page = browser.new_page(viewport={"width": width, "height": 900})
                page.on("pageerror", lambda e, w=where: problems.append(f"{w}: {e}"))
                page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
                page.click("button[type=submit]")
                page.evaluate(f"localStorage.setItem('prefs', JSON.stringify({{lang: '{lang}', theme: '{theme}', motion: 'reduce'}}))")
                page.reload()
                page.wait_for_timeout(1200)
                for route in ROUTES:
                    page.evaluate(f"location.hash = '#{route}'")
                    page.wait_for_timeout(500)
                    if page.locator("#main .spinner").count() and not page.locator("#main h1").count():
                        problems.append(f"{where}: #{route} still loading")
                    if not page.locator("#main h1").count():
                        problems.append(f"{where}: #{route} shows no title")
                    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    if wide > 1:
                        problems.append(f"{where}: #{route} is {wide}px wider than the screen")
                    if shots:
                        shots.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(shots / f"{width}-{lang}-{theme}-{route.split('/')[0]}.png"), full_page=True)
                for route, button in (("today", ".head-actions .icon-btn.ink"), ("grades", ".btn.dashed")):
                    page.evaluate(f"location.hash = '#{route}'")
                    page.wait_for_timeout(400)
                    page.click(button)
                    page.wait_for_timeout(400)
                    if not page.locator("#sheet .sheet").count():
                        problems.append(f"{where}: #{route} did not open its sheet")
                    elif shots:
                        page.screenshot(path=str(shots / f"{width}-{lang}-{theme}-sheet-{route}.png"))
                    page.keyboard.press("Escape")
                page.reload()
                page.wait_for_timeout(1200)
                if not page.locator("#main h1").count():
                    problems.append(f"{where}: nothing shown after a reload")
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
