"""The bot: how messages are worded, Check now, Mark as done, and what every part of the bot tells the app."""

from support import _fresh_failsafe, _package

import importlib
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from uninotifier import failsafe
from uninotifier import feed
from uninotifier import media
from uninotifier import notifier


def test_media():
    assert media.classify({"type": "resource"}) == "file"
    assert media.classify({"type": "url"}) == "link"
    assert media.classify({"type": "assign"}) == "activity"
    assert media.classify({"type": "h5pactivity"}) == "unknown"
    assert media.is_video_url("https://www.youtube.com/watch?v=abc")
    assert not media.is_video_url("https://example.com/page")
    item = {"name": "Lecture_1", "course": "Big Data", "url": "https://x/mod/url/view.php?id=1", "type": "url"}
    assert "New Video" in media.build_link_message(item, "https://youtu.be/abc")
    assert "Unclassified Item" in media.build_unclassified_message(item)
    for message in (media.build_link_message(item, "https://youtu.be/abc"),
                    media.build_item_message({**item, "type": "assign"}, None)):
        assert "*Type:*" not in message and "*Title:*" not in message, "the heading says the kind: no field names"
        assert "*Lecture\\_1*\nBig Data" in message, message
    assert "Book" in media.build_item_message({**item, "type": "book"}, None), "a generic heading keeps the kind"
    assert "File Updated" in media.build_update_message({**item, "type": "resource"}, 1.0, 2.0)
    upd = media.build_update_message({**item, "type": "resource"}, 1_700_000_000, 1_700_000_000 + 3 * 86400 + 4 * 3600,
                                     old_name="Chapter 1.pdf", new_name="Chapter 1 (updated 2026-10-12).pdf",
                                     where="`Big Data/01_Lectures` (Lectures & Slides)")
    assert "*Previous file:* `Chapter 1.pdf`" in upd and "*New file:* `Chapter 1 (updated 2026-10-12).pdf`" in upd
    assert "*Saved to:* `Big Data/01_Lectures`" in upd
    assert "*Changed:* 3 days 4 hours after the previous version" in upd, upd
    assert "(no longer in the folder)" in upd and len(upd.splitlines()) <= 9, "a few facts, no explaining: " + upd
    assert (media.elapsed(30), media.elapsed(60), media.elapsed(7500), media.elapsed(86400)) == (
        "under a minute", "1 minute", "2 hours 5 minutes", "1 day")
    rem = media.build_reminder_message({"type": "quiz", "course": "c", "name": "q", "timestamp": 2e9}, "1h")
    assert "Quiz / Exam" in rem and "Detected" not in rem and "Status" not in rem, "no time of detection, no status: it comes the moment it is seen"
    msg = media.build_item_message(item, None, grade={"summary": "36/40", "details": []})
    assert "Marks Detected" in msg and "36/40" in msg


def test_ui():
    base = {"name": "HW 1", "course": "20261-Big Data-AllSec-3-", "url": "https://x/mod/assign/view.php?id=1"}
    heads = {"assign": "New Assignment", "resource": "New File", "folder": "New File",
             "quiz": "New Quiz / Exam", "forum": "New Announcement", "page": "New Page",
             "label": "New Course Info", "section": "New Section Description"}
    for kind, head in heads.items():
        msg = media.build_item_message({**base, "type": kind}, None)
        assert head in msg and "New Content" not in msg, msg
        assert "تم رصد عنصر جديد" not in msg, msg          # the duplicated footer is gone
        assert "Big Data" in msg and "20261" not in msg and "AllSec" not in msg, msg
    assert "New Video" in media.build_link_message(base, "https://youtu.be/abc")
    assert "Arabic Communication Skills" in media.course_line("20261-الاتصال والتواصل باللغة العربية-ش31-3-ك")
    assert media.clean_course_name("20261-Linear Algebra (1)-AllSec-3-F") == "Linear Algebra (1)"

    due = {"timestamp": 2e9}
    for message in (media.build_item_message({**base, "type": "assign"}, due),
                    media.build_item_message({**base, "type": "assign"}, {**due, "submitted": True}),
                    media.build_item_message({**base, "type": "assign"}, None, status=media.STATUS_SUBMITTED)):
        assert "Status" not in message and "Detected" not in message and "Big Data" in message


