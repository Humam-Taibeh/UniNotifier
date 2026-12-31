"""
The app's Register for me page, step by step: what you want, a look at the portal, and one yes. It uses the same code
as the bot's registration helper (autoregister.py, regplanner.py), never a second copy of the rules.

  screen()   what the page shows: your choices, whether it is on, the courses you may take, the last look, a question
  act()      save | look | use | start | stop | approve | practice

Nothing here confirms a schedule. A look only reads the portal; practice plays the helper on a made-up page
(regsim.py) and touches no real file. Only the bot, switched on by you, changes the registration.
"""

import logging
import threading
import time
from dataclasses import replace
from datetime import datetime

from uninotifier import autoregister, failsafe, fileio, notifier, paths, portal, regsim, registration_watch
from uninotifier import regplanner as rp
from uninotifier import regsections as rs

log = logging.getLogger("uninotifier")

LOOK_FILE = paths.DATA / "register_look.json"
MAX_WANTS = 12
PICK_FOR_ME = 8                     # courses the app weighs when it chooses for you (more would take too long to compare)
LOOK_FRESH = 15 * 60                # seconds: a look older than this is not something to register from
OPTIONS = 5                         # weeks offered after a look, each as different from the others as the list allows
WAITING = 2                         # weeks offered beside them that wait for a full or closed section to open
OTHER_BUDGET = 60_000               # nodes for each search of other weeks: a bonus that never keeps a look waiting long
PREF_KEYS = ("earliest", "latest", "max_days", "avoid_days", "prefer_days", "style", "compact", "never_days", "free", "max_gap",
             "avoid_teachers", "firm", "lab_from", "lab_to")
MAX_FREE, MAX_TEACHERS = 6, 10
HISTORY_SHOWN = 15
CARRY_KEPT = 6 * 3600               # seconds: the week you were building stays through looks this long after it was made
FIT_KEEP = 20                      # weeks Schedule lists at most (and "N weeks fit" counts); past it "N or more"
PRETEND = {"wants": [{"code": "1000001", "name": "Course A", "must": True}, {"code": "1000002", "name": "Course B"},
                     {"code": "1000003", "name": "Course C"}, {"code": "1000004", "name": "Course D"}],
           "hours": [12, 18], "mode": "fill", "prefs": {}, "ask_first": True}      # for practice before you chose anything
_state = {"looking": False}
_replan_lock = threading.Lock()     # "looking" ends and a save asks for its options again, never in between


# ---------------------------------------------------------------- what the page shows

def _goal_view(raw: dict) -> dict:
    """The goal as the page edits it: only the fields the page knows."""
    prefs = raw.get("prefs") if isinstance(raw.get("prefs"), dict) else {}
    hours = raw.get("hours") if isinstance(raw.get("hours"), list) and len(raw["hours"]) == 2 else [12, 18]
    # the run of a yes (`follow`) swaps what you hold and asks nothing: that was its own, never the next watch's
    return {"pick_for_me": bool(raw.get("pick_for_me")),
            "ask_first": raw.get("follow") is True or raw.get("ask_first", True) is not False,
            "wants": [{"code": str(w.get("code") or ""), "name": str(w.get("name") or ""), "must": bool(w.get("must"))}
                      for w in raw.get("wants") or [] if isinstance(w, dict)],
            "hours": hours, "mode": "fill", "until": str(raw.get("until") or ""),
            "pinned": bool(raw.get("pins")),
            "prefs": {"earliest": str(prefs.get("earliest") or ""), "latest": str(prefs.get("latest") or ""),
                      "max_days": prefs.get("max_days") or None, "style": prefs.get("style") if prefs.get("style") in ("few", "light") else "", "avoid_days": list(prefs.get("avoid_days") or []),
                      "prefer_days": list(prefs.get("prefer_days") or []), "never_days": list(prefs.get("never_days") or []),
                      "free": [f for f in prefs.get("free") or [] if isinstance(f, dict)], "max_gap": gap if isinstance(gap := prefs.get("max_gap"), int) and not isinstance(gap, bool) else None,
                      "avoid_teachers": list(prefs.get("avoid_teachers") or []), "firm": list(prefs.get("firm") or []),
                      "lab_from": str(prefs.get("lab_from") or ""), "lab_to": str(prefs.get("lab_to") or "")}}


def candidates() -> list:
    """The courses you may register for now, by your study plan, the most important first. A course you have passed, one
    that waits for another you have not passed, and one that needs an approval are not here: you cannot take them."""
    out = []
    try:
        from uninotifier.web import data
        for entry in data.registration_plan().get("entries") or []:
            if entry.get("state") == "open" and not entry.get("approval"):
                out.append({"code": entry["code"], "name": entry.get("name_en") or entry["name_ar"], "name_ar": entry["name_ar"],
                            "hours": entry["hours"], "kind": entry.get("kind")})
    except Exception as e:                                  # no study plan yet: the page says so
        log.info("Register page: the study plan could not be read (%s)", type(e).__name__)
    return out


HELD_BACK = ("senior", "military")      # the university's rules the portal's list does not apply: training, project, military


def held_back() -> dict:
    """{code: the rule's code} of the courses your study plan holds back although the portal lists them as allowed:
    field training and the graduation project before 90 passed hours, military science before the graduation term
    (registration.py). Nothing here may be chosen or watched."""
    try:
        from uninotifier.web import data
        return {e["code"]: e["reason"] for e in data.registration_plan().get("entries") or []
                if e.get("state") == "blocked" and e.get("reason") in HELD_BACK}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:     # a plan of another shape: the portal's word alone
        log.info("Register page: the study plan's rules could not be read (%s)", type(e).__name__)
        return {}


def _with_held(courses: list, rows: list) -> list:
    """The courses you may choose, and after them every course you hold that the study plan's rules would not suggest
    (one whose prerequisite you are retaking beside it): you hold it, so it can be kept in your choices. No list (no
    study plan read yet: nothing is restricted then) stays no list."""
    if not courses:
        return courses
    known = {c["code"] for c in courses}
    for row in rows:
        code = str(row.get("code") or "")
        if code and code not in known:
            known.add(code)
            courses.append({"code": code, "name": str(row.get("name") or code), "name_ar": str(row.get("name") or code),
                            "hours": row.get("hours"), "kind": "held"})
    return courses


LIMITS_KEPT = 14 * 24 * 3600        # seconds: the portal's hour limits from a look stay the term's limits this long


def hours_rule(look: dict | None) -> dict:
    """The hours you may choose for the coming term, by the university's rules (registration.py): 12 to 18 in a regular
    term, 21 in the graduation term; up to 9 in a summer term, 12 only in your last term. Once a recent look read the
    portal's own limits, they win: the portal knows what the rules do not (an excellent CGPA, a warning).
    The term is the study plan's guess (the one after your last transcript term: you may register for another, say the
    First semester while skipping the summer) and the rules cannot see your CGPA, so past their `most` the page only
    warns; `hard` is what is refused: the portal's own most, else the most any term takes (21).
    {"kind": regular | summer, "term": the guessed term's name or "", "least", "most", "hard", "why": the rule that
    stops the next hour up (regular | summer | top | portal | unknown: no study plan and no look), "last"}."""
    from uninotifier import registration
    try:
        from uninotifier.web import data
        plan = data.registration_plan()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        log.info("Register page: the term's hour rules could not be read (%s)", type(e).__name__)
        plan = {}
    known = bool(plan.get("available"))
    summer = known and plan.get("kind") == registration.SUMMER
    last = known and bool(plan.get("graduating"))
    if summer:
        least, most = 3.0, float(registration.SUMMER_TOP if last else registration.SUMMER_HOURS[-1])
    else:
        least = 3.0 if last else float(registration.REGULAR_HOURS[0])
        most = float(registration.REGULAR_TOP if last or not known else registration.REGULAR_HOURS[-1])
    why = ("top" if last else "summer" if summer else "regular") if known else "unknown"
    hard = float(registration.REGULAR_TOP)
    low, high = (list((look or {}).get("limits") or []) + [None, None])[:2]
    try:
        if high is not None and time.time() - float((look or {}).get("at") or 0) <= LIMITS_KEPT:
            most, why = float(high), "portal"
            hard = most
            least = float(low) if low is not None else least
    except (TypeError, ValueError):                 # limits of another shape: the rules alone
        log.info("Register page: the portal's hour limits could not be read")
    return {"kind": registration.SUMMER if summer else registration.REGULAR, "term": str(plan.get("term") or "") if known else "",
            "least": least, "most": most, "hard": hard, "why": why, "last": last}


def hours_problem(hours, rule: dict) -> str:
    """Why the hours of a choice cannot be saved (past the portal's own most, or the most any term takes), or ''.
    Past the rules' most for the guessed term the page warns instead (hours_rule)."""
    try:
        most = float(list(hours)[1])
    except (TypeError, ValueError, IndexError):
        return ""                                   # no hours given: rp.goal_from_dict's default (12-18)
    if most <= rule["hard"]:
        return ""
    if rule["why"] == "portal":
        return f"The portal allows you up to {rule['hard']:g} hours this term."
    return f"A term takes up to {rule['hard']:g} hours."


RUN_ENDS = {"done": "done", "confirm failed": "failed", "stopped after errors": "errors", "deadline reached": "ended"}


def _status(raw: dict, run: dict) -> str:
    """off | waiting (registration is not open) | working | asks (it needs your yes) | done | failed (confirming went
    wrong: it stopped and will not try again) | errors (it stopped after errors) | ended (the watching time is over)"""
    if autoregister.armed(raw):
        status = run.get("status")
        if status is None:              # switched on, before the helper's first round: open or shut, as the watch saw it
            return "working" if registration_watch.summary().get("open") else "waiting"
        return "waiting" if status in ("closed", "unavailable") else "asks" if status == "asks" else "working"
    return RUN_ENDS.get(run.get("status"), "off")


def _passed_hours():
    """The hours you have passed (the Degree plan's figure): some courses need 90 of them. None when not known."""
    try:
        from uninotifier.web import data
        done = data.degree()
        return done["progress"]["passed"] if done.get("available") is not False else None
    except Exception:
        return None


def _names_en(look: dict) -> dict:
    """The English name of each course the look shows, by its portal code, where one is known (Moodle and your
    timetable name the courses you have or had; one still to take has only its Arabic name, shown as it is)."""
    codes = {str(c.get("code")) for key in ("catalog", "courses", "rows") for c in look.get(key) or [] if isinstance(c, dict)}
    if not codes:
        return {}
    try:
        from uninotifier.web import data
        names = data.Names(data._transcript_plan()[0], data._saved_state())
    except Exception as e:
        log.info("Register page: English course names could not be read (%s)", type(e).__name__)
        return {}
    return {code: names.en[code] for code in codes if names.en.get(code)}


