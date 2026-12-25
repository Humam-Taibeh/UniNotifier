"""The registration portal in the browser: the sign-in (the verification code, refusals, maintenance, the time
limit), how a section's page is opened and read, and the guest command that signs in with a friend's login."""

import support          # the throw-away home and the network guard, also when this file runs on its own


class _SignInPage:
    """The portal's sign-in form, just enough for portal.login. After the password it signs in, or opens the
    verification dialog (closed by `good_code`), or shows `error` in a growl, or (stuck) does nothing at all.
    wait_for_timeout moves `clock`, so the two-minute limit and the code's settle time pass at once."""

    FORM_PASSWORD = '#lognForm input[type="password"]'
    DIALOG = "#lognForm .ui-dialog"

    def __init__(self, clock, needs_code=False, good_code=None, error="", stuck=False):
        self.clock, self.needs_code, self.good_code, self.error, self.stuck = clock, needs_code, good_code, error, stuck
        self.typed, self.codes, self.url = {}, [], "about:blank"
        self.submitted = self.dialog = self.signed_in = False

    def goto(self, url, wait_until=None, timeout=None):
        self.url = url

    def title(self):
        return "Login"

    def inner_text(self, selector, timeout=None):
        return "تسجيل الدخول"

    def screenshot(self, type="png", timeout=None, **kwargs):
        return b"PNG"

    def wait_for_timeout(self, ms):
        self.clock.now += ms / 1000

    def wait_for_load_state(self, *args, **kwargs):
        pass

    def locator(self, selector):
        return _SignInLocator(self, selector)

    def press(self, selector):
        if selector == '#lognForm >> button[type="submit"]':
            self.submitted = True
            self.dialog = self.needs_code
            self.signed_in = not (self.needs_code or self.error or self.stuck)
        elif selector == f"{self.DIALOG} >> button":
            self.codes.append(self.typed[f'{self.DIALOG} >> input[type="password"], input[type="text"]'])
            if self.codes[-1] == self.good_code:
                self.dialog, self.signed_in = False, True


class _SignInLocator:
    def __init__(self, page, selector):
        self.page, self.selector = page, selector
        self.first = self.last = self

    def locator(self, selector):
        return _SignInLocator(self.page, f"{self.selector} >> {selector}")

    def count(self):
        if self.selector == _SignInPage.FORM_PASSWORD:
            return 0 if self.page.signed_in else 1
        if self.selector == _SignInPage.DIALOG:
            return int(self.page.dialog)
        return 1

    def is_visible(self):
        return True

    def fill(self, value):
        self.page.typed[self.selector] = value

    def click(self, timeout=None):
        self.page.press(self.selector)

    def all_inner_texts(self):
        return [self.page.error] if self.page.error and self.page.submitted else []


