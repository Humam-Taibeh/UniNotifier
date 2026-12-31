"""The registration helper: how the portal's rows are read, which schedule is chosen, and that the helper only ever
changes what it was told to, only when switched on, and never confirms a schedule that is not the plan. No browser,
no portal: a fake registration page stands in for the real one. Names, codes and times are invented."""

import tempfile
from pathlib import Path

from uninotifier import autoregister, regdriver, regplanner as rp, regsections as rs


# ---------------------------------------------------------------- helpers

def sec(number, time_cell, activity="نظري", seats=20, status="مفتوحة"):
    return rs.parse_section(["", number, time_cell, "room", "teacher", activity, status, str(seats)])


def offer(code, name, *sections, hours=3.0, allowed=True, reason=""):
    return rp.Offer(code, name, hours, allowed, reason, {"نظري": tuple(sections)} if sections else {})


def term_offers():
    """Six courses, two sections each unless said (invented, but with the shapes the portal has)."""
    return [
        offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)")),
        offer("1000002", "نظم الحوسبة", sec("1", "[ 14:00_15:30 ] ح (ن) ث (م)"), sec("2", "[ 09:30_11:00 ] ن (ن) ر (م)")),
        offer("1000003", "الخوارزميات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)")),
        offer("1000004", "علم الادراك", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"), sec("2", "[ 15:30_17:00 ] ن (و) ر (و)")),
        offer("1000005", "استرجاع المعلومات", sec("1", "[ 14:00_15:30 ] ن (م) ر (ن)")),
        offer("1000006", "بحوث العمليات", sec("1", "[ 14:00_15:30 ] ح (م) ث (ن)")),
    ]


def goal(**over):
    data = {"wants": [{"code": "1000001", "name": "تراكيب البيانات", "must": True}, {"code": "1000002", "name": "نظم الحوسبة"},
                      {"code": "1000003", "name": "الخوارزميات"}, {"code": "1000004", "name": "علم الادراك"},
                      {"code": "1000005", "name": "استرجاع المعلومات"}, {"code": "1000006", "name": "بحوث العمليات"}],
            "hours": [18, 18], "prefs": {"earliest": "09:30", "max_days": 4}, "substitutes": True, "ask_first": False}
    data.update(over)
    return rp.goal_from_dict(data)


def chosen(schedule):
    return {p.name: p.sections[0].number for p in schedule.picks}


# ---------------------------------------------------------------- reading the page

def test_a_section_row_is_read_with_its_days_and_how_each_is_held():
    s = sec("2", "[ 09:30_11:00 ] ن (ن) ر (م)", seats=22)
    assert s.number == "2" and s.is_open and s.seats == 22 and s.activity == "نظري" and s.usable()
    (slot,) = s.slots
    assert (slot.start, slot.end) == (570, 660) and slot.days == (("Mon", "ن"), ("Wed", "م"))
    assert slot.attends() == ("Wed",), "a blended course is on campus on its (م) day only, the (ن) day is from home"
    assert sec("1", "[ 09:30_11:00 ] ح (و) ث (و)").slots[0].attends() == ("Sun", "Tue")
    # arabic-indic digits, a lab with two ranges, a closed section, a full one and a row that says nothing
    assert sec("١", "[ ٠٩:٣٠_١١:٠٠ ] ح (و)").slots[0].start == 570
    lab = sec("3", "[ 08:00_09:30 ] س (و) [ 10:00_11:00 ] ح (و)", activity="عملي")
    assert len(lab.slots) == 2 and lab.slots[0].days == (("Sat", "و"),)
    assert not sec("1", "[ 09:30_11:00 ] ح (و)", status="مغلقة").usable()
    assert not sec("1", "[ 09:30_11:00 ] ح (و)", status="غير مفتوحة").usable()
    assert not sec("1", "[ 09:30_11:00 ] ح (و)", seats=0).usable()
    assert rs.parse_section(["", "لا يوجد بيانات ..."]) is None
    assert sec("1", "no time here").slots == () and not sec("1", "no time here").usable()
    # a live lecture on Teams (ك) is read, at its time and never a day on campus; a letter the app does not know yet is
    # read as in person (it may be a day you come), never as a section with no time
    live = sec("4", "[ 19:00_20:30 ] ح (ك) ث (ك)")
    assert live.usable() and live.slots[0].days == (("Sun", "ك"), ("Tue", "ك")) and live.slots[0].attends() == ()
    assert rs.overlaps(live.slots[0], rs.parse_slots("[ 19:30_21:00 ] ح (و)")[0]), "it is at its time: it clashes"
    odd = sec("5", "[ 08:00_09:30 ] ن (ع)")
    assert odd.usable() and odd.slots[0].days == (("Mon", "و"),) and odd.slots[0].label() == "Mon 8:00-9:30"
    assert sec("6", "[ 08:00_09:30 ] ح (و) ث (و) مختبر (أ)").slots[0].days == (("Sun", "و"), ("Tue", "و")), \
        "a word that ends in a day's letter is no day"


def test_a_day_with_no_class_is_named_activity_and_only_a_live_lecture_online():
    """(ن) is work done any time (a blended course's other day), as the timetable reads it; (ك) is a live lecture on
    Teams. Neither is a day on campus."""
    from uninotifier.web import register
    slot = rs.parse_slots("[ 09:30_11:00 ] ن (ن) ر (ك)")[0]
    assert slot.label() == "Mon (activity) Wed (online) 9:30-11:00"
    assert [register.HELD_WORD[held] for _, held in slot.days] == ["activity", "online"] and slot.attends() == ()
    assert '"ن": "activity"' in support_static("js/91-register-courses.js")
    assert '"ك": "online"' in support_static("js/91-register-courses.js"), "a live lecture's day is not dropped"


def test_no_message_asks_for_a_check_button_the_page_does_not_have():
    """Register reads the portal by itself: there is no button to check it, so no message may ask for one."""
    from uninotifier.web import register
    said = Path(register.__file__).read_text(encoding="utf-8") + support_static("js/10-strings.js")
    for asked in ("Check the portal", "check the portal again", "Check and start", "افحص البوابة", "افحص وابدأ"):
        assert asked not in said, asked


def test_clashes_count_every_day_and_touching_ends_are_not_clashes():
    a, b = rs.parse_slots("[ 09:30_11:00 ] ح (و) ث (و)")[0], rs.parse_slots("[ 11:00_12:30 ] ح (و)")[0]
    assert not rs.overlaps(a, b)
    assert rs.overlaps(a, rs.parse_slots("[ 10:00_11:30 ] ث (ن)")[0]), "an online day clashes too"
    assert not rs.overlaps(a, rs.parse_slots("[ 09:30_11:00 ] ن (و) ر (و)")[0]), "other days"


def test_the_course_list_and_the_schedule_table_are_read():
    course = rs.parse_course(["0112212", "تراكيب البيانات", "3", "الكلية", "---", "م. عائلة تخصص(اجبارية)", "عرض الشعب"], True)
    assert course.allowed and course.has_sections and not course.done and not course.taken and course.hours == 3
    blocked = rs.parse_course(["0142351", "x", "3", "k", "هناك متطلبات سابقة لم تحققها بعد", "g"], False)
    assert not blocked.allowed and rs.parse_course(["0420151", "x", "3", "k", "اجتزت هذا المقرر", "g"], False).done
    assert rs.parse_course(["0420115", "x", "3", "k", "هذا المقرر مسجل مسبقا", "g"], False).taken
    assert rs.parse_course(["0112212", "x", "3", "k", "---", "g", "", "هذا المقرر يحتوي على اكثر من نشاط"], False).multi_activity
    assert rs.parse_course(["رمز", "x", "3", "k", "---", "g"], False) is None
    row = ["0130221", "تراكيب البيانات", "3", "2", "[ 11:00_12:30 ] ن (و) ر (و)", "م9103", "نظري", "الكلية", "مثبتة", "حذف المادة المختارة"]
    held = rs.parse_registered(row)
    assert held.confirmed and held.section == "2" and held.activity == "نظري" and held.room == "م9103"
    assert held.slots[0].days == (("Mon", "و"), ("Wed", "و")) and held.slots[0].start == 660, "the schedule row says when it meets"
    assert not rs.parse_registered(row[:8] + ["غير مثبتة", "حذف"]).confirmed
    short = rs.parse_registered(["0130221", "تراكيب البيانات", "3", "2", "نظري", "مثبتة", "حذف"])
    assert short.confirmed and short.slots == () and short.activity == "نظري", "the older, shorter shape"


# ---------------------------------------------------------------- choosing

def test_the_chooser_finds_the_shortest_schedule_that_starts_late_enough():
    plan = rp.solve(goal(), term_offers())
    best = plan.best
    assert best.hours == 18 and not best.violations and best.first == 570 and best.last == 930
    assert chosen(best) == {"تراكيب البيانات": "2", "نظم الحوسبة": "2", "الخوارزميات": "1", "علم الادراك": "1",
                            "استرجاع المعلومات": "1", "بحوث العمليات": "1"}
    assert best.days == ("Sun", "Mon", "Tue", "Wed") and plan.missing == []
    assert len(plan.schedules) > 1 and plan.schedules[1].score < best.score
    assert rp.grid(best)[0].startswith("| Time |") and any("X" in row for row in rp.grid(best))


def test_a_preference_is_relaxed_as_little_as_possible_and_named():
    # three days only and nothing before 09:30 cannot both hold for 18 hours: it says which gives
    plan = rp.solve(goal(prefs={"earliest": "09:30", "max_days": 3}), term_offers())
    best = plan.best
    assert best.hours == 18 and best.violations, "eighteen hours was kept; the preference gave way, and says so"
    assert any("days on campus" in v or "starts 8:00" in v for v in best.violations)


def test_the_style_picks_few_long_days_or_many_light_ones_and_only_breaks_ties():
    offers = [offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 09:30_11:00 ] ن (و) ر (و)")),
              offer("1000002", "نظم الحوسبة", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)"))]
    wants = [{"code": "1000001", "name": "تراكيب البيانات"}, {"code": "1000002", "name": "نظم الحوسبة"}]
    def days(style):
        prefs = {"style": style} if style else {}
        return len(rp.solve(rp.goal_from_dict({"wants": wants, "hours": [6, 6], "prefs": prefs}), offers).best.days)
    assert days("") == 2 and days("few") == 2, "the default is few days"
    assert days("light") == 4, "light days: the two courses on different days, a day never holds both"
    try:
        rp.goal_from_dict({"wants": wants, "prefs": {"style": "heavy"}})
        raise AssertionError("an unknown style is refused")
    except ValueError:
        pass
    plan = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [6, 6], "prefs": {"style": "light", "earliest": "11:00"}}), offers)
    assert plan.best.hours == 6 and plan.best.violations, "a style never beats what you asked for: the time wish decides first"


def test_a_must_course_comes_before_hours_and_a_closed_section_is_never_chosen():
    offers = term_offers()
    offers[0] = offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)", status="مغلقة"),
                      sec("2", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0))
    plan = rp.solve(goal(), offers)
    assert plan.best is not None and all(p.code != "1000001" for p in plan.best.picks)
    assert any("every section is closed" in m.reason for m in plan.missing)
    assert plan.ideal is not None and any(p.code == "1000001" for p in plan.ideal.picks), "what it would be if they opened"
    assert plan.ideal.signature() != plan.best.signature()


def test_a_course_with_no_sections_this_term_is_never_taken_or_counted():
    # the portal lists a course of your plan with no sections button (it is not given this term): no week takes it
    # without a time, none counts its hours, and the missing list says why
    offers = term_offers()[:3] + [offer("1000009", "مادة بلا شعب")]
    wants = [{"code": o.code, "name": o.name} for o in offers]
    for closed in (False, True):
        plan = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [12, 12], "substitutes": False}), offers, keep=20,
                        closed=closed)
        assert plan.schedules and all(p.sections and p.code != "1000009" for s in plan.schedules for p in s.picks)
        assert max(s.hours for s in plan.schedules) == 9, "three courses with sections: nine hours, never twelve"
    assert any(m.want == "مادة بلا شعب" and "no sections yet" in m.reason for m in plan.missing)


def test_a_course_that_cannot_be_had_is_replaced_by_one_the_portal_allows():
    offers = term_offers()[:5] + [offer("1000007", "مادة بديلة", sec("1", "[ 12:30_14:00 ] ن (و) ر (و)"))]
    offers[5:5] = []                                                    # operations research is not offered at all
    plan = rp.solve(goal(), offers)
    assert {p.name for p in plan.best.picks} >= {"مادة بديلة"} and plan.best.hours == 18
    assert any("does not offer it" in m.reason for m in plan.missing)
    assert rp.solve(goal(substitutes=False), offers).best.hours == 15
    assert rp.solve(goal(exclude=["مادة بديلة"]), offers).best.hours == 15, "an excluded course is not a substitute either"
    blocked = offers + [offer("1000008", "ممنوعة", sec("1", "[ 14:00_15:30 ] ن (و)"), allowed=False, reason="prereq")]
    assert all(p.name != "ممنوعة" for p in rp.solve(goal(), blocked).best.picks)


