"""The web app after the independent review and the clean-up: cached state files, the pairing throttle, no removed controls,
the registration page fed by the minute watch, and the Degree plan without a next-term block."""

import ast
import json
import os
import re
import socket
import tempfile
import time
from pathlib import Path

from test_web import _Server, _isolated_auth, app_js


def test_a_state_file_is_parsed_again_only_when_it_changed():
    """The web app reads the bot's state files on every refresh: a file whose modification time and size did not
    change is not parsed again, a changed one is read at once, and the caller gets a private copy."""
    from uninotifier import fileio
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.json"
        path.write_text('{"a": [1]}', encoding="utf-8")
        old = time.time() - 60
        os.utime(path, (old, old))
        first = fileio.read_json_cached(path)
        first["a"].append(2)
        assert fileio.read_json_cached(path) == {"a": [1]}, "a copy: the caller's edits never reach the cache"
        reads = []
        real = Path.read_text
        Path.read_text = lambda self, *a, **k: (reads.append(1), real(self, *a, **k))[1]
        try:
            fileio.read_json_cached(path)
            assert not reads, "unchanged file: not read again"
            path.write_text('{"a": [1, 2, 3]}', encoding="utf-8")
            os.utime(path, (old + 5, old + 5))
            assert fileio.read_json_cached(path) == {"a": [1, 2, 3]} and reads, "changed file: read at once"
        finally:
            Path.read_text = real


def _half_sent(port: int, text: bytes) -> socket.socket:
    """A connection that sends the start of a request and then nothing."""
    sender = socket.create_connection(("127.0.0.1", port), timeout=5)
    sender.sendall(text)
    return sender


def test_a_request_that_trickles_in_is_dropped():
    """The silence timeout starts again with every byte, so a sender of one byte now and then would keep a place
    for ever: the whole request has REQUEST_SECONDS to arrive."""
    from uninotifier.web import server
    keep = server.REQUEST_SECONDS
    server.REQUEST_SECONDS = 1.0
    srv = _Server()
    sender = None
    try:
        sender = _half_sent(srv.port, b"GET / HTTP/1.1\r\nX-Slow: ")
        sender.settimeout(0.2)
        closed, started = False, time.monotonic()
        while not closed and time.monotonic() - started < 6:
            try:
                sender.sendall(b"a")
                closed = sender.recv(100) == b""
            except TimeoutError:
                pass                                    # still open: nothing to read yet
            except OSError:
                closed = True
        assert closed, "the connection is still open after six seconds of trickling"
    finally:
        server.REQUEST_SECONDS = keep
        if sender:
            sender.close()
        srv.close()


def test_slow_senders_never_keep_others_waiting():
    """Far more requests that never finish than the server has places for: the next visitor is served at once,
    the longest-arriving ones are let go, and every place is given back afterwards."""
    from uninotifier.web import server
    srv = _Server()
    senders = []
    try:
        senders = [_half_sent(srv.port, b"GET / HTTP/1.1\r\n") for _ in range(server.MAX_CONNECTIONS * 6)]
        time.sleep(0.5)
        started = time.monotonic()
        assert srv.ask("GET", "/")[0] == 200
        assert time.monotonic() - started < 5
        senders[0].settimeout(5)
        try:
            assert senders[0].recv(100) == b"", "the first one is still being read"
        except ConnectionError:
            pass
        for _ in range(server.MAX_CONNECTIONS + 5):
            assert srv.ask("GET", "/")[0] == 200, "a place was kept"
    finally:
        for sender in senders:
            sender.close()
        srv.close()


def test_wrong_pairing_codes_are_turned_away_after_a_burst():
    """A flood of wrong codes on the public link cannot keep the server busy: after ten in a minute the next wrong
    ones get 429. The right code still pairs: a stranger's guesses never lock the owner out."""
    from uninotifier.web import server
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        server._pair_failed.clear()
        try:
            for _ in range(server.PAIR_FAILS):
                assert srv.pair("wrong")[0] == 403
            assert srv.pair("wrong")[0] == 429
            assert srv.pair(auth.new_pairing())[0] == 303, "the owner's own code, straight after the burst"
            assert srv.pair("wrong")[0] == 429
        finally:
            server._pair_failed.clear()
            srv.close()
            auth.STATE_FILE = keep


def test_a_device_check_survives_a_save_in_the_middle_of_it():
    """A thread saving the devices file empties the cache: a check running at that moment answers from what it
    had read, never from the emptied cache."""
    from uninotifier.web import auth as module

    class ClearedRightAfterReading(dict):
        def __getitem__(self, key):
            value = super().__getitem__(key)
            if key == "mtime":
                super().update(mtime=None, state=None)          # another thread's _save lands here
            return value

    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_cache = module._cache
        try:
            code = auth.new_pairing()
            token = auth.redeem(code)
            old = time.time() - 60
            os.utime(auth.STATE_FILE, (old, old))
            assert auth.check(token)
            module._cache = ClearedRightAfterReading(module._cache)
            assert auth.check(token) == auth.OK
        finally:
            module._cache = keep_cache
            auth.STATE_FILE = keep
            module._cache.update(mtime=None, state=None)


def test_pages_are_always_checked_with_the_server_and_pushes_never_follow_redirects():
    """Scripts and styles carry no max-age (the ETag answers 304), so a new build never meets old scripts; a push
    request never follows a redirect (the endpoint host was checked once, when the device subscribed)."""
    source = (Path(__file__).resolve().parent.parent / "src" / "uninotifier" / "web")
    assert "max-age=300" not in (source / "server.py").read_text(encoding="utf-8")
    assert "allow_redirects=False" in (source / "push.py").read_text(encoding="utf-8")


def test_settings_and_screens_are_without_the_removed_controls():
    """Everything is watched by itself: no Watches group, Quiet hours, Register for me switch, version Check
    button, finals block or Record a whole day card; the app looks for a new version once by itself."""
    script = app_js()
    for gone in ("watchesTitle", "quietRows", "chatRows", "finalsTitle", "addMark", "gpaWith", "checkGrades",
                 "signOutSub", "MIDTERM_WATCH\"", "AUTO_REGISTER\""):
        assert gone not in script, gone
    assert "lookForVersion()" in script and 'state === "ready"' in script


def test_the_registration_page_shows_what_the_minute_watch_saw():
    """No button reads the portal: the watch keeps when it last read the registration page and a picture of it, the
    app shows both (to a paired device only), and the page has no Check button and no Open-the-portal button."""
    from uninotifier import registration_watch
    from uninotifier.web import register
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        old = (registration_watch.STATE_FILE, registration_watch.PICTURE_FILE)
        registration_watch.STATE_FILE = Path(tmp) / "watch.json"
        registration_watch.PICTURE_FILE = Path(tmp) / "watch.png"
        srv = _Server()
        try:
            assert registration_watch.summary() == {"open": None, "seen": None, "picture": False}
            registration_watch.keep_picture(None)
            assert not registration_watch.PICTURE_FILE.exists(), "no picture: nothing written"
            registration_watch.keep_picture(b"\x89PNG-invented")
            registration_watch.observe(False, now=1000.0)
            assert registration_watch.summary() == {"open": False, "seen": 1000.0, "picture": True}
            assert register.screen()["watch"]["open"] is False
            assert srv.ask("GET", "/api/registration.png")[0] == 401, "a stranger sees nothing"
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            status, headers, body = srv.ask("GET", "/api/registration.png", headers=jar)
            assert status == 200 and headers["content-type"] == "image/png" and body == b"\x89PNG-invented"
            registration_watch.PICTURE_FILE.unlink()
            assert srv.ask("GET", "/api/registration.png", headers=jar)[0] == 404
        finally:
            registration_watch.STATE_FILE, registration_watch.PICTURE_FILE = old
            srv.close()
            auth.STATE_FILE = keep
    script = app_js()
    for gone in ("regCheckRow", "regCheck:", "openPortal", "planNote", "planEntryRow"):
        assert gone not in script, gone
    assert "regWatchCard" in script and "regAutoLook" in script


def test_the_plan_screen_has_no_next_term_block_and_this_term_comes_first():
    """Next term's plan belongs to Register; the Degree plan shows what is left, with this term first (counted as passed)."""
    script = app_js()
    start = script.index("function planParts(")
    body = script[start:script.index("function viewReminders(")]
    assert 'sectionTitle(t("nextTerm"))' not in body and "p.proposals" not in body
    assert body.index("d.this_term.length") < body.index("d.groups.length"), "this term first, then everything still to take"
    assert 'open: "open"' in body and "thisTermNote" in body


def test_the_registration_picture_opens_from_a_button_and_never_sits_on_the_page():
    """A full-page portal screenshot is huge: the page only offers a button to see it (the browser check in
    tools/web_smoke.py loads a 2400 px picture and fails when it shows inline or the page gets wider than the screen)."""
    script = app_js()
    assert "regWatchShow" in script and 'h("img"' not in script[script.index("function regWatchCard"):script.index("function regAutoLook")]


def test_a_look_without_saved_choices_reads_every_course_you_may_take_and_saves_nothing():
    """Registration open and no choices saved yet: the page still shows the open courses, so the look uses every course
    your study plan allows and writes no goal file; the courses that need 90 passed hours are held back by the page."""
    from uninotifier import autoregister, portal
    from uninotifier.bot import portal_flow
    from uninotifier.web import register
    with tempfile.TemporaryDirectory() as tmp:
        keep = (autoregister.GOAL_FILE, autoregister.STATE_FILE, register.candidates, portal.credentials, register._look_thread,
                register._passed_hours)
        autoregister.GOAL_FILE = Path(tmp) / "goal.json"
        autoregister.STATE_FILE = Path(tmp) / "state.json"
        register.candidates = lambda: [{"code": "1000001", "name": "Course A", "name_ar": "مادة أ", "hours": 3, "kind": "compulsory"}]
        portal.credentials = lambda: ("id", "secret")
        seen = []
        register._look_thread = lambda goal, lock, deep=False: (seen.append((goal, deep)), lock.release(), register._state.update(looking=False))
        register._passed_hours = lambda: 75
        try:
            answer, problem = register._look({"action": "look", "deep": True})
            assert problem == "" and answer["passed_hours"] == 75
            assert [w.code for w in seen[0][0].wants] == ["1000001"] and seen[0][1] is True
            assert not autoregister.GOAL_FILE.exists(), "nothing was saved"
        finally:
            (autoregister.GOAL_FILE, autoregister.STATE_FILE, register.candidates, portal.credentials, register._look_thread,
             register._passed_hours) = keep
            if portal_flow._portal_lock.locked():
                portal_flow._portal_lock.release()
    script = app_js()
    # the rule comes from the study plan (registration.py), the same one the server refuses a choice by
    assert "regNeed90" in script and "d.held_back" in script and "regReading" in script
    from uninotifier.web import data
    kept = data.registration_plan
    data.registration_plan = lambda: {"entries": [
        {"code": "1", "state": "blocked", "reason": "senior"}, {"code": "2", "state": "blocked", "reason": "military"},
        {"code": "3", "state": "blocked", "reason": "prereq"}, {"code": "4", "state": "open", "reason": "prereq"}]}
    try:
        assert register.held_back() == {"1": "senior", "2": "military"}, "only the rules the portal's list does not apply"
        data.registration_plan = lambda: {"available": False}
        assert register.held_back() == {}, "no study plan: the portal's word alone"
        data.registration_plan = lambda: {"entries": [{"state": "blocked", "reason": "senior"}]}
        assert register.held_back() == {}, "a plan of another shape: the portal's word alone"
    finally:
        data.registration_plan = kept


