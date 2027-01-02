"""The registration portal: transcript, balance, study plan, registration plan, finals, guest look-up, the watches."""

from support import (_FakePage, _guest_sem, _legacy_markdown_ok, _package, PLAN_CATEGORIES, _plan_html, _record,
                     REGISTRATION_PLAN, _sample_transcript)

import json
import logging
import os
import re
import tempfile
import time
from datetime import date
from datetime import datetime
from pathlib import Path

import playwright.sync_api as _playwright_api
from uninotifier import notifier
from uninotifier import portal_pages


def test_portal_parsers():
    from uninotifier import portal
    from uninotifier import portal_pages

    heads = ["رمز المقرر", "اسم المقرر", "الحالة", "عدد الساعات المعتمدة", "العلامة", "ناجح؟", "معادة"]
    ok, no = "✓", "✗"
    raw = [
        {"legend": "الفصل الأول 2026/2027 20261", "heads": heads,
         "text": "الحالة منتظم المعدل الفصلي المعدل التراكمي 71.3",
         "rows": [["1", "Algebra", "مسجلة", "3", "", "قيد التنفيذ", no]]},
        {"legend": "الفصل الثاني 2025/2026 20252", "heads": heads,
         "text": "المعدل الفصلي 76 المعدل التراكمي 71.3",
         "rows": [["2", "Web", "مسجلة", "3", "88", ok, no], ["2", "Web", "مسجلة", "3", "", "قيد التنفيذ", no],
                  ["3", "Stats", "مسجلة", "3", "74", ok, no]]},
        {"legend": "الفصل الأول 2024/2025 20241", "heads": heads, "text": "المعدل الفصلي 58",
         "rows": [["4", "Old", "مسجلة", "3", "35", no, ok], ["5", "Ethics", "مسجلة", "2", "95", ok, no]]},
        {"legend": "الفصل الثاني 2024/2025 20242", "heads": heads, "text": "", "rows": [["لا يوجد بيانات"]]},
        {"legend": "الفصل الأول 2023/2024 20231", "heads": heads, "text": "المعدل الفصلي 70",
         "rows": [["3", "Stats", "مسجلة", "3", "60", ok, no]]},          # passed twice: counted once
    ]
    semesters = portal_pages.parse_transcript(raw)
    assert [s["term"] for s in semesters] == [
        "First semester 2026/2027", "Second semester 2025/2026", "First semester 2024/2025",
        "Second semester 2024/2025", "First semester 2023/2024"]
    assert semesters[0]["average"] is None and semesters[0]["cumulative"] == 71.3
    assert semesters[1]["average"] == 76 and len(semesters[1]["courses"]) == 2, "the stale duplicate row is hidden"
    assert semesters[0]["courses"][0]["passed"] is None and semesters[2]["courses"][0]["passed"] is False
    assert semesters[2]["courses"][0]["repeated"] is True and semesters[3]["courses"] == []
    assert portal_pages.passed_hours(semesters) == 3 + 3 + 2, "88 + 74 + 95 (hours 3 + 3 + 2); a failed course adds nothing"
    assert portal_pages.english_term("الفصل الصيفي 2023/2024 20233") == "Summer semester 2023/2024"

    text = "الرصيد الكلي 1250 مدين"
    tables = [[["", "الفصل الدراسي", "الحالة", "عدد الساعات", "الرصيد"],
               ["", "الفصل الأول 2026/2027", "منتظم", "18", "د.أ1250"],
               ["", "الفصل الثاني 2025/2026", "منتظم", "12", "د.أ0"]]]
    info = portal_pages.parse_balance(text, tables)
    assert info["total"] == 1250 and info["rows"][0] == ("First semester 2026/2027", 18.0, 1250.0)
    assert portal_pages.parse_balance("الرصيد الكلي 40.5 دائن", [])["total"] == -40.5
    assert set(portal.SECTIONS) == {"grades", "transcript", "balance", "home", "registration"}
    assert all(s["path"].startswith("/faces/ui/pages/student/") for s in portal.SECTIONS.values())


def test_finals_watch():
    from uninotifier import finals
    from uninotifier import portal

    sch = {"finals": {"from": "2027-01-04", "to": "2027-01-31", "interval_minutes": 20}}
    assert finals.in_window(date(2027, 1, 4), sch) and finals.in_window(date(2027, 1, 31), sch)
    assert not finals.in_window(date(2027, 1, 3), sch) and not finals.in_window(date(2027, 2, 1), sch)
    assert not finals.in_window(date(2027, 1, 10), {}), "no window configured: no season by the calendar"
    assert finals.interval_seconds(sch) == 1200 and finals.interval_seconds({}) == 900

    with tempfile.TemporaryDirectory() as tmp:
        finals.STATE_FILE = Path(tmp) / "finals.json"
        state = finals.load()
        noon = datetime(2026, 10, 12, 12, 0)
        assert finals.watching(state) and finals.due(noon, state, {}), "on with nothing configured"
        assert not finals.active(noon, state, {}), "watching is not the finals season: Today keeps its lectures"
        assert not finals.due(noon, {**state, "off": True}, {}), "switched off"
        finals.STATE_FILE.write_text('{"enabled": false, "paused_for": null, "term": "First"}', encoding="utf-8")
        assert finals.watching(finals.load()), "a file of the versions that waited for a switch: watched now"
        finals.STATE_FILE.unlink()
        state["last_check"] = noon.timestamp() - 600
        assert not finals.due(noon, state, {}), "checked 10 min ago: not due"
        state["last_check"] = noon.timestamp() - 1801
        assert finals.due(noon, state, {})

        def results(marks, term_marks=None):
            sems = _record()
            for c in sems[0]["courses"]:
                if term_marks and c["code"] in term_marks:
                    c["mark"] = term_marks[c["code"]]
            transcript = portal.Result("transcript", True, figures={"cgpa": 50.0}, data={"semesters": sems})
            grades = portal.Result("grades", True, data={"results": [
                {"code": k, "name": "", "activity": "", "status": "", "mark": v, "passed": None}
                for k, v in marks.items()]})
            return grades, transcript

        state = finals.load()
        # 1) first reading of the term: just the status, nothing announced
        msgs = finals.evaluate(state, *results({}))
        assert len(msgs) == 1 and "Finals Watch" in msgs[0]["text"] and "0 of 3" in msgs[0]["text"]
        assert finals.evaluate(state, *results({})) == [], "nothing new: silence"

        # 2) a grade appears: one alert, in English, noting the retake it replaces
        msgs = finals.evaluate(state, *results({"0101221": 70}))
        assert len(msgs) == 1 and msgs[0]["text"].startswith("*Grade Released*")
        text = msgs[0]["text"]
        assert "Linear Algebra (1)" in text and "*Mark:* 70 · Passed" in text
        assert "replaces your earlier 35" in text and "1 of 3 grades published" in text
        assert finals.evaluate(state, *results({"0101221": 70})) == [], "the same grade is not announced twice"

        # 3) the last two appear (one below the pass mark, one below the floor): two alerts, then the summary
        msgs = finals.evaluate(state, *results({"0101221": 70, "0135220": 45, "0101272": 33}))
        assert [m["text"].split("\n")[0] for m in msgs] == ["*Grade Released*", "*Grade Released*",
                                                            "*Semester Results — First semester 2026/2027*"]
        assert "Below the 50 pass mark" in msgs[0]["text"] or "Below the 50 pass mark" in msgs[1]["text"]
        assert any("Recorded as 35" in m["text"] for m in msgs[:2])
        summary = msgs[2]["text"]
        assert "*Semester Average:* 50%" in summary
        assert "*New Cumulative GPA:* 57.5%  (+7.5)" in summary, summary
        assert "*Hours in your record:* 12  (was 9" in summary and "Marks under 35 are recorded as 35" in summary
        assert "Linear Algebra (1) 35 → 70" in summary and "Database Systems 35 → 45" in summary
        assert "the portal's own field still shows 50" in summary
        assert state["base"] == [50.0, 9.0], "the record before this term: what Grade Needed builds on"
        assert finals.evaluate(state, *results({"0101221": 70, "0135220": 45, "0101272": 33})) == []

        # 4) the portal corrects a mark: announced as an update, and the summary is redone
        msgs = finals.evaluate(state, *results({"0101221": 70, "0135220": 55, "0101272": 33}))
        assert msgs[0]["text"].startswith("*Grade Updated*") and "55  (was 45)" in msgs[0]["text"]
        assert "*New Cumulative GPA:* 60%" in msgs[-1]["text"]

        # marks the results page lacks are taken from the transcript's current block
        fresh = finals.load()
        fresh["term"] = ""
        msgs = finals.evaluate(fresh, None, results({}, {"0101221": 70, "0135220": 45, "0101272": 33})[1])
        assert [m["text"].split("\n")[0][:10] for m in msgs] == ["*Finals Wa", "*Semester "], \
            "everything already out when the watch starts: the status, then the summary at once"

        # a new term starts over
        sems = _record()
        sems[0]["term"] = "Second semester 2026/2027"
        transcript = portal.Result("transcript", True, data={"semesters": sems})
        msgs = finals.evaluate(state, None, transcript)
        assert state["term"] == "Second semester 2026/2027" and "0 of 3" in msgs[0]["text"]

        # an unreadable transcript is an error for the caller, not silence
        try:
            finals.evaluate(state, None, portal.Result("transcript", True, data={}))
        except portal.PortalError:
            pass
        else:
            raise AssertionError("expected PortalError")

        # check(): saves the state on success, leaves it alone when the portal fails
        state = finals.load()
        fetched = []
        msgs, state = finals.check(lambda sections: fetched.append(sections) or dict(
            zip(("grades", "transcript"), results({"0101221": 70}))), state)
        assert fetched == [["grades", "transcript"]] and state["last_check"] > 0
        assert finals.load()["last_check"] == state["last_check"]
        before = finals.load()

        def boom(sections):
            raise portal.PortalError("The portal refused the sign-in: Incorrect username or password.")
        try:
            finals.check(boom, finals.load())
        except portal.PortalError:
            pass
        else:
            raise AssertionError("expected PortalError")
        assert finals.load() == before

        kept = finals.load()
        assert (kept["published"], kept["total"]) == (1, 3), "what the app's Finals Watch shows"