def test_the_portal_sign_in_relays_the_code_and_gives_up_cleanly():
    """The sign-in fills the form, relays the verification code through ask_code (told when the last one was
    refused), stops after three refused codes or when no code comes, turns the portal's own error into English,
    tells maintenance apart from a refusal, and gives up after two minutes. The password and the code never
    appear in what the user is told."""
    from uninotifier import maintenance, portal

    class Clock:
        now = 1000.0

        def monotonic(self):
            return self.now

        def time(self):
            return self.now

    secret, code = "made-up-pass#1", "424242"
    keep_time = portal.time
    portal.time = clock = Clock()
    asked_at = []                                   # the clock at every ask, in every case
    try:
        def ask(answers):
            asked = []

            def ask_code(attempt, rejected):
                asked.append((attempt, rejected))
                asked_at.append(clock.now)
                return answers[min(attempt, len(answers) - 1)]
            return ask_code, asked

        def refusal(page, ask_code, kind):
            try:
                portal.login(page, "209900001", secret, ask_code)
            except kind as raised:
                assert secret not in str(raised) and code not in str(raised), raised
                return raised
            raise AssertionError(f"{kind.__name__} was expected")

        # no code asked: the form is filled, nothing is relayed
        page = _SignInPage(clock)
        ask_code, asked = ask([None])
        portal.login(page, "209900001", secret, ask_code)
        assert page.signed_in and asked == [] and page.url == portal.LOGIN_URL
        assert page.typed['#lognForm >> input[type="text"]'] == "209900001"
        assert page.typed['#lognForm >> input[type="password"]'] == secret

        # a code is asked for: a wrong one, then the right one; the second ask says the first was refused
        page = _SignInPage(clock, needs_code=True, good_code=code)
        ask_code, asked = ask(["111111", code])
        portal.login(page, "209900001", secret, ask_code)
        assert page.signed_in and page.codes == ["111111", code] and asked == [(0, False), (1, True)]

        # three refused codes: no fourth try
        page = _SignInPage(clock, needs_code=True, good_code="never")
        ask_code, asked = ask([code])
        raised = refusal(page, ask_code, portal.PortalError)
        assert "three times" in str(raised) and len(page.codes) == len(asked) == 3
        # a sent code is given time to be checked before the next one is asked for
        gaps = [later - earlier for earlier, later in zip(asked_at[-3:], asked_at[-2:])]
        assert all(gap >= portal.CODE_SETTLE for gap in gaps), gaps

        # nobody answered: said so at once, nothing typed
        page = _SignInPage(clock, needs_code=True, good_code=code)
        raised = refusal(page, ask([None])[0], portal.PortalError)
        assert "No verification code" in str(raised) and page.codes == []

        # a wrong password: the portal's own words, in English
        page = _SignInPage(clock, error="اسم المستخدم / كلمة المرور غير صحيحة")
        raised = refusal(page, ask([None])[0], portal.PortalError)
        assert str(raised) == "The portal refused the sign-in: Incorrect username or password."
        # ... counted against your own saved password only, and forgotten once it signs in
        from uninotifier import signin_guard
        kept = portal.credentials, signin_guard.refused, signin_guard.accepted
        counted = []
        signin_guard.refused = lambda site, now=None: counted.append(("refused", site))
        signin_guard.accepted = lambda site: counted.append(("accepted", site))
        try:
            wrong = "اسم المستخدم / كلمة المرور غير صحيحة"
            portal.credentials = lambda: ("209900002", "another")          # a friend's look-up
            refusal(_SignInPage(clock, error=wrong), ask([None])[0], portal.PortalError)
            portal.login(_SignInPage(clock), "209900001", secret, ask([None])[0])
            assert counted == []
            portal.credentials = lambda: ("209900001", secret)
            refusal(_SignInPage(clock, error=wrong), ask([None])[0], portal.PortalError)
            portal.login(_SignInPage(clock), "209900001", secret, ask([None])[0])
            assert counted == [("refused", "portal"), ("accepted", "portal")], counted
        finally:
            portal.credentials, signin_guard.refused, signin_guard.accepted = kept

        # a maintenance notice after the password is maintenance, not a refusal
        page = _SignInPage(clock, error="Service temporarily unavailable")
        raised = refusal(page, ask([None])[0], maintenance.PortalUnavailable)
        assert raised.site == portal.SITE_NAME and raised.phrase

        # nothing ever happens: given up after the two minutes, as the site being unavailable
        page = _SignInPage(clock, stuck=True)
        started = clock.now
        raised = refusal(page, ask([None])[0], maintenance.PortalUnavailable)
        assert "two minutes" in raised.detail and portal.LOGIN_TIMEOUT <= clock.now - started < portal.LOGIN_TIMEOUT + 5
        assert not support.GUARD_HITS, "a sign-in on a fake page never reaches the outside world"
    finally:
        portal.time = keep_time


def test_a_section_address_that_no_longer_lands_falls_back_to_the_menu():
    """Each section opens by its address. Landing on the sign-in page or on another page (the address changed) tries
    the portal's menu instead; a page that will not open at all is logged, and the menu is tried too."""
    from uninotifier import portal

    class Page:
        def __init__(self, lands_on=None, broken=False):
            self.lands_on, self.broken, self.url = lands_on, broken, "about:blank"

        def goto(self, url, wait_until=None, timeout=None):
            if self.broken:
                raise TimeoutError("navigation timed out")
            self.url = self.lands_on or url

    menu_tries, menu_finds = [], [True]
    keep = portal._open_section
    portal._open_section = lambda page, spec: menu_tries.append(spec["title"]) or menu_finds[0]
    try:
        spec = portal.SECTIONS["grades"]
        assert portal._goto_section(Page(), spec) is True and menu_tries == []
        assert portal._goto_section(Page(lands_on=portal.LOGIN_URL), spec) is True and menu_tries == ["Grades"]
        assert portal._goto_section(Page(lands_on=portal.SITE + portal.HOME_PATH), spec) is True and len(menu_tries) == 2
        assert portal._goto_section(Page(broken=True), spec) is True and len(menu_tries) == 3
        menu_finds[0] = False                       # the menu has no such entry either: the section was not found
        assert portal._goto_section(Page(lands_on=portal.LOGIN_URL), spec) is False and len(menu_tries) == 4
    finally:
        portal._open_section = keep


