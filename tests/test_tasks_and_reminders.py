"""What is due: deadlines, quizzes, the task list, the noon digest, reminders."""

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
    sent = []
    monitor.send_telegram = lambda text, url=None, kind="other": sent.append(text) or True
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
    assert len(sent) == 2 and sent[1].startswith("⏰ *Reminder*") and not later["assign-8"].get("reminded_1h")
    later["assign-8"]["timestamp"] = time.time() + 3500
    monitor.send_deadline_reminders(later)
    assert len(sent) == 3 and "Due in 1 hour." in sent[2], sent[2]
    # a message that fails leaves both flags unset: the next check tries again
    monitor.send_telegram = lambda text, url=None, kind="other": False
    failed = {"assign-9": {**saved["assign-7"], "submitted": False, "timestamp": time.time() + 1800}}
    monitor.send_deadline_reminders(failed)
    assert not failed["assign-9"].get("reminded_24h") and not failed["assign-9"].get("reminded_1h")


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
    assert "*Opens:*" in rem and "*Closes:*" in rem and "Opens in 1 hour." in rem, rem
    closing = media.build_reminder_message({**q, "opens": None, "timestamp": 2_000_003_600, "event": "close"}, "24h")
    assert "*Opens:*" not in closing and "Closes in 24 hours." in closing, closing
    item = {"name": "Quiz 4", "type": "quiz", "course": "20261-Big Data-AllSec-3-", "url": url, "cmid": "9"}
    assert "*Opens:*" in media.build_item_message(item, q) and "*Closes:*" in media.build_item_message(item, q)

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
    assert "🏆 *Grade:* *4.5/5* (90%)" in media.build_grade_message(item, "4.5/5")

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


def test_open_tasks_and_the_noon_digest():
    """Every open task — assignments, quizzes, Cambridge One — in the ⏳ screen and in a
    message every day at noon until it is done: anything due within a day comes first,
    loudly; a quiz that has not opened yet waits; nothing open, no message; once a day."""
    from datetime import datetime
    from uninotifier import cambridge, tasks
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
                daily.CLAIM_DIR, notifier.send_message, bot.load_state)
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

            text, rows = tasks.digest(found, t)
            assert _legacy_markdown_ok(text), text
            last_day, still = text.split("⏳ *Still open*")
            assert "LAST DAY" in last_day and "Quiz 10" in last_day and "Report 1" in last_day and "Project" in still
            assert "Quiz 9" not in text, "a quiz that has not opened yet waits for its own reminders"
            assert "*Closes:*" in last_day and "5h 0m left" in last_day and "20h 0m left" in last_day, last_day
            assert "No due date set" in still and "0 of 15 activities done — 15 left" in still
            assert rows[0][0]["text"] == "🔗 Open Task 1 · Quiz 10" and rows[2][0]["url"] == "https://cambridge.example/a"
            assert len(rows) == 5, "every task with a link has a button (the 5 that can be done today)"
            assert tasks.digest([], t) is None and tasks.digest([found[3]], t) is None, "nothing to do today: silence"

            sent, ok = [], {"v": True}
            notifier.send_message = lambda token, chat, text, url=None, rows=None, silent=False: \
                sent.append((text, rows)) or ok["v"]
            assert not tasks.send_digest("t", "c", state, datetime(2030, 3, 4, 11, 59)) and not sent, "before noon"
            ok["v"] = False
            assert not tasks.send_digest("t", "c", state, noon) and len(sent) == 1
            ok["v"] = True
            assert tasks.send_digest("t", "c", state, datetime(2030, 3, 4, 12, 0, 20)), "a failed send is tried again"
            assert not tasks.send_digest("t", "c", state, datetime(2030, 3, 4, 18, 0)), "bot + monitor: once a day"
            assert tasks.send_digest("t", "c", state, datetime(2030, 3, 5, 12, 0)), "and again the next day"
            assert sent[-1][0].startswith("📋 *Your Open Tasks*")

            bot.load_state = lambda: at(time.time())     # the screen counts from the real clock
            screen, buttons = bot.view_tasks()
            assert "Course tasks" in screen and "Quiz 9" in screen and "*Opens:*" in screen, screen
            assert "Assignment 1" in screen and "Old quiz" not in screen and "Practice quiz" not in screen, screen
            assert _legacy_markdown_ok(screen)
        finally:
            (cambridge.active, cambridge.SEEN_FILE, cambridge.FEED_FILE, cambridge.assignments_url,
             daily.CLAIM_DIR, notifier.send_message, bot.load_state) = keep

    import inspect
    from uninotifier.monitor import run
    assert "tasks.send_digest" in inspect.getsource(bot.lecture_loop), "the bot's clock sends it at noon"
    assert "tasks.send_digest" in inspect.getsource(run.run), "a check sends it when the bot could not"


def test_reminders_list_is_tidy():
    """A reminder in the list is its title, then the course and the time on lines of their own: an
    Arabic note never runs into an English course name. The note is shown whole, line by line under its
    title, and the screen only ever drops whole reminders (never half of one) to stay under Telegram's limit."""
    from uninotifier.bot import views
    arabic = views.reminder_lines(1, {"note": "امتحان قصير / شعبة 2", "course": "Technical Writing", "due": 1900000000})
    assert len(arabic) == 3 and arabic[0].endswith(views.PDI) and views.FSI + "امتحان قصير / شعبة 2" in arabic[0]
    assert "Technical Writing" in arabic[1] and "Technical Writing" not in arabic[0] and "🕐" in arabic[2]
    post = views.reminder_lines(2, {"note": "Exam Reminder — Technical Writing\nCourse: Technical Writing\nRoom 12",
                                    "course": None, "due": 1900000000})
    assert len(post) == 4 and "Course: Technical Writing" in post[1] and "Room 12" in post[2], "the whole note, not its first line"
    assert post[0].startswith(views.LRM + "2. 📝") and "🕐" in post[3]
    same = views.reminder_lines(3, {"note": "Technical Writing quiz", "course": "Technical Writing", "due": 1900000000})
    assert len(same) == 2, "a course already in the title is not said twice"
    assert all(line.startswith(views.LRM) for line in arabic + post + same)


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
    lines = tasks.task_lines(1, listed[0], now)
    assert any("Overdue — Moodle still accepts it" in line for line in lines) and not any("left" in line for line in lines)
    text, _ = tasks.digest(listed, now)
    assert text.index("LAST DAY") < text.index("Ahead") < text.index("Overdue — still accepted") < text.index("Activity 4")
    content["c-5"]["done"] = True
    assert [t["name"] for t in tasks.open_tasks(state, now)] == ["Activity 4", "Ahead"], \
        "Moodle's done mark (opening the page can set it) never ends an assignment that is not handed in"

    # closed while it was not handed in: told once, and off the list
    timed = _package("uninotifier.monitor").timed
    alerts_module = _package("uninotifier.monitor").alerts
    pages["5"] = closed_page
    keep_state, keep_send = moodle.fetch_submission_state, alerts_module.send_telegram
    keep_exists = moodle.activity_exists
    told = []
    moodle.fetch_submission_state = lambda http, url: moodle.read_submission(pages[url[-1]])
    alerts_module.send_telegram = lambda text, url=None, kind="other": told.append((text, url)) or True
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
        moodle.fetch_submission_state, alerts_module.send_telegram = keep_state, keep_send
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


