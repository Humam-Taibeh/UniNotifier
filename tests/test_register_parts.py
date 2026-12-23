"""Register for me with courses made of parts (a lecture and a lab), a schedule table that counts differently from the
courses in it, and rules that cannot all be kept at once: what the page says is read the way it means, the hours are
a course's own whatever its rows say, and a course left out is left out for the reason that is true. No browser, no
portal: a made-up registration page stands in for the real one. Names, codes and times are invented."""

import dataclasses

from uninotifier import autoregister, regplanner as rp, regsections as rs, regsim
from test_registrar import FakePage, offer, restore, sandbox, sec

def asks(number="1"):
    return f"100091 : يجب تسجيل احدى شعب الانشطة الفرعية التاليةعملي - Section : {number}"


ASKS_FOR_LAB = asks()
CLOSED = "61 : الشعبة مغلقة"
COLLEGE = "الكلية"


def held_row(code, name, hours, number, time_cell, room, activity, state="مثبتة"):
    return rs.parse_registered([code, name, str(hours), number, time_cell, room, activity, COLLEGE, state, "حذف"])


def lecture_and_lab(code, name, lectures, labs, hours=3.0):
    """A course with two parts: the portal answers the lecture's seats with a sentence that asks for a lab section."""
    return rp.Offer(code, name, hours, True, "", {
        "نظري": tuple(sec(n, t, "نظري", seats, asks(n)) for n, t, seats in lectures),
        "عملي": tuple(sec(n, t, "عملي", seats) for n, t, seats in labs)})


class PageWithTotal(FakePage):
    """A page that also says the total of its schedule table, and lists some courses only as a note (the parts of a
    course open inside its row). `stuck` names the ones whose parts the portal does not show this time."""

    def __init__(self, *args, total=None, notes=(), stuck=(), **kw):
        super().__init__(*args, **kw)
        self._total, self._notes, self.incomplete = total, set(notes) | set(stuck), set()
        self._stuck = set(stuck)

    def total(self):
        return self._total

    def sections(self, code, multi=False):
        if code in self._stuck:
            self.incomplete.add(code)
            return []
        return super().sections(code)

    def courses(self):
        return [rs.CourseRow(o.code, o.name, o.hours, "k", "---" if o.allowed else o.reason, "g",
                             bool(o.activities) and o.code not in self._notes, o.code in self._notes)
                for o in self.offers.values()]


def want(code, name, must=True):
    return rp.Want(code, name, must)


# ---------------------------------------------------------------- what a section's status means

def test_a_lecture_that_asks_for_a_lab_section_is_open_while_it_has_seats():
    """The portal answers a lecture whose course has a lab with 'register one of these lab sections' where a
    plain lecture says 'open'. That is a lecture you can take (it was read as closed: 'every section is closed or
    full' for a course with 8 and 12 seats)."""
    asks = sec("1", "[ 15:30_17:00 ] ح (و) ث (و)", seats=8, status=ASKS_FOR_LAB)
    assert asks.is_open and asks.usable() and asks.seats == 8
    assert not sec("1", "[ 15:30_17:00 ] ح (و) ث (و)", seats=0, status=ASKS_FOR_LAB).usable(), "no seat left: not usable"
    assert sec("1", "[ 15:30_17:00 ] ح (و)", seats="", status=ASKS_FOR_LAB).usable(), "a page that gives no count"
    assert not sec("1", "[ 15:30_17:00 ] ح (و)", status=ASKS_FOR_LAB + " " + CLOSED).is_open, "closed stays closed"
    assert not sec("1", "[ 15:30_17:00 ] ح (و)", status="غير مفتوحة").is_open
    assert not sec("1", "[ 15:30_17:00 ] ح (و)", status=CLOSED).is_open
    assert sec("1", "[ 15:30_17:00 ] ح (و)", status="الأنشطة الفرعية").is_open, "with the hamza too"
    assert not sec("1", "no time here", status=ASKS_FOR_LAB).usable(), "a time that cannot be read is still no section"
    assert not sec("1", "[ 15:30_17:00 ] ح (و)", status="").is_open, "a page that says nothing is not open"


def test_a_two_part_course_is_planned_from_the_page_the_way_it_reads():
    """The lecture's sentence no longer hides the course: it is chosen with a lab that fits, the lab on a day you do
    not come (Thursday evening) never counting as a day on campus."""
    course = lecture_and_lab("2000001", "Models", [("1", "[ 15:30_17:00 ] ح (و) ث (و)", 8), ("2", "[ 08:00_09:30 ] ن (و) ر (و)", 12)],
                             [("1", "[ 20:00_22:00 ] خ (و)", 8), ("2", "[ 20:00_22:00 ] خ (و)", 12)])
    plan = rp.solve(rp.Goal([want("2000001", "Models")], hours_min=3, hours_max=18), [course])
    assert plan.missing == [] and plan.best is not None
    assert [(s.number, s.activity) for s in plan.best.picks[0].sections] and len(plan.best.picks[0].sections) == 2
    assert set(plan.best.days) <= {"Sun", "Tue", "Mon", "Wed"}, "the lab on Thursday is not a day you come"


# ---------------------------------------------------------------- the hours of a course

