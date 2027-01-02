"""What is due: deadlines, quizzes, the task list, reminders."""

from support import (_FIXTURES, _legacy_markdown_ok, _package)

import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

from uninotifier import daily
from uninotifier import media
from uninotifier import moodle
from uninotifier import notifier
from uninotifier import schedule


def test_submission_status():
    ok = moodle.parse_submission_status
    assert ok("Submission status Submitted for grading Grading status Not graded")
    assert ok("حالة التسليم تم التسليم للتقييم")
    assert ok("", has_submitted_cell=True)
    assert not ok("Submission status No submissions have been made yet")
    assert not ok("Submission status Draft (not submitted)")
    assert not ok("")


def test_a_task_without_a_name_is_named_in_english():
    """Everything the bot itself says is English: a deadline whose event carries no name used to be
    listed as "(بدون اسم)" while every other nameless item is "Untitled"."""
    ev = [{"modulename": "assign", "eventtype": "due", "timesort": 2e9, "name": "  ",
           "action": {"url": "https://x/mod/assign/view.php?id=9"}, "course": {"fullname": "c"}}]
    assert moodle.update_deadlines({}, ev)["assign-9"]["name"] == moodle.UNTITLED == "Untitled"
    source = Path(moodle.__file__).read_text(encoding="utf-8")
    assert "بدون اسم" not in source, "a name the bot makes up is English"


def test_deadline_flag_and_reminders():
    ev = [{"modulename": "assign", "eventtype": "due", "timesort": 2e9, "name": "HW",
           "action": {"url": "https://x/mod/assign/view.php?id=7"}, "course": {"fullname": "c"}}]
    saved = moodle.update_deadlines({}, ev)
    saved["assign-7"]["submitted"] = True
    assert moodle.update_deadlines(saved, ev)["assign-7"]["submitted"] is True   # survives a refresh
    monitor = _package("uninotifier.monitor")
    alerts = monitor.alerts
    sent, keep = [], alerts.send
    alerts.send = lambda text, url=None, kind="other", picture=None: sent.append(text) or True
    try:
        soon = {"assign-7": {**saved["assign-7"], "timestamp": time.time() + 1800}}
        monitor.send_deadline_reminders(soon)
        assert sent == [], "reminder sent for a submitted assignment"
        soon["assign-7"]["submitted"] = False
        monitor.send_deadline_reminders(soon)
        # found half an hour before it is due: ONE message, the final reminder — not that one and a
        # "24 hours" reminder beside it — and it says what is really left, not "1 hour"
        assert len(sent) == 1 and "Final Reminder" in sent[0] and "Due in about 30 minutes." in sent[0], sent
        assert soon["assign-7"]["reminded_24h"] and soon["assign-7"]["reminded_1h"], "both windows are settled"
        monitor.send_deadline_reminders(soon)
        assert len(sent) == 1, "nothing is repeated"
        # the ordinary case is untouched: a day ahead, then an hour ahead
        later = {"assign-8": {**saved["assign-7"], "submitted": False, "timestamp": time.time() + 20 * 3600}}
        monitor.send_deadline_reminders(later)
        assert len(sent) == 2 and sent[1].startswith("*Reminder*") and not later["assign-8"].get("reminded_1h")
        later["assign-8"]["timestamp"] = time.time() + 3500
        monitor.send_deadline_reminders(later)
        assert len(sent) == 3 and "Due in 1 hour." in sent[2], sent[2]
        # a message that fails leaves both flags unset: the next check tries again
        alerts.send = lambda text, url=None, kind="other", picture=None: False
        failed = {"assign-9": {**saved["assign-7"], "submitted": False, "timestamp": time.time() + 1800}}
        monitor.send_deadline_reminders(failed)
        assert not failed["assign-9"].get("reminded_24h") and not failed["assign-9"].get("reminded_1h")
    finally:
        alerts.send = keep


def test_quizzes_keep_their_opening_and_closing_times():
    """This Moodle lists a quiz among the action events by its CLOSE event only (a quiz
    used to get no date and no reminder at all); its opening time comes from the
    upcoming-events view. Both land on one entry, whose reminders count down to the
    opening — or to the close while that is all there is. A quiz page that lists an
    attempt of yours, or a submitted assignment, ends the task; one without a date is
    read too."""
    from uninotifier.monitor import scan
    url = "https://x/mod/quiz/view.php?id=9"
    close = {"modulename": "quiz", "eventtype": "close", "timesort": 2_000_003_600, "name": "Quiz 4 closes",
             "instance": 77, "action": {"url": url, "name": "Attempt quiz now"}, "course": {"fullname": "c"}}
    opening = {"modulename": "quiz", "eventtype": "open", "timestart": 2_000_000_000, "name": "Quiz 4 opens",
               "instance": 77, "course": {"fullname": "c"}}
    calls, actions = [], {"events": [close]}

    def fake_ajax(context, sesskey, method, args):
        calls.append(method)
        if method == "core_calendar_get_action_events_by_timesort":
            return {"data": actions}
        return {"data": {"events": [opening, {**opening, "instance": 78},
                                    {"modulename": "attendance", "eventtype": "attendance", "instance": 77}]}}
    keep = moodle.ajax_call
    moodle.ajax_call = fake_ajax
    try:
        events = moodle.fetch_deadline_events(None, "key")
        assert [e["eventtype"] for e in events] == ["close", "open"] and events[1]["url"] == url, events
        actions["events"], calls[:] = [], []
        assert moodle.fetch_deadline_events(None, "key") == [] and len(calls) == 1, "no quiz, no second call"
    finally:
        moodle.ajax_call = keep

    saved = moodle.update_deadlines({}, [close])
    q = saved["quiz-9"]
    assert (q["opens"], q["closes"], q["timestamp"], q["event"], q["name"]) == (
        None, 2_000_003_600, 2_000_003_600, "close", "Quiz 4"), q
    q["reminded_24h"] = True
    q = moodle.update_deadlines(saved, events)["quiz-9"]
    assert (q["opens"], q["closes"], q["timestamp"], q["event"]) == (2_000_000_000, 2_000_003_600, 2_000_000_000, "open")
    assert q["reminded_24h"] is False, "the reminder sent before the close was about another moment"
    q["reminded_24h"] = True
    again = moodle.update_deadlines({"quiz-9": q}, [close])["quiz-9"]       # the upcoming view failed this time
    assert again["opens"] == 2_000_000_000 and again["reminded_24h"] is True
    assert moodle.quiz_times({"type": "quiz", "timestamp": 5}) == (5, None), "an entry written before"
    assert moodle.update_deadlines({}, [{**close, "eventtype": "due"}]) == {}
    hw = moodle.update_deadlines({}, [{"modulename": "assign", "eventtype": "due", "timesort": 2e9, "name": "HW 2 is due",
                                       "action": {"url": "https://x/mod/assign/view.php?id=4"}}])
    assert hw["assign-4"]["name"] == "HW 2", "the activity's own name, not the calendar's sentence"

    rem = media.build_reminder_message(q, "1h")
    assert "Opens " in rem and "Closes " in rem and "Opens in 1 hour." in rem, rem
    closing = media.build_reminder_message({**q, "opens": None, "timestamp": 2_000_003_600, "event": "close"}, "24h")
    assert "Opens " not in closing and "Closes in 24 hours." in closing, closing
    item = {"name": "Quiz 4", "type": "quiz", "course": "20261-Big Data-AllSec-3-", "url": url, "cmid": "9"}
    assert "Opens " in media.build_item_message(item, q) and "Closes " in media.build_item_message(item, q)

    assert moodle.quiz_attempted('<div class="box quizinfo"><p>Attempts allowed: 1</p></div>') is False
    assert moodle.quiz_attempted('<div class="quizinfo"></div><table class="generaltable quizattemptsummary">'
                                 '<tr><td>Finished</td></tr></table>') is True
    assert moodle.quiz_attempted("<html><body><p>Log in</p></body></html>") is None

    def assign(cmid, **extra):
        return {"name": f"HW {cmid}", "type": "assign", "course": "c", "url": f"https://x/mod/assign/view.php?id={cmid}",
                "cmid": str(cmid), **extra}
    content = {"c-9": item, "c-4": assign(4), "c-5": assign(5), "c-6": {**assign(6), "done": True}}
    deadlines = {"quiz-9": dict(q), "assign-4": {"type": "assign", "timestamp": time.time() - 60}}
    read = []
    keep = (moodle.fetch_quiz_attempted, moodle.fetch_submission_status)
    moodle.fetch_quiz_attempted = lambda http, u: read.append(u) or True
    moodle.fetch_submission_status = lambda http, u: read.append(u) or False
    try:
        saved_state = {"content": dict(content)}
        found = scan.check_submissions(None, content, deadlines, saved_state)
    finally:
        moodle.fetch_quiz_attempted, moodle.fetch_submission_status = keep
    assert sorted(read) == sorted([url, assign(5)["url"]]), "a past deadline and a task marked done are not read"
    assert found == {"quiz-9": True, "assign-5": False} and deadlines["quiz-9"]["submitted"] is True
    assert saved_state["undated"] == {"assign-5": False}, "an undated task's status is kept beside the deadlines"

    # a reminder sent late (the quiz was published 9 hours before it opens) says the real time left
    soon = media.build_reminder_message({**q, "opens": time.time() + 9 * 3600, "timestamp": time.time() + 9 * 3600}, "24h")
    assert "Opens in about 9 hours." in soon, soon

    # Moodle 5 lists attempts as cards (quizreviewsummary), with the mark on the page
    finished = ('<div role="main"><div class="box py-3 quizinfo"><p>Time limit: 20 mins</p></div>'
                '<div id="feedback" class="box generalbox"><h3>Your final grade for this quiz is 4.50/5.00.</h3></div>'
                '<table class="table generaltable generalbox quizreviewsummary"><tr><th>Status</th><td>Finished</td></tr>'
                '<tr><th>Grade</th><td><b>4.50</b> out of 5.00 (<b>90</b>%)</td></tr></table></div>')
    assert moodle.quiz_attempted(finished) is True and moodle.task_grade(finished) == "4.5/5"
    two_attempts = ('<div role="main"><div class="quizinfo"></div><table class="quizreviewsummary">'
                    '<tr><th>Grade</th><td>2.00 out of 5.00</td></tr></table><table class="quizreviewsummary">'
                    '<tr><th>Grade</th><td>4.00 out of 5.00</td></tr></table></div>')
    assert moodle.task_grade(two_attempts) == "4/5", "without the final-grade line: the best attempt"

    # a quiz the calendar does not list yet is dated from its own page ("Opens: Monday, 16 November 2026, 8:00 PM")
    page = ('<div role="main"><div class="quizinfo"><p><strong>Opens:</strong> Monday, 16 November 2026, 8:00 PM</p>'
            '<p><strong>Closes:</strong> Monday, 16 November 2026, 9:00 PM</p><p>Attempts allowed: 1</p></div></div>')
    opens, closes = moodle.quiz_page_times(page)
    assert closes - opens == 3600 and time.localtime(opens)[:5] == (2026, 11, 16, 20, 0), (opens, closes)
    assert moodle.quiz_page_times('<div class="quizinfo">Attempts allowed: 1</div>') == (None, None)
    assert moodle._event_title("اختبار 1 يُفتح") == "اختبار 1" and moodle._event_title("Quiz 4 closes") == "Quiz 4"
    assert moodle._event_title("اختبار 1 يُغلق") == "اختبار 1" and moodle._event_title("Opens soon") == "Opens soon"
    soon = time.time() + 86400
    keep = moodle.fetch_quiz_times
    moodle.fetch_quiz_times = lambda http, u: (soon, soon + 3600)
    try:
        dateless = {"quiz-7": {"name": "Q", "type": "quiz", "course": "c", "url": "https://x/mod/quiz/view.php?id=7"}}
        dated, undated = {}, {"quiz-7": False}
        scan.quiz_dates_from_pages(list(dateless.items()), None, dated, undated, {"quiz-7": False}, time.time())
    finally:
        moodle.fetch_quiz_times = keep
    assert dated["quiz-7"]["opens"] == soon and dated["quiz-7"]["event"] == "open" and not undated, dated
    graded = ('<div role="main"><table class="generaltable"><tr><th>Grading status</th><td>Graded</td></tr></table>'
              '<table class="generaltable"><tr><th>Grade</th><td>80.00 / 100.00</td></tr></table></div>')
    ungraded = '<div role="main"><table class="generaltable"><tr><th>Grading status</th><td>Not graded</td></tr></table></div>'
    assert moodle.task_grade(graded) == "80/100" and moodle.task_grade(ungraded) is None
    assert "*Grade:* *4.5/5* (90%)" in media.build_grade_message(item, "4.5/5")

    # check_grades: a closed quiz is read once it has opened; its mark is returned until it is told
    now = time.time()
    closed = {"type": "quiz", "opens": now - 7200, "closes": now - 3600, "timestamp": now - 7200, "event": "open"}
    ahead = {"type": "quiz", "opens": now + 7200, "closes": now + 9000, "timestamp": now + 7200, "event": "open"}
    later = {**item, "url": "https://x/mod/quiz/view.php?id=10", "cmid": "10"}
    content = {"c-9": item, "c-10": later, "c-4": assign(4), "c-5": assign(5)}
    deadlines = {"quiz-9": dict(closed), "quiz-10": dict(ahead),
                 "assign-4": {"type": "assign", "timestamp": now + 86400, "submitted": True}}
    pages = {url: (True, "5/5"), assign(4)["url"]: (None, None)}
    read = []
    keep = moodle.fetch_task_page
    moodle.fetch_task_page = lambda http, u: read.append(u) or pages[u]
    try:
        saved_state = {"content": dict(content)}
        fresh = scan.check_grades(None, content, deadlines, saved_state)
        assert sorted(read) == sorted([url, assign(4)["url"]]), "not a quiz still ahead, nor an open assignment not handed in"
        assert list(fresh) == ["quiz-9"] and saved_state["grades"]["quiz-9"]["grade"] == "5/5"
        assert deadlines["quiz-9"]["submitted"] is True, "the attempt is seen after closing too"
        read.clear()
        assert list(scan.check_grades(None, content, deadlines, saved_state)) == ["quiz-9"] and read == [], \
            "an untold mark stays owed; nothing is read again within the half hour"
        saved_state["grades"]["quiz-9"]["told"] = "5/5"
        assert scan.check_grades(None, content, deadlines, saved_state) == {}
    finally:
        moodle.fetch_task_page = keep


