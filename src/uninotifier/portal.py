"""
On-demand access to the ZUJ registration portal (https://portal.zuj.edu.jo):
official grades, the transcript (passed hours) and the financial balance.

Run when you ask in the app (Read from the portal, the guest look-up) — nothing here is scheduled
or polled, and monitor.py does not import it — and, for the two features the user switches on
themselves, by the bot: Finals Watch (finals.py) and the one look at the home page's
timetable for automatic check-in (classtable.py: once, and again on Read from the portal).

Credentials come from .env, never from the app:
    PORTAL_USERNAME=...
    PORTAL_PASSWORD=...
(.env is re-read on every request, so editing it needs no restart.)

The portal asks for an emailed/texted verification code after the password
("التحقق من الأمان"). fetch() relays it through the `ask_code` callback — the
bot asks in the app and waits for the answer.

The pages behind the login were written without access to them, so the
navigation is defensive: the section is found by its menu text (Arabic or
English), every table on the page is read, and a screenshot is returned
beside the parsed text — the screenshot is the source of truth. What was on
screen is also kept in portal_debug/ (git-ignored: it holds personal data) so
the parsing can be tightened against the real pages.

The owner's session is kept (data/portal_session.json) and reused for REUSE_SECONDS after its last
read: the browser opens the student pages with its cookies and skips the sign-in. Measured
2026-10-20: a session survives 20 idle minutes, not 40; the portal never asked for a code in 26
sign-ins; its only cookies (JSESSIONID, a load-balancer route) end with the browser, so there is
no "trusted device" to keep. An ended session answers with the sign-in form (HTTP 200, same
address): then it signs in as usual. A guest's sign-in never touches the owner's session.
"""

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field

from dotenv import dotenv_values

from uninotifier import degreeplan
from uninotifier import failsafe
from uninotifier import fileio
from uninotifier import gradebook
from uninotifier import maintenance
from uninotifier import paths
from uninotifier import signin_guard

# The page readers (pure: HTML and tables in, data out) are in portal_pages.
from uninotifier.portal_pages import (
    STATUS_RE, clean_tables, english_term, find_figures, parse_balance, parse_results,
    parse_transcript, passed_hours, split_ahead, timetable_rows)

log = logging.getLogger("uninotifier")

ENV_FILE = paths.ENV_FILE
DEBUG_DIR = paths.DATA / "portal_debug"
SITE = "https://portal.zuj.edu.jo"
LOGIN_URL = f"{SITE}/faces/ui/login.xhtml"
ENV_USERNAME, ENV_PASSWORD = "PORTAL_USERNAME", "PORTAL_PASSWORD"
SITE_NAME = "registration portal"

LOGIN_TIMEOUT = 120          # seconds for the whole sign-in, verification included
CODE_SETTLE = 8              # seconds to wait for a submitted code before judging it
MAX_CODE_TRIES = 3
VIEWPORT = {"width": 1400, "height": 1000}
SCALE = 2
MAX_SHOT_HEIGHT = 8000       # CSS px; Chromium can't render taller than ~16k device px
SESSION_FILE = paths.DATA / "portal_session.json"
REUSE_SECONDS = 15 * 60      # a session idle longer than this is not tried (it survives 20 min idle, not 40)
HOME_PATH = "/faces/ui/pages/student/index.xhtml"
PLAN_PATH = "/faces/ui/pages/student/plan/index.xhtml"                       # "جميع خطة الطالب"