def test_a_course_has_its_own_hours_whatever_order_and_hours_its_rows_show():
    """The schedule table shows a course with a lab as several rows: the lab with 0 hours, the lecture with 3, and
    sometimes the lab again with 3. The course is 3 hours: the largest of its rows, not the first (a 0-hour lab first
    made a course the helper could not tie to the list weigh nothing, and the whole table 12 hours instead of 15)."""
    keep = sandbox()
    try:
        lab = ("[ 21:00_23:00 ] ح (و)", "60", "عملي")
        lecture = ("[ 14:00_15:30 ] ح (ن) ث (م)", "60-م9139", "نظري")
        orders = {
            "lab first": [held_row("3000001", "Held", 0, "3", *lab), held_row("3000001", "Held", 3, "3", *lecture),
                          held_row("3000001", "Held", 3, "3", *lab)],
            "lecture first": [held_row("3000001", "Held", 3, "3", *lecture), held_row("3000001", "Held", 0, "3", *lab)],
            "lecture last": [held_row("3000001", "Held", 0, "3", *lab), held_row("3000001", "Held", 3, "3", *lecture)],
            "two lab rows after": [held_row("3000001", "Held", 3, "3", *lecture), held_row("3000001", "Held", 0, "3", *lab),
                                   held_row("3000001", "Held", 3, "3", *lab)]}
        for name, rows in orders.items():
            held, locked = autoregister._split_held(rows, [], {})           # not in the list: locked, as it stays
            assert [p.hours for p in locked] == [3.0] and held == [], f"{name}: {[p.hours for p in locked]}"
            assert autoregister._hours(rows) == 3, name
        # a course of the list that you hold takes the same: its hours, or the list's when no row says
        lectured = lecture_and_lab("3000002", "Listed", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 5)], [("1", "[ 21:00_23:00 ] ن (و)", 5)])
        rows = [held_row("3000002", "Listed", 0, "1", "[ 21:00_23:00 ] ن (و)", "60", "عملي"),
                held_row("3000002", "Listed", 3, "1", "[ 09:30_11:00 ] ح (و) ث (و)", "م9136", "نظري")]
        held, locked = autoregister._split_held(rows, [lectured], {})
        assert [p.hours for p in held] == [3.0] and locked == []
        zero = [held_row("3000002", "Listed", 0, "1", "[ 21:00_23:00 ] ن (و)", "60", "عملي"),
                held_row("3000002", "Listed", 0, "1", "[ 09:30_11:00 ] ح (و) ث (و)", "م9136", "نظري")]
        assert [p.hours for p in autoregister._split_held(zero, [lectured], {})[0]] == [3.0], "no row says: the list does"
        assert autoregister._hours(rows + [held_row("3000003", "Other", 3, "1", "[ 12:30_14:00 ] ح (و)", "9203", "نظري")]) == 6
        assert autoregister._hours([]) == 0
    finally:
        restore(keep)


def test_the_portal_counting_other_hours_than_the_courses_is_said_and_never_hides_a_course():
    """A page whose total (18) is more than its courses add up to (15: one lab listed twice with hours) is said in
    a note, because the portal's own count may refuse a new course. The helper plans with the courses' real hours."""
    keep = sandbox()
    try:
        c1 = offer("4000001", "A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
        c2 = lecture_and_lab("4000002", "B", [("1", "[ 11:00_12:30 ] ن (و) ر (و)", 5)], [("1", "[ 21:00_23:00 ] ن (و)", 5)])
        c3 = offer("4000003", "New", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"))
        before = [held_row("4000001", "A", 3, "1", "[ 09:30_11:00 ] ح (و) ث (و)", "r", "نظري"),
                  held_row("4000002", "B", 0, "1", "[ 21:00_23:00 ] ن (و)", "60", "عملي"),
                  held_row("4000002", "B", 3, "1", "[ 11:00_12:30 ] ن (و) ر (و)", "r", "نظري"),
                  held_row("4000002", "B", 3, "1", "[ 21:00_23:00 ] ن (و)", "60", "عملي")]
        g = rp.Goal([want("4000003", "New", False)], hours_min=3, hours_max=18)
        page = PageWithTotal([c1, c2, c3], before=before, total=9.0)
        snap = autoregister.gather(page, g)
        assert [p.hours for p in snap.held] == [3.0, 3.0] and snap.plan.best.hours == 9
        assert any("counts 9" in n and "add up to 6" in n for n in snap.notes), snap.notes
        quiet = autoregister.gather(PageWithTotal([c1, c2, c3], before=before, total=6.0), g)
        assert not any("counts" in n for n in quiet.notes), "the same count: nothing to say"
        unknown = autoregister.gather(PageWithTotal([c1, c2, c3], before=before, total=None), g)
        assert not any("counts" in n for n in unknown.notes), "a page that says no total: nothing to say"
        plain = autoregister.gather(FakePage([c1, c2, c3], before=before), g)             # a driver without a total at all
        assert plain.plan.best is not None and not any("counts" in n for n in plain.notes)
    finally:
        restore(keep)


# ---------------------------------------------------------------- why a course is left out

def week_offers():
    """Four courses held (two days of lectures and a Wednesday), one wanted with two sections: Sunday and Tuesday after
    half past three, or Monday and Wednesday at eight."""
    return [
        offer("5000001", "Held A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
        offer("5000002", "Held B", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)")),
        offer("5000003", "Held C", sec("1", "[ 11:00_12:30 ] ن (ن) ر (م)")),
        offer("5000004", "Held D", sec("1", "[ 14:00_15:30 ] ح (ن) ث (م)")),
        offer("5000009", "Wanted", sec("1", "[ 15:30_17:00 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)"))]


def week_held():
    return [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "r") for o in week_offers()[:4]]


def look(prefs, **over):
    g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=prefs, **over)
    page = FakePage(week_offers(), before=week_held())
    return autoregister.gather(page, g)


def left_out(snapshot):
    return {m.want: m.reason for m in snapshot.plan.missing}


def test_two_firm_rules_that_cannot_both_be_kept_are_named_when_a_course_is_left_out():
    keep = sandbox()
    try:
        both = look(rp.Prefs(latest=930, max_days=3, max_gap=90, firm=("latest", "max_days", "max_gap")))
        reason = left_out(both)["Wanted"]
        assert "firm rules" in reason and "ends by 15:30" in reason and "at most 3 days" in reason, reason
        assert "breaks" not in reason, "a rule that is not in the way is not named: " + reason
        assert [p.code for p in both.plan.best.picks] == ["5000001", "5000002", "5000003", "5000004"], "the week stays as it is"
        only_latest = look(rp.Prefs(latest=930, max_days=3, firm=("latest",)))
        assert left_out(only_latest) == {} and "5000009" in {p.code for p in only_latest.plan.best.picks}
        assert only_latest.plan.best.days == ("Sun", "Mon", "Tue", "Wed") and only_latest.plan.best.last == 930
        only_days = look(rp.Prefs(latest=930, max_days=3, firm=("max_days",)))
        assert left_out(only_days) == {} and only_days.plan.best.days == ("Sun", "Tue", "Wed") and only_days.plan.best.last == 1020
        wishes = look(rp.Prefs(latest=930, max_days=3))
        assert left_out(wishes) == {} and wishes.plan.best.violations, "wishes bend: the week says what it gives up"
        # the same rules for a course that fits whatever is asked: nothing is named
        easy = look(rp.Prefs(latest=1200, max_days=4, firm=("latest", "max_days")))
        assert left_out(easy) == {}
    finally:
        restore(keep)


def test_a_course_that_would_pass_the_hours_says_so_with_the_numbers():
    keep = sandbox()
    try:
        g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=12)
        snap = autoregister.gather(FakePage(week_offers(), before=week_held()), g)
        reason = left_out(snap)["Wanted"]
        assert "15 hours" in reason and "12" in reason and "hold 12" in reason, reason
        roomy = autoregister.gather(FakePage(week_offers(), before=week_held()), rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=14))
        assert left_out(roomy)["Wanted"].startswith("left out:") and "more than the 14" in left_out(roomy)["Wanted"]
        # a course that is not the hours' trouble keeps the old sentence
        clash = autoregister.gather(FakePage(week_offers()[:4] + [offer("5000008", "Clash", sec("1", "[ 09:30_11:00 ] ح (و)"))],
                                             before=week_held()), rp.Goal([want("5000008", "Clash")], hours_min=12, hours_max=18))
        assert "clashes with something more important" in left_out(clash)["Clash"], left_out(clash)
    finally:
        restore(keep)


