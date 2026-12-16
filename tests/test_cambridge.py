"""Cambridge One: its assignments and its own sign-in."""

from support import (_fresh_failsafe, OUTBOX)

import json
import os
import tempfile
from datetime import date
from datetime import datetime
from pathlib import Path

import playwright.sync_api as _playwright_api
from uninotifier import failsafe
from uninotifier import notifier


def test_cambridge_one_assignments():
    """Cambridge One (temporary): the feed's address comes from the page's; the watch needs
    CAMBRIDGE_UNTIL and stops after it. The parser finds an assignment's fields under the usual
    names (or one level down), dates as ms / s / ISO, and falls back to a fingerprint id. The
    first feed is a baseline; a new assignment is a 🚨 alert with the screenshot and 🔗 Open in
    Cambridge One, seen only once it reached you; a moved due date and a removal (missing
    twice) are told; the 24 h reminder goes once per due date and only for "not submitted". A
    refused session is renewed once in the browser, else the owner is told once to --login and
    nothing is retried until the session file changes; network blips stay quiet for an hour.
    Its session cookies and any JWT are masked in logs."""
    import requests
    from uninotifier import cambridge

    page = "https://www.cambridgeone.org/class/learner/org_test/class/c-1/assignments"
    assert cambridge.feed_url(page) == "https://www.cambridgeone.org/class/apigateway/org_test/class/c-1/learner/assignments"
    for bad in ("https://www.cambridgeone.org/dashboard/learner/dashboard", "https://example.invalid/x"):
        try:
            cambridge.feed_url(bad)
            raise AssertionError(bad)
        except ValueError:
            pass

    recorded = json.loads((Path(__file__).resolve().parent / "fixtures" / "cambridge_feed.json").read_text(encoding="utf-8"))
    assert cambridge.parse(recorded) == [] and cambridge.class_title(recorded).startswith("Teacher. B2")

    t = 1_800_000_000.0
    ms = lambda seconds: int(seconds * 1000)          # noqa: E731
    a1 = {"uuid": "a1", "title": "Unit 1 Writing_task", "due_date": ms(t + 3 * 86400), "status": "not_started"}
    a2 = {"assignment": {"name": "Unit 2 Reading"}, "endDate": "2027-01-10T21:00:00Z", "submitted": True}
    a3 = {"id": 7, "name": "Unit 3 Quiz", "state": "something new"}
    p1, p2, p3 = cambridge.parse({"assignmentsData": {"entities": [a1, a2, a3, "junk"]}})
    assert (p1["id"], p1["due"], p1["submitted"]) == ("a1", t + 3 * 86400, False)
    assert p2["title"] == "Unit 2 Reading" and p2["id"].startswith("fp-") and p2["submitted"] is True
    assert p2["due"] == datetime.fromisoformat("2027-01-10T21:00:00+00:00").timestamp()
    assert (p3["id"], p3["due"], p3["submitted"]) == ("7", None, None)
    assert cambridge.to_epoch(1_800_000_000) == 1_800_000_000 and cambridge.to_epoch("soon") is None
    assert "fields" not in p1 and p1["activities"] == [], "no raw field dump any more"

    # the real assignment (2026-10-21): its id, a short title, the activities, and the submission rule
    real = json.loads((Path(__file__).resolve().parent / "fixtures" / "cambridge_assignment.json").read_text(encoding="utf-8"))
    entity = real["assignmentsData"]["entities"][0]
    [a] = cambridge.parse(real)
    assert a["id"] == entity["assigned_path_id"] and a["title"] == "Assignment 1"
    assert a["full_title"] == "Assignment 1, Ross. B2. sec. 27 . 3:30-5:00"
    assert (a["start"], a["due"]) == (entity["startdate"] / 1000, entity["duedate"] / 1000)
    assert len(a["activities"]) == 15 and a["activities"][0]["name"] == "Vocabulary: Character adjectives 1"
    assert a["submitted"] is False, "not started: not submitted"
    text = cambridge.new_message(a, cambridge.class_title(real), 1_792_540_000)
    lines = text.splitlines()
    assert lines[:6] == ["🚨 *New Assignment — Cambridge One*", "📘 *Course:* English Communication Skills",
                         "🏫 *Class:* Ross. B2. sec. 27 . 3:30-5:00", "📌 *Title:* Assignment 1",
                         f"🗓️ *Opens:* {notifier.format_timestamp(a['start'])}",
                         f"🕐 *Due Date:* {notifier.format_timestamp(a['due'])}"], lines[:6]
    assert lines[6:8] == ["", "📋 *Activities (15):*"] and lines[8] == "• Vocabulary: Character adjectives 1"
    assert lines[22] == "• Writing: An article" and not any("Detected" in line for line in lines)
    for raw in ("rule_id", "sub-type", "tags", "assigned_path_id", "__analytics", "•  "):
        assert raw not in text, raw
    assert len(text) <= __import__("uninotifier.feed", fromlist=["x"]).TEXT_LIMIT, "the app keeps it whole"

    def progressed(*done_flags):
        e = json.loads(json.dumps(entity))
        for item, (submitted, status) in zip(e["items"], done_flags):
            item["__analytics"].update(submittedOnce=submitted, status=status)
        return cambridge.parse({**real, "assignmentsData": {"entities": [e]}})[0]

    all_done = [(True, "completed")] * 15
    assert progressed(*all_done)["submitted"] is True, "every activity handed in"
    assert progressed(*all_done[:14], (True, "in_complete"))["submitted"] is True,         "handed in, then opened again (or waiting for the teacher's mark): Cambridge lists it as Completed"
    assert progressed(*all_done[:14], (False, "completed"))["submitted"] is False, "one never handed in"
    played = json.loads(json.dumps(entity))
    for item in played["items"]:
        item["__analytics"].update(submittedOnce=False, completedOnce=True)
    assert cambridge.parse({**real, "assignmentsData": {"entities": [played]}})[0]["submitted"] is True,         "an activity with nothing to submit counts once it is completed"
    half = progressed(*all_done[:5])
    assert "5 of 15 activities done — 10 left" in cambridge.reminder_message(half, "", half["due"] - 3600)
    # the fallback id ignores progress: starting an activity never makes it a new assignment
    no_id = {k: v for k, v in entity.items() if k != "assigned_path_id"}
    started = json.loads(json.dumps(no_id))
    started["items"][0]["__analytics"].update(status="in_progress", launchCount=3)
    assert cambridge.fingerprint(no_id) == cambridge.fingerprint(started)
    # recorded under a fingerprint before its id was known: kept under the id, announced once
    seen = {"fp-0123456789abcdef": {"title": a["full_title"], "due": a["due"], "missing": 0}}
    reminded = {"fp-0123456789abcdef": a["due"]}
    cambridge.adopt_legacy(seen, reminded, [a])
    assert list(seen) == [a["id"]] and list(reminded) == [a["id"]]

    def feed(*entities):
        return {"classDetails": {"title": "Teacher. B2"}, "assignmentsData": {"entities": list(entities)}}

    sent: list[tuple[str, str, object]] = []
    online = [True]
    app_feed = __import__("uninotifier.feed", fromlist=["x"])

    def message(text, picture=None):
        """What the app keeps: the words, the picture beside them (made only when kept), and the link its sender gives."""
        if online[0]:
            shot = picture() if callable(picture) else picture
            sent.append(("png" if shot else "text", text, None))
        return online[0]

    def recorded(kind, markdown, url=None, extra=None):
        sent[-1] = (*sent[-1][:2], url)
        return True

    keep_files = (cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE)
    keep_calls = (notifier.send_message, app_feed.record, cambridge.fetch, cambridge.visit)
    keep_env = {k: os.environ.get(k) for k in (cambridge.ENV_URL, cambridge.ENV_UNTIL)}
    shots = []
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.SEEN_FILE, cambridge.FEED_FILE = Path(tmp) / "cambridge.json", Path(tmp) / "cambridge_feed.json"
        cambridge.STATE_FILE = Path(tmp) / "cambridge_state.json"
        notifier.send_message, app_feed.record = message, recorded
        shoot = lambda: shots.append(1) or b"png"     # noqa: E731
        _fresh_failsafe()
        try:
            # baseline, then a new assignment due in 10 h (the alert says so: no reminder on top)
            assert cambridge.apply(feed(a1), t, page, shoot)["baseline"] and not sent and not shots
            a4 = {"uuid": "a4", "title": "Unit 4", "due_date": ms(t + 10 * 3600), "status": "in_progress"}
            counts = cambridge.apply(feed(a1, a4), t + 60, page, shoot)
            assert counts["new"] == 1 and counts["reminded"] == 0 and shots == [1], counts
            kind, caption, link = sent.pop()
            assert kind == "png" and caption.startswith("🚨 *New Assignment — Cambridge One*") and "Unit 4" in caption
            assert "📘 *Course:* English Communication Skills" in caption and "uuid" not in caption
            assert link == page and not sent, "Open in the app goes to the assignments page"

            # the app could not keep it (its file busy): not seen, so the next check sends it
            a5 = {"uuid": "a5", "title": "Unit 5", "due_date": ms(t + 5 * 86400)}
            online[0] = False
            assert cambridge.apply(feed(a1, a4, a5), t + 120, page, shoot)["new"] == 0
            online[0] = True
            assert cambridge.apply(feed(a1, a4, a5), t + 180, page, shoot)["new"] == 1 and len(sent) == 1
            sent.clear()
            assert cambridge.apply(feed(a1, a4, a5), t + 240, page, shoot) == {
                "assignments": 3, "new": 0, "moved": 0, "gone": 0, "reminded": 0, "baseline": False}

            # a1's due date moves to 20 h away: told, and (not submitted) the reminder follows — once
            a1_moved = {**a1, "due_date": ms(t + 20 * 3600)}
            counts = cambridge.apply(feed(a1_moved, a4, a5), t + 300, page, shoot)
            assert counts["moved"] == 1 and counts["reminded"] == 1, counts
            assert "Due Date Changed" in sent[0][1] and "↩️ *Was:*" in sent[0][1]
            assert sent[1][1].startswith("🚨 *Reminder — Cambridge One*") and "not submitted yet" in sent[1][1]
            assert sent[1][2] == page
            sent.clear()
            assert cambridge.apply(feed(a1_moved, a4, a5), t + 360, page, shoot)["reminded"] == 0 and not sent

            # submitted, or an unknown status: no reminder
            a6 = {"uuid": "a6", "title": "Unit 6", "due_date": ms(t + 30 * 3600), "status": "weird"}
            a7 = {"uuid": "a7", "title": "Unit 7", "due_date": ms(t + 30 * 3600), "status": "submitted"}
            cambridge.apply(feed(a1_moved, a4, a5, a6, a7), t + 400, page, shoot)
            sent.clear()
            assert cambridge.apply(feed(a1_moved, a4, a5, a6, a7), t + 8 * 3600, page, shoot)["reminded"] == 0

            # gone only once it is missing twice in a row (one odd answer is not a removal)
            assert cambridge.apply(feed(a1_moved, a5, a6, a7), t + 9 * 3600, page, shoot)["gone"] == 0
            assert cambridge.apply(feed(a1_moved, a5, a6, a7), t + 10 * 3600, page, shoot)["gone"] == 1
            assert "Assignment Removed" in sent[-1][1] and "Unit 4" in sent[-1][1]
            assert json.loads(cambridge.FEED_FILE.read_text(encoding="utf-8"))["entities"][0]["uuid"] == "a1"

            # an unreadable record: set aside, told, a new baseline
            cambridge.SEEN_FILE.write_text("{broken", encoding="utf-8")
            sent.clear()
            assert cambridge.apply(feed(a1_moved), t + 11 * 3600, page, shoot)["baseline"] and not sent
            assert list(Path(tmp).glob("cambridge.corrupt-*.json"))
            assert any("Cambridge One record was unreadable" in m for m in OUTBOX), OUTBOX

            # the thread's tick: settings, renewal, waiting for --login, quiet network blips
            os.environ[cambridge.ENV_URL] = page
            os.environ.pop(cambridge.ENV_UNTIL, None)
            assert not cambridge.active(), "no end date: not watching"
            os.environ[cambridge.ENV_UNTIL] = "2027-01-31"
            assert cambridge.active(date(2027, 1, 31)) and not cambridge.active(date(2027, 2, 1))
            w = cambridge.Watcher()
            assert cambridge.tick(w, t, date(2027, 2, 1)) is None and w.ended, "past CAMBRIDGE_UNTIL the thread ends"

            cambridge.STATE_FILE.write_text(json.dumps({"cookies": [
                {"name": "c1_sid", "value": "s1", "domain": ".cambridgeone.org", "path": "/"}]}), encoding="utf-8")
            answers, renewals = [], []

            def fake_fetch(http, url):
                assert http.headers["cambridgeone-app-version"] == "v2" and http.cookies.get("c1_sid") == "s1"
                answer = answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer

            cambridge.fetch = fake_fetch
            cambridge.visit = lambda shot: renewals.append(shot) or (renewal_ok[0], None)
            renewal_ok = [True]
            today = date(2026, 11, 1)
            _fresh_failsafe()
            w = cambridge.Watcher()
            answers[:] = [cambridge.Expired("HTTP 401"), feed(a1_moved)]
            assert cambridge.tick(w, t, today) is not None and renewals == [False], "renewed once, then read"
            assert cambridge.tick(w, t + 60, today) is None and not answers, "not due yet: no request"

            renewal_ok[0] = False
            answers[:] = [cambridge.Expired("HTTP 403")]
            assert cambridge.tick(w, t + cambridge.CHECK_SECONDS, today) is None and w.blocked_at is not None
            failsafe.wait_idle()
            assert sum("sign in again" in m for m in OUTBOX) == 1, OUTBOX
            assert cambridge.tick(w, t + 2 * cambridge.CHECK_SECONDS, today) is None and len(renewals) == 2, \
                "waiting for --login: nothing is tried"
            cambridge.STATE_FILE.write_text(cambridge.STATE_FILE.read_text(encoding="utf-8") + " ", encoding="utf-8")
            os.utime(cambridge.STATE_FILE, (t, t))           # --login wrote the session again
            answers[:] = [feed(a1_moved)]
            assert cambridge.tick(w, t + 3 * cambridge.CHECK_SECONDS, today) is not None and w.blocked_at is None
            failsafe.wait_idle()
            assert any("signed in again" in m for m in OUTBOX), OUTBOX

            _fresh_failsafe()
            later = t + 4 * cambridge.CHECK_SECONDS
            for n in range(cambridge.FAILURES_BEFORE_ALERT):
                answers[:] = [requests.ConnectionError("down")]
                assert cambridge.tick(w, later + n * cambridge.RETRY_SECONDS, today) is None
                assert w.next_check == later + n * cambridge.RETRY_SECONDS + cambridge.RETRY_SECONDS
                failsafe.wait_idle()
                assert bool(OUTBOX) == (n == cambridge.FAILURES_BEFORE_ALERT - 1), (n, OUTBOX)
        finally:
            cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE = keep_files
            notifier.send_message, app_feed.record, cambridge.fetch, cambridge.visit = keep_calls
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    jwt = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0.c2lnbmF0dXJlX3Rlc3Q"       # made up: {"sub": "test"}  gitleaks:allow
    clean = notifier.redact(f"Authorization: Bearer {jwt} Cookie: c1_sid=s3cr3tSID; "
                            "glt_3_AbC-def=GltValue123; gig_loginToken_3_X=TokVal99")
    for secret in (jwt, "s3cr3tSID", "GltValue123", "TokVal99"):
        assert secret not in clean, (secret, clean)
    assert "Bearer <redacted>" in clean and "c1_sid=<redacted>" in clean, clean