def test_the_portal_changing_a_course_name_is_matched_by_code_alias_or_name_and_numbers_must_agree():
    assert rp.same_course("1", "تراكيب البيانات", "2", "تراكيب  البيانات")
    assert rp.same_course("1", "برمجة علوم البيانات (1)", "9", "برمجة علوم البيانات (1)")
    assert not rp.same_course("1", "برمجة علوم البيانات (1)", "2", "برمجة علوم البيانات (2)")
    assert not rp.same_course("1", "علم الادراك والمعرفة", "2", "تميز الانماط واستدلال المعرفة")
    renamed = [offer("2000009", "تميز الانماط واستدلال المعرفة", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"))]
    want = {"wants": [{"code": "1000004", "name": "علم الادراك", "aliases": [{"code": "2000009", "name": "x"}]}]}
    assert rp.solve(rp.goal_from_dict({**want, "hours": [3, 18]}), renamed).best.picks[0].code == "2000009"
    assert rp.solve(rp.goal_from_dict({"wants": want["wants"][:1] and [{"code": "1000004", "name": "علم الادراك"}],
                                       "hours": [3, 18], "substitutes": False}), renamed).best is not None, "no wanted course: an empty schedule"


def test_fill_keeps_what_you_hold_and_improve_may_swap_it():
    offers = term_offers()
    held_algo = rp.Pick("1000003", "الخوارزميات", 3.0, (offers[2].activities["نظري"][1],), "held")      # section 2 at 08:00
    fill = rp.solve(goal(mode="fill"), offers, [held_algo])
    assert chosen(fill.best)["الخوارزميات"] == "2", "fill never touches what is held"
    better = rp.solve(goal(mode="improve"), offers, [held_algo])
    assert chosen(better.best)["الخوارزميات"] == "1" and not better.best.violations, "improve moves it to start at 09:30"


def test_a_goal_that_makes_no_sense_is_refused_with_a_sentence():
    for bad in ({"wants": [{}]}, {"wants": [{"code": "1"}], "hours": [20, 10]}, {"wants": [{"code": "1"}], "mode": "x"},
                {"wants": [{"code": "1"}], "prefs": {"avoid_days": ["Fri"]}}, [], {"wants": [{"code": "1"}], "prefs": {"earliest": "9"}}):
        try:
            rp.goal_from_dict(bad)
        except (ValueError, TypeError):
            continue
        raise AssertionError(f"accepted {bad!r}")


# ---------------------------------------------------------------- the helper against a fake page

class FakePage:
    """A registration page: a catalogue, a schedule table that is staged until confirmed, a list of what was asked."""

    def __init__(self, offers, closed_for=0, faces=None, hours=(12, 18), wrong_row=False, before=(), confirm_fails=False,
                 shift_time=False):
        self.offers = {o.code: o for o in offers}
        self.closed_for, self.faces, self.hours, self.wrong_row = closed_for, faces or {}, hours, wrong_row
        self.rows = list(before)
        self.confirm_fails, self.shift_time, self.resets = confirm_fails, shift_time, 0
        self.log, self.opened, self.confirmed_with = [], 0, []
        self.discarded = 0
        self.hold = {r.code: r for r in before}

    def open(self, fresh=False):
        self.opened += 1
        if self.closed_for > 0:
            self.closed_for -= 1
            return "closed: not allowed in this period"
        return "ready"

    def limits(self):
        return self.hours

    def courses(self):
        return [rs.CourseRow(o.code, o.name, o.hours, "k", "---" if o.allowed else o.reason, "g", bool(o.activities), False)
                for o in self.offers.values()]

    def sections(self, code):
        return [s for group in self.offers[code].activities.values() for s in group]

    def schedule(self):
        return list(self.rows)

    def add(self, code, section):
        self.log.append(("add", code, section.number))
        o = self.offers[code]
        face = self.faces.get(code, (code, o.name))
        number = "9" if self.wrong_row else section.number
        slots = rs.parse_slots("[ 06:00_07:00 ] س (و)") if self.shift_time else section.slots
        self.rows.append(rs.Registered(face[0], face[1], o.hours, number, section.activity, False, slots, section.room))
        return list(self.rows)

    def remove(self, code):
        self.log.append(("remove", code))
        self.rows = [r for r in self.rows if r.code != code]
        return list(self.rows)

    def confirm(self, password):
        self.log.append(("confirm",))
        self.confirmed_with.append(password)
        if self.confirm_fails:
            raise regdriver.RegistrationRefused("the portal did not accept the password")
        self.rows = [rs.Registered(r.code, r.name, r.hours, r.section, r.activity, True, r.slots, r.room) for r in self.rows]
        return "done"

    def reset(self):
        self.resets += 1

    def discard(self):
        self.discarded += 1
        self.rows = list(self.hold.values())


def sandbox():
    """Throw-away files for the helper's goal, state, aliases and stop file."""
    folder = Path(tempfile.mkdtemp())
    keep = (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
            autoregister.APPROVAL_FILE, autoregister.PAIRS_FILE)
    autoregister.GOAL_FILE, autoregister.STATE_FILE = folder / "goal.json", folder / "state.json"
    autoregister.ALIASES_FILE, autoregister.STOP_FILE = folder / "aliases.json", folder / "stop"
    autoregister.APPROVAL_FILE, autoregister.PAIRS_FILE = folder / "approved.json", folder / "pairs.json"
    _HISTORY.append(autoregister.HISTORY_FILE)
    autoregister.HISTORY_FILE = folder / "history.json"
    return keep


_HISTORY: list = []


def restore(keep):
    if _HISTORY:
        autoregister.HISTORY_FILE = _HISTORY.pop()
    (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
     autoregister.APPROVAL_FILE, autoregister.PAIRS_FILE) = keep


def test_the_helper_registers_the_plan_confirms_it_and_checks_the_result():
    keep = sandbox()
    try:
        page = FakePage(term_offers(), faces={"1000006": ("9000006", "اسم آخر")})
        told = []
        out = autoregister.cycle(page, goal(), "secret-password")
        assert out.kind == "registered"
        assert [r.confirmed for r in page.rows] == [True] * 6 and sum(r.hours for r in page.rows) == 18
        assert page.log[-1] == ("confirm",) and page.log.count(("confirm",)) == 1 and page.confirmed_with == ["secret-password"]
        assert autoregister._read(autoregister.ALIASES_FILE)["1000006"] == {"code": "9000006", "name": "اسم آخر"}, \
            "a course the portal shows under another name is learned the first time"
        text = autoregister.report(out.snapshot, "Registered")
        assert "secret-password" not in text and "| Time |" in text
        again = autoregister.cycle(page, goal(), "secret-password")
        assert again.kind == "same" and page.log.count(("confirm",)) == 1, "nothing left to do: nothing is touched"
        told.append(text)
    finally:
        restore(keep)


def test_without_a_password_it_only_looks_and_an_unarmed_driver_refuses_to_change_anything():
    keep = sandbox()
    try:
        page = FakePage(term_offers())
        out = autoregister.cycle(page, goal(), None)
        assert out.kind == "would" and out.snapshot.plan.best.hours == 18 and page.log == [] and page.rows == []
        driver = regdriver.Driver(None, None, armed=False)
        for action in (lambda: driver.add("1", sec("1", "[ 09:30_11:00 ] ح (و)")), lambda: driver.remove("1"), lambda: driver.confirm("x")):
            try:
                action()
            except regdriver.NotArmed:
                continue
            raise AssertionError("an unarmed driver changed something")
    finally:
        restore(keep)


def test_a_staged_schedule_that_is_not_the_plan_is_thrown_away_and_never_confirmed():
    keep = sandbox()
    try:
        page = FakePage(term_offers(), wrong_row=True)                       # the page puts every pick in section 9
        try:
            autoregister.cycle(page, goal(), "pw")
        except regdriver.RegistrationRefused:
            pass
        else:
            raise AssertionError("a wrong schedule was accepted")
        assert ("confirm",) not in page.log and page.discarded == 1 and page.rows == []
        big = FakePage(term_offers(), hours=(12, 18))
        big.rows = [rs.Registered("5", "ما لا أعرفه", 6.0, "1", "نظري", True)]
        big.hold = {"5": big.rows[0]}
        out = autoregister.cycle(big, goal(), "pw")                           # a held course nobody could tie: kept, said
        assert out.kind == "registered" and any("Kept as they are" in n for n in out.snapshot.notes)
        assert any(r.code == "5" for r in big.rows) and sum(r.hours for r in big.rows) <= 18
    finally:
        restore(keep)


def test_the_hours_the_page_allows_cap_the_goal():
    keep = sandbox()
    try:
        page = FakePage(term_offers(), hours=(12, 15))
        out = autoregister.cycle(page, goal(), "pw")
        assert out.kind == "registered" and sum(r.hours for r in page.rows) == 15
    finally:
        restore(keep)


def test_it_waits_for_registration_then_swaps_when_a_wanted_section_opens_and_stops_when_done():
    keep = sandbox()
    try:
        offers = term_offers()
        offers[0] = offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)", status="مغلقة"),
                          sec("2", "[ 11:00_12:30 ] ن (و) ر (و)"))
        page = FakePage(offers, closed_for=2)
        raw = {"armed": True, "until": "2999-01-01T00:00:00"}
        sleeps, told = [], []
        state = {"n": 0}

        def sleep(seconds):                                                  # time passes; at the third wait a section opens
            sleeps.append(seconds)
            state["n"] += 1
            if state["n"] == 3:
                page.offers["1000001"] = offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"),
                                               sec("2", "[ 11:00_12:30 ] ن (و) ر (و)"))

        why = autoregister.run(page, goal(wants=goal_dict_wants(), mode="improve"), raw, "pw", told.append, sleep=sleep)
        assert why == "done" and sleeps[:2] == [autoregister.POLL_GAP] * 2, (why, sleeps)
        assert told[0].startswith("Registration is open") and any(t.startswith("Registered and confirmed") for t in told)
        assert all("pw" not in t.split() for t in told)
    finally:
        restore(keep)


def goal_dict_wants():
    return [{"code": "1000001", "name": "تراكيب البيانات", "must": True}, {"code": "1000002", "name": "نظم الحوسبة"},
            {"code": "1000003", "name": "الخوارزميات"}, {"code": "1000004", "name": "علم الادراك"},
            {"code": "1000005", "name": "استرجاع المعلومات"}, {"code": "1000006", "name": "بحوث العمليات"}]


def test_it_stops_at_the_deadline_on_a_stop_file_and_after_repeated_errors():
    keep = sandbox()
    try:
        told = []
        page = FakePage(term_offers(), closed_for=10 ** 6)
        assert autoregister.run(page, goal(), {"until": "2000-01-01T00:00:00"}, "pw", told.append, sleep=lambda s: None) == "deadline reached"
        autoregister.STOP_FILE.write_text("stop")
        assert autoregister.run(page, goal(), {"until": "2999-01-01T00:00:00"}, "pw", told.append, sleep=lambda s: None) == "stopped by you"
        autoregister.STOP_FILE.unlink()

        class Broken(FakePage):
            def courses(self):
                raise regdriver.RegistrationRefused("the page was not the one we know")
        told.clear()
        assert autoregister.run(Broken(term_offers()), goal(), {"until": "2999-01-01T00:00:00"}, "pw", told.append,
                                sleep=lambda s: None) == "errors"
        assert len([t for t in told if "did not work this time" in t]) == 1, "the same problem is said once"
    finally:
        restore(keep)


def test_it_is_off_unless_the_setting_and_the_goal_both_say_so():
    import os
    keep_env = os.environ.get("AUTO_REGISTER")
    try:
        os.environ.pop("AUTO_REGISTER", None)
        assert not autoregister.enabled() and not autoregister.armed({"armed": True})
        os.environ["AUTO_REGISTER"] = "true"
        assert autoregister.enabled() and autoregister.armed({"armed": True}) and not autoregister.armed({"armed": False})
        os.environ["AUTO_REGISTER"] = "false"
        assert not autoregister.armed({"armed": True})
    finally:
        os.environ.pop("AUTO_REGISTER", None)
        if keep_env is not None:
            os.environ["AUTO_REGISTER"] = keep_env


def test_only_the_registration_driver_changes_anything_on_the_portal():
    """The buttons that change the registration are pressed in regdriver.py and nowhere else."""
    source = Path(autoregister.__file__).parent
    for path in sorted(source.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for word in ("تثبيت الجدول", "اختيار الشعبة", "حذف المادة"):
            if word in text:
                assert path.name in ("regdriver.py", "portal.py"), (path.name, word)
    assert "تثبيت الجدول" in (source / "regdriver.py").read_text(encoding="utf-8")


def test_the_bot_runs_an_armed_goal_once_tells_you_and_disarms_it():
    import json
    import os
    from uninotifier import feed, notifier, portal
    from uninotifier.bot import autoregister_flow
    keep = sandbox()
    saved = (regdriver.Session, portal.credentials, notifier.send_message, feed.record, os.environ.get("AUTO_REGISTER"))
    sent, page = [], FakePage(term_offers())
    try:
        os.environ["AUTO_REGISTER"] = "true"
        data = {"armed": True, "until": "2999-01-01T00:00:00", "hours": [18, 18], "wants": goal_dict_wants(), "prefs": {"earliest": "09:30"}}
        autoregister.GOAL_FILE.write_text(json.dumps(data), encoding="utf-8")

        class Fake:
            def __init__(self, armed=False):
                assert armed is True, "the bot starts the real run armed, the look-only commands never do"

            def __enter__(self):
                return page

            def __exit__(self, *exc):
                return None

        regdriver.Session, portal.credentials = Fake, (lambda: ("user", "the-password"))
        notifier.send_message = lambda text, *a, **k: sent.append(text) or True
        feed.record = lambda kind, text, *a, **k: sent.append(text) or True
        assert autoregister.armed() and autoregister_flow.run_armed() == "done"
        assert page.confirmed_with == ["the-password"] and sum(r.hours for r in page.rows) == 18
        assert not autoregister._read(autoregister.GOAL_FILE)["armed"] and not autoregister.armed(), "a finished run disarms itself"
        assert sent and all("the-password" not in t for t in sent) and any("Registered and confirmed" in t for t in sent)
        autoregister.GOAL_FILE.unlink()
        try:
            autoregister_flow.run_armed()
        except autoregister.GoalError as e:
            assert "no goal" in str(e)
        else:
            raise AssertionError("a missing goal started a run")
    finally:
        regdriver.Session, portal.credentials, notifier.send_message, feed.record, env = saved
        os.environ.pop("AUTO_REGISTER", None)
        if env is not None:
            os.environ["AUTO_REGISTER"] = env
        restore(keep)


def test_the_command_line_example_is_a_goal_the_chooser_accepts():
    from uninotifier.tools import register
    goal_ = rp.goal_from_dict(register.EXAMPLE)
    assert goal_.wants[0].must and goal_.mode == "fill" and goal_.prefs.earliest == 570 and not register.EXAMPLE["armed"]


def test_a_held_course_is_recognised_by_its_section_even_when_the_portal_calls_it_something_else():
    """The schedule table showed a course under another code and name than the list; its section, times and room are the
    same, so it is the same course: improve mode neither drops it nor registers it twice."""
    keep = sandbox()
    try:
        offers = term_offers()
        or_sec = offers[5].activities["نظري"][0]
        held = rs.Registered("9000006", "اسم آخر تماما", 3.0, "1", "نظري", True, or_sec.slots, or_sec.room)
        page = FakePage(offers, before=[held])
        page.faces["1000006"] = ("9000006", "اسم آخر تماما")
        out = autoregister.cycle(page, goal(mode="improve"), "pw")
        assert out.kind == "registered" and ("remove", "9000006") not in page.log and ("add", "1000006", "1") not in page.log
        assert sum(1 for r in page.rows if r.code == "9000006") == 1 and len(page.rows) == 6
        assert out.snapshot.locked == [] and [p.code for p in out.snapshot.held] == ["1000006"]
    finally:
        restore(keep)


def test_an_empty_read_or_a_hiccup_never_ends_the_run_and_a_wrong_password_does_so_at_once():
    keep = sandbox()
    try:
        raw, told = {"until": "2999-01-01T00:00:00"}, []
        # the page opens but shows no sections yet: that is "wait", never "done"
        empty = FakePage([offer(o.code, o.name) for o in term_offers()])
        steps = {"n": 0}

        def sleep(seconds):
            steps["n"] += 1
            if steps["n"] == 2:
                empty.offers = {o.code: o for o in term_offers()}

        assert autoregister.run(empty, goal(), raw, "pw", told.append, sleep=sleep) == "done" and steps["n"] >= 2
        assert sum(r.hours for r in empty.rows) == 18 and not any("already the best" in t for t in told)

        # a timeout or a page that changed is an error to retry, not the end; the page is reopened from the start
        class Flaky(FakePage):
            calls = 0

            def courses(self):
                Flaky.calls += 1
                if Flaky.calls == 1:
                    raise TimeoutError("page.goto: Timeout 45000ms exceeded")
                return super().courses()
        flaky = Flaky(term_offers())
        assert autoregister.run(flaky, goal(), raw, "pw", told.append, sleep=lambda s: None) == "done" and flaky.resets == 1
        assert any("TimeoutError" in t for t in told)

        # a password the portal does not accept: stop at once, never try again (it could lock the account)
        bad = FakePage(term_offers(), confirm_fails=True)
        told.clear()
        assert autoregister.run(bad, goal(), raw, "wrong", told.append, sleep=lambda s: None) == "confirm failed"
        assert bad.log.count(("confirm",)) == 1 and bad.discarded >= 1 and any("check your portal password" in t for t in told)
        assert all("wrong" not in t.split() for t in told)

        # switching it off ends a run that is going on
        assert autoregister.run(FakePage(term_offers(), closed_for=10 ** 6), goal(), raw, "pw", told.append, sleep=lambda s: None,
                                still_armed=lambda: False) == "stopped by you"
    finally:
        restore(keep)


def test_a_row_the_page_added_that_is_not_the_section_chosen_is_refused_and_a_course_with_a_lab_is_handled():
    keep = sandbox()
    try:
        wrong_times = FakePage(term_offers(), faces={"1000001": ("7777777", "شيء آخر")}, shift_time=True)
        try:
            autoregister.cycle(wrong_times, goal(), "pw")
        except regdriver.RegistrationRefused:
            pass
        else:
            raise AssertionError("a row with other times was accepted")
        assert ("confirm",) not in wrong_times.log and wrong_times.rows == []

        lab_course = rp.Offer("1000009", "مادة مع مختبر", 3.0, True, "", {
            "نظري": (sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"),),
            "عملي": (sec("1", "[ 12:30_14:00 ] س (و)", activity="عملي"),)})
        page = FakePage([lab_course])
        want = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "مادة مع مختبر"}], "hours": [3, 18], "mode": "improve"})
        out = autoregister.cycle(page, want, "pw")
        assert out.kind == "registered" and len(page.rows) == 2 and {r.activity for r in page.rows} == {"نظري", "عملي"}
        assert sum(r.hours for r in page.rows) == 6, "the fake repeats the hours per row, as the portal may"
        again = autoregister.cycle(page, want, "pw")
        assert again.kind == "same" and page.log.count(("confirm",)) == 1, "both rows are one held course, not dropped and re-added"
        assert len(again.snapshot.held) == 1 and len(again.snapshot.held[0].sections) == 2
    finally:
        restore(keep)