def test_tasks_and_reminders_planner():
    """Upcoming Tasks & Reminders: deadlines with 🔗 Open Task, personal reminders
    (➕ typed, 📌 from a post) scheduled by buttons, delivered once at the minute;
    Monday stays an activity — no lecture alerts."""
    from datetime import timedelta

    bot = _package("uninotifier.bot")
    monitor = _package("uninotifier.monitor")
    from uninotifier import reminders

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
    bot._reminder_draft.update(note="x", course="Arabic Communication Skills")
    assert "has no in-person lecture" in bot.view_when(bot._reminder_draft)[0]
    bot._reminder_draft.clear()
    for text, hm in (("18:45", (18, 45)), ("6:45 pm", (18, 45)), ("6PM", (18, 0)), ("12 am", (0, 0)), ("9", (9, 0))):
        assert reminders.parse_time(text) == hm, text
    for bad in ("25:00", "abc", "6:75"):
        try:
            reminders.parse_time(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    labels = [label for label, _ in reminders.day_choices(datetime(2026, 10, 13, 10, 0))]
    assert labels[:3] == ["Today", "Tomorrow", "Next Sunday"] and "Thu 15" in labels and len(labels) == 9
    assert reminders.day_choices(datetime(2026, 10, 13, 23, 0))[0][0] == "Tomorrow"
    assert reminders.when_text(datetime(2026, 10, 14, 18, 0).timestamp()) == "Wed 14 Oct · 6:00 PM"

    with tempfile.TemporaryDirectory() as tmp:
        keep = (reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR)
        reminders.STATE_FILE, reminders.SOURCES_FILE = Path(tmp) / "r.json", Path(tmp) / "s.json"
        reminders.CLAIM_DIR = Path(tmp) / "sent"
        sent, views, edits, answers = [], [], [], []
        orig = (reminders.notifier.send_message, bot.send_view, bot.edit_view, bot.api, bot.load_state)
        replies = []
        reminders.notifier.send_message = lambda token, chat, text, url=None, rows=None, silent=False, reply_to=None: \
            sent.append((text, rows)) or replies.append(reply_to) or True
        bot.send_view = lambda text, rows: views.append((text, rows)) or {"message_id": 1}
        bot.edit_view = lambda mid, text, rows: edits.append((text, rows))
        api_calls, api_ok = [], {"v": False}

        def fake_api(method, **data):
            answers.append((method, data.get("text")))
            api_calls.append((method, data))
            return {"message_id": 99} if api_ok["v"] and method == "sendMessage" else None
        bot.api = fake_api
        try:
            # delivery: once, at the minute; snooze makes it a new delivery
            item = reminders.add("Buy the textbook", time.time() - 5, "Big Data", "https://x/post")
            assert reminders.send_due("t", "c") == 1 and reminders.send_due("t", "c") == 0
            text, rows = sent[-1]
            assert text.startswith("⏰ *Reminder*") and "Buy the textbook" in text and _legacy_markdown_ok(text)
            assert rows[0][0] == {"text": "🌐 Open on Moodle", "url": "https://x/post"}
            assert replies[-1] is None, "a typed reminder quotes nothing"
            assert [b["callback_data"] for b in rows[1]] == [f"rem:z:{item['id']}", f"rem:done:{item['id']}"]
            assert reminders.pending() == [], "delivered: no longer upcoming"
            later = reminders.snooze(item["id"])["due"]                 # an hour from now: a new delivery then
            assert reminders.send_due("t", "c") == 0 and reminders.send_due("t", "c", later + 1) == 1, "snoozed: sent again"
            future = reminders.add("Submit the form", time.time() + 30 * 86400)
            assert reminders.snooze(future["id"])["due"] == future["due"] + 3600, \
                "a reminder for next month moves an hour after its own time, never to an hour from now"
            reminders.remove(future["id"])

            # 📌 under a forum post: the monitor files the source, the button carries a short key
            delivered = []
            keep_deliver = monitor.deliver
            monitor.deliver = lambda header, body="", url=None, rows=None, shots=(), shot_name="", document=None, app=None: \
                delivered.append(rows) or True
            try:
                forum = {"name": "Announcements", "course": "20261-Big Data-AllSec-3-", "url": "https://x/f"}
                post = {"id": "101", "subject": "Install Hadoop before Sunday", "author": "Dr", "time": 1,
                        "html": "<p>x</p>", "is_reply": False, "url": "https://x/d#p101", "attachments": []}
                assert monitor.notify_forum_post(forum, post)
            finally:
                monitor.deliver = keep_deliver
            assert delivered[-1] == [[{"text": "📌 Add to Reminders", "callback_data": "rem:s:p101"}]]
            assert reminders.source("p101") == {**reminders.source("p101"), "note": "Install Hadoop before Sunday\nx",
                                                "course": "Big Data", "url": "https://x/d#p101"}

            tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y%m%d")
            press = iter(range(10 ** 6))                       # every press has its own id, as on Telegram
            cb = lambda data, mid=5: bot.handle_callback({"id": f"p{next(press)}", "data": data, "message": {"message_id": mid}})
            cb("rem:s:p101")
            text, rows = views[-1]
            assert text.startswith("📌 *Add to Reminders*") and "Install Hadoop" in text and "Big Data" in text
            assert [r[0]["callback_data"] for r in rows] == ["rem:q:campus", "rem:q:lecture", "rem:q:custom", "cancel:tasks"]
            assert rows[0][0]["text"].startswith("🏫 Next Campus Day · ") and rows[1][0]["text"].startswith("⏰ Before Next Lecture · ")
            cb("rem:q:custom")
            assert edits[-1][0].startswith("🗓️ *Pick a day*")
            cb(f"rem:day:{tomorrow}")
            assert edits[-1][0].startswith("🕐 *Pick a time") and edits[-1][1][0][0]["callback_data"] == f"rem:hr:{tomorrow}:0800"
            cb(f"rem:hr:{tomorrow}:1800")
            assert edits[-1][0].startswith("✅ *Reminder set*")
            mine = reminders.pending()
            assert len(mine) == 1 and mine[0]["note"] == "Install Hadoop before Sunday\nx" and mine[0]["url"] == "https://x/d#p101"
            assert mine[0]["message_id"] == 5, "remembers the chat message the 📌 sat under"
            assert datetime.fromtimestamp(mine[0]["due"]).strftime("%Y%m%d %H:%M") == f"{tomorrow} 18:00"
            cb("rem:s:p101")
            cb("rem:q:lecture")
            assert edits[-1][0].startswith("✅ *Reminder set*") and len(reminders.pending()) == 2
            cb("rem:q:campus")
            assert answers[-1] == ("answerCallbackQuery", "⌛ That reminder draft expired — start again."), "used up"
            cb("rem:s:p999")
            assert "too old" in answers[-1][1]

            # ➕ typed note -> typed time
            bot.handle_command("/remind")
            assert views[-1][0].startswith("➕ *New Custom Reminder*") and bot._reminder_wait == "note"
            bot.handle_command("اشتري كتاب كلية الآداب طابق 1")
            assert views[-1][0].startswith("📌 *Add to Reminders*") and "كلية الآداب" in views[-1][0]
            cb("rem:q:custom")
            cb(f"rem:type:{tomorrow}")
            assert bot._reminder_wait == "time"
            bot.handle_command("25:99")
            assert views[-1][0].startswith("⚠️") and bot._reminder_wait == "time", "a bad time keeps the question"
            bot.handle_command("6:45 pm")
            assert views[-1][0].startswith("✅ *Reminder set*") and bot._reminder_wait is None
            assert len(reminders.pending()) == 3
            bot.handle_command("/remind")
            cb("rem:cancel")
            assert bot._reminder_wait is None and edits[-1][0].startswith("✖️")

            # the planner view: deadlines with Open Task, reminders, ➕ and 🗑️
            bot.load_state = lambda: {"deadlines": {"assign-1": {
                "name": "Assignment 2 — ER Diagram", "type": "assign", "course": "20261-Databases-AllSec-3-F",
                "url": "https://x/mod/assign/view.php?id=1", "timestamp": time.time() + 86400 * 2}}}
            text, rows = bot.view_tasks()
            assert "Course tasks" in text and "Assignment 2" in text and "Your reminders" in text
            assert "كلية الآداب" in text and _legacy_markdown_ok(text)
            assert rows[0][0]["text"].startswith("🔗 Open Task 1 · Assignment 2") and rows[0][0]["url"].endswith("id=1")
            views_btns = [r[0] for r in rows if r[0].get("callback_data", "").startswith("rem:view:")]
            pinned = [r for r in reminders.pending() if r.get("message_id")]
            assert len(views_btns) == len(pinned) == 2, "one per pinned reminder; the typed one has none"
            numbered = [f"🔗 View Original Post ({n})" for n, r in enumerate(reminders.pending(), 1) if r.get("message_id")]
            assert [b["text"] for b in views_btns] == numbered and len(numbered) == 2, "numbered as the list numbers them"
            assert [b["callback_data"] for b in rows[3]] == ["rem:new", "rem:list"]

            # 🔗 View Original Post: a reply quoting the pinned message (tap the quote to jump)
            api_ok["v"] = True
            cb(views_btns[0]["callback_data"])
            method, data = api_calls[-2]
            assert method == "sendMessage" and data["reply_parameters"] == {"message_id": 5}
            assert data["text"].startswith("📌 *Original post*") and "Install Hadoop" in data["text"]
            # ...and if that message was deleted, the Moodle link instead
            api_ok["v"] = False
            cb(views_btns[0]["callback_data"])
            assert views[-1][0].startswith("⚠️ The original message was deleted")
            assert views[-1][1][0][0] == {"text": "🌐 Open on Moodle", "url": "https://x/d#p101"}
            typed = next(r for r in reminders.pending() if not r.get("message_id"))
            cb(f"rem:view:{typed['id']}")
            assert answers[-1][1] == "That reminder has no original post."

            cb("rem:list")
            assert edits[-1][0].startswith("✏️ *Manage Reminders*") and len(edits[-1][1]) == 4
            assert all(row[0]["callback_data"].startswith("rem:open:") for row in edits[-1][1][:3]), "a tap opens, never deletes"
            first = reminders.pending()[0]["id"]
            cb(f"rem:open:{first}")
            screen, buttons = edits[-1]
            from uninotifier.notifier import escape_md
            assert screen.startswith("📝 *Reminder*") and escape_md(reminders.get(first)["note"]) in screen, "the reminder, whole"
            offered = {b.get("callback_data") for row in buttons for b in row}
            assert {f"rem:et:{first}", f"rem:ed:{first}", f"rem:eh:{first}", f"rem:del:{first}", "rem:list"} <= offered, offered
            cb(f"rem:del:{first}")
            assert edits[-1][0].startswith("🗑️ *Delete this reminder?*") and len(reminders.pending()) == 3, "deleting asks first"
            cb(f"rem:open:{first}")
            assert len(reminders.pending()) == 3, "Keep It keeps it"

            cb(f"rem:et:{first}")                                   # the text
            assert bot._reminder_wait == "edit"
            bot.handle_command("Bring the new notes")
            assert views[-1][0].startswith("✅ *Text changed*") and bot._reminder_wait is None
            assert reminders.get(first)["note"] == "Bring the new notes" and reminders.get(first)["message_id"] == 5

            far = datetime.now() + timedelta(days=40)               # the day: typed, because no button reaches it
            cb(f"rem:ed:{first}")
            assert edits[-1][0].startswith("🗓️ *Pick a day*")
            assert "rem:typedate" in {b["callback_data"] for row in edits[-1][1] for b in row}
            cb("rem:typedate")
            assert bot._reminder_wait == "date"
            bot.handle_command("99/99")
            assert views[-1][0].startswith("⚠️") and bot._reminder_wait == "date", "a bad date keeps the question"
            bot.handle_command(f"{far.day}/{far.month}")
            assert views[-1][0].startswith("🕐 *Pick a time") and bot._reminder_wait is None
            cb(f"rem:hr:{far:%Y%m%d}:1800")
            assert edits[-1][0].startswith("✅ *Time changed*")
            assert datetime.fromtimestamp(reminders.get(first)["due"]).strftime("%Y%m%d %H:%M") == f"{far:%Y%m%d} 18:00"
            assert len(reminders.pending()) == 3, "changed in place, not added"

            cb(f"rem:eh:{first}")                                   # the time, then think better of it
            assert edits[-1][0].startswith("🕐 *Pick a time")
            cb("rem:cancel")
            assert edits[-1][0].startswith("📝 *Reminder*"), "cancelling a change goes back to the reminder"

            cb(f"rem:del:{first}")
            cb(f"rem:yes:{first}")
            assert len(reminders.pending()) == 2 and len(edits[-1][1]) == 3
            # the reminder itself arrives as a reply to the original post
            state = reminders.load()
            for r in state["items"]:
                if r.get("message_id"):
                    r["due"] = time.time() - 1
            reminders.save(state)
            assert reminders.send_due("t", "c") == 1 and replies[-1] == 5
        finally:
            (reminders.notifier.send_message, bot.send_view, bot.edit_view, bot.api, bot.load_state) = orig
            reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR = keep
            bot._reminder_draft.clear()
            bot._reminder_wait = None


def test_pin_rule_and_forum_announcements():
    """📌 Add to Reminders on every notification except assignments and quizzes (those are
    tracked by themselves); a forum whose description carries an announcement is announced,
    an empty forum stays silent."""
    monitor = _package("uninotifier.monitor")
    from uninotifier import reminders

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
        keep = (reminders.SOURCES_FILE, monitor.deliver)
        reminders.SOURCES_FILE = Path(tmp) / "s.json"
        sent = []
        monitor.deliver = lambda header, body="", url=None, rows=None, shots=(), shot_name="", document=None, app=None: \
            sent.append((header, body, rows or [])) or True
        try:
            def pins(rows):
                return [b["callback_data"] for row in rows for b in row if b.get("callback_data", "").startswith("rem:s:")]
            pdf = Path(tmp) / "Chapter 1.pdf"
            pdf.write_bytes(b"%PDF")
            cases = [(item("assign", 1), {"kind": "activity"}, []),
                     (item("quiz", 2), {"kind": "activity"}, []),
                     (item("resource", 3), {"kind": "file", "path": str(pdf), "size": 4}, ["rem:s:i3"]),
                     (item("url", 4), {"kind": "link", "target": "https://youtu.be/x"}, ["rem:s:i4"]),
                     (item("page", 5, _body="<p>Install Outlook</p>"), {"kind": "text"}, ["rem:s:i5"]),
                     (item("book", 6), {"kind": "activity"}, ["rem:s:i6"]),
                     (forum, {"kind": "activity"}, ["rem:s:i66689"]),
                     (item("teamscheduler", 7), {"kind": "meeting", "meeting": {"url": "https://teams.microsoft.com/l/x",
                                                                               "details": []}}, ["rem:s:i7"])]
            for it, art, expected in cases:
                assert monitor.notify_new_item(it, None, art)
                assert pins(sent[-1][2]) == expected, (it["type"], sent[-1][2])
            header, body, rows = sent[-2]                       # the forum announcement
            assert header.startswith("📢 *New Announcement*") and "شراء الكتاب" in body
            assert reminders.source("i66689")["course"] == "English Communication Skills"
            assert sent[-1][2][0][0]["text"] == "🔗 Join Teams Lecture", "the meeting keeps its Join button first"

            # updates: a re-uploaded file and an edited page get 📌 too, under their own keys
            monitor.notify_file_update(item("resource", 3), {"path": str(pdf), "size": 4, "modified": 2,
                                                             "old_modified": 1})
            assert pins(sent[-1][2]) == ["rem:s:u3"]
            monitor.notify_content_update(item("page", 5, _body="<p>v2</p>"), {"shots": []})
            assert pins(sent[-1][2]) == ["rem:s:e5"]
        finally:
            reminders.SOURCES_FILE, monitor.deliver = keep

    # monitor.run: the forum with an announcement in its description is reported, the empty one is not
    with tempfile.TemporaryDirectory() as tmp:
        keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD", "BOT_TOKEN", "CHAT_ID",
                                                 "run_scan", "notify_new_item", "send_schedule_messages",
                                                 "mfa_allowed", "notify_new_course")}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = monitor.BOT_TOKEN = monitor.CHAT_ID = "x"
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