def test_a_course_whose_parts_the_portal_did_not_show_is_said_so_and_not_called_empty():
    keep = sandbox()
    try:
        hidden = lecture_and_lab("6000001", "Parts", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 5)], [("1", "[ 21:00_23:00 ] ن (و)", 5)])
        empty = offer("6000002", "Empty")
        page = PageWithTotal([hidden, empty], stuck=["6000001"])
        snap = autoregister.gather(page, rp.Goal([want("6000001", "Parts"), want("6000002", "Empty")], hours_min=3, hours_max=18))
        said = left_out(snap)
        assert "did not show the sections of all its parts" in said["Parts"] and "no sections yet" not in said["Parts"], said
        assert "no sections yet" in said["Empty"] and "no sections yet" not in said["Parts"]
        assert snap.plan.best is None or all(p.code != "6000001" for p in snap.plan.best.picks)
        offers = {o.code: o for o in snap.offers}
        assert offers["6000001"].seen is False and offers["6000002"].seen is True
        # the same course read from inside its row (nothing stuck): planned with its lecture and its lab
        both = PageWithTotal([hidden], notes=["6000001"])
        read = autoregister.gather(both, rp.Goal([want("6000001", "Parts")], hours_min=3, hours_max=18))
        assert read.plan.missing == [] and {o.code: o.seen for o in read.offers} == {"6000001": True}
        assert sorted(s.activity for s in read.plan.best.picks[0].sections) == ["عملي", "نظري"]
    finally:
        restore(keep)


def test_a_course_that_opens_inside_its_row_is_read_planned_and_staged_part_by_part():
    """The lecture and the lab each have a button inside the course's row. Gather reads both, the plan takes a lecture
    with the lab it names, and apply stages the lecture and then the lab, and confirms."""
    keep = sandbox()
    try:
        course = lecture_and_lab("7000001", "Parts", [("1", "[ 15:30_17:00 ] ح (و) ث (و)", 8), ("2", "[ 08:00_09:30 ] ن (و) ر (و)", 12)],
                                 [("1", "[ 20:00_22:00 ] خ (و)", 8), ("2", "[ 20:00_22:00 ] خ (و)", 12)])
        g = rp.Goal([want("7000001", "Parts")], hours_min=3, hours_max=18)
        page = PageWithTotal([course], notes=["7000001"])
        snap = autoregister.gather(page, g)
        assert snap.plan.best is not None and snap.plan.missing == []
        assert {o.code: o.seen for o in snap.offers} == {"7000001": True}
        assert autoregister.apply(page, snap, "pw") == "registered"
        adds = [e for e in page.log if e[0] == "add"]
        assert len(adds) == 2 and adds[0][2] == adds[1][2], "a lecture and the lab with its own number: %s" % adds
        assert sorted(r.activity for r in page.rows) == ["عملي", "نظري"] and all(r.confirmed for r in page.rows)
        # a page that does not show the parts this time: the course is never half-planned, and says so
        stuck = PageWithTotal([course], stuck=["7000001"])
        again = autoregister.gather(stuck, g)
        assert again.plan.best is None or all(p.code != "7000001" for p in again.plan.best.picks)
        assert "did not show the sections of all its parts" in left_out(again)["Parts"]
        assert autoregister.apply(stuck, again, "pw") == "nothing" and not [e for e in stuck.log if e[0] == "add"]
    finally:
        restore(keep)