def test_a_held_section_with_unreadable_times_is_locked_and_what_the_page_left_unconfirmed_is_thrown_away():
    keep = sandbox()
    try:
        odd = rs.Registered("5555555", "مادة غامضة", 3.0, "1", "نظري", True, (), "")
        page = FakePage(term_offers(), before=[odd])
        out = autoregister.cycle(page, goal(mode="improve"), "pw")
        assert out.kind == "registered" and any(r.code == "5555555" for r in page.rows), "improve mode never drops what it cannot read"
        left = FakePage(term_offers(), before=[rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", False, (), "")])
        try:
            autoregister.cycle(left, goal(), "pw")
        except regdriver.RegistrationRefused as e:
            assert "unconfirmed" in str(e) and left.discarded == 1
        else:
            raise AssertionError("unconfirmed rows were read as held")
    finally:
        restore(keep)


def test_a_search_that_hit_its_limit_is_never_acted_on_and_a_tie_keeps_what_you_hold():
    keep_limit = rp.NODE_LIMIT
    try:
        rp.NODE_LIMIT = 3
        plan = rp.solve(goal(), term_offers())
        assert plan.truncated
        keep = sandbox()
        try:
            try:
                autoregister.cycle(FakePage(term_offers()), goal(), "pw")
            except regdriver.RegistrationRefused as e:
                assert "too many possible schedules" in str(e)
            else:
                raise AssertionError("acted on a truncated search")
        finally:
            restore(keep)
    finally:
        rp.NODE_LIMIT = keep_limit
    offers = [offer("1000001", "تراكيب البيانات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 09:30_11:00 ] ن (و) ر (و)"))]
    one = rp.Goal(wants=[rp.Want("1000001", "تراكيب البيانات")], hours_min=3, hours_max=3, mode="improve")
    held = rp.Pick("1000001", "تراكيب البيانات", 3.0, (offers[0].activities["نظري"][1],), "held")
    assert chosen(rp.solve(one, offers, [held]).best) == {"تراكيب البيانات": "2"}, "equal schedules: no change"
    assert rp.goal_from_dict({"wants": [{"code": "1"}]}).substitutes is False, "substitutes are only on when you say so"
    try:
        rp.goal_from_dict({"wants": [{"code": "1"}], "prefs": "x"})
    except ValueError:
        pass
    else:
        raise AssertionError("prefs that is not an object was accepted")


# ---------------------------------------------------------------- rehearsing in the app (regsim.py, web/register.py)

REHEARSAL_GOAL = {"wants": [{"code": "1000001", "name": "Data Structures", "must": True}, {"code": "1000002", "name": "Computing Systems"},
                            {"code": "1000003", "name": "Algorithms"}, {"code": "1000004", "name": "Cognition"}],
                  "hours": [12, 18], "prefs": {"earliest": "09:30"}, "substitutes": True, "mode": "improve"}


def test_every_rehearsal_plays_out_and_touches_no_real_file():
    from uninotifier import regsim
    keep = sandbox()
    try:
        files = (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
                 autoregister.APPROVAL_FILE, autoregister.PAIRS_FILE)
        seen = {}
        for scenario, _, _ in regsim.SCENARIOS:
            result = regsim.rehearse(REHEARSAL_GOAL, scenario)
            seen[scenario] = result
            assert result["id"] == scenario and result["messages"] and result["ended"] and isinstance(result["did"], list)
            assert all("rehearsal-password" not in m for m in result["messages"]), "the password is never in a message"
            assert (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
                    autoregister.APPROVAL_FILE, autoregister.PAIRS_FILE) == files, \
                "the real file names are put back"
            assert not any(f.exists() for f in files), "a rehearsal writes nothing where the helper keeps its real files"
            assert not autoregister.HISTORY_FILE.exists(), "nor in the history of what it did"
        assert any(x.startswith("dropped") for x in seen["one_change"]["did"]), "one section is swapped, the rest stay"
        assert "Not in it" in " ".join(seen["missing"]["messages"]) and seen["missing"]["setup"]
        assert "password" in " ".join(seen["password"]["messages"]) and seen["password"]["kept"] == []
        assert "Nothing fits exactly" in seen["bend"]["messages"][1] and "you pressed Approve in the app" in seen["bend"]["did"] \
            and seen["bend"]["kept"], "it asks, waits, and registers only after the yes"
        assert len(seen["replace"]["kept"]) > len(seen["empty"]["kept"]) - 1 and "Courses already registered" in seen["replace"]["setup"]
        assert seen["empty"]["week"] and seen["empty"]["week"][0].startswith("| Time")
        try:
            regsim.rehearse(REHEARSAL_GOAL, "nonsense")
        except ValueError:
            pass
        else:
            raise AssertionError("an unknown scenario was run")
        try:
            regsim.rehearse({"wants": []}, "empty")
        except ValueError:
            pass
        else:
            raise AssertionError("a goal with no course was rehearsed")
    finally:
        restore(keep)


def test_a_rehearsal_can_use_the_sections_of_a_real_look():
    from uninotifier import regsim
    keep = sandbox()
    try:
        catalog = regsim.catalog_to_dict(term_offers())
        assert regsim.catalog_to_dict(regsim.catalog_from_dict(catalog)) == catalog, "a look is kept and read back unchanged"
        result = regsim.rehearse({"wants": goal_dict_wants(), "hours": [18, 18], "mode": "fill", "substitutes": False}, "empty", catalog)
        assert result["basis"] == "your last look at the portal" and len(result["kept"]) == 6
    finally:
        restore(keep)


def test_a_schedule_that_gives_up_something_waits_for_your_yes():
    keep = sandbox()
    try:
        bending = goal(ask_first=True, prefs={"max_days": 1})
        page = FakePage(term_offers())
        out = autoregister.cycle(page, bending, "pw")
        assert out.kind == "asks" and "days on campus" in out.text
        assert not any(step[0] in ("add", "remove", "confirm") for step in page.log), "it did nothing while it waited for you"
        signature = autoregister.plan_signature(out.snapshot.plan.best)
        out = autoregister.cycle(FakePage(term_offers()), bending, "pw", "another-schedule")
        assert out.kind == "asks", "a yes to another schedule is not a yes to this one"
        out = autoregister.cycle(page, bending, "pw", signature)
        assert out.kind == "registered", "once you said yes to exactly this schedule, it is registered"
        exact = goal(ask_first=True, prefs={}, hours=[3, 3], wants=[{"code": "1000001", "name": "تراكيب البيانات", "must": True}])
        assert autoregister.cycle(FakePage(term_offers()), exact, "pw").kind == "registered", "a schedule that is exactly what you asked is not asked about"
    finally:
        restore(keep)


def test_a_chosen_option_pins_its_sections_and_the_goal_keeps_the_new_fields():
    offers = term_offers()
    data = {"wants": goal_dict_wants(), "hours": [6, 6], "pins": {"1000001": ["2"], "1000002": ["1"]}, "ask_first": False, "pick_for_me": True}
    parsed = rp.goal_from_dict(data)
    assert parsed.pins == {"1000001": ("2",), "1000002": ("1",)} and parsed.ask_first is False and parsed.pick_for_me is True
    assert rp.goal_from_dict({"wants": [{"code": "1"}]}).ask_first is True, "asking first is the default"
    best = rp.solve(parsed, offers).best
    assert chosen(best)["تراكيب البيانات"] == "2" and chosen(best)["نظم الحوسبة"] == "1", "only the pinned sections are taken"
    try:
        rp.goal_from_dict({"wants": [{"code": "1"}], "pins": {"1": "2"}})
    except ValueError:
        pass
    else:
        raise AssertionError("pins that are not lists were accepted")


def test_an_option_never_lists_a_course_you_already_hold_as_an_add():
    """A course you hold that the portal's list does not show (so it cannot be tied to a course there) is locked: it
    never changes. The option must not call it an add: the week was identical, yet the page said 'Add: <it>'."""
    from uninotifier.web import register
    offers = term_offers()[:5]
    rows = [rs.Registered("2000001", "تراكيب البيانات", 3.0, "2", "نظري", True, rs.parse_slots("[ 11:00_12:30 ] ن (و) ر (و)")),
            rs.Registered("2000002", "نظم الحوسبة", 3.0, "2", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ن (ن) ر (م)")),
            rs.Registered("2000003", "الخوارزميات", 3.0, "1", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ح (و) ث (و)")),
            rs.Registered("2000004", "علم الادراك", 3.0, "1", "نظري", True, rs.parse_slots("[ 12:30_14:00 ] ح (و) ث (و)")),
            rs.Registered("2000005", "استرجاع المعلومات", 3.0, "1", "نظري", True, rs.parse_slots("[ 14:00_15:30 ] ن (م) ر (ن)")),
            rs.Registered("2000006", "النماذج التحسينية", 3.0, "1", "نظري", True, rs.parse_slots("[ 14:00_15:30 ] ح (م) ث (ن)"))]
    held, locked = autoregister._split_held(rows, offers, {})
    assert len(held) == 5 and [p.name for p in locked] == ["النماذج التحسينية"], "the course missing from the list is locked"
    wants = [{"code": o.code, "name": o.name} for o in offers]
    best = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [18, 18]}), offers, held, locked=locked).best
    option = register._option(held, best)
    assert option["adds"] == [] and option["drops"] == [], f"an unchanged week was shown as a change: {option['adds']} {option['drops']}"
    assert "النماذج التحسينية" in option["courses"], "the locked course is still part of the week shown"
    assert option["same"] is True and option["changes"] == [] and option["now"] == option["new"], "an identical week says so"
    assert any(e["name"] == "النماذج التحسينية" for e in option["now"]), "the locked course is drawn in the week you hold"


def test_an_option_shows_the_week_you_hold_the_new_week_and_each_change():
    """Now vs new: a section swap reads as one change (from, to), not as an add; an add and a drop say which; both
    weeks are drawn entry by entry with how each day is held; the totals are given for both weeks."""
    from uninotifier.web import register
    offers = term_offers()
    rows = [rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, rs.parse_slots("[ 11:00_12:30 ] ن (و) ر (و)")),
            rs.Registered("1000002", "نظم الحوسبة", 3.0, "2", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ن (ن) ر (م)")),
            rs.Registered("1000004", "علم الادراك", 3.0, "1", "نظري", True, rs.parse_slots("[ 12:30_14:00 ] ح (و) ث (و)"))]
    held, locked = autoregister._split_held(rows, offers, {})
    by = {o.code: o for o in offers}
    first = lambda code, n: next(s for s in by[code].activities["نظري"] if s.number == n)  # noqa: E731
    new = [p for p in held if p.code not in ("1000001", "1000004")]
    new += [rp.Pick("1000001", "تراكيب البيانات", 3.0, (first("1000001", "1"),), "must"),
            rp.Pick("1000005", "استرجاع المعلومات", 3.0, (first("1000005", "1"),), "want")]
    days, a, b, gap, violations, _ = rp._measure(new, rp.Goal())
    option = register._option(held, rp.Schedule(tuple(new), 9.0, (), violations, days, a, b, gap))
    kinds = {c["name"]: c for c in option["changes"]}
    assert set(kinds) == {"تراكيب البيانات", "استرجاع المعلومات", "علم الادراك"} and option["same"] is False
    swap = kinds["تراكيب البيانات"]
    assert swap["kind"] == "swap" and swap["from"]["sections"] == ["2"] and swap["to"]["sections"] == ["1"]
    assert swap["to"]["slots"] == [{"days": [["Sun", "campus"], ["Tue", "campus"]], "start": 570, "end": 660}]
    assert kinds["استرجاع المعلومات"]["kind"] == "add" and kinds["علم الادراك"]["kind"] == "drop"
    assert {"name": "نظم الحوسبة", "day": "Mon", "held": "activity"}.items() <= next(
        e for e in option["new"] if e["name"] == "نظم الحوسبة" and e["day"] == "Mon").items()
    assert [e["day"] for e in option["now"]] == sorted((e["day"] for e in option["now"]), key=rs.WEEK.index), "a week reads Sun first"
    assert option["stats"]["now"] == {"hours": 9.0, "days": 4, "first": 570, "last": 840}, "Mon is an activity but Wed is a campus day"
    assert option["stats"]["new"]["hours"] == 9.0 and option["stats"]["new"]["days"] == 4, "a blended day counts as a campus day"


