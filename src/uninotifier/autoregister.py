"""
Register the schedule you chose, by itself — off unless you switch it on (AUTO_REGISTER=true in .env), never part of
the bot's routine, and never touching assignments, quizzes or anything else: only the registration page.

What you give it is a goal (data/register_goal.json, see regplanner.py): the courses you want best first, the hours,
the days and times you can live with, and whether it may swap what you already hold ("improve") or only add around it
("fill", the default). What it does, as long as the goal is armed and until its deadline:

  1. waits for registration to open (the page says it is closed until then) in ONE signed-in browser, so it does not
     sign in over and over and throw you out of the portal on your phone
  2. reads the courses and the sections of the ones you want (and of a few others only when it has to substitute)
  3. asks the chooser (regplanner.py) for the best schedule from what is open right now
  4. makes the changes in the portal's own order (drop, then add), checks the staged schedule equals the plan,
     confirms with the portal password, reads the schedule back and checks every course shows as confirmed
  5. keeps looking for a better one while a section you wanted is closed: when it opens, it swaps (improve mode only);
     a wanted course that is gone is replaced by another the portal allows, in the portal's order
  6. tells you what it did, once, with the week as a table, and what it could not do and why

It stops by itself when the plan is the ideal one, at the deadline, after repeated errors, or when
data/register_stop exists. While it runs, do not sign in to the portal yourself: one account, one session.

A course the portal shows under another code and name than the list (it happens) is learned the first time it is
added (data/register_aliases.json) and matched by that from then on. If something does not look right in the staged
schedule it throws the staging away and confirms nothing: a half-made schedule is never confirmed.
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field, replace
from datetime import datetime

from uninotifier import envcheck, failsafe, fileio, httpctx, maintenance, notifier, paths
from uninotifier import regplanner as rp
from uninotifier import regsections as rs
from uninotifier.regdriver import PortalSilent, RegistrationRefused

log = logging.getLogger("uninotifier")

GOAL_FILE = paths.DATA / "register_goal.json"
STATE_FILE = paths.DATA / "register_state.json"
ALIASES_FILE = paths.DATA / "register_aliases.json"
# a course you hold under an older name that nothing ties to the list, paired by you with a course of your study plan:
# {plan code: {"code": the schedule's code, "name": its name}}. Kept apart from the faces above on purpose: a pair only
# says which course it is (held, never added beside it), never which section, so the helper never changes it
PAIRS_FILE = paths.DATA / "register_pairs.json"
STOP_FILE = paths.DATA / "register_stop"
HISTORY_FILE = paths.DATA / "register_history.json"       # what the helper did, newest last (HISTORY_KEEP entries)
HISTORY_KEEP = 40
APPROVAL_FILE = paths.DATA / "register_approved.json"     # {"signature": ...}: the schedule you said yes to
POLL_GAP = 30                 # seconds between two looks while it waits for registration or for a closed section
DEFAULT_HOURS = 8             # how long an armed goal keeps trying when it has no "until"
MAX_ERRORS = 5                # in a row, then it stops and says so (the portal not answering is not one)
BLIND_AFTER = 180             # the page not read for this long: you are told, once, that the helper cannot see it
SIGN_IN_GAP = 5 * 60          # after a sign-in that did not finish: a password was sent, so never in quick turns
SIGN_IN_TRIES = 12            # that many in a row with no reason shown: it stops (a refusal worded another way)


class GoalError(Exception):
    """The goal file cannot be used; the message says why."""


def enabled() -> bool:
    """AUTO_REGISTER=true in .env (off by default)."""
    return envcheck.value("AUTO_REGISTER").lower() == "true"


# ---------------------------------------------------------------- the files

def _read(path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_goal() -> tuple:
    """(Goal, raw dict) from data/register_goal.json. Raises GoalError when there is none or it is not usable."""
    raw = _read(GOAL_FILE)
    if not raw:
        raise GoalError(f"no goal: write {GOAL_FILE.name} in the data folder")
    try:
        goal = rp.goal_from_dict(raw)
    except (ValueError, TypeError, KeyError) as e:
        raise GoalError(f"the goal cannot be used: {e}") from e
    if not goal.wants:
        raise GoalError("the goal lists no courses")
    aliases = _read(ALIASES_FILE)
    for want in goal.wants:                                  # the faces the portal showed this course under before
        face = aliases.get(want.code)
        if isinstance(face, dict) and face not in want.aliases:
            want.aliases.append(face)
    return goal, raw


def armed(raw: dict | None = None) -> bool:
    """The goal says armed AND the setting is on: both, so a leftover goal file alone never registers anything."""
    raw = _read(GOAL_FILE) if raw is None else raw
    return enabled() and bool(raw.get("armed"))


def deadline(raw: dict, now: float) -> float:
    try:
        return datetime.fromisoformat(str(raw["until"])).timestamp()
    except (KeyError, ValueError, TypeError):
        return now + DEFAULT_HOURS * 3600


def save_state(note: str = "", **fields) -> None:
    """The run's state now; a new status is also kept in the history (with `note`, a line about it)."""
    state = _read(STATE_FILE)
    if "status" in fields and (fields["status"] != state.get("status") or note):
        remember(str(fields["status"]), note)
    state.update(fields, at=time.time())
    fileio.write_json_atomic(STATE_FILE, state)


