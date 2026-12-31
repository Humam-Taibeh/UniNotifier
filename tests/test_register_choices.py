"""Register for me, your choices against the term: the hours a term allows (and words for one more), the weeks a look
offers (as different from one another as the sections allow), and what the page says when even the best week is short
of the hours you asked for or you hold more than you chose. No browser, no portal: a made-up registration page stands
in for the real one. Names, codes and times are invented."""

import json
import re
import shutil
import subprocess
import threading
import time

from uninotifier import autoregister, regdriver, regsim
from uninotifier import regplanner as rp
from uninotifier import regsections as rs
from test_registrar import FakePage, chosen, goal, offer, restore, sandbox, sec, support_static, term_offers


def _plan(kind="regular", graduating=False, available=True):
    return {"available": available, "kind": kind, "graduating": graduating, "entries": [], "term": "First semester", "left": 30}


def test_the_hours_follow_the_terms_rule_and_one_more_is_refused_in_words():
    """12 to 18 in a regular term, 21 in the graduation term; up to 9 in a summer, 12 in the last one: the rule the page
    says (`most`, past it a warning). The term is the study plan's guess and the rules cannot see a CGPA, so saving is
    refused only past `hard`: the portal's own most from a recent look (an old look's is not this term's), else 21.
    A student guessed in a summer who registers for the First semester can still save 12 to 18."""
    from uninotifier.web import data, register
    keep = sandbox()
    kept = (register.LOOK_FILE, register.candidates, data.registration_plan)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    register.candidates = lambda: [{"code": "1000001", "name": "Data Structures", "name_ar": "x", "hours": 3, "kind": "compulsory"}]

    def save(most):
        return register.act({"action": "save", "goal": {"wants": [{"code": "1000001"}], "hours": [min(12, most), most]}})
    try:
        cases = [(_plan(), None, 18, 12, 21, "A term takes up to 21 hours"),
                 (_plan(graduating=True), None, 21, 3, 21, "A term takes up to 21 hours"),
                 (_plan("summer"), None, 9, 3, 21, "A term takes up to 21 hours"),
                 (_plan("summer", graduating=True), None, 12, 3, 21, "A term takes up to 21 hours"),
                 (_plan(), [12, 21], 21, 12, 21, "The portal allows you up to 21 hours"),     # an excellent CGPA
                 (_plan(graduating=True), [12, 15], 15, 12, 15, "The portal allows you up to 15 hours"),
                 (_plan(available=False), None, 21, 12, 21, "A term takes up to 21 hours")]
        for plan, limits, most, least, hard, words in cases:
            data.registration_plan = lambda plan=plan: plan
            register.LOOK_FILE.unlink(missing_ok=True)
            if limits:
                register.fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time(), "state": "same", "limits": limits})
            rule = register.screen()["hours_rule"]
            assert (rule["most"], rule["least"], rule["hard"]) == (most, least, hard), (plan, limits, rule)
            assert rule["term"] == ("First semester" if plan["available"] else ""), rule
            for allowed in (most, hard):                # past the rule's most: a warning on the page, never a refusal
                answer, problem = save(allowed)
                assert not problem and answer["goal"]["hours"][1] == allowed, (plan, problem)
            answer, problem = save(hard + 1)
            assert answer is None and words in problem, (plan, problem)
        data.registration_plan = _plan
        register.fileio.write_json_atomic(register.LOOK_FILE, {"at": time.time() - 30 * 86400, "state": "same", "limits": [12, 15]})
        rule = register.screen()["hours_rule"]
        assert (rule["most"], rule["hard"]) == (18, 21), "a look of another term (weeks old) is not this term's word"
        data.registration_plan = lambda: (_ for _ in ()).throw(OSError("no plan"))
        assert register.hours_rule(None)["hard"] == 21, "a plan that cannot be read holds back nothing a term may take"
        assert register._clean_goal({"wants": [{"code": "1000001"}], "hours": [12, 24]}, hours_checked=False)[1] == "", \
            "the live count and a rehearsal are not refused for the hours"
    finally:
        register.LOOK_FILE, register.candidates, data.registration_plan = kept
        restore(keep)


def _five():
    """Five courses, a morning section of three of them (ending by 12:30) and afternoon ones."""
    return [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 14:00_15:30 ] ح (و) ث (و)")),
            offer("1000002", "Course B", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 14:00_15:30 ] ن (و) ر (و)")),
            offer("1000003", "Course C", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)"), sec("2", "[ 15:30_17:00 ] ح (و) ث (و)")),
            offer("1000004", "Course D", sec("1", "[ 15:30_17:00 ] ن (و) ر (و)")),
            offer("1000005", "Course E", sec("1", "[ 12:30_14:00 ] ن (و) ر (و)"))]


def _look(goal_dict, page):
    """One look on a made-up registration page, as the Register page runs it: the look's file."""
    from uninotifier.web import register

    class Session:
        def __init__(self, armed=False):
            assert armed is False, "a look never opens the page armed"

        def __enter__(self):
            return page

        def __exit__(self, *exc):
            return None
    regdriver.Session = Session
    lock = threading.Lock()
    lock.acquire()
    register._state["looking"] = True
    register._look_thread(rp.goal_from_dict(goal_dict), lock)
    return autoregister._read(register.LOOK_FILE)


