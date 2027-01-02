"""
Reading the portal: the browser (started only when needed), the plain-HTTP
scan of every course, submissions, teachers, forums, edits and lecture
links — retried after a network failure.
"""

from concurrent.futures import ThreadPoolExecutor
import logging
import time
import zlib

from playwright.sync_api import sync_playwright

from uninotifier import archive
from uninotifier import failsafe
from uninotifier import fileio
from uninotifier import lecturelinks
from uninotifier import maintenance
from uninotifier import media
from uninotifier import moodle
from uninotifier import notifier
from uninotifier import profile
from uninotifier import schedule
from uninotifier import signin_guard
from uninotifier import watchdog
from uninotifier.httpctx import HttpContext
from uninotifier.monitor import alerts, attachments, config, items, notify, state, times
from uninotifier.zuj_auth import InvalidCredentialsError, LoginError, MFARequiredError, back_on_portal, install_virtual_authenticator, is_authenticated, login_via_sso

log = logging.getLogger("uninotifier")


def new_forum_posts(saved: dict, forum_posts: dict, notify_new: bool) -> dict:
    """forum item id -> posts not seen before. A forum read for the first
    time is baselined silently, unless the forum itself is brand new (then
    everything in it is news)."""
    fresh = {}
    for item_id, posts in forum_posts.items():
        if posts is None:
            continue
        seen = saved["forums"].get(item_id)
        if seen is None:
            if notify_new and item_id not in saved["content"] and posts:
                fresh[item_id] = posts
            continue
        unseen = [p for p in posts if p["id"] not in set(seen)]
        if unseen:
            fresh[item_id] = unseen
    return fresh


def probe_due(item_id: str, now: float, since: float, manual: bool = False) -> bool:
    """Is it this archived file's turn to be asked whether the lecturer changed it? Each file has one
    moment in every FILE_PROBE_SECONDS, fixed by its id, and is due at the first check after it (`since`:
    when the files were last looked over). So they are spread evenly, and each is asked once a period
    however far apart the checks are: counting the checks' minutes instead left most files never asked
    with checks 5 minutes apart. A manual check asks about every file."""
    period = config.FILE_PROBE_SECONDS
    if manual or period <= config.SCAN_SLOT_SECONDS:
        return True
    moment = zlib.crc32(item_id.encode("utf-8")) % period
    return (now - moment) // period != (since - moment) // period


def keep_unread(found: dict, known: dict) -> None:
    """An item whose own text could not be read keeps the wording and fingerprint of the last good read;
    one never read is left without them, so the next good read baselines it silently."""
    for item_id, item in found.items():
        if not item.pop("_unread", False):
            continue
        before = known.get(item_id, {})
        for key in ("text", "hash", "hv"):
            if key in before:
                item[key] = before[key]
            else:
                item.pop(key, None)


# ------------------------------------------------------------ main flow

class Browser:
    """Playwright, started only when something really needs it: signing in,
    a screenshot, the weekly teacher refresh or the occasional deep check.
    A routine check that finds nothing new never starts it."""

    def __init__(self):
        self._pw = self._browser = self._context = self._page = None

    @property
    def started(self) -> bool:
        return self._page is not None

    @property
    def page(self):
        if self._page is None:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(headless=True)
            self._context = self._browser.new_context(
                storage_state=state.usable_session(),
                viewport=config.VIEWPORT, device_scale_factor=config.SCALE)
            self._page = self._context.new_page()
            install_virtual_authenticator(self._context, self._page)
        return self._page

    def sign_in(self, mfa_handler=None) -> None:
        """Raises MFARequiredError / InvalidCredentialsError as they are and any
        other failure as maintenance.PortalUnavailable, with a screenshot. A
        network error stays one (it is retried) unless the page shows
        maintenance. (Moodle's own maintenance page sits at /my/ and passes
        for signed in; run_scan catches it when the session is still refused.
        The dashboard itself is never scanned for the words: a course post
        about lab maintenance must not stop a healthy check.)"""
        page = self.page
        try:
            if not is_authenticated(page):
                # a password refused again and again is left alone (a press of yours tries it all the same)
                if not config.MANUAL_RUN and signin_guard.blocked("moodle"):
                    raise InvalidCredentialsError("The saved password was refused: waiting for a new one")
                try:
                    login_via_sso(page, config.USERNAME, config.PASSWORD, mfa_handler=mfa_handler)
                except InvalidCredentialsError:
                    signin_guard.refused("moodle")
                    raise
                signin_guard.accepted("moodle")
        except (MFARequiredError, InvalidCredentialsError):
            raise
        except Exception as e:
            # a page that didn't load is the network; a form that never appeared is not
            network = alerts.failure_kind(e) == "network" and "waiting for locator" not in str(e)
            if network and not maintenance.detect(maintenance.page_text(page)):
                raise
            raise maintenance.unavailable(page, config.SITE_NAME, e, signed_in=back_on_portal(page)) from e
        self.save_state()

    def cookies(self) -> list[dict]:
        self.page
        return self._context.cookies()

    def save_state(self) -> None:
        """Through fileio (a temporary file, then one replace): the browser itself writes the file
        in place, and a power cut then leaves half a session that nothing can load."""
        if self.started:
            fileio.write_json_atomic(state.SESSION_FILE, self._context.storage_state())

    def close(self) -> None:
        for closer in (lambda: self._browser.close(), lambda: self._pw.stop()):
            try:
                closer()
            except Exception:
                pass  # never started, or already gone


