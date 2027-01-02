"""The timetable: lectures, links, the portal's class table, rooms, attendance check-in."""

from support import (ATTENDANCE_PAGE, _check_in_form, CHECK_IN_PAGE, _legacy_markdown_ok, _package, _portal_home,
                     PORTAL_ROWS, TEAMS_PAGE)

import json
import os
import re
import time
import shutil
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from uninotifier import archive
from uninotifier import daily
from uninotifier import lecturelinks
from uninotifier import lectures
from uninotifier import media
from uninotifier import moodle
from uninotifier import notifier
from uninotifier import paths
from uninotifier import schedule
from uninotifier import timetable_image


def test_the_timetable_picture_is_built_from_the_schedule():
    """timetable_image: the days with a class are the columns, each start–end pair is a row, a long
    gap is a break; a name can never become markup and the page asks for no outside file."""
    from datetime import date

    def lec(start, end, course, mode="In-Person", **extra):
        return {"start": start, "end": end, "course": course, "course_ar": "مادة تجريبية", "section": "2",
                "mode": mode, **extra}
    week = {"semester": "First Semester 2026/2027", "days": {
        "sat": [lec("08:00", "11:00", "Physics Lab", place="Room 12", label="Lab")],
        "sun": [lec("09:30", "11:00", "Calculus (1)", place="Room 9101"), lec("14:00", "15:30", "Statistics", "Blended")],
        "tue": [lec("09:30", "11:00", "Calculus (1)", "Activity"), lec("09:30", "11:00", "Clash <b>Course</b>", "Online")],
        "wed": []}}
    plan = timetable_image.layout(week)
    assert plan["days"] == ["sat", "sun", "tue"], "the days that have a class, the week starting on Saturday"
    rows = plan["rows"]
    assert [(r.get("start"), r.get("end"), r.get("break")) for r in rows] == [
        ("08:00", "11:00", None), ("09:30", "11:00", None), (None, None, ("11:00", "14:00")),
        ("14:00", "15:30", None)], "a lab with its own hours has its own row; three free hours are a break"
    assert len(rows[1]["cells"]["tue"]) == 2 and rows[1]["cells"]["sat"] == [], "two classes at one time share a cell"
    assert timetable_image.on_campus(week, "sun") and not timetable_image.on_campus(week, "tue")

    hours = {"Physics Lab": 1, "Calculus (1)": 3, "Statistics": 3, "Clash <b>Course</b>": 3}
    assert timetable_image.totals(week, hours) == (4, 10)
    assert timetable_image.totals(week, {"Statistics": 3}) == (4, None), "hours are shown only when all are known"
    assert timetable_image.summary_line(week) == "4 Courses" and timetable_image.summary_line(week, hours).endswith("10 Credit Hours")

    page = timetable_image.build_html(week, hours, issued=date(2026, 11, 5))
    for text in ("4 Courses · 10 Credit Hours · Sat–Tue", "Issued Nov 5, 2026", "First Semester 2026/2027",
                 "Saturday", "SEC 02", "Room 9101", "Lab · Room 12", "Remote / Teams", "Asynchronous / Self-study",
                 "Break / Transition", "وجاهي", "مدمج", "مادة تجريبية", "Clash &lt;b&gt;Course&lt;/b&gt;"):
        assert text in page, text
    assert "<b>Course" not in page, "a course's name is text, never markup"
    assert not re.search(r"<script|<link|<img|https?:|url\(|@import", page), "nothing is loaded from outside"
    assert page.count('class="where mono">On campus') == 2 and page.count('class="where mono">Remote') == 1
    with_logo = timetable_image.build_html(week, logo=b"\x89PNG-made-up")
    assert '<img alt="" src="data:image/png;base64,' in with_logo and "Credit Hours" not in with_logo

    empty = timetable_image.build_html({"days": {}})
    assert "No classes in this timetable yet." in empty and "Legend" not in empty
    assert timetable_image.page_width(1) == timetable_image.page_width(3) < timetable_image.page_width(6)


def test_a_student_without_a_schedule_file_gets_the_timetable_from_the_portal():
    """autoschedule: the portal's table and Moodle's course list, joined by the course code, give a
    schedule of schedule.json's own shape. It is in force only when there is no schedule.json; the
    app's Timetable picture is then the timetable drawn from it; a file of your own always wins."""
    from uninotifier import autoschedule, classtable, portal_pages, timetable
    from uninotifier.web import data

    slots = classtable.slots_from_rows(portal_pages.timetable_rows(_portal_home(PORTAL_ROWS)))
    courses = {"8801": {"name": "20261-Calculus(1)-AllSec-3-F", "url": "u", "code": "0900111"},
               "8802": {"name": "20261-Web Design-Sec2-3", "url": "u", "code": "0900222_2"},
               "8803": {"name": "20261-مادة إلكترونية-ش3-2-ك", "url": "u", "code": "0900333_3"},
               "8809": {"name": "20261-مادة وجاهية-AllSec-3", "url": "u"}}      # no code: a name alone joins nothing
    assert autoschedule.course_code("0900222_2") == "0900222" and autoschedule.course_code(None) == ""
    assert autoschedule.hours_of("20261-Calculus(1)-AllSec-3-F") == 3 and autoschedule.hours_of("20261-x-ش3-2-ك") == 2
    assert autoschedule.hours_of("Calculus") is None and autoschedule.display_name("20261-Calculus(1)-AllSec-3-F") == "Calculus (1)"
    assert autoschedule.semester_name(["20262-A-AllSec-3", "20262-B-Sec1-3", "20261-C-AllSec-3"]) == "Second Semester 2026/2027"
    assert autoschedule.semester_name(["20263-A-AllSec-3"]) == "Summer Semester 2026/2027" and autoschedule.semester_name([]) is None

    built = autoschedule.build(slots, courses)
    assert schedule.validate(built) == [], schedule.validate(built)
    assert built["semester"] == "First Semester 2026/2027" and built["remind_modes"] == ["Online"]
    assert built["course_codes"] == {"0900111": "Calculus (1)", "0900222": "Web Design", "0900333": "مادة إلكترونية",
                                     "0900444": "مادة وجاهية"}, "a course Moodle does not list keeps the portal's name"
    assert list(built["days"]) == ["sun", "mon", "tue", "wed", "sat"]
    first, second = built["days"]["sun"]
    assert first == {"start": "09:30", "end": "11:00", "course": "Calculus (1)", "course_ar": "مادة وجاهية",
                     "section": "01", "mode": "In-Person", "label": "In-Person Lecture", "place": "Room 101"}
    assert (second["course"], second["mode"], second["place"]) == ("Web Design", "Blended", "Room 202")
    assert "place" not in built["days"]["tue"][1] and built["days"]["tue"][1]["mode"] == "Activity", "no room on an activity day"
    assert built["days"]["wed"][0]["mode"] == "Online" and "place" not in built["days"]["wed"][0]
    lab = built["days"]["sat"][0]
    assert (lab["label"], lab["mode"], lab["start"], lab["end"]) == ("Lab", "Activity", "16:00", "18:00")
    assert "place" not in lab, "room 60 is the virtual hall: a lab held there has no room at the university"
    assert all(timetable.room(lec["place"]) == lec["place"] for day in built["days"].values() for lec in day if "place" in lec)
    assert autoschedule.build([], courses) is None and autoschedule.build([{"day": "sun"}], courses) is None

    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-auto-"))
    keep = (autoschedule.TABLE_FILE, autoschedule.STATE_FILE, schedule.AUTO_FILE, schedule.SCHEDULE_FILE, schedule.LAST_GOOD_FILE,
            schedule._good, schedule._broken, dict(schedule._read), schedule._portal_will_build, schedule.failsafe.report,
            timetable_image.render, timetable_image.OUT_DIR, timetable_image.PNG_FILE, timetable_image.PDF_FILE,
            timetable_image.SIGNATURE_FILE, timetable_image.LOGO_FILE, paths.SCHEDULE_PDF, paths.SCHEDULE_IMAGE,
            schedule.failsafe.resolve)
    autoschedule.TABLE_FILE, autoschedule.STATE_FILE = tmp / "class_table.json", tmp / "saved_items.json"
    schedule.AUTO_FILE, schedule.SCHEDULE_FILE, schedule.LAST_GOOD_FILE = tmp / "auto.json", tmp / "schedule.json", tmp / "good.json"
    schedule._good, schedule._broken = None, False
    schedule._read.update(path=None, text=None, data=None)
    reports, drawn = [], []
    schedule.failsafe.report = lambda kind, headline, **kw: reports.append(kw.get("detail", "")) or True

    def fake_render(page_html, png, pdf, width=None):
        drawn.append(page_html)
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(b"png")
        pdf.write_bytes(b"pdf")
    timetable_image.render = fake_render
    timetable_image.OUT_DIR = tmp / "timetable"
    timetable_image.PNG_FILE, timetable_image.PDF_FILE = tmp / "timetable" / "t.png", tmp / "timetable" / "t.pdf"
    timetable_image.SIGNATURE_FILE, timetable_image.LOGO_FILE = tmp / "timetable" / "drawn.json", tmp / "no-logo.png"
    paths.SCHEDULE_PDF, paths.SCHEDULE_IMAGE = tmp / "mine.pdf", tmp / "mine.png"
    schedule.failsafe.resolve = lambda *a, **kw: True
    try:
        # nothing read yet, the portal login set: an empty schedule, nothing to fix is reported, nothing to draw
        schedule._portal_will_build = lambda: True
        assert schedule.load_schedule() == {"days": {}} and reports == []
        assert data.timetable_file("png") is None and data.timetable_file("pdf") is None and drawn == []
        # no login either: told what to do — the portal login first, the file by hand second
        schedule._portal_will_build = lambda: False
        schedule._read.update(path=None, text=None, data=None)
        assert schedule.load_schedule() == {"days": {}} and len(reports) == 1 and "PORTAL_USERNAME" in reports[0]

        autoschedule.TABLE_FILE.write_text(json.dumps({"read": 1.0, "slots": slots}), encoding="utf-8")
        autoschedule.STATE_FILE.write_text(json.dumps({"courses": courses}), encoding="utf-8")
        assert autoschedule.refresh() and not autoschedule.refresh(), "kept once; rewritten only when it changes"
        assert schedule.load_schedule() == built, "in force without a schedule.json"
        assert autoschedule.hours_for(built) == {"Calculus (1)": 3.0, "Web Design": 3.0, "مادة إلكترونية": 2.0}

        # the app's Timetable picture: the drawn files, drawn once
        assert data.timetable_file("pdf") == timetable_image.PDF_FILE
        assert data.timetable_file("png") == timetable_image.PNG_FILE
        assert len(drawn) == 1 and "Calculus (1)" in drawn[0] and "Lab · Saturday · Asynchronous / Self-study" in drawn[0] \
            and "Room 60" not in drawn[0], "not drawn again when nothing changed; the virtual-hall lab has no room"
        assert "3 Courses" not in drawn[0] and "4 Courses" in drawn[0] and "Credit Hours" not in drawn[0], \
            "the lab's course has no hours on Moodle: the total is not shown rather than wrong"
        # the timetable changed on the portal: built again, drawn again
        autoschedule.TABLE_FILE.write_text(json.dumps({"read": 2.0, "slots": slots[:6]}), encoding="utf-8")
        assert autoschedule.refresh() and "sat" not in schedule.load_schedule()["days"]
        assert data.timetable_file("png") == timetable_image.PNG_FILE
        assert len(drawn) == 2 and "Saturday" not in drawn[1] and "3 Courses · 8 Credit Hours" in drawn[1]

        # the message that says what was read carries the drawn timetable — not when you keep one of your own
        assert classtable.drawn_picture() == b"png"
        paths.SCHEDULE_PDF.write_bytes(b"my own pdf")
        assert classtable.drawn_picture() is None and len(drawn) == 2
        assert data.timetable_file("pdf") == paths.SCHEDULE_PDF
        assert data.timetable_file("png") is None, "you keep a PDF only: the drawn picture is not mixed in"
        paths.SCHEDULE_PDF.unlink()

        # a schedule.json of your own always wins, and so do timetable files of your own
        own = {"semester": "Mine", "days": {"sun": [dict(first, course="My Own Course")]}}
        schedule.SCHEDULE_FILE.write_text(json.dumps(own), encoding="utf-8")
        assert schedule.load_schedule() == own
        paths.SCHEDULE_IMAGE.write_bytes(b"my own picture")
        assert data.timetable_file("png") == paths.SCHEDULE_IMAGE
        assert len(drawn) == 2, "your own file is shown: nothing is drawn"
    finally:
        (autoschedule.TABLE_FILE, autoschedule.STATE_FILE, schedule.AUTO_FILE, schedule.SCHEDULE_FILE, schedule.LAST_GOOD_FILE,
         schedule._good, schedule._broken) = keep[:7]
        schedule._read.update(keep[7])
        (schedule._portal_will_build, schedule.failsafe.report, timetable_image.render, timetable_image.OUT_DIR,
         timetable_image.PNG_FILE, timetable_image.PDF_FILE, timetable_image.SIGNATURE_FILE, timetable_image.LOGO_FILE,
         paths.SCHEDULE_PDF, paths.SCHEDULE_IMAGE, schedule.failsafe.resolve) = keep[8:]
        schedule._arabic_to_english.cache_clear()


def test_schedule():
    sch = schedule.load_schedule()
    # Sunday 2026-10-11
    # in-person days: no lecture reminders
    assert schedule.due_messages(sch, datetime(2026, 10, 11, 7, 30)) == []
    assert schedule.due_messages(sch, datetime(2026, 10, 11, 8, 40)) == []
    assert schedule.due_messages(sch, datetime(2026, 10, 11, 9, 45)) == []
    # Thursday: no classes
    assert schedule.due_messages(sch, datetime(2026, 10, 15, 8, 0)) == []
    # Monday is an activity, not a lecture: no alert
    assert schedule.due_messages(sch, datetime(2026, 10, 12, 18, 15)) == []

    # Wednesday's online lecture (7:00 PM): a text-only heads-up at 6:00, the alert at 7:00
    def wed(h, m):
        return schedule.due_messages(sch, datetime(2026, 10, 14, h, m))
    assert wed(17, 59) == []
    (key, kind, text, course), = wed(18, 0)
    assert kind == "pre" and course == "Arabic Communication Skills" and "pre-19:00" in key
    assert text.startswith("*Reminder:* Arabic Communication Skills starts in 1 hour"), text
    assert "7:00–8:30 PM" in text and "Join" not in text
    assert "starts in 45 min" in wed(18, 15)[0][2] and "starts in 1 min" in wed(18, 59)[0][2]
    (key2, kind2, text2, course2), = wed(19, 0)
    assert kind2 == "start" and key2 != key and text2.startswith("*Lecture starting now:* Arabic Communication Skills")
    assert "Lecture in progress" in wed(19, 12)[0][2] and "started 12 min ago" in wed(19, 12)[0][2]
    assert wed(20, 30) == [] and wed(23, 0) == []
    assert wed(18, 15)[0][0] == wed(18, 44)[0][0], "one key per lecture and day: sent once"