def screen() -> dict:
    from uninotifier.bot import portal_flow
    raw = autoregister._read(autoregister.GOAL_FILE)
    run = autoregister._read(autoregister.STATE_FILE)
    look = autoregister._read(LOOK_FILE)
    limits = hours_rule(look)                       # the portal's hour limits stay true whatever you registered since
    if look and _outdated(look):                    # read before the helper changed your week: the page reads it anew
        look = {}
    # what you hold under the course list's codes: the page matches it against the list, the sections and the options
    rows, held, also = listed(look) if look else ([], [], {})
    return {"goal": _goal_view(raw) if raw else None, "status": _status(raw, run), "armed": autoregister.armed(raw),
            "run": {"status": run.get("status"), "at": run.get("at"), "waiting": run.get("waiting")},
            "look": {**{k: _timing(look) if k == "options" else look.get(k)
                        for k in ("at", "state", "text", "options", "help", "missing", "deep", "courses", "catalog", "asked", "over",
                                  "limits")}, "rows": rows, "held": held} if look else None,
            "also_named": also, "held_back": held_back(), "hours_rule": limits,
            "looking": _state["looking"], "busy": portal_flow._portal_lock.locked(),
            "login": portal.credentials() is not None, "courses": _with_held(candidates(), rows),
            "watch": registration_watch.summary(),
            "passed_hours": _passed_hours(), "names_en": _names_en(look) if look else {},
            "practice": [{"id": k, "title": t, "about": a} for k, t, a in regsim.SCENARIOS], "days": list(rs.WEEK),
            "notes": _notes(look, raw) if look and look.get("catalog") else {}, "history": _history(),
            # the week can be edited only from a recent look while the helper is off (what choose and drop accept)
            "editable": not _fresh_look()[1]}


def _timing(look: dict) -> list:
    """The look's options, each one of yours that waits for a seat with `at_once` worked out as the page asks: with the
    rules saved now (they may have changed since the option was made) and the seats of the look."""
    options = list(look.get("options") or [])
    pins = look.get("pins") or []
    if not any(o.get("waits") for o in options if isinstance(o, dict)):
        return options
    try:
        rows = [_row_from_dict(r) for r in look.get("rows") or [] if isinstance(r, dict)]
        held, locked = autoregister._split_held(rows, regsim.catalog_from_dict(look.get("catalog")),
                                                autoregister._read(autoregister.ALIASES_FILE))
    except (ValueError, TypeError, KeyError) as e:
        log.info("Register page: the week you hold could not be read for the timing (%s)", type(e).__name__)
        return options
    return [{**o, "at_once": _at_once(look, held, locked, o, pins[i])}
            if isinstance(o, dict) and o.get("waits") and i < len(pins) else o
            for i, o in enumerate(options)]


def _outdated(look: dict) -> bool:
    """Whether the helper changed your schedule (or may have: a confirm that failed) after this look was read. What it
    lists as held, and every week made from that, is then not yours any more."""
    at = float(look.get("at") or 0)
    return autoregister.changed_at() > at


def _history() -> list:
    """What the helper did, newest first (the last HISTORY_SHOWN lines)."""
    try:
        import json
        lines = json.loads(autoregister.HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in reversed(lines if isinstance(lines, list) else []) if isinstance(x, dict)][:HISTORY_SHOWN]


def _notes(look: dict, raw: dict) -> dict:
    """What each section of the last look would do to the week you hold, read from that look only (nothing is asked of
    the portal): the courses it clashes with, the rules it would break that the week you hold keeps, whether it is a
    lab. Keyed "code|activity|number". Empty when the look cannot be read: the page then shows the sections bare."""
    try:
        offers = regsim.catalog_from_dict(look.get("catalog"))
        rows = [_row_from_dict(r) for r in look.get("rows") or [] if isinstance(r, dict)]
        held, locked = autoregister._split_held(rows, offers, autoregister._read(autoregister.ALIASES_FILE))
        try:
            goal = rp.goal_from_dict(raw) if raw else rp.Goal()
        except (ValueError, TypeError, KeyError):
            goal = rp.Goal()
        base = held + locked
        before = set(rp._measure(base, goal)[4])
        out = {}
        for offer in offers:
            mine = next((p for p in held if p.code == offer.code), None)
            others = [p for p in base if p.code != offer.code and p.also != offer.code]
            for group in offer.activities.values():
                for s in group:
                    alone = rp.Pick(offer.code, offer.name, offer.hours, (s,), "must")
                    kept = tuple(x for x in (mine.sections if mine else ()) if x.activity != s.activity)
                    week = others + [rp.Pick(offer.code, offer.name, offer.hours, kept + (s,), "must")]
                    yours = mine is not None and (s.activity, s.number) in {(x.activity, x.number) for x in mine.sections}
                    firm = "" if yours else rp.firm_reason(goal.prefs, s, rp.has_lecture(offer))
                    out[f"{offer.code}|{s.activity}|{s.number}"] = {
                        "clash": [{"code": p.code, "name": p.name} for p in others if _clash(alone, p)],
                        "firm": firm,                 # a must of yours it breaks: it cannot be chosen
                        # a lab beside its lecture is a part you do not go to: it breaks none of your rules
                        "breaks": [] if rs.is_lab(s.activity) and rp.has_lecture(offer)
                        else [v for v in rp._measure(week, goal)[4] if v not in before],
                        "lab": rs.is_lab(s.activity)}
        return out
    except Exception as e:                                   # a note is a help: never the reason the page fails
        log.info("Register page: the section notes could not be worked out (%s)", type(e).__name__)
        return {}


# ---------------------------------------------------------------- saving the goal

def _clean_goal(sent, hours_checked: bool = True) -> tuple:
    """(the goal as it will be stored, a problem): checked by the same rules the helper uses. `hours_checked` off (the
    live count, a rehearsal): hours past the term's most are not a problem there, the look caps them by the portal's."""
    if not isinstance(sent, dict):
        return None, "Choose your courses first."
    look = autoregister._read(LOOK_FILE)
    allowed = {c["code"]: c for c in _with_held(candidates(), listed(look)[0] if look else [])}
    pick = sent.get("pick_for_me") is True
    if pick:
        if not allowed:
            return None, "I cannot see which courses you may take. Open the Degree plan page first."
        wants = [{"code": c["code"], "name": c["name_ar"], "must": False} for c in list(allowed.values())[:PICK_FOR_ME]]
    else:
        chosen = sent.get("wants")
        if not isinstance(chosen, list) or not chosen:
            return None, "Choose at least one course."
        if len(chosen) > MAX_WANTS:
            return None, f"Choose at most {MAX_WANTS} courses."
        wants = []
        for w in chosen:
            if not isinstance(w, dict) or not (w.get("code") or w.get("name")):
                return None, "A course is missing its name."
            code = str(w.get("code") or "")[:12]
            if allowed and code not in allowed:
                return None, f"{str(w.get('name') or code)[:60]} is not a course you can take now."
            name = allowed[code]["name_ar"] if code in allowed else str(w.get("name") or "")[:120]     # the portal's own words
            wants.append({"code": code, "name": name, "must": bool(w.get("must"))})
    sent_prefs = dict(sent.get("prefs")) if isinstance(sent.get("prefs"), dict) else {}
    for key in ("free", "avoid_teachers", "firm", "never_days", "avoid_days", "prefer_days"):
        if sent_prefs.get(key) is not None and not isinstance(sent_prefs[key], list):
            return None, "That does not work: a list was expected."
    if len(sent_prefs.get("free") or []) > MAX_FREE or len(sent_prefs.get("avoid_teachers") or []) > MAX_TEACHERS:
        return None, f"Keep at most {MAX_FREE} free times and {MAX_TEACHERS} teachers."
    # stored as the helper reads them: a free time is a day and two times, a teacher a short name, each rule once
    if "free" in sent_prefs:
        sent_prefs["free"] = [{k: item.get(k) for k in ("day", "from", "to")} if isinstance(item, dict) else item
                              for item in sent_prefs["free"]]
    if "avoid_teachers" in sent_prefs:
        sent_prefs["avoid_teachers"] = list(dict.fromkeys(str(x).strip()[:80] for x in sent_prefs["avoid_teachers"] if str(x).strip()))
    for key in ("firm", "never_days", "avoid_days", "prefer_days"):
        if key in sent_prefs:
            sent_prefs[key] = list(dict.fromkeys(str(x) for x in sent_prefs[key]))
    skipped = set(sent_prefs.get("avoid_days") or []) | set(sent_prefs.get("never_days") or [])
    if sent_prefs.get("prefer_days") and skipped:            # a day is wanted or skipped, never both (as the page does)
        sent_prefs["prefer_days"] = [d for d in sent_prefs["prefer_days"] if d not in skipped]
    # "fill" always: the page has no choice of swapping what you hold. Only a yes to a week does, and it names what leaves
    keep = {"wants": wants, "pick_for_me": pick, "hours": sent.get("hours"), "mode": "fill",
            "ask_first": sent.get("ask_first") is not False, "substitutes": False,
            "prefs": {k: sent_prefs[k] for k in PREF_KEYS if k in sent_prefs}}            # only what the page knows
    until = str(sent.get("until") or "").strip()
    if until:
        try:
            datetime.fromisoformat(until)
        except ValueError:
            return None, "The end time is not a date and time."
        keep["until"] = until
    prefs = keep["prefs"]
    for key in ("earliest", "latest", "lab_from", "lab_to"):
        if prefs.get(key):
            try:
                rs.parse_clock(prefs[key])
            except (ValueError, TypeError):
                return None, "Write times like 9:30."
    if prefs.get("earliest") and prefs.get("latest") and rs.parse_clock(prefs["earliest"]) >= rs.parse_clock(prefs["latest"]):
        return None, "Pick a first start earlier than the last end."     # no lecture fits in an empty window
    if prefs.get("lab_from") and prefs.get("lab_to") and rs.parse_clock(prefs["lab_from"]) >= rs.parse_clock(prefs["lab_to"]):
        return None, "Pick a first lab start earlier than the last lab end."
    try:
        rp.goal_from_dict(keep)
    except (ValueError, TypeError, KeyError) as e:
        return None, f"That does not work: {e}"
    too_many = hours_problem(keep["hours"], hours_rule(look)) if hours_checked else ""
    if too_many:
        return None, too_many
    return keep, ""


def _store(goal: dict, armed: bool = False) -> None:
    fileio.write_json_atomic(autoregister.GOAL_FILE, {**goal, "armed": armed})


def _save(request: dict) -> tuple:
    if autoregister.armed():
        return None, "It is on now. Turn it off first, then change your choices."
    goal, problem = _clean_goal(request.get("goal"))
    if problem:
        return None, problem
    _store(goal)
    autoregister.STATE_FILE.unlink(missing_ok=True)           # the old run's "Done" is about the old choices
    return screen(), ""


# ---------------------------------------------------------------- looking at the portal

def _words(text: str) -> str:
    return notifier.redact(text)


HELD_WORD = {rs.IN_PERSON: "campus", rs.ACTIVITY: "activity", rs.BLENDED: "blended", rs.ONLINE: "online"}


def _week(picks) -> list:
    """A week as plain entries, one per course per day: what the page draws, for the week you hold and the new one."""
    out = []
    for p in picks:
        for sec in p.sections:
            for slot in sec.slots:
                for day, held in slot.days:
                    out.append({"code": p.code, "name": p.name, "section": sec.number, "day": day, "start": slot.start,
                                "end": slot.end, "held": HELD_WORD.get(held, "campus"), "lab": rs.is_lab(sec.activity)})
    order = {d: i for i, d in enumerate(rs.WEEK)}
    return sorted(out, key=lambda e: (order.get(e["day"], len(order)), e["start"], e["name"]))


def _times(pick) -> dict:
    """Which sections of a course and when they meet: one side of a change."""
    return {"sections": sorted({s.number for s in pick.sections if not rs.is_lab(s.activity)}),
            "labs": sorted({s.number for s in pick.sections if rs.is_lab(s.activity)}),
            "slots": [{"days": [[d, HELD_WORD.get(h, "campus")] for d, h in slot.days], "start": slot.start, "end": slot.end}
                      for s in pick.sections for slot in s.slots]}


def _stats(picks) -> dict:
    days, first, last, _gap, _violations, _span = rp._measure(list(picks), rp.Goal())
    return {"hours": sum(p.hours for p in picks), "days": len(days), "first": first, "last": last}