def test_nothing_starts_on_the_portal_without_a_confirm_sheet_and_a_clash_offers_move_drop_or_cancel():
    """The button of the week picked (one bar for the whole list) only opens a sheet that lists every change, says what
    happens to a full seat and how long the watch runs, with Yes and Cancel: the "use" action is sent from that sheet
    alone. A clash opens a sheet with a button per open section to move the other course to, one to drop it, and
    Cancel."""
    js = app_js()
    bar = js[js.index("function regActionBar("):js.index("function regOptionCardOld(")]
    assert 'kind: "regconfirm"' in bar and 'action: "use"' not in bar
    option = js[js.index("function regOptionCard("):js.index("function regActionBar(")]
    assert "regconfirm" not in option and "regAct(" not in option, "a week in the list is only picked, never registered there"
    confirm = js[js.index("function sheetRegConfirm("):js.index("function sheetInfo(")]
    assert 'action: "use"' in confirm and 'hours: reg.watch' in confirm and 't("cancel")' in confirm and 'regSeatHow' in confirm
    assert "key: o.key" in confirm, "the sheet names the option it shows: a new look since then cannot change what is registered"
    auto = js[js.index("function regAutoLook("):js.index("function regShut(")]
    assert "app.sheet ||" in auto, "the page's own look never starts under a sheet you are reading"
    clash =js[js.index("function sheetRegClash("):js.index("function sheetRegConfirm(")]
    assert 'do: "move"' in clash and 'do: "drop"' in clash and 't("cancel")' in clash
    assert 'kind === "regclash"' in js and 'kind === "regconfirm"' in js


def test_a_course_held_under_an_older_name_is_paired_from_a_sheet_and_a_locked_one_offers_nothing_to_press():
    """A registered course the Degree plan cannot tie to the plan opens a sheet of the plan courses it may be (with
    Cancel); the pair is sent from that sheet alone and can be taken back. On Register, a course you hold that the
    app cannot change says so and has no button."""
    js = app_js()
    sheet = js[js.index("function sheetPlanPair("):js.index("function planParts(")]
    assert "planPair(c.portal_code, x.code)" in sheet and 't("cancel")' in sheet and 't("planPairNone")' in sheet
    send = js[js.index("async function planPair("):js.index("function sheetPlanPair(")]
    assert 'action: "pair"' in send and 'loadTab("degree")' in send
    parts = js[js.index("function planParts("):]
    assert 'kind: "planpair"' in parts and "planPair(c.portal_code, null)" in parts and 'kind === "planpair"' in js
    assert "const ask = !c.paired && Array.isArray(c.choices)" in parts, "a paired course offers taking it back, never the question"
    courses = js[js.index("const locked = rows.some("):]
    assert 't("regLockedHold")' in courses[:400] and "mine || locked ||" in courses[:800]


def test_choices_are_a_list_whose_sheets_change_the_draft_and_saving_shows_the_options():
    """My choices is one list (a row per choice saying its value, a sheet to change it, the page behind following);
    Save is off until something changed, and saving opens Schedule at the options made for the new choices."""
    js = app_js()
    page = js[js.index("function regChoicesPage("):]
    page = page[:page.index("\nfunction ", 1)]
    assert 'reg.tab = "schedule"' in page and 'reg.tab = "courses"' not in page, "saving shows the options, not the course list"
    assert 'kind: "regpref"' in page and "regGoalKey(g) !== regGoalKey(d.goal)" in page
    assert 's.kind === "regpref" ? sheetRegPref(s)' in js
    redraw = js[js.index("function regRedraw("):js.index("const REG_PREFS_EMPTY")]
    assert "render();" in redraw and "renderSheet();" in redraw, "a change in a sheet redraws the sheet and the page"
    for editor in ("function regChips(", "function regTimeChips(", "function regFreeTimes(", "function regTeachers(", "function regCoursesEdit("):
        body = js[js.index(editor):]
        body = body[:body.index("\nfunction ", 1)]
        assert "regRedraw()" in body and "render()" not in body, editor
    assert '"avoid_teachers"], t("regFirmTeachers")' in page, "avoiding a teacher can be made a must"
    close = js[js.index("function closeSheet("):]
    close = close[:close.index("\nfunction ", 1)]
    assert "app.sheet.back" in close and "back: app.sheet" in js, "a note opened inside a sheet goes back to that sheet"


def test_each_update_shows_the_picture_of_what_it_is():
    """Every Moodle item had the same file picture and every notice of the bot the same bell. Now an assignment, a
    quiz, a link, a video, an announcement, a folder and a page each have their own (by the kind of page the address
    names), and a notice its subject's (the balance, attendance, registration, a problem). The app's own feedLook, in
    node; every picture it names is one the app draws."""
    import json
    import shutil
    import subprocess
    js = app_js()
    icons = js[js.index("const ICONS = {"):]
    icons = icons[:icons.index("\n};") + 3] + "\n"
    source = js[js.index("const FEED_ICON"):js.index("function feedTile(")]
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    m = "https://moodle.example.invalid/mod/"
    cases = [({"kind": "moodle", "title": "New Assignment: Lab 2", "url": m + "assign/view.php?id=1"}, "task"),
             ({"kind": "moodle", "title": "New Quiz / Exam: Quiz 1", "url": m + "quiz/view.php?id=2"}, "quiz"),
             ({"kind": "moodle", "title": "New Link: Slides", "url": m + "url/view.php?id=3"}, "link"),
             ({"kind": "moodle", "title": "New Video: Lecture 4", "url": m + "url/view.php?id=4"}, "video"),
             ({"kind": "moodle", "title": "New Announcement: Exam room", "url": m + "forum/discuss.php?d=5"}, "chat"),
             ({"kind": "moodle", "title": "New Folder: Labs", "url": m + "folder/view.php?id=6"}, "folder"),
             ({"kind": "moodle", "title": "New Page: Outline", "url": m + "page/view.php?id=7"}, "record"),
             ({"kind": "moodle", "title": "Content Updated", "url": "https://moodle.example.invalid/course/view.php"}, "file"),
             ({"kind": "other", "title": "Tuition Balance Changed"}, "wallet"),
             ({"kind": "other", "title": "Attendance — Sunday"}, "attendance"),
             ({"kind": "other", "title": "Registration is open!"}, "register"),
             ({"kind": "other", "title": "UniNotifier needs attention"}, "warning"),
             ({"kind": "other", "title": "Check In by Hand — Auto Check-in Failed"}, "warning"),
             ({"kind": "other", "title": "Attendance Recorded as Absent"}, "warning"),
             ({"kind": "other", "title": "The bot isn't responding"}, "warning"),
             ({"kind": "other", "title": "The bot had stopped responding — I restarted it"}, "check"),
             ({"kind": "other", "title": "A project file is broken"}, "warning"),
             ({"kind": "other", "title": "Registration — the portal could not be read"}, "warning"),
             ({"kind": "other", "title": "Your timetable on the portal changed"}, "week"),
             ({"kind": "other", "title": "Moodle reads normally again"}, "check"),
             ({"kind": "other", "title": "Something new"}, "bell"),
             ({"kind": "message", "title": "A message from Dr. Invented"}, "chat")]
    program = icons + source + "\nconst cases = " + json.dumps([c for c, _ in cases]) \
        + ";\nconsole.log(JSON.stringify(cases.map((e) => { const [n, tone] = feedLook(e); return [n, n in ICONS, typeof tone]; })));\n"
    out = subprocess.run([node, "-e", program], capture_output=True, text=True, encoding="utf-8", timeout=30)
    got = json.loads(out.stdout or "null")
    assert got == [[want, True, "string"] for _, want in cases], (got, out.stderr)
    assert "feedTile(e)" in js and 'icon(FEED_ICON[e.kind] || "bell", 18)' not in js, "Updates and a course's latest both use it"


def test_small_controls_have_room_for_a_finger_and_long_names_stay_three_lines():
    """The (i) notes were 20 px and the small links 19 px high: hard to hit on a phone. Each has a larger area around
    it now, drawn the same. And a long course name made a cell of the week eight lines tall: three now, whole in the
    list of changes."""
    static = Path(__file__).resolve().parents[1] / "src" / "uninotifier" / "web" / "static" / "css"
    css = (static / "70-register.css").read_text(encoding="utf-8")
    page = (static / "30-page.css").read_text(encoding="utf-8")
    assert ".info-btn::after { content: \"\"; position: absolute; inset: -9px;" in css
    assert "position: relative; }" in css[css.index(".info-btn {"):css.index(".info-btn::after")]
    assert ".small-link {" in page and "padding-block: 10px; margin-block: -10px;" in page
    clamp = css[css.index(".week-table.compare:not(.edit) .wk-name"):]
    assert "-webkit-line-clamp: 3" in clamp.split("}")[0] and "anywhere" not in clamp.split("}")[0], \
        "the week you edit keeps its names whole, and a word is never cut in two"
    js = app_js()
    grid = js[js.index("function regCompareGrid("):]
    grid = grid[:grid.index("\nfunction ", 1)]
    assert 'class: "wk-name", title:' in grid and "regName(e.code, e.name), online(e)" not in grid


def test_schedule_lists_every_week_that_fits_behind_one_button():
    """The count said 16 weeks fit and Schedule showed five: the rest (`more`) now come behind one button, each with
    its own number and yes; your own week is never hidden behind it."""
    js = app_js()
    tab = js[js.index("function regScheduleTab("):]
    tab = tab[:tab.index("\nfunction ", 1)]
    assert "o.more && !o.custom" in tab and "!o.more || o.custom" in tab and "reg.more = !reg.more" in tab
    assert '"aria-expanded": String(!!reg.more)' in tab and "regOptionCard(o, i, " in tab
    strings = js[js.index("const STRINGS"):]
    for key in ("regMoreWeeks", "regMoreOne", "regLessWeeks"):
        assert strings.count(key + ":") == 2, key


