"""
The README's pictures. The phone ones: the web app on invented data (the same throw-away home as the browser check, with an
invented registration and degree plan added), each screen inside an iPhone frame with its status bar as a picture of
a phone shows it: 12:00, full signal, battery 100, the Dynamic Island. Nothing of yours is read.

    .venv\\Scripts\\python -m uninotifier.tools.readme_shots [FOLDER]

Three pictures of phones (ROWS) and one of a computer's window (DESKTOP, Today) go to FOLDER, docs/images by default.
Needs the browser the browser check uses (Playwright).
"""

import base64
import sys
import threading
from pathlib import Path
from urllib.parse import quote

from uninotifier.tools import web_smoke         # never uninotifier.paths up here: it would point at your own data

ROWS = (("preview-app-phone.png", ("today", "courses", "course/" + quote(web_smoke.COURSE), "me")),
        ("preview-app-register.png", ("register", "register:section", "register:schedule", "register:choices")),
        ("preview-app-more.png", ("updates", "plan", "grades", "attendance")))
DESKTOP, WINDOW = "preview-app-desktop.png", {"width": 1440, "height": 860}
WIDTH, STATUS, HEIGHT = 390, 54, 844          # an iPhone screen in CSS pixels; the status bar is drawn above the app
SCALE = 2
OUT = Path(__file__).resolve().parents[3] / "docs" / "images"

COURSES = {"1000011": ("Data Structures", "تراكيب البيانات"), "1000012": ("Operating Systems", "أنظمة التشغيل"),
           "1000013": ("Computer Networks", "شبكات الحاسوب"), "1000014": ("Database Systems", "أنظمة قواعد البيانات"),
           "1000015": ("Software Engineering", "هندسة البرمجيات"), "1000016": ("Artificial Intelligence", "الذكاء الاصطناعي"),
           "1000017": ("Mobile App Development", "تطوير تطبيقات الأجهزة الذكية"), "1000018": ("Information Security", "أمن المعلومات"),
           "1000001": ("Programming 1", "برمجة 1"), "1000002": ("Discrete Mathematics", "الرياضيات المتقطعة"),
           "1000003": ("Algorithms", "الخوارزميات"), "1000004": ("Computer Architecture", "معمارية الحاسوب"),
           "1000019": ("Graduation Project", "مشروع التخرج"), "1000020": ("Cloud Computing", "الحوسبة السحابية")}

SIGNAL = ('<svg width="19" height="12" viewBox="0 0 19 12"><rect x="0" y="8" width="3.2" height="4" rx="1"/>'
          '<rect x="5" y="5.5" width="3.2" height="6.5" rx="1"/><rect x="10" y="3" width="3.2" height="9" rx="1"/>'
          '<rect x="15" y="0" width="3.2" height="12" rx="1"/></svg>')