def test_messages_stay_short():
    """What an instructor wrote is in the picture, not typed out again; an edit says what changed;
    a marks list in which your mark was not found says so."""
    import tempfile
    from uninotifier import grades
    from uninotifier.monitor import notify
    item = {"name": "Week 3", "type": "label", "course": "20261-Big Data-AllSec-3-", "url": "https://x/1",
            "_body": "<p>Read chapter 3 before the lecture.</p>"}
    assert notify.body_text(item) == "Read chapter 3 before the lecture."
    assert notify.body_text(item, shown=True) == "", "a picture or the file shows it: not typed out again"

    old = "Quiz on Sunday\nChapters 1 and 2\nBring a calculator"
    new = "Quiz on Tuesday\nChapters 1 and 2\nBring a calculator\nRoom 12"
    assert media.change_lines(old, new) == "*Was:*\n− Quiz on Sunday\n*Now:*\n+ Quiz on Tuesday\n+ Room 12"
    assert media.change_lines(old, old).startswith("The wording is the same")
    assert media.change_lines(None, new) == "", "nothing was kept to compare with: the picture speaks"
    many = media.change_lines("", "\n".join(f"line {n}" for n in range(20)))
    assert many.count("+ ") == media.CHANGE_LINES and "… and 12 more" in many
    assert "Current version below" not in media.build_content_update_message(item)

    with tempfile.TemporaryDirectory() as tmp:
        listed = Path(tmp) / "Midterm marks.txt"
        listed.write_text("900111 17\n900222 12\n", encoding="utf-8")
        assert grades.unread_note(listed, "Midterm marks", None).startswith("*This looks like a marks list*")
        assert grades.unread_note(listed, "Midterm marks", {"summary": "17"}) == "", "the mark was found"
        slides = Path(tmp) / "Chapter 2.txt"
        slides.write_text("slides", encoding="utf-8")
        assert grades.unread_note(slides, "Chapter 2", None) == "", "not about marks: nothing to say"
        assert "your number is not in it" in grades.unread_note(listed, "كشف العلامات", None)


def test_mark_as_done_never_writes_back_an_older_state():
    """Mark as done in the app changes one field of saved_items.json while a check may be saving
    it. Without coordination the bot could write back the copy it read before the monitor's save —
    and the next check would announce again what it had just announced. Both take the file's
    write lock: the monitor's save waits for the bot's few milliseconds, and lands after it."""
    import threading

    from uninotifier import fileio

    bot = _package("uninotifier.bot")
    mstate = importlib.import_module("uninotifier.monitor.state")
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "saved_items.json"
        keep = (bot.DATA_FILE, bot._load_state, mstate.DATA_FILE, mstate.LOCK_FILE)
        bot.DATA_FILE = mstate.DATA_FILE = data
        mstate.LOCK_FILE = Path(tmp) / "monitor.lock"
        real_load = keep[1]
        fileio.write_json_atomic(data, {"courses": {"1": {}}, "content": {"1-5": {"cmid": "5", "done": False}}})
        newer = {"courses": {"1": {}}, "content": {"1-5": {"cmid": "5", "done": False},
                                                   "1-6": {"cmid": "6", "done": False, "name": "just announced"}}}
        failures = []

        def monitor_saves():
            try:
                mstate.save_data(newer)
            except BaseException as e:            # said in the assertion below, never lost with the thread
                failures.append(repr(e))
        saver = threading.Thread(target=monitor_saves)
        blocked = []

        def load_then_let_the_monitor_try():
            state = real_load()
            saver.start()                     # the monitor saves while the bot holds what it read
            saver.join(0.3)
            blocked.append(saver.is_alive())
            return state
        bot._load_state = load_then_let_the_monitor_try
        try:
            bot.set_item_done("5", True)
            # long enough for fileio's own retries of a replace Windows refuses for a moment (a virus scanner reading
            # the new file under load): a slow save is not a lost one
            saver.join(fileio.LOCK_WAIT_SECONDS + 15)
            assert not saver.is_alive() and not failures, failures or "the monitor's save never finished"
            assert blocked == [True], "the monitor's save waited for the bot's read-modify-write"
            final = json.loads(data.read_text(encoding="utf-8"))
            assert "1-6" in final["content"], "the monitor's newer save is not overwritten by an older copy"
            assert not data.with_name("saved_items.json.lock").exists(), "the lock is released"

            # a lock left by a process that died holding it is taken over; a live one makes a writer wait, then give up
            lock = data.with_name("saved_items.json.lock")
            lock.touch()
            old = time.time() - fileio.LOCK_STALE_SECONDS - 5
            os.utime(lock, (old, old))
            with fileio.write_lock(data):
                pass
            lock.touch()
            try:
                with fileio.write_lock(data, wait=0.1):
                    raise AssertionError("a held lock must not be entered")
            except TimeoutError:
                pass
            lock.unlink()

            # Windows refuses to replace a file another process has open for a moment: the save waits
            real_replace, refusals, waits = os.replace, [2], []

            def busy_replace(src, dst):
                if refusals[0]:
                    refusals[0] -= 1
                    raise PermissionError(13, "Access is denied")
                real_replace(src, dst)
            os.replace, keep_sleep, fileio.time.sleep = busy_replace, fileio.time.sleep, waits.append
            try:
                fileio.write_json_atomic(data, {"saved": "after a busy moment"})
                assert json.loads(data.read_text(encoding="utf-8")) == {"saved": "after a busy moment"}
                assert waits == [fileio.REPLACE_WAIT, 2 * fileio.REPLACE_WAIT], waits
                refusals[0] = fileio.REPLACE_TRIES
                try:
                    fileio.write_json_atomic(data, {"saved": "never"})
                    raise AssertionError("a file that stays locked is an error, not a silent loss")
                except PermissionError:
                    pass
                assert json.loads(data.read_text(encoding="utf-8")) == {"saved": "after a busy moment"}
            finally:
                os.replace, fileio.time.sleep = real_replace, keep_sleep
        finally:
            bot.DATA_FILE, bot._load_state, mstate.DATA_FILE, mstate.LOCK_FILE = keep