def test_the_guest_command_never_keeps_or_shows_the_friends_password():
    """python -m uninotifier.guest: the friend's login goes to the portal as theirs (never the owner's session, never
    portal_debug/), the code is asked for when the portal wants one, the report is printed and saved only when
    asked, and the password is never in what is printed or saved. Missing answers, a refusal and a site that is
    down end with one plain line, no traceback."""
    import builtins
    import getpass
    import io
    import sys
    import tempfile
    from pathlib import Path
    from uninotifier import guest, portal

    secret = "made-up-pass#4"
    calls = []

    def fetch_many(sections, ask_code, creds=None, keep_debug=True):
        calls.append((sections, creds, keep_debug, ask_code(0, False), ask_code(1, True)))
        return {"transcript": portal.Result("transcript", True, png=b"PNG",
                                            data={"semesters": support._record()})}

    def run(args, answers, fetch=fetch_many):
        replies = iter(answers)
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        keep = (sys.argv, sys.stdout, builtins.input, getpass.getpass, portal.fetch_many)
        sys.argv, sys.stdout = ["guest", *args], out
        builtins.input = lambda prompt="": next(replies)
        getpass.getpass = lambda prompt="": secret if answers[0] else ""
        portal.fetch_many = fetch
        try:
            guest.main()
            ended = None
        except SystemExit as stop:
            ended = str(stop.code)
        finally:
            sys.argv, sys.stdout, builtins.input, getpass.getpass, portal.fetch_many = keep
        out.flush()
        return out.buffer.getvalue().decode("utf-8"), ended

    folder = Path(tempfile.mkdtemp()) / "guest"
    printed, ended = run(["--save", str(folder)], ["209900002", "123456", ""])
    assert ended is None and "ZUJ academic record — 209900002" in printed and "Saved to" in printed
    assert calls == [(["transcript"], ("209900002", secret), False, "123456", None)], calls
    assert "didn't accept that code" in printed
    saved = (folder / "report.txt").read_text(encoding="utf-8")
    assert saved.startswith("ZUJ academic record") and (folder / "transcript.png").read_bytes() == b"PNG"
    assert secret not in printed and secret not in saved

    assert run([], [""]) == ("", "Both are needed.")

    def refused(sections, ask_code, creds=None, keep_debug=True):
        raise portal.PortalError("The portal refused the sign-in: Incorrect username or password.")
    printed, ended = run([], ["209900002"], refused)
    assert ended == "Stopped: The portal refused the sign-in: Incorrect username or password." and secret not in printed

    def down(sections, ask_code, creds=None, keep_debug=True):
        raise ConnectionError("the portal did not answer")
    assert run([], ["209900002"], down)[1] == "Couldn't read the portal: the portal did not answer"


class _SectionPage:
    """A signed-in portal page for portal._interpret and the readers around it: evaluate() answers each script the
    way the real page would, content() is the page's HTML. `broken` makes every evaluate fail."""

    def __init__(self, html="", fieldsets=(), results=None, grids=(), broken=False):
        from uninotifier import portal
        self.html, self.broken, self.selected, self.shots, self.url = html, broken, [], [], "about:blank"
        self.answers = {portal._TRANSCRIPT_JS: list(fieldsets), portal._RESULTS_JS: results or {},
                        portal._GRID_JS: list(grids), "document.documentElement.scrollHeight": 20000,
                        "document.documentElement.scrollWidth": 900, "document.body.innerText.length": 10}

    def evaluate(self, script):
        if self.broken:
            raise RuntimeError("Execution context was destroyed")
        return self.answers[script]

    def content(self):
        return self.html

    def goto(self, url, wait_until=None, timeout=None):
        if self.broken:
            raise TimeoutError("navigation timed out")
        self.url = url

    def wait_for_load_state(self, *args, **kwargs):
        pass

    def wait_for_selector(self, *args, **kwargs):
        pass

    def wait_for_timeout(self, ms):
        pass

    def screenshot(self, **kwargs):
        self.shots.append(kwargs)
        return b"PNG"

    def locator(self, selector):
        page = self

        class Found:
            first = None

            def count(self):
                return 1 if "rppDD" in selector else 0

            def select_option(self, value):
                page.selected.append(value)
        found = Found()
        found.first = found
        return found


