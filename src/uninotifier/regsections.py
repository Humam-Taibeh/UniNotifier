"""
What the portal's registration page says, as plain values — pure, no browser, no network.

The page lists courses, and for each course its sections. A section's time cell reads like
`[ 09:30_11:00 ] ح (و) ث (و)`: a time range, then days, each with how it is held:

  days   ح Sunday  ن Monday  ث Tuesday  ر Wednesday  خ Thursday  س Saturday
  held   (و) in person   (م) blended: the one day of the week you are on campus
         (ن) activity: no class, work done any time   (ك) online: a live lecture on Teams

So a blended course is on campus on its (م) day only, and a section on `ن (م) ر (ن)` means: Monday
on campus, Wednesday an activity (the same reading as the timetable's, schedule.CODE_MODES). Whether you must be on campus is `Slot.attends`; whether two things
clash in time is `overlaps` and counts every day, however it is held (the portal does the same).

The rows the driver reads out of the page are turned into values here (`parse_*`), so everything
that decides something works on these values and can be tested without the portal.
"""

import re
from dataclasses import dataclass

DAYS = {"س": "Sat", "ح": "Sun", "ن": "Mon", "ث": "Tue", "ر": "Wed", "خ": "Thu"}
WEEK = ("Sun", "Mon", "Tue", "Wed", "Thu", "Sat")           # the order a student reads a week in
IN_PERSON, ACTIVITY, BLENDED, ONLINE = "و", "ن", "م", "ك"
HELD = {IN_PERSON: "in person", ACTIVITY: "activity", BLENDED: "blended", ONLINE: "online"}

_TIME = re.compile(r"\[\s*(\d{1,2}):(\d{2})\s*_\s*(\d{1,2}):(\d{2})\s*\]([^\[]*)")
# a day's letter and how it is held, in brackets: و, م, ن, and ك (a live lecture on Teams: at its time, never a day on
# campus). An Arabic letter not known yet is read as in person: the day may be one you come, and the
# section keeps its time instead of disappearing from every week. The day's letter starts a word (never the end of
# one, as in 'مختبر (أ)')
_DAY = re.compile(r"(?<![ء-ي])([سحنثرخ])\s*\(\s*([ء-ي])\s*\)")
_HELD_AS = {held: held for held in HELD}
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _minutes(hours: str, minutes: str) -> int:
    return int(hours) * 60 + int(minutes)


def clock(minutes: int) -> str:
    """570 -> '9:30'"""
    return f"{minutes // 60}:{minutes % 60:02d}"


def parse_clock(text: str) -> int:
    """'09:30' or '9:30' -> 570"""
    hours, minutes = str(text).strip().split(":")
    return _minutes(hours, minutes)


@dataclass(frozen=True)
class Slot:
    """One weekly time range on some days: ((day, held), ...), start and end in minutes after midnight."""
    days: tuple
    start: int
    end: int

    def attends(self) -> tuple:
        """The days you are on campus (in person or the blended day)."""
        return tuple(d for d, held in self.days if held in (IN_PERSON, BLENDED))

    def label(self) -> str:
        days = " ".join(f"{d}{'' if held == IN_PERSON else ' (' + HELD[held] + ')'}" for d, held in self.days)
        return f"{days} {clock(self.start)}-{clock(self.end)}"


def parse_slots(text: str) -> tuple:
    """A time cell -> its slots (a cell can hold more than one range). Empty when it cannot be read: such a section is
    never picked, because nothing can be said about its clashes."""
    slots = []
    for m in _TIME.finditer((text or "").translate(_DIGITS)):
        days = tuple((DAYS[letter], _HELD_AS.get(held, IN_PERSON)) for letter, held in _DAY.findall(m.group(5)))
        start, end = _minutes(m.group(1), m.group(2)), _minutes(m.group(3), m.group(4))
        if days and 0 <= start < end <= 24 * 60:
            slots.append(Slot(days, start, end))
    return tuple(slots)


def overlaps(a: Slot, b: Slot) -> bool:
    """Same day (held any way) and the times cross; touching ends (11:00 and 11:00) do not clash."""
    days_a = {d for d, _ in a.days}
    return any(d in days_a for d, _ in b.days) and a.start < b.end and b.start < a.end


def is_lab(activity: str) -> bool:
    """A lab part of a course (عملي, مختبر): registered with its lecture, but students do not come for it. A part named
    lecture and lab at once (نظري/عملي) is a lecture."""
    text = str(activity or "")
    lab = "عملي" in text or "مختبر" in text or "lab" in text.lower()
    return lab and not ("نظري" in text or "lecture" in text.lower())