def test_lecture_links():
    from uninotifier import lecturelinks as ll
    monitor = _package("uninotifier.monitor")

    teams = "https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc%40thread.v2/0?context=%7b%7d"
    zoom = "https://us06web.zoom.us/j/8123456789?pwd=xyz"
    assert ll.meeting_urls([f"Join: {teams}.", zoom, "https://example.com/x"]) == [teams, zoom]
    assert ll.meeting_urls(["https://meet.google.com/abc-defg-hij"]) == ["https://meet.google.com/abc-defg-hij"]
    assert ll.meeting_urls(["https://elearning.zuj.edu.jo/mod/page/view.php?id=1"]) == []
    assert ll.online_courses() == ["Arabic Communication Skills"]
    assert ll.online_slots("Arabic Communication Skills") == "Wed 7:00 PM–8:30 PM"

    arabic = "20261-الاتصال والتواصل باللغة العربية-ش31-3-ك"
    with tempfile.TemporaryDirectory() as tmp:
        ll.LINKS_FILE = Path(tmp) / "links.json"
        label = {"name": "Instructor info", "course": arabic, "url": "u1", "type": "label", "cmid": "1", "course_id": "8805",
                 "_body": f'<p>Lecture link: <a href="{teams}">Teams</a></p>'}
        other = {"name": "Week 1", "course": "20261-Big Data-AllSec-3-", "url": "u2", "type": "label", "cmid": "2", "course_id": "8804",
                 "_body": f"<p>{zoom}</p>"}
        content = {"8805-1": label, "8804-2": other}

        changes = ll.update_from_portal(content, {})
        assert [(c["course"], c["url"]) for c in changes] == [("Arabic Communication Skills", teams)]
        assert "Instructor info" in changes[0]["origin"]
        assert changes[0]["portal_url"] == "u1"
        assert ll.get("Big Data") is None, "in-person courses are ignored"
        assert ll.update_from_portal(content, {}) == [], "an unchanged link is not re-announced"

        # /setlink wins over the old label link; a NEW portal link wins over /setlink
        ll.set_link("Arabic Communication Skills", "https://teams.live.com/meet/manual1", "manual")
        assert ll.update_from_portal(content, {}) == []
        assert ll.get("Arabic Communication Skills").endswith("manual1")
        new_link = "https://teams.microsoft.com/l/meetup-join/19%3ameeting_NEW%40thread.v2/0"
        forum = {"name": "Announcements", "course": arabic, "url": "f", "type": "forum"}
        post = {"id": "88", "subject": "Link for this week", "time": 2e9, "url": "https://x/mod/forum/discuss.php?d=5#p88",
                "html": f'<p><a href="{new_link}">join</a></p>'}
        changes = ll.update_from_portal({**content, "8805-9": forum}, {"8805-9": [post]})
        assert changes[0]["url"] == new_link and "Link for this week" in changes[0]["origin"]
        assert changes[0]["shot"] == ("https://x/mod/forum/discuss.php?d=5", "#p88")
        assert changes[0]["portal_url"].endswith("#p88")
        assert ll.get("Arabic Communication Skills") == new_link

        # a URL activity pointing at a meeting is recognised through its target
        url_item = {"name": "Online lecture", "course": arabic, "url": "u3", "target": zoom, "type": "page", "cmid": "3", "course_id": "8805"}
        assert ll.update_from_portal({"8805-3": url_item}, {})[0]["url"] == zoom

        # a portal link comes with where it was published; the screenshot is kept per link
        ll.save_shot("Arabic Communication Skills", b"PNG-fake")
        assert ll.shot_bytes("Arabic Communication Skills") == b"PNG-fake"
        assert ll.entry("Arabic Communication Skills")["portal_url"] == "u3"
        assert (ll.entry("Arabic Communication Skills")["url"], ll.entry("Arabic Communication Skills")["portal_url"]) == (zoom, "u3")
        ll.set_link("Arabic Communication Skills", zoom, "manual")
        assert "portal_url" not in ll.entry("Arabic Communication Skills"), "a hand-set link has no source post"
        assert ll.shot_bytes("Arabic Communication Skills") is None
        assert ll.entry("Arabic Communication Skills")["url"] == zoom

        # a URL activity's card is shot on the course page (its own page would redirect away)
        act = {"type": "url", "cmid": "55", "course_id": "8805", "url": "https://x/mod/url/view.php?id=55"}
        assert moodle.screenshot_target(act) == (moodle.course_url("8805"), "#module-55")
        assert ll._course_anchor(act) == moodle.course_url("8805") + "#module-55"

        # re-establish a portal link with its source, as the monitor would
        ll.set_link("Arabic Communication Skills", zoom, "portal", '"Online lecture"')
        links = ll.load()
        links["Arabic Communication Skills"]["portal_url"] = "u3"
        ll._save(links)
        ll.save_shot("Arabic Communication Skills", b"PNG-fake")

        # lecture messages: a text-only heads-up, then the alert with its screenshot; the app keeps it with Join
        from uninotifier import feed, lectures
        orig = (lectures.notifier.send_message, lectures.CLAIM_DIR, feed.record)
        lectures.CLAIM_DIR = Path(tmp) / "claims"
        sent, kept = [], []

        def send(text, picture=None):
            sent.append((text, picture() if callable(picture) else picture))
            return True
        lectures.notifier.send_message = send
        feed.record = lambda kind, text, url=None, extra=None: kept.append((kind, url))
        try:
            assert lectures.send_due(datetime(2026, 10, 14, 17, 59)) == 0
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 1
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 0, "claimed: not sent twice"
            assert lectures.send_due(datetime(2026, 10, 14, 18, 20)) == 0
            assert len(sent) == 1 and sent[0][1] is None and kept == [("lecture", None)], "the heads-up has no link"
            assert sent[0][0].startswith("*Reminder:* Arabic Communication Skills starts in 1 hour")

            assert lectures.send_due(datetime(2026, 10, 14, 19, 0)) == 1
            assert lectures.send_due(datetime(2026, 10, 14, 19, 5)) == 0
            assert len(sent) == 2, "the alert is one message, its picture beside it"
            text, picture = sent[1]
            assert picture == b"PNG-fake" and text.startswith("*Lecture starting now:*")
            assert "Join, below, opens the meeting." in text
            assert kept[-1] == ("lecture", zoom), "the app's Join opens the meeting"

            # no link yet: the start alert says so, with no picture and nothing to join
            ll.set_link("Arabic Communication Skills", None, "manual")
            lectures.CLAIM_DIR = Path(tmp) / "claims2"
            assert lectures.send_due(datetime(2026, 10, 14, 19, 0)) == 1
            assert "No meeting link has been posted yet" in sent[-1][0] and sent[-1][1] is None and kept[-1] == ("lecture", None)

            # a failed send releases its claim and is retried on the next tick
            lectures.CLAIM_DIR = Path(tmp) / "claims3"
            ok = {"v": False}
            lectures.notifier.send_message = lambda text, picture=None: ok["v"]
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 0
            ok["v"] = True
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 1
        finally:
            lectures.notifier.send_message, lectures.CLAIM_DIR, feed.record = orig
        # the monitor's fallback goes through the same claims
        calls = []
        orig_due = lectures.send_due
        lectures.send_due = lambda now=None: calls.append(now)
        try:
            monitor.send_schedule_messages({})
        finally:
            lectures.send_due = orig_due
        assert len(calls) == 1
        ll.set_link("Arabic Communication Skills", zoom, "manual")

        # links come from the portal and ride on the lecture alert: nothing asks you to set one
        assert "/setlink" not in lectures.NO_LINK_NOTE


def test_portal_timetable():
    """The bot reads the weekly timetable from the portal's home page by itself — only with
    "auto_check_in" on and the portal login in .env — and keeps it: which class, on which day and
    time, is online (ك), in person (و, م) or an activity (ن). A session is matched by its day and
    time alone, so no course names need to match. A failure is told once and retried later."""
    import threading
    from datetime import datetime
    from uninotifier import checkin, classtable, failsafe, maintenance, portal, schedule
    from uninotifier import portal_pages

    rows = portal_pages.timetable_rows(_portal_home(PORTAL_ROWS))
    assert [r["code"] for r in rows] == ["0900111", "0900222", "0900333", "0900444"], rows
    assert rows[2] == {"code": "0900333", "name": "مادة إلكترونية", "section": "3", "activity": "نظري", "room": "",
                       "time": "[ 19:00_20:30 ] ن (ن) ر (ك)"}
    assert portal_pages.timetable_rows("") == [] and portal_pages.timetable_rows("<html><body>nothing</body></html>") == []
    assert portal_pages.timetable_rows(_portal_home([]).replace("</tbody>", '<tr class="ui-datatable-empty-message">'
                                                          '<td colspan="6">No records found.</td></tr></tbody>')) == []
    assert [s["mode"] for s in schedule.parse_codes(rows[1]["time"])] == ["Blended", "Activity"], "م is the in-person day"
    slots = classtable.slots_from_rows(rows)
    assert len(slots) == 7, "every day the portal lists is kept: the Saturday lab is part of the week"
    assert slots[5]["course_ar"] == "مادة إلكترونية" and slots[5]["day"] == "wed" and slots[5]["mode"] == "Online"
    assert slots[6]["day"] == "sat" and slots[6]["activity"] == "عملي" and slots[6]["room"] == "60"

    def at(day, hh, mm):
        return datetime(2026, 11, day, hh, mm)       # 1 Nov 2026 is a Sunday

    calls, reports, told = [], [], []
    answers = {"home": [{"home": portal.Result(section="home", found=True, data={"timetable": rows})}]}

    unattended_reads = []

    def fake_fetch(sections, ask_code, creds=None, keep_debug=True, unattended=False):
        calls.append((sections, ask_code(0, False)))
        unattended_reads.append(unattended)
        answer = answers["home"][0]
        if isinstance(answer, Exception):
            raise answer
        return answer
    with tempfile.TemporaryDirectory() as tmp:
        keep = (classtable.CACHE_FILE, schedule.load_schedule, portal.credentials, portal.fetch_many, failsafe.report,
                notifier.send_message)
        classtable.CACHE_FILE = Path(tmp) / "class_table.json"
        sched = {"auto_check_in": True}
        schedule.load_schedule = lambda: sched
        portal.credentials = lambda: ("student", "secret")
        portal.fetch_many = fake_fetch
        failsafe.report = lambda kind, headline, **kw: reports.append((kind, headline, kw.get("detail", ""))) or True
        notifier.send_message = lambda text, picture=None: told.append(text) or True
        try:
            now = 1_800_000_000.0
            assert classtable.mode_at(at(4, 19, 0), now) is None and not classtable.known(now), "no table yet"

            # no portal login: the portal is never opened. With one, every student's timetable is
            # read — automatic check-in on or off (the schedule and the drawn timetable need it too)
            portal.credentials = lambda: None
            assert not classtable.wanted() and not classtable.update(now=now, force=True) and calls == []
            portal.credentials = lambda: ("student", "secret")
            sched["auto_check_in"] = False
            assert classtable.wanted() and not classtable.checks_in()
            sched["auto_check_in"] = True
            lock = threading.Lock()
            lock.acquire()
            assert not classtable.update(lock, now) and calls == [], "a command of yours is using the portal"
            lock.release()

            # no table yet: read at once, with nobody to type a verification code — and told what it found
            assert classtable.update(lock, now) and calls == [(["home"], None)] and not lock.locked()
            assert unattended_reads == [True], "the bot's own look never signs you out of the portal"
            assert classtable.known(now) and len(classtable.load()["slots"]) == 7
            assert classtable.mode_at(at(4, 19, 5), now) == "Online" and classtable.mode_at(at(2, 19, 0), now) == "Activity"
            assert classtable.mode_at(at(1, 12, 30), now) == "Blended" and classtable.mode_at(at(3, 12, 30), now) == "Activity"
            assert classtable.mode_at(at(1, 9, 30), now) == "In-Person" and classtable.mode_at(at(7, 16, 0), now) is None, \
                "Saturday never counts"
            assert classtable.mode_at(at(4, 15, 0), now) is None, "no class then"
            assert classtable.mode_at(at(4, 19, 40), now) is None, "too far from the start of a class"
            assert len(told) == 1 and told[0].startswith("*Timetable read from the portal*"), told
            assert "• Wed · 7:00 PM – 8:30 PM" in told[0] and "Mon" not in told[0] and "Read from the portal" in told[0], told[0]
            assert "3 in-person day(s) · 3 activity day(s) — I leave those alone." in told[0], \
                "the Saturday lab in the virtual hall (room 60) is an activity day, not one in person: " + told[0]
            assert "(I check you in to these)" in told[0] and _legacy_markdown_ok(told[0]), told[0]
            plain = classtable.summary(classtable.load()["slots"], first=True, check_in=False)
            assert "*Online lectures*:" in plain and "check you in" not in plain and "leave those alone" not in plain, plain
            assert "No online lectures." in classtable.summary([], first=True, check_in=False)

            # once is enough: not weeks later; Read from the portal reads it again — and says nothing when nothing changed
            assert not classtable.update(now=now + 70 * 86400) and len(calls) == 1
            assert classtable.update(force=True, now=now + 100) and len(calls) == 2 and len(told) == 1
            assert unattended_reads[-1] is False, "a read you asked for signs in as you asked"

            # a timetable that changed is told (the Wednesday lecture became an activity)
            moved = [(*PORTAL_ROWS[2][:5], "[ 19:00_20:30 ] ن (ن) ر (ن)") if row[0] == "0900333" else row for row in PORTAL_ROWS]
            answers["home"] = [{"home": portal.Result(section="home", found=True, data={
                "timetable": portal_pages.timetable_rows(_portal_home(moved))})}]
            assert classtable.update(force=True, now=now + 200) and len(told) == 2
            assert told[1].startswith("*Your timetable on the portal changed*") and "No online lectures" in told[1], told[1]
            assert classtable.mode_at(at(4, 19, 5), now) == "Activity"

            # a past semester's table (120 days) is read again by itself — down, then in need of a person, then empty
            later = now + 200 + classtable.STALE_AFTER + 10
            assert not classtable.known(later) and classtable.mode_at(at(4, 19, 0), later) is None
            answers["home"] = [maintenance.PortalUnavailable("registration portal", "maintenance")]
            assert not classtable.update(now=later) and len(calls) == 4 and reports == []
            assert not classtable.update(now=later + classtable.RETRY_AFTER - 60) and len(calls) == 4
            answers["home"] = [portal.PortalError("No verification code arrived in time — try the command again.")]
            retry = later + classtable.RETRY_AFTER
            assert not classtable.update(now=retry) and len(calls) == 5
            assert len(reports) == 1 and reports[0][0] == "classtable:portal" and "Read from the portal" in reports[0][2], reports
            # an error nobody expected (the browser missing, a page that changed) is not retried every
            # 10 minutes — each try is a sign-in to the portal — but after RETRY_AFTER like the others
            answers["home"] = [RuntimeError("Executable doesn't exist at chrome.exe")]
            odd = retry + classtable.RETRY_AFTER
            try:
                classtable.update(now=odd)
                raise AssertionError("the bot's loop reports it (failsafe.bug)")
            except RuntimeError:
                pass
            assert len(calls) == 6 and not classtable.update(now=odd + classtable.TICK) and len(calls) == 6
            answers["home"] = [{"home": portal.Result(section="home", found=True, data={"timetable": []})}]
            assert not classtable.update(now=odd + classtable.RETRY_AFTER) and len(calls) == 7
            assert len(classtable.load()["slots"]) == 7, "a home page without a timetable keeps the old one"
            answers["home"] = [{"home": portal.Result(section="home", found=True, data={"timetable": rows})}]
            assert classtable.update(now=odd + 2 * classtable.RETRY_AFTER) and classtable.known(odd + 2 * classtable.RETRY_AFTER)

            # a manual check reads it again, behind the portal lock; Read from the portal too, inside the lock it holds
            from uninotifier.bot import checks, portal_flow
            forced, real_update = [], classtable.update
            classtable.update = lambda lock=None, now=None, force=False: forced.append((lock, force)) or True
            try:
                checks._read_timetable()
                portal_flow._read_timetable()
            finally:
                classtable.update = real_update
            assert forced == [(portal_flow._portal_lock, True), (None, True)], forced

            # the check-in uses it before anything else, whatever the course is called
            classtable.CACHE_FILE.write_text(json.dumps({"read": now, "tried": now, "slots": slots}), encoding="utf-8")
            wed, mon = at(4, 19, 0), at(2, 19, 0)
            loud = {"course": "Whatever", "name": "[ 19:00_20:30 ] ن (ن) ر (و)", "marked": False}
            assert checkin.day_mode(loud, wed, {"days": {}}) == "Online", "the portal over the activity's own codes"
            assert checkin.day_mode({"course": "X", "name": "الحضور", "marked": True}, mon, {"days": {}}) == "Activity", \
                "the portal over the ك of the course name"
            assert checkin.day_mode({"course": "X", "name": "الحضور", "marked": True}, at(5, 13, 0), {"days": {}}) == "Online", \
                "no class then: the rules below take over"
            content = {"a": {"type": "attendance", "course": "20261-Algebra-AllSec-3-F", "name": "Attendance", "url": "u", "cmid": "1"},
                       "b": {"type": "attendance", "course": "20261-X-ش1-3-ك", "name": "Attendance", "url": "u", "cmid": "2"}}
            assert [a["cmid"] for a in checkin.watched({"days": {}}, content)] == ["1", "2"], "every attendance: the table says which days"
            assert not checkin.online_session(checkin.watched({"days": {}}, content)[0], at(1, 9, 30), {"days": {}})

            # the check-in follows at once when the activities to watch change (the table arrived after its first look)
            seen = {"list": [{"cmid": "1", "course": "A", "name": "n", "url": "u", "marked": False}], "reads": 0}

            def count_reads(http, activity):
                seen["reads"] += 1
                return []
            kept = (checkin.CACHE_FILE, checkin._load_content, checkin.watched, checkin.read_sessions, checkin._http)
            checkin.CACHE_FILE, checkin._load_content = Path(tmp) / "checkin.json", lambda: {}
            checkin.watched, checkin.read_sessions, checkin._http = (lambda s, c: seen["list"]), count_reads, object
            try:
                watch = checkin.Watch()
                checkin.refresh(watch, {}, 1000.0)
                assert json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))["watch"] == ["1"] and seen["reads"] == 1
                checkin.refresh(watch, {}, 1500.0)
                assert seen["reads"] == 1, "nothing changed and it is fresh: not read again"
                seen["list"] = [*seen["list"], {"cmid": "2", "course": "B", "name": "n", "url": "u", "marked": False}]
                checkin.refresh(watch, {}, 1530.0)
                assert json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))["watch"] == ["1", "2"] and seen["reads"] == 3,                     "a changed list is followed at once, not after a quarter of an hour"
                seen["list"] = [*seen["list"], {"cmid": "3", "course": "C", "name": "n", "url": "u", "marked": False}]
                checkin.refresh(watch, {}, 1560.0)
                assert seen["reads"] == 3, "but not twice within a minute"
                checkin.refresh(watch, {}, 1591.0)
                assert seen["reads"] == 6 and json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))["watch"] == ["1", "2", "3"]
            finally:
                checkin.CACHE_FILE, checkin._load_content, checkin.watched, checkin.read_sessions, checkin._http = kept

            # a course with no online session by the table is idle: its attendance page is not read again
            rows_in = [{"start": datetime(2026, 11, 1, 9, 30), "end": datetime(2026, 11, 1, 11, 0)}]     # a Sunday: in person
            rows_on = [{"start": datetime(2026, 11, 4, 19, 0), "end": datetime(2026, 11, 4, 20, 30)}]     # a Wednesday: online
            looks = {"rows": rows_in, "reads": 0}

            def read_rows(http, activity):
                looks["reads"] += 1
                return looks["rows"]
            kept = (checkin.CACHE_FILE, checkin._load_content, checkin.watched, checkin.read_sessions, checkin._http)
            checkin.CACHE_FILE, checkin._load_content = Path(tmp) / "checkin2.json", lambda: {}
            checkin.watched = lambda s, c: [{"cmid": "7", "course": "Z", "name": "n", "url": "u", "marked": False}]
            checkin.read_sessions, checkin._http = read_rows, object
            classtable.CACHE_FILE.write_text(json.dumps({"read": now, "tried": now, "slots": slots}), encoding="utf-8")
            try:
                watch = checkin.Watch()
                checkin.refresh(watch, {}, 5000.0)
                cached = json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))
                assert cached["activities"][0]["idle"] is True and cached["table"] == now and looks["reads"] == 1
                checkin.refresh(watch, {}, 5000.0 + checkin.SESSIONS_EVERY + 1)
                assert looks["reads"] == 1, "idle: not read again, hours later"
                classtable.CACHE_FILE.write_text(json.dumps({"read": now + 5, "tried": now, "slots": slots}), encoding="utf-8")
                checkin.refresh(watch, {}, 5000.0 + 2 * checkin.SESSIONS_EVERY)
                assert looks["reads"] == 2, "a new timetable: judged again"
                looks["rows"] = rows_on
                checkin.refresh(watch, {}, 5000.0 + 4 * checkin.SESSIONS_EVERY)
                assert looks["reads"] == 2, "same timetable: still idle"
                classtable.CACHE_FILE.write_text(json.dumps({"read": now + 9, "tried": now, "slots": slots}), encoding="utf-8")
                checkin.refresh(watch, {}, 5000.0 + 6 * checkin.SESSIONS_EVERY)
                cached = json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))
                assert looks["reads"] == 3 and cached["activities"][0]["idle"] is False, "an online session is never idle"
            finally:
                checkin.CACHE_FILE, checkin._load_content, checkin.watched, checkin.read_sessions, checkin._http = kept
        finally:
            (classtable.CACHE_FILE, schedule.load_schedule, portal.credentials, portal.fetch_many, failsafe.report,
             notifier.send_message) = keep


