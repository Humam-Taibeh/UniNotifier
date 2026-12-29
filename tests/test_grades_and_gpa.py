"""Marks and the calculator: marks in files, the gradebook, Grade Needed."""

from support import (_approx, _record, SID)

import json
import tempfile
import time
from pathlib import Path

from uninotifier import gpa
from uninotifier import grades
from uninotifier import media


def test_grades():
    import docx
    import openpyxl

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Course marks"])
        ws.append(["No.", "Student ID", "Name", "Quiz (10)", "Mid (30)", "Total /40"])
        ws.append([1, 202300001, "Someone", 5, 20, 25])
        ws.append([2, 209900001.0, "Me", 9, 27, 36])
        wb.save(tmp / "marks.xlsx")
        g = grades.extract_grade(tmp / "marks.xlsx", SID)
        assert g and g["summary"] == "36/40", g
        assert ("Quiz (10)", "9/10") in g["details"] and ("Mid (30)", "27/30") in g["details"], g

        d = docx.Document()
        t = d.add_table(rows=2, cols=3)
        for c, v in zip(t.rows[0].cells, ["ID", "Name", "Mark (20)"]):
            c.text = v
        for c, v in zip(t.rows[1].cells, [SID, "Me", "17"]):
            c.text = v
        d.save(tmp / "mid.docx")
        g = grades.extract_grade(tmp / "mid.docx", SID)
        assert g and g["summary"] == "17/20", g

        (tmp / "list.csv").write_text(f"id,name,grade\n{SID},Me,88\n", encoding="utf-8")
        g = grades.extract_grade(tmp / "list.csv", SID)
        assert g and g["summary"] == "88", g

        (tmp / "other.csv").write_text("id,name,grade\n1,X,5\n", encoding="utf-8")
        assert grades.extract_grade(tmp / "other.csv", SID) is None
        assert grades.extract_grade(tmp / "slides.pdf", SID) is None

        # a PDF's table comes out as plain lines: the line holding the number is the answer
        def pdf(*lines):
            text = b"BT /F1 12 Tf 50 750 Td 14 TL " + b"".join(b"(" + l.encode("latin-1") + b") Tj T* " for l in lines) + b"ET"
            objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                       b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
                       b"/Resources << /Font << /F1 5 0 R >> >> >>",
                       b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream",
                       b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
            out, offsets = b"%PDF-1.4\n", []
            for n, body in enumerate(objects, 1):
                offsets.append(len(out))
                out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
            xref = len(out)
            out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
            out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
            return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)

        (tmp / "quiz1.pdf").write_bytes(pdf("No ID Name Quiz1", "1 202300001 Someone 3", f"2 {SID} Me 4.5", f"3 {SID}7 Other 1"))
        g = grades.extract_grade(tmp / "quiz1.pdf", SID)
        assert g and g["summary"] == "4.5" and g["details"] == [], "the mark, not the serial, number and name"
        (tmp / "others.pdf").write_bytes(pdf("No ID Name Quiz1", f"3 {SID}7 Other 1"))
        assert grades.extract_grade(tmp / "others.pdf", SID) is None, "a longer number that contains mine is not me"
        (tmp / "broken.pdf").write_bytes(b"not a pdf")
        assert grades.extract_grade(tmp / "broken.pdf", SID) is None

        # a sentence in a document, and a list typed with Arabic digits
        (tmp / "note.txt").write_text(f"Student {SID} got 18 out of 20\n", encoding="utf-8")
        assert grades.extract_grade(tmp / "note.txt", SID)["summary"] == "Student got 18 out of 20", "a sentence with two numbers, without yours"
        for line, told in ((f"3 Sara Ali {SID}", "3 Sara Ali"), (f"Sara Ali 17 {SID}", "Sara Ali 17"),
                           (f"18 {SID}", "18"), (f"{SID} passed 2nd exam", "passed 2nd exam"),
                           (f"5 {SID} Sara 17.5/20", "17.5/20"), (f"{SID}Sara 5", "5")):
            assert grades._from_line([line], SID) == told, (line, grades._from_line([line], SID))
        arabic = SID.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        (tmp / "ar.csv").write_text(f"الرقم,الاسم,العلامة\n{arabic},أنا,١٧\n", encoding="utf-8")
        assert grades.extract_grade(tmp / "ar.csv", SID)["summary"] == "17"

    update = media.build_update_message({"name": "Marks", "type": "resource", "course": "20261-Big Data-AllSec-3-"},
                                        None, None, grade={"summary": "36/40", "details": [("Mid (30)", "27/30")]})
    assert update.startswith("*Marks Detected:* *36/40*\n*File Updated*") and "• Mid (30): 27/30" in update, update