def remember(kind: str, note: str = "") -> None:
    """One line of the history the app shows (What I did): when, what, and a short note. Never a password: the notes
    are schedules and the portal's words, passed through the log's redaction."""
    try:
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        history = []
    history = history if isinstance(history, list) else []
    history.append({"at": time.time(), "kind": kind[:40], "note": notifier.redact(note)[:300]})
    kept = history[-HISTORY_KEEP:]
    changed = _last_change(history)
    if changed is not None and changed not in kept:       # a long watch never pushes out when your week last changed
        kept = [changed] + kept[1:]
    fileio.write_json_atomic(HISTORY_FILE, kept)


def _last_change(history: list) -> dict | None:
    return next((x for x in reversed(history) if isinstance(x, dict) and x.get("kind") in ("registered", "confirm failed")), None)


def changed_at() -> float:
    """When the helper last changed your schedule (or may have: a confirm that failed). 0 when it never did."""
    try:
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        line = _last_change(history) if isinstance(history, list) else None
        return float(line.get("at") or 0) if line else 0.0
    except (OSError, ValueError, TypeError):
        return 0.0


def learn(offer_code: str, row: rs.Registered) -> None:
    """The portal showed `offer_code` in the schedule as `row`: remember that face (data/register_aliases.json)."""
    aliases = _read(ALIASES_FILE)
    aliases[offer_code] = {"code": row.code, "name": row.name}
    fileio.write_json_atomic(ALIASES_FILE, aliases)


# ---------------------------------------------------------------- reading the page into a snapshot

@dataclass
class Snapshot:
    offers: list
    rows: list                                   # the schedule table as it is
    held: list                                   # Picks of what you hold that is a course of the list
    locked: list                                 # Picks of what you hold that no course of the list could be tied to
    plan: rp.Plan
    goal: rp.Goal                                # with the hours the page allows
    notes: list = field(default_factory=list)
    courses: list = field(default_factory=list)  # every course the page lists, as CourseRows
    limits: tuple = (None, None)                 # (least, most) hours the page allows
    counted: float | None = None                 # the hours the page itself adds up under its schedule table
    released: list = field(default_factory=list)  # locked Picks this plan gives up (a yes to it: goal.release)


def _offer(row: rs.CourseRow, sections: list, seen: bool = True) -> rp.Offer:
    activities: dict = {}
    for section in sections:
        activities.setdefault(section.activity or "-", []).append(section)
    return rp.Offer(row.code, row.name, row.hours, row.allowed, "" if row.allowed else row.status,
                    {k: tuple(v) for k, v in activities.items()}, seen)


def opens_inside(row: rs.CourseRow) -> bool:
    """A course the list shows only as a note ('more than one activity') with no sections button: the portal opens its
    parts inside its row (the lecture and the lab each have their own button there)."""
    return row.multi_activity and not row.has_sections


def _counted(driver) -> float | None:
    """The page's own total, when the driver can say (a note, never a reason to fail a look)."""
    try:
        total = getattr(driver, "total", None)
        return total() if callable(total) else None
    except Exception as e:
        failsafe.bug("register:total", "The registration page's own total could not be read", e,
                     "The look goes on with the hours of your courses, without the portal's count.")
        return None


def extra_hours(counted: float | None, mine: float) -> float:
    """The hours the portal counts beyond your courses (0 when it counts the same or says nothing)."""
    return counted - mine if counted is not None and counted > mine + 0.01 else 0.0


def total_note(counted: float | None, mine: float) -> list:
    """[the note] when the portal adds up more hours than the courses do (a lab it lists again with hours of its own),
    else []. The portal's count decides what it accepts, so it may refuse a course where the hours here allow it."""
    if counted is None or counted <= mine + 0.01:
        return []
    return [f"The portal counts {counted:g} hours in your schedule table, but your courses add up to {mine:g}: a lab it "
            "lists with hours of its own is counted again. Its own count decides what it accepts, so a new course is "
            "planned against it: it counts here too."]