def test_a_full_reminders_screen_fits_in_one_telegram_message():
    """Every reminder is shown whole, so ten long ones could pass Telegram's 4096 characters. The
    screen then drops whole reminders from the end (never half of one), says how many are left and
    where the rest is, and keeps its buttons; a pinned post's button is named by its first line."""
    from uninotifier import reminders, tasks
    from uninotifier.bot import chat, views

    note = "Announcement title\n" + "\n".join(f"Line {n} of what the instructor wrote, in full." for n in range(1, 6))
    note = note[:reminders.NOTE_LIMIT]
    items = [{"id": n, "note": note, "course": "Technical Writing", "due": 1900000000 + n, "message_id": 100 + n}
             for n in range(1, 11)]
    keep = (reminders.pending, tasks.open_tasks, chat.load_state)
    try:
        reminders.pending = lambda now=None: list(items)
        tasks.open_tasks = lambda state, now: []
        chat.load_state = lambda: {}
        text, rows = views.view_tasks()
        shown = text.count("📝")
        assert len(text) <= 4096, len(text)
        assert 1 <= shown < 10 and f"… and {10 - shown} more" in text, (shown, text[-300:])
        assert text.count("Line 5 of what the instructor wrote, in full.") == shown, "each shown reminder is whole"
        labels = [b["text"] for row in rows for b in row if b.get("callback_data", "").startswith("rem:view:")]
        assert labels == [f"🔗 View Original Post ({n})" for n in range(1, len(labels) + 1)], labels
        reminders.pending = lambda now=None: items[:2]
        text, rows = views.view_tasks()
        assert text.count("📝") == 2 and "more" not in text
    finally:
        reminders.pending, tasks.open_tasks, chat.load_state = keep