def test_the_driver_check_uses_the_drivers_own_words_and_changes_nothing_real():
    """tools/driver_smoke.py (a browser, so not run here) copies the portal's labels from regdriver instead of
    repeating them, and never opens the portal: its page is built from its own text."""
    from pathlib import Path
    from uninotifier import regdriver
    from uninotifier.tools import driver_smoke
    source = Path(driver_smoke.__file__).read_text(encoding="utf-8")
    assert regdriver.CHOOSE not in source and regdriver.SECTIONS_TITLE not in source
    page = driver_smoke._page()
    assert regdriver.CHOOSE in page and regdriver.SECTIONS_TITLE in page and "__CHOOSE__" not in page and "__TITLE__" not in page
    assert "http://" not in page and "https://" not in page and "portal.zuj" not in source
    assert regdriver.PARTS == ("نشاط رئيسي", "نشاط فرعي")


def test_a_course_with_parts_that_a_look_did_not_read_is_never_called_empty_later():
    """A look reads the courses you want. A course that opens inside its row and was not asked for stays 'not read':
    when you add it to your choices afterwards the saved look must not say it has no sections."""
    from uninotifier.web import register
    keep = sandbox()
    try:
        far = lecture_and_lab("7100001", "Far", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 5)], [("1", "[ 21:00_23:00 ] ن (و)", 5)])
        near = offer("7100002", "Near", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"))
        page = PageWithTotal([far, near], notes=["7100001"])
        g = rp.Goal([want("7100002", "Near")], hours_min=3, hours_max=18)
        snap = autoregister.gather(page, g)
        saved = {c["code"]: c for c in register._courses_of(snap)}
        assert saved["7100001"]["unreadable"] is True and saved["7100001"]["has_sections"] is False
        assert saved["7100002"]["unreadable"] is False and saved["7100002"]["has_sections"] is True
        later = rp.Goal([want("7100001", "Far")], hours_min=3, hours_max=18)
        again = register._from_look({"catalog": regsim.catalog_to_dict(snap.offers), "courses": list(saved.values()),
                                     "rows": [], "limits": [None, 18]}, later)
        said = {m.want: m.reason for m in again.plan.missing}
        assert "did not show the sections of all its parts" in said["Far"] and "no sections yet" not in said["Far"], said
        read = autoregister.gather(page, later)                       # asked for: read from inside its row
        saved = {c["code"]: c for c in register._courses_of(read)}
        assert saved["7100001"]["unreadable"] is False and saved["7100001"]["has_sections"] is True
    finally:
        restore(keep)


def test_a_look_kept_on_disk_remembers_which_course_could_not_be_opened():
    from uninotifier.web import register
    keep = sandbox()
    try:
        hidden = lecture_and_lab("6000001", "Parts", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 5)], [("1", "[ 21:00_23:00 ] ن (و)", 5)])
        page = PageWithTotal([hidden, offer("6000002", "Empty")], stuck=["6000001"])
        g = rp.Goal([want("6000001", "Parts"), want("6000002", "Empty")], hours_min=3, hours_max=18)
        snap = autoregister.gather(page, g)
        saved = register._courses_of(snap)
        again = register._from_look({"catalog": [], "courses": saved, "rows": [], "limits": [None, 18]}, g)
        said = {m.want: m.reason for m in again.plan.missing}
        assert "did not show the sections of all its parts" in said["Parts"] and "no sections yet" in said["Empty"], said
    finally:
        restore(keep)


def test_the_whole_week_of_a_two_part_course_with_rules_you_made_firm():
    """The real shape of this: the held week ends at half past three on three days; a course with two lecture sections
    (afternoon on the same days, or early on two other days) is wanted. Each rule alone has an answer, both have none
    and the page says which two are in the way. The lab part in the evening never changes the days."""
    keep = sandbox()
    try:
        course = lecture_and_lab("5000009", "Wanted",
                                 [("1", "[ 15:30_17:00 ] ح (و) ث (و)", 8), ("2", "[ 08:00_09:30 ] ن (و) ر (و)", 12)],
                                 [("1", "[ 20:00_22:00 ] خ (و)", 8), ("2", "[ 20:00_22:00 ] خ (و)", 12)])
        offers = week_offers()[:4] + [course]
        rows = week_held()

        def run(prefs):
            g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=prefs)
            return autoregister.gather(FakePage(offers, before=rows), g)
        both = run(rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days")))
        assert "firm rules" in left_out(both)["Wanted"]
        early = run(rp.Prefs(latest=930, firm=("latest",)))
        picked = next(p for p in early.plan.best.picks if p.code == "5000009")
        assert next(s for s in picked.sections if s.activity == "نظري").number == "2"
        assert len(picked.sections) == 2 and early.plan.best.hours == 15 and early.plan.best.last == 930
        late = run(rp.Prefs(max_days=3, firm=("max_days",)))
        picked = next(p for p in late.plan.best.picks if p.code == "5000009")
        assert next(s for s in picked.sections if s.activity == "نظري").number == "1"
        assert late.plan.best.days == ("Sun", "Tue", "Wed")
    finally:
        restore(keep)


def test_the_planning_of_other_courses_is_not_changed_by_the_explaining():
    """The reasons are worked out after the plan, from the same offers: the best week, its hours and the list of
    weeks are what they were."""
    keep = sandbox()
    try:
        prefs = rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days"))
        g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=prefs)
        held = [rp.Pick(o.code, o.name, 3.0, (o.activities["نظري"][0],), "held") for o in week_offers()[:4]]
        full = rp.solve(g, week_offers(), held)
        assert full.best.hours == 12 and len(full.schedules) == 1 and full.nodes > 0
        plain = rp.solve(dataclasses.replace(g, prefs=dataclasses.replace(prefs, firm=())), week_offers(), held)
        assert plain.best.hours == 15 and plain.missing == []
    finally:
        restore(keep)