def test_the_all_year_watch_takes_an_odd_reading_calmly():
    """Read all year, the watch meets what a reading made only in the finals never did: one mark out early, a
    postponed term, a mark gone for a moment, a code wanted in the middle of a term."""
    from uninotifier import finals, portal

    def transcript(marks, courses=None):
        sems = _record()
        if courses is not None:
            sems[0]["courses"] = courses
        for c in sems[0]["courses"]:
            c["mark"] = marks.get(c["code"], c["mark"])
        return portal.Result("transcript", True, data={"semesters": sems})

    assert not finals.marks_coming_out({"published": 1, "total": 6, "complete": False}), \
        "one early mark is not the finals: Today keeps its lectures"
    assert finals.marks_coming_out({"published": 3, "total": 6, "complete": False})
    assert not finals.marks_coming_out({"published": 6, "total": 6, "complete": True})

    everything = {"0101221": 70, "0135220": 45, "0101272": 60}
    state = {"off": False, "term": "", "seen": {}, "baselined": False, "reported": False}
    finals.evaluate(state, None, transcript(everything))
    assert state["complete"]
    assert finals.evaluate(state, None, transcript({})) == [] and state["complete"] and state["published"] == 3, \
        "a mark missing from one reading is not taken back"

    kept = dict(state)
    assert finals.evaluate(state, None, transcript({}, courses=[])) == [] and state == kept, \
        "a postponed term has no courses: nothing to watch, and no failure"

    keep = finals.STATE_FILE
    with tempfile.TemporaryDirectory() as tmp:
        finals.STATE_FILE = Path(tmp) / "finals.json"
        try:
            start = datetime(2026, 11, 10, 12, 0).timestamp()
            assert finals.note_code_asked(start, sch={})
            assert not finals.note_code_asked(start + 23 * 3600, sch={}), "outside the finals: once a day"
            assert finals.note_code_asked(start + 25 * 3600, sch={})
        finally:
            finals.STATE_FILE = keep


def test_a_new_files_message_names_where_it_was_filed():
    """Where a new file is filed is part of its message: the course folder and what kind of folder it is; the
    personal folder and anything outside the archive are never named."""
    from uninotifier import archive
    root = archive.ARCHIVE_ROOT
    assert archive.destination(root / "Big Data" / archive.LECTURES / "Chapter 1.pdf") == \
        "`Big Data/01_Lectures` (Lectures & Slides)"
    assert archive.destination(root / "Big Data" / archive.ASSIGNMENTS / "HW1" / "a.zip") == \
        "`Big Data/02_Assignments` (Assignments & Projects)"
    assert archive.destination(root / archive.GENERAL / "My timetable.pdf") is None, "the personal folder is not a filing place"
    assert archive.destination(Path("C:/Windows/x.txt")) is None and archive.destination(root / "Big Data") is None


def test_a_finals_check_tells_each_grade_and_why_it_could_not_read():
    """A Finals Watch reading (the app's Check grades, or its own clock): the first one says it started, each grade
    found is told once, kept in Updates as a grade (so the phone is told), the Grade Needed base and this term's
    marks follow, and the portal lock is always given back. A reading that fails says why: at once when you asked,
    now and then when it was automatic. The portal busy with your own sign-in is no failure: nothing is said."""
    from uninotifier import feed, finals, portal
    from uninotifier.bot import finals_flow, portal_flow

    def results(marks):
        grades = portal.Result("grades", True, data={"results": [
            {"code": k, "name": "", "activity": "", "status": "", "mark": v, "passed": None} for k, v in marks.items()]})
        return {"grades": grades, "transcript": portal.Result("transcript", True, figures={"cgpa": 50.0},
                                                              data={"semesters": _record()})}

    told, kept, locked = [], [], []
    reading = {"marks": {}, "error": None}

    def fetch_many(sections, ask, **kwargs):
        if reading["error"]:
            raise reading["error"]
        return results(reading["marks"])

    with tempfile.TemporaryDirectory() as tmp:
        keep = (finals.STATE_FILE, portal.fetch_many, notifier.send_message, feed.record, portal_flow.lock_grades,
                portal_flow.sync_base, portal_flow.sync_retakes)
        finals.STATE_FILE = Path(tmp) / "finals.json"
        portal.fetch_many = fetch_many
        notifier.send_message = lambda text, picture=None: told.append(text) or True
        feed.record = lambda kind, text, url=None, extra=None: kept.append((kind, text)) or True
        portal_flow.lock_grades = lambda marks: locked.append(dict(marks))
        portal_flow.sync_base = portal_flow.sync_retakes = lambda *a: None

        def check(manual=True):
            told.clear()
            kept.clear()
            assert portal_flow._portal_lock.acquire(blocking=False)
            finals_flow.run_finals_check(manual)
            assert not portal_flow._portal_lock.locked(), "the lock is given back"

        try:
            check()
            assert len(told) == 1 and "Finals Watch" in told[0] and "0 of 3" in told[0]
            assert kept == [("grade", told[0])], "kept as a grade: the phone is told"

            reading["marks"] = {"0101221": 70}
            check()
            assert told[0].startswith("*Grade Released*") and kept[0][0] == "grade"
            assert locked[-1] == {"0101221": 70}, "Grade Needed takes the published mark"
            assert locked[-2] == {"0135220": None, "0101272": None}, \
                "a course with no mark this term carries none: a retake never keeps the failed one"
            check()
            assert told == [] and kept == [], "nothing new: nothing told"

            reading["error"] = portal.PortalError("The portal refused the sign-in: Incorrect username or password.")
            check()
            assert len(told) == 1 and "couldn't read the portal" in told[0] and "Incorrect username" in told[0]
            assert kept == [], "a failure is said, never kept as a grade"
            check(manual=False)
            assert told == [], "an automatic one says so only now and then"
            state = finals.load()
            state["failure_notice"] = 0
            state["failing_since"] -= finals.QUIET_FAILURE_SECONDS
            finals.save(state)
            check(manual=False)
            assert len(told) == 1

            reading["error"] = portal.PortalBusy("You are signed in yourself.")
            check()
            assert told == [], "your own sign-in comes first: nothing to say"
        finally:
            (finals.STATE_FILE, portal.fetch_many, notifier.send_message, feed.record, portal_flow.lock_grades,
             portal_flow.sync_base, portal_flow.sync_retakes) = keep