def test_gradebook_record():
    from uninotifier import gradebook

    sems = _record()
    record, hours = gradebook.cumulative(gradebook.attempts(sems))
    assert (record, hours) == (50.0, 9.0), "failed attempts count, at 35"
    assert gradebook.recorded(12) == 35 and gradebook.recorded(35) == 35 and gradebook.recorded(61) == 61

    # a retake replaces the old attempt — by code, or by name when the code changed — and hours aren't repeated
    marks = {"0101221": 70.0, "0135220": 45.0, "0101272": 33.0}
    rep = gradebook.season_report(sems, marks)
    assert rep["complete"] and rep["published"] == 3 and rep["total"] == 3
    assert rep["before"] == (50.0, 9.0)
    after, after_hours = rep["after"]
    assert after_hours == 12.0 and abs(after - (80 + 70 + 45 + 35) / 4) < 1e-9, "33 is recorded as 35"
    assert abs(rep["semester_average"] - 50.0) < 1e-9
    assert rep["replaced"] == [("0101221", "جبر خطي (1)", 35.0, 70.0), ("0135220", "قواعد البيانات", 35.0, 45.0)]
    assert rep["floored"] == [("تحليل عددي (1)", 33)]
    assert [c["passed"] for c in rep["courses"]] == [True, False, False]

    # partly published: the record only changes for what is out
    partial = gradebook.season_report(sems, {"0101221": 70.0})
    assert not partial["complete"] and partial["published"] == 1 and partial["semester_average"] == 70.0
    assert partial["after"] == (((80 + 70 + 35) * 3) / 9, 9.0)
    # a mark already on the transcript needs no overlay
    sems2 = _record()
    sems2[0]["courses"][0]["mark"] = 90
    assert gradebook.season_report(sems2, {})["published"] == 1
    assert gradebook.season_report([], {})["total"] == 0


def test_the_record_rule_is_proved_against_the_portal_on_every_record():
    """The cumulative average the bot computes is shown — and feeds Grade Needed — only when the
    same rule gives this record the figure the portal itself prints. A record it does not reproduce
    (another student's, with a kind of course not met before) gets the portal's own figure, said so."""
    from uninotifier import gradebook

    def sem(term, courses, average=None, cumulative=None):
        return {"term": term, "average": average, "cumulative": cumulative, "courses": [
            {"code": code, "name": name, "hours": hours, "mark": mark, "repeated": False,
             "passed": None if mark is None else mark >= 50} for code, name, hours, mark in courses]}
    now = sem("Term 3", [("0900301", "C", 3, None)], cumulative=71.7)          # in progress: last term's figure
    second = sem("Term 2", [("0900201", "B", 3, 35), ("0900202", "D", 3, 90)], average=62.5, cumulative=71.7)
    first = sem("Term 1", [("0900101", "A", 3, 80), ("0900102", "E", 3, 81.6)], average=80.8, cumulative=80.8)
    record = [now, second, first]

    check = gradebook.agreement(record)
    assert check["checked"] == 2 and check["ok"] is True and check["printed"] == 71.7, check
    assert abs(check["computed"] - 71.65) < 1e-9 and check["worst"] <= gradebook.PRINT_TOLERANCE
    figures = gradebook.record_figures(record)
    assert figures == {"record_cgpa": 71.65, "record_hours": 12, "base_cgpa": check["computed"], "base_hours": 12}

    # the same marks under a regulation the rule does not know (the portal's figure is another one)
    odd = [now | {"cumulative": 76.4}, second | {"cumulative": 76.4}, first]
    assert gradebook.agreement(odd)["ok"] is False
    assert gradebook.record_figures(odd) == {"unverified_cgpa": 71.65}, "no figure of the bot's own, no Grade Needed base"

    # an older semester that disagrees does not hide a newest one that agrees (the portal recalculated since)
    assert gradebook.agreement([now, second, first | {"cumulative": 99.0}])["ok"] is True
    # finals: every mark is in, but the portal's field still shows last term's figure — not a disagreement
    late = [sem("Term 3", [("0900301", "C", 3, 60)], average=60.0, cumulative=71.7), second, first]
    check = gradebook.agreement(late)
    assert check["ok"] is True and check["checked"] == 2 and check["printed"] == 71.7
    assert gradebook.record_figures(late)["record_cgpa"] == 69.32, "the new mark is in the bot's figure already"
    # nothing printed to compare with (a first term): the bot's figure stands, as before
    fresh = [sem("Term 1", [("0900101", "A", 3, 80)])]
    assert gradebook.agreement(fresh)["ok"] is None and gradebook.record_figures(fresh)["record_cgpa"] == 80.0
    assert gradebook.record_figures([now]) == {} and gradebook.agreement([])["checked"] == 0

    # an old row with no result (withdrawn, never graded) is not a course in progress
    old_gap = [now, sem("Term 2", [("0900201", "B", 3, None), ("0900202", "D", 3, 90)])]
    from types import SimpleNamespace
    from uninotifier.web import data
    terms = data.terms_of(old_gap, SimpleNamespace(en={}, ar={}, ar_by_en={}))
    assert [t["in_progress"] for t in terms] == [True, False], "only the newest term's"