def pmap(fn, items: list) -> list[tuple]:
    """fn over items on a few threads: [(item, result, error)] in order. Used
    for the plain-HTTP reads only — the browser is never shared across threads."""
    def call(item):
        try:
            return item, fn(item), None
        except Exception as e:
            return item, None, e
    with ThreadPoolExecutor(config.HTTP_WORKERS) as pool:
        return list(pool.map(call, items))


def _still_open(deadline: dict, now: float) -> bool:
    if deadline.get("type") == "quiz":
        opens, closes = moodle.quiz_times(deadline)
        return (closes or opens or 0) > now
    return deadline["timestamp"] > now


def check_submissions(http, content: dict, deadlines: dict, saved: dict) -> dict:
    """Read the status of every assignment and quiz that can still be done: is
    the assignment submitted, has the quiz been attempted? One already handed in can still be taken back: it is
    read every DONE_RECHECK_SECONDS, one still to do on every run. That covers those
    with a date still ahead, brand-new ones, and those with no date at all
    (tasks.py lists them every day until they are done). A done one is flagged
    on its deadline, which stops its reminders — or, without a deadline, in
    saved["undated"]. An unreadable page keeps what was known before."""
    now = time.time()
    readers = {"assign": moodle.fetch_submission_status, "quiz": moodle.fetch_quiz_attempted}
    wanted = []
    previous = saved.get("deadlines") or {}                 # as the last run left them
    undated = saved.setdefault("undated", {})
    last_read = saved.setdefault("status_read", {})         # key -> when its page was last read
    for item_id, item in content.items():
        if item["type"] not in readers:
            continue
        key = f'{item["type"]}-{moodle.extract_cmid(item["url"])}'
        done = deadlines[key].get("submitted") if key in deadlines else undated.get(key) is True
        due_in = abs(deadlines.get(key, {}).get("timestamp", 0) - now)
        if (done and item_id in saved["content"] and not config.MANUAL_RUN and due_in > config.DONE_WATCH_SECONDS
                and now - last_read.get(key, 0) < config.DONE_RECHECK_SECONDS):
            continue
        if key in deadlines:
            # open by its dates, now or until this run: a date pulled back into the past is still read, and told
            if (_still_open(deadlines[key], now) or (key in previous and _still_open(previous[key], now))
                    or item_id not in saved["content"]):
                wanted.append((key, item))
        elif not item.get("done"):
            wanted.append((key, item))
    submissions, pages = {}, {}
    for (key, item), status, error in pmap(lambda w: readers[w[1]["type"]](http, w[1]["url"]), wanted):
        dates = moodle.PAGE_DATES.pop(item["url"], None)
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if error or status is None:
            continue
        submissions[key] = status
        last_read[key] = now
        if dates is not None:
            pages[key] = (item, dates)
        if item["type"] == "assign" and dates is not None:
            opens = dates.get("opens")
            if opens and opens > now:            # not open yet: Tasks and the message say when it does
                saved.setdefault("opens", {})[key] = item["_opens"] = opens
            else:
                saved.setdefault("opens", {}).pop(key, None)
        if key in deadlines:
            deadlines[key]["submitted"] = status
        else:
            undated[key] = status
        done = ("pending", "submitted") if item["type"] == "assign" else ("not attempted", "attempted")
        log.info("  %s %s: %s", "assignment" if item["type"] == "assign" else "quiz", item["name"], done[status])
    quiz_dates_from_pages([(k, i) for k, i in wanted if i["type"] == "quiz" and k not in deadlines],
                          http, deadlines, undated, submissions, now)
    times.watch(saved, deadlines, pages, {key for key, done in submissions.items() if done})
    return submissions