# ---------------------------------------------------------------- more of what the page can say

def test_every_sentence_a_status_can_be_is_read_for_what_it_says():
    wording = [("مفتوحة", True), ("مفتوح", True), (asks(), True), (asks("2"), True), ("غير مفتوحة", False), ("مغلقة", False),
               (CLOSED, False), ("الشعبة ممتلئة", False), ("", False), ("---", False),
               (asks() + " " + CLOSED, False), ("الانشطة الفرعية مغلقة", False)]
    for status, opened in wording:
        assert sec("1", "[ 09:30_11:00 ] ح (و)", status=status).is_open is opened, status
    # an open lecture with no seat is not usable, whatever the sentence
    for status in ("مفتوحة", asks()):
        assert not sec("1", "[ 09:30_11:00 ] ح (و)", seats=0, status=status).usable()
        assert sec("1", "[ 09:30_11:00 ] ح (و)", seats=1, status=status).usable()


def test_a_look_kept_on_disk_keeps_a_lecture_that_asked_for_a_lab_open():
    from uninotifier import regsim
    course = lecture_and_lab("7000001", "Parts", [("1", "[ 15:30_17:00 ] ح (و) ث (و)", 8), ("2", "[ 08:00_09:30 ] ن (و) ر (و)", 0)],
                             [("1", "[ 20:00_22:00 ] خ (و)", 8), ("2", "[ 20:00_22:00 ] خ (و)", 12)])
    back = regsim.catalog_from_dict(regsim.catalog_to_dict([course]))[0]
    lectures = {s.number: s for s in back.activities["نظري"]}
    assert lectures["1"].usable() and lectures["1"].seats == 8
    assert not lectures["2"].usable(), "its seats ran out"
    assert {s.number for s in back.activities["عملي"]} == {"1", "2"}


def test_courses_the_app_cannot_explain_by_searching_keep_the_plain_sentence_after_three():
    """Each course left out by firm rules is explained by looking again; after three the rest say the plain sentence,
    so a long wanted list never makes a look slow. The hours need no search: every course says them."""
    keep = sandbox()
    try:
        extra = [offer(f"810000{n}", f"Wanted {n}", sec("1", "[ 15:30_17:00 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)"))
                 for n in range(5)]
        offers = week_offers()[:4] + extra
        prefs = rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days"))
        g = rp.Goal([want(o.code, o.name, False) for o in extra], hours_min=12, hours_max=18, prefs=prefs)
        said = left_out(autoregister.gather(FakePage(offers, before=week_held()), g))
        assert len(said) == 5, "none of the five fits both firm rules: " + str(said)
        assert sum("firm rules" in r for r in said.values()) == 3 and sum("clashes with something" in r for r in said.values()) == 2, said
        tight = rp.Goal([want(o.code, o.name, False) for o in extra], hours_min=12, hours_max=12)
        everyone = left_out(autoregister.gather(FakePage(offers, before=week_held()), tight))
        assert len(everyone) == 5 and all("more than the 12" in r for r in everyone.values()), everyone
    finally:
        restore(keep)


def test_in_improve_mode_the_hours_are_not_the_reason_because_what_you_hold_may_go():
    keep = sandbox()
    try:
        g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=12, mode="improve")
        snap = autoregister.gather(FakePage(week_offers(), before=week_held()), g)
        assert snap.plan.best is not None and "5000009" in {p.code for p in snap.plan.best.picks}, "a held course makes room"
        assert left_out(snap) == {}
    finally:
        restore(keep)


def test_a_wanted_course_you_hold_or_that_is_not_allowed_is_never_given_a_made_up_reason():
    keep = sandbox()
    try:
        blocked = offer("5000010", "Blocked", sec("1", "[ 15:30_17:00 ] ح (و) ث (و)"), allowed=False, reason="prerequisite")
        g = rp.Goal([want("5000010", "Blocked"), want("5000001", "Held A")], hours_min=12, hours_max=12,
                    prefs=rp.Prefs(latest=930, firm=("latest",)))
        said = left_out(autoregister.gather(FakePage(week_offers() + [blocked], before=week_held()), g))
        assert said == {"Blocked": "the portal does not allow it: prerequisite"}, said
    finally:
        restore(keep)


def test_a_section_that_itself_breaks_a_firm_rule_keeps_the_sentence_that_says_so():
    keep = sandbox()
    try:
        # a lecture that itself ends after the time you made firm keeps the sentence for it: no week could have it
        late = offer("5000011", "Late", sec("1", "[ 16:00_17:30 ] ح (و) ث (و)"))
        prefs = rp.Prefs(latest=930, max_days=3, max_gap=600, firm=("latest", "max_days", "max_gap"))
        g = rp.Goal([want("5000011", "Late")], hours_min=12, hours_max=18, prefs=prefs)
        said = left_out(autoregister.gather(FakePage(week_offers()[:4] + [late], before=week_held()), g))["Late"]
        assert said == "every open section breaks a rule you made firm", said
    finally:
        restore(keep)