# Each section's page address (read from the portal's own menu), and — as a
# fallback should an address ever change — the menu text to look for.
SECTIONS = {
    "grades": {
        "title": "Grades",
        "path": "/faces/ui/pages/student/courseResult/index.xhtml",          # "نتائج المواد"
        "match": r"نتائج|علامات|العلامات|Grades?|Results?|Marks",
        "skip": r"كشف|Transcript",
    },
    "transcript": {
        "title": "Transcript",
        "path": "/faces/ui/pages/student/transcript/index.xhtml",            # "السجل الاكاديمي"
        "match": r"كشف\s*(?:العلامات|الدرجات)|السجل\s*الأكاديمي|Transcript|Academic\s*Record",
        "skip": r"$^",
    },
    "home": {                                   # the student's home page: the timetable
        "title": "Timetable",
        "path": "/faces/ui/pages/student/index.xhtml",
        "match": r"$^",
        "skip": r"$^",
    },
    "registration": {                           # التسجيل ← التسجيل الإلكتروني: closed outside the registration period
        "title": "Registration",
        "path": "/faces/ui/pages/student/registration/index.xhtml",           # a guess: the menu is the fallback
        "match": r"التسجيل",
        "skip": r"$^",
    },
    "balance": {
        "title": "Balance",
        "path": "/faces/ui/pages/student/financialRecord/index.xhtml",       # "السجل المالي"
        "match": r"الحساب\s*المالي|الوضع\s*المالي|الرصيد|الرسوم|المالية|Financial|Balance|Account\s*Statement|Fees",
        "skip": r"$^",
    },
}


# The bot only READS the portal. The menu fallback below clicks links by their words, so a link whose words say it
# DOES something is never clicked, whatever section is wanted: during the registration period a page may carry
# "تأكيد التسجيل" (confirm registration) or "إلغاء التسجيل" (cancel it) beside the menu entry that only opens it.
ACTION_WORDS = re.compile(
    r"تأكيد|تاكيد|إلغاء|الغاء|حذف|سحب|إضافة|اضافة|حفظ|دفع|اعتماد|إرسال|ارسال|تثبيت|موافق"
    r"|\b(?:confirm|cancel|delete|remove|drop|withdraw|add|save|pay|submit|approve|register\s+now)\b", re.I)

TIMETABLE_PAGES = 6                  # pages followed when the rows-per-page choice does not take


class PortalError(Exception):
    """Something the user should read (the message is shown in the app). `png`: the portal page as it was
    when it happened (a refused sign-in shows the portal's own words), when there was a page."""

    png: bytes | None = None


class PortalBusy(PortalError):
    """An unattended read (a watch) stepped back: someone else signed in to the account, most likely you on your phone.
    The portal keeps one session per account, so signing in again would sign you out. Nothing to tell: try later."""


@dataclass
class Result:
    section: str
    found: bool = False                      # the section's page was reached
    png: bytes | None = None                 # screenshot of that page (or of where we got stuck)
    tables: list[list[list[str]]] = field(default_factory=list)
    figures: dict[str, float] = field(default_factory=dict)
    menu: list[str] = field(default_factory=list)   # menu texts seen, when the section wasn't found
    data: dict = field(default_factory=dict)        # structured content: "semesters" / "results" / "term"


# ------------------------------------------------------------- credentials

def credentials() -> tuple[str, str] | None:
    # .env first: a process that runs for days still holds, in its environment, the password from when it started
    env = {**{k: v for k, v in os.environ.items() if k.startswith("PORTAL_")},
           **{k: v for k, v in dotenv_values(ENV_FILE).items() if k.startswith("PORTAL_") and v}}
    user, password = env.get(ENV_USERNAME), env.get(ENV_PASSWORD)
    return (user, password) if user and password else None


# ---------------------------------------------------------- pure parsing


_TRANSCRIPT_JS = """() => [...document.querySelectorAll('fieldset.ui-fieldset-toggleable')].map(f => {
    const table = f.querySelector('table');
    const clean = s => s.replace(/\\s+/g, ' ').trim();
    const cell = td => {
        const box = td.querySelector('.ui-chkbox-box');
        if (box) return box.classList.contains('ui-state-active') ? '✓' : '✗';
        const c = td.cloneNode(true);
        c.querySelectorAll('.ui-column-title').forEach(e => e.remove());
        return clean(c.innerText);
    };
    return {legend: clean(f.querySelector('legend').innerText), text: f.innerText,
            heads: table ? [...table.querySelectorAll('thead th')].map(th => clean(th.innerText)) : [],
            rows: table ? [...table.querySelectorAll('tbody tr')].map(tr => [...tr.cells].map(cell)) : []};
})"""
_RESULTS_JS = """() => ({
    term: ([...document.querySelectorAll('.ui-selectonemenu-label')]
        .map(e => e.innerText.trim()).find(t => /\\d{4}\\/\\d{4}/.test(t))) || '',
    text: document.body.innerText})"""