def test_the_register_page_walks_from_a_goal_to_a_yes():
    import os
    from uninotifier import portal, setup
    from uninotifier.web import register, server
    keep = sandbox()
    kept = (register.LOOK_FILE, register.candidates, portal.credentials, setup.write_env, os.environ.get("AUTO_REGISTER"))
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    register.candidates = lambda: [{"code": "1000001", "name": "Data Structures", "name_ar": "x", "hours": 3, "kind": "compulsory"},
                                   {"code": "1000002", "name": "Computing Systems", "name_ar": "y", "hours": 3, "kind": "compulsory"}]
    written = []
    setup.write_env = lambda values: written.append(values)
    try:
        assert "/api/register" in server.SCREENS and "/api/register" in server.ACTIONS
        screen = register.screen()
        assert screen["goal"] is None and screen["status"] == "off" and len(screen["courses"]) == 2
        assert {s["id"] for s in screen["practice"]} >= {"empty", "replace", "one_change", "bend"}
        for bad in ({}, {"goal": {"wants": []}}, {"goal": {"wants": [{"code": "9999999", "name": "Not allowed"}]}},
                    {"goal": {"wants": [{"code": "1000001"}], "hours": [20, 10]}},
                    {"goal": {"wants": [{"code": "1000001"}], "prefs": {"earliest": "late"}}},
                    {"goal": {"wants": [{"code": "1000001"}], "until": "soon"}}):
            answer, problem = register.act({"action": "save", **bad})
            assert answer is None and problem, f"a goal that cannot be used was saved: {bad}"
        answer, problem = register.act({"action": "save", "goal": {"pick_for_me": True, "hours": [12, 18], "evil": "x", "armed": True,
                                                                   "wants": [{"code": "9999999", "name": "ignored"}]}})
        assert not problem and [w["code"] for w in answer["goal"]["wants"]] == ["1000001", "1000002"], "the app chooses from what you may take"
        saved = autoregister._read(autoregister.GOAL_FILE)
        assert saved["armed"] is False and "evil" not in saved and saved["pick_for_me"] is True
        autoregister.STATE_FILE.write_text('{"status": "done"}', encoding="utf-8")
        assert register.act({"action": "save", "goal": {"pick_for_me": True, "hours": [12, 18]}})[0]["status"] == "off", \
            "new choices: an old run's Done is not shown for them"
        portal.credentials = lambda: None
        assert register.act({"action": "start"})[0] is None and not written, "no portal login: nothing starts"
        portal.credentials = lambda: ("user", "secret")
        assert register.act({"action": "use", "option": 0})[0] is None, "no look yet: nothing to register"
        assert register.act({"action": "approve"})[0] is None, "nothing is waiting for a yes"
        answer, problem = register.act({"action": "start"})
        assert not problem and answer["armed"] and answer["status"] == "waiting" and written == [{"AUTO_REGISTER": "true"}]
        assert register.act({"action": "save", "goal": {"pick_for_me": True}})[0] is None, "the choices are locked while it is on"
        assert register.act({"action": "practice", "scenario": "empty"})[0] is None and register.act({"action": "look"})[0] is None
        autoregister.save_state(status="asks", waiting={"signature": "abc", "why": "x", "summary": "s", "grid": []})
        assert register.screen()["status"] == "asks"
        answer, problem = register.act({"action": "approve", "signature": "abc"})
        assert not problem and autoregister._read(autoregister.APPROVAL_FILE) == {"signature": "abc"}
        answer, problem = register.act({"action": "stop"})
        assert not problem and not answer["armed"] and autoregister.STOP_FILE.exists()
        answer, problem = register.act({"action": "practice", "scenario": "empty"})
        assert not problem and answer["messages"], "the goal saved before is used when none is sent"
        assert register.act({"action": "practice", "scenario": "empty", "real": True})[0] is None, "no look yet to practise on"
        # a look that showed two options: one is registered exactly, only while the look is fresh
        import time
        register.fileio.write_json_atomic(register.LOOK_FILE, {
            "at": time.time(), "state": "would", "options": [{"hours": 3, "adds": [], "drops": []}, {"hours": 6, "adds": [], "drops": []}],
            "pins": [{"1000001": ["1"]}, {"1000001": ["2"], "1000002": ["1"]}], "catalog": [{"code": "1000001", "name": "Data Structures"}]})
        autoregister.STOP_FILE.unlink(missing_ok=True)
        assert register.act({"action": "use", "option": 5})[0] is None and register.act({"action": "use", "option": True})[0] is None
        answer, problem = register.act({"action": "use", "option": 1})
        assert not problem and answer["armed"]
        goal_saved = autoregister._read(autoregister.GOAL_FILE)
        assert goal_saved["pins"] == {"1000001": ["2"], "1000002": ["1"]} and goal_saved["ask_first"] is False
        register.act({"action": "stop"})
        register.fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time() - 3600, "state": "would", "pins": [{"1000001": ["1"]}], "options": [{"hours": 3}]})
        assert register.act({"action": "use", "option": 0})[0] is None, "a look an hour old is not something to register from"
        assert register.act({"action": "nonsense"})[0] is None
    finally:
        register.LOOK_FILE, register.candidates, portal.credentials, setup.write_env = kept[:4]
        os.environ.pop("AUTO_REGISTER", None) if kept[4] is None else os.environ.update(AUTO_REGISTER=kept[4])
        restore(keep)


def test_a_friends_registration_is_only_ever_read():
    from types import SimpleNamespace
    from uninotifier.web import data, register
    # a driver for a friend can never be armed, and never signs in with your login when their sign-in has ended
    try:
        regdriver.Driver(None, None, armed=True, guest=True)
    except regdriver.NotArmed:
        pass
    else:
        raise AssertionError("a friend's driver was armed")
    login_page = SimpleNamespace(locator=lambda selector: SimpleNamespace(count=lambda: 1))
    try:
        regdriver.Driver(login_page, None, guest=True).open()
    except regdriver.RegistrationRefused:
        pass
    else:
        raise AssertionError("a friend's driver signed in by itself")
    keep = sandbox()
    kept = (regdriver.Driver, data.registration_of, data.Names, data._saved_state)
    held = rs.Registered("1000001", "تراكيب البيانات", 3.0, "1", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ح (و) ث (و)"), "r")
    page = FakePage(term_offers(), before=[held])
    seen = []
    regdriver.Driver = lambda p, c, armed=False, guest=False: (seen.append((armed, guest)), page)[1]
    data.registration_of = lambda plan, semesters, names: {"entries": [
        {"code": "1000002", "name_en": "Computing Systems", "name_ar": "نظم الحوسبة", "hours": 3, "state": "open", "approval": False},
        {"code": "1000003", "name_en": "Algorithms", "name_ar": "الخوارزميات", "hours": 3, "state": "open", "approval": False},
        {"code": "1000004", "name_en": "Cognition", "name_ar": "علم الادراك", "hours": 3, "state": "open", "approval": True},
        {"code": "1000005", "name_en": "Retrieval", "name_ar": "x", "hours": 3, "state": "blocked", "approval": False}]}
    data.Names = lambda plan, state: None
    data._saved_state = lambda: {}
    try:
        results = {"transcript": SimpleNamespace(data={"plan": {}, "semesters": []})}
        out = register.guest_look(None, None, results)
        assert seen == [(False, True)], "the driver was a read-only guest one"
        assert out["state"] == "ready" and out["held"] == [{"name": "تراكيب البيانات", "hours": 3.0, "section": "1", "confirmed": True}]
        assert out["options"] and [c["name_ar"] for c in out["courses"]] == ["نظم الحوسبة", "الخوارزميات"], "no course that needs approval or is blocked"
        assert not any(step[0] in ("add", "remove", "confirm") for step in page.log), "nothing was changed on their page"
        page.closed_for = 1
        assert register.guest_look(None, None, results) == {"state": "closed"}
    finally:
        regdriver.Driver, data.registration_of, data.Names, data._saved_state = kept
        restore(keep)


def test_the_settings_switch_turns_the_helper_off_and_stops_a_run():
    import os
    from uninotifier import setup
    from uninotifier.web import actions, register
    keep = sandbox()
    kept = (setup.write_env, os.environ.get("AUTO_REGISTER"))
    written = []
    setup.write_env = lambda values: written.append(values)
    try:
        assert "AUTO_REGISTER" in actions.SWITCHES
        os.environ["AUTO_REGISTER"] = "true"
        autoregister.GOAL_FILE.write_text('{"wants": [{"code": "1"}], "armed": true}', encoding="utf-8")
        assert actions.is_on("AUTO_REGISTER") and autoregister.armed()
        assert actions.switch("AUTO_REGISTER", False) == (True, "")
        assert not actions.is_on("AUTO_REGISTER") and not autoregister.armed(), "off means nothing watches the portal any more"
        assert autoregister.STOP_FILE.exists() and written == [{"AUTO_REGISTER": "false"}], "a run that was going on is stopped"
        assert register.set_enabled(True) == "" and written[-1] == {"AUTO_REGISTER": "true"}
    finally:
        setup.write_env = kept[0]
        os.environ.pop("AUTO_REGISTER", None) if kept[1] is None else os.environ.update(AUTO_REGISTER=kept[1])
        restore(keep)


def test_a_deep_look_reads_every_course_you_may_take_and_a_section_can_be_chosen_from_it():
    """A deep look reads the sections of all the courses you may take (not only the wanted ones). A section chosen from
    it becomes an option (checked for the seat, clashes and hours; a full one is watched), registered only through the
    same switch as any option: choosing changes nothing on the portal."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        offers = term_offers() + [
            offer("1000007", "مادة تتعارض", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)")),
            offer("1000008", "مادة ممتلئة", sec("1", "[ 15:30_17:00 ] ح (و) ث (و)", seats=0)),
            offer("1000009", "مادة ممنوعة", sec("1", "[ 15:30_17:00 ] ن (و) ر (و)"), allowed=False, reason="هناك متطلبات سابقة"),
            offer("1000010", "مادة لا شعب لها")]
        held_row = rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, sec("2", "[ 11:00_12:30 ] ن (و) ر (و)").slots, "room")
        page = FakePage(offers, before=(held_row,))
        narrow = goal(wants=[{"code": "1000001", "name": "تراكيب البيانات"}], hours=[3, 18])
        assert {o.code for o in autoregister.gather(page, narrow).offers} == {"1000001"}, "an ordinary look reads what you want"
        deep = autoregister.gather(page, narrow, deep=True)
        assert {o.code for o in deep.offers} >= {"1000002", "1000003", "1000007", "1000008"}, "a deep look reads every course you may take"
        assert "1000009" not in {o.code for o in deep.offers}, "one the portal does not allow is not opened"
        assert len(deep.courses) == len(offers) and deep.limits == (12, 18)

        def write(**more):
            register.fileio.write_json_atomic(register.LOOK_FILE, {
                "at": time.time(), "state": "same", "options": [], "pins": [], "catalog": regsim.catalog_to_dict(offers),
                "rows": [register._row_to_dict(held_row)], "limits": [3, 9],
                "courses": [{"code": "1000009", "reason": "هناك متطلبات سابقة"}], **more})

        def choose(code, number):
            return register.act({"action": "choose", "code": code, "section": number})
        write()
        assert regsim.catalog_to_dict(regsim.catalog_from_dict(regsim.catalog_to_dict(offers)))[0]["sections"][0]["teacher"] == "teacher"
        answer, problem = choose("1000001", "1")                                    # the same course, its other section
        assert not problem
        first = autoregister._read(register.LOOK_FILE)
        assert first["state"] == "would" and first["options"][0]["custom"] and not first["options"][0]["waits"]
        assert first["pins"][0] == {"1000001": ["نظري|1"]} and first["options"][0]["adds"] and first["options"][0]["drops"] == []
        assert answer["look"]["options"][0]["label"].endswith("section 1")
        choose("1000003", "1")                                                      # a second choice replaces the first, not adds to it
        assert [o["custom"] for o in autoregister._read(register.LOOK_FILE)["options"]] == [True]
        assert choose("1000001", "2")[1] == "You already have this section."
        assert choose("1000007", "1")[0]["clash"]["with"][0]["code"] == "1000001", "a clash is a question, not a refusal"
        assert "does not let you" in choose("1000009", "1")[1] and "متطلبات" in choose("1000009", "1")[1]
        assert "more than" not in choose("1000010", "1")[1] and choose("1000010", "1")[0] is None, "a course with no sections is not known"
        assert choose("1000001", "9")[1] == "That section is not known." and choose(7, "1")[1] == "That section is not known."
        write(limits=[3, 3])
        assert "allows up to 3" in choose("1000003", "1")[1], "the portal's own hour limit is kept"
        write()
        answer, problem = choose("1000008", "1")                                    # full: watched until a seat opens
        assert not problem and autoregister._read(register.LOOK_FILE)["options"][0]["waits"] is True
        write(at=time.time() - 3600)
        assert choose("1000003", "1")[1].startswith("That is from an old read"), "an old look is not something to choose from"
        write(state="closed")
        assert choose("1000003", "1")[0] is None
        assert page.log == [], "choosing never touches the portal"
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_a_clash_asks_to_move_or_drop_and_a_watch_never_drops_before_the_seat_is_yours():
    """Choosing a section that clashes with a course you hold does not fail: it says which course and offers to move it
    to one of its own open sections that fits, or to drop it (or cancel, on the page). The answer is checked: only a
    course that really clashes, only an open section of its own. A full section chosen that way is watched with the
    hours of the week you hold still allowed, so nothing is dropped while the seat is not free, and taken once it is."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    from datetime import datetime
    kept = (register.LOOK_FILE, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    started = []
    register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))
    try:
        offers = term_offers() + [offer("1000007", "مادة تتعارض", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)")),
                                  offer("1000011", "مادة ممتلئة", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0), hours=2.0)]
        held_row = rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, sec("2", "[ 11:00_12:30 ] ن (و) ر (و)").slots, "room")
        register.fileio.write_json_atomic(register.LOOK_FILE, {
            "at": time.time(), "state": "same", "options": [], "pins": [], "catalog": regsim.catalog_to_dict(offers),
            "rows": [register._row_to_dict(held_row)], "limits": [2, 9], "courses": []})

        def choose(code, resolve=None):
            return register.act({"action": "choose", "code": code, "section": "1", **({"resolve": resolve} if resolve is not None else {})})
        answer, problem = choose("1000007")
        clash = answer["clash"]
        assert not problem and clash["code"] == "1000007" and clash["full"] is False
        assert [w["code"] for w in clash["with"]] == ["1000001"] and [m["section"] for m in clash["with"][0]["moves"]] == ["1"]
        assert not autoregister._read(register.LOOK_FILE)["options"], "a clash is a question: nothing is chosen yet"
        _, problem = choose("1000007", [{"code": "1000001", "do": "move", "section": "1"}])
        option = autoregister._read(register.LOOK_FILE)["options"][0]
        assert not problem and sorted(c["kind"] for c in option["changes"]) == ["add", "swap"]
        _, problem = choose("1000007", [{"code": "1000001", "do": "drop"}])
        option = autoregister._read(register.LOOK_FILE)["options"][0]
        assert not problem and sorted(c["kind"] for c in option["changes"]) == ["add", "drop"]
        assert choose("1000007", [{"code": "1000001", "do": "move", "section": "2"}])[1].startswith("That section of"), "not the one you hold"
        assert choose("1000007", [{"code": "1000003", "do": "drop"}])[1] == "That course does not clash with your choice."
        assert choose("1000007", [{"code": "1000001", "do": "burn"}])[1] == "That answer is not known."
        assert choose("1000007", "drop")[1] == "That answer is not known."

        answer, problem = choose("1000011")                                        # full, and it clashes
        assert answer["clash"]["full"] is True
        _, problem = choose("1000011", [{"code": "1000001", "do": "drop"}])
        look = autoregister._read(register.LOOK_FILE)
        assert not problem and look["options"][0]["waits"] is True
        look["state"] = "would"
        register.fileio.write_json_atomic(register.LOOK_FILE, look)
        assert register.act({"action": "use", "option": 0, "hours": 5})[1] == "That length of time is not known."
        _, problem = register.act({"action": "use", "option": 0, "hours": 72})
        assert not problem and started
        watched = started[-1]
        assert watched["hours"] == [2, 3], "the week you hold (3 hours) stays possible next to the new one (2)"
        assert 71 * 3600 < datetime.fromisoformat(watched["until"]).timestamp() - time.time() <= 72 * 3600
        rows = [held_row]
        held, locked = autoregister._split_held(rows, offers, {})
        plan = rp.solve(rp.goal_from_dict(watched), offers, held, locked=locked)
        assert [p.code for p in plan.best.picks] == ["1000001"], "while the seat is full, nothing is dropped"
        opened = [o if o.code != "1000011" else offer("1000011", "مادة ممتلئة", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)"), hours=2.0) for o in offers]
        plan = rp.solve(rp.goal_from_dict(watched), opened, held, locked=locked)
        assert [p.code for p in plan.best.picks] == ["1000011"], "once a seat is free it is taken, and the clash dropped"
    finally:
        register.LOOK_FILE, register._switch_on = kept
        restore(keep)


# ---------------------------------------------------------------- a course with a lecture and a lab

def lab_offer():
    """A course in two parts: the lecture on Sun/Tue and a lab alone on Saturday, two sections of each (invented)."""
    return rp.Offer("1000009", "مادة مع مختبر", 3.0, True, "", {
        "نظري": (sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ح (و) ث (و)")),
        "عملي": (sec("1", "[ 08:00_10:00 ] س (و)", activity="عملي"), sec("2", "[ 12:00_14:00 ] خ (و)", activity="عملي"))})


def test_a_lab_day_is_never_counted_as_a_day_you_come():
    """Students do not go to the lab that sits alone on Saturday or Thursday: it is registered (the portal asks for
    both parts) and still checked for clashes, but its day never counts against your days, your earliest or latest
    time or a day you would rather skip."""
    want = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "مادة مع مختبر"}], "hours": [3, 3],
                              "prefs": {"earliest": "09:30", "max_days": 2, "avoid_days": ["Sat", "Thu"]}})
    best = rp.solve(want, [lab_offer()]).best
    assert best is not None and {s.activity for s in best.picks[0].sections} == {"نظري", "عملي"}, "both parts are taken"
    assert best.violations == (), f"a lab day broke a rule: {best.violations}"
    assert best.days == ("Sun", "Tue"), "only the lecture days are days you come"
    clash = rp.Offer("1000010", "مادة السبت", 3.0, True, "", {"نظري": (sec("1", "[ 08:00_09:30 ] س (و)"),)})
    both = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "x"}, {"code": "1000010", "name": "y"}], "hours": [6, 6]})
    plan = rp.solve(both, [lab_offer(), clash])
    sat_lab = [s for p in plan.best.picks for s in p.sections if s.activity == "عملي"]
    assert sat_lab and sat_lab[0].number == "2", "a lab still may not clash with a lecture"
    assert rs.is_lab("عملي") and rs.is_lab("مختبر") and not rs.is_lab("نظري") and not rs.is_lab("")


