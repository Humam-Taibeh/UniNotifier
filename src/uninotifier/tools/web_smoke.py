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
import re
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

SET_PREFS = """(prefs) => new Promise((done) => {      // as Settings keeps them: in the app's IndexedDB, never localStorage
  const request = indexedDB.open("uninotifier", 1);
  request.onupgradeneeded = () => request.result.createObjectStore("kv");
  request.onsuccess = () => {
    const tx = request.result.transaction("kv", "readwrite");
    tx.objectStore("kv").put(prefs, "prefs");
    tx.oncomplete = () => { request.result.close(); done(); };
  };
})"""
COURSE = "Invented Course"
ROUTES = ("today", "week", "courses", "course/" + quote(COURSE), "updates", "me", "grades", "need", "plan",
          "reminders", "attendance", "record", "guest", "settings", "register", "inbox", "tasks", "degree")


def _guest_portal() -> None:
    """A made-up portal for the guest look-up: it asks for a code, then answers with an invented record."""
    from uninotifier import portal

    def course(code, name, mark):
        return {"code": code, "name": name, "hours": 3, "mark": mark, "passed": None if mark is None else mark >= 50,
                "repeated": False}
    semesters = [
        {"term": "First semester 2026/2027", "average": None, "cumulative": None,
         "courses": [course("0900101", "مادة مخترعة", None), course("0900102", "مادة ثانية", None)]},
        {"term": "Second semester 2025/2026", "average": 61.0, "cumulative": 64.2,
         "courses": [course("0900103", "مادة ثالثة", 41), course("0900104", "مادة رابعة", 81)]},
    ]

    def fetch_many(sections, ask_code, creds=None, keep_debug=True, extra=None):
        if ask_code(1, False) is None:
            raise portal.PortalError("No verification code arrived in time.")
        time.sleep(0.3)
        def planned(code, name, status, prereqs=()):
            return {"code": code, "name": name, "hours": 3, "status": status, "prereqs": list(prereqs)}
        plan = {"categories": [
            {"name": "متطلبات جامعية (اجبارية)", "required": 9, "passed": 3, "remaining": 6,
             "courses": [planned("0900104", "مادة رابعة", "passed"), planned("0900101", "مادة مخترعة", "in_progress"),
                         planned("0900106", "مادة سادسة", "open")]},
            {"name": "متطلبات تخصص (اجبارية)", "required": 12, "passed": 0, "remaining": 12,
             "courses": [planned("0900103", "مادة ثالثة", "failed"), planned("0900102", "مادة ثانية", "in_progress"),
                         planned("0900107", "مادة سابعة", "open", ["0900103"]), planned("0900108", "مادة ثامنة", "in_progress")]}]}
        ahead = [{"term": "Second semester 2099/2100", "average": None, "cumulative": None,
                  "courses": [course("0900108", "مادة ثامنة", None)]}]
        timetable = [{"code": "0900101", "name": "مادة مخترعة", "section": "1", "time": "[ 08:00_09:30 ] ح (و) ث (و)"},
                     {"code": "0900102", "name": "مادة ثانية", "section": "3", "time": "[ 11:00_12:30 ] ح (و) ث (ك)"},
                     {"code": "0900105", "name": "مادة خامسة", "section": "1", "time": "[ 14:00_15:30 ] ن (ك)"}]
        return {"transcript": portal.Result("transcript", True, None, [], {"passed_hours": 51.0, "cgpa": 64.2},
                                            [], {"semesters": semesters, "ahead": ahead, "status": "منتظم", "plan": plan}),
                "grades": portal.Result("grades", True, data={"results": [{"code": "0900101", "mark": 73.0}]}),
                "home": portal.Result("home", True, data={"timetable": timetable}),
                "extra": portal.Result("extra", True, data={
                    "state": "ready", "courses": [],
                    "held": [{"name": "مادة مخترعة", "hours": 3.0, "section": "1", "confirmed": True}],
                    "options": [{"summary": "6 hours, on campus Sun, Tue, 9:30-12:30", "hours": 6.0, "adds": ["مادة سابعة (section 1)"],
                                 "drops": [], "gives_up": [], "courses": [],
                                 "grid": ["| Time | Sun | Tue |", "|---|---|---|", "| 9:30-11:00 | X | X |"]}]})}
    portal.fetch_many = fetch_many