def test_week_logic():
    """The whole week, as a student can have it: courses split over Sunday–Wednesday (Sun + Tue,
    Mon + Wed, or all four), each on two days with its own mode on each, in any order; a course on
    one day only; Thursday and Saturday never; a row with a code the bot does not know is told, not
    dropped. Only a day that is an online lecture (ك) is ever checked in — whatever the course."""
    from datetime import datetime
    from uninotifier import checkin, classtable

    def row(code, time):
        return {"code": code, "name": "x", "section": "1", "activity": "نظري", "room": "", "time": time}
    rows = [row("A", "[ 09:30_11:00 ] ح (و) ث (و)"),            # in person both days
            row("B", "[ 11:00_12:30 ] ح (ن) ث (و)"),            # an activity first, then in person
            row("C", "[ 12:30_14:00 ] ح (و) ث (ن)"),            # in person first, then an activity
            row("D", "[ 14:00_15:30 ] ح (ك) ث (ك)"),            # online both days
            row("E", "[ 15:30_17:00 ] ح (م) ث (ن)"),            # blended: م is the in-person day
            row("F", "[ 09:30_11:00 ] ن (ك) ر (ن)"),            # online, then an activity
            row("G", "[ 11:00_12:30 ] ن (ن) ر (ك)"),            # an activity, then online
            row("H", "[ 12:30_14:00 ] ن (و) ر (و)"),
            row("I", "[ 14:00_15:30 ] ن (ن) ر (م)"),            # an activity, then the blended in-person day
            row("J", "[ 19:00_20:30 ] ن (ك) ر (ك)"),            # online both days, in the evening
            row("K", "[ 16:00_17:30 ] ن (ك)"),                  # one day only
            row("L", "[ 10:00_11:30 ] خ (ك)"),                  # Thursday: not a university day
            row("M", "[ 16:00_18:00 ] س (و)"),                  # a Saturday lab
            row("N", "[ 7:30_9:00 ] ث (ك)")]                    # a one-digit hour: still read
    unclear = [row("X", "[ 08:00_09:30 ] ح (ز) ث (و)"),         # an unknown mode letter
               row("Y", "[ 10:00_11:30 ]"),                      # no codes at all
               row("Z", "[ 10:00_11:30 ] ح ث (ك)")]              # one mode for two days: not the portal's way
    slots = classtable.slots_from_rows(rows + unclear)
    assert {s["code"] for s in slots} == set("ABCDEFGHIJKLMN"), \
        "every readable row is kept, Thursday and Saturday too (the timetable shows them); the unreadable ones are not slots"
    assert classtable.unreadable(rows) == [] and [r["code"] for r in classtable.unreadable(rows + unclear)] == ["X", "Y", "Z"]

    #            day of Nov 2026 (1 = Sunday), time -> the mode that day
    expected = {(1, 9, 30): "In-Person", (1, 11, 0): "Activity", (1, 12, 30): "In-Person", (1, 14, 0): "Online",
                (1, 15, 30): "Blended",
                (3, 9, 30): "In-Person", (3, 7, 30): "Online", (3, 11, 0): "In-Person", (3, 12, 30): "Activity", (3, 14, 0): "Online",
                (3, 15, 30): "Activity",
                (2, 9, 30): "Online", (2, 11, 0): "Activity", (2, 12, 30): "In-Person", (2, 14, 0): "Activity",
                (2, 19, 0): "Online", (2, 16, 0): "Online",
                (4, 9, 30): "Activity", (4, 11, 0): "Online", (4, 12, 30): "In-Person", (4, 14, 0): "Blended",
                (4, 19, 0): "Online",
                (5, 10, 0): None, (7, 16, 0): None}
    with tempfile.TemporaryDirectory() as tmp:
        keep = classtable.CACHE_FILE
        classtable.CACHE_FILE = Path(tmp) / "class_table.json"
        classtable.CACHE_FILE.write_text(json.dumps({"read": 1_800_000_000.0, "slots": slots}), encoding="utf-8")
        try:
            for (day, hh, mm), mode in expected.items():
                start = datetime(2026, 11, day, hh, mm)
                assert classtable.mode_at(start) == mode, (start.strftime("%a %H:%M"), mode, classtable.mode_at(start))
                activity = {"course": "Any name at all", "name": "Attendance", "marked": False}
                assert checkin.online_session(activity, start, {"days": {}}) is (mode == "Online"), \
                    ("only an online day is checked in", start.strftime("%a %H:%M"), mode)
            assert sum(mode == "Online" for mode in expected.values()) == 8, "D×2, F, G, J×2, K, N"
            # a session a little off the class's start is still that class; far off is none
            assert classtable.mode_at(datetime(2026, 11, 2, 9, 55)) == "Online" and classtable.mode_at(datetime(2026, 11, 2, 10, 5)) is None
            assert classtable.mode_at(datetime(2026, 11, 3, 7, 30)) == "Online", "the one-digit hour of row N"

            told = classtable.summary(slots, first=True, unclear=[{"code": "X", "time": "x"}, {"code": "Y", "time": "y"}])
            assert "I could not read 2 row(s) of the timetable (course X, Y)" in told and _legacy_markdown_ok(told), told
            assert "• Mon · 9:30 AM – 11:00 AM" in told and "• Wed · 7:00 PM – 8:30 PM" in told, told
            assert "could not read" not in classtable.summary(slots, first=True)

            # a table kept by an older version may still hold a Saturday class: it never counts
            classtable.CACHE_FILE.write_text(json.dumps({"read": 1_800_000_000.0, "slots": [
                *slots, {"day": "sat", "start": "16:00", "end": "18:00", "mode": "Online"}]}), encoding="utf-8")
            assert classtable.mode_at(datetime(2026, 11, 7, 16, 0)) is None
        finally:
            classtable.CACHE_FILE = keep


def test_course_names_rewritten_within_one_clock_tick_are_read_again():
    """Windows stamps files about every 15 ms: two quick writes look alike by their time, and the names kept in
    memory were the old ones."""
    from uninotifier import coursenames
    stamp = time.time_ns()
    try:
        for name in ("Big Data", "Calculus"):                   # the same size, too
            coursenames.STATE_FILE.write_text(json.dumps({"ids": {}, "aliases": {"Renamed": name}}), encoding="utf-8")
            os.utime(coursenames.STATE_FILE, ns=(stamp, stamp))
            assert coursenames.alias("Renamed") == name, "a rewrite with the same stamp was missed"
    finally:
        coursenames.STATE_FILE.unlink(missing_ok=True)


def test_a_renamed_course_is_still_that_course():
    """Moodle's name for a course can change mid-term; its id cannot. Each check remembers the
    timetable course of every id, so a name that matches nothing under a known id is that course."""
    from uninotifier import coursenames
    days = {"sun": [{"start": "09:00", "end": "10:00", "course": "Technical Writing", "course_ar": "الكتابة التقنية",
                     "section": "01", "mode": "In-Person", "label": "In-Person Lecture"}]}
    keep = schedule.load_schedule
    schedule.load_schedule = lambda: {"days": days}
    schedule._arabic_to_english.cache_clear()
    coursenames.STATE_FILE.unlink(missing_ok=True)
    try:
        before = {"801": {"name": "20261-الكتابة التقنية-ش07-3-ك"}, "802": {"name": "20261-Unlisted Course-AllSec-3-"}}
        assert schedule.learn_course_names(before) == [] and coursenames.load()["ids"] == {"801": "Technical Writing"}
        # the university renames it to words the timetable does not have
        after = {"801": {"name": "20261-Report Composition-Sec07-3-E"}, "802": {"name": "20261-Unlisted Course-AllSec-3-"}}
        assert schedule.canonical_course("Report Composition") == "Report Composition", "unknown before the check"
        assert schedule.learn_course_names(after) == [("Report Composition", "Technical Writing")]
        assert schedule.canonical_course("Report Composition") == "Technical Writing"
        assert media.clean_course_name("20261-Report Composition-Sec07-3-E") == "Technical Writing"
        assert archive.english_course_name("20261-Report Composition-Sec07-3-E") == "Technical Writing", "the same folder"
        assert schedule.lectures_for(media.clean_course_name(after["801"]["name"])), "its timetable is still found"
        assert schedule.canonical_course("Unlisted Course") == "Unlisted Course", "a course outside the timetable stays as it is"
        # a damaged file is no names, not a crash
        coursenames.STATE_FILE.write_text("{not json", encoding="utf-8")
        assert coursenames.alias("Report Composition") is None
    finally:
        schedule.load_schedule = keep
        schedule._arabic_to_english.cache_clear()
        coursenames.STATE_FILE.unlink(missing_ok=True)


def test_lecture_alerts_are_quiet_only_for_the_term_seen_to_end():
    """The phone keeps quiet for the timetable a finals season was seen to start with, and for nothing else: a new
    term, a mark that never comes out, or a season first noticed after it ended must still ring."""
    from uninotifier import finals

    old = {"days": {"wed": [{"course": "Course A", "start": "18:00", "end": "19:00"}]}}
    new = {"days": {"mon": [{"course": "Course B", "start": "10:00", "end": "11:30"}]}}
    now = datetime(2027, 2, 14, 9, 0)
    keep = (finals.load, finals.active, finals.TERM_END_FILE)
    state, on = {"complete": False, "published": 0}, {"v": False}
    with tempfile.TemporaryDirectory() as tmp:
        finals.load, finals.active = (lambda: dict(state)), (lambda when, st, sch: on["v"])

        def fresh(name):
            finals.TERM_END_FILE = Path(tmp) / f"{name}.json"
        try:
            fresh("seen")
            assert not finals.alerts_off(now, old), "an ordinary week"
            on["v"] = True
            assert finals.alerts_off(now, old), "the finals season"
            assert not finals.alerts_off(now, new), "another timetable rings, even during the season"
            on["v"], state["published"] = False, 5
            assert finals.alerts_off(now, old) and not finals.alerts_off(now, new), "a mark that never comes out"
            state["complete"] = True
            assert finals.alerts_off(now, old) and not finals.alerts_off(now, new), "every mark out"

            fresh("marks-out-before")
            assert not finals.alerts_off(now, new) and finals.lectures_off(now, new) == "done", "nothing was kept"
            fresh("half-out-before")
            state["complete"] = False
            assert not finals.alerts_off(now, new) and finals.lectures_off(now, new) == "exams", "begun unseen"
        finally:
            finals.load, finals.active, finals.TERM_END_FILE = keep