_GRID_JS = """() => {
    const clean = s => s.replace(/\\s+/g, ' ').trim();
    const cell = td => {
        const box = td.querySelector('.ui-chkbox-box');
        if (box) return box.classList.contains('ui-state-active') ? '✓' : '✗';
        const c = td.cloneNode(true);
        c.querySelectorAll('.ui-column-title').forEach(e => e.remove());
        return clean(c.innerText);
    };
    return [...document.querySelectorAll('table')].filter(t => t.offsetWidth || t.offsetHeight).map(t => ({
        heads: [...t.querySelectorAll('thead th')].map(th => clean(th.innerText)),
        rows: [...t.querySelectorAll('tbody tr')].map(tr => [...tr.cells].map(cell))}));
}"""


# --------------------------------------------------------------- browser

_TABLES_JS = """() => {
    const shown = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
    return [...document.querySelectorAll('table')]
        .filter(t => shown(t) && !t.querySelector('table'))
        .map(t => [...t.rows].map(r => [...r.cells].map(c => c.innerText)));
}"""
_MENU_JS = """() => [...new Set([...document.querySelectorAll('a, .ui-menuitem-text, [role=menuitem]')]
    .filter(e => e.offsetWidth || e.offsetHeight)
    .map(e => e.innerText.replace(/\\s+/g, ' ').trim())
    .filter(t => t && t.length <= 60))]"""


def read_timetable(page) -> list[dict]:
    """Every row of the home page's timetable: 15 rows a page are asked for (the choices are
    5, 10, 15); should it still be paged, the next pages are followed."""
    dropdown = page.locator('select[name$="schedules_rppDD"]')
    try:
        if dropdown.count():
            dropdown.first.select_option("15")
            page.wait_for_timeout(800)
            _settle(page)
    except Exception:
        log.exception("Portal: could not show more timetable rows per page")
    rows = []
    for _ in range(TIMETABLE_PAGES):
        rows += [r for r in timetable_rows(page.content()) if r not in rows]
        more = page.locator('[id$="schedules_paginator_bottom"] a.ui-paginator-next:not(.ui-state-disabled)')
        if not more.count():
            break
        more.first.click()
        page.wait_for_timeout(800)
        _settle(page)
    return rows


WRONG_PASSWORD = "Incorrect username or password."
KNOWN_ERRORS = {
    "اسم المستخدم / كلمة المرور غير صحيحة": WRONG_PASSWORD,
}


def _error_text(page) -> str:
    """The error the login form is showing (a PrimeFaces growl), in English
    when the message is a known one."""
    try:
        texts = page.locator(".ui-growl-error .ui-growl-message, .ui-messages-error, "
                             ".ui-message-error").all_inner_texts()
    except Exception:
        return ""
    text = re.sub(r"\s+", " ", " ".join(texts)).strip()
    return KNOWN_ERRORS.get(text, text)


def _signed_in(page) -> bool:
    """The sign-in form is gone (a page mid-navigation counts as not yet)."""
    try:
        return page.locator('#lognForm input[type="password"]').count() == 0
    except Exception:
        return False


def _sign_in_form(page) -> bool:
    """The sign-in form is on the page: the session ended (an empty page, or one that cannot be read, is not that)."""
    try:
        return page.locator('#lognForm input[type="password"]').count() > 0
    except Exception:
        return False


