"""
Personal reminders: notes you set in the app (Reminders, or the bell on an update), told in the app and on your
phone at the exact minute.

When: Next Campus Day (an hour before the first class on campus of the next campus day — Sunday to Wednesday, and
Thursday for a student who is on campus then), Before Next Lecture (30 min before the course's next lecture there;
online sessions, activity slots and weekend labs don't count), or a day and time you pick.

Delivery: the bot's 20-second clock sends what is due; the scheduled monitor
does the same as a fallback when the bot is down. A delivered reminder is an
exclusively-created marker file (as in lectures.py), so it goes out once even
with both running. reminders.json is written only by the bot.
"""

import functools
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

from uninotifier import daily
from uninotifier import failsafe
from uninotifier import notifier
from uninotifier import schedule
from uninotifier import userdata
from uninotifier.notifier import escape_md
from uninotifier import paths

log = logging.getLogger("uninotifier")

STATE_FILE = paths.DATA / "reminders.json"
CLAIM_DIR = paths.DATA / "reminders_sent"
KEEP_DELIVERED_SECONDS = 7 * 86400
CAMPUS_LEAD = timedelta(hours=1)          # before the first in-person class of the day
LECTURE_LEAD = timedelta(minutes=30)      # before the next class
CAMPUS_DAYS = ("sun", "mon", "tue", "wed")   # the regular university days; Fri and Sat never count, Thu see below
CAMPUS_MODES = ("In-Person", "Blended")      # online sessions and activity slots are not on campus
SNOOZE = timedelta(hours=1)
LATE_SECONDS = 10 * 60                   # an exam notice later than this no longer says its usual "to go"
NOTE_LIMIT = 2000                        # a note made from an update keeps its whole wording
# An exam-like reminder is kept once but tells you three times: 24 hours before, 1 hour before, and when it starts.
# What counts as an exam: the note says exam / midterm / quiz in English, or امتحان / اختبار / ميد / كويز in Arabic
# ("ميد" only as a word of its own — not ميدان or ميديا — with the usual prefixes ال بال وال لل).
EXAM_RE = re.compile(r"امتحان|اختبار|كويز|(?<![؀-ۿ])(?:ال|بال|وال|لل)?ميد(?![؀-ۿ])"
                     r"|\b(?:exams?|mid-?terms?|quiz(?:zes)?)\b", re.I)
EXAM_LEADS = (timedelta(hours=24), timedelta(hours=1))
LEAD_TITLES = {24: "*Reminder — 24 hours to go*", 1: "*Reminder — 1 hour to go*", 0: "*Reminder — starting now*"}

# ------------------------------------------------------------------- store
#
# reminders.json is written only by the bot, but by more than one of its threads (the web app's server answers each
# request on its own): each change is one read-modify-write under _lock, so two at once cannot lose one.

_lock = threading.RLock()


def _locked(change):
    @functools.wraps(change)
    def run(*args, **kwargs):
        with _lock:
            return change(*args, **kwargs)
    return run


def load() -> dict:
    state = userdata.load(STATE_FILE, "your reminders")
    state.setdefault("next_id", 1)
    state.setdefault("items", [])
    return state


def save(state: dict) -> None:
    userdata.save(STATE_FILE, state)


@_locked
def add(note: str, due: float, course: str | None = None, url: str | None = None) -> dict:
    state = load()
    item = {"id": state["next_id"], "note": note.strip()[:NOTE_LIMIT], "due": due,
            "course": course, "url": url, "created": time.time()}
    state["next_id"] += 1
    state["items"].append(item)
    prune(state)
    save(state)
    return item


def get(reminder_id: int) -> dict | None:
    return next((r for r in load()["items"] if r["id"] == reminder_id), None)


@_locked
def remove(reminder_id: int) -> dict | None:
    state = load()
    found = next((r for r in state["items"] if r["id"] == reminder_id), None)
    if found:
        state["items"].remove(found)
        save(state)
    return found


@_locked
def update(reminder_id: int, note: str | None = None, due: float | None = None) -> dict | None:
    """Change a reminder's text and/or time (it keeps its place, course and original post). A new time is a new
    delivery (see _key), so it goes out at the new time even if the old one was close."""
    state = load()
    found = next((r for r in state["items"] if r["id"] == reminder_id), None)
    if found:
        if note is not None and note.strip():
            found["note"] = note.strip()[:NOTE_LIMIT]
        if due is not None:
            found["due"] = due
            found["stages_from"] = time.time()       # a new time: the early notices of the old one do not come back
        save(state)
    return found