def test_a_plan_status_the_program_does_not_know_is_never_guessed():
    """Another student's plan can carry a status word not met before (an equivalence, a withdrawal).
    Such a course is shown with the portal's own word, is not counted as this term's or as failed,
    and is never offered for registration; the hours stay the portal's own totals."""
    from uninotifier import degreeplan, registration

    categories = [list(c) for c in REGISTRATION_PLAN]
    categories[2] = ["متطلبات تخصص (اختيارية)", 3, 0, 3, [("معادلة", "0900331", "أمن الشبكات", 3),
                                                          ("", "0900332", "الحوسبة السحابية", 3)]]
    plan = degreeplan.parse(_plan_html(categories))
    course = next(c for cat in plan["categories"] for c in cat["courses"] if c["code"] == "0900331")
    assert course["status"] == "other" and course["status_text"] == "معادلة"
    known = degreeplan.progress(degreeplan.parse(_plan_html(REGISTRATION_PLAN)))
    assert degreeplan.progress(plan) == known, "the figures are the portal's totals: the unknown word changes none"

    advice = registration.advise(plan)
    entry = next(e for e in advice["entries"] if e["course"]["code"] == "0900331")
    assert entry["state"] == "blocked", "never offered: the Register page lists open courses only"
    military = [list(c) for c in REGISTRATION_PLAN]
    military[0][4] = [("معادلة", *c[1:]) if c[1] == "0900103" else c for c in military[0][4]]
    entry = next(e for e in registration.advise(degreeplan.parse(_plan_html(military)))["entries"] if e["course"]["code"] == "0900103")
    assert entry["state"] == "blocked" and entry["reason"] == "", "its status blocks it, not a rule the portal skips"


def test_registration_plan():
    """What to register next term, from the plan and its prerequisites: this term's courses count
    as passed, a failed course comes first, a course is held back until what comes before it is
    passed, training and the project wait for the final year, and the hours follow the term."""
    import inspect
    from uninotifier import degreeplan, registration

    plan = degreeplan.parse(_plan_html(REGISTRATION_PLAN))
    by_code = {c["code"]: c for cat in plan["categories"] for c in cat["courses"]}
    assert by_code["0900212"]["prereqs"] == ["0900211"] and by_code["0900101"]["prereqs"] == []
    assert by_code["0900352"]["prereqs"] == ["0900251"], "a name with brackets of its own"
    assert degreeplan.prerequisites("(0900211 مبادئ البرمجة)(0900251 قواعد البيانات (1))") == ["0900211", "0900251"]

    advice = registration.advise(plan)
    state = {e["course"]["code"]: e for e in advice["entries"]}
    assert advice["left"] == 22, "3 + (16 - 3 this term) + 3 elective + 3 remedial owed"
    assert "0900251" not in state and "0900101" not in state, "this term's and the passed courses are not offered"
    assert [e["course"]["code"] for e in advice["entries"]][:2] == ["0900002", "0900212"], "remedial, then the retake"
    assert state["0900212"]["kind"] == "retake" and state["0900212"]["state"] == "open"
    assert state["0900313"]["state"] == "blocked", "the course before it is not passed"
    assert state["0900352"]["state"] == "if", "open once this term's course is passed"
    assert state["0900314"]["state"] == "open", "a prerequisite the plan does not list holds nothing back"
    assert state["0900490"]["state"] == "blocked" and state["0900490"]["approval"] and state["0900490"]["reason"] == "senior"
    assert state["0900313"]["reason"] == "" and state["0900103"]["reason"] == "military"
    assert state["0900492"]["state"] == "blocked" and state["0900103"]["state"] == "blocked"
    assert not advice["graduating"]
    open_ones = [e for e in advice["entries"] if e["state"] != "blocked"]
    assert registration._reachable(open_ones, {"متطلبات تخصص (اختيارية)": 3}) == 15, \
        "remedial 3 + retake 3 + two majors 6 + ONE elective 3"

    # electives beyond what the category needs never make a term look like the last one
    surplus = [["متطلبات تخصص (اجبارية)", 6, 0, 6, [("", "0900401", "مادة أولى", 3),
                                                  ("", "0900402", "مادة ثانية", 3, "(0900401 مادة أولى)")]],
               ["متطلبات تخصص (اختيارية)", 3, 0, 3, [("", f"090041{n}", f"اختيارية {n}", 3) for n in (1, 2, 3)]]]
    extra = registration.advise(degreeplan.parse(_plan_html(surplus)))
    assert extra["left"] == 9 and not extra["graduating"], "3 held back: one elective of three counts, not all of them"

    # the graduation term: everything left fits and nothing waits — military science opens
    last = [list(c) for c in REGISTRATION_PLAN]
    last[1] = ["متطلبات تخصص (اجبارية)", 22, 18, 4, [(("مجتازة", *c[1:]) if c[1] not in ("0900490", "0900492") else c)
                                                    for c in REGISTRATION_PLAN[1][4]]]
    last[2] = ["متطلبات تخصص (اختيارية)", 3, 3, 0, [("مجتازة", "0900331", "أمن الشبكات", 3)]]
    last[3] = ["مواد استدراكية (اجبارية)", 6, 6, 0, [("معفاة", "0900001", "اللغة الانجليزية الاستدراكية", 3)]]
    final = registration.advise(degreeplan.parse(_plan_html(last)))
    assert final["left"] == 7
    assert not final["graduating"], "training and the project are still held back (under 90 passed): not the last term yet"
    # with only military science left it is the last term: it opens
    done = [list(c) for c in last]
    done[1] = ["متطلبات تخصص (اجبارية)", 22, 22, 0, [("مجتازة", *c[1:]) for c in REGISTRATION_PLAN[1][4]]]
    end = registration.advise(degreeplan.parse(_plan_html(done)))
    assert end["left"] == 3 and end["graduating"] and end["entries"][0]["state"] == "open"

    # the terms, in order
    assert registration.next_term("First semester 2030/2031") == ("Second semester 2030/2031", registration.REGULAR)
    assert registration.next_term("Second semester 2030/2031") == ("Summer semester 2030/2031", registration.SUMMER)
    assert registration.next_term("Summer semester 2030/2031") == ("First semester 2031/2032", registration.REGULAR)
    assert registration.latest_term([{"term": "Second semester 2029/2030"}, {"term": "First semester 2030/2031"},
                                     {"term": "Summer semester 2029/2030"}]) == "First semester 2030/2031"

    source = inspect.getsource(registration)
    assert "fetch" not in source and "playwright" not in source, "advice only: the portal is not touched"


def test_study_plan_from_the_portal():
    """The degree's hours come from the student's own plan on the portal — any major, any plan year —
    never from a fixed number: what is required, passed, registered this term, failed and left."""
    from uninotifier import degreeplan

    plan = degreeplan.parse(_plan_html())
    assert [c["name"] for c in plan["categories"]] == [name for name, *_ in PLAN_CATEGORIES], "each category once"
    first = plan["categories"][0]
    assert (first["required"], first["passed"], first["remaining"]) == (9, 3, 6)
    assert first["courses"][0] == {"code": "0900101", "name": "مهارات الدراسة", "hours": 3.0, "status": "passed",
                                   "prereqs": []}
    assert [c["status"] for cat in plan["categories"] for c in cat["courses"]] == [
        "passed", "in_progress", "open", "passed", "in_progress", "open", "open", "failed", "open", "open", "exempt", "exempt"]
    assert degreeplan.parse("<html><body><p>الصفحة الرئيسية</p></body></html>") is None

    # remedial courses are not degree hours; an elective registered beyond what its category needs adds nothing
    assert degreeplan.progress(plan) == {"degree": 22, "passed": 6, "remaining": 16, "term": 6, "term_courses": 2,
                                         "after": 10, "failed": 3, "failed_courses": 1}
    extra = [list(c) for c in PLAN_CATEGORIES]
    extra[1][4] = [("قيد الدراسة", *course[1:]) if course[0] == "" else course for course in extra[1][4]]
    crowded = degreeplan.progress(degreeplan.parse(_plan_html(extra)))
    assert crowded["term"] == 12 and crowded["after"] == 10, "three electives registered, the category needs one more"

    assert degreeplan.english("متطلبات تخصص (اختيارية)") == "Major · Elective"
    assert degreeplan.english("م. عائلة تخصص (اجبارية)") == "Major Family · Compulsory"
    assert degreeplan.english("متطلبات الكلية (اجبارية)") == "Faculty · Compulsory"
    assert degreeplan.english("متطلبات حرة") == "Free" and degreeplan.english("مساقات متقدمة (اجبارية)") == "مساقات متقدمة (اجبارية)"

    # one that was not passed is a course on top of the plan: its hours are said, apart from the degree's
    owed = [list(c) for c in PLAN_CATEGORIES]
    owed[3] = ["مواد استدراكية (اجبارية)", 9, 3, 6, [("مجتازة", "0900001", "اللغة الانجليزية الاستدراكية", 3),
                                                     ("قيد الدراسة", "0900002", "مهارات الحاسوب الاستدراكية", 3),
                                                     ("", "0900003", "اللغة العربية الاستدراكية", 3)]]
    behind = degreeplan.parse(_plan_html(owed))
    assert degreeplan.progress(behind)["degree"] == 22, "the degree's hours stay the plan's"
    assert degreeplan.placement(behind) | {"courses": None} == {"courses": None, "extra": 9, "left": 6, "term": 3}
    assert degreeplan.placement(degreeplan.parse(_plan_html())) | {"courses": None} == \
        {"courses": None, "extra": 0, "left": 0, "term": 0}, "exempt in every exam: nothing on top"
    done = degreeplan.parse(_plan_html([("متطلبات الكلية (اجبارية)", 3, 3, 0, [("مجتازة", "0900401", "مقدمة", 3)])]))
    assert degreeplan.placement(done) is None and degreeplan.progress(done)["remaining"] == 0