@dataclass(frozen=True)
class Section:
    number: str
    slots: tuple
    room: str
    teacher: str
    activity: str               # نظري (lecture) / عملي (lab) ...
    is_open: bool
    seats: int | None
    status: str                 # the page's word for it, kept for messages
    parts: tuple = ()           # a lecture that asks for a lab: ((activity, section number), ...) it may be taken with

    def usable(self) -> bool:
        """Open, with a seat (when the page says how many), and a time we could read."""
        return self.is_open and bool(self.slots) and (self.seats is None or self.seats > 0)


def _int(text: str) -> int | None:
    m = re.search(r"\d+", (text or "").translate(_DIGITS))
    return int(m.group()) if m else None


# A lecture whose course has a lab is answered, in the status column, with a sentence that asks for one of the lab's
# sections ("100091 : يجب تسجيل احدى شعب الانشطة الفرعية التالية ... Section : 1"), where a plain lecture says "open".
# That is a lecture you can take, as long as its seats say so.
PART_WORDS = ("الانشطة الفرعية", "الأنشطة الفرعية")


CLOSED_WORDS = ("مغلق", "ممتل", "غير مفتوح")


_PART_OF = re.compile(r"([ء-ي]+)\s*-\s*Section\s*:\s*(\d+)", re.I)
_PART_NAMES = ("عملي", "نظري", "مختبر")


def asks_for_part(status: str) -> bool:
    return any(word in status for word in PART_WORDS)


def part_sections(status: str) -> tuple:
    """The sections of its other part a lecture's sentence names ("... عملي - Section : 1"): ((activity, number), ...).
    The page glues the activity to the sentence before it, so a known name is taken from the end of the word."""
    found = []
    for word, number in _PART_OF.findall(status or ""):
        name = next((n for n in _PART_NAMES if word.endswith(n)), word)
        found.append((name, str(int(number.translate(_DIGITS)))))
    return tuple(found)


def parse_section(cells: list) -> Section | None:
    """The cells of one row of the sections table: [radio], section, time, room, teacher, activity, status, seats."""
    cells = [str(c or "").strip() for c in cells]
    if len(cells) >= 8 and not cells[0]:
        cells = cells[1:]
    if len(cells) < 7:
        return None
    number, time_cell, room, teacher, activity, status, seats = cells[:7]
    if not _int(number) or "لا يوجد" in number:
        return None
    is_open = ("مفتوح" in status and "غير" not in status) or (asks_for_part(status) and not any(word in status for word in CLOSED_WORDS))
    return Section(str(_int(number)), parse_slots(time_cell), room, teacher, activity, is_open, _int(seats), status,
                   part_sections(status) if asks_for_part(status) else ())


# ---------------------------------------------------------------- the course list and the schedule

@dataclass(frozen=True)
class CourseRow:
    code: str
    name: str
    hours: float
    college: str
    status: str                 # the page's sentence ('---' when nothing stops you)
    group: str
    has_sections: bool          # the sections button is there
    multi_activity: bool        # 'this course has more than one activity'

    @property
    def allowed(self) -> bool:
        """Nothing stops you registering it (the page shows '---')."""
        return self.status in ("", "---")

    @property
    def done(self) -> bool:
        return "اجتزت" in self.status or "إجتزت" in self.status or "معفى" in self.status

    @property
    def taken(self) -> bool:
        return "مسجل مسبقا" in self.status


def parse_course(cells: list, has_button: bool) -> CourseRow | None:
    cells = [str(c or "").strip() for c in cells]
    if len(cells) < 6 or not re.fullmatch(r"\d{5,8}", cells[0].translate(_DIGITS)):
        return None
    tail = " ".join(cells[6:])
    return CourseRow(cells[0], cells[1], float(_int(cells[2]) or 0), cells[3], cells[4], cells[5], has_button,
                     "اكثر من نشاط" in tail or "أكثر من نشاط" in tail)


@dataclass(frozen=True)
class Registered:
    code: str
    name: str
    hours: float
    section: str
    activity: str
    confirmed: bool             # 'مثبتة' (and not 'غير مثبتة')
    slots: tuple = ()           # when it meets, read from the row itself
    room: str = ""


def parse_registered(cells: list) -> Registered | None:
    """A row of the schedule table. The page has: code, name, hours, section, time, room, activity, college, state, button.
    An older, shorter shape (code, name, hours, section, activity, state) is read too."""
    cells = [str(c or "").strip() for c in cells]
    if len(cells) < 6 or not re.fullmatch(r"\d{5,8}", cells[0].translate(_DIGITS)):
        return None
    if len(cells) >= 9:
        time_cell, room, activity, state = cells[4], cells[5], cells[6], cells[8]
    else:
        time_cell, room, activity, state = "", "", cells[4], cells[5]
    return Registered(cells[0], cells[1], float(_int(cells[2]) or 0), str(_int(cells[3]) or ""), activity,
                      "مثبتة" in state and "غير" not in state, parse_slots(time_cell), room)