def test_a_pinned_lecture_and_lab_are_that_exact_pair():
    """An option you picked pins each part by itself: lecture 1 with lab 2 is never lecture 2 with lab 1."""
    data = {"wants": [{"code": "1000009", "name": "مادة مع مختبر"}], "hours": [3, 3], "pins": {"1000009": ["عملي|2", "نظري|1"]}}
    best = rp.solve(rp.goal_from_dict(data), [lab_offer()]).best
    assert sorted((s.activity, s.number) for s in best.picks[0].sections) == [("عملي", "2"), ("نظري", "1")]
    old = {"wants": [{"code": "1000001", "name": "x"}], "hours": [3, 3], "pins": {"1000001": ["2"]}}
    assert chosen(rp.solve(rp.goal_from_dict(old), term_offers()).best) == {"تراكيب البيانات": "2"}, "a pin saved before still works"
    from uninotifier.web import register
    pick = rp.Pick("1000009", "x", 3.0, (lab_offer().activities["نظري"][0], lab_offer().activities["عملي"][1]), "must")
    assert register._pins([pick]) == {"1000009": ["عملي|2", "نظري|1"]}, "the page pins every part by itself"


def test_a_course_whose_lab_cannot_be_read_is_kept_whole_and_never_added_again():
    """Held: the lecture ties to the list, the lab's time cannot be read. The whole course is kept as it is (never half
    held and half locked): improve mode does not add it a second time, so nothing is staged and nothing loops."""
    keep = sandbox()
    try:
        lecture = rs.Registered("1000009", "مادة مع مختبر", 3.0, "1", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ح (و) ث (و)"), "room")
        lab = rs.Registered("1000009", "مادة مع مختبر", 3.0, "1", "عملي", True, (), "")
        held, locked = autoregister._split_held([lecture, lab], [lab_offer()], {})
        assert held == [] and len(locked) == 1 and len(locked[0].sections) == 2, "one course, kept whole"
        want = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "مادة مع مختبر", "must": True}], "hours": [3, 18], "mode": "improve"})
        plan = rp.solve(want, [lab_offer()], held, locked=locked)
        assert [p.kind for p in plan.best.picks] == ["locked"] and plan.best.hours == 3, "not added beside itself"
        page = FakePage([lab_offer()], before=[lecture, lab])
        out = autoregister.cycle(page, want, "pw")
        assert out.kind == "same" and not any(step[0] in ("add", "remove", "confirm") for step in page.log)
    finally:
        restore(keep)


def test_each_section_says_what_it_clashes_with_and_which_rule_it_breaks_and_a_new_course_with_a_lab_takes_both():
    """The course list marks each section of the last look: the course you hold it clashes with, a rule of yours it
    would break that your week keeps, and whether it is a lab. Choosing a lecture of a new course in two parts picks a
    lab that fits as well (an open one first); none fitting is said in a sentence, and nothing touches the portal."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        offers = term_offers() + [lab_offer(), offer("1000007", "مادة تتعارض", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)"))]
        held_row = rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, sec("2", "[ 11:00_12:30 ] ن (و) ر (و)").slots, "room")
        look = {"at": time.time(), "state": "same", "options": [], "pins": [], "catalog": regsim.catalog_to_dict(offers),
                "rows": [register._row_to_dict(held_row)], "limits": [3, 18], "courses": []}
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, {"wants": [{"code": "1000001"}], "prefs": {"earliest": "09:30", "avoid_days": ["Sun"]}})
        notes = register._notes(look, autoregister._read(autoregister.GOAL_FILE))
        assert notes["1000003|نظري|2"]["clash"] == [], "Algorithms S2 (Mon/Wed 8:00) is not at 11:00"
        assert any("before 9:30" in b for b in notes["1000003|نظري|2"]["breaks"]), "it starts before your earliest time"
        assert any("Sun" in b for b in notes["1000003|نظري|1"]["breaks"]), "Sun is a day you would rather skip"
        assert notes["1000007|نظري|1"]["clash"] == [{"code": "1000001", "name": "تراكيب البيانات"}], "same time as what you hold"
        assert notes["1000001|نظري|1"]["clash"] == [], "your own course's other section does not clash with itself"
        assert notes["1000004|نظري|2"]["breaks"] == [], "Mon/Wed 15:30 breaks nothing"
        assert notes["1000009|عملي|1"]["lab"] and not notes["1000009|نظري|1"]["lab"] and notes["1000009|عملي|1"]["breaks"] == [], \
            "a lab alone on Saturday breaks no rule"
        assert register._notes({"catalog": "nonsense"}, {}) == {}, "a look that cannot be read gives no notes, not an error"
        register.fileio.write_json_atomic(register.LOOK_FILE, look)
        assert register.screen()["notes"]["1000009|عملي|2"]["lab"]

        answer, problem = register.act({"action": "choose", "code": "1000009", "section": "1", "activity": "نظري"})
        assert not problem, problem
        option = autoregister._read(register.LOOK_FILE)["options"][0]
        add = next(c for c in option["changes"] if c["code"] == "1000009")
        assert add["kind"] == "add" and add["to"]["sections"] == ["1"] and len(add["to"]["labs"]) == 1, "the lecture and a lab"
        assert any(e["lab"] for e in option["new"]) and not any(e["lab"] for e in option["now"])
        assert option["stats"]["new"]["days"] == option["stats"]["now"]["days"] + 2, "Sun and Tue come; the lab day does not"
        pins = autoregister._read(register.LOOK_FILE)["pins"][0]["1000009"]
        assert len(pins) == 2 and pins[1].startswith("نظري|"), "both parts pinned, each by itself"

        full_labs = [o if o.code != "1000009" else rp.Offer("1000009", o.name, 3.0, True, "", {
            "نظري": o.activities["نظري"], "عملي": tuple(sec(s.number, "[ 08:00_10:00 ] س (و)", activity="عملي", seats=0) for s in o.activities["عملي"])})
            for o in offers]
        register.fileio.write_json_atomic(register.LOOK_FILE, {**look, "catalog": regsim.catalog_to_dict(full_labs)})
        _, problem = register.act({"action": "choose", "code": "1000009", "section": "1", "activity": "نظري"})
        assert not problem and autoregister._read(register.LOOK_FILE)["options"][0]["waits"] is True, "a full lab is watched"
        boxed = [o if o.code != "1000009" else rp.Offer("1000009", o.name, 3.0, True, "", {
            "نظري": o.activities["نظري"], "عملي": (sec("1", "[ 11:00_12:30 ] ن (و)", activity="عملي"),)}) for o in offers]
        register.fileio.write_json_atomic(register.LOOK_FILE, {**look, "catalog": regsim.catalog_to_dict(boxed)})
        _, problem = register.act({"action": "choose", "code": "1000009", "section": "1", "activity": "نظري"})
        assert problem.startswith("No lab section of"), problem

        lecture = rs.Registered("1000009", "مادة مع مختبر", 3.0, "1", "نظري", True, rs.parse_slots("[ 09:30_11:00 ] ح (و) ث (و)"), "room")
        lab = rs.Registered("1000009", "مادة مع مختبر", 3.0, "1", "عملي", True, (), "")
        register.fileio.write_json_atomic(register.LOOK_FILE, {**look, "rows": [register._row_to_dict(r) for r in (lecture, lab)]})
        _, problem = register.act({"action": "choose", "code": "1000009", "section": "2", "activity": "نظري"})
        assert "could not read all of it" in problem, "a course held in a way the app cannot read is never changed from here"
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_the_courses_screen_groups_your_courses_what_you_can_take_and_what_you_cannot():
    """Courses on Register: your totals read back from the portal (hours, confirmed, days you come, a lab day not
    counted), filters, Your courses, You can take (open or full, a full course with Watch), Can't take with reasons;
    a course opens to section cards with the days as boxes, the seats, a clash or a broken rule, and one action each.
    The schedule rows reach the page, so the totals are the portal's own."""
    from support import app_js, app_css
    from uninotifier.web import register
    import inspect
    js, css = app_js(), app_css()
    source = inspect.getsource(register.screen)
    assert '"rows": rows, "held": held' in source and "listed(look)" in source, "the rows the portal holds reach the page"
    for piece in ("regSummary(look)", 't("regMineTitle")', 't("regCanTitle")', 'regCantTake', "regDayBoxes(sec.time)",
                  "regNote(d, c.code, sec)", 't("regClashNote"', 't("regBreaks"', "watchFull(c)", 'reg.filter = id', "reg.fitOnly",
                  't("regSwapTo"', 't("regWatchForOpen")', 't("regPlusLab")', 't("regUnconfirmedTag")', "isLab(r.activity)"):
        assert piece in js, piece
    for rule in (".reg-daybox.campus", ".reg-daybox.online", ".reg-daybox.blended", ".reg-warn", ".reg-summary", ".reg-filter"):
        assert rule in css, rule
    assert 'ar: { Sun: "أحد"' in js, "Arabic day boxes are whole words, never 'الأ' for both Sunday and Wednesday"
    assert "regStateCard(d)" in js and 'look.state === "unconfirmed"' in js and 'none = !opts.length && look.state !== "unconfirmed"' in js,         "changes nobody confirmed are shown, and Nothing fits is not said over them"
    assert all(f't("{k}")' in js for k in ("regFailed", "regErrors", "regEnded")), "every end of a run has its own words"
    assert "regWeekEditor(d)" in js and 'kind: "regcell"' in js and 's.kind === "regcell" ? sheetRegCell(s)' in js, "Edit my week: a class and a free time open a sheet"
    assert 'action: "drop", code: e.code, keep: true' in js and 'keep: true })' in js and '{ action: "clear" }' in js, "each step builds on the last; Undo all clears"
    bar = js[js.index("function regActionBar("):js.index("function regOptionCardOld(")]
    assert "if (o.same || o.short) return null;" in bar and 'o.short ? h("span", { class: "reg-seat shut", text: t("regAddFirst") })' in js, \
        "a week under the least hours cannot be registered, and says to add a course first"


def test_a_look_never_throws_away_changes_you_have_not_confirmed_and_every_end_of_a_run_is_shown():
    """You may be registering by hand on the portal while the app looks: a look only reads, so changes you staged and
    did not confirm yet are left as they are and shown as not confirmed (a run you switched on still starts over from
    what is confirmed). A run that ended badly is not shown as off: confirming failed, stopped after errors, time over."""
    from uninotifier.web import register
    keep = sandbox()
    try:
        staged = rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", False, sec("2", "[ 11:00_12:30 ] ن (و) ر (و)").slots, "")
        page = FakePage(term_offers(), before=[staged])
        out = autoregister.cycle(page, goal(), None)
        assert out.kind == "unconfirmed" and page.discarded == 0 and page.rows == [staged], "a look changes nothing"
        assert out.snapshot is not None and "1" in out.text
        try:
            autoregister.cycle(page, goal(), "pw")
        except regdriver.RegistrationRefused:
            assert page.discarded == 1, "a run you switched on starts over from what is confirmed"
        else:
            raise AssertionError("a run went on over unconfirmed changes")
        for run_status, shown in (("confirm failed", "failed"), ("stopped after errors", "errors"), ("deadline reached", "ended"),
                                  ("stopped by you", "off"), ("done", "done"), (None, "off")):
            assert register._status({}, {"status": run_status}) == shown, run_status
    finally:
        restore(keep)