def test_each_portal_section_is_read_into_figures_and_data():
    """The transcript gives the passed hours, the CGPA, this term's retakes and the status; the balance its total (owed
    or in your favour); the grades page this term's results; the home page every timetable row, 15 to a page. A page
    whose reader breaks is told once and still answered with its table; a page that navigates away mid-read is read
    again. The study plan is read when it is there and is None when not; the screenshot is cut to what Chromium can
    draw; the debug copy of a page never stops a read."""
    import tempfile
    from pathlib import Path
    from uninotifier import failsafe, portal, portal_pages
    heads = ["", "رمز المقرر", "اسم المقرر", "الحالة", "عدد الساعات", "العلامة", "ناجح؟", "معادة"]

    def row(code, name, mark, passed, repeated=False):
        return ["1", code, name, "مسجلة", "3", str(mark), passed, "✓" if repeated else ""]
    fieldsets = [
        {"legend": "الفصل الثاني 2099/2100 20992", "heads": heads, "text": "المعدل التراكمي 71.3",   # registered ahead
         "rows": [row("0125230", "برمجة 2", "", "")]},
        {"legend": "الفصل الأول 2026/2027 20261", "heads": heads, "text": "المعدل التراكمي 71.3",
         "rows": [row("0101221", "جبر خطي (1)", "", "")]},
        {"legend": "الفصل الأول 2024/2025 20241", "heads": heads, "text": "المعدل الفصلي 58 المعدل التراكمي 71.3",
         "rows": [row("0101221", "جبر خطي (1)", 35, "✗"), row("0125220", "برمجة", 88, "✓")]}]
    told = []
    keep = (failsafe.bug, portal.DEBUG_DIR)
    failsafe.bug = lambda area, headline, exc, detail="": told.append(area) or True
    try:
        transcript = portal.Result("transcript", True)
        portal._interpret(_SectionPage(fieldsets=fieldsets), transcript, "الحالة: منتظم")
        assert transcript.figures["passed_hours"] == 3 and transcript.figures["cgpa"] == 71.3
        assert transcript.data["retakes"] == {"0101221": 35.0} and transcript.data["status"] == "منتظم"
        assert transcript.data["semesters"][0]["term"] == "First semester 2026/2027"
        assert [s["term"] for s in transcript.data["ahead"]] == ["Second semester 2099/2100"], "kept apart, not this term"

        tables = [[["", "الفصل الدراسي", "الحالة", "عدد الساعات", "الرصيد"], ["", "الفصل الأول 2026/2027", "منتظم", "18", "د.أ1250"]]]
        balance = portal.Result("balance", True, tables=tables)
        portal._interpret(_SectionPage(), balance, "الرصيد الكلي 1250 مدين")
        assert balance.figures == {"balance": 1250.0}

        grids = [{"heads": ["رمز المقرر", "اسم المقرر", "النشاط", "الحالة", "العلامة", "ناجح؟"],
                  "rows": [["0101221", "جبر خطي (1)", "نظري", "مسجلة", "70", "✓"]]}]
        grades = portal.Result("grades", True)
        portal._interpret(_SectionPage(results={"term": "الفصل الأول 2026/2027 20261", "text": ""}, grids=grids), grades, "")
        assert grades.data["term"] == "First semester 2026/2027" and grades.data["results"][0]["mark"] == 70.0

        home_page = _SectionPage(html=support._portal_home(support.PORTAL_ROWS))
        home = portal.Result("home", True)
        portal._interpret(home_page, home, "")
        assert home.data["timetable"] == portal_pages.timetable_rows(home_page.html) and len(home.data["timetable"]) == 4
        assert home_page.selected == ["15"], "15 rows a page are asked for"

        assert told == []
        broken = portal.Result("balance", True, tables=None)
        portal._interpret(_SectionPage(), broken, "الرصيد الكلي 10 مدين")
        assert told == ["portal:parse:balance"] and broken.figures == {}, "told once; the plain table still answers"
        assert portal._read(_SectionPage(broken=True), portal._GRID_JS, ["default"]) == ["default"]

        class Navigating(_SectionPage):                    # the page moves on once mid-read, then answers
            tries = 0

            def evaluate(self, script):
                if script == portal._GRID_JS:
                    self.tries += 1
                    if self.tries == 1:
                        raise RuntimeError("Execution context was destroyed")
                return super().evaluate(script)
        moving = Navigating(grids=grids)
        assert portal._read(moving, portal._GRID_JS, []) == grids and moving.tries == 2

        assert portal.read_plan(_SectionPage(html=support._plan_html())) is not None
        assert portal.read_plan(_SectionPage(html="<html><body>no plan</body></html>")) is None
        assert portal.read_plan(_SectionPage(broken=True)) is None and told[-1] == "portal:plan"

        shot_page = _SectionPage()
        assert portal._screenshot(shot_page) == b"PNG"
        clip = shot_page.shots[0]["clip"]
        assert clip["height"] == portal.MAX_SHOT_HEIGHT and clip["width"] == portal.VIEWPORT["width"]
        assert portal._screenshot(_SectionPage(broken=True)) is None

        portal.DEBUG_DIR = Path(tempfile.mkdtemp()) / "portal_debug"
        portal._keep_debug(_SectionPage(html="<html>grades</html>"), "grades", b"PNG")
        assert (portal.DEBUG_DIR / "grades.html").read_text(encoding="utf-8") == "<html>grades</html>"
        assert (portal.DEBUG_DIR / "grades.png").read_bytes() == b"PNG"
        portal.DEBUG_DIR = portal.DEBUG_DIR / "grades.png" / "not-a-folder"
        portal._keep_debug(_SectionPage(html="x"), "grades", None)            # cannot be written: logged, never raised
    finally:
        failsafe.bug, portal.DEBUG_DIR = keep