@_locked
def snooze(reminder_id: int, now: float | None = None) -> dict | None:
    """One hour later than it would come: an hour after its time, or after now once that time has passed (a reminder
    for next month moves to an hour after its own time, never to an hour from now)."""
    state = load()
    found = next((r for r in state["items"] if r["id"] == reminder_id), None)
    if found:
        found["due"] = max(float(found["due"]), now or time.time()) + SNOOZE.total_seconds()
        found["stages_from"] = now or time.time()     # snoozed: only its new time counts, not the early notices
        save(state)
    return found


def prune(state: dict, now: float | None = None) -> None:
    """Forget reminders delivered more than a week ago."""
    cutoff = (now or time.time()) - KEEP_DELIVERED_SECONDS
    gone = [r for r in state["items"] if delivered(r) and r["due"] < cutoff]
    state["items"] = [r for r in state["items"] if r not in gone]


def pending(now: float | None = None) -> list[dict]:
    """Reminders still to come (or due and not yet sent), soonest first."""
    return sorted((r for r in load()["items"] if not delivered(r)), key=lambda r: r["due"])


# ------------------------------------------------------------------ timing

def _class_starts(sch: dict, now: datetime, days: int = 14):
    """(start datetime, lecture) for every in-person class on a campus day in
    the coming `days`."""
    counted = campus_days(sch.get("days", {}))
    for offset in range(days):
        day = (now + timedelta(days=offset)).date()
        key = schedule.DAY_KEYS[day.weekday()]
        if key not in counted:
            continue
        for lec in sch.get("days", {}).get(key, []):
            if lec["mode"] in CAMPUS_MODES:
                h, m = map(int, lec["start"].split(":"))
                yield datetime.combine(day, datetime.min.time()).replace(hour=h, minute=m), lec


def campus_days(week: dict) -> tuple[str, ...]:
    """CAMPUS_DAYS, and Thursday for a student who has a class in person on it (not every faculty keeps it free)."""
    on_campus = any(lec.get("mode") in CAMPUS_MODES for lec in week.get("thu", []))
    return (*CAMPUS_DAYS, "thu") if on_campus else CAMPUS_DAYS


def next_campus_day(now: datetime | None = None, sch: dict | None = None) -> datetime | None:
    """An hour before the first in-person class of the next campus day."""
    now = now or datetime.now()
    sch = sch or schedule.load_schedule()
    firsts: dict[date, datetime] = {}
    for start, _ in _class_starts(sch, now):
        firsts[start.date()] = min(firsts.get(start.date(), start), start)
    times = sorted(t - CAMPUS_LEAD for t in firsts.values() if t - CAMPUS_LEAD > now)
    return times[0] if times else None


def before_next_lecture(course: str | None, now: datetime | None = None,
                        sch: dict | None = None) -> tuple[datetime, str] | None:
    """(time, course) 30 min before the course's next in-person lecture — the
    next one of any course when it has none (an online course) or none is given."""
    now = now or datetime.now()
    sch = sch or schedule.load_schedule()
    slots = sorted((start - LECTURE_LEAD, lec["course"]) for start, lec in _class_starts(sch, now)
                   if start - LECTURE_LEAD > now)
    own = [s for s in slots if course and s[1] == course]
    return (own or slots or [None])[0]


def when_text(ts: float) -> str:
    """'Wed 14 Oct · 6:00 PM'."""
    dt = datetime.fromtimestamp(ts)
    return f"{short_day(dt.date())} {daily.MONTHS[dt.month - 1]} · {notifier.clock12(dt.hour, dt.minute)}"


def short_day(day: date) -> str:
    """'Wed 14' (English whatever the system locale)."""
    return f"{daily.WEEKDAYS[day.weekday()][:3]} {day.day}"

# ---------------------------------------------------------------- delivery

def _key(item: dict) -> str:
    return f"{item['id']}-{int(item['due'])}"        # a snoozed reminder is a new delivery


def is_exam(item: dict) -> bool:
    """Does the note speak of an exam, a midterm or a quiz (see EXAM_RE)?"""
    return bool(EXAM_RE.search(item.get("note") or ""))