def test_the_week_is_edited_step_by_step_a_drop_leaves_at_once_and_every_step_can_be_undone():
    """Edit my week: drop a course, put another in its place, each step building on the one before (one option, all the
    changes); Undo throws the draft away. A course dropped with nothing new at its time leaves as soon as you say yes;
    one that leaves because a new section takes its time stays until that seat is yours. Nothing asks the portal."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    started = []
    register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))
    try:
        offers = term_offers() + [offer("1000007", "مادة تتعارض", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)"))]
        rows = [rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, sec("2", "[ 11:00_12:30 ] ن (و) ر (و)").slots, "room"),
                rs.Registered("1000003", "الخوارزميات", 3.0, "1", "نظري", True, sec("1", "[ 09:30_11:00 ] ح (و) ث (و)").slots, "room")]
        look = {"at": time.time(), "state": "same", "options": [], "pins": [], "catalog": regsim.catalog_to_dict(offers),
                "rows": [register._row_to_dict(r) for r in rows], "limits": [3, 18], "courses": []}
        register.fileio.write_json_atomic(register.LOOK_FILE, look)

        def act(**req):
            return register.act(req)

        def custom():
            return next(o for o in autoregister._read(register.LOOK_FILE)["options"] if o.get("custom"))
        _, problem = act(action="drop", code="1000003")
        assert not problem and [(c["kind"], c["code"]) for c in custom()["changes"]] == [("drop", "1000003")]
        assert custom()["drops_now"] == ["1000003"] and custom()["choice"]["drop"] is True
        _, problem = act(action="choose", code="1000004", section="1", activity="نظري", keep=True)
        assert not problem and sorted((c["kind"], c["code"]) for c in custom()["changes"]) == [("add", "1000004"), ("drop", "1000003")], \
            "the second step builds on the first"
        assert len([o for o in autoregister._read(register.LOOK_FILE)["options"] if o.get("custom")]) == 1, "one option for the whole week"
        _, problem = act(action="choose", code="1000005", section="1", activity="نظري")
        assert not problem and [(c["kind"], c["code"]) for c in custom()["changes"]] == [("add", "1000005")], "without keep it starts again"
        assert act(action="drop", code="9999999")[1] == "That course is not in your week."
        assert act(action="drop", code=5)[1] == "That course is not known."
        _, problem = act(action="clear")
        saved = autoregister._read(register.LOOK_FILE)
        assert not problem and not saved["options"] and "draft" not in saved and saved["state"] == "same", "Undo leaves the week you hold"
        act(action="drop", code="1000003")
        _, problem = act(action="drop", code="1000001", keep=True)
        assert not problem and custom()["short"] == 3, "a step under the least hours is kept, marked"
        stepped = autoregister._read(register.LOOK_FILE)
        stepped["state"] = "would"
        register.fileio.write_json_atomic(register.LOOK_FILE, stepped)
        assert "at least 3" in act(action="use", option=0, hours=24)[1], "but it cannot be registered"
        act(action="clear")
        act(action="drop", code="1000003")
        saved = autoregister._read(register.LOOK_FILE)
        saved["state"] = "would"
        register.fileio.write_json_atomic(register.LOOK_FILE, saved)
        _, problem = act(action="use", option=0, hours=24)
        assert not problem and started[-1]["exclude"] == ["1000003"], "a plain drop leaves at once"
        held, locked = autoregister._split_held(rows, offers, {})
        plan = rp.solve(rp.goal_from_dict(started[-1]), offers, held, locked=locked)
        assert [p.code for p in plan.best.picks] == ["1000001"], "the dropped course is not kept by improve mode"
        act(action="choose", code="1000007", section="1", activity="نظري", resolve=[{"code": "1000001", "do": "drop"}])
        assert custom()["drops_now"] == [], "a course that leaves for a new section at its time waits for that seat"
        act(action="drop", code="1000003")
        act(action="choose", code="1000003", section="1", activity="نظري", keep=True)
        assert not [o for o in autoregister._read(register.LOOK_FILE)["options"] if o.get("custom")], "back to the week you hold: no option"
    finally:
        register.LOOK_FILE, register._switch_on = kept
        restore(keep)


def test_firm_rules_are_never_broken_and_wishes_bend_only_when_nothing_else_fits():
    """A day you never come, a time kept free (online classes too) and a wish made firm are never broken by a new
    section; a lab you do not go to breaks none of them; a section you hold stays possible (it changes only when you
    choose so). The longest wait and a teacher to avoid are wishes: named when broken, firm only when you say so."""
    base = {"wants": goal_dict_wants(), "hours": [6, 18], "substitutes": False}
    never = rp.goal_from_dict({**base, "prefs": {"never_days": ["Sun"]}})
    best = rp.solve(never, term_offers()).best
    assert best and "Sun" not in best.days and all("Sun" not in s.attends() for p in best.picks for s in p.attended())
    gone = [m.want for m in rp.solve(never, term_offers()).missing if "firm" in m.reason]
    assert "استرجاع المعلومات" not in gone and "بحوث العمليات" in gone, "a course whose only section is on Sunday is named"
    free = rp.goal_from_dict({**base, "prefs": {"free": [{"day": "Mon", "from": "09:00", "to": "12:00"}]}})
    best = rp.solve(free, term_offers()).best
    assert not any(d == "Mon" and s.start < 720 and 540 < s.end for p in best.picks for s in p.slots() for d, _ in s.days), \
        "nothing on Monday 9 to 12, online included"
    firm_early = rp.goal_from_dict({**base, "prefs": {"earliest": "09:30", "firm": ["earliest"]}})
    assert all(s.start >= 570 for p in rp.solve(firm_early, term_offers()).best.picks for s in p.attended())
    lab_never = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "x"}], "hours": [3, 3], "prefs": {"never_days": ["Sat", "Thu"]}})
    assert rp.solve(lab_never, [lab_offer()]).best is not None, "a lab day is not a day you come"
    held = rp.Pick("1000006", "بحوث العمليات", 3.0, term_offers()[5].activities["نظري"], "held")
    kept = rp.solve(rp.goal_from_dict({**base, "mode": "improve", "prefs": {"never_days": ["Sun"]}}), term_offers(), [held])
    assert "1000006" in {p.code for p in kept.best.picks}, "a section you hold is never dropped for a firm rule"
    two = [offer("1000001", "تراكيب البيانات", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)"), sec("2", "[ 14:00_15:30 ] ن (و) ر (و)")),
           offer("1000002", "نظم الحوسبة", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"))]
    want2 = [{"code": "1000001", "name": "a"}, {"code": "1000002", "name": "b"}]
    wish = rp.goal_from_dict({"wants": want2, "hours": [6, 6], "prefs": {"max_gap": 60}})
    assert rp.solve(wish, two).best.violations == () and rp.solve(wish, two).best.picks[0].sections[0].number == "1", "no wait wins"
    two[0].activities["نظري"] = (sec("2", "[ 14:00_15:30 ] ن (و) ر (و)"),)
    bent = rp.solve(wish, two).best
    assert bent and any("wait" in v for v in bent.violations), "a wish bends and says so"
    firm_gap = rp.goal_from_dict({"wants": want2, "hours": [3, 6], "prefs": {"max_gap": 60, "firm": ["max_gap"]}})
    assert rp.solve(firm_gap, two).best.hours == 3, "a firm longest wait leaves one course out instead"
    teacher = [offer("1000001", "تراكيب البيانات", rs.parse_section(["", "1", "[ 09:30_11:00 ] ح (و) ث (و)", "r", "د. سامي", "نظري", "مفتوحة", "9"]),
                     rs.parse_section(["", "2", "[ 11:00_12:30 ] ح (و) ث (و)", "r", "د. ليلى", "نظري", "مفتوحة", "9"]))]
    avoid = rp.goal_from_dict({"wants": [{"code": "1000001", "name": "x"}], "hours": [3, 3], "prefs": {"avoid_teachers": ["سامي"]}})
    assert chosen(rp.solve(avoid, teacher).best) == {"تراكيب البيانات": "2"}
    for bad in ({"never_days": ["Fri"]}, {"free": [{"day": "Mon", "from": "12:00", "to": "11:00"}]}, {"firm": ["teachers"]}, {"max_gap": 9999}):
        try:
            rp.goal_from_dict({**base, "prefs": bad})
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_the_choices_keep_only_known_rules_and_count_the_weeks_that_fit_from_the_last_look():
    """Saving keeps only the rules the page knows (anything else sent is dropped), with at most 6 free times and 10
    teachers; the live count reads only the last look (no portal, nothing saved) and counts the weeks that fit exactly
    and those that come close by bending a wish."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, register.candidates)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    register.candidates = lambda: [{"code": c, "name": n, "name_ar": n, "hours": 3} for c, n in
                                   (("1000001", "تراكيب البيانات"), ("1000002", "نظم الحوسبة"), ("1000004", "علم الادراك"))]
    try:
        sent = {"wants": [{"code": "1000001"}, {"code": "1000002"}, {"code": "1000004"}], "hours": [3, 9],
                "prefs": {"never_days": ["Sun"], "evil": "x", "free": [{"day": "Mon", "from": "09:00", "to": "10:00"}], "firm": ["earliest"]}}
        clean, problem = register._clean_goal(sent)
        assert not problem and "evil" not in clean["prefs"] and clean["prefs"]["never_days"] == ["Sun"]
        many = {**sent, "prefs": {"free": [{"day": "Mon", "from": "09:00", "to": "10:00"}] * 7}}
        assert "at most 6" in register._clean_goal(many)[1]
        assert register.act({"action": "count", "goal": sent}) == ({"fits": None}, ""), "no look yet: nothing to count"
        register.fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time(), "state": "same", "options": [], "pins": [],
                                                               "catalog": regsim.catalog_to_dict(term_offers()), "rows": [], "limits": [3, 18]})
        answer, problem = register.act({"action": "count", "goal": sent})
        assert not problem and answer["fits"] >= 1 and answer["best"], answer
        strict = {**sent, "hours": [9, 9], "prefs": {"never_days": ["Sun", "Mon"]}}
        answer, _ = register.act({"action": "count", "goal": strict})
        assert answer["fits"] == 0, "no week of 9 hours without Sunday and Monday"
        assert not autoregister.GOAL_FILE.exists(), "counting saves nothing"
        saved = register._goal_view({**clean})
        assert saved["prefs"]["never_days"] == ["Sun"] and saved["prefs"]["firm"] == ["earliest"] and saved["prefs"]["free"][0]["day"] == "Mon"
    finally:
        register.LOOK_FILE, register.candidates = kept
        restore(keep)


def test_what_the_helper_did_is_kept_as_a_short_history_without_secrets():
    """Each new state of a run (and each start) is one line of What I did: when, what, a note (the schedule it
    registered); the same state twice is one line; at most 40 are kept; the page shows the newest first."""
    from uninotifier.web import register
    keep = sandbox()
    try:
        autoregister.save_state(status="closed")
        autoregister.save_state(status="closed")
        autoregister.save_state("18 hours, on campus Mon, Wed", status="registered")
        autoregister.remember("started", "MoodleSession=hunter2 until tomorrow")
        lines = register._history()
        assert [x["kind"] for x in lines] == ["started", "registered", "closed"], "newest first, one line per state"
        assert lines[1]["note"].startswith("18 hours") and "hunter2" not in lines[0]["note"], "notes pass the redaction"
        for i in range(60):
            autoregister.remember("closed" if i % 2 else "unavailable")
        import json
        assert len(json.loads(autoregister.HISTORY_FILE.read_text(encoding="utf-8"))) == autoregister.HISTORY_KEEP
        assert len(register._history()) == register.HISTORY_SHOWN and "history" in register.screen()
    finally:
        restore(keep)


def test_a_look_reads_the_page_offers_what_fits_says_what_to_let_go_and_never_leaves_the_portal_held():
    """The look the app starts, against a page that answers like the real one: changes staged by hand are shown and
    left alone (nothing offered on top, nothing thrown away); when no week keeps a firm rule, it says which rule to let
    go of; a page that breaks is reported as an error. Every time the portal is free again afterwards."""
    import threading
    from uninotifier import failsafe, regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, failsafe.bug)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    reported = []
    failsafe.bug = lambda *a, **k: reported.append(a[0])
    try:
        goal = rp.goal_from_dict({"wants": [{"code": "1000001", "name": "Course A"}], "hours": [3, 18],
                                  "prefs": {"earliest": "17:00", "firm": ["earliest"]}})
        offers = regsim.sample(goal)
        section = offers[0].activities["نظري"][0]
        staged = rs.Registered("1000001", "Course A", 3.0, section.number, section.activity, False, section.slots, "room")

        def look_at(page):
            class Session:
                def __init__(self, armed=False):
                    assert armed is False, "a look never opens the page armed"

                def __enter__(self):
                    if page is None:
                        raise TimeoutError("page.goto: Timeout 45000ms exceeded")
                    return page

                def __exit__(self, *exc):
                    return None
            regdriver.Session = Session
            lock = threading.Lock()
            lock.acquire()
            register._state["looking"] = True
            register._look_thread(goal, lock)
            assert lock.acquire(blocking=False) and not register._state["looking"], "the portal is free again"
            return autoregister._read(register.LOOK_FILE)

        page = regsim.SimPortal(offers, before=[staged], hours=(3, 18))
        look = look_at(page)
        assert look["state"] == "unconfirmed" and look["options"] == [] and look["help"] == []
        assert [r["confirmed"] for r in look["rows"]] == [False] and look["catalog"], "what is staged and the sections are shown"
        assert page.log == [], "a look never throws away, adds or confirms anything"

        look = look_at(regsim.SimPortal(offers, hours=(3, 18)))
        assert look["options"] == [] and look["missing"], "no section starts at 17:00 or later, a firm rule"
        assert any(h["text"].startswith("If you let a lecture start before 17:00") and h["grid"] for h in look["help"])

        register.log.disabled = True                     # the failure below is logged on purpose: keep the run quiet
        look = look_at(None)
        assert look["state"] == "error" and "TimeoutError" in look["text"] and reported == ["bot:register-look"]
    finally:
        register.LOOK_FILE, regdriver.Session, failsafe.bug = kept
        register.log.disabled = False
        restore(keep)