def test_results_page_parser():
    from uninotifier import portal_pages

    grids = [{"heads": ["x"], "rows": []},
             {"heads": ["رمز المقرر", "اسم المقرر", "النشاط", "الحالة", "العلامة", "ناجح؟"],
              "rows": [["0101221", "جبر خطي (1)", "نظري", "مسجلة", "70", "\u2713"],
                       ["0135220", "قواعد البيانات", "نظري", "مسجلة", "", "\u2717"],
                       ["لا يوجد نتائج للمساقات المسجلة حاليا"]]}]
    rows = portal_pages.parse_results(grids)
    assert rows == [
        {"code": "0101221", "name": "جبر خطي (1)", "activity": "نظري", "status": "مسجلة", "mark": 70.0, "passed": True},
        {"code": "0135220", "name": "قواعد البيانات", "activity": "نظري", "status": "مسجلة", "mark": None, "passed": False}]
    assert portal_pages.parse_results([{"heads": ["رمز المقرر", "العلامة"], "rows": [["لا يوجد نتائج"]]}]) == []


def test_a_course_cannot_be_asked_for_more_than_it_can_still_reach():
    """Coursework 30 of 50 leaves 80 at best: the target is shared out so that course gives
    what it can and the others make up for it; out of reach is said from the real ceilings."""
    def course(marks=None):
        return dict(gpa.new_course(), syllabus=[["Coursework", 50.0], ["Final", 50.0]] if marks is not None else None,
                    marks=marks or {})
    courses = {"Lost Twenty": course({"Coursework": 30.0}), "No Syllabus": course(), "Lost Five": course({"Coursework": 45.0})}
    assert [gpa.ceiling(c) for c in courses.values()] == [80.0, 100.0, 95.0]
    even = gpa.plan(courses, 70, "semester")
    assert even["status"] == "reachable" and set(even["each"].values()) == {70.0}, "below every ceiling: shared equally"
    tilted = gpa.plan(courses, 85, "semester")
    assert tilted["status"] == "reachable" and tilted["each"] == {"Lost Twenty": 80.0, "No Syllabus": 87.5, "Lost Five": 87.5}
    assert abs(tilted["semester"] - 85) < 1e-9, "the shares still come to the target"
    beyond = gpa.plan(courses, 92, "semester")
    assert beyond["status"] == "out_of_reach" and abs(beyond["semester"] - 275 / 3) < 1e-9,         "80 + 100 + 95 is the most: 92 cannot be reached although it is under 100"
    from uninotifier.web import actions
    keep = (gpa.load, gpa.save)
    state = dict(gpa.load(), courses=courses)
    gpa.load, gpa.save = (lambda: state), (lambda s: None)
    try:
        found, problem = actions.gpa_plan({"target": 85, "scope": "semester"})
        assert not problem and found["status"] == "reachable" and found["each"]["Lost Twenty"] == 80.0
        assert found["ceilings"]["Lost Twenty"] == 80.0 and found["each"]["No Syllabus"] == 87.5, found
        assert actions.gpa_plan({"target": 92, "scope": "semester"})[0]["status"] == "out_of_reach"
    finally:
        gpa.load, gpa.save = keep