def test_a_manual_check_looks_at_everything_the_bot_watches():
    """Check now reads Cambridge One, the Midterm marks, the timetable, the final grades, the balance and
    registration — each once, behind the portal lock where it needs the portal — and a part that
    crashes is reported without stopping the parts after it."""
    from uninotifier import cambridge, exams_watch, finals, portal
    from uninotifier.bot import balance_flow, checks, exams_flow, finals_flow, portal_flow, registration_watch_flow

    keep = (cambridge.configured, cambridge.tick, portal.credentials, exams_watch.enabled, exams_flow.check_once,
            checks._read_timetable, finals.watching, finals_flow.run_finals_check, balance_flow.check_once,
            registration_watch_flow.watch_once, checks.failsafe.bug)
    calls, bugs = [], []

    def finals_check(manual):
        calls.append(("finals", manual, portal_flow._portal_lock.locked()))
        portal_flow._portal_lock.release()               # the real one releases the lock itself

    try:
        cambridge.configured = lambda today=None: True
        cambridge.tick = lambda w, *a, **k: calls.append("cambridge")
        portal.credentials = lambda: ("u", "p")
        exams_watch.enabled = lambda state=None: True
        exams_flow.check_once = lambda manual=False: calls.append("exams") or 0
        checks._read_timetable = lambda: calls.append("timetable")
        finals.watching = lambda *a, **k: True
        finals_flow.run_finals_check = finals_check
        balance_flow.check_once = lambda: calls.append(("balance", portal_flow._portal_lock.locked()))
        registration_watch_flow.watch_once = lambda: 1 / 0
        checks.failsafe.bug = lambda area, headline, exc, detail="": bugs.append(area) or True

        checks._read_the_rest()
        assert calls == ["cambridge", "exams", "timetable", ("finals", True, True), ("balance", True)], calls
        assert bugs == ["bot:check-registration"], bugs
        assert not portal_flow._portal_lock.locked(), "the portal lock is always given back"

        calls.clear()
        finals.watching = lambda *a, **k: False          # switched off: the lock is given back, nothing read
        portal.credentials = lambda: None                # no portal sign-in saved: only Cambridge is looked at
        checks._read_the_rest()
        assert calls == ["cambridge"] and not portal_flow._portal_lock.locked(), calls
    finally:
        (cambridge.configured, cambridge.tick, portal.credentials, exams_watch.enabled, exams_flow.check_once,
         checks._read_timetable, finals.watching, finals_flow.run_finals_check, balance_flow.check_once,
         registration_watch_flow.watch_once, checks.failsafe.bug) = keep


def test_check_now_runs_the_monitor_as_yours_and_says_nothing_at_the_end():
    """Check now (the app's Settings) runs the monitor as its own process, marked as yours (a Microsoft code may be
    asked in the app now); what it finds is told as it is found, nothing is said at the end. One at a time; a check
    past its time limit is stopped and reported, a crash is reported, and the lock is always given back."""
    from uninotifier.bot import checks

    class Done:
        returncode = 0

    started, bugs, reports, ran = [], [], [], threading.Event()
    keep = (checks.gitsync.run_bounded, checks._read_the_rest, checks.failsafe.bug, checks.failsafe.report, checks.run_check)
    try:
        checks._read_the_rest = lambda: None
        checks.gitsync.run_bounded = lambda cmd, timeout, **kw: started.append(kw["env"]["UNINOTIFIER_MANUAL"]) or Done()
        checks.failsafe.bug = lambda area, headline, exc, detail="": bugs.append(area) or True
        checks.failsafe.report = lambda kind, headline, detail="", **kw: reports.append(kind) or True
        told = feed._load()
        checks.run_check()
        assert started == ["1"] and not bugs and not reports and not checks.running()
        assert feed._load() == told, "nothing is said at the end"

        def too_long(cmd, timeout, **kw):
            raise checks.subprocess.TimeoutExpired(cmd, 1)
        checks.gitsync.run_bounded = too_long
        checks.run_check()
        assert reports == ["bot:check-timeout"] and not checks.running()

        checks.gitsync.run_bounded = lambda cmd, timeout, **kw: 1 / 0
        checks.run_check()
        assert bugs == ["bot:check"] and not checks.running(), "a crash is reported and the lock given back"

        checks._check_lock.acquire()
        try:
            assert checks.running() and checks.start_check() is False, "one check at a time"
            checks.run_check()
            assert bugs == ["bot:check"], "a second one while one runs does nothing"
        finally:
            checks._check_lock.release()

        checks.run_check = ran.set
        assert checks.start_check() is True and ran.wait(5), "Check now runs in its own thread"
    finally:
        (checks.gitsync.run_bounded, checks._read_the_rest, checks.failsafe.bug, checks.failsafe.report,
         checks.run_check) = keep


