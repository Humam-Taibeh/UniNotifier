"""
Rehearse the registration helper without touching the portal.

The real helper (autoregister.py) is run against a pretend registration page (`SimPortal`) that behaves like the real one
— a schedule table that stays unconfirmed until confirmed, full sections, a portal that is not open yet — in the situations
that matter, and what you would see is returned: the portal actions it took, the messages you would be sent (word for
word), and the week you would end with. Nothing here reaches the network, your account or your data files: the helper's
files are pointed at a throw-away folder while it runs.

The sections come from your last look at the real page when there was one (`catalog`), else from made-up ones (`sample`):
their times are invented and the answer says so.
"""

import json
import logging
import tempfile
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from uninotifier import autoregister, fileio
from uninotifier import regplanner as rp
from uninotifier import regsections as rs
from uninotifier.regdriver import RegistrationRefused

LOCK = threading.Lock()


class _Quiet(logging.Filter):
    """A rehearsal's own log lines (a made-up timeout, a made-up wrong password) must not land in the real log."""

    def __init__(self):
        super().__init__()
        self.thread = threading.get_ident()

    def filter(self, record) -> bool:
        return threading.get_ident() != self.thread

SCENARIOS = (
    ("empty", "You have nothing registered", "Registration opens and your schedule is empty."),
    ("replace", "You already registered other courses", "Some other courses are on your schedule. What happens to them depends on the setting you chose."),
    ("one_change", "One of your courses is in a worse section", "Everything you want is registered, but one course is in a section that is not your best."),
    ("full", "The section you want is full, then opens", "The best section of your first course is full when registration opens. A seat opens a bit later."),
    ("missing", "One of your courses is not offered", "Your second course is not on the portal this term."),
    ("bend", "Nothing fits your rules exactly", "Your rules cannot all be met. It asks you first and does nothing until you say yes."),
    ("closed", "Registration is not open yet", "The portal says registration is closed, then it opens."),
    ("password", "The portal refuses the password", "It must stop at once and tell you."),
    ("hiccup", "The portal does not answer once", "One try fails, the next one works."),
)
_SLOT_STARTS = (570, 660, 750, 840, 930, 480)          # 9:30, 11:00, 12:30, 14:00, 15:30, 8:00
_SAMPLE_NAMES = ("Sample course A", "Sample course B", "Sample course C")


class SimPortal:
    """A registration page that answers like the real one. `log` is what the helper did on it."""

    def __init__(self, offers: list, before: list | None = None, closed_looks: int = 0, hours=(12, 18),
                 fail_confirm: bool = False, hiccups: int = 0):
        self.offers = {o.code: o for o in offers}
        self.rows = list(before or [])
        self.hold = list(before or [])
        self.closed_looks, self.hours, self.fail_confirm, self.hiccups = closed_looks, hours, fail_confirm, hiccups
        self.log: list = []
        self.after_looks: dict = {}                     # look number -> a function changing the page then
        self.looks = 0

    def open(self, fresh: bool = False) -> str:
        self.looks += 1
        if self.looks in self.after_looks:
            self.after_looks[self.looks](self)
        if self.hiccups > 0:
            self.hiccups -= 1
            raise TimeoutError("page.goto: Timeout 45000ms exceeded")
        if self.closed_looks > 0:
            self.closed_looks -= 1
            return "closed: registration is not allowed in this period"
        return "ready"

    def reset(self) -> None:
        pass

    def limits(self) -> tuple:
        return self.hours

    def courses(self) -> list:
        return [rs.CourseRow(o.code, o.name, o.hours, "-", "---" if o.allowed else o.reason, "-", bool(o.activities), False)
                for o in self.offers.values()]

    def sections(self, code: str) -> list:
        return [s for group in self.offers[code].activities.values() for s in group]

    def schedule(self) -> list:
        return list(self.rows)

    def add(self, code: str, section: rs.Section) -> list:
        offer = self.offers[code]
        self.log.append(f"chose section {section.number} of {offer.name}")
        self.rows.append(rs.Registered(code, offer.name, offer.hours, section.number, section.activity, False,
                                       section.slots, section.room))
        return list(self.rows)

    def remove(self, code: str) -> list:
        name = next((r.name for r in self.rows if r.code == code), code)
        self.log.append(f"dropped {name}")
        self.rows = [r for r in self.rows if r.code != code]
        return list(self.rows)

    def confirm(self, password: str) -> str:
        self.log.append("confirmed the schedule with the portal password")
        if self.fail_confirm:
            raise RegistrationRefused("the portal did not accept the password")
        self.rows = [replace(r, confirmed=True) for r in self.rows]
        return "the operation succeeded"

    def discard(self) -> None:
        self.log.append("threw away the unconfirmed changes")
        self.rows = list(self.hold)