def test_a_task_dated_long_ago_still_gets_its_mark_read():
    """A course copied from an earlier year keeps its old due dates, so the usual wait for a mark was over before
    the work was ever seen: marks given this term were never read. Such a task is looked at when first seen, then
    once a day for as long as a mark is normally waited for, so a failed read or a later mark is not lost; then never."""
    scan = _package("uninotifier.monitor").scan
    moodle = _package("uninotifier").moodle
    config = _package("uninotifier.monitor").config
    now = time.time()
    old = now - config.GRADE_WATCH_SECONDS - 86400

    def assign(n):
        return {"type": "assign", "name": f"Essay {n}", "course": "c", "done": n == 1, "cmid": str(n),
                "url": f"https://x/mod/assign/view.php?id={n}"}

    content = {"c-1": assign(1), "c-2": assign(2)}
    deadlines = {"assign-1": {"type": "assign", "timestamp": old}, "assign-2": {"type": "assign", "timestamp": old}}
    read, marks = [], {"1": "2/2"}
    keep = moodle.fetch_task_page
    moodle.fetch_task_page = lambda http, u: read.append(u[-1]) or (None, marks.get(u[-1]))
    try:
        saved = {}
        assert list(scan.check_grades(None, content, deadlines, saved)) == ["assign-1"] and sorted(read) == ["1", "2"]
        read.clear()
        scan.check_grades(None, content, deadlines, saved)
        assert read == [], "not again the same day"

        def next_day():
            for record in saved["grades"].values():
                record["checked"] = now - config.GRADE_RECHECK_SECONDS - 60
            read.clear()

        next_day()
        marks["2"] = "1/2"                                   # marked (or first readable) later
        assert "assign-2" in scan.check_grades(None, content, deadlines, saved) and sorted(read) == ["1", "2"]
        next_day()
        for record in saved["grades"].values():
            record["since"] = old
        scan.check_grades(None, content, deadlines, saved)
        assert read == [], "after the wait it is not read any more"
        # an instructor moves the date ahead again: the usual pace is back
        deadlines["assign-1"]["timestamp"] = now - 60
        scan.check_grades(None, content, deadlines, saved)
        assert read == ["1"] and not saved["grades"]["assign-1"].get("old")
    finally:
        moodle.fetch_task_page = keep


def test_open_tasks_are_listed_and_never_sent_as_a_message():
    """Every open task — assignments, quizzes, Cambridge One — in the app's Tasks screen, closest first; no
    daily message lists them."""
    from datetime import datetime
    from uninotifier import cambridge, tasks
    from uninotifier.web import data
    bot = _package("uninotifier.bot")
    noon = datetime(2030, 3, 4, 12, 0)
    h, day = 3600, 86400

    def dl(kind, cmid, name, **fields):
        return {"type": kind, "name": name, "course": "20261-Big Data-AllSec-3-",
                "url": f"https://x/mod/{kind}/view.php?id={cmid}", **fields}

    def at(t):                  # the same tasks around the moment t
        return {
            "deadlines": {
                "assign-1": dl("assign", 1, "Report 1", timestamp=t + 20 * h),
                "assign-2": dl("assign", 2, "Project", timestamp=t + 6 * day),
                "assign-3": dl("assign", 3, "Handed in", timestamp=t + 2 * day, submitted=True),
                "assign-8": dl("assign", 8, "Too late", timestamp=t - h),
                "quiz-9": dl("quiz", 9, "Quiz 9", opens=t + 3 * day, closes=t + 3 * day + h, timestamp=t + 3 * day, event="open"),
                "quiz-10": dl("quiz", 10, "Quiz 10", opens=t - h, closes=t + 5 * h, timestamp=t - h, event="open"),
                "quiz-11": dl("quiz", 11, "Old quiz", timestamp=t - 2 * day),
            },
            "content": {
                "c-1": {**dl("assign", 1, "Report 1"), "cmid": "1"},
                "c-5": {**dl("assign", 5, "Reading notes"), "cmid": "5"},
                "c-6": {**dl("assign", 6, "Marked done"), "cmid": "6", "done": True},
                "c-7": {**dl("quiz", 7, "Practice quiz"), "cmid": "7"},
                "c-12": {**dl("resource", 12, "Slides"), "cmid": "12"},
            },
            "undated": {"quiz-7": True},
        }
    t = noon.timestamp()
    state = at(t)
    feed = json.loads((_FIXTURES / "cambridge_assignment.json").read_text(encoding="utf-8"))
    ident = cambridge.parse(feed)[0]["id"]
    with tempfile.TemporaryDirectory() as tmp:
        keep = (cambridge.active, cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.assignments_url,
                daily.CLAIM_DIR, notifier.send_message, data._saved_state)
        cambridge.active, cambridge.assignments_url = (lambda today=None: True), (lambda: "https://cambridge.example/a")
        cambridge.SEEN_FILE, cambridge.FEED_FILE = Path(tmp) / "c.json", Path(tmp) / "f.json"
        cambridge.SEEN_FILE.write_text(json.dumps({"seen": {
            ident: {"title": "Assignment 1", "due": t + 3 * day - h, "submitted": False},
            "done": {"title": "Assignment 0", "due": t + day, "submitted": True}}}), encoding="utf-8")
        cambridge.FEED_FILE.write_text(json.dumps(feed["assignmentsData"]), encoding="utf-8")
        daily.CLAIM_DIR = Path(tmp) / "claims"
        try:
            found = tasks.open_tasks(state, t)
            assert [x["name"] for x in found] == ["Quiz 10", "Report 1", "Assignment 1", "Quiz 9", "Project",
                                                  "Reading notes"], found
            assert found[2]["progress"] == "0 of 15 activities done — 15 left" and found[2]["kind"] == "cambridge"


            data._saved_state = lambda: at(time.time())     # the app's screen counts from the real clock
            screen = data.tasks_screen()
            names = [x["name"] for x in screen["tasks"]]
            assert "Quiz 9" in names and "Assignment 1" in names, names
            assert "Old quiz" not in names and "Practice quiz" not in names, names
            quiz = next(x for x in screen["tasks"] if x["name"] == "Quiz 9")
            assert quiz["opens"] and quiz["opens"] > time.time(), "a quiz that opens later says when"
        finally:
            (cambridge.active, cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.assignments_url,
             daily.CLAIM_DIR, notifier.send_message, data._saved_state) = keep

    import inspect
    from uninotifier.monitor import run
    for source in (inspect.getsource(bot.lecture_loop), inspect.getsource(run.run)):
        assert "tasks." not in source, "no daily message of open tasks: the screen lists them"


def test_an_overdue_assignment_that_still_accepts_work_is_a_task():
    """A due date left over from last year's copy of a course: the assignment is overdue the day it
    appears, yet Moodle still shows "Add submission". It is read, listed as a task until it is
    handed in, marked done or closed, and one handed in late stops being "pending"."""
    from uninotifier import tasks
    scan = _package("uninotifier.monitor").scan
    table = ('<div class="submissionstatustable"><table><tr><td>Submission status</td><td>{status}</td></tr></table></div>')
    button = ('<div class="singlebutton"><form method="get" action="https://x/mod/assign/view.php">'
              '<input type="hidden" name="id" value="5"><input type="hidden" name="action" value="editsubmission">'
              '<button type="submit">Add submission</button></form></div>')
    open_page = "<html><body>" + table.format(status="No submissions have been made yet") + button + "</body></html>"
    closed_page = "<html><body>" + table.format(status="No submissions have been made yet") + "</body></html>"
    done_page = "<html><body>" + table.format(status="Submitted for grading") + button + "</body></html>"
    assert moodle.read_submission(open_page) == {"submitted": False, "accepting": True}
    assert moodle.read_submission(closed_page) == {"submitted": False, "accepting": False}
    assert moodle.read_submission(done_page) == {"submitted": True, "accepting": True}
    assert moodle.read_submission("<html><body><p>Error</p></body></html>") is None

    now = time.time()
    year = 365 * 86400

    def entry(cmid, name, ts, **more):
        return {"name": name, "course": "20261-Technical Writing-AllSec-3-", "type": "assign", "timestamp": ts,
                "url": f"https://x/mod/assign/view.php?id={cmid}", "submitted": False, **more}

    deadlines = {"assign-5": entry(5, "Activity 4", now - year), "assign-6": entry(6, "Activity 5", now - year),
                 "assign-7": entry(7, "Activity 1", now - year), "assign-8": entry(8, "Old and closed", now - year, late_open=False),
                 "assign-9": entry(9, "Ahead", now + 86400)}
    content = {f"c-{n}": {"type": "assign", "name": f"a{n}", "url": f"https://x/mod/assign/view.php?id={n}", "done": False}
               for n in (5, 6, 7, 8, 9)}
    pages = {"5": open_page, "6": closed_page, "7": done_page}
    read = []
    keep = moodle.fetch_submission_state
    moodle.fetch_submission_state = lambda http, url: read.append(url[-1]) or moodle.read_submission(pages[url[-1]])
    try:
        assert scan.check_overdue(None, content, deadlines) == ["assign-5"]
        assert sorted(read) == ["5", "6", "7"], "not the one known to be closed, nor one with its date ahead"
        assert deadlines["assign-5"]["late_open"] is True and deadlines["assign-6"]["late_open"] is False
        assert deadlines["assign-7"]["submitted"] is True, "handed in after the date: no longer pending"
        read.clear()
        scan.check_overdue(None, content, deadlines)
        assert read == ["5"], "only the one still open is read again"
    finally:
        moodle.fetch_submission_state = keep

    state = {"deadlines": deadlines, "content": content}
    listed = tasks.open_tasks(state, now)
    assert [(t["name"], t["late"]) for t in listed] == [("Activity 4", True), ("Ahead", False)]
    content["c-5"]["done"] = True
    assert [t["name"] for t in tasks.open_tasks(state, now)] == ["Activity 4", "Ahead"], \
        "Moodle's done mark (opening the page can set it) never ends an assignment that is not handed in"

    # closed while it was not handed in: told once, and off the list
    timed = _package("uninotifier.monitor").timed
    alerts_module = _package("uninotifier.monitor").alerts
    pages["5"] = closed_page
    keep_state, keep_send = moodle.fetch_submission_state, alerts_module.send
    keep_exists = moodle.activity_exists
    told = []
    moodle.fetch_submission_state = lambda http, url: moodle.read_submission(pages[url[-1]])
    alerts_module.send = lambda text, url=None, kind="other", picture=None: told.append((text, url)) or True
    try:
        assert scan.check_overdue(None, content, deadlines) == [] and deadlines["assign-5"]["notice"] == "closed"
        assert [t["name"] for t in tasks.open_tasks(state, now)] == ["Ahead"]
        timed.send_assignment_notices(deadlines)
        timed.send_assignment_notices(deadlines)
        assert len(told) == 1 and "Assignment Closed — Not Submitted" in told[0][0] and "Activity 4" in told[0][0]
        assert told[0][1] == deadlines["assign-5"]["url"] and deadlines["assign-5"]["notice"] == "told"
        # one that closed long ago and was never seen open is not news
        deadlines["assign-10"] = entry(10, "Ancient", now - year)
        content["c-10"] = {"type": "assign", "name": "a10", "url": "https://x/mod/assign/view.php?id=10", "done": False}
        pages["0"] = closed_page
        scan.check_overdue(None, content, deadlines)
        assert deadlines["assign-10"]["late_open"] is False and "notice" not in deadlines["assign-10"]
        # ... but one whose date has only just passed is
        deadlines["assign-11"] = entry(11, "Yesterday", now - 3600)
        content["c-11"] = {"type": "assign", "name": "a11", "url": "https://x/mod/assign/view.php?id=11", "done": False}
        pages["1"] = closed_page
        scan.check_overdue(None, content, deadlines)
        assert deadlines["assign-11"]["notice"] == "closed"

        # removed from the course while still to do: asked for by its own address, told once, forgotten
        del content["c-9"]
        asked = []
        moodle.activity_exists = lambda http, url: asked.append(url) or None
        scan.check_overdue(None, content, deadlines)
        assert asked == ["https://x/mod/assign/view.php?id=9"] and "notice" not in deadlines["assign-9"], \
            "unreachable is not removed"
        moodle.activity_exists = lambda http, url: False
        scan.check_overdue(None, content, deadlines)
        assert deadlines["assign-9"]["notice"] == "removed" and tasks.open_tasks(state, now) == []
        told.clear()
        timed.send_assignment_notices(deadlines)
        removed = [text for text, url in told if "Assignment Removed" in text]
        assert len(removed) == 1 and "Ahead" in removed[0] and "assign-9" not in deadlines

        # no date at all and marked done: read, so "done" alone does not hide it
        loose = {"c-20": {"type": "assign", "name": "Loose", "url": "https://x/mod/assign/view.php?id=20", "done": True}}
        undated: dict = {}
        loose_state = {"deadlines": {}, "content": loose, "undated": undated}
        assert tasks.open_tasks(loose_state, now) == [], "not read yet: nothing is claimed"
        pages["0"] = open_page
        scan.check_overdue(None, loose, {}, undated)
        assert undated == {"assign-20": False} and [t["name"] for t in tasks.open_tasks(loose_state, now)] == ["Loose"]
        pages["0"] = done_page
        scan.check_overdue(None, loose, {}, undated)
        assert undated == {"assign-20": True} and tasks.open_tasks(loose_state, now) == []
    finally:
        moodle.fetch_submission_state, alerts_module.send = keep_state, keep_send
        moodle.activity_exists = keep_exists
    deadlines["assign-5"].update(late_open=True, notice="told")
    # the flag survives the next calendar read
    merged = moodle.update_deadlines(deadlines, [{"modulename": "assign", "eventtype": "due", "timesort": int(now - year),
                                                  "name": "Activity 4 is due", "course": {"fullname": "c"},
                                                  "action": {"url": "https://x/mod/assign/view.php?id=5"}}])
    assert merged["assign-5"]["late_open"] is True
    assert "already passed" in media.deadline_lines(deadlines["assign-5"])[0]
    assert "already passed" not in media.deadline_lines(entry(9, "Ahead", now + 86400))[0]