def test_read_from_the_portal_runs_once_in_the_background_and_keeps_the_copy():
    """Record → Read from the portal: one read of the transcript and balance in the background, behind the portal lock
    (a second press while it runs, or without the portal login, is refused with why). It keeps the new copy and syncs
    the grade calculator; a portal that is down, a bug, or pages not found leave the copy read before and say why,
    and the lock is always given back. A cache that cannot be written or read is no answer, never an error, and a grade
    or retake that cannot be synced is told."""
    import tempfile
    import threading
    from pathlib import Path
    from uninotifier import failsafe, maintenance, portal
    import importlib
    flow = importlib.import_module("uninotifier.bot.portal_flow")
    new = portal.Result("balance", True, png=b"PNG2", figures={"balance": 25.0})
    told, synced = [], []
    keep = (portal.fetch_many, portal.credentials, flow.CACHE_DIR, failsafe.bug, flow.apply_syncs,
            flow.gpa.record_portal_grades, flow.gpa.sync_retakes, flow._read_timetable)
    timetable = []
    flow._read_timetable = lambda: timetable.append(1)
    flow.CACHE_DIR = Path(tempfile.mkdtemp()) / "portal_cache"
    failsafe.bug = lambda area, headline, exc, detail="": told.append(area) or True
    flow.apply_syncs = lambda result: synced.append(result.section)
    portal.credentials = lambda: ("209900001", "not-a-real-password")

    def portal_answers(answer, gate=None):
        def fetch_many(sections, ask_code, creds=None, keep_debug=True):
            assert list(sections) == ["transcript", "balance"] and ask_code is flow.ask_portal_code
            if gate is not None:
                gate.wait(5)
            if isinstance(answer, Exception):
                raise answer
            return {"balance": answer}
        portal.fetch_many = fetch_many

    def read(answer) -> dict:
        portal_answers(answer)
        assert flow.start_record_read() == (True, "")
        for _ in range(200):
            if "done" in flow.record_reading():
                break
            threading.Event().wait(0.02)
        assert not flow._portal_lock.locked(), "the lock is given back"
        return flow.record_reading()

    try:
        gate = threading.Event()
        portal_answers(new, gate)
        assert flow.start_record_read() == (True, "") and "since" in flow.record_reading()
        busy, why = flow.start_record_read()
        assert not busy and "already running" in why, "one read at a time"
        gate.set()
        for _ in range(200):
            if "done" in flow.record_reading():
                break
            threading.Event().wait(0.02)
        assert flow.record_reading()["error"] == "" and synced == ["balance"]
        assert flow.load_cached("balance")[0].figures == {"balance": 25.0}, "the new answer is the saved copy now"
        assert timetable == [1], "a good read reads your timetable again too (the way to say your courses changed)"

        assert read(maintenance.PortalUnavailable("registration portal", "down", "Service Unavailable"))["error"]
        assert read(portal.PortalError("refused"))["error"] == "refused"
        assert read(portal.Result("balance", False))["error"] == "the portal's pages were not found"
        assert read(ZeroDivisionError("bug"))["error"] and told == ["bot:record-read"]
        assert flow.load_cached("balance")[0].figures == {"balance": 25.0}, "a failed read leaves the copy read before"
        assert timetable == [1], "and reads no timetable"

        portal.credentials = lambda: None
        started, why = flow.start_record_read()
        assert not started and "PORTAL_USERNAME" in why

        (flow.CACHE_DIR / "balance.json").write_text("{ broken", encoding="utf-8")
        assert flow.load_cached("balance") is None and flow.load_cached("grades") is None
        flow.CACHE_DIR = Path(tempfile.mkdtemp()) / "a-file"
        flow.CACHE_DIR.write_text("", encoding="utf-8")
        flow.save_cached(new)                                    # cannot be written: logged, never raised

        flow.gpa.record_portal_grades = flow.gpa.sync_retakes = lambda *a, **k: 1 / 0
        flow.lock_grades({"0900211": 80.0})
        flow.sync_retakes({"0900211": 35.0})
        assert told[-2:] == ["bot:lock-grades", "bot:sync-retakes"]
    finally:
        (portal.fetch_many, portal.credentials, flow.CACHE_DIR, failsafe.bug, flow.apply_syncs,
         flow.gpa.record_portal_grades, flow.gpa.sync_retakes, flow._read_timetable) = keep
        flow._record_read.clear()