def test_register_schedule_is_one_list_to_pick_from_and_one_button():
    """Schedule drew a whole card per week, each with four totals, a view switch, an (i) and its own button at the
    bottom: a page of buttons. The weeks are now one list to pick from: a week is a row (its name, how many changes,
    the new week in a line, waits / breaks a rule) whose head opens it (a disclosure, aria-expanded); only the picked
    one opens (what it does to your totals, the week now / new / changes, each change in words), and one bar at the
    foot of the screen registers it. The week you build is picked by itself; a picked week among the other weeks stays
    when they fold away; Edit my week folds to a row and opens at each step of building a week; Courses keeps its new
    week and Review in a bar at the foot as well, and a section's action sits beside its time, after what to know
    about it. The browser check (tools/web_smoke.py) taps through it: one week open at a time, one button, the
    confirm sheet from the bar."""
    js = app_js()
    card = js[js.index("function regOptionCard("):js.index("function regActionBar(")]
    assert '"aria-expanded": String(!!on)' in card and 'role: "radio"' not in card
    assert 'on ? h("div", { class: "reg-pick-body" }' in card and "regDeltas(o)" in card
    assert 'class: "btn' not in card and "infoButton(" not in card, "a week has no button or (i) of its own"
    tab = js[js.index("function regScheduleTab("):]
    tab = tab[:tab.index("\nfunction ", 1)]
    assert tab.count("regActionBar(") == 1 and "radiogroup" not in tab and 'infoButton("regChanges")' in tab
    assert "more.filter(([o, i]) => regKey(o, i) === reg.pick)" in tab, "folding the other weeks keeps the one picked"
    picked = js[js.index("function regPicked("):js.index("function regPick(")]
    assert "reg.pick" in picked and "o.custom" in picked and "!o.same" in picked, "yours first, else the first that changes"
    for name in ("async function regChooseSection(", "function sheetRegCell("):
        body = js[js.index(name):]
        body = body[:body.index("\nfunction ", 1)]
        assert 'reg.pick = ""' in body, name + ": the week you change is the one picked"
        assert "regEditFollow();" in body, name + ": Edit my week opens at each step of building a week"
    assert 'listsLeft.delete("register|regEdit")' in js[js.index("function regEditFollow("):]
    editor = js[js.index("function regWeekEditor("):js.index("function regDraftBar(")]
    assert 'h("details", { class: "card reg-week-edit", "data-key": "regEdit", open: draft ? "open" : null }' in editor
    assert "regReview" not in editor and "reg-undo" in editor
    assert 'if (a) { reg.pick = ""; listsLeft.set("register|regEdit", true); }' in editor, "Undo all keeps it open"
    bar = js[js.index("function regDraftBar("):js.index("function sheetRegCell(")]
    assert '"reg-save reg-draft"' in bar and "reg.tab = \"schedule\"" in bar
    assert 'if (a) reg.pick = ""' in bar, "Undo on Courses forgets the week picked, as Undo all does"
    sec = js[js.index("function regSectionRow("):js.index("function regLocked(")]
    assert 'h("div", { class: "reg-sec-foot" }, h("span", { class: "reg-sec-time"' in sec
    foot = sec.index('class: "reg-sec-foot"')
    assert sec.index('class: "reg-warn"') < foot and sec.index("reg-lab-note") < foot, "what to know comes before the button"
    from support import app_css
    css = app_css()
    assert ".reg-week-edit > summary .tile svg { transform: none; }" in css, "only the arrow of Edit my week turns"
    assert "body:has(.reg-save) .toast { bottom:" in css, "a message rises above the bar, not over its button"
    strings = js[js.index("const STRINGS"):]
    for key in ("regPickTitle", "regOnCampus", "regWaitsTag", "regBreaksTag", "regWatchPage", "regEditSub", "regUndoShort", "regReviewShort"):
        assert strings.count(key + ":") == 2, key


def test_the_week_you_build_and_an_offered_one_alike_open_one_at_a_time():
    """The week you build can come out the same as an offered week (the same classes, so the same key from the
    server): both opened and closed together, and the offered one could not be picked. The app's own regKey and
    regPicked, in node: each is picked on its own."""
    import json
    import shutil
    import subprocess
    js = app_js()
    source = js[js.index("const regIsNew"):js.index("function regPick(")]
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    program = ("const reg = { pick: '' };\n" + source
               + "const o = { now: 1, new: 1, stats: 1, changes: [1] };\n"
               + "const list = [[{ ...o, key: 'k' }, 0], [{ ...o, key: 'k', custom: true }, 3]];\n"
               + "const keys = list.map(([x, i]) => regKey(x, i));\n"
               + "reg.pick = keys[0]; const a = regPicked(list)[1]; reg.pick = keys[1]; const b = regPicked(list)[1];\n"
               + "console.log(JSON.stringify([keys[0] !== keys[1], a, b]));\n")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [True, 0, 3]


def test_a_choice_tapped_off_and_on_again_leaves_save_off():
    """Save is off until something changed: a day, a switch or a course tapped off and on again (now last in its list,
    the course under its English name) is the same goal, while a real change is not. The app's own regGoalKey, in node."""
    import json
    import shutil
    import subprocess
    js = app_js()
    source = js[js.index("const REG_PREFS_EMPTY"):]
    source = source[:source.index("\nfunction ", source.index("function regGoalKey("))]
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    saved = {"hours": [12, 18], "pick_for_me": False, "wants": [{"code": "1000001", "name": "مادة أ", "must": False},
             {"code": "1000002", "name": "مادة ب", "must": True}], "prefs": {"avoid_days": ["Mon", "Wed"], "firm": ["earliest", "avoid_days"]}}
    retapped = {**saved, "wants": [saved["wants"][1], {"code": "1000001", "name": "Course A", "must": False}],
                "prefs": {"avoid_days": ["Wed", "Mon"], "firm": ["avoid_days", "earliest"]}}
    changed = {**saved, "prefs": {"avoid_days": ["Mon"], "firm": ["earliest", "avoid_days"]}}
    program = source + "\nconst k = (g) => regGoalKey(g);\nconst [a, b, c] = " + json.dumps([saved, retapped, changed]) \
        + ";\nconsole.log(JSON.stringify([k(a) === k(b), k(a) === k(c)]));\n"
    out = subprocess.run([node, "-e", program], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert json.loads(out.stdout) == [True, False], out.stderr


def test_a_word_used_twice_in_a_sentence_is_filled_in_both_places():
    """"What should happen to {y}?" after "the same time as {y}": every place a name appears is filled, never a bare
    {y} on the screen. The app's own t() runs here, in node."""
    import json
    import re
    import shutil
    import subprocess
    source = re.search(r"function t\(key, vars\) \{.*?\n\}\n", app_js(), re.S).group(0)
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    program = ("const prefs = { lang: 'en' }, voice = '';\n"
               "const STRINGS = { en: { k: 'Same time as {y}. What about {y}?' } };\n" + source
               + "console.log(JSON.stringify(t('k', { y: 'Course B' })));\n")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == "Same time as Course B. What about Course B?"


def test_register_names_courses_in_the_apps_language_and_puts_your_choices_next():
    """Register gives the English name of each course it shows where one is known (by its portal code, never by
    comparing names); the English page uses it and shows an Arabic-only name right to left; your own courses come
    first, then the ones in your choices (marked), then the rest."""
    from uninotifier.web import data, register
    kept = (data.Names, data._transcript_plan, data._saved_state)

    class FakeNames:
        def __init__(self, *a):
            self.en = {"1000001": "Data Structures"}
    data.Names, data._transcript_plan, data._saved_state = FakeNames, lambda: (None,), dict
    try:
        look = {"catalog": [{"code": "1000001", "name": "تراكيب البيانات"}, {"code": "1000002", "name": "نظم الحوسبة"}],
                "rows": [{"code": "1000003", "name": "مادة"}]}
        assert register._names_en(look) == {"1000001": "Data Structures"}, "only the codes known, nothing guessed"
        assert register._names_en({}) == {}
        data.Names = lambda *a: (_ for _ in ()).throw(OSError("no plan"))
        assert register._names_en(look) == {}, "no names: the page shows the portal's, it does not fail"
    finally:
        data.Names, data._transcript_plan, data._saved_state = kept
    js = app_js()
    assert "regNames = d.names_en || {}" in js and 'dir: regNameDir(regName(c.code, c.name))' in js
    assert 'wanted.has(c.code) ? 1' in js and 't("regInChoices")' in js
    assert "e.name, online(e)" not in js and 'text: c.name })' not in js, "no portal name drawn as it is where an English one may exist"


def test_attendance_is_shown_lecture_by_lecture_and_week_by_week():
    """Every day with counted lectures since the first answer, up to the last that is over, newest first: absent where
    you said so, present on an answered day, not answered otherwise; the page draws it per course and per week."""
    from datetime import datetime
    from uninotifier.web import data
    lecture = {"start": "08:00", "end": "09:30", "course": "Course A", "course_ar": "مادة أ", "section": "1",
               "mode": "In-Person", "place": "Room 1"}
    sched = {"days": {"sun": [lecture], "tue": [lecture]}}
    record = {"absences": {"Course A": ["2026-11-29"]}, "answered": {"2026-11-29": "none", "2026-12-01": "all"}}
    got = data.attendance_history(datetime(2026, 12, 8, 12, 0), sched, record)
    assert [(d["day"], d["courses"][0]["state"]) for d in got] == [
        ("2026-12-08", "unknown"), ("2026-12-06", "unknown"), ("2026-12-01", "present"), ("2026-11-29", "absent")]
    assert [d["day"] for d in data.attendance_history(datetime(2026, 12, 8, 8, 30), sched, record)][0] == "2026-12-06", \
        "a lecture not over yet is not in the table"
    assert data.attendance_history(datetime(2026, 12, 8), sched, {"absences": {}, "answered": {}}) == [], "nothing answered yet"
    js = app_js()
    assert "attendByCourse(w)" in js and "attendByWeek(w)" in js and 'infoButton("attByCourse")' in js
    assert "recordDayTitle" not in js and "recent.map" not in js, "no Record a whole day card"


def test_today_stops_the_lectures_for_the_finals_and_waits_for_every_final_before_a_new_timetable():
    """Finals season (Finals Watch on, or some marks out): no lectures on Today. Every mark out: still none while the
    timetable is that term's, even when the next term's was published during the exams; a timetable different from
    the one in force when the last mark came out is the new term's, and its lectures show."""
    from datetime import datetime
    from uninotifier.web import data
    keep = (data.finals.load, data.finals.active, data.finals.TERM_END_FILE)
    with tempfile.TemporaryDirectory() as tmp:
        data.finals.TERM_END_FILE = Path(tmp) / "term_end.json"
        state = {"complete": False, "published": 0, "term": "First 2026"}
        on = {"v": False}
        data.finals.load, data.finals.active = (lambda: dict(state)), (lambda now, st, sch: on["v"])
        try:
            now = datetime(2027, 1, 20, 10, 0)
            old = {"days": {"sun": [{"course": "Course A", "start": "08:00", "end": "09:30"}]}}
            new = {"days": {"mon": [{"course": "Course B", "start": "10:00", "end": "11:30"}]}}
            assert data.finals.lectures_off(now, old) is None, "an ordinary week"
            on["v"] = True
            assert data.finals.lectures_off(now, old) == "exams", "Finals Watch on"
            on["v"], state["published"] = False, 2
            assert data.finals.lectures_off(now, new) == "exams", "a new timetable published during the exams waits"
            state["complete"] = True
            assert data.finals.lectures_off(now, new) is None, "every mark out: the timetable published meanwhile shows"
            assert data.finals.lectures_off(now, old) == "done", "every mark out, the old timetable still in force: none"
            on["v"] = True
            assert data.finals.lectures_off(now, new) == "exams", "the next finals season"
            on["v"] = False
            assert data.finals.lectures_off(now, new) == "done", "its marks all out, that term's timetable still in force"
            data.finals.TERM_END_FILE.unlink()
            assert data.finals.lectures_off(now, old) == "done", "the marks were out before anything was kept: as it is now"
        finally:
            data.finals.load, data.finals.active, data.finals.TERM_END_FILE = keep
    js = app_js()
    assert 'd.lectures_off === "exams"' in js and 't("examsTitle")' in js


def test_the_app_takes_your_word_that_the_lectures_are_over():
    """Today asks, POST /api/lectures answers (paired devices only), Today and Week then show the reminders as off and
    offer them back."""
    from datetime import datetime
    from uninotifier import lectures_end
    from uninotifier.web import data

    keep_file = lectures_end.STATE_FILE
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        lectures_end.STATE_FILE = Path(tmp) / "lectures_end.json"
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda what: srv.ask("POST", "/api/lectures", headers=post, body=json.dumps({"do": what}).encode())
            assert srv.ask("POST", "/api/lectures", headers=srv.origin, body=b'{"do": "stop"}')[0] == 401
            now = datetime(2026, 12, 29, 10, 0)
            assert data.today(now)["lectures_ask"] and data.week(now)["can_end"]
            status, _, body = ask("stop")
            assert status == 200 and json.loads(body)["lectures_off"] == "yours" and json.loads(body)["today"] == []
            assert data.week()["reminders_ended"] and not data.week()["can_end"]
            status, _, body = ask("resume")
            assert status == 200 and json.loads(body)["lectures_off"] is None and not data.week()["reminders_ended"]
            assert ask("later")[0] == 200 and not data.today()["lectures_ask"]
            assert ask("anything")[0] == 400
        finally:
            srv.close()
            lectures_end.STATE_FILE = keep_file
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)
    js = app_js()
    assert "d.lectures_ask" in js and 'post("/api/lectures"' in js and "w.reminders_ended" in js


