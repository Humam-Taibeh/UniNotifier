"""The registration portal's sign-in (the verification code, refusals, maintenance, the time limit), how a
section's page is opened, and the guest command that signs in with a friend's login."""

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
