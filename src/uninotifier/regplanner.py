"""
Which sections to take: the schedule chooser — pure rules, no browser, no network.

You give a goal (goal.json shape below) and the courses the portal offers right now with their sections
(`Offer`s, read by regdriver.py). The chooser returns the best schedules, why the others are not possible, and what
the schedule would be if every section were open (`ideal`), so a caller can keep waiting for the sections it wants.

A schedule is only ever made of what the portal allows (the course is open to you, the section is open and has a
seat, nothing clashes in time, the hours stay within the maximum). Everything else is a preference, and a preference
that cannot be met is *relaxed as little as possible* and named in `Schedule.violations`, never silently dropped.

  Goal    {"wants": [{"code": "0112212", "name": "تراكيب البيانات", "must": true}, ...],   best first
           "exclude": ["بحوث العمليات"],            never taken, not even as a substitute (a code or a name)
           "hours": [18, 18],                       the least and the most hours
           "prefs": {"earliest": "09:30",           no on-campus lecture before this
                     "latest": "15:30",             none after this
                     "max_days": 4,                 days on campus
                     "avoid_days": ["Sat"],
                     "prefer_days": ["Mon", "Wed"],
                     "compact": true},              fewer days, fewer gaps, shorter days
           "substitutes": true,                     OFF unless you say so: a wanted course that cannot be had is
                                                    replaced by another one the portal allows (in the portal's order)
           "mode": "fill" | "improve"}              fill: only add what is missing; improve: may swap what you hold

Order of what matters (a higher line is never traded for a lower one):
  1 every must course   2 reaching the least hours   3 the most hours   4 fewer broken preferences
  5 more wanted courses (earlier ones count more)   6 fewer days, fewer gaps, a shorter span, preferred days

A course's name can change on the portal (another code, other words): `same_course` matches by code, by an alias you
or the driver learned, then by name, with the numbers in a name having to agree ("(1)" is never "(2)").
"""

import itertools
import re
from dataclasses import dataclass, field, replace

from uninotifier import regsections as rs

NODE_LIMIT = 400_000
FIRM_KEYS = ("earliest", "latest", "max_days", "avoid_days", "max_gap", "avoid_teachers")
SUBSTITUTES_TRIED = 8
_MARKS = re.compile(r"[ً-ْـ]")
_NON_WORD = re.compile(r"[^\w\s]")


# ---------------------------------------------------------------- names