def test_no_lecture_alert_once_the_lectures_are_over():
    """In the finals season, and after every final while the timetable is still that term's, Today shows no lectures:
    the phone must not ring for one either (it did, every week of the break)."""
    from uninotifier import feed, finals

    keep = (lectures.notifier.send_message, lectures.CLAIM_DIR, feed.record, finals.alerts_off)
    sent, off = [], {"v": False}
    with tempfile.TemporaryDirectory() as tmp:
        lectures.CLAIM_DIR = Path(tmp) / "claims"
        lectures.notifier.send_message = lambda text, picture=None: sent.append(text) or True
        feed.record = lambda *a, **k: True
        finals.alerts_off = lambda now, sched: off["v"]
        try:
            off["v"] = True
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 0 and sent == []
            off["v"] = False
            assert lectures.send_due(datetime(2026, 10, 14, 18, 0)) == 1, "a term with lectures"
        finally:
            lectures.notifier.send_message, lectures.CLAIM_DIR, feed.record, finals.alerts_off = keep


def test_saying_the_lectures_are_over_stops_the_alerts_until_the_next_term():
    """"I have finished my lectures": no alert until the next term starts or the timetable changes, whichever comes
    first, and none of it outlives "turn back on"."""
    from uninotifier import finals, lectures_end

    old = {"semester": "First 2026", "days": {"wed": [{"course": "Course A", "start": "19:00", "end": "20:30"}]}}
    new = {"semester": "Second 2026", "days": {"mon": [{"course": "Course B", "start": "10:00", "end": "11:30"}]}}
    keep = (lectures_end.STATE_FILE, finals.alerts_off)
    finals.alerts_off = lambda now, sched: False
    with tempfile.TemporaryDirectory() as tmp:
        lectures_end.STATE_FILE = Path(tmp) / "lectures_end.json"
        try:
            now = datetime(2027, 1, 2, 16, 0)
            old["days"]["wed"][0].update(mode="Online", course_ar="مادة")
            assert not lectures_end.ended(now, old) and lectures_end.asking(now, old)
            lectures_end.stop(now, old)
            assert lectures_end.ended(now, old) and not lectures_end.asking(now, old)
            assert lectures_end.ended(datetime(2027, 2, 14, 23, 0), old)
            assert not lectures_end.ended(datetime(2027, 2, 15, 0, 0), old), "the next term starts: they ring again"
            assert not lectures_end.ended(now, new), "another timetable rings at once"
            renamed = {"semester": "Renamed", "days": {"wed": [{**old["days"]["wed"][0], "course": "Another Spelling"}]}}
            assert lectures_end.ended(now, renamed), "Moodle renaming in a break undoes nothing"
            assert not lectures_end.stopped_day(date(2027, 1, 2), now, old), "the day you said it is still asked about"
            assert lectures_end.stopped_day(date(2027, 1, 6), datetime(2027, 1, 6, 22, 0), old)
            lectures_end.resume(now)
            assert not lectures_end.ended(now, old) and not lectures_end.asking(now, old), "not asked again at once"
            assert lectures_end.asking(now + timedelta(days=8), old)
            assert [lectures_end.next_term(date(2027, m, d)) for m, d in ((2, 15), (6, 20), (12, 30))] == [
                date(2027, 7, 1), date(2027, 7, 1), date(2028, 2, 15)]
        finally:
            lectures_end.STATE_FILE, finals.alerts_off = keep


def test_the_end_of_the_lectures_is_asked_only_when_a_term_ends():
    """Asked in the last weeks of a term, never in the middle, never without lectures or once they are quiet; the one
    notification goes out once, in the afternoon, and is tried again if it could not be sent."""
    from uninotifier import feed, finals, lectures_end

    sched = {"days": {"wed": [{"course": "Course A", "start": "19:00", "end": "20:30", "mode": "Online"}]}}
    keep = (lectures_end.STATE_FILE, finals.alerts_off, lectures.notifier.send_message, lectures.CLAIM_DIR,
            feed.record, schedule.load_schedule)
    sent, works, quiet = [], {"v": False}, {"v": False}
    finals.alerts_off = lambda now, s: quiet["v"]
    schedule.load_schedule = lambda: dict(sched)
    feed.record = lambda *a, **k: True
    lectures.notifier.send_message = lambda text, picture=None: works["v"] and (sent.append(text) or True)
    with tempfile.TemporaryDirectory() as tmp:
        lectures_end.STATE_FILE = Path(tmp) / "lectures_end.json"
        lectures.CLAIM_DIR = Path(tmp) / "claims"
        try:
            for day, yes in ((date(2026, 11, 15), False), (date(2026, 12, 26), False), (date(2026, 12, 27), True),
                             (date(2027, 2, 14), True), (date(2027, 3, 1), False), (date(2027, 6, 1), True),
                             (date(2027, 8, 25), True)):
                assert lectures_end.asking(datetime.combine(day, datetime.min.time()), sched) is yes, day
            afternoon = datetime(2026, 12, 29, 16, 0)
            assert not lectures_end.asking(afternoon, {"days": {}}), "no lectures"
            campus = {"days": {"wed": [{"course": "Course A", "start": "08:00", "end": "09:30", "mode": "In-Person"}]}}
            assert not lectures_end.asking(afternoon, campus), "nothing of it is ever announced"
            lectures_end.STATE_FILE.write_text('{"later": "soon"}', encoding="utf-8")
            assert lectures_end.asking(afternoon, sched), "a hand-edited file breaks nothing"
            quiet["v"] = True
            assert not lectures_end.asking(afternoon, sched), "already quiet"
            quiet["v"] = False
            assert lectures.send_due(datetime(2026, 12, 29, 9, 0)) == 0, "not in the morning"
            assert lectures.send_due(afternoon) == 0, "could not be sent"
            works["v"] = True
            assert lectures.send_due(afternoon) == 1 and sent[0].startswith("*Finished your lectures?*")
            assert lectures.send_due(afternoon + timedelta(days=3)) == 0, "once a term"
        finally:
            (lectures_end.STATE_FILE, finals.alerts_off, lectures.notifier.send_message, lectures.CLAIM_DIR,
             feed.record, schedule.load_schedule) = keep


def test_no_attendance_question_once_the_lectures_are_quiet():
    from uninotifier import attendance, feed, finals, lectures_end
    from uninotifier.bot import attendance_flow

    keep = (attendance.due, attendance.mark_asked, attendance_flow.question, attendance_flow.notifier.send_message,
            feed.record, finals.alerts_off, lectures_end.stopped_day)
    asked, quiet, said = [], {"v": False}, {"v": False}
    attendance.due = lambda now=None: date(2027, 1, 6)
    attendance.mark_asked = lambda day, now=None: None
    attendance_flow.question = lambda day: "*Attendance*"
    attendance_flow.notifier.send_message = lambda text, picture=None: asked.append(text) or True
    feed.record = lambda *a, **k: True
    finals.alerts_off = lambda now, sched: quiet["v"]
    lectures_end.stopped_day = lambda day, now, sched: said["v"]
    try:
        for flag in (quiet, said):
            flag["v"] = True
            assert not attendance_flow.tick(datetime(2027, 1, 6, 22, 0)) and asked == []
            flag["v"] = False
    finally:
        (attendance.due, attendance.mark_asked, attendance_flow.question, attendance_flow.notifier.send_message,
         feed.record, finals.alerts_off, lectures_end.stopped_day) = keep


def test_a_lecture_is_laid_out_the_same_in_every_alert():
    """A lecture alert's lines: the hour (its AM/PM said once when both ends share it), the kind of session, and
    its room hanging from it — none for an online session. A course the portal words differently is still found."""
    from uninotifier import timetable

    def lec(course, start, end, mode="In-Person", label="In-Person Lecture", place=None):
        d = {"start": start, "end": end, "course": course, "course_ar": course, "section": "01", "mode": mode, "label": label}
        if place:
            d["place"] = place
        return d

    days = {"sun": [lec("Early Course", "09:30", "11:00", place="Room 1")],
            "wed": [lec("Odd Times", "08:00", "09:00")]}
    keep = schedule.load_schedule
    schedule.load_schedule = lambda: {"days": days, "semester": "S"}
    schedule._arabic_to_english.cache_clear()
    try:
        # the portal words a name differently from the timetable: the same words in another order are the same course
        assert schedule.canonical_course("Course Early") == "Early Course"
        assert schedule.canonical_course("The Times of Odd") == "Odd Times"
        assert schedule.canonical_course("Course") == "Course", "some of the words is not the course"
    finally:
        schedule.load_schedule = keep
        schedule._arabic_to_english.cache_clear()

    N = "\u00a0"
    assert timetable.time_range({"start": "09:30", "end": "11:00"}) == "9:30–11:00 AM"
    assert timetable.time_range({"start": "11:00", "end": "12:30"}) == "11:00 AM–12:30 PM"
    assert timetable.time_range({"start": "12:30", "end": "14:00"}) == "12:30–2:00 PM"
    one = lec("Arabic Communication Skills", "19:00", "20:30", mode="Online", label="Online Lecture", place="Hall 3")
    assert timetable.lecture_lines(one) == ["7:00–8:30 PM", N * 3 + "└ Online"], "online: no room, even if one is listed"
    live = lec("Big Data", "09:00", "10:00", place="Building 5, Room 2147")
    assert timetable.lecture_lines(live) == ["9:00–10:00 AM", N * 3 + "└ In-Person", N * 5 + "└ Room 2147"]
    assert timetable.lecture_lines(lec("Big Data", "08:00", "10:00", label="Lab")) == ["8:00–10:00 AM", N * 3 + "└ Lab"]
    sched = {"lecture_reminder_minutes": 60, "remind_modes": ["Online"], "days": {"wed": [{**one, "section": "31"}]}}
    wed = datetime(2026, 10, 21, 18, 30)                      # a Wednesday, half an hour before the hour
    by_kind = {kind: text for _, kind, text, _ in schedule.due_messages(sched, wed)}
    assert by_kind["pre"].endswith("\n7:00–8:30 PM\n" + N * 3 + "└ Online"), by_kind["pre"]
    assert schedule.due_messages(sched, datetime(2026, 10, 21, 8, 0)) == [], "nothing is sent in the morning: only the lecture's own reminders"
    start = {kind: text for _, kind, text, _ in schedule.due_messages(sched, datetime(2026, 10, 21, 19, 2))}["start"]
    assert start.startswith("*Lecture starting now:*") and "\n7:00–8:30 PM\n" in start
    assert "──" not in start and _legacy_markdown_ok(start)


def test_rooms_are_always_short():
    """A location is "Room <number>" and nothing more — no building or faculty name, no block prefix —
    and a session that is not in a room (Activity, Online) has none, so a location line can never wrap."""
    from uninotifier import timetable
    N = "\u00a0"
    for raw, short in (("Building 5, Room 2147", "Room 2147"), ("Building 5, Room 2135", "Room 2135"),
                       ("Engineering College, Room 32123", "Room 32123"), ("Room 60-2104", "Room 2104"),
                       ("Room 449", "Room 449"), ("room 2147", "Room 2147"), ("Faculty of IT Room 12-345", "Room 345"),
                       ("Room A-12", "Room A-12"), ("Hall 3", "Hall 3"), ("  ", ""), (None, ""), ("", ""),
                       # the portal's own room texts: a letter of the room's own stays, the block prefix goes
                       ("Room 60-م9104", "Room م9104"), ("Room م9135", "Room م9135"), ("Room 60", "Room 60")):
        assert timetable.room(raw) == short, (raw, timetable.room(raw))

    def lec(mode, place):
        return {"start": "09:30", "end": "11:00", "course": "X", "course_ar": "x", "section": "01", "mode": mode,
                "label": mode, "place": place}
    for mode in ("Activity", "Online"):
        lines = timetable.lecture_lines(lec(mode, "Building 5, Room 2147")) + timetable.lecture_lines(lec(mode, "Room 60-2104"))
        assert not any("Room" in line for line in lines), (mode, lines)
    # in a room: the room hangs from the kind of session, in the one format
    lines = timetable.lecture_lines(lec("In-Person", "Room 60-2104"))
    assert lines == ["9:30–11:00 AM", N * 3 + "└ In-Person", N * 5 + "└ Room 2104"], lines

    # the schedule: every room is already in that form, nothing remote has one, and a lecture alert shows
    # nothing but "Room <number>"
    import json
    schedule_data = json.loads(paths.SCHEDULE_FILE.read_text(encoding="utf-8"))
    for day, entries in schedule_data["days"].items():
        for item in entries:
            assert timetable.room(item.get("place")) == item.get("place", ""), (day, item["course"], item.get("place"))
            assert not (item["mode"] in timetable.REMOTE_MODES and item.get("place")), (day, item["course"])
    text = "\n".join(line for entries in schedule_data["days"].values() for item in entries
                     for line in timetable.lecture_lines(item))
    places = [line.strip(N + " ") for line in text.splitlines() if "Room" in line]
    assert places and all(re.fullmatch("└ Room \\d+", p) for p in places), places
    assert "Building" not in text and "College" not in text and "60-2104" not in text and max(len(p) for p in places) <= 16