def login(page, username: str, password: str, ask_code) -> None:
    """Sign in. ask_code(attempt, rejected) -> str | None supplies the
    verification code when the portal asks for one (None = nobody answered)."""
    page.goto(LOGIN_URL, wait_until="networkidle", timeout=45000)
    if maintenance.detect(maintenance.page_text(page)):
        raise maintenance.unavailable(page, SITE_NAME, "the sign-in page shows a maintenance notice")
    form = page.locator("#lognForm")
    form.locator('input[type="text"]').first.fill(username)
    form.locator('input[type="password"]').first.fill(password)
    form.locator('button[type="submit"]').first.click()

    dialog = page.locator("#lognForm .ui-dialog")
    deadline = time.monotonic() + LOGIN_TIMEOUT
    submitted_at, tries = 0.0, 0
    while time.monotonic() < deadline:
        page.wait_for_timeout(1000)
        try:
            page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:
            pass                                    # ajax still running: look again
        if _signed_in(page):
            if (username, password) == credentials():       # a friend's look-up is not yours to count
                signin_guard.accepted("portal")
            return
        if dialog.count() and dialog.first.is_visible():
            if time.monotonic() - submitted_at < CODE_SETTLE:
                continue                            # a submitted code is being checked
            if tries >= MAX_CODE_TRIES:
                raise PortalError("The portal rejected the verification code three times.")
            code = ask_code(tries, tries > 0)
            if not code:
                raise PortalError("No verification code arrived in time — try the command again.")
            dialog.first.locator('input[type="password"], input[type="text"]').first.fill(code)
            dialog.first.locator("button").last.click()
            submitted_at, tries = time.monotonic(), tries + 1
            deadline = max(deadline, time.monotonic() + 30)
            continue
        message = _error_text(page)
        if message:
            if maintenance.detect(message):
                raise maintenance.unavailable(page, SITE_NAME, message)
            if message == WRONG_PASSWORD and (username, password) == credentials():
                signin_guard.refused("portal")
            raise PortalError(f"The portal refused the sign-in: {message}")
    raise maintenance.unavailable(page, SITE_NAME, "the sign-in didn't finish within two minutes")


def _open_section(page, spec: dict) -> bool:
    """Click through the menu to the section: the shortest visible entry that
    matches, then again for a sub-entry, up to three levels. Never an entry whose
    words say it does something (ACTION_WORDS) — the bot only opens pages."""
    match, skip = re.compile(spec["match"], re.I), re.compile(spec["skip"], re.I)
    clicked: set[str] = set()
    for _ in range(3):
        entries = page.locator("a:visible, .ui-menuitem-link:visible, [role=menuitem]:visible").filter(has_text=match)
        texts = [re.sub(r"\s+", " ", t).strip() for t in entries.all_inner_texts()]
        options = [(len(t), n) for n, t in enumerate(texts)
                   if t and t not in clicked and not skip.search(t) and not ACTION_WORDS.search(t)]
        if not options:
            break
        _, pick = min(options)
        clicked.add(texts[pick])
        log.info("Portal: opening “%s”", texts[pick])
        entries.nth(pick).click(timeout=10000)
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        if clean_tables(page.evaluate(_TABLES_JS)):
            return True
    return bool(clicked)


def _goto_section(page, spec: dict) -> bool:
    """Open the section by its address; if that doesn't land on a real page
    (the address changed), fall back to clicking through the menu."""
    try:
        page.goto(SITE + spec["path"], wait_until="networkidle", timeout=45000)
    except Exception:
        log.exception("Portal: could not open %s", spec["path"])
    if "login.xhtml" not in page.url and spec["path"].rsplit("/", 2)[-2] in page.url:
        return True
    log.warning("Portal: %s did not open (landed on %s) — trying the menu", spec["path"], page.url)
    return _open_section(page, spec)


def _screenshot(page) -> bytes | None:
    try:
        height = page.evaluate("document.documentElement.scrollHeight")
        width = page.evaluate("document.documentElement.scrollWidth")
        return page.screenshot(type="png", full_page=True,
                               clip={"x": 0, "y": 0, "width": max(width, VIEWPORT["width"]),
                                     "height": min(height, MAX_SHOT_HEIGHT)})
    except Exception:
        log.exception("Portal screenshot failed")
        return None