def _by_code(courses: list) -> list:
    """One row per course code, the one with the sections button when there are two."""
    best: dict = {}
    for c in courses:
        if c.code not in best or (c.has_sections and not best[c.code].has_sections):
            best[c.code] = c
    return list(best.values())


def _as_section(row: rs.Registered) -> rs.Section:
    return rs.Section(row.section, row.slots, row.room, "", row.activity, True, None, "held")


def _tie(row: rs.Registered, offers: list, aliases: dict) -> tuple:
    """(offer, its section) the schedule row stands for: by the code or the name the portal gave it (or learned),
    else by the section itself: the same number at the same times in the same room is the same section, whatever
    the course is now called. A list course numbers its own sections, so a row under another code is its section of
    that number only at the same times too; a row whose course is known that way is never another course's."""
    for offer in offers:
        if offer.code == row.code or aliases.get(offer.code, {}).get("code") == row.code \
                or rp.same_course(row.code, row.name, offer.code, offer.name):
            for found in offer.activities.values():
                for section in found:
                    if section.number == row.section and (not row.activity or section.activity == row.activity) \
                            and (offer.code == row.code or section.slots == row.slots):
                        return offer, section
    if row.slots and not _course_of(row, offers, aliases):
        for offer in offers:
            for found in offer.activities.values():
                for section in found:
                    if section.number == row.section and section.slots == row.slots \
                            and (not row.room or not section.room or section.room.replace(" ", "") == row.room.replace(" ", "")):
                        return offer, section
    return None, None


def _course_of(row: rs.Registered, offers: list, aliases: dict) -> str:
    """The code of the course of the list a schedule row is, by its code, a face learned before or its name; "" when
    none is."""
    return next((o.code for o in offers if o.code == row.code or aliases.get(o.code, {}).get("code") == row.code
                 or rp.same_course(row.code, row.name, o.code, o.name)), "")


def paired_with(code: str, pairs: dict | None = None) -> str:
    """The course of your study plan you said a schedule row's code stands for (PAIRS_FILE), "" when none."""
    pairs = _read(PAIRS_FILE) if pairs is None else pairs
    return next((k for k, v in pairs.items() if isinstance(v, dict) and v.get("code") == code), "")


def _learn_ties(rows: list, offers: list, aliases: dict) -> None:
    """A row under a code no course of the list has, that only ONE section of the list can be (the same number, times,
    room and hours: a room on both sides, so two room-less twins at the same times never decide it), is that course's
    face from now on: the next look ties it by the code even after its room changed, or its time when the list's
    section moved with it. A face already known for a course (one learned when the helper added it) is never replaced,
    a row named like a course of the list is never another course's face, and nothing doubtful is ever kept."""
    room = lambda text: (text or "").replace(" ", "")          # noqa: E731
    codes = {o.code for o in offers}
    for row in rows:
        if row.code in codes or not row.slots or not room(row.room) or any(f.get("code") == row.code for f in aliases.values()
                                                                           if isinstance(f, dict)):
            continue
        named = _course_of(row, offers, aliases)
        same = [o for o in offers if named in ("", o.code) for group in o.activities.values() for s in group
                if s.number == row.section and s.slots == row.slots and room(s.room) == room(row.room)
                and (not row.activity or s.activity == row.activity) and float(o.hours) == float(row.hours)]
        if len(same) == 1 and same[0].code not in aliases:
            learn(same[0].code, row)
            aliases[same[0].code] = {"code": row.code, "name": row.name}