def test_teams_meeting_and_attendance_items():
    """teamscheduler and attendance are no longer "Unclassified": a Teams meeting comes
    with its details, and Open joins it (its link also feeds the lecture reminders);
    attendance with the next session, and Open is its page, to check in. A dry-run
    check-in finds the open session and plans the POST without sending it."""
    from uninotifier import activities
    monitor = _package("uninotifier.monitor")

    course = "20261-الاتصال والتواصل باللغة العربية-ش31-3-ك"
    teams = {"name": "رابط الدخول إلى المحاضرة", "type": "teamscheduler", "course": course, "cmid": "76459",
             "url": "https://elearning.zuj.edu.jo/mod/teamscheduler/view.php?id=76459", "section": "روابط هامة ورئيسية"}
    attend = {**teams, "name": "الحضور", "type": "attendance", "cmid": "75482",
              "url": "https://elearning.zuj.edu.jo/mod/attendance/view.php?id=75482",
              "_body": "<p>الرجاء تأكيد الحضور بالدخول إلى هذا الرابط .</p>"}
    assert media.classify(teams) == "meeting" and media.classify(attend) == "attendance"

    meeting = activities.parse_meeting(TEAMS_PAGE)
    assert meeting["url"].startswith("https://teams.microsoft.com/l/meetup-join/19%3ameeting_ABC")
    assert ("Repeat on", "Monday, Wednesday") in meeting["details"] and len(meeting["details"]) == 4
    assert activities.parse_meeting("<html><body>nothing</body></html>") == {"url": None, "details": []}

    sessions = activities.parse_sessions(ATTENDANCE_PAGE)
    assert [s["date"] for s in sessions] == ["Mon 12 Oct 2026", "Wed 14 Oct 2026", "Mon 19 Oct 2026"]
    assert sessions[0]["start"] == datetime(2026, 10, 12, 19, 0) and sessions[0]["status"] == "Present"
    nxt = activities.next_session(sessions, datetime(2026, 10, 13, 9, 0))
    assert nxt["date"] == "Wed 14 Oct 2026"
    assert activities.next_session(sessions, datetime(2026, 10, 14, 20, 0))["date"] == "Wed 14 Oct 2026", "in progress"
    self_marking = next(s for s in sessions if s["submit_url"])
    assert self_marking["submit_url"].endswith("sessid=55&sesskey=SECRET")

    # the messages: no raw URL (Open carries it); nothing leaks the session key
    text = media.build_meeting_message(teams, meeting)
    assert text.startswith("*New Online Lecture*") and "meeting in Teams" in text
    assert "*Repeat on:* Monday, Wednesday" in text and "teams.microsoft.com" not in text
    text = media.build_attendance_message(attend, sessions, datetime(2026, 10, 13, 9, 0))
    assert text.startswith("*Attendance Check-in*") and text.splitlines()[2].startswith("*"), text
    assert "Next session:* Wed 14 Oct 2026 · 7PM - 8:30PM" in text and "SECRET" not in text
    for t in (text, media.build_meeting_message(teams, meeting), media.build_meeting_message(teams, None)):
        assert _legacy_markdown_ok(t), t

    # the monitor: reads the page, keeps the join link as the item's target, sends the right message
    class Ctx:
        def __init__(self):
            self.request = self

        def get(self, url, timeout=None, max_redirects=None):
            class R:
                ok, status = True, 200

                def text(self_inner):
                    return TEAMS_PAGE if "teamscheduler" in url else ATTENDANCE_PAGE
            return R()
    art = monitor.process_item(Ctx(), "s", teams)
    assert art["kind"] == "meeting" and art["target"] == meeting["url"] and not monitor.needs_screenshot(art)
    art2 = monitor.process_item(Ctx(), "s", attend)
    assert art2["kind"] == "attendance" and len(art2["sessions"]) == 3 and not monitor.needs_screenshot(art2)
    sent = []
    orig = monitor.deliver
    monitor.deliver = lambda header, body="", url=None, shots=(), app=None: sent.append((header, body, url)) or True
    try:
        assert monitor.notify_new_item(teams, None, art) and monitor.notify_new_item(attend, None, art2)
        assert monitor.notify_new_item(teams, None, {**art, "meeting": None})
    finally:
        monitor.deliver = orig
    assert sent[0][0].startswith("*New Online Lecture*") and sent[0][2] == meeting["url"], "Open: the meeting itself"
    assert sent[1][0].startswith("*Attendance Check-in*") and sent[1][2] == attend["url"], "Open: the attendance page, to check in"
    assert sent[2][2] == teams["url"], "no link read: Open is the activity's page"
    assert "الرجاء تأكيد الحضور" in sent[1][1], "the instructor's note follows as the body"

    # a dry-run check-in plans the POST for "Present" and sends nothing (the real one: test_automatic_check_in)
    posted = []

    class Http:
        def get(self, url, timeout=None):
            class R:
                ok, status = True, 200

                def text(self_inner):
                    return CHECK_IN_PAGE
            return R()

        def post(self, url, data=None, headers=None):
            posted.append((url, data))
    result = activities.check_in(Http(), next(s for s in sessions if s["submit_url"]))
    assert result["reason"] == "dry run" and result["plan"]["url"].endswith("/mod/attendance/attendance.php")
    assert result["plan"]["data"] == {"sessid": "55", "sesskey": "SECRET", "status": "101",
                                      "submitbutton": "Save changes"}, result["plan"]
    assert posted == [], "a dry run sends nothing"
    assert activities.check_in(Http(), sessions[0])["reason"] == "check-in is not open for this session"
    assert sessions[2]["end"] == datetime(2026, 10, 19, 20, 30) and not activities.recorded(sessions[2])
    assert activities.recorded(sessions[0]) and not activities.recorded(sessions[1]), "a link is not a status"


def test_which_online_course_can_be_checked_in_is_said_up_front():
    """Before a lecture is missed, the student learns for every online course whether the check-in can work:
    online sessions listed; no attendance activity (attendance is taken another way); an attendance
    activity without one online session; no session listed yet."""
    from datetime import datetime
    from uninotifier import checkin

    sched = {"days": {"wed": [{"start": "19:00", "end": "20:30", "course": c, "course_ar": "x", "section": "01",
                               "mode": "Online"} for c in ("Arabic", "Ethics", "History", "Statistics")],
                      "mon": [{"start": "19:00", "end": "20:30", "course": "History", "course_ar": "x", "section": "01",
                               "mode": "Activity"}]}}
    url = "https://x/mod/attendance/view.php?id={}"
    cache = {"read": 1.0, "activities": [
        {"cmid": "1", "course": "Arabic", "name": "Attendance", "url": url.format(1), "marked": False,
         "sessions": [{"start": "2026-11-04T19:00:00", "end": None}, {"start": "2026-11-18T19:00:00", "end": None}]},
        {"cmid": "3", "course": "History", "name": "Attendance", "url": url.format(3), "marked": False,
         "sessions": [{"start": "2026-11-02T19:00:00", "end": None}]},                     # a Monday: an activity day
        {"cmid": "4", "course": "Statistics", "name": "Attendance", "url": url.format(4), "marked": False, "sessions": []}]}
    states = checkin.readiness(cache, sched, {}, datetime(2026, 11, 10, 12, 0))
    assert [(s["course"], s["state"], s["sessions"]) for s in states] == [
        ("Arabic", "ready", 1), ("Ethics", "no_activity", 0), ("History", "no_online", 0), ("Statistics", "no_sessions", 0)]
    late = checkin.readiness(cache, sched, {}, datetime(2026, 12, 30, 12, 0))
    assert late[0]["state"] == "ready" and late[0]["sessions"] == 0, "the end of a term is no news: the state stays"
    text = checkin.readiness_message(states)
    for line in ("*Arabic* — I check you in to its online sessions (1 ahead).",
                 "*Ethics* — no attendance activity on Moodle", "*History* — its attendance page has no online session",
                 "*Statistics* — its attendance page lists no session yet", "password or a QR code"):
        assert line in text, line
    assert _legacy_markdown_ok(text)
    none = checkin.readiness_message([])
    assert "no online course this term" in none and "QR" not in none

    # told once per change of a state, after the pages were read, by one process only
    sent = []
    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-ready-"))
    keep = (checkin.TOLD_FILE, checkin._load_content, notifier.send_message, daily.CLAIM_DIR)
    checkin.TOLD_FILE, checkin._load_content, daily.CLAIM_DIR = tmp / "told.json", lambda: {}, tmp / "claims"
    notifier.send_message = lambda text, picture=None: sent.append(text) or True
    try:
        now = datetime(2026, 11, 10, 12, 0)
        assert not checkin.tell_readiness({"read": 0, "activities": []}, sched, now), "nothing read yet: nothing guessed"
        assert checkin.tell_readiness(cache, sched, now) and len(sent) == 1
        assert not checkin.tell_readiness(cache, sched, now) and len(sent) == 1
        cache["activities"][2]["sessions"] = [{"start": "2026-11-11T19:00:00", "end": None}]    # sessions were added
        assert checkin.tell_readiness(cache, sched, now) and len(sent) == 2 and "*Statistics* \u2014 I check you in" in sent[-1]
    finally:
        checkin.TOLD_FILE, checkin._load_content, notifier.send_message, daily.CLAIM_DIR = keep
        shutil.rmtree(tmp, ignore_errors=True)