def test_a_session_that_ends_mid_read_is_never_read_as_the_page():
    """The portal can end a session between two pages, and then answers every address with its sign-in form, at that
    same address. That form is never read as the section: it once read as "registration open", no grades, no
    timetable and no balance. The read signs in again once and opens the section again; a session that ends a second
    time fails the read instead of answering from the form. The study plan, read after the transcript, is the same."""
    import playwright.sync_api as _playwright_api
    from uninotifier import maintenance, portal

    class Locator:
        def __init__(self, page, selector):
            self.page, self.selector = page, selector

        def count(self):
            return 0 if self.page.signed or "lognForm" not in self.selector else 1

    class Page:
        def __init__(self):
            self.signed, self.url = False, ""

        def goto(self, url, **kwargs):
            self.url = url

        def locator(self, selector):
            return Locator(self, selector)

        def content(self):
            return "<form id='lognForm'></form>" if not self.signed else "<html>plan</html>"

        def wait_for_load_state(self, *a, **k):
            pass

        def wait_for_selector(self, *a, **k):
            pass

        def evaluate(self, *a, **k):
            return 1

        def wait_for_timeout(self, *a):
            pass

    page = Page()

    class Browser:
        def new_context(self, **kwargs):
            return type("Context", (), {"new_page": lambda s: page, "storage_state": lambda s: {}})()

        def close(self):
            pass

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda headless=True: Browser())})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    sign_ins, opened, ends, broken = [], [], set(), []

    def login(pg, user, password, ask):
        sign_ins.append(user)
        if broken and len(sign_ins) > 1:
            raise broken[0]                    # the second sign-in fails: as the first one would be told
        pg.signed = True

    def goto_section(pg, spec):
        opened.append(spec["title"])
        if len(opened) in ends:
            pg.signed = False                  # the session ended: the form comes back at the section's own address
        return True

    def read(pg, script, default):
        if script == "document.body.innerText":
            return "اسم المستخدم كلمة المرور دخول" if not pg.signed else "التسجيل غير مسموح في هذا الوقت"
        return default

    keep = (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
            maintenance.capture, portal.degreeplan.parse)
    _playwright_api.sync_playwright = lambda: Playwright()
    portal.login, portal._goto_section, portal._read = login, goto_section, read
    portal._screenshot = lambda pg: b"png"
    maintenance.capture = lambda pg: (None, None)
    plans = []
    portal.degreeplan.parse = lambda html: plans.append(html) or ({"plan": True} if "lognForm" not in html else None)
    try:
        ends.update({1})                       # ended on the way to the first section
        got = portal.fetch_many(["registration", "balance"], None, creds=("student", "pw"), keep_debug=False)
        assert sign_ins == ["student", "student"], "an ended session signs in again, once"
        assert opened == ["Registration", "Registration", "Balance"], "and the section is opened again"
        assert got["registration"].found and got["registration"].data["open"] is False, "read from the real page"

        for error, told in ((RuntimeError("Timeout 45000ms exceeded"), maintenance.PortalUnavailable),
                            (portal.PortalError("The portal refused the sign-in."), portal.PortalError)):
            sign_ins.clear(), opened.clear(), ends.clear()
            ends.update({1})
            broken[:] = [error]
            page.signed = False
            try:
                portal.fetch_many(["registration"], None, creds=("student", "pw"), keep_debug=False)
                raise AssertionError("the failed second sign-in must reach the caller")
            except told as e:
                assert not isinstance(e, AssertionError) and (told is not portal.PortalError or e.png == b"png")
        broken.clear()

        for twice in ({1, 2}, {1, 3}):         # a second end, on the same section or a later one
            sign_ins.clear(), opened.clear(), ends.clear()
            ends.update(twice)
            page.signed = False
            try:
                portal.fetch_many(["registration", "balance"], None, creds=("student", "pw"), keep_debug=False)
                raise AssertionError("a session that keeps ending must fail the read, not answer from the form")
            except maintenance.PortalUnavailable:
                pass
            assert len(sign_ins) == 2

        # the study plan, read after the transcript: an ended session there signs in again and reads the plan
        sign_ins.clear(), opened.clear(), ends.clear()
        page.signed = False
        keep_interpret = portal._interpret
        portal._interpret = lambda pg, result, text: result.data.update(semesters=[{"courses": [1]}])
        keep_plan_goto = Page.goto

        def goto(pg, url, **kwargs):
            pg.url = url
            if url.endswith(portal.PLAN_PATH) and len(plans) == 0:
                pg.signed = False              # ended on the way to the plan
        Page.goto = goto
        try:
            got = portal.fetch_many(["transcript"], None, creds=("student", "pw"), keep_debug=False)
        finally:
            portal._interpret, Page.goto = keep_interpret, keep_plan_goto
        assert got["transcript"].data["plan"] == {"plan": True} and sign_ins == ["student", "student"]
    finally:
        (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
         maintenance.capture, portal.degreeplan.parse) = keep