def test_no_breaks_keeps_classes_back_to_back_as_a_wish_or_a_must():
    """"No breaks" is a longest wait of zero: classes of a day follow one another (the university's times touch, 09:30
    after 08:00-09:30). As a wish a week with a break bends and says so in words; made firm, a course that would leave a
    break stays out; when nothing fits, letting breaks back in is suggested. Zero is kept everywhere, never read as
    "let the app choose"."""
    from uninotifier.web import register
    two = [offer("1000001", "تراكيب البيانات", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)")),
           offer("1000002", "نظم الحوسبة", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"))]
    want2 = [{"code": "1000001", "name": "a"}, {"code": "1000002", "name": "b"}]
    wish = rp.goal_from_dict({"wants": want2, "hours": [6, 6], "prefs": {"max_gap": 0}})
    assert wish.prefs.max_gap == 0, "zero is no breaks, not nothing"
    best = rp.solve(wish, two).best
    assert best.violations == () and best.hours == 6, "back to back: 08:00-09:30 then 09:30-11:00 (or 09:30 then 11:00)"
    two[0].activities["نظري"] = (sec("2", "[ 14:00_15:30 ] ن (و) ر (و)"),)
    bent = rp.solve(wish, two).best
    assert bent.hours == 6 and any(v.endswith("3:00 break, and you asked for no breaks") for v in bent.violations), bent.violations
    firm = rp.goal_from_dict({"wants": want2, "hours": [3, 6], "prefs": {"max_gap": 0, "firm": ["max_gap"]}})
    assert rp.solve(firm, two).best.hours == 3, "made firm, the course that would leave a break stays out"
    raw, problem = register._clean_goal({"wants": want2, "hours": [3, 6], "prefs": {"max_gap": 0, "firm": ["max_gap"]}})
    assert not problem and raw["prefs"]["max_gap"] == 0, "the choices keep zero"
    assert register._goal_view(raw)["prefs"]["max_gap"] == 0, "and show it back as no breaks"
    for bad in (-5, 601, "x", True):
        _, problem = register._clean_goal({"wants": want2, "hours": [3, 6], "prefs": {"max_gap": bad}})
        assert problem, f"{bad!r} is refused"
    rules = (Path(register.__file__).parent / "static" / "js" / "93-register-rules.js").read_text(encoding="utf-8")
    assert '["0", t("regNoBreaks")]' in rules and 'p.max_gap != null' in rules, "the choice exists and zero is shown chosen"


def test_when_no_breaks_leaves_nothing_letting_breaks_back_is_suggested():
    from uninotifier.web import register
    two = [offer("1000001", "تراكيب البيانات", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)")),
           offer("1000002", "نظم الحوسبة", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"))]
    goal = rp.goal_from_dict({"wants": [{"code": "1000001", "name": "a", "must": True}, {"code": "1000002", "name": "b", "must": True}],
                              "hours": [6, 6], "prefs": {"max_gap": 0, "firm": ["max_gap"]}})
    snapshot = autoregister.Snapshot(two, [], [], [], rp.solve(goal, two), goal, [], [], (None, None))
    texts = [h["text"] for h in register._suggestions(snapshot, goal)]
    assert any(x.startswith("If you allow breaks between classes, this works") for x in texts), texts


def _choose_use_run(offers, rows, limits, steps, goal=None):
    """The app's own path: the steps (choose, drop) on a look of `offers` with `rows` held, Use, then one run of the
    helper with the password against a page answering like the portal. Returns (problem, page, goal used)."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    if goal is not None:
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, goal)
    register.fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time(), "state": "same", "options": [], "pins": [],
                                      "catalog": regsim.catalog_to_dict(offers), "rows": [register._row_to_dict(r) for r in rows],
                                      "limits": list(limits), "courses": []})
    for step in steps:
        _, problem = register.act(step)
        if problem:
            return problem, None, None
    started = []
    kept = register._switch_on
    register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))
    try:
        _, problem = register.act({"action": "use", "option": 0, "hours": 8})
    finally:
        register._switch_on = kept
    if problem:
        return problem, None, None
    page = FakePage(offers, before=tuple(rows), hours=tuple(limits))
    autoregister.cycle(page, rp.goal_from_dict(started[-1]), "pw")
    return "", page, started[-1]


def test_a_course_you_hold_never_leaves_before_what_replaces_it_is_yours():
    """Moving a course you hold to a full section, or dropping one to make room for a full one, keeps the week you hold
    until that seat opens; then the change is made in one go. A section that breaks a rule you made a must cannot be
    chosen (the note says why), and a held week that already breaks the most days never loses a course for it."""
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        def x_offers(seats):
            return [offer("1000001", "X", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)", seats=seats), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)")),
                    offer("1000003", "Y", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"))]
        offers = x_offers(0)
        rx = rs.Registered("1000001", "X", 3.0, "2", "نظري", True, offers[0].activities["نظري"][1].slots, "room")
        ry = rs.Registered("1000003", "Y", 3.0, "1", "نظري", True, offers[1].activities["نظري"][0].slots, "room")
        problem, page, goal = _choose_use_run(offers, [rx, ry], (3, 18), [{"action": "choose", "code": "1000001", "section": "1"}])
        assert not problem and page.log == [] and [(r.code, r.section) for r in page.rows] == [("1000001", "2"), ("1000003", "1")], \
            ("a full section waited for: the section you hold stays", page.log)
        opened = FakePage(x_offers(5), before=(rx, ry))
        assert autoregister.cycle(opened, rp.goal_from_dict(goal), "pw").kind == "registered"
        assert sorted((r.code, r.section) for r in opened.rows) == [("1000001", "1"), ("1000003", "1")], "the seat opened: moved"

        # a section before a firm earliest: refused when chosen, and its note says so
        firm = {"wants": [{"code": "1000001", "name": "X"}], "hours": [3, 18], "prefs": {"earliest": "10:00", "firm": ["earliest"]}}
        problem, _, _ = _choose_use_run(x_offers(20), [rx, ry], (3, 18), [{"action": "choose", "code": "1000001", "section": "1"}], firm)
        assert "must" in problem, problem
        notes = register.screen()["notes"]
        assert notes["1000001|نظري|1"]["firm"] == "it starts 9:30, before 10:00, a must of yours" and not notes["1000001|نظري|2"]["firm"], notes
        courses = (Path(register.__file__).parent / "static" / "js" / "91-register-courses.js").read_text(encoding="utf-8")
        week = (Path(register.__file__).parent / "static" / "js" / "92-register-week.js").read_text(encoding="utf-8")
        assert "!note.firm" in courses and courses.count("regFirmNote") == 1 and "(note && note.firm)" in courses, "shown, not fitting, button off"
        assert week.count("regFirmNote") == 1 and "(note && note.firm)" in week

        # the week you hold already comes on two days, more than a firm "one day": nothing you hold is dropped for it
        days = {"wants": [{"code": "1000001", "name": "X"}], "hours": [3, 18], "prefs": {"max_days": 1, "firm": ["max_days"]}}
        problem, page, _ = _choose_use_run(x_offers(20), [rx, ry], (3, 18), [{"action": "choose", "code": "1000001", "section": "1"}], days)
        assert problem or {r.code for r in page.rows} == {"1000001", "1000003"}, page.log

        # the portal allows 6 hours: Y is dropped to make room for Z, which is full: Y stays until Z is yours
        autoregister.GOAL_FILE.unlink(missing_ok=True)
        three = [offer("1000001", "X", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
                 offer("1000003", "Y", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)")),
                 offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=0))]
        x1 = rs.Registered("1000001", "X", 3.0, "1", "نظري", True, three[0].activities["نظري"][0].slots, "room")
        problem, page, goal = _choose_use_run(three, [x1, ry], (3, 6), [{"action": "drop", "code": "1000003"},
                                                                       {"action": "choose", "code": "1000005", "section": "1", "keep": True}])
        assert not problem and page.log == [] and {r.code for r in page.rows} == {"1000001", "1000003"}, ("Y stays while Z is full", page.log)
        three[2] = offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=4))
        opened = FakePage(three, before=(x1, ry), hours=(3, 6))
        assert autoregister.cycle(opened, rp.goal_from_dict(goal), "pw").kind == "registered"
        assert {r.code for r in opened.rows} == {"1000001", "1000005"}, "Z opened: Y leaves and Z comes in, confirmed together"

        # with room for all three, a drop you made goes at once even while Z waits
        problem, page, _ = _choose_use_run(three[:2] + [offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=0))],
                                           [x1, ry], (3, 18), [{"action": "drop", "code": "1000003"},
                                                               {"action": "choose", "code": "1000005", "section": "1", "keep": True}])
        assert not problem and {r.code for r in page.rows} == {"1000001"}, "a drop that makes no room for anything is yours at once"
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_only_a_lab_that_comes_with_a_lecture_is_a_day_you_skip():
    """A lab registered with its lecture sits alone and students do not go: its day does not count. A course that is
    only a lab, or a part named lecture and lab at once, is a class you come to: its days count and your rules apply."""
    from uninotifier.web import register
    assert rs.is_lab("عملي") and rs.is_lab("مختبر") and not rs.is_lab("نظري/عملي") and not rs.is_lab("نظري وعملي")
    saturday = sec("1", "[ 08:00_09:30 ] س (و)", activity="عملي")
    alone = rp.Pick("1000009", "Lab only", 1.0, (saturday,), "must")
    with_lecture = rp.Pick("1000009", "X", 3.0, (sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"), saturday), "must")
    assert alone.attended() == saturday.slots, "a lab alone is a class you come to"
    assert with_lecture.attended() == with_lecture.sections[0].slots, "beside its lecture, it is not"
    never = rp.goal_from_dict({"wants": [{"code": "1000009", "name": "x"}], "hours": [1, 3], "prefs": {"never_days": ["Sat"]}})
    lab_only = rp.Offer("1000009", "Lab only", 1.0, True, "", {"عملي": (saturday,)})
    assert rp.solve(never, [lab_only]).best is None or not rp.solve(never, [lab_only]).best.picks, "never on Saturday holds"
    assert rp.firm_reason(never.prefs, saturday, skip_lab=False) and not rp.firm_reason(never.prefs, saturday)
    js = (Path(register.__file__).parent / "static" / "js" / "91-register-courses.js").read_text(encoding="utf-8")
    assert "!/نظري|lecture/i.test(activity" in js and "rows.some((x) => x.code === r.code && !isLab(x.activity))" in js


def test_the_choices_refuse_wrong_shapes_with_a_sentence_and_store_only_what_the_helper_reads():
    from uninotifier.web import register
    base = {"wants": [{"code": "1000001", "name": "a"}], "hours": [3, 18]}
    for prefs in ({"free": 5}, {"avoid_teachers": 7}, {"firm": "earliest"}, {"never_days": "Sat"}):
        keep, problem = register._clean_goal({**base, "prefs": prefs})
        assert keep is None and problem, f"{prefs} is refused with a sentence, not a crash"
    keep, problem = register._clean_goal({**base, "prefs": {
        "free": [{"day": "Mon", "from": "09:00", "to": "10:00", "extra": "x" * 5000}],
        "avoid_teachers": ["Dr. " + "x" * 500, "Dr. " + "x" * 500, " "], "firm": ["earliest", "earliest"]}})
    assert not problem, problem
    assert keep["prefs"]["free"] == [{"day": "Mon", "from": "09:00", "to": "10:00"}], "unknown keys are not stored"
    assert keep["prefs"]["avoid_teachers"] == ["Dr. " + "x" * 76] and keep["prefs"]["firm"] == ["earliest"], "short, each once"


def test_the_week_and_the_sections_can_be_tapped_only_when_a_tap_would_work():
    import time
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        def look(at, state="same"):
            register.fileio.write_json_atomic(register.LOOK_FILE, {"at": at, "state": state, "options": [], "pins": [], "rows": []})
            return register.screen()["editable"]
        assert look(time.time()) and not look(time.time() - register.LOOK_FRESH - 60), "an old look: Check again first"
        assert not look(time.time(), "unconfirmed") and not look(time.time(), "closed")
        import os
        env = os.environ.get("AUTO_REGISTER")
        os.environ["AUTO_REGISTER"] = "true"
        try:
            register.fileio.write_json_atomic(autoregister.GOAL_FILE, {"wants": [{"code": "1000001", "name": "a"}], "armed": True,
                                                                      "until": "2999-01-01T00:00:00"})
            assert autoregister.armed() and not look(time.time()), "while the helper is on"
        finally:
            os.environ.pop("AUTO_REGISTER", None)
            if env is not None:
                os.environ["AUTO_REGISTER"] = env
        js = (Path(register.__file__).parent / "static" / "js")
        assert "!d.editable" in (js / "92-register-week.js").read_text(encoding="utf-8")
        assert "!d.editable" in (js / "91-register-courses.js").read_text(encoding="utf-8")
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_a_drop_for_room_waits_even_when_the_new_seat_was_open_and_a_week_against_a_must_is_refused():
    """The seat seen open can fill before the run: a course dropped to make room for it still stays until it is yours.
    A week that breaks the most days or the longest wait you made a must is refused with the reason, instead of
    switching on a run that would only end doing nothing. The part chosen for you with a new course keeps your musts."""
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        three = [offer("1000001", "X", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
                 offer("1000003", "Y", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)")),
                 offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=4))]
        x1 = rs.Registered("1000001", "X", 3.0, "1", "نظري", True, three[0].activities["نظري"][0].slots, "room")
        y1 = rs.Registered("1000003", "Y", 3.0, "1", "نظري", True, three[1].activities["نظري"][0].slots, "room")
        steps = [{"action": "drop", "code": "1000003"}, {"action": "choose", "code": "1000005", "section": "1", "keep": True}]
        three_full = three[:2] + [offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=0))]
        problem, _, goal = _choose_use_run(three, [x1, y1], (3, 6), steps)
        assert not problem and "1000003" not in goal["exclude"], "Y makes the room for Z: it is not dropped by itself"
        late = FakePage(three_full, before=(x1, y1), hours=(3, 6))          # Z filled between the look and the run
        autoregister.cycle(late, rp.goal_from_dict(goal), "pw")
        assert late.log == [] and {r.code for r in late.rows} == {"1000001", "1000003"}, late.log
        opened = FakePage(three, before=(x1, y1), hours=(3, 6))
        autoregister.cycle(opened, rp.goal_from_dict(goal), "pw")
        assert {r.code for r in opened.rows} == {"1000001", "1000005"}, "when Z can be had: Y out, Z in, one step"

        days = {"wants": [{"code": "1000001", "name": "X"}], "hours": [3, 18], "prefs": {"max_days": 1, "firm": ["max_days"]}}
        x_two = [offer("1000001", "X", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)")), three[1]]
        x2 = rs.Registered("1000001", "X", 3.0, "2", "نظري", True, x_two[0].activities["نظري"][1].slots, "room")
        problem, _, _ = _choose_use_run(x_two, [x2, y1], (3, 18), [{"action": "choose", "code": "1000001", "section": "1"}], days)
        assert "must" in problem and "days" in problem, problem

        never_sat = {"wants": [{"code": "1000009", "name": "x"}], "hours": [3, 18], "prefs": {"never_days": ["Tue"]}}
        problem, _, _ = _choose_use_run([lab_offer()], [], (1, 18),
                                        [{"action": "choose", "code": "1000009", "section": "1", "activity": "عملي"}], never_sat)
        assert "must" in problem and "Tue" in problem, ("the lecture picked with the lab is on Sun/Tue", problem)
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_an_option_that_waits_for_a_seat_says_which_changes_happen_as_soon_as_you_say_yes():
    """An option with a full section and other changes is not all-or-nothing: the helper's first round makes what it can
    now (a plain drop, an open seat) and waits for the full one. The option marks exactly those changes, worked out by the
    same chooser the run uses, so the page never says "your week stays as it is" while part of it changes at once."""
    from uninotifier.web import register
    keep = sandbox()
    kept = register.LOOK_FILE
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    try:
        four = [offer("1000001", "X", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 14:00_15:30 ] ح (و) ث (و)", seats=0)),
                offer("1000003", "Y", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)")),
                offer("1000005", "Z", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)")),
                offer("1000007", "W", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0))]
        x1 = rs.Registered("1000001", "X", 3.0, "1", "نظري", True, four[0].activities["نظري"][0].slots, "room")
        y1 = rs.Registered("1000003", "Y", 3.0, "1", "نظري", True, four[1].activities["نظري"][0].slots, "room")
        steps = [{"action": "drop", "code": "1000003"}, {"action": "choose", "code": "1000005", "section": "1", "keep": True},
                 {"action": "choose", "code": "1000007", "section": "1", "keep": True}]
        def shown():                                                     # as the page gets it
            return register.screen()["look"]["options"][0]
        problem, page, _ = _choose_use_run(four, [x1, y1], (3, 12), steps)
        option = shown()
        assert not problem and option["waits"] is True
        marked = sorted((option["changes"][i]["kind"], option["changes"][i]["code"]) for i in option["at_once"])
        assert marked == [("add", "1000005"), ("drop", "1000003")], marked
        assert {r.code for r in page.rows} == {"1000001", "1000005"}, "the first round did exactly what the option marks"
        saved = autoregister._read(autoregister.GOAL_FILE)                # a rule saved after the option was made
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, {**saved, "prefs": {"never_days": ["Mon"]}})
        option = shown()
        assert ("add", "1000005") not in [(option["changes"][i]["kind"], option["changes"][i]["code"]) for i in option["at_once"]], \
            "Z is on a Monday you now never come: it is no longer said to happen at once"
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, saved)

        problem, page, _ = _choose_use_run(four, [x1, y1], (3, 12), [{"action": "choose", "code": "1000001", "section": "2"}])
        option = shown()
        assert not problem and option["waits"] is True and option["at_once"] == [], "a swap to a full seat changes nothing yet"
        assert page.log == [], page.log
    finally:
        register.LOOK_FILE = kept
        restore(keep)


def test_a_run_you_turned_off_must_end_before_another_can_start():
    """Turn off writes the stop file; the run sees it only when it wakes (up to 30 seconds). Switching on again before
    then would let that old run carry on with the OLD choice (and switch the new one off when it ends), so it is
    refused while the stop is still pending and a run holds the portal; once the run is gone it works."""
    import os
    from uninotifier import portal
    from uninotifier.bot import portal_flow
    from uninotifier.web import register
    keep = sandbox()
    kept = (portal.credentials, os.environ.get("AUTO_REGISTER"))
    portal.credentials = lambda: ("invented", "invented")
    os.environ["AUTO_REGISTER"] = "true"
    goal = {"wants": [{"code": "1000001", "name": "x", "must": True}], "hours": [3, 18]}
    try:
        autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
        with portal_flow._portal_lock:                                   # the old run still holds the portal
            _, problem = register._switch_on(dict(goal))
            assert "stopping" in problem and not autoregister._read(autoregister.GOAL_FILE).get("armed"), problem
            assert autoregister.STOP_FILE.exists(), "the old run still has to see its stop"
        _, problem = register._switch_on(dict(goal))                     # the run ended: the portal is free
        assert not problem and autoregister._read(autoregister.GOAL_FILE).get("armed")
    finally:
        portal.credentials = kept[0]
        if kept[1] is None:
            os.environ.pop("AUTO_REGISTER", None)
        else:
            os.environ["AUTO_REGISTER"] = kept[1]
        restore(keep)


def test_switched_on_while_registration_is_open_it_never_says_it_waits_for_registration():
    """Between Yes and the helper's first round there is no run state yet: the page says it is working when the watch
    saw registration open, and waiting only while it is shut."""
    import os
    from uninotifier import registration_watch
    from uninotifier.web import register
    keep = sandbox()
    kept = (registration_watch.STATE_FILE, os.environ.get("AUTO_REGISTER"))
    registration_watch.STATE_FILE = autoregister.GOAL_FILE.parent / "watch.json"
    os.environ["AUTO_REGISTER"] = "true"
    try:
        raw = {"armed": True}
        registration_watch.observe(True)
        assert register._status(raw, {}) == "working"
        registration_watch.observe(False)
        assert register._status(raw, {}) == "waiting"
        assert register._status(raw, {"status": "closed"}) == "waiting" and register._status(raw, {"status": "asks"}) == "asks"
    finally:
        registration_watch.STATE_FILE = kept[0]
        if kept[1] is None:
            os.environ.pop("AUTO_REGISTER", None)
        else:
            os.environ["AUTO_REGISTER"] = kept[1]
        restore(keep)


def test_every_rule_sentence_of_the_planner_is_said_in_arabic_on_the_arabic_app():
    """The planner words a broken rule in English (the chat's language); on the Arabic app Register says each one in
    Arabic, never an English sentence mixed into the page. Every sentence the planner can make is checked here, so a
    change of its wording cannot quietly bring English back."""
    import json
    import shutil
    import subprocess
    sec = lambda n, cell: rs.parse_section(["", n, cell, "room", "د. سامي", "نظري", "مفتوحة", "9"])   # noqa: E731
    early, late, mon = sec("1", "[ 08:00_09:30 ] ح (و)"), sec("2", "[ 14:00_16:30 ] ح (و)"), sec("3", "[ 11:00_12:30 ] ن (و)")
    picks = [rp.Pick("1000001", "مادة مخترعة", 3.0, (early,), "must"), rp.Pick("1000002", "مادة ثانية", 3.0, (late,), "must"),
             rp.Pick("1000003", "مادة ثالثة", 3.0, (mon,), "must")]
    said = set()
    for gap in (60, 0):
        prefs = rp.Prefs(earliest=540, latest=900, avoid_days=("Sun",), max_days=1, max_gap=gap, avoid_teachers=("سامي",))
        said |= set(rp._measure(picks, rp.Goal(prefs=prefs))[4])
    assert len(said) == 9, said                # a wait, no breaks, a start, an end, a day, the days, a teacher per course
    for prefs in (rp.Prefs(never_days=("Sun",)), rp.Prefs(avoid_days=("Sun",), firm=("avoid_days",)),
                  rp.Prefs(earliest=540, firm=("earliest",)), rp.Prefs(latest=900, firm=("latest",)),
                  rp.Prefs(free=(("Sun", 840, 900),))):
        said.add(rp.firm_reason(prefs, late if prefs.latest or prefs.free else early))
    lab = lambda n, cell: rs.parse_section(["", n, cell, "room", "د. سامي", "عملي", "مفتوحة", "9"])   # noqa: E731
    said |= {rp.firm_reason(rp.Prefs(lab_from=840), lab("4", "[ 10:00_13:00 ] ح (و)"), False),
             rp.firm_reason(rp.Prefs(lab_to=1020), lab("5", "[ 15:00_18:00 ] ح (و)"), False)}
    assert "" not in said and len(said) == 16, said
    import re
    from support import app_js
    script = app_js()
    parts = [re.search(r"function t\(key, vars\) \{.*?\n\}\n", script, re.S).group(0),
             re.search(r"const REG_DAYS = .*?\};\n", script, re.S).group(0),
             re.search(r"const REG_RULE_WORDS = .*?\nfunction regRuleWords\(text\) \{.*?\n\}\n", script, re.S).group(0)]
    strings = (support_static("js/10-strings.js"))
    node = shutil.which("node")
    assert node
    program = (strings + "\nlet voice = '';\nconst prefs = { lang: 'ar' };\n" + "\n".join(parts)
               + f"\nconsole.log(JSON.stringify({json.dumps(sorted(said), ensure_ascii=False)}.map(regRuleWords)));")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    for english, arabic in zip(sorted(said), json.loads(done.stdout)):
        assert not re.search(r"[A-Za-z]", arabic), (english, arabic)
    assert "regRuleWords(note.firm)" in script and "regRuleWords(x)" in script and "gives_up.map(regRuleWords)" in script
    import inspect                                     # the yes card's own two sentences (autoregister.bends) keep their shape
    bends = inspect.getsource(autoregister.bends)
    assert 'is taken instead of a course you chose"' in bends and 'is not in it ({m.reason})"' in bends
    assert "is taken instead of a course you chose$/" in script and r"is not in it \((.*)\)$/" in script


def support_static(name: str) -> str:
    from uninotifier.web import server
    return (server.STATIC_DIR / name).read_text(encoding="utf-8")


def renamed_week():
    """What you hold, as the portal's schedule shows it: one course under an older code and title (only its section and
    times tie it), one under an older code with the list's own name, one as the list has it."""
    offers = term_offers()
    part = lambda i, n: offers[i].activities["نظري"][n].slots          # noqa: E731
    return offers, [rs.Registered("0900006", "النماذج القديمة", 3.0, "1", "نظري", True, part(5, 0), "room"),
                    rs.Registered("0900001", "تراكيب البيانات", 3.0, "2", "نظري", True, part(0, 1), "room"),
                    rs.Registered("1000003", "الخوارزميات", 3.0, "1", "نظري", True, part(2, 0), "room")]


def test_a_course_your_schedule_names_by_an_older_code_is_yours_on_the_page_with_both_names():
    """The page matches what you hold against the course list, the sections and the options by the list's code: a course
    the schedule calls by an older code is yours (not one to take again, to watch or to choose), the other name in
    brackets. The look file keeps the portal's words; choose and drop take the list's code."""
    import time
    from uninotifier import regsim
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, register.candidates, register.held_back)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    register.candidates = lambda: [{"code": "1000002", "name": "نظم الحوسبة", "name_ar": "نظم الحوسبة", "hours": 3.0, "kind": "x"}]
    register.held_back = lambda: {"1000004": "senior"}
    try:
        offers, rows = renamed_week()
        look = {"at": time.time(), "state": "same", "options": [], "pins": [], "catalog": regsim.catalog_to_dict(offers),
                "rows": [register._row_to_dict(r) for r in rows], "limits": [3, 18], "courses": [],
                "held": [{"code": r.code, "section": r.section, "activity": r.activity} for r in rows]}
        register.fileio.write_json_atomic(register.LOOK_FILE, look)
        shown = register.screen()
        assert [x["code"] for x in shown["look"]["held"]] == [x["code"] for x in shown["look"]["rows"]] == ["1000006", "1000001", "1000003"]
        first = shown["look"]["rows"][0]
        assert (first["name"], first["portal_code"], first["portal_name"]) == ("بحوث العمليات", "0900006", "النماذج القديمة")
        assert shown["also_named"] == {"1000006": "النماذج القديمة"}, "the same name under another code needs no brackets"
        assert "portal_code" not in shown["look"]["rows"][2] and shown["held_back"] == {"1000004": "senior"}
        assert [c["code"] for c in shown["courses"]] == ["1000002", "1000006", "1000001", "1000003"], "what you hold stays choosable"
        assert register._clean_goal({"wants": [{"code": "1000003", "name": "x"}]})[1] == ""
        assert "passed 90 hours" in register.act({"action": "choose", "code": "1000004", "section": "1"})[1], "held back by the plan"
        assert register.act({"action": "drop", "code": "1000006"})[1] == "", "dropped by the code the page knows it by"
        assert autoregister._read(register.LOOK_FILE)["rows"][0]["code"] == "0900006", "the look keeps the portal's words"
        assert register.listed({"rows": look["rows"]})[0][0]["code"] == "0900006", "no course list: the rows as they are"
        assert register.listed({"rows": look["rows"], "catalog": "not a list"})[0][0]["code"] == "0900006"
        no_times = [{**look["rows"][0], "time": ""}] + look["rows"][1:]          # the helper keeps it as it is: so does the page
        assert register.listed({**look, "rows": no_times})[0][0]["code"] == "0900006"
        assert register._with_held([], shown["look"]["rows"]) == [], "no study plan read: nothing is restricted, nothing added"
    finally:
        register.LOOK_FILE, register.candidates, register.held_back = kept
        restore(keep)


def test_the_degree_plan_counts_a_course_registered_under_an_older_code_once_in_its_group():
    """Next term's courses are the study plan's (under its code and group, the schedule's other name beside it): never
    also among what is still to take, and their hours count. One the look could not tie is found by its name."""
    from types import SimpleNamespace
    from uninotifier.web import data
    course = lambda code, name, status="open": {"code": code, "name": name, "hours": 3.0, "status": status, "prereqs": []}  # noqa: E731
    plan = {"categories": [{"name": "متطلبات تخصص (اجبارية)", "required": 9.0, "passed": 0.0, "remaining": 9.0, "courses": [
        course("1000006", "بحوث العمليات"), course("1000001", "تراكيب البيانات", "failed"), course("1000007", "الروبوتات")]}]}
    registered = {"1000006": {"code": "1000006", "name": "بحوث العمليات", "hours": 3.0, "portal_code": "0900006",
                              "portal_name": "النماذج القديمة"},
                  "0900001": {"code": "0900001", "name": "تراكيب البيانات", "hours": 3.0}}
    out = data.degree_of(plan, [], SimpleNamespace(en={}, ar={}, ar_by_en={}), registered)
    assert [(c["code"], c["also"], c["group_ar"]) for c in out["next_term"]] == [
        ("1000006", "النماذج القديمة", "متطلبات تخصص (اجبارية)"), ("1000001", "", "متطلبات تخصص (اجبارية)")]
    assert [c["code"] for g in out["groups"] for c in g["courses"]] == ["1000007"] and out["progress"]["next"] == 6.0
    assert data._in_plan({"0900009": {"name": "مادة أخرى"}}, plan) == {"0900009": {"name": "مادة أخرى"}}, "not in the plan: as it is"


def test_a_course_you_hold_under_another_code_is_remembered_and_never_added_beside_itself():
    """Tied once by its section and times, the older code is remembered as that course's face: after its room or time
    changes it is still that course, and even when no section ties it the chooser never adds the course beside it."""
    keep = sandbox()
    try:
        offers, rows = renamed_week()
        page = FakePage(offers, before=tuple(rows))
        wants = goal(hours=[9, 18])
        assert {p.code for p in autoregister.gather(page, wants).held} >= {"1000006", "1000001"}
        assert autoregister._read(autoregister.ALIASES_FILE)["1000006"] == {"code": "0900006", "name": "النماذج القديمة"}
        moved = rs.parse_slots("[ 08:00_09:30 ] خ (و)")
        page.rows = [rs.Registered("0900006", "النماذج القديمة", 3.0, "1", "نظري", True, moved, "another room")] + rows[1:]
        snap = autoregister.gather(page, wants)             # the list's section 1 is at another time: it is not this one
        assert [(p.code, p.also, p.sections[0].slots) for p in snap.locked] == [("0900006", "1000006", moved)], \
            "still that course, kept at the times the portal shows you"
        assert all(p.code != "1000006" for s in snap.plan.schedules for p in s.picks if p.kind != "locked"), "never beside itself"
        page.offers["1000006"] = offer("1000006", "بحوث العمليات", sec("1", "[ 08:00_09:30 ] خ (و)"))     # the section moved
        assert "1000006" in {p.code for p in autoregister.gather(page, wants).held}, "tied by the face it was learned under"
        page.rows = [rs.Registered("0900006", "النماذج القديمة", 3.0, "7", "نظري", True, moved, "x")] + rows[1:]
        snap = autoregister.gather(page, wants)
        assert [p.also for p in snap.locked] == ["1000006"]
        assert all(p.code != "1000006" for s in snap.plan.schedules for p in s.picks if p.kind != "locked"), "never beside itself"
        assert page.log == []
        # only a tie that one section alone can make is kept: twins at the same times, or no room, teach nothing
        twin = offers[0].activities["نظري"][0]                         # 1000001 S1 and 1000003 S1 meet at the same times
        aliases: dict = {}
        autoregister._learn_ties([rs.Registered("0900003", "قديمة", 3.0, "1", "نظري", True, twin.slots, "room")], offers, aliases)
        autoregister._learn_ties([rs.Registered("0900005", "قديمة", 3.0, "1", "نظري", True,
                                                offers[4].activities["نظري"][0].slots, "")], offers, aliases)
        assert aliases == {}, "a doubtful tie is never kept"
        aliases = {"1000006": {"code": "0800006", "name": "the face the helper saw when it added it"}}
        autoregister._learn_ties(rows[:1], offers, aliases)
        assert aliases["1000006"]["code"] == "0800006", "a face already known is never replaced"
    finally:
        restore(keep)


def test_an_option_can_be_registered_when_you_hold_nothing_yet():
    """At the start of registration you hold nothing: the goal an option runs with still asks for its own hours (a
    least of 0 hours is not a goal), so saying yes works instead of 'That does not work'."""
    from uninotifier.web import register
    keep = sandbox()
    try:
        option = {"hours": 6.0, "stats": {"now": {"hours": 0.0}}, "changes": []}
        made = register._run_goal({"catalog": []}, option, {"1000001": ["نظري|1"], "1000002": ["نظري|2"]})
        assert made["hours"] == [6.0, 6.0] and rp.goal_from_dict(made).hours_min == 6.0
        held = register._run_goal({"catalog": []}, {**option, "stats": {"now": {"hours": 9.0}}}, {"1000001": ["نظري|1"]})
        assert held["hours"] == [6.0, 9.0], "holding a week: between it and the new one, as before"
    finally:
        restore(keep)


def test_the_page_names_a_renamed_course_twice_and_counts_in_arabic_as_it_is_said():
    """regName puts the schedule's other name in brackets (not when the caller shows it apart); hours, sections and
    courses are counted the Arabic way (ساعتين، 3 ساعات، 18 ساعة; شعبة; مادتين)."""
    import json
    import re
    import shutil
    import subprocess
    from support import app_js
    script = app_js()
    parts = [re.search(r"function t\(key, vars\) \{.*?\n\}\n", script, re.S).group(0),
             re.search(r"function countOf\(n, unit\) \{.*?\n\}\n", script, re.S).group(0),
             re.search(r"function hours\(n\) \{.*?\n\}\n", script, re.S).group(0),
             re.search(r"let regNames = .*?\nfunction regName\(code, name, bare\) \{.*?\n\}\n", script, re.S).group(0)]
    node = shutil.which("node")
    assert node
    program = (support_static("js/10-strings.js") + "\nlet voice = '';\nconst prefs = { lang: 'ar' };\n" + "\n".join(parts)
               + "\nregAlso = { '1000006': 'النماذج القديمة' };\nconsole.log(JSON.stringify([regName('1000006', 'بحوث العمليات'),"
               " regName('1000006', 'بحوث العمليات', true), regName('1000003', 'الخوارزميات'), hours(18), hours(2), hours(3),"
               " countOf(1, 'section'), countOf(2, 'course'), t('pickN', { n: countOf(2, 'course') })]));")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == ["بحوث العمليات (النماذج القديمة)", "بحوث العمليات", "الخوارزميات", "18 ساعة", "ساعتين",
                                       "3 ساعات", "شعبة", "مادتين", "اختار مادتين"]