def _option(held_picks: list, schedule: rp.Schedule, gone: list | None = None) -> dict:
    """One schedule as the page shows it: the week you hold and the new one, each change (a course added, dropped, or
    moved to another section), what it gives up. A locked pick is a course you hold that could not be tied to the
    portal's list: it never changes, so it is never an add, and it is in both weeks, but for the ones `gone`: given up
    for good by this week (_releases), only in the week you hold."""
    gone = list(gone or [])
    held = {p.code: p for p in held_picks}
    mine = {p.code: p for p in schedule.picks if p.kind != "locked"}
    locked = [p for p in schedule.picks if p.kind == "locked"]
    adds = [f"{p.name} (section {', '.join(sorted({s.number for s in p.sections}))})" for c, p in mine.items()
            if c not in held or held[c].key() != p.key()]
    drops = [p.name for c, p in held.items() if c not in mine] + [p.name for p in gone]
    changes = [{"kind": "add", "code": c, "name": p.name, "to": _times(p)} for c, p in mine.items() if c not in held]
    changes += [{"kind": "swap", "code": c, "name": p.name, "from": _times(held[c]), "to": _times(p)}
                for c, p in mine.items() if c in held and held[c].key() != p.key()]
    changes += [{"kind": "drop", "code": c, "name": p.name, "from": _times(p)} for c, p in held.items() if c not in mine]
    changes += [{"kind": "drop", "code": p.code, "name": p.name, "from": _times(p)} for p in gone]
    now = list(held_picks) + locked + gone
    return {"summary": rp.describe(schedule).split("; gives up")[0], "grid": rp.grid(schedule), "hours": schedule.hours,
            "adds": adds, "drops": drops, "gives_up": list(schedule.violations),
            "courses": [p.name for p in schedule.picks],
            "now": _week(now), "new": _week(schedule.picks), "changes": changes, "same": not changes,
            "stats": {"now": _stats(now), "new": _stats(schedule.picks)}}


def _varied(schedules: list, n: int, least: float, musts: frozenset | None = None) -> list:
    """Up to n of the planner's schedules (best first) that each differ from the ones before as much as the list allows:
    other courses first, then other days, then only other sections, so the first options you read are the most
    different ones. The planner's best is always first (what the run would do, a course you made a must in it); the
    others keep at least as many of your must courses as it does, and reach your hours when it does (when even the best is
    short, as many hours as the best: never a smaller copy of it). A week that is only one already offered less a
    course comes last, if at all, unless it breaks fewer of your wishes (the days you asked for: _fewer). With `musts` (the codes of your must courses) they are counted by course: weeks found
    with other goals (_weeks) are scored by them, and a course you hold is a must in one and fixed in another."""
    good = [s for s in schedules if any(p.kind != "locked" for p in s.picks)]
    if not good:
        return []
    best = good[0]
    floor = min(least, best.hours)

    def must(s) -> int:
        return s.score[0] if musts is None else sum(1 for p in s.picks if p.code in musts)
    pool = [best] + [s for s in good[1:] if must(s) >= must(best) and s.hours >= floor]
    codes = [frozenset(p.code for p in s.picks) for s in pool]
    chosen: list = []

    def other(i: int) -> bool:          # not a chosen week's courses less some, unless it breaks fewer of your wishes
        return not any(codes[i] < codes[j] and len(pool[i].violations) >= len(pool[j].violations) for j in chosen)
    for differs in (lambda a, b: codes[a] != codes[b] and other(a), lambda a, b: pool[a].days != pool[b].days and other(a),
                    lambda a, b: True):
        for i in range(len(pool)):
            if len(chosen) < n and i not in chosen and all(differs(i, j) for j in chosen):
                chosen.append(i)
    return [pool[i] for i in chosen]


def _wider(snapshot: autoregister.Snapshot, down: bool = True) -> rp.Goal | None:
    """The goal the other weeks of a look are found with, beside the goal's own: what you hold may move to other
    sections or make way for another course you chose (each option says so, and only the one you pick is done), never
    for fewer hours than you hold, unless you chose fewer hours than you hold (and `down`): then the weeks come down to
    the hours you chose, each saying which courses it drops. None when you hold nothing: the goal's own weeks are every
    way there is."""
    goal = snapshot.goal
    if not snapshot.held:
        return None
    mine = sum(p.hours for p in snapshot.held) + sum(p.hours for p in snapshot.locked)
    low, high = ((goal.hours_min, goal.hours_max) if down and goal.hours_max < mine
                 else (max(goal.hours_min, mine), max(goal.hours_max, mine)))
    most = (list(snapshot.limits) + [None, None])[1]
    if most is not None:
        high = min(high, float(most))
        low = min(low, high)
    return replace(goal, mode="improve", hours_min=low, hours_max=high, substitutes=False)


def _weeks(snapshot: autoregister.Snapshot, closed: bool = False) -> list:
    """The weeks a look may offer, the goal's own first (its best is what a run would do), then the other weeks the
    sections allow (_wider). With `closed`, weeks that may use a section that is full or closed now: never fewer
    hours than you hold (a week that waits keeps all of yours until its seat is there, then makes the one change)."""
    goal = _wider(snapshot, down=not closed)
    weeks = [] if closed else list(snapshot.plan.schedules)
    for g in ([goal] if goal is not None else []) + ([snapshot.goal] if closed and goal is None else []):
        try:
            found = rp.solve(g, snapshot.offers, snapshot.held, keep=autoregister.PLAN_KEEP, locked=snapshot.locked,
                             closed=closed, budget=OTHER_BUDGET).schedules
        except Exception as e:                              # other weeks are a bonus: never the reason a look fails
            failsafe.bug("bot:register-weeks", "Register could not work out the other weeks", e,
                         "The look shows the weeks of your choices only; nothing changed.")
            continue
        seen = {s.signature() for s in weeks}
        weeks += [s for s in found if s.signature() not in seen and (g is snapshot.goal or s.hours >= g.hours_min)]
    return weeks if closed else _fewer(snapshot, weeks)


def _fewer(snapshot: autoregister.Snapshot, weeks: list) -> list:
    """`weeks` sifted for the hours you hold, when the hours you chose start below them (6 to 12 while you hold 12): a
    week that only drops what you hold stays, or is found here level by level down to your least, only if it breaks
    fewer of your wishes than every week with more hours that keeps your musts (the one you hold as it is included),
    and keeps every must you hold itself. So a course you hold is offered to drop only as the way to the days or times
    you asked for, never for nothing and never more of them than that needs, in either mode; a trade for a course of
    your list (improve mode) stays as the planner found it. The planner's best stays first, whatever it is (what a run
    would do). Each week says which courses it drops."""
    goal = snapshot.goal
    mine = sum(p.hours for p in snapshot.held) + sum(p.hours for p in snapshot.locked)
    if not snapshot.held or not weeks or not goal.hours_min < mine <= goal.hours_max:
        return weeks
    musts = _musts(snapshot)
    kept = {p.code for p in snapshot.held if p.code in musts}
    have = {p.code for p in snapshot.held} | {p.code for p in snapshot.locked}

    def keeps(s) -> bool:                                   # every must you hold is still in it
        return kept <= {p.code for p in s.picks}

    def drops_only(s) -> bool:                              # only what you hold, less some: nothing of your list comes
        return s.hours < mine and {p.code for p in s.picks} <= have
    yours = rp._measure(list(snapshot.held) + list(snapshot.locked), goal)[4]      # the week you hold, as it is
    # a week that gives up a must you hold is no measure: the wishes it keeps are not yours to have that way
    fewest = min([len(yours)] + [len(s.violations) for s in weeks if s.hours >= mine and keeps(s)])
    below = [s for s in weeks[1:] if drops_only(s)]
    out = [weeks[0]] + [s for s in weeks[1:] if not drops_only(s)]      # a trade for a course of your list stays
    seen = {s.signature() for s in out}
    cap = mine - 0.5
    while fewest > 0 and cap >= goal.hours_min:
        try:
            found = rp.solve(replace(goal, mode="improve", hours_max=cap, substitutes=False), snapshot.offers,
                             snapshot.held, keep=autoregister.PLAN_KEEP, locked=snapshot.locked, budget=OTHER_BUDGET).schedules
        except Exception as e:                              # other weeks are a bonus: never the reason a look fails
            failsafe.bug("bot:register-weeks", "Register could not work out the weeks with fewer hours", e,
                         "The look shows the weeks at the hours you hold; nothing changed.")
            break
        found = [s for s in found if goal.hours_min <= s.hours <= cap]
        if not found:
            break
        top = max(s.hours for s in found)                   # one level: the most hours under the cap
        level = [s for s in below + found if s.hours == top]
        level = [s for s in level if keeps(s)]
        for s in level:
            if len(s.violations) < fewest and s.signature() not in seen:
                seen.add(s.signature())
                out.append(s)
        fewest = min([fewest] + [len(s.violations) for s in level])
        cap = top - 0.5
    return out


def _exact(s: rp.Schedule, goal: rp.Goal) -> bool:
    """A week that fits your choices exactly: your hours, no wish broken."""
    return not s.violations and goal.hours_min <= s.hours <= goal.hours_max


def _listed(snapshot: autoregister.Snapshot) -> tuple:
    """(the weeks Schedule lists for a look, whether more fit than it lists): the OPTIONS most different ones (_varied:
    the planner's best first), then every other week that fits exactly, the most different first, up to FIT_KEEP in
    all (beside the weeks that wait: _waiting). So the count of weeks that fit (_count) is the number of them you can
    see. The week you hold as it is never goes behind the button: it is no week to change to."""
    goal = snapshot.goal
    now = frozenset(p.key() for p in snapshot.held + snapshot.locked)
    weeks = _weeks(snapshot)
    found = _varied(weeks, len(weeks), goal.hours_min, _musts(snapshot))
    more = [s for s in found[OPTIONS:] if _exact(s, goal) and s.signature() != now]
    return found[:OPTIONS] + more[:max(0, FIT_KEEP - OPTIONS)], len(more) > FIT_KEEP - OPTIONS


def _musts(snapshot: autoregister.Snapshot) -> frozenset:
    """The codes of the courses of the look that you made a must."""
    return frozenset(o.code for o in snapshot.offers if any(w.must and rp._match(o, w) for w in snapshot.goal.wants))


def _rank(s: rp.Schedule, musts: frozenset, least: float) -> tuple:
    """How good a week is, the same whatever goal found it: your musts, your hours, the rules it keeps, fewer days,
    shorter waits."""
    return (sum(1 for p in s.picks if p.code in musts), s.hours >= least, s.hours, -len(s.violations), -len(s.days), -s.gap_minutes)


def _waiting(snapshot: autoregister.Snapshot, shown: list, least: float) -> list:
    """Up to WAITING weeks that need a section full or closed now, not one you hold: say yes and the app keeps
    checking and takes it the moment it opens, your week staying as it is until then (nothing is dropped before: the
    option's `drops_now` is empty). Only a week better than the best one offered now, or with a course none of them
    has (a course that is only closed can be added this way)."""
    mine = sum(p.hours for p in snapshot.held) + sum(p.hours for p in snapshot.locked)
    if snapshot.goal.hours_max < mine:      # you chose to come down: a week that waits keeps all you hold (never fewer)
        return []
    yours = {(p.code, s.activity, s.number) for p in snapshot.held for s in p.sections}
    seen = {s.signature() for s in shown}
    musts = _musts(snapshot)
    top = max((_rank(s, musts, least) for s in shown), default=None)
    courses = {p.code for s in shown for p in s.picks}

    def waits(s) -> bool:
        return any(not sec.usable() and (p.code, sec.activity, sec.number) not in yours
                   for p in s.picks if p.kind != "locked" for sec in p.sections)
    weeks = [s for s in _weeks(snapshot, closed=True) if s.signature() not in seen and waits(s)
             and (top is None or _rank(s, musts, least) > top or {p.code for p in s.picks} - courses)]
    return _varied(weeks, WAITING, least, musts)