def quiz_dates_from_pages(quizzes: list, http, deadlines: dict, undated: dict, submissions: dict,
                          now: float) -> None:
    """A quiz the calendar does not list (yet — it can lag behind a quiz published a minute ago) is
    dated from what its own page says, so it is announced with its times and reminded like any
    other. The calendar's entry replaces this one on a later check; its reminder flags carry over."""
    for (key, item), dated, error in pmap(lambda q: moodle.fetch_quiz_times(http, q[1]["url"]), quizzes):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        opens, closes = dated if error is None else (None, None)
        if (closes or opens or 0) <= now:
            continue
        log.info("  quiz %s: dates read from its page", item["name"])
        deadlines[key] = {"name": item["name"], "course": item.get("course", ""), "url": item["url"],
                          "type": "quiz", "timestamp": opens or closes, "opens": opens, "closes": closes,
                          "event": "open" if opens else "close", "reminded_24h": False,
                          "reminded_1h": False, "submitted": bool(submissions.get(key) or undated.get(key))}
        undated.pop(key, None)


JUST_CLOSED_SECONDS = 2 * 86400     # an assignment found closed this long after its date closed "now": worth telling


def check_overdue(http, content: dict, deadlines: dict, undated: dict | None = None) -> list[str]:
    """An assignment is over only when it is handed in. Until then it is followed past its date:

    * Overdue but Moodle still takes a submission (a date left over from last year's copy of the
      course, late work accepted): "late_open" — tasks.py lists it until it is handed in. Moodle's
      own "done" mark does not end it: opening the page can set that mark by itself.
    * Found closed while not handed in: "late_open" False, and — when it was open before, or its date
      passed within JUST_CLOSED_SECONDS — a "closed" notice (timed.send_assignment_notices).
    * Gone from the course while it was still to do: asked for by its own address; when Moodle says
      it does not exist, a "removed" notice, after which the entry is dropped.
    * No date at all and marked done: read too, so `undated` says whether it is really finished
      (handed in, or closed) rather than only marked.

    One found closed is not read again. Returns the keys that are still open."""
    now = time.time()
    undated = {} if undated is None else undated
    present = {f'assign-{moodle.extract_cmid(item["url"])}': item
               for item in content.values() if item["type"] == "assign"}
    wanted = []
    for key, item in present.items():
        deadline = deadlines.get(key)
        if deadline:
            if (deadline["timestamp"] <= now and not deadline.get("submitted")
                    and deadline.get("late_open") is not False):
                wanted.append((key, item))
        elif item.get("done") and undated.get(key) is not True:
            wanted.append((key, item))
    still_open = []
    for (key, item), found, error in pmap(lambda w: moodle.fetch_submission_state(http, w[1]["url"]), wanted):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if error or found is None:
            continue
        deadline = deadlines.get(key)
        if deadline is None:
            undated[key] = found["submitted"] or not found["accepting"]
            continue
        was = deadline.get("late_open")
        deadline["submitted"] = found["submitted"]
        deadline["late_open"] = found["accepting"] and not found["submitted"]
        if deadline["late_open"]:
            still_open.append(key)
        elif not found["submitted"] and (was or (was is None and now - deadline["timestamp"] <= JUST_CLOSED_SECONDS)):
            deadline["notice"] = "closed"
        log.info("  overdue assignment %s: %s", item["name"], "submitted" if found["submitted"]
                 else "still accepts a submission" if found["accepting"] else "closed")
    gone = [(key, d) for key, d in deadlines.items()
            if d.get("type") == "assign" and key not in present and not d.get("submitted") and not d.get("notice")
            and (d.get("timestamp", 0) > now or d.get("late_open"))]
    for (key, deadline), exists, error in pmap(
            lambda w: moodle.activity_exists(http, w[1].get("url", "").split("&")[0]), gone):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if exists is False:
            deadline.update(notice="removed", late_open=False)
            log.info("  assignment %s was removed from the course", deadline.get("name"))
    return still_open