def test_cambridge_signs_in_by_itself():
    """Cambridge ends a session about 72 h after the sign-in and its silent renewal does not exist
    (the login token lives 6 h), so the hidden browser signs in with CAMBRIDGE_EMAIL / _PASSWORD
    when the feed refuses the session: a valid session types nothing; an ended one fills Gigya's
    form, presses Enter and saves the new session. Cambridge's own error text makes it
    CredentialsRejected (tried again after a day, not every 6 h: a lockout is worse than waiting);
    no form, or a check only a person can pass, is a plain NeedsLogin; an address that never
    answers is a network blip, not a sign-in alert. Without the two settings nothing is typed and
    the alert says how to stop signing in by hand. The password is in no message or alert."""
    import requests
    from playwright.sync_api import Error
    from uninotifier import cambridge

    email, secret = "student@example.invalid", "fake pass #1 {with} [symbols] & spaces"
    page_url = "https://www.cambridgeone.org/class/learner/org_test/class/c-1/assignments"
    login_url = "https://www.cambridgeone.org/login?returnUrl=%2Fclass"
    scenario: dict = {}
    pages: list = []

    class Locator:
        def __init__(self, page, selector):
            self.page, self.selector = page, selector

        def locator(self, selector):
            return Locator(self.page, f"{self.selector} {selector}")

        def wait_for(self, state=None, timeout=None):
            if scenario.get("no_form"):
                raise Error("Locator.wait_for: Timeout 15000ms exceeded.")

        def fill(self, value, timeout=None):
            self.page.typed.append((self.selector, value))

        def press(self, key, timeout=None):
            self.page.pressed.append(key)

        def all_inner_texts(self):
            return scenario.get("errors", [])

    class Page:
        def __init__(self):
            self.signed, self.typed, self.pressed, self.url = bool(scenario.get("valid")), [], [], "about:blank"

        def goto(self, url, **kwargs):
            if self.signed and scenario.get("class_gone"):
                self.url = "https://www.cambridgeone.org/dashboard/learner/dashboard"
                return
            self.url = page_url if self.signed else "chrome-error://chromewebdata/" if scenario.get("offline") else login_url

        def expect_response(self, predicate, timeout=None):
            page = self

            class Waiting:
                def __enter__(self):
                    return self

                def __exit__(self, kind, value, tb):
                    if kind is None and (not page.signed or scenario.get("class_gone")):
                        raise Error("Page.expect_response: Timeout exceeded.")
                    return False
            return Waiting()

        def locator(self, selector):
            return Locator(self, selector)

        def wait_for_timeout(self, ms):
            pass

        def wait_for_url(self, predicate, timeout=None, wait_until=None):
            assert self.pressed, "nothing was submitted yet"
            if not scenario.get("accepts"):
                raise Error("Page.wait_for_url: Timeout 45000ms exceeded.")
            self.signed, self.url = True, "https://www.cambridgeone.org/"
            assert predicate(self.url) and not predicate(login_url), "leaving /login is what counts"

    class Context:
        def new_page(self):
            pages.append(Page())
            return pages[-1]

        def storage_state(self):
            return {"cookies": [{"name": "c1_sid", "value": "fresh"}], "origins": []}

    class Browser:
        def new_context(self, **kwargs):
            return Context()

        def close(self):
            pass

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda headless=True: Browser())})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def attempt(**kw):
        scenario.clear()
        scenario.update(kw)
        try:
            return cambridge.visit(False)
        except Exception as e:                       # the point is which one
            return e

    typed_in = lambda: pages[-1].typed               # noqa: E731
    form = "#gigya-login-form"
    keep_env = {k: os.environ.get(k) for k in (cambridge.ENV_URL, cambridge.ENV_UNTIL, cambridge.ENV_EMAIL,
                                               cambridge.ENV_PASSWORD)}
    keep = (_playwright_api.sync_playwright, cambridge.STATE_FILE, cambridge.fetch, cambridge.SEEN_FILE,
            cambridge.FEED_FILE)
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.STATE_FILE = Path(tmp) / "cambridge_state.json"
        cambridge.SEEN_FILE, cambridge.FEED_FILE = Path(tmp) / "cambridge.json", Path(tmp) / "cambridge_feed.json"
        _playwright_api.sync_playwright = lambda: Playwright()

        def old_session():
            cambridge.STATE_FILE.write_text(json.dumps({"cookies": [{"name": "c1_sid", "value": "old"}]}), encoding="utf-8")

        def saved():
            return json.loads(cambridge.STATE_FILE.read_text(encoding="utf-8"))["cookies"][0]["value"]

        try:
            os.environ[cambridge.ENV_URL] = page_url
            os.environ[cambridge.ENV_UNTIL] = "2027-01-31"
            os.environ[cambridge.ENV_EMAIL], os.environ[cambridge.ENV_PASSWORD] = email, secret
            assert cambridge.credentials() == (email, secret)
            for half in (cambridge.ENV_EMAIL, cambridge.ENV_PASSWORD):
                kept = os.environ.pop(half)
                assert cambridge.credentials() is None, f"{half} alone is not enough"
                os.environ[half] = kept

            old_session()
            assert attempt(valid=True) == (True, None) and typed_in() == [] and saved() == "fresh", "valid: nothing typed"

            old_session()
            assert attempt(accepts=True) == (True, None), "ended session: signs in by itself"
            assert typed_in() == [(f"{form} input[name=username]", email), (f"{form} input[name=password]", secret)]
            assert pages[-1].pressed == ["Enter"] and saved() == "fresh", "the new session is saved"

            old_session()
            rejected = attempt(errors=["", "Invalid login or password"])
            assert isinstance(rejected, cambridge.CredentialsRejected), rejected
            assert "Invalid login or password" in str(rejected) and saved() == "old", "a refused sign-in saves nothing"
            stuck = attempt()
            assert type(stuck) is cambridge.NeedsLogin and "check" in str(stuck), stuck
            missing = attempt(no_form=True)
            assert type(missing) is cambridge.NeedsLogin and "could not be filled in" in str(missing), missing
            for failure in (rejected, stuck, missing):
                assert secret not in str(failure) and email not in str(failure), failure
            offline = attempt(offline=True)
            assert isinstance(offline, requests.ConnectionError) and not typed_in(), "no answer is not a sign-in problem"
            old_session()
            closed = attempt(valid=True, class_gone=True)
            assert isinstance(closed, cambridge.ClassNotOpening) and not typed_in(), \
                "a valid session that does not reach the class: the class, not the sign-in"
            closed = attempt(accepts=True, class_gone=True)
            assert isinstance(closed, cambridge.ClassNotOpening) and pages[-1].pressed == ["Enter"], \
                "signed in, and still the class does not open"
            assert saved() == "fresh", "the new session is kept: the plain read needs it to hear a 404"
            old_session()
            assert isinstance(attempt(valid=True, class_gone=True), cambridge.ClassNotOpening) and saved() == "old"
            assert cambridge.screenshot() is None, "an alert still goes out without its picture"

            # the thread: refused credentials wait a day, a missing form 6 h; the alert says what to do
            t, today = 1_800_000_000.0, date(2026, 11, 1)
            old_session()

            def expired(http, url):
                raise cambridge.Expired("HTTP 401")
            cambridge.fetch = expired
            _fresh_failsafe()
            w = cambridge.Watcher()
            scenario.clear()
            scenario.update(errors=["Invalid login or password"])
            assert cambridge.tick(w, t, today) is None and w.retry_gap == cambridge.CREDENTIALS_RETRY
            failsafe.wait_idle()
            [alert] = [m.replace("\\_", "_") for m in OUTBOX]          # Markdown escapes the underscores
            assert "sign in again" in alert and "automatic sign-in did not work" in alert, alert
            assert "Invalid login or password" in alert and "CAMBRIDGE_PASSWORD" in alert, alert
            assert secret not in alert and email not in alert, alert
            tried = len(pages)
            assert cambridge.tick(w, t + 2 * cambridge.RELOGIN_RETRY, today) is None and len(pages) == tried, \
                "refused credentials are not tried again after 6 h"
            assert cambridge.tick(w, t + cambridge.CREDENTIALS_RETRY + cambridge.CHECK_SECONDS, today) is None
            assert len(pages) == tried + 1, "... but after a day they are"
            old_session()
            os.utime(cambridge.STATE_FILE, (t, t))
            w2 = cambridge.Watcher()
            w2.blocked_at, w2.blocked_mtime, w2.retry_gap = t, t - 100, cambridge.CREDENTIALS_RETRY   # the file has changed since
            cambridge.fetch = lambda http, url: {"classDetails": {}, "assignmentsData": {"entities": []}}
            assert cambridge.tick(w2, t + 60, today) is not None and w2.blocked_at is None, "--login unblocks at once"

            cambridge.fetch = expired
            _fresh_failsafe()
            os.environ.pop(cambridge.ENV_EMAIL), os.environ.pop(cambridge.ENV_PASSWORD)
            w3 = cambridge.Watcher()
            scenario.clear()
            assert cambridge.tick(w3, t, today) is None and w3.retry_gap == cambridge.RELOGIN_RETRY
            assert typed_in() == [], "no settings: nothing is typed"
            failsafe.wait_idle()
            [alert] = [m.replace("\\_", "_") for m in OUTBOX]
            assert "--login" in alert and "CAMBRIDGE_EMAIL" in alert and "CAMBRIDGE_PASSWORD" in alert, alert
        finally:
            (_playwright_api.sync_playwright, cambridge.STATE_FILE, cambridge.fetch, cambridge.SEEN_FILE,
             cambridge.FEED_FILE) = keep
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_cambridge_stops_by_itself_when_the_class_ends():
    """Cambridge One is a one-semester course: once its class stops opening, the watch ends by
    itself, whatever .env still says. Cambridge answering that there is no such class (404) is quiet: tried again every RELOGIN_RETRY, and one good read in
    between means it was a blip. Only CLOSED_AFTER of it (counted across bot restarts) is the end:
    the owner is told once (🎓 Class Ended) and from then on nothing is signed in or asked, and
    its tasks leave the list. --login opening the class turns it back on, with no restart."""
    from uninotifier import cambridge, tasks

    page = "https://www.cambridgeone.org/class/learner/org_test/class/c-1/assignments"

    class Answer:
        def __init__(self, status):
            self.status_code = status

    class Http:
        def __init__(self, status):
            self.status = status

        def get(self, url, **kwargs):
            return Answer(self.status)

    try:
        cambridge.fetch(Http(404), page)
        raise AssertionError("a class Cambridge does not know is not a network error")
    except cambridge.ClassUnavailable:
        pass
    try:
        cambridge.fetch(Http(403), page)
        raise AssertionError("403 is an ended session")
    except cambridge.ClassUnavailable:
        raise AssertionError("403 is an ended session, not a closed class")
    except cambridge.Expired:
        pass

    sent: list[str] = []
    online = [True]
    reads: list[int] = []
    answer: list = []

    def message(text, picture=None):
        if online[0]:
            sent.append(text)
        return online[0]

    def fake_fetch(http, url):
        reads.append(1)
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]

    good = {"classDetails": {}, "assignmentsData": {"entities": []}}
    gone = cambridge.ClassUnavailable("Cambridge One has no such class (HTTP 404)")
    keep_files = (cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE, cambridge.CLASS_FILE)
    keep_calls = (notifier.send_message, cambridge.fetch)
    keep_env = {k: os.environ.get(k) for k in (cambridge.ENV_URL, cambridge.ENV_UNTIL)}
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.SEEN_FILE, cambridge.FEED_FILE = Path(tmp) / "cambridge.json", Path(tmp) / "cambridge_feed.json"
        cambridge.STATE_FILE, cambridge.CLASS_FILE = Path(tmp) / "cambridge_state.json", Path(tmp) / "cambridge_class.json"
        cambridge.STATE_FILE.write_text(json.dumps({"cookies": []}), encoding="utf-8")
        notifier.send_message, cambridge.fetch = message, fake_fetch
        _fresh_failsafe()
        try:
            os.environ[cambridge.ENV_URL], os.environ[cambridge.ENV_UNTIL] = page, "2027-01-31"
            today, t = date(2026, 12, 1), 1_800_000_000.0
            step = cambridge.RELOGIN_RETRY + cambridge.CHECK_SECONDS

            w = cambridge.Watcher()
            answer[:] = [gone]
            assert cambridge.tick(w, t, today) is None and cambridge.active(today)
            assert cambridge.tick(w, t + 60, today) is None and len(reads) == 1, "not asked again at once"
            assert cambridge.tick(w, t + step, today) is None and len(reads) == 2, "asked again after a while"
            answer[:] = [good]
            assert cambridge.tick(w, t + 2 * step, today) is not None, "it opens again"
            assert not cambridge.CLASS_FILE.exists(), "a blip, not the end: the count starts over"

            start = t + 3 * step
            answer[:] = [gone]
            w = cambridge.Watcher()
            now = start
            while now - start < cambridge.CLOSED_AFTER:
                assert cambridge.tick(w, now, today) is None and cambridge.closed_on() is None
                now += step
                if len(reads) == 6:
                    w = cambridge.Watcher()             # the bot restarted: the count goes on
            failsafe.wait_idle()
            assert sent == [] and not any("sign in" in m for m in OUTBOX), (sent, OUTBOX)

            online[0] = False
            assert cambridge.tick(w, now, today) is None and cambridge.closed_on() is None, \
                "not taken as ended until the owner was told"
            online[0] = True
            now += step
            assert cambridge.tick(w, now, today) is None and cambridge.closed_on() == now
            [told] = sent
            assert "Class Ended" in told and "--login" in told, told
            assert not cambridge.active(today) and cambridge.configured(today)

            asked = len(reads)
            for later in (now + step, now + 10 * step):
                assert cambridge.tick(w, later, today) is None
            assert len(reads) == asked and len(sent) == 1 and not w.ended, "nothing more is asked or told"
            assert tasks._cambridge(now) == [], "its tasks leave the list"

            cambridge.watch_again()                        # what --login does once it reaches the class
            answer[:] = [good]
            assert cambridge.active(today) and cambridge.tick(w, now + 11 * step, today) is not None, \
                "watched again, without restarting the bot"
        finally:
            cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE, cambridge.CLASS_FILE = keep_files
            notifier.send_message, cambridge.fetch = keep_calls
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_cambridge_waits_for_the_sign_in_to_land():
    """After the form is sent, Cambridge passes through /dashboard/return-url and about a second later sends the
    browser to the dashboard. The class page opened before that is taken away by the redirect (2026-12-12: a
    running class looked closed), so it is opened only once the sign-in has landed."""
    from playwright.sync_api import Error
    from uninotifier import cambridge

    home = "https://www.cambridgeone.org"
    page_url = f"{home}/class/learner/org_test/class/c-1/assignments"

    class Field:
        def __init__(self, page):
            self.page = page

        def locator(self, selector):
            return self

        def wait_for(self, **kwargs):
            pass

        def fill(self, value, timeout=None):
            pass

        def press(self, key, timeout=None):
            self.page.url = f"{home}/dashboard/return-url"

    class Page:
        url = "about:blank"
        signed = False
        stolen = 0

        def goto(self, url, **kwargs):
            if self.url.endswith("/return-url"):               # the pending redirect wins
                self.url = f"{home}/dashboard/learner/dashboard"
                Page.stolen += 1
            else:
                self.url = page_url if self.signed else f"{home}/login"

        def expect_response(self, predicate, timeout=None):
            page = self

            class Waiting:
                def __enter__(self):
                    return self

                def __exit__(self, kind, value, tb):
                    if kind is None and page.url != page_url:
                        raise Error("Page.expect_response: Timeout exceeded.")
                    return False
            return Waiting()

        def locator(self, selector):
            return Field(self)

        def wait_for_timeout(self, ms):
            pass

        def wait_for_url(self, predicate, timeout=None, wait_until=None):
            self.signed = True
            if not predicate(self.url):
                self.url = f"{home}/dashboard/learner/dashboard"
                assert predicate(self.url)

    class Context:
        def new_page(self):
            return Page()

        def storage_state(self):
            return {"cookies": [], "origins": []}

    class Browser:
        def new_context(self, **kwargs):
            return Context()

        def close(self):
            pass

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda headless=True: Browser())})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    keys = (cambridge.ENV_URL, cambridge.ENV_EMAIL, cambridge.ENV_PASSWORD)
    keep_env = {k: os.environ.get(k) for k in keys}
    keep = (_playwright_api.sync_playwright, cambridge.STATE_FILE)
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.STATE_FILE = Path(tmp) / "cambridge_state.json"
        _playwright_api.sync_playwright = lambda: Playwright()
        try:
            os.environ.update(dict(zip(keys, (page_url, "student@example.invalid", "made up"))))
            assert cambridge.visit(False) == (True, None)
            assert Page.stolen == 0, "the class page was opened before the sign-in had landed"
        finally:
            _playwright_api.sync_playwright, cambridge.STATE_FILE = keep
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_a_slow_way_to_the_cambridge_sign_in_is_still_signed_in():
    """A dead session on a slow day: the first look ends before the browser reaches /login. The next one gets
    there, and the credentials are typed; it is not reported as a class that does not open."""
    from uninotifier import cambridge

    looks: list[str] = []
    typed: list[str] = []
    home = "https://www.cambridgeone.org"

    class Page:
        url = "about:blank"

        def wait_for_timeout(self, ms):
            pass

        def wait_for_url(self, predicate, **kwargs):
            pass

    def reach(page, url, timeout):
        looks.append(page.url)
        if typed:
            return True
        page.url = url if len(looks) == 1 else f"{home}/login"
        return False

    def sign_in(page, email, password):
        typed.append(page.url)
        page.url = f"{home}/dashboard/learner/dashboard"

    context = type("Ctx", (), {"new_page": lambda self: Page(),
                               "storage_state": lambda self: {"cookies": [], "origins": []}})()
    browser = type("B", (), {"new_context": lambda self, **kw: context, "close": lambda self: None})()

    class Playwright:
        chromium = type("C", (), {"launch": staticmethod(lambda headless=True: browser)})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    keys = (cambridge.ENV_URL, cambridge.ENV_EMAIL, cambridge.ENV_PASSWORD)
    keep_env = {k: os.environ.get(k) for k in keys}
    keep = (_playwright_api.sync_playwright, cambridge.STATE_FILE, cambridge._reach_feed, cambridge._sign_in)
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.STATE_FILE = Path(tmp) / "cambridge_state.json"
        _playwright_api.sync_playwright = lambda: Playwright()
        cambridge._reach_feed, cambridge._sign_in = reach, sign_in
        try:
            os.environ.update(dict(zip(keys, (f"{home}/class/learner/o/class/c/assignments",
                                              "student@example.invalid", "made up"))))
            assert cambridge.visit(False) == (True, None)
            assert typed == [f"{home}/login"], (typed, looks)
        finally:
            _playwright_api.sync_playwright, cambridge.STATE_FILE, cambridge._reach_feed, cambridge._sign_in = keep
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_a_cambridge_class_that_will_not_open_is_told_and_never_taken_as_ended():
    """Only Cambridge saying the class does not exist (404) ends the watch. A page that will not open while the
    account signs in is retried for as long as it lasts, the owner is told from the second time on, and a
    "closed" written by the version that guessed is not believed."""
    from uninotifier import cambridge

    page = "https://www.cambridgeone.org/class/learner/org_test/class/c-1/assignments"
    sent: list[str] = []
    answer: list = []

    def fake_read(w, url):
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]

    keep_files = (cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE, cambridge.CLASS_FILE)
    keep_calls = (notifier.send_message, cambridge.read_feed)
    keep_env = {k: os.environ.get(k) for k in (cambridge.ENV_URL, cambridge.ENV_UNTIL)}
    with tempfile.TemporaryDirectory() as tmp:
        cambridge.SEEN_FILE, cambridge.FEED_FILE = Path(tmp) / "cambridge.json", Path(tmp) / "cambridge_feed.json"
        cambridge.STATE_FILE, cambridge.CLASS_FILE = Path(tmp) / "cambridge_state.json", Path(tmp) / "cambridge_class.json"
        notifier.send_message = lambda text, picture=None: sent.append(text) or True
        cambridge.read_feed = fake_read
        _fresh_failsafe()
        try:
            os.environ[cambridge.ENV_URL], os.environ[cambridge.ENV_UNTIL] = page, "2027-01-31"
            today, t = date(2026, 12, 16), 1_800_000_000.0
            cambridge.CLASS_FILE.write_text(json.dumps({"unavailable_since": t - 4 * 86400, "closed": t - 86400}),
                                            encoding="utf-8")
            assert cambridge.closed_on() is None and cambridge.active(today), "the old guess is not believed"
            cambridge.CLASS_FILE.unlink()

            answer[:] = [cambridge.ClassNotOpening("signed in, but the class's assignments did not open")]
            w = cambridge.Watcher()
            assert cambridge.tick(w, t, today) is None
            failsafe.wait_idle()
            assert not OUTBOX and w.retry_gap < cambridge.RELOGIN_RETRY, "once can be a blip: tried again soon"
            now = t + cambridge.CHECK_SECONDS
            assert cambridge.tick(w, now, today) is None
            failsafe.wait_idle()
            assert len(OUTBOX) == 1 and "cannot open your Cambridge One class" in OUTBOX[0], OUTBOX
            assert w.retry_gap == cambridge.RELOGIN_RETRY
            while now - t < 2 * cambridge.CLOSED_AFTER:
                now += cambridge.RELOGIN_RETRY + cambridge.CHECK_SECONDS
                assert cambridge.tick(w, now, today) is None
                assert cambridge.closed_on() is None and cambridge.active(today)
            failsafe.wait_idle()
            assert not any("Class Ended" in m for m in [*sent, *OUTBOX]), (sent, OUTBOX)

            # the two clocks do not restart each other: a 404 and a page that does not open, in turn
            cambridge.class_unavailable(now, page, "HTTP 404")
            record = cambridge._class_record()
            assert record == {"unavailable_since": t, "gone_since": now}, record
            cambridge.class_not_opening(cambridge.Watcher(), now + 60, "slow")
            assert cambridge._class_record() == record
            failsafe.wait_idle()
            answer[:] = [{"classDetails": {}, "assignmentsData": {"entities": []}}]
            assert cambridge.tick(w, now + cambridge.RELOGIN_RETRY + cambridge.CHECK_SECONDS, today) is not None
            failsafe.wait_idle()
            assert any("opens again" in m for m in OUTBOX) and not cambridge.CLASS_FILE.exists(), OUTBOX
        finally:
            cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.STATE_FILE, cambridge.CLASS_FILE = keep_files
            notifier.send_message, cambridge.read_feed = keep_calls
            for key, value in keep_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_the_sign_in_recorder_keeps_no_secret():
    """--login records what the page asks and gets (to learn the feed). The sign-in form's login and password and the
    tokens Cambridge hands back must never land in data/cambridge_recon/ — only the shape and the ordinary fields."""
    from uninotifier import cambridge
    form = "loginID=student%40example.com&password=Very-Secret-1&apiKey=k1&include=profile"
    kept = cambridge.scrub(form)
    assert "Very-Secret-1" not in kept and "student" not in kept and "include=profile" in kept, kept
    answer = json.dumps({"sessionInfo": {"cookieName": "glt_1", "cookieValue": "st2.secret-value"},
                         "UID": "abc123", "profile": {"email": "student@example.com", "firstName": "Sam"},
                         "assignmentsData": {"entities": [{"title": "Unit 1", "duedate": 1}]}})
    kept = cambridge.scrub(answer)
    assert "st2.secret-value" not in kept and "abc123" not in kept and "student@example.com" not in kept, kept
    assert json.loads(kept)["assignmentsData"]["entities"][0]["title"] == "Unit 1" and "Sam" in kept