def norm(name: str) -> str:
    """A course name for comparing: no marks, one alef, no 'ال', no punctuation, lower case, one space."""
    text = _MARKS.sub("", str(name or "")).translate(str.maketrans("أإآٱىة", "اااايه")).translate(
        str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    words = [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in _NON_WORD.sub(" ", text.lower()).split()]
    return " ".join(words)


def same_course(code_a: str, name_a: str, code_b: str, name_b: str) -> bool:
    """Equal codes, else (nearly) equal names whose numbers agree."""
    if code_a and code_a == code_b:
        return True
    a, b = norm(name_a), norm(name_b)
    if not a or not b:
        return False
    if a == b:
        return True
    if set(re.findall(r"\d+", a)) != set(re.findall(r"\d+", b)):
        return False
    words_a, words_b = set(a.split()), set(b.split())
    if min(len(words_a), len(words_b)) < 2:
        return False
    return len(words_a & words_b) / len(words_a | words_b) >= 0.75


# ---------------------------------------------------------------- the goal

@dataclass
class Want:
    code: str = ""
    name: str = ""
    must: bool = False
    aliases: list = field(default_factory=list)         # [{"code": .., "name": ..}] other faces the portal showed


@dataclass
class Prefs:
    earliest: int | None = None
    latest: int | None = None
    max_days: int | None = None
    avoid_days: tuple = ()
    prefer_days: tuple = ()
    compact: bool = True            # few days on campus, little waiting between lectures
    spread: bool = False            # the other way round: light days, however many, instead of few long ones
    never_days: tuple = ()          # FIRM: no class you come for on these days (a lab you do not go to is not one)
    free: tuple = ()                # FIRM: ((day, start, end), ...) times kept free of any class, online too (not a lab)
    max_gap: int | None = None      # a wish: the longest wait between two classes of a day, in minutes
    avoid_teachers: tuple = ()      # a wish: sections these teachers give are taken only when nothing else fits
    firm: tuple = ()                # wishes made firm: any of earliest, latest, max_days, avoid_days, max_gap, avoid_teachers
    lab_from: int | None = None     # FIRM: a lab you go to (a course that is only a lab) starts at or after this ...
    lab_to: int | None = None       # ... and ends at or before this


@dataclass
class Goal:
    wants: list = field(default_factory=list)
    exclude: list = field(default_factory=list)
    hours_min: float = 12
    hours_max: float = 18
    prefs: Prefs = field(default_factory=Prefs)
    substitutes: bool = False
    mode: str = "fill"
    pins: dict = field(default_factory=dict)       # course code -> the sections allowed, "activity|number" (a schedule
                                                    # you picked); a plain number, saved by an older version, allows any part
    ask_first: bool = True                          # a schedule that bends your rules is only registered after you say yes
    pick_for_me: bool = False                       # the wanted list is every course you may take: take what fits best
    stay: tuple = ()                                # codes of courses you hold that may only stay as they are or leave
                                                    # (the run of an option that drops them): never moved
    follow: bool = False                            # the run of a yes: the pinned sections as soon as all of them can be
                                                    # taken; until then the courses you hold that it keeps come first
                                                    # (_followed)
    portal_extra: float = 0.0                       # hours the portal counts beyond your courses (a lab it lists again with
                                                    # hours of its own): only said in words, the maximum was already lowered
                                                    # by it (autoregister.gather)
    release: tuple = ()                             # codes of courses no list shows (locked) that the run of a yes may
                                                    # drop, for good, once all it adds instead can be had (released).
                                                    # Goal is built by position: new fields go last


def goal_from_dict(data: dict) -> Goal:
    """goal.json -> Goal. Raises ValueError with a sentence for a goal that makes no sense."""
    if not isinstance(data, dict):
        raise ValueError("the goal must be an object")
    wants = []
    for item in data.get("wants") or []:
        if not isinstance(item, dict) or not (item.get("code") or item.get("name")):
            raise ValueError("every wanted course needs a code or a name")
        wants.append(Want(str(item.get("code") or ""), str(item.get("name") or ""), bool(item.get("must")),
                          [a for a in item.get("aliases") or [] if isinstance(a, dict)]))
    low, high = (data.get("hours") or [12, 18])[:2] if isinstance(data.get("hours"), list) else (12, 18)
    low, high = float(low), float(high)
    if not 0 < low <= high <= 24:
        raise ValueError("hours must be [least, most] with 0 < least <= most <= 24")
    p = data.get("prefs") or {}
    if not isinstance(p, dict):
        raise ValueError("prefs must be an object")
    prefs = Prefs(rs.parse_clock(p["earliest"]) if p.get("earliest") else None,
                  rs.parse_clock(p["latest"]) if p.get("latest") else None,
                  int(p["max_days"]) if p.get("max_days") else None,
                  tuple(p.get("avoid_days") or ()), tuple(p.get("prefer_days") or ()), bool(p.get("compact", True)))
    prefs.never_days = tuple(p.get("never_days") or ())
    free = []
    for item in p.get("free") or []:
        if not isinstance(item, dict) or item.get("day") not in rs.WEEK:
            raise ValueError("a free time needs a day, a start and an end")
        start, end = rs.parse_clock(item.get("from")), rs.parse_clock(item.get("to"))
        if not start < end:
            raise ValueError("a free time must end after it starts")
        free.append((item["day"], start, end))
    prefs.free = tuple(free)
    prefs.lab_from = rs.parse_clock(p["lab_from"]) if p.get("lab_from") else None
    prefs.lab_to = rs.parse_clock(p["lab_to"]) if p.get("lab_to") else None
    if prefs.lab_to is not None and prefs.lab_to <= 0:
        raise ValueError("the latest lab time must be after midnight")
    if prefs.lab_from is not None and prefs.lab_to is not None and not prefs.lab_from < prefs.lab_to:
        raise ValueError("labs must end after they start: the earliest lab time must be before the latest")
    gap = p.get("max_gap")
    if gap is None or gap == "":
        prefs.max_gap = None                        # let the app choose
    elif isinstance(gap, bool) or not isinstance(gap, (int, float, str)) or not str(gap).strip().isdigit():
        raise ValueError("the longest wait must be a number of minutes")
    else:
        prefs.max_gap = int(gap)                    # 0 = no breaks: the classes of a day follow one another
        if not 0 <= prefs.max_gap <= 600:
            raise ValueError("the longest wait must be between 0 (no breaks) and 600 minutes")
    prefs.avoid_teachers = tuple(str(x).strip()[:80] for x in p.get("avoid_teachers") or () if str(x).strip())
    prefs.firm = tuple(p.get("firm") or ())
    if any(x not in FIRM_KEYS for x in prefs.firm):
        raise ValueError(f"firm rules can be: {', '.join(FIRM_KEYS)}")
    style = p.get("style") or ""
    if style not in ("", "few", "light"):
        raise ValueError("style must be empty, 'few' or 'light'")
    if style == "light":
        prefs.compact, prefs.spread = False, True
    for day in prefs.avoid_days + prefs.prefer_days + prefs.never_days:
        if day not in rs.WEEK:
            raise ValueError(f"unknown day {day!r}: use {', '.join(rs.WEEK)}")
    mode = str(data.get("mode") or "fill")
    if mode not in ("fill", "improve"):
        raise ValueError("mode must be fill or improve")
    pins = data.get("pins") or {}
    if not isinstance(pins, dict) or any(not isinstance(v, list) for v in pins.values()):
        raise ValueError("pins must map a course to a list of sections")
    stay = data.get("stay") or []
    if not isinstance(stay, list):
        raise ValueError("stay must be a list of course codes")
    release = data.get("release") or []
    if not isinstance(release, list):
        raise ValueError("release must be a list of course codes")
    return Goal(wants, [str(x) for x in data.get("exclude") or []], low, high, prefs, bool(data.get("substitutes", False)), mode,
                {str(k): tuple(str(n) for n in v) for k, v in pins.items()}, data.get("ask_first", True) is not False,
                bool(data.get("pick_for_me", False)), tuple(str(x) for x in stay), data.get("follow") is True,
                release=tuple(str(x) for x in release))


def released(goal: Goal, offers: list, held: list, locked: list, codes: tuple, **search) -> tuple:
    """(plan, the locked Picks given up, the locked Picks that stay): the weeks without the locked courses `codes`.
    What is given up is never added again (not under the list's code it stands for either): a course nothing lists
    could not be put back, and a paired one would only be moved."""
    gone = [p for p in locked if p.code in codes]
    rest = [p for p in locked if p.code not in codes]
    never = [c for p in gone for c in (p.code, p.also) if c]
    plan = solve(replace(goal, exclude=goal.exclude + never), offers, held, locked=rest, **search)
    return plan, gone, rest


# ---------------------------------------------------------------- what the portal offers

@dataclass
class Offer:
    code: str
    name: str
    hours: float
    allowed: bool                       # nothing on the page stops you (status '---')
    reason: str = ""                    # the page's sentence when it does
    activities: dict = field(default_factory=dict)      # activity -> tuple of Section
    seen: bool = True                   # its sections were read


@dataclass
class Pick:
    code: str
    name: str
    hours: float
    sections: tuple                     # one Section per activity
    kind: str                           # must / want / sub / held / locked
    also: str = ""                      # a locked course: the code of the list's course it stands for, when known

    def slots(self) -> tuple:
        return tuple(s for sec in self.sections for s in sec.slots)

    def attended(self) -> tuple:
        """The slots you come for: a lab part registered with its lecture is checked for clashes, but students do not go
        to it (it sits alone on a Saturday or a Thursday), so it never counts as a day you come or against your times. A
        course that is only a lab is a class you come to."""
        lecture = any(not rs.is_lab(sec.activity) for sec in self.sections)
        return tuple(s for sec in self.sections if not (lecture and rs.is_lab(sec.activity)) for s in sec.slots)

    def key(self) -> tuple:
        return (self.code, tuple(sorted((sec.activity, sec.number) for sec in self.sections)))


@dataclass
class Schedule:
    picks: tuple
    hours: float
    score: tuple
    violations: tuple
    days: tuple                         # the days on campus
    first: int | None
    last: int | None
    gap_minutes: int

    def signature(self) -> frozenset:
        return frozenset(p.key() for p in self.picks)


@dataclass
class Missing:
    want: str
    reason: str


@dataclass
class Plan:
    schedules: list
    missing: list
    ideal: Schedule | None
    nodes: int = 0

    @property
    def truncated(self) -> bool:
        """The search hit its limit: what it found may not be the best. Callers must not act on such a plan."""
        return self.nodes > NODE_LIMIT

    @property
    def best(self) -> Schedule | None:
        return self.schedules[0] if self.schedules else None


# ---------------------------------------------------------------- the search

def allowed_by(prefs: Prefs, section: rs.Section, skip_lab: bool = True) -> bool:
    """Whether a section keeps your firm rules (see firm_reason)."""
    return firm_reason(prefs, section, skip_lab) == ""


def has_lecture(offer: Offer) -> bool:
    """Whether a course has a part that is not a lab: only then is its lab a part you do not go to."""
    return any(not rs.is_lab(a) for a in offer.activities)


def firm_reason(prefs: Prefs, section: rs.Section, skip_lab: bool = True) -> str:
    """The firm rule of yours a section breaks, in words, or "": a day you never come, a time you keep free, and the
    wishes you made firm (earliest, latest, a day you would rather skip), and the times a lab you go to must fall in
    (lab_from, lab_to: only a course that is only a lab). A lab you do not go to (`skip_lab`: its
    course has a lecture) keeps them all but one: a teacher you made a must to avoid, who still teaches and grades it.
    That teacher is matched by the whole name (the app offers names as the portal gives them), so a longer name that
    begins the same is another teacher and stays."""
    firm = prefs.firm
    if "avoid_teachers" in firm and norm(section.teacher) and norm(section.teacher) in {norm(x) for x in prefs.avoid_teachers}:
        return f"it is taught by {section.teacher}, a teacher you made a must to avoid"
    if skip_lab and rs.is_lab(section.activity):
        return ""
    for slot in section.slots:
        come = slot.attends()
        never = [d for d in come if d in prefs.never_days]
        if never:
            return f"it is on {never[0]}, a day you never come"
        if "avoid_days" in firm and any(d in prefs.avoid_days for d in come):
            return f"it is on {next(d for d in come if d in prefs.avoid_days)}, a day you made a must to skip"
        if come and "earliest" in firm and prefs.earliest is not None and slot.start < prefs.earliest:
            return f"it starts {rs.clock(slot.start)}, before {rs.clock(prefs.earliest)}, a must of yours"
        if come and "latest" in firm and prefs.latest is not None and slot.end > prefs.latest:
            return f"it ends {rs.clock(slot.end)}, after {rs.clock(prefs.latest)}, a must of yours"
        if come and rs.is_lab(section.activity):
            if prefs.lab_from is not None and slot.start < prefs.lab_from:
                return (f"its lab starts {rs.clock(slot.start)}, before {rs.clock(prefs.lab_from)}, "
                        "the earliest you want a lab")
            if prefs.lab_to is not None and slot.end > prefs.lab_to:
                return f"its lab ends {rs.clock(slot.end)}, after {rs.clock(prefs.lab_to)}, the latest you want a lab"
        for d, start, end in prefs.free:
            if d in {x for x, _ in slot.days} and slot.start < end and start < slot.end:
                return f"it takes {d} {rs.clock(start)}-{rs.clock(end)}, a time you keep free"
    return ""


def _pinned(section: rs.Section, pin: tuple | None) -> bool:
    """Whether a section is one of the chosen (`pin`: "activity|number", or a plain number saved by an older version)."""
    return pin is not None and (section.number in pin or f"{section.activity}|{section.number}" in pin)


def _combos(offer: Offer, ignore_closed: bool, keep: frozenset = frozenset(), pin: tuple | None = None,
            prefs: Prefs | None = None, stay: bool = False) -> list:
    """Every way to take the course: one usable section for each of its activities, not clashing with itself. A section
    you already hold (`keep`: (activity, number)) stays possible even when it has no seat left or breaks a firm rule:
    you have it, and it only changes when you choose so. A pin (the sections you chose) also leaves the sections you
    hold possible, as a whole: while the chosen ones cannot be taken (full, or against a firm rule) you keep yours, and
    a course is never half the old sections and half the new. A course with no sections (not given this term) has no way:
    taken without one, it would count its hours with no time and no section to register. With `stay` (a course you
    hold that the option you said yes to drops) only the sections you hold: it stays as it is or leaves."""
    if not offer.activities or (stay and not keep):
        return []
    if stay:
        pin = tuple(f"{activity}|{number}" for activity, number in keep)
    groups = []
    for activity, sections in sorted(offer.activities.items()):
        usable = [s for s in sections if s.slots and (ignore_closed or s.usable() or (s.activity, s.number) in keep)
                  and (pin is None or _pinned(s, pin) or (s.activity, s.number) in keep)
                  and (prefs is None or (s.activity, s.number) in keep or allowed_by(prefs, s, has_lecture(offer)))]
        if not usable:
            return []
        groups.append(usable)
    found = []
    for combo in itertools.product(*groups):
        if pin is not None and not (all(_pinned(s, pin) for s in combo) or all((s.activity, s.number) in keep for s in combo)):
            continue
        slots = [s for sec in combo for s in sec.slots]
        if not any(rs.overlaps(a, b) for a, b in itertools.combinations(slots, 2)) \
                and (_paired(combo) or all((s.activity, s.number) in keep for s in combo)):
            found.append(combo)
    return found


def _paired(combo: tuple) -> bool:
    """Whether the parts go together: a lecture that names the sections of its other part ("register one of these lab
    sections: lab 1") is taken only with one of them. A part the course does not have in this combination names nothing."""
    for sec in combo:
        named: dict = {}
        for activity, number in sec.parts:
            named.setdefault(activity, set()).add(number)
        for activity, numbers in named.items():
            others = [o for o in combo if o is not sec and o.activity == activity]
            if others and not any(o.number in numbers for o in others):
                return False
    return True


def _followed(options: list, goal: Goal, holding: dict) -> list:
    """With `follow` (the run of a yes to an option), once every chosen course can be taken in its chosen sections (one
    you hold is yours), the sections you hold are no longer kept beside them: else a week that keeps yours, with more
    hours, would win over the one you said yes to. While one chosen seat cannot be had (it waits for a seat, or filled
    since the look), every course keeps what you hold as a whole and only the courses you hold are musts: a new course,
    or a course moved alone, never pushes out a section you hold that the week keeps before the whole week can be had
    (a course the option drops, in `stay`, is no must: it may give way to a new course at its time)."""
    if not goal.follow:
        return options

    def chosen(item):
        return item[0].code in goal.pins and item[0].code not in goal.stay

    def whole(combo, code):
        return all(_pinned(s, goal.pins[code]) for s in combo)
    if all(any(whole(combo, item[0].code) for combo in combos) for item, combos in options if chosen(item)):
        return [(item, [combo for combo in combos if whole(combo, item[0].code)] if chosen(item) else combos)
                for item, combos in options]
    return [((item[0], "want") if chosen(item) and item[1] == "must" and item[0].code not in holding else item, combos)
            for item, combos in options]


def _measure(picks: list, goal: Goal) -> tuple:
    """(days on campus, first, last, gap minutes, violations, minutes away) of a set of picks."""
    prefs = goal.prefs
    by_day: dict = {}
    for pick in picks:
        for slot in pick.attended():
            for day in slot.attends():
                by_day.setdefault(day, []).append((slot.start, slot.end))
    violations, gap = [], 0
    for day, spans in by_day.items():
        spans.sort()
        waits = [max(0, b[0] - a[1]) for a, b in zip(spans, spans[1:])]
        gap += sum(waits)
        if prefs.max_gap is not None and waits and max(waits) > prefs.max_gap:
            violations.append(f"{day} has a {rs.clock(max(waits))} break, and you asked for no breaks" if prefs.max_gap == 0
                              else f"{day} has a {rs.clock(max(waits))} wait, more than {rs.clock(prefs.max_gap)}")
        if prefs.earliest is not None and spans[0][0] < prefs.earliest:
            violations.append(f"{day} starts {rs.clock(spans[0][0])}, before {rs.clock(prefs.earliest)}")
        if prefs.latest is not None and max(e for _, e in spans) > prefs.latest:
            violations.append(f"{day} ends {rs.clock(max(e for _, e in spans))}, after {rs.clock(prefs.latest)}")
        # a day you never come: no new section is on it (firm_reason), but one you hold may be; it counts against a week,
        # so a week that moves it to another day ranks above one that keeps it there
        if day in prefs.avoid_days or day in prefs.never_days:
            violations.append(f"on campus on {day}")
    if prefs.max_days is not None and len(by_day) > prefs.max_days:
        violations.append(f"{len(by_day)} days on campus, more than {prefs.max_days}")
    for pick in picks:
        for sec in pick.sections:
            if pick.kind != "locked" and sec.teacher and any(norm(t) and norm(t) in norm(sec.teacher) for t in prefs.avoid_teachers):
                violations.append(f"{pick.name} section {sec.number} is taught by {sec.teacher}")
    first = min((s[0][0] for s in by_day.values()), default=None)
    last = max((max(e for _, e in s) for s in by_day.values()), default=None)
    span = sum(max(e for _, e in s) - s[0][0] for s in by_day.values())       # the hours you are away, day by day
    days = tuple(d for d in rs.WEEK if d in by_day)
    return days, first, last, gap, tuple(violations), span


def _score(picks: list, goal: Goal, wants_weight: dict, measured: tuple, hours: float, holding: dict) -> tuple:
    days, first, last, gap, violations, span = measured
    must = sum(1 for p in picks if p.kind == "must")
    weight = sum(wants_weight.get(p.code, 0) for p in picks)
    preferred = sum(1 for d in days if d in goal.prefs.prefer_days)
    compact, spread = goal.prefs.compact, goal.prefs.spread
    heavy = 0
    if spread:                                                      # the longest day you would have, in minutes
        per_day: dict = {}
        for p in picks:
            for slot in p.attended():
                for day in slot.attends():
                    per_day[day] = per_day.get(day, 0) + slot.end - slot.start
        heavy = max(per_day.values(), default=0)
    stays = sum(1 for p in picks if p.code in holding
                and {(sec.activity, sec.number) for sec in p.sections} <= holding[p.code])      # a tie keeps what you hold
    # the sections you chose win over the ones you hold as soon as they can be taken (the ones you hold are kept only
    # while they cannot: see _combos)
    chosen = sum(1 for p in picks if p.code in goal.pins
                 and all(s.number in goal.pins[p.code] or f"{s.activity}|{s.number}" in goal.pins[p.code] for s in p.sections))
    return (must, hours >= goal.hours_min, hours, chosen, -len(violations), weight,
            -len(days) if compact else -heavy, -gap if compact or spread else 0, preferred, -span if compact else 0, stays)


def _search(items: list, fixed: list, goal: Goal, wants_weight: dict, keep: int, ignore_closed: bool,
            holding: dict | None = None, budget: int = NODE_LIMIT) -> tuple:
    """Depth-first over the items (best first): skip it, or take one of its combinations. Returns (schedules, nodes).
    `holding`: course code -> the (activity, number) sections you hold, which stay possible when full. It stops after
    `budget` nodes."""
    holding = holding or {}
    options = [(item, _combos(item[0], ignore_closed, frozenset(holding.get(item[0].code, ())), goal.pins.get(item[0].code),
                              goal.prefs, item[0].code in goal.stay)) for item in items]
    options = [(item, combos) for item, combos in _followed(options, goal, holding) if combos]
    placed = [s for p in fixed for s in p.slots()]
    base = sum(p.hours for p in fixed)
    found: dict = {}
    nodes = 0

    def visit(index: int, chosen: list, slots: list, hours: float) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > budget:
            return
        if index == len(options):
            picks = fixed + chosen
            measured = _measure(picks, goal)
            if _breaks_firm(goal.prefs, measured, picks, holding):
                return
            sig = frozenset(p.key() for p in picks)
            found[sig] = Schedule(tuple(picks), hours, _score(picks, goal, wants_weight, measured, hours, holding), measured[4],
                                  measured[0], measured[1], measured[2], measured[3])
            if len(found) > keep * 40:
                for worst in sorted(found.values(), key=lambda s: s.score)[:len(found) - keep * 20]:
                    del found[worst.signature()]
            return
        (offer, kind), combos = options[index]
        visit(index + 1, chosen, slots, hours)                                # leave it out
        if hours + offer.hours > goal.hours_max:
            return
        for combo in combos:
            mine = [s for sec in combo for s in sec.slots]
            if any(rs.overlaps(a, b) for a in mine for b in slots):
                continue
            visit(index + 1, chosen + [Pick(offer.code, offer.name, offer.hours, combo, kind)], slots + mine, hours + offer.hours)

    visit(0, [], placed, base)
    return sorted(found.values(), key=lambda s: s.score, reverse=True)[:keep], nodes


def _breaks_firm(prefs: Prefs, measured: tuple, picks: list, holding: dict) -> bool:
    """A week that breaks a rule you made firm and that only the whole week can break (the most days, the longest wait).
    The week you hold as it is never counts as breaking one: it is where you start."""
    if not prefs.firm or all(p.code in holding and {(s.activity, s.number) for s in p.sections} <= holding[p.code] or p.kind == "locked"
                             for p in picks):
        return False
    days, _first, _last, _gap, violations, _span = measured
    if "max_days" in prefs.firm and prefs.max_days is not None and len(days) > prefs.max_days:
        return True
    return "max_gap" in prefs.firm and any(" wait, more than " in v or "you asked for no breaks" in v for v in violations)


def _is_excluded(goal: Goal, code: str, name: str) -> bool:
    return any(same_course(code, name, x if x.isdigit() else "", x) or (norm(x) and norm(x) == norm(name)) for x in goal.exclude)


def _match(offer: Offer, want: Want) -> bool:
    faces = [(want.code, want.name)] + [(a.get("code", ""), a.get("name", "")) for a in want.aliases]
    return any(same_course(offer.code, offer.name, c, n) for c, n in faces if c or n)


def solve(goal: Goal, offers: list, held: list | None = None, keep: int = 5, locked: list | None = None,
          closed: bool = False, budget: int = NODE_LIMIT, explain: bool = False) -> Plan:
    """The best schedules for the goal from what is offered. `held` are the sections you already hold, as Picks of a
    course of the list: in fill mode they stay and the rest is added around them; in improve mode they may be swapped
    for something better. `locked` are held sections of courses we cannot tie to the list: they never change, they
    only take their hours and their times. With `closed` the schedules may use a section that is full or closed now
    (weeks to wait for); without it, only sections that can be taken now. A `budget` under NODE_LIMIT is a quick look:
    the best found within it, never `truncated`. A course left out is always explained by the hours when they are the
    reason; with `explain` (the looks of the portal and a look kept on disk, where the list is shown) also by the firm rules
    of yours that are in the way, each loosened alone in a quick look: it costs extra searches, so no other call asks."""
    held, locked = list(held or []), list(locked or [])
    taken_codes = {p.code for p in held} | {c for p in locked for c in (p.code, p.also) if c}     # a locked course is held too
    fixed = locked + (held if goal.mode == "fill" else [])
    holding: dict = {}
    for p in held:
        holding.setdefault(p.code, set()).update((sec.activity, sec.number) for sec in p.sections)
    items, matched, weight = [], set(), {}
    for rank, want in enumerate(goal.wants):
        for offer in offers:
            if _match(offer, want) and offer.code not in matched and not _is_excluded(goal, offer.code, offer.name):
                if offer.code in taken_codes and goal.mode == "fill":
                    matched.add(offer.code)                                   # already held: counts, nothing to do
                    continue
                if offer.allowed or offer.code in taken_codes:
                    items.append(((offer, "must" if want.must else "want"), rank))
                    weight[offer.code] = len(goal.wants) + 1 - rank + (1000 if want.must else 0)
                matched.add(offer.code)
                break
    items = [it for it, _ in sorted(items, key=lambda x: x[1])]
    if goal.substitutes:
        extra = [(o, "sub") for o in offers if o.allowed and o.code not in matched and o.code not in taken_codes
                 and o.activities and not _is_excluded(goal, o.code, o.name)]
        items += extra[:SUBSTITUTES_TRIED]
    items = [it for it in items if it[0].code not in {c for p in locked for c in (p.code, p.also) if c}]   # never beside itself
    if goal.mode == "improve":
        for p in held:                              # what you hold competes like anything else, a little ahead
            offer = next((o for o in offers if o.code == p.code), None)
            if offer is not None and offer.activities and p.code not in {i[0].code for i in items} \
                    and not _is_excluded(goal, offer.code, offer.name):                # one you chose to drop leaves
                items.append((offer, "held"))
                weight.setdefault(p.code, 1)
    held_weight = {p.code: weight.get(p.code, 1) for p in held}
    schedules, nodes = _search(items, fixed, goal, {**held_weight, **weight}, keep, closed, holding, budget)
    # with closed sections already in, the ideal is the best found
    ideal_list, more = (schedules[:1], 0) if closed else _search(items, fixed, goal, {**held_weight, **weight}, 1, True,
                                                                 holding, budget)
    best = schedules[0] if schedules else None
    chosen = {p.code for p in best.picks} if best else set()
    def why(offer: Offer, search: bool) -> tuple:
        return _why_left_out(goal, offers, held, locked, offer, closed, explain and search)
    return Plan(schedules, _missing(goal, offers, chosen=chosen, taken=taken_codes, why=why),
                ideal_list[0] if ideal_list else None, max(nodes, more))


EXPLAIN_BUDGET = 30_000             # nodes of each quick look that tries a firm rule loosened
EXPLAINED = 3                       # courses a plan explains by looking again: the rest keep the plain sentence


def _firm_name(prefs: Prefs, key: str) -> str:
    """A firm rule of yours in words."""
    if key == "latest" and prefs.latest is not None:
        return f"ends by {rs.clock(prefs.latest)}"
    if key == "earliest" and prefs.earliest is not None:
        return f"starts from {rs.clock(prefs.earliest)}"
    if key == "max_days" and prefs.max_days is not None:
        return f"at most {prefs.max_days} days on campus"
    if key == "max_gap" and prefs.max_gap is not None:
        return "no wait between classes" if prefs.max_gap == 0 else f"no wait longer than {rs.clock(prefs.max_gap)}"
    if key == "avoid_days":
        return "not on " + ", ".join(prefs.avoid_days)
    if key == "avoid_teachers":
        return "not with the teachers you avoid"
    return key


def _why_left_out(goal: Goal, offers: list, held: list, locked: list, offer: Offer, closed: bool, search: bool) -> tuple:
    """(reason, looked): why a course whose sections fit alone is not in the best week, and whether it searched again to
    find out. The reason is the hours when it would pass them (fill mode keeps what you hold, so that is plain), or the
    firm rules of yours it fits without (each loosened alone, the rest kept: only when it fits no week with all of them
    kept, else another wanted course took its place). "" when it is none of these."""
    if goal.mode == "fill":
        base = sum(p.hours for p in held) + sum(p.hours for p in locked)
        if base + offer.hours > goal.hours_max:
            counted = (f"; the portal counts {goal.portal_extra:g} more than your courses, so its most of "
                       f"{goal.hours_max + goal.portal_extra:g} leaves {goal.hours_max:g}") if goal.portal_extra else ""
            return (f"left out: it would make {base + offer.hours:g} hours, more than the {goal.hours_max:g} allowed "
                    f"(you hold {base:g}{counted})"), False
    if not search or not goal.prefs.firm:
        return "", False
    fixes = []
    mine = [w for w in goal.wants if _match(offer, w)]                  # this course alone: the others do not compete for it
    alone = solve(replace(goal, substitutes=False, wants=mine), offers, held, keep=1, locked=locked, closed=closed,
                  budget=EXPLAIN_BUDGET)
    if alone.nodes > EXPLAIN_BUDGET:
        return "", True                                                 # no verdict from a look that ran out of nodes
    if alone.best is not None and any(p.code == offer.code for p in alone.best.picks):
        return "", True                                                 # it fits with every rule kept: something else took its place
    for key in goal.prefs.firm:
        loosened = replace(goal, substitutes=False, wants=mine, prefs=replace(goal.prefs, firm=tuple(k for k in goal.prefs.firm if k != key)))
        other = solve(loosened, offers, held, keep=1, locked=locked, closed=closed, budget=EXPLAIN_BUDGET, explain=False)
        if other.nodes > EXPLAIN_BUDGET:
            return "", True
        if other.best is not None and any(p.code == offer.code for p in other.best.picks):
            fixes.append(_firm_name(goal.prefs, key))
    if not fixes:
        return "", True
    return "left out: it fits only if you give up one of your firm rules: " + ", or ".join(fixes), True


def _missing(goal: Goal, offers: list, chosen: set, taken: set, why=None) -> list:
    """Why each wanted course is not in the best schedule."""
    out = []
    tried = 0
    for want in goal.wants:
        label = want.name or want.code
        offer = next((o for o in offers if _match(o, want)), None)
        if offer is None:
            out.append(Missing(label, "the portal does not offer it right now (or it is called something else)"))
        elif offer.code in taken or offer.code in chosen:
            continue
        elif _is_excluded(goal, offer.code, offer.name):
            out.append(Missing(label, "you excluded it"))
        elif not offer.allowed:
            out.append(Missing(label, f"the portal does not allow it: {offer.reason or 'not allowed'}"))
        elif not offer.seen:
            out.append(Missing(label, "the portal did not show the sections of all its parts (the lecture and "
                                      "the lab) this time: it is looked at again next time, or register it on the portal"))
        elif not offer.activities:
            out.append(Missing(label, "it has no sections yet"))
        elif not _combos(offer, ignore_closed=False, pin=goal.pins.get(offer.code)):
            out.append(Missing(label, "every section is closed or full"))
        elif not _combos(offer, ignore_closed=False, pin=goal.pins.get(offer.code), prefs=goal.prefs):
            out.append(Missing(label, "every open section breaks a rule you made firm"))
        else:
            reason = ""
            if why is not None:
                reason, looked = why(offer, tried < EXPLAINED)
                tried += looked
            out.append(Missing(label, reason or "left out: it clashes with something more important or would pass the maximum hours"))
    return out


# ---------------------------------------------------------------- how it reads

def grid(schedule: Schedule) -> list:
    """The week as rows: a row per time block, a column per day; X where there is nothing. Activity and online days say so: (activity), (online)."""
    cells: dict = {}
    for pick in schedule.picks:
        for slot in pick.slots():
            for day, held in slot.days:
                cells[(slot.start, slot.end, day)] = pick.name + ({rs.ACTIVITY: " (activity)", rs.ONLINE: " (online)"}.get(held, ""))
    if not cells:
        return ["(empty)"]
    days = [d for d in rs.WEEK if any(k[2] == d for k in cells)]
    blocks = sorted({(k[0], k[1]) for k in cells})
    rows = ["| Time | " + " | ".join(days) + " |", "|---|" + "---|" * len(days)]
    for start, end in blocks:
        rows.append(f"| {rs.clock(start)}-{rs.clock(end)} | " + " | ".join(cells.get((start, end, d), "X") for d in days) + " |")
    return rows


def describe(schedule: Schedule) -> str:
    on = ", ".join(schedule.days) or "no day"
    span = f"{rs.clock(schedule.first)}-{rs.clock(schedule.last)}" if schedule.first is not None else "-"
    text = f"{schedule.hours:g} hours, on campus {on}, {span}"
    return text + ("; gives up: " + "; ".join(schedule.violations) if schedule.violations else "")