def drop_closed(http, content: dict, found: list) -> None:
    """The activity indexes also list what is closed to this student (another group's work). What the course tree
    missed is kept only if it opens for you: the tree itself never lists a closed one, and it brings it in the moment
    it opens. One that could not be asked about is kept."""
    for key, answer, error in pmap(lambda k: moodle.activity_state(http, content[k]["url"]), found):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if answer in ("restricted", "hidden", "gone"):
            log.info("  %s is closed to you: not listed", content[key].get("name"))
            del content[key]


def check_hidden(http, content: dict, deadlines: dict) -> None:
    """An assignment or quiz the instructor hid stays in Moodle's calendar but leaves the course page: asked for by its
    own address, and while that leads away from it (moodle.activity_state) it is "hidden" — no task, no reminder.
    Back on the course page, or shown again, it is one once more. One Moodle still shows off the page (a restricted
    one) is asked about once an hour, not every minute."""
    now = time.time()
    on_page = {f'{item["type"]}-{moodle.extract_cmid(item["url"])}' for item in content.values()
               if item["type"] in ("assign", "quiz")}
    ask = []
    for key, deadline in deadlines.items():
        if deadline.get("type") not in ("assign", "quiz"):
            continue
        if key in on_page:
            deadline.pop("hidden", None)
            deadline.pop("asked", None)
            continue
        if now - deadline.get("asked", 0) < config.HIDDEN_CHECK_SECONDS:
            continue
        closes = moodle.quiz_times(deadline)[1] if deadline["type"] == "quiz" else None
        if (not deadline.get("submitted") and not deadline.get("notice")
                and ((closes or deadline.get("timestamp", 0)) > now or deadline.get("late_open"))):
            ask.append((key, deadline))
    for (key, deadline), answer, error in pmap(
            lambda w: moodle.activity_state(http, w[1].get("url", "").split("&")[0]), ask):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if answer is None:
            continue                                    # could not be told: asked again on the next run
        deadline["asked"] = now
        if answer in ("shown", "restricted"):           # one with a date of yours stays, even while closed
            deadline.pop("hidden", None)
        elif not deadline.get("hidden"):
            deadline["hidden"] = True
            log.info("  %s is hidden on Moodle: not a task", deadline.get("name"))


def check_removed_marks(http, content: dict, records: dict) -> None:
    """A marked quiz that left the course page keeps its mark (web/data.py) unless the instructor deleted it (a quiz
    set again in its place would be counted twice): its address then answers that it does not exist. Asked once a day."""
    now = time.time()
    on_page = {f'quiz-{moodle.extract_cmid(item["url"])}' for item in content.values() if item["type"] == "quiz"}
    current = {item["course"] for item in content.values()}
    ask = []
    for key, record in records.items():
        if not key.startswith("quiz-"):
            continue
        if key in on_page:
            record.pop("gone", None)
            record.pop("asked", None)
        elif (record.get("grade") and record.get("url") and record.get("course") in current
                and now - record.get("asked", 0) >= config.GRADE_RECHECK_SECONDS):
            ask.append((key, record))
    for (key, record), answer, error in pmap(lambda w: moodle.activity_state(http, w[1]["url"]), ask):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if answer is None:
            continue
        record["asked"] = now
        if answer == "gone":
            record["gone"] = True
        else:
            record.pop("gone", None)


def _last_moment(kind: str, deadline: dict) -> float:
    """When a task closed or fell due (a quiz without a closing time: when it opened); 0 when it says neither."""
    opens, closes = moodle.quiz_times(deadline) if kind == "quiz" else (None, deadline.get("timestamp"))
    return closes or opens or 0


def _grade_due(kind: str, deadline: dict | None, done: bool, record: dict, now: float) -> bool:
    """Is it time to look for this task's mark? Only once there can be one — a
    quiz that has opened, an assignment handed in or past its due date — for
    GRADE_WATCH_SECONDS after that moment, every GRADE_CHECK_SECONDS (after GRADE_OLD_AFTER_SECONDS, every
    GRADE_OLD_CHECK_SECONDS); a mark
    already found is looked at once a day, in case it is corrected. A task first
    seen when it was already dated longer ago than that (a course copied from an
    earlier year keeps its old dates) is looked at then, and once a day for
    GRADE_WATCH_SECONDS after."""
    if deadline:
        opens, closes = moodle.quiz_times(deadline) if kind == "quiz" else (None, deadline["timestamp"])
        started = (opens or closes or 0) <= now if kind == "quiz" else (done or closes <= now)
        last_moment = _last_moment(kind, deadline)
    else:
        started, last_moment = done, record.get("since", now)
    if not started:
        return False
    if last_moment and now - last_moment > config.GRADE_WATCH_SECONDS and (record.get("old") or not record):
        return not record or (now - record.get("since", 0) <= config.GRADE_WATCH_SECONDS
                              and now - record.get("checked", 0) >= config.GRADE_RECHECK_SECONDS)
    if now - max(last_moment, record.get("since", 0)) > config.GRADE_WATCH_SECONDS:
        return False
    recent = now - max(last_moment, record.get("since", 0)) <= config.GRADE_OLD_AFTER_SECONDS
    wait = (config.GRADE_RECHECK_SECONDS if record.get("grade")
            else config.GRADE_CHECK_SECONDS if recent else config.GRADE_OLD_CHECK_SECONDS)
    return now - record.get("checked", 0) >= wait