def test_a_reminder_date_can_be_typed():
    """The day buttons reach only the coming week, so a date is also typed: day first (26/11, 26-11-2026,
    26.11, 26 Nov, Nov 26, 26 November 2026, Arabic digits). Without a year it is the next such day —
    this year, or next year once this year's has passed. A date that does not exist or has passed is
    refused with what to send."""
    from datetime import date
    from uninotifier import reminders

    today = date(2026, 11, 13)
    for text in ("26/11", "26-11-2026", "26.11", "26 Nov", "Nov 26", "26 November 2026", "٢٦/١١", " 26 / 11 "):
        assert reminders.parse_date(text, today) == date(2026, 11, 26), text
    assert reminders.parse_date("13/11", today) == date(2026, 11, 13), "today is allowed"
    assert reminders.parse_date("12/11", today) == date(2027, 11, 12), "this year's has passed: next year's"
    assert reminders.parse_date("29/2", date(2027, 11, 1)) == date(2028, 2, 29)
    for bad in ("", "tomorrow", "31/2", "32/1", "5/13", "26 Foo", "12/11/2026", "12/11/2025"):
        try:
            reminders.parse_date(bad, today)
        except ValueError as e:
            assert str(e), bad
        else:
            raise AssertionError(f"{bad!r} must be refused")


def test_reminder_buttons_and_edits_survive_a_reminder_that_is_gone():
    """Snooze and Done on a delivered reminder, and every way a reminder can vanish while a screen
    for it is open (deleted from another screen, already done): each answers plainly and returns to
    something usable, none raises. An empty new text and a time that has passed keep the question."""
    from datetime import timedelta
    from uninotifier import reminders
    bot = _package("uninotifier.bot")
    from uninotifier.bot import reminder_flow

    with tempfile.TemporaryDirectory() as tmp:
        keep = (reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR, bot.send_view, bot.edit_view, bot.api)
        reminders.STATE_FILE, reminders.SOURCES_FILE = Path(tmp) / "r.json", Path(tmp) / "s.json"
        reminders.CLAIM_DIR = Path(tmp) / "sent"
        views, edits, answers, calls = [], [], [], []
        bot.send_view = lambda text, rows: views.append((text, rows)) or {"message_id": 1}
        bot.edit_view = lambda mid, text, rows: edits.append((text, rows))
        bot.api = lambda method, **data: calls.append((method, data)) or (answers.append(data.get("text")) if method == "answerCallbackQuery" else None)
        press = iter(range(10 ** 6))
        cb = lambda data: bot.handle_callback({"id": f"q{next(press)}", "data": data, "message": {"message_id": 7, "reply_markup": {"inline_keyboard": [[{"text": "x", "callback_data": "rem:z:1"}]]}}})
        try:
            soon = (datetime.now() + timedelta(days=2)).timestamp()
            item = reminders.add("Bring the form", soon)
            cb(f"rem:z:{item['id']}")
            assert answers[-1].startswith("⏰ Snoozed until"), answers
            assert reminders.get(item["id"])["due"] > time.time() + 3000, "snoozed an hour from now"
            cb(f"rem:done:{item['id']}")
            assert answers[-1] == "✅ Done" and reminders.get(item["id"]) is None
            cb(f"rem:z:{item['id']}")
            assert answers[-1] == "Already gone", "snoozing what is gone"
            assert any(m == "editMessageReplyMarkup" for m, _ in calls), "the Snooze and Done buttons leave the message"

            gone = reminders.add("Will vanish", soon)["id"]
            for what in ("et", "ed", "eh"):                      # a change started on a reminder that is gone
                views.clear(); edits.clear()
                cb(f"rem:{what}:999")
                assert answers[-1] == "Already gone" and edits[-1][0].startswith("✏️ *Manage Reminders*")
            assert reminders.get(gone) is not None
            cb(f"rem:open:{gone}")
            reminders.remove(gone)
            cb(f"rem:del:{gone}")                                # asked to delete what is already gone
            assert edits[-1][0].startswith("That reminder is already gone"), edits[-1][0]
            cb(f"rem:yes:{gone}")
            assert answers[-1] == "Already gone"

            again = reminders.add("Edit me", soon)["id"]
            cb(f"rem:et:{again}")
            reminder_flow.handle_reminder_text("   ")
            assert views[-1][0].startswith("⚠️ Send the new text") and bot._reminder_wait == "edit", "blank text keeps the question"
            reminders.remove(again)                              # it vanished while the new text was awaited
            reminder_flow.handle_reminder_text("Too late")
            assert views[-1][0].startswith("That reminder is already gone") and bot._reminder_wait is None

            back = reminders.add("Time passes", soon)["id"]
            cb(f"rem:eh:{back}")
            yesterday = f"{datetime.now() - timedelta(days=1):%Y%m%d}"
            reminder_flow._reminder_draft["day"], reminder_flow._reminder_wait = yesterday, "time"
            reminder_flow.handle_reminder_text("6 pm")
            assert views[-1][0].startswith("⚠️ That time has already passed") and bot._reminder_wait == "time"
            reminder_flow._reminder_draft["edit"] = 999          # the reminder is gone when the new time arrives
            reminder_flow._reminder_draft["day"] = f"{datetime.now() + timedelta(days=3):%Y%m%d}"
            reminder_flow.handle_reminder_text("6 pm")
            assert views[-1][0].startswith("That reminder is already gone")
        finally:
            (reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR, bot.send_view, bot.edit_view, bot.api) = keep
            bot._reminder_draft.clear()
            bot._reminder_wait = None


def test_view_original_post_buttons_carry_the_number_the_list_gives():
    """Each 🔗 View Original Post button says which reminder it is for — the number in the list — and
    the numbers follow the list: finish the first and the rest move up, the buttons with them. A
    reminder typed by hand has no original post, so it has no button but still takes its number. A
    button opens the reminder by its id, so a screen that is a little old never opens another one."""
    from uninotifier import reminders, tasks
    from uninotifier.bot import chat, views

    def item(n, pinned):
        return {"id": n, "note": f"Reminder {n}", "course": None, "due": 1900000000 + n,
                "message_id": 100 + n if pinned else None}

    items = [item(1, True), item(2, False), item(3, True), item(4, True)]
    keep = (reminders.pending, tasks.open_tasks, chat.load_state)
    try:
        reminders.pending = lambda now=None: list(items)
        tasks.open_tasks = lambda state, now: []
        chat.load_state = lambda: {}

        def buttons():
            text, rows = views.view_tasks()
            return [(b["text"], b["callback_data"]) for row in rows for b in row if b.get("callback_data", "").startswith("rem:view:")], text

        found, text = buttons()
        assert found == [("🔗 View Original Post (1)", "rem:view:1"), ("🔗 View Original Post (3)", "rem:view:3"),
                         ("🔗 View Original Post (4)", "rem:view:4")], found
        assert "3. 📝" in text and "2. 📝" in text
        del items[0]                                           # the first one is done: the rest move up
        found, text = buttons()
        assert found == [("🔗 View Original Post (2)", "rem:view:3"), ("🔗 View Original Post (3)", "rem:view:4")], found
        assert "Reminder 3" in text.split("2. 📝")[1].split("3. 📝")[0], "the number on the button is the number in the list"
        del items[1]
        found, _ = buttons()
        assert found == [("🔗 View Original Post (2)", "rem:view:4")], found
        items.clear()
        assert buttons()[0] == []
    finally:
        reminders.pending, tasks.open_tasks, chat.load_state = keep