def test_gpa_formulas():
    from uninotifier import gpa

    def course(hours=3, grade=None, retake=False, old=None):
        return {**gpa.new_course(), "hours": hours, "grade": grade, "retake": retake, "old_grade": old}

    courses = {"A": course(3, 80), "B": course(3, 60), "C": course(2, 90), "D": course()}
    assert _approx(gpa.semester_average(courses), 75.0), "ungraded courses are left out"
    assert gpa.semester_average({"D": course()}) is None
    assert gpa.DEFAULT_HOURS == 3 and gpa.PASS_MARK == 50
    assert not hasattr(gpa, "SCHOLARSHIP_MARK") and not hasattr(gpa, "standing")

    # CGPA = (CGPA * passed + semester average * semester hours) / (passed + semester hours)
    assert _approx(gpa.cumulative(courses, 70, 30), (70 * 30 + 75 * 8) / 38)
    assert gpa.cumulative(courses, None, None) is None and gpa.cumulative(courses, None, 30) is None
    assert _approx(gpa.cumulative(courses, None, 0), 75.0), "a first semester needs no CGPA"

    # a retake replaces the old grade in the points and adds no hours
    retake = {"R": course(3, 80, True, 55)}
    assert _approx(gpa.cumulative(retake, 70, 30), (70 * 30 - 55 * 3 + 80 * 3) / 30)
    mixed = {**retake, "A": course(3, 80)}
    assert _approx(gpa.cumulative(mixed, 70, 30), (70 * 30 - 55 * 3 + 80 * 3 + 80 * 3) / 33)
    assert _approx(gpa.semester_average(mixed), 80.0), "retakes still count in the semester average"

    # grade from marks once every part has one
    c = {**gpa.new_course(), "syllabus": [["Midterm", 30.0], ["Final", 70.0]], "marks": {"Midterm": 24.0}}
    assert gpa.course_grade(c) is None
    c["marks"]["Final"] = 50.0
    assert gpa.course_grade(c) == 74.0
    c["grade"] = 80.0
    assert gpa.course_grade(c) == 80.0, "a grade typed by hand wins"

def test_retake_replacement_in_plan():
    """A retaken course's old (recorded) grade leaves the weighted sum and its hours
    count once; retakes found on the portal are synced, hand-set ones left alone."""
    from uninotifier import gpa

    with tempfile.TemporaryDirectory() as tmp:
        keep = gpa.STATE_FILE
        gpa.STATE_FILE = Path(tmp) / "gpa.json"
        try:
            gpa.save({**gpa.load(), "courses": {"Calculus": gpa.new_course(), "Physics": gpa.new_course(),
                                                "Ethics": dict(gpa.new_course(), retake=True, old_grade=55.0)}})
            assert gpa.sync_retakes({"Calculus": 35.0, "Not here": 40.0}) == ["Calculus"]
            courses = gpa.load()["courses"]
            assert (courses["Calculus"]["retake"], courses["Calculus"]["old_grade"]) == (True, 35.0)
            assert courses["Ethics"]["retake"] and courses["Ethics"].get("retake_source") is None, "hand-set: untouched"
            # base: 70% over 30 h, which includes Calculus's 35 and Ethics's 55 (3 h each).
            # target CGPA 72: hours = 30 + 3 (Physics only) = 33; points = 72*33 = 2376
            # = 70*30 - 35*3 - 55*3 + 9x  ->  x = (2376 - 2100 + 105 + 165) / 9 = 60.67
            result = gpa.plan(courses, 72, "cgpa", 70.0, 30.0)
            assert abs(result["needed"] - 546 / 9) < 1e-9 and abs(result["cgpa"] - 72) < 1e-9, result
            # once Calculus's new mark is published it replaces the 35
            gpa.record_portal_grades({"Calculus": 80.0})
            result = gpa.plan(gpa.load()["courses"], 72, "cgpa", 70.0, 30.0)
            assert abs(result["needed"] - (2376 - 2100 + 105 + 165 - 240) / 6) < 1e-9, result
            assert gpa.sync_retakes({}) == ["Calculus"] and not gpa.load()["courses"]["Calculus"]["retake"], \
                "no longer listed on the portal: cleared"
        finally:
            gpa.STATE_FILE = keep