def test_claims_are_exclusive_and_old_ones_are_forgotten():
    """A claim is True once per key (the bot and the monitor never both send), can be given
    back when nothing was delivered, and markers older than a week are pruned."""
    from uninotifier import daily
    with tempfile.TemporaryDirectory() as tmp:
        keep = daily.CLAIM_DIR
        daily.CLAIM_DIR = Path(tmp) / "daily_sent"
        try:
            assert daily.claim("k") and not daily.claim("k") and daily.claimed("k")
            daily.release("k")
            assert not daily.claimed("k") and daily.claim("k"), "given back: the next one may try again"
            old, fresh = daily.marker(daily.CLAIM_DIR, "old"), daily.marker(daily.CLAIM_DIR, "fresh")
            old.write_text("")
            fresh.write_text("")
            week_and_a_bit = time.time() - (daily.KEEP_DAYS * 86400 + 60)
            os.utime(old, (week_and_a_bit, week_and_a_bit))
            daily.prune()
            assert not old.exists() and fresh.exists() and daily.claimed("k")
            daily.prune()                                   # nothing to do: still fine

            # a claim taken before a send, by a process killed before the send was confirmed (the bot
            # restarted mid-send): abandoned — the next caller takes it over and the message goes out
            import subprocess
            import sys
            gone = subprocess.Popen([sys.executable, "-c", "pass"])
            gone.wait()
            send = daily.marker(daily.CLAIM_DIR, "send")
            send.write_text(json.dumps({"pid": gone.pid, "at": time.time()}), encoding="utf-8")
            assert daily.abandoned(send) and daily.claim("send", pending=True), "taken over from a dead process"
            assert not daily.claim("send", pending=True), "...by one caller: this process is alive"
            assert not list(daily.CLAIM_DIR.glob("*.abandoned")), "nothing left behind"
            daily.confirm("send")
            assert send.read_text(encoding="utf-8") == "" and not daily.abandoned(send)
            assert not daily.claim("send", pending=True), "a confirmed send is never taken over"
            # a pending claim far older than any send takes is abandoned even if its pid was reused
            send.write_text(json.dumps({"pid": os.getpid(), "at": time.time() - daily.PENDING_LIMIT - 60}),
                            encoding="utf-8")
            assert daily.claim("send", pending=True)
            # the claims of an older version (empty files) and a permanent claim are never taken over
            assert daily.claim("forever") and not daily.abandoned(daily.marker(daily.CLAIM_DIR, "forever"))
            assert not daily.claim("forever", pending=True)
        finally:
            daily.CLAIM_DIR = keep
        daily.CLAIM_DIR = Path(tmp) / "never_made"
        try:
            daily.prune()                                   # no folder yet: no error
        finally:
            daily.CLAIM_DIR = keep


def test_reminders_are_set_for_a_campus_day_or_a_lecture_and_told_once():
    """Personal reminders: the quick times (the next campus day, before the next lecture) follow the timetable;
    a reminder is told once at its minute, in the app and on the phone, with its Moodle page; a snoozed one is
    told again an hour later; one that did not go out is tried on the next tick; a change keeps its place.
    Monday stays an activity — no lecture alerts."""
    from datetime import timedelta
    from uninotifier import feed, reminders

    sch = schedule.load_schedule()
    # Monday is an activity: no lecture alert or Join button, Wednesday's online lecture keeps them
    for hm in ((18, 0), (19, 0)):
        assert schedule.due_messages(sch, datetime(2026, 10, 19, *hm)) == [], "Monday"
    assert [k for _, k, _, _ in schedule.due_messages(sch, datetime(2026, 10, 21, 19, 0))] == ["start"]

    # when: next campus day, before the next lecture
    tue = datetime(2026, 10, 13, 18, 0)
    # campus days are Sunday–Wednesday only: Saturday's labs and Wednesday's online lecture don't count
    assert reminders.next_campus_day(tue, sch) == datetime(2026, 10, 18, 8, 30), "Sunday, not Saturday's lab"
    assert reminders.next_campus_day(datetime(2026, 10, 17, 7, 30), sch) == datetime(2026, 10, 18, 8, 30)
    assert reminders.next_campus_day(datetime(2026, 10, 18, 9, 0), sch) == datetime(2026, 10, 20, 8, 30), "then Tuesday"
    # before next lecture: in-person lectures only (Tuesday's Big Data slot is an activity)
    assert reminders.before_next_lecture("Big Data", tue, sch) == (datetime(2026, 10, 18, 10, 30), "Big Data")
    assert reminders.before_next_lecture("Big Data", datetime(2026, 10, 18, 12, 0), sch)[0] == \
        datetime(2026, 10, 25, 10, 30), "not Tuesday's activity slot"
    assert reminders.before_next_lecture("Arabic Communication Skills", tue, sch) == \
        (datetime(2026, 10, 18, 9, 0), "Linear Algebra (1)"), "an online-only course: the next class on campus"
    assert reminders.before_next_lecture(None, tue, sch)[0] == datetime(2026, 10, 18, 9, 0), "any course"
    assert reminders.when_text(datetime(2026, 10, 14, 18, 0).timestamp()) == "Wed 14 Oct · 6:00 PM"

    with tempfile.TemporaryDirectory() as tmp:
        keep = (reminders.STATE_FILE, reminders.CLAIM_DIR, notifier.send_message, feed.record)
        reminders.STATE_FILE, reminders.CLAIM_DIR = Path(tmp) / "r.json", Path(tmp) / "sent"
        sent, recorded, ok = [], [], {"v": True}
        notifier.send_message = lambda text, picture=None: sent.append(text) or ok["v"]
        feed.record = lambda kind, text, url=None, extra=None: recorded.append((kind, text, url)) or True
        try:
            # delivery: once, at the minute; snooze makes it a new delivery
            item = reminders.add("Buy the textbook", time.time() - 5, "Big Data", "https://x/post")
            assert reminders.send_due() == 1 and reminders.send_due() == 0
            text = sent[-1]
            assert text.startswith("*Reminder*") and "Buy the textbook" in text and "Big Data" in text
            assert _legacy_markdown_ok(text)
            assert recorded[-1] == ("reminder", text, "https://x/post"), "the phone is told, Open goes to its page"
            assert reminders.pending() == [], "delivered: no longer upcoming"
            later = reminders.snooze(item["id"])["due"]                 # an hour from now: a new delivery then
            assert reminders.send_due() == 0 and reminders.send_due(later + 1) == 1, "snoozed: sent again"
            future = reminders.add("Submit the form", time.time() + 30 * 86400)
            assert reminders.snooze(future["id"])["due"] == future["due"] + 3600, \
                "a reminder for next month moves an hour after its own time, never to an hour from now"
            assert reminders.remove(future["id"])["note"] == "Submit the form" and reminders.get(future["id"]) is None

            # a message that did not go out is not remembered: the next tick tells it
            ok["v"] = False
            retry = reminders.add("Bring the form", time.time() - 5)
            told = len(recorded)
            assert reminders.send_due() == 0 and len(recorded) == told, "not kept: the phone is not told"
            ok["v"] = True
            assert reminders.send_due() == 1 and "Bring the form" in sent[-1]
            assert reminders.get(retry["id"]) is not None, "a delivered reminder is kept a week, then forgotten"

            # a change keeps its place; a new time is a new delivery; what is gone is None, never an error
            kept = reminders.add("Old words", time.time() + 86400, "Big Data")
            changed = reminders.update(kept["id"], note="  New words  ")
            assert changed["note"] == "New words" and changed["due"] == kept["due"] and changed["course"] == "Big Data"
            assert reminders.update(kept["id"], note="   ")["note"] == "New words", "a blank text keeps the old one"
            soon = time.time() - 1
            assert reminders.update(kept["id"], due=soon)["due"] == soon and reminders.send_due() == 1
            assert "New words" in sent[-1]
            for gone in (reminders.update(999, note="x"), reminders.snooze(999), reminders.remove(999), reminders.get(999)):
                assert gone is None
            far = reminders.add("x" * (reminders.NOTE_LIMIT + 50), time.time() + timedelta(days=3).total_seconds())
            assert len(far["note"]) == reminders.NOTE_LIMIT, "a note made from an update is kept whole, up to its limit"
        finally:
            reminders.STATE_FILE, reminders.CLAIM_DIR, notifier.send_message, feed.record = keep


def test_a_late_exam_notice_says_what_is_really_left():
    """The PC was off or asleep: the 24 hour notice goes out two hours before the exam, and must not say 24 hours
    to go. The one at the exam's own time, sent hours later, must not say it is starting now."""
    from uninotifier import reminders

    hour, due = 3600, 1_800_000_000
    exam = {"id": 1, "note": "Databases exam", "due": due}
    day, one = reminders.EXAM_LEADS

    def title(lead, now):
        return reminders.message(exam, lead, now).splitlines()[0]

    from datetime import timedelta
    at_time = timedelta(0)
    assert title(day, due - 24 * hour) == title(day, due - 24 * hour + 120) == "*Reminder — 24 hours to go*"
    assert title(day, due - 2 * hour) == "*Reminder — 2 hours to go*"
    assert title(one, due - hour) == "*Reminder — 1 hour to go*"
    assert title(one, due - 20 * 60) == "*Reminder — 20 min to go*"
    assert title(day, due - 80 * 60) == "*Reminder — 80 min to go*"
    assert title(at_time, due + 20) == "*Reminder — starting now*"
    assert title(at_time, due + 3 * hour) == "*Reminder — its time has passed*"
    assert reminders.message({**exam, "note": "Buy the textbook"}, at_time, due + 3 * hour).startswith("*Reminder*\n")