def test_a_course_taken_again_marks_its_old_attempt_replaced():
    """The app's record (web/data.terms_of): the term in progress first, then the others; a failed course taken again
    in a newer term has its old attempt marked replaced (the portal's own "repeated" column is honoured too), one
    failed and not taken again is not; the marks already published fill in the term in progress only."""
    from types import SimpleNamespace
    from uninotifier.web import data
    sems = _sample_transcript()
    names = SimpleNamespace(en={}, ar={}, ar_by_en={})
    terms = data.terms_of(sems, names)
    assert [t["in_progress"] for t in terms] == [True, False, False]
    old = {c["code"]: c for c in terms[2]["courses"]}
    assert old["0101221"]["repeated"] is True, "flagged by the portal, and taken again this term"
    assert old["0142251"]["repeated"] is True, "Databases: this term's attempt has another code (the portal did not flag it)"
    assert old["0112212"]["repeated"] is False, "Data Structures: failed and not taken again"
    assert old["0420155"]["repeated"] is False
    published = data.terms_of(sems, names, {"0135220": 74.0, "0142251": 99.0})
    assert {c["code"]: c["mark"] for c in published[0]["courses"]}["0135220"] == 74.0
    assert {c["code"]: c["mark"] for c in published[2]["courses"]}["0142251"] == 35, "only the term in progress"


def test_portal():
    """The registration portal is read on demand and by the bot's own watches, never by the scheduled check; its
    pages' tables and figures; the sign-in comes from .env; a fresh read keeps Grade Needed in step."""
    monitor = _package("uninotifier.monitor")
    from uninotifier import portal

    # on demand only: the scheduled monitor never touches the portal
    assert not hasattr(monitor, "portal")
    assert not re.search(r"^\s*(import|from)\s+portal\b", Path("monitor.py").read_text(encoding="utf-8"), re.M)

    raw = [[["Course", "Mark"], ["Big Data", " 85 "], ["", ""]],
           [["menu"], ["x"]],                         # a one-column table is layout, not data
           [["Code", "Name", "Hours"], ["1", "Databases", "3"]]]
    tables = portal_pages.clean_tables(raw)
    assert tables == [[["Course", "Mark"], ["Big Data", "85"]], [["Code", "Name", "Hours"], ["1", "Databases", "3"]]]
    text = "الساعات المنجزة: 33\nالمعدل التراكمي 72.5\nالرصيد: -1,250.50"
    assert portal_pages.find_figures(text) == {"passed_hours": 33.0, "cgpa": 72.5, "balance": -1250.5}
    assert portal_pages.find_figures("Passed credit hours 45 | Cumulative GPA 68.4 | Balance 120") == {
        "passed_hours": 45.0, "cgpa": 68.4, "balance": 120.0}
    assert portal_pages.find_figures("nothing useful") == {}

    # credentials: from .env, never asked for
    with tempfile.TemporaryDirectory() as tmp:
        portal.ENV_FILE = Path(tmp) / ".env"
        saved_env = {k: os.environ.pop(k, None) for k in ("PORTAL_USERNAME", "PORTAL_PASSWORD")}
        try:
            assert portal.credentials() is None
            portal.ENV_FILE.write_text("PORTAL_USERNAME=209900001\nPORTAL_PASSWORD=secret\n", encoding="utf-8")
            assert portal.credentials() == ("209900001", "secret")
        finally:
            for k, v in saved_env.items():
                if v is not None:
                    os.environ[k] = v

    # a fresh read, under the hood: the Grade Needed base and this term's retakes follow the portal; a record that
    # could not be read clears nothing
    from uninotifier import gpa
    from uninotifier.bot import portal_flow
    with tempfile.TemporaryDirectory() as tmp:
        keep_gpa = gpa.STATE_FILE
        gpa.STATE_FILE = Path(tmp) / "gpa.json"
        try:
            gpa.save({**gpa.load(), "courses": {"Linear Algebra (1)": gpa.new_course(), "Big Data": gpa.new_course()}})
            portal_flow.apply_syncs(portal.Result("transcript", True, b"png", tables,
                                                  {"passed_hours": 33.0, "cgpa": 72.5, "record_hours": 36.0,
                                                   "record_cgpa": 71.25, "base_cgpa": 71.25, "base_hours": 36.0},
                                                  data={"status": "منتظم", "retakes": {"0101221": 35.0}}))
            assert (gpa.load()["cgpa"], gpa.load()["passed_hours"], gpa.load()["base_source"]) == (71.25, 36.0, "portal")
            la = gpa.load()["courses"]["Linear Algebra (1)"]
            assert (la["retake"], la["old_grade"], la["retake_source"]) == (True, 35.0, "portal")
            assert not gpa.load()["courses"]["Big Data"]["retake"]
            portal_flow.apply_syncs(portal.Result("transcript", True, None, [], {"passed_hours": 33.0}))
            assert gpa.load()["courses"]["Linear Algebra (1)"]["retake"], "no retake data: nothing cleared"
        finally:
            gpa.STATE_FILE = keep_gpa
    assert not portal_flow._portal_lock.locked()