def _split_held(rows: list, offers: list, aliases: dict) -> tuple:
    """(held Picks tied to a course of the list, locked Picks that are not): what you hold, as the chooser sees it. A
    course with a lab has one row per section: they become one Pick. A row whose times are unknown is locked: it is
    never changed, because nothing could be said about it, and neither is the rest of its course (a course is never
    half held and half locked: the chooser would add it a second time beside the locked part)."""
    ties = [(row, *_tie(row, offers, aliases)) for row in rows]
    hours_of = _course_hours(rows)
    broken = {row.code for row, offer, section in ties if offer is None or not row.slots or not section.slots}
    held: dict = {}
    locked: dict = {}
    pairs = _read(PAIRS_FILE) if broken else {}
    for row, offer, section in ties:
        if row.code not in broken:
            held.setdefault(offer.code, [offer, hours_of[row.code] or offer.hours, []])[2].append(section)
        else:
            entry = locked.setdefault(row.code, [row, hours_of[row.code], [], ""])
            entry[2].append(_as_section(row))
            # the course of the list it is, even when no section ties it: never added a second time beside it (or the
            # course of your plan you paired it with: a name only, it stays locked)
            entry[3] = entry[3] or (offer.code if offer is not None else _course_of(row, offers, aliases)) \
                or paired_with(row.code, pairs)
    # one part tied and another known only as a second code of the course (its lab): kept whole, or the chooser would
    # find no way to keep the tied part and take it out of your week
    halves = {also for _row, _hours, _sections, also in locked.values()}
    whole = [held.pop(code) for code in list(held) if code in halves]
    return ([rp.Pick(o.code, o.name, hours, tuple(sections), "held") for o, hours, sections in held.values()],
            [rp.Pick(r.code, r.name, hours, tuple(sections), "locked", also) for r, hours, sections, also in locked.values()]
            + [rp.Pick(o.code, o.name, hours, tuple(sections), "locked", o.code) for o, hours, sections in whole])


DEEP_MAX = 30                       # courses whose sections a deep look reads (each is a few clicks, paced)
PLAN_KEEP = 20                      # weeks a look keeps, the best first: the page picks varied options from them (a run
                                    # keeps the planner's own 5: what it registers is the best, as before)


def gather(driver, goal: rp.Goal, deep: bool = False, keep: int = 5, explain: bool = True) -> Snapshot:
    """Read what is needed from the open registration page and choose. Changes nothing. A deep look also reads the
    sections of every course you may take (up to DEEP_MAX), so they can all be shown. A look explains the courses it
    leaves out by searching again (`explain`); a run, which nobody reads while a seat is being raced for, does not."""
    aliases = _read(ALIASES_FILE)
    courses = _by_code(driver.courses())
    rows = driver.schedule()
    least, most = driver.limits()
    if most is not None:
        goal = replace(goal, hours_max=min(goal.hours_max, most))
        goal = replace(goal, hours_min=min(goal.hours_min, goal.hours_max))
    asked, raw_most, counted = goal, most, _counted(driver)

    def counting(held: list, locked: list) -> tuple:
        """(the goal, the page's most) with the hours the portal counts beyond your courses taken off its most: the
        portal's own count decides what it accepts, so a page that counts 18 for 15 of courses takes no more."""
        extra = extra_hours(counted, sum(p.hours for p in held + locked))
        if not extra:
            return asked, raw_most
        capped = None if raw_most is None else raw_most - extra
        limited = replace(asked, portal_extra=extra, hours_max=asked.hours_max if capped is None else min(asked.hours_max, capped))
        return replace(limited, hours_min=min(limited.hours_min, limited.hours_max)), capped
    read: dict = {}

    def offer_of(row: rs.CourseRow) -> rp.Offer:
        if row.code not in read:
            if row.has_sections:
                read[row.code] = _offer(row, driver.sections(row.code))
            elif opens_inside(row):                        # each part is read from inside its row; half a course is none
                found = driver.sections(row.code, multi=True)
                stuck = row.code in getattr(driver, "incomplete", ())
                read[row.code] = _offer(row, [] if stuck else found, not stuck)
            else:
                read[row.code] = _offer(row, [])
        return read[row.code]

    for want in goal.wants:
        for row in courses:
            if rp._match(rp.Offer(row.code, row.name, row.hours, row.allowed), want) and not rp._is_excluded(goal, row.code, row.name):
                offer_of(row)
                break
    for row in courses:                                       # a course you hold, called the same in the list
        if row.code not in read and any(row.code == r.code or aliases.get(row.code, {}).get("code") == r.code
                                        or rp.same_course(r.code, r.name, row.code, row.name) for r in rows):
            offer_of(row)
    if deep:
        for row in [c for c in courses if c.allowed and (c.has_sections or opens_inside(c)) and not c.done and not c.taken][:DEEP_MAX]:
            offer_of(row)
    offers = list(read.values())
    _learn_ties(rows, offers, aliases)
    held, locked = _split_held(rows, offers, aliases)
    goal, most = counting(held, locked)
    plan = rp.solve(replace(goal, substitutes=False), offers, held, keep=keep, locked=locked, explain=explain)
    best = plan.best
    must_codes = {o.code for o in offers if any(w.must and rp._match(o, w) for w in goal.wants)}
    enough = best is not None and best.hours >= goal.hours_min and must_codes <= {p.code for p in best.picks}
    if goal.substitutes and not enough:
        extra = [c for c in courses if c.allowed and (c.has_sections or opens_inside(c)) and c.code not in read and not c.done and not c.taken
                 and not rp._is_excluded(goal, c.code, c.name)][:rp.SUBSTITUTES_TRIED]
        for row in extra:
            offer_of(row)
        offers = list(read.values())
        held, locked = _split_held(rows, offers, aliases)
        goal, most = counting(held, locked)
        plan = rp.solve(replace(goal, substitutes=True), offers, held, keep=keep, locked=locked, explain=explain)
    given_up: list = []
    if goal.release:
        plan, given_up, locked = _release(goal, offers, held, locked, plan, keep)
    notes = []
    if locked:
        notes.append("Kept as they are (not tied to a course of the list): " + ", ".join(p.name for p in locked) + ".")
    notes += total_note(counted, sum(p.hours for p in held + locked + given_up))   # counted as the page stands now
    return Snapshot(offers, rows, held, locked, plan, goal, notes, courses, (least, most), counted, given_up)