def test_a_forum_with_an_announcement_is_told_and_an_empty_one_is_not():
    """A forum whose description carries an announcement is announced (with its words); an empty forum stays
    silent; every kind of new item is kept for the app with its link."""
    monitor = _package("uninotifier.monitor")

    course = "20261-الاتصال والتواصل باللغة الإنجليزية-ش27-3-و"
    notice = ("<h3>إعلان هام لطلبة المساق</h3><p>يرجى من جميع الطلبة شراء الكتاب يومي الثلاثاء والأربعاء، "
              "من كلية الآداب، الطابق الأول.</p>")

    def item(kind, cmid, **extra):
        return {"name": f"{kind} {cmid}", "type": kind, "course": course, "cmid": str(cmid),
                "url": f"https://x/mod/{kind}/view.php?id={cmid}", **extra}
    forum = item("forum", 66689, name="اعلان هام", _body=notice)
    assert not media.silent_container(forum) and media.silent_container(item("forum", 14908))
    assert not media.silent_container(item("page", 1))

    with tempfile.TemporaryDirectory() as tmp:
        keep = monitor.deliver
        sent = []
        monitor.deliver = lambda header, body="", url=None, shots=(), app=None: sent.append((header, body, url)) or True
        try:
            pdf = Path(tmp) / "Chapter 1.pdf"
            pdf.write_bytes(b"%PDF")
            cases = [(item("assign", 1), {"kind": "activity"}),
                     (item("resource", 3), {"kind": "file", "path": str(pdf), "size": 4}),
                     (item("url", 4), {"kind": "link", "target": "https://youtu.be/x"}),
                     (item("page", 5, _body="<p>Install Outlook</p>"), {"kind": "text"}),
                     (forum, {"kind": "activity"}),
                     (item("teamscheduler", 7), {"kind": "meeting", "meeting": {"url": "https://teams.microsoft.com/l/x",
                                                                               "details": []}})]
            for it, art in cases:
                assert monitor.notify_new_item(it, None, art)
                assert sent[-1][2], (it["type"], "kept with a link")
            header, body, url = sent[-2]                        # the forum announcement
            assert header.startswith("*New Announcement*") and "شراء الكتاب" in body and url == forum["url"]
            assert sent[-1][2] == "https://teams.microsoft.com/l/x", "a meeting opens the meeting itself"
        finally:
            monitor.deliver = keep

    # monitor.run: the forum with an announcement in its description is reported, the empty one is not
    with tempfile.TemporaryDirectory() as tmp:
        keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD", "run_scan", "notify_new_item",
                                                 "send_schedule_messages", "mfa_allowed", "notify_new_course")}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = lambda c: True
        announced = []
        monitor.notify_new_item = lambda it, deadline, art, submitted=None: announced.append(it["name"]) or True
        content = {"8806-66689": forum, "8806-14908": item("forum", 14908, name="Announcements")}
        monitor.run_scan = lambda saved, notify_new, mfa_handler=None: {
            "courses": {"8806": {"name": course, "url": "https://x/c"}}, "content": dict(content), "deadlines": {},
            "artifacts": {}, "updates": {}, "edits": {}, "posts": {}, "forum_posts": {}, "submissions": {},
            "link_changes": [], "seconds": 1.0, "browser_used": False}
        try:
            monitor.save_data({**monitor.load_saved_data(), "courses": {"8806": {"name": course, "url": "https://x/c"}},
                               "content": {"8806-1": item("page", 1)}})
            monitor.run()
            assert announced == ["اعلان هام"], announced
            assert {"8806-66689", "8806-14908"} <= set(json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))["content"])
        finally:
            for k, v in keep.items():
                setattr(monitor, k, v)


_EXAMS_OVERVIEW = """<table><tr><th>Course name</th><th>Grade</th></tr>
<tr><td><a href="https://exams.example/course/user.php?mode=grade&id=1&user=9">Exams-20261-Big Data-AllSec-3</a></td><td>-</td></tr>
<tr><td><a href="https://exams.example/course/user.php?mode=grade&id=2&user=9">Exams-20261-Zeta Studies-Sec12-3-E</a></td><td>24.00</td></tr>
<tr><td></td><td></td></tr></table>"""


def _exams_report(grade="24.00", top="0–30", pct="80.00 %", name="Midterm exam"):
    return f"""<table class="generaltable user-grade"><tr><th class="header column-itemname">Grade item</th></tr>
<tr class="cat_30 spacer"><td></td></tr>
<tr class="cat_30"><th class="level2 item column-itemname"><div><span class="small">Quiz</span><div class="rowtitle">
<a class="gradeitemheader" href="https://exams.example/mod/quiz/view.php?id=7">{name}</a></div></div></th>
<td class="column-weight">100.00 %</td><td class="column-grade"><div><div>{grade}</div><div>Actions</div></div></td>
<td class="column-range">{top}</td><td class="column-percentage">{pct}</td></tr>
<tr class="cat_30 lastrow"><th class="column-itemname"><div class="rowtitle">Course total</div></th><td>-</td>
<td class="column-grade"><div><div>{grade}</div></div></td><td class="column-range">{top}</td><td class="column-percentage">{pct}</td></tr></table>"""


def test_the_exams_site_pages_are_read_into_courses_and_marks():
    """exams.py: the grades overview is one line per course ('-' = no mark yet, the 'Exams-20261-' label and the section
    dropped from the name); a course's report is its exams with the mark, the maximum and the percentage, the course
    total kept apart (never an exam of its own)."""
    from uninotifier import exams
    courses = exams.parse_overview(_EXAMS_OVERVIEW)
    assert [(c["course"], c["grade"]) for c in courses] == [("Big Data", "-"), ("Zeta Studies", "24.00")]
    assert courses[1]["url"].endswith("id=2&user=9")
    report = exams.parse_course(_exams_report())
    assert report["items"] == [{"name": "Midterm exam", "url": "https://exams.example/mod/quiz/view.php?id=7",
                                "grade": "24.00", "max": 30.0, "percent": "80.00 %"}]
    assert report["total"]["grade"] == "24.00"
    assert exams.parse_course(_exams_report(grade="-"))["items"][0]["grade"] == "-"
    assert exams.number("24.00") == 24.0 and exams.number("-") is None and exams.number("") is None


def test_the_exams_site_reads_a_course_page_only_when_its_grade_changed():
    """exams.read signs in with the form's token, reads the overview, and opens a course's own page only when its grade
    is not what the caller already has — the load on the exams site stays one sign-in and one page. A course page that
    fails keeps the old grade, so it is looked at again next time. A site that is down, a refused sign-in, an overview
    that fails or holds no course: an ExamsError that never carries the password. Every request has a timeout."""
    import requests
    from types import SimpleNamespace
    from uninotifier import exams

    login_page = '<form><input type="hidden" name="logintoken" value="tok-123"></form>'
    zeta = "https://exams.example/course/user.php?mode=grade&id=2&user=9"
    big_data = "https://exams.example/course/user.php?mode=grade&id=1&user=9"

    class Site:
        def __init__(self, signed_in=True, overview=_EXAMS_OVERVIEW, down=()):
            self.signed_in, self.overview, self.down, self.calls, self.headers = signed_in, overview, set(down), [], {}

        def _answer(self, url, timeout, text):
            assert timeout, f"{url} without a timeout"
            self.calls.append(url)
            if url in self.down:
                raise requests.ConnectionError("no route")
            return SimpleNamespace(text=text)

        def get(self, url, timeout=None):
            pages = {exams.LOGIN_URL: login_page, exams.OVERVIEW_URL: self.overview,
                     big_data: _exams_report(grade="-"), zeta: _exams_report(grade="24.00")}
            return self._answer(url, timeout, pages[url])

        def post(self, url, timeout=None, data=None):
            self.posted = data
            return self._answer(url, timeout, '<a href="/login/logout.php">Log out</a>' if self.signed_in else "Invalid login")

    secret = "made-up-pass#2"
    keep = exams.requests

    def read(site, known=None):
        exams.requests = SimpleNamespace(Session=lambda: site, RequestException=requests.RequestException)
        try:
            return exams.read("209900001", secret, known)
        finally:
            exams.requests = keep

    def refused(site, words):
        try:
            read(site)
        except exams.ExamsError as raised:
            assert words in str(raised) and secret not in str(raised), raised
            return
        raise AssertionError(f"ExamsError ({words}) was expected")

    # nothing known yet: every course's page is read
    site = Site()
    courses = read(site)
    assert site.posted == {"username": "209900001", "password": secret, "logintoken": "tok-123"}
    assert site.headers["User-Agent"] and site.calls == [exams.LOGIN_URL, exams.LOGIN_URL, exams.OVERVIEW_URL, big_data, zeta]
    assert [c["report"]["items"][0]["grade"] for c in courses] == ["-", "24.00"]

    # Zeta Studies' grade is the one already known: its page is not opened
    site = Site()
    courses = read(site, {"Zeta Studies": {"overview": "24.00"}, "Big Data": {"overview": "10.00"}})
    assert zeta not in site.calls and big_data in site.calls
    assert courses[1]["report"] is None and courses[0]["report"] is not None

    # a course page that fails: no report, and the grade stays the known one, so the next look tries again
    courses = read(Site(down={big_data}), {"Big Data": {"overview": "-"}})
    assert courses[0]["report"] is None and courses[0]["grade"] == "-" and courses[1]["report"] is not None

    refused(Site(down={exams.LOGIN_URL}), "could not be reached")
    refused(Site(signed_in=False), "did not accept the sign-in")
    refused(Site(down={exams.OVERVIEW_URL}), "grades could not be read")
    refused(Site(overview="<table></table>"), "had no courses")
    assert exams.requests is keep


def test_the_exams_watch_tells_a_new_or_changed_mark_once_and_stays_quiet_otherwise():
    """exams_watch.compare: the first look is no news (it only remembers); then a mark that appears is one message
    ('24 / 30 (80%)'), a changed one says what it was, the same mark again says nothing, a course not read again
    keeps what was known, and a course that shows up later already marked is news."""
    from uninotifier import exams, exams_watch
    over = exams.parse_overview(_EXAMS_OVERVIEW)

    def look(grades, state):
        courses = []
        for course, grade in zip(over, grades):
            course = dict(course, grade=grade)
            course["report"] = exams.parse_course(_exams_report(grade=grade))
            courses.append(course)
        return exams_watch.compare(state, courses)

    news, state = look(["-", "24.00"], {"courses": {}})
    assert news == [] and state["started"], "the first look only remembers"
    news, state = look(["-", "24.00"], state)
    assert news == [], "the same marks: silence"
    news, state = look(["18.00", "24.00"], state)
    assert [(n["course"], n["mark"], n["was"]) for n in news] == [("Big Data", "18 / 30 (80%)", None)]
    text = exams_watch.message(news[0])
    assert text.startswith("*Midterm Mark Posted*") and "Big Data" in text and "18 / 30" in text
    news, state = look(["18.00", "26.00"], state)
    assert [(n["course"], n["was"], n["now"]) for n in news] == [("Zeta Studies", "24.00", "26.00")]
    changed = exams_watch.message(news[0])
    assert changed.startswith("*Midterm Mark Changed*") and "*It was:* 24" in changed
    unread = [dict(c, report=None) for c in over]                 # not read again: what was known is kept
    news, state = exams_watch.compare(state, unread)
    assert news == [] and state["courses"]["Big Data"]["items"] == {"Midterm exam": "18.00"}
    later = dict(over[0], course="Databases", grade="12.00", report=exams.parse_course(_exams_report(grade="12.00")))
    news, state = exams_watch.compare(state, [later])
    assert [n["course"] for n in news] == ["Databases"], "a new course already marked is news"
    intro = exams_watch.intro([dict(c, grade=g) for c, g in zip(over, ["-", "24.00"])])
    assert "Already out (1)" in intro and "Waiting for (1)" in intro and "Big Data" in intro


def test_a_midterm_mark_taken_off_the_exams_site_is_told_once_and_no_longer_used():
    """A mark the exams site showed and now shows as '-' (or no longer lists in a course's grade table) went in
    silence: the calculator lost it unsaid. Now it is one message, 'Midterm Mark Removed' with what it was; the mark
    is no longer the one in use; nothing more is said while it stays off, and a mark that comes back is posted again.
    A page that is no grade table at all (it did not load right: read again next time), a grade the site cannot give
    for a moment ("Error"), an exam renamed and the first look take nothing away. The watch says how often it really
    looks: every minute."""
    from uninotifier import exams, exams_watch
    over = exams.parse_overview(_EXAMS_OVERVIEW)

    def look(grades, state):
        courses = [dict(c, grade=g, report=exams.parse_course(_exams_report(grade=g))) for c, g in zip(over, grades)]
        return exams_watch.compare(state, courses)

    news, state = look(["-", "24.00"], {"courses": {}})
    assert news == []
    news, state = look(["18.00", "24.00"], state)
    assert [n["course"] for n in news] == ["Big Data"] and state["courses"]["Big Data"]["mark"]["got"] == 18
    news, state = look(["-", "24.00"], state)
    assert [(n["course"], n["exam"], n["removed"], n["was"], n["mark"]) for n in news] == \
        [("Big Data", "Midterm exam", True, "18.00", "18 / 30")]
    text = exams_watch.message(news[0])
    assert text.startswith("*Midterm Mark Removed*") and "Big Data" in text and "*It was:* 18 / 30" in text
    assert "Posted" not in text and "*Mark:*" not in text and "may be being corrected" in text
    assert "mark" not in state["courses"]["Big Data"] and exams_watch.effective(state, "Big Data") is None
    yours = exams_watch.message({**news[0], "yours": "20 / 30"})
    assert "You entered 20 / 30 yourself" in yours, "a mark you typed stays in use and the message says so"
    news, state = look(["-", "24.00"], state)
    assert news == [], "told once"
    news, state = look(["18.00", "24.00"], state)
    assert [(n["course"], n["was"]) for n in news] == [("Big Data", None)]
    assert exams_watch.message(news[0]).startswith("*Midterm Mark Posted*"), "back again: posted again"

    big = over[0]
    gone = dict(big, grade="-", report={"items": [], "total": {"grade": "-", "max": 30.0, "percent": ""}})
    news, after = exams_watch.compare(state, [gone])
    assert [(n["course"], n["removed"], n["mark"]) for n in news] == [("Big Data", True, "18 / 30")], \
        "its row gone from a grade table that is still there: taken off too"
    # a page that is no grade table (a maintenance or sign-in page answered without an error) takes nothing away and
    # is read again at the next look: the old overview is kept, so the overview's '-' still differs from it
    broken = dict(big, grade="-", report={"items": [], "total": None})
    news, after = exams_watch.compare(state, [broken])
    assert news == [] and after["courses"]["Big Data"] == state["courses"]["Big Data"]
    assert after["courses"]["Big Data"]["overview"] == "18.00" and exams_watch.effective(after, "Big Data")["got"] == 18
    news, after = exams_watch.compare(after, [gone])
    assert [n["removed"] for n in news] == [True], "the next look that reads the page tells it"
    # a grade the site cannot give for a moment ("Error" while it recalculates) is no removal, and no new post after
    news, after = look(["Error", "24.00"], state)
    assert news == [] and exams_watch.effective(after, "Big Data")["got"] == 18, "the mark it had stays"
    news, after = look(["18.00", "24.00"], after)
    assert news == [], "the same mark once the site can give it again: nothing to say"
    # two exams: the midterm's row is gone, a quiz keeps its mark: told; a renamed exam with its mark: not
    def two(*rows):
        return dict(big, grade="23.00", report={"items": [{"name": n, "grade": g, "max": m, "percent": "", "url": ""}
                                                          for n, g, m in rows], "total": None})
    news, after = exams_watch.compare(state, [two(("Midterm exam", "18.00", 30.0), ("Quiz 1", "5.00", 10.0))])
    news, after = exams_watch.compare(after, [two(("Quiz 1", "5.00", 10.0))])
    assert [(n["exam"], n["removed"]) for n in news] == [("Midterm exam", True)]
    news, after = exams_watch.compare(state, [two(("Midterm", "18.00", 30.0))])
    assert not any(n.get("removed") for n in news), "the same exam under a new name is not taken off"
    first = {"courses": {"Big Data": {"overview": "18.00", "items": {"Midterm exam": "18.00"}}}}
    assert exams_watch.compare(first, [gone])[0] == [], "the first look only remembers"
    assert "every minute" in exams_watch.intro([]) and "2 minutes" not in exams_watch.intro([])


