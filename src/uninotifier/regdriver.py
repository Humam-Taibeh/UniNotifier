"""
The portal's registration page, driven through a browser — the ONLY place that changes anything on the university's
system (it adds and drops courses and confirms the schedule). Nothing else in the project does, and nothing here runs
unless the owner switched it on (AUTO_REGISTER=true, see autoregister.py): `Driver(armed=True)` is how a caller says so,
and every method that changes something refuses without it.

How the page works (read from the live page; each point cost a failed attempt once):
  - signing in redirects to the home page; opening another page before that finished cancels the navigation, so wait
    for the network to settle first. A page that shows the sign-in form again means the session ended: sign in again
  - the registration page opens on a 'start registration' button; the course list follows, in a table of 15, 20, 25 or
    30 rows a page; the page holds 'Rows per page' as a select and a paginator
  - a course's sections open from an icon button in the last cell of its row; a course can show twice, one row being
    a note ('more than one activity') without the button
  - a section is picked by clicking its row, then the 'choose section' button. The pick goes into the schedule table
    as 'not confirmed' (غير مثبتة): NOTHING is real until 'confirm the schedule' with the account password
  - dropping asks 'are you sure' once; it too stays unconfirmed until the schedule is confirmed
  - the schedule table may show a course under another code and name than the list does
  - leaving the page (reloading it) throws every unconfirmed change away
"""

import logging
import re
import time

from uninotifier import portal
from uninotifier import regsections as rs

log = logging.getLogger("uninotifier")

REGISTRATION_PATH = "/faces/ui/pages/student/registration/index.xhtml"
CLOSED_SENTENCE = "غير مسموح التسجيل بهذه الفترة"
START_TEXT = "ابدأ عملية التسجيل"
SUCCESS = "تمت العملية بنجاح"
COURSES = '[id="contents:coursesTable_data"]'
SECTIONS = '[id="contents:sectionsTable_data"]'
SCHEDULE = '[id="contents:toRegCourses_data"]'
REUSE = 600                      # seconds a page that showed the course list is trusted without opening it again
START_WAIT = 90                  # seconds for the course list after 'start'; reloading meanwhile cancels the request
ACTION_GAP = 3.0                 # seconds between two clicks that each ask the portal for something
PAGES_MAX = 6

_ROWS_JS = """(sel) => [...document.querySelectorAll(sel + ' tr')].map(tr => ({
    cells: [...tr.querySelectorAll(':scope > td')].map(td => {
        const c = td.cloneNode(true);
        c.querySelectorAll('.ui-column-title').forEach(e => e.remove());
        return c.innerText.replace(/[ \\t]+/g, ' ').trim();
    }),
    button: !!tr.querySelector(':scope > td:last-child button, :scope > td:last-child a')
}))"""
_LIMITS = re.compile(r"الحد الأدنى من الساعات\s*(\d+).*?الحد الأعلى من الساعات\s*(\d+)", re.S)
_TOTAL = re.compile(r"مجموع\s*الساعات\s*(\d+(?:\.\d+)?)")


class RegistrationRefused(Exception):
    """The portal said no, or the page was not what we expected. The message is safe to show (no password)."""


class NotArmed(Exception):
    """Something that changes the registration was asked for while AUTO_REGISTER is off."""


def _need_code():
    raise RegistrationRefused("The portal asked for a verification code: sign in by hand once, then it will go on.")