def test_a_course_registered_for_next_term_is_not_counted_in_this_term():
    """The portal's study plan marks a course registered ahead "in progress", like this term's. Which term it is comes
    from the record: yours and a friend's show it as next term, out of this term's hours, and as this term's once
    that term starts; without a term registered ahead nothing changes."""
    from datetime import date
    from types import SimpleNamespace
    from uninotifier import portal_pages, regdriver
    from uninotifier.web import data, guest, register

    def planned(code, status):
        return {"code": code, "name": "course " + code, "hours": 3.0, "status": status, "prereqs": []}

    def term(name, *courses):
        return {"term": name, "courses": [{"code": c, "name": "course " + c, "hours": 3.0, "mark": m,
                                           "passed": None if m is None else m >= 50} for c, m in courses]}

    plan = {"categories": [{"name": "invented", "required": 15.0, "passed": 0.0, "remaining": 15.0, "courses": [
        planned("9000001", "in_progress"), planned("9000002", "in_progress"), planned("9000003", "in_progress"),
        planned("9000004", "open"), planned("9000005", "open")]}]}
    now = term("First semester 2020/2021", ("9000001", None))
    old = term("Second semester 2019/2020", ("9000003", 30))
    nxt = term("Second semester 2099/2100", ("9000002", None), ("9000003", None))
    today = date(2098, 12, 16)
    kept = {"plan": plan, "semesters": [now, old], "ahead": [nxt]}

    fixed, ahead = portal_pages.plan_of(kept, today)
    status = {c["code"]: c["status"] for c in fixed["categories"][0]["courses"]}
    assert status == {"9000001": "in_progress", "9000002": "open", "9000003": "failed", "9000004": "open", "9000005": "open"}
    assert set(ahead) == {"9000002", "9000003"}
    assert plan["categories"][0]["courses"][1]["status"] == "in_progress", "the kept answer is not changed"
    assert portal_pages.plan_of({"plan": plan, "semesters": [nxt, now, old]}, today) == (fixed, ahead), "an older copy"
    assert portal_pages.plan_of(kept, date(2100, 3, 1)) == (plan, {}), "that term has started"
    assert portal_pages.plan_of({"plan": plan, "semesters": [now, old]}, today) == (plan, {}), "nothing registered ahead"
    assert portal_pages.plan_of({"semesters": [now]}, today) == (None, {})
    failed_now = term("First semester 2020/2021", ("9000001", 30))
    again = {"plan": plan, "semesters": [failed_now], "ahead": [term("Second semester 2099/2100", ("9000001", None))]}
    fixed_again, coming = portal_pages.plan_of(again, today)
    assert fixed_again["categories"][0]["courses"][0]["status"] == "failed" and set(coming) == {"9000001"}, \
        "failed this term and registered again: next term's"
    renamed = {"categories": [{**plan["categories"][0], "courses": [
        {**planned("1000001", "in_progress"), "name": "برمجة حاسوب متقدمة"}]}]}
    older = term("Second semester 2099/2100", ("0900001", None))
    older["courses"][0]["name"] = "برمجة الحاسوب المتقدمة"
    assert set(portal_pages.plan_of({"plan": renamed, "semesters": [now], "ahead": [older]}, today)[1]) == {"1000001"}, \
        "listed under an older code and title"
    both = {"plan": plan, "semesters": [now, old], "ahead": [term("Second semester 2099/2100", ("9000001", None))]}
    assert portal_pages.plan_of(both, today)[0]["categories"][0]["courses"][0]["status"] == "in_progress", "taken now too"

    with tempfile.TemporaryDirectory() as tmp:
        keep = (data.TRANSCRIPT_FILE, register.LOOK_FILE)
        data.TRANSCRIPT_FILE, register.LOOK_FILE = Path(tmp) / "transcript.json", Path(tmp) / "register_look.json"
        try:
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": kept}}), encoding="utf-8")
            d = data.degree()
            assert [c["code"] for c in d["this_term"]] == ["9000001"]
            assert {c["code"] for c in d["next_term"]} == {"9000002", "9000003"}
            assert d["progress"]["term"] == 3 and d["progress"]["next"] == 6
            register.LOOK_FILE.write_text(json.dumps({"at": time.time(), "rows": [
                {"code": "9000002", "name": "course 9000002", "portal_name": "an older title", "hours": 3}]}), encoding="utf-8")
            d = data.degree()
            assert next(c for c in d["next_term"] if c["code"] == "9000002")["also"] == "an older title", \
                "what Register's look says of the course is kept"
            register.LOOK_FILE.unlink()
            data.TRANSCRIPT_FILE.write_text(json.dumps({"at": 1, "result": {"data": {"plan": plan, "semesters": [now, old]}}}),
                                            encoding="utf-8")
            d = data.degree()
            assert d["next_term"] == [] and len(d["this_term"]) == 3, "not registered ahead: no next term at all"
        finally:
            data.TRANSCRIPT_FILE, register.LOOK_FILE = keep

    record = SimpleNamespace(data=dict(kept), figures={}, found=True)
    view, _ = guest._view({"transcript": record})
    assert [c["code"] for c in view["degree"]["this_term"]] == ["9000001"]
    assert {c["code"] for c in view["degree"]["next_term"]} == {"9000002", "9000003"}
    assert view["next_registered"]["term"] == "Second semester 2099/2100"
    assert [c["code"] for c in view["next_registered"]["courses"]] == ["9000002", "9000003"]
    view, _ = guest._view({"transcript": SimpleNamespace(data={"plan": plan, "semesters": [now, old]}, figures={}, found=True)})
    assert view["next_registered"] is None and view["degree"]["next_term"] == []

    # their registration page: what they could register is worked out from the same plan, without what they hold ahead
    seen = []
    keep = (regdriver.Driver, data.registration_of)
    regdriver.Driver = lambda *a, **k: SimpleNamespace(open=lambda: "ready", schedule=lambda: [])
    def advice(given, semesters, names):
        seen.append(given)
        return {"entries": []}
    data.registration_of = advice
    try:
        register.guest_look(None, None, {"transcript": record})
    finally:
        regdriver.Driver, data.registration_of = keep
    assert seen == [fixed]

    from uninotifier import autoregister, failsafe
    held = [SimpleNamespace(name="course 9000002", hours=3.0, section="1", confirmed=True)]
    def broken(*a, **k):
        raise TimeoutError("invented")
    told = []
    keep = (regdriver.Driver, data.registration_of, autoregister.gather, failsafe.bug)
    regdriver.Driver = lambda *a, **k: SimpleNamespace(open=lambda: "ready", schedule=lambda: held)
    autoregister.gather, failsafe.bug = broken, lambda *a, **k: told.append(a)
    data.registration_of = lambda *a: {"available": True, "entries": [{"state": "open", "code": "9000004", "name_ar": "x", "hours": 3}]}
    try:
        seen_page = register.guest_look(None, None, {"transcript": record})
        assert seen_page["state"] == "ready" and seen_page["options_failed"] and len(seen_page["held"]) == 1 and told
        data.registration_of = lambda *a: {"available": False}
        assert register.guest_look(None, None, {"transcript": record})["no_plan"] is True
    finally:
        regdriver.Driver, data.registration_of, autoregister.gather, failsafe.bug = keep