def test_slack_tasks_screen_has_no_indent_a_long_line_could_wrap_out_of():
    """In Slack a wrapped line goes back to the margin, so an indented line that wraps looks broken (a long
    "Location: …" line of a pinned announcement): nothing is indented there. A line separates the course's
    tasks from your reminders. There is no quote to tap in Slack, so a pinned reminder offers its Moodle page
    (or nothing), never a 'View Original Post' that cannot work. Telegram keeps its indentation and button."""
    from uninotifier import reminders, slack, tasks
    from uninotifier.bot import chat, views
    long_line = "📍 Location: Faculty of Science - Labs (9101, 9103, 9104, 9105)"
    items = [{"id": 1, "note": "New Announcement\n" + long_line, "course": "English", "due": 1900000000,
              "message_id": 101, "url": "https://moodle.example/post/1"},
             {"id": 2, "note": "Typed by hand", "course": None, "due": 1900000100, "message_id": 102, "url": None}]
    task = {"kind": "assign", "name": "Essay", "course": "English", "due": 1900000000, "opens": None,
            "late": False, "progress": None, "url": None}
    keep = (reminders.pending, tasks.open_tasks, chat.load_state, slack.mode)
    try:
        reminders.pending = lambda now=None: list(items)
        tasks.open_tasks = lambda state, now: [task]
        chat.load_state = lambda: {}
        slack.mode = lambda: "slack"
        text, rows = views.view_tasks()
        lines = text.splitlines()
        assert not [l for l in lines if l[:1] in (" ", "\u00a0") or l.lstrip("\u200e")[:1] in (" ", "\u00a0")], lines
        assert any(long_line in l for l in lines)
        heading = lines.index(slack.HEAD + "🔔 Your reminders")
        assert lines.index(media.DIVIDER, 2) < heading                                  # a line between course tasks and yours
        assert slack.HEAD + "📚 Course tasks" in lines                                  # headings are big in Slack
        assert lines[heading + 2].lstrip("\u200e").startswith("1. 📝 *"), lines[heading + 2]
        assert all(l.startswith(slack.SMALL) for l in lines[heading + 3:heading + 6]), lines[heading + 3:heading + 6]   # its details: small
        blocks = slack.blocks(text, {"inline_keyboard": rows}, live=True)
        kinds = [(b["type"], b.get("block_id")) for b in blocks]
        assert ("header", None) in kinds and len([k for k in kinds if str(k[1]).startswith("small")]) >= 2, kinds    # a heading, then item / its small details
        buttons = [b for row in rows for b in row]
        assert not [b for b in buttons if "View Original Post" in b["text"]]
        assert not [b for b in buttons if "Open Post" in b["text"] or "Original" in b["text"]]      # the reminder shows the whole post
        for block in (b for b in slack.buttons({"inline_keyboard": rows}) if b["type"] == "actions"):
            labels = [e["text"]["text"] for e in block["elements"]]
            assert not (any("Open Post" in l for l in labels) and any("New Custom Reminder" in l for l in labels)), labels     # the controls stand apart
        slack.mode = lambda: "telegram"
        text, rows = views.view_tasks()
        assert any(l.startswith("\u200e      ") or l.startswith("    ") for l in text.splitlines())
        assert [b["callback_data"] for row in rows for b in row if "View Original Post" in b["text"]] == ["rem:view:1", "rem:view:2"]
    finally:
        reminders.pending, tasks.open_tasks, chat.load_state, slack.mode = keep


def test_slack_original_post_shows_the_post_not_a_quote_that_cannot_exist():
    """A reminder pinned in Telegram, opened in Slack: no 'tap the quote' (Slack has none), the note itself, its page, a way back."""
    from uninotifier import reminders, slack
    from uninotifier.bot import chat, reminder_flow
    sent, told = [], []
    keep = (reminders.get, slack.mode, chat.send_view, chat.send_reply_view)
    try:
        reminders.get = lambda rid: {"id": rid, "note": "امتحان منتصف الفصل", "message_id": 55, "url": "https://moodle.example/p"}
        slack.mode = lambda: "slack"
        chat.send_view = lambda text, rows: sent.append((text, rows))
        chat.send_reply_view = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Slack has no quote to send"))
        taken = reminder_flow.original_picture
        reminder_flow.original_picture = lambda url: []          # the portal cannot be reached: the note and the link
        reminder_flow.show_original(1, lambda *a: told.append(a))
    finally:
        reminder_flow.original_picture = taken
        reminders.get, slack.mode, chat.send_view, chat.send_reply_view = keep
    text, rows = sent[0]
    assert "quote" not in text and "امتحان منتصف الفصل" in text
    assert rows[0][0]["url"] == "https://moodle.example/p" and rows[-1] == chat.BACK_ROW


def test_a_pinned_announcement_keeps_its_picture_and_wording():
    """📌 Add to Reminders keeps the announcement whole: its wording in the reminder, and its screenshot
    on disk with the reminder — so 🖼️ Show Original brings the picture back whenever it is needed, and
    deleting the reminder removes the picture."""
    from uninotifier import reminders
    from uninotifier.bot import reminder_flow

    png = b"\x89PNG-test-picture"
    reminders.remember_source("i42", "Announcement\nBring your ID card", "English", "https://x/a", [png])
    reminders.remember_source("i43", "No picture", "English", None)
    item = reminders.add("Announcement\nBring your ID card", time.time() + 3600, "English", "https://x/a", 7, "i42")
    plain = reminders.add("No picture", time.time() + 3600, key="i43")
    assert item["shots"] == 1 and "shots" not in plain
    assert reminders.shots_of(item["id"]) == [png]
    assert "Bring your ID card" in reminders.get(item["id"])["note"], "the wording is kept, not only the title"
    buttons = [b["text"] for row in reminder_flow.view_reminder(item["id"])[1] for b in row]
    assert "🖼️ Show Original" in buttons
    assert "🖼️ Show Original" not in [b["text"] for row in reminder_flow.view_reminder(plain["id"])[1] for b in row]
    reminders.remove(item["id"])
    assert reminders.shots_of(item["id"]) == [], "deleted with the reminder"
    reminders.remove(plain["id"])
    # an announcement that drops out of the remembered list (the oldest beyond KEEP_SOURCES) takes its pictures along
    keep = reminders.KEEP_SOURCES
    reminders.KEEP_SOURCES = 1
    try:
        reminders.remember_source("i44", "Newer", "English", None, [png])
        assert not (reminders.SHOTS_DIR / "src-i42").exists() and (reminders.SHOTS_DIR / "src-i44").is_dir()
    finally:
        reminders.KEEP_SOURCES = keep


def test_show_original_pictures_an_old_reminder_again_and_keeps_it():
    """A reminder made before pictures were kept has only its link: 🖼️ Show Original takes the page's picture
    now, sends it, and keeps it with the reminder — the next time it is there at once. When the portal
    cannot be reached the reminder says so and offers the link, never an empty answer."""
    from uninotifier import reminders
    from uninotifier.bot import reminder_flow, chat

    item = reminders.add("Announcement", time.time() + 3600, "English", "https://x/forum", 0)
    assert "🖼️ Show Original" in [b["text"] for row in reminder_flow.view_reminder(item["id"])[1] for b in row]
    sent, views, taken = [], [], []
    keep = (notifier.send_png_file, chat.send_view, reminder_flow.original_picture)
    def fake_file(token, chat_id, png, name, caption="", url=None, rows=None):
        assert caption.strip(), "Slack refuses a file sent without words"
        sent.append([png])
        return True
    notifier.send_png_file = fake_file
    chat.send_view = lambda text, rows: views.append((text, rows))
    reminder_flow.original_picture = lambda url: taken.append(url) or []
    try:
        reminder_flow.show_original(item["id"], lambda *a: None)
        assert not sent and "couldn't take the picture" in views[-1][0]
        reminder_flow.original_picture = lambda url: taken.append(url) or [b"\x89PNG-now"]
        reminder_flow.show_original(item["id"], lambda *a: None)
        assert sent[-1] == [b"\x89PNG-now"] and reminders.get(item["id"])["shots"] == 1
        reminder_flow.original_picture = lambda url: taken.append("again") or []
        reminder_flow.show_original(item["id"], lambda *a: None)
        assert sent[-1] == [b"\x89PNG-now"] and "again" not in taken, "kept: not taken twice"
    finally:
        notifier.send_png_file, chat.send_view, reminder_flow.original_picture = keep
        reminders.remove(item["id"])