def test_an_exam_reminders_heading_says_what_is_left_in_arabic():
    """The heading of an exam notice carries the time left, which differs when it goes out late. The app's own
    functions run here, in node."""
    import json
    import shutil
    import subprocess
    script = app_js()
    source = "".join(re.search(pattern, script, re.S).group(0) for pattern in (
        r"function countOf\(n, unit\) \{.*?\n\}\n", r"const TITLES_AR = \{.*?\n\};\n", r"function feedTitle\(e\) \{.*?\n\}\n"))
    asked = {"Reminder — 24 hours to go": "تذكير — باقي 24 ساعة", "Reminder — 2 hours to go": "تذكير — باقي ساعتين",
             "Reminder — 1 hour to go": "تذكير — باقي ساعة", "Reminder — 20 min to go": "تذكير — باقي 20 دقيقة",
             "Reminder — starting now": "تذكير — بلّش هلأ", "Reminder — its time has passed": "تذكير — موعده مرّ"}
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    run = (f"const prefs = {{lang: 'ar'}};\n{source}\n"
           f"console.log(JSON.stringify({json.dumps(list(asked))}.map((title) => feedTitle({{title}}))));")
    out = subprocess.run([node, "-e", run], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    assert json.loads(out.stdout) == list(asked.values())


def test_a_list_of_course_names_is_never_half_english_half_arabic():
    """English on the English app only when every course of the list has an English name; else the Arabic of each.
    The transcript, the degree plan and a friend's record use it. The app's own function runs in node."""
    import json
    import re
    import shutil
    import subprocess
    js = app_js()
    source = re.search(r"function oneLang\(items, en, ar\) \{.*?\n\}\n", js.replace("\r\n", "\n"), re.S).group(0)
    node = shutil.which("node")
    assert node, "node is needed to run the app's own functions in the offline suite"
    program = ("let prefs = { lang: 'en' };\n" + source + """
const both = [{ en: "Data Structures", ar: "تراكيب البيانات" }, { en: "Algorithms", ar: "الخوارزميات" }];
const half = [{ en: "Data Structures", ar: "تراكيب البيانات" }, { en: null, ar: "العلوم العسكرية" }];
const out = [both.map(oneLang(both, (x) => x.en, (x) => x.ar)), half.map(oneLang(half, (x) => x.en, (x) => x.ar))];
prefs.lang = 'ar';
out.push(both.map(oneLang(both, (x) => x.en, (x) => x.ar)));
console.log(JSON.stringify(out));
""")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [["Data Structures", "Algorithms"], ["تراكيب البيانات", "العلوم العسكرية"],
                                       ["تراكيب البيانات", "الخوارزميات"]]
    assert "const nm = termNames(terms)" in js and "courseRow(c, grp.choice, nm)" in js and js.count("oneLang(") >= 6


def test_a_course_shows_its_marks_part_by_part_and_the_site_coursework_wins():
    """Midterm /30, participation (the rest of the coursework), final /40 (the course mark less the coursework);
    a course without a midterm takes quizzes you type; when your own parts add up to more than the site's
    coursework, the app says so and does not guess. Bad quizzes are refused and change nothing."""
    import json
    import tempfile
    from uninotifier import gpa
    from uninotifier.web import actions
    course = gpa.new_course()
    gpa.set_coursework(course, 48.0, 60.0)
    course["midterm"] = {"got": 24.0, "out_of": 30.0}
    parts = gpa.breakdown(course)
    assert parts["midterm"] == {"got": 24.0, "out_of": 30.0} and parts["participation"] == {"got": 24.0, "out_of": 30.0}
    assert parts["final"] is None and parts["mismatch"] is None
    course["portal_grade"] = 81.0
    assert gpa.breakdown(course)["final"] == {"got": 33.0, "out_of": 40.0}
    gpa.set_parts(course, True, [{"name": "  Quiz   one ", "got": 9, "out_of": 10}, {"got": 8, "out_of": 10}])
    parts = gpa.breakdown(course)
    assert parts["midterm"] is None and parts["no_midterm"], "without a midterm the exams site's mark is not used"
    assert [q["name"] for q in parts["quizzes"]] == ["Quiz one", "Quiz 2"]
    assert parts["participation"] == {"got": 31.0, "out_of": 40.0}
    gpa.set_parts(course, True, [{"got": 30, "out_of": 30}, {"got": 25, "out_of": 30}])
    parts = gpa.breakdown(course)
    assert parts["mismatch"] == {"own": 55.0, "own_out": 60.0, "site": 48.0, "site_out": 60.0} and parts["participation"] is None

    def one(work, mid=None, official=None, syllabus=None):
        c = gpa.new_course()
        if syllabus:
            c["syllabus"], c["marks"] = syllabus, work
        else:
            gpa.set_coursework(c, *work)
        if mid:
            c["midterm"] = {"got": mid[0], "out_of": mid[1]}
        c["portal_grade"] = official
        return gpa.breakdown(c)
    found = one((50.0, 60.0), (10.0, 30.0))                 # the rest would be 40 of 30: never shown
    assert found["participation"] is None and found["mismatch"]
    found = one((25.0, 30.0), (20.0, 30.0))                 # same out-of, different marks: said, not hidden
    assert found["participation"] is None and found["mismatch"]
    assert one((20.0, 60.0), official=95.0)["final"] is None, "a final of 75 / 40 is never shown"
    partial = one({"Midterm": 24.0}, official=80.0, syllabus=[["Midterm", 30.0], ["Assign", 30.0], ["Final", 40.0]])
    assert partial["final"] is None, "the final is worked out only when every part before it has its mark"
    plain = gpa.new_course()
    plain.update(midterm={"got": 10.0, "out_of": 30.0}, no_midterm=True)
    assert gpa.ceiling(plain) == 100.0, "a course without a midterm is not lowered by one"

    from test_web import _isolated_auth, _isolated_term
    with tempfile.TemporaryDirectory() as tmp:
        _isolated_auth(tmp)
        _isolated_term(tmp)
        state = gpa.load()
        state["courses"] = {"Invented Course": gpa.new_course()}
        gpa.save(state)
        assert actions.marks({"course": "Invented Course", "parts": {"no_midterm": True, "quizzes": [{"name": "Q", "got": 5, "out_of": 10}]}}) == (True, "")
        saved = gpa.load()["courses"]["Invented Course"]
        assert saved["no_midterm"] is True and saved["quizzes"] == [{"name": "Q", "got": 5.0, "out_of": 10.0}]
        assert gpa.coursework(saved) is None, "parts alone leave the coursework as it was"
        before = json.dumps(gpa.load(), sort_keys=True)
        for bad in ({"no_midterm": "yes", "quizzes": []}, {"no_midterm": True, "quizzes": [{"got": 11, "out_of": 10}]},
                    {"no_midterm": True, "quizzes": [{"got": True, "out_of": 10}]}, {"no_midterm": True, "quizzes": [{"got": 1, "out_of": 0}]},
                    {"no_midterm": True, "quizzes": [{"got": 1, "out_of": 10}] * 11}, {"no_midterm": True, "quizzes": "x"}, "parts"):
            done, problem = actions.marks({"course": "Invented Course", "parts": bad})
            assert not done and problem, bad
        done, problem = actions.marks({"course": "Invented Course", "got": 70, "out_of": 60, "parts": {"no_midterm": False, "quizzes": []}})
        assert not done and problem
        assert json.dumps(gpa.load(), sort_keys=True) == before, "a refused change saves nothing"

    js = app_js()
    assert "function marksLines(m)" in js and 'infoButton("marksSoFar")' in js and "partsMismatch" in js
    assert "function quizFields(s)" in js


def test_the_marks_sheet_never_offers_the_midterm_as_the_coursework():
    """Opening Change marks filled "Before the final" with the midterm (22 / 30); saving then made it the whole
    coursework. Only the coursework itself fills it (What do I need? may start from the midterm: it saves nothing)."""
    js = app_js()
    sheet = js[js.index("function sheetMarks(s)"):js.index("function quizFields(s)")]
    opener = js[js.index("function openMarks(key)"):js.index("// ------------------------------------------------------------------ Updates")]
    assert "c.midterm" not in sheet and "c.midterm" not in opener and js.count('post("/api/marks"') == 3
    # half a coursework is asked again, and an unchanged one is not sent (quizzes alone keep a detailed syllabus)
    assert "empty(s.got) !== empty(s.out_of)" in sheet and "String(s.got) !== String(s.got0)" in sheet and "got0:" in opener
    assert "const base = c.coursework;" in js and "const base = c && c.coursework;" in js
    # the midterm you type has fields of its own, sent as "midterm" and never as the coursework
    assert "...midtermFields(c)" in opener and "Object.assign(s, midtermFields(c));" in sheet
    assert "payload.midterm = " in sheet and "got: Number(s.mid)" in sheet and "s.got = s.mid" not in sheet


def test_every_text_the_app_asks_for_exists_in_both_languages():
    """A key missing from the strings shows as itself ("needNote" under Change marks did, in both languages).
    Every t("key") and infoButton("key") of the app has its English and Arabic text."""
    import re
    import shutil
    import subprocess
    js = app_js().replace("\r\n", "\n")
    start = js.index("const STRINGS = ") + len("const STRINGS = ")
    table = js[start:js.index("\n};\n", start) + 2]
    used = set(re.findall(r'\bt\("([A-Za-z0-9_]+)"[),]', js)) | {k + "Info" for k in re.findall(r'infoButton\("([A-Za-z0-9_]+)"\)', js)}
    node = shutil.which("node")
    assert node, "node is needed to read the app's strings"
    program = f"const S = ({table});\nconst want = {sorted(used)!r};\n" + \
        'console.log(JSON.stringify(want.flatMap((k) => ["en", "ar"].filter((l) => !(k in S[l])).map((l) => l + ":" + k))));'
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]", done.stdout