# ---------------------------------------------------------------- what a fresh look at the code found

def test_a_course_that_fits_with_every_rule_kept_is_never_blamed_on_a_rule():
    """Two wanted courses at the same time: one takes the place of the other. The one left out clashes; the rules
    (easily kept) are not the reason, so none is named."""
    keep = sandbox()
    try:
        beta = offer("9000001", "Beta", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
        alpha = offer("9000002", "Alpha", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
        prefs = rp.Prefs(latest=1020, max_days=3, firm=("latest", "max_days"))
        g = rp.Goal([want("9000001", "Beta", True), want("9000002", "Alpha", False)], hours_min=3, hours_max=18, prefs=prefs)
        said = left_out(autoregister.gather(FakePage([beta, alpha]), g))
        assert said == {"Alpha": "left out: it clashes with something more important or would pass the maximum hours"}, said
    finally:
        restore(keep)


def test_only_the_looks_that_show_the_list_search_again_to_explain():
    held = [rp.Pick(o.code, o.name, 3.0, (o.activities["نظري"][0],), "held") for o in week_offers()[:4]]
    g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days")))
    plain = rp.solve(g, week_offers(), held)
    assert [m.reason for m in plain.missing] == ["left out: it clashes with something more important or would pass the maximum hours"]
    said = rp.solve(g, week_offers(), held, explain=True)
    assert "firm rules" in said.missing[0].reason
    assert plain.best.signature() == said.best.signature() and plain.best.score == said.best.score


def test_a_lecture_that_asks_for_a_lab_and_says_it_is_full_is_full():
    for tail in (" الشعبة ممتلئة", " مغلقة", " غير مفتوحة", " الشعبة مغلقة"):
        assert not sec("1", "[ 15:30_17:00 ] ح (و)", status=asks() + tail, seats="").usable(), tail
    assert sec("1", "[ 15:30_17:00 ] ح (و)", status=asks(), seats="").usable()


class _Text:
    def __init__(self, text):
        self.text = text

    def inner_text(self, selector):
        return self.text


def test_the_total_is_read_from_the_schedule_table_and_nowhere_else():
    from uninotifier import regdriver
    driver = object.__new__(regdriver.Driver)

    def total(text):
        driver.page = _Text(text)
        return driver.total()
    page = "الحد الأعلى من الساعات\n18\nتثبيت الجدول\nاعمدة البيانات\nرمز المقرر\n0131390\nمجموع الساعات18.0\nالمجموعة\nالمقررات المتاحة"
    assert total(page) == 18.0
    assert total("مجموع الساعات 132\n" + page.replace("18.0", "15")) == 15.0, "a total above the table's heading is not its total"
    assert total("مجموع الساعات 132\nلا شيء") is None, "no schedule table heading: none"
    assert total("اعمدة البيانات\nلا مجموع") is None
    assert total("اعمدة البيانات مجموع  الساعات 9.5") == 9.5

    class Broken(PageWithTotal):
        def total(self):
            raise RuntimeError("the page went away")
    keep = sandbox()
    try:
        c1 = offer("4000001", "A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
        snap = autoregister.gather(Broken([c1]), rp.Goal([want("4000001", "A")], hours_min=3, hours_max=18))
        assert snap.counted is None and snap.plan.best is not None, "a total that cannot be read is no reason to fail a look"
    finally:
        restore(keep)


def test_a_look_kept_on_disk_keeps_what_the_portal_counted():
    from uninotifier.web import register
    keep = sandbox()
    try:
        c1 = offer("4000001", "A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
        before = [held_row("4000001", "A", 3, "1", "[ 09:30_11:00 ] ح (و) ث (و)", "r", "نظري")]
        g = rp.Goal([want("4000001", "A")], hours_min=3, hours_max=18)
        snap = autoregister.gather(PageWithTotal([c1], before=before, total=6.0), g)
        assert snap.counted == 6.0 and any("counts 6" in n for n in snap.notes)
        look = {"catalog": [], "courses": register._courses_of(snap), "limits": [3, 18], "counted": snap.counted,
                "rows": [register._row_to_dict(r) for r in snap.rows]}
        again = register._from_look(look, g)
        assert again.counted == 6.0 and any("counts 6" in n and "add up to 3" in n for n in again.notes), again.notes
        for bad in (None, "x", True, []):
            quiet = register._from_look({**look, "counted": bad}, g)
            assert quiet.notes == [] and quiet.counted is None, bad
        assert register._from_look({**look, "counted": 3.0}, g).notes == [], "the same count: nothing to say"
    finally:
        restore(keep)


def test_a_look_kept_on_disk_plans_against_the_most_left_after_the_portals_count():
    """The limits a look keeps are the most left for your courses (the page's most less what it counts beyond them), so
    the weeks, the run and the week you build all weigh the same hours."""
    from uninotifier.web import register
    keep = sandbox()
    try:
        names = ["A", "B", "C"]
        times = ["[ 09:30_11:00 ] ح (و) ث (و)", "[ 11:00_12:30 ] ن (و) ر (و)", "[ 12:30_14:00 ] ح (و) ث (و)"]
        held = [offer(f"500000{i}", n, sec("1", t)) for i, (n, t) in enumerate(zip(names, times), 1)]
        new = offer("5000009", "New", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"))
        before = [held_row(o.code, o.name, 3, "1", t, "r", "نظري") for o, t in zip(held, times)]
        g = rp.Goal([want("5000009", "New", False)], hours_min=3, hours_max=18)
        snap = autoregister.gather(PageWithTotal(held + [new], before=before, total=12.0, hours=(3, 12)), g)
        assert snap.limits == (3, 9) and snap.plan.best.hours == 9
        look = {"catalog": regsim.catalog_to_dict(snap.offers), "courses": register._courses_of(snap), "limits": list(snap.limits),
                "counted": snap.counted, "rows": [register._row_to_dict(r) for r in snap.rows]}
        again = register._from_look(look, g)
        assert again.plan.best.hours == 9 and again.goal.hours_max == 9 and again.limits == (3, 9)
        assert [m.reason for m in again.plan.missing if m.want == "New"], "the new course is still left out, with its reason"
    finally:
        restore(keep)


def test_a_lecture_that_names_its_lab_sections_is_taken_only_with_one_of_them():
    """'register one of these lab sections: lab 1' lists the sections the lecture goes with: lecture 1 with lab 1,
    lecture 2 with lab 2. The planner never pairs lecture 1 with lab 2, even when lab 2 has more seats."""
    assert rs.part_sections(asks("2")) == (("عملي", "2"),)
    assert rs.part_sections("x التاليةعملي - Section : 1\nعملي - Section : 3") == (("عملي", "1"), ("عملي", "3"))
    assert rs.part_sections("نظري - Section : ٢") == (("نظري", "2"),), "arabic digits"
    assert rs.part_sections("") == () and rs.part_sections("مفتوحة") == ()
    assert sec("1", "[ 09:30_11:00 ] ح (و)", status="مفتوحة").parts == (), "a plain lecture names nothing"
    assert sec("2", "[ 09:30_11:00 ] ح (و)", status=asks("2")).parts == (("عملي", "2"),)

    def course(lab_one_seats):
        return lecture_and_lab("9100001", "Parts", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 9), ("2", "[ 12:30_14:00 ] ح (و) ث (و)", 9)],
                               [("1", "[ 20:00_22:00 ] خ (و)", lab_one_seats), ("2", "[ 20:00_22:00 ] خ (و)", 30)])
    g = rp.Goal([want("9100001", "Parts")], hours_min=3, hours_max=18)
    pairs = set()
    for plan_pick in [s for s in rp.solve(g, [course(5)], keep=20).schedules if s.picks]:
        picked = {s.activity: s.number for s in plan_pick.picks[0].sections}
        pairs.add((picked["نظري"], picked["عملي"]))
    assert pairs == {("1", "1"), ("2", "2")}, pairs
    only_two = {tuple(sorted((s.activity, s.number) for s in sch.picks[0].sections)) for sch in rp.solve(g, [course(0)], keep=20).schedules if sch.picks}
    assert only_two == {(("عملي", "2"), ("نظري", "2"))}, "lab 1 is full: lecture 1 has no lab to go with"
    # a lecture that names a part the course does not have in the combination is not held back by it
    lone = rp.Offer("9100002", "Lone", 3.0, True, "", {"نظري": (sec("1", "[ 09:30_11:00 ] ح (و)", status=asks("1")),)})
    assert rp.solve(rp.Goal([want("9100002", "Lone")], hours_min=3, hours_max=18), [lone]).best is not None


def test_a_look_kept_on_disk_keeps_which_lab_a_lecture_goes_with():
    from uninotifier import regsim
    course = lecture_and_lab("9100001", "Parts", [("1", "[ 09:30_11:00 ] ح (و) ث (و)", 9)], [("1", "[ 20:00_22:00 ] خ (و)", 5)])
    back = regsim.catalog_from_dict(regsim.catalog_to_dict([course]))[0]
    assert back.activities["نظري"][0].parts == (("عملي", "1"),) and back.activities["عملي"][0].parts == ()
    old = regsim.catalog_to_dict([course])
    for item in old:
        for s in item["sections"]:
            s.pop("parts")
    assert regsim.catalog_from_dict(old)[0].activities["نظري"][0].parts == (), "a look kept before this change reads as it did"


def test_the_portal_counting_more_hours_than_the_courses_takes_that_off_its_most():
    """A page that counts 12 hours for 9 of courses, with a most of 12, takes no more by its own count: the plan is made
    against that count and says so (nothing is staged each cycle only to be refused). The page's most the look keeps is
    the one left for your courses."""
    keep = sandbox()
    try:
        names = ["A", "B", "C"]
        times = ["[ 09:30_11:00 ] ح (و) ث (و)", "[ 11:00_12:30 ] ن (و) ر (و)", "[ 12:30_14:00 ] ح (و) ث (و)"]
        held = [offer(f"400000{i}", n, sec("1", t)) for i, (n, t) in enumerate(zip(names, times), 1)]
        new = offer("4000009", "New", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"))
        before = [held_row(o.code, o.name, 3, "1", t, "r", "نظري") for o, t in zip(held, times)]

        def look(total, most, mine_most=18, **kw):
            return autoregister.gather(PageWithTotal(held + [new], before=before, total=total, hours=(3, most)),
                                       rp.Goal([want("4000009", "New", False)], hours_min=3, hours_max=mine_most), **kw)
        agree = look(9.0, 12)
        assert agree.plan.best.hours == 12 and agree.goal.portal_extra == 0 and agree.limits == (3, 12) and left_out(agree) == {}
        counted_more = look(12.0, 12)                      # the page counts 12 for 9 of courses: 3 more
        assert counted_more.goal.portal_extra == 3 and counted_more.goal.hours_max == 9 and counted_more.limits == (3, 9)
        assert counted_more.plan.best.hours == 9
        assert left_out(counted_more)["New"] == ("left out: it would make 12 hours, more than the 9 allowed (you hold 9; the portal "
                                                 "counts 3 more than your courses, so its most of 12 leaves 9)")
        assert any("counts 12" in n and "add up to 9" in n for n in counted_more.notes)
        roomy = look(12.0, 15)
        assert roomy.plan.best.hours == 12 and left_out(roomy) == {}, "room for the portal's count: it is taken"
        mine_less = look(12.0, 15, mine_most=10)           # your own most was lower than the page's: it stays
        assert mine_less.goal.hours_max == 10 and mine_less.plan.best.hours == 9
        for total, most in ((None, 12), (8.0, 12), (9.005, 12)):
            quiet = look(total, most)
            assert quiet.goal.portal_extra == 0 and quiet.limits == (3, most), (total, most)
        assert look(12.0, 12, explain=False).plan.missing[0].reason.startswith("left out: it would make 12 hours")
        # a page that gives no most of its own: nothing to take it off
        free = autoregister.gather(PageWithTotal(held + [new], before=before, total=12.0, hours=(None, None)),
                                   rp.Goal([want("4000009", "New", False)], hours_min=3, hours_max=18))
        assert free.goal.hours_max == 18 and free.goal.portal_extra == 3 and free.limits == (None, None)
        assert autoregister.extra_hours(9.0, 6.0) == 3.0 and autoregister.extra_hours(6.005, 6.0) == 0.0
    finally:
        restore(keep)


def test_a_run_does_not_search_again_to_explain_and_a_look_does():
    keep = sandbox()
    try:
        prefs = rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days"))
        g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=prefs)
        page = FakePage(week_offers(), before=week_held())
        assert "firm rules" in left_out(autoregister.gather(page, g))["Wanted"]
        plain = left_out(autoregister.gather(page, g, explain=False))["Wanted"]
        assert plain == "left out: it clashes with something more important or would pass the maximum hours"
        looked = autoregister.cycle(page, g, None)
        assert looked.snapshot is not None and "firm rules" in left_out(looked.snapshot)["Wanted"]
    finally:
        restore(keep)


def test_a_look_that_runs_out_of_nodes_gives_no_verdict_about_a_rule():
    keep = sandbox()
    real = rp.EXPLAIN_BUDGET
    rp.EXPLAIN_BUDGET = 1
    try:
        prefs = rp.Prefs(latest=930, max_days=3, firm=("latest", "max_days"))
        g = rp.Goal([want("5000009", "Wanted")], hours_min=12, hours_max=18, prefs=prefs)
        said = left_out(autoregister.gather(FakePage(week_offers(), before=week_held()), g))["Wanted"]
        assert said == "left out: it clashes with something more important or would pass the maximum hours", said
    finally:
        rp.EXPLAIN_BUDGET = real
        restore(keep)


def test_a_lecture_that_names_two_lab_sections_goes_with_either():
    lecture = sec("1", "[ 09:30_11:00 ] ح (و) ث (و)", status=asks("1") + "\nعملي - Section : 3")
    assert lecture.parts == (("عملي", "1"), ("عملي", "3"))
    labs = tuple(sec(n, "[ 20:00_22:00 ] خ (و)", "عملي") for n in ("1", "2", "3"))
    course = rp.Offer("9100003", "Two", 3.0, True, "", {"نظري": (lecture,), "عملي": labs})
    g = rp.Goal([want("9100003", "Two")], hours_min=3, hours_max=18)
    taken = {next(s.number for s in sch.picks[0].sections if s.activity == "عملي") for sch in rp.solve(g, [course], keep=20).schedules if sch.picks}
    assert taken == {"1", "3"}, taken


def test_the_sections_you_hold_stay_possible_whatever_their_lecture_names():
    lecture = sec("1", "[ 09:30_11:00 ] ح (و) ث (و)", status=asks("1"))
    labs = (sec("1", "[ 20:00_22:00 ] خ (و)", "عملي"), sec("2", "[ 20:00_22:00 ] خ (و)", "عملي"))
    course = rp.Offer("9100004", "Held", 3.0, True, "", {"نظري": (lecture,), "عملي": labs})
    held = frozenset({("نظري", "1"), ("عملي", "2")})
    assert rp._combos(course, False, held), "what you hold is a way to take the course, as ever"
    assert [tuple(s.number for s in c) for c in rp._combos(course, False)] == [("1", "1")], "a new choice goes by the lecture"


def test_a_failed_read_of_the_total_is_reported_and_never_stops_the_look():
    from uninotifier import failsafe
    keep = sandbox()
    reported = []
    real = failsafe.bug
    failsafe.bug = lambda *a, **k: reported.append(a[0])
    try:
        class Broken(PageWithTotal):
            def total(self):
                raise RuntimeError("the page went away")
        snap = autoregister.gather(Broken([offer("4000001", "A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))]),
                                   rp.Goal([want("4000001", "A")], hours_min=3, hours_max=18))
        assert snap.counted is None and snap.goal.portal_extra == 0 and reported == ["register:total"]
    finally:
        failsafe.bug = real
        restore(keep)


def test_a_goal_read_from_disk_keeps_every_field_where_it_was():
    """The goal is built by position: a field added in the middle would shift the ones after it (a yes that follows
    its option read as the portal's extra hours)."""
    g = rp.goal_from_dict({"wants": [{"code": "1"}], "follow": True, "stay": ["2"], "pick_for_me": True, "ask_first": False,
                           "pins": {"1": ["نظري|1"]}, "mode": "improve", "substitutes": True})
    assert g.follow is True and g.stay == ("2",) and g.pick_for_me is True and g.ask_first is False
    assert g.pins == {"1": ("نظري|1",)} and g.mode == "improve" and g.substitutes is True and g.portal_extra == 0.0