def test_automatic_check_in():
    """Online lectures check themselves in: during each session the attendance page is read
    every minute; when check-in opens, Present + Save changes; then Moodle itself must show it
    — with a screenshot of your row. When it cannot be done (a password, no Present choice,
    Moodle does not record it, the session cannot be read for 10 minutes) — check in by
    hand, why, the page, its link; and follows once you did. A lecture whose check-in never
    opened ends with a silent (in Updates, the phone not told). Only online days (ك) — never in person (و, م) nor an activity
    day (ن), whatever opens there. Off unless "auto_check_in" is true."""
    from datetime import datetime
    from uninotifier import activities, checkin, feed, probe, schedule

    # the form: the right one of two, Present even with its time limit, never Cancel
    form = activities.read_form(_check_in_form(), "https://elearning.zuj.edu.jo/mod/attendance/attendance.php?sessid=55")
    assert form.action == "https://elearning.zuj.edu.jo/mod/attendance/attendance.php" and not form.password
    assert list(form.choices) == ["Present (Available for 10 minutes)", "Late", "Absent"]
    assert "cancel" not in form.fields and form.fields["submitbutton"] == "Save changes" and "q" not in form.fields
    assert activities.read_form(_check_in_form(("حاضر", "غائب")), "x").choices["حاضر"] == ("status", "101")
    assert activities.read_form(_check_in_form(extra='<input type="text" name="studentpassword" id="id_studentpassword">'),
                                "x").password, "a session password is a text field on Moodle"
    assert activities.read_form(_check_in_form(()), "x").choices == {}, "a session that sets the status itself"
    assert activities.read_form("<html><body><form><input name='q'></form></body></html>", "x") is None

    sched = {"auto_check_in": True, "days": {
        "wed": [{"start": "19:00", "end": "20:30", "course": "Big Data", "course_ar": "البيانات الضخمة",
                 "section": "01", "mode": "Online"}],
        "mon": [{"start": "19:00", "end": "20:30", "course": "Big Data", "course_ar": "البيانات الضخمة",
                 "section": "01", "mode": "Activity"}],
        "sun": [{"start": "09:30", "end": "11:00", "course": "Databases", "course_ar": "قواعد البيانات",
                 "section": "01", "mode": "In-Person"}]}}
    assert schedule.validate({**sched, "auto_check_in": "yes"}) == ['"auto_check_in" must be true or false']
    assert schedule.validate(sched) == [], schedule.validate(sched)
    assert checkin.covers("Big Data", sched, {}) and not checkin.covers("Databases", sched, {})
    assert not checkin.covers("Big Data", {**sched, "auto_check_in": False}, {})
    # Moodle says which courses are online by itself: ZUJ's mark at the end of the name (ك), or a Teams meeting
    marked = {"a": {"type": "attendance", "course": "20261-الاتصال والتواصل باللغة العربية-ش12-3-ك"},
              "b": {"type": "attendance", "course": "20261-الاتصال والتواصل باللغة الإنجليزية-ش15-3-و"},
              "c": {"type": "attendance", "course": "20261-Databases-AllSec-3-F"},
              "d": {"type": "teamscheduler", "course": "20261-Statistics-AllSec-3-"},
              "e": {"type": "attendance", "course": "20261-Numerical Analysis(1)-AllSec-3-"}}
    arabic, statistics = (media.clean_course_name(marked[k]["course"]) for k in "ad")
    assert checkin.online_courses({"days": {}}, marked) == {arabic, statistics}, "no timetable needed"
    assert checkin.covers(arabic, {"auto_check_in": True, "days": {}}, marked)

    # ZUJ's codes: the day letter, then that day's mode in brackets
    assert schedule.parse_codes("[ 19:00_20:30 ] ن (ن) ر (ك)") == [
        {"day": "mon", "start": "19:00", "end": "20:30", "mode": "Activity"},
        {"day": "wed", "start": "19:00", "end": "20:30", "mode": "Online"}]
    assert [s["mode"] for s in schedule.parse_codes("[ 12:30_14:00 ] ح (م) ث (ن) · [ 16:00_18:00 ] س (و)")] == \
        ["Blended", "Activity", "In-Person"] and schedule.parse_codes("الحضور") == []

    # which day is an online lecture: the activity's own codes, then the timetable, then the course's ك
    mon, wed = datetime(2026, 11, 2, 19, 0), datetime(2026, 11, 4, 19, 0)
    ar = {"course": arabic, "name": "الحضور", "marked": True}
    assert checkin.day_mode(ar, mon, {"days": {}}) == "Online", "ك and nothing else known: every session"
    listed = {"days": {"mon": [{"start": "19:00", "course": arabic, "mode": "Activity"}],
                       "wed": [{"start": "19:00", "course": arabic, "mode": "Online"}]}}
    assert checkin.day_mode(ar, mon, listed) == "Activity" and checkin.day_mode(ar, wed, listed) == "Online"
    coded = {"course": "Databases", "name": "Attendance- SEC- 2 - [ 19:00_20:30 ] ن (و) ر (ك)", "marked": False}
    assert checkin.online_session(coded, wed, listed) and not checkin.online_session(coded, mon, listed)
    assert checkin.day_mode({**ar, "name": "[ 19:00_20:30 ] ن (ن) ر (ن)"}, wed, listed) == "Activity", \
        "the activity's own codes come first"
    assert checkin.day_mode({"course": "Databases", "name": "Attendance", "marked": False}, wed, listed) is None
    assert [a["cmid"] for a in checkin.watched({"days": {}}, {
        "x": {"type": "attendance", "course": "20261-Databases-AllSec-3-F", "cmid": "9", "url": "u",
              "name": "[ 09:30_11:00 ] ن (و) ر (ك)"},
        "y": {"type": "attendance", "course": "20261-Databases-AllSec-3-F", "cmid": "8", "url": "u",
              "name": "[ 09:30_11:00 ] ن (و) ر (و)"}})] == ["9"], "an online day in the name is enough"

    view = "https://elearning.zuj.edu.jo/mod/attendance/view.php?id=4242"
    content = {"5302-4242": {"type": "attendance", "course": "20261-Big Data-AllSec-3-", "name": "Attendance",
                             "url": view, "cmid": "4242"},
               "5296-77": {"type": "attendance", "course": "20261-Databases-AllSec-3-F", "name": "Attendance",
                           "url": "https://elearning.zuj.edu.jo/mod/attendance/view.php?id=77", "cmid": "77"}}
    # the sessions: date -> [status cell, remarks, form behind the link, what a POST does]
    days = {"Wed 4 Nov 2026": ["?", "", _check_in_form(), "records"],
            "Wed 11 Nov 2026": ["?", "", _check_in_form(extra='<input type="text" name="studentpassword">'), "records"],
            "Wed 18 Nov 2026": ["?", "", _check_in_form(), "ignores"],
            "Mon 23 Nov 2026": ["?", "", _check_in_form(), "records"],
            "Wed 25 Nov 2026": ["?", "", "", ""],
            "Wed 2 Dec 2026": ["?", "", "", ""]}
    sessid = {d: 60 + n for n, d in enumerate(days)}
    moodle = {"expired": False, "gets": [], "posts": []}

    def open_check_in(day):
        days[day][0] = (f'<a href="https://elearning.zuj.edu.jo/mod/attendance/attendance.php?sessid={sessid[day]}'
                        f'&amp;sesskey=SECRETKEY1">Submit attendance</a>')

    def page():
        rows = "".join(f'<tr><td class="datecol cell c0"><nobr>{d}</nobr> <nobr>7PM - 8:30PM</nobr></td>'
                       f'<td class="desccol cell c1">Regular class session</td><td class="statuscol cell c2">{v[0]}'
                       f'</td><td class="pointscol cell c3">? / 2</td><td class="remarkscol cell c4">{v[1]}</td></tr>'
                       for d, v in days.items())
        return (f'<html><body><div role="main"><table class="generaltable attwidth"><tbody>{rows}</tbody></table>'
                f'</div></body></html>')

    class R:
        def __init__(self, text, url, status=200):
            self._text, self.url, self.status, self.ok = text, url, status, 200 <= status < 300

        def text(self):
            return self._text

    class Http:
        def get(self, url, timeout=None, max_redirects=None):
            moodle["gets"].append(url)
            if moodle["expired"]:
                return R("<html>log in</html>", "https://elearning.zuj.edu.jo/login/index.php")
            if "view.php" in url:
                assert url == view + "&view=5", "always every session (Moodle remembers the last view)"
                return R(page(), url)
            day = next(d for d, n in sessid.items() if f"sessid={n}&" in url)
            return R(days[day][2], url)

        def post(self, url, data=None, headers=None):
            moodle["posts"].append(data)
            day = next(d for d, n in sessid.items() if n == int(data["sessid"]) or d == current["day"])
            if days[day][3] == "records" and data.get("status") == "101" and "cancel" not in data:
                days[day][:2] = ["Present", "Self-recorded"]
            return R(page(), view)

    current = {"day": None}
    sent, told, shots, launched = [], [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        keep = (checkin.STATE_FILE, checkin.CACHE_FILE, checkin.PAGES_DIR, checkin._http, checkin.screenshot,
                daily.CLAIM_DIR, schedule.load_schedule, notifier.send_message, feed.record,
                probe.launch_check, probe.MONITOR_LOCK)
        checkin.STATE_FILE, checkin.CACHE_FILE, checkin.PAGES_DIR = tmp / "saved.json", tmp / "checkin.json", tmp / "pages"
        checkin.STATE_FILE.write_text(json.dumps({"content": content}), encoding="utf-8")
        checkin._http = lambda: Http()
        checkin.screenshot = lambda url, want=None: shots.append((url, want)) or b"PNG"
        daily.CLAIM_DIR, probe.MONITOR_LOCK = tmp / "claims", tmp / "monitor.lock"
        schedule.load_schedule = lambda: sched
        notifier.send_message = lambda text, picture=None: told.append((text, picture)) or True

        def record(kind, text, url=None, extra=None):       # a check-in message, as the app keeps it: (picture?, words, Open, silent)
            picture = next((p for t, p in reversed(told) if t == text), None)
            sent.append(("png" if picture else "text", text, url, bool((extra or {}).get("silent"))))
            return True
        feed.record = record
        probe.launch_check = lambda: launched.append(1)
        try:
            watch = checkin.Watch()

            def tick(day, hh, mm, ss=0):
                current["day"] = day
                checkin.tick(watch, datetime.strptime(f"{day} {hh}:{mm}:{ss}", "%a %d %b %Y %H:%M:%S"))

            # off: nothing is read at all
            schedule.load_schedule = lambda: {**sched, "auto_check_in": False}
            tick("Wed 4 Nov 2026", 19, 5)
            assert moodle["gets"] == [] and not checkin.CACHE_FILE.exists()
            schedule.load_schedule = lambda: sched

            # the sessions are read once: only the online course's attendance is watched
            tick("Wed 4 Nov 2026", 18, 40)
            cache = json.loads(checkin.CACHE_FILE.read_text(encoding="utf-8"))
            assert [a["cmid"] for a in cache["activities"]] == ["4242"] and len(cache["activities"][0]["sessions"]) == 6
            assert cache["activities"][0]["sessions"][0] == {"start": "2026-11-04T19:00:00", "end": "2026-11-04T20:30:00"}
            # said up front, once the attendance page was read: which online course is checked in, and why not
            assert len(told) == 1 and told[0][0].startswith("*Auto Check-In — Your Online Courses*"), told
            assert "*Big Data* — I check you in to its online sessions (" in told[0][0], told[0][0]
            assert _legacy_markdown_ok(told[0][0])
            tick("Wed 4 Nov 2026", 18, 41)
            assert len(told) == 1, "nothing changed: not told again"
            sent.clear()
            assert len(moodle["gets"]) == 1 and sent == [], "18:40 is before the watch (10 min early)"

            # during the session: read every minute; check-in opens -> Present, Save changes, recorded
            tick("Wed 4 Nov 2026", 18, 55)
            tick("Wed 4 Nov 2026", 18, 55, 30)
            assert len(moodle["gets"]) == 2 and sent == [], "one read a minute, nothing open yet"
            open_check_in("Wed 4 Nov 2026")
            tick("Wed 4 Nov 2026", 19, 2)
            assert moodle["posts"] == [{"sessid": "55", "sesskey": "SECRETKEY1", "_qf__mod_attendance\\form\\studentattendance": "1",
                                        "mform_isexpanded_id_session": "1", "submitbutton": "Save changes",
                                        "status": "101"}], moodle["posts"]
            kind, text, url, _ = sent[-1]
            assert kind == "png" and text.startswith("*Checked In — Attendance Recorded*"), text
            assert "Big Data" in text and "Wed 4 Nov 2026 · 7PM - 8:30PM" in text
            assert "*Status:* Present · Self-recorded" in text and "I checked you in at" in text and _legacy_markdown_ok(text)
            assert url == view and "SECRETKEY1" not in text, "Open: the attendance page"
            assert shots == [(view + "&view=5", "Wed 4 Nov 2026 7PM - 8:30PM")], "a screenshot of your row"
            kept = list(checkin.PAGES_DIR.glob("*.html"))
            assert len(kept) == 1 and "SECRETKEY1" not in kept[0].read_text(encoding="utf-8"), "kept, without the key"
            reads = len(moodle["gets"])
            tick("Wed 4 Nov 2026", 19, 10)
            assert len(moodle["gets"]) == reads and len(sent) == 1, "done: the session is not read again"

            # a password: never submitted, told at once with the page; once you checked in yourself
            open_check_in("Wed 11 Nov 2026")
            tick("Wed 11 Nov 2026", 19, 1)
            kind, text, url, _ = sent[-1]
            assert text.startswith("*Check In by Hand — Auto Check-in Failed*") and "password or a QR code" in text, text
            assert url == view and _legacy_markdown_ok(text), "Open: the attendance page, to check in by hand"
            assert shots[-1] == (days["Wed 11 Nov 2026"][0].split('"')[1].replace("&amp;", "&"), None), "the form it saw"
            assert len(moodle["posts"]) == 1, "nothing was posted"
            tick("Wed 11 Nov 2026", 19, 3)
            assert len(sent) == 2 and not any(f"sessid={sessid['Wed 11 Nov 2026']}" in u for u in moodle["gets"][-1:]), \
                "one alert; the form is not tried again — only watched"
            days["Wed 11 Nov 2026"][:2] = ["Present", "Self-recorded"]
            tick("Wed 11 Nov 2026", 19, 5)
            assert sent[-1][1].startswith("*Checked In") and "Moodle shows you as checked in." in sent[-1][1]

            # Moodle takes the form but does not record it
            open_check_in("Wed 18 Nov 2026")
            tick("Wed 18 Nov 2026", 19, 1)
            assert "still does not show you as checked in" in sent[-1][1] and len(moodle["posts"]) == 2
            assert shots[-1] == (view + "&view=5", "Wed 18 Nov 2026 7PM - 8:30PM")

            # an activity day (ن): never touched, even when check-in opens there
            before, reads = len(sent), len(moodle["gets"])
            open_check_in("Mon 23 Nov 2026")
            tick("Mon 23 Nov 2026", 19, 5)
            tick("Mon 23 Nov 2026", 21, 5)
            assert len(sent) == before and len(moodle["posts"]) == 2, "no check-in, no message"
            assert all("view.php" in u for u in moodle["gets"][reads:]), "its form is never even opened"

            # an online lecture whose check-in never opened: silently, once
            tick("Wed 25 Nov 2026", 21, 5)
            tick("Wed 25 Nov 2026", 21, 30)
            kind, text, url, silent = sent[-1]
            assert len(sent) == before + 1 and text.startswith("*No Check-in Opened*") and silent, sent[-1]
            assert _legacy_markdown_ok(text) and url == view and not any(t == text for t, _ in told), \
                "kept in Updates only: never handed on to the phone"

            # the saved session has expired: a check signs in again; told after 10 minutes, once
            moodle["expired"] = True
            before = len(sent)
            tick("Wed 2 Dec 2026", 18, 55)
            tick("Wed 2 Dec 2026", 19, 0)
            assert launched == [1] and len(sent) == before, "one sign-in started; not told yet"
            tick("Wed 2 Dec 2026", 19, 5)
            kind, text, url, _ = sent[-1]
            assert kind == "text" and "*Why:* My saved Moodle session has expired." in text and "Session:" not in text, text
            tick("Wed 2 Dec 2026", 19, 6)
            assert len(sent) == before + 1, "told once"
            moodle["expired"] = False
        finally:
            (checkin.STATE_FILE, checkin.CACHE_FILE, checkin.PAGES_DIR, checkin._http, checkin.screenshot,
             daily.CLAIM_DIR, schedule.load_schedule, notifier.send_message, feed.record,
             probe.launch_check, probe.MONITOR_LOCK) = keep


def test_attendance_on_online_lecture_alert():
    """An online lecture's start alert says the check-in is done for you — only for a course with an attendance
    activity of its own that the check-in covers — and the hour-before heads-up never does."""
    import json as _json
    from uninotifier import checkin, feed

    course = "Arabic Communication Skills"
    portal_name = "20261-الاتصال والتواصل باللغة العربية-ش31-3-ك"
    with tempfile.TemporaryDirectory() as tmp:
        keep = (lectures.STATE_FILE, lectures.CLAIM_DIR, lectures.notifier.send_message, lecturelinks.LINKS_FILE,
                checkin.covers, checkin.recorded_today, feed.record)
        lectures.STATE_FILE = Path(tmp) / "saved_items.json"
        lectures.CLAIM_DIR = Path(tmp) / "claims"
        lecturelinks.LINKS_FILE = Path(tmp) / "links.json"
        sent = []
        lectures.notifier.send_message = lambda text, picture=None: sent.append(text) or True
        checkin.covers, checkin.recorded_today = (lambda course, *a, **k: True), (lambda course, now=None: False)
        feed.record = lambda kind, text, url=None, extra=None: True
        try:
            def state(*cmids):
                lectures.STATE_FILE.write_text(_json.dumps({"content": {
                    f"8805-{c}": {"name": f"الحضور {c}", "type": "attendance", "course": portal_name, "cmid": str(c),
                                  "url": f"https://x/mod/attendance/view.php?id={c}"} for c in cmids}}), encoding="utf-8")
            state(75482)
            assert lectures.has_attendance(course) and not lectures.has_attendance("Big Data"), "only the course's own activities"
            # no meeting link yet: the alert still says the check-in is done for you
            assert lectures.send_due(datetime(2026, 10, 14, 19, 0)) == 1 and checkin.LECTURE_NOTE in sent[-1]
            # with a link: the same; the heads-up an hour before has no such line
            lecturelinks.set_link(course, "https://teams.microsoft.com/l/meetup-join/19%3ax", "portal", "post")
            state(75482, 70299)
            assert lectures.send_due(datetime(2026, 10, 21, 18, 0)) == 1 and checkin.LECTURE_NOTE not in sent[-1]
            assert lectures.send_due(datetime(2026, 10, 21, 19, 0)) == 1 and sent[-1].count(checkin.LECTURE_NOTE) == 1
            lectures.STATE_FILE.unlink()
            assert not lectures.has_attendance(course), "no saved state: no promise, no crash"
        finally:
            (lectures.STATE_FILE, lectures.CLAIM_DIR, lectures.notifier.send_message, lecturelinks.LINKS_FILE,
             checkin.covers, checkin.recorded_today, feed.record) = keep


def test_attendance_counts_absences_by_the_rules():
    """5 allowed (6th deprives) for a normal course; a blended one counts its In-Person day only: 2 allowed, 3rd deprives."""
    from datetime import date, datetime
    from uninotifier import attendance
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    sched = {"days": {
        "sun": [{"start": "08:00", "end": "09:00", "course": "Algebra", "mode": "In-Person"},
                {"start": "10:00", "end": "11:00", "course": "Physics", "mode": "In-Person"},
                {"start": "12:00", "end": "13:00", "course": "Club", "mode": "Activity"},
                {"start": "13:00", "end": "14:00", "course": "Data", "mode": "In-Person"}],
        "mon": [{"start": "09:00", "end": "10:00", "course": "Physics", "mode": "Online"}],
        "tue": [{"start": "09:00", "end": "10:00", "course": "Data", "mode": "Activity"},
                {"start": "10:00", "end": "11:00", "course": "Algebra", "mode": "In-Person"}]}}
    assert attendance.kinds(sched) == {"Algebra": "normal", "Physics": "blended", "Data": "blended"}
    sunday, monday = date(2026, 11, 15), date(2026, 11, 16)
    assert attendance.courses_on(sunday, sched) == ["Algebra", "Physics", "Data"]
    assert attendance.courses_on(monday, sched) == []                     # a blended course's Online day is not counted
    assert attendance.day_over_at(sunday, sched) == datetime(2026, 11, 15, 15, 0)     # last lecture 14:00 + 1 hour
    assert attendance.due(datetime(2026, 11, 15, 14, 59), sched) is None
    assert attendance.due(datetime(2026, 11, 15, 15, 0), sched) == sunday
    attendance.record_day(sunday, ["Physics"], sched)
    assert attendance.count("Physics") == 1 and attendance.count("Algebra") == 0
    attendance.record_day(sunday, ["Physics"], sched)                     # answering the same day again never counts twice
    assert attendance.count("Physics") == 1
    assert attendance.due(datetime(2026, 11, 15, 16, 0), sched) is None   # answered
    assert attendance.status("Physics", "blended")["state"] == "last"     # 1 of 2: one absence left
    data = attendance.load()
    data["absences"]["Physics"] = ["2026-11-01", "2026-11-08"]
    assert attendance.status("Physics", "blended", data)["state"] == "limit"
    data["absences"]["Physics"].append("2026-11-09")
    assert attendance.status("Physics", "blended", data)["state"] == "deprived"
    data["absences"]["Algebra"] = ["d1", "d2", "d3", "d4", "d5"]
    assert attendance.status("Algebra", "normal", data)["state"] == "limit"
    data["absences"]["Algebra"].append("d6")
    assert attendance.status("Algebra", "normal", data)["state"] == "deprived"
    attendance.save(data)
    attendance.record_day(sunday, ["Algebra", "Physics", "Data"], sched)          # "I didn't go": absent from every course
    assert attendance.load()["answered"]["2026-11-15"] == "none"
    attendance.mark_asked(monday, datetime(2026, 11, 16, 12, 0))
    assert "ONE absence left" in attendance.warning("Physics", "normal", {"absences": {"Physics": ["a"] * 4}})


def test_attendance_earlier_absences_can_be_entered():
    from uninotifier import attendance
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    assert attendance.adjust("Algebra", 1) == 1 and attendance.adjust("Algebra", 1) == 2
    assert attendance.count("Algebra") == 2
    assert attendance.adjust("Algebra", -1) == 1 and attendance.adjust("Algebra", -1) == 0
    assert attendance.adjust("Algebra", -1) == 0 and "Algebra" not in attendance.load()["absences"]


def test_a_days_attendance_is_recorded_once_and_asked_after_the_last_lecture():
    """A day's answer settles that day: some courses missed (counted once, however often it is told), all attended
    (the absence taken back), all missed; a limit set and set back to the rule's own. The clock asks once after the
    last lecture, in the app, and not again at once; nothing is recorded without an answer."""
    import importlib
    from datetime import date, timedelta
    from uninotifier import attendance, feed
    flow = importlib.import_module("uninotifier.bot.attendance_flow")
    keep_file = attendance.FILE
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    day = next(d for d in (date(2026, 11, 29) + timedelta(days=n) for n in range(7)) if len(attendance.courses_on(d)) >= 2)
    stamp, courses = day.isoformat(), attendance.courses_on(day)
    first = courses[0]
    told, kept = [], []
    keep = (flow.notifier.send_message, feed.record)
    flow.notifier.send_message = lambda text, picture=None: told.append(text) or True
    feed.record = lambda kind, text, url=None, extra=None: kept.append(text) or True
    try:
        assert attendance.record_day(day, [first]) == [first] and attendance.record_day(day, [first]) == []
        assert attendance.count(first) == 1 and attendance.load()["answered"][stamp] == "some"
        assert attendance.record_day(day, []) == [] and attendance.count(first) == 0
        assert attendance.load()["answered"][stamp] == "all"
        attendance.record_day(day, courses)
        assert all(attendance.count(c) == 1 for c in courses) and attendance.load()["answered"][stamp] == "none"

        name = attendance.ordered()[0]
        kind = attendance.kinds()[name]
        attendance.set_limit(name, 3)
        assert attendance.load()["limits"][name] == 3 and attendance.status(name, kind)["allowed"] == 3
        attendance.set_limit(name, None)
        assert name not in attendance.load()["limits"] and attendance.status(name, kind)["allowed"] == attendance.ALLOWED[kind]

        # the clock: nothing before the last lecture is over; asked once after it, not again at once
        attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
        over = attendance.day_over_at(day)
        assert flow.tick(over - timedelta(minutes=1)) is False and told == []
        assert flow.tick(over + timedelta(minutes=1)) is True and len(told) == 1 and kept == told, "kept, and the phone told"
        assert "?" in told[-1] and "Answer it on Today in the app." in told[-1], told[-1]
        assert attendance.load()["asked"][stamp]["times"] == 1
        assert flow.tick(over + timedelta(minutes=2)) is False and attendance.load()["absences"] == {}
    finally:
        flow.notifier.send_message, feed.record = keep
        attendance.FILE = keep_file


def test_attendance_blended_mark_and_free_electives():
    """The portal's own Blended mark counts, and a free elective (the plan's "حرة" category) is blended: 2 allowed."""
    from datetime import date
    from uninotifier import attendance
    sched = {"course_codes": {"0101": "Painting", "0202": "Maths"}, "days": {
        "sun": [{"start": "09:00", "end": "10:00", "course": "Painting", "mode": "In-Person"},
                {"start": "10:00", "end": "11:00", "course": "Maths", "mode": "Blended"}],
        "tue": [{"start": "10:00", "end": "11:00", "course": "Maths", "mode": "Activity"},
                {"start": "12:00", "end": "13:00", "course": "Painting", "mode": "In-Person"}]}}
    keep = attendance.free_codes
    try:
        attendance.free_codes = lambda: {"0101"}
        assert attendance.kinds(sched) == {"Painting": "blended", "Maths": "blended"}
        assert attendance.courses_on(date(2026, 11, 15), sched) == ["Painting", "Maths"]
        assert attendance.courses_on(date(2026, 11, 17), sched) == ["Painting"]     # the Maths Activity day is not counted
        attendance.free_codes = lambda: set()
        assert attendance.kinds(sched) == {"Painting": "normal", "Maths": "blended"}
    finally:
        attendance.free_codes = keep


def test_attendance_courses_follow_the_week():
    """Courses are listed first-lecture-first (Sunday morning on top), never alphabetically."""
    from uninotifier import attendance
    sched = {"days": {
        "tue": [{"start": "08:00", "end": "09:00", "course": "Alpha", "mode": "In-Person"}],
        "sun": [{"start": "11:00", "end": "12:00", "course": "Zulu", "mode": "In-Person"},
                {"start": "09:00", "end": "10:00", "course": "Mike", "mode": "In-Person"}]}}
    assert attendance.ordered(sched) == ["Mike", "Zulu", "Alpha"]
    assert attendance.bar(2, 5) == "▰▰▱▱▱" and attendance.bar(6, 5) == "▰▰▰▰▰▰"


def test_attendance_once_a_week_course_and_wording():
    """A course attended one day a week (an online course with an Activity day) has 2 absences, like a blended one;
    over the limit it says deprivation."""
    from uninotifier import attendance
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    sched = {"days": {"mon": [{"start": "19:00", "end": "20:30", "course": "Arabic", "mode": "Activity"}],
                      "wed": [{"start": "19:00", "end": "20:30", "course": "Arabic", "mode": "Online"}]}}
    assert attendance.kinds(sched) == {"Arabic": "once"} and attendance.ALLOWED["once"] == 2
    assert [attendance.adjust("Arabic", 1) for _ in range(3)] == [1, 2, 3]
    assert attendance.status("Arabic", "once")["state"] == "deprived"
    assert [attendance.adjust("Arabic", -1) for _ in range(2)] == [2, 1]
    assert "deprivation" in attendance.state_text(attendance.status("Arabic", "once", {"absences": {"Arabic": ["a", "b"]}}))


def test_course_order_is_the_timetables_everywhere():
    """One order for every list of courses — the timetable's (first lecture of the week first, Sunday on top) —
    never alphabetical here and different there."""
    from uninotifier import attendance, finals, gpa, schedule
    sched = {"course_codes": {"1": "Zulu", "2": "Mike", "3": "Alpha"}, "days": {
        "tue": [{"start": "08:00", "end": "09:00", "course": "Alpha", "course_ar": "ar-Alpha", "mode": "In-Person"}],
        "sun": [{"start": "11:00", "end": "12:00", "course": "Zulu", "course_ar": "ar-Zulu", "mode": "In-Person"},
                {"start": "09:00", "end": "10:00", "course": "Mike", "course_ar": "ar-Mike", "mode": "In-Person"}]}}
    keep = schedule.load_schedule
    try:
        schedule.load_schedule = lambda: sched
        assert schedule.course_order(sched) == ["Mike", "Zulu", "Alpha"]
        assert schedule.sort_courses(["Alpha", "Other", "Zulu", "Mike"]) == ["Mike", "Zulu", "Alpha", "Other"]
        assert attendance.ordered(sched) == ["Mike", "Zulu", "Alpha"]
        state = {"courses": {}}
        assert gpa.sync_courses(state, ["Alpha", "Zulu", "Mike"]) == ["Mike", "Zulu", "Alpha"]      # Grade Needed, GPA
        finals_state = {"term": "T", "published": 1, "total": 3, "courses": [
            {"code": "2", "name": "m", "hours": 3, "mark": None}, {"code": "1", "name": "z", "hours": 3, "mark": None},
            {"code": "3", "name": "a", "hours": 3, "mark": 80}]}
        released = finals.in_timetable_order(finals_state["courses"])
        assert [c["code"] for c in released] == ["2", "1", "3"]
    finally:
        schedule.load_schedule = keep

def test_attendance_asks_an_hour_after_the_day_and_again_at_ten():
    """The question comes an hour after the day's last counted lecture (the moment it ends when it is an online one); if it is not
    answered, once more at 10 PM — never sooner than an hour after the first time — and then no more."""
    from datetime import date, datetime
    from uninotifier import attendance
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    sched = {"days": {"sun": [{"start": "09:00", "end": "17:00", "course": "A", "mode": "In-Person"}],
                      "wed": [{"start": "19:00", "end": "20:30", "course": "Free", "mode": "Online"}]}}
    sunday, wednesday = date(2026, 11, 15), date(2026, 11, 18)
    assert attendance.due(datetime(2026, 11, 15, 17, 59), sched) is None
    assert attendance.due(datetime(2026, 11, 15, 18, 0), sched) == sunday          # last lecture 5 PM: asked at 6
    attendance.mark_asked(sunday, datetime(2026, 11, 15, 18, 0))
    assert attendance.due(datetime(2026, 11, 15, 21, 59), sched) is None
    assert attendance.due(datetime(2026, 11, 15, 22, 0), sched) == sunday          # and again at 10 PM
    attendance.mark_asked(sunday, datetime(2026, 11, 15, 22, 0))
    assert attendance.due(datetime(2026, 11, 15, 23, 30), sched) is None          # twice is all
    # an online lecture ends the day: asked the moment it ends (8:30 PM), not an hour later
    assert attendance.due(datetime(2026, 11, 18, 20, 29), sched) is None
    assert attendance.due(datetime(2026, 11, 18, 20, 30), sched) == wednesday
    attendance.mark_asked(wednesday, datetime(2026, 11, 18, 20, 30))
    assert attendance.due(datetime(2026, 11, 18, 21, 59), sched) is None
    assert attendance.due(datetime(2026, 11, 18, 22, 0), sched) == wednesday       # not answered: again at 10 PM
    attendance.mark_asked(wednesday, datetime(2026, 11, 18, 22, 0))
    assert attendance.due(datetime(2026, 11, 18, 23, 30), sched) is None
    # a late online lecture: 10 PM is only half an hour after the first question — the gap rule still lets it through at 10
    late = {"days": {"wed": [{"start": "20:30", "end": "21:30", "course": "Free", "mode": "Online"}]}}
    attendance.FILE = Path(tempfile.mkdtemp()) / "attendance.json"
    attendance.mark_asked(wednesday, datetime(2026, 11, 18, 21, 30))
    assert attendance.due(datetime(2026, 11, 18, 21, 59), late) is None and attendance.due(datetime(2026, 11, 18, 22, 0), late) == wednesday
    attendance.record_day(wednesday, [], late)
    assert attendance.due(datetime(2026, 11, 18, 22, 30), late) is None           # answered: never again


def test_a_lecture_alert_does_not_repeat_what_a_recorded_check_in_already_told_and_never_sends_an_empty_picture():
    """Once the check-in is recorded (its proof was sent), the lecture alert no longer promises 'Auto check-in is on…' or
    says 'Join, below, opens the meeting'; and a blank white screenshot (a page that had not drawn) is never kept."""
    import importlib
    import json
    import struct
    import zlib
    lectures = importlib.import_module("uninotifier.lectures")
    checkin = importlib.import_module("uninotifier.checkin")
    lecturelinks = importlib.import_module("uninotifier.lecturelinks")
    notifier = importlib.import_module("uninotifier.notifier")
    daily = importlib.import_module("uninotifier.daily")

    def png(pixels: bytes, w: int, h: int) -> bytes:
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        rows = b"".join(b"\x00" + pixels[y * w * 3:(y + 1) * w * 3] for y in range(h))
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")

    white = png(b"\xff" * (600 * 40 * 3), 600, 40)
    page = png(bytes((x * 7 + y * 13) % 256 for y in range(40) for x in range(600) for _ in range(3)), 600, 40)
    assert lecturelinks.image_is_blank(white) and not lecturelinks.image_is_blank(page) and not lecturelinks.image_is_blank(b"not a png")
    sent = []
    tmp = Path(tempfile.mkdtemp())
    keep = (lectures.STATE_FILE, checkin.STATE_FILE, daily.CLAIM_DIR, lecturelinks.entry, lecturelinks.shot_bytes,
            checkin.covers, notifier.send_message)
    try:
        state = tmp / "saved_items.json"
        state.write_text(json.dumps({"content": {"1": {"cmid": "70280", "type": "attendance", "course": "20261-Arabic-AllSec-3",
                                                      "url": "https://e/mod/attendance/view.php?id=70280"}}}), encoding="utf-8")
        lectures.STATE_FILE = checkin.STATE_FILE = state
        daily.CLAIM_DIR = tmp / "claims"
        daily.CLAIM_DIR.mkdir()
        lecturelinks.entry = lambda course: {"url": "https://teams/x"}
        checkin.covers = lambda course, *a, **k: True
        notifier.send_message = lambda text, picture=None: sent.append((picture() if callable(picture) else picture, text)) or True
        lecturelinks.shot_bytes = lambda course: page
        assert checkin.recorded_today("Arabic") is False
        lectures.send_with_link("🎥 *Lecture starting now:* Arabic", "Arabic", check_in=True)
        assert "Auto check-in is on" in sent[-1][1] and "Join, below, opens the meeting." in sent[-1][1] and sent[-1][0] == page
        (daily.CLAIM_DIR / f"checkin-70280-{datetime.now():%Y%m%d}-1900-done.sent").write_text("")        # checked in: the proof was sent
        assert checkin.recorded_today("Arabic") is True and checkin.recorded_today("Other") is False
        sent.clear()
        lectures.send_with_link("🎥 *Lecture starting now:* Arabic", "Arabic", check_in=True)
        text = sent[-1][1]
        assert "Auto check-in" not in text and "Join, below" not in text, text
        sent.clear()
        lecturelinks.shot_bytes = lambda course: None if lecturelinks.image_is_blank(white) else white
        lectures.send_with_link("🎥 *Lecture starting now:* Arabic", "Arabic", check_in=True)
        assert sent[-1][0] is None and sent[-1][1].startswith("🎥"), "no empty picture; the words all the same"
    finally:
        (lectures.STATE_FILE, checkin.STATE_FILE, daily.CLAIM_DIR, lecturelinks.entry, lecturelinks.shot_bytes,
         checkin.covers, notifier.send_message) = keep

def test_a_check_in_that_goes_wrong_is_said_once_and_its_page_keeps_no_session_key():
    """The automatic check-in when things go wrong: Moodle unreachable while submitting (watched again, told only
    after a while), a form Moodle refuses (told once, with the form's own page, and never tried again), a session that
    closed before it was finished, one where check-in never opened (said quietly), and a message that could not be sent
    (sent on the next look). A kept page never keeps the session key, and only the newest pages are kept."""
    from datetime import datetime
    import requests
    from uninotifier import activities, checkin, daily, feed
    start = datetime(2026, 11, 18, 19, 0)
    activity = {"course": "Made Up Course", "url": "https://elearning.example/mod/attendance/view.php?id=5", "id": "5"}
    row = {"date": "Wed 18 Nov 2026", "time": "7PM - 8:30PM", "start": start, "status": "?", "remarks": "",
           "submit_url": "https://elearning.example/mod/attendance/attendance.php?sessid=9"}
    pages, sent, shots, launched = {"rows": [row]}, [], [], []
    keep = (checkin.read_sessions, checkin._http, activities.check_in, checkin.screenshot, checkin.notifier.send_message,
            feed.record, checkin.PAGES_DIR, checkin.probe.launch_check, checkin.KEEP_PAGES)
    checkin.read_sessions = lambda http, act: list(pages["rows"])
    checkin._http = lambda: "http"
    checkin.screenshot = lambda url, want=None: shots.append((url, want)) or b"PNG"
    checkin.notifier.send_message = lambda text, picture=None: sent.append((text, False)) or pages.get("send_ok", True)

    def record(kind, text, url=None, extra=None):            # a silent one is kept here only (never handed to the phone)
        if (extra or {}).get("silent"):
            sent.append((text, True))
            return pages.get("send_ok", True)
        return True
    feed.record = record
    checkin.probe.launch_check = lambda: launched.append(1)
    checkin.PAGES_DIR = Path(tempfile.mkdtemp()) / "checkin_pages"
    try:
        def key(n):
            return f"test-checkin-{n}-{datetime.now().timestamp()}"

        # Moodle cannot be reached while submitting: watched, then told after TROUBLE_AFTER, once
        watch, k = checkin.Watch(), key(1)

        def unreachable(http, session, dry_run=True):
            raise requests.ConnectionError("cut")
        activities.check_in = unreachable
        checkin.attempt(watch, "http", activity, row, k, 1000.0)
        assert sent == [] and watch.trouble[k] == 1000.0
        checkin.attempt(watch, "http", activity, row, k, 1000.0 + checkin.TROUBLE_AFTER)
        assert len(sent) == 1 and "Check In by Hand" in sent[0][0] and "Moodle could not be reached" in sent[0][0]
        checkin.attempt(watch, "http", activity, row, k, 2000.0 + checkin.TROUBLE_AFTER)
        assert len(sent) == 1, "told once"

        # an expired session starts a check to sign in again, at most once a while
        checkin._trouble(watch, activity, key(2), None, "my saved Moodle session has expired", 5000.0)
        checkin._trouble(watch, activity, key(3), None, "my saved Moodle session has expired", 5001.0)
        assert launched == [1]

        # a form Moodle refuses: told with the form's own page, and never tried again
        sent.clear()
        k = key(4)
        page = '<form><input name="sesskey" value="AbC123xyz9"></form><script>{"sesskey":"AbC123xyz9"}</script>'
        activities.check_in = lambda http, session, dry_run=True: {"ok": False, "reason": "the form asks for a password",
                                                                   "retry": False, "page": page, "plan": None}
        checkin.attempt(checkin.Watch(), "http", activity, row, k, 3000.0)
        assert "asks for a password" in sent[-1][0] and shots[-1] == (row["submit_url"], None)
        assert daily.claimed(f"{k}-gave-up")
        kept = "".join(p.read_text(encoding="utf-8") for p in checkin.PAGES_DIR.glob("*.html"))
        assert "AbC123xyz9" not in kept and kept.count("SESSKEY") == 2, "the session key never stays in a kept page"
        checkin.KEEP_PAGES = 1
        checkin._keep_page(key(5), "<p>newer</p>")
        assert len(list(checkin.PAGES_DIR.glob("*.html"))) == 1
        checkin._keep_page(key(6), None)

        # the session ended: opened but not recorded -> told; never opened -> said quietly; a failed send waits
        sent.clear()
        k = key(7)
        daily.claim(f"{k}-opened")
        checkin.wrap_up(checkin.Watch(), activity, start, k, 4000.0)
        assert "closed before I could finish it" in sent[-1][0] and daily.claimed(f"{k}-done")
        k = key(8)
        pages["send_ok"] = False
        checkin.wrap_up(checkin.Watch(), activity, start, k, 4000.0)
        assert "No Check-in Opened" in sent[-1][0] and sent[-1][1] is True and not daily.claimed(f"{k}-done")
        pages["send_ok"] = True
        checkin.wrap_up(checkin.Watch(), activity, start, k, 4000.0)
        assert daily.claimed(f"{k}-done")
        watch = checkin.Watch()
        watch.last_read[k] = 4000.0
        before = len(sent)
        checkin.wrap_up(watch, activity, start, k, 4010.0)
        assert len(sent) == before, "read at most once a minute"

        # recorded, but the message could not be sent: the next look sends it
        recorded = dict(row, status="Present", submit_url="")
        k = key(9)
        pages["send_ok"] = False
        assert checkin.report_recorded(activity, recorded, k) is False and not daily.claimed(f"{k}-done")
        pages["send_ok"] = True
        assert checkin.report_recorded(activity, recorded, k) is True
        assert checkin.report_failure(activity, row, key(10), "x") is True
        pages["send_ok"] = False
        assert checkin.report_failure(activity, row, key(11), "x") is False

        # a page that cannot be read while the session runs is trouble, not a crash
        def unreadable(http, act):
            raise checkin.Trouble("Moodle answered HTTP 503")
        checkin.read_sessions = unreadable
        watch = checkin.Watch()
        checkin.during(watch, activity, start, key(12), 6000.0)
        assert list(watch.trouble.values()) == [6000.0]
        checkin.wrap_up(checkin.Watch(), activity, start, key(13), 6000.0)
    finally:
        (checkin.read_sessions, checkin._http, activities.check_in, checkin.screenshot, checkin.notifier.send_message,
         feed.record, checkin.PAGES_DIR, checkin.probe.launch_check, checkin.KEEP_PAGES) = keep


def test_the_check_in_picture_shows_only_your_row_or_nothing():
    """checkin.screenshot: the attendance page with the saved session, cut to your session's row; the whole visible page
    when that row is too small to find; nothing when the saved session has ended (the sign-in page is never sent) or
    the browser fails — the message then goes without a picture, its words never lost."""
    import playwright.sync_api as sync_api
    from uninotifier import checkin
    shots, contexts = [], []

    class Page:
        def __init__(self, landing, box):
            self.landing, self.box, self.url = landing, box, "about:blank"

        def goto(self, url, wait_until=None, timeout=None):
            self.url = self.landing or url

        def evaluate(self, script, want):
            assert want == "Wed 18 Nov 2026 7PM - 8:30PM"
            return self.box

        def screenshot(self, **kwargs):
            shots.append(kwargs)
            return b"PNG"

    def browser_showing(page):
        class Context:
            def new_page(self):
                return page
        browser = type("Browser", (), {"new_context": lambda self, **kw: contexts.append(kw) or Context(),
                                       "close": lambda self: None})()

        class Playwright:
            def __enter__(self):
                return type("Pw", (), {"chromium": type("C", (), {"launch": lambda self, headless=True: browser})()})()

            def __exit__(self, *exc):
                return False
        return lambda: Playwright()
    keep = (sync_api.sync_playwright, checkin.SESSION_FILE)
    url, want = "https://elearning.example/mod/attendance/view.php?id=5", "Wed 18 Nov 2026 7PM - 8:30PM"
    work = Path(tempfile.mkdtemp())
    try:
        checkin.SESSION_FILE = work / "auth_state.json"
        checkin.SESSION_FILE.write_text('{"cookies": []}', encoding="utf-8")
        sync_api.sync_playwright = browser_showing(Page(None, {"x": 0, "y": 120, "width": 900, "height": 60}))
        assert checkin.screenshot(url, want) == b"PNG" and shots[-1]["clip"]["height"] == 60
        assert contexts[-1]["storage_state"] == str(checkin.SESSION_FILE), "the page is opened with your saved session"
        sync_api.sync_playwright = browser_showing(Page(None, {"x": 0, "y": 0, "width": 4, "height": 4}))
        assert checkin.screenshot(url, want) == b"PNG" and "clip" not in shots[-1], "the row is not there: the page"
        before = len(shots)
        sync_api.sync_playwright = browser_showing(Page("https://elearning.example/login/index.php", None))
        assert checkin.screenshot(url, want) is None and len(shots) == before, "the sign-in page is never pictured"
        sync_api.sync_playwright = lambda: 1 / 0
        assert checkin.screenshot(url, want) is None
    finally:
        sync_api.sync_playwright, checkin.SESSION_FILE = keep
        shutil.rmtree(work, ignore_errors=True)


def test_a_section_held_only_in_the_virtual_hall_is_not_a_day_at_the_university():
    """Room 60 is the portal's virtual hall ("قاعة وهمية"): a lab or lecture whose only room is that one is not held
    on campus, whatever the day's letter says, and its time is a placeholder (a Monday lab at 21:00). It is an
    activity day: no campus day, no lecture alert, no check-in, nothing to wait for between two classes."""
    from uninotifier import autoschedule, classtable, timetable_image

    held = schedule.held_mode
    for mode, room, want in (("In-Person", "60", "Activity"), ("Blended", " 60 ", "Activity"), ("In-Person", "60-60", "Activity"),
                             ("In-Person", 60, "Activity"), ("In-Person", "60-م9104", "In-Person"),
                             ("Blended", "60-م 9105", "Blended"), ("In-Person", "م9136", "In-Person"),
                             ("In-Person", "", "In-Person"), ("In-Person", None, "In-Person"),
                             ("In-Person", "160", "In-Person"), ("In-Person", "601", "In-Person"),
                             ("Online", "60", "Online"), ("Activity", "60", "Activity")):
        assert held(mode, room) == want, (mode, room, held(mode, room))

    rows = [{"code": "0900555", "name": "مادة", "section": "1", "activity": "نظري", "room": "60-م9139",
             "time": "[ 14:00_15:30 ] ح (ن) ث (م)"},
            {"code": "0900555", "name": "مادة", "section": "1", "activity": "عملي", "room": "60",
             "time": "[ 21:00_23:00 ] ن (و)"},
            {"code": "0900666", "name": "مادة أخرى", "section": "1", "activity": "نظري", "room": "60",
             "time": "[ 17:30_19:00 ] ن (ك)"}]
    slots = classtable.slots_from_rows(rows)
    assert [(s["day"], s["start"], s["mode"]) for s in slots] == [
        ("sun", "14:00", "Activity"), ("tue", "14:00", "Blended"), ("mon", "21:00", "Activity"), ("mon", "17:30", "Online")], \
        "the lab in room 60 is an activity; a live lecture (ك) in room 60 stays online"
    assert [s.get("virtual") for s in slots] == [None, None, True, None], "only what was demoted is marked, not a real (ن) day"
    assert classtable._held(classtable._held(slots[2])) == slots[2], "idempotent: a kept table is read again and again"

    built = autoschedule.build(slots, {})
    lab = [lec for lec in built["days"]["mon"] if lec["start"] == "21:00"][0]
    assert lab["mode"] == "Activity" and "place" not in lab and lab["virtual"] is True and "remind_modes" in built
    assert not any(lec.get("virtual") for day in built["days"].values() for lec in day if lec["start"] != "21:00"), \
        "only the virtual-hall lab is flagged: a real activity day (ن) keeps its time"
    assert not timetable_image.on_campus(built, "mon") and timetable_image.on_campus(built, "tue")
    plan = timetable_image.layout(built)
    assert [(lec["day"], lec["start"]) for lec in plan["virtual"]] == [("mon", "21:00")]
    assert all("21:00" not in (row.get("start"), *(row.get("break") or ())) for row in plan["rows"]), \
        "a placeholder time makes no row and no break before it"
    page = timetable_image.build_html(built)
    assert "Virtual hall" in page and "21:00" not in page and "Mon" in page
    only = timetable_image.layout({"days": {"mon": [{**lab}]}})
    assert only == {"days": ["mon"], "rows": [], "virtual": [{**lab, "day": "mon"}]}, "a day with only that lab is a remote day"
    alone = timetable_image.build_html({"days": {"mon": [{**lab}]}})
    assert "Remote" in alone and "Monday" in alone and "Virtual hall" in alone and "No classes" not in alone
    flagged = autoschedule.build([{"day": "wed", "start": "10:00", "end": "11:00", "mode": "Activity", "code": "0900888",
                                   "course_ar": "مادة", "section": "1", "activity": "عملي", "room": "60"}], {})
    assert flagged["days"]["wed"][0]["virtual"] is True, "an activity (ن) lab in the virtual hall has a placeholder time too"

    # the course of that lab is not blended because of it, and the app lists no class at its placeholder time
    from uninotifier import attendance
    from uninotifier.web import data as webdata
    theory = {"start": "09:30", "end": "11:00", "course": "X", "course_ar": "X", "section": "01", "mode": "In-Person"}
    sched = {"days": {"sun": [theory], "tue": [theory], "mon": [{**lab, "course": "X"}]}}
    assert attendance.kinds(sched) == {"X": "normal"}, attendance.kinds(sched)
    activity = {**theory, "mode": "Activity", "start": "12:00", "end": "13:00"}
    assert attendance.kinds({"days": {"sun": [theory], "tue": [activity]}}) == {"X": "blended"}, "a real activity day still is"
    monday = datetime(2026, 11, 2, 8, 0)
    assert [lec["start"] for lec in webdata.lectures_on({"mon": [{**lab, "course": "X"}, {**theory, "course": "Y"}]}, monday)] == ["09:30"]
    assert timetable_image.on_campus({"days": {"mon": [{"start": "09:00", "end": "10:00", "course": "x", "mode": "In-Person"}]}}, "mon")

    # a table an older version kept holds the lab as "In-Person": it is read the new way without a new look at the portal
    old = [{"day": "mon", "start": "21:00", "end": "23:00", "mode": "In-Person", "code": "0900555", "course_ar": "مادة",
            "section": "1", "activity": "عملي", "room": "60"},
           {"day": "mon", "start": "09:00", "end": "10:30", "mode": "In-Person", "code": "0900777", "course_ar": "مادة ثالثة",
            "section": "1", "activity": "نظري", "room": "م9136"}]
    assert [lec["mode"] for lec in autoschedule.build(old, {})["days"]["mon"]] == ["In-Person", "Activity"], \
        "sorted by start: the morning class, then the 21:00 lab"
    keep = classtable.CACHE_FILE
    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-hall-"))
    classtable.CACHE_FILE = tmp / "class_table.json"
    try:
        classtable.CACHE_FILE.write_text(json.dumps({"read": 1000.0, "slots": old}), encoding="utf-8")
        assert classtable.mode_at(datetime(2026, 11, 2, 21, 0), 1000.0) == "Activity", "2 Nov 2026 is a Monday"
        assert classtable.mode_at(datetime(2026, 11, 2, 9, 0), 1000.0) == "In-Person"
        assert classtable.load()["slots"][0] == {**old[0], "mode": "Activity", "virtual": True} and classtable.load()["slots"][1] == old[1]
        assert "1 in-person day(s) · 1 activity day(s)" in classtable.summary(classtable.load()["slots"], first=True)
        assert classtable.slots_from_rows([{"code": "0900555", "name": "مادة", "section": "1", "activity": "عملي",
                                            "room": "60", "time": "[ 21:00_23:00 ] ن (و)"}]) == [
            {**old[0], "start": "21:00", "end": "23:00", "mode": "Activity", "virtual": True}], \
            "read from the portal now, the slot is the one a kept old table gives: no 'timetable changed' message after the update"
    finally:
        classtable.CACHE_FILE = keep
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_new_term_on_moodle_reads_the_timetable_again():
    """A student who installs between two semesters would keep the old timetable for months: the table remembers the
    term of its own courses, and a newer term on Moodle has it read again, once a day until the portal shows that
    term's classes (the portal can lag Moodle). The table stays in use meanwhile."""
    from uninotifier import classtable

    keep = classtable.CACHE_FILE, classtable.STATE_FILE
    folder = Path(tempfile.mkdtemp(prefix="uninotifier-term-"))
    classtable.CACHE_FILE, classtable.STATE_FILE = folder / "class_table.json", folder / "saved_items.json"
    old, new = ("0900111_1", "20261-Big Data-AllSec-3"), ("0900222", "20262-Operating Systems-Sec1-3-F")
    old_slots, new_slots = [{"day": "sun", "code": "0900111"}], [{"day": "mon", "code": "0900222"}]

    def moodle(*courses):
        classtable.STATE_FILE.write_text(json.dumps(
            {"courses": {str(i): {"code": code, "name": name} for i, (code, name) in enumerate(courses)}}),
            encoding="utf-8")

    def table(**more):
        classtable.CACHE_FILE.write_text(json.dumps({"read": 1000.0, "tried": 1000.0, "slots": old_slots, **more}),
                                         encoding="utf-8")
    try:
        assert classtable.moodle_term() == "" == classtable.table_term(old_slots), "no state yet"
        moodle(old, ("x", "A course with no term"))
        assert classtable.moodle_term() == "20261" == classtable.table_term(old_slots)
        table(term="20261")
        later = 1000.0 + classtable.NEW_TERM_RETRY
        assert classtable.known(later) and not classtable.due(later)
        # Moodle moves on while the portal still shows last term: the old table is not taken for the new one
        for listed in ((old, new), (new,)):
            moodle(*listed)
            assert classtable.table_term(old_slots) != "20262", listed
        assert classtable.known(later) and classtable.due(later) and not classtable.due(later - 60), "once a day"
        assert classtable.table_term(new_slots) == "20262"
        table(term="20262")
        assert not classtable.due(later)
        moodle(old)
        table()                                          # an older version's: its term adopted, nothing read
        assert not classtable.due(later) and classtable.load()["term"] == "20261"
        moodle()                                         # no courses at all between terms: nothing changes
        assert classtable.known(later) and not classtable.due(later)
    finally:
        classtable.CACHE_FILE, classtable.STATE_FILE = keep
        shutil.rmtree(folder, ignore_errors=True)