# ---------------------------------------------------------------- the catalogue

def sample(goal: rp.Goal) -> list:
    """Made-up sections for the courses of a goal: two for each (Sun/Tue and Mon/Wed), at times that do not clash."""
    offers = []
    for n, want in enumerate(goal.wants):
        first, second = _SLOT_STARTS[n % 6], _SLOT_STARTS[(n + 2) % 6]
        def cell(start, days):
            return f"[ {start // 60:02d}:{start % 60:02d}_{(start + 90) // 60:02d}:{(start + 90) % 60:02d} ] {days}"
        one = rs.parse_section(["", "1", cell(first, "ح (و) ث (و)"), "room", "teacher", "نظري", "مفتوحة", "20"])
        two = rs.parse_section(["", "2", cell(second, "ن (و) ر (و)"), "room", "teacher", "نظري", "مفتوحة", "20"])
        offers.append(rp.Offer(want.code or f"9{n:06d}", want.name or want.code, 3.0, True, "", {"نظري": (one, two)}))
    return offers


def catalog_from_dict(saved: list) -> list:
    """The offers kept from a look at the real page (see `catalog_to_dict`)."""
    offers = []
    for item in saved or []:
        sections = [rs.Section(s["number"], tuple(rs.parse_slots(s["time"])), s.get("room", ""), s.get("teacher", ""), s["activity"],
                               bool(s["open"]), s.get("seats"), "", tuple((str(a), str(n)) for a, n in s.get("parts") or ()))
                    for s in item["sections"]]
        groups: dict = {}
        for s in sections:
            groups.setdefault(s.activity, []).append(s)
        offers.append(rp.Offer(item["code"], item["name"], float(item["hours"]), bool(item["allowed"]), item.get("reason", ""),
                               {k: tuple(v) for k, v in groups.items()}))
    return offers


def catalog_to_dict(offers: list) -> list:
    """Offers as plain values, to keep from a look at the real page."""
    return [{"code": o.code, "name": o.name, "hours": o.hours, "allowed": o.allowed, "reason": o.reason,
             "sections": [{"number": s.number, "activity": s.activity, "open": s.is_open and (s.seats is None or s.seats > 0),
                           "seats": s.seats, "room": s.room, "teacher": s.teacher, "parts": [list(p) for p in s.parts],
                           "time": " ".join(f"[ {sl.start // 60:02d}:{sl.start % 60:02d}_{sl.end // 60:02d}:{sl.end % 60:02d} ] "
                                            + " ".join(f"{_letter(d)} ({h})" for d, h in sl.days) for sl in s.slots)}
                          for group in o.activities.values() for s in group]} for o in offers]


def _letter(day: str) -> str:
    return next(k for k, v in rs.DAYS.items() if v == day)


# ---------------------------------------------------------------- the scenarios

def _held(offer: rp.Offer, number: str) -> rs.Registered:
    section = next(s for group in offer.activities.values() for s in group if s.number == number)
    return rs.Registered(offer.code, offer.name, offer.hours, section.number, section.activity, True, section.slots, section.room)