def test_a_term_registered_ahead_is_never_taken_for_this_term():
    """Read on the real portal 2026-12-09: once next term is registered, the record lists it on top (six courses, no
    marks) above the term in progress. Everything takes the newest block for this term, so Register planned the summer
    (its 9-hour rule) for the term being registered, this term's retakes were next term's, and Finals Watch would have
    read next term in January. Such a block is kept apart (data["ahead"]) until its term starts."""
    from datetime import date
    from uninotifier import gradebook, registration
    from uninotifier.portal_pages import split_ahead, term_start

    def course(code, mark=None):
        return {"code": code, "name": code, "hours": 3.0, "mark": mark, "repeated": False,
                "passed": None if mark is None else mark >= 50}
    nxt = {"term": "Second semester 2026/2027", "average": None, "cumulative": 69.9,
           "courses": [course("0900201"), course("0900202")]}                  # a retake of last year's fail
    now = {"term": "First semester 2026/2027", "average": None, "cumulative": 69.9,
           "courses": [course("0900101"), course("0900150")]}                  # a retake too
    old = {"term": "Second semester 2025/2026", "average": 61.0, "cumulative": 69.9,
           "courses": [course("0900150", 35.0), course("0900201", 40.0), course("0900110", 87.0)]}
    record = [nxt, now, old]

    assert registration.next_term(registration.latest_term(record))[0] == "Summer semester 2026/2027", "the bug"
    kept, ahead = split_ahead(record, date(2026, 12, 9))
    assert kept == [now, old] and ahead == [nxt]
    assert registration.next_term(registration.latest_term(kept)) == ("Second semester 2026/2027", registration.REGULAR)
    report = gradebook.season_report(kept, {})
    assert report["term"] == "First semester 2026/2027"
    assert {c["code"]: c["replaces"] for c in report["courses"] if c["replaces"] is not None} == {"0900150": 35.0}

    finals = [nxt, {**now, "courses": [course("0900101", 77.0), course("0900150")]}, old]
    assert split_ahead(finals, date(2027, 1, 25))[1] == [nxt], "finals: some marks out, next term still ahead"
    done = [nxt, {**now, "courses": [course("0900101", 77.0), course("0900150", 81.0)]}, old]
    assert split_ahead(done, date(2027, 2, 10))[1] == [nxt], "every mark out: still this term's until the next starts"
    assert split_ahead(done, date(2027, 2, 15)) == (done, []), "the next term has started: it is this term"
    begun = [{**nxt, "courses": [course("0900201", 66.0), course("0900202")]}, now, old]
    assert split_ahead(begun, date(2026, 12, 9))[1] == [], "a block with a mark is never ahead"
    assert split_ahead([nxt], date(2026, 12, 9)) == ([nxt], []), "a first term registered before it starts stays"
    assert split_ahead([{**nxt, "term": "Semester"}, now], date(2026, 12, 9))[1] == [], "a name that is no term"
    assert [term_start(t) for t in ("First semester 2026/2027", "Second semester 2026/2027",
                                    "Summer semester 2026/2027")] == [date(2026, 9, 15), date(2027, 2, 15), date(2027, 7, 1)]

    # a kept answer is split again when it is used: a copy kept before this has next term on top, and a term kept
    # apart in December has started by March
    from uninotifier.portal_pages import record_of
    assert record_of({"semesters": record}, date(2026, 12, 9)) == [now, old], "an older copy"
    assert record_of({"semesters": [now, old], "ahead": [nxt]}, date(2027, 3, 1)) == record, "the kept-apart term began"
    assert record_of({"semesters": [now, "broken", old]}, date(2026, 12, 9)) == [now, old]

    import json
    from uninotifier import portal
    from uninotifier.bot import portal_flow
    far = {**nxt, "term": "Second semester 2099/2100"}               # ahead whatever the day the test runs
    keep = portal_flow.CACHE_DIR
    with tempfile.TemporaryDirectory() as tmp:
        portal_flow.CACHE_DIR = Path(tmp)
        try:
            meta, png = portal_flow._cache_files("transcript")
            png.write_bytes(b"PNG")
            meta.write_text(json.dumps({"at": 1.0, "result": json.loads(portal_flow._content(portal.Result(
                "transcript", True, data={"semesters": [far, now, old]})))}), encoding="utf-8")
            result, _ = portal_flow.load_cached("transcript")
            assert result.data["semesters"] == [now, old] and result.data["ahead"] == [far]
            from uninotifier.web import data
            keep_file, data.TRANSCRIPT_FILE = data.TRANSCRIPT_FILE, meta
            try:
                assert data._cached("transcript")[0]["data"]["semesters"] == [now, old], "the app's own read too"
            finally:
                data.TRANSCRIPT_FILE = keep_file
        finally:
            portal_flow.CACHE_DIR = keep