def _drops_now(held: list, picks: list, most, yours_alone: bool = False) -> list:
    """The codes of the courses you hold that an option drops as soon as you say yes (the run's `exclude`): each one
    nothing new meets at the time of and that would still fit beside the new week, which the run would otherwise keep.
    Fit under the run's most hours (the more of the hours you hold and the new ones, at most the portal's: _run_goal)
    for a week the app found: any other drop leaves only when what replaces it is yours (the run must let it go for the
    new course, in the same step), so a one-for-one swap never leaves you without either while the new seat is taken
    first. With `yours_alone` (a week you built, each drop one you made yourself) under the portal's most: a drop
    that makes no room for anything is yours at once. The room is not shared out: every course that would fit leaves,
    or the run keeps the last of them. So a week that drops two for one new course drops both as you say yes; if that
    seat is taken before the run, you hold the two fewer (the option and its sheet say what it drops)."""
    hours = sum(p.hours for p in picks)
    now = sum(p.hours for p in held) + sum(p.hours for p in picks if p.kind == "locked")
    high = (float(most) if most is not None else float("inf")) if yours_alone else (
        max(now, hours) if most is None else min(max(now, hours), float(most)))
    room = high - hours
    yours = {(p.code, s.activity, s.number) for p in held for s in p.sections}
    added = [p for p in picks if p.kind != "locked" and any((p.code, s.activity, s.number) not in yours for s in p.sections)]
    kept = {p.code for p in picks}
    return [p.code for p in held if p.code not in kept and not any(_clash(p, a) for a in added) and p.hours <= room]


def _suggestions(snapshot: autoregister.Snapshot, goal: rp.Goal, short: bool = False) -> list:
    """When nothing fits, or (`short`) the best week does not reach the hours you asked for: the single rule that, if
    you let go of it, would give a week (reaching your hours when short), tried one by one. Each says which rule ("key",
    with its value "x") so the page words it in its language; "text" is the same in English."""
    prefs = goal.prefs
    tries = []          # (key, value, the English words, the goal without that rule)
    if prefs.earliest is not None:
        x = rs.clock(prefs.earliest)
        tries.append(("earliest", x, f"let a lecture start before {x}", replace(goal, prefs=replace(prefs, earliest=None))))
    if prefs.latest is not None:
        x = rs.clock(prefs.latest)
        tries.append(("latest", x, f"let a lecture end after {x}", replace(goal, prefs=replace(prefs, latest=None))))
    if prefs.lab_from is not None or prefs.lab_to is not None:
        tries.append(("labs", "", "put a lab outside the times you set",
                      replace(goal, prefs=replace(prefs, lab_from=None, lab_to=None))))
    if prefs.max_days is not None:
        tries.append(("max_days", prefs.max_days, f"come more than {prefs.max_days} days",
                      replace(goal, prefs=replace(prefs, max_days=None))))
    if prefs.max_gap is not None:
        x = rs.clock(prefs.max_gap)
        tries.append(("no_breaks", "", "allow breaks between classes", replace(goal, prefs=replace(prefs, max_gap=None)))
                     if prefs.max_gap == 0 else
                     ("max_gap", x, f"wait longer than {x} between classes", replace(goal, prefs=replace(prefs, max_gap=None))))
    if prefs.avoid_days:
        tries.append(("avoid_days", "", "come on a day you would rather skip", replace(goal, prefs=replace(prefs, avoid_days=()))))
    if prefs.never_days:
        tries.append(("never_days", "", "come on a day you closed", replace(goal, prefs=replace(prefs, never_days=()))))
    if prefs.free:
        tries.append(("free", "", "give up a free time you kept", replace(goal, prefs=replace(prefs, free=()))))
    if goal.hours_min > 3 and not short:                    # short: fewer hours is what you already have
        tries.append(("fewer", "", "take fewer hours", replace(goal, hours_min=3)))
    if goal.pick_for_me is False:
        tries.append(("subs", "", "take other courses when one is full", replace(goal, substitutes=True)))
    out = []
    for key, x, text, variant in tries:
        try:
            plan = rp.solve(variant, snapshot.offers, snapshot.held, locked=snapshot.locked)
        except Exception as e:                              # a suggestion is a bonus: never the reason a look fails
            log.info("Register page: a suggestion could not be tried (%s)", type(e).__name__)
            continue
        if short and (plan.best is None or plan.best.hours < goal.hours_min):
            continue
        if plan.best is not None and any(p.kind != "locked" for p in plan.best.picks):
            out.append({"key": key, "x": x, "hours": plan.best.hours,
                        "text": f"If you {text}, this works: {rp.describe(plan.best).split('; gives up')[0]}",
                        "grid": rp.grid(plan.best)})
    return out


def _releases(snapshot: autoregister.Snapshot) -> list:
    """[(week, the locked Picks it gives up)]: for each course you hold that no list shows, the best week that drops
    it for a course you do not have, keeping your hours and every one of your choices, with seats open now. It cannot be
    put back, so each is offered with that said, one course at a time, and everything else you hold stays as it is."""
    mine = sum(p.hours for p in snapshot.held) + sum(p.hours for p in snapshot.locked)
    if not snapshot.locked or snapshot.goal.hours_max < mine:
        return []
    goal = replace(snapshot.goal, mode="fill", substitutes=False, hours_min=mine)
    have = {p.code for p in snapshot.held}
    out = []
    for course in snapshot.locked:
        if not all(s.slots for s in course.sections):       # its times are unknown: nothing can be said about it
            continue
        # on the list but its sections were not read this time: not gone from the portal, only unread
        if any(o.code == course.also and not o.seen for o in snapshot.offers):
            continue
        # the list shows that section number at other times: yours may only be one the app cannot tie, never given up
        if any((s.number, s.activity) == (mine.number, mine.activity or s.activity) for o in snapshot.offers
               if o.code == course.also for group in o.activities.values() for s in group for mine in course.sections):
            continue
        try:
            plan, gone, _rest = rp.released(goal, snapshot.offers, snapshot.held, snapshot.locked, (course.code,),
                                            budget=OTHER_BUDGET)
        except Exception as e:                              # other weeks are a bonus: never the reason a look fails
            failsafe.bug("bot:register-weeks", "Register could not work out the weeks that drop a course", e,
                         "The look shows the other weeks; nothing changed.")
            break
        best = plan.best
        if best is None or not _exact(best, goal):
            continue
        new = [p for p in best.picks if p.kind != "locked" and p.code not in have]
        # fits beside the course (hours and times): nothing has to be dropped for it
        fits = best.hours + course.hours <= goal.hours_max and not any(_clash(p, course) for p in new)
        if new and not fits:
            out.append((best, gone))
    return out


def _choices(snapshot: autoregister.Snapshot, waiting: bool = False) -> dict:
    """What a look offers for your choices: the options (each with its pins), the rule to let go of when nothing fits,
    the hours asked, what you hold past them, the courses missing. `waiting`: changes you staged on the portal and did
    not confirm, nothing is offered on top of them."""
    least = snapshot.goal.hours_min
    # the first OPTIONS shown, every other week that fits exactly (`more`) behind one button: "16 weeks fit" lists 16
    weeks = [] if waiting else _listed(snapshot)[0]
    most = (list(snapshot.limits) + [None, None])[1]
    # a course an option drops leaves as you say yes (else the run would keep it: the hours you hold are allowed while
    # a seat waits), unless it makes way for something new: then it leaves in the same step
    now = [(s, {**_option(snapshot.held, s), "drops_now": _drops_now(snapshot.held, list(s.picks), most),
                **({"asked": least} if s.hours < least else {}), **({"more": True} if i >= OPTIONS else {})})
           for i, s in enumerate(weeks)]
    # a week to wait for keeps all you hold until its seat is yours: a course it drops leaves in that same step. Shown
    # after the first options, before the ones behind the button, so the numbers read in the order of the screen
    waits = [(s, {**_option(snapshot.held, s), "waits": True, "drops_now": [],
                  **({"asked": least} if s.hours < least else {})}) for s in ([] if waiting else _waiting(snapshot, weeks, least))]
    # a week that gives up a course for good is listed with the first ones, never behind the button
    drops = [(s, {**_option(snapshot.held, s, gone), "drops_now": [], "gone": [p.name for p in gone],
                  "release": [p.code for p in gone]}) for s, gone in ([] if waiting else _releases(snapshot))]
    options = now[:OPTIONS] + drops + waits + now[OPTIONS:]
    options = [(s, {**o, "key": _key(_pins(s.picks), o.get("release"))}) for s, o in options]
    short = bool(weeks) and weeks[0].hours < least      # even the best week you can take now has fewer hours than asked
    mine = sum(p.hours for p in snapshot.held) + sum(p.hours for p in snapshot.locked)
    # a course you hold under an older name (tied by name, or paired by you) is never "missing": you have it
    rows = {r.code for r in snapshot.rows}
    yours = {k for k, v in autoregister._read(autoregister.ALIASES_FILE).items() if isinstance(v, dict) and v.get("code") in rows}
    yours |= {p.also for p in snapshot.locked if p.also}
    have = {w.name or w.code for w in snapshot.goal.wants if w.code in yours}
    return {"options": [o for _, o in options], "pins": [_pins(s.picks) for s, _ in options],
            "help": [] if waiting or (weeks and not short) else _suggestions(snapshot, snapshot.goal, short),
            "asked": [least, snapshot.goal.hours_max],
            # in fill mode the options that come down to your hours drop a course only if you say yes to one
            "over": mine if snapshot.goal.mode == "fill" and mine > snapshot.goal.hours_max else None,
            "missing": [{"want": m.want, "reason": _words(m.reason)} for m in snapshot.plan.missing if m.want not in have]}


def _courses_of(snapshot: autoregister.Snapshot) -> list:
    """The courses of the portal's list as a look keeps them."""
    read = {o.code: o for o in snapshot.offers}
    return [{"code": c.code, "name": c.name, "hours": c.hours, "college": c.college, "allowed": c.allowed,
             "reason": "" if c.allowed else _words(c.status), "done": c.done, "taken": c.taken,
             # a course that opens its parts inside its row has sections once they were read; "unreadable" is such a
             # course whose parts were not read (not asked in this look, or the portal did not show them)
             "has_sections": c.has_sections or bool(read.get(c.code) and read[c.code].activities),
             "unreadable": autoregister.opens_inside(c) and not (read.get(c.code) and read[c.code].activities)}
            for c in snapshot.courses]