def _release(goal: rp.Goal, offers: list, held: list, locked: list, plan: rp.Plan, keep: int) -> tuple:
    """(plan, given up, locked): the run of a yes that drops a course no list shows. All or nothing: unless every
    course to give up is still locked, the best week without them has every section you said yes to, and something
    of it is still to be added (not added by you meanwhile), nothing is given up and the plan stays as it was (the run
    keeps waiting with your week whole)."""
    without, gone, rest = rp.released(replace(goal, substitutes=False), offers, held, locked, goal.release, keep=keep)
    fixed = {p.code for p in locked}
    wanted = {code: parts for code, parts in goal.pins.items() if code not in fixed}
    got = {p.code: p for p in without.best.picks} if without.best is not None else {}
    complete = {p.code for p in gone} == set(goal.release) and set(wanted) - {p.code for p in held} and all(
        code in got and {f"{s.activity}|{s.number}" for s in got[code].sections} == set(parts) for code, parts in wanted.items())
    return (without, gone, rest) if complete else (plan, [], locked)


# ---------------------------------------------------------------- making the changes

class ConfirmFailed(RegistrationRefused):
    """The confirming step did not end well (a wrong password, a page that did not answer, a schedule that does not read
    back as confirmed). The run stops at once: trying again could lock the account, and what the portal holds now is
    for you to look at."""


def _changes(snapshot: Snapshot) -> tuple:
    """(drops, adds): the held Picks to drop and the Picks to stage, to get from what you hold to the best schedule."""
    best = snapshot.plan.best
    if best is None:
        return [], []
    locked = {p.key() for p in snapshot.locked}
    held = {p.key(): p for p in snapshot.held}
    wanted = {p.key(): p for p in best.picks if p.key() not in locked}
    drops = [p for k, p in held.items() if k not in wanted] + list(snapshot.released)
    adds = [p for k, p in wanted.items() if k not in held]
    return drops, adds


def _is_row_of(row: rs.Registered, pick: rp.Pick, section: rs.Section, aliases: dict, trusted: set | None) -> bool:
    """Whether a schedule row is this section of this pick: by the code, the face it was learned under or the name,
    with the same section number; or, only for a row that was on the page before we touched it (`trusted`), the same
    section at the same times with the same hours, whatever the course is now called."""
    named = row.code in (pick.code, aliases.get(pick.code, {}).get("code")) or rp.same_course(row.code, row.name, pick.code, pick.name)
    by_name = named and row.section == section.number and (not row.activity or row.activity == section.activity)
    by_time = bool(trusted and row.code in trusted and row.slots and row.slots == section.slots
                   and row.section == section.number and row.hours == pick.hours)
    return by_name or by_time


def _rows_of(rows: list, pick: rp.Pick, aliases: dict, trusted: set | None) -> list:
    return [r for r in rows if any(_is_row_of(r, pick, sec, aliases, trusted) for sec in pick.sections)]