def test_this_terms_courses_follow_moodle_and_keep_what_you_typed():
    """The grade calculator's courses are this term's courses on Moodle: a course added there appears with 3 hours, one
    you dropped goes, what you typed for the rest stays, and nothing is written when nothing changed (the app's Grades
    and Courses keep it so: before, only the chat's GPA screen did). With no courses read yet, the list is kept."""
    from uninotifier.web import data
    with tempfile.TemporaryDirectory() as tmp:
        keep, saves = gpa.STATE_FILE, []
        real_save = gpa.save
        gpa.STATE_FILE = Path(tmp) / "gpa.json"
        gpa.save = lambda state: saves.append(1) or real_save(state)
        try:
            state = gpa.load()
            state["courses"] = {"Big Data": {**gpa.new_course(), "grade": 81.0}, "Dropped Course": gpa.new_course()}
            real_save(state)
            moodle = {"courses": {"1": {"name": "20261-Big Data-AllSec-3-"}, "2": {"name": "20261-Linear Algebra (1)-AllSec-3-F"},
                                  "3": {"name": ""}, "4": "not a course"}}
            data._follow_moodle_courses(moodle)
            courses = gpa.load()["courses"]
            assert set(courses) == {"Big Data", "Linear Algebra (1)"}, courses
            assert courses["Big Data"]["grade"] == 81.0 and courses["Linear Algebra (1)"]["hours"] == gpa.DEFAULT_HOURS
            assert saves == [1]
            data._follow_moodle_courses(moodle)
            assert saves == [1], "unchanged: not written again"
            data._follow_moodle_courses({})
            assert set(gpa.load()["courses"]) == {"Big Data", "Linear Algebra (1)"} and saves == [1], "nothing read: kept"
            assert gpa.record_portal_grades({"Big Data": 90.0, "Not A Course": 50.0}) == ["Big Data"]
            assert gpa.record_portal_grades({"Big Data": 90.0}) == [], "unchanged: nothing to save"
        finally:
            gpa.STATE_FILE, gpa.save = keep, real_save