def _from_look(look: dict, goal: rp.Goal) -> autoregister.Snapshot:
    """The look's snapshot made again with other choices, from what it read (nothing is asked of the portal): the
    goal within the portal's hours, as autoregister.gather does. A course the look listed with no sections (the
    catalog keeps only the ones with sections) comes back as an offer without any, as gather reads it: never in a week,
    and the notes still say it has no sections yet (not that the portal does not offer it)."""
    offers = regsim.catalog_from_dict(look.get("catalog"))
    codes = {o.code for o in offers}
    for c in look.get("courses") or []:
        code = str(c.get("code") or "") if isinstance(c, dict) else ""
        if code and not c.get("has_sections") and code not in codes:
            codes.add(code)
            offers.append(rp.Offer(code, str(c.get("name", "")), float(c.get("hours") or 0), bool(c.get("allowed")),
                                   "" if c.get("allowed") else str(c.get("reason", "")), seen=not c.get("unreadable")))
    rows = [_row_from_dict(r) for r in look.get("rows") or [] if isinstance(r, dict)]
    held, locked = autoregister._split_held(rows, offers, autoregister._read(autoregister.ALIASES_FILE))
    least, most = (list(look.get("limits") or []) + [None, None])[:2]
    if most is not None:
        goal = replace(goal, hours_max=min(goal.hours_max, float(most)))
        goal = replace(goal, hours_min=min(goal.hours_min, goal.hours_max))
    counted = look.get("counted")
    counted = float(counted) if isinstance(counted, (int, float)) and not isinstance(counted, bool) else None
    mine = sum(p.hours for p in held + locked)
    goal = replace(goal, portal_extra=autoregister.extra_hours(counted, mine))      # said in words: the look's limits already took it off
    plan = rp.solve(replace(goal, substitutes=False), offers, held, keep=autoregister.PLAN_KEEP, locked=locked, explain=True)
    notes = autoregister.total_note(counted, mine)
    return autoregister.Snapshot(offers, rows, held, locked, plan, goal, notes, [], (least, most), counted)


def _replan() -> None:
    """Your choices were saved: the options of the last look are worked out again with them at once (the seats it
    read), so a day you closed or the hours you changed show in Schedule without reading the portal again. The week
    you were building stays. Nothing when no look shows options. Saved while the portal is read (the
    page reads it by itself every few minutes while registration is open): that look, which began with the choices
    before, works its options out with these as it ends (`replan`), and the page waits for that."""
    with _replan_lock:
        if _state["looking"]:
            _state["replan"] = True
            return
    _replan_now()


def _replan_now() -> None:
    # any look that shows options, however old (the count of weeks reads it too): to register from one, the yes
    # still asks for a recent look (_fresh_look), so an old one is only ever shown
    look = autoregister._read(LOOK_FILE)
    if autoregister.armed() or not look or look.get("state") not in ("would", "same") or not look.get("catalog"):
        return
    try:
        goal = _wishes()
    except autoregister.GoalError:                      # no choices saved yet: the look's options stand
        return
    try:
        before = dict(look)
        _rechoose(look, goal)
        look.pop("draft", None)
        _carry(look, before)
        fileio.write_json_atomic(LOOK_FILE, look)
    except Exception as e:                              # the saved choices count: the options stay as they were
        failsafe.bug("bot:register-replan", "Register could not work out the options again", e,
                     "Your choices are saved; The next read of the portal shows the options made with them.")


def _rechoose(look: dict, goal: rp.Goal) -> None:
    """A look's options, notes and state worked out again with other choices, from what it read."""
    look.update(_choices(_from_look(look, goal)))
    look["state"] = "would" if any(not o.get("same") for o in look["options"]) else "same"


def _saved_since(result: dict) -> None:
    """Choices saved while this look read the portal: its options are worked out with them before it is shown."""
    if not _state.pop("replan", False) or result.get("state") not in ("would", "same"):
        return
    try:
        _rechoose(result, _wishes())
    except autoregister.GoalError:
        return
    except Exception as e:                              # the look stands with the options of the choices it began with
        failsafe.bug("bot:register-replan", "Register could not work out the options again", e,
                     "Your choices are saved; The next read of the portal shows the options made with them.")


def _look_thread(goal: rp.Goal, lock, deep: bool = False) -> None:
    from uninotifier import regdriver
    result: dict = {"at": time.time()}
    held = [True]

    def let_go() -> None:           # the portal is free once its page is closed: the weeks are worked out without it
        if held[0]:
            held[0] = False
            lock.release()
    try:
        with regdriver.Session(armed=False) as driver:
            outcome = autoregister.cycle(driver, goal, None, deep=deep)
        let_go()
        snapshot = outcome.snapshot
        result.update(state=outcome.kind, text=_words(outcome.text))
        if snapshot is not None:
            # changes you staged on the portal and did not confirm: nothing is offered on top of them until they are
            # confirmed or thrown away there (the courses and sections are still shown)
            result.update(
                **_choices(snapshot, outcome.kind == "unconfirmed"),
                catalog=regsim.catalog_to_dict([o for o in snapshot.offers if o.activities]), deep=deep,
                courses=_courses_of(snapshot),
                rows=[_row_to_dict(r) for r in snapshot.rows], limits=list(snapshot.limits), counted=snapshot.counted,
                held=[{"code": r.code, "section": r.section, "activity": r.activity} for r in snapshot.rows])
    except Exception as e:
        log.exception("Register page: the look at the portal failed")
        failsafe.bug("bot:register-look", "The registration look failed", e, "Try the look again; nothing was changed.")
        result.update(state="error", text=_words(f"The portal did not answer ({type(e).__name__}). Try again in a minute."))
    finally:
        try:
            _saved_since(result)                            # choices saved while it read: its options follow them
            _carry(result)                                  # the week you were building, whatever this look found
            fileio.write_json_atomic(LOOK_FILE, result)
        finally:
            let_go()
            _look_ends()


def _look_ends() -> None:
    """The look is written: choices saved meanwhile (after _saved_since) are worked out from it before it counts as
    ended, so the page, which waits while it is looking, shows their options and nothing writes the look in between."""
    while True:
        with _replan_lock:
            if not _state.pop("replan", False):
                _state["looking"] = False
                return
        try:
            _replan_now()
        except Exception as e:                              # never a look that stays "looking" for ever
            failsafe.bug("bot:register-replan", "Register could not work out the options again", e,
                         "Your choices are saved; The next read of the portal shows the options made with them.")


def _rows_key(rows) -> list:
    """What you hold, in any order the portal lists it."""
    return sorted((str(r.get("code")), str(r.get("activity")), str(r.get("section"))) for r in rows or [] if isinstance(r, dict))


def _carry(result: dict, old: dict | None = None) -> None:
    """The week you were building (Courses, Edit my week) stays through a new look, the page's own every few minutes
    included: made again from the new look's seats and checks, at the top of its options. It goes only when a section
    of it is no longer listed, what you hold changed on the portal since (the week was built on top of it), or the week
    can no longer be made (the hours, a rule you made a must): never changed. A look that shows no options (closed,
    not confirmed, an error) keeps it aside (`carry`) for the next one."""
    try:
        old = autoregister._read(LOOK_FILE) if old is None else old       # the look before this one
        kept = old.get("carry") if isinstance(old.get("carry"), dict) else None
        mine = next((o for o in old.get("options") or [] if isinstance(o, dict) and o.get("custom")), None)
        if kept is None and isinstance(old.get("draft"), list) and old["draft"] and mine is not None:
            kept = {"draft": old["draft"], "held": old.get("held"), "label": str(mine.get("label") or ""),
                    "choice": mine.get("choice") if isinstance(mine.get("choice"), dict) else {}, "at": old.get("at")}
        if kept is None or time.time() - float(kept.get("at") or 0) > CARRY_KEPT:     # a week built long ago is not yours now
            return
        if result.get("state") not in ("would", "same"):
            result["carry"] = kept
            return
        draft = kept.get("draft") or []
        if _rows_key(result.get("held")) != _rows_key(kept.get("held")):
            log.info("Register page: what you hold changed since you built your week; it was let go")
            return
        offers = regsim.catalog_from_dict(result.get("catalog"))
        held, locked, week = _base({**result, "draft": draft}, offers, True)
        built = {p.code: len(p.sections) for p in week if p.kind != "locked"}
        if any(p.code in built or p.also in built for p in locked):       # a course of it is now one the app cannot read
            log.info("Register page: a course of the week you were building cannot be read now; it was let go")
            return
        if len(built) != len(draft) or any(built.get(item.get("code")) != len(item.get("sections") or []) for item in draft):
            log.info("Register page: the week you were building is not on the new look; it was let go")
            return
        problem = _custom(result, held, locked, week, str(kept.get("label") or ""), kept.get("choice") or {})
        if problem:
            log.info("Register page: the week you were building cannot be made now (%s); it was let go", problem)
    except Exception as e:                              # your week is a help on top of the look: never the reason it fails
        failsafe.bug("bot:register-carry", "Register could not keep the week you were building", e,
                     "The new look shows its own options; choose your sections again.")


def _row_to_dict(row: rs.Registered) -> dict:
    return {"code": row.code, "name": row.name, "hours": row.hours, "section": row.section, "activity": row.activity,
            "confirmed": row.confirmed, "room": row.room,
            "time": " ".join(f"[ {sl.start // 60:02d}:{sl.start % 60:02d}_{sl.end // 60:02d}:{sl.end % 60:02d} ] "
                             + " ".join(f"{regsim._letter(d)} ({h})" for d, h in sl.days) for sl in row.slots)}


def _row_from_dict(item: dict) -> rs.Registered:
    return rs.Registered(str(item["code"]), str(item["name"]), float(item["hours"]), str(item["section"]), str(item["activity"]),
                         bool(item.get("confirmed", True)), rs.parse_slots(item.get("time", "")), str(item.get("room", "")))


def listed(look: dict) -> tuple:
    """(rows, held, also) of a look, each course you hold under the code and name of the portal's course list (the
    study plan's): the schedule the portal shows names some courses by an older code and title, so a course you hold
    would otherwise look like one you do not. Tied as the helper ties them (autoregister._tie: the code, the name, else
    the same section at the same times). A row nothing ties stays as the portal wrote it; one that changed keeps
    portal_code and portal_name. also: {list code: the schedule's other name} where the two names differ. A course the
    app cannot change from here (`locked`: its section is not on the list) is still shown under the list's code when
    it is that course (by name or a face learned), so it is never offered as one you could take; and one you paired
    with a course of your study plan yourself (pair, autoregister.PAIRS_FILE) is shown under the plan's code
    (`paired`). A locked row whose number the list gives to another section has no section in `held`, so that section
    is not shown as yours. Reads the look only and never fails: the rows as they were when the look cannot be read."""
    raw = [r for r in look.get("rows") or [] if isinstance(r, dict)]
    locked_as: dict = {}
    on_list, numbered = [False] * len(raw), set()
    try:
        offers = regsim.catalog_from_dict(look.get("catalog"))
        aliases = autoregister._read(autoregister.ALIASES_FILE)
        parsed = [_row_from_dict(r) for r in raw]
        tied = [autoregister._tie(r, offers, aliases) for r in parsed]
        ties, on_list = [o for o, _ in tied], [s is not None for _, s in tied]
        # a course is renamed only as the helper holds it whole: one it keeps under the portal's code (a part that does
        # not tie, a row without times) stays under that code on every row, so it is never split in two
        held_picks, locked_picks = autoregister._split_held(parsed, offers, aliases)
        whole, kept = {p.code for p in held_picks}, {p.code for p in locked_picks}
        ties = [o if o is not None and o.code in whole and r.code not in kept else None for r, o in zip(parsed, ties)]
        names = {o.code: o.name for o in offers}
        numbered = {(o.code, s.activity, s.number) for o in offers for group in o.activities.values() for s in group}
        pairs = autoregister._read(autoregister.PAIRS_FILE)
        for p in locked_picks:              # all of the course's rows together, under one code: never split in two
            if p.also:
                paired = isinstance(pairs.get(p.also), dict) and pairs[p.also].get("code") == p.code
                locked_as[p.code] = (p.also, names.get(p.also, p.name), paired)
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        log.info("Register page: the courses you hold could not be tied to the course list (%s)", type(e).__name__)
        ties = [None] * len(raw)
    rows, held, also = [], [], {}
    lectured = {r.get("code") for r in raw if not rs.is_lab(r.get("activity"))}
    for row, offer, found in zip(raw, ties, on_list):
        shown = dict(row)
        other = str(row.get("name") or "")
        # a lab's row carries the course's name with the part after it: never its other name, when a lecture row says it
        part = rs.is_lab(row.get("activity")) and row.get("code") in lectured
        if offer is None and row.get("code") in locked_as:
            code, name, paired = locked_as[row.get("code")]
            shown.update(code=code, name=name, portal_code=row.get("code"), portal_name=other, locked=True,
                         **({"paired": True} if paired else {}))
            if other and not part and rp.norm(name) != rp.norm(other):
                also[code] = other
        elif offer is not None and offer.code != row.get("code"):
            shown.update(code=offer.code, name=offer.name, portal_code=row.get("code"), portal_name=other)
            if other and not part and rp.norm(offer.name) != rp.norm(other):    # brackets only under another code
                also[offer.code] = other
        rows.append(shown)
        section = shown.get("section")
        if shown.get("locked") and not found and any(
                (code, number) == (shown.get("code"), section) and shown.get("activity") in ("", None, activity)
                for code, activity, number in numbered):
            section = ""                                    # the list's section of this number is another one
        held.append({"code": shown.get("code"), "section": section, "activity": shown.get("activity")})
    return rows, held, also