def test_a_course_no_list_shows_is_offered_to_drop_with_a_warning_and_only_all_or_nothing():
    """A course you hold that the portal's list does not show was never in any week that drops it, so the week that
    fits best could not be picked. It is offered now, marked as dropped for good; a yes must say so, and the run drops
    it only when everything it adds instead can be had."""
    from uninotifier.web import data, register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    offers = [offer("1000001", "Course A", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
              offer("1000002", "Course New", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"))]
    held = [rs.Registered("1000001", "Course A", 3.0, "1", "نظري", True, offers[0].activities["نظري"][0].slots, "room"),
            rs.Registered("0900011", "Old Course", 3.0, "1", "نظري", True, rs.parse_slots("[ 14:00_15:30 ] ح (و) ث (و)"), "r")]
    armed: list = []
    register._switch_on = lambda goal: (armed.append(goal) or {}, "")
    try:
        page = regsim.SimPortal(offers, hours=(3, 6))
        page.rows = page.hold = list(held)
        look = _look({"wants": [{"code": "1000001"}, {"code": "1000002"}], "hours": [6, 6]}, page)
        number, option = next((i, o) for i, o in enumerate(look["options"]) if o.get("release"))
        assert option["release"] == ["0900011"] and option["gone"] == ["Old Course"], option
        assert option["drops"] == ["Old Course"] and option["hours"] == 6 and not option["same"], option
        assert {(c["kind"], c["code"]) for c in option["changes"]} == {("add", "1000002"), ("drop", "0900011")}

        ask = {"action": "use", "option": number, "key": option["key"]}
        assert "for good" in register.act(ask)[1] and not armed, "a yes that does not say so is refused"
        assert not register.act({**ask, "gone": True})[1]
        goal = rp.goal_from_dict(armed[0])
        assert goal.release == ("0900011",)

        def run_sees(seats):
            page = regsim.SimPortal(seats, hours=(3, 6))
            page.rows = page.hold = list(held)
            return autoregister._changes(autoregister.gather(page, goal))
        drops, adds = run_sees(offers)
        assert [p.code for p in drops] == ["0900011"] and [p.code for p in adds] == ["1000002"], (drops, adds)
        counted = regsim.SimPortal(offers, hours=(3, 6))
        counted.rows = counted.hold = list(held)
        counted.total = lambda: 6.0                 # the page's own count, the dropped course still in it
        notes = autoregister.gather(counted, goal).notes
        assert not any("portal counts" in n for n in notes), ("the course being dropped is still one you hold", notes)

        # once the run registered, the weeks read before it are not yours any more: none is shown or can be picked
        autoregister.remember("registered", "6 hours")
        shown = register.screen()
        assert shown["look"] is None
        assert shown["hours_rule"]["hard"] == 6, "the portal's own limit stays"
        assert data._registered_next() == {}, "the Degree plan does not show the week you no longer hold"
        assert "changed since" in register.act({**ask, "gone": True})[1]
        for _ in range(autoregister.HISTORY_KEEP + 5):        # a long watch: the line that says so is never pushed out
            autoregister.remember("same")
        assert register.screen()["look"] is None
        assert len(json.loads(autoregister.HISTORY_FILE.read_text(encoding="utf-8"))) == autoregister.HISTORY_KEEP
        autoregister.HISTORY_FILE.unlink()
        assert register.screen()["look"]["options"] and data._registered_next()

        full = [offers[0], offer("1000002", "Course New", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)", seats=0, status="مغلقة"))]
        assert run_sees(full) == ([], []), "the new section is gone: nothing is dropped"
        by_hand = rs.Registered("1000002", "Course New", 3.0, "1", "نظري", True, offers[1].activities["نظري"][0].slots, "room")
        page = regsim.SimPortal(offers, hours=(3, 9))
        page.rows = page.hold = [*held, by_hand]
        seen = autoregister.gather(page, goal)
        assert not seen.released and "0900011" not in [p.code for p in autoregister._changes(seen)[0]], \
            "you added it yourself: the old course is not dropped"

        page = regsim.SimPortal(full, hours=(3, 6))
        page.rows = page.hold = list(held)
        start = int(time.mktime((2000, 1, 1, 6, 0, 0, 0, 0, -1)))       # six hours before the yes runs out
        clock = iter(range(start, start + 10 ** 6, 100))
        why = autoregister.run(page, goal, {"until": "2000-01-01T12:00:00"}, "pw", lambda text: None,
                               sleep=lambda s: None, now=lambda: next(clock))
        assert why == "deadline reached", ("a yes whose new seat is not there yet keeps waiting", why)

        # the course that needs the drop has no seat, another one you asked for has: it is added, and the yes stays on
        more = [offers[0], offer("1000003", "Course Late", sec("1", "[ 14:00_15:30 ] ح (و) ث (و)")),
                offer("1000004", "Course Beside", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"))]
        page = regsim.SimPortal(more, hours=(3, 9))
        page.rows = page.hold = list(held)
        look = _look({"wants": [{"code": c} for c in ("1000001", "1000003", "1000004")], "hours": [6, 9]}, page)
        number, option = next((i, o) for i, o in enumerate(look["options"]) if o.get("release") and len(o["changes"]) == 3)
        armed.clear()
        assert not register.act({"action": "use", "option": number, "key": option["key"], "gone": True})[1]
        more[1] = offer("1000003", "Course Late", sec("1", "[ 14:00_15:30 ] ح (و) ث (و)", seats=0, status="مغلقة"))
        page = regsim.SimPortal(more, hours=(3, 9))
        page.rows = page.hold = list(held)
        clock = iter(range(start, start + 10 ** 6, 100))
        why = autoregister.run(page, rp.goal_from_dict(armed[0]), {"until": "2000-01-01T12:00:00"}, "pw", lambda text: None,
                               sleep=lambda s: None, now=lambda: next(clock))
        assert {r.code for r in page.rows} == {"1000001", "0900011", "1000004"}, page.rows
        assert why == "deadline reached", ("still holding the course to drop: not done", why)

        assert "fresh.find(([o]) => !o.gone)" in support_static("js/94-register-schedule.js"), "a drop is never preselected"
        assert support_static("js/10-strings.js").count("regOnNoLook:") == 2
        assert "!look && d.armed" in support_static("js/90-register.js"), "no endless Reading while the helper is on"

        # two courses no list shows: each week says which it drops, and a yes to one is never a yes to the other
        other = rs.Registered("0900012", "Other Old", 3.0, "1", "نظري", True, rs.parse_slots("[ 12:30_14:00 ] ن (و) ر (و)"), "r")
        page = regsim.SimPortal(offers, hours=(3, 9))
        page.rows = page.hold = [*held, other]
        both = _look({"wants": [{"code": "1000001"}, {"code": "1000002"}], "hours": [9, 9]}, page)
        drops = [o for o in both["options"] if o.get("release")]
        assert len(drops) == 2 and drops[0]["key"] != drops[1]["key"], drops
        first = both["options"].index(drops[0])
        assert "changed" in register.act({"action": "use", "option": first, "key": drops[1]["key"], "gone": True})[1]

        # with room for both, the new course needs nothing dropped, so nothing is offered to drop
        page = regsim.SimPortal(offers, hours=(3, 12))
        page.rows = page.hold = list(held)
        roomy = _look({"wants": [{"code": "1000001"}, {"code": "1000002"}], "hours": [6, 12]}, page)
        assert not [o for o in roomy["options"] if o.get("release")], roomy["options"]
        autoregister.fileio.write_json_atomic(autoregister.GOAL_FILE, armed[0])
        assert register._wishes().release == (), "an ended run's yes never narrows a later look"
    finally:
        register.LOOK_FILE, regdriver.Session, register._switch_on = kept
        register._state["looking"] = False
        restore(keep)


def test_a_look_offers_weeks_that_differ_and_says_when_none_reaches_your_hours():
    """Up to five options, the best first, each with other courses (or other days) than the ones before; none short of
    your hours while one reaches them. When even the best is short (a must you set leaves too little), the options say
    so, and the one rule to let go of for a week that reaches your hours is offered (never "take fewer hours"). Choices
    that change nothing you hold are counted as such."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    wants = [{"code": o.code, "name": o.name} for o in _five()]
    try:
        look = _look({"wants": wants, "hours": [12, 12]}, regsim.SimPortal(_five(), hours=(12, 18)))
        sets = [frozenset(o["courses"]) for o in look["options"] if not o.get("more")]
        assert len(sets) == register.OPTIONS and len(set(sets)) == 3, "five weeks; three sets of courses fit 12 hours"
        assert len(set(sets[:3])) == 3, "the first options have other courses; other sections of the same come after"
        assert all(o["hours"] >= 12 and "asked" not in o for o in look["options"]) and look["help"] == [] and look["over"] is None
        assert look["asked"] == [12, 12]
        counted, problem = register._count({"goal": {"wants": wants, "hours": [12, 12]}})
        assert not problem and counted["fits"] >= 3 and counted["kept"] is False, counted

        look = _look({"wants": wants, "hours": [12, 12], "prefs": {"latest": "12:30", "firm": ["latest"]}},
                     regsim.SimPortal(_five(), hours=(12, 18)))
        best = look["options"][0]
        assert best["hours"] == 9 and best["asked"] == 12, "the most that ends by 12:30 is three courses, and it says so"
        assert all(o["hours"] == 9 for o in look["options"]), "never a smaller copy of the best (two of its courses)"
        assert [h["key"] for h in look["help"]] == ["latest"] and look["help"][0]["x"] == "12:30" and look["help"][0]["hours"] >= 12
        assert look["help"][0]["grid"] and "fewer" not in json.dumps(look["help"])

        # a must course whose only section takes the time of two others: the planner's best keeps it (9 hours), and
        # no week without it is offered, however many hours that one reaches
        must = [offer("1000001", "Course A", sec("1", "[ 08:00_11:00 ] ح (و) ث (و)")),
                offer("1000002", "Course B", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)")),
                offer("1000003", "Course C", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
                offer("1000004", "Course D", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)")),
                offer("1000005", "Course E", sec("1", "[ 12:30_14:00 ] ن (و) ر (و)"))]
        look = _look({"wants": [{"code": o.code, "name": o.name, "must": o.code == "1000001"} for o in must], "hours": [12, 12]},
                     regsim.SimPortal(must, hours=(12, 18)))
        assert look["options"] and all("Course A" in o["courses"] for o in look["options"]), "the must is in every option"
        assert look["options"][0]["hours"] == 9 and look["options"][0]["asked"] == 12, "and it says the week is short"

        held = [rs.Registered(o.code, o.name, 3.0, s.number, s.activity, True, s.slots, "room")
                for o in _five() for s in o.activities["نظري"][:1]]
        page = regsim.SimPortal(_five(), hours=(12, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [15, 18]}, page)
        assert look["over"] is None and look["asked"] == [15, 18]
        counted, problem = register._count({"goal": {"wants": wants, "hours": [15, 18]}})
        moved = sum(1 for o in look["options"] if not o["same"] and not o.get("waits"))
        assert not problem and counted["kept"] is False and counted["fits"] >= moved > 0, (counted, moved)
        # "nothing changes" used to show whenever nothing could be added, while Schedule offered your courses in
        # other sections: the count finds the weeks the look offers

        one = [offer(o.code, o.name, o.activities["نظري"][0]) for o in _five()]      # no other section anywhere
        page = regsim.SimPortal(one, hours=(12, 18))
        page.rows = page.hold = list(held)
        _look({"wants": wants, "hours": [15, 18]}, page)
        counted, problem = register._count({"goal": {"wants": wants, "hours": [15, 18]}})
        assert not problem and counted["kept"] is True and counted["fits"] == 0 and counted["best"] == "", \
            "the week you hold, unchanged, is not counted as a week these choices found: the count says it stays"
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_a_range_below_what_you_hold_drops_a_course_only_when_that_is_the_way_to_your_wishes():
    """You hold 12 hours on four days and choose 6 to 12 hours: fewer hours are fine with you. With "two days at most",
    no week of 12 hours keeps it (C meets on Sunday and Tuesday, B and D on Monday and Wednesday), so the weeks that
    drop a course for it fit your choices and are offered first, and counted; never a week that drops more than that
    needs, nor a must you hold. When only two courses fit two days, each level of hours is searched, however many weeks
    the level above has. With no wish broken at your hours, no week offers to drop a course you hold for nothing, in
    either mode."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    offers = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)")),
              offer("1000002", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)")),
              offer("1000003", "Course C", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
              offer("1000004", "Course D", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"))]
    wants = [{"code": o.code, "name": o.name} for o in offers]

    def holding(offers):
        return [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers]

    def fitting(look):
        return [o for o in look["options"] if not o.get("waits") and o["stats"]["new"]["days"] <= 2]
    try:
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = holding(offers)
        choices = {"wants": wants, "hours": [6, 12], "mode": "fill", "prefs": {"max_days": 2}}
        look = _look(choices, page)
        assert look["over"] is None and look["asked"] == [6, 12]
        fits = fitting(look)
        assert fits and all(o["hours"] == 9 for o in fits), [(o["hours"], o["courses"]) for o in look["options"]]
        assert not fits[0].get("more") and look["options"].index(fits[0]) < register.OPTIONS, \
            "the week that keeps your wish is among the first options, not behind Show more"
        nine = fits[0]
        assert [c["kind"] for c in nine["changes"] if c["kind"] == "drop"] == ["drop"] and nine["drops_now"] == ["1000003"], \
            "the week says what it drops, and the drop is made as you say yes"
        counted, problem = register._count({"goal": choices})
        assert not problem and counted["fits"] == len(fits), (counted, len(fits))

        must_b = {**choices, "wants": [{**w, "must": w["code"] == "1000002"} for w in wants]}
        look = _look(must_b, page)
        assert all("Course B" in o["courses"] for o in look["options"]), "a must you hold is never dropped"

        for mode in ("fill", "improve"):
            look = _look({**choices, "mode": mode, "prefs": {}}, page)
            assert all(o["hours"] >= 12 for o in look["options"]), (mode, "nothing to gain: no course you hold is dropped")
            assert not any(c["kind"] == "drop" for o in look["options"] for c in o["changes"]), mode

        # two sections of each, A and C on Sunday and Tuesday only, B and D on Monday and Wednesday only: no week of 9
        # hours is on two days (and there are more of them than a search keeps), the weeks of 6 hours are
        two = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 12:30_14:00 ] ح (و) ث (و)")),
               offer("1000002", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)"), sec("2", "[ 12:30_14:00 ] ن (و) ر (و)")),
               offer("1000003", "Course C", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 14:00_15:30 ] ح (و) ث (و)")),
               offer("1000004", "Course D", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"), sec("2", "[ 14:00_15:30 ] ن (و) ر (و)"))]
        page = regsim.SimPortal(two, hours=(3, 18))
        page.rows = page.hold = holding(two)
        look = _look(choices, page)
        fits = fitting(look)
        assert fits and all(o["hours"] == 6 for o in fits), [(o["hours"], o["stats"]["new"]["days"]) for o in look["options"]]
        assert not fits[0].get("more")
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_fewer_hours_keep_a_trade_for_a_course_you_want_and_a_week_without_your_must_never_ends_the_search():
    """Only a week that just drops what you hold needs a wish to show for it: in improve mode, a swap of D for E, a
    lighter course of your list, stays an option. And a week that keeps your wishes by dropping your must is no reason
    to stop looking: the week of 6 hours that keeps the must and your two days is still found."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, register.candidates)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    # the courses your plan lets you take, beside the ones you hold (the count accepts only these)
    register.candidates = lambda: [{"code": "1000006", "name": "Course F", "name_ar": "Course F", "hours": 3, "kind": "compulsory"}]

    def holding(offers):
        return [rs.Registered(o.code, o.name, o.hours, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers]
    try:
        four = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)")),
                offer("1000002", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)")),
                offer("1000003", "Course C", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
                offer("1000004", "Course D", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"))]
        lighter = offer("1000005", "Course E", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"), hours=2.0)
        page = regsim.SimPortal(four + [lighter], hours=(3, 18))
        page.rows = page.hold = holding(four)
        wants = [{"code": o.code, "name": o.name} for o in [lighter] + four]
        look = _look({"wants": wants, "hours": [6, 12], "mode": "improve"}, page)
        assert any("Course E" in o["courses"] and o["hours"] == 11 for o in look["options"]), \
            [(o["hours"], o["courses"]) for o in look["options"]]

        days = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)")),
                offer("1000002", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)")),
                offer("1000003", "Course C", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
                offer("1000004", "Course E", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)")),
                offer("1000006", "Course F", sec("1", "[ 09:30_11:00 ] ن (و) ر (و)"))]
        page = regsim.SimPortal(days, hours=(3, 18))
        page.rows = page.hold = holding(days[:4])
        choices = {"wants": [{"code": o.code, "name": o.name, "must": o.name == "Course B"} for o in days],
                   "hours": [6, 12], "mode": "fill", "prefs": {"max_days": 2}}
        look = _look(choices, page)
        fits = [o for o in look["options"] if not o.get("waits") and o["stats"]["new"]["days"] <= 2]
        assert [sorted(o["courses"]) for o in fits] == [["Course B", "Course F"]], \
            [(o["hours"], o["courses"]) for o in look["options"]]
        assert all("Course B" in o["courses"] for o in look["options"])
        counted, problem = register._count({"goal": choices})
        assert not problem and counted["fits"] == 1, (counted, problem)
    finally:
        register.LOOK_FILE, regdriver.Session, register.candidates = kept
        restore(keep)


def test_a_course_an_option_drops_is_never_moved_to_another_section_instead():
    """You hold A and D (both sections full) and choose 3 hours: one option keeps D, moved to its open section at A's
    time, and drops A. Said yes to, the run kept A by moving it to its other open section: 6 hours, not the option's 3.
    A course you hold that the option leaves out now stays only as it is, until it leaves (the run pins it)."""
    from uninotifier.web import register
    from test_registrar import FakePage
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    offers = [offer("1000001", "Course A", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)", seats=0), sec("2", "[ 14:00_15:30 ] ح (و) ث (و)")),
              offer("1000004", "Course D", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0), sec("2", "[ 14:00_15:30 ] ن (و) ر (و)"))]
    held = [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers]
    try:
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": [{"code": o.code, "name": o.name} for o in offers], "hours": [3, 3], "mode": "fill"}, page)
        index = look["pins"].index({"1000004": ["نظري|2"]})
        assert any(c["kind"] == "drop" for c in look["options"][index]["changes"])
        started = []
        register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))
        _, problem = register.act({"action": "use", "option": index, "hours": 8})
        assert not problem, problem
        assert started[-1]["stay"] == ["1000001"] and "1000001" not in started[-1]["pins"], \
            "the course the option drops may only stay as it is, and is no choice of yours"
        portal = FakePage(offers, before=tuple(held), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(started[-1]), "pw")
        assert {(r.code, r.section) for r in portal.rows} == {("1000004", "2")}, portal.log
    finally:
        register.LOOK_FILE, regdriver.Session, register._switch_on = kept
        restore(keep)


def test_an_option_that_waits_never_loses_a_course_it_keeps_and_a_held_lab_is_yours():
    """You hold A and C and want two days at most: the week of A in S1 and C in S1 waits for C's full S1. A's S1 is open,
    but it meets at the time of the C you hold: nothing changes until C's seat opens (taking A's at once would drop C
    before its new seat is there), then both move. A new course whose lab meets with the lab you hold, while yours
    waits for a seat in the other lab, waits with it: taken at once, it dropped the course you hold. And a course
    whose lab you hold (full) moves its lecture as the option shows: the lab you hold counts as yours, so the run never
    keeps the old week instead."""
    from dataclasses import replace
    from uninotifier.web import register
    from test_registrar import FakePage
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    started = []
    register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))

    def yes(offers, held, choices, pins):
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look(choices, page)
        index = next(i for i, p in enumerate(look["pins"]) if {k: sorted(v) for k, v in p.items()} == pins)
        _, problem = register.act({"action": "use", "option": index, "hours": 8})
        assert not problem, problem
        return look["options"][index], started[-1]

    def cells(rows):
        return {(r.code, f"{r.activity}|{r.section}") for r in rows}
    try:
        offers = [offer("1000001", "Course A", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)")),
                  offer("1000003", "Course C", sec("1", "[ 14:00_15:30 ] ح (و) ث (و)", seats=0), sec("2", "[ 12:30_14:00 ] ح (و) ث (و)"))]
        held = [rs.Registered(o.code, o.name, 3.0, "2", "نظري", True, o.activities["نظري"][1].slots, "room") for o in offers]
        option, goal = yes(offers, held, {"wants": [{"code": o.code, "name": o.name} for o in offers], "hours": [6, 6],
                                          "mode": "fill", "prefs": {"max_days": 2}},
                           {"1000001": ["نظري|1"], "1000003": ["نظري|1"]})
        assert option["waits"] and goal["follow"] is True and all(w["must"] for w in goal["wants"])
        portal = FakePage(offers, before=tuple(held), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == cells(held), ("nothing moves while C's seat is shut", portal.log)
        opened = [offers[0], replace(offers[1], activities={"نظري": (sec("1", "[ 14:00_15:30 ] ح (و) ث (و)"),
                                                                     offers[1].activities["نظري"][1])})]
        portal = FakePage(opened, before=tuple(portal.rows), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == {("1000001", "نظري|1"), ("1000003", "نظري|1")}, portal.log

        # a new course whose lab meets with the lab you hold, while yours waits for a seat in the other lab: the course
        # you hold comes first, the new one waits with it (it is no must of the run until then)
        new = rp.Offer("1000005", "Course E", 3.0, True, "", {
            "نظري": (sec("1", "[ 14:00_15:30 ] ح (و) ث (و)"),), "عملي": (sec("1", "[ 10:00_12:00 ] خ (و)", activity="عملي"),)})
        mine = rp.Offer("1000006", "Course F", 3.0, True, "", {
            "نظري": (sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"),),
            "عملي": (sec("1", "[ 10:00_12:00 ] خ (و)", activity="عملي", seats=0), sec("2", "[ 08:00_10:00 ] خ (و)", activity="عملي", seats=0))})
        held = [rs.Registered("1000006", "Course F", 3.0, "1", s.activity, True, s.slots, "room")
                for s in (mine.activities["نظري"][0], mine.activities["عملي"][0])]
        option, goal = yes([new, mine], held, {"wants": [{"code": "1000005", "name": "Course E"},
                                                          {"code": "1000006", "name": "Course F"}], "hours": [6, 6], "mode": "improve"},
                           {"1000005": ["عملي|1", "نظري|1"], "1000006": ["عملي|2", "نظري|1"]})
        assert option["waits"] and goal["follow"] is True and all(w["must"] for w in goal["wants"])
        portal = FakePage([new, mine], before=tuple(held), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == cells(held), ("the course you hold is never dropped for the new one", portal.log)
        opened = [new, replace(mine, activities={**mine.activities, "عملي": (mine.activities["عملي"][0],
                                                                            sec("2", "[ 08:00_10:00 ] خ (و)", activity="عملي"))})]
        portal = FakePage(opened, before=tuple(portal.rows), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == {("1000005", "عملي|1"), ("1000005", "نظري|1"), ("1000006", "عملي|2"),
                                      ("1000006", "نظري|1")}, portal.log

        lab = rp.Offer("1000004", "Course D", 3.0, True, "", {
            "نظري": (sec("1", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0), sec("2", "[ 14:00_15:30 ] ن (و) ر (و)")),
            "عملي": (sec("1", "[ 08:00_10:00 ] خ (و)", activity="عملي", seats=0),)})
        other = offer("1000002", "Course B", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"))
        held = [rs.Registered("1000002", "Course B", 3.0, "1", "نظري", True, other.activities["نظري"][0].slots, "room")] + \
               [rs.Registered("1000004", "Course D", 3.0, "1", s.activity, True, s.slots, "room")
                for s in (lab.activities["نظري"][0], lab.activities["عملي"][0])]
        option, goal = yes([other, lab], held, {"wants": [{"code": "1000004", "name": "Course D"},
                                                          {"code": "1000002", "name": "Course B"}], "hours": [3, 3], "mode": "fill"},
                           {"1000004": ["عملي|1", "نظري|2"]})
        assert not option.get("waits") and goal["follow"] is True and goal["stay"] == ["1000002"]
        portal = FakePage([other, lab], before=tuple(held), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == {("1000004", "عملي|1"), ("1000004", "نظري|2")}, portal.log
    finally:
        register.LOOK_FILE, regdriver.Session, register._switch_on = kept
        restore(keep)


def test_a_yes_keeps_what_you_hold_while_a_seat_of_the_option_is_not_there():
    """You hold K, L and X. An option moves K to its open S2, at the time of the L you hold, and L to its S2. When L's S2
    is full (an option that waits, even one that comes down by dropping X), or fills between the look and the run (an
    option open at the look), K never moves alone: that dropped the L you hold before its new seat was there. Nothing
    of K and L changes until L's S2 opens, then both move. The same for a new course: you hold B in S2, and an option
    adds A at that time and moves B to its S1. If B's S1 fills before the run, A (no course of yours yet) waits with B
    instead of taking B's time."""
    from dataclasses import replace
    from uninotifier.web import register
    from test_registrar import FakePage
    keep = sandbox()
    k = offer("1000011", "Course K", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 11:00_12:30 ] ح (و) ث (و)"))
    full = offer("1000012", "Course L", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)", seats=0),
                 sec("2", "[ 14:00_15:30 ] ح (و) ث (و)", seats=0))
    x = offer("1000013", "Course X", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)"))
    opened = replace(full, activities={"نظري": (full.activities["نظري"][0], sec("2", "[ 14:00_15:30 ] ح (و) ث (و)"))})

    def held_in(offers, numbers):
        return [rs.Registered(o.code, o.name, 3.0, n, "نظري", True,
                              next(s for s in o.activities["نظري"] if s.number == n).slots, "room") for o, n in zip(offers, numbers)]

    def look_of(offers, held):
        catalog = regsim.catalog_to_dict(offers)
        return {"catalog": catalog, "rows": [{"code": r.code, "name": r.name, "hours": r.hours, "section": r.section,
                                              "activity": r.activity, "time": next(s["time"] for c in catalog if c["code"] == r.code
                                                                                   for s in c["sections"] if s["number"] == r.section)}
                                             for r in held]}

    def cells(rows):
        return {(r.code, r.section) for r in rows}
    held = held_in((k, full, x), ("1", "1", "1"))
    look = look_of([k, opened, x], held)
    pins = {k.code: ["نظري|2"], full.code: ["نظري|2"]}
    try:
        for option in ({"waits": True, "hours": 6.0, "stats": {"now": {"hours": 9.0}}, "drops_now": [x.code]},
                       {"hours": 6.0, "stats": {"now": {"hours": 9.0}}, "drops_now": [x.code]}):
            goal = register._run_goal(look, option, pins)
            assert goal["follow"] is True and goal["stay"] == [x.code], goal
            portal = FakePage([k, full, x], before=tuple(held), hours=(3, 18))
            autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
            assert cells(portal.rows) == {(k.code, "1"), (full.code, "1")}, ("X leaves, K and L stay as they are", option,
                                                                              portal.log)
            portal = FakePage([k, opened, x], before=tuple(portal.rows), hours=(3, 18))
            autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
            assert cells(portal.rows) == {(k.code, "2"), (full.code, "2")}, (option, portal.log)

        a = offer("1000014", "Course A", sec("1", "[ 11:00_12:30 ] ن (و) ر (و)"))
        b = offer("1000015", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)"), sec("2", "[ 11:00_12:30 ] ن (و) ر (و)"))
        filled = replace(b, activities={"نظري": (sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=0), b.activities["نظري"][1])})
        held = held_in((b,), ("2",))
        goal = register._run_goal(look_of([a, b], held), {"hours": 6.0, "stats": {"now": {"hours": 3.0}}, "drops_now": []},
                                  {a.code: ["نظري|1"], b.code: ["نظري|1"]})
        portal = FakePage([a, filled], before=tuple(held), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == {(b.code, "2")}, ("B stays, A waits with it", portal.log)
        portal = FakePage([a, b], before=tuple(portal.rows), hours=(3, 18))
        autoregister.cycle(portal, rp.goal_from_dict(goal), "pw")
        assert cells(portal.rows) == {(a.code, "1"), (b.code, "1")}, portal.log
    finally:
        restore(keep)


def test_what_only_the_run_of_a_yes_carries_never_narrows_a_later_look():
    """You hold X and K and say yes to the week that adds A and B (B full: it waits) and drops X; then the run stops.
    The run keeps X only as it is (`stay`), but that is for the run alone: the options worked out again from the look
    still offer the week that moves X to its S2 beside A and K, open now."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, register._switch_on)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    started = []
    register._switch_on = lambda g: (started.append(g) or ({"ok": True}, ""))
    x = offer("1000021", "Course X", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] خ (و)"))
    a = offer("1000022", "Course A", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"))
    b = offer("1000023", "Course B", sec("1", "[ 08:00_09:30 ] ن (و) ر (و)", seats=0))
    k = offer("1000024", "Course K", sec("1", "[ 14:00_15:30 ] ن (و) ر (و)"), sec("2", "[ 12:30_14:00 ] خ (و)"))
    held = [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in (x, k)]
    page = regsim.SimPortal([x, a, b, k], hours=(3, 18))
    page.rows = page.hold = list(held)
    moved = {x.code: ["نظري|2"], a.code: ["نظري|1"], k.code: ["نظري|1"]}
    try:
        look = _look({"wants": [{"code": o.code, "name": o.name} for o in (a, b, k)], "hours": [9, 9], "mode": "improve"}, page)
        index = next(i for i, o in enumerate(look["options"]) if o.get("waits") and b.code in look["pins"][i]
                     and x.code not in look["pins"][i])
        assert not register.act({"action": "use", "option": index, "hours": 8})[1]
        assert rp.goal_from_dict(started[-1]).stay == (x.code,) and rp.goal_from_dict(started[-1]).follow
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, {**started[-1], "armed": False})     # the run stopped
        assert autoregister.load_goal()[0].stay == (x.code,), "the run itself still reads it"
        register._replan_now()
        again = autoregister._read(register.LOOK_FILE)
        assert any({c: sorted(v) for c, v in p.items()} == moved and not o.get("waits")
                   for o, p in zip(again["options"], again["pins"])), again["pins"]
    finally:
        register.LOOK_FILE, regdriver.Session, register._switch_on = kept
        restore(keep)


def test_a_course_with_no_sections_says_so_after_a_save_too():
    """A course you want that the portal lists with no sections (not given this term) is in no week, and the notes say
    it has no sections yet: after a look, and the same once the options are worked out again from that look."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    offers = _five()[:4] + [offer("1000009", "Course Z")]
    choices = {"wants": [{"code": o.code, "name": o.name} for o in offers], "hours": [15, 15]}
    try:
        look = _look(choices, regsim.SimPortal(offers, hours=(12, 18)))
        assert look["options"] and all("Course Z" not in o["courses"] and o["hours"] <= 12 for o in look["options"])
        assert {"want": "Course Z", "reason": "it has no sections yet"} in look["missing"], look["missing"]
        again = register._choices(register._from_look(look, rp.goal_from_dict(choices)))
        assert again["missing"] == look["missing"] and len(again["options"]) == len(look["options"])
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_holding_a_week_still_offers_other_real_weeks_and_ones_that_wait_for_a_closed_section():
    """A week you hold, set to "only add what is missing": the look used to offer only "Same as now". Now it also
    offers the other weeks the sections really allow (your courses in other sections, never fewer hours than you hold
    while you chose as many), and a week that needs a full or closed section, marked as waiting: say
    yes and the app keeps checking and changes your week the moment it opens, keeping yours until then. A section that
    is closed and a course you do not hold can be watched the same way, so a course that is only closed can be added."""
    import os
    from uninotifier import portal, setup
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, portal.credentials, setup.write_env, os.environ.get("AUTO_REGISTER"))
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    portal.credentials = lambda: ("user", "secret")
    setup.write_env = lambda values: None
    offers = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)")),
              offer("1000002", "Course B", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 09:30_11:00 ] ن (و) ر (و)")),
              offer("1000003", "Course C", sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"),
                    sec("2", "[ 11:00_12:30 ] ن (و) ر (و)", seats=0)),
              offer("1000004", "Course D", sec("1", "[ 12:30_14:00 ] ح (و) ث (و)", seats=0, status="مغلقة"))]
    wants = [{"code": o.code, "name": o.name} for o in offers]
    held = [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers[:3]]
    try:
        page = regsim.SimPortal(offers, hours=(12, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [9, 9], "mode": "fill"}, page)
        options = look["options"]
        assert options[0]["same"] is True, "first what the goal itself does: nothing to add, the week stays"
        open_weeks = [o for o in options if not o.get("waits")]
        assert len(open_weeks) == 4, "every week the open sections allow (A and B each in two) is offered, not one"
        assert len({json.dumps(o["new"], sort_keys=True) for o in open_weeks}) == 4, "each one another week"
        assert all(o["hours"] >= 9 for o in options), "never fewer hours than you hold while you chose as many"
        assert not any(c["kind"] == "drop" for o in open_weeks for c in o["changes"]), "a course you hold only moves"
        assert all(look["pins"][i].get("1000003") != ["نظري|2"] for i, o in enumerate(options) if not o.get("waits")), \
            "a full section is never in a week offered as one to register now"
        assert all(o["new"] != options[0]["new"] for o in options[1:]), "your week as it is comes once"

        look = _look({"wants": wants, "hours": [9, 12], "mode": "fill"}, page)
        options = look["options"]
        waiting = [o for o in options if o.get("waits")]
        assert waiting and len(waiting) <= register.WAITING, "a week that waits for a closed or full section is offered"
        assert sum(1 for o in options if not o.get("waits")) == 4
        add_d = next(o for o in waiting if "Course D" in o["courses"])
        assert [c["kind"] for c in add_d["changes"]] == ["add"] and add_d["drops_now"] == [] and add_d["hours"] == 12, \
            "a closed course added on its own: nothing you hold leaves for it"
        index = options.index(add_d)
        shown = register.screen()["look"]["options"][index]
        assert shown["at_once"] == [], "nothing of it happens now: it waits for the section to open"
        answer, problem = register.act({"action": "use", "option": index, "hours": 24})
        assert not problem, problem
        goal = autoregister._read(autoregister.GOAL_FILE)
        assert goal["mode"] == "improve" and goal["pins"]["1000004"] == ["نظري|1"] and goal["hours"] == [9.0, 12.0], goal
        assert goal["exclude"] == [] and all(goal["pins"][o.code] == ["نظري|1"] for o in offers[:3]), \
            "the week you hold is kept until the seat is yours"
        register.act({"action": "stop"})
        autoregister.STOP_FILE.unlink(missing_ok=True)

        page = regsim.SimPortal(offers, hours=(3, 18))          # nothing held, and the one course you want is closed
        look = _look({"wants": [wants[3]], "hours": [3, 3]}, page)
        assert [o.get("waits") for o in look["options"]] == [True] and look["options"][0]["courses"] == ["Course D"], \
            "nothing can be taken now: the week that waits for it is still offered"
        assert look["missing"] == [{"want": "Course D", "reason": "every section is closed or full"}]

        # your courses made musts: the other weeks of them are still offered (in fill mode what you hold is fixed,
        # in the other weeks it is chosen again: the musts are counted by course, never by how each goal scored them)
        page = regsim.SimPortal(offers, hours=(12, 18))
        page.rows = page.hold = list(held)
        musts = [{**w, "must": True} for w in wants[:3]]
        look = _look({"wants": musts, "hours": [9, 9], "mode": "fill"}, page)
        assert sum(1 for o in look["options"] if not o.get("waits")) == 4, [o["changes"] for o in look["options"]]

        # a waiting week that swaps a course you hold for a closed one: you keep yours until the closed one opens
        swap_wants = [wants[0], {**wants[3], "must": True}]
        look = _look({"wants": swap_wants, "hours": [9, 9], "mode": "fill"}, page)
        swap = next(o for o in look["options"] if o.get("waits") and "Course D" in o["courses"])
        assert any(c["kind"] == "drop" for c in swap["changes"]) and swap["drops_now"] == [], \
            "nothing you hold leaves before the closed section is yours"
        assert register.screen()["look"]["options"][look["options"].index(swap)]["at_once"] == [], "nothing happens now"

        # the portal is free while the weeks are worked out (the watches wait for it on registration day)
        seen, weeks = [], register._weeks
        register._weeks = lambda snapshot, closed=False: seen.append(lock.locked()) or weeks(snapshot, closed)
        lock = threading.Lock()
        lock.acquire()
        register._state["looking"] = True
        register._look_thread(rp.goal_from_dict({"wants": wants, "hours": [9, 12]}), lock)
        register._weeks = weeks
        assert seen and not any(seen) and not lock.locked() and register._state["looking"] is False, seen
    finally:
        register.LOOK_FILE, regdriver.Session, portal.credentials, setup.write_env, auto = kept
        if auto is None:
            os.environ.pop("AUTO_REGISTER", None)
        else:
            os.environ["AUTO_REGISTER"] = auto
        restore(keep)


def _armable():
    """Patch what saying yes needs (a portal login, the settings file) and return what to put back."""
    import os
    from uninotifier import portal, setup
    kept = (portal.credentials, setup.write_env, os.environ.get("AUTO_REGISTER"))
    portal.credentials = lambda: ("user", "secret")
    setup.write_env = lambda values: None
    return kept


def _unarm(kept):
    import os
    from uninotifier import portal, setup
    portal.credentials, setup.write_env, auto = kept
    if auto is None:
        os.environ.pop("AUTO_REGISTER", None)
    else:
        os.environ["AUTO_REGISTER"] = auto


def test_fewer_hours_than_you_hold_offers_weeks_that_drop_a_course_and_yes_does_exactly_that():
    """You hold 15 hours and choose 12: the look offered only your week as it is ("nothing fits"), and an option that
    dropped a course was registered as no change at all (the run kept the 15 hours, which its hours allowed). Now the
    look offers 12-hour weeks, each saying which course it drops; the live count finds them; and yes to one drops
    exactly that course, as the option showed, nothing more and nothing less."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    armed = _armable()
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    wants = [{"code": o.code, "name": o.name} for o in _five()]
    held = [rs.Registered(o.code, o.name, 3.0, s.number, s.activity, True, s.slots, "room")
            for o in _five() for s in o.activities["نظري"][:1]]
    try:
        page = regsim.SimPortal(_five(), hours=(12, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [12, 12], "mode": "fill"}, page)
        assert look["over"] == 15, "you hold 15 hours, more than the 12 you chose: the page says so"
        down = [(i, o) for i, o in enumerate(look["options"]) if o["hours"] == 12]
        assert len(down) >= 3, [o["hours"] for o in look["options"]]
        for _, o in down:
            dropped = [c["code"] for c in o["changes"] if c["kind"] == "drop"]
            assert len(dropped) == 1 and o["drops_now"] == dropped, (o["changes"], o["drops_now"])
        counted, problem = register._count({"goal": {"wants": wants, "hours": [12, 12], "mode": "fill"}})
        assert not problem and counted["fits"] >= 3 and counted["kept"] is False, counted

        index, option = down[0]
        answer, problem = register.act({"action": "use", "option": index, "hours": 24, "key": "another option"})
        assert problem.startswith("The options changed") and not autoregister.armed(), \
            "a yes to an option a new look moved is refused, never applied to the one now at its place"
        answer, problem = register.act({"action": "use", "option": index, "hours": 24, "key": option["key"]})
        assert not problem, problem
        goal = autoregister._read(autoregister.GOAL_FILE)
        assert goal["exclude"] == option["drops_now"], goal
        offers = regsim.catalog_from_dict(look["catalog"])
        mine, locked = autoregister._split_held(held, offers, {})
        run = rp.solve(rp.goal_from_dict(goal), offers, mine, locked=locked).best
        assert run.hours == 12 and register._option(mine, run)["changes"] == option["changes"], \
            "the run makes the week the option showed"
        register.act({"action": "stop"})
        autoregister.STOP_FILE.unlink(missing_ok=True)
        _each_run_makes_its_option(look, held)

        # the portal's most is what you hold, and a new course F is wanted: a 12-hour week that adds F drops two of
        # yours, and both leave (the run used to keep one of them, which still fitted beside F)
        more = _five() + [offer("1000006", "Course F", sec("1", "[ 17:00_18:30 ] ن (و) ر (و)"))]
        page = regsim.SimPortal(more, hours=(12, 15))
        page.rows = page.hold = list(held)
        look = _look({"wants": [{"code": "1000006", "name": "Course F", "must": True}] + wants, "hours": [12, 12]}, page)
        adds_f = [o for o in look["options"] if any(c["kind"] == "add" for c in o["changes"])]
        assert adds_f and all(len(o["drops_now"]) == 2 for o in adds_f if o["hours"] == 12), [o["drops_now"] for o in adds_f]
        _each_run_makes_its_option(look, held)

        # as many hours as you hold, one course for another: nothing leaves before the new one is yours (the run
        # swaps them in one step; if F's seat is taken first, you keep E)
        page = regsim.SimPortal(more, hours=(12, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": [{"code": "1000006", "name": "Course F", "must": True}] + wants, "hours": [15, 15]}, page)
        swaps = [o for o in look["options"] if any(c["kind"] == "add" for c in o["changes"])]
        assert swaps and all(o["hours"] == 15 and o["drops_now"] == [] for o in swaps), [(o["hours"], o["drops_now"]) for o in swaps]
        _each_run_makes_its_option(look, held)
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        _unarm(armed)
        restore(keep)


def test_saving_your_choices_redraws_the_options_at_once_and_keeps_the_week_you_build():
    """Choices saved (fewer hours, a day you never come) changed nothing in Schedule until the portal was read again:
    now the options are worked out again from the last look as you save, with the week you were building kept."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    wants = [{"code": o.code, "name": o.name} for o in _five()]
    held = [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in _five()[:3]]
    try:
        page = regsim.SimPortal(_five(), hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [9, 9], "mode": "fill"}, page)
        register._state["looking"] = False
        assert all(o["hours"] == 9 for o in look["options"])
        assert not register.act({"action": "choose", "code": "1000001", "section": "2", "activity": "نظري", "keep": True})[1]
        answer, problem = register.act({"action": "save", "goal": {"wants": wants, "hours": [6, 6], "mode": "fill"}})
        assert not problem, problem
        options = answer["look"]["options"]
        assert options[0].get("custom") and [c["kind"] for c in options[0]["changes"]] == ["swap"], "your week stays first"
        assert any(o["hours"] == 6 for o in options) and answer["look"]["asked"] == [6, 6], "the 6-hour weeks show at once"

        # Sunday and Tuesday closed: no week offered meets on them any more (yours, as it is, aside)
        answer, problem = register.act({"action": "save", "goal": {"wants": wants, "hours": [9, 9], "mode": "fill",
                                                                     "prefs": {"never_days": ["Sun", "Tue"]}}})
        assert not problem, problem
        found = [o for o in answer["look"]["options"] if not o["same"] and not o.get("custom")]
        assert found and all(e["day"] not in ("Sun", "Tue") for o in found for e in o["new"]), [o["new"] for o in found]
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_every_week_the_count_says_fits_is_listed_and_a_save_during_a_look_counts():
    """"16 weeks fit" while Schedule listed five: now the five most different come first and every other week that
    fits exactly follows behind one button (`more`), so the count is the number you can see. And choices saved while
    the page read the portal (it does so by itself every few minutes while registration is open) were lost: that look
    began with the choices before and wrote its options with them. Now it works them out with the saved ones; a save
    with an old look (hours ago) redraws too (a yes still asks for a recent look)."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    wants = [{"code": o.code, "name": o.name} for o in _five()]
    try:
        look = _look({"wants": wants, "hours": [6, 6]}, regsim.SimPortal(_five(), hours=(3, 18)))
        options = look["options"]
        assert len(options) > register.OPTIONS and all(not o.get("more") for o in options[:register.OPTIONS])
        assert all(o.get("more") for o in options[register.OPTIONS:]), "the rest behind the button"
        assert all(o["hours"] == 6 and not o["gives_up"] for o in options if o.get("more")), "only weeks that fit exactly"
        counted, problem = register._count({"goal": {"wants": wants, "hours": [6, 6]}})
        exact = [o for o in options if not o["same"] and not o["gives_up"] and o["hours"] == 6]
        assert not problem and counted["fits"] == len(exact), (counted, len(exact))
        assert len(options) <= register.FIT_KEEP + register.WAITING and len(look["pins"]) == len(options)
        assert counted["most"] > counted["fits"], "a count Schedule lists in full is never 'N or more'"

        # saved while the portal is read: the look ends with the options of the saved choices
        page = regsim.SimPortal(_five(), hours=(3, 18))

        class Saving:
            def __init__(self, armed=False):
                pass

            def __enter__(self):
                answer, problem = register.act({"action": "save", "goal": {"wants": wants, "hours": [9, 9]}})
                assert not problem, problem
                return page

            def __exit__(self, *exc):
                return None
        regdriver.Session = Saving
        lock = threading.Lock()
        lock.acquire()
        register._state["looking"] = True
        register._look_thread(rp.goal_from_dict({"wants": wants, "hours": [6, 6]}), lock)
        look = autoregister._read(register.LOOK_FILE)
        assert look["asked"] == [9, 9] and all(o["hours"] == 9 for o in look["options"]), look["asked"]
        assert "replan" not in register._state and register._state["looking"] is False

        # saved as the look was being written: worked out before it counts as ended (the page waits while it looks,
        # and nothing else may write the look in between), then it ends
        register._state["looking"] = True
        assert not register.act({"action": "save", "goal": {"wants": wants, "hours": [6, 6]}})[1]
        assert register._state.get("replan") is True and autoregister._read(register.LOOK_FILE)["asked"] == [9, 9], \
            "only asked for while it looks"
        seen = []
        real = register._replan_now
        register._replan_now = lambda: (seen.append(register._state["looking"]), real())
        try:
            register._look_ends()
        finally:
            register._replan_now = real
        assert seen == [True] and register._state["looking"] is False and "replan" not in register._state
        assert autoregister._read(register.LOOK_FILE)["asked"] == [6, 6]

        # a look from hours ago: saving still redraws its options (only shown; a yes asks for a new look)
        look["at"] = time.time() - 6 * 3600
        register.fileio.write_json_atomic(register.LOOK_FILE, look)
        answer, problem = register.act({"action": "save", "goal": {"wants": wants, "hours": [6, 6]}})
        assert not problem and answer["look"]["asked"] == [6, 6], answer["look"]["asked"]
        assert register._fresh_look()[1], "an old look is never one to register from"
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        register._state["looking"] = False
        restore(keep)


def test_a_course_held_under_an_older_name_is_yours_and_can_be_paired_with_its_plan_course():
    """The portal's schedule names some courses by the old study plan. One whose section is not on the list was shown
    on Register as a course you could take (it is yours), and one whose old name is not the plan's was "still to take"
    in the Degree plan and "missing" in Register. Now the first is yours (shown under the list's code, nothing to press:
    change it on the portal), and the second can be paired by you, once, with a plan course of the same hours."""
    from types import SimpleNamespace
    from uninotifier.web import data, register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session, data._transcript_plan)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    course = lambda code, name, status="open", hours=3.0: {"code": code, "name": name, "hours": hours, "status": status, "prereqs": []}  # noqa: E731
    plan = {"categories": [{"name": "متطلبات تخصص (اجبارية)", "required": 12.0, "passed": 0.0, "remaining": 12.0, "courses": [
        course("1000001", "Course A"), course("1000011", "Course K"), course("2000015", "Course Z"), course("1000012", "Course P"),
        course("1000013", "Course Q", hours=1.0), course("1000014", "Course Done", "passed")]}]}
    data._transcript_plan = lambda: (plan, time.time())
    offers = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)")),
              offer("1000011", "Course K", sec("2", "[ 09:30_11:00 ] ن (و) ر (و)"))]
    held = [rs.Registered("1000001", "Course A", 3.0, "1", "نظري", True, offers[0].activities["نظري"][0].slots, "room"),
            rs.Registered("0900011", "Course K", 3.0, "1", "نظري", True, rs.parse_slots("[ 11:00_12:30 ] ح (و) ث (و)"), "r"),
            rs.Registered("0900012", "Old Optimisation", 3.0, "1", "نظري", True, rs.parse_slots("[ 14:00_15:30 ] ح (و) ث (و)"), "r")]
    wants = [{"code": c, "name": n} for c, n in (("1000001", "Course A"), ("1000011", "Course K"), ("1000012", "Course P"))]
    try:
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [9, 9], "mode": "fill"}, page)
        shown = register.screen()["look"]
        k = next((r for r in shown["rows"] if r.get("portal_code") == "0900011"), None)
        assert k and k["code"] == "1000011" and k["locked"] is True, shown["rows"]
        assert {"code": "1000011", "section": "1", "activity": "نظري"} in shown["held"], "Course K is yours on Register"
        answer, problem = register.act({"action": "choose", "code": "1000011", "section": "2", "activity": "نظري", "keep": True})
        assert "could not read all of it" in problem, problem
        assert any(m["want"] == "Course P" for m in look["missing"]), "before: Course P is missing"

        names = SimpleNamespace(en={}, ar={}, ar_by_en={})
        degree = data.degree_of(plan, [], names, data._registered_next())
        old = next(c for c in degree["next_term"] if c.get("portal_code") == "0900012")
        assert old["status"] == "registered" and [c["code"] for c in old["choices"]] == ["1000012", "2000015"], \
            "only plan courses still to take with the same hours (not a passed one, not a 1-hour one, not Course K), " \
            "the department 0900… moved to (Course K: 0900011 -> 1000011) first"
        assert any(c["code"] == "1000012" for g in degree["groups"] for c in g["courses"])

        for bad, why in ((("0900012", "1000013"), "other hours"), (("0900012", "1000014"), "still to take"),
                         (("0999999", "1000012"), "not a course you hold"), (("1000001", "1000012"), "already knows"),
                         (("0900012", "1000011"), "hold that course already"), (("0900011", "1000012"), "already knows")):
            assert why in register.act({"action": "pair", "code": bad[0], "plan": bad[1]})[1], why
        assert not autoregister.PAIRS_FILE.exists() and not autoregister._read(autoregister.ALIASES_FILE).get("1000012")
        assert register.act({"action": "pair", "code": "0900012", "plan": "1000012"})[1] == "", "no choices saved yet: still paired"
        assert register.act({"action": "pair", "code": "0900012", "plan": None})[1] == ""
        assert not register.act({"action": "save", "goal": {"wants": wants, "hours": [9, 9], "mode": "fill"}})[1]
        answer, problem = register.act({"action": "pair", "code": "0900012", "plan": "1000012"})
        assert not problem, problem
        degree = data.degree_of(plan, [], names, data._registered_next())
        paired = next(c for c in degree["next_term"] if c["code"] == "1000012")
        assert paired["paired"] is True and paired["also"] == "Old Optimisation" and paired["portal_code"] == "0900012"
        assert not any(c["code"] == "1000012" for g in degree["groups"] for c in g["courses"]), "no longer still to take"
        assert not any(m["want"] == "Course P" for m in autoregister._read(register.LOOK_FILE)["missing"]), \
            "Register no longer says it is missing"
        assert "1000012" not in autoregister._read(autoregister.ALIASES_FILE), "a pair is never a face sections are tied by"
        assert register.act({"action": "pair", "code": "0900012", "plan": None})[1] == ""
        degree = data.degree_of(plan, [], names, data._registered_next())
        assert any(c["code"] == "1000012" for g in degree["groups"] for c in g["courses"]), "taken back: still to take again"
        assert any(m["want"] == "Course P" for m in autoregister._read(register.LOOK_FILE)["missing"]), "and missing again"
        assert register.act({"action": "pair", "code": "0900012", "plan": "1000012"})[1] == ""

        # Course P is on the list too, at other times: the course you hold stays exactly as it is (locked, paired), no
        # option moves or drops it, and nothing adds Course P beside it
        offers.append(offer("1000012", "Course P", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"), sec("2", "[ 12:30_14:00 ] ن (و) ر (و)")))
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [9, 12], "mode": "improve"}, page)
        snapshot = register._from_look(look, autoregister.load_goal()[0])
        assert [(p.code, p.also) for p in snapshot.locked] == [("0900011", "1000011"), ("0900012", "1000012")], snapshot.locked
        assert "1000012" not in {p.code for p in snapshot.held}
        touched = [c for o in look["options"] for c in o["changes"] if c["code"] in ("1000012", "0900012")]
        assert look["options"] and not touched, touched
        p_row = next(r for r in register.screen()["look"]["rows"] if r.get("portal_code") == "0900012")
        assert p_row["code"] == "1000012" and p_row["locked"] is True and p_row["paired"] is True, p_row
        degree = data.degree_of(plan, [], names, data._registered_next())
        assert next(c for c in degree["next_term"] if c["code"] == "1000012").get("paired") is True, "and can be taken back"
        assert all("choices" not in c for c in degree["next_term"] if c["code"] in {"1000001", "1000011", "1000012"}), \
            "a plan course is never asked about"

        # a pair of a course no longer in the look can still be taken back
        autoregister.PAIRS_FILE.write_text(json.dumps({"1000012": {"code": "0888888", "name": "Gone"}}), encoding="utf-8")
        assert register.act({"action": "pair", "code": "0888888", "plan": None})[1] == "" and autoregister._read(autoregister.PAIRS_FILE) == {}
    finally:
        register.LOOK_FILE, regdriver.Session, data._transcript_plan = kept
        restore(keep)


def test_a_teacher_to_avoid_can_be_a_must():
    """Avoiding a teacher was only a wish: a week with more hours took their section anyway (saying so). Made a must,
    no new section of theirs is ever taken, even at fewer hours; one you already hold stays until you change it."""
    from dataclasses import replace
    taught = lambda number, cell, who: replace(sec(number, cell), teacher=who)      # noqa: E731
    offers = [offer("1000001", "Course A", taught("1", "[ 09:30_11:00 ] ح (و) ث (و)", "Dr. Invented Avoid")),
              offer("1000002", "Course B", taught("1", "[ 11:00_12:30 ] ح (و) ث (و)", "Dr. Invented Other"))]
    wants = [{"code": "1000001", "name": "Course A"}, {"code": "1000002", "name": "Course B"}]
    wish = rp.goal_from_dict({"wants": wants, "hours": [3, 6], "prefs": {"avoid_teachers": ["dr. invented avoid"]}})
    best = rp.solve(wish, offers).best
    assert {p.code for p in best.picks} == {"1000001", "1000002"} and any("taught by" in v for v in best.violations), \
        "a wish: broken for the hours, and said"
    must = rp.goal_from_dict({"wants": wants, "hours": [3, 6], "prefs": {"avoid_teachers": ["dr. invented avoid"], "firm": ["avoid_teachers"]}})
    plan = rp.solve(must, offers)
    assert {p.code for p in plan.best.picks} == {"1000002"}, "a must: their section is never taken"
    assert "a teacher you made a must to avoid" in rp.firm_reason(must.prefs, offers[0].activities["نظري"][0])
    lab = replace(sec("2", "[ 12:30_14:00 ] ح (و)", activity="عملي"), teacher="Dr. Invented Avoid")
    assert "a teacher you made a must to avoid" in rp.firm_reason(must.prefs, lab), "a lab you skip is still theirs"
    longer = taught("3", "[ 12:30_14:00 ] ح (و) ث (و)", "Dr. Invented Avoid Senior")
    assert rp.firm_reason(must.prefs, longer) == "", "a longer name that begins the same is another teacher"
    held =[rp.Pick("1000001", "Course A", 3.0, offers[0].activities["نظري"], "held")]
    kept = rp.solve(replace(must, mode="fill"), offers, held).best
    assert "1000001" in {p.code for p in kept.picks}, "one you hold stays until you change it"


def _each_run_makes_its_option(look, held):
    """Every option to register now, run as the helper would (the goal of a yes, the portal's most hours): the week
    the run ends with is exactly the one the option shows. When each drop happens is checked by the drops_now asserts."""
    from dataclasses import replace
    from uninotifier.web import register
    offers = regsim.catalog_from_dict(look["catalog"])
    mine, locked = autoregister._split_held(held, offers, {})
    most = look["limits"][1]
    for option, pins in zip(look["options"], look["pins"]):
        if option["same"] or option.get("waits"):
            continue
        goal = rp.goal_from_dict(register._run_goal(look, option, pins))
        goal = replace(goal, hours_max=min(goal.hours_max, most), hours_min=min(goal.hours_min, goal.hours_max, most))
        run = rp.solve(goal, offers, mine, locked=locked).best
        assert run is not None and register._option(mine, run)["changes"] == option["changes"], \
            (option["changes"], run and register._option(mine, run)["changes"])


def test_the_week_you_build_stays_through_a_new_look_and_goes_only_when_its_section_does():
    """A section chosen on Courses (Swap to S2) makes your week; the page reads the portal again by itself every few
    minutes, and that look used to throw your week away. Now it is made again on the new look, at the top; only a
    section that is no longer listed lets it go (never a week changed behind your back)."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    offers = [offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)"), sec("2", "[ 08:00_09:30 ] ن (و) ر (و)")),
              offer("1000002", "Course B", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))]
    wants = [{"code": o.code, "name": o.name} for o in offers]
    held = [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers]
    try:
        page = regsim.SimPortal(offers, hours=(3, 18))
        page.rows = page.hold = list(held)
        _look({"wants": wants, "hours": [6, 6]}, page)
        answer, problem = register.act({"action": "choose", "code": "1000001", "section": "2", "activity": "نظري", "keep": True})
        assert not problem, problem
        mine = answer["look"]["options"][0]
        assert mine["custom"] and [c["kind"] for c in mine["changes"]] == ["swap"]

        look = _look({"wants": wants, "hours": [6, 6]}, page)
        first = look["options"][0]
        assert first.get("custom") and first["changes"] == mine["changes"] and first["key"] == mine["key"], \
            "your week is still there after the look"
        assert look["draft"] and sum(1 for o in look["options"] if o.get("custom")) == 1 and look["state"] == "would"

        page.closed_looks = 1
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert look["state"] == "closed" and look["carry"]["draft"], "a look that shows nothing keeps your week aside"
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert look["options"][0].get("custom") and look["options"][0]["changes"] == mine["changes"] and "carry" not in look, \
            "and the next look shows it again"

        page.rows = page.hold = list(reversed(held))    # the portal lists your courses in another order: still yours
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert look["options"][0].get("custom"), "the same courses in another order are what you hold"
        register._state["looking"] = True
        assert register.act({"action": "clear"})[1].startswith("I am reading"), "no change while a look may save over it"
        register._state["looking"] = False
        stale = autoregister._read(register.LOOK_FILE)
        stale["at"] = time.time() - register.CARRY_KEPT - 60
        register.LOOK_FILE.write_text(json.dumps(stale, ensure_ascii=False), encoding="utf-8")
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert not any(o.get("custom") for o in look["options"]), "a week built long ago does not come back"
        _look({"wants": wants, "hours": [6, 6]}, page)
        assert not register.act({"action": "choose", "code": "1000001", "section": "2", "activity": "نظري", "keep": True})[1]

        page.rows = page.hold = list(held[:1])          # you dropped Course B on the portal yourself meanwhile
        look = _look({"wants": wants, "hours": [3, 6]}, page)
        assert "draft" not in look and not any(o.get("custom") for o in look["options"]), \
            "what you hold changed under your week: it goes, never bringing Course B back nor dropping something new"

        page.rows = page.hold = list(held)
        _look({"wants": wants, "hours": [6, 6]}, page)
        assert not register.act({"action": "choose", "code": "1000001", "section": "2", "activity": "نظري", "keep": True})[1]
        page = regsim.SimPortal([offer("1000001", "Course A", sec("1", "[ 08:00_09:30 ] ح (و) ث (و)")), offers[1]], hours=(3, 18))
        page.rows = page.hold = list(held)
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert "draft" not in look and not any(o.get("custom") for o in look["options"]), \
            "section 2 is no longer listed: your week goes, never made of something else"
        register.LOOK_FILE.write_text(json.dumps({"options": 7, "draft": [1]}), encoding="utf-8")
        look = _look({"wants": wants, "hours": [6, 6]}, page)
        assert look["state"] in ("would", "same"), "a look file of another shape never fails the look"
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_the_page_says_the_hours_rule_and_what_a_look_found_in_arabic():
    """The rule under the hours, the warning past it, the best week short of your hours, more held than chosen, and the
    rule to let go of: all in Arabic on the Arabic app, a time kept left to right; nothing to say draws nothing."""
    from support import app_js
    script = app_js()
    assert "regStepper(hoursNow, 3, (d.hours_rule || {}).hard || 21" in script, "+ stops at what saving accepts"
    parts = [re.search(r"function %s\(.*?\n\}\n" % name, script, re.S).group(0)
             for name in ("t", "countOf", "hours", "termName", "regStartHours", "regHoursNote", "regLookNotes")]
    node = shutil.which("node")
    assert node
    stubs = ("function h(tag, props, ...kids) { return [props && props.text, ...kids.flat(9)].filter((x) => x).flat(9); }\n"
             "function card(props, kids) { return h('div', props, kids); }\nfunction regGrid() { return null; }\n")
    regular = "{ why: 'regular', kind: 'regular', term: 'First semester 2027/2028', least: 12, most: 18, hard: 21 }"
    summer = "{ why: 'summer', kind: 'summer', term: 'Summer semester 2026/2027', least: 3, most: 9, hard: 21 }"
    calls = (f"[regHoursNote({{ hours_rule: {regular} }}, 12), regHoursNote({{ hours_rule: {regular} }}, 21),"
             f" regHoursNote({{ hours_rule: {summer} }}, 12), regHoursNote({{ hours_rule: {{ ...{regular}, hard: 18 }} }}, 19),"
             f" regStartHours({{ hours_rule: {summer} }}), regStartHours({{}}),"
             f" regHoursNote({{ hours_rule: {{ ...{summer}, why: 'top', most: 12 }} }}, 15),"
             " regLookNotes({ state: 'would', options: [{ hours: 9, asked: 12 }], asked: [12, 12], over: 15,"
             "   help: [{ key: 'latest', x: '12:30', hours: 12, text: 'If you let a lecture end after 12:30' }] }),"
             " regLookNotes({ state: 'would', options: [{ custom: true, hours: 12 }, { hours: 9, asked: 12 }], asked: [12, 12] }),"
             " regLookNotes({ state: 'unconfirmed', options: [] }), regLookNotes({ state: 'would', options: [{ hours: 12 }] }),"
             " regLookNotes({ state: 'would', options: [{ hours: 12, waits: true }], missing: [{ want: 'Course D', reason: 'closed' }] })]")
    program = (support_static("js/10-strings.js") + "\nlet voice = '';\nconst prefs = { lang: 'ar' };\n" + stubs + "\n".join(parts)
               + f"\nconsole.log(JSON.stringify({calls}));")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    rule, bend, summer_bend, over, start_summer, start, last_summer, notes, custom, waiting, fine, only_waits = json.loads(done.stdout)
    assert last_summer[1] == "15 ساعة أكثر من 12: حتى آخر صيفي بياخد لحد 12. البوابة بتحسم لما يفتح التسجيل.", "a summer's words, not 18's"
    assert rule == ["الفصل الأول 2027/2028 · الفصل من 12 لـ 18 ساعة. الـ 21 بس بفصل التخرج أو لمعدّل ممتاز."], "the guessed term is named"
    assert bend[1] == "21 ساعة أكثر من 18: بس بفصل التخرج أو لمعدّل ممتاز. البوابة بتحسم لما يفتح التسجيل."
    assert summer_bend[1] == "12 ساعة أكثر من 9: الصيفي بياخد أكثر بس إذا كان آخر فصل إلك. البوابة بتحسم لما يفتح التسجيل."
    assert over[1] == "أكثر من المسموح هالفصل: اختار 18 ساعة أو أقل، وإلا ما رح ينحفظ."
    assert start_summer == [9, 9] and start == [12, 18], "a first choice starts inside the term's rule"
    assert notes == ["ولا أسبوع بيوصل لـ 12 ساعة اللي طلبتها: أكثر إشي بيزبط 9 ساعات.",
                     "إنت مسجّل 15 ساعة، أكثر من 12 ساعة اللي اخترتها. الخيارات اللي تحت بتشيل مواد عشان توصل لساعاتك، وما بتطلع ولا مادة إلا لما توافق على خيار.",
                     "اشيا ممكن تغيّرها:", "خلّي محاضرة تخلص بعد ⁦12:30⁩: أسبوع فيه 12 ساعة."]
    assert custom == ["ولا أسبوع بيوصل لـ 12 ساعة اللي طلبتها: أكثر إشي بيزبط 9 ساعات."], "a week of yours first keeps the headline"
    assert waiting is None and fine is None, "nothing to say: no card"
    assert only_waits == ["ما في اشي مناسب هلأ.", "Course D: closed"], \
        "a week that waits for a closed section is not one that fits now: why each course is out is still said"