def _hours(lead: timedelta) -> int:
    return int(lead.total_seconds() // 3600)


def _stage_key(item: dict, lead: timedelta) -> str:
    """The delivery marker of one notice. The one at the reminder's own time keeps the plain key (so a reminder
    sent before notices existed is still a sent one); the early notices add -24h / -1h."""
    return _key(item) if not lead else f"{_key(item)}-{_hours(lead)}h"


def _stages(item: dict) -> list[tuple[timedelta, float]]:
    """(lead, when) of every notice this reminder gives, earliest first, the one at its own time last. An exam
    reminder gives 24 h and 1 h before as well — but not a notice whose time had already passed when the
    reminder was set (or last moved): an exam set for tomorrow is not announced "24 hours to go" at once."""
    own = (timedelta(0), float(item["due"]))
    if not is_exam(item):
        return [own]
    floor = item.get("stages_from") or item.get("created") or 0
    early = [(lead, item["due"] - lead.total_seconds()) for lead in EXAM_LEADS]
    return [(lead, when) for lead, when in early if when >= floor] + [own]


def delivered(item: dict) -> bool:
    return (CLAIM_DIR / f"{_key(item)}.sent").exists()           # the notice at its own time is the last one


def _stage_sent(item: dict, lead: timedelta) -> bool:
    return (CLAIM_DIR / f"{_stage_key(item, lead)}.sent").exists()


def _claim(item: dict, lead: timedelta = timedelta(0)) -> bool:
    return daily.claim_in(CLAIM_DIR, _stage_key(item, lead), pending=True)       # confirmed once it is out


def _confirm(item: dict, lead: timedelta = timedelta(0)) -> None:
    daily.confirm_in(CLAIM_DIR, _stage_key(item, lead))


def _release(item: dict, lead: timedelta = timedelta(0)) -> None:
    daily.release_in(CLAIM_DIR, _stage_key(item, lead))


def _span(seconds: float) -> str:
    minutes = round(seconds / 60)
    if minutes < 90:
        return "1 hour" if 55 <= minutes <= 65 else f"{max(1, minutes)} min"
    return f"{round(minutes / 60)} hours"


def _exam_title(due: float, lead: timedelta, now: float) -> str:
    """The notice's usual title, unless it goes out late (the PC was off or asleep): then what is really left."""
    left = due - now
    if lead.total_seconds() - left <= LATE_SECONDS:
        return LEAD_TITLES[_hours(lead)]
    return f"*Reminder — {_span(left)} to go*" if lead else "*Reminder — its time has passed*"


def message(item: dict, lead: timedelta = timedelta(0), now: float | None = None) -> str:
    title = _exam_title(item["due"], lead, time.time() if now is None else now) if is_exam(item) else "*Reminder*"
    lines = [title, "", f"{escape_md(item['note'])}"]
    if item.get("course"):
        lines.append(escape_md(item['course']))
    lines.append(f"*Set for:* {when_text(item['due'])}")
    return "\n".join(lines)


def send_due(now: float | None = None) -> int:
    """Send every notice whose time has come; returns how many went out. Of the notices of one reminder that are
    due together (the bot was off) only the latest is sent — "24 hours to go" is not told 10 minutes before."""
    now = now or time.time()
    sent = 0
    for item in load()["items"]:
        if delivered(item):                             # told at its own time already: no early notice comes after it
            continue
        due_now = [(lead, when) for lead, when in _stages(item) if when <= now and not _stage_sent(item, lead)]
        if not due_now:
            continue
        for lead, _ in due_now[:-1]:                    # missed ones are marked as passed, quietly
            if daily.claim_in(CLAIM_DIR, _stage_key(item, lead)):
                log.info("Reminder %s: the %s h notice had passed — skipped", item["id"], _hours(lead))
        lead = due_now[-1][0]
        if not _claim(item, lead):
            continue
        text = message(item, lead, now)
        try:
            ok = notifier.send_message(text)
        except Exception as e:
            log.exception("Reminder %s failed", item["id"])
            failsafe.bug("reminders", "A reminder could not be sent", e, "It is tried again on the next tick.")
            ok = False
        if ok:
            _confirm(item, lead)
            from uninotifier import feed
            feed.record("reminder", text, item.get("url"))   # the phone told now; Open: its Moodle page; never raises
            sent += 1
            log.info("Sent reminder %s (%s h before)", item["id"], _hours(lead))
        else:
            _release(item, lead)                        # try again on the next tick
    return sent