def apply(driver, snapshot: Snapshot, password: str) -> str:
    """Make the plan real. Returns 'nothing' / 'registered'; raises RegistrationRefused when it did not work (and has
    thrown the staged changes away, nothing confirmed), ConfirmFailed when the confirming itself went wrong."""
    drops, adds = _changes(snapshot)
    if not drops and not adds:
        return "nothing"
    best = snapshot.plan.best
    aliases = _read(ALIASES_FILE)
    trusted = {r.code for r in snapshot.rows}
    try:
        for pick in drops:
            rows = _rows_of(snapshot.rows, pick, aliases, trusted)
            if not rows:
                raise RegistrationRefused(f"{pick.name} is not in the schedule table")
            for row in rows:
                driver.remove(row.code)
        for pick in adds:
            before = {(r.code, r.section, r.activity) for r in driver.schedule()}
            after = []
            for section in pick.sections:
                after = driver.add(pick.code, section)
            fresh = [r for r in after if (r.code, r.section, r.activity) not in before]
            if not fresh:
                raise RegistrationRefused(f"{pick.name}: the schedule did not change after choosing its section")
            for section in pick.sections:                   # what appeared must be that section: its number and its times
                row = next((r for r in fresh if r.section == section.number and (not r.activity or r.activity == section.activity)
                            and (not r.slots or r.slots == section.slots)), None)
                if row is None:
                    raise RegistrationRefused(f"{pick.name}: the page added something other than the section chosen")
                if row.code != pick.code and not rp.same_course(row.code, row.name, pick.code, pick.name):
                    learn(pick.code, row)
        _check_staged(driver.schedule(), best, snapshot.goal.hours_max, _read(ALIASES_FILE), trusted)
        try:
            message = driver.confirm(password)
            _check_confirmed(driver.schedule(), best, _read(ALIASES_FILE), trusted)
        except RegistrationRefused as e:
            raise ConfirmFailed(str(e)) from e
        except Exception as e:
            raise ConfirmFailed(f"the confirming step failed ({type(e).__name__})") from e
        log.info("Registration: confirmed (%s)", notifier.redact(message)[:120])
        return "registered"
    except Exception:
        driver.discard()
        raise


def _course_hours(rows: list) -> dict:
    """Each course's hours: the most of its rows. A course with a lab has several (the lab with 0 hours, the lecture
    with 3, sometimes the lab again with 3): none of them is the course's hours by being first or last. A lab that has
    credit hours of its own, added by the portal, is not seen here: the note on the page's total says when they differ."""
    hours: dict = {}
    for r in rows:
        hours[r.code] = max(hours.get(r.code, 0), r.hours or 0)
    return hours


def _hours(rows: list) -> float:
    """The hours the table holds: a course counts once, however many rows (a lab) it has."""
    return sum(_course_hours(rows).values())


def _check_staged(rows: list, best: rp.Schedule, hours_max: float, aliases: dict, trusted: set) -> None:
    """Before confirming: the schedule table is the plan, nothing more, nothing less, within the hours."""
    if _hours(rows) > hours_max:
        raise RegistrationRefused(f"the staged schedule has {_hours(rows):g} hours, more than {hours_max:g}")
    _same_as_plan(rows, best, aliases, trusted)


def _check_confirmed(rows: list, best: rp.Schedule, aliases: dict, trusted: set) -> None:
    """After confirming: the same, and every row shows as confirmed by the portal."""
    _same_as_plan(rows, best, aliases, trusted)
    open_rows = [r.name for r in rows if not r.confirmed]
    if open_rows:
        raise RegistrationRefused("not confirmed by the portal: " + ", ".join(open_rows))


def _same_as_plan(rows: list, best: rp.Schedule, aliases: dict, trusted: set) -> None:
    """Every section of every pick has its own row; no other row."""
    rest = list(rows)
    for pick in best.picks:
        for section in pick.sections:
            row = next((r for r in rest if _is_row_of(r, pick, section, aliases, trusted)), None)
            if row is None:
                raise RegistrationRefused(f"the schedule does not show {pick.name} in the planned section")
            rest.remove(row)
    if rest:
        raise RegistrationRefused("the schedule has something that is not in the plan: " + ", ".join(r.name for r in rest))


# ---------------------------------------------------------------- one look, and the loop

@dataclass
class Outcome:
    kind: str                                    # closed / unavailable / unconfirmed / same / would / registered
    text: str = ""
    snapshot: Snapshot | None = None


def unnamed_drops(snapshot: Snapshot) -> list:
    """The courses these changes would take out of your week that nothing of yours named: neither the week you said yes
    to (`stay`, `release`) nor your `exclude`. A section moved within a course is no drop. Only an approval of this very
    plan lets them go, however the goal came about and whatever it says about asking."""
    drops, _adds = _changes(snapshot)
    if not drops:
        return []
    goal = snapshot.goal
    excluded = {rp.norm(x) for x in goal.exclude} - {""}        # exactly that course: never one whose name contains it
    locked = {p.key() for p in snapshot.locked}
    kept = {p.code for p in snapshot.plan.best.picks if p.key() not in locked}
    return [p for p in drops if p.code not in kept and p.code not in goal.stay and p.code not in goal.release
            and p.code not in goal.exclude and rp.norm(p.name) not in excluded]