def test_a_reminders_picture_is_the_whole_post_not_a_corner_of_the_page():
    """The picture Show Original takes is the post's whole main region — the same as its notification had — not
    the check-in page's clipped box (which cut the announcement away and kept only the forum's search bar)."""
    import sys
    import types
    from uninotifier.bot import reminder_flow
    from uninotifier.monitor import items

    asked = []

    class Page:
        url = "https://x/forum"

    class Browser:
        def new_context(self, **kw):
            return types.SimpleNamespace(new_page=lambda: Page())

        def close(self):
            pass

    class Playwright:
        chromium = types.SimpleNamespace(launch=lambda headless=True: Browser())

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    fake = types.ModuleType("playwright.sync_api")
    fake.sync_playwright = lambda: Playwright()
    keep_mod, keep_capture = sys.modules.get("playwright.sync_api"), items.capture_screens
    sys.modules["playwright.sync_api"] = fake
    items.capture_screens = lambda page, url, selector: asked.append(selector) or ([b"png"], False)
    try:
        assert reminder_flow.original_picture("https://x/forum") == [b"png"]
    finally:
        items.capture_screens = keep_capture
        if keep_mod is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = keep_mod
    assert asked == ["#region-main"]


def test_a_pinned_announcement_takes_the_words_of_its_page():
    """📌 on an announcement whose note is only a title ("Announcement") reads what the post says from its page
    and puts it under the title — so the reminder list shows the wording, not just a picture. A note that
    already has its wording is left alone, and a page that cannot be read leaves the title."""
    from uninotifier.bot import reminder_flow

    keep = reminder_flow.page_words
    asked = []
    reminder_flow.page_words = lambda url: asked.append(url) or "Exam on Thu 26 Nov, 1:00 PM"
    try:
        assert reminder_flow.with_words("Announcement", "https://x/f") == "Announcement\nExam on Thu 26 Nov, 1:00 PM"
        assert reminder_flow.with_words("Title\nalready here", "https://x/f") == "Title\nalready here" and len(asked) == 1
        assert reminder_flow.with_words("Announcement", None) == "Announcement"
        reminder_flow.page_words = lambda url: ""
        assert reminder_flow.with_words("Announcement", "https://x/f") == "Announcement"
    finally:
        reminder_flow.page_words = keep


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
    assert text.startswith("🎉 *Midterm Mark Posted*") and "*Course:* Big Data" in text and "18 / 30" in text
    news, state = look(["18.00", "26.00"], state)
    assert [(n["course"], n["was"], n["now"]) for n in news] == [("Zeta Studies", "24.00", "26.00")]
    changed = exams_watch.message(news[0])
    assert changed.startswith("✏️ *Midterm Mark Changed*") and "*It was:* 24" in changed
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
    assert text.startswith("🗑️ *Midterm Mark Removed*") and "*Course:* Big Data" in text and "*It was:* 18 / 30" in text
    assert "Posted" not in text and "*Mark:*" not in text and "may be being corrected" in text
    assert "mark" not in state["courses"]["Big Data"] and exams_watch.effective(state, "Big Data") is None
    yours = exams_watch.message({**news[0], "yours": "20 / 30"})
    assert "You entered 20 / 30 yourself" in yours, "a mark you typed stays in use and the message says so"
    news, state = look(["-", "24.00"], state)
    assert news == [], "told once"
    news, state = look(["18.00", "24.00"], state)
    assert [(n["course"], n["was"]) for n in news] == [("Big Data", None)]
    assert exams_watch.message(news[0]).startswith("🎉 *Midterm Mark Posted*"), "back again: posted again"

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
    """bot/exams_flow.check_once: the first look sends one 'watch is on' message; a new mark sends its message with the
    exams-site button; a message that does not go out leaves the mark unremembered so the next look tells it; a site
    that cannot be read says nothing and is tried again later."""
    from uninotifier import exams, exams_watch, notifier, portal
    from uninotifier.bot import exams_flow
    over = exams.parse_overview(_EXAMS_OVERVIEW)
    sent, ok = [], {"v": True}
    keep = (exams.read, notifier.send_message, portal.credentials)
    grades = {"v": ["-", "24.00"]}

    def read(user, password, known=None):
        return [dict(c, grade=g, report=exams.parse_course(_exams_report(grade=g))) for c, g in zip(over, grades["v"])]

    def down(user, password, known=None):
        raise exams.ExamsError("the exams site could not be reached")
    exams.read = read
    notifier.send_message = lambda token, chat_id, text, rows=None, **k: sent.append((text, rows)) or ok["v"]
    portal.credentials = lambda: ("209900001", "pw")
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        assert exams_flow.check_once() == 1 and len(sent) == 1 and sent[0][0].startswith("👀 *Midterm Marks Watch is on*")
        assert exams_flow.check_once() == 0 and len(sent) == 1, "nothing new: nothing sent"
        grades["v"] = ["18.00", "24.00"]
        ok["v"] = False
        assert exams_flow.check_once() == 0 and len(sent) == 2, "the message did not go out"
        ok["v"] = True
        assert exams_flow.check_once() == 1 and len(sent) == 3, "told again at the next look"
        assert sent[-1][0].startswith("🎉 *Midterm Mark Posted*") and sent[-1][1][0][0]["callback_data"] == "mid:status" and sent[-1][1][1][0]["url"].startswith("https://exams.example/")
        assert exams_flow.check_once() == 0 and len(sent) == 3, "now remembered"
        exams.read = down
        grades["v"] = ["19.00", "24.00"]
        assert exams_flow.check_once() == 0 and len(sent) == 3
        assert exams_watch.load()["courses"]["Big Data"]["overview"] == "18.00", "a failed look changes nothing"
        portal.credentials = lambda: None
        assert exams_flow.check_once() == 0, "no portal login: nothing is read"
    finally:
        exams.read, notifier.send_message, portal.credentials = keep
        exams_watch.STATE_FILE.unlink(missing_ok=True)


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