def _look(request: dict) -> tuple:
    from uninotifier.bot import portal_flow
    if autoregister.armed():
        return None, "It is on: it looks at the portal by itself."
    if portal.credentials() is None:
        return None, "The portal user name and password are not set up."
    if "goal" in request:
        saved, problem = _save(request)
        if problem:
            return None, problem
    try:
        goal = _wishes()
    except autoregister.GoalError as e:
        picked, problem = _clean_goal({"pick_for_me": True})        # nothing saved yet: look at every course you may take (nothing is saved)
        if problem:
            return None, f"Choose your courses first ({e})."
        goal = rp.goal_from_dict(picked)
    if not portal_flow._portal_lock.acquire(blocking=False):
        return None, "The portal is busy with something else. Try again in a minute."
    _state["looking"] = True
    try:
        threading.Thread(target=_look_thread, args=(goal, portal_flow._portal_lock, request.get("deep") is True),
                         name="register-look", daemon=True).start()
    except Exception:
        _state["looking"] = False
        portal_flow._portal_lock.release()
        raise
    return screen(), ""


# ---------------------------------------------------------------- switching it on and off

def _enable_setting() -> str:
    """AUTO_REGISTER=true in .env, as the switch in Settings does. "" when done, else why not."""
    import os
    from uninotifier import setup
    from uninotifier.bot import settings_flow
    if autoregister.enabled():
        return ""
    try:
        with settings_flow._write_lock:
            setup.write_env({"AUTO_REGISTER": "true"})
    except (setup.SetupError, OSError):
        return "The settings file could not be saved: nothing was changed."
    os.environ["AUTO_REGISTER"] = "true"
    log.info("Settings: AUTO_REGISTER turned on")
    return ""


def set_enabled(on: bool) -> str:
    """The Auto-register switch in Settings. Off also stops a run that is going on and disarms the goal, so nothing keeps
    watching the portal once you switched it off. "" when done, else why not."""
    import os
    from uninotifier import setup
    from uninotifier.bot import settings_flow
    if on:
        return _enable_setting()
    raw = autoregister._read(autoregister.GOAL_FILE)
    if raw.get("armed"):
        autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
        raw["armed"] = False
        fileio.write_json_atomic(autoregister.GOAL_FILE, raw)
    try:
        with settings_flow._write_lock:
            setup.write_env({"AUTO_REGISTER": "false"})
    except (setup.SetupError, OSError):
        return "The settings file could not be saved: nothing was changed."
    os.environ["AUTO_REGISTER"] = "false"
    log.info("Settings: AUTO_REGISTER turned off")
    return ""


def _switch_on(goal: dict) -> tuple:
    from uninotifier.bot import portal_flow
    if portal.credentials() is None:
        return None, "The portal user name and password are not set up."
    # a run you turned off sees its stop only when it wakes (up to POLL_GAP): armed again before then, it would carry
    # on with the old choice and switch this one off when it ends. The run holds the portal and removes the stop file
    # as it ends, so both together mean it is still there.
    if autoregister.STOP_FILE.exists() and portal_flow._portal_lock.locked():
        return None, "The last run is still stopping. Try again in half a minute."
    problem = _enable_setting()
    if problem:
        return None, problem
    autoregister.STOP_FILE.unlink(missing_ok=True)
    autoregister.APPROVAL_FILE.unlink(missing_ok=True)
    autoregister.STATE_FILE.unlink(missing_ok=True)       # the last run's end (and its question) is not about this one
    _store(goal, armed=True)
    log.info("Register page: auto-register was switched on")
    autoregister.remember("started", f"until {goal.get('until') or 'the default time'}")
    return screen(), ""


def _start(request: dict) -> tuple:
    if "goal" in request:
        saved, problem = _save(request)
        if problem:
            return None, problem
    try:
        autoregister.load_goal()
    except autoregister.GoalError as e:
        return None, f"Choose your courses first ({e})."
    raw = autoregister._read(autoregister.GOAL_FILE)
    raw.pop("armed", None)
    raw.pop("release", None)                # a yes to drop a course for good is that run's alone
    return _switch_on(raw)


WATCH_HOURS = (8, 24, 72, 168)      # how long "Watch" may keep trying: 8 hours, a day, three days, a week


def _use(request: dict) -> tuple:
    """Register exactly one of the options of the last look (the sections it showed, nothing else)."""
    look = autoregister._read(LOOK_FILE)
    number = request.get("option")
    if autoregister.armed():
        return None, "It is on already."
    if _state["looking"]:                             # the options are being read anew: the number may name another one
        return None, "I am reading the portal again: try in a moment."
    if not look or look.get("state") not in ("would", "same") or time.time() - float(look.get("at") or 0) > LOOK_FRESH:
        return None, "That is from an old read of the portal: open Register again and it is read anew."
    if _outdated(look):
        return None, "Your schedule changed since this was read: open Register again and it is read anew."
    if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number < len(look.get("pins") or []):
        return None, "That option is not known."
    pins = look["pins"][number]
    option = look["options"][number]
    # the page names the option it showed: a look since then may have put another one at that place
    if "key" in request and request["key"] != _key(pins, option.get("release")):
        return None, "The options changed with a new look at the portal: check the one you want and say yes again."
    if option.get("short") is not None:
        return None, f"The portal asks for at least {float(option['short']):g} hours: add a course first."
    if option.get("release") and request.get("gone") is not True:
        return None, f"That drops {', '.join(option.get('gone') or [])} for good: say yes to that first."
    watch = request.get("hours", autoregister.DEFAULT_HOURS)
    if watch not in WATCH_HOURS:
        return None, "That length of time is not known."
    goal = {**_run_goal(look, option, pins), "until": datetime.fromtimestamp(time.time() + watch * 3600).isoformat(timespec="seconds")}
    try:
        rp.goal_from_dict(goal)
    except (ValueError, TypeError, KeyError) as e:
        return None, f"That does not work: {e}"
    return _switch_on(goal)


def _run_goal(look: dict, option: dict, pins: dict) -> dict:
    """The goal the helper runs with once you say yes to an option: exactly its sections, nothing else."""
    saved = autoregister._read(autoregister.GOAL_FILE)
    now = ((option.get("stats") or {}).get("now") or {}).get("hours", option["hours"])
    # a course you hold that the option leaves out stays only as it is until it leaves (`stay`): never moved to another
    # of its sections, which would keep it (and its hours) where the option shows it dropped
    try:
        rows = [_row_from_dict(r) for r in look.get("rows") or [] if isinstance(r, dict)]
        held, _locked = autoregister._split_held(rows, regsim.catalog_from_dict(look.get("catalog")),
                                                 autoregister._read(autoregister.ALIASES_FILE))
    except (KeyError, TypeError, ValueError) as e:          # a look of another shape: the run decides alone
        log.info("Register page: what you hold could not be read from the look (%s)", type(e).__name__)
        held = []
    # every course of the option is a must, so the run takes the option and not your week as it is; while one of its
    # seats cannot be had yet, only the courses you hold are (`follow`, regplanner._followed)
    return {"wants": [{"code": code, "name": name, "must": True} for (code, name) in
                      ((c, next((x["name"] for x in look.get("catalog") or [] if x["code"] == c), c)) for c in pins)],
            # between the hours you hold and the new ones: while a full section waits, the week you hold stays possible,
            # so nothing is dropped before the seat is really there. Holding nothing, the new hours (0 is not a goal).
            "hours": [min(now, option["hours"]) or option["hours"], max(now, option["hours"])], "mode": "improve",
            "substitutes": False,
            "ask_first": False, "prefs": saved.get("prefs") if isinstance(saved.get("prefs"), dict) else {},
            "pins": pins, "stay": sorted(p.code for p in held if p.code not in pins), "pick_for_me": False,
            # the week as it is once all of its seats can be had; until then what you hold stays possible as a whole
            "follow": True,
            # a course you dropped with nothing new at its time leaves at once; one a new section replaces stays until
            # that section is yours
            "exclude": [str(c) for c in option.get("drops_now") or []],
            "release": [str(c) for c in option.get("release") or []]}


def _at_once(look: dict, held: list, locked: list, option: dict, pins: dict) -> list | None:
    """Which changes of an option that waits for a seat the helper makes in its first round, as soon as you say yes (a
    plain drop, an open seat), as indexes into its changes: the same chooser and goal the run uses, on what the look
    saw. None when it cannot be worked out (the page then says nothing about it)."""
    try:
        goal = rp.goal_from_dict(_run_goal(look, option, pins))
        most = (list(look.get("limits") or []) + [None, None])[1]
        if most is not None:                                  # as the run reads the page's limits (autoregister.gather)
            goal = replace(goal, hours_max=min(goal.hours_max, float(most)))
            goal = replace(goal, hours_min=min(goal.hours_min, goal.hours_max))
        plan = rp.solve(goal, regsim.catalog_from_dict(look.get("catalog")), held, locked=locked)
    except Exception as e:                                    # a help on the page: never the reason it fails
        failsafe.bug("bot:register-timing", "Register could not work out what happens at once", e,
                     "The option is shown without its Now marks and says only that part of it may wait; nothing changed.")
        return None
    first = _option(held, plan.best)["changes"] if plan.best is not None else []
    return [i for i, change in enumerate(option["changes"]) if change in first]


def _fresh_look() -> tuple:
    """(the last look, a problem): only a look that is recent and could be registered from."""
    look = autoregister._read(LOOK_FILE)
    if autoregister.armed():
        return None, "It is on: stop it first to change your choice."
    if not look or look.get("state") not in ("would", "same") or time.time() - float(look.get("at") or 0) > LOOK_FRESH:
        return None, "That is from an old read of the portal: open Register again and it is read anew."
    if _outdated(look):
        return None, "Your schedule changed since this was read: open Register again and it is read anew."
    return look, ""


def _look_to_change() -> tuple:
    """(the last look, a problem) for a change of your week: not while the portal is read again, whose look would be
    saved over the change (or bring back a week you threw away)."""
    if _state["looking"]:
        return None, "I am reading the portal again: try in a moment."
    return _fresh_look()