def _others(goal: rp.Goal, used: list) -> list:
    """Three other courses already registered (made up), placed where the goal's courses are not."""
    taken = [sl for o in used for g in o.activities.values() for s in g for sl in s.slots]
    others = []
    for n, name in enumerate(_SAMPLE_NAMES):
        for start in _SLOT_STARTS:
            slot = rs.Slot((("Sat", "و"),), start, start + 90)
            if not any(rs.overlaps(slot, t) for t in taken) and not any(
                    rs.overlaps(slot, s2) for o in others for g in o.activities.values() for s in g for s2 in s.slots):
                section = rs.Section("1", (slot,), "room", "teacher", "نظري", True, 20, "")
                others.append(rp.Offer(f"8{n:06d}", name, 3.0, True, "", {"نظري": (section,)}))
                break
    return others


def rehearse(goal_dict: dict, scenario: str, catalog: list | None = None) -> dict:
    """Run the helper through one scenario and say what happened. Never raises for a goal that is merely unlucky: the
    answer carries the outcome. A goal that cannot be read raises ValueError (the caller shows its sentence)."""
    known = {k: (title, about) for k, title, about in SCENARIOS}
    if scenario not in known:
        raise ValueError("unknown scenario")
    goal = rp.goal_from_dict(goal_dict)
    if not goal.wants:
        raise ValueError("choose at least one course first")
    offers = catalog_from_dict(catalog) if catalog else sample(goal)
    basis = "your last look at the portal" if catalog else "made-up sections (their times are invented)"
    best = rp.solve(replace(goal, mode="fill"), [o for o in offers if o.activities]).best
    sim = SimPortal(offers, hours=(12, max(18, goal.hours_max)))
    if scenario != "bend":
        goal = replace(goal, ask_first=False)
    flavour = ""
    if scenario == "replace":
        sim.rows = sim.hold = [_held(o, "1") for o in _others(goal, offers)]
        flavour = "Courses already registered: " + ", ".join(r.name for r in sim.rows) + "."
    elif scenario == "one_change" and best is not None and best.picks:
        picks = [p for p in best.picks if p.kind != "locked"]
        worse = None
        for pick in picks:
            offer = next(o for o in offers if o.code == pick.code)
            other = [s for g in offer.activities.values() for s in g if s.number != pick.sections[0].number]
            if other:
                worse = (offer, other[0].number)
                break
        sim.rows = sim.hold = [_held(next(o for o in offers if o.code == p.code),
                                     worse[1] if worse and worse[0].code == p.code else p.sections[0].number) for p in picks]
        flavour = "Registered: " + ", ".join(f"{r.name} (section {r.section})" for r in sim.rows) + "."
    elif scenario == "full" and goal.wants:
        offer = next((o for o in offers if rp._match(o, goal.wants[0])), offers[0])
        want_number = None
        if best is not None:
            want_number = next((p.sections[0].number for p in best.picks if p.code == offer.code), None)
        full = [replace(s, is_open=s.number != want_number) if s.number == want_number else s
                for g in offer.activities.values() for s in g]
        sim.offers[offer.code] = replace(offer, activities={"نظري": tuple(full)})
        flavour = f"Section {want_number} of {offer.name} is full when registration opens."

        def open_seat(page, code=offer.code, original=offer):
            page.offers[code] = original
            page.log.append(f"a seat opened in a section of {original.name}")
        sim.after_looks[6] = open_seat
    elif scenario == "missing" and len(goal.wants) > 1:
        gone = next((o for o in offers if rp._match(o, goal.wants[1])), None)
        if gone is not None:
            del sim.offers[gone.code]
            flavour = f"{gone.name} is not on the portal's list."
        if goal.substitutes:
            extra = rp.Offer("7000001", "Another open course", 3.0, True, "", {"نظري": (
                rs.parse_section(["", "1", "[ 12:30_14:00 ] ن (و) ر (و)", "room", "t", "نظري", "مفتوحة", "20"]),
                rs.parse_section(["", "2", "[ 14:00_15:30 ] ن (و) ر (و)", "room", "t", "نظري", "مفتوحة", "20"]))})
            sim.offers[extra.code] = extra
    elif scenario == "bend":
        goal = replace(goal, ask_first=True, prefs=replace(goal.prefs, max_days=1))
        flavour = "Your rules ask for one day on campus, which no schedule can do."

        def say_yes(page):
            waiting = autoregister._read(autoregister.STATE_FILE).get("waiting") or {}
            fileio.write_json_atomic(autoregister.APPROVAL_FILE, {"signature": waiting.get("signature")})
            page.log.append("you pressed Approve in the app")
        sim.after_looks[4] = say_yes
    elif scenario == "closed":
        sim.closed_looks = 3
        flavour = "The portal says registration is not allowed for the first three looks."
    elif scenario == "password":
        sim.fail_confirm = True
    elif scenario == "hiccup":
        sim.hiccups = 1

    messages: list = []
    clock = {"t": 1_000_000.0}

    def sleep(seconds: float) -> None:
        clock["t"] += seconds

    raw = {"armed": True, "until": datetime.fromtimestamp(1_000_000.0 + 6 * 3600).isoformat()}
    with LOCK, tempfile.TemporaryDirectory() as folder:
        keep = (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
                autoregister.APPROVAL_FILE, autoregister.HISTORY_FILE, autoregister.PAIRS_FILE)
        autoregister.HISTORY_FILE, autoregister.PAIRS_FILE = Path(folder) / "history.json", Path(folder) / "pairs.json"
        autoregister.GOAL_FILE, autoregister.STATE_FILE = Path(folder) / "goal.json", Path(folder) / "state.json"
        autoregister.ALIASES_FILE, autoregister.STOP_FILE = Path(folder) / "aliases.json", Path(folder) / "stop"
        autoregister.APPROVAL_FILE = Path(folder) / "approved.json"
        quiet = _Quiet()
        autoregister.log.addFilter(quiet)
        try:
            ended = autoregister.run(sim, goal, raw, "rehearsal-password", messages.append, sleep=sleep, now=lambda: clock["t"])
        finally:
            autoregister.log.removeFilter(quiet)
            (autoregister.GOAL_FILE, autoregister.STATE_FILE, autoregister.ALIASES_FILE, autoregister.STOP_FILE,
             autoregister.APPROVAL_FILE, autoregister.HISTORY_FILE, autoregister.PAIRS_FILE) = keep
    final = [r for r in sim.rows]
    week = _week(final, offers)
    return {"id": scenario, "title": known[scenario][0], "about": known[scenario][1], "setup": flavour, "basis": basis,
            "ended": _END.get(ended, ended), "messages": messages, "did": sim.log,
            "kept": [{"name": r.name, "section": r.section, "confirmed": r.confirmed} for r in final], "week": week,
            "mode": goal.mode}


_END = {"done": "It finished: the schedule is the best one possible.", "deadline reached": "It ran out of time.",
        "errors": "It stopped after repeated errors.", "confirm failed": "It stopped at once because confirming failed.",
        "stopped by you": "It was stopped."}


def _week(rows: list, offers: list) -> list:
    picks = []
    for row in rows:
        offer = next((o for o in offers if o.code == row.code), None)
        sections = [s for g in (offer.activities.values() if offer else []) for s in g if s.number == row.section]
        if sections:
            picks.append(rp.Pick(row.code, row.name, row.hours, (sections[0],), "held"))
    if not picks:
        return []
    days, first, last, gap, violations, span = rp._measure(picks, rp.Goal())
    return rp.grid(rp.Schedule(tuple(picks), sum(p.hours for p in picks), (), violations, days, first, last, gap))


def to_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)