def test_maintenance_and_finals_pause():
    """A maintenance page is recognised (Arabic or English) and reported with a
    screenshot — the run ends cleanly, no exit code 1; an unexpected sign-in failure
    gets the screenshot too; a wrong password keeps its own message. Finals Watch
    pauses itself once every grade is published."""
    from datetime import timedelta

    from uninotifier import finals
    from uninotifier import maintenance
    monitor = _package("uninotifier.monitor")
    from uninotifier import portal
    from uninotifier import zuj_auth

    # what counts as a maintenance notice
    for text, phrase in (("الموقع قيد الصيانة حالياً، يرجى المحاولة لاحقاً", "قيد الصيانة"),
                         ("نعتذر، النظام تحت  الصيانة", "تحت الصيانة"),
                         ("This site is undergoing maintenance and is currently not available", "undergoing maintenance"),
                         ("Under Maintenance", "Under Maintenance"),
                         ("503 Service Unavailable", "Service Unavailable"),
                         ("502 Bad Gateway — nginx", "Bad Gateway")):
        assert maintenance.detect(text) == phrase, (text, maintenance.detect(text))
    for text in ("Dashboard · Big Data · Database Systems", "اسم المستخدم / كلمة المرور غير صحيحة",
                 "Incorrect username or password", "", None):
        assert maintenance.detect(text) is None, text

    with tempfile.TemporaryDirectory() as tmp:
        keep_snapshot = maintenance.SNAPSHOT
        maintenance.SNAPSHOT = Path(tmp) / "maintenance_snapshot.png"
        logging.disable(logging.CRITICAL)          # the simulated failures stay out of the real logs
        try:
            # unavailable(): reads the page, keeps the screenshot, never raises itself
            e = maintenance.unavailable(_FakePage("نعتذر، البوابة قيد الصيانة"), "registration portal",
                                        TimeoutError("Timeout 30000ms exceeded"))
            assert e.phrase == "قيد الصيانة" and e.png == b"PNG" and maintenance.SNAPSHOT.read_bytes() == b"PNG"
            text = maintenance.alert_text(e)
            assert text.startswith("*تعذر الدخول للبوابة، مرفق لقطة للشاشة الحالية للتحقق من الحالة*"), text
            assert "Under maintenance" in text and "قيد الصيانة" in text and _legacy_markdown_ok(text)
            e = maintenance.unavailable(_FakePage(broken=True), "e-learning portal", "the form never appeared")
            assert e.phrase is None and e.png is None and e.detail == "the form never appeared"
            text = maintenance.alert_text(e, "Try again later.")
            assert text.splitlines()[0] == maintenance.HEADLINE and "not a wrong password" in text
            assert "E-learning portal" in text and "مرفق لقطة" not in text, "no picture: no mention of one"
            assert _legacy_markdown_ok(text)

            # a failure on a page that is already inside the portal says so, instead of a bare timeout
            timeout = RuntimeError('Page.fill: Timeout 30000ms exceeded. Call log: - waiting for locator("input[type=\\"email\\"]")')
            e = maintenance.unavailable(_FakePage("Dashboard · Course overview"), "e-learning portal", timeout, signed_in=True)
            assert e.phrase is None and e.signed_in and "already signed in" in str(e)
            text = maintenance.alert_text(e)
            assert "Your password is fine" in text and "already inside the portal" in text, text
            assert "Call log" not in text and "locator" not in text and "Timeout 30000ms" in text, "no technical trace"
            assert "uninotifier.tools.login_refresh" in text and "next check tries again by itself" in text, text
            assert "not a wrong password" not in text and "Timeout 30000ms" in text and _legacy_markdown_ok(text), text
            e = maintenance.unavailable(_FakePage("Service Unavailable"), "e-learning portal", timeout, signed_in=True)
            assert "Under maintenance" in maintenance.alert_text(e), "a maintenance notice still wins"

            # the Moodle sign-in sorts its failures
            browser = monitor.Browser()
            keep_auth = monitor.is_authenticated
            try:
                for error, page_text, expected in (
                        (zuj_auth.InvalidCredentialsError("Your password is incorrect"), "", zuj_auth.InvalidCredentialsError),
                        (zuj_auth.MFARequiredError("2FA"), "", zuj_auth.MFARequiredError),
                        (RuntimeError("net::ERR_CONNECTION_RESET at https://login.microsoftonline.com"), "", RuntimeError),
                        (RuntimeError("net::ERR_CONNECTION_RESET"), "Service Unavailable", maintenance.PortalUnavailable),
                        (RuntimeError("Page.fill: Timeout 30000ms exceeded.\nCall log:\n  - waiting for locator('input')"),
                         "", maintenance.PortalUnavailable),
                        (zuj_auth.LoginError("Sign-in flow did not reach the portal"), "", maintenance.PortalUnavailable)):
                    browser._page = _FakePage(page_text)
                    monitor.is_authenticated = lambda page, error=error: (_ for _ in ()).throw(error)
                    try:
                        browser.sign_in()
                        raise AssertionError("should have raised")
                    except Exception as raised:
                        assert type(raised) is expected, (error, raised)
                # the same timeout, with the browser on the dashboard / on Microsoft's page / on the OIDC redirect
                for url, inside in (("https://elearning.zuj.edu.jo/my/", True),
                                    ("https://login.microsoftonline.com/common/oauth2/authorize", False),
                                    ("https://elearning.zuj.edu.jo/auth/oidc/?source=loginpage", False)):
                    browser._page = _FakePage("Dashboard", url=url)
                    monitor.is_authenticated = lambda page: (_ for _ in ()).throw(RuntimeError(
                        'Page.fill: Timeout 30000ms exceeded.\nCall log:\n  - waiting for locator("input[type=\\"email\\"]")'))
                    try:
                        browser.sign_in()
                        raise AssertionError("should have raised")
                    except maintenance.PortalUnavailable as raised:
                        assert raised.signed_in is inside, (url, raised.signed_in)
            finally:
                monitor.is_authenticated = keep_auth
                browser._page = None

            # the registration portal: a maintenance page instead of the sign-in form
            try:
                portal.login(_FakePage("Service Unavailable"), "u", "p", lambda *a: None)
                raise AssertionError("should have raised")
            except maintenance.PortalUnavailable as raised:
                assert raised.site == "registration portal" and raised.phrase == "Service Unavailable"

            # monitor.run: maintenance ends cleanly (exit 0) with the screenshot; then "back to normal"
            keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD", "run_scan",
                                                     "send_schedule_messages", "mfa_allowed", "send",
                                                     "SCAN_RETRY_SECONDS")}
            keep_summary = dict(monitor.SUMMARY)
            monitor.DATA_FILE = Path(tmp) / "saved_items.json"
            monitor.USERNAME = monitor.PASSWORD = "x"
            monitor.send_schedule_messages = lambda saved: None
            monitor.mfa_allowed = lambda saved: False
            monitor.SCAN_RETRY_SECONDS = (0, 0)
            pngs, texts, scans = [], [], []
            def sent(text, url=None, kind="other", picture=None):
                texts.append(text)
                if picture:
                    pngs.append((picture, text))
                return True
            monitor.send = sent
            course = {"1": {"name": "20261-Big Data-AllSec-3-", "url": "https://x/c"}}
            item = {"1-1": {"name": "Lecture 1", "type": "label", "course": "20261-Big Data-AllSec-3-", "cmid": "1",
                            "url": "https://x/mod/label/view.php?id=1", "hash": "h"}}
            monitor.save_data({**monitor.load_saved_data(), "courses": dict(course), "content": dict(item)})
            before = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))

            def failing(error):
                def run_scan(saved, notify_new, mfa_handler=None):
                    scans.append(1)
                    raise error
                return run_scan

            def exit_code():
                from uninotifier.monitor import config as mconfig
                kept = mconfig.FAILURE_BACKOFF_SECONDS
                mconfig.FAILURE_BACKOFF_SECONDS = 0          # these runs follow one another at once; the wait has its own test
                try:
                    monitor.run()
                except SystemExit as ex:
                    return ex.code
                finally:
                    mconfig.FAILURE_BACKOFF_SECONDS = kept
                return 0
            try:
                monitor.run_scan = failing(maintenance.PortalUnavailable(
                    "e-learning portal", "the session was refused", "Under Maintenance", b"PNG"))
                assert exit_code() == 0 and len(scans) == 1, "no crash, and no pointless retries"
                assert pngs[-1][0] == b"PNG" and "Under maintenance" in pngs[-1][1]
                assert "tell you when it's back" in pngs[-1][1] and monitor.SUMMARY["maintenance"] == "Under Maintenance"
                after = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
                assert after["content"] == before["content"] and after["courses"] == before["courses"], "state untouched"
                assert exit_code() == 0 and len(pngs) == 1, "a second maintenance run: no repeat alert (cooldown)"

                monitor.run_scan = failing(maintenance.PortalUnavailable(
                    "e-learning portal", "the form never appeared", None, b"PNG"))
                assert exit_code() == 1 and "the form never appeared (not a wrong password)" in pngs[-1][1]
                waiting = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))          # a failed run: the next ones wait
                waiting["failures"]["retry_at"] = time.time() + 600
                monitor.DATA_FILE.write_text(json.dumps(waiting), encoding="utf-8")
                tried = len(scans)
                monitor.run()
                assert len(scans) == tried, "within the pause no scan is made"
                waiting["failures"]["retry_at"] = 0
                monitor.DATA_FILE.write_text(json.dumps(waiting), encoding="utf-8")

                monitor.run_scan = failing(zuj_auth.InvalidCredentialsError("Your password is incorrect"))
                assert exit_code() == 1 and "Portal login failed" in texts[-1] and len(pngs) == 2, "no screenshot for a wrong password"

                monitor.SUMMARY.clear()
                monitor.run_scan = lambda saved, notify_new, mfa_handler=None: {
                    "courses": dict(course), "content": dict(item), "deadlines": {}, "artifacts": {}, "updates": {},
                    "edits": {}, "posts": {}, "forum_posts": {}, "submissions": {}, "link_changes": [],
                    "seconds": 1.0, "browser_used": False}
                assert exit_code() == 0 and any("Back to normal" in t for t in texts), texts
            finally:
                for k, v in keep.items():
                    setattr(monitor, k, v)
                monitor.SUMMARY.clear()
                monitor.SUMMARY.update(keep_summary)

            # the bot: a read of yours that meets maintenance says why, with the portal's own page
            from uninotifier.bot import portal_flow
            told, keep_send = [], notifier.send_message
            notifier.send_message = lambda text, picture=None: told.append((text, picture)) or True
            try:
                portal_flow.send_unavailable(maintenance.PortalUnavailable(
                    "registration portal", "the sign-in page shows a maintenance notice", "قيد الصيانة", b"PNG"),
                    "Try again later.")
                text, picture = told[-1]
                assert picture == b"PNG" and "Registration portal" in text and "Under maintenance" in text
                assert text.startswith("*تعذر الدخول للبوابة") and "Try again" in text
            finally:
                notifier.send_message = keep_send
        finally:
            maintenance.SNAPSHOT = keep_snapshot
            logging.disable(logging.INFO)

    # Finals Watch goes on after every grade is out: a correction and the next term are still seen
    with tempfile.TemporaryDirectory() as tmp:
        keep = (finals.STATE_FILE, finals.evaluate)
        finals.STATE_FILE = Path(tmp) / "finals.json"
        published = {"n": 2}

        def evaluate(state, grades, transcript):
            state.update(term="First semester 2026/2027", published=published["n"], total=3,
                         complete=published["n"] == 3)
            return [{"text": "*Grade Released*"}]
        finals.evaluate = evaluate
        try:
            today, noon = date.today(), datetime.combine(date.today(), datetime.min.time())
            sch = {"finals": {"from": str(today - timedelta(days=1)), "to": str(today + timedelta(days=20))}}
            state = finals.load()
            assert finals.active(noon, state, sch), "inside the window: the finals season"
            msgs, state = finals.check(lambda sections: {"transcript": None}, state)
            assert len(msgs) == 1 and finals.active(noon, state, sch), "2 of 3: still the season"
            published["n"] = 3
            msgs, state = finals.check(lambda sections: {"transcript": None}, state)
            assert [m["text"] for m in msgs] == ["*Grade Released*"], "nothing says it stopped"
            assert not finals.active(noon, state, sch), "every mark out: the season is over"
            later = noon.timestamp() + 10 ** 8
            assert finals.due(datetime.fromtimestamp(later), finals.load(), sch), "and the portal is still read"
        finally:
            finals.STATE_FILE, finals.evaluate = keep