def plan_signature(schedule: rp.Schedule, gone: list | None = None) -> str:
    """A short text for 'this exact schedule, dropping exactly these' (`gone`, the courses nothing had named): what you
    approve is bound to it, so a different one asks again."""
    keys = sorted(f"{code}:{','.join(f'{a}{n}' for a, n in sections)}" for code, sections in (p.key() for p in schedule.picks))
    keys += sorted(f"-{p.code}" for p in gone or [])
    return hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:16]


def bends(snapshot: Snapshot) -> list:
    """In plain words, what the best schedule gives up compared with what you asked for. Empty = it is exactly that."""
    best, goal = snapshot.plan.best, snapshot.goal
    if best is None:
        return []
    why = list(best.violations)
    why += [f"{p.name} is taken instead of a course you chose" for p in best.picks if p.kind == "sub"]
    if not goal.pick_for_me:
        why += [f"{m.want} is not in it ({m.reason})" for m in snapshot.plan.missing]
    return why


def cycle(driver, goal: rp.Goal, password: str | None, approved: str | None = None, deep: bool = False) -> Outcome:
    """One look at the page, and the changes when there are any (password None = look only). A schedule that gives up
    something you asked for (goal.ask_first), or drops a course nothing named (always), is registered only when
    `approved` is its signature."""
    status = driver.open()
    if status.startswith("closed"):
        return Outcome("closed", status)
    if status != "ready":
        return Outcome("unavailable", status)
    snapshot = gather(driver, goal, deep, PLAN_KEEP if password is None else 5, explain=password is None)   # a look shows more weeks
    unconfirmed = [r for r in snapshot.rows if not r.confirmed]
    if unconfirmed and password is None:              # a look only reads: you may be registering by hand right now
        return Outcome("unconfirmed", f"{len(unconfirmed)} not confirmed", snapshot)
    if unconfirmed:                                   # a run you switched on starts from what is confirmed
        driver.discard()
        raise RegistrationRefused("the page still held unconfirmed changes: starting over")
    if not any(o.activities for o in snapshot.offers):
        return Outcome("unavailable", "no sections could be read yet")
    if snapshot.plan.truncated:
        raise RegistrationRefused("too many possible schedules to choose safely: ask for fewer courses or no substitutes")
    drops, adds = _changes(snapshot)
    if not drops and not adds:
        return Outcome("same", "", snapshot)
    if password is None:
        return Outcome("would", "", snapshot)
    gone = unnamed_drops(snapshot)
    why = bends(snapshot) if goal.ask_first else []
    why += [f"{p.name} would be dropped" for p in gone]
    if why and approved != plan_signature(snapshot.plan.best, gone):
        return Outcome("asks", "; ".join(why), snapshot)
    return Outcome(apply(driver, snapshot, password), "", snapshot)


def report(snapshot: Snapshot, done: str) -> str:
    best = snapshot.plan.best
    lines = [done]
    if best is not None:
        lines += [rp.describe(best), ""] + rp.grid(best)
    if snapshot.plan.missing:
        lines += ["", "Not in it:"] + [f"- {m.want}: {m.reason}" for m in snapshot.plan.missing]
    lines += [""] + snapshot.notes if snapshot.notes else []
    return "\n".join(lines).strip()


def _chain(exc: BaseException | None):
    while exc is not None:
        yield exc
        exc = exc.__cause__


def _outage(exc: BaseException) -> bool:
    """The portal or the network did not answer, however far down the reason is."""
    return any(isinstance(e, (maintenance.PortalUnavailable, PortalSilent)) or httpctx.unreachable(e) for e in _chain(exc))