def test_the_failsafe_pushes_straight_to_the_phone_when_the_app_cannot_keep_an_alert():
    """An alert goes to the app's Updates (failsafe.send); when that fails (a broken feed) the phone is pushed
    directly, so a problem is never lost with the feed. A direct push that fails too is not an error of its own."""
    _fresh_failsafe()
    keep = (failsafe.send, failsafe.fallback)
    pushed = []
    try:
        failsafe.send = lambda text, *a, **k: False
        failsafe.fallback = lambda text: pushed.append(text) or True
        assert failsafe.report("test:fallback", "Something broke", "the detail", wait=True)
        assert len(pushed) == 1 and "Something broke" in pushed[0]

        failsafe.fallback = lambda text: False
        _fresh_failsafe()
        assert not failsafe.report("test:fallback-2", "Something else broke", wait=True)
    finally:
        failsafe.send, failsafe.fallback = keep
        _fresh_failsafe()


def test_the_direct_push_carries_the_alert_and_never_raises():
    """failsafe._push_straight: the alert's first line is the title, the rest the body (cut for a phone), opened on the
    app's Updates; urgent. With no phone paired it says no; a push service that breaks is not raised."""
    from uninotifier.web import push
    keep = (push.devices, push.send_all)
    sent = []
    try:
        push.devices = lambda: []
        assert failsafe._push_straight("⚠️ *A problem*\n\nWhat happened.") is False, "no phone paired"

        push.devices = lambda: [{"endpoint": "https://push.invalid/x"}]
        push.send_all = lambda payload, urgent=False, budget=None: sent.append((json.loads(payload), urgent)) or (1, 0)
        assert failsafe._push_straight("⚠️ *A problem*\n\n" + "x" * 1000) is True
        payload, urgent = sent[-1]
        assert urgent and payload["url"] == "/#updates" and payload["tag"] == "failsafe"
        assert payload["title"] and len(payload["body"]) <= 300

        def broken(*a, **k):
            raise OSError("push service down")
        push.send_all = broken
        assert failsafe._push_straight("⚠️ *A problem*") is False
    finally:
        push.devices, push.send_all = keep


def test_every_message_is_kept_for_the_app_with_its_picture():
    """notifier.send_message keeps a message for the app (Updates), with its picture when there is one: bytes, or a
    function that makes them (taken once, when the message is kept). A picture that fails to be made never stops the
    words; nothing goes anywhere else."""
    before = len(feed._load())
    assert notifier.send_message("✅ *Invented update*\n\nIt reached the app.")
    made = []
    assert notifier.send_message("🖼️ *With a picture*", lambda: made.append(1) or b"\x89PNG\r\n\x1a\n")
    assert made == [1]

    def broken():
        raise OSError("the screenshot failed")
    assert notifier.send_message("📄 *Without its picture*", broken), "the words still go"
    kept = feed._load()[before:]
    assert [e["title"] for e in kept] == ["Invented update", "With a picture", "Without its picture"], kept
    assert kept[1].get("picture") and not kept[2].get("picture") and all(e.get("held") for e in kept)


def test_the_pulse_stops_when_the_app_stops():
    """The app is the one way in: the bot's main loop beats only while the app's server thread runs, so a server that
    stopped (its port taken, a crash) leaves the pulse quiet and self-heal restarts the bot."""
    from uninotifier import heartbeat
    from uninotifier.bot import app
    from uninotifier.web import server
    keep = (heartbeat.beat, server.loop)
    beats = []
    stop = threading.Event()
    try:
        heartbeat.beat = lambda part, now=None: beats.append(part)
        server.loop = lambda: stop.wait(5)                  # a server that serves until told to stop
        web = server.start()
        assert web.is_alive() and app.alive_beat(web) and beats == ["poll"]
        stop.set()
        web.join(5)
        assert not app.alive_beat(web) and beats == ["poll"], "a stopped server: no beat"
    finally:
        heartbeat.beat, server.loop = keep
        stop.set()