def _base(look: dict, offers: list, keep: bool) -> tuple:
    """(held, locked, the week you are editing): what you hold, or with `keep` the draft you are building (the courses
    and sections of your choice so far, each section read again from the look, so nothing the look did not show)."""
    rows = [_row_from_dict(r) for r in look.get("rows") or [] if isinstance(r, dict)]
    held, locked = autoregister._split_held(rows, offers, autoregister._read(autoregister.ALIASES_FILE))
    draft = look.get("draft") if keep else None
    if not isinstance(draft, list):
        return held, locked, held + list(locked)
    week = list(locked)
    for item in draft:
        offer = next((o for o in offers if o.code == item.get("code")), None)
        mine = next((p for p in held if p.code == item.get("code")), None)
        if offer is None:
            continue
        sections = tuple(s for want in item.get("sections") or [] for group in offer.activities.values() for s in group
                         if s.activity == want.get("activity") and s.number == want.get("number"))
        if sections:
            week.append(rp.Pick(offer.code, offer.name, mine.hours if mine else offer.hours, sections, "held" if mine else "must"))
    return held, locked, week


def _finish(look: dict, held: list, locked: list, picks: list, label: str, choice: dict) -> tuple:
    """Check the week you built against the portal's hour limits and make it the option of your choice (with the draft
    kept, so the next change builds on it)."""
    problem = _custom(look, held, locked, picks, label, choice)
    if problem:
        return None, problem
    fileio.write_json_atomic(LOOK_FILE, look)
    return screen(), ""


def _custom(look: dict, held: list, locked: list, picks: list, label: str, choice: dict) -> str:
    """Make the week you built the first option of `look` (changed in place, not saved), or say why it cannot be. A
    week that is the one you hold is no option: your choice is thrown away."""
    hours = sum(p.hours for p in picks)
    least, most = (list(look.get("limits") or []) + [None, None])[:2]
    if most is not None and hours > float(most):
        return f"That would be {hours:g} hours; the portal allows up to {float(most):g}."
    # under the portal's least hours (and under what you hold): kept as a step of your week, but it cannot be
    # registered until a course is added (the page says so and its button is off; `use` refuses it)
    short = float(least) if least is not None and hours < float(least) and hours < sum(p.hours for p in held) + sum(p.hours for p in locked) else None
    goal = _saved_goal()
    measured = rp._measure(picks, goal)
    days, first, last, gap, violations, _span = measured
    holding: dict = {}
    for p in held:
        holding.setdefault(p.code, set()).update((s.activity, s.number) for s in p.sections)
    if rp._breaks_firm(goal.prefs, measured, picks, holding):      # the run would refuse it and end doing nothing
        why = (f"you would come {len(days)} days, more than {goal.prefs.max_days}"
               if "max_days" in goal.prefs.firm and goal.prefs.max_days is not None and len(days) > goal.prefs.max_days
               else next((v for v in violations if " wait, more than " in v or "no breaks" in v), "the longest wait"))
        return f"That week breaks a rule you made a must ({why}). Change it in My choices first."
    schedule = rp.Schedule(tuple(picks), hours, (), violations, days, first, last, gap)
    yours = {(p.code, s.activity, s.number) for p in held for s in p.sections}
    new = [s for p in picks if p.kind != "locked" for s in p.sections if (p.code, s.activity, s.number) not in yours]
    waits = not all(s.usable() for s in new)
    option = {**_option(held, schedule), "custom": True, "waits": waits, "label": label,
              "choice": choice, "drops_now": _drops_now(held, picks, most, yours_alone=True), "short": short, "key": _key(_pins(picks))}
    if option["same"]:
        _drop_custom(look)
        return ""
    options, all_pins = list(look.get("options") or []), list(look.get("pins") or [])
    others = [i for i, o in enumerate(options) if not o.get("custom")]
    look["options"] = [option] + [options[i] for i in others if i < len(all_pins)]
    look["pins"] = [_pins(picks)] + [all_pins[i] for i in others if i < len(all_pins)]
    look["draft"] = [{"code": p.code, "sections": [{"activity": s.activity, "number": s.number} for s in p.sections]}
                     for p in picks if p.kind != "locked"]
    look["state"] = "would"
    return ""


def _key(pins: dict, release: list | None = None) -> str:
    """An option's sections, and the courses it drops for good, as one short text: what you said yes to is what is
    registered, even when a new look has put other options at its place in the list since the page showed it."""
    return "; ".join([f"{code}={','.join(parts)}" for code, parts in sorted(pins.items())]
                     + [f"-{code}" for code in sorted(release or [])])


def _saved_goal() -> rp.Goal:
    """Your saved choices (their rules), or none."""
    try:
        return _wishes()
    except autoregister.GoalError:
        return rp.Goal()


def _wishes() -> rp.Goal:
    """Your saved choices, for a look: the goal on file without what only the run of a yes carries (`stay`, `follow`,
    `release`), which stays there after the run stops. A look shows the weeks for your wishes, not what an ended run was
    told to keep. Raises GoalError like autoregister.load_goal."""
    goal, raw = autoregister.load_goal()
    if goal.follow:                 # the run of a yes: its sections, what it drops and its swapping were its own
        goal = replace(goal, pins={}, exclude=[], mode="fill", ask_first=True)
    return replace(goal, stay=(), follow=False, release=())


def _clear(look: dict) -> tuple:
    """Throw your choice away: the options of the look stay, the week you were building goes."""
    _drop_custom(look)
    fileio.write_json_atomic(LOOK_FILE, look)
    return screen(), ""


def _drop_custom(look: dict) -> None:
    options, all_pins = list(look.get("options") or []), list(look.get("pins") or [])
    others = [i for i, o in enumerate(options) if not o.get("custom")]
    look["options"] = [options[i] for i in others if i < len(all_pins)]
    look["pins"] = [all_pins[i] for i in others if i < len(all_pins)]
    look.pop("draft", None)
    if look.get("state") == "would" and not look["options"]:
        look["state"] = "same"


def _count(request: dict) -> tuple:
    """How many weeks the choices on the page (not saved yet) allow with what the last look saw: a live count while you
    change them. Only the look is read; nothing is asked of the portal and nothing is saved."""
    look = autoregister._read(LOOK_FILE)
    if not look or not look.get("catalog"):
        return {"fits": None}, ""
    sent, problem = _clean_goal(request.get("goal"), hours_checked=False)
    if problem:
        return None, problem
    # the weeks a look offers for these choices (_weeks: your courses in other sections, weeks that come down to fewer
    # hours than you hold), never the week you hold as it is: that one is what stays
    snapshot = _from_look(look, rp.goal_from_dict(sent))
    goal = snapshot.goal
    now = frozenset(p.key() for p in snapshot.held + snapshot.locked)
    # the very weeks Schedule lists once these choices are saved (_choices), so "16 weeks fit" shows 16 there
    listed, capped = _listed(snapshot)
    found = [s for s in listed if s.signature() != now and any(p.kind != "locked" for p in s.picks)]
    exact = [s for s in found if _exact(s, goal)]
    # "N or more" only when more fit than Schedule lists (a count that never reaches `most` is said as it is)
    return {"fits": len(exact), "close": len(found) - len(exact), "most": len(exact) if capped and exact else FIT_KEEP + 1,
            "at": look.get("at"),
            "kept": bool(now) and not found, "best": rp.describe(found[0]) if found else ""}, ""


def _choose(request: dict) -> tuple:
    """Make one section of the last look your choice, as an option you can then register (or, when it is full or
    closed, watch until it opens). With `keep` it is added to the week you are building, so several changes make one
    option. Everything is checked here from what the look saw: nothing is asked of the portal."""
    look, problem = _look_to_change()
    if problem:
        return None, problem
    code, number, activity = request.get("code"), request.get("section"), request.get("activity")
    if not all(isinstance(x, str) for x in (code, number)) or not isinstance(activity, (str, type(None))):
        return None, "That section is not known."
    offers = regsim.catalog_from_dict(look.get("catalog"))
    offer = next((o for o in offers if o.code == code), None)
    found = [s for group in (offer.activities.values() if offer else []) for s in group
             if s.number == number and (activity is None or s.activity == activity)]
    if len(found) != 1:
        return None, "That section is not known."
    section = found[0]
    held, locked, week = _base(look, offers, request.get("keep") is True)
    mine = next((p for p in week if p.code == code and p.kind != "locked"), None)
    if mine is None and any(code in (p.code, p.also) for p in locked):
        return None, f"You hold {offer.name}, but the app could not read all of it: change it on the portal."
    if mine is not None and any(s.number == number and s.activity == section.activity for s in mine.sections):
        return None, "You already have this section."
    if mine is None and not offer.allowed and not any(p.code == code for p in held):
        return None, f"The portal does not let you take {offer.name}: {look_reason(look, code)}"
    rule = held_back().get(code) if mine is None and not any(p.code == code for p in held) else None
    if rule:
        return None, (f"{offer.name} waits for your graduation term." if rule == "military"
                      else f"{offer.name} waits until you have passed 90 hours, with the department head's approval.")
    breaks = rp.firm_reason(_saved_goal().prefs, section, rp.has_lecture(offer))
    if breaks and not any(p.code == code and (section.activity, section.number) in {(s.activity, s.number) for s in p.sections}
                          for p in held):
        return None, f"Section {number} breaks a rule you made a must ({breaks}). Change it in My choices first."
    kept = [s for s in (mine.sections if mine else ()) if s.activity != section.activity]
    if mine is None and len(offer.activities) > 1:                   # a new course in two parts: the other part is chosen too
        kept, problem = _other_parts(offer, section, [p for p in week if p.code != code], _saved_goal().prefs)
        if problem:
            return None, problem
    hold = next((p for p in held if p.code == code), None)
    chosen = rp.Pick(code, offer.name, hold.hours if hold else offer.hours, tuple(kept) + (section,), "must")
    picks = [p for p in week if p.code != code] + [chosen]
    picks, problem = _settle(request.get("resolve"), picks, chosen, offers)
    if problem:
        return None, problem
    clashing = [p for p in picks if p is not chosen and _clash(chosen, p)]
    if clashing:
        if any(p.kind == "locked" for p in clashing):
            return None, f"It clashes with {next(p.name for p in clashing if p.kind == 'locked')}, which cannot be changed from here."
        return {**screen(), "clash": {"code": code, "section": number, "activity": section.activity, "name": offer.name,
                                       "full": not section.usable(),
                                       "with": [_clash_choices(p, picks, offers) for p in clashing]}}, ""
    return _finish(look, held, locked, picks, f"{offer.name}, section {section.number}",
                   {"code": code, "name": offer.name, "section": number})


def _drop(request: dict) -> tuple:
    """Take a course out of the week (the one you hold, or with `keep` the week you are building): an option that drops
    it, nothing else. A course the app could not read whole is never dropped from here."""
    look, problem = _look_to_change()
    if problem:
        return None, problem
    code = request.get("code")
    if not isinstance(code, str):
        return None, "That course is not known."
    offers = regsim.catalog_from_dict(look.get("catalog"))
    held, locked, week = _base(look, offers, request.get("keep") is True)
    if any(code in (p.code, p.also) for p in locked):
        return None, "The app could not read all of that course: drop it on the portal."
    gone = next((p for p in week if p.code == code), None)
    if gone is None:
        return None, "That course is not in your week."
    picks = [p for p in week if p is not gone]
    return _finish(look, held, locked, picks, f"Drop {gone.name}", {"code": code, "name": gone.name, "drop": True})


def _pins(picks) -> dict:
    """The exact sections of an option, each part by itself ("activity|number"): what registering it may take."""
    return {p.code: sorted(f"{s.activity}|{s.number}" for s in p.sections) for p in picks if p.kind != "locked"}