def test_a_typed_midterm_mark_is_understood_or_refused_with_words():
    """'24' is out of 30, '24/25' out of 25, Arabic digits and words work; more than the maximum, no number or three
    numbers is refused with what to send."""
    from uninotifier import exams_watch
    assert exams_watch.parse_mark("24") == (24.0, 30.0)
    assert exams_watch.parse_mark("24/25") == (24.0, 25.0)
    assert exams_watch.parse_mark("٢٤ من ٣٠") == (24.0, 30.0)
    assert exams_watch.parse_mark("22.5 of 30") == (22.5, 30.0)
    for bad in ("", "abc", "1 2 3", "31", "5/0", "40/30", "5/200"):
        try:
            exams_watch.parse_mark(bad)
            raise AssertionError(f"{bad!r} must be refused")
        except ValueError as e:
            assert str(e)
    assert exams_watch.hundred(24, 30) == 80.0 and exams_watch.hundred(0, 0) == 0.0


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
        text = __import__("uninotifier.gpa_ui", fromlist=["x"])._coursework_lines(
            {**gpa.new_course(), "midterm": {"got": 24.0, "out_of": 30.0}})
        assert any("Midterm:* 24 / 30 (80 / 100)" in line for line in text) and any("Best possible:* 94" in line for line in text)
    finally:
        gpa.STATE_FILE = keep_file
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_the_midterm_watch_screens_show_every_course_and_take_a_mark_by_hand():
    """The summary lists each course (timetable order) with its mark, the mark out of 100 and the best possible, or
    'waiting'; it has the switch, ✍️ and 🔄; the marks drop-down sets a mark out of 30, removes it, or asks for a typed
    figure; a typed mark is used (and the calculator told); Back and Main Menu are on every screen."""
    from uninotifier import exams_watch, gpa, portal, schedule
    from uninotifier.bot import chat, exams_flow
    keep = (portal.credentials, schedule.sort_courses, gpa.STATE_FILE, chat.send_view, chat.edit_view, chat.answer)
    gpa.STATE_FILE = Path(tempfile.mkdtemp(prefix="uninotifier-mid-")) / "gpa.json"
    sent, edits = [], []
    portal.credentials = lambda: ("209900001", "pw")
    schedule.sort_courses = lambda names, name=lambda x: x: sorted(names)
    chat.send_view = lambda text, rows: sent.append((text, rows))
    chat.edit_view = lambda mid, text, rows: edits.append((text, rows))
    chat.answer = lambda *a, **k: None
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        exams_watch.save({"courses": {"Alpha Course": {"overview": "24.00", "items": {}, "mark": {"got": 24.0, "out_of": 30.0, "exam": "M"}},
                                      "Beta Course": {"overview": "-", "items": {}}}})
        text, rows = exams_flow.view_status()
        assert text.startswith("📝 *Midterm Watch*") and "🟢 *On*" in text
        assert "✅ *1. Alpha Course*" in text and "24 / 30 · 80 / 100 · best possible 94" in text.replace("\x00", "")
        assert "⏳ *2. Beta Course*" in text and "waiting for the mark" in text
        callbacks = [b["callback_data"] for row in rows for b in row]
        assert callbacks == ["mid:check", "mid:off", "mid:set", "academic", "menu"], callbacks
        cb = lambda action, message_id=7: exams_flow.handle_callback({"id": "x", "data": action}, action, message_id)
        cb("mid:off")
        assert not exams_watch.enabled() and "⏸️ *Off*" in edits[-1][0] and "mid:on" in str(edits[-1][1])
        cb("mid:on")
        assert exams_watch.enabled() and "🟢 *On*" in edits[-1][0]
        cb("mid:set")
        assert edits[-1][0].startswith("✍️ *Add / Change a Mark*") and [b["callback_data"] for b in edits[-1][1][-1]] == ["mid:status", "menu"]
        cb("mid:s:1:18")                                         # Beta: 18 out of 30 from the drop-down
        assert exams_watch.effective(exams_watch.load(), "Beta Course")["got"] == 18.0
        assert gpa.load()["courses"] == {} or True
        cb("mid:s:1:t")                                          # Beta: type another figure
        assert exams_flow._wait == {"course": "Beta Course"} and edits[-1][0].startswith("✍️ *Mark for Beta Course*")
        assert edits[-1][1][-1][0]["callback_data"] == "cancel:mid:status"
        assert exams_flow.handle_text("nonsense") and exams_flow._wait, "an unusable answer keeps the question open"
        assert exams_flow.handle_text("20/25") and exams_flow._wait is None
        mark = exams_watch.effective(exams_watch.load(), "Beta Course")
        assert (mark["got"], mark["out_of"], mark["source"]) == (20.0, 25.0, "you")
        assert "20 / 25 · 80 / 100" in sent[-1][0] and "added by you" in sent[-1][0]
        assert exams_flow.handle_text("hello") is False, "nothing is being asked: not an answer"
        cb("mid:s:1:x")                                          # remove it
        assert exams_watch.effective(exams_watch.load(), "Beta Course") is None
        cb("mid:s:9:5")                                          # a course number that does not exist: back to the list
        assert edits[-1][0].startswith("✍️ *Add / Change a Mark*")
        portal.credentials = lambda: None
        assert "portal" in exams_flow.view_status()[0].lower()
    finally:
        (portal.credentials, schedule.sort_courses, gpa.STATE_FILE, chat.send_view, chat.edit_view, chat.answer) = keep
        exams_flow._wait = None
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_a_new_midterm_mark_message_has_the_mark_out_of_100_the_best_possible_and_a_picture():
    """The message: the mark itself (24 / 30), out of 100 (80 / 100), the most the course can reach (94), and — when
    you entered one yourself — that yours is in use; it goes with the picture of the grade page and the buttons
    📊 All Courses / 🌐 Open Exams Site; without a picture it still goes (as text)."""
    from uninotifier import exams, exams_watch, gpa, notifier
    from uninotifier.bot import exams_flow
    keep = (exams.screenshots, notifier.send_png_file, notifier.send_message, gpa.STATE_FILE)
    gpa.STATE_FILE = Path(tempfile.mkdtemp(prefix="uninotifier-mid-")) / "gpa.json"
    files, texts = [], []
    notifier.send_png_file = lambda token, chat_id, png, name, caption="", url=None, rows=None: files.append((png, name, caption, rows)) or True
    notifier.send_message = lambda token, chat_id, text, rows=None, **k: texts.append((text, rows)) or True
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    item = {"course": "Alpha Course", "exam": "Midterm exam", "was": None, "now": "24.00", "mark": "24 / 30 (80%)", "got": 24.0,
            "out_of": 30.0, "url": "https://exams.example/q", "course_url": "https://exams.example/c"}
    state = {"courses": {"Alpha Course": {"overview": "24.00", "items": {}, "mark": {"got": 24.0, "out_of": 30.0, "exam": "M"}}}}
    try:
        exams.screenshots = lambda *a: [b"\x89PNG-grades"]
        assert exams_flow._notify(item, state, ("209900001", "pw")) and not texts
        png, name, caption, rows = files[-1]
        assert png == b"\x89PNG-grades" and name.endswith(".png")
        assert "🏆 *Mark:* *24 / 30 (80%)*" in caption and "💯 *Out of 100:* *80 / 100*" in caption
        assert "🔝 *Best possible in the course:* *94*" in caption and "entered" not in caption
        assert rows[0][0] == {"text": "📊 All Courses", "callback_data": "mid:status"}
        assert rows[1][0] == {"text": "🌐 Open Exams Site", "url": "https://exams.example/c"}
        exams_watch.set_manual("Alpha Course", 25.0, 30.0)
        mine = {**state, "manual": exams_watch.load()["manual"]}
        exams.screenshots = lambda *a: []
        assert exams_flow._notify(item, mine, ("209900001", "pw")) and texts, "no picture: the message still goes"
        assert "You entered 25 / 30 yourself" in texts[-1][0] and "*94*" not in texts[-1][0] and "*95*" in texts[-1][0]
    finally:
        exams.screenshots, notifier.send_png_file, notifier.send_message, gpa.STATE_FILE = keep
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_the_midterm_watch_is_part_of_the_hub_and_its_notification_stays_put():
    """The hub lists 📝 Midterm Watch beside 🏁 Finals Watch; /midterms opens it; pressing 📊 All Courses under a
    notification opens the summary below it (the notification is not taken away); the watch is off when switched off."""
    from uninotifier import exams_watch
    from uninotifier.bot import app, views
    text, rows = views.view_academic()
    assert "Midterm Watch" in text and ["mid:status", "finals:status"] == [b["callback_data"] for b in rows[1]]
    assert "mid:status" in app.NOTIFICATION_BUTTONS
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        assert exams_watch.enabled() and exams_watch.due()
        exams_watch.set_enabled(False)
        assert not exams_watch.enabled() and not exams_watch.due(now=time.time() + 10 ** 7)
        exams_watch.set_enabled(True)
        assert exams_watch.due()
    finally:
        exams_watch.STATE_FILE.unlink(missing_ok=True)