def run(driver, goal: rp.Goal, raw: dict, password: str, notify, sleep=time.sleep, now=time.time,
        still_armed=lambda: True) -> str:
    """Keep trying until it is done, the deadline passes, errors repeat, you switch it off or data/register_stop appears.
    Returns why it ended."""
    stop_at = deadline(raw, now())
    errors, told_open, last_text, changed, asked = 0, False, "", False, None
    blind_since, told_blind, unfinished = None, False, 0

    def blind(why: str) -> None:
        nonlocal blind_since, told_blind
        getattr(driver, "retry_failed", lambda: None)()       # what it could not show then is asked for again
        blind_since = now() if blind_since is None else blind_since
        if not told_blind and now() - blind_since >= BLIND_AFTER:
            told_blind = True
            notify(f"Auto-register: I cannot read the registration page ({why}). I keep trying until my time ends. "
                   "To register by hand, switch me off first.")

    while True:
        if STOP_FILE.exists() or not still_armed():
            save_state(status="stopped by you")
            return "stopped by you"
        if now() >= stop_at:
            save_state(status="deadline reached")
            notify("Auto-register: the watching time ended. " + ("I did register a schedule; look at the app."
                                                                       if changed else "I registered nothing."))
            return "deadline reached"
        try:
            outcome = cycle(driver, goal, password, _read(APPROVAL_FILE).get("signature"))
            errors = 0
        except ConfirmFailed as e:
            text = notifier.redact(str(e))
            log.warning("Registration helper: confirming failed: %s", text)
            save_state(status="confirm failed")
            notify(f"Auto-register: I stopped because confirming failed ({text}). I will not try again by myself: "
                   "look at your schedule on the portal and check your portal password.")
            return "confirm failed"
        except Exception as e:                                # a refusal, a timeout, a page that changed: try again
            text = notifier.redact(str(e))[:300]
            log.warning("Registration helper: %s: %s", type(e).__name__, text)
            reset = getattr(driver, "reset", None)
            if reset:
                reset()                                       # open the page from the start next time
            if _outage(e):                                    # not a fault of the run: it uses up none of its tries
                blind("the university site does not answer")
                signing_in = next((x for x in _chain(e) if isinstance(x, maintenance.PortalUnavailable)), None)
                if signing_in is None:
                    sleep(POLL_GAP)
                    continue
                unfinished += not signing_in.phrase           # a maintenance notice says why: that one is waited out
                if unfinished >= SIGN_IN_TRIES:
                    save_state(status="stopped after errors")
                    notify(f"Auto-register: I stopped: signing in did not finish {SIGN_IN_TRIES} times in a row. Sign "
                           "in to the portal by hand, then start me again.")
                    return "errors"
                for _ in range(SIGN_IN_GAP // POLL_GAP):
                    sleep(POLL_GAP)
                    if STOP_FILE.exists() or not still_armed():
                        break
                continue
            errors += 1
            if text != last_text:
                notify(f"Auto-register: it did not work this time ({type(e).__name__}: {text}). "
                       "Nothing half-done was kept.")
                last_text = text
            if errors >= MAX_ERRORS:
                save_state(status="stopped after errors")
                notify("Auto-register: I stopped after repeated errors. Register by hand, or start me again.")
                return "errors"
            sleep(POLL_GAP)
            continue
        save_state(rp.describe(outcome.snapshot.plan.best) if outcome.kind == "registered" and outcome.snapshot and outcome.snapshot.plan.best else "",
                   status=outcome.kind, waiting=None)
        unfinished = 0
        if outcome.kind == "unavailable":
            blind(outcome.text.removeprefix("unavailable: "))
        else:
            if told_blind:
                notify("Auto-register: I can read the registration page again.")
            blind_since, told_blind = None, False
        if outcome.kind in ("closed", "unavailable"):
            sleep(POLL_GAP)
            continue
        if not told_open:
            told_open = True
            notify("Registration is open. I am working on your schedule now.")
        snapshot = outcome.snapshot
        if outcome.kind == "asks":
            signature = plan_signature(snapshot.plan.best, unnamed_drops(snapshot))
            save_state(status="asks", waiting={"signature": signature, "why": outcome.text,
                                               "summary": rp.describe(snapshot.plan.best), "grid": rp.grid(snapshot.plan.best)})
            if asked != signature:
                asked = signature
                notify(report(snapshot, "Nothing fits exactly, so I did NOT register anything. The closest schedule gives up: "
                              + outcome.text + ".\nOpen the app, Register for me, and say yes if you want it. "
                              "If you do not answer I do nothing."))
            sleep(POLL_GAP)
            continue
        if outcome.kind == "registered":
            APPROVAL_FILE.unlink(missing_ok=True)           # a yes is for one change: the same one again is asked again
            changed = True
            notify(report(snapshot, "Registered and confirmed:"))
        ideal = snapshot.plan.ideal
        best = snapshot.plan.best
        has_courses = best is not None and any(p.kind != "locked" for p in best.picks)
        # a yes that drops a course is not done while you still hold it: the week without it waits for a seat, even when
        # something else was registered meanwhile
        waiting = bool(set(snapshot.goal.release) & {p.code for p in snapshot.locked})
        if has_courses and not waiting and ideal is not None and ideal.signature() == best.signature() and outcome.kind in ("same", "registered"):
            if outcome.kind == "same" and not changed:
                notify(report(snapshot, "Your schedule is already the best one possible:"))
            save_state(status="done")
            return "done"
        sleep(POLL_GAP)