def test_a_midterm_mark_typed_in_the_app_is_used_until_taken_back():
    """A midterm the exams site does not show (a doctor posted it elsewhere) is typed in the app's Change marks: it wins
    over the site's, reaches the grade calculator at once, and clearing it brings the site's back. A mark that is not
    one is refused and changes nothing."""
    import json
    from uninotifier import exams_watch
    from uninotifier.web import actions, data
    with tempfile.TemporaryDirectory() as tmp:
        keep = (gpa.STATE_FILE, exams_watch.STATE_FILE, exams_watch.FOUND_FILE)
        gpa.STATE_FILE, exams_watch.STATE_FILE = Path(tmp) / "gpa.json", Path(tmp) / "exams_watch.json"
        exams_watch.FOUND_FILE = Path(tmp) / "midterm_found.json"
        try:
            state = gpa.load()
            state["courses"] = {"Big Data": gpa.new_course()}
            gpa.save(state)
            watch = exams_watch.load()
            watch["courses"]["Big Data"] = {"mark": {"got": 20.0, "out_of": 30.0, "exam": "Midterm"}}
            exams_watch.save(watch)

            assert actions.marks({"course": "Big Data", "midterm": {"got": 26, "out_of": 30}}) == (True, "")
            assert gpa.load()["courses"]["Big Data"]["midterm"] == {"got": 26.0, "out_of": 30.0}, "yours wins"
            assert exams_watch.effective(exams_watch.load(), "Big Data")["source"] == "you"
            assert data._typed_midterms()["Big Data"]["got"] == 26.0
            assert gpa.coursework(gpa.load()["courses"]["Big Data"]) is None, "never the coursework"

            before = (json.dumps(gpa.load(), sort_keys=True), json.dumps(exams_watch.load(), sort_keys=True))
            for bad in ({"got": 31, "out_of": 30}, {"got": -1, "out_of": 30}, {"got": 20, "out_of": 0},
                        {"got": 20, "out_of": 101}, {"got": True, "out_of": 30}, {"got": "20", "out_of": 30}, [20, 30], "20"):
                done, problem = actions.marks({"course": "Big Data", "midterm": bad})
                assert not done and problem, bad
            assert (json.dumps(gpa.load(), sort_keys=True), json.dumps(exams_watch.load(), sort_keys=True)) == before

            assert actions.marks({"course": "Big Data", "midterm": None}) == (True, "")
            assert gpa.load()["courses"]["Big Data"]["midterm"] == {"got": 20.0, "out_of": 30.0}, "the site's again"
            assert "Big Data" not in data._typed_midterms()

            assert actions.marks({"course": "Big Data", "got": 40, "out_of": 60, "midterm": {"got": 25, "out_of": 30}}) == (True, "")
            assert gpa.coursework(gpa.load()["courses"]["Big Data"]) == (40.0, 60.0)
            assert actions.marks({"course": "Big Data", "clear": True, "midterm": None}) == (True, ""), "Clear mine: both"
            assert gpa.coursework(gpa.load()["courses"]["Big Data"]) is None and "Big Data" not in data._typed_midterms()
            assert actions.marks({"course": "Not A Course", "midterm": {"got": 20, "out_of": 30}})[0] is False
        finally:
            gpa.STATE_FILE, exams_watch.STATE_FILE, exams_watch.FOUND_FILE = keep