def _walk_code(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Your sign-in waits for its code: the sheet opens by itself, the code typed there reaches the sign-in (no phone
    is paired in the throw-away home, so nothing is sent anywhere)."""
    from uninotifier.bot import portal_flow
    got = []
    asker = threading.Thread(target=lambda: got.append(portal_flow.ask_portal_code(1, False)), daemon=True)
    try:
        asker.start()
        page.evaluate("location.hash = '#today'")
        page.reload()
        try:
            page.wait_for_selector("#sheet .code-field", timeout=6000)
        except Exception:
            problems.append(f"{where}: the code sheet did not open while the portal waited")
            portal_flow.submit_code("000000")
            return
        if shots:
            page.screenshot(path=str(shots / f"{name}-sheet-code.png"))
        page.fill("#sheet .code-field", "123 456")
        page.click("#sheet .btn.primary")
        asker.join(6)
        if got != ["123456"]:
            problems.append(f"{where}: the code typed in the app did not reach the sign-in ({got})")
        page.wait_for_timeout(400)
        if page.locator("#sheet .code-field").count():
            problems.append(f"{where}: the code sheet stayed open after the code was sent")
    finally:
        portal_flow.submit_code("000000")                 # a wait still open ends here (nothing waits once answered)


def _walk_signin(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """A Microsoft sign-in waits: the sheet opens by itself, "Text me a code instead" reaches the monitor, the sheet
    comes back for the code, and the code typed there reaches the monitor too (the monitor's files, made up here)."""
    from uninotifier import mfa
    keep = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE)
    folder = Path(tempfile.mkdtemp(prefix="uninotifier-smoke-mfa-"))
    mfa.MFA_REQUEST, mfa.MFA_RESPONSE = folder / "req.json", folder / "resp.json"

    def answered(want: dict) -> bool:
        for _ in range(30):
            try:
                if json.loads(mfa.MFA_RESPONSE.read_text(encoding="utf-8")) == want:
                    return True
            except (OSError, ValueError):
                pass
            page.wait_for_timeout(200)
        return False

    try:
        now = time.time()
        mfa._write_json(mfa.MFA_REQUEST, {"id": "smoke", "created": now, "expects": "choice", "number": True,
                                          "since": now, "until": now + 300})
        page.evaluate("location.hash = '#signin'")
        page.reload()
        try:
            page.wait_for_selector("#sheet .sheet .btn:not(.primary)", timeout=6000)
        except Exception:
            problems.append(f"{where}: the Microsoft sign-in sheet did not open while a sign-in waited")
            return
        if shots:
            page.screenshot(path=str(shots / f"{name}-sheet-signin.png"))
        page.click("#sheet .sheet .btn:not(.primary)")
        if not answered({"id": "smoke", "choice": "sms"}):
            problems.append(f"{where}: 'Text me a code instead' did not reach the sign-in")
        mfa._write_json(mfa.MFA_REQUEST, {"id": "smoke", "created": time.time(), "expects": "code",
                                          "since": now, "until": now + 300})
        try:
            page.wait_for_selector("#sheet .code-field", timeout=9000)
        except Exception:
            problems.append(f"{where}: the sign-in sheet did not come back for the code")
            return
        if shots:
            page.screenshot(path=str(shots / f"{name}-sheet-signin-code.png"))
        page.fill("#sheet .code-field", "246 802")
        page.click("#sheet .btn.primary")
        if not answered({"id": "smoke", "code": "246802"}):
            problems.append(f"{where}: the Microsoft code typed in the app did not reach the sign-in")
    finally:
        mfa.MFA_REQUEST.unlink(missing_ok=True)
        page.wait_for_timeout(3500)                        # the sheet sees the sign-in is over and goes
        if page.locator("#sheet .sheet").count():
            problems.append(f"{where}: the sign-in sheet stayed open after the sign-in ended")
            page.keyboard.press("Escape")
        mfa.MFA_REQUEST, mfa.MFA_RESPONSE = keep


def _walk_saved_file(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Updates: a lecture file the check saved opens from its card, and Mark as done goes to Moodle (made up here: the
    file is invented, Moodle's answer too)."""
    from uninotifier import archive, feed, moodle
    from uninotifier.bot import app as bot_app
    keep = (archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, moodle.http_set_completion, bot_app.set_item_done)
    root = Path(tempfile.mkdtemp(prefix="uninotifier-smoke-archive-"))
    (root / COURSE).mkdir()
    (root / COURSE / "Week 1 slides.pdf").write_bytes(b"%PDF-1.4 invented")
    archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = root, root.resolve()
    told = []
    moodle.http_set_completion = lambda cmid, done: told.append((cmid, done)) or True
    bot_app.set_item_done = lambda cmid, done: feed.set_done(cmid, done)       # never the real saved_items.json
    try:
        feed.record("moodle", "*New File: Week 1 slides*\n\nInvented Course", "https://moodle.example.invalid/9",
                    {"file": f"{COURSE}/Week 1 slides.pdf", "cmid": "9", "done": False})
        page.evaluate("location.hash = '#updates'")
        page.reload()
        try:
            page.wait_for_selector(".feed-actions .feed-file", timeout=6000)
        except Exception:
            problems.append(f"{where}: a saved lecture file shows no Open file button in Updates")
            return
        _walk_read_more(page, where, problems, shots, name)
        _walk_unread(page, where, problems, shots, name)
        if shots:
            page.screenshot(path=str(shots / f"{name}-updates-file.png"))
        try:
            with page.expect_download(timeout=6000) as download:
                page.locator(".feed-actions .feed-file").first.click()
            if download.value.suggested_filename != "Week 1 slides.pdf":
                problems.append(f"{where}: the lecture file opened under another name ({download.value.suggested_filename})")
        except Exception:
            problems.append(f"{where}: Open file did not hand the lecture file over")
        page.locator(".feed-actions .feed-done").first.click()
        page.wait_for_timeout(800)
        if told != [("9", True)] or not page.locator(".feed-actions .feed-done.on").count():
            problems.append(f"{where}: Mark as done did not reach Moodle or the card did not say so ({told})")
    finally:
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, moodle.http_set_completion, bot_app.set_item_done = keep


def _walk_unread(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Updates: opening it marks nothing read; a tap on an update reads it; a problem of the bot is red, offers its
    picture and no reminder; Mark all read reads the rest and goes away."""
    from uninotifier import feed
    feed.add("alert", "The check failed", "Moodle did not answer.", picture=_big_png(), extra={"danger": True})
    page.reload()
    try:
        page.wait_for_selector(".feed.danger.unread", timeout=6000)
    except Exception:
        problems.append(f"{where}: a new alert is not shown unread (seen {page.evaluate('app.seenAt')}, "
                        f"read {page.evaluate('[...app.readIds].length')}, items "
                        f"{page.evaluate('app.inbox && app.inbox.items.slice(0, 2).map(e => [e.kind, e.at, e.id])')})")
        return
    alert = page.locator(".feed.danger.unread").first                # earlier rounds left theirs, read
    if not alert.locator(".feed-picture").count() or alert.locator(".feed-remind").count() or not alert.locator(".tile.danger").count():
        problems.append(f"{where}: a problem of the bot is not red with its picture and without a reminder")
    before = page.locator(".feed.unread").count()
    if not before or "unread" not in (alert.get_attribute("class") or ""):
        problems.append(f"{where}: opening Updates marked the new update read")
    alert.locator(".feed-top strong").click()
    page.wait_for_timeout(250)
    if page.locator(".feed.unread").count() != before - 1:
        problems.append(f"{where}: a tap on an update did not read it")
    page.locator(".feed.danger .feed-picture").first.click()
    page.wait_for_timeout(900)
    size = page.evaluate("(() => { const i = document.querySelector('#sheet img'); const s = document.querySelector('#sheet .sheet');"
                         " return i && s ? [i.naturalWidth, s.scrollWidth - s.clientWidth] : null; })()")
    if not size or not size[0] or size[1] > 1:
        problems.append(f"{where}: the update's picture did not open in its sheet ({size})")
    elif shots:
        page.screenshot(path=str(shots / f"{name}-updates-picture.png"))
    for _ in range(8):                                  # the keyboard stays in the sheet, never on the page behind
        page.keyboard.press("Tab")
        if page.evaluate("() => !!document.activeElement.closest('.shell')"):
            problems.append(f"{where}: Tab left the open sheet for the page behind it")
            break
    page.keyboard.press("Escape")
    if page.evaluate("() => document.querySelector('.shell').inert"):
        problems.append(f"{where}: the page stayed out of reach after its sheet closed")
    page.wait_for_timeout(200)
    feed.add("notification", "A second notice", "Unread until you read it.")
    page.reload()
    try:
        page.wait_for_selector(".feed.unread", timeout=6000)
    except Exception:
        second = page.locator(".feed", has_text="A second notice")
        problems.append(f"{where}: a new update is not shown unread ({second.count()} card, class "
                        f"{second.first.get_attribute('class') if second.count() else None}, seen "
                        f"{page.evaluate('app.seenAt')}, newest {page.evaluate('app.inbox && app.inbox.items[0].at')})")
        return
    page.locator(".page-head .mini-btn").click()                     # Mark all read
    page.wait_for_timeout(250)
    if page.locator(".feed.unread").count() or page.locator(".page-head .mini-btn").count():
        problems.append(f"{where}: Mark all read left an update unread or kept its button")
    _walk_text_link(page, where, problems, shots, name)


def _walk_text_link(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """A long address in an update's text shows as its site, once, and opens when pressed, on an unread one too; an
    alert's technical call log and a divider line are not shown."""
    from uninotifier import feed
    long = "https://videos.example.invalid/:v:/s/BigData/EXhHXSmcc9xGiDoNunYWupQB?e=a1b2c3&source=copy"
    feed.add("moodle", "A new video", f"Watch: videos.example.invalid ({long}).\n━━━━━━━━━━\nSee it today.")
    feed.add("alert", "A failed read", "Reading failed.\nTimeout: Page.fill exceeded.\nCall log:\n  - waiting for locator\n"
             "    2 × locator resolved\nTry again from Today.\nSee https://cut.example.invalid/a…")
    page.reload()
    try:
        page.wait_for_selector(".feed .feed-text a", timeout=6000)
    except Exception:
        problems.append(f"{where}: an address in an update is not a link")
        return
    card = page.locator(".feed", has_text="A new video").first
    words = card.locator(".feed-text").inner_text()
    if words != "Watch: videos.example.invalid/….\nSee it today." or card.locator(".feed-text a").get_attribute("href") != long:
        problems.append(f"{where}: a long address is not shortened to its site ({words!r})")
    failed = page.locator(".feed", has_text="A failed read").first.locator(".feed-text").inner_text()
    if "Call log" in failed or "locator" in failed or "Timeout" not in failed or "Try again from Today." not in failed:
        problems.append(f"{where}: an alert shows the technical call log ({failed!r})")
    if page.locator(".feed", has_text="A failed read").first.locator(".feed-text a").count():
        problems.append(f"{where}: a cut address is offered as a link")
    if shots:
        page.screenshot(path=str(shots / f"{name}-updates-link.png"))
    try:
        with page.context.expect_page(timeout=4000) as opened:
            card.locator(".feed-text a").click()
        opened.value.close()
    except Exception:
        problems.append(f"{where}: the address in an unread update did not open")
    page.wait_for_timeout(250)
    if "unread" in (page.locator(".feed", has_text="A new video").first.get_attribute("class") or ""):
        problems.append(f"{where}: opening an update's address did not read it")


def _walk_read_more(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Updates: a long text is cut at four lines with Read more; opened it shows everything and Show less folds it back;
    a short text has no such button."""
    page.wait_for_timeout(400)
    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:                                  # a long file name or link in an update used to widen the whole page
        problems.append(f"{where}: updates with an unbroken long word are {wide}px wider than the screen")
    cards = page.locator(".feed", has_text="A long notice")
    button = cards.locator(".feed-more")
    if not button.is_visible():
        problems.append(f"{where}: a long update has no Read more button")
        return
    cut = cards.locator(".feed-text").evaluate("e => e.clientHeight")
    button.click()
    page.wait_for_timeout(200)
    full = cards.locator(".feed-text").evaluate("e => e.clientHeight")
    if full <= cut or "Line 10" not in cards.locator(".feed-text").inner_text():
        problems.append(f"{where}: Read more did not show the whole update ({cut}px then {full}px)")
    if shots:
        page.screenshot(path=str(shots / f"{name}-updates-open.png"))
    cards.locator(".feed-more").click()
    page.wait_for_timeout(200)
    if cards.locator(".feed-text").evaluate("e => e.clientHeight") != cut:
        problems.append(f"{where}: Show less did not fold the update back")
    if not page.locator(".feed .week-table td").count():
        problems.append(f"{where}: a timetable inside an update is not drawn as a table")
    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:
        problems.append(f"{where}: an update with a timetable is {wide}px wider than the screen")
    # its two days fit the card itself, not only the page (the table used to scroll inside it, the last name cut)
    cut_week = page.evaluate("[...document.querySelectorAll('.feed .week-wrap')].map(e => e.scrollWidth - e.clientWidth)")
    if any(over > 1 for over in cut_week):
        problems.append(f"{where}: a two-day timetable in an update is wider than its card ({cut_week} px)")
    if shots:
        page.screenshot(path=str(shots / f"{name}-updates-table.png"), full_page=True)
    short = page.locator(".feed", has_text="The lab moves to Thursday")
    if short.locator(".feed-more").is_visible():
        problems.append(f"{where}: a short update has a Read more button")


def _walk_version(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Settings → New version: the app looks by itself and finds an (invented) version with its news, Update now starts the update (made up
    here: nothing is fetched or installed) and the app says it waits for the bot."""
    from uninotifier import updates
    from uninotifier.bot import update_flow
    keep = (updates.look, updates.offer, updates.offered, update_flow.start)
    offered, started = [], []
    updates.look = lambda root=None: {"sha": "c" * 40, "behind": 3, "subjects": ["feat: an invented change"],
                                      "news": [{"id": "x", "title": "2030-01-01 — An invented version",
                                                "text": "- **Something new** to try."}]}
    updates.offer = lambda sha: offered.append(sha)
    updates.offered = lambda: offered[-1] if offered else None
    update_flow.start = lambda: started.append(None) or True
    try:
        page.evaluate("location.hash = '#settings'")
        page.reload()
        try:
            page.wait_for_selector(".version-news", timeout=6000)
        except Exception as e:
            problems.append(f"{where}: Settings → New version did not show the version found "
                            f"({type(e).__name__}: {str(e).splitlines()[0][:160]})")
            if shots:
                page.screenshot(path=str(shots / f"{name}-settings-version-failed.png"))
            return
        if shots:
            page.locator(".version-news").scroll_into_view_if_needed()
            page.screenshot(path=str(shots / f"{name}-settings-version.png"))
        install = page.locator(".version-install .btn.primary")
        install.evaluate("el => el.scrollIntoView({block: 'center'})")
        install.click(timeout=6000)
        page.wait_for_timeout(600)
        if started != [None] or not page.locator(".row .spinner.small").count():
            problems.append(f"{where}: Update now did not start the update or say it waits ({started})")
    finally:
        updates.look, updates.offer, updates.offered, update_flow.start = keep
        page.reload()                                    # its wait for the bot ends here: nothing restarts in this test


def _walk_glass_bar(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """The phone's tab bar: the glass lens sits under the screen you are on; pressing lifts it, dragging carries it to
    another tab and letting go opens that tab; a tap moves it too."""
    def lens_over(tab: str) -> bool:
        return page.evaluate("""(tab) => {
            const lens = document.querySelector('.nav-lens'), a = document.querySelector(`.nav a.phone-only[href='#${tab}']`);
            if (!lens || !a || !lens.classList.contains('shown')) return false;
            const l = lens.getBoundingClientRect(), r = a.getBoundingClientRect();
            return Math.abs((l.left + l.width / 2) - (r.left + r.width / 2)) < 4;
        }""", tab)

    page.evaluate("location.hash = '#today'")
    page.reload()
    page.wait_for_timeout(1200)
    if not lens_over("today"):
        problems.append(f"{where}: the glass lens is not under Today")
        return
    start = page.locator(".nav a.phone-only[href='#today']").bounding_box()
    end = page.locator(".nav a.phone-only[href='#updates']").bounding_box()
    y = start["y"] + start["height"] / 2
    page.mouse.move(start["x"] + start["width"] / 2, y)
    page.mouse.down()
    steps = 12
    for i in range(1, steps + 1):
        page.mouse.move(start["x"] + start["width"] / 2 + (end["x"] - start["x"]) * i / steps, y)
        page.wait_for_timeout(16)
    if not page.locator(".nav.pressing .nav-lens").count():
        problems.append(f"{where}: pressing the tab bar does not lift the lens")
    elif shots:
        page.screenshot(path=str(shots / f"{name}-glass-drag.png"),
                        clip={"x": 0, "y": end["y"] - 30, "width": page.viewport_size["width"], "height": end["height"] + 60})
    page.mouse.up()
    page.wait_for_timeout(900)
    if not page.evaluate("location.hash") == "#updates" or not lens_over("updates"):
        problems.append(f"{where}: dragging the lens to Updates did not open it ({page.evaluate('location.hash')})")
    page.locator(".nav a.phone-only[href='#courses']").click()
    page.wait_for_timeout(900)
    if page.evaluate("location.hash") != "#courses" or not lens_over("courses"):
        problems.append(f"{where}: a tap on Courses did not move the lens there")


def _walk_instant(page, where: str, problems: list, wide: bool) -> None:
    """The app opens at once from the screens it saw last, even while the PC does not answer (and app.js gives each
    request a time limit, so none can hold it); on a wide screen the two columns' first cards stand level."""
    page.evaluate("location.hash = '#settings'")
    page.reload()
    page.wait_for_timeout(1200)
    page.route("**/api/**", lambda route: route.abort("timedout"))     # the PC does not answer
    try:
        page.reload()
        try:
            page.wait_for_selector("#main h1", timeout=2500)
        except Exception:
            problems.append(f"{where}: with the PC not answering, the app did not open from its last screens")
    finally:
        page.unroute("**/api/**")
    page.reload()
    page.wait_for_timeout(1200)
    if wide:
        for route in ("settings", "grades", "reminders", "attendance"):
            page.evaluate(f"location.hash = '#{route}'")
            page.wait_for_timeout(500)
            tops = page.evaluate("""() => [...document.querySelectorAll('.flow-pair')].map((pair) => [...pair.children]
                .map((col) => { const first = col.firstElementChild; if (!first) return null;
                    const titled = first.firstElementChild && first.firstElementChild.matches('.section-head, .group-title');
                    const card = titled && first.children[1] ? first.children[1] : first;
                    return Math.round(card.getBoundingClientRect().top); }))""")
            for left, right in tops:
                if left is not None and right is not None and abs(left - right) > 2:
                    problems.append(f"{where}: #{route}: the two columns' first cards are not level ({left} vs {right})")


# what a narrow or right-to-left screen gets wrong without being wider than the screen
UNTIDY = """() => {
  const rtl = document.documentElement.dir === 'rtl', phone = innerWidth < 960, out = [];
  const seen = (sel) => [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length);
  if (phone) {
    for (const s of seen('#main .seg')) {
      if (new Set([...s.children].map((c) => c.offsetTop)).size > 1) out.push('a switch breaks into two rows: ' + s.textContent);
      for (const c of s.children) {
        const words = document.createRange();
        words.selectNodeContents(c);
        if (words.getBoundingClientRect().height > parseFloat(getComputedStyle(c).fontSize) * 2.2) out.push('a switch word breaks in two: ' + c.textContent);
      }
    }
    for (const b of seen('#main .reminder-row .body')) {
      const w = b.getBoundingClientRect().width;
      if (w < 150) out.push('a reminder title is squeezed into ' + Math.round(w) + 'px');
    }
  }
  for (const v of seen('#main .line.kv > .num')) {
    if (v.getBoundingClientRect().height > parseFloat(getComputedStyle(v).fontSize) * 2.4) out.push('a mark breaks in two: ' + v.textContent);
  }
  if (rtl) {
    for (const li of seen('#main ul.reg-rules > li, #main ul.reg-warn > li')) {
      if (getComputedStyle(li).direction !== 'rtl') out.push('a bullet hangs off the far side: ' + li.textContent.slice(0, 40));
    }
    for (const f of seen('#main .four')) {
      if (getComputedStyle(f).display !== 'block') continue;
      const range = document.createRange();
      range.selectNodeContents(f);
      if (f.getBoundingClientRect().right - range.getBoundingClientRect().right > 2) out.push('a 4-point average sits on the far side: ' + f.textContent);
    }
  }
  return out;
}"""


def _untidy(page, where: str, screen: str, problems: list) -> None:
    problems.extend(f"{where}: {screen}: {p}" for p in page.evaluate(UNTIDY))


MOTION_PROBE = """() => {
  if (window.__motion) { window.__motion.length = 0; return true; }
  const log = window.__motion = [];
  new MutationObserver(() => log.push(['redraw'])).observe(document.getElementById('main'), { childList: true });
  document.addEventListener('animationstart', (e) => log.push(['anim', e.animationName, String(e.target.className || '')]), true);
  try {
    new PerformanceObserver((l) => l.getEntries().forEach((x) => { if (x.value > 0.001 && !x.hadRecentInput) log.push(['shift', x.value]); }))
      .observe({ type: 'layout-shift' });
  } catch (e) { /* a browser without it: the other checks still run */ }
  return true;
}"""


# one change of screen, watched frame by frame: how long after the tap was the new screen there, how faint did it ever
# get, when was it still again, and where was its title drawn (on a phone: in one place, nothing slides or rises)
SCREEN_CHANGE = """async (to) => {
  const main = document.getElementById('main'), head = () => main.querySelector('h1');
  const moving = () => [main, ...main.querySelectorAll(':scope > .page > *')];
  const was = head() && head().textContent, places = new Set();
  let shown = null, settled = null, faint = 1, faded = false;
  const t0 = performance.now();
  location.hash = to;
  while (performance.now() - t0 < 700) {
    await new Promise((r) => requestAnimationFrame(r));
    const h = head(), now = Math.round(performance.now() - t0);
    const busy = moving().some((e) => e.getAnimations().length > 0);
    faded = faded || busy;
    faint = Math.min(faint, ...moving().map((e) => Number(getComputedStyle(e).opacity)));
    if (!h || h.textContent === was) continue;
    if (shown === null) shown = now;
    if (!busy && settled === null) settled = now;
    const r = h.getBoundingClientRect();
    places.add(Math.round(r.left) + ',' + Math.round(r.top));
  }
  return { shown, settled, faint, faded, places: [...places] };
}"""


def _screen_change(page, target: str, where: str, problems: list, phone: bool) -> None:
    seen = page.evaluate(SCREEN_CHANGE, f"#{target}")
    if seen["shown"] is None or seen["shown"] > 80:
        problems.append(f"{where}: going to #{target} did not show the new screen at once ({seen['shown']} ms)")
    if seen["faint"] < .3:
        problems.append(f"{where}: going to #{target} blinked to an empty screen (opacity {seen['faint']:.2f})")
    if not seen["faded"]:
        problems.append(f"{where}: going to #{target} did not fade")
    if seen["settled"] is None or seen["settled"] > 450:
        problems.append(f"{where}: going to #{target} took too long to settle ({seen['settled']} ms)")
    if phone and len(seen["places"]) != 1:
        problems.append(f"{where}: going to #{target} moved the new screen ({seen['places']})")


KNOB_SLIDE = """async () => {
  const sw = () => document.querySelector('#main .switch[aria-label="' + t('autoMarkDone') + '"]');
  if (!sw()) return null;
  const x = () => new DOMMatrix(getComputedStyle(sw().firstElementChild).transform).m41;
  const was = sw().getAttribute('aria-checked'), out = [[-1, x(), false]], t0 = performance.now();
  sw().click();
  while (performance.now() - t0 < 600) {
    out.push([performance.now() - t0, x(), sw().getAttribute('aria-checked') !== was]);
    await new Promise((r) => requestAnimationFrame(r));
  }
  return out;
}"""


def _knob(page, where: str, problems: list) -> None:
    """A switch moves the moment it is tapped (not when the PC answers), slides all the way, and never stalls halfway
    when the screen is drawn again under it (the answer and the toast draw it two more times)."""
    samples = page.evaluate(KNOB_SLIDE)
    if samples is None:
        problems.append(f"{where}: Settings has no Mark as done switch to try")
        return
    if not samples[1][2]:
        problems.append(f"{where}: a switch waited for the PC before it moved")
    start, end = samples[0][1], samples[-1][1]
    if abs(end - start) < 19:
        problems.append(f"{where}: a switch did not slide all the way ({start} -> {end})")
        return
    if not any(abs(x - start) > 2 for ms, x, _ in samples if 0 <= ms < 90):
        problems.append(f"{where}: a switch did not start sliding at once")
    middle = [x for _, x, _ in samples if .15 < abs(x - start) / abs(end - start) < .85]
    if len(middle) < 3:
        problems.append(f"{where}: a switch jumped instead of sliding")
    elif any(a == b for a, b in zip(middle, middle[1:])) or any((b - a) * (end - start) < 0 for a, b in zip(middle, middle[1:])):
        problems.append(f"{where}: a switch stalled or went back while sliding ({[round(x, 1) for x in middle]})")
    page.wait_for_timeout(300)
    page.evaluate(KNOB_SLIDE)                                         # put back as it was
    page.wait_for_timeout(600)


def _motion(page) -> list:
    return page.evaluate("window.__motion.splice(0)")


def _walk_motion(page, where: str, problems: list) -> None:
    """With motion on, the app moves like an app: the new screen is there at the tap and settles quickly, never from a
    blank one; on a phone it only fades where it stands, nothing slides or rises; a refresh with nothing new draws nothing; Updates never jumps once shown; a sheet changing
    in place does not slide up again and slides away when closed; the note at the bottom rises once; a switch slides
    at once and smoothly."""
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(500)
    page.evaluate(MOTION_PROBE)
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"], "height": 420})   # short enough that every screen scrolls
    try:
        for target in ("courses", "updates", "me", "today"):
            page.evaluate("window.scrollTo(0, 99999)")
            page.wait_for_timeout(150)
            _motion(page)
            _screen_change(page, target, where, problems, size["width"] < 960)
            log = _motion(page)
            if page.evaluate("scrollY") != 0:
                problems.append(f"{where}: #{target} did not open at its top")
            if target == "updates" and any(e[0] == "shift" for e in log):
                problems.append(f"{where}: Updates moved after it was shown ({[e for e in log if e[0] == 'shift']})")
        tab = page.locator("#nav a[href='#today']:visible").first
        tab.click()
        page.wait_for_timeout(450)
        _motion(page)                                                 # the tab you are on, tapped again: nothing fades
        tab.click()
        page.wait_for_timeout(450)
        page.evaluate("history.replaceState(null, '', location.pathname)")   # opened at the bare address: Today, no #today
        tab.click()
        page.wait_for_timeout(450)
        if any(e[0] == "redraw" for e in _motion(page)):
            problems.append(f"{where}: tapping the screen you are on drew it again")
        shape = page.evaluate("shapeOf(document.getElementById('main'))")
        page.evaluate("refresh()")
        page.wait_for_timeout(1500)
        # (a minute passing meanwhile changes a time on the screen: drawing that is right, so only an unchanged screen counts)
        if [e for e in _motion(page) if e[0] == "redraw"] and page.evaluate("shapeOf(document.getElementById('main'))") == shape:
            problems.append(f"{where}: a refresh with nothing new drew the screen again")
        page.evaluate("location.hash = '#reminders'")
        page.wait_for_timeout(600)
        page.click(".head-actions .icon-btn.ink")
        page.wait_for_timeout(400)
        _motion(page)
        page.locator("#sheet .time-chip").nth(1).click()
        page.wait_for_timeout(400)
        if any(e[0] == "anim" and e[1] in ("up", "fade", "pop") for e in _motion(page)):
            problems.append(f"{where}: a sheet slid up again when its content changed")
        page.keyboard.press("Escape")
        if not page.locator("#sheet .sheet.leaving").count():
            problems.append(f"{where}: a closing sheet does not slide away")
        elif not page.evaluate("document.querySelector('#sheet .sheet.leaving').inert && !document.activeElement.closest('#sheet')"):
            problems.append(f"{where}: a closing sheet can still be used (or keeps the focus) while it slides away")
        page.wait_for_timeout(400)
        if page.locator("#sheet > *").count():
            problems.append(f"{where}: a closed sheet stayed on the screen")
        _motion(page)
        page.evaluate("render()")
        if [e for e in _motion(page) if e[0] == "redraw"]:
            problems.append(f"{where}: opening and closing a sheet drew the screen behind it again")
        page.evaluate("notify('Invented note')")
        page.wait_for_timeout(400)
        _motion(page)
        page.evaluate("render(); render()")
        page.wait_for_timeout(300)
        if any(e[0] == "anim" and e[1] == "rise" and "toast" in e[2] for e in _motion(page)):
            problems.append(f"{where}: the note at the bottom rose again when the screen was drawn")
        page.evaluate("location.hash = '#settings'")
        page.wait_for_timeout(800)
        _knob(page, where, problems)
    finally:
        page.set_viewport_size(size)


# where the sidebar's row of this screen is and how it is marked, and where the screen's title is
DESK_LOOK = """() => {
  const box = (sel) => { const e = document.querySelector(sel); if (!e || !e.getClientRects().length) return null;
    const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; };
  const title = document.querySelector('#main h1'), at = title && title.getBoundingClientRect();
  const row = document.querySelector('#nav a.desk-only[aria-current="page"]');
  return { row: box('#nav a.desk-only[aria-current="page"]'), glass: box('#nav .nav-lens'),
    marked: !!row && getComputedStyle(row).backgroundColor !== 'rgba(0, 0, 0, 0)',
    edge: at ? Math.round(document.documentElement.dir === 'rtl' ? at.right : at.left) : null,
    top: at ? Math.round(at.top) : null,
    wide: [...document.querySelectorAll('#main .reg-begin, #main .entry')].map((e) => e.getBoundingClientRect().width),
    screen: document.getElementById('main').getBoundingClientRect().width, scrolls: document.documentElement.scrollHeight > innerHeight,
    backs: [...document.querySelectorAll('#main .back')].filter((b) => b.getClientRects().length).length,
    switches: [...document.querySelectorAll('#main .phone-switch')].filter((b) => b.getClientRects().length).length };
}"""

# one change of screen, watched frame by frame: was the browser's own screen change used, and did anything in the
# sidebar move
DESK_CHANGE = """async (to) => {
  const places = () => [...document.querySelectorAll('#nav .brand, #nav .nav-group, #nav a.desk-only, #nav .status')]
    .map((e) => { const r = e.getBoundingClientRect(); return Math.round(r.left) + ',' + Math.round(r.top) + ',' + Math.round(r.width); })
    .join(' ');
  const native = document.startViewTransition;
  let used = false;
  if (native) document.startViewTransition = (cb) => { used = true; return native.call(document, cb); };
  const main = document.getElementById('main');
  const seen = new Set([places()]), t0 = performance.now();
  let faded = false;
  const moving = () => [main, ...main.querySelectorAll(':scope > .page > *')].some((e) => e.getAnimations().length > 0);
  location.hash = to;
  while (performance.now() - t0 < 700) {
    await new Promise((r) => requestAnimationFrame(r));
    seen.add(places()); faded = faded || moving();
  }
  if (native) document.startViewTransition = native;
  const rising = document.querySelectorAll('#main .enter').length;
  const row = document.querySelector('#nav a.desk-only[aria-current="page"]');
  row.click();                                       // the screen you are on, clicked again
  await new Promise((r) => requestAnimationFrame(r));
  return { used, places: seen.size, faded, rising, again: moving() ? 1 : 0,
    left: main.getAnimations().length + main.querySelectorAll(':scope > .page > *').length
      - [...main.querySelectorAll(':scope > .page > *')].filter((e) => getComputedStyle(e).opacity === '1').length };
}"""


# a new answer can redraw a screen while it is still settling: did the new parts go on, or snap to full
DESK_REDRAW = """async () => {
  const frame = () => new Promise((r) => requestAnimationFrame(r));
  const main = document.getElementById('main'), first = () => main.querySelector(':scope > .page > *');
  const settling = () => !!first() && first().getAnimations().some((a) => a.id === 'arrive' && a.playState === 'running');
  location.hash = '#courses';
  await frame(); await frame();
  const had = settling(), was = first();
  drawn = '';                                                 // as a new answer does: the screen is drawn again
  render();
  return { had, redrawn: first() !== was, kept: settling() };
}"""


def _walk_desktop(page, where: str, problems: list, moving: bool) -> None:
    """A computer's window: nothing in the sidebar moves when the screen changes, this screen's row is marked there,
    cards never rise one by one (it reads as the page loading again), every screen it lists has no Back link, the titles
    start at one edge, and a long screen's scroll bar never shifts the page sideways."""
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(600)
    edges, tops, widths = {}, {}, {}
    for route in ("today", "courses", "updates", "me", "grades", "attendance", "plan", "register", "reminders", "record",
                  "guest", "settings"):
        if not page.locator(f"#nav a[href='#{route}']:visible").count():
            problems.append(f"{where}: the sidebar has no {route}")
            continue
        page.locator(f"#nav a[href='#{route}']:visible").first.click()
        page.wait_for_timeout(700)
        look = page.evaluate(DESK_LOOK)
        edges[route], widths[route] = look["edge"], look["screen"]
        tops[route] = look["top"]
        if look["switches"]:
            problems.append(f"{where}: #{route} repeats the sidebar in a switch of its own")
        if any(w > 600 for w in look["wide"]):
            problems.append(f"{where}: #{route}: a form or its button stretches across the window ({look['wide']})")
        if look["backs"]:
            problems.append(f"{where}: #{route} shows a Back link though the sidebar lists it")
        if not look["row"] or not look["marked"] or look["glass"]:
            problems.append(f"{where}: #{route}: the sidebar does not mark its row ({look['row']}, {look['glass']})")
    if edges and max(edges.values()) - min(edges.values()) > 2:
        problems.append(f"{where}: the titles do not start at one edge: {edges}")
    if tops and max(tops.values()) - min(tops.values()) > 2:
        problems.append(f"{where}: the titles jump up and down between screens: {tops}")
    if len(set(widths.values())) > 1:
        problems.append(f"{where}: a scroll bar shifts the page sideways: {widths}")
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(600)
    seen = page.evaluate(DESK_CHANGE, "#plan")
    if seen["used"]:
        problems.append(f"{where}: the browser's screen change was used (old and new screen show over each other)")
    if seen["places"] > 1:
        problems.append(f"{where}: the sidebar moved while the screen changed")
    if moving != seen["faded"]:
        problems.append(f"{where}: a new screen {'did not fade in' if moving else 'moved with motion reduced'}")
    if seen["rising"]:
        problems.append(f"{where}: {seen['rising']} cards rose one by one on a computer")
    if seen["left"]:
        problems.append(f"{where}: part of the new screen stayed faded after the change")
    if seen["again"]:
        problems.append(f"{where}: clicking the screen you are on faded it again")
    if moving:
        drawn = page.evaluate(DESK_REDRAW)
        if not drawn["had"] or not drawn["redrawn"] or not drawn["kept"]:
            problems.append(f"{where}: a screen drawn again while it settles snapped instead of going on ({drawn})")
    size = page.viewport_size
    page.set_viewport_size({"width": 1100, "height": size["height"]})   # a smaller window: one column, the same edge
    edges = {}
    for route in ("courses", "updates", "plan", "register", "grades", "guest"):
        page.evaluate(f"location.hash = '#{route}'")
        page.wait_for_timeout(600)
        edges[route] = page.evaluate(DESK_LOOK)["edge"]
    page.set_viewport_size(size)
    if edges and max(edges.values()) - min(edges.values()) > 2:
        problems.append(f"{where}: in a 1100px window the titles do not start at one edge: {edges}")
    page.evaluate("location.hash = '#plan'")
    page.wait_for_timeout(600)
    for width in (700, size["width"]):                                   # the window narrowed, then widened again
        page.set_viewport_size({"width": width, "height": size["height"]})
        page.wait_for_timeout(900)
        row, lens, backs, marked = page.evaluate("""(sel) => { const box = (e) => e && e.getClientRects().length
            ? [Math.round(e.getBoundingClientRect().left), Math.round(e.getBoundingClientRect().top), Math.round(e.getBoundingClientRect().height)] : null;
          const row = document.querySelector('#nav ' + sel + '[aria-current="page"]');
          return [box(row), box(document.querySelector('#nav .nav-lens.shown')), document.querySelectorAll('#main .back').length,
            !!row && getComputedStyle(row).backgroundColor !== 'rgba(0, 0, 0, 0)']; }""", "a.phone-only" if width < 960 else "a.desk-only")
        if width < 960:
            if not row or not lens or abs(row[0] - lens[0]) > 3 or abs(row[1] - lens[1]) > 6 or abs(row[2] - lens[2]) > 12:
                problems.append(f"{where}: at {width}px the glass is not behind this screen's place ({row} / {lens})")
        elif not row or not marked or lens:
            problems.append(f"{where}: at {width}px the sidebar does not mark this screen ({row}, {lens})")
        if backs != (1 if width < 960 else 0):
            problems.append(f"{where}: at {width}px the plan has {backs} Back links")
    page.set_viewport_size({"width": 1366, "height": 620})               # a laptop's short window
    page.wait_for_timeout(500)
    hidden = page.evaluate("() => { const n = document.getElementById('nav'); return n.scrollHeight - n.clientHeight; }")
    if hidden > 0:
        problems.append(f"{where}: in a short window {hidden}px of the sidebar is out of sight")
    page.set_viewport_size(size)
    page.evaluate("location.hash = '#reminders'")
    page.wait_for_timeout(600)
    shade = "getComputedStyle(document.documentElement).backgroundImage"
    open_page = page.evaluate(shade)
    page.click(".head-actions .icon-btn.ink")
    page.wait_for_timeout(400)
    if page.evaluate(shade) == open_page:
        problems.append(f"{where}: a sheet leaves a bright strip where the scroll bar's room is")
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    if page.evaluate(shade) != open_page:
        problems.append(f"{where}: the screen stayed dimmed beside a closed sheet")


def _walk_devices(page, where: str, problems: list, shots: Path | None, name: str, phone: bool) -> None:
    """Settings → Devices: this device comes first and says so; another one (each round pairs one more) is named in
    its sheet, then signed out with two taps and leaves the list. On a phone the tab bar shrinks while scrolling down."""
    page.evaluate("location.hash = '#settings'")
    page.wait_for_timeout(800)
    rows = page.locator("#main .device-row")
    if not rows.count() or not rows.first.locator(".tile.on").count():
        problems.append(f"{where}: Settings does not show this device first")
        return
    if phone:
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        for y in (100, 250, 400):
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(120)
        if not page.evaluate("document.getElementById('nav').classList.contains('compact')"):
            problems.append(f"{where}: the tab bar did not shrink while scrolling down")
        page.evaluate("window.scrollTo(0, 120)")
        page.wait_for_timeout(400)
        if page.evaluate("document.getElementById('nav').classList.contains('compact')"):
            problems.append(f"{where}: the tab bar did not come back when scrolling up")
    rows.first.click()
    page.wait_for_timeout(400)
    if not page.locator("#sheet .device-head").count():
        problems.append(f"{where}: this device's sheet did not open")
    elif shots:
        page.screenshot(path=str(shots / f"{name}-sheet-device.png"))
    page.keyboard.press("Escape")
    if rows.count() < 2:
        return
    before = rows.count()
    rows.nth(1).click()
    page.wait_for_timeout(400)
    page.fill("#sheet input.field", "Old laptop")
    page.click("#sheet .btn.primary")
    page.wait_for_timeout(700)
    if not page.locator("#main .device-row .title", has_text="Old laptop").count():
        problems.append(f"{where}: a device's new name does not show")
    page.locator("#main .device-row", has_text="Old laptop").first.click()
    page.wait_for_timeout(400)
    page.click("#sheet .btn.danger-btn")
    page.wait_for_timeout(200)
    if not page.locator("#sheet .btn.danger-btn.sure").count():
        problems.append(f"{where}: signing a device out did not ask for a second tap")
    page.click("#sheet .btn.danger-btn")
    page.wait_for_timeout(800)
    if page.locator("#main .device-row").count() != before - 1 or page.locator("#main .device-row .title", has_text="Old laptop").count():
        problems.append(f"{where}: the signed-out device is still listed")


def _walk_picture(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Week → Timetable picture: the drawn timetable shows in a sheet."""
    page.evaluate("location.hash = '#week'")
    page.wait_for_timeout(500)
    page.click("#main .head-actions .icon-btn >> nth=0")
    try:
        page.wait_for_selector("#sheet img.timetable-img", timeout=30000)      # the first drawing takes a few seconds
        if not page.evaluate("document.querySelector('#sheet img.timetable-img').naturalWidth > 0"):
            problems.append(f"{where}: the timetable picture did not load")
    except Exception:
        problems.append(f"{where}: the timetable picture never showed")
    if shots:
        page.screenshot(path=str(shots / f"{name}-sheet-picture.png"))
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)


def _walk_quizzes(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """A course without a midterm: Change marks, No midterm, Add a quiz, save; the course shows the quiz and no
    midterm. Put back as it was for the next round."""
    page.evaluate(f"location.hash = '#course/{quote(COURSE)}'")
    page.wait_for_timeout(700)
    change = page.locator("#main .marks-card .line.head .text-btn")
    if not change.count():
        problems.append(f"{where}: a course with marks has no Change marks button")
        return
    change.click()
    page.wait_for_timeout(500)
    page.locator("#sheet .seg button").nth(1).click()
    page.wait_for_timeout(200)
    page.locator("#sheet .quiz-fields .mini-btn").click()
    page.wait_for_timeout(200)
    fields = page.locator("#sheet .quiz-fields .pair-fields input")
    if fields.count() != 3:
        problems.append(f"{where}: No midterm did not offer a quiz to type ({fields.count()} fields)")
        page.keyboard.press("Escape")
        return
    fields.nth(0).fill("Invented quiz")
    fields.nth(1).fill("8")
    fields.nth(2).fill("10")
    if shots:
        page.screenshot(path=str(shots / f"{name}-sheet-quizzes.png"))
    page.click("#sheet .btn.primary")
    try:                                        # the saved marks on the page, however slow the machine: then settle
        page.wait_for_function("() => document.querySelector('#main .quiz-ask') || [...document.querySelectorAll("
                               "'#main .marks-card .line.kv')].some((e) => e.innerText.includes('Invented quiz'))",
                               timeout=9000)
    except Exception:
        pass                                    # said below, with the lines that are there
    page.wait_for_timeout(900)
    first = page.locator("#main .quiz-ask").count()
    if where.startswith("390px en light") and not first:
        problems.append(f"{where}: a typed quiz with the same mark as an e-learning one was not asked about")
    if first:
        if shots:
            page.screenshot(path=str(shots / f"{name}-course-quiz-ask.png"))
        page.locator("#main .quiz-ask .mini-btn.strong").first.click()
        page.wait_for_timeout(900)
        if page.locator("#main .quiz-ask").count():
            problems.append(f"{where}: answering Same quiz did not close the question")
    lines = " | ".join(page.locator("#main .marks-card .line.kv").all_inner_texts())
    if "Invented quiz" not in lines or "8 / 10" not in lines or "22 / 30" in lines:
        problems.append(f"{where}: the quiz typed for a course without a midterm is not shown in its place ({lines})")
    if shots:
        page.screenshot(path=str(shots / f"{name}-course-quizzes.png"))
    page.evaluate(f"""fetch('/api/marks', {{method: 'POST', credentials: 'same-origin', headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{course: {json.dumps(COURSE)}, parts: {{no_midterm: false, quizzes: []}}}})}})""")
    page.wait_for_timeout(300)


def _walk_coming_up(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Today's Coming up has room for a few only. An exam is on it however far ahead, and the card says how many
    more there are."""
    from uninotifier import reminders
    soon = time.time()
    made = [reminders.add(f"Invented errand {n}", soon + (3 + n) * 86400) for n in range(9)]
    made.append(reminders.add("Exam: Invented Course", soon + 60 * 86400))
    try:
        page.evaluate("location.hash = '#today'")
        page.reload()
        page.wait_for_timeout(1200)
        shown = page.locator("#main").inner_text()
        if "Exam: Invented Course" not in shown:
            problems.append(f"{where}: Today's Coming up leaves out an exam set far ahead")
        if "Invented errand 8" in shown or not page.locator("#main .more-coming").count():
            problems.append(f"{where}: Today's Coming up does not stop at a few and say there are more")
        if shots:
            page.screenshot(path=str(shots / f"{name}-today-coming-up.png"), full_page=True)
        # a season with more exams than rows: the other things still have theirs
        made += [reminders.add(f"Exam: Invented Course {n}", soon + (61 + n) * 86400) for n in range(8)]
        page.reload()
        page.wait_for_timeout(1200)
        rows = page.locator("#main .card.list", has=page.locator(".more-coming")).locator(".row:not(.more-coming)")
        texts = rows.all_inner_texts()
        exams = sum("Exam: Invented Course" in text for text in texts)
        if exams != 9 or len(texts) - exams < 3:
            problems.append(f"{where}: with many exams, Coming up shows {exams} exams and {len(texts) - exams} other things")
    finally:
        for item in made:
            reminders.remove(item["id"])


def _walk_edit_reminder(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """A reminder is changed in place: opens the sheet with its words and time, saving keeps one reminder."""
    page.evaluate("""fetch('/api/reminders', {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'add', note: 'Invented reminder', due: Date.now() / 1000 + 7200})})""")
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(300)
    page.evaluate("location.hash = '#reminders'")
    page.wait_for_timeout(700)
    edit = page.locator("#main .reminder-row .icon-btn").first
    if not edit.count():
        problems.append(f"{where}: a reminder has no edit button")
        return
    edit.click()
    page.wait_for_timeout(400)
    if page.input_value("#sheet textarea") != "Invented reminder" or not page.input_value("#sheet input[type=datetime-local]"):
        problems.append(f"{where}: editing a reminder did not open it with its words and time")
    page.fill("#sheet textarea", "Invented reminder, changed")
    page.click("#sheet .btn.primary")
    page.wait_for_timeout(700)
    notes = page.locator("#main .reminder-row .title").all_inner_texts()
    if notes.count("Invented reminder, changed") != 1 or "Invented reminder" in notes:
        problems.append(f"{where}: the changed reminder is not shown once, changed ({notes})")
    # Delete asks in the app's own sheet (never the browser's box): Cancel keeps it, the red button removes it
    rows = page.locator("#main .reminder-row")
    kept = rows.count()
    trash = rows.filter(has_text="Invented reminder, changed").locator(".icon-btn.danger").first
    trash.click()
    page.wait_for_timeout(400)
    ask = page.locator("#sheet .sheet-body.ask")
    if not ask.count() or "Invented reminder, changed" not in ask.inner_text():
        problems.append(f"{where}: Delete did not ask in the app's sheet, naming the reminder")
    else:
        page.click("#sheet .sheet-body.ask .btn:not(.danger-btn)")
        page.wait_for_timeout(500)
        if rows.count() != kept:
            problems.append(f"{where}: Cancel on Delete did not keep the reminder")
        trash.click()
        page.wait_for_timeout(400)
        page.click("#sheet .sheet-body.ask .btn.danger-btn")
        page.wait_for_timeout(900)
        if rows.count() != kept - 1:
            problems.append(f"{where}: Delete in the sheet did not remove the reminder")
    # a reminder made from an update holds all of it, and the Reminders screen opens all of it
    note = page.evaluate("""feedReminderNote({kind: 'message', title: 'A message from your instructor',
        text: 'The lab moves to Thursday.\\n' + 'Bring the lab report. '.repeat(30) + 'The very last words.'})""")
    if not note.startswith("A message from your instructor\n") or not note.endswith("The very last words."):
        problems.append(f"{where}: a reminder from an update does not hold all of it ({note[-80:]!r})")
    page.evaluate("""(note) => fetch('/api/reminders', {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'add', note, due: Date.now() / 1000 + 7200})})""", note)
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(300)
    page.evaluate("location.hash = '#reminders'")
    page.wait_for_timeout(900)
    more = page.locator("#main .reminder-note .feed-more:visible")
    if not more.count():
        problems.append(f"{where}: a long reminder has no Read more on the Reminders screen")
    else:
        more.first.click()
        page.wait_for_timeout(400)
        body = page.locator("#main .reminder-note .feed-text").first
        if "The very last words." not in body.inner_text() or body.evaluate("p => p.scrollHeight > p.clientHeight + 1"):
            problems.append(f"{where}: Read more did not open the whole reminder")
        _untidy(page, where, "a long reminder", problems)
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"):
            problems.append(f"{where}: a long reminder widens the Reminders screen")
        if shots:
            page.screenshot(path=str(shots / f"{name}-reminders-long.png"))
    # Updates, Marks: the marks themselves, whether or not their notices are still in the history
    page.evaluate("app.filter = 'marksFilter'; location.hash = '#updates'")
    page.wait_for_timeout(900)
    listed = " ".join(page.locator("#main .mark-got").all_inner_texts())
    if "8 / 10" not in listed or "22 / 30" not in listed:
        problems.append(f"{where}: Updates, Marks does not list every mark ({listed!r})")
    if shots:
        page.screenshot(path=str(shots / f"{name}-updates-marks.png"), full_page=True)
    page.evaluate("app.filter = 'all'; render()")
    page.evaluate("""fetch('/api/tasks').then(r => r.json()).then(d => Promise.all(d.reminders.map(x =>
        fetch('/api/reminders', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'delete', id: x.id})}))))""")                # leave none for the next round


def _walk_registration_banner(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Today shows one banner while registration is open (the watch just saw it open) and nothing once it closed."""
    from uninotifier import registration_watch
    registration_watch.observe(True)
    page.evaluate("location.hash = '#today'")
    page.reload()
    page.wait_for_timeout(1200)
    if page.locator("#main .reg-banner").count() != 1:
        problems.append(f"{where}: Today shows no registration banner while registration is open")
    elif shots:
        page.screenshot(path=str(shots / f"{name}-today-registration-open.png"), full_page=True)
    registration_watch.observe(False)
    page.reload()
    page.wait_for_timeout(1200)
    if page.locator("#main .reg-banner").count():
        problems.append(f"{where}: the registration banner stays after registration closed")


def _walk_lectures_over(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """The end of a term: Today asks whether the lectures are over; "yes" shows the reminders as off, and Week has
    the button both ways. The asking weeks are made to include today."""
    from uninotifier import lectures_end
    keep, lectures_end.season = lectures_end.season, lambda today: today.isoformat()
    try:
        lectures_end.STATE_FILE.unlink(missing_ok=True)
        page.evaluate("location.hash = '#today'")
        page.reload()
        page.wait_for_timeout(1200)
        for step, shown, press in (("the question", ".lectures-ask", ".lectures-ask .btn"),
                                   ("the reminders off", ".lectures-stopped", None)):
            if page.locator(f"#main {shown}").count() != 1:
                problems.append(f"{where}: Today does not show {step}")
                return
            if page.evaluate("document.documentElement.scrollWidth - window.innerWidth") > 1:
                problems.append(f"{where}: {step} makes Today wider than the screen")
            if shots:
                page.screenshot(path=str(shots / f"{name}-today{shown.replace('.', '-')}.png"))
            if press:
                page.locator(f"#main {press}").first.click()
                page.wait_for_timeout(900)
        page.evaluate("location.hash = '#week'")
        page.wait_for_timeout(700)
        for step in ("turn back on", "stop"):
            button = page.locator("#main .lectures-end .text-btn")
            if button.count() != 1:
                problems.append(f"{where}: Week has no button to {step} the lecture reminders")
                return
            if shots:
                page.screenshot(path=str(shots / f"{name}-week-lectures-{step.split()[0]}.png"), full_page=True)
            button.click()
            page.wait_for_timeout(900)
    finally:
        lectures_end.season = keep
        lectures_end.STATE_FILE.unlink(missing_ok=True)          # leave none for the next round
        page.evaluate("location.hash = '#today'")
        page.reload()
        page.wait_for_timeout(1200)


def _walk_unreachable(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """The PC cannot be reached (a phone waking up): the data kept on the device stays, so does the bottom bar, and a
    bar above says it is trying again. Once the PC answers, both go."""
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(400)
    seen = False
    for _ in range(10):            # a refresh still on its way may answer in between and clear the state: set it again
        page.evaluate("app.paired = null; app.error = true; render();")
        page.wait_for_timeout(200)
        if page.evaluate("app.error === true") and page.locator(".stale-bar").count():
            seen = True
            break
    if page.locator("#nav[hidden]").count():
        problems.append(f"{where}: the bottom bar disappears while the PC is not reachable")
    if not seen:
        problems.append(f"{where}: nothing says the PC cannot be reached")
    if shots:
        page.screenshot(path=str(shots / f"{name}-unreachable.png"))
    page.evaluate("app.paired = true; app.error = false; render();")
    page.wait_for_timeout(200)
    if page.locator(".stale-bar").count():
        problems.append(f"{where}: the unreachable note stays after the PC answers")


def _big_png(width: int = 2400, height: int = 1800) -> bytes:
    """A large plain PNG (what a full-page screenshot of the portal looks like to the page)."""
    import struct
    import zlib
    row = bytes([0]) + bytes([31, 118, 210]) * width
    raw = row * height
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    head = bytes([137, 80, 78, 71, 13, 10, 26, 10])
    return head + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b"")


def _walk_register_confirm(page, where: str, problems: list, shots: Path | None, name: str, taught: list) -> None:
    """Nothing starts without a sheet that says what happens, with Yes and Cancel; a clash asks what to do with the
    other course (move it to a section that fits, drop it, or cancel)."""
    import time
    from uninotifier import regplanner, regsections, regsim
    from uninotifier.web import register
    page.locator(".reg-option.custom .reg-pick-head").click()            # your week picked again: the bar is its
    page.wait_for_timeout(300)
    if page.evaluate("t('regWatchSwap')") not in page.locator(".reg-go").inner_text():
        problems.append(f"{where}: the bar at the foot does not offer to watch the week picked")
    page.locator(".reg-go .btn.primary").click()                       # Watch and swap: a sheet first, never a start
    page.wait_for_timeout(300)
    sheet = page.locator("#sheet .reg-confirm")
    if not sheet.count() or not sheet.locator(".reg-changes li").count() or not sheet.locator(".seg").count():
        problems.append(f"{where}: watching a full section did not ask first with the changes and how long to watch")
    else:
        wide = page.evaluate("[...document.querySelectorAll('#sheet .sheet')].some(e => e.scrollWidth > e.clientWidth + 1)")
        if wide:
            problems.append(f"{where}: the confirm sheet is wider than the screen")
        if shots:
            page.screenshot(path=str(shots / f"{name}-register-confirm.png"))
        sheet.locator(".btn").last.click()                              # Cancel
        page.wait_for_timeout(300)
        if page.locator("#sheet .reg-confirm").count():
            problems.append(f"{where}: Cancel did not close the confirm sheet")
    other = [regsections.parse_section(["", "1", "[ 11:00_12:30 ] ن (و) ر (و)", "room 3", "Dr. Third", "نظري", "مفتوحة", "9"]),
             regsections.parse_section(["", "2", "[ 12:30_14:00 ] ح (و) ث (و)", "room 4", "Dr. Third", "نظري", "مفتوحة", "7"])]
    # what you hold, as the portal's schedule names it: Course B under an older code and title (its section ties it)
    row = regsections.Registered("0900002", "Old B", 3.0, "1", "نظري", True, other[0].slots, "room 3")
    register.fileio.write_json_atomic(register.LOOK_FILE, {
        "at": time.time(), "state": "same", "text": "", "options": [], "pins": [], "help": [], "missing": [], "deep": True,
        "catalog": regsim.catalog_to_dict([regplanner.Offer("1000001", "Course A", 3.0, True, "", {"نظري": tuple(taught)}),
                                           # a course you hold is "registered already" on the portal's list
                                           regplanner.Offer("1000002", "Course B", 3.0, False, "هذا المقرر مسجل مسبقا", {"نظري": tuple(other)})]),
        "courses": [], "rows": [register._row_to_dict(row)], "held": [{"code": "0900002", "section": "1", "activity": "نظري"}], "limits": [3, 18]})
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(150)
    page.evaluate("location.hash = '#register'")
    page.wait_for_timeout(500)
    page.locator(".reg-tabs [role=radio]").nth(0).click()
    page.wait_for_timeout(250)
    heads = page.locator(".rb-course-head")
    for i in range(heads.count()):
        if "Course A" in heads.nth(i).inner_text() and not page.locator(".reg-sec", has_text="Dr. Other").count():
            heads.nth(i).click()                                        # open it, unless it is still open from before
    page.wait_for_timeout(250)
    browse = page.locator(".reg-browse")                              # the Courses screen: what you hold, what you can take
    if not browse.locator(".reg-summary .reg-stat").count() == 3 or browse.locator(".reg-group-head").count() != 2:
        problems.append(f"{where}: Courses does not show your totals, Your courses and You can take")
    full = page.locator(".reg-sec", has_text="Dr. Other")
    if "Course B" not in full.locator(".reg-warn").inner_text() if full.locator(".reg-warn").count() else True:
        problems.append(f"{where}: a section at the time of a course you hold does not say it clashes with it")
    mine = page.evaluate("(document.querySelectorAll('.reg-filter .chip')[1] || {}).innerText || ''")
    held = page.locator(".rb-course.held")
    if not mine.strip().endswith("1") or held.count() != 1 or "Course B (Old B)" not in held.inner_text():
        problems.append(f"{where}: a course you hold under an older code is not yours on Courses, with both names ({mine!r})")
    elif held.count():
        held.locator(".rb-course-head").click()                           # its other section still moves
        page.wait_for_timeout(250)
        if held.locator(".reg-sec:not(.mine) .reg-act").count() != 1:
            problems.append(f"{where}: another section of a course you hold has no Swap")
        held.locator(".rb-course-head").click()
        page.wait_for_timeout(250)
    if not page.locator(".reg-sec .reg-dayboxes .reg-daybox.campus").count() or not page.locator(".reg-sec .reg-dayboxes .reg-daybox.activity").count():
        problems.append(f"{where}: a section does not show its days on campus and its activity days")
    if page.evaluate("[...document.querySelectorAll('.reg-sec, .reg-summary .reg-stat, .rb-course-head')].some(e => e.scrollWidth > e.clientWidth + 1)"):
        problems.append(f"{where}: something on Courses is cut off")
    if shots:
        browse.screenshot(path=str(shots / f"{name}-register-courses-home.png"))
    full.locator(".mini-btn").click()                                   # full, and at Course B's time
    page.wait_for_timeout(600)
    clash = page.locator("#sheet .reg-clash")
    if not clash.count() or clash.locator(".reg-move").count() != 1 or not clash.locator(".danger-btn").count():
        problems.append(f"{where}: a clash did not ask to move or drop the other course")
        return
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-clash.png"))
    clash.locator(".reg-move").click()                                   # move Course B to its section 2
    page.wait_for_timeout(700)
    page.locator(".reg-tabs [role=radio]").nth(1).click()
    page.wait_for_timeout(300)
    if page.locator("#sheet .reg-clash").count() or page.locator(".reg-option.custom .reg-changes li").count() != 2:
        problems.append(f"{where}: moving the other course did not make an option with both changes")
    _walk_register_week(page, where, problems, shots, name)
    _walk_register_states(page, where, problems, shots, name, row)
    _walk_register_fixed(page, where, problems, shots, name)


def _walk_register_fixed(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """A course you hold that no list shows is in Your courses all the same, and a class the app cannot change (its
    section is at a time the list does not give it) offers no move and no drop."""
    import time
    from uninotifier import regplanner, regsections, regsim
    from uninotifier.web import register
    listed = regsections.parse_section(["", "2", "[ 09:30_11:00 ] ح (و) ث (و)", "room 4", "Dr. Third", "نظري", "مفتوحة", "7"])
    rows = [regsections.Registered(code, title, 3.0, number, "نظري", True, regsections.parse_slots(cell), "room 3")
            for code, title, number, cell in (("0900002", "Course B", "2", "[ 11:00_12:30 ] ن (و) ر (و)"),
                                              ("0900009", "Course Gone", "1", "[ 12:30_14:00 ] ح (و) ث (و)"))]
    register.fileio.write_json_atomic(register.LOOK_FILE, {
        "at": time.time(), "state": "same", "text": "", "options": [], "pins": [], "help": [], "missing": [], "deep": True,
        "catalog": regsim.catalog_to_dict([regplanner.Offer("1000002", "Course B", 3.0, True, "", {"نظري": (listed,)})]),
        "courses": [], "rows": [register._row_to_dict(r) for r in rows],
        "held": [{"code": r.code, "section": r.section, "activity": r.activity} for r in rows], "limits": [3, 18]})
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(150)
    page.evaluate("location.hash = '#register'")
    page.wait_for_timeout(600)
    page.locator(".reg-tabs [role=radio]").nth(0).click()
    page.wait_for_timeout(300)
    held = page.locator(".rb-course.held")
    gone = page.locator(".rb-course.held", has_text="Course Gone")
    if held.count() != 2 or not gone.count() or page.evaluate("t('regUnlistedTag')") not in gone.inner_text():
        problems.append(f"{where}: a course you hold that no list shows is not in Your courses ({held.count()} there)")
        return
    gone.locator(".rb-course-head").click()
    page.wait_for_timeout(300)
    if page.evaluate("t('regNotOnList')") not in gone.inner_text():
        problems.append(f"{where}: an unlisted course does not say why it cannot be changed")
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-unlisted.png"), full_page=True)
    gone.locator(".rb-course-head").click()
    page.locator(".reg-tabs [role=radio]").nth(1).click()
    page.wait_for_timeout(300)
    editor = page.locator(".reg-week-edit")
    if editor.count() and not editor.evaluate("e => e.open"):
        editor.locator("summary").click()
        page.wait_for_timeout(600)
    fixed = page.locator(".reg-week-edit .wk-cell:not(.free)", has_text="Course B")
    if not fixed.count():
        problems.append(f"{where}: Edit my week does not show a class it cannot change")
        return
    fixed.first.click()
    page.wait_for_timeout(300)
    sheet = page.locator("#sheet .reg-clash")
    if not sheet.count() or sheet.locator(".reg-move, .danger-btn").count() or page.evaluate("t('regLockedHold')") not in sheet.inner_text():
        problems.append(f"{where}: a class that cannot be changed still offers a move or a drop, or does not say why")
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-fixed.png"))
    page.evaluate("closeSheet()")
    page.wait_for_timeout(400)


def _walk_register_week(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Edit my week: tap a class and drop it, tap a free time and put a section there; both steps make one option with
    two changes; Undo all goes back to the week you hold."""
    import time
    from uninotifier import autoregister, fileio
    from uninotifier.web import register
    look = autoregister._read(register.LOOK_FILE)
    look.update(at=time.time(), state="same", options=[], pins=[])
    look.pop("draft", None)
    fileio.write_json_atomic(register.LOOK_FILE, look)
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(150)
    page.evaluate("location.hash = '#register'")
    page.wait_for_timeout(600)
    page.locator(".reg-tabs [role=radio]").nth(1).click()
    page.wait_for_timeout(300)
    editor = page.locator(".reg-week-edit")
    if editor.count() and editor.evaluate("e => e.open"):
        problems.append(f"{where}: Edit my week is open while nothing is being built (it folds to one row)")
    if editor.count():
        editor.locator("summary").click()                               # open: the week as a grid
        page.wait_for_timeout(600)
    if not editor.count() or not editor.locator(".wk-cell:not(.free)").count() or not editor.locator(".wk-cell.free").count():
        problems.append(f"{where}: Edit my week does not show the week with its classes and free times")
        return
    editor.locator(".wk-cell:not(.free)").first.click()                  # Course B, Mon 11:00: its sheet offers to drop it
    page.wait_for_timeout(300)
    drop = page.locator("#sheet .danger-btn")
    if not drop.count():
        problems.append(f"{where}: tapping a class does not offer to drop it")
        return
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-week-class.png"))
    drop.click()
    page.wait_for_timeout(700)
    page.evaluate("""(() => { const want = t('regFreeAt') + ' ' + (REG_DAYS[prefs.lang] || REG_DAYS.en).Sun + ' 9:30';
        const b = [...document.querySelectorAll('.reg-week-edit .wk-cell.free')].find((x) => x.getAttribute('aria-label') === want);
        if (b) b.click(); })()""")
    page.wait_for_timeout(300)
    fits = page.locator("#sheet .reg-move")
    if not fits.count() or "Course A" not in fits.first.inner_text():
        problems.append(f"{where}: a free time does not list the section that meets then")
        return
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-week-free.png"))
    fits.first.click()
    page.wait_for_timeout(700)
    option = page.locator(".reg-option.custom")
    if page.locator("#sheet .reg-clash").count() or option.locator(".reg-changes li").count() != 2:
        problems.append(f"{where}: the two steps of Edit my week did not make one option with both changes")
    two = page.evaluate("t('regNChanges', { n: 2 })")
    if not page.locator(".reg-go").count() or two not in page.locator(".reg-go").inner_text():
        problems.append(f"{where}: the week you build is not the one the bar at the foot registers")
    if page.evaluate("document.documentElement.scrollWidth - window.innerWidth") > 1:
        problems.append(f"{where}: Edit my week is wider than the screen")
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-week.png"), full_page=True)
    if not page.locator(".reg-week-edit[open]").count():
        problems.append(f"{where}: Edit my week closed while a week was being built in it")
    page.locator(".reg-week-edit .reg-undo").click()                     # Undo all
    page.wait_for_timeout(700)
    if page.locator(".reg-option.custom").count():
        problems.append(f"{where}: Undo all did not go back to the week you hold")
    if not page.locator(".reg-week-edit[open]").count():
        problems.append(f"{where}: Undo all folded Edit my week away under your finger")


def _walk_register_states(page, where: str, problems: list, shots: Path | None, name: str, row) -> None:
    """Changes staged on the portal and not confirmed are shown and nothing is offered on top of them; a run that
    ended because confirming failed says so in red, never as "off"."""
    import time
    from uninotifier import autoregister, fileio, regsections
    from uninotifier.web import register
    look = autoregister._read(register.LOOK_FILE)
    staged = regsections.Registered("1000001", "Course A", 3.0, "1", "نظري", False, row.slots, "room 1")
    fileio.write_json_atomic(autoregister.STATE_FILE, {"status": "confirm failed", "at": time.time()})
    autoregister.remember("started", "until tomorrow")
    autoregister.remember("registered", "Course A section 2, on campus Sun, Tue " * 6)    # a long note must wrap, not overflow
    autoregister.remember("confirm failed")
    # read from the portal after those: a look read before them is not shown
    look.update(at=time.time(), state="unconfirmed", options=[], pins=[], rows=[register._row_to_dict(row), register._row_to_dict(staged)])
    fileio.write_json_atomic(register.LOOK_FILE, look)
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(150)
    page.evaluate("location.hash = '#register'")
    page.wait_for_timeout(600)
    state = page.locator(".reg-state.st-warn")
    if not state.count() or "Course A" not in state.inner_text():
        problems.append(f"{where}: changes not confirmed on the portal are not shown")
    if not page.locator(".reg-status.st-bad").count():
        problems.append(f"{where}: a run whose confirming failed is not shown in red")
    page.locator(".reg-tabs [role=radio]").nth(0).click()               # the totals mark it, in a box like the others
    page.wait_for_timeout(300)
    boxes = page.evaluate("[...document.querySelectorAll('.reg-summary .reg-stat')].map((e) => [e.offsetHeight, e.classList.contains('warn')])")
    if not any(warn for _, warn in boxes) or len({height for height, _ in boxes}) > 1:
        problems.append(f"{where}: a course not confirmed is not marked among the totals, or its box is not the size of the others ({boxes})")
    page.locator(".reg-tabs [role=radio]").nth(1).click()
    page.wait_for_timeout(300)
    if page.locator(".reg-option").count():
        problems.append(f"{where}: an option is offered on top of changes nobody confirmed")
    did = page.locator(".reg-did li")
    if did.count() != 3 or not did.nth(0).evaluate("e => e.classList.contains('st-bad')"):
        problems.append(f"{where}: What I did does not list the helper's steps newest first, a failure in red")
    elif page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"):
        problems.append(f"{where}: a long line in What I did makes the page scroll sideways")
    if shots:
        page.locator(".reg-history").scroll_into_view_if_needed()
        page.screenshot(path=str(shots / f"{name}-register-states.png"))
    autoregister.STATE_FILE.unlink(missing_ok=True)
    autoregister.HISTORY_FILE.unlink(missing_ok=True)


SPANS = {"en": ["5 minutes ago", "5 hours ago", "1 day 16 hours ago", "2 days ago", "in 3 days 1 hour"],
         "ar": ["قبل 5 دقائق", "قبل 5 ساعات", "قبل يوم و16 ساعة", "قبل يومين", "بعد 3 أيام وساعة"]}


def _walk_lists(page, where: str, problems: list) -> None:
    """Times read as people say them (a day and more in days and hours, never "40 hours ago"); a list you open on the
    Degree plan stays open when the screen is drawn anew and when you come back, pours in when opened and folds away
    when closed; what you registered for next term (Register's last look) sits between this term and what is still
    to take, which no longer lists it. An invented plan and look, taken away again afterwards."""
    from uninotifier import fileio
    from uninotifier.web import data as web_data, register
    lang = page.evaluate("prefs.lang")
    spans = page.evaluate("[-300, -5 * 3600, -40 * 3600, -48 * 3600, 73 * 3600].map(fmtSpan)")
    if lang in SPANS and spans != SPANS[lang]:
        problems.append(f"{where}: times read {spans}, not {SPANS[lang]}")
    planned = lambda code, name, status: {"code": code, "name": name, "hours": 3, "status": status, "prereqs": []}
    plan = {"categories": [
        {"name": "متطلبات جامعية (اجبارية)", "required": 9, "passed": 3, "remaining": 6,
         "courses": [planned("0900104", "مادة رابعة", "passed"), planned("0900101", "مادة مخترعة", "in_progress"),
                     planned("0900106", "مادة سادسة", "open")]},
        {"name": "متطلبات تخصص (اجبارية)", "required": 12, "passed": 0, "remaining": 12,
         "courses": [planned("0900103", "مادة ثالثة", "failed"), planned("0900102", "مادة ثانية", "in_progress"),
                     planned("0900107", "مادة سابعة", "open"), planned("0900108", "مادة ثامنة", "open")]}]}
    had_look = register.LOOK_FILE.is_file()
    kept = web_data.TRANSCRIPT_FILE.read_bytes() if web_data.TRANSCRIPT_FILE.is_file() else None
    web_data.TRANSCRIPT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fileio.write_json_atomic(web_data.TRANSCRIPT_FILE, {"at": time.time(), "result": {"data": {"plan": plan, "semesters": []}}})
    if not had_look:
        fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time(), "state": "same", "rows": [
            {"code": "0900107", "name": "مادة سابعة", "hours": 3, "section": "1", "activity": "نظري", "confirmed": True}]})
    try:
        page.evaluate("location.hash = '#me'")
        page.wait_for_timeout(300)
        page.evaluate("location.hash = '#plan'")
        page.wait_for_timeout(900)
        keys = page.evaluate("[...document.querySelectorAll('#main details.more')].map((e) => e.dataset.key)")
        if not had_look:
            ahead = page.evaluate("[...document.querySelectorAll('#main details[data-key=nextTerm] .row')].map((r) => r.innerText)")
            still = page.evaluate("document.querySelector('#main details[data-key=stillToTake]').textContent")
            if keys[:3] != ["thisTerm", "nextTerm", "stillToTake"] or len(ahead) != 1 or "مادة سابعة" in still:
                problems.append(f"{where}: next term's course is not between this term and Still to take ({keys}, {ahead})")
        still = "#main details[data-key=stillToTake]"
        if not page.locator(still).count():
            problems.append(f"{where}: the Degree plan has no Still to take list ({keys})")
            return
        moving = not page.evaluate("lessMotion()")
        page.locator(still + " > summary").click()
        page.wait_for_timeout(60)
        if moving and not page.evaluate(f"document.querySelector('{still}').getAnimations().length"):
            problems.append(f"{where}: Still to take opened without its animation")
        page.wait_for_timeout(600)
        page.evaluate("app.degree = Object.assign({}, app.degree); render()")      # drawn anew, as a refresh does
        page.wait_for_timeout(100)
        if not page.evaluate(f"document.querySelector('{still}').open"):
            problems.append(f"{where}: Still to take closed by itself when the screen was drawn again")
        page.evaluate("location.hash = '#me'")
        page.wait_for_timeout(500)
        page.evaluate("location.hash = '#plan'")
        page.wait_for_timeout(800)
        if not page.evaluate(f"document.querySelector('{still}').open"):
            problems.append(f"{where}: Still to take closed by itself when coming back to the Degree plan")
        page.locator(still + " > summary").click()
        page.wait_for_timeout(60)
        if moving and not page.evaluate(f"document.querySelector('{still}').open"):
            problems.append(f"{where}: Still to take vanished at once instead of folding away")
        page.wait_for_timeout(600)
        if page.evaluate(f"document.querySelector('{still}').open"):
            problems.append(f"{where}: Still to take did not close")
    finally:
        if kept is None:
            web_data.TRANSCRIPT_FILE.unlink(missing_ok=True)
        else:
            web_data.TRANSCRIPT_FILE.write_bytes(kept)
        if not had_look:
            register.LOOK_FILE.unlink(missing_ok=True)
        page.evaluate("location.hash = '#today'")
        page.wait_for_timeout(400)


def _walk_register(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """Register for me as a person uses it: begin (the first time), answer the questions on one page, save, then the
    portal's courses with their sections, choose a full one, and see it as an option in the Schedule tab."""
    import time
    from uninotifier import regplanner, regsections, regsim
    from uninotifier.web import register
    from uninotifier import registration_watch
    registration_watch.keep_picture(_big_png())
    registration_watch.observe(True)                                  # open: the courses read are shown (closed shows the watch's picture instead)
    taught = [regsections.parse_section(["", "1", "[ 09:30_11:00 ] ح (و) ث (و)", "room 1", "Dr. Invented", "نظري", "مفتوحة", "12"]),
              regsections.parse_section(["", "3", "[ 12:30_14:00 ] ح (و) ث (و)", "room 3", "Dr. Invented", "نظري", "مفتوحة", "9"]),
              regsections.parse_section(["", "2", "[ 11:00_12:30 ] ن (و) ر (ن)", "room 2", "Dr. Other", "نظري", "مغلقة", "0"])]
    held = regplanner.Pick("1000001", "Course A", 3.0, (taught[0],), "held")                 # you hold section 1 ...
    moved = regplanner.Pick("1000001", "Course A", 3.0, (taught[1],), "must")                # ... an option moves you to section 3
    days, first, last, gap, _v, _s = regplanner._measure([moved], regplanner.Goal())
    swap = register._option([held], regplanner.Schedule((moved,), 3.0, (), (), days, first, last, gap))
    register.fileio.write_json_atomic(register.LOOK_FILE, {      # a look the page can show: one course, an open and a full section
        "at": time.time(), "state": "would", "text": "", "options": [swap], "pins": [{"1000001": ["نظري|2"]}], "help": [], "missing": [], "deep": False,
        "catalog": regsim.catalog_to_dict([regplanner.Offer("1000001", "Course A", 3.0, True, "", {"نظري": tuple(taught)})]),
        # you hold section 1 on the portal too: saving works the options out again from this look (the swap to section
        # 2, full, comes back as a week that waits for it)
        "courses": [], "rows": [register._row_to_dict(regsections.Registered("1000001", "Course A", 3.0, "1", "نظري", True,
                                                                              taught[0].slots, "room 1"))],
        "held": [{"code": "1000001", "section": "1", "activity": "نظري"}], "limits": [3, 18]})
    saved = page.evaluate("""fetch('/api/register', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'save', goal: {pick_for_me: false, ask_first: true, hours: [3, 15], wants: [{code: '1000001', name: 'Course A', must: true}],
        prefs: {earliest: '', latest: '', max_days: 4, avoid_days: ['Sat'], prefer_days: []}}})}).then(r => r.ok)""")
    page.evaluate("location.hash = '#today'")
    page.wait_for_timeout(150)
    page.evaluate("location.hash = '#register'")
    page.wait_for_timeout(600)
    if page.locator(".reg-begin").count():                            # no choices yet: an introduction, then the questions
        page.locator(".reg-begin").click()
    else:
        page.locator(".reg-tabs [role=radio]").nth(2).click()         # My choices
    page.wait_for_timeout(300)
    # every choice is a row saying what it is set to, in six groups, as Settings is (never a long stack of questions)
    if page.locator(".reg-list-group").count() != 6 or page.locator(".reg-pref").count() != 13:
        problems.append(f"{where}: My choices is not one list of its groups and rows "
                        f"({page.locator('.reg-list-group').count()} groups, {page.locator('.reg-pref').count()} rows)")
    if not page.locator(".reg-save .btn.primary").is_disabled():      # nothing changed yet: nothing to save
        problems.append(f"{where}: Save is on before anything changed")
    page.wait_for_timeout(1200)                                       # the live count asks a moment after the page shows
    fit = page.locator(".reg-save .reg-fit")
    # weeks that fit, counted ("one week" has no digit in Arabic: the line is marked ok when any fits)
    if not fit.count() or " ok" not in (fit.get_attribute("class") or "") and not any(ch.isdigit() for ch in fit.inner_text()):
        problems.append(f"{where}: My choices does not say how many weeks fit ({fit.inner_text() if fit.count() else 'nothing'!r})")

    def open_pref(key):
        page.locator(f".reg-pref[data-pref={key}]").click()
        page.wait_for_timeout(350)
        if not page.locator("#sheet .reg-pref-sheet .info-text").count():
            problems.append(f"{where}: the {key} row opened no sheet with its note")

    def done():
        page.locator("#sheet .reg-pref-sheet .btn.primary").click()
        page.wait_for_timeout(300)

    open_pref("prefer_days")
    if not page.locator("#sheet .reg-days .chip.app.on").count():
        problems.append(f"{where}: the days question does not say the app chooses when nothing is picked")
    done()
    open_pref("free")
    page.locator("#sheet .reg-free-add .mini-btn").click()             # keep a time free: it is listed and can be removed
    page.wait_for_timeout(200)
    if page.locator("#sheet .reg-free-item").count() != 1:
        problems.append(f"{where}: a time kept free is not listed")
    if not page.locator("#sheet .reg-free-add .mini-btn").is_disabled():   # the same time again: Add is off
        problems.append(f"{where}: the same free time can be added twice")
    page.locator("#sheet .reg-free-add select").nth(1).select_option("14:00")  # from after to: Add is off at once, never a dead tap
    page.wait_for_timeout(150)
    if not page.locator("#sheet .reg-free-add .mini-btn").is_disabled():
        problems.append(f"{where}: Add stays on for a free time that ends before it starts")
    page.locator("#sheet .reg-free-add select").nth(2).select_option("15:30")
    page.wait_for_timeout(150)
    if page.locator("#sheet .reg-free-add .mini-btn").is_disabled():
        problems.append(f"{where}: Add stays off for a free time that is right")
    page.locator("#sheet .reg-free-add select").nth(1).select_option("other")   # another timetable: the phone's picker
    page.wait_for_timeout(200)
    own = page.locator("#sheet .reg-free-add .reg-time-input")
    if own.count() != 1:
        problems.append(f"{where}: Another time gives no time picker for a free time")
    else:
        own.fill("10:15")
        if shots:
            page.screenshot(path=str(shots / f"{name}-sheet-free.png"))
        if own.evaluate("(el) => el.scrollWidth - el.clientWidth") > 1:
            problems.append(f"{where}: the free time picked is cut short")
        page.locator("#sheet .reg-free-add .mini-btn").click()          # tapped with the picker still focused
        page.wait_for_timeout(600)
        added = page.locator("#sheet .reg-free-item", has_text="10:15")
        if added.count() != 1:
            problems.append(f"{where}: a free time of another timetable is not added by one tap")
        else:
            added.locator(".mini-btn").click()
            page.wait_for_timeout(200)
        if page.locator("#sheet .reg-free-add select").count() != 3:
            problems.append(f"{where}: after adding, the lecture slots are not offered again")
    done()
    if "12:30" not in page.locator(".reg-pref[data-pref=free] .sub").inner_text():
        problems.append(f"{where}: the free times row does not say the time kept free")
    if page.locator(".reg-save .btn.primary").is_disabled():          # a change: Save is on
        problems.append(f"{where}: Save stays off after a change")
    open_pref("max_gap")
    no_breaks = page.locator("#sheet [role=radio]", has_text=re.compile("^(No breaks|بدون استراحات)$"))   # zero is a choice, not "nothing"
    if no_breaks.count() != 1:
        problems.append(f"{where}: the longest wait has no No breaks choice")
    else:
        no_breaks.click()
        page.wait_for_timeout(200)
        if no_breaks.get_attribute("aria-checked") != "true":
            problems.append(f"{where}: No breaks does not stay chosen when tapped")
    done()
    open_pref("earliest")
    chip = page.locator("#sheet .reg-times .chip", has_text="09:30")
    chip.click()
    page.wait_for_timeout(200)
    if chip.get_attribute("aria-pressed") != "true":
        problems.append(f"{where}: a first-lecture time does not stay chosen when tapped")
    cut = page.evaluate("[...document.querySelectorAll('#sheet .reg-times .chip')].filter((c) => c.scrollWidth > c.clientWidth + 1).length")
    if cut:
        problems.append(f"{where}: {cut} time chips are cut short")
    other = page.locator("#sheet .reg-time-input")                     # another timetable: the phone's own picker
    other.fill("10:15")
    kept = page.evaluate("""(() => { const el = document.querySelector('#sheet .reg-time-input'); el.focus(); regRedraw();
        return el.isConnected && document.activeElement === el; })()""")     # the count answering while the wheel turns
    if not kept:
        problems.append(f"{where}: the screen drew again over an open time picker")
    other.blur()
    page.wait_for_timeout(700)                                         # the screen follows a moment after it is left
    if other.input_value() != "10:15" or "on" not in (page.locator("#sheet .reg-other").get_attribute("class") or "").split():
        problems.append(f"{where}: another time does not stay chosen")
    if chip.get_attribute("aria-pressed") != "false" or "10:15" not in page.locator(".reg-pref[data-pref=earliest] .sub").inner_text():
        problems.append(f"{where}: another time is not the first-lecture time")
    if shots:
        page.screenshot(path=str(shots / f"{name}-sheet-times.png"))
    chip.click()
    page.wait_for_timeout(200)
    done()
    for key, at in (("lab_from", "14:00"), ("lab_to", "17:00")):          # labs only between two times: a firm rule, chips like the others
        open_pref(key)
        lab_chip = page.locator("#sheet .reg-times .chip", has_text=at)
        lab_chip.click()
        page.wait_for_timeout(200)
        if lab_chip.get_attribute("aria-pressed") != "true":
            problems.append(f"{where}: a lab time ({key}) does not stay chosen when tapped")
        done()
    if "14:00" not in page.locator(".reg-pref[data-pref=lab_from] .sub").inner_text():
        problems.append(f"{where}: the labs row does not say the time chosen")
    page.locator(".reg-head .info-btn").first.click()                 # the (i) beside a group opens a short note
    page.wait_for_timeout(250)
    if not page.locator(".sheet .info-text").count():
        problems.append(f"{where}: the (i) of a Register for me question opened no note")
    else:
        page.locator(".sheet .btn.primary").click()
        page.wait_for_timeout(250)
    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:
        problems.append(f"{where}: My choices is {wide}px wider than the screen")
    if shots:
        page.screenshot(path=str(shots / f"{name}-register-choices.png"), full_page=True)
    page.locator(".reg-save .btn.primary").click()                    # saved from anywhere on the page, no steps to walk back
    page.wait_for_timeout(700)
    from uninotifier import autoregister
    saved_prefs = autoregister._read(autoregister.GOAL_FILE).get("prefs") or {}
    if saved_prefs.get("max_gap") != 0:
        problems.append(f"{where}: No breaks was not saved as a longest wait of zero")
    if saved_prefs.get("earliest") != "09:30":
        problems.append(f"{where}: the first-lecture time was not saved")
    if (saved_prefs.get("lab_from"), saved_prefs.get("lab_to")) != ("14:00", "17:00"):
        problems.append(f"{where}: the lab times were not saved")
    # saving shows the options for these choices at once (worked out from the last look), never the course list
    if page.locator(".reg-tabs [role=radio]").nth(1).get_attribute("aria-checked") != "true" or not page.locator(".reg-option").count():
        problems.append(f"{where}: saving did not show the options for the choices in Schedule")
    page.locator(".reg-tabs [role=radio]").nth(0).click()
    page.wait_for_timeout(300)
    if not page.locator(".reg-browse").count():
        problems.append(f"{where}: Courses does not show the portal's courses")
    else:                                                             # a new read of the portal never empties the page
        page.evaluate("app.register = Object.assign({}, app.register, { looking: true }); render()")
        page.wait_for_timeout(150)
        if not page.locator(".reg-browse").count() or not page.locator(".reg-updating").count():
            problems.append(f"{where}: while the portal is read again, Register hides what it showed")
        page.evaluate("app.register = Object.assign({}, app.register, { looking: false }); render()")
        page.wait_for_timeout(150)
    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:
        problems.append(f"{where}: the registration picture makes Register {wide}px wider than the screen")
    if page.locator(".reg-watch img").count():
        problems.append(f"{where}: the registration picture is shown on the page (it opens from a button)")
    if page.locator(".reg-watch a[target]").count():                   # a home-screen app's link out has no sign-in
        problems.append(f"{where}: the registration picture opens outside the app")
    elif page.locator(".reg-picture").count():
        page.locator(".reg-picture").click()
        page.wait_for_timeout(700)
        if not page.locator("#sheet img.timetable-img").count():
            problems.append(f"{where}: the registration picture did not open in the app's sheet")
        page.keyboard.press("Escape")
        page.wait_for_timeout(250)
    for tab_index in (1, 0):
        page.locator(".reg-tabs [role=radio]").nth(tab_index).click(timeout=4000)
        page.wait_for_timeout(250)
        if page.locator(".reg-tabs [role=radio]").nth(tab_index).get_attribute("aria-checked") != "true":
            problems.append(f"{where}: the Register tab {tab_index} did not respond to a tap")
    else:
        page.locator(".rb-course-head").first.click()                 # its sections: who teaches, when, seats
        page.wait_for_timeout(200)
        text = page.locator(".reg-browse").inner_text()
        if "Dr. Invented" not in text or "Dr. Other" not in text or "12" not in text:
            problems.append(f"{where}: a section does not show its instructor and seats ({text[:80]!r})")
        # a course you do not hold also has the All / Fits my week switch above its sections: drawn here with the app's
        # own parts, in its own place, since the course of this walk is one you hold
        page.evaluate("""() => { document.querySelector('#main .reg-secs').prepend(h('div', { class: 'reg-secs-head', id: 'walk-head' },
            h('span', { class: 'muted small', text: t('regSecCount', { n: countOf(3, 'section'), m: 2 }) }),
            segmented(t('regFitOnly'), [['all', t('regFiltAll')], ['fit', t('regFitOnly')]], 'all', () => {}))); }""")
        _untidy(page, where, "a course's sections", problems)
        page.evaluate("document.getElementById('walk-head').remove()")
        if shots:
            page.screenshot(path=str(shots / f"{name}-register-courses.png"), full_page=True)
        page.locator(".reg-sec .mini-btn").last.click()               # a full section: watched, shown as an option in Schedule
        page.wait_for_timeout(700)
        if not page.locator(".reg-draft").count() or not page.locator(".toast").count():   # never a tap that seems to do nothing
            problems.append(f"{where}: a choice on Courses shows no new week and says nothing")
        elif page.evaluate("""(() => { const a = document.querySelector('.toast').getBoundingClientRect(),
                b = document.querySelector('.reg-draft').getBoundingClientRect(); return a.bottom > b.top + 1 && a.top < b.bottom; })()"""):
            problems.append(f"{where}: the message after a choice covers the bar at the foot of the screen")
        page.locator(".reg-tabs [role=radio]").nth(1).click()
        page.wait_for_timeout(300)
        if not page.locator(".reg-option.custom .reg-waits").count():
            problems.append(f"{where}: choosing a full section did not make a watched option")
        # one list to pick from: the week you build is picked and open, the rest are rows, one button at the foot
        if page.locator(".reg-pick-body").count() != 1 or page.locator(".reg-pick-head[aria-expanded=true]").count() != 1 \
                or not page.locator(".reg-option.custom.on").count():
            problems.append(f"{where}: Schedule does not open exactly the week you are building")
        if page.locator(".reg-pick .btn").count() or page.locator(".reg-go .btn.primary").count() != 1:
            problems.append(f"{where}: Schedule has a button per week instead of one at the foot of the screen")
        # a section swap: one change, from and to, the old class struck (saving worked the options out again: the first
        # option that moves one course), found by picking the other weeks one by one
        swapped, others = None, page.locator(".reg-option.reg-pick:not(.custom)")
        for k in range(others.count()):
            others.nth(k).locator(".reg-pick-head").click()
            page.wait_for_timeout(300)
            if others.nth(k).locator(".reg-changes li").count() == 1 and "→" in others.nth(k).locator(".reg-changes").inner_text():
                swapped = others.nth(k)
                break
        if swapped is None or not swapped.locator(".week-table.compare td.wk-gone s").count() or not swapped.locator(".week-table.compare td.wk-new").count():
            problems.append(f"{where}: a section swap does not read as one change with the old class struck through")
        else:
            if page.locator(".reg-pick-body").count() != 1:
                problems.append(f"{where}: picking another week left the one before open")
            if swapped.locator(".reg-pick-name strong").inner_text() not in page.locator(".reg-go").inner_text():
                problems.append(f"{where}: the bar at the foot does not name the week picked")
            if shots:
                swapped.screenshot(path=str(shots / f"{name}-register-swap.png"))
        if page.evaluate("[...document.querySelectorAll('.reg-delta, .reg-pick-head, .reg-go')].some(e => e.scrollWidth > e.clientWidth + 1)"):
            problems.append(f"{where}: a week of the list or the bar at the foot is cut off")
        option = page.locator(".reg-option.custom")                    # now vs new: totals, the week with what changes, each change in words
        option.locator(".reg-pick-head").click()
        page.wait_for_timeout(300)
        if not option.locator(".reg-delta").count() or option.locator(".reg-changes li").count() != 1 or "→" not in option.locator(".reg-delta").first.inner_text():
            problems.append(f"{where}: the option does not show what it does to your totals and its one change")
        if not option.locator(".week-table.compare td.wk-new").count():
            problems.append(f"{where}: the Changes view does not mark the new class")
        option.locator(".seg [role=radio]").first.click()               # Now: the week you hold, without the new class
        page.wait_for_timeout(250)
        if option.locator(".week-table.compare td.wk-new").count() or option.locator(".seg [role=radio]").first.get_attribute("aria-checked") != "true":
            problems.append(f"{where}: Now does not show the week you hold")
        if shots:
            page.screenshot(path=str(shots / f"{name}-register-schedule.png"), full_page=True)
            page.evaluate("document.querySelectorAll('.toast').forEach((e) => e.remove())")
            page.locator(".reg-picks").scroll_into_view_if_needed()
            page.evaluate("document.querySelector('.reg-picks').scrollIntoView({ block: 'start' })")
            page.wait_for_timeout(300)
            page.screenshot(path=str(shots / f"{name}-register-pick.png"))      # the list and its bar, as a phone shows them
        wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if wide > 1:
            problems.append(f"{where}: the schedule tab is {wide}px wider than the screen")
        _walk_register_confirm(page, where, problems, shots, name, taught)
    if saved:                                                         # a saved choice that is not running: no pill, no check button
        page.evaluate("location.hash = '#today'")
        page.wait_for_timeout(200)
        page.evaluate("location.hash = '#register'")
        page.wait_for_timeout(500)
        if page.locator(".reg-status").count():
            problems.append(f"{where}: a switched-off Register for me still shows a status pill")
        if page.locator(".reg-check, .reg-check .btn").count():
            problems.append(f"{where}: Register still shows a Check the portal button")
        page.evaluate("fetch('/api/register', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'stop'})})")
    registration_watch.observe(False)
    _walk_register_armed_shut(page, where, problems)


def _walk_register_armed_shut(page, where: str, problems: list) -> None:
    """Switched on while registration is shut: Schedule says it starts the moment it opens and offers only Turn off,
    never a Start button that would answer "it is on already"."""
    from uninotifier import autoregister, fileio
    goal = autoregister._read(autoregister.GOAL_FILE)
    if not goal:
        problems.append(f"{where}: no saved choices to switch on")
        return
    was = os.environ.get("AUTO_REGISTER")
    os.environ["AUTO_REGISTER"] = "true"
    fileio.write_json_atomic(autoregister.GOAL_FILE, {**goal, "armed": True})
    try:
        page.evaluate("location.hash = '#today'")
        page.wait_for_timeout(200)
        page.evaluate("location.hash = '#register'")
        page.wait_for_timeout(600)
        page.locator(".reg-tabs [role=radio]").nth(1).click()
        page.wait_for_timeout(300)
        start = page.locator("#main .btn.primary", has_text=re.compile("^(Start watching|ابدأ المراقبة)$"))
        if start.count() or not page.locator(".reg-armed .danger-btn").count():
            problems.append(f"{where}: switched on and shut, Schedule still offers Start instead of Turn off")
        else:
            page.locator(".reg-armed .danger-btn").click()
            page.wait_for_timeout(500)
            if autoregister._read(autoregister.GOAL_FILE).get("armed"):
                problems.append(f"{where}: Turn off on Schedule did not switch it off")
    finally:
        fileio.write_json_atomic(autoregister.GOAL_FILE, {**goal, "armed": False})
        autoregister.STOP_FILE.unlink(missing_ok=True)
        if was is None:
            os.environ.pop("AUTO_REGISTER", None)
        else:
            os.environ["AUTO_REGISTER"] = was


def _walk_guest(page, where: str, problems: list, shots: Path | None, name: str) -> None:
    """The guest look-up from the form to the record, as a person would: ID, password, the code, a target, sign out."""
    page.evaluate("location.hash = '#guest'")
    page.wait_for_timeout(500)
    page.fill("input[name=guest-id]", "2024001")
    page.fill("input[name=guest-secret]", "invented")
    page.click("#main .btn.primary")
    try:
        page.wait_for_selector("input[autocomplete=one-time-code]", timeout=6000)
    except Exception:
        problems.append(f"{where}: the guest look-up never asked for the code")
        return
    if shots:
        page.screenshot(path=str(shots / f"{name}-guest-code.png"), full_page=True)
    page.fill("input[autocomplete=one-time-code]", "123456")
    page.click("#main .btn.primary")
    try:
        page.wait_for_selector("#main .inline-stats", timeout=6000)
    except Exception:
        problems.append(f"{where}: the guest's record never showed")
        return
    if not page.locator("#main .grad").count():
        problems.append(f"{where}: the guest's overview shows no graduation")
    if shots:
        page.screenshot(path=str(shots / f"{name}-guest-overview.png"), full_page=True)
    for tab, check in ((1, "#main .stackbar"), (2, "#main details.term"), (4, "#main .reg-option"), (3, "#main .tw-row")):
        page.click(f"#main .seg button >> nth={tab}")
        page.wait_for_timeout(500)
        if not page.locator(check).count():
            problems.append(f"{where}: the guest's tab {tab} shows nothing ({check})")
        if tab == 1 and (page.locator("#main details[data-key=nextTerm] .row").count() != 1
                         or page.locator("#main details[data-key=thisTerm] .row").count() != 2
                         or not page.locator("#main .stackbar .s-next").count()):
            problems.append(f"{where}: the guest's course registered for next term is not apart from this term's")
        if tab == 4 and not page.locator("#main .bullet.next").count():
            problems.append(f"{where}: the guest's Registration tab does not show what they registered for next term")
        if page.evaluate("document.documentElement.scrollWidth - window.innerWidth") > 1:
            problems.append(f"{where}: the guest's tab {tab} is wider than the screen")
        _untidy(page, where, f"the guest's tab {tab}", problems)
        if shots:
            page.screenshot(path=str(shots / f"{name}-guest-tab{tab}.png"), full_page=True)
    if not page.locator("#main .best-card").count() or not page.locator("#main .tw-row").count():
        problems.append(f"{where}: Free together did not show the best time and the week")
    else:
        page.click("#main .best-card .btn")
        page.wait_for_timeout(400)
        if not page.locator("#sheet input[type=datetime-local]").count() or not page.input_value("#sheet textarea"):
            problems.append(f"{where}: Remind me (best time) did not open a reminder with the time and the note")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
    page.click("#main .seg button >> nth=0")
    page.wait_for_timeout(400)
    page.click("#main .chip >> nth=3")
    page.wait_for_timeout(600)
    if not page.locator("#main .result-wrap").count():
        problems.append(f"{where}: the guest's target did not answer")
    wide = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:
        problems.append(f"{where}: #guest (record) is {wide}px wider than the screen")
    if shots:
        page.screenshot(path=str(shots / f"{name}-guest-record.png"), full_page=True)
    page.click("#main .danger-btn")
    page.wait_for_timeout(600)
    if not page.locator("input[name=guest-id]").count():
        problems.append(f"{where}: signing out of the guest did not go back to the form")


def _home() -> Path:
    home = Path(tempfile.mkdtemp(prefix="uninotifier-web-smoke-"))
    data = home / "data"
    data.mkdir()
    (home / ".env").write_text("", encoding="utf-8")
    os.environ.update(UNINOTIFIER_ENV=str(home / ".env"), UNINOTIFIER_DATA=str(data),
                      UNINOTIFIER_SCHEDULE=str(home / "schedule.json"),
                      UNINOTIFIER_ASSETS=str(home / "assets"))          # never your own timetable pictures or logo
    loaded = sys.modules.get("uninotifier.paths")
    if loaded is not None and Path(loaded.DATA).resolve() != data.resolve():
        raise SystemExit("The project's folders were loaded before the throw-away home was set: "
                         "this run would show and change your own data. Nothing was opened.")
    early = {"start": "08:00", "end": "09:30", "course": COURSE, "course_ar": "مادة مخترعة",
             "section": "1", "mode": "In-Person", "place": "Room 1"}
    late = {"start": "18:00", "end": "19:15", "course": "Another Course", "course_ar": "مادة ثانية",
            "section": "2", "mode": "Online", "place": ""}
    days = {day: [early, late] for day in ("sun", "mon", "tue", "wed", "thu", "fri", "sat")}
    middle = {"start": "12:30", "end": "14:00", "course": COURSE, "course_ar": "مادة مخترعة",
              "section": "1", "mode": "In-Person", "place": "Room 2"}
    days["sun"] = days["tue"] = [early, middle, late]            # a campus gap with the guest's timetable (Free together)
    (home / "schedule.json").write_text(json.dumps({"days": days, "course_codes": {"0900101": COURSE}}), encoding="utf-8")
    now = time.time()
    (data / "saved_items.json").write_text(json.dumps({
        "content": {"7-21": {"type": "quiz", "name": "Invented e-learning quiz", "course": COURSE,
                             "url": "https://moodle.example.invalid/mod/quiz/view.php?id=21"}},
        "grades": {"quiz-21": {"grade": "8/10"}},                   # the same mark as the quiz _walk_quizzes types
        "deadlines": {
        "assign-1": {"type": "assign", "name": "Invented Assignment", "course": COURSE,
                     "url": "https://moodle.example.invalid/1", "timestamp": now + 3 * 3600},
        "assign-2": {"type": "assign", "name": "Invented Report", "course": "Another Course",
                     "url": "https://moodle.example.invalid/2", "timestamp": now + 4 * 86400}}}), encoding="utf-8")
    (data / "gpa.json").write_text(json.dumps({"cgpa": 77.5, "passed_hours": 90, "courses": {
        COURSE: {"hours": 3, "grade": None, "retake": False, "old_grade": None, "syllabus": None, "marks": {},
                 "midterm": {"got": 22, "out_of": 30}},
        "Another Course": {"hours": 3, "grade": None, "retake": False, "old_grade": None,
                           "syllabus": [["Coursework", 50], ["Final", 50]], "marks": {"Coursework": 37}}}}), encoding="utf-8")
    (data / "exams_watch.json").write_text(json.dumps({"enabled": False, "courses": {
        COURSE: {"mark": {"got": 22, "out_of": 30, "exam": "Invented midterm"}}}}), encoding="utf-8")
    (data / "lecture_links.json").write_text(json.dumps({"Another Course": {
        "url": "https://teams.microsoft.com/l/meetup-join/invented"}}), encoding="utf-8")
    yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
    (data / "attendance.json").write_text(json.dumps({"absences": {COURSE: [yesterday]}}), encoding="utf-8")
    (data / "profile.json").write_text(json.dumps({"name": "سامي المخترع", "picture": "invented"}), encoding="utf-8")
    (data / "profile_photo").write_bytes(_big_png())                 # a huge photo must still sit in its circle
    (data / "web_feed.json").write_text(json.dumps([
        {"id": "1", "at": now - 7200, "kind": "moodle", "title": f"New file in {COURSE}: Lecture 9", "text": "", "url": "https://moodle.example.invalid/f"},
        {"id": "2", "at": now - 600, "kind": "message", "title": "A message from your instructor", "text": "The lab moves to Thursday.", "url": None},
        {"id": "3", "at": now - 900, "kind": "other", "title": "A long notice",
         "text": "\n".join(f"Line {n} of a long invented notice." for n in range(1, 11)), "url": None},
        {"id": "4", "at": now - 1200, "kind": "other", "title": "Your schedule is already the best one possible",
         "text": "\n".join(["18 hours, on campus Sun, Mon", "", "| Time | Sun | Mon |", "|---|---|---|",
                            "| 9:30-11:00 | علم البيانات والذكاء الاصطناعي | X |", "| 11:00-12:30 | X | تراكيب البيانات (online) |"]),
         "url": None},
        # one unbroken word, as a file name or a link is: it must wrap inside its card, never widen the page
        {"id": "5", "at": now - 1500, "kind": "moodle",
         "title": "New file: Lecture_9_Introduction_to_Pharmacology_Final_Version_Revised_2026_Section_Two.pdf",
         "text": "https://moodle.example.invalid/pluginfile.php/123456/mod_resource/content/2/Lecture_9_Introduction_to_Pharmacology_Final.pdf",
         "url": None}]),
        encoding="utf-8")
    return home


def _walk_iphone(p, port: int, problems: list) -> None:
    """The phone the app is made for: Safari's engine (every iPhone browser uses it) on an iPhone's screen, in Arabic,
    dark, with motion on. A finger goes from tab to tab and over the long screens (leaving one through the browser's
    View Transitions crashed this engine: the page reloaded at once and taps seemed lost), opens a sheet, and the page
    must stay alive, answer each tap and show each screen."""
    from uninotifier.web import auth
    where = "iPhone (WebKit) ar dark motion=full"
    try:
        browser = p.webkit.launch()
    except Exception as e:                              # the engine is fetched once: playwright install webkit
        problems.append(f"{where}: WebKit is not installed ({str(e).splitlines()[0]})")
        return
    try:
        page = browser.new_context(**p.devices["iPhone 15"]).new_page()
        page.on("pageerror", lambda e: problems.append(f"{where}: {e}"))
        page.on("dialog", lambda d: (problems.append(f"{where}: the browser's own box: {d.message}"), d.dismiss()))
        page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
        page.tap("button[type=submit]")
        for _ in range(150):                           # booted: its store is open
            if page.evaluate("() => typeof booted !== 'undefined' && booted"):
                break
            page.wait_for_timeout(100)
        page.evaluate(SET_PREFS, {"lang": "ar", "theme": "dark", "motion": "full"})
        page.reload()
        page.wait_for_timeout(1500)
        page.evaluate("() => { document.startViewTransition = () => { throw new Error('View Transitions used'); }; }")
        for target in ("courses", "me", "today"):
            _screen_change(page, target, where, problems, True)
        steps = [("tap", r) for r in ("courses", "updates", "me", "today", "courses", "me", "updates", "today")]
        steps += [("go", r) for r in ("week", "today", "grades", "attendance", "courses", "plan", "me", "register", "today")]
        for how, name in steps:
            if how == "tap":
                page.locator(f"#nav a[href='#{name}']:visible").tap(timeout=3000)
            else:
                page.evaluate(f"location.hash = '#{name}'")
            page.wait_for_timeout(900)
            if page.evaluate("app.tab") != name or not page.locator("#main h1").count():
                problems.append(f"{where}: {how} to #{name} did not show it")
        page.evaluate("location.hash = '#reminders'")
        page.wait_for_timeout(800)
        page.locator(".head-actions .icon-btn.ink").tap(timeout=3000)
        page.wait_for_timeout(600)
        if not page.locator("#sheet .sheet").count():
            problems.append(f"{where}: + on Reminders did not open its sheet")
    except Exception as e:                              # "Page crashed" and every other failure: the walk stops here
        problems.append(f"{where}: {str(e).splitlines()[0]}")
    finally:
        browser.close()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    shots = Path(argv[argv.index("--shots") + 1]) if "--shots" in argv else None
    home = _home()
    from uninotifier.web import auth, server
    from playwright.sync_api import sync_playwright

    _guest_portal()
    httpd = server.make_server(0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    problems = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            computer = p.chromium.launch(ignore_default_args=["--hide-scrollbars"])     # scroll bars take room, as on a PC
            # one round with motion on (screen transitions, the pill gliding along the bar), the others with it reduced
            for width, lang, theme, motion in ((390, "en", "light", "full"), (390, "ar", "light", "reduce"), (390, "en", "dark", "reduce"),
                                               (1366, "ar", "light", "reduce"), (1920, "en", "dark", "full")):
                where = f"{width}px {lang} {theme} motion={motion}"
                page = (computer if width >= 960 else browser).new_page(viewport={"width": width, "height": 900})
                page.on("pageerror", lambda e, w=where: problems.append(f"{w}: {e}"))
                page.on("console", lambda m, w=where: problems.append(f"{w}: console {m.type}: {m.text}")
                        if m.type == "error" and "ERR_TIMED_OUT" not in m.text else None)   # _walk_instant's own
                page.on("dialog", lambda d, w=where: (problems.append(f"{w}: the browser's own box: {d.message}"), d.dismiss()))
                page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
                page.click("button[type=submit]")
                for _ in range(100):                   # booted: its store is open (the page's CSP forbids wait_for_function)
                    if page.evaluate("() => typeof booted !== 'undefined' && booted"):
                        break
                    page.wait_for_timeout(100)
                page.evaluate(SET_PREFS, {"lang": lang, "theme": theme, "motion": motion})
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
                    _untidy(page, where, f"#{route}", problems)
                    if shots:
                        shots.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(shots / f"{width}-{lang}-{theme}-{route.split('/')[0]}.png"), full_page=True)
                page.evaluate("location.hash = '#me'")
                page.wait_for_timeout(500)
                size = page.evaluate("(() => { const i = document.querySelector('.me-card .me-photo'); return i && i.complete ? [i.clientWidth, i.clientHeight, i.naturalWidth] : null; })()")
                if not size or size[0] != 64 or size[1] != 64 or not size[2] or "سامي المخترع" not in page.locator(".me-card").inner_text():
                    problems.append(f"{where}: Me does not show the name and the photo in its circle ({size})")
                photo = "(document.querySelector('.me-card img.me-photo') || {}).src || ''"
                if not page.evaluate(photo).startswith("data:image/"):
                    problems.append(f"{where}: Me's photo is not shown whole from this device's copy")
                page.reload()                                         # opened again: the photo is there at the first draw
                page.wait_for_function("() => typeof booted !== 'undefined' && booted", timeout=8000)
                page.wait_for_timeout(120)
                if not page.evaluate(photo).startswith("data:image/"):
                    problems.append(f"{where}: after opening the app again, Me showed the initials before the photo")
                for route, button in (("reminders", ".head-actions .icon-btn.ink"),):
                    page.evaluate(f"location.hash = '#{route}'")
                    page.wait_for_timeout(400)
                    page.click(button)
                    page.wait_for_timeout(400)
                    if not page.locator("#sheet .sheet").count():
                        problems.append(f"{where}: #{route} did not open its sheet")
                    elif shots:
                        page.screenshot(path=str(shots / f"{width}-{lang}-{theme}-sheet-{route}.png"))
                    page.keyboard.press("Escape")
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                _walk_code(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_signin(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_saved_file(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_version(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_registration_banner(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_lectures_over(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_instant(page, where, problems, width >= 1280)
                if motion == "full":
                    _walk_motion(page, where, problems)
                if width >= 960:
                    _walk_desktop(page, where, problems, motion == "full")
                if width < 960:
                    _walk_glass_bar(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_devices(page, where, problems, shots, f"{width}-{lang}-{theme}", width < 960)
                _walk_edit_reminder(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_coming_up(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_lists(page, where, problems)
                _walk_quizzes(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_picture(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_guest(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_register(page, where, problems, shots, f"{width}-{lang}-{theme}")
                _walk_unreachable(page, where, problems, shots, f"{width}-{lang}-{theme}")
                page.reload()
                page.wait_for_timeout(1200)
                if not page.locator("#main h1").count():
                    problems.append(f"{where}: nothing shown after a reload")
                page.close()
            browser.close()
            _walk_iphone(p, port, problems)
    finally:
        httpd.shutdown()
        httpd.server_close()
    for problem in problems:
        print("PROBLEM:", problem)
    print("web app smoke test:", "FAILED" if problems else "ok", f"({home})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