def test_a_failed_finals_reading_outside_the_finals_is_told_only_after_a_day():
    """The watch runs all year and the portal is often away: outside the finals an automatic failure is not news
    until nothing has been read for a day. In the window, or with some marks out, it is said at once."""
    from uninotifier import finals

    now = datetime(2026, 11, 10, 12, 0).timestamp()
    hour = 3600
    state = {"off": False, "complete": False, "published": 0, "failure_notice": 0, "failing_since": now}
    assert not finals.failure_due(state, now, {})
    assert not finals.failure_due(state, now + 23 * hour, {})
    assert finals.failure_due(state, now + 24 * hour, {})
    state["failure_notice"] = now + 24 * hour
    assert not finals.failure_due(state, now + 47 * hour, {}) and finals.failure_due(state, now + 48 * hour, {}), "daily"
    state["failure_notice"] = 0
    assert finals.failure_due(state, now, {"finals": {"from": "2026-11-01", "to": "2026-11-30"}}), "in the window"
    assert finals.failure_due({**state, "published": 1}, now, {}), "some marks out"


def test_guest_lookup():
    """guest.py reads someone else's record and touches nothing of the owner's: the
    report lists passed and owed courses (a renumbered retake counts), the status,
    this term's retakes and the averages CGPA targets need."""
    from uninotifier import guest
    from uninotifier import portal

    semesters = [
        _guest_sem("First semester 2026/2027", [("0101221", "جبر خطي (1)", 3, None), ("0135220", "قواعد البيانات", 3, None),
                                           ("0135321", "البيانات الضخمة", 3, None)]),
        _guest_sem("First semester 2025/2026", [("0112212", "تراكيب البيانات", 3, 30), ("0135323", "تنقيب البيانات", 3, 72)], 51),
        _guest_sem("First semester 2024/2025", [("0101221", "جبر خطي (1)", 3, 35), ("0142251", "قواعد البيانات", 3, 20),
                                           ("0112220", "برمجة كينونية", 3, 75)], 43),
    ]
    result = portal.Result("transcript", True, None, [], {"passed_hours": 6.0, "cgpa": 52.0, "record_cgpa": 52.33,
                                                          "record_hours": 15.0}, [],
                           {"semesters": semesters, "status": "منتظم"})
    text = guest.build_report("202400001", result)
    assert "Cumulative GPA:       52.33%  (the portal shows 52%)" in text and "Passed credit hours:  6" in text
    assert "Academic status:      Regular / Good Standing" in text and "COURSES TAKEN — 2 passed" in text
    owed = text.split("FAILED AND NOT YET PASSED")[1].split("THIS TERM")[0]
    assert "0112212" in owed and "being retaken" not in owed.split("0112212")[1].split("\n")[0]
    assert "0142251" in owed and "→ being retaken this term" in owed.split("0142251")[1].split("\n")[0], \
        "renumbered Databases: same name, so it counts as retaken"
    assert "0101221  جبر خطي (1)  · 3h  retake — replaces 35" in text
    assert "0135220  قواعد البيانات  · 3h  retake — replaces 35" in text, "20 is recorded as 35"
    # targets: base = record before this term (3 attempts + 2 = 15 h); retakes replace, no extra hours
    plans = dict(guest.targets(semesters))
    base, hours = (30 * 0 + 35 * 3 + 35 * 3 + 75 * 3 + 35 * 3 + 72 * 3) / 15, 15     # failures floored at 35
    assert abs(plans[60]["needed"] - (60 * (hours + 3) - base * hours + 35 * 3 + 35 * 3) / 9) < 1e-9
    assert "TO REACH A CUMULATIVE GPA OF" in text and "60%  →" in text
    assert guest.build_report("x", portal.Result("transcript", True)).endswith("no courses could be read from it.")

    # the portal read: the guest's credentials, and nothing written to portal_debug/
    import inspect
    params = inspect.signature(portal.fetch_many).parameters
    assert "creds" in params and params["keep_debug"].default is True
    src = inspect.getsource(guest)
    for forbidden in (r"\bnotifier\b", r"gpa\.save", r"save_data", r"send_message", r"\breminders\b", r"set_base"):
        assert not re.search(forbidden, src), forbidden
    assert "keep_debug=False" in src and "creds=(username, password)" in src and "getpass" in src


def test_guest_summary_and_target_math():
    """The guest's major comes from the financial page's column (nothing else of that page is used), the
    hours left from `degree_hours` when the plan is known (never invented), and the target calculator
    follows the university's rules and agrees with the existing planner for the term in progress."""
    from uninotifier import guest

    # --- the major
    table = [["", "الفصل الدراسي", "الحالة", "التخصص", "عدد الساعات", "الرصيد"],
             ["", "الفصل الأول 2026/2027", "منتظم", "نظم المعلومات", "18", "د.أ1250"],
             ["", "الفصل الثاني 2025/2026", "منتظم", "علم الحاسوب", "12", "د.أ0"]]
    assert portal_pages.parse_major([table]) == "نظم المعلومات", "the newest semester's"
    assert portal_pages.parse_major([[["الفصل الدراسي", "الرصيد"], ["x", "1"]]]) is None
    assert portal_pages.parse_major([[["التخصص"], [""], ["12"], ["علم الحاسوب"]]]) == "علم الحاسوب", "empty and numeric cells skipped"
    assert portal_pages.parse_major([]) is None

    # --- degree_hours is a setting like the others
    from uninotifier import schedule
    base = {"days": {}, "degree_hours": 132}
    assert schedule.validate(base) == [] and schedule.validate({"days": {}, "degree_hours": 132.5}) == []
    assert schedule.validate({"days": {}, "degree_hours": None}) == [], "null = not set (the example's value)"
    for bad in ("132", 10, 500, True):
        assert schedule.validate({"days": {}, "degree_hours": bad}), bad
    assert "degree_hours" in schedule.KNOWN_KEYS

    # --- the trajectory: the same answer as the planner for this term, and the formula for more terms
    semesters = [
        _guest_sem("First semester 2026/2027", [("0101221", "جبر خطي (1)", 3, None), ("0135220", "قواعد البيانات", 3, None),
                                           ("0135321", "البيانات الضخمة", 3, None)]),
        _guest_sem("First semester 2025/2026", [("0112212", "تراكيب البيانات", 3, 30), ("0135323", "تنقيب البيانات", 3, 72)], 51),
        _guest_sem("First semester 2024/2025", [("0101221", "جبر خطي (1)", 3, 35), ("0142251", "قواعد البيانات", 3, 20),
                                           ("0112220", "برمجة كينونية", 3, 75)], 43),
    ]
    plans = dict(guest.targets(semesters))
    for target in guest.TARGETS:
        plan = guest.trajectory(semesters, target)
        n, hours, needed, verdict = plan["rows"][0]
        assert n == 1 and hours == 9.0 and abs(needed - plans[target]["needed"]) < 1e-9, (target, needed, plans[target])
    plan = guest.trajectory(semesters, 70)
    assert plan["in_progress"] and plan["term_hours"] == 9.0 and plan["base"][1] == 9.0, plan["base"]   # the two retaken courses left the record: 3 courses, 9 h
    two = plan["rows"][1]
    base_cgpa, base_hours = plan["base"]
    assert abs(two[2] - (70 * (base_hours + 18) - base_cgpa * base_hours) / 18) < 1e-9 and two[1] == 18.0
    assert plan["rows"][0][2] > plan["rows"][1][2] > plan["rows"][2][2], "more terms: a lower average is enough"

    # no term in progress: a full load (18 h) is assumed, and the verdicts
    done = [_guest_sem("First semester 2025/2026", [("1", "A", 3, 60)], 60)]
    nothing = guest.trajectory(done, 70)
    assert not nothing["in_progress"] and nothing["term_hours"] == 18 and abs(nothing["rows"][0][2] - (70 * 21 - 180) / 18) < 1e-9
    assert [guest.trajectory(done, t)["rows"][0][3] for t in (5, 40, 70, 100)] == ["secured", "pass", "ok", "out"]
    assert guest.trajectory([], 80)["rows"][0][2] == 80, "no record yet: the target itself"