def test_the_complicated_places_explain_themselves():
    """An "i" next to the parts a student has to work out: the GPA, this term's marks, a course's marks, absences,
    the record's terms, the attendance tables (each text in both languages: the key-scan test above)."""
    js = app_js()
    for key in ("gpaNow", "termMarks", "marksSoFar", "everyCourse", "everyTerm", "attByCourse"):
        assert f'infoButton("{key}")' in js, key


def test_the_picture_tools_never_open_your_own_data():
    """readme_shots once imported the project's folders before the browser check's throw-away home was set, so the
    pictures showed the owner's own data and a test browser was paired as one of his devices. The tools import no
    project folder at their top, and the throw-away home refuses to start when the folders were already loaded."""
    import ast
    import subprocess
    import sys
    root = Path(__file__).resolve().parents[1] / "src" / "uninotifier" / "tools"
    for name in ("readme_shots.py", "web_smoke.py"):
        tree = ast.parse((root / name).read_text(encoding="utf-8"))
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        mods = [a.name for n in top for a in n.names if isinstance(n, ast.Import)] + \
               [f"{n.module}.{a.name}" for n in top if isinstance(n, ast.ImportFrom) for a in n.names]
        assert all(m in ("uninotifier.tools.web_smoke",) or not m.startswith("uninotifier") for m in mods), (name, mods)
    probe = ("import os, sys, tempfile\nos.environ['UNINOTIFIER_DATA'] = tempfile.mkdtemp()\n"
             "import uninotifier.paths\nfrom uninotifier.tools import web_smoke\n"
             "try:\n    web_smoke._home()\nexcept SystemExit as e:\n    print('refused', e)\n")
    done = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=120,
                          cwd=str(root.parents[2]), env={**os.environ, "PYTHONPATH": str(root.parents[1])})
    assert "refused" in done.stdout, done.stdout + done.stderr


def test_the_readme_phone_frame_shows_twelve_full_signal_and_a_full_battery():
    """The README's phone pictures: each screen in an iPhone frame with 12:00, the Dynamic Island, full signal and
    battery 100, as the owner asked."""
    from uninotifier.tools import readme_shots
    html = readme_shots.page_html([b"\x89PNG", b"\x89PNG"])
    assert html.count('class="phone"') == 2 and html.count("12:00") == 2 and html.count('class="island"') == 2
    assert html.count(">100</text>") == 2 and html.count("<rect x=\"15\" y=\"0\"") == 2
    assert "{phones}" not in html and "{w}" not in html