def check_grades(http, content: dict, deadlines: dict, saved: dict) -> dict:
    """Look for the mark of every assignment and quiz that can have one by now
    (see _grade_due) on its own page. A mark is kept in saved["grades"][key];
    returns {key: item} for the marks that are new or changed — the ones to
    tell. A quiz page that lists an attempt also flags the quiz as attempted:
    it is read here after closing, when check_submissions no longer does."""
    now = time.time()
    records = saved.setdefault("grades", {})
    undated = saved.setdefault("undated", {})
    tasks = {f'{item["type"]}-{moodle.extract_cmid(item["url"])}': item
             for item in content.values() if item["type"] in ("assign", "quiz")}
    for key, record in records.items():         # named while it is still known: it may leave the course page
        source = tasks.get(key) or deadlines.get(key)
        if source and source.get("name") and source.get("course"):
            record.update(name=source["name"], course=source["course"], url=source.get("url"))
    wanted = []
    for key, item in tasks.items():
        deadline = deadlines.get(key)
        done = bool((deadline or {}).get("submitted") or undated.get(key) or item.get("done"))
        if _grade_due(item["type"], deadline, done, records.get(key, {}), now):
            wanted.append((key, item))
    for (key, item), found, error in pmap(lambda w: moodle.fetch_task_page(http, w[1]["url"]), wanted):
        if isinstance(error, moodle.SessionExpiredError):
            raise error
        if error:
            continue
        attempted, grade = found
        ended = _last_moment(item["type"], deadlines[key]) if key in deadlines else 0
        old = bool(ended) and now - ended > config.GRADE_WATCH_SECONDS
        if attempted is None and grade is None and item["type"] == "quiz" and not old:
            continue                                    # unreadable: try again next run
        record = records.setdefault(key, {"since": now, **({"old": True} if old else {})})
        if not old:
            record.pop("old", None)                     # its date was moved ahead: the usual pace again
        record.update(checked=now, name=item["name"], course=item["course"], url=item["url"])
        if attempted and key in deadlines and not deadlines[key].get("submitted"):
            deadlines[key]["submitted"] = True
            log.info("  quiz %s: attempted", item["name"])
        if grade and grade != record.get("grade"):
            record["grade"] = grade
            log.info("  grade of %s: %s", item["name"], grade)
    # every mark not told yet — one whose message failed is owed until it goes out
    return {key: item for key, item in tasks.items()
            if records.get(key, {}).get("grade") and records[key].get("told") != records[key]["grade"]}


def refresh_teachers(browser: Browser, courses: dict, saved: dict) -> None:
    """Teacher names change rarely: re-read them at most once a week (the only
    routine use of the browser). saved['teachers'] =
    {'fetched': ts, 'by_course': {course_id: [...]}}."""
    teachers = saved["teachers"]
    # a refresh that read nothing is tried again sooner — but not on every check: each try starts
    # the browser and can wait up to 90 s per course
    wait = config.TEACHERS_REFRESH_SECONDS if teachers.get("by_course") else config.TEACHERS_RETRY_SECONDS
    if "fetched" in teachers and time.time() - teachers["fetched"] < wait:
        return
    by_course = dict(teachers.get("by_course", {}))
    for course_id in courses:
        found = moodle.fetch_teachers(browser.page, course_id)
        if found is not None:
            by_course[course_id] = found
    saved["teachers"] = {"fetched": time.time(), "by_course": by_course}


def edited_items(saved: dict, content: dict) -> list[str]:
    """Items whose text (label, page, description, section summary) changed
    since the last run. Items saved before fingerprints existed are
    baselined silently."""
    return [iid for iid, item in content.items()
            if item.get("hash") and saved["content"].get(iid, {}).get("hash")
            and item.get("hv") == saved["content"][iid].get("hv")   # an older digest() made that fingerprint: re-baseline, not an edit
            and item["hash"] != saved["content"][iid]["hash"]]