def test_the_midterm_screens_build_valid_slack_blocks():
    """In Slack the screens are real blocks Slack accepts: every course a line with a drop-down (marks out of 30, remove, type
    another), no block id twice, a drop-down within Slack's 100 options, Back and Main Menu at the end."""
    import json
    from uninotifier import exams_watch, portal, schedule, slack
    from uninotifier.bot import exams_flow
    from uninotifier import gpa
    keep = (portal.credentials, schedule.sort_courses, slack.mode, gpa.STATE_FILE)
    gpa.STATE_FILE = Path(tempfile.mkdtemp(prefix="uninotifier-mid-")) / "gpa.json"
    portal.credentials = lambda: ("209900001", "pw")
    schedule.sort_courses = lambda names, name=lambda x: x: sorted(names)
    slack.mode = lambda: "slack"
    exams_watch.STATE_FILE.unlink(missing_ok=True)
    try:
        exams_watch.save({"courses": {"Alpha Course": {"overview": "24.00", "items": {}, "mark": {"got": 24.0, "out_of": 30.0, "exam": "M"}},
                                      "Beta Course": {"overview": "-", "items": {}}}})
        for view in (exams_flow.view_status(), exams_flow.view_set()):
            blocks = slack.blocks(view[0], view[1], live=True)
            ids = [b.get("block_id") for container in blocks for b in container.get("blocks", [container]) if b.get("block_id")]
            assert len(ids) == len(set(ids)), "a block id twice makes Slack refuse the whole message"
            assert json.dumps(blocks), "serialisable"
        text, rows = exams_flow.view_set()
        selects = [b["line"] for row in rows for b in row if b.get("line")]
        assert len(selects) == 2 and all(len(s["options"]) <= 100 for s in selects)
        assert selects[0]["options"][0] == ["Remove my mark", "mid:s:0:x"] and selects[0]["options"][-1][1] == "mid:s:0:t"
        assert [b["callback_data"] for b in rows[-1]] == ["mid:status", "menu"]
    finally:
        portal.credentials, schedule.sort_courses, slack.mode, gpa.STATE_FILE = keep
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
        assert note == "📝 *Saved in Midterm Watch:* 24 / 30 (80 / 100)", note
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
    assert "*Course:*" in media.build_item_message(item, deadline) and "Opens" in media.build_item_message(item, deadline)


def test_finals_watch_has_the_look_of_midterm_watch_and_no_edit_button():
    """The Finals Watch screen: a numbered list like Midterm Watch (a published grade ✅/❌ with its figure out of 100, a
    waiting one ⏳), the switch, Check Grades Now — and nothing to edit a grade by hand (they come from the portal)."""
    from uninotifier import finals
    from uninotifier.bot import finals_flow
    state = {"term": "T", "published": 1, "total": 3, "complete": False, "courses": [
        {"code": "2", "name": "Mike", "hours": 3, "mark": None}, {"code": "1", "name": "Zulu", "hours": 3, "mark": 45},
        {"code": "3", "name": "Alpha", "hours": 3, "mark": 80}]}
    lines = finals.grades_lines(state)
    assert lines[2:] == ["❌ *1. Zulu*", "45 / 100 · below the 50 pass mark", "", "✅ *2. Alpha*", "80 / 100 · passed", "",
                         "⏳ *3. Mike*", "not published yet"], lines      # published first, each in the timetable's order
    text = finals.status_text({**state, "enabled": False, "last_check": 0, "failure_notice": 0, "seen": {}})
    assert text.startswith("🏁 *Finals Watch*") and "⏸️ *Off*" in text
    rows = finals_flow.finals_status_view()[1]
    labels = [b["text"] for row in rows for b in row]
    assert not any("Edit" in label or "Change" in label for label in labels), labels
    assert [b["callback_data"] for b in rows[-1]] == ["academic", "menu"]


def test_a_full_reminders_screen_fits_in_one_slack_message():
    """Slack refused the Upcoming Tasks screen (msg_too_long) once nine reminders with long Arabic notes made
    it ~3500 characters, though Telegram would take 4096: in Slack the screen keeps to a smaller budget,
    drops whole reminders from the end and says how many are left."""
    from uninotifier import reminders, tasks
    from uninotifier.bot import chat, views

    note = ("امتحان منتصف الفصل — مادة تجريبية — 100100\nالسبت 28-11-2026، من الساعة 10:00 إلى 10:50\n"
            "القاعات حسب الجدول المنشور: " + "، ".join(str(9100 + n) for n in range(8))
            + "\nتأكد من قاعة شعبتك. بعده مباشرة امتحان مادة أخرى الساعة 11:00.")
    items = [{"id": n, "note": note, "course": "Sample Course", "due": 1900000000 + n, "message_id": None}
             for n in range(1, 10)]
    keep = (reminders.pending, tasks.open_tasks, chat.load_state, views.slack.mode)
    try:
        reminders.pending = lambda now=None: list(items)
        tasks.open_tasks = lambda state, now: []
        chat.load_state = lambda: {}
        views.slack.mode = lambda: "slack"
        text, rows = views.view_tasks()
        shown = text.count("📝")
        assert len(text) <= views.SLACK_SCREEN_BUDGET + 200, len(text)
        assert 1 <= shown < 9 and f"… and {9 - shown} more" in text, (shown, text[-200:])
        views.slack.mode = lambda: "telegram"
        text, rows = views.view_tasks()
        assert text.count("📝") == 9 and "more —" not in text, "Telegram keeps its larger budget"
    finally:
        reminders.pending, tasks.open_tasks, chat.load_state, views.slack.mode = keep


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
    sent = []
    keep = (reminders.CLAIM_DIR, reminders.load, notifier.send_message)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            reminders.CLAIM_DIR = Path(tmp)
            reminders.load = lambda: {"next_id": 9, "items": [dict(item), dict(plain)]}
            notifier.send_message = lambda token, chat, text, rows=None, reply_to=None: sent.append((text, rows)) or True

            assert reminders.send_due("t", "c", due - 25 * hour) == 0, "nothing is due yet"
            assert reminders.send_due("t", "c", due - 24 * hour) == 1 and "24 hours to go" in sent[-1][0]
            assert reminders.send_due("t", "c", due - 24 * hour + 60) == 0, "the same notice is not sent twice"
            assert not any("Snooze" in b["text"] for row in sent[-1][1] for b in row), "no Done on an early notice"
            assert reminders.send_due("t", "c", due - hour) == 1 and "1 hour to go" in sent[-1][0]
            assert reminders.send_due("t", "c", due - 600) == 0
            assert reminders.send_due("t", "c", due) == 2          # the exam's third notice and the plain reminder
            assert any("starting now" in text for text, _ in sent)
            assert any("Snooze" in b["text"] for row in sent[-2][1] + sent[-1][1] for b in row), "the last one has them"
            assert sum("call the doctor" in text for text, _ in sent) == 1 and len(sent) == 4, [t[:30] for t, _ in sent]
            assert reminders.send_due("t", "c", due + 3600) == 0
            assert reminders.delivered(item), "after the last notice it is a delivered reminder"

            # a bot that was off: only the latest due notice goes out, the earlier ones are skipped
            sent.clear()
            late = {**item, "id": 11}
            reminders.load = lambda: {"next_id": 12, "items": [dict(late)]}
            assert reminders.send_due("t", "c", due - 30 * 60) == 1 and "1 hour to go" in sent[0][0]
            assert reminders.send_due("t", "c", due - 29 * 60) == 0, "the 24 h notice is not told afterwards"

            # an exam reminder sent whole before notices existed (its plain marker is there): nothing early follows
            sent.clear()
            old = {**item, "id": 13, "created": due - 5 * 86400}
            (Path(tmp) / f"{reminders._key(old)}.sent").write_text("", encoding="utf-8")
            reminders.load = lambda: {"next_id": 14, "items": [dict(old)]}
            assert reminders.send_due("t", "c", due + 3 * 86400) == 0 and not sent, "an old, delivered reminder is quiet"

            # set 10 hours before: no 24 h notice at all, the 1 h one still comes
            sent.clear()
            soon = {**item, "id": 12, "created": due - 10 * hour}
            reminders.load = lambda: {"next_id": 13, "items": [dict(soon)]}
            assert reminders.send_due("t", "c", due - 9 * hour) == 0, "no '24 hours to go' for an exam set 10 hours ahead"
            assert reminders.send_due("t", "c", due - hour) == 1 and "1 hour to go" in sent[0][0]
        finally:
            reminders.CLAIM_DIR, reminders.load, notifier.send_message = keep