def test_e_learning_quizzes_count_once_and_a_twin_is_asked_about():
    """The quizzes the e-learning site marked (read by the check, nothing new asked of Moodle) show on the course and
    count in its parts. One with the same mark as a quiz you typed is asked about ("same quiz?") and not counted
    until you answer: same counts it once, different counts both. Clear marks takes the typed quizzes too."""
    import tempfile
    from uninotifier import gpa
    from uninotifier.web import actions, data
    saved = {"content": {
        "7-11": {"type": "quiz", "name": "Quiz 1", "course": "Invented Course", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=11"},
        "7-12": {"type": "quiz", "name": "Quiz 2", "course": "20261-Invented Course-AllSec-3-", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=12"},
        "7-13": {"type": "quiz", "name": "Not marked", "course": "Invented Course", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=13"},
        "8-14": {"type": "quiz", "name": "Other course", "course": "Another Course", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=14"},
        "7-15": {"type": "assign", "name": "Report", "course": "Invented Course", "url": "https://moodle.example.invalid/mod/assign/view.php?id=15"},
        "7-16": {"type": "quiz", "name": "Odd", "course": "Invented Course", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=16"}},
        "grades": {"quiz-11": {"grade": "8/10"}, "quiz-12": {"grade": "4.5/5"}, "quiz-14": {"grade": "3/5"},
                   "assign-15": {"grade": "9/10"}, "quiz-16": {"grade": "12/10"}}}
    online = data.online_quizzes(saved, "Invented Course")
    assert [(q["key"], q["got"], q["out_of"]) for q in online] == [("quiz-11", 8.0, 10.0), ("quiz-12", 4.5, 5.0)]

    course = gpa.new_course()
    gpa.set_coursework(course, 50.0, 60.0)
    course["midterm"] = {"got": 25.0, "out_of": 30.0}
    gpa.set_parts(course, False, [{"name": "In class", "got": 8, "out_of": 10}])
    parts = gpa.breakdown(course, online)
    assert [q["key"] for q in parts["ask"]] == ["quiz-11"] and parts["ask"][0]["typed"] == "In class"
    assert [q["key"] for q in parts["online"]] == ["quiz-12"]
    assert parts["participation"] == {"got": 12.5, "out_of": 15.0}, "the asked one is not counted yet"
    gpa.set_link(course, parts["ask"][0], "same")
    assert not gpa.breakdown(course, online)["ask"] and gpa.breakdown(course, online)["participation"] == {"got": 12.5, "out_of": 15.0}
    course["quizzes"][0]["got"] = 7.0                         # you corrected your typed mark: the old answer no longer holds
    parts = gpa.breakdown(course, online)
    assert [q["key"] for q in parts["online"]] == ["quiz-11", "quiz-12"] and not parts["ask"]
    course["quizzes"][0]["got"] = 8.0
    gpa.set_link(course, {"key": "quiz-11", "typed": "In class", "got": 8.0, "out_of": 10.0}, "separate")
    parts = gpa.breakdown(course, online)
    assert not parts["ask"] and [q["key"] for q in parts["online"]] == ["quiz-11", "quiz-12"]
    assert parts["participation"] == {"got": 4.5, "out_of": 5.0}
    assert gpa.breakdown(course, [{**online[0], "got": 9.0}])["online"][0]["got"] == 9.0, "a regraded quiz is counted anew"

    twins = gpa.new_course()                                  # two typed quizzes with one mark: paired one to one
    gpa.set_parts(twins, True, [{"name": "A", "got": 8, "out_of": 10}, {"name": "B", "got": 8, "out_of": 10}])
    asked = gpa.breakdown(twins, online[:1])["ask"]
    assert [q["typed"] for q in asked] == ["A"]
    gpa.set_link(twins, asked[0], "separate")                 # not A: then is it B?
    assert [q["typed"] for q in gpa.breakdown(twins, online[:1])["ask"]] == ["B"]
    gpa.set_link(twins, gpa.breakdown(twins, online[:1])["ask"][0], "same")
    assert not gpa.breakdown(twins, online[:1])["ask"] and not gpa.breakdown(twins, online[:1])["online"]
    one = gpa.new_course()                                    # one typed quiz cannot stand for two e-learning ones
    gpa.set_parts(one, True, [{"name": "A", "got": 8, "out_of": 10}])
    pair = [online[0], {**online[0], "key": "quiz-99", "name": "Quiz 9"}]
    assert len(gpa.breakdown(one, pair)["ask"]) == 1 and len(gpa.breakdown(one, pair)["online"]) == 1

    from test_web import _isolated_auth, _isolated_term
    with tempfile.TemporaryDirectory() as tmp:
        _isolated_auth(tmp)
        _isolated_term(tmp)
        state = gpa.load()
        state["courses"] = {"Invented Course": gpa.new_course()}
        gpa.save(state)
        real = data._saved_state
        data._saved_state = lambda: saved
        try:
            assert actions.marks({"course": "Invented Course", "quiz": {"key": "quiz-11", "answer": "same"}})[0] is False,                 "nothing to answer: no typed quiz has that mark"
            actions.marks({"course": "Invented Course", "parts": {"no_midterm": True, "quizzes": [{"name": "Mine", "got": 8, "out_of": 10}]}})
            assert actions.marks({"course": "Invented Course", "quiz": {"key": "quiz-11", "answer": "same"}}) == (True, "")
            assert gpa.load()["courses"]["Invented Course"]["quiz_links"]["quiz-11"]["typed"] == "Mine"
            for bad in ({"key": "quiz-14", "answer": "same"}, {"key": "quiz-13", "answer": "same"}, {"key": "quiz-11", "answer": "maybe"},
                        {"key": ["quiz-11"], "answer": "same"}, "quiz-11", None):
                done, problem = actions.marks({"course": "Invented Course", "quiz": bad})
                assert not done and problem, bad
        finally:
            data._saved_state = real
        assert gpa.load()["courses"]["Invented Course"]["quiz_links"]["quiz-11"]["answer"] == "same"
        actions.marks({"course": "Invented Course", "got": 40, "out_of": 60, "parts": {"no_midterm": True, "quizzes": [{"got": 5, "out_of": 10}]}})
        assert actions.marks({"course": "Invented Course", "clear": True}) == (True, "")
        cleared = gpa.load()["courses"]["Invented Course"]
        assert cleared["quizzes"] == [] and cleared["quiz_links"] == {} and gpa.coursework(cleared) is None,             "Clear marks takes the typed quizzes and their answers too"
    js = app_js()
    assert "function answerQuiz(course, key, answer)" in js and 'class: "note quiz-ask"' in js and "partsOnline" in js


def test_a_course_page_lists_the_tasks_moodle_names_under_its_long_course_name():
    """Moodle names a course "20261-Invented Course-AllSec-3-"; the timetable says "Invented Course". The course
    page's To do compared the two as they are and stayed empty for every real task."""
    from uninotifier.web import data
    assert data._course_matches("20261-Invented Course-AllSec-3-", "Invented Course")
    assert data._course_matches("Invented Course", "invented course")
    assert not data._course_matches("20261-Another Course-AllSec-3-", "Invented Course")
    source = Path(data.__file__).read_text(encoding="utf-8")
    assert 'for t in open_now if _course_matches(str(t["course"]), name)' in source


def test_quizzes_in_any_course_and_every_e_learning_quiz_opens():
    """Quizzes from the lecture can be typed for any course (part of participation), not only one without a
    midterm. Every quiz of the course on e-learning is listed, marked or not, and opens on Moodle. A coursework that
    is exactly the midterm (saved by the old Change marks) is pointed out."""
    from uninotifier import gpa
    from uninotifier.web import data
    saved = {"content": {
        "7-11": {"type": "quiz", "name": "Quiz 1", "course": "20261-Invented Course-AllSec-3-", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=11"},
        "7-12": {"type": "quiz", "name": "Quiz 2", "course": "Invented Course", "url": "javascript:alert(1)"}},
        "grades": {"quiz-11": {"grade": "8/10"}}}
    listed = data.course_quizzes(saved, "Invented Course")
    assert listed == [{"name": "Quiz 1", "url": "https://moodle.example.invalid/mod/quiz/view.php?id=11", "got": 8.0, "out_of": 10.0},
                      {"name": "Quiz 2", "url": None, "got": None, "out_of": None}], "never a link that is not https"
    course = gpa.new_course()
    gpa.set_coursework(course, 26.0, 30.0)
    course["midterm"] = {"got": 8.0, "out_of": 30.0}
    assert not gpa.breakdown(course)["suspect"]
    gpa.set_coursework(course, 8.0, 30.0)
    assert gpa.breakdown(course)["suspect"]
    js = app_js()
    assert "    quizFields(s)," in js and "s.no_midterm ? quizFields(s)" not in js and "quizzes };" in js
    assert 'sectionTitle(t("quizzesTitle"), infoButton("quizzesTitle"))' in js and "row({ href: safeUrl(q.url) }" in js
    assert "partsSuspect" in js


def test_the_best_mark_and_the_total_so_far_count_every_quiz():
    """The owner's case: a 2 / 5 quiz on e-learning left "Best you can still reach: 100". Every part with a mark
    lowers it, typed or from e-learning, and the course list adds the parts up: midterm 28/30 and a quiz 2/5 are
    30/35, the best then 95. Once the site's coursework is typed it is the one used."""
    from uninotifier import gpa
    quiz = [{"key": "quiz-1", "name": "Quiz 1", "got": 2.0, "out_of": 5.0}]
    course = gpa.new_course()
    assert gpa.ceiling(course, quiz) == 97.0 and gpa.breakdown(course, quiz)["sofar"] == {"got": 2.0, "out_of": 5.0}
    course["midterm"] = {"got": 28.0, "out_of": 30.0}
    assert gpa.ceiling(course, quiz) == 95.0 and gpa.breakdown(course, quiz)["sofar"] == {"got": 30.0, "out_of": 35.0}
    gpa.set_parts(course, False, [{"name": "In class", "got": 4, "out_of": 5}])
    assert gpa.ceiling(course, quiz) == 94.0, "a typed quiz counts the same way"
    gpa.set_coursework(course, 40.0, 60.0)
    assert gpa.ceiling(course, quiz) == 80.0 and gpa.breakdown(course, quiz)["sofar"] == {"got": 40.0, "out_of": 60.0}
    js = app_js()
    assert js.count("m.parts && m.parts.sofar") == 1 and "c.parts && c.parts.sofar" in js


def test_a_review_of_the_smoother_app_found_these_and_each_holds():
    """A sign-in notification tapped on the screen you are on still looks for the code; a screen still missing its
    data is read again when its tab is tapped; your photo and timetable leave the device with you; a list closed
    while a redraw comes stays closed; an option is never registered by number while the options are read anew."""
    from uninotifier.web import register
    js = app_js()
    route = js[js.index("function route()"):js.index("app.tab = name;", js.index("function route()"))]
    assert "!app.wantCode && !app.wantSignin" in route and ".needs.every(" in route and "settled &&" in route
    drop = js[js.index("function dropSaved()"):js.index("}", js.index("function dropSaved()") + 60)]
    assert 'store.del("pic:" + name)' in drop and "delete pictures[name]" in drop
    assert "app.paired = false; dropSaved();" in js[js.index("function freshPicture("):]
    fold = js[js.index("function foldAway("):js.index("const done", js.index("function foldAway("))]
    assert "listsLeft.set(listKey(el), false)" in fold, "closed at the tap, not after the fold"
    old = js[js.index("function regOptionCardOld"):js.index("function ", js.index("function regOptionCardOld") + 10)]
    assert "reg.busy" not in old and "regBusy()" in old
    keep = register._state["looking"]
    register._state["looking"] = True
    try:
        _none, error = register._use({"option": 0})
        assert error and "reading the portal again" in error
    finally:
        register._state["looking"] = keep
    assert 'leftAfterNext: "{n} left after next term"' in js and 'countOf(after, "hour")' in js, "never 1 hours"
    assert 'countOf(days.length, "lecture")' in js and 'lecture: ["محاضرة", "محاضرتين", "محاضرات"]' in js, "never 1 lectures"
    week = js[js.index("function regWeekEditor("):js.index("return card(", js.index("function regWeekEditor("))]
    assert "meets.has(day)" in week, "a day no section meets on takes no room from the others"


def test_a_look_over_every_screen_found_these_and_each_holds():
    """Every screen drawn on a phone in both languages: a fraction reads left to right on the Arabic app too (an
    Arabic page showed "5 / 1" absences); a transcript with no terms says so instead of an empty card; the GPA's (i)
    sits beside its label; Register's course rows keep room for the name; Now, New and Changes show four days on a
    phone; the free-time row has room for its times; a pressed row answers while pressed; bars fill as a screen opens."""
    from support import app_css
    js, css = app_js(), app_css()
    assert "function frac(" in js and "\\u2066${got} / ${of}\\u2069" in js
    assert "frac(a.count, a.allowed)" in js and "frac(num(x.got), num(x.out_of))" in js
    assert "rows.length ? card(" in js and 't("noTermsYet")' in js and "noTermsYet:" in js
    assert ".card.summary .label { flex-direction: row;" in css
    assert ".rb-tags { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; flex: 0 1 auto; max-width: 46%; }" in css
    assert ".week-table.compare:not(.edit) { width: 100%; }" in css
    assert "repeat(2, minmax(76px, 1fr))" in css
    assert "a.row:active, button.row-btn:active, .course-row:active" in css
    assert ".enter .bar i { animation: grow-in" in css and '[dir="rtl"] .enter .bar i' in css
    assert js.count('h("b", { class: "num", dir: "ltr" }') >= 2, "hours done read 90 / 120 on the Arabic app too"
    assert 'addEventListener("touchstart", () => {}, { passive: true })' in js, "iOS shows :active only then"


def test_the_iphone_answers_every_tap_delete_asks_in_the_app_and_a_reminder_from_an_update_is_short():
    """On the owner's iPhone the app stopped answering: leaving a long screen (Courses, Week, Marks) through the
    browser's View Transitions crashed Safari's engine, the page reloaded at once and taps seemed lost. The app now
    changes screens itself on every phone and computer; news on the screen you look at simply shows. Delete asked
    in the browser's grey box: it asks in the app's own sheet now, naming the reminder. A reminder made from an
    update holds all of it (the owner asked: a cut start said nothing). (web_smoke walks the iPhone.)"""
    import json
    import shutil
    import subprocess
    js = app_js()
    assert "startViewTransition" not in js, "the browser's own screen change is never used"
    assert "renderSoft" not in js, "news on the screen you look at: no fade from nothing"
    swap = js[js.index("function arrive("):js.index("function turn(")]
    assert "skipStagger = true" in swap and "finally { skipStagger = false; }" in swap
    for box in ("confirm(", "alert(", "prompt("):
        assert f" {box}" not in js and f"({box}" not in js and f"!{box}" not in js, f"the browser's own box: {box}"
    asked = js[js.index("function sheetAsk("):js.index("function sheetLimit(")]
    assert 'class: "btn danger-btn sure", onClick: yes' in asked and 'onClick: closeSheet, text: t("cancel")' in asked
    assert 's.kind === "ask" ? sheetAsk(s)' in js
    assert 'openSheet({ kind: "ask", title: t("deleteConfirm"), yesText: t("delete"),' in js
    assert 'yes: () => reminderAction({ action: "delete", id: r.id }, t("deleted"))' in js
    assert '"#sheet .ask .btn:not(.danger-btn)"' in js, "a question before a delete: the keyboard lands on Cancel"
    note = js[js.index("function feedReminderNote("):js.index("function feedCard(")]
    program = ('const app = {tasks: {note_limit: 60}}; const feedTitle = (e) => e.title;\n' + note + "console.log(JSON.stringify(["
               "feedReminderNote({title: 'New Moodle Message', text: 'From: Dr\\nHello\\n\u2501\u2501\\nbring your ID'}),"
               "feedReminderNote({title: 'New File', text: ''}),"
               "feedReminderNote({title: 'Long', text: 'x'.repeat(100)})]));")
    done = subprocess.run([shutil.which("node"), "-"], input=program, capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    whole, bare, long = json.loads(done.stdout)
    assert whole == "New Moodle Message\nFrom: Dr\nHello\nbring your ID" and bare == "New File", (whole, bare)
    assert len(long) == 60 and long.endswith("\u2026"), "cut only at the note's own limit"
    body = js[js.index("function reminderBody("):js.index("function viewReminders(")]
    assert "clampedText(" in body and "reminderBody(r)" in js[js.index("function viewReminders("):], "the whole note can be read there"


def test_a_tap_through_every_screen_found_these_and_each_holds():
    """Pressed one by one: Need started from the midterm while Grades showed the coursework; a page that left before
    its answer was sent was reported as a failure of the app; a reminder too far ahead was refused without saying
    how far is allowed; an already secured target showed an average made of zeros on every final, and a headline
    said each course needs the same mark while the table below asked more of some; a few toasts were English on the
    Arabic app."""
    import json
    import shutil
    import subprocess
    from uninotifier import failsafe, gpa
    from uninotifier.web import actions, server
    js = app_js()
    node = shutil.which("node")
    assert node
    parts = "".join(js[js.index(f"function {name}("):].split("\n}\n", 1)[0] + "\n}\n" for name in ("needBase", "gpaVaries"))
    calls = ("[needBase({ parts: { sofar: 41 }, coursework: 30, midterm: 20 }), needBase({ coursework: 30, midterm: 20 }),"
             " needBase({ midterm: 20 }), needBase({}), needBase(null),"
             " gpaVaries({ each: { A: 72, B: 72 } }), gpaVaries({ each: { A: 58, B: 81.5 } }), gpaVaries({})]")
    done = subprocess.run([node, "-"], input=parts + f"console.log(JSON.stringify({calls}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [41, 30, 20, None, None, False, True, False]
    assert js.count("needBase(c)") >= 2 and 't(gpaVaries(r) ? "eachVaries" : "eachNeeds"' in js

    class Gone:
        def write(self, body):
            raise ConnectionAbortedError("the page left")
    handler = object.__new__(server.Handler)
    handler.wfile, handler.close_connection = Gone(), False
    handler.command, handler._secure = "GET", lambda: False
    handler.send_response = handler.send_header = lambda *a, **k: None
    handler.end_headers = lambda: None
    reported, real = [], failsafe.report
    failsafe.report = lambda *a, **k: reported.append(a)
    try:
        handler._send(200, b"{}")
        assert handler.close_connection is True, "a page that left"
        handler.close_connection, Gone.write = False, lambda self, body: (_ for _ in ()).throw(TimeoutError("slow"))
        handler._send(200, b"{}")
    finally:
        failsafe.report = real
    assert handler.close_connection is True and not reported, "a page that left (or stopped reading) is no failure of the app"

    now = time.time()
    assert actions.reminder({"action": "add", "note": "x", "due": now - 5})[1] == "Pick a time in the future."
    far = actions.reminder({"action": "add", "note": "x", "due": now + actions.MAX_AHEAD + 60})[1]
    assert far == f"Pick a time within the next {actions.MAX_AHEAD // 86400} days.", far
    assert "const REMINDER_DAYS = 400;" in js and actions.MAX_AHEAD // 86400 == 400, "the picker and the server agree"

    courses = {"A": {"hours": 3, "grade": 90}, "B": {"hours": 3}}
    secured = gpa.plan(courses, 40, "semester")
    assert secured["status"] == "secured" and secured["semester"] is None and secured["cgpa"] is None
    assert gpa.plan(courses, 80, "semester")["semester"] is not None, "a target still to reach keeps its pace"
    for key in ("pickSooner", "quizFill", "markPair", "typeTarget", "eachVaries"):
        assert js.count(f"{key}:") >= 2 and f'"{key}"' in js, key


def test_the_real_record_and_moodle_read_through_the_app_found_these_and_each_holds():
    """Read against the portal and Moodle themselves: Attendance said "a course is close" over a course already past
    its limit; Me said "57 / 133 hours done · 58 left" where 58 is what is left after this term (133 - 57 is 76)."""
    import json
    import shutil
    import subprocess
    js = app_js()
    node = shutil.which("node")
    assert node
    part = js[js.index("function attendanceHead("):].split("\n}\n", 1)[0] + "\n}\n"
    ok, last, limit, over = ({"count": c, "state": s} for c, s in ((1, "ok"), (4, "last"), (5, "limit"), (7, "deprived")))
    calls = [[ok], [ok, ok], [ok, last], [ok, limit, over], [over, over], [over, over, over, limit]]
    done = subprocess.run([node, "-"], input=part + f"console.log(JSON.stringify({json.dumps(calls)}.map(attendanceHead)));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [
        ["attendanceSum1", {"n": 1}], ["attendanceSum", {"n": 2}], ["attendanceClose", {"n": 5}],
        ["attendanceOver1", {"n": 13, "k": 1}], ["attendanceOver2", {"n": 14, "k": 2}],
        ["attendanceOver", {"n": 26, "k": 3}]]
    for key in ("attendanceOver1", "attendanceOver2", "attendanceOver", "hoursDoneAfter"):
        assert js.count(f"{key}:") == 2, key
    assert 't(deg.term > 0 ? "hoursDoneAfter" : "hoursDone"' in js and 't(deg.term > 0 ? "hoursLeftAfter" : "hoursLeft"' in js
    assert "planSub" not in js, "the line that said 'next term' for what is left after this one"

    # the Arabic app said "Room 9147": the timetable's own short form is put in the app's language
    part = js[js.index("function modeText("):].split("\n}\n", 1)[0] + "\n}\n"
    words = "const t = (k) => ({ roomWord: 'قاعة', onCampus: 'بالجامعة', online: 'أونلاين', activity: 'نشاط' })[k];"
    calls = ("[modeText('In-Person', 'Room 9147'), modeText('Blended', 'Room م9135'), modeText('Online', 'Room 1'),"
             " modeText('In-Person', ''), modeText('In-Person', 349)]")
    done = subprocess.run([node, "-"], input=words + part + f"console.log(JSON.stringify({calls}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == ["قاعة 9147", "قاعة م9135", "أونلاين", "بالجامعة", "349"]
    assert js.count("roomWord:") == 2


def test_less_motion_stops_every_animation_also_on_drawn_parts():
    """Less motion (Settings, or the phone's own setting) stops every animation and transition. The rule named
    `::before` but not `::after`, so the light on the tab bar's lens still faded in; both are covered now."""
    css = (Path(__file__).resolve().parents[1] / "src" / "uninotifier" / "web" / "static" / "css"
           / "60-sheets-motion.css").read_text(encoding="utf-8")
    assert ('[data-motion="reduce"] *, [data-motion="reduce"] *::before, [data-motion="reduce"] *::after '
            '{ animation: none !important; transition: none !important; }') in css
    assert ("@media (prefers-reduced-motion: reduce) { *, *::before, *::after "
            "{ animation: none !important; transition: none !important; } }") in css


def test_a_week_in_an_update_fits_its_card_or_shows_there_is_more_and_its_title_ends_cleanly():
    """A two-day week in an update ("Your schedule is already the best one possible:") was wider than its card on a
    phone: every day kept 92 px, so the last name was cut at the edge with nothing saying the table scrolls. Three days
    or fewer now fit (the names wrap); a longer week scrolls with a shade on the edge that has more. And the title no
    longer ends in the colon that led into the table."""
    from uninotifier import feed
    js = app_js()
    week = js[js.index("function weekTable("):]
    week = week[:week.index("\nfunction ", 1)]
    assert '"week-table" + (body[0].length <= 4 ? " fit" : "")' in week
    css = (Path(__file__).resolve().parents[1] / "src" / "uninotifier" / "web" / "static" / "css"
           / "70-register.css").read_text(encoding="utf-8")
    assert ".week-table.fit { width: 100%; }" in css and ".week-table.fit td { min-width: 0; max-width: none; }" in css
    wrap = css[css.index(".week-wrap {"):]
    wrap = wrap[:wrap.index("}")]
    assert "no-repeat local" in wrap and "no-repeat scroll" in wrap and "overflow-x: auto" in wrap
    assert feed.split("🗓️ *Your schedule is already the best one possible:*\n| Time | Sun |\n| 9:30 | A |") == \
        ("Your schedule is already the best one possible", "| Time | Sun |\n| 9:30 | A |")
    assert feed.split("Ratio 3:2")[0] == "Ratio 3:2", "a colon inside the line stays"


def test_the_register_tabs_stick_below_the_phones_clock_not_under_it():
    """The Register tabs stick on top while the page scrolls. They stuck 8 px from the very top, which in a phone's own
    app window is under the clock and battery; they now stick 8 px below that edge, and a card scrolled to stops
    below them there too. The strip that hides what scrolls by stays 8 px right above them: as tall as the clock's
    edge it covered the page's title before the tabs stuck (the clock's edge has the page's own blurred strip)."""
    css = (Path(__file__).resolve().parents[1] / "src" / "uninotifier" / "web" / "static" / "css"
           / "70-register.css").read_text(encoding="utf-8")
    tabs = css[css.index(".reg-tabs {"):]
    assert tabs[:tabs.index("}")].count("top: calc(env(safe-area-inset-top) + 8px)") == 1
    strip = css[css.index(".reg-tabs::before {"):]
    strip = strip[:strip.index("}")]
    assert "bottom: 100%; height: 8px;" in strip and "safe-area" not in strip
    assert ".reg-notes, .reg-option { scroll-margin-top: calc(env(safe-area-inset-top) + 72px); }" in css


def test_absences_are_green_while_allowed_orange_when_none_is_left_red_over():
    """One absence left is still allowed: green. None left: orange. Over the limit: red."""
    from support import app_css
    from uninotifier import attendance
    assert "no absences left" in attendance.state_text({"state": "limit", "left": 0})       # the words say it too
    assert "Deprived" in attendance.state_text({"state": "deprived", "left": 0})
    css, script = app_css(), app_js()
    assert "state-last" not in css, "one left looks like any allowed one"
    assert ".card.absence-card.state-limit { background: var(--amber-soft); color: var(--amber-ink); }" in css
    assert ".state-limit .cells i.used { background: var(--amber); }" in css
    assert ".abs-row.state-limit .count, .abs-row.state-limit .sub { color: var(--amber-ink); }" in css
    assert ".abs-row.state-deprived .count, .abs-row.state-deprived .sub { color: var(--danger); }" in css
    assert 'if (a && a.state === "limit") return "amber";' in script
    assert 'a.state === "deprived" ? "danger" : a.state === "limit" ? "amber" : ""' in script


def test_a_change_of_screen_answers_the_tap_at_once_and_slides_nothing_on_a_phone():
    """The owner: on the phone the whole app slid in from the side at every tap; with the slide gone it still felt slow,
    since the old screen faded out first and an empty beat came before the new one. The new screen is now there at the
    tap and settles from faint, never from blank: on a phone it only fades, beside a computer's sidebar it also settles a
    few pixels. With motion reduced or the app hidden it is simply drawn."""
    import json
    import shutil
    import subprocess
    import re
    from support import app_css
    js, css = app_js(), app_css()
    assert "view-transition" not in css and "--vt-x" not in css + js
    assert ".enter { animation: fade .12s ease-out both; }" in css, "a screen's first showing: no card rises one by one"
    assert "navPending" not in js, "nothing waits for the old screen to leave"
    pieces = (js[js.index("const DESK_EASE"):js.index("function turn(")]
              + js[js.index("function moveTo("):js.index("function parseHash(")])
    program = """
const log = [];
let skipStagger = false, phone = true, less = false;
const phoneBar = () => phone, lessMotion = () => less;
const animate = (frames, timing) => { log.push([frames, timing]); return {}; };
const part = (name) => ({ matches: () => name === "title", querySelector: () => null, animate });
const main = { animate, getAnimations: () => [], querySelector: () => ({ children: [part("title"), part("card")] }),
  children: [] };
const document = { hidden: false, getElementById: () => main };
""" + pieces + """
const run = () => { log.length = 0; let shown = 0; moveTo(() => { shown++; }); return { shown, moves: log.slice() }; };
const out = { phone: run() };
phone = false; out.computer = run();
less = true; out.less = run();
less = false; document.hidden = true; out.hidden = run();
console.log(JSON.stringify(out));
"""
    done = subprocess.run([shutil.which("node"), "-"], input=program, capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert [run["shown"] for run in out.values()] == [1, 1, 1, 1], "every change shows the new screen before anything moves"
    (frames, timing), = out["phone"]["moves"]
    assert all(set(frame) == {"opacity"} for frame in frames) and frames[0]["opacity"] >= .3, out["phone"]
    assert timing["duration"] <= 130 and not timing.get("delay")
    moves = out["computer"]["moves"]
    assert len(moves) == 2
    for frames, timing in moves:
        assert frames[0]["opacity"] >= .3 and timing["duration"] <= 220 and not timing.get("delay"), (frames, timing)
        risen = re.findall(r"-?\d+", frames[0].get("transform", ""))
        assert "translateX" not in frames[0].get("transform", "") and all(abs(int(px)) <= 8 for px in risen), frames[0]
    assert not out["less"]["moves"] and not out["hidden"]["moves"]


def test_nothing_in_the_app_takes_long_to_move():
    """The owner: the motion felt slow. Every movement that answers a tap, waits included, is over in about a third of a
    second (the spinner and the dot that pulses are not answers to a tap)."""
    import re
    from support import app_css
    js, css = app_js(), app_css()
    assert max(int(ms) for ms in re.findall(r"duration: (\d+)", js)) <= 320

    def seconds(rule):
        return [float(n) / (1000 if unit == "ms" else 1) for n, unit in re.findall(r"(?<![\w.])(\d*\.?\d+)(ms|s)\b", rule)]

    rules = [r for r in re.findall(r"(?:animation|transition)[\w-]*:[^;}]+", css) if not re.search(r"\b(spin|pulse)\b", r)]
    slow = [rule for rule in rules if any(t > .35 for t in seconds(rule))]
    assert not slow, slow
    waits = [t for rule in rules if rule.startswith("animation-delay") for t in seconds(rule)]
    assert waits and max(waits) <= .12, "a part that waits its turn waits a moment, never longer"


def test_narrow_and_arabic_screens_keep_their_parts_tidy():
    """Found on an Arabic and an English phone: the friend look-up's five tabs broke into two rows, a reminder's title
    was squeezed beside its three buttons, a mark broke in two ("8 /" then "10"), the bullet of an English line hung
    off the far side of an Arabic list, the 4-point average sat away from its figure, a device's details were cut and
    the last Updates filter was off the screen. (web_smoke measures the screens.)"""
    from support import app_css
    js, css = app_js(), app_css()
    assert 'tabs.classList.add("fit")' in js
    assert ".seg.fit { flex-wrap: nowrap; overflow-x: auto;" in css and ".seg.fit > * { flex: 1 0 auto; padding: 0 5px; }" in css
    assert ".reminder-row { flex-wrap: wrap; row-gap: 6px; }" in css and ".reminder-row .body { min-width: 160px; }" in css
    assert ".line.kv > .num { flex-shrink: 0; white-space: nowrap; }" in css
    assert 'li[dir="auto"] { direction: inherit; unicode-bidi: plaintext; }' in css
    assert '[dir="rtl"] .four { text-align: right; }' in css
    assert "white-space: nowrap" not in css[css.index(".facts dd"):].split("}")[0]
    assert ".chips.filters .chip { padding: 0 11px; }" in css
    assert ".reg-secs-head .seg > * { white-space: nowrap; }" in css, "a course's sections switch keeps each word whole"
    assert "@media (max-width: 379px) { .chips.filters { gap: 4px; } .chips.filters .chip { padding: 0 9px; } }" in css
    assert "@media (max-width: 379px) { .seg.fit > * { padding: 0 2px; } }" in css
    assert "@media (max-width: 339px) { .seg.fit > * { font-size: 11.5px; } }" in css


def test_every_app_picture_in_the_readme_comes_from_the_tool_that_makes_them():
    """The wide-screen picture was taken by hand, so it still showed the old sidebar weeks after the redesign."""
    import re
    from uninotifier import paths
    from uninotifier.tools import readme_shots
    shown = set(re.findall(r"docs/images/(preview-app-[\w-]+\.png)", (paths.ROOT / "README.md").read_text(encoding="utf-8")))
    assert shown == {name for name, _steps in readme_shots.ROWS} | {readme_shots.DESKTOP}


def test_on_a_computer_the_sidebar_stays_still_and_every_screen_starts_at_one_edge():
    """On a computer a change of screen was a picture of the whole window: the sidebar showed twice, one screen lay
    over the other, and names floated across the sidebar. Titles jumped between screens (a scroll bar, a Back link,
    a page centred on its own), and Me was only reachable through those links. Then cards rose one by one, which read
    as the page loading again. (web_smoke walks it in a window.)"""
    from support import app_css
    js, css = app_js(), app_css()
    assert "nav-pill" not in css and "html { scrollbar-gutter: stable; }" in css
    assert "html:has(body.sheet-open) { background: linear-gradient(var(--scrim), var(--scrim)), var(--bg); }" in css
    assert 'h("a", { href: "#me", class: "desk-only nav-me"' in js and "DESK_GROUPS.flatMap(" in js
    assert ".nav a.desk-only[aria-current=\"page\"]" in css and "placeMark" not in js, "the row is marked: nothing slides"
    assert "!skipStagger && phoneBar();" in js, "no card rises beside a sidebar"
    move = js[js.index("function moveTo("):js.index("function parseHash(")]
    assert "lessMotion() || document.hidden" in move and "arrive(show);" in move
    assert "function easeIn(parts, elapsed)" in js and "function turn(change, control)" in js
    assert 'a.id === "arrive"' in js, "a screen drawn again while it settles goes on settling"
    assert 'el.matches(".reg-save") || el.querySelector(".reg-save") ? 0' in js, "a fixed bar never travels"
    assert "background: var(--surface); color: var(--ink);" in css and "--rail" not in css, "the sidebar wears the theme"
    assert ".seg.phone-switch { display: none; }" in css, "no switch repeats the sidebar"
    head = js[js.index("function pageHead("):js.index("function iconButton(")]
    assert 'const listed = !phoneBar() && (DESK.includes(app.tab) || app.tab === "settings");' in head
    assert "const back = r.back && !listed ?" in head
    assert ".page.narrow.single > * { max-width: 880px; }" in css and ".page.narrow > .card.entry { max-width: 560px; }" in css
    assert 'return h("div", { class: "page narrow single" }, head, filters,' in js, "Updates is one list: one column"
    assert 't(blockedHere() ? "pushBlockedHere" : "pushBlocked")' in js
    assert '!(/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)' in js, "an iPad is not told about an address bar"
    assert "app.error ? null : h(\"div\", { class: \"desk-only status\" }" in js
    assert 'html[dir="rtl"]:has(#nav:not([hidden]):not(:empty))' in css and "overflow-wrap: anywhere" in css


def _answer_templates(path: Path):
    """Every sentence the module can answer the app with, `{}` for what changes: text that starts like a sentence and
    ends like one, outside docstrings, log lines and reports to the owner."""
    tree = ast.parse(path.read_text(encoding="utf-8"))

    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = text(node.left), text(node.right)
            if left is not None or right is not None:
                return ("{}" if left is None else left) + ("{}" if right is None else right)
        return None

    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in (
                "info", "warning", "error", "exception", "debug", "bug", "report", "compile", "sub", "search", "match"):
            skip.update(id(n) for n in ast.walk(node))
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module)) and node.body and isinstance(node.body[0], ast.Expr):
            skip.add(id(node.body[0].value))
    for node in ast.walk(tree):
        said = None if id(node) in skip else text(node)
        if said is None:
            continue
        if isinstance(node, (ast.JoinedStr, ast.BinOp)):
            skip.update(id(n) for n in ast.walk(node))
        if re.match(r'^[A-Z{“"]', said) and " " in said and re.search(r"[.?!]\s*$", said):
            yield said


def test_an_arabic_app_is_answered_in_arabic():
    """Why something was not done came back in English to an app shown in Arabic. The app says its language and the
    server answers in it; every message of the modules that answer the app is listed."""
    from uninotifier.web import arabic

    package = Path(arabic.__file__).parents[1]
    said = {message for name in ("web/server.py", "web/actions.py", "web/auth.py", "web/push.py", "web/register.py",
                                 "web/guest.py", "reminders.py", "gpa.py", "bot/settings_flow.py")
            for message in _answer_templates(package / name)}
    assert len(said) > 100, "the messages were found"
    missing = sorted(said - set(arabic.MESSAGES))
    assert not missing, ("add the Arabic of these to web/arabic.py", missing)
    for english, translated in arabic.MESSAGES.items():
        assert english.count("{}") == translated.count("{}"), english
        assert re.search("[\u0600-\u06ff]", translated), english
    assert arabic.arabic("Keep it under 200 characters.") == "خليه أقل من 200 حرف."
    assert arabic.arabic("Pick a target between 1 and 100.") == arabic.MESSAGES["Pick a target between 1 and 100."]
    assert arabic.arabic("Something new.") == "Something new."
    # a reason inside a message is told in Arabic too, and so are the two plain words of a failed request
    english = [
        "Reading your record needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env).",
        "Auto Check-In needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD) to know your online days.",
        "unavailable", "too large", "it is not open to you.",
        "No lab section of X fits with section 2 and the courses you hold.",
        "Choose your courses first (the goal lists no courses).",
        "That does not work: the longest wait must be between 0 (no breaks) and 600 minutes",
        "That week breaks a rule you made a must (you would come 4 days, more than 3). Change it in My choices first.",
        "That week breaks a rule you made a must (Sun has a 3:00 wait, more than 1:00). Change it in My choices first.",
        "That week breaks a rule you made a must (Sun has a 1:00 break, and you asked for no breaks). Change it in My choices first.",
        "That week breaks a rule you made a must (the longest wait). Change it in My choices first.",
    ]
    reasons = ["it is on Sun, a day you never come", "it is on Mon, a day you made a must to skip",
               "it starts 8:00, before 9:30, a must of yours", "it ends 17:00, after 15:00, a must of yours",
               "its lab starts 8:00, before 9:00, the earliest you want a lab",
               "its lab ends 17:00, after 16:00, the latest you want a lab", "it takes Tue 9:00-10:00, a time you keep free",
               "it is taught by X, a teacher you made a must to avoid"]
    english += [f"Section 2 breaks a rule you made a must ({why}). Change it in My choices first." for why in reasons]
    for message in english:
        left = re.sub(r"PORTAL_\w+|\.env|\bX\b", "", arabic.arabic(message))
        assert re.search("[\u0600-\u06ff]", left) and not re.search("[A-Za-z]{2}", left), (message, left)
    strings = (package / "web" / "static" / "js" / "30-data.js").read_text(encoding="utf-8")
    assert strings.count('"X-Language": prefs.lang') == 2, "the app says which language it shows, asking and telling"

    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        web = _Server()
        try:
            status, headers, _ = web.pair(auth.new_pairing())
            cookie = headers["set-cookie"].split(";")[0]
            sent = {**web.origin, "Cookie": cookie, "Content-Type": "application/json"}

            def answer(**extra):
                code, _, body = web.ask("POST", "/api/devices", headers={**sent, **extra}, body=b'{"action": "nope"}')
                return code, json.loads(body)["error"]

            assert answer() == (400, "Unknown action.")
            assert answer(**{"X-Language": "ar"}) == (400, arabic.MESSAGES["Unknown action."])
            from uninotifier.web import data
            keep_record, data.record = data.record, lambda: {"reading": {"done": 1, "error": "the portal could not be read"}}
            try:
                code, _, body = web.ask("GET", "/api/record", headers={"Cookie": cookie, "X-Language": "ar"})
                assert code == 200 and json.loads(body)["reading"]["error"] == arabic.MESSAGES["the portal could not be read"]
            finally:
                data.record = keep_record
        finally:
            web.close()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)