def _other_parts(offer: rp.Offer, section: rs.Section, others: list, prefs: rp.Prefs | None = None) -> tuple:
    """The other parts of a course in two parts (its lab for a lecture, or the other way round), one section each, that
    clash with nothing you hold nor with the section you chose and keep the rules you made a must: an open one with
    the most seats first, else a full one that fits (the option then waits for its seat). (sections, problem)"""
    prefs = prefs or rp.Prefs()
    taken = [section]
    for activity, group in sorted(offer.activities.items()):
        if activity == section.activity:
            continue
        busy = [sl for p in others for sl in p.slots()] + [sl for s in taken for sl in s.slots]
        fits = [s for s in group if s.slots and not any(rs.overlaps(a, b) for a in s.slots for b in busy)]
        fits.sort(key=lambda s: (not s.usable(), -(s.seats if s.seats is not None else 0), s.number))
        part = "lab" if rs.is_lab(activity) else "lecture"
        if not fits:
            return None, f"No {part} section of {offer.name} fits with section {section.number} and the courses you hold."
        kept = [s for s in fits if not rp.firm_reason(prefs, s, rp.has_lecture(offer))]
        if not kept:
            return None, (f"Every {part} section of {offer.name} that fits breaks a rule you made a must "
                          f"({rp.firm_reason(prefs, fits[0], rp.has_lecture(offer))}).")
        fits = kept
        taken.append(fits[0])
    return taken[1:], ""


def _clash(a: rp.Pick, b: rp.Pick) -> bool:
    return any(rs.overlaps(x, y) for x in a.slots() for y in b.slots())


def _clash_choices(other: rp.Pick, picks: list, offers: list) -> dict:
    """A course that clashes with the section you chose: what you may do with it. Drop it, or move it to one of its own
    sections that is open and fits everything else (a course in two parts is only dropped: move it on the portal)."""
    offer = next((o for o in offers if o.code == other.code), None)
    moves = []
    if offer is not None and len(offer.activities) == 1:
        rest = [p for p in picks if p is not other]
        for sec in next(iter(offer.activities.values())):
            if sec.usable() and all(sec.number != s.number for s in other.sections):
                moved = replace(other, sections=(sec,))
                if not any(_clash(moved, p) for p in rest):
                    moves.append({"section": sec.number, "seats": sec.seats, "teacher": sec.teacher,
                                  "slots": _times(moved)["slots"]})
    return {"code": other.code, "name": other.name, "hours": other.hours, "now": _times(other), "moves": moves}


def _settle(resolve, picks: list, chosen: rp.Pick, offers: list) -> tuple:
    """Apply what you answered about the courses that clash: [{"code", "do": "drop"}] or [{"code", "do": "move",
    "section"}]. Only a course you hold that clashes with your choice can be dropped or moved, and only to an open section
    of its own; anything else is refused. (picks, problem)"""
    if resolve is None:
        return picks, ""
    if not isinstance(resolve, list) or len(resolve) > 6:
        return picks, "That answer is not known."
    for answer in resolve:
        if not isinstance(answer, dict) or not isinstance(answer.get("code"), str) or answer.get("do") not in ("drop", "move"):
            return picks, "That answer is not known."
        other = next((p for p in picks if p.code == answer["code"] and p is not chosen and p.kind != "locked"), None)
        if other is None or not _clash(chosen, other):
            return picks, "That course does not clash with your choice."
        if answer["do"] == "drop":
            picks = [p for p in picks if p is not other]
            continue
        move = next((m for m in _clash_choices(other, picks, offers)["moves"] if m["section"] == answer.get("section")), None)
        if move is None:
            return picks, f"That section of {other.name} cannot be taken now."
        offer = next(o for o in offers if o.code == other.code)
        sec = next(s for s in next(iter(offer.activities.values())) if s.number == move["section"])
        picks = [replace(p, sections=(sec,)) if p is other else p for p in picks]
    return picks, ""


def look_reason(look: dict, code: str) -> str:
    course = next((c for c in look.get("courses") or [] if c.get("code") == code), None)
    return (course or {}).get("reason") or "it is not open to you."


def _stop() -> tuple:
    autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
    raw = autoregister._read(autoregister.GOAL_FILE)
    if raw:
        raw["armed"] = False
        fileio.write_json_atomic(autoregister.GOAL_FILE, raw)
    return screen(), ""


def _approve(request: dict) -> tuple:
    waiting = (autoregister._read(autoregister.STATE_FILE).get("waiting") or {})
    if not autoregister.armed() or not waiting.get("signature"):
        return None, "There is nothing waiting for your yes."
    if request.get("signature") != waiting["signature"]:   # the run may have changed its plan since the page drew it
        return None, "The plan changed since you saw it: look at it again and say yes."
    fileio.write_json_atomic(autoregister.APPROVAL_FILE, {"signature": waiting["signature"]})
    log.info("Register page: a schedule was approved")
    return screen(), ""


def _practice(request: dict) -> tuple:
    from uninotifier.bot import portal_flow
    if autoregister.armed() or portal_flow._portal_lock.locked():
        return None, "Not while it is on or the portal is being read. Try again in a minute."
    sent = request.get("goal")
    if sent is None:
        sent = autoregister._read(autoregister.GOAL_FILE)
    goal, problem = _clean_goal(sent, hours_checked=False)
    if problem:                                      # nothing chosen yet (or no study plan): practise with made-up courses
        goal = dict(PRETEND)
    catalog = None
    if request.get("real") is True:
        catalog = autoregister._read(LOOK_FILE).get("catalog") or None
        if not catalog:
            return None, "Open Register while registration is open first: then I can practise on what the portal showed."
    try:
        return regsim.rehearse(goal, str(request.get("scenario") or ""), catalog), ""
    except ValueError as e:
        return None, str(e)


def _pair(request: dict) -> tuple:
    """A course you hold that the portal's schedule names by an older code and title that nothing ties to your study
    plan (no section of it on the course list, another name): you say which course of the plan it is, and it counts as
    that one (Degree plan, Register, the helper never adding it a second time beside it). Kept in its own file
    (autoregister.PAIRS_FILE), never with the faces the helper ties sections by: the course stays as you hold it, never
    moved or dropped because of a pair. `plan` None takes your pair back (also once the course is gone from the look).
    Only a course you hold that nothing ties yet, only a plan course still to take with the same hours that you do not
    hold already, and never one paired with another course."""
    look = autoregister._read(LOOK_FILE)
    code, plan_code = request.get("code"), request.get("plan")
    if not isinstance(code, str) or not (plan_code is None or isinstance(plan_code, str)):
        return None, "That course is not known."
    pairs = autoregister._read(autoregister.PAIRS_FILE)
    mine = [k for k, v in pairs.items() if isinstance(v, dict) and v.get("code") == code]
    if plan_code is None:
        for k in mine:
            pairs.pop(k)
        fileio.write_json_atomic(autoregister.PAIRS_FILE, pairs)
        log.info("Register page: a pair of course names you made was taken back")
        _replan()                                   # the course is "missing" again in a recent look's notes
        return screen(), ""
    row = next((r for r in look.get("rows") or [] if isinstance(r, dict) and r.get("code") == code), None)
    if row is None:
        return None, "That is not a course you hold."
    from uninotifier.web import data
    plan = data._transcript_plan()[0] or {}
    course = next((c for cat in plan.get("categories") or [] for c in cat.get("courses") or []
                   if isinstance(c, dict) and str(c.get("code")) == plan_code), None)
    if course is None or course.get("status") in ("passed", "exempt", "in_progress"):
        return None, "That is not a course of your plan still to take."
    if float(course.get("hours") or 0) != float(row.get("hours") or -1):
        return None, "That course has other hours: it cannot be the same course."
    other = pairs.get(plan_code)
    if isinstance(other, dict) and other.get("code") not in (None, code):
        return None, "That course of your plan is already tied to another course you hold."
    aliases = autoregister._read(autoregister.ALIASES_FILE)
    offers, held_row = regsim.catalog_from_dict(look.get("catalog")), _row_from_dict(row)
    if autoregister._tie(held_row, offers, aliases)[0] is not None or autoregister._course_of(held_row, offers, aliases):
        return None, "The app already knows which course that is."
    if any(r.get("code") == plan_code and r.get("portal_code", r.get("code")) != code for r in listed(look)[0]):
        return None, "You hold that course already."
    for k in mine:
        pairs.pop(k)
    pairs[plan_code] = {"code": code, "name": str(row.get("name") or "")}
    fileio.write_json_atomic(autoregister.PAIRS_FILE, pairs)
    log.info("Register page: a course you hold was paired with a course of your study plan")
    _replan()                                       # a recent look's options and notes know it at once
    return screen(), ""


def act(request: dict) -> tuple:
    """(answer, problem)"""
    action = request.get("action")
    if action == "save":
        answer, problem = _save(request)
        if problem:
            return answer, problem
        _replan()                                   # Schedule shows the options of the choices just saved
        return screen(), ""
    if action == "look":
        return _look(request)
    if action == "use":
        return _use(request)
    if action == "choose":
        return _choose(request)
    if action == "drop":
        return _drop(request)
    if action == "count":
        return _count(request)
    if action == "clear":
        look, problem = _look_to_change()
        return (None, problem) if problem else _clear(look)
    if action == "start":
        return _start(request)
    if action == "stop":
        return _stop()
    if action == "approve":
        return _approve(request)
    if action == "practice":
        return _practice(request)
    if action == "pair":
        return _pair(request)
    return None, "Unknown action."


# ---------------------------------------------------------------- a friend's registration, read only (Look up a friend)

GUEST_COURSES = 6                   # courses whose sections are read for a friend: each one is a few clicks on the portal


def guest_look(page, context, results: dict) -> dict:
    """What a friend's registration page shows, read on the page already signed in as them: what they hold, and the
    schedules their study plan and the open sections allow. The driver is a guest one: it never signs in by itself and
    can never add, drop or confirm anything. Pressing the portal's own 'start' is the only click that is not a read."""
    from uninotifier import regdriver
    from uninotifier.web import data
    record = results.get("transcript")
    from uninotifier.portal_pages import plan_of
    plan, ahead = plan_of(record.data or {}) if record is not None else (None, {})
    semesters = ((record.data or {}).get("semesters") or []) if record is not None else []
    driver = regdriver.Driver(page, context, armed=False, guest=True)
    status = driver.open()
    if status.startswith("closed"):
        return {"state": "closed"}
    if status != "ready":
        return {"state": "unavailable"}
    rows = driver.schedule()
    held = [{"name": r.name, "hours": r.hours, "section": r.section, "confirmed": r.confirmed} for r in rows]
    advice = data.registration_of(plan, semesters, data.Names(plan, data._saved_state()))
    entries = [e for e in advice.get("entries") or [] if e.get("state") == "open" and not e.get("approval") and e["code"] not in ahead][:GUEST_COURSES]
    options, why = [], {} if advice.get("available", True) else {"no_plan": True}
    if entries:
        goal = rp.Goal(wants=[rp.Want(e["code"], e["name_ar"], False, []) for e in entries], hours_min=12, hours_max=18,
                       mode="fill", ask_first=False)
        try:
            snapshot = autoregister.gather(driver, goal, keep=autoregister.PLAN_KEEP)
            options = [_option(snapshot.held, s) for s in _varied(snapshot.plan.schedules, OPTIONS, goal.hours_min)]
        except Exception as e:                  # what they hold was read already: it still shows
            log.exception("Register page: a friend's open sections could not be read")
            failsafe.bug("bot:web-guest-sections", "A friend's open sections could not be read", e,
                         "Their record and what they registered still show.")
            why = {"options_failed": True}
    return {"state": "ready", "held": held, "options": options, **why,
            "courses": [{"name_en": e.get("name_en"), "name_ar": e["name_ar"], "hours": e["hours"]} for e in entries]}