def test_portal_session_is_reused_for_15_minutes():
    """The owner's portal session is kept after a read and reused within REUSE_SECONDS: the browser
    opens with its cookies and no sign-in happens. An ended session (the sign-in form comes back)
    signs in again; an older one is not even tried; a guest's sign-in never uses or touches it;
    a read that fails drops it."""
    from uninotifier import portal

    class Locator:
        def __init__(self, page, selector):
            self.page, self.selector = page, selector

        def count(self):
            return 0 if self.page.signed or "lognForm" not in self.selector else 1

    class Page:
        def __init__(self, signed):
            self.signed, self.url = signed, ""

        def goto(self, url, **kwargs):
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

    server = {"alive": True, "states": [], "fail": False}

    class Context:
        def __init__(self, state):
            self.page = Page(signed=bool(state) and server["alive"])

        def new_page(self):
            return self.page

        def storage_state(self):
            return {"cookies": [{"name": "JSESSIONID", "value": f"s{len(server['states'])}"}], "origins": []}

    class Browser:
        def new_context(self, storage_state=None, **kwargs):
            server["states"].append(storage_state)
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
        page.signed = True

    def goto_section(page, spec):
        if server["fail"]:
            raise RuntimeError("the page broke")
        return False

    keep = (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
            portal._keep_debug, portal.credentials, portal.SESSION_FILE)
    with tempfile.TemporaryDirectory() as tmp:
        _playwright_api.sync_playwright = lambda: Playwright()
        portal.login, portal._goto_section = login, goto_section
        portal._read = lambda page, script, default: default
        portal._screenshot = lambda page: b"png"
        portal._keep_debug = lambda *a: None
        portal.credentials = lambda: ("owner", "pw")
        portal.SESSION_FILE = Path(tmp) / "portal_session.json"
        try:
            portal.fetch_many(["transcript"], None)
            assert sign_ins == ["owner"] and server["states"] == [None] and portal.SESSION_FILE.exists()
            saved = json.loads(portal.SESSION_FILE.read_text(encoding="utf-8"))
            assert saved["state"]["cookies"][0]["value"] == "s1"

            portal.fetch_many(["balance"], None)
            assert sign_ins == ["owner"], "within 15 min: the session is reused, no sign-in"
            assert server["states"][-1]["cookies"][0]["value"] == "s1"

            server["alive"] = False                       # the portal ended it: the sign-in form comes back
            portal.fetch_many(["balance"], None)
            assert sign_ins == ["owner", "owner"], "an ended session signs in again, silently"

            server["alive"] = True
            saved = json.loads(portal.SESSION_FILE.read_text(encoding="utf-8"))
            saved["at"] -= portal.REUSE_SECONDS
            portal.SESSION_FILE.write_text(json.dumps(saved), encoding="utf-8")
            assert portal.saved_session() is None
            portal.fetch_many(["balance"], None)
            assert server["states"][-1] is None and len(sign_ins) == 3, "an old session is not even tried"

            before = portal.SESSION_FILE.read_text(encoding="utf-8")
            portal.fetch_many(["transcript"], None, creds=("guest", "gpw"), keep_debug=False)
            assert sign_ins[-1] == "guest" and server["states"][-1] is None, "a guest never uses the owner's session"
            assert portal.SESSION_FILE.read_text(encoding="utf-8") == before, "... nor replaces it"

            server["fail"] = True
            try:
                portal.fetch_many(["balance"], None)
                raise AssertionError("the failure must reach the caller")
            except RuntimeError:
                pass
            assert not portal.SESSION_FILE.exists(), "a failed read drops the session"
        finally:
            (_playwright_api.sync_playwright, portal.login, portal._goto_section, portal._read, portal._screenshot,
             portal._keep_debug, portal.credentials, portal.SESSION_FILE) = keep

    assert "JSESSIONID=<redacted>" in notifier.redact("Cookie: JSESSIONID=AbC123secret; Path=/")


def test_portal_answers_are_kept_for_the_app():
    """Transcript and Balance, as last read, are kept for the app (its Record, Degree plan and Grade Needed show that
    copy with its age): only a page that was reached, with its screenshot. Grades are never kept. A copy kept by an
    older version (with fields this one no longer has) still opens."""
    from uninotifier import portal
    from uninotifier.bot import portal_flow
    with tempfile.TemporaryDirectory() as tmp:
        keep = portal_flow.CACHE_DIR
        portal_flow.CACHE_DIR = Path(tmp) / "portal_cache"
        try:
            sems = _sample_transcript()
            portal_flow.save_cached(portal.Result("transcript", True, b"PNG-T", [], {"cgpa": 71.3},
                                                  data={"semesters": sems, "status": "منتظم"}))
            result, at = portal_flow.load_cached("transcript")
            assert result.png == b"PNG-T" and result.figures == {"cgpa": 71.3} and result.data["status"] == "منتظم"
            assert result.data["semesters"] == sems and time.time() - at < 60
            portal_flow.save_cached(portal.Result("balance", False, b"PNG", [], {"balance": 1.0}))
            portal_flow.save_cached(portal.Result("balance", True, None, [], {"balance": 1.0}))
            assert portal_flow.load_cached("balance") is None, "not reached, or no screenshot: not kept"
            portal_flow.save_cached(portal.Result("grades", True, b"PNG", data={"results": []}))
            assert portal_flow.load_cached("grades") is None and not list(portal_flow.CACHE_DIR.glob("grades*"))

            meta = next(portal_flow.CACHE_DIR.glob("transcript*.json"))
            saved = json.loads(meta.read_text(encoding="utf-8"))
            saved["result"]["lines"] = ["📅 *First semester 2026/2027*"]           # as an older version kept it
            meta.write_text(json.dumps(saved), encoding="utf-8")
            assert portal_flow.load_cached("transcript")[0].figures == {"cgpa": 71.3}
        finally:
            portal_flow.CACHE_DIR = keep


def test_the_balance_watch_tells_you_only_when_the_balance_changed():
    """First look: remembered, nothing said. Same balance: nothing. A balance you read yourself is remembered too (never news
    later). Changed: the old and the new amount, what it means, with the screenshot. An unreadable look says nothing and waits."""
    import importlib
    import tempfile
    from pathlib import Path
    import time
    from uninotifier import balance_watch, maintenance, notifier, portal
    balance_flow = importlib.import_module("uninotifier.bot.balance_flow")
    portal_flow = importlib.import_module("uninotifier.bot.portal_flow")
    sent = []
    keep = (balance_watch.STATE_FILE, portal.fetch_many, notifier.send_message, portal_flow.CACHE_DIR)
    try:
        folder = Path(tempfile.mkdtemp())
        balance_watch.STATE_FILE, portal_flow.CACHE_DIR = folder / "balance_watch.json", folder / "cache"
        notifier.send_message = lambda text, picture=None: sent.append(("png" if picture else "text", text)) or True

        def reads(total, png=b"PNG"):
            portal.fetch_many = lambda sections, ask, unattended: {"balance": portal.Result("balance", True, png, [], {"balance": total}, [])}

        assert balance_watch.due(now=1e9) and balance_watch.load() == {}
        reads(1700.0)
        assert balance_flow.check_once() is False and sent == [] and balance_watch.load()["total"] == 1700.0     # remembered
        looked = balance_watch.load()["checked"]
        assert not balance_watch.due(now=looked + 29 * 60) and balance_watch.due(now=looked + 30 * 60 + 1)
        assert balance_flow.check_once() is False and sent == []                                             # unchanged: silence
        reads(1500.0)
        assert balance_flow.check_once() is True and len(sent) == 1
        kind, text = sent[0]
        assert kind == "png" and "*Before:* 1,700 JD" in text and "*Now:* 1,500 JD" in text and "Down by 200 JD" in text
        assert balance_watch.load()["total"] == 1500.0
        sent.clear()
        reads(1900.0)
        assert balance_flow.check_once() is True and "Up by 400 JD" in sent[0][1] and "new fee" in sent[0][1]
        sent.clear()
        reads(1900.0, png=None)                                                                              # no screenshot: the text alone
        balance_watch.observe(1900.0, checked=False)
        reads(1850.0, png=None)
        assert balance_flow.check_once() is True and sent[0][0] == "text"
        reads(1850.0)                                                                                        # what you read yourself is not news
        portal_flow.apply_syncs(portal.Result("balance", True, b"P", [], {"balance": 1800.0}, []))
        sent.clear()
        reads(1800.0)
        assert balance_flow.check_once() is False and sent == [] and balance_watch.load()["total"] == 1800.0
        # the portal could not be read: nothing is said, the next look waits
        def down(sections, ask, unattended):
            raise maintenance.PortalUnavailable("portal", "down")
        portal.fetch_many = down
        assert balance_flow.check_once() is False and sent == [] and balance_watch.load()["total"] == 1800.0
        now = time.time()                       # ... five minutes, not the whole half hour and not at once
        assert not balance_watch.due(now=now + 4 * 60) and balance_watch.due(now=now + 5 * 60 + 1)
    finally:
        balance_watch.STATE_FILE, portal.fetch_many, notifier.send_message, portal_flow.CACHE_DIR = keep