def run_scan(saved: dict, notify_new: bool, mfa_handler=None) -> dict:
    """Read the portal. Almost everything is plain HTTP with the saved session
    cookies (a few seconds); the browser starts only for signing in, screenshots,
    the weekly teacher refresh and the deep check every DEEP_CHECK_SECONDS.
    Returns a dict:
      courses, content, deadlines
      artifacts    item id -> processing result for every item that needed a
                   download or a notification this run
      updates      item id -> the freshly downloaded modified file version
      edits        item id -> screenshots of an item whose text was edited
      posts        forum item id -> new forum posts (attachments downloaded)
      forum_posts  forum item id -> every post id read this run (None = unreadable)
      submissions  'assign-<cmid>' -> True/False for assignments read this run
      link_changes meeting links first seen this run (their screenshots are saved)
      seconds, browser_used"""
    started = time.monotonic()
    browser = Browser()
    try:
        http = HttpContext.from_state_file(state.SESSION_FILE)
        sesskey = http.sesskey() if http else None
        if not sesskey:
            log.info("The saved session is not valid — signing in")
            browser.sign_in(mfa_handler)
            http = HttpContext.from_cookie_list(browser.cookies())
            sesskey = http.sesskey()
            if not sesskey:
                raise maintenance.unavailable(browser.page, config.SITE_NAME,
                                              "signed in, but the portal did not accept the session")

        try:        # your name and photo for the app's Me page: from the page just read, the photo only when it changed
            profile.keep(http, getattr(http, "profile_seen", None))
        except Exception as e:
            log.exception("Could not keep the profile")
            failsafe.bug("monitor:profile", "Your name and photo could not be kept", e,
                         "The app's Me page shows them as last kept; nothing else is affected.")
        courses = moodle.fetch_courses(http, sesskey)
        deadlines = moodle.update_deadlines(
            saved["deadlines"], moodle.fetch_deadline_events(http, sesskey))
        try:        # before a folder is made or anything is named: a course renamed on Moodle is still that course
            schedule.learn_course_names(courses)
        except Exception as e:
            log.exception("Could not learn the course names")
            failsafe.bug("monitor:names", "The course names could not be remembered", e,
                         "A course renamed on Moodle may show without its timetable until this is fixed.")
        for course in courses.values():
            archive.ensure_course_tree(course["name"])

        if not courses and saved["courses"]:
            raise watchdog.LayoutChanged(watchdog.NO_COURSES)
        content, failed_courses = {}, []
        scans = pmap(lambda c: moodle.scan_course(http, sesskey, c[0], c[1]), list(courses.items()))
        for (course_id, course), found, error in scans:
            if isinstance(error, moodle.SessionExpiredError):
                raise error
            if error is not None:
                log.error("Course %s: %r — reading its page in the browser instead", course["name"], error)
                try:
                    found = moodle.scan_course_in_browser(browser.page, course_id, course)
                except Exception:
                    failed_courses.append(course_id)
                    log.exception("Failed scanning course %s — skipping it this run", course["name"])
                    continue
                # The browser read is much poorer than the course tree: no section descriptions, wording or
                # done marks, and some names and kinds read differently. Everything known already stays as the
                # last good read left it (or it would be announced as new, and an edit made meanwhile would
                # be lost); only what is new is taken from the browser.
                for item_id, item in saved["content"].items():
                    if item_id.split("-", 1)[0] == course_id:
                        found[item_id] = dict(item)
            keep_unread(found, saved["content"])
            content.update(found)
        # A course that reads far shorter than before is treated as unreadable this run
        # (watchdog.py): the page layout may have changed, and its known items must not vanish.
        # Only a course that was read is judged: one whose page did not load (the network) is not a changed page,
        # it already keeps its items below, and must not raise "Moodle looks different" or count toward accepting.
        read = {cid: course for cid, course in courses.items() if cid not in failed_courses}
        gone, anomalies = watchdog.check_courses(read, content, saved["content"])
        protect, accepted = watchdog.review(saved["layout"], gone, anomalies, courses, time.time(), skipped=failed_courses)
        for cid in protect:
            log.warning("Course %s read far shorter than before — keeping its known items", courses[cid]["name"])
            failed_courses.append(cid)
            content = {iid: it for iid, it in content.items() if watchdog.course_id(iid) != cid}
        # A course that failed to scan keeps its previously known items, so
        # they aren't mistaken for new ones next time.
        for item_id, item in saved["content"].items():
            if item_id.split("-", 1)[0] in failed_courses:
                content.setdefault(item_id, item)

        if time.time() - saved["deep"].get("at", 0) > config.DEEP_CHECK_SECONDS:
            log.info("Deep check: confirming assignments and quizzes through the activity indexes")
            from_tree = set(content)
            for course_id, course in courses.items():
                if course_id not in failed_courses:
                    moodle.deep_check(browser.page, course_id, course["name"], content)
            drop_closed(http, content, [key for key in content if key not in from_tree])
            saved["deep"] = {"at": time.time()}

        submissions = check_submissions(http, content, deadlines, saved)
        check_overdue(http, content, deadlines, saved.setdefault("undated", {}))
        check_hidden(http, content, deadlines)
        grades = {}
        for key, item in check_grades(http, content, deadlines, saved).items():
            grades[key] = {"item": item, "grade": saved["grades"][key]["grade"], "shots": []}
            if notify_new:
                try:
                    grades[key]["shots"], _ = items.capture_screens(browser.page, item["url"], "#region-main")
                except Exception:
                    log.exception("Could not picture the grade of %s", item["name"])
        check_removed_marks(http, content, saved["grades"])
        try:
            refresh_teachers(browser, courses, saved)
        except Exception as e:
            log.exception("Teacher refresh failed")
            failsafe.bug("monitor:teachers", "Reading the instructors' names failed", e,
                         "It is tried again on every check (with the browser) until it works.")

        artifacts = {}
        for item_id, item in content.items():
            is_new = item_id not in saved["content"]
            needs_file = (item["type"] in media.FILE_TYPES and item_id not in saved["files"]
                          and items.file_due(saved, item_id, time.time(), manual=config.MANUAL_RUN))
            wants_shot = is_new and notify_new and not media.silent_container(item)
            if not (needs_file or wants_shot):
                continue
            log.info("  processing %s: %s", item["type"], item["name"])
            try:
                artifacts[item_id] = art = items.fetch_item(http, sesskey, item_id, item, saved, time.time())
            except Exception as e:
                log.exception("Failed processing %s", item["name"])
                failsafe.bug("monitor:item", "A new item could not be processed", e,
                             f"“{item['name']}” is announced without its file or details.")
                artifacts[item_id] = art = {"kind": "unknown"}
            if wants_shot:
                # tick first, so the screenshot already shows "Done"
                items.auto_complete(http, sesskey, item, art)
                if items.needs_screenshot(art):
                    art["shots"], art["truncated"] = items.capture_screens(
                        browser.page, *moodle.screenshot_target(item))

        # A Teams meeting saved before its join link was read (or whose page
        # failed to load): read it again, quietly, so the lecture reminders get it.
        for item_id, item in content.items():
            if (item["type"] in media.MEETING_TYPES and item_id not in artifacts and item_id in saved["content"]
                    and not saved["content"][item_id].get("target")):
                artifacts[item_id] = items.process_item(http, sesskey, item)

        files = {}
        try:
            files = attachments.fetch(http, content, saved)
        except moodle.SessionExpiredError:
            raise
        except Exception as e:
            log.exception("Reading the assignments' files failed")
            failsafe.bug("monitor:assignment-files", "The files inside assignments could not be read", e,
                         "It is tried again on the next check.")

        edits = {}
        for item_id in edited_items(saved, content):
            item = content[item_id]
            log.info("  content edited: %s", item["name"])
            shots, truncated = items.capture_screens(browser.page, *moodle.screenshot_target(item))
            edits[item_id] = {"shots": shots, "truncated": truncated,
                              "old_text": saved["content"][item_id].get("text")}

        forum_posts = {}
        forums = [(iid, it) for iid, it in content.items() if it["type"] == "forum"]
        for (item_id, item), posts_read, error in pmap(
                lambda f: moodle.fetch_forum_posts(http, sesskey, f[1]["url"]), forums):
            if isinstance(error, moodle.SessionExpiredError):
                raise error
            if error is not None:
                log.error("Could not read forum %s: %r", item["name"], error)
            forum_posts[item_id] = None if error else posts_read
        anomalies += watchdog.check_forums(forum_posts)
        posts = new_forum_posts(saved, forum_posts, notify_new)
        for item_id, fresh in posts.items():
            log.info("  %d new post(s) in %s", len(fresh), content[item_id]["name"])
            for post in fresh:
                notify.download_attachments(http, post)
                # the post as it looks on the portal: the message carries the picture, not the wording again
                post["_shots"], _ = items.capture_screens(browser.page, post["url"], f'#p{post["id"]}')

        updates = {}
        archived = [(iid, it) for iid, it in content.items()
                    if it["type"] == "resource" and saved["files"].get(iid) and iid not in artifacts]
        now = time.time()
        since = saved.get("probed", {}).get("at") or now - config.SCAN_SLOT_SECONDS
        probes = [(iid, it) for iid, it in archived if probe_due(iid, now, since, manual=config.MANUAL_RUN)]
        saved["probed"] = {"at": now}
        log.info("File update check: %d of %d archived file(s) are due", len(probes), len(archived))
        shared = archive.shared_paths(saved["files"])   # one file, several items: never retired
        for (item_id, item), art, error in pmap(
                lambda f: items.check_file_update(http, f[1], saved["files"][f[0]],
                                                  archive.is_shared(saved["files"][f[0]], shared)), probes):
            if error is not None:
                log.error("Update check failed for %s: %r", item["name"], error)
            elif art:
                updates[item_id] = art

        link_changes = detect_lecture_links(browser, saved, content, artifacts, forum_posts)

        # Keep the cookie file current: the app's Mark as done reuses it
        # without a browser.
        if browser.started:
            browser.save_state()
        else:
            http.save_cookies(state.SESSION_FILE)
        seconds = round(time.monotonic() - started, 1)
        log.info("Portal read in %.1f s (%s)", seconds, "browser used" if browser.started else "no browser")
        return {"courses": courses, "content": content, "deadlines": deadlines,
                "artifacts": artifacts, "updates": updates, "edits": edits,
                "posts": posts, "forum_posts": forum_posts, "submissions": submissions, "grades": grades,
                "link_changes": link_changes, "attachments": files, "seconds": seconds, "browser_used": browser.started,
                "anomalies": anomalies, "accepted": accepted}
    finally:
        browser.close()