def test_the_exams_flow_tells_you_and_remembers_only_what_went_out():
    """bot/exams_flow.check_once: the first look sends one 'watch is on' message; a new mark sends its message, and the
    phone is told with the exams site's page to open; a message that does not go out leaves the mark unremembered so
    the next look tells it; a site that cannot be read says nothing and is tried again later."""
    from uninotifier import exams, exams_watch, feed, notifier, portal
    from uninotifier.bot import exams_flow
    over = exams.parse_overview(_EXAMS_OVERVIEW)
    sent, recorded, ok = [], [], {"v": True}
    keep = (exams.read, notifier.send_message, portal.credentials, feed.record)
    grades = {"v": ["-", "24.00"]}

    def read(user, password, known=None):
        return [dict(c, grade=g, report=exams.parse_course(_exams_report(grade=g))) for c, g in zip(over, grades["v"])]

    def down(user, password, known=None):
        raise exams.ExamsError("the exams site could not be reached")
    exams.read = read
    notifier.send_message = lambda text, picture=None: sent.append((text, picture)) or ok["v"]
    feed.record = lambda kind, text, url=None, extra=None: recorded.append((kind, text, url)) or True
    portal.credentials = lambda: ("209900001", "pw")
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        assert exams_flow.check_once() == 1 and len(sent) == 1 and sent[0][0].startswith("*Midterm Marks Watch is on*")
        assert exams_flow.check_once() == 0 and len(sent) == 1, "nothing new: nothing sent"
        grades["v"] = ["18.00", "24.00"]
        ok["v"] = False
        assert exams_flow.check_once() == 0 and len(sent) == 2, "the message did not go out"
        ok["v"] = True
        assert exams_flow.check_once() == 1 and len(sent) == 3, "told again at the next look"
        assert sent[-1][0].startswith("*Midterm Mark Posted*") and callable(sent[-1][1]), "its picture, taken when sent"
        assert recorded[-1][0] == "grade" and recorded[-1][1] == sent[-1][0] and recorded[-1][2].startswith("https://exams.example/")
        assert len(recorded) == 1, "a message that did not go out is not on the phone"
        assert exams_flow.check_once() == 0 and len(sent) == 3, "now remembered"
        exams.read = down
        grades["v"] = ["19.00", "24.00"]
        assert exams_flow.check_once() == 0 and len(sent) == 3
        assert exams_watch.load()["courses"]["Big Data"]["overview"] == "18.00", "a failed look changes nothing"
        portal.credentials = lambda: None
        assert exams_flow.check_once() == 0, "no portal login: nothing is read"
    finally:
        exams.read, notifier.send_message, portal.credentials, feed.record = keep
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_what_you_change_in_the_app_during_a_look_is_kept():
    """A look reads the exams site for seconds; a midterm typed in the app, one taken back, or the watch switched off
    meanwhile is what stays, in the watch and in the grade calculator: the look never puts back what it read before."""
    from uninotifier import exams, exams_watch, feed, gpa, notifier, portal
    from uninotifier.bot import exams_flow
    from uninotifier.web import actions
    over = exams.parse_overview(_EXAMS_OVERVIEW)
    meanwhile = {"do": None}

    def read(user, password, known=None):
        if meanwhile["do"]:
            meanwhile["do"]()                       # the student, in the app, while the site is being read
        return [dict(c, grade=g, report=exams.parse_course(_exams_report(grade=g))) for c, g in zip(over, ("18.00", "24.00"))]

    with tempfile.TemporaryDirectory() as tmp:
        keep = (exams.read, notifier.send_message, portal.credentials, feed.record,
                gpa.STATE_FILE, exams_watch.STATE_FILE, exams_watch.FOUND_FILE)
        gpa.STATE_FILE, exams_watch.STATE_FILE = Path(tmp) / "gpa.json", Path(tmp) / "exams_watch.json"
        exams_watch.FOUND_FILE = Path(tmp) / "midterm_found.json"
        exams.read = read
        notifier.send_message = lambda text, picture=None: True
        feed.record = lambda kind, text, url=None, extra=None: True
        portal.credentials = lambda: ("209900001", "pw")
        try:
            record = gpa.load()
            record["courses"] = {"Big Data": gpa.new_course()}
            gpa.save(record)
            midterm = lambda: gpa.load()["courses"]["Big Data"].get("midterm")
            exams_flow.check_once()                                         # the first look: the site's 18 / 30
            assert midterm() == {"got": 18.0, "out_of": 30.0}, midterm()

            meanwhile["do"] = lambda: actions.marks({"course": "Big Data", "midterm": {"got": 26, "out_of": 30}})
            exams_flow.check_once()
            assert (exams_watch.load().get("manual") or {}).get("Big Data", {}).get("got") == 26.0, "typed: kept"
            assert midterm() == {"got": 26.0, "out_of": 30.0}, ("yours reaches the calculator", midterm())

            meanwhile["do"] = lambda: actions.marks({"course": "Big Data", "midterm": None})
            exams_flow.check_once()
            assert "Big Data" not in (exams_watch.load().get("manual") or {}), "taken back: stays taken back"
            assert midterm() == {"got": 18.0, "out_of": 30.0}, midterm()

            meanwhile["do"] = lambda: exams_watch.set_enabled(False)
            exams_flow.check_once()
            assert not exams_watch.enabled(), "switched off during a look: stays off"
        finally:
            (exams.read, notifier.send_message, portal.credentials, feed.record,
             gpa.STATE_FILE, exams_watch.STATE_FILE, exams_watch.FOUND_FILE) = keep


def test_the_exams_site_sign_in_is_refused_cleanly():
    """exams.sign_in: a refused sign-in or an unreachable site is an ExamsError with words, never a traceback."""
    import requests
    from uninotifier import exams

    class Reply:
        def __init__(self, text):
            self.text = text

    class Session:
        def __init__(self, post_text="<html>wrong password</html>", fail=False):
            self.post_text, self.fail = post_text, fail

        def get(self, url, timeout=None):
            if self.fail:
                raise requests.ConnectionError("down")
            return Reply('<form><input name="logintoken" value="abc"></form>')

        def post(self, url, data=None, timeout=None):
            assert data["logintoken"] == "abc" and data["username"] == "209900001"
            return Reply(self.post_text)
    exams.sign_in(Session('<a href="/login/logout.php">Log out</a>'), "209900001", "pw")
    for session, words in ((Session(), "did not accept"), (Session(fail=True), "could not be reached")):
        try:
            exams.sign_in(session, "209900001", "pw")
            raise AssertionError("a refused sign-in must raise")
        except exams.ExamsError as e:
            assert words in str(e)


def test_a_midterm_mark_lowers_what_a_course_can_reach_until_the_coursework_total_takes_over():
    """The calculator knows each course's midterm: 24 of 30 means 94 at best; the coursework total (out of 60) then
    replaces it. A mark entered by hand wins over the site's; removing it brings the site's back; a course with no mark
    has no limit. Everything lands in gpa.json via apply_to_gpa."""
    from uninotifier import exams_watch, gpa
    keep_file = gpa.STATE_FILE
    gpa.STATE_FILE = Path(tempfile.mkdtemp(prefix="uninotifier-mid-")) / "gpa.json"
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        record = gpa.load()
        record["courses"] = {"Alpha Course": gpa.new_course(), "Beta Course": gpa.new_course()}
        gpa.save(record)
        state = {"courses": {"Alpha Course": {"overview": "24.00", "items": {"M": "24.00"},
                                              "mark": {"got": 24.0, "out_of": 30.0, "exam": "M"}}}}
        assert exams_watch.apply_to_gpa(state) == ["Alpha Course"]
        alpha = gpa.load()["courses"]["Alpha Course"]
        assert alpha["midterm"] == {"got": 24.0, "out_of": 30.0} and gpa.ceiling(alpha) == 94.0
        assert "midterm" not in gpa.load()["courses"]["Beta Course"] and gpa.ceiling(gpa.new_course()) == 100.0
        assert exams_watch.apply_to_gpa(state) == [], "nothing changed: nothing written"
        gpa.set_coursework(alpha, 50.0, 60.0)                      # the coursework total takes over: 50 of 60 -> 90 at best
        assert gpa.ceiling(alpha) == 90.0
        exams_watch.set_manual("Alpha Course", 27.0, 30.0)
        mark = exams_watch.effective({**state, "manual": exams_watch.load()["manual"]}, "Alpha Course")
        assert (mark["got"], mark["source"]) == (27.0, "you"), "what you enter wins over the site"
        assert exams_watch.effective(state, "Beta Course") is None
        exams_watch.set_manual("Beta Course", 20.0, 25.0)
        exams_watch.apply_to_gpa()
        assert gpa.ceiling(gpa.load()["courses"]["Beta Course"]) == 95.0
        assert exams_watch.clear_manual("Beta Course") and not exams_watch.clear_manual("Beta Course")
        exams_watch.apply_to_gpa()
        assert "midterm" not in gpa.load()["courses"]["Beta Course"], "removed: no limit again"
        assert exams_watch.hundred(24, 30) == 80.0 and exams_watch.hundred(0, 0) == 0.0
    finally:
        gpa.STATE_FILE = keep_file
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_a_new_midterm_mark_message_has_the_mark_out_of_100_the_best_possible_and_a_picture():
    """The message: the mark itself (24 / 30), out of 100 (80 / 100), the most the course can reach (94), and — when
    you entered one yourself — that yours is in use; the picture of the grade page goes beside it, taken only when
    the message is sent; without a picture it still goes. The phone opens the course's page on the exams site."""
    from uninotifier import exams, exams_watch, feed, gpa, notifier
    from uninotifier.bot import exams_flow
    keep = (exams.screenshots, notifier.send_message, feed.record, gpa.STATE_FILE)
    gpa.STATE_FILE = Path(tempfile.mkdtemp(prefix="uninotifier-mid-")) / "gpa.json"
    texts, recorded, taken = [], [], []
    notifier.send_message = lambda text, picture=None: texts.append((text, picture() if callable(picture) else picture)) or True
    feed.record = lambda kind, text, url=None, extra=None: recorded.append((kind, url)) or True
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    item = {"course": "Alpha Course", "exam": "Midterm exam", "was": None, "now": "24.00", "mark": "24 / 30 (80%)", "got": 24.0,
            "out_of": 30.0, "url": "https://exams.example/q", "course_url": "https://exams.example/c"}
    state = {"courses": {"Alpha Course": {"overview": "24.00", "items": {}, "mark": {"got": 24.0, "out_of": 30.0, "exam": "M"}}}}
    try:
        exams.screenshots = lambda *a: taken.append(a) or [b"\x89PNG-grades"]
        assert exams_flow._notify(item, state, ("209900001", "pw"))
        caption, png = texts[-1]
        assert png == b"\x89PNG-grades" and taken[-1][-1] == "https://exams.example/c"
        assert "*Mark:* *24 / 30 (80%)*" in caption and "*Out of 100:* *80 / 100*" in caption
        assert "*Best possible in the course:* *94*" in caption and "entered" not in caption
        assert recorded[-1] == ("grade", "https://exams.example/c")
        exams_watch.set_manual("Alpha Course", 25.0, 30.0)
        mine = {**state, "manual": exams_watch.load()["manual"]}
        exams.screenshots = lambda *a: []
        assert exams_flow._notify(item, mine, ("209900001", "pw")), "no picture: the message still goes"
        text, png = texts[-1]
        assert png is None and "You entered 25 / 30 yourself" in text and "*94*" not in text and "*95*" in text
    finally:
        exams.screenshots, notifier.send_message, feed.record, gpa.STATE_FILE = keep
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_the_midterm_watch_can_be_switched_off_and_on():
    """Midterm Watch is on by default and looks when it is due; switched off it never looks; on again, it does."""
    from uninotifier import exams_watch
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        assert exams_watch.enabled() and exams_watch.due()
        exams_watch.set_enabled(False)
        assert not exams_watch.enabled() and not exams_watch.due(now=time.time() + 10 ** 7)
        exams_watch.set_enabled(True)
        assert exams_watch.due()
    finally:
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_a_midterm_mark_found_in_a_moodle_file_is_kept_and_used_below_the_sites_mark():
    """A doctor's marks file (Word / PDF / Excel / a post) with your row, named like a midterm, is kept as the course's
    midterm mark: the monitor's message says so; a file not named like a midterm, or without a mark out of a maximum,
    is not kept; what you enter wins over the exams site's mark, which wins over the one found on Moodle."""
    from uninotifier import exams_watch
    from uninotifier.monitor import notify
    exams_watch.FOUND_FILE.unlink(missing_ok=True)
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        note = notify.midterm_note("20261-Zeta Studies-AllSec-3", ["Midterm results.xlsx", "Results"], {"summary": "24/30", "details": []})
        assert note == "*Saved in Midterm Watch:* 24 / 30 (80 / 100)", note
        state = {"courses": {}}
        assert exams_watch.effective(state, "Zeta Studies") == {"got": 24.0, "out_of": 30.0, "source": "moodle", "exam": "Midterm results.xlsx / Results"}
        assert notify.midterm_note("20261-Zeta Studies-AllSec-3", ["نتائج الامتحان النصفي.pdf"], {"summary": "٢٦ من ٣٠"}).endswith("26 / 30 (86.7 / 100)")
        for titles, summary in ((["Assignment 1 marks.xlsx"], "9/10"), (["Midterm.pdf"], "Present"), (["Midterm.pdf"], "40/30"), (["Midterm.pdf"], "")):
            assert notify.midterm_note("20261-Other Course-AllSec-3", titles, {"summary": summary}) == "", (titles, summary)
        assert exams_watch.effective(state, "Other Course") is None and notify.midterm_note("x", ["Midterm"], None) == ""
        site = {"courses": {"Zeta Studies": {"mark": {"got": 22.0, "out_of": 30.0, "exam": "M"}}}}
        assert exams_watch.effective(site, "Zeta Studies")["source"] == "site", "the site's own mark wins over a file's"
        assert exams_watch.effective({**site, "manual": {"Zeta Studies": {"got": 25.0, "out_of": 30.0}}}, "Zeta Studies")["source"] == "you"
    finally:
        exams_watch.FOUND_FILE.unlink(missing_ok=True)
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_notifications_do_not_say_when_they_were_detected_or_their_status():
    """It is told the moment it is seen: no 'Detected' time on any notification, and no 'Status: Pending' (a submitted
    one is never announced at all)."""
    from uninotifier import media
    item = {"type": "quiz", "course": "20261-Zeta Studies-AllSec-3", "name": "Quiz (2)", "url": "https://x/q", "section": "General"}
    deadline = {"type": "quiz", "timestamp": 2e9, "opens": 2e9, "closes": 2.1e9, "name": "Quiz (2)", "course": item["course"]}
    for text in (media.build_item_message(item, deadline), media.build_reminder_message(deadline, "24h"),
                 media.build_item_message(item, None), media.build_content_update_message(item),
                 media.build_unclassified_message(item), media.build_grade_message(item, "9/10")):
        assert "Detected" not in text and "Status" not in text and not text.endswith("\n"), text
    assert "Zeta Studies" in media.build_item_message(item, deadline) and "Opens" in media.build_item_message(item, deadline)