def test_choices_that_contradict_each_other_cannot_be_made():
    """A day you want is not also a day you skip or never come (choosing it on one side takes it off the other), and a
    first start at or after the last end leaves no time for a lecture: the page says so, and saving refuses it."""
    from support import app_js
    from uninotifier.web import register
    script = app_js()
    assert "regOneSide(p, key, day, set)" in script and "regTimesClash(p) ?" in script, "the chips and the times use them"
    parts = [re.search(r"function %s\(.*?\n\}\n" % name, script, re.S).group(0) for name in ("regOneSide", "regTimesClash")]
    sides = re.search(r"const REG_SIDES = .*?;\n", script).group(0)
    node = shutil.which("node")
    assert node
    calls = ("(() => { const p = { prefer_days: ['Sun'], avoid_days: ['Mon', 'Tue'], never_days: ['Tue'] };"
             " const a = new Set(p.prefer_days); regOneSide(p, 'prefer_days', 'Tue', a); p.prefer_days = [...a];"
             " const b = new Set(p.never_days); regOneSide(p, 'never_days', 'Sun', b); p.never_days = [...b];"
             " return [p, regTimesClash({ earliest: '10:00', latest: '10:00' }), regTimesClash({ earliest: '08:00', latest: '12:30' }),"
             " regTimesClash({ earliest: '11:00', latest: '' }), regTimesClash({ earliest: '9:30', latest: '12:30' }),"
             " regTimesClash({ earliest: '12:30', latest: '9:30' })]; })()")
    done = subprocess.run([node, "-"], input=sides + "\n".join(parts) + f"\nconsole.log(JSON.stringify({calls}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    days, same, fine, half, unpadded, late = json.loads(done.stdout)
    assert days == {"prefer_days": ["Tue"], "avoid_days": ["Mon"], "never_days": ["Sun"]}, days
    assert same is True and fine is False and half is False
    assert unpadded is False and late is True, "a saved 9:30 is before 12:30 (minutes, not text)"
    keep = sandbox()
    try:
        goal = {"wants": [{"code": "1000001"}], "hours": [12, 15]}
        for earliest, latest, refused in (("10:00", "10:00", True), ("12:30", "9:30", True), ("8:00", "12:30", False), ("11:00", "", False)):
            _, problem = register._clean_goal({**goal, "prefs": {"earliest": earliest, "latest": latest}}, hours_checked=False)
            assert bool(problem) == refused and (not refused or "earlier than the last end" in problem), (earliest, latest, problem)
        for lab_from, lab_to, refused in (("14:00", "17:00", False), ("17:00", "14:00", True), ("14:00", "14:00", True),
                                          ("14:00", "", False), ("", "17:00", False), ("soon", "", True)):
            labs, problem = register._clean_goal({**goal, "prefs": {"lab_from": lab_from, "lab_to": lab_to}}, hours_checked=False)
            assert bool(problem) == refused, (lab_from, lab_to, problem)
        labs, _ = register._clean_goal({**goal, "prefs": {"lab_from": "14:00", "lab_to": "17:00"}}, hours_checked=False)
        assert (labs["prefs"]["lab_from"], labs["prefs"]["lab_to"]) == ("14:00", "17:00"), "the page's lab times are kept"
        view = register._goal_view(labs)["prefs"]
        assert (view["lab_from"], view["lab_to"]) == ("14:00", "17:00") and register._goal_view({})["prefs"]["lab_from"] == ""
        sent = {**goal, "prefs": {"prefer_days": ["Sun", "Mon", "Tue"], "avoid_days": ["Mon"], "never_days": ["Tue"]}}
        kept, _ = register._clean_goal(sent, hours_checked=False)
        assert kept["prefs"]["prefer_days"] == ["Sun"], "sent around the page: a skipped day is not wanted too"
    finally:
        restore(keep)


def test_the_courses_say_why_they_are_locked_and_a_course_of_yours_can_move_to_a_free_time():
    """When sections cannot be chosen the page says why (it is on, no portal login, registration shut, or what was read
    is too old). The Open filter keeps a course of yours that has another open section, and a free time in your week
    offers moving a course of yours to a section meeting then."""
    from support import app_js
    script = app_js()
    locked = re.search(r"function regLocked\(.*?\n\}\n", script, re.S).group(0)
    node = shutil.which("node")
    assert node
    calls = ("[regLocked({ editable: true }), regLocked({ armed: true, login: true }), regLocked({ login: false }),"
             " regLocked({ login: true, look: { state: 'unconfirmed' } }), regLocked({ login: true, look: { state: 'would' } }),"
             " regLocked({ armed: true, login: true, look: { state: 'unconfirmed' } })]")
    program = (support_static("js/10-strings.js") + "\nlet voice = '';\nconst prefs = { lang: 'ar' };\n"
               "function h(tag, props) { return props.text; }\n" + re.search(r"function t\(.*?\n\}\n", script, re.S).group(0)
               + locked + f"\nconsole.log(JSON.stringify({calls}));")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    none, on, login, waiting, old, on_waiting = json.loads(done.stdout)
    assert none is None and len({on, login, old}) == 3 and all(x and not re.search("[A-Za-z]{3}", x) for x in (on, login, old)), \
        "a reason in Arabic for each, none when you can choose"
    assert waiting is None and on_waiting == on, "changes waiting for the portal have their own card: not 'too old'"
    assert "regLocked(d), chips" in script, "said above the filters"
    assert 'filter === "open" ? yours.filter((c) => otherOpen(c) > 0)' in script, "Open keeps a course of yours you can move"
    assert "(mine ? moves : fits).push([c, sec])" in script and 't("regMoveHere"' in script, "a free time offers moves too"


def test_a_lab_that_is_a_class_of_its_own_is_taken_only_inside_the_lab_window():
    """A course that is only a lab is a class you come to, so the times you set for labs (lab_from, lab_to) apply to
    it: a section that starts before or ends after them is never offered, and the best week uses the one inside. The
    lab part of a lecture course is not a class you come to, a lab you hold stays possible, and the goal refuses a
    window that is empty."""
    morning, inside, late = (sec("1", "[ 10:00_13:00 ] ح (و)", "عملي"), sec("2", "[ 14:00_17:00 ] ن (و)", "عملي"),
                             sec("3", "[ 15:00_18:00 ] ث (و)", "عملي"))
    window = rp.Prefs(lab_from=840, lab_to=1020)
    assert [rp.allowed_by(window, s, skip_lab=False) for s in (morning, inside, late)] == [False, True, False]
    assert rp.firm_reason(window, morning, False) == "its lab starts 10:00, before 14:00, the earliest you want a lab"
    assert rp.firm_reason(window, late, False) == "its lab ends 18:00, after 17:00, the latest you want a lab"
    assert rp.allowed_by(window, morning), "the lab part of a lecture course is not a class you come to"
    assert rp.allowed_by(rp.Prefs(), morning, skip_lab=False), "no window, no rule"
    assert rp.allowed_by(rp.Prefs(lab_from=840), inside, False) and not rp.allowed_by(rp.Prefs(lab_to=1000), inside, False)

    lab_course = rp.Offer("0201526", "مختبر مخترع", 1.0, True, "", {"عملي": (morning, inside, late)})
    combos = rp._combos(lab_course, False, prefs=window)
    assert [tuple(s.number for s in c) for c in combos] == [("2",)]
    kept = rp._combos(lab_course, False, keep=frozenset({("عملي", "1")}), prefs=window)
    assert sorted(tuple(s.number for s in c) for c in kept) == [("1",), ("2",)], "a lab you hold stays possible"

    lecture = offer("1000001", "مادة نظرية", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
    wants = [{"code": "1000001", "name": "مادة نظرية", "must": True}, {"code": "0201526", "name": "مختبر مخترع", "must": True}]
    best = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [3, 18], "prefs": {"lab_from": "14:00", "lab_to": "17:00"}}),
                    [lecture, lab_course]).best
    assert best is not None and chosen(best)["مختبر مخترع"] == "2", chosen(best)
    free = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [3, 18]}), [lecture, lab_course]).best
    assert free is not None and {p.name for p in free.picks} == {"مادة نظرية", "مختبر مخترع"}
    narrow = rp.solve(rp.goal_from_dict({"wants": wants, "hours": [3, 18], "prefs": {"lab_from": "18:00", "lab_to": "19:00"}}),
                      [lecture, lab_course]).best
    assert narrow is None or "مختبر مخترع" not in {p.name for p in narrow.picks}, "no lab fits: it is not taken at another time"
    assert not rp._combos(lab_course, False, prefs=rp.Prefs(lab_from=1080, lab_to=1140)), "the lab itself has no way left"

    goal_data = {"wants": wants, "prefs": {"lab_from": "14:00", "lab_to": "17:00"}}
    parsed = rp.goal_from_dict(goal_data).prefs
    assert (parsed.lab_from, parsed.lab_to) == (840, 1020)
    only_from = rp.goal_from_dict({"wants": wants, "prefs": {"lab_from": "9:30"}}).prefs
    assert (only_from.lab_from, only_from.lab_to) == (570, None)
    for bad in ({"lab_from": "17:00", "lab_to": "14:00"}, {"lab_from": "14:00", "lab_to": "14:00"}, {"lab_from": "soon"},
                {"lab_to": "00:00"}):
        try:
            rp.goal_from_dict({"wants": wants, "prefs": bad})
            raise AssertionError(bad)
        except ValueError:
            pass