class Driver:
    """One browser, one session. Read methods are free; the ones that change something need armed=True."""

    def __init__(self, page, context, armed: bool = False, guest: bool = False):
        """`guest`: the page is signed in as somebody else (a friend's look-up). Such a driver only reads, never signs in
        itself (it has no login to use: yours is not theirs), and can never be armed."""
        if guest and armed:
            raise NotArmed("a friend's registration is only ever read")
        self.page, self.context, self.armed, self.guest = page, context, armed, guest
        self._last = 0.0
        self._ready_at = -1e9

    # ----------------------------------------------------------------- small helpers

    def _pace(self) -> None:
        wait = ACTION_GAP - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _need_armed(self) -> None:
        if not self.armed:
            raise NotArmed("registration changes are switched off")

    def _rows(self, selector: str) -> list:
        return self.page.evaluate(_ROWS_JS, selector)

    def reset(self) -> None:
        """The next open() starts from the beginning (after an error: the page may not be what we think)."""
        self._ready_at = -1e9

    def _first_code(self) -> str:
        rows = self._rows(COURSES)
        return rows[0]["cells"][0] if rows and rows[0]["cells"] else ""

    def _turn(self, button) -> None:
        """Press a paginator button and wait until the table shows other rows (a fixed sleep can read the old ones)."""
        before = self._first_code()
        button.click()
        end = time.monotonic() + 10
        while time.monotonic() < end:
            time.sleep(0.5)
            if self._first_code() != before:
                return
        time.sleep(2)

    def _settle(self) -> None:
        try:
            self.page.wait_for_load_state("networkidle", timeout=60000)
        except Exception:
            pass

    def _text(self) -> str:
        try:
            return self.page.inner_text("body")
        except Exception:
            return ""

    def _messages(self) -> str:
        """What the page just said in its message boxes (an error, a refusal), when it said something."""
        try:
            return " ".join(t.strip() for t in self.page.locator(
                ".ui-growl-message:visible, .ui-messages:visible, .ui-message-error:visible").all_inner_texts() if t.strip())
        except Exception:
            return ""

    # ----------------------------------------------------------------- getting in

    def open(self, fresh: bool = False) -> str:
        """Sign in (or resume), open the registration page and press 'start'. 'ready' when the course list shows,
        'closed: <the page's sentence>' while registration is not open, 'unavailable: <why>' otherwise. Already inside
        and looked at within REUSE seconds: 'ready' at once, no navigation (fresh=True always starts over)."""
        page = self.page
        if not fresh and time.monotonic() - self._ready_at < REUSE and self._list_visible() and not page.locator("#lognForm").count():
            return "ready"
        if self.guest:
            if page.locator("#lognForm").count():
                raise RegistrationRefused("their sign-in ended before the registration page was reached")
        elif not portal.resume(page):
            creds = portal.credentials()
            if not creds:
                raise RegistrationRefused("The portal user name and password are not set in .env.")
            portal.login(page, creds[0], creds[1], lambda attempt, rejected: _need_code())
        self._settle()
        for attempt in range(2):
            page.goto(portal.SITE + REGISTRATION_PATH, wait_until="domcontentloaded", timeout=45000)
            time.sleep(2)
            if page.locator("#lognForm").count():                 # the session ended on the way
                if self.guest:
                    raise RegistrationRefused("their sign-in ended before the registration page was reached")
                creds = portal.credentials()
                portal.login(page, creds[0], creds[1], lambda a, r: _need_code())
                self._settle()
                continue
            break
        body = self._text()
        if "Bad Gateway" in body:
            return "unavailable: the portal answered 502 (Bad Gateway)"
        if CLOSED_SENTENCE in body:
            return "closed: " + CLOSED_SENTENCE
        if self._list_visible():
            self._ready_at = time.monotonic()
            return "ready"
        button = page.get_by_text(START_TEXT)
        if button.count() == 0:
            return "unavailable: no start button on the registration page"
        button.first.click()
        deadline = time.monotonic() + START_WAIT
        while time.monotonic() < deadline:
            if self._list_visible():
                self._ready_at = time.monotonic()
                return "ready"
            if "Bad Gateway" in self._text():
                return "unavailable: the portal answered 502 after start"
            time.sleep(1.2)
        return f"unavailable: no course list {START_WAIT} s after start"

    def _list_visible(self) -> bool:
        try:
            return bool(self.page.locator('[id="contents:coursesTable"]:visible').count()
                        or self.page.locator("button:visible").filter(has_text="تثبيت الجدول").count())
        except Exception:
            return False

    def limits(self) -> tuple:
        """(least, most) hours the page allows this term, or (None, None)."""
        m = _LIMITS.search(self._text())
        return (float(m.group(1)), float(m.group(2))) if m else (None, None)

    def total(self) -> float | None:
        """The hours the page itself adds up under the schedule table, or None when it says none. The portal decides by
        its own count, which can be more than the courses add up to (a lab it lists with hours of its own)."""
        body = self._text()
        start = body.find("اعمدة البيانات")                 # the schedule table's own heading: no other total is read
        m = _TOTAL.search(body[start:]) if start >= 0 else None
        return float(m.group(1)) if m else None

    # ----------------------------------------------------------------- reading

    def courses(self) -> list:
        """Every course the page lists, over all its pages (the page size set to the largest first)."""
        page = self.page
        try:
            page.locator("select").filter(has_text="30").first.select_option("30")
            time.sleep(4)
        except Exception:
            log.info("Registration: the rows-per-page choice did not take; reading the pages as they are")
        found, seen = [], set()
        for number in range(PAGES_MAX):
            for row in self._rows(COURSES):
                course = rs.parse_course(row["cells"], row["button"])
                key = (course.code, course.has_sections, course.multi_activity) if course else None
                if course and key not in seen:
                    seen.add(key)
                    found.append(course)
            nxt = page.locator(".ui-paginator-next").first
            if not nxt.count() or "ui-state-disabled" in (nxt.get_attribute("class") or ""):
                break
            self._pace()
            self._turn(nxt)
        self._first_page()                                              # leave it on page one for the next look
        return found

    def _first_page(self) -> None:
        first = self.page.locator(".ui-paginator-first").first
        if first.count() and "ui-state-disabled" not in (first.get_attribute("class") or ""):
            self._turn(first)

    def _open_sections(self, code: str) -> bool:
        """Open a course's sections: find its row with the button on this page, else on the others (from the first
        page on), and press it."""
        page = self.page
        for start_over in (False, True):
            if start_over:
                self._first_page()
            for _ in range(PAGES_MAX):
                for index, row in enumerate(self._rows(COURSES)):
                    course = rs.parse_course(row["cells"], row["button"])
                    if course and course.code == code and course.has_sections:
                        self._pace()
                        page.locator(f"{COURSES} tr").nth(index).locator("td").last.locator("button, a").first.click()
                        time.sleep(7)
                        return True
                nxt = page.locator(".ui-paginator-next").first
                if not nxt.count() or "ui-state-disabled" in (nxt.get_attribute("class") or ""):
                    break
                self._pace()
                self._turn(nxt)
        return False

    def sections(self, code: str) -> list:
        """The sections of a course, as read (an empty list when it has none or the row has no button)."""
        if not self._open_sections(code):
            return []
        found = [rs.parse_section(row["cells"]) for row in self._rows(SECTIONS)]
        return [s for s in found if s]

    def schedule(self) -> list:
        """The schedule table: what you hold and what is staged, each with its state."""
        return [r for r in (rs.parse_registered(row["cells"]) for row in self._rows(SCHEDULE)) if r]

    # ----------------------------------------------------------------- changing (armed only)

    def add(self, code: str, section: rs.Section) -> list:
        """Stage one section of a course: open its sections, click its row, press 'choose'. Returns the schedule table."""
        self._need_armed()
        if not self._open_sections(code):
            raise RegistrationRefused(f"course {code} has no sections button")
        self._pace()
        for index, row in enumerate(self._rows(SECTIONS)):                 # read right before the click: the rows may move
            parsed = rs.parse_section(row["cells"])
            if parsed and parsed.number == section.number and parsed.activity == section.activity:
                self.page.locator(f"{SECTIONS} tr").nth(index).locator("td").first.click()
                time.sleep(1.5)
                self.page.get_by_role("button", name="اختيار الشعبة").first.click()
                time.sleep(6)
                say = self._messages()
                after = self.schedule()
                if not after:
                    raise RegistrationRefused(f"the page showed no schedule after choosing a section. {say}".strip())
                return after
        raise RegistrationRefused(f"section {section.number} of course {code} is not in the page's list any more")

    def remove(self, code: str) -> list:
        """Stage the drop of a course held under this code in the schedule table."""
        self._need_armed()
        for index, row in enumerate(self._rows(SCHEDULE)):
            held = rs.parse_registered(row["cells"])
            if held and held.code == code:
                self._pace()
                self.page.locator(f"{SCHEDULE} tr").nth(index).locator("button, a").first.click()
                time.sleep(2)
                self.page.locator(".ui-dialog:visible").filter(has_text="ازالتها").locator("button", has_text="نعم").first.click()
                time.sleep(6)
                return self.schedule()
        raise RegistrationRefused(f"course {code} is not in the schedule table")

    def confirm(self, password: str) -> str:
        """Confirm the schedule (the portal asks for the account password). Returns what the page then said."""
        self._need_armed()
        self._pace()
        self.page.get_by_role("button", name="تثبيت الجدول").first.click()
        time.sleep(3)
        dialog = self.page.locator(".ui-dialog:visible").filter(has=self.page.locator('input[type="password"]')).first
        dialog.locator('input[type="password"]').first.fill(password)
        dialog.locator("button", has_text="نعم").first.click()
        end = time.monotonic() + 40                          # the portal says so when it is done; or the dialog goes
        while time.monotonic() < end:
            time.sleep(1)
            if SUCCESS in self._text() or not dialog.is_visible():
                break
        time.sleep(3)
        return self._messages() or self._text()[-300:]

    def discard(self) -> None:
        """Throw away every unconfirmed change: leave the page and come back to it."""
        self.reset()
        try:
            self.page.goto(portal.SITE + REGISTRATION_PATH, wait_until="domcontentloaded", timeout=45000)
            time.sleep(2)
        except Exception as e:
            log.info("Registration: discarding the staged changes did not load the page (%s)", type(e).__name__)


class Session:
    """`with Session(armed) as driver:` — a headless browser holding one signed-in session."""

    def __init__(self, armed: bool = False):
        self.armed = armed

    def __enter__(self) -> Driver:
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(headless=True)
            self._context = self._browser.new_context(viewport=portal.VIEWPORT, device_scale_factor=1,
                                                      storage_state=portal.saved_session())
            page = self._context.new_page()
            page.set_default_timeout(60000)
        except Exception:
            self._pw.stop()
            raise
        return Driver(page, self._context, self.armed)

    def __exit__(self, *exc) -> None:
        try:
            portal.keep_session(self._context)
        finally:
            try:
                self._browser.close()
            finally:
                self._pw.stop()