BATTERY = ('<svg width="30" height="13" viewBox="0 0 30 13"><rect x="0.5" y="0.5" width="25" height="12" rx="3.8" '
           'fill="currentColor"/><text x="13" y="9.6" font-size="8.5" font-weight="700" text-anchor="middle" '
           'fill="#f3f2ec" font-family="-apple-system, Segoe UI, sans-serif">100</text>'
           '<path d="M27.5 4.3v4.4c.9-.3 1.5-1.2 1.5-2.2s-.6-1.9-1.5-2.2z" fill="currentColor" opacity=".45"/></svg>')

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
body { margin: 0; background: #ecebe4; font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif; }
.row { display: flex; gap: 36px; padding: 40px 44px; width: max-content; }
.phone { width: {w}px; height: {h}px; padding: 12px; background: #1b1c1a; border-radius: 64px; position: relative;
  box-shadow: 0 0 0 2px #3a3b37, 0 24px 48px rgba(0,0,0,.18); }
.screen { width: {w}px; height: {h}px; border-radius: 52px; overflow: hidden; position: relative; background: #f3f2ec; }
.status { height: {s}px; display: flex; align-items: center; justify-content: space-between; padding: 0 30px 0 44px;
  font-weight: 600; font-size: 17px; color: #121311; box-sizing: border-box; padding-top: 4px; }
.status .right { display: flex; gap: 6px; align-items: center; fill: #121311; color: #121311; }
.island { position: absolute; top: 11px; left: 50%; width: 124px; height: 36px; margin-left: -62px; border-radius: 20px;
  background: #000; }
.screen img { display: block; width: {w}px; height: {app}px; }
</style></head><body><div class="row">{phones}</div></body></html>"""


def _phone(png: bytes) -> str:
    data = base64.b64encode(png).decode("ascii")
    return (f'<div class="phone"><div class="screen"><div class="status"><span>12:00</span>'
            f'<span class="right">{SIGNAL}{BATTERY}</span></div><div class="island"></div>'
            f'<img src="data:image/png;base64,{data}" alt=""></div></div>')


def page_html(shots: list[bytes]) -> str:
    css = {"{w}": str(WIDTH), "{h}": str(HEIGHT), "{s}": str(STATUS), "{app}": str(HEIGHT - STATUS)}
    html = PAGE
    for key, value in css.items():
        html = html.replace(key, value)
    return html.replace("{phones}", "".join(_phone(png) for png in shots))


def _scene() -> None:
    """Add to the throw-away home a registration in progress and a degree plan, all invented: four courses held for
    next term, sections open, full and clashing, one option that adds a course, the helper's last steps, and a plan
    with this term, next term and what is still to take. English names come from the timetable's course codes."""
    import json
    import time
    from uninotifier import autoregister, fileio, paths, registration_watch, regplanner, regsections, regsim
    from uninotifier.web import data, register
    sched = json.loads(paths.SCHEDULE_FILE.read_text(encoding="utf-8"))
    sched["course_codes"] = {**sched.get("course_codes", {}), **{code: en for code, (en, _ar) in COURSES.items()}}
    fileio.write_json_atomic(paths.SCHEDULE_FILE, sched)
    registration_watch.observe(True)

    def section(number, when, room, teacher, open_, seats):
        return regsections.parse_section(["", number, when, room, teacher, "نظري", "مفتوحة" if open_ else "مغلقة", seats])

    offered = {
        "1000011": [section("1", "[ 09:30_11:00 ] ح (و) ث (و)", "IT 101", "Dr. Lina Haddad", True, "6"),
                    section("2", "[ 12:30_14:00 ] ن (و) ر (و)", "IT 104", "Dr. Omar Saleh", True, "14")],
        "1000012": [section("1", "[ 11:00_12:30 ] ن (و) ر (ن)", "IT 202", "Dr. Rana Khoury", True, "3"),
                    section("2", "[ 08:00_09:30 ] ح (و) ث (و)", "IT 203", "Dr. Omar Saleh", False, "0")],
        "1000013": [section("1", "[ 11:00_12:30 ] ح (و) ث (و)", "IT 310", "Dr. Sami Nasser", True, "9")],
        "1000014": [section("1", "[ 09:30_11:00 ] ن (م) ر (ن)", "IT 115", "Dr. Huda Amin", True, "11"),
                    section("2", "[ 14:00_15:30 ] ح (و) ث (و)", "IT 116", "Dr. Huda Amin", True, "20")],
        "1000015": [section("1", "[ 11:00_12:30 ] ح (و) ث (و)", "IT 120", "Dr. Karim Odeh", True, "5"),
                    section("2", "[ 12:30_14:00 ] ح (و) ث (و)", "IT 121", "Dr. Karim Odeh", True, "17"),
                    section("3", "[ 09:30_11:00 ] ن (و) ر (و)", "IT 122", "Dr. Maya Fares", False, "0")],
        "1000016": [section("1", "[ 14:00_15:30 ] ن (و) ر (و)", "IT 130", "Dr. Rana Khoury", False, "0"),
                    section("2", "[ 15:30_17:00 ] ح (ن) ث (ن)", "", "Dr. Sami Nasser", False, "0")],
        "1000017": [section("1", "[ 12:30_14:00 ] ن (و) ر (و)", "IT 140", "Dr. Maya Fares", True, "8")],
    }
    held = {"1000011": "1", "1000012": "1", "1000013": "1", "1000014": "1"}
    pick = lambda code, number, kind: regplanner.Pick(code, COURSES[code][1], 3.0,
                                                      tuple(x for x in offered[code] if x.number == number), kind)
    holding = [pick(code, number, "held") for code, number in held.items()]
    added = holding + [pick("1000015", "2", "want")]
    days, first, last, gap, _v, _s = regplanner._measure(added, regplanner.Goal())
    option = register._option(holding, regplanner.Schedule(tuple(added), 15.0, (), (), days, first, last, gap))
    rows = [register._row_to_dict(regsections.Registered(code, COURSES[code][1], 3.0, number, "نظري", code != "1000014",
                                                         pick(code, number, "held").sections[0].slots, "IT"))
            for code, number in held.items()]
    offers = [regplanner.Offer(code, COURSES[code][1], 3.0, True, "", {"نظري": tuple(sections)})
              for code, sections in offered.items()]
    offers.append(regplanner.Offer("1000018", COURSES["1000018"][1], 3.0, False, "لم تنجح في المتطلب السابق", {}))
    fileio.write_json_atomic(register.LOOK_FILE, {
        "at": time.time() - 240, "state": "would", "text": "", "options": [option], "pins": [], "help": [], "missing": [],
        "deep": True, "catalog": regsim.catalog_to_dict(offers), "courses": [], "rows": rows,
        "held": [{"code": code, "section": number, "activity": "نظري"} for code, number in held.items()], "limits": [12, 18]})
    now = time.time()
    fileio.write_json_atomic(autoregister.HISTORY_FILE, [
        {"at": now - 3 * 86400, "kind": "started", "note": ""},
        {"at": now - 2 * 86400, "kind": "closed", "note": ""},
        {"at": now - 26 * 3600, "kind": "registered", "note": "Data Structures (1), Operating Systems (1), Computer Networks (1), Database Systems (1)"},
        {"at": now - 1800, "kind": "asks", "note": "+ Software Engineering (2)"}])

    planned = lambda code, status: {"code": code, "name": COURSES[code][1], "hours": 3, "status": status, "prereqs": []}
    plan = {"categories": [
        {"name": "متطلبات تخصص (اجبارية)", "required": 30, "passed": 6, "remaining": 24, "courses": [
            planned("1000001", "passed"), planned("1000002", "passed"), planned("1000003", "in_progress"),
            planned("1000004", "in_progress"), planned("1000011", "open"), planned("1000012", "open"),
            planned("1000013", "open"), planned("1000014", "open"), planned("1000019", "open"), planned("1000018", "failed")]},
        {"name": "متطلبات تخصص (اختيارية)", "required": 6, "passed": 0, "remaining": 6, "courses": [
            planned("1000016", "open"), planned("1000017", "open"), planned("1000020", "open"), planned("1000015", "open")]}]}
    fileio.write_json_atomic(paths.DATA / "web_feed.json", [
        {"id": "1", "at": now - 300, "kind": "grade", "title": "Grade released: Algorithms",
         "text": "Midterm 27/30. Your best possible mark is now 97.", "url": None},
        {"id": "2", "at": now - 1500, "kind": "message", "title": "A message from Dr. Lina Haddad",
         "text": "Thursday's lab moves to Sunday, same time and room.", "url": None},
        {"id": "3", "at": now - 5400, "kind": "moodle", "title": "New file in Algorithms: Lecture 9 - Graphs.pdf",
         "text": "Saved to Algorithms/01_Lectures.", "url": "https://moodle.example.invalid/f"},
        {"id": "4", "at": now - 9000, "kind": "moodle", "title": "New assignment in Computer Architecture: Cache simulator",
         "text": "Due in 4 days.", "url": "https://moodle.example.invalid/a"},
        {"id": "5", "at": now - 26 * 3600, "kind": "notification", "title": "Registration for next term is open",
         "text": "Register for me is watching the seats of your choices.", "url": None}])
    data.TRANSCRIPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fileio.write_json_atomic(data.TRANSCRIPT_FILE, {"at": now, "result": {"data": {"plan": plan, "semesters": []}}})


GOAL = """fetch('/api/register', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({action: 'save', goal: {pick_for_me: false, ask_first: true, hours: [12, 15],
    wants: [{code: '1000015', name: 'هندسة البرمجيات', must: true}, {code: '1000017', name: 'تطوير تطبيقات الأجهزة الذكية', must: false}],
    prefs: {earliest: '09:30', latest: '15:30', max_days: 4, avoid_days: [], prefer_days: [], never_days: ['Thu'],
            free: [{day: 'Mon', from: '14:00', to: '17:00'}], max_gap: 90, firm: ['earliest']}}})}).then(r => r.ok)"""


def _show(page, step: str) -> None:
    """Open one screen as a person would, and leave it where the picture is taken."""
    route, _, part = step.partition(":")
    page.evaluate(f"location.hash = '#{route}'")
    page.wait_for_timeout(900)
    if route == "register":
        tab = {"": 0, "section": 0, "schedule": 1, "choices": 2}[part]
        page.locator(".reg-tabs [role=radio]").nth(tab).click()
        page.wait_for_timeout(1800 if part == "choices" else 500)   # Choices counts the weeks that fit a moment later
        page.evaluate("window.scrollTo(0, 0)")
        if part == "section":
            head = page.locator(".rb-course-head", has_text="Software Engineering").first
            head.click()
            page.wait_for_timeout(500)
            head.evaluate("(e) => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 120)")
        page.wait_for_timeout(400)
    page.evaluate("document.activeElement && document.activeElement.blur()")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[0]) if argv else OUT
    web_smoke._home()
    _scene()
    from uninotifier.web import auth, server
    from playwright.sync_api import sync_playwright

    httpd = server.make_server(0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT - STATUS}, device_scale_factor=SCALE)
            page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
            page.click("button[type=submit]")
            for _ in range(100):
                if page.evaluate("() => typeof booted !== 'undefined' && booted"):
                    break
                page.wait_for_timeout(100)
            page.evaluate(web_smoke.SET_PREFS, {"lang": "en", "theme": "light", "motion": "reduce"})
            page.evaluate(GOAL)                                         # choices saved, as after Register's questions
            page.reload()
            page.wait_for_timeout(1500)
            frame = browser.new_page(viewport={"width": 1900, "height": HEIGHT + 120}, device_scale_factor=SCALE)
            out.mkdir(parents=True, exist_ok=True)
            for name, steps in ROWS:
                shots = []
                for step in steps:
                    _show(page, step)
                    shots.append(page.screenshot())
                frame.set_content(page_html(shots))
                frame.wait_for_timeout(300)
                frame.locator(".row").screenshot(path=str(out / name))
                print(f"saved {out / name}")
            page.set_viewport_size(WINDOW)                              # the same pages, as a computer shows them
            _show(page, "today")
            page.screenshot(path=str(out / DESKTOP))
            print(f"saved {out / DESKTOP}")
            browser.close()
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