def _keep_debug(page, section: str, png: bytes | None) -> None:
    try:
        DEBUG_DIR.mkdir(exist_ok=True)
        (DEBUG_DIR / f"{section}.html").write_text(page.content(), encoding="utf-8")
        if png:
            (DEBUG_DIR / f"{section}.png").write_bytes(png)
    except Exception:
        log.exception("Could not keep the portal debug dump")


def _settle(page) -> None:
    """Wait until the page after sign-in has really loaded: the form going
    away only means the browser started navigating."""
    for _ in range(3):
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
            page.wait_for_selector("body", state="attached", timeout=10000)
            page.evaluate("document.body.innerText.length")
            return
        except Exception:
            page.wait_for_timeout(1500)


def _read(page, script: str, default):
    """page.evaluate that survives a navigation happening underneath it."""
    for _ in range(3):
        try:
            return page.evaluate(script)
        except Exception:
            _settle(page)
    return default


def _interpret(page, result: Result, text: str) -> None:
    """Turn the section's page into figures and English lines. A page that
    doesn't read as expected is left to the generic table dump."""
    try:
        if result.section == "transcript":
            # a term registered before it starts is listed on top: kept apart, or it would be taken for this term
            semesters, ahead = split_ahead(parse_transcript(_read(page, _TRANSCRIPT_JS, [])))
            if ahead:
                result.data["ahead"] = ahead
            if any(s["courses"] for s in semesters):
                result.figures = {"passed_hours": passed_hours(semesters)}
                latest = next((s["cumulative"] for s in semesters if s["cumulative"] is not None), None)
                if latest is not None:
                    result.figures["cgpa"] = latest
                # the record computed directly: every attempt counts (failures at 35), a retaken
                # course only once — and the base for this semester's targets. Only when that rule
                # gives this record the figure the portal itself prints (gradebook.agreement)
                result.figures.update(gradebook.record_figures(semesters))
                if "unverified_cgpa" in result.figures:
                    log.warning("The record rule does not reproduce the portal's cumulative average on this "
                                "record: the portal's own figure is shown and the Grade Needed base is left alone")
                # this term's retakes: {code: the old attempt as recorded}, for Grade Needed
                report = gradebook.season_report(semesters, {})
                result.data["retakes"] = {c["code"]: c["replaces"] for c in report["courses"]
                                          if c["replaces"] is not None}
                status = STATUS_RE.search(text or "")
                if status:
                    result.data["status"] = status.group(1)
                result.data.update(semesters=semesters)
        elif result.section == "balance":
            info = parse_balance(text, result.tables)
            if info["total"] is not None:
                result.figures = {"balance": info["total"]}
        elif result.section == "registration":
            result.data["open"] = not re.search(r"غير\s*مسموح|not\s*allowed", text or "", re.I)
            result.data["said"] = re.sub(r"\s+", " ", next((ln for ln in (text or "").splitlines()
                                                           if re.search(r"غير\s*مسموح|not\s*allowed", ln, re.I)), "")).strip()
        elif result.section == "home":
            result.data["timetable"] = read_timetable(page)
        elif result.section == "grades":
            raw = _read(page, _RESULTS_JS, {})
            rows = parse_results(_read(page, _GRID_JS, []))
            result.data = {"results": rows, "term": english_term(raw.get("term", "")) if raw.get("term") else ""}
    except Exception as e:
        log.exception("Portal: could not interpret the %s page", result.section)
        failsafe.bug(f"portal:parse:{result.section}", f"The portal's {result.section} page could not be read", e,
                     "Its answers show the plain table and the screenshot until the reader is fixed.")


def read_plan(page) -> dict | None:
    """The student's study plan (degreeplan.py), read with the session that just read the transcript.
    None when the page does not open or does not read as a plan — the transcript is answered without
    it. Never raises."""
    try:
        page.goto(SITE + PLAN_PATH, wait_until="networkidle", timeout=45000)
        _settle(page)
        plan = degreeplan.parse(page.content())
        if plan is None:
            log.warning("Portal: the study plan page did not read as a plan (%s)", page.url.split("?")[0])
        return plan
    except Exception as e:
        log.exception("Portal: could not read the study plan")
        failsafe.bug("portal:plan", "The portal's study plan page could not be read", e,
                     "The transcript shows the hours counted from the record, without the plan's figures "
                     "and without Remaining Courses, until it is fixed.")
        return None