def test_an_exam_reminder_is_one_reminder_that_tells_three_times():
    """A note that speaks of an exam, a midterm or a quiz is kept once but is told 24 hours before, 1 hour before
    and when it starts — each notice once; a reminder set late has no notice whose time had passed; a bot that was
    off sends only the latest notice that is due; any other reminder is told once, as before."""
    from uninotifier import notifier, reminders

    is_exam = reminders.is_exam
    for yes in ("امتحان منتصف الفصل", "الامتحان النصفي", "اختبار قصير", "كويز الفصل الأول", "موعد الميد", "ميد جبر",
                "Midterm exam", "quiz 2", "Exams on Sat"):
        assert is_exam({"note": yes}), yes
    for no in ("ميدان الحرية", "ميديا", "submit the report", "call the doctor", "", None):
        assert not is_exam({"note": no}), no

    hour = 3600
    due = 2_000_000_000.0
    item = {"id": 7, "note": "امتحان جبر خطي\nالقاعات: 9134", "due": due, "course": "Linear Algebra (1)",
            "created": due - 5 * 86400, "message_id": None}
    plain = {"id": 8, "note": "call the doctor", "due": due, "created": due - 5 * 86400}
    from uninotifier import feed
    sent = []
    keep = (reminders.CLAIM_DIR, reminders.load, notifier.send_message, feed.record)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            reminders.CLAIM_DIR = Path(tmp)
            reminders.load = lambda: {"next_id": 9, "items": [dict(item), dict(plain)]}
            notifier.send_message = lambda text, picture=None: sent.append((text, None)) or True
            feed.record = lambda kind, text, url=None, extra=None: True

            assert reminders.send_due(due - 25 * hour) == 0, "nothing is due yet"
            assert reminders.send_due(due - 24 * hour) == 1 and "24 hours to go" in sent[-1][0]
            assert reminders.send_due(due - 24 * hour + 60) == 0, "the same notice is not sent twice"
            assert reminders.send_due(due - hour) == 1 and "1 hour to go" in sent[-1][0]
            assert reminders.send_due(due - 600) == 0
            assert reminders.send_due(due) == 2          # the exam's third notice and the plain reminder
            assert any("starting now" in text for text, _ in sent)
            assert sum("call the doctor" in text for text, _ in sent) == 1 and len(sent) == 4, [t[:30] for t, _ in sent]
            assert reminders.send_due(due + 3600) == 0
            assert reminders.delivered(item), "after the last notice it is a delivered reminder"

            # a bot that was off: only the latest due notice goes out, the earlier ones are skipped
            sent.clear()
            late = {**item, "id": 11}
            reminders.load = lambda: {"next_id": 12, "items": [dict(late)]}
            assert reminders.send_due(due - 30 * 60) == 1 and "30 min to go" in sent[0][0]
            assert reminders.send_due(due - 29 * 60) == 0, "the 24 h notice is not told afterwards"

            # an exam reminder sent whole before notices existed (its plain marker is there): nothing early follows
            sent.clear()
            old = {**item, "id": 13, "created": due - 5 * 86400}
            (Path(tmp) / f"{reminders._key(old)}.sent").write_text("", encoding="utf-8")
            reminders.load = lambda: {"next_id": 14, "items": [dict(old)]}
            assert reminders.send_due(due + 3 * 86400) == 0 and not sent, "an old, delivered reminder is quiet"

            # set 10 hours before: no 24 h notice at all, the 1 h one still comes
            sent.clear()
            soon = {**item, "id": 12, "created": due - 10 * hour}
            reminders.load = lambda: {"next_id": 13, "items": [dict(soon)]}
            assert reminders.send_due(due - 9 * hour) == 0, "no '24 hours to go' for an exam set 10 hours ahead"
            assert reminders.send_due(due - hour) == 1 and "1 hour to go" in sent[0][0]
        finally:
            reminders.CLAIM_DIR, reminders.load, notifier.send_message, feed.record = keep


def test_thursday_counts_for_a_student_who_is_on_campus_that_day():
    """Some faculties teach on Thursday: the next campus day includes it for a student with a class in person on it,
    and stays Sunday to Wednesday for everyone else."""
    from datetime import datetime
    from uninotifier import reminders

    def week(**days):
        return {"days": {day: [{"start": "10:00", "mode": mode}] for day, mode in days.items()}}
    wednesday_evening = datetime(2026, 11, 4, 20, 0)                       # 1 Nov 2026 is a Sunday
    assert reminders.next_campus_day(wednesday_evening, week(sun="In-Person", thu="Online")).day == 8
    assert reminders.next_campus_day(wednesday_evening, week(sun="In-Person", thu="In-Person")).day == 5
    assert reminders.campus_days({"thu": [{"mode": "Activity"}]}) == reminders.CAMPUS_DAYS
    assert reminders.campus_days({"thu": [{"mode": "Blended"}]})[-1] == "thu"
    # a blended course's day (the portal's mark for its campus lecture) is a day you are there
    assert reminders.next_campus_day(wednesday_evening, week(sun="In-Person", thu="Blended")).day == 5


def test_a_quiz_the_instructor_hid_is_no_longer_a_task():
    """A hidden quiz stays in Moodle's calendar but leaves the course page, and its own address leads to the course
    page: it is no task, gets no reminder, and comes back when it is shown again. One Moodle only restricts, or one
    that cannot be asked about, stays."""
    from types import SimpleNamespace
    from uninotifier import tasks
    monitor = _package("uninotifier.monitor")
    scan, timed, alerts = monitor.scan, monitor.timed, monitor.alerts

    def quiz(cmid, opens):
        return {"name": f"Quiz {cmid}", "course": "20261-Compilers-AllSec-1", "type": "quiz", "timestamp": opens,
                "opens": opens, "closes": opens + 3600, "event": "open", "submitted": False,
                "url": f"https://x/mod/quiz/view.php?id={cmid}"}

    now = time.time()
    shown = {"c-1": {"type": "quiz", "name": "Quiz 1", "url": "https://x/mod/quiz/view.php?id=1", "done": False}}
    deadlines = {f"quiz-{n}": quiz(n, now + 1800) for n in (1, 2, 3, 4)}
    deadlines["quiz-9"] = quiz(9, now - 86400)                                  # over: nothing left to ask about
    answers = {"2": "https://x/course/view.php?id=5", "3": "https://x/r.php/course/cms/3/restricted", "4": None}
    asked = []

    def get(url, **kwargs):
        cmid = url.rsplit("=", 1)[1]
        asked.append(cmid)
        if answers[cmid] is None:
            raise ConnectionError("no network")
        return SimpleNamespace(url=answers[cmid], status=200, ok=True)

    http = SimpleNamespace(request=SimpleNamespace(get=get))
    scan.check_hidden(http, shown, deadlines)
    assert sorted(asked) == ["2", "3", "4"], "one on the course page is not asked about, nor one that is over"
    assert [k for k, d in deadlines.items() if d.get("hidden")] == ["quiz-2"]
    listed = [t["name"] for t in tasks.open_tasks({"deadlines": deadlines, "content": shown}, now)]
    assert listed == ["Quiz 1", "Quiz 3", "Quiz 4"], listed
    sent, keep = [], alerts.send
    alerts.send = lambda text, *a, **k: sent.append(text) or True
    try:
        timed.send_deadline_reminders(deadlines)
    finally:
        alerts.send = keep
    assert len(sent) == 3 and not any("Quiz 2" in text for text in sent), sent
    assert moodle.update_deadlines(deadlines, [{"modulename": "quiz", "eventtype": "open", "timesort": now + 1800,
                                                "action": {"url": "https://x/mod/quiz/view.php?id=2"}, "name": "Quiz 2"}
                                               ])["quiz-2"]["hidden"], "the calendar still lists it: still hidden"

    shown["c-2"] = {"type": "quiz", "name": "Quiz 2", "url": "https://x/mod/quiz/view.php?id=2", "done": False}
    asked.clear()
    scan.check_hidden(http, shown, deadlines)
    assert not deadlines["quiz-2"].get("hidden"), "shown again"
    assert asked == ["4"], "one Moodle answered about is left for an hour; one it could not answer is asked again"
    import inspect
    run = inspect.getsource(scan)
    assert "        check_hidden(http, content, deadlines)" in run, "the scheduled check asks"
    assert '        check_removed_marks(http, content, saved["grades"])' in run