def test_a_watch_never_signs_you_out_of_the_portal():
    """One account, one session: your own sign-in (on your phone) ends the bot's session, and the bot signing in again
    ends yours. The watches read every minute, so on registration day they signed you out again and again. A watch that
    finds its session ended by another sign-in steps back: no watch signs in for STEP_BACK_SECONDS (one may still use a
    session that is alive), and a read you ask for always signs in. A guest's sign-in is not the owner's session."""
    import json
    import tempfile
    import time
    from pathlib import Path
    import playwright.sync_api as _playwright_api
    from uninotifier import maintenance, portal

    class Locator:
        def __init__(self, page, selector):
            self.page, self.selector = page, selector

        def count(self):
            if self.page.blank:                       # a page that did not load: no form, nothing
                return 0
            return 0 if self.page.signed or "lognForm" not in self.selector else 1

    class Page:
        def __init__(self, signed):
            self.signed, self.url, self.blank = signed, "", False

        def goto(self, url, **kwargs):
            if server["unreachable"]:
                self.blank = True
                raise RuntimeError("Timeout 30000ms exceeded")
            self.url = url

        def locator(self, selector):
            return Locator(self, selector)

        def wait_for_load_state(self, *a, **k):
            pass

        def wait_for_selector(self, *a, **k):
            pass

        def evaluate(self, *a, **k):
            return 1

        def wait_for_timeout(self, *a):
            pass

    server = {"alive": True, "contexts": 0, "end_on_read": False, "unreachable": False}

    class Context:
        def __init__(self, state):
            server["contexts"] += 1
            self.page = Page(signed=bool(state) and server["alive"])

        def new_page(self):
            return self.page

        def storage_state(self):
            return {"cookies": [], "origins": []}

    class Browser:
        def new_context(self, storage_state=None, **kwargs):
            return Context(storage_state)

        def close(self):
            pass

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda headless=True: Browser())})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    sign_ins = []

    def login(page, user, password, ask):
        sign_ins.append(user)
        page.signed, page.blank = True, False
        server["alive"] = True                    # the bot's sign-in ends yours

    def goto_section(page, spec):
        if server["end_on_read"]:
            page.signed = False
        return True

    keep = (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
            portal.credentials, portal.SESSION_FILE, portal.STEP_BACK_FILE, maintenance.capture)
    with tempfile.TemporaryDirectory() as tmp:
        _playwright_api.sync_playwright = lambda: Playwright()
        portal.login, portal._goto_section = login, goto_section
        portal._read = lambda page, script, default: default
        portal._screenshot = lambda page: b"png"
        portal.credentials = lambda: ("owner", "pw")
        portal.SESSION_FILE, portal.STEP_BACK_FILE = Path(tmp) / "session.json", Path(tmp) / "step_back.json"
        maintenance.capture = lambda page: (None, None)

        def watch():
            return portal.fetch_many(["registration"], None, keep_debug=False, unattended=True)

        def busy():
            try:
                watch()
            except portal.PortalBusy:
                return True
            return False

        try:
            watch()                                       # nobody else: the watch signs in and keeps its session
            assert sign_ins == ["owner"] and portal.SESSION_FILE.exists() and not portal.stepping_back()
            watch()
            assert sign_ins == ["owner"], "a session that is alive is used, no sign-in"

            server["unreachable"] = True                  # the kept session cannot be opened (the network, maintenance):
            watch()                                       # nobody signed in over it, so no step back: signed in as before
            server["unreachable"] = False
            assert sign_ins == ["owner", "owner"] and not portal.stepping_back(), "a network blip is not your sign-in"
            sign_ins.pop()

            server["alive"] = False                       # you signed in on your phone: the bot's session ended
            assert busy() and sign_ins == ["owner"], "the watch does not sign in over you"
            assert portal.stepping_back() and not portal.SESSION_FILE.exists()
            contexts = server["contexts"]
            assert busy() and server["contexts"] == contexts, "while it steps back, no browser is even opened"

            portal.fetch_many(["registration"], None, keep_debug=False)        # a read you asked for signs in
            assert sign_ins == ["owner", "owner"]
            watch()
            assert sign_ins == ["owner", "owner"], "while stepping back, a watch may use a session that is alive"

            server["end_on_read"] = True                  # ended while the watch reads: it steps back, no sign-in
            assert busy() and sign_ins == ["owner", "owner"]
            server["end_on_read"] = False

            step = json.loads(portal.STEP_BACK_FILE.read_text(encoding="utf-8"))
            assert step["until"] - time.time() > portal.STEP_BACK_SECONDS - 60
            portal.STEP_BACK_FILE.write_text(json.dumps({"until": time.time() - 1}), encoding="utf-8")
            portal.SESSION_FILE.unlink(missing_ok=True)
            watch()                                       # the step back is over: the watch signs in again
            assert sign_ins == ["owner", "owner", "owner"] and not portal.stepping_back()

            portal.STEP_BACK_FILE.write_text("not json", encoding="utf-8")
            assert not portal.stepping_back(), "a broken file never stops the watches for good"
            portal.STEP_BACK_FILE.write_text(json.dumps({"until": time.time() + 600}), encoding="utf-8")
            portal.fetch_many(["registration"], None, creds=("guest", "gpw"), keep_debug=False, unattended=True)
            assert sign_ins[-1] == "guest", "a guest's sign-in is not the owner's session"
        finally:
            (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
             portal.credentials, portal.SESSION_FILE, portal.STEP_BACK_FILE, maintenance.capture) = keep