def test_an_unattended_balance_look_also_refreshes_the_copy_the_app_shows():
    """The app shows the balance from the portal cache. The hourly look used to update only the watch's own note, so the app kept
    showing a days-old balance (1,227.5) after the real one had become 0. Every readable look now refreshes that copy too."""
    import importlib
    import tempfile
    from pathlib import Path
    from uninotifier import balance_watch, notifier, portal
    balance_flow = importlib.import_module("uninotifier.bot.balance_flow")
    portal_flow = importlib.import_module("uninotifier.bot.portal_flow")
    keep = (balance_watch.STATE_FILE, portal_flow.CACHE_DIR, portal.fetch_many, notifier.send_message)
    try:
        folder = Path(tempfile.mkdtemp())
        balance_watch.STATE_FILE, portal_flow.CACHE_DIR = folder / "balance_watch.json", folder / "cache"
        notifier.send_message = lambda text, picture=None: True

        def reads(total):
            portal.fetch_many = lambda sections, ask, unattended: {"balance": portal.Result("balance", True, b"PNG", [], {"balance": total}, [])}

        reads(1227.5)
        balance_flow.check_once()
        assert portal_flow.load_cached("balance")[0].figures["balance"] == 1227.5
        reads(0.0)                                                                       # paid: the app must say 0 at once
        assert balance_flow.check_once() is True
        assert portal_flow.load_cached("balance")[0].figures["balance"] == 0.0
        portal.fetch_many = lambda sections, ask, unattended: {"balance": portal.Result("balance", False, None, [], {}, [])}
        balance_flow.check_once()                                                        # an unreadable look keeps the last copy
        assert portal_flow.load_cached("balance")[0].figures["balance"] == 0.0
    finally:
        balance_watch.STATE_FILE, portal_flow.CACHE_DIR, portal.fetch_many, notifier.send_message = keep


def test_the_registration_page_is_read_and_watched():
    """The portal's e-registration page says 'غير مسموح التسجيل بهذه الفترة' while it is closed. The watch tells you ONCE,
    with the screenshot and the portal's link, when that sentence is gone; a first look that finds it closed is silent."""
    import importlib
    import tempfile
    from pathlib import Path
    from uninotifier import feed, notifier, portal, registration_watch
    registration_watch_flow = importlib.import_module("uninotifier.bot.registration_watch_flow")
    closed = portal.Result("registration", True, b"PNG")
    portal._interpret(None, closed, "التسجيل الالكتروني\nغير مسموح التسجيل بهذه الفترة\nجامعة الزيتونة")
    assert closed.data == {"open": False, "said": "غير مسموح التسجيل بهذه الفترة"}
    opened = portal.Result("registration", True, b"PNG")
    portal._interpret(None, opened, "التسجيل الالكتروني\nاختر الشعب\nجامعة الزيتونة")
    assert opened.data["open"] is True
    sent, kept = [], []
    keep = (registration_watch.STATE_FILE, portal.fetch_many, notifier.send_message, feed.record)
    try:
        registration_watch.STATE_FILE = Path(tempfile.mkdtemp()) / "registration_watch.json"
        notifier.send_message = lambda text, picture=None: sent.append((text, picture)) or True
        feed.record = lambda kind, text, url=None, extra=None: kept.append(url) or True
        portal.fetch_many = lambda sections, ask, unattended: {"registration": closed}
        assert registration_watch_flow.watch_once() is False and sent == [] and registration_watch.load()["open"] is False   # closed: silent
        assert registration_watch.due(now=registration_watch.load()["checked"] + 61) and not registration_watch.due(now=registration_watch.load()["checked"] + 30)
        portal.fetch_many = lambda sections, ask, unattended: {"registration": opened}
        assert registration_watch_flow.watch_once() is True and len(sent) == 1                                          # opened: told
        assert sent[0][0].startswith("*Registration is open!*") and sent[0][1] == b"PNG" and kept == [portal.LOGIN_URL]
        assert registration_watch_flow.watch_once() is False and len(sent) == 1                                          # ... once
    finally:
        registration_watch.STATE_FILE, portal.fetch_many, notifier.send_message, feed.record = keep


def test_the_portal_menu_fallback_never_presses_an_action():
    """When a section's address stops landing, the bot finds the page through the portal's menu — by the words of its links.
    During the registration period those words include "تأكيد التسجيل" (confirm) and "إلغاء التسجيل" (cancel): the shortest
    match, and an action. The bot only reads: such a link is never clicked, in any section; the plain entry is."""
    from uninotifier import portal

    class Entries:
        def __init__(self, page, texts):
            self.page, self.texts = page, texts

        def filter(self, has_text):
            return Entries(self.page, [t for t in self.texts if has_text.search(t)])

        def all_inner_texts(self):
            return list(self.texts)

        def nth(self, n):
            page, text = self.page, self.texts[n]

            class One:
                def click(self, timeout=None):
                    page.clicked.append(text)
            return One()

    class Page:
        def __init__(self, texts):
            self.texts, self.clicked = texts, []

        def locator(self, selector):
            return Entries(self, [t for t in self.texts if t not in self.clicked])

        def wait_for_load_state(self, *a, **k):
            pass

        def wait_for_timeout(self, ms):
            pass

        def evaluate(self, script):
            return []

    menu = ["تأكيد التسجيل", "إلغاء التسجيل", "Confirm registration", "التسجيل الالكتروني", "الرئيسية"]
    page = Page(menu)
    portal._open_section(page, portal.SECTIONS["registration"])
    assert page.clicked and page.clicked[0] == "التسجيل الالكتروني", page.clicked
    assert not any(portal.ACTION_WORDS.search(t) for t in page.clicked), page.clicked
    only_actions = Page(["تأكيد التسجيل", "حذف التسجيل", "سحب وإضافة التسجيل"])
    assert portal._open_section(only_actions, portal.SECTIONS["registration"]) is False and only_actions.clicked == []
    for section in portal.SECTIONS.values():                  # no section's own menu words are mistaken for an action
        for words in ("نتائج المواد", "السجل الأكاديمي", "السجل المالي", "التسجيل الالكتروني"):
            if re.search(section["match"], words):
                assert not portal.ACTION_WORDS.search(words), words


def test_exempt_courses_count_as_passed_whichever_way_the_portal_totals_them():
    """A placement exam above 80% exempts you from the COURSE itself. Its hours count as PASSED: the portal does so in its own totals
    (the remedial category: 9 required, 9 passed, all exempt); if a category's passed total leaves them out, they are added and the hours
    left lowered — what is required of you is never over-stated. The plan's total stays; a remedial exemption adds nothing."""
    from support import PLAN_CATEGORIES, _plan_html
    from uninotifier import degreeplan
    normal = degreeplan.parse(_plan_html())
    assert degreeplan.progress(normal)["degree"] == 22 and degreeplan.placement(normal)["extra"] == 0
    exempt_course = [("معفاة", "0900101", "مهارات الدراسة", 3), ("قيد الدراسة", "0900102", "الكتابة الأكاديمية", 3), ("", "0900103", "العمل التطوعي", 3)]
    # the portal counted it: the category says 3 passed, 6 left — nothing is added twice
    cats = [list(c) for c in PLAN_CATEGORIES]
    cats[0][4] = exempt_course
    counted = degreeplan.parse(_plan_html(cats))
    assert counted["categories"][0]["courses"][0]["status"] == "exempt"
    assert [counted["categories"][0][k] for k in ("passed", "remaining")] == [3, 6] and "exempt_added" not in counted["categories"][0]
    # the portal left it out: 0 passed, 9 left — the exempt 3 hours are passed now, 6 left
    cats[0][2], cats[0][3] = 0, 9
    left_out = degreeplan.parse(_plan_html(cats))
    assert [left_out["categories"][0][k] for k in ("passed", "remaining")] == [3, 6] and left_out["categories"][0]["exempt_added"] == 3
    assert degreeplan.progress(left_out)["passed"] == degreeplan.progress(counted)["passed"] == 6      # the same answer either way
    assert degreeplan.progress(left_out)["degree"] == 22                                              # the plan's total stays