def test_a_marked_quiz_that_left_the_course_page_keeps_its_mark():
    """A quiz the instructor closed off after marking it is no longer on the course page, but the mark was earned:
    it stays in the course's quizzes and in the grade calculator's sum. Not one of another term's course, and not
    one the instructor deleted."""
    from types import SimpleNamespace
    from uninotifier.web import data
    scan = _package("uninotifier.monitor").scan
    course = "20261-Compilers-AllSec-1"

    def quiz(cmid, name):
        return {"type": "quiz", "name": name, "course": course, "url": f"https://x/mod/quiz/view.php?id={cmid}", "done": True}

    saved = {"content": {"c-2": quiz(2, "Quiz 2")}, "undated": {},
             "deadlines": {"quiz-1": {**quiz(1, "Quiz 1"), "timestamp": 0, "submitted": True}},
             "grades": {"quiz-1": {"grade": "3/8", "told": "3/8"}, "quiz-2": {"grade": "7/8", "told": "7/8"},
                        "quiz-7": {"grade": "9/10", "name": "Old quiz", "course": "20251-Compilers-AllSec-2"},
                        "quiz-8": {"grade": "1/5"}, "assign-9": {"grade": "3/5", "name": "Report", "course": course},
                        "quiz-5": {"grade": "2/8", "name": "Set again", "course": course,
                                   "url": "https://x/mod/quiz/view.php?id=5"}}}
    asked = SimpleNamespace(request=SimpleNamespace(get=lambda url, **k: (_ for _ in ()).throw(ConnectionError("x"))))
    scan.check_grades(asked, saved["content"], saved["deadlines"], saved)
    assert saved["grades"]["quiz-1"]["name"] == "Quiz 1" and saved["grades"]["quiz-1"]["course"] == course
    assert saved["grades"]["quiz-2"]["name"] == "Quiz 2"
    saved["deadlines"].clear()                                        # the record alone is enough from here on

    def get(url, **kwargs):
        deleted = url.endswith("=5")
        return SimpleNamespace(url=url if deleted else "https://x/r.php/course/cms/1/restricted",
                               status=404 if deleted else 200, ok=not deleted)

    scan.check_removed_marks(SimpleNamespace(request=SimpleNamespace(get=get)), saved["content"], saved["grades"])
    assert saved["grades"]["quiz-5"]["gone"] and not saved["grades"]["quiz-1"].get("gone")
    assert [(q["name"], q["got"], q["out_of"]) for q in data.course_quizzes(saved, "Compilers")] == \
        [("Quiz 1", 3.0, 8.0), ("Quiz 2", 7.0, 8.0)]
    assert [(q["key"], q["got"]) for q in data.online_quizzes(saved, "Compilers")] == [("quiz-1", 3.0), ("quiz-2", 7.0)]


def test_the_index_check_never_lists_what_is_closed_to_you_and_never_hides_what_may_be_yours():
    """The 6-hourly look at the activity indexes also lists work kept from this student (another group's): it showed as
    a task for one run, then left. One that does not open for you is not listed; one that opens, and one that could not
    be asked about, is."""
    import inspect
    from types import SimpleNamespace
    scan = _package("uninotifier.monitor").scan
    answers = {"1": ("https://x/r.php/course/cms/1/restricted", 200), "2": ("https://x/course/view.php?id=5", 200),
               "3": ("https://x/mod/assign/view.php?id=3", 404), "4": ("https://x/mod/assign/view.php?id=4", 200),
               "5": None, "6": ("https://x/error", 500)}

    def get(url, **kwargs):
        found = answers[url.rsplit("=", 1)[1]]
        if found is None:
            raise ConnectionError("no network")
        return SimpleNamespace(url=found[0], status=found[1], ok=found[1] == 200)

    http = SimpleNamespace(request=SimpleNamespace(get=get))
    content = {f"9-{n}": {"name": f"Essay {n}", "type": "assign", "url": f"https://x/mod/assign/view.php?id={n}"}
               for n in answers}
    content["9-7"] = {"name": "Already there", "type": "assign", "url": "https://x/mod/assign/view.php?id=7"}
    scan.drop_closed(http, content, [k for k in content if k != "9-7"])
    assert sorted(content) == ["9-4", "9-5", "9-6", "9-7"], sorted(content)
    assert moodle.activity_state(http, "https://x/mod/assign/view.php?id=1") == "restricted"
    assert "drop_closed(http, content, " in inspect.getsource(scan.run_scan), "the scheduled check uses it"


def test_an_assignment_that_is_not_open_yet_says_when_it_opens():
    """An assignment with an opening time still ahead is listed (it is the student's), but says when it opens: in
    Tasks and in its "New Assignment" message. Once that time has passed it is an ordinary task."""
    from uninotifier import tasks
    from uninotifier.monitor import scan, state
    url = "https://x/mod/assign/view.php?id=31"
    page = ('<div data-region="activity-dates"><div><span>Opens:</span> Monday, 28 December 2037, 7:00 PM</div></div>'
            '<div class="submissionstatustable">Submission status No submissions have been made yet</div>')
    opens = datetime(2037, 12, 28, 19, 0).timestamp()
    item = {"name": "Homework 3", "type": "assign", "course": "20261-Zeta Studies-AllSec-3", "url": url, "cmid": "31"}
    keep = moodle.fetch_html
    moodle.fetch_html = lambda http, u: page
    try:
        content, saved = {"9-31": dict(item)}, {"content": {}}
        assert scan.check_submissions(None, content, {}, saved) == {"assign-31": False}
        assert saved["opens"] == {"assign-31": opens} and content["9-31"]["_opens"] == opens
        assert "Opens" in media.build_item_message(content["9-31"], None)
        held = {"content": {"9-31": item}, "undated": saved["undated"], "opens": saved["opens"]}
        assert tasks.open_tasks(held, opens - 3600)[0]["opens"] == opens
        assert tasks.open_tasks(held, opens + 1)[0]["opens"] is None, "open now: an ordinary task"
        due = {"assign-31": {"type": "assign", "name": "Homework 3", "url": url, "timestamp": opens + 86400}}
        dated = tasks.open_tasks({"deadlines": due, "opens": saved["opens"]}, opens - 60)[0]
        assert (dated["opens"], dated["due"]) == (opens, opens + 86400)
        # the instructor takes the opening time away: forgotten
        page = '<div class="submissionstatustable">Submission status No submissions have been made yet</div>'
        scan.check_submissions(None, {"9-31": dict(item)}, {}, saved)
        assert saved["opens"] == {}
    finally:
        moodle.fetch_html = keep
    assert "opens" in state.STATE_KEYS


def test_what_can_wait_is_read_less_often_and_the_rest_every_run():
    """Every check read the page of every task with a date ahead and of every task still without a mark, a request
    each, a minute apart. A task already handed in waits five minutes and a long-unmarked one two; a task still to
    do, a new one, a recent mark and a manual check do not wait."""
    from types import SimpleNamespace
    from uninotifier import probe
    from uninotifier.monitor import config, scan, state

    base = 2_000_000_000.0
    clock = [base]

    def assign(n):
        return {"type": "assign", "name": f"HW {n}", "course": "c", "url": f"https://x/mod/assign/view.php?id={n}"}

    content = {f"c-{n}": assign(n) for n in (1, 2, 3, 4)}
    deadlines = {f"assign-{n}": {"type": "assign", "timestamp": base + 90 * 86400, "submitted": n != 2}
                 for n in (1, 2, 3)}
    saved = {"content": {key: content[key] for key in ("c-1", "c-2", "c-4")}, "undated": {"assign-4": True}}
    read = []
    keep = (moodle.fetch_submission_status, scan.time, config.MANUAL_RUN)
    moodle.fetch_submission_status = lambda http, url: read.append(url[-1]) or True
    scan.time, config.MANUAL_RUN = SimpleNamespace(time=lambda: clock[0]), False
    try:
        for run in range(5):                                        # five runs, a minute apart
            clock[0] = base + run * 60
            deadlines["assign-2"]["submitted"] = False
            scan.check_submissions(None, content, deadlines, saved)
        assert read.count("2") == 5, "still to do: every run"
        assert read.count("3") == 5, "new: at once"
        assert read.count("1") == 1 and read.count("4") == 1, ("handed in: once in five minutes", read)
        read.clear()
        for run in range(5, 30, 5):                                 # a check set to every five minutes misses none
            clock[0] = base + run * 60
            scan.check_submissions(None, content, deadlines, saved)
        assert read.count("1") == 5 and read.count("4") == 5, read
        deadlines["assign-1"]["timestamp"] = clock[0] + 1800         # due within the hour: it may be taken back
        read.clear()
        for run in range(3):
            clock[0] += 60
            scan.check_submissions(None, content, deadlines, saved)
        assert read.count("1") == 3, ("handed in, due soon: every run", read)
        deadlines["assign-1"]["timestamp"] = base + 90 * 86400
        assert "status_read" in state.STATE_KEYS
        config.MANUAL_RUN = True
        read.clear()
        scan.check_submissions(None, content, deadlines, saved)
        assert sorted(read) == ["1", "2", "3", "4"], "a manual check reads them all"
    finally:
        moodle.fetch_submission_status, scan.time, config.MANUAL_RUN = keep

    def due(days_ago, seconds_since_look):
        record = {"since": base - days_ago * 86400, "checked": base - seconds_since_look}
        return scan._grade_due("assign", {"timestamp": base - days_ago * 86400}, True, record, base)

    assert due(2, 60), "a recent task without a mark: every run"
    assert not due(20, 60) and due(20, 120), "an older one: every other run"
    assert probe.PROBE_SECONDS == 60, "Moodle's messages: within about a minute"


def test_pages_of_one_name_are_told_as_one():
    """One instructor splits a unit into seven pages of one name: one message with their number, not seven equal
    ones. Files and work of the student's own are told one by one."""
    from uninotifier.monitor import run
    page = {"name": "Unit 12", "type": "page", "section": "Unit 12", "course_id": "7", "manual": True, "done": True}
    items = {f"7-{n}": dict(page) for n in range(7)}
    items.update({"7-20": {**page, "type": "resource"}, "7-21": {**page, "type": "resource"},
                  "7-30": {**page, "type": "assign", "done": False}, "7-31": {**page, "type": "assign", "done": False},
                  "7-40": {**page, "done": False}, "7-50": {**page, "name": "Unit 13"}})
    groups = run.same_named(items)
    assert [len(g) for g in groups] == [7, 1, 1, 1, 1, 1, 1], "only the read-and-done pages of one name go together"
    message = media.build_item_message({**page, "course": "Big Data", "_copies": 7}, None)
    assert "*Unit 12* (7)" in message and message.count("Unit 12") == 1, message


def _dated_page(**dates) -> str:
    """An activity page as Moodle prints it: its dates block, then an assignment's status or a quiz's facts."""
    labels = {"opens": "Opens", "closes": "Closes", "due": "Due"}
    block = "".join(f"<div><strong>{labels[k]}:</strong> {datetime.fromtimestamp(at):%A, %d %B %Y, %I:%M %p}</div>"
                    for k, at in dates.items() if k != "quiz")
    body = ('<div role="main"><div class="quizinfo">Attempts allowed: 1</div></div>' if "quiz" in dates else
            '<div class="submissionstatustable">Submission status No submissions have been made yet</div>')
    return f'<div data-region="activity-dates">{block}</div>{body}'


def _watched(pages: dict):
    """(content, a look) for invented activities whose pages are `pages`: {cmid: (type, page)}."""
    from uninotifier.monitor import scan
    content = {f"9-{cmid}": {"name": f"Task {cmid}", "type": kind, "course": "20261-Zeta Studies-AllSec-3", "cmid": cmid,
                             "url": f"https://x/mod/{kind}/view.php?id={cmid}"} for cmid, (kind, _) in pages.items()}

    def look(deadlines, saved):
        keep = moodle.fetch_html
        moodle.fetch_html = lambda http, url: pages[url.rsplit("=", 1)[1]][1]
        try:
            return scan.check_submissions(None, content, deadlines, saved)
        finally:
            moodle.fetch_html = keep
    return content, look


def test_a_time_the_instructor_moves_is_told_once_and_the_reminders_follow_it():
    """An instructor moves a quiz or a due date: Moodle sends nothing, so the check compares what each page shows with
    what it showed before, tells it once (again only if it could not be told), and the reminders count to the new time."""
    from uninotifier.monitor import times
    opens, closes, due = (datetime(2037, 3, 10, 9, 40).timestamp(), datetime(2037, 3, 10, 14, 50).timestamp(),
                          datetime(2037, 3, 20, 23, 59).timestamp())
    pages = {"1": ("quiz", _dated_page(opens=opens, closes=closes, quiz=True)), "2": ("assign", _dated_page(due=due))}
    content, look = _watched(pages)
    quiz = {"type": "quiz", "name": "Task 1", "url": content["9-1"]["url"], "opens": opens, "closes": closes,
            "timestamp": opens, "event": "open", "reminded_24h": True, "reminded_1h": True}
    homework = {"type": "assign", "name": "Task 2", "url": content["9-2"]["url"], "timestamp": due,
                "reminded_24h": False, "reminded_1h": False}
    deadlines, saved = {"quiz-1": quiz, "assign-2": homework}, {"content": dict(content)}
    look(deadlines, saved)
    assert saved["time_changes"] == {}, "what is there when first looked at is not a change"

    # the quiz moves (the calendar still says the old time: the page wins)
    later = opens + 3 * 86400
    pages["1"] = ("quiz", _dated_page(opens=later, closes=later + 600, quiz=True))
    look(deadlines, saved)
    assert list(saved["time_changes"]) == ["quiz-1"], saved["time_changes"]
    assert (quiz["opens"], quiz["closes"], quiz["timestamp"]) == (later, later + 600, later)

    keep, sent, ok = notifier.send_message, [], [False]
    notifier.send_message = lambda text, picture=None: sent.append(text) or ok[0]
    try:
        saved["deadlines"] = deadlines
        times.tell(saved)
        assert list(saved["time_changes"]) == ["quiz-1"], "not sent: still owed"
        assert quiz["reminded_24h"] is True, "nothing is re-armed before you are told"
        ok[0] = True
        sent.clear()
        times.tell(saved)
        times.tell(saved)
    finally:
        notifier.send_message = keep
    assert len(sent) == 1 and saved["time_changes"] == {}, sent
    assert quiz["reminded_24h"] is False and quiz["reminded_1h"] is False, "the reminders are about the new time"
    message = sent[0]
    assert message.startswith("*Time Changed*") and "Task 1" in message and "Zeta Studies" in message, message
    assert f"Opens {notifier.format_timestamp(later)}" in message, message
    assert f"was {notifier.format_timestamp(opens)}" in message and f"was {notifier.format_timestamp(closes)}" in message
    look(deadlines, saved)
    assert saved["time_changes"] == {}, "told once"

    # a calendar that lags behind never makes it go back and forth
    quiz.update(opens=opens, closes=closes, timestamp=opens)
    look(deadlines, saved)
    assert saved["time_changes"] == {} and quiz["timestamp"] == later

    # moved and moved back before it was told: nothing happened
    pages["2"] = ("assign", _dated_page(due=due + 86400))
    look(deadlines, saved)
    assert list(saved["time_changes"]) == ["assign-2"]
    pages["2"] = ("assign", _dated_page(due=due))
    look(deadlines, saved)
    assert saved["time_changes"] == {} and homework["timestamp"] == due


