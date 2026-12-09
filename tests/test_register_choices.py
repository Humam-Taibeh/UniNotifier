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
from test_registrar import offer, restore, sandbox, sec, support_static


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


def test_a_look_offers_weeks_that_differ_and_says_when_none_reaches_your_hours():
    """Up to five options, the best first, each with other courses (or other days) than the ones before; none short of
    your hours while one reaches them. When even the best is short (a must you set leaves too little), the options say
    so, and the one rule to let go of for a week that reaches your hours is offered (never "take fewer hours"). Holding
    more than you chose is said: nothing you hold is dropped for you."""
    from uninotifier.web import register
    keep = sandbox()
    kept = (register.LOOK_FILE, regdriver.Session)
    register.LOOK_FILE = autoregister.GOAL_FILE.parent / "look.json"
    wants = [{"code": o.code, "name": o.name} for o in _five()]
    try:
        look = _look({"wants": wants, "hours": [12, 12]}, regsim.SimPortal(_five(), hours=(12, 18)))
        sets = [frozenset(o["courses"]) for o in look["options"]]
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
        look = _look({"wants": wants, "hours": [12, 12]}, page)
        assert look["over"] == 15 and look["asked"] == [12, 12], "you hold 15 hours, more than the 12 you chose"
        counted, problem = register._count({"goal": {"wants": wants, "hours": [12, 12]}})
        assert not problem and counted["kept"] is True and counted["fits"] == 0 and counted["best"] == "", \
            "the week you hold, unchanged, is not counted as a week these choices found: the count says it stays"
    finally:
        register.LOOK_FILE, regdriver.Session = kept
        restore(keep)


def test_holding_a_week_still_offers_other_real_weeks_and_ones_that_wait_for_a_closed_section():
    """A week you hold, set to "only add what is missing" with fewer hours than you hold (an old choice): the look used
    to offer only "Same as now". Now it also offers the other weeks the sections really allow (your courses in other
    sections, never fewer hours than you hold), and a week that needs a full or closed section, marked as waiting: say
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
        look = _look({"wants": wants, "hours": [6, 6], "mode": "fill"}, page)
        options = look["options"]
        assert options[0]["same"] is True, "first what the goal itself does: nothing to add, the week stays"
        open_weeks = [o for o in options if not o.get("waits")]
        assert len(open_weeks) == 4, "every week the open sections allow (A and B each in two) is offered, not one"
        assert len({json.dumps(o["new"], sort_keys=True) for o in open_weeks}) == 4, "each one another week"
        assert all(o["hours"] >= 9 for o in options), "never fewer hours than you hold (6 is an old choice)"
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
                     "إنت مسجّل 15 ساعة، أكثر من 12 ساعة اللي اخترتها. ما رح أشيل إشي مسجّله لحالي: شيل مادة من المواد، أو اختار ساعات أكثر.",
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