def test_when_no_lab_fits_its_times_letting_a_lab_go_outside_them_is_suggested():
    from uninotifier.web import register
    lab = lambda n, cell: sec(n, cell, "عملي")          # noqa: E731
    two = [offer("1000001", "مادة نظرية", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
           rp.Offer("0201526", "مختبر مخترع", 1.0, True, "", {"عملي": (lab("1", "[ 10:00_13:00 ] ن (و)"),)})]
    goal = rp.goal_from_dict({"wants": [{"code": "1000001", "name": "a", "must": True}, {"code": "0201526", "name": "b", "must": True}],
                              "hours": [4, 4], "prefs": {"lab_from": "14:00", "lab_to": "17:00"}})
    snapshot = autoregister.Snapshot(two, [], [], [], rp.solve(goal, two), goal, [], [], (None, None))
    found = register._suggestions(snapshot, goal)
    assert [h["key"] for h in found if h["key"] == "labs"] == ["labs"], found
    assert any(h["text"].startswith("If you put a lab outside the times you set, this works") for h in found), found


def test_a_portal_that_stops_answering_is_said_and_never_ends_the_run():
    """At registration the portal is at its busiest. The helper counted a portal that did not answer as its own error
    and switched itself off after five, a few minutes into an outage; and a page that only answered "502" kept it
    waiting with nothing said. Now an outage uses up no tries, you are told once it lasts, and once it is over."""
    from playwright.sync_api import Error as BrowserError
    from uninotifier import maintenance

    class Down(FakePage):
        def __init__(self, looks, how):
            super().__init__(term_offers())
            self.looks, self.how = looks, how

        def open(self, fresh=False):
            if self.looks:
                self.looks -= 1
                if isinstance(self.how, str):
                    return self.how
                raise self.how
            return super().open(fresh)

    refused = BrowserError("Page.goto: net::ERR_CONNECTION_REFUSED at https://e.invalid/")
    wrapped = regdriver.RegistrationRefused("the registration page could not be opened again")
    wrapped.__cause__ = refused

    def watch(page, until="2999-01-01T00:00:00", start=1000.0):
        told, clock = [], [start]
        why = autoregister.run(page, goal(), {"until": until}, "pw", told.append,
                               sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
        return why, [x for x in told if "cannot read" in x or "read the registration page again" in x], told

    keep = sandbox()
    try:
        for how in (refused, wrapped, maintenance.PortalUnavailable("registration portal", "did not finish"),
                    "unavailable: the portal answered 502 (Bad Gateway)"):
            why, said, told = watch(Down(autoregister.MAX_ERRORS * 2, how))
            assert why == "done" and len(said) == 2 and "cannot read" in said[0] and "again" in said[1], (how, why, told)
            assert not any("did not work this time" in x for x in told), told
            assert ("502" in said[0]) == isinstance(how, str), said
        why, said, told = watch(Down(3, refused))                     # a minute or two: nothing to say
        assert why == "done" and not said and not any("did not work" in x for x in told), told
        start = time.mktime((2000, 1, 1, 11, 0, 0, 0, 0, -1))         # one hour before the watching time ends
        why, said, told = watch(Down(10 ** 6, refused), "2000-01-01T12:00:00", start)
        assert why == "deadline reached" and len(said) == 1 and "registered nothing" in told[-1], (why, told)
        assert "switch me off first" in said[0], said
    finally:
        restore(keep)


def test_an_outage_leaves_the_runs_other_limits_and_checks_as_they_were():
    """What the review of the above found: the tries used up before the outage was looked at, passwords sent for ever
    to a sign-in that never finishes, and a course whose lab could not be shown then never asked for again."""
    from playwright.sync_api import Error as BrowserError
    from uninotifier import maintenance

    refused = BrowserError("Page.goto: net::ERR_CONNECTION_REFUSED at https://e.invalid/")
    hiccup = regdriver.RegistrationRefused("one hiccup")

    class Script(FakePage):
        def __init__(self, looks, **kw):
            super().__init__(term_offers(), **kw)
            self.looks, self.retried = list(looks), 0

        def open(self, fresh=False):
            step = self.looks.pop(0) if self.looks else None
            if step is None:
                return super().open(fresh)
            raise step

        def retry_failed(self):
            self.retried += 1

    def watch(page, stop_after=None):
        told, clock = [], [1000.0]
        why = autoregister.run(page, goal(), {"until": "2999-01-01T00:00:00"}, "pw", told.append,
                               sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0],
                               still_armed=lambda: stop_after is None or clock[0] - 1000 < stop_after)
        return why, told, clock[0] - 1000

    keep = sandbox()
    try:
        page = Script([refused] * 20 + [hiccup])                      # one error after a long outage is one error
        why, told, _ = watch(page)
        assert why == "done" and page.retried >= 20, (why, page.retried, told)
        # errors of the run itself still end it, however many outages come between them
        why, told, _ = watch(Script([hiccup, refused] * autoregister.MAX_ERRORS))
        assert why == "errors", (why, told)

        # a password was sent and the sign-in never finished: not in quick turns, and not for ever
        silent = maintenance.PortalUnavailable("registration portal", "the sign-in didn't finish within two minutes")
        why, told, spent = watch(Script([silent] * 100))
        assert why == "errors" and "signing in did not finish" in told[-1], (why, told)
        assert spent >= autoregister.SIGN_IN_GAP * (autoregister.SIGN_IN_TRIES - 1), spent
        why, told, spent = watch(Script([silent] * 100), stop_after=60)             # switching it off is heard at once
        assert why == "stopped by you" and spent <= 90, (why, spent)
        # a maintenance notice says why, so it is waited out
        closed = maintenance.PortalUnavailable("registration portal", "notice", phrase="Under Maintenance")
        why, told, _ = watch(Script([closed] * (autoregister.SIGN_IN_TRIES * 2)))
        assert why == "done", (why, told)

        # the page not coming back after a part failed is the portal too
        why, told, _ = watch(Script([regdriver.PortalSilent("did not come back")] * 20))
        assert why == "done", (why, told)

        # an outage while adding throws the staged changes away; one while confirming stops the run
        class Drops(Script):
            def add(self, code, section):
                if not self.retried:
                    raise refused
                return super().add(code, section)
        page = Drops([])
        why, told, _ = watch(page)
        assert why == "done" and page.discarded == 1 and page.log.count(("confirm",)) == 1, (why, page.log)

        class Cut(Script):
            def confirm(self, password):
                self.log.append(("confirm",))
                raise refused
        page = Cut([])
        why, told, _ = watch(page)
        assert why == "confirm failed" and page.log.count(("confirm",)) == 1, (why, page.log)
    finally:
        restore(keep)


def test_the_real_driver_says_the_portal_was_silent_and_asks_again_for_what_it_could_not_show():
    class Page:
        def goto(self, *args, **kwargs):
            pass

    driver = regdriver.Driver(Page(), None)
    slept, regdriver.time.sleep = regdriver.time.sleep, lambda seconds: None
    try:
        for state, silent in (("unavailable: the portal answered 502 (Bad Gateway)", True), ("closed: not now", False)):
            driver.open = lambda fresh=False, state=state: state
            try:
                driver._recover()
                raise AssertionError("a page that did not come back is refused")
            except regdriver.RegistrationRefused as e:
                assert isinstance(e, regdriver.PortalSilent) is silent, (state, e)
    finally:
        regdriver.time.sleep = slept
    driver._failed.add(("1000001", "lab"))
    driver.retry_failed()
    assert not driver._failed


def test_an_older_code_s_section_at_another_time_is_not_the_list_s_section_of_that_number():
    """The list's course numbers its own sections: section 2 under your schedule's older code (Mon and Wed 11:00) is
    not the list's section 2 (Sun 9:30). Tied by the number alone, the app drew your week wrong, saw a clash that is
    not there and offered to drop the course. It keeps the course as the portal writes it, under the list's code and
    name, and marks no section of the list as yours."""
    from uninotifier import regsim
    from uninotifier.web import register
    offers = [offer("1000001", "تراكيب البيانات", sec("2", "[ 09:30_11:00 ] ح (م) ث (ن)")),
              offer("1000003", "الخوارزميات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))]
    mine = rs.parse_slots("[ 11:00_12:30 ] ن (و) ر (و)")
    old = rs.Registered("0900001", "تراكيب البيانات", 3.0, "2", "نظري", True, mine, "room")
    algorithms = rs.Registered("1000003", "الخوارزميات", 3.0, "1", "نظري", True,
                               offers[1].activities["نظري"][0].slots, "room")
    keep = sandbox()
    try:
        for aliases in ({}, {"1000001": {"code": "0900001", "name": "تراكيب البيانات"}}):     # by name, by a learned face
            held, locked = autoregister._split_held([old, algorithms], offers, aliases)
            assert [p.code for p in held] == ["1000003"], "the other section is not yours"
            assert [(p.code, p.also, p.sections[0].slots) for p in locked] == [("0900001", "1000001", mine)]
        best = rp.solve(rp.goal_from_dict({"hours": [6, 6]}), offers, held, locked=locked).best
        option = register._option(held, best)
        assert option["same"] is True and option["drops"] == [], f"a clash that is not there drops it: {option['drops']}"
        look = {"catalog": regsim.catalog_to_dict(offers), "rows": [register._row_to_dict(r) for r in (old, algorithms)]}
        rows, shown, _also = register.listed(look)
        assert (rows[0]["code"], rows[0]["portal_code"], rows[0]["section"], rows[0]["locked"]) == ("1000001", "0900001", "2", True)
        assert [(x["code"], x["section"]) for x in shown] == [("1000001", ""), ("1000003", "1")], \
            "the list's section 2 must not read as the one you hold"
        # the list's own code still goes by the number, and an older code at the same times still ties
        moved = rs.Registered("1000001", "تراكيب البيانات", 3.0, "2", "نظري", True, mine, "room")
        same = rs.Registered("0900001", "تراكيب البيانات", 3.0, "2", "نظري", True,
                             offers[0].activities["نظري"][0].slots, "room")
        for row in (moved, same):
            assert [p.code for p in autoregister._split_held([row], offers, {})[0]] == ["1000001"], row
    finally:
        restore(keep)


def test_a_course_the_app_knows_by_name_is_never_read_as_another_course():
    """An older code's row at a time its own course does not list must not fall to whichever other course has a section
    of that number at that time and in that room: the app would call it that course, add the real one beside it, and
    learn the wrong face for good."""
    offers = [offer("1000001", "تراكيب البيانات", sec("2", "[ 09:30_11:00 ] ح (م) ث (ن)")),
              offer("1000003", "الخوارزميات", sec("2", "[ 11:00_12:30 ] ن (و) ر (و)"))]
    mine = rs.parse_slots("[ 11:00_12:30 ] ن (و) ر (و)")
    old = rs.Registered("0900001", "تراكيب البيانات", 3.0, "2", "نظري", True, mine, "room")
    keep = sandbox()
    try:
        aliases: dict = {}
        autoregister._learn_ties([old], offers, aliases)
        held, locked = autoregister._split_held([old], offers, aliases)
        assert aliases == {} and held == [], f"read as another course: {aliases} {[p.name for p in held]}"
        assert [(p.code, p.also) for p in locked] == [("0900001", "1000001")]
    finally:
        restore(keep)


def test_a_course_whose_section_number_the_list_shows_at_another_time_is_never_offered_to_be_dropped_for_good():
    """Drops for good is for a course the list does not show. One the app only cannot tie, because the list's section of
    that number is at another time, is kept: the drop could not be undone."""
    from uninotifier.web import register
    algorithms = offer("1000003", "الخوارزميات", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))
    third = offer("1000005", "استرجاع المعلومات", sec("1", "[ 14:00_15:30 ] ح (و) ث (و)"))
    rows = [rs.Registered("0900001", "تراكيب البيانات", 3.0, "2", "نظري", True,
                          rs.parse_slots("[ 11:00_12:30 ] ن (و) ر (و)"), "room"),
            rs.Registered("1000003", "الخوارزميات", 3.0, "1", "نظري", True, algorithms.activities["نظري"][0].slots, "room")]
    wants = rp.goal_from_dict({"wants": [{"code": o.code, "name": o.name} for o in (algorithms, third)], "hours": [6, 6],
                               "mode": "fill"})
    keep = sandbox()
    try:
        offered = {}
        for number in ("2", "7"):          # the list has your number at another time; the list no longer has it at all
            listed = offer("1000001", "تراكيب البيانات", sec(number, "[ 12:30_14:00 ] ح (و) ث (و)"))
            look = {"catalog": regsim.catalog_to_dict([listed, algorithms, third]), "limits": [3, 6],
                    "rows": [register._row_to_dict(r) for r in rows]}
            offered[number] = [p.name for _week, gone in register._releases(register._from_look(look, wants)) for p in gone]
        assert offered == {"2": [], "7": ["تراكيب البيانات"]}, offered
    finally:
        restore(keep)


def test_the_rules_page_never_takes_over_the_swapping_of_an_earlier_yes():
    """A yes to a week is kept as a run that swaps what you hold and asks nothing. The rules page has no control for
    either of those, yet it copied both into the next watch, so "Start watching" could drop a course on its own."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, register.candidates)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    register.candidates = lambda: [{"code": "1000001", "name": "Course A", "name_ar": "x", "hours": 3, "kind": "compulsory"}]
    try:
        register.fileio.write_json_atomic(autoregister.GOAL_FILE, {
            "wants": [{"code": "1000001", "name": "x", "must": True}], "hours": [3, 9], "mode": "improve",
            "ask_first": False, "pins": {"1000001": ["نظري|1"]}, "follow": True, "armed": False})
        shown = register.screen()["goal"]
        assert shown["mode"] == "fill" and shown["ask_first"] is True, shown
        answer, problem = register.act({"action": "save", "goal": {**shown, "mode": "improve"}})
        stored = autoregister._read(autoregister.GOAL_FILE)
        assert not problem and stored["mode"] == "fill" and stored["ask_first"] is True and "pins" not in stored, stored
        answer, problem = register.act({"action": "save", "goal": {**answer["goal"], "ask_first": False}})
        assert not problem and answer["goal"]["ask_first"] is False, "what you chose on this page is kept"
    finally:
        register.LOOK_FILE, register.candidates = kept
        restore(keep)


def _clashing():
    """One course you hold and one you want, at the same time."""
    offers = [offer("1000001", "Course Wanted", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)")),
              offer("1000002", "Course Held", sec("1", "[ 09:30_11:00 ] ح (و) ث (و)"))]
    held = rs.Registered("1000002", "Course Held", 3.0, "1", "نظري", True, offers[1].activities["نظري"][0].slots, "room")
    return offers, held


def test_ask_me_first_asks_before_a_course_you_hold_is_dropped():
    keep = sandbox()
    try:
        offers, held = _clashing()
        page = FakePage(offers, before=[held])
        wanted = rp.goal_from_dict({"wants": [{"code": "1000001", "must": True}], "hours": [3, 6], "mode": "improve"})
        out = autoregister.cycle(page, wanted, "pw")
        assert out.kind == "asks" and "Course Held would be dropped" in out.text, (out.kind, out.text)
        assert not any(entry[0] == "remove" for entry in page.log), page.log
    finally:
        restore(keep)


def _yes(pins: list, hours: list, **more) -> "rp.Goal":
    """The goal a yes to a week leaves: those courses, in section 1."""
    return rp.goal_from_dict({"wants": [{"code": c, "must": True} for c in pins], "hours": hours, "mode": "improve",
                              "ask_first": False, "pins": {c: ["نظري|1"] for c in pins}, "stay": [], "follow": True, **more})


def _holding(*offers):
    return [rs.Registered(o.code, o.name, 3.0, "1", "نظري", True, o.activities["نظري"][0].slots, "room") for o in offers]


def _dropped(page) -> list:
    return [entry[1] for entry in page.log if entry[0] == "remove"]


def test_the_run_of_a_yes_asks_before_it_drops_what_the_yes_did_not_name():
    """The yes named what leaves. A course you add by hand while the run waits was no part of it: it can take the time,
    the hours or a must rule a course of the week needs, and none of those may remove anything by itself."""
    keep = sandbox()
    try:
        offers, held = _clashing()
        page = FakePage(offers, before=[held])
        out = autoregister.cycle(page, _yes(["1000001"], [3, 6]), "pw")
        assert out.kind == "asks" and "Course Held would be dropped" in out.text and not _dropped(page), (out.kind, page.log)
        page = FakePage(offers, before=[held])            # the same course, held when you said yes: the yes drops it
        out = autoregister.cycle(page, _yes(["1000001"], [3, 6], stay=["1000002"]), "pw")
        assert out.kind == "registered" and _dropped(page) == ["1000002"], (out.kind, page.log)

        # no time clash at all: the hours of a course added by hand leave no room for the week
        a = offer("1000001", "Alpha", sec("1", "[ 08:00_09:30 ] ح (و)"))
        b = offer("1000002", "Beta", sec("1", "[ 11:00_12:30 ] ن (و)"))
        c = offer("1000003", "Gamma", sec("1", "[ 09:30_11:00 ] ح (و)"))
        d = offer("1000004", "Delta", sec("1", "[ 12:30_14:00 ] ح (و)"))
        page = FakePage([a, b, c, d], before=_holding(a, b, d))
        out = autoregister.cycle(page, _yes(["1000001", "1000002", "1000003"], [6, 9]), "pw")
        assert out.kind == "asks" and "would be dropped" in out.text and not _dropped(page), (out.kind, page.log)

        # nor a must rule broken by two courses added by hand on other days
        e = offer("1000005", "Epsilon", sec("1", "[ 12:30_14:00 ] ر (و)"))
        page = FakePage([a, c, d, e], before=_holding(a, d, e))
        autoregister.cycle(page, _yes(["1000001", "1000003"], [3, 12], prefs={"max_days": 1, "firm": ["max_days"]}), "pw")
        assert not _dropped(page), page.log
    finally:
        restore(keep)


def test_a_lecture_is_never_dropped_because_its_lab_sits_under_another_code():
    keep = sandbox()
    try:
        x = rp.Offer("1000001", "Course Held", 3.0, True, "", {"نظري": (sec("1", "[ 09:30_11:00 ] ح (و)"),),
                                                              "عملي": (sec("1", "[ 14:00_15:00 ] ن (و)", activity="عملي"),)})
        y = offer("1000002", "Course New", sec("1", "[ 11:00_12:30 ] ح (و)"))
        lab = rs.Registered("9000001", "Course Held", 0.0, "1", "عملي", True, rs.parse_slots("[ 12:30_13:30 ] ر (و)"), "r")
        for wanted in (_yes(["1000001", "1000002"], [3, 6]),
                       rp.goal_from_dict({"wants": [{"code": "1000002", "must": True}], "hours": [3, 9], "mode": "improve"})):
            page = FakePage([x, y], before=_holding(x) + [lab])
            out = autoregister.cycle(page, wanted, "pw")
            assert out.kind == "registered" and not _dropped(page), (out.kind, out.text, page.log)   # kept whole, never asked
            assert {"1000001", "1000002", "9000001"} <= {r.code for r in page.rows}, page.rows
    finally:
        restore(keep)


def test_an_approval_covers_exactly_the_drops_it_was_shown():
    """A goal written by hand to swap without asking still asks before a whole course goes; your yes names those courses,
    so one that appears later is asked about again. What you exclude is named already."""
    keep = sandbox()
    try:
        offers, held = _clashing()
        swap = {"wants": [{"code": "1000001", "must": True}], "hours": [3, 6], "mode": "improve", "ask_first": False}
        page = FakePage(offers, before=[held])
        out = autoregister.cycle(page, rp.goal_from_dict(swap), "pw")
        assert out.kind == "asks" and not _dropped(page), (out.kind, page.log)
        approved = autoregister.plan_signature(out.snapshot.plan.best, autoregister.unnamed_drops(out.snapshot))

        more = offer("1000003", "Course Later", sec("1", "[ 09:30_11:00 ] ح (و)"))
        page = FakePage(offers + [more], before=[held] + _holding(more))
        out = autoregister.cycle(page, rp.goal_from_dict(swap), "pw", approved)
        assert out.kind == "asks" and "Course Later would be dropped" in out.text and not _dropped(page), (out.text, page.log)

        page = FakePage(offers, before=[held])
        out = autoregister.cycle(page, rp.goal_from_dict(swap), "pw", approved)
        assert out.kind == "registered" and _dropped(page) == ["1000002"], (out.kind, page.log)
        page = FakePage(offers, before=[held])
        out = autoregister.cycle(page, rp.goal_from_dict({**swap, "exclude": ["1000002"]}), "pw")
        assert out.kind == "registered" and _dropped(page) == ["1000002"], (out.kind, page.log)
    finally:
        restore(keep)


def test_a_yes_to_a_drop_is_used_once():
    """The run goes on watching a full section after it registered. A course you then take back by hand was not part of
    the yes you gave before: it is asked about again."""
    keep = sandbox()
    try:
        offers, held = _clashing()
        full = offer("1000003", "Course Full", sec("1", "[ 14:00_15:30 ] ح (و)", seats=0))
        page = FakePage(offers + [full], before=[held])
        raw = {"until": "2999-01-01T00:00:00"}
        swap = rp.goal_from_dict({"wants": [{"code": "1000001", "must": True}, {"code": "1000003"}], "hours": [3, 9],
                                  "mode": "improve", "ask_first": False})
        rounds = []

        def sleep(_seconds):
            rounds.append(autoregister._read(autoregister.STATE_FILE).get("status"))
            if len(rounds) == 1:                        # it asked: say yes
                autoregister.fileio.write_json_atomic(autoregister.APPROVAL_FILE, {
                    "signature": autoregister._read(autoregister.STATE_FILE)["waiting"]["signature"]})
            elif len(rounds) == 2:                      # it swapped: take the course back by hand
                page.rows = [held]
            else:
                autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
        autoregister.run(page, swap, raw, "pw", lambda *a: None, sleep=sleep)
        assert rounds == ["asks", "registered", "asks"] and _dropped(page) == ["1000002"], (rounds, page.log)
    finally:
        restore(keep)


def test_your_yes_is_for_the_plan_you_saw_and_an_exclude_names_one_course_only():
    from uninotifier.web import register
    keep = sandbox()
    kept = autoregister.armed
    autoregister.armed = lambda raw=None: True
    try:
        autoregister.save_state(status="asks", waiting={"signature": "new", "why": "x", "summary": "s", "grid": []})
        for sent in ({"action": "approve"}, {"action": "approve", "signature": "old"}):
            answer, problem = register.act(sent)
            assert answer is None and problem and not autoregister.APPROVAL_FILE.exists(), sent
        answer, problem = register.act({"action": "approve", "signature": "new"})
        assert not problem and autoregister._read(autoregister.APPROVAL_FILE) == {"signature": "new"}

        a = offer("1000001", "Course Wanted", sec("1", "[ 09:30_11:00 ] ح (و)"))
        b = offer("1000002", "Advanced Web Applications Development", sec("1", "[ 09:30_11:00 ] ح (و)"))
        page = FakePage([a, b], before=_holding(b))
        out = autoregister.cycle(page, rp.goal_from_dict({"wants": [{"code": "1000001", "must": True}], "hours": [3, 6],
                                 "mode": "improve", "exclude": ["Web Applications Development"]}), "pw")
        assert not _dropped(page), (out.kind, page.log)
    finally:
        autoregister.armed = kept
        restore(keep)


def test_a_course_you_hold_that_no_list_shows_is_still_yours_and_nothing_offers_to_change_a_fixed_one():
    """The portal stops listing a course you hold: Your courses showed five of six. It is listed from your schedule. A
    course the app cannot change (locked) offers no Move or Drop in Edit my week, and no section to move it to: the
    server refuses both."""
    from support import app_js
    script = app_js()
    whole = lambda name: re.search(r"function %s\(.*?\n\}\n" % name, script, re.S).group(0)     # noqa: E731
    parts = [re.search(r"const isLab = .*?\n", script).group(0)] + [whole(n) for n in ("regMain", "regHeldHours", "regUnlisted", "regFixed")]
    node = shutil.which("node")
    assert node
    # the schedule may write a course's lab row first: the name is the lecture's, and no order loses its hours
    look = ("{ rows: [{ code: '1000001', name: 'A', hours: 3 }, { code: '0900003', name: 'Gone lab', hours: 0, activity: 'عملي' },"
            " { code: '0900003', name: 'Gone', hours: 3, activity: 'نظري' },"
            " { code: '1000002', portal_code: '0900002', name: 'B', hours: 3, locked: true }] }")
    calls = (f"[regUnlisted({look}, [{{ code: '1000001' }}, {{ code: '1000002' }}]), regUnlisted({{}}, []),"
             f" ['1000002', '0900002', '1000001', '0900003'].map((c) => regFixed({look}, c)),"
             " regHeldHours([{ code: 'x', hours: 3 }, { code: 'x', hours: 0 }, { code: 'y', hours: 2 }]),"
             " regMain([{ name: 'only', activity: 'عملي' }]).map((r) => r.name)]")
    done = subprocess.run([node, "-"], input="\n".join(parts) + f"\nconsole.log(JSON.stringify({calls}));",
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    gone, nothing, fixed, hours, lab_only = json.loads(done.stdout)
    assert gone == [{"code": "0900003", "name": "Gone", "hours": 3, "allowed": True, "sections": [], "unlisted": True}], gone
    assert nothing == [] and fixed == [True, True, False, False], "by the list's code and by the schedule's"
    assert hours == 5 and lab_only == ["only"], (hours, lab_only)
    assert "regUnlisted(look, listed)" in script, "Your courses lists it"
    assert script.count("regHeldHours(") == 3, "the totals and the heading count the same way"
    assert "const usable = (c) => !regFixed(look, c.code)" in script, "the grid draws no times of its sections"
    assert "fixed = regFixed(look, e.code)" in script, "the class sheet"
    assert "if (regFixed(look, c.code) ||" in script, "the free time"


def test_a_lab_row_s_name_is_not_shown_as_the_course_s_other_name():
    """The schedule writes a course's lab as "Name-عملي": shown in brackets after the list's name, the course read twice.
    The other name is the lecture's, and only when it really is another name."""
    from uninotifier.web import register
    lecture, lab = sec("1", "[ 11:00_12:30 ] ح (و) ث (و)"), sec("1", "[ 10:00_12:00 ] خ (و)", "عملي")
    offers = [rp.Offer("1000001", "برمجة البيانات", 3.0, True, "", {"نظري": (lecture,), "عملي": (lab,)})]
    keep = sandbox()
    try:
        for title, expected in (("برمجة البيانات", {}), ("البرمجة القديمة", {"1000001": "البرمجة القديمة"})):
            rows = [rs.Registered("0900001", title + suffix, hours, "1", activity, True, slot.slots, "room")
                    for suffix, hours, activity, slot in (("-عملي", 0.0, "عملي", lab), ("", 3.0, "نظري", lecture))]
            look = {"catalog": regsim.catalog_to_dict(offers), "rows": [register._row_to_dict(r) for r in rows]}
            autoregister.ALIASES_FILE.write_text(json.dumps({"1000001": {"code": "0900001", "name": title}}), encoding="utf-8")
            shown, _held, also = register.listed(look)
            assert [r["code"] for r in shown] == ["1000001", "1000001"] and also == expected, (title, also)
    finally:
        restore(keep)