def saved_session(now: float | None = None) -> dict | None:
    """The owner's last session (a browser storage state), if it was used within REUSE_SECONDS."""
    try:
        saved = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(saved, dict) or (time.time() if now is None else now) - saved.get("at", 0) >= REUSE_SECONDS:
        return None
    return saved.get("state") if isinstance(saved.get("state"), dict) else None


def keep_session(context) -> None:
    """After a read: the session, and when it was last used."""
    try:
        fileio.write_json_atomic(SESSION_FILE, {"at": time.time(), "state": context.storage_state()})
    except Exception as e:                     # a session that is not kept only costs the next read a sign-in
        log.warning("Portal: could not keep the session (%s)", e)


def drop_session() -> None:
    SESSION_FILE.unlink(missing_ok=True)


# One account, one session: a sign-in elsewhere (you, on your phone or a computer) ends the bot's session, and the bot
# signing in again ends yours. The watches read every minute, so on registration day they would sign you out again and
# again. When an unattended read finds its session ended by another sign-in, it steps back for STEP_BACK_SECONDS: until
# then no unattended read signs in (one may still use a session that is alive). A read you asked for always signs in.
STEP_BACK_FILE = paths.DATA / "portal_step_back.json"
STEP_BACK_SECONDS = 30 * 60


def stepping_back(now: float | None = None) -> bool:
    try:
        until = float(json.loads(STEP_BACK_FILE.read_text(encoding="utf-8")).get("until") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    return (time.time() if now is None else now) < until


def step_back(why: str) -> PortalBusy:
    until = time.time() + STEP_BACK_SECONDS
    try:
        fileio.write_json_atomic(STEP_BACK_FILE, {"until": until})
    except OSError as e:
        log.warning("Portal: could not keep the step back (%s)", e)
    log.info("Portal: %s — someone else is signed in (most likely you): the watches do not sign in until %s",
             why, time.strftime("%H:%M", time.localtime(until)))
    return PortalBusy("Someone else is signed in to the portal: the watches wait so they do not sign you out.")


def resume(page) -> bool:
    """The saved session's cookies are in the browser: open the student home page. True when it is
    still signed in; an ended session gets the sign-in form back."""
    try:
        page.goto(SITE + HOME_PATH, wait_until="networkidle", timeout=30000)
    except Exception as e:                     # not reachable now: the sign-in will say why
        log.info("Portal: the saved session could not be opened (%s)", type(e).__name__)
        return False
    return "/pages/student/" in page.url and _signed_in(page) and page.locator("#lognForm").count() == 0


def fetch(section: str, ask_code) -> Result:
    """Sign in, open one section and read it."""
    return fetch_many([section], ask_code)[section]


def fetch_many(sections: list[str], ask_code, creds: tuple[str, str] | None = None,
               keep_debug: bool = True, extra=None, unattended: bool = False) -> dict[str, Result]:
    """Sign in once and read several sections. Raises PortalError for anything
    the user can act on (missing credentials, refused sign-in, no code).
    creds: someone else's (username, password) instead of .env's — the guest look-up;
    keep_debug=False leaves portal_debug/ (the owner's pages) untouched.
    extra: a function (page, context, results) -> dict, run after the sections on the same signed-in page; what it
    returns is kept as results["extra"].data. It never makes the whole reading fail: a failure is kept as {"error": ...}.
    unattended: a watch, not a press of yours: it raises PortalBusy instead of signing in over someone else's sign-in
    (see STEP_BACK_SECONDS)."""
    from playwright.sync_api import sync_playwright

    own = creds is None                     # the owner's request: their session may be reused and is kept
    creds = creds or credentials()
    dump = _keep_debug if keep_debug else (lambda *args: None)
    if not creds:
        raise PortalError(f"Add {ENV_USERNAME} and {ENV_PASSWORD} to your .env file first.")
    unattended = unattended and own
    if unattended and signin_guard.blocked("portal"):
        raise PortalBusy("The watches are waiting: the saved portal password was refused.")
    if unattended and stepping_back() and saved_session() is None:
        raise PortalBusy("The watches are waiting: someone else signed in to the portal a short while ago.")
    results: dict[str, Result] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page, section, signed_in = None, "", False
        try:
            state = saved_session() if own else None
            context = browser.new_context(viewport=VIEWPORT, device_scale_factor=SCALE, storage_state=state)
            page = context.new_page()
            def sign_in() -> None:
                try:
                    login(page, *creds, ask_code)
                except PortalError as e:
                    if e.png is None:
                        e.png = _screenshot(page)       # the portal's own words: what was wrong
                    raise
                except maintenance.PortalUnavailable:
                    raise
                except Exception as e:          # the form never appeared, the page didn't load, ...
                    raise maintenance.unavailable(page, SITE_NAME, e) from e

            resumed = bool(state) and resume(page)
            if unattended and not resumed:
                if state and _sign_in_form(page):
                    # a session used within the last minutes answers with the sign-in form: another sign-in ended it
                    # (the portal's own idle end is 20 minutes, a kept session is tried only within 15). Signing in now
                    # would sign that one out. (Not reachable, or a maintenance page: signed in as before, below.)
                    raise step_back("the kept session was ended")
                if stepping_back():
                    raise PortalBusy("The watches are waiting: someone else signed in to the portal a short while ago.")
            if state and not resumed:
                log.info("Portal: the saved session has ended — signing in")
            if not resumed:
                sign_in()
            signed_in = True
            _settle(page)
            log.info("Portal: %s (%s), reading %s", "session reused" if resumed else "signed in",
                     page.url.split("?")[0], ", ".join(sections))
            dump(page, f"{sections[0]}-landing", None)
            renewed = False

            def ended(where: str) -> bool:
                """The portal ended the session: it answers every address with its sign-in form, at that same address,
                which must never be read as the page. Sign in again, once a read; a session that ends twice fails it."""
                nonlocal renewed
                if not _sign_in_form(page):
                    return False
                if unattended:
                    raise step_back(f"the session ended on the way to {where}")
                if renewed:
                    raise maintenance.unavailable(page, SITE_NAME, f"the portal ended the session again ({where})",
                                                  signed_in=True)
                renewed = True
                log.warning("Portal: the session ended on the way to %s — signing in again", where)
                sign_in()
                _settle(page)
                return True

            for section in sections:
                spec = SECTIONS[section]
                found = _goto_section(page, spec)
                _settle(page)
                if ended(section):
                    found = _goto_section(page, spec)
                    _settle(page)
                    ended(section)
                result = Result(section=section, found=found)
                result.tables = clean_tables(_read(page, _TABLES_JS, [])) if found else []
                text = _read(page, "document.body.innerText", "")
                result.figures = find_figures(text)
                if found:
                    _interpret(page, result, text)
                result.png = _screenshot(page)
                if not found:
                    result.menu = _read(page, _MENU_JS, [])[:40]
                dump(page, section, result.png)
                if section == "transcript" and result.data.get("semesters"):
                    result.data["plan"] = read_plan(page)       # after the screenshot: it leaves the page
                    if result.data["plan"] is None and ended("the study plan"):
                        result.data["plan"] = read_plan(page)
                        ended("the study plan")
                    dump(page, "plan", None)
                results[section] = result
            if extra is not None:
                try:
                    results["extra"] = Result(section="extra", found=True, data=extra(page, context, results) or {})
                except Exception as e:
                    log.warning("Portal: the extra reading failed (%s)", type(e).__name__)
                    results["extra"] = Result(section="extra", found=False, data={"error": type(e).__name__})
            if own:
                keep_session(context)
            return results
        except Exception:
            if own:
                drop_session()                  # whatever went wrong, the next read starts clean
            if page is not None and signed_in:
                dump(page, f"{section or sections[0]}-error", _screenshot(page))   # whatever was on screen
            raise
        finally:
            browser.close()