def test_a_moved_time_that_asks_nothing_of_you_is_not_told():
    """Handed in, or wholly in the past: kept, not told. A date added to work that had none, and a closed assignment
    that is extended, are told (and the extended one is open again)."""
    from uninotifier.monitor import times
    now = time.time()
    day = 86400
    due = datetime(2037, 3, 20, 23, 59).timestamp()
    past = datetime(2020, 3, 20, 23, 59).timestamp()
    pages = {"3": ("assign", _dated_page(due=due)), "4": ("assign", _dated_page(due=past)), "5": ("assign", _dated_page())}
    content, look = _watched(pages)

    def entry(cmid, at, **extra):
        return {"type": "assign", "name": f"Task {cmid}", "url": content[f"9-{cmid}"]["url"], "timestamp": at, **extra}
    deadlines = {"assign-3": entry("3", due), "assign-4": entry("4", past)}
    saved = {"content": {}}                                    # new to the check: every one is read
    look(deadlines, saved)
    pages["3"] = ("assign", _dated_page(due=due + day).replace("No submissions have been made yet", "Submitted for grading"))
    pages["4"] = ("assign", _dated_page(due=past + day))
    look(deadlines, saved)
    assert saved["time_changes"] == {}, saved["time_changes"]

    pages["5"] = ("assign", _dated_page(due=due))              # no date before, one now
    look(deadlines, saved)
    assert list(saved["time_changes"]) == ["assign-5"] and saved["time_changes"]["assign-5"]["was"] == {"due": None}
    message = media.build_time_change_message([saved["time_changes"]["assign-5"]])
    assert f"Due {notifier.format_timestamp(due)}" in message and "was not set" in message, message

    closed = deadlines["assign-4"]                              # closed, then extended to next week
    closed.update(timestamp=now + 7 * day, late_open=False, notice="told", reminded_24h=True, reminded_1h=True)
    pages["4"] = ("assign", _dated_page(due=(now + 7 * day) // 60 * 60))
    saved["time_changes"] = {}
    # the run is tried again after a dropped connection: it starts from the deadlines as they were, and still re-arms
    as_before = dict(closed)
    look(deadlines, saved)
    assert list(saved["time_changes"]) == ["assign-4"], saved["time_changes"]
    again = {"assign-3": deadlines["assign-3"], "assign-4": as_before}
    look(again, saved)
    saved["deadlines"] = again
    keep = notifier.send_message
    notifier.send_message = lambda text, picture=None: True
    try:
        times.tell(saved)
    finally:
        notifier.send_message = keep
    assert "late_open" not in as_before and "notice" not in as_before and as_before["reminded_24h"] is False


def test_many_moved_times_are_one_message():
    """An instructor who shifts a whole course does not send a message per task."""
    from uninotifier.monitor import times
    due = datetime(2037, 3, 20, 23, 59).timestamp()
    change = {"type": "assign", "course": "20261-Zeta Studies-AllSec-3", "url": "https://x/a",
              "was": {"due": due}, "now": {"due": due + 86400}}
    saved = {"time_changes": {f"assign-{n}": dict(change, name=f"Task {n}") for n in range(5)}}
    keep, sent = notifier.send_message, []
    notifier.send_message = lambda text, picture=None: sent.append(text) or True
    try:
        times.tell(saved)
    finally:
        notifier.send_message = keep
    assert len(sent) == 1 and saved["time_changes"] == {}, sent
    assert sent[0].startswith("*Times Changed*") and all(f"Task {n}" in sent[0] for n in range(5)), sent[0]
    assert _legacy_markdown_ok(sent[0]), sent[0]


def test_the_scheduled_check_tells_a_moved_time():
    """Through the whole run: the first one keeps the times silently, the next tells a moved one, the third nothing."""
    monitor = _package("uninotifier.monitor")
    due = datetime(2037, 3, 20, 23, 59).timestamp()
    pages = {"6": ("assign", _dated_page(due=due))}
    content, look = _watched(pages)
    course = content["9-6"]["course"]

    def fake_scan(saved, notify_new, mfa_handler=None):
        deadlines = {k: dict(v) for k, v in saved["deadlines"].items()} or {
            "assign-6": {"type": "assign", "name": "Task 6", "url": content["9-6"]["url"], "timestamp": due,
                         "course": course, "reminded_24h": False, "reminded_1h": False}}
        submissions = look(deadlines, saved)
        return {"courses": {"9": {"name": course, "url": "https://x/c"}}, "content": {k: dict(v) for k, v in content.items()},
                "deadlines": deadlines, "artifacts": {}, "submissions": submissions, "link_changes": [], "seconds": 1.0,
                "browser_used": False, "updates": {}, "edits": {}, "grades": {}, "posts": {}, "forum_posts": {}}
    sent = []
    with tempfile.TemporaryDirectory() as tmp:
        names = ("DATA_FILE", "USERNAME", "PASSWORD", "run_scan", "notify_new_item", "notify_new_course",
                 "send_schedule_messages", "mfa_allowed")
        keep = {k: getattr(monitor, k) for k in names}
        send = notifier.send_message
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = monitor.notify_new_item = lambda *a, **k: True
        monitor.run_scan = fake_scan
        notifier.send_message = lambda text, picture=None: sent.append(text) or True
        try:
            monitor.run()
            pages["6"] = ("assign", _dated_page(due=due - 86400))
            monitor.run()
            monitor.run()
        finally:
            notifier.send_message = send
            for k, v in keep.items():
                setattr(monitor, k, v)
    told = [t for t in sent if "Time Changed" in t]
    assert len(told) == 1 and notifier.format_timestamp(due - 86400) in told[0], sent


def test_an_activity_page_gives_every_date_it_shows():
    from lxml import html as lxml_html
    page = ('<div data-region="activity-dates"><div><strong>Opened:</strong> Monday, 28 December 2037, 10:00 AM</div>'
            '<div><strong>Closed:</strong> Monday, 28 December 2037, 10:10 AM</div>'
            '<div><strong>Due:</strong> Tuesday, 29 December 2037, 11:59 PM</div></div>'
            '<div>Opens: Monday, 1 January 2038, 8:00 AM (written by the instructor)</div>')
    assert moodle.page_dates(lxml_html.fromstring(page)) == {
        "opens": datetime(2037, 12, 28, 10, 0).timestamp(), "closes": datetime(2037, 12, 28, 10, 10).timestamp(),
        "due": datetime(2037, 12, 29, 23, 59).timestamp()}
    assert moodle.page_dates(lxml_html.fromstring("<div>Due: Tuesday, 29 December 2037, 11:59 PM</div>")) == {}, \
        "only the page's own dates block: never a date the instructor typed"


def test_a_moved_time_is_caught_at_the_edges():
    """Closed work that is extended before it was ever looked at, a closing time pulled back into the past, and an
    opening time taken away: each is told, and the entry follows."""
    from uninotifier.monitor import times
    now = time.time() // 60 * 60
    day = 86400

    def told(saved, deadlines):
        saved["deadlines"], keep, sent = deadlines, notifier.send_message, []
        notifier.send_message = lambda text, picture=None: sent.append(text) or True
        try:
            times.tell(saved)
        finally:
            notifier.send_message = keep
        return sent

    # closed and not handed in when this check first saw the course, then extended
    pages = {"7": ("assign", _dated_page(due=now + 7 * day))}
    content, look = _watched(pages)
    closed = {"type": "assign", "name": "Task 7", "url": content["9-7"]["url"], "timestamp": now - day,
              "late_open": False, "notice": "told", "reminded_24h": True, "reminded_1h": True}
    saved = {"content": dict(content), "deadlines": {"assign-7": closed}}
    moved = {"assign-7": dict(closed, timestamp=now + 7 * day)}                  # the calendar says the new date
    look(moved, saved)
    assert saved["time_changes"]["assign-7"]["was"] == {"due": now - day}, saved["time_changes"]
    assert len(told(saved, moved)) == 1
    assert moved["assign-7"]["reminded_24h"] is False and "late_open" not in moved["assign-7"]

    # a closing time pulled back to an hour ago: the quiz is over, and you are told
    pages = {"8": ("quiz", _dated_page(closes=now + 5 * day, quiz=True))}
    content, look = _watched(pages)
    quiz = {"type": "quiz", "name": "Task 8", "url": content["9-8"]["url"], "opens": None, "closes": now + 5 * day,
            "timestamp": now + 5 * day, "event": "close", "reminded_24h": False, "reminded_1h": False}
    saved = {"content": dict(content), "deadlines": {"quiz-8": dict(quiz)}}
    look(saved["deadlines"] | {}, saved)
    pages["8"] = ("quiz", _dated_page(closes=now - 3600, quiz=True))
    moved = {"quiz-8": dict(quiz, closes=now - 3600, timestamp=now - 3600)}
    look(moved, saved)
    sent = told(saved, moved)
    assert len(sent) == 1 and "already passed" in sent[0], sent

    # the opening time is taken away: the quiz is open now, and the reminders count to its closing
    opens, closes = now + 3 * day, now + 5 * day
    pages = {"9": ("quiz", _dated_page(opens=opens, closes=closes, quiz=True))}
    content, look = _watched(pages)
    quiz = {"type": "quiz", "name": "Task 9", "url": content["9-9"]["url"], "opens": opens, "closes": closes,
            "timestamp": opens, "event": "open", "reminded_24h": True, "reminded_1h": True}
    deadlines = {"quiz-9": quiz}
    saved = {"content": dict(content), "deadlines": {"quiz-9": dict(quiz)}}
    look(deadlines, saved)
    pages["9"] = ("quiz", _dated_page(closes=closes, quiz=True))
    look(deadlines, saved)
    assert (quiz["opens"], quiz["timestamp"], quiz["event"]) == (None, closes, "close"), quiz
    sent = told(saved, deadlines)
    assert len(sent) == 1 and f"Opens: open now{chr(10)}was {notifier.format_timestamp(opens)}" in sent[0], sent
    assert quiz["reminded_24h"] is False and quiz["reminded_1h"] is False
    look(deadlines, saved)
    assert saved["time_changes"] == {}, "told once"
    quiz.update(opens=opens, timestamp=opens, event="open")          # a calendar that still lists the old opening
    look(deadlines, saved)
    assert saved["time_changes"] == {} and (quiz["opens"], quiz["timestamp"]) == (None, closes), quiz


def test_an_opening_taken_away_never_repeats_a_reminder_while_the_calendar_still_lists_it():
    """The real run, over and over: the calendar (update_deadlines), the page, the change message, the reminders. A
    calendar that goes on listing an opening the page no longer shows must not re-arm the reminders every time."""
    from uninotifier.monitor import timed, times
    now = time.time() // 60 * 60
    opens, closes = now + 7200, now + 18000
    pages = {"10": ("quiz", _dated_page(opens=opens, closes=closes, quiz=True))}
    content, look = _watched(pages)

    def event(kind, at):
        return {"modulename": "quiz", "eventtype": kind, "timesort": at, "name": "Task 10",
                "action": {"url": content["9-10"]["url"]}, "course": {"fullname": "c"}}
    calendar = [event("close", closes), event("open", opens)]
    saved, sent = {"content": dict(content), "deadlines": {}}, []

    def run():
        deadlines = moodle.update_deadlines(saved["deadlines"], calendar)
        look(deadlines, saved)
        saved["deadlines"] = deadlines
        times.tell(saved)
        timed.send_deadline_reminders(deadlines)
        return deadlines["quiz-10"]
    keep = notifier.send_message
    notifier.send_message = lambda text, picture=None: sent.append(text) or True
    try:
        run()
        sent.clear()
        pages["10"] = ("quiz", _dated_page(closes=closes, quiz=True))
        for _ in range(4):
            quiz = run()
        assert len(sent) == 1 and "Time Changed" in sent[0], sent
        assert (quiz["opens"], quiz["timestamp"], quiz["event"]) == (None, closes, "close"), quiz

        later = now + 10800                                  # an opening is set again, a new one
        calendar[1] = event("open", later)
        pages["10"] = ("quiz", _dated_page(opens=later, closes=closes, quiz=True))
        sent.clear()
        for _ in range(3):
            quiz = run()
        assert len(sent) == 1 and "Time Changed" in sent[0], sent
        assert (quiz["opens"], quiz["timestamp"]) == (later, later), quiz
    finally:
        notifier.send_message = keep