class _CambridgeRequest:
    def __init__(self, resource_type="xhr", method="GET", post_data=None, headers=None):
        self.resource_type, self.method, self.post_data, self._headers = resource_type, method, post_data, headers or {}

    def all_headers(self):
        return dict(self._headers)


class _CambridgeAnswer:
    def __init__(self, url, body=b"", status=200, kind="application/json", request=None):
        self.url, self._body, self.status, self.request = url, body, status, request or _CambridgeRequest()
        self.headers = {"content-type": kind}

    def body(self):
        return self._body


def test_the_login_recording_never_keeps_a_cookie_a_token_or_a_password():
    """--login records what the class's page asks and gets, to learn the feed: an answer's tokens, the sign-in form's
    password, a cookie's value and an authorization's value never land on disk — only names, the auth scheme, the
    feed's plain headers and the shape of each answer. Pictures and pages that are not data are not recorded. The
    whole --login: the session is saved once the feed answers, the screenshot taken, the class watched again; a
    window closed before that saves nothing. --check runs one look; no setting, no look."""
    import contextlib
    import io
    import shutil
    from uninotifier import cambridge
    from support import _with_env
    folder = Path(tempfile.mkdtemp()) / "recon"
    recorder = cambridge._Recorder(folder)
    feed = "https://www.cambridgeone.example/learner/assignments?class=7"
    secret_cookie, bearer, typed = "st2.cookie-secret", "eyJ.made-up.token", "Very-Secret-2"
    headers = {"cookie": f"glt_1={secret_cookie}; csrf-token=c1", "csrf-token": "c1", "authorization": f"Bearer {bearer}",
               "user-id": "u-77", "user-role": "student"}
    recorder(_CambridgeAnswer(feed, json.dumps({"assignmentsData": {"entities": []}, "token": "tok-secret"}).encode(),
                              request=_CambridgeRequest(headers=headers)))
    recorder(_CambridgeAnswer("https://www.cambridgeone.example/login", json.dumps({"UID": "uid-secret"}).encode(),
                              request=_CambridgeRequest("fetch", "POST", f"loginID=a%40b.example&password={typed}")))
    recorder(_CambridgeAnswer("https://www.cambridgeone.example/logo.png", b"PNG", kind="image/png",
                              request=_CambridgeRequest("image")))
    recorder.save()
    on_disk = "".join(p.read_text(encoding="utf-8") for p in folder.glob("*"))
    for secret in (secret_cookie, bearer, typed, "tok-secret", "uid-secret"):
        assert secret not in on_disk, secret
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    assert [e["n"] for e in index] == [1, 2] and recorder.feed_seen, "the picture is not recorded"
    first = index[0]
    assert first["cookies"] == ["csrf-token", "glt_1"] and first["authorization"] == "Bearer"
    assert first["feed_headers"] == {"user-id": "u-77", "user-role": "student"} and first["csrf_header_is_cookie"] is True
    assert "cookie" not in first["request_headers"] and index[1]["post_bytes"] > 0 and (folder / "002.request.txt").exists()

    class Page:
        def __init__(self, close_at):
            self.url, self.waits, self.close_at, self.shot = "about:blank", 0, close_at, None

        def goto(self, url, wait_until=None):
            self.url = url

        def wait_for_timeout(self, ms):
            self.waits += 1
            if self.waits == 1:
                context.answer(_CambridgeAnswer(feed, b'{"assignmentsData": {}}', request=_CambridgeRequest(headers=headers)))

        def is_closed(self):
            return self.waits >= self.close_at

        def screenshot(self, path=None, full_page=False):
            self.shot = path
            Path(path).write_bytes(b"PNG")

    class Context:
        def on(self, event, callback):
            self.answer = callback

        def new_page(self):
            return page

        def storage_state(self):
            return {"origins": [{"localStorage": [{"name": "c1-user"}]}]}
    context = Context()
    browser = type("Browser", (), {"new_context": lambda self, **kw: context, "close": lambda self: None})()
    chromium = type("Chromium", (), {"launch": lambda self, headless=True: browser})()

    class Playwright:
        def __enter__(self):
            return type("Pw", (), {"chromium": chromium})()

        def __exit__(self, *exc):
            return False
    keep = (_playwright_api.sync_playwright, cambridge.RECON_DIR, cambridge.STATE_FILE, cambridge.watch_again,
            cambridge.tick, cambridge.notifier.setup_logging, cambridge.failsafe.wait_idle, cambridge.closed_on)
    work = folder.parent
    watched, out = [], io.StringIO()
    _playwright_api.sync_playwright = lambda: Playwright()
    cambridge.RECON_DIR, cambridge.STATE_FILE = work / "recon2", work / "state.json"
    cambridge.watch_again = lambda: watched.append(1)
    try:
        url = {"CAMBRIDGE_ASSIGNMENTS_URL": "https://www.cambridgeone.example/learner/assignments/class/7",
               "CAMBRIDGE_UNTIL": "2099-12-31"}
        with contextlib.redirect_stdout(out):
            assert _with_env({"CAMBRIDGE_ASSIGNMENTS_URL": ""}, cambridge.login) == 1
            page = Page(close_at=3)
            assert _with_env(url, cambridge.login) == 0
        assert watched == [1] and page.shot and json.loads(cambridge.STATE_FILE.read_text(encoding="utf-8"))["origins"]
        assert "Session saved" in out.getvalue() and "c1-user" in out.getvalue() and secret_cookie not in out.getvalue()
        cambridge.STATE_FILE.unlink()
        with contextlib.redirect_stdout(io.StringIO()) as quiet:
            page = Page(close_at=0)
            assert _with_env(url, cambridge.login) == 1
        assert "NOT saved" in quiet.getvalue() and not cambridge.STATE_FILE.exists()

        cambridge.notifier.setup_logging = cambridge.failsafe.wait_idle = lambda *a, **k: None
        cambridge.closed_on = lambda: None
        cambridge.tick = lambda w: {"new": 0}
        with contextlib.redirect_stdout(io.StringIO()) as said:
            assert _with_env(url, cambridge.check_now) == 0
            assert _with_env({"CAMBRIDGE_ASSIGNMENTS_URL": ""}, cambridge.check_now) == 1
            cambridge.tick = lambda w: None
            assert _with_env(url, cambridge.check_now) == 1
            cambridge.closed_on = lambda: 1.0
            assert _with_env(url, cambridge.check_now) == 1
            assert cambridge.main([]) == 0
        assert "{'new': 0}" in said.getvalue() and "Not watching" in said.getvalue() and "taken as ended" in said.getvalue()
        keep_routes = (cambridge.login, cambridge.check_now)
        cambridge.login, cambridge.check_now = (lambda: 7), (lambda: 8)
        try:
            assert cambridge.main(["--login"]) == 7 and cambridge.main(["--check"]) == 8
        finally:
            cambridge.login, cambridge.check_now = keep_routes
    finally:
        (_playwright_api.sync_playwright, cambridge.RECON_DIR, cambridge.STATE_FILE, cambridge.watch_again,
         cambridge.tick, cambridge.notifier.setup_logging, cambridge.failsafe.wait_idle, cambridge.closed_on) = keep
        shutil.rmtree(work, ignore_errors=True)