def scan_with_retries(saved: dict, notify_new: bool, mfa_handler=None) -> dict:
    """run_scan, run again after a network failure (SCAN_RETRY_SECONDS) — a
    dropped connection or a slow handshake fails one attempt, not the check.
    Sign-in problems and other errors are not retried: repeating them changes
    nothing (and could repeat a Microsoft verification prompt)."""
    for attempt in range(1, len(config.SCAN_RETRY_SECONDS) + 2):
        try:
            result = run_scan(saved, notify_new, mfa_handler)
            state.SUMMARY["attempts"] = attempt
            return result
        except (LoginError, maintenance.PortalUnavailable):
            raise
        except Exception as e:
            if alerts.failure_kind(e) != "network" or attempt > len(config.SCAN_RETRY_SECONDS):
                raise
            wait = config.SCAN_RETRY_SECONDS[attempt - 1]
            log.warning("Check attempt %d/%d hit a network error (%s) — retrying in %d s",
                        attempt, len(config.SCAN_RETRY_SECONDS) + 1, notifier.redact(f"{type(e).__name__}: {e}")[:300],
                        wait)
            time.sleep(wait)
    raise AssertionError("unreachable")


def detect_lecture_links(browser: Browser, saved: dict, content: dict, artifacts: dict,
                         forum_posts: dict) -> list[dict]:
    """Record meeting links that appeared on the portal and keep a screenshot
    of the post or section that published each one. Never raises."""
    try:
        # URL activities keep their resolved destination, so a meeting link
        # behind one is recognised on every run, not only the first.
        for iid, item in content.items():
            target = artifacts.get(iid, {}).get("target") or saved["content"].get(iid, {}).get("target")
            if target:
                item["target"] = target
        changes = lecturelinks.update_from_portal(content, forum_posts)
    except Exception as e:
        log.exception("Lecture link detection failed")
        failsafe.bug("monitor:links", "Looking for online-lecture links failed", e,
                     "A new Teams/Zoom link may not reach the lecture alerts.")
        return []
    for change in changes:
        try:
            shots, _ = items.capture_screens(browser.page, *change["shot"])
            if shots:
                lecturelinks.save_shot(change["course"], shots[0])
        except Exception:
            log.exception("Could not keep the screenshot of the link source")
    return changes
