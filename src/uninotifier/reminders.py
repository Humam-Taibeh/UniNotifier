"""
Personal reminders: notes the user schedules from the chat, delivered as a
push notification at the exact minute.

Where they come from:
  ➕ New Custom Reminder   (Upcoming Tasks & Reminders, /remind) — a typed note
  📌 Add to Reminders      under an announcement, forum post or course page;
                           the monitor files what the button refers to in
                           reminder_sources.json, since a button carries only
                           a short key ("p<post id>" / "i<cmid>")

When: 🏫 Next Campus Day (an hour before the first in-person class of the next
campus day — Sunday to Wednesday, the university's regular days), ⏰ Before
Next Lecture (30 min before the course's next in-person lecture on those days;
online sessions, activity slots and weekend labs don't count), or 🗓️ a day and
time picked with buttons.

A reminder pinned from a message remembers that message's Telegram id: it is
delivered as a reply to it (the announcement is quoted right in the
notification), and 🔗 View Original Post in Upcoming Tasks jumps back to it.

Delivery: the bot's 20-second clock sends what is due; the scheduled monitor
does the same as a fallback when the bot is down. A delivered reminder is an
exclusively-created marker file (as in lectures.py), so it goes out once even
with both running. reminders.json is written only by the bot.
"""

import functools
import json
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

from uninotifier import daily
from uninotifier import failsafe
from uninotifier import fileio
from uninotifier import notifier
from uninotifier import schedule
from uninotifier import userdata
from uninotifier.notifier import escape_md
from uninotifier import paths

log = logging.getLogger("uninotifier")

STATE_FILE = paths.DATA / "reminders.json"
SOURCES_FILE = paths.DATA / "reminder_sources.json"
CLAIM_DIR = paths.DATA / "reminders_sent"
KEEP_SOURCES = 300
KEEP_DELIVERED_SECONDS = 7 * 86400
CAMPUS_LEAD = timedelta(hours=1)          # before the first in-person class of the day
LECTURE_LEAD = timedelta(minutes=30)      # before the next class
CAMPUS_DAYS = ("sun", "mon", "tue", "wed")   # the regular university days; Thu–Sat never count
CAMPUS_MODE = "In-Person"                    # online sessions and activity slots are not on campus
HOURS = ("08:00", "09:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00", "22:00")
SNOOZE = timedelta(hours=1)
NOTE_LIMIT = 1500                        # a pinned post keeps its whole wording
SHOTS_DIR = paths.DATA / "reminder_shots"   # the pictures of a pinned post, kept so it can be shown again

# An exam-like reminder is kept once but tells you three times: 24 hours before, 1 hour before, and when it starts.
# What counts as an exam: the note says exam / midterm / quiz in English, or امتحان / اختبار / ميد / كويز in Arabic
# ("ميد" only as a word of its own — not ميدان or ميديا — with the usual prefixes ال بال وال لل).
EXAM_RE = re.compile(r"امتحان|اختبار|كويز|(?<![؀-ۿ])(?:ال|بال|وال|لل)?ميد(?![؀-ۿ])"
                     r"|\b(?:exams?|mid-?terms?|quiz(?:zes)?)\b", re.I)
EXAM_LEADS = (timedelta(hours=24), timedelta(hours=1))
LEAD_TITLES = {24: "⏳ *Reminder — 24 hours to go*", 1: "⏰ *Reminder — 1 hour to go*", 0: "🚨 *Reminder — starting now*"}

PIN_BUTTON = "📌 Add to Reminders"
TIME_RE = re.compile(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|ص|م)?\s*", re.I)


# ------------------------------------------------------------------- store
#
# reminders.json is written only by the bot, but by more than one of its threads (the chat's answer workers, the
# web app's server): each change is one read-modify-write under _lock, so two at once cannot lose one.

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
def add(note: str, due: float, course: str | None = None, url: str | None = None,
        message_id: int | None = None, key: str | None = None) -> dict:
    """message_id: the chat message the 📌 was tapped on (None for a typed note). key: what the 📌 referred to —
    its pictures are copied to the reminder, which then keeps them until it is deleted."""
    state = load()
    item = {"id": state["next_id"], "note": note.strip()[:NOTE_LIMIT], "due": due,
            "course": course, "url": url, "message_id": message_id, "created": time.time()}
    kept = _copy_source_shots(key, item["id"]) if key else 0
    if kept:
        item["shots"] = kept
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
        _drop_shots(found["id"])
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
    for r in gone:
        _drop_shots(r["id"])


def _safe_key(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", key)[:60] or "x"


def _copy_source_shots(key: str, reminder_id: int) -> int:
    """The pictures filed with a 📌 -> the reminder's own folder. Returns how many."""
    import shutil
    src = SHOTS_DIR / f"src-{_safe_key(key)}"
    files = sorted(src.glob("*.png"), key=lambda f: int(f.stem)) if src.is_dir() else []
    if not files:
        return 0
    dest = SHOTS_DIR / f"r{reminder_id}"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for n, f in enumerate(files, 1):
            shutil.copyfile(f, dest / f"{n}.png")
    except OSError as e:
        log.exception("Could not keep the pictures of reminder %s", reminder_id)
        failsafe.bug("reminders", "A reminder's picture could not be kept", e, "The reminder works; 🖼️ Show Original is missing.")
        return 0
    return len(files)


def _drop_shots(reminder_id: int) -> None:
    import shutil
    shutil.rmtree(SHOTS_DIR / f"r{reminder_id}", ignore_errors=True)


@_locked
def keep_shots(reminder_id: int, pngs: list[bytes]) -> None:
    """Keep pictures with a reminder that has none yet (taken from its page again)."""
    state = load()
    found = next((r for r in state["items"] if r["id"] == reminder_id), None)
    if not found or not pngs:
        return
    folder = SHOTS_DIR / f"r{reminder_id}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for n, png in enumerate(pngs, 1):
            (folder / f"{n}.png").write_bytes(png)
    except OSError as e:
        log.exception("Could not keep the pictures of reminder %s", reminder_id)
        failsafe.bug("reminders", "A reminder's picture could not be kept", e, "The picture is taken again next time.")
        return
    found["shots"] = len(pngs)
    save(state)


def shots_of(reminder_id: int) -> list[bytes]:
    """The pictures kept with a reminder (an announcement's screenshot), in order."""
    folder = SHOTS_DIR / f"r{reminder_id}"
    try:
        return [f.read_bytes() for f in sorted(folder.glob("*.png"), key=lambda f: int(f.stem))] if folder.is_dir() else []
    except (OSError, ValueError):
        return []


def pending(now: float | None = None) -> list[dict]:
    """Reminders still to come (or due and not yet sent), soonest first."""
    return sorted((r for r in load()["items"] if not delivered(r)), key=lambda r: r["due"])


# ----------------------------------------------------------------- sources

def remember_source(key: str, note: str, course: str | None, url: str | None, shots=()) -> None:
    """What a 📌 button refers to (written by the monitor when it sends one). Its pictures are kept too:
    a reminder made from it can show the original again."""
    if shots:
        import shutil
        folder = SHOTS_DIR / f"src-{_safe_key(key)}"
        shutil.rmtree(folder, ignore_errors=True)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for n, png in enumerate(shots, 1):
                (folder / f"{n}.png").write_bytes(png)
        except OSError as e:
            log.exception("Could not keep the pictures of %s", key)
            failsafe.bug("reminders", "An announcement's picture could not be kept", e, "📌 still works; 🖼️ Show Original will be missing.")
    try:
        sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sources = {}
    sources[key] = {"note": note.strip()[:NOTE_LIMIT], "course": course, "url": url, "at": time.time()}
    if len(sources) > KEEP_SOURCES:
        import shutil
        for old in sorted(sources, key=lambda k: sources[k]["at"])[:len(sources) - KEEP_SOURCES]:
            del sources[old]
            shutil.rmtree(SHOTS_DIR / f"src-{_safe_key(old)}", ignore_errors=True)    # its pictures go with it
    fileio.write_json_atomic(SOURCES_FILE, sources)


def source(key: str) -> dict | None:
    try:
        return json.loads(SOURCES_FILE.read_text(encoding="utf-8")).get(key)
    except (OSError, ValueError):
        return None


def pin_row(key: str) -> list[dict]:
    return [{"text": PIN_BUTTON, "callback_data": f"rem:s:{key}"}]


# ------------------------------------------------------------------ timing

def _class_starts(sch: dict, now: datetime, days: int = 14):
    """(start datetime, lecture) for every in-person class on a campus day in
    the coming `days`."""
    for offset in range(days):
        day = (now + timedelta(days=offset)).date()
        key = schedule.DAY_KEYS[day.weekday()]
        if key not in CAMPUS_DAYS:
            continue
        for lec in sch.get("days", {}).get(key, []):
            if lec["mode"] == CAMPUS_MODE:
                h, m = map(int, lec["start"].split(":"))
                yield datetime.combine(day, datetime.min.time()).replace(hour=h, minute=m), lec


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


def parse_time(text: str) -> tuple[int, int]:
    """'18:45', '6:45 pm', '6pm', '9' -> (hour, minute). Raises ValueError."""
    match = TIME_RE.fullmatch(text or "")
    if not match:
        raise ValueError("Send a time like 18:45 or 6:45 PM.")
    hour, minute, half = int(match.group(1)), int(match.group(2) or 0), (match.group(3) or "").lower()
    if half in ("pm", "م") and hour < 12:
        hour += 12
    elif half in ("am", "ص") and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("That isn't a time of day — e.g. 18:45 or 6:45 PM.")
    return hour, minute


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NUMERIC_DATE = re.compile(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?:\s*[/\-.]\s*(\d{2,4}))?")
_NAMED_DATE = re.compile(r"(\d{1,2})\s*([a-z]{3,9})(?:\s+(\d{4}))?|([a-z]{3,9})\s*(\d{1,2})(?:\s*,?\s*(\d{4}))?")
_DATE_HELP = "Send a date like 26/11, 26/11/2026 or 26 Nov."


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str, today: date | None = None) -> date:
    """'26/11', '26-11-2026', '26.11', '26 Nov', 'Nov 26', '26 November 2026' -> a date, day first
    (Arabic digits too). Without a year it is the next such day: this year, or next year when this
    year's has passed. Raises ValueError with what to send instead."""
    today = today or date.today()
    raw = (text or "").translate(_ARABIC_DIGITS).strip().lower()
    day = month = year = None
    numeric = _NUMERIC_DATE.fullmatch(raw)
    named = _NAMED_DATE.fullmatch(raw)
    if numeric:
        day, month, year = int(numeric.group(1)), int(numeric.group(2)), numeric.group(3)
    elif named:
        first, word, y1, word2, second, y2 = named.groups()
        name = word or word2
        number = first or second
        month = next((i + 1 for i, m in enumerate(daily.MONTHS) if name[:3] == m.lower()), None)
        if month is None:
            raise ValueError(f"I don't know the month “{name}”. {_DATE_HELP}")
        day, year = int(number), y1 or y2
    else:
        raise ValueError(_DATE_HELP)
    if year:
        year = int(year)
        year += 2000 if year < 100 else 0
    try:
        date(2024, month, day)                       # does the day exist at all (29 Feb does, in a leap year)
        found = date(year, month, day) if year else next(
            d for d in (_safe_date(y, month, day) for y in range(today.year, today.year + 5)) if d and d >= today)
    except (ValueError, StopIteration):
        raise ValueError(f"There is no such date. {_DATE_HELP}") from None
    if found < today:
        raise ValueError("That day has already passed — send a later date.")
    return found


def when_text(ts: float) -> str:
    """'Wed 14 Oct · 6:00 PM'."""
    dt = datetime.fromtimestamp(ts)
    return f"{short_day(dt.date())} {daily.MONTHS[dt.month - 1]} · {notifier.clock12(dt.hour, dt.minute)}"


def short_day(day: date) -> str:
    """'Wed 14' (English whatever the system locale)."""
    return f"{daily.WEEKDAYS[day.weekday()][:3]} {day.day}"


def day_choices(now: datetime | None = None) -> list[tuple[str, date]]:
    """(button label, day) for the day picker: Today (while hours remain),
    Tomorrow, Next Sunday, then the rest of the coming week."""
    now = now or datetime.now()
    today = now.date()
    picks: list[tuple[str, date]] = []
    if now.hour < 22:
        picks.append(("Today", today))
    picks.append(("Tomorrow", today + timedelta(days=1)))
    sunday = today + timedelta(days=(6 - today.weekday()) % 7 or 7)
    picks.append(("Next Sunday", sunday))
    seen = {d for _, d in picks}
    for offset in range(2, 9):
        day = today + timedelta(days=offset)
        if day not in seen:
            picks.append((short_day(day), day))
    return picks


def hour_choices(day: date, now: datetime | None = None) -> list[str]:
    now = now or datetime.now()
    return [h for h in HOURS
            if datetime.combine(day, datetime.min.time()).replace(hour=int(h[:2])) > now]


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


def message(item: dict, lead: timedelta = timedelta(0)) -> tuple[str, list]:
    title = LEAD_TITLES[_hours(lead)] if is_exam(item) else "⏰ *Reminder*"
    lines = [title, "", f"📝 {escape_md(item['note'])}"]
    if item.get("course"):
        lines.append(f"📘 *Course:* {escape_md(item['course'])}")
    lines.append(f"🕐 *Set for:* {when_text(item['due'])}")
    rows = [[{"text": "🌐 Open on Moodle", "url": item["url"]}]] if item.get("url") else []
    if not lead:                       # an early notice has no Snooze / Done: tapping Done would end the notices to come
        rows.append([{"text": "⏰ Snooze 1 h", "callback_data": f"rem:z:{item['id']}"},
                     {"text": "✅ Done", "callback_data": f"rem:done:{item['id']}"}])
    return "\n".join(lines), rows


def send_due(token: str, chat_id: str, now: float | None = None) -> int:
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
        text, rows = message(item, lead)
        try:
            ok = notifier.send_message(token, chat_id, text, rows=rows, reply_to=item.get("message_id"))
        except Exception as e:
            log.exception("Reminder %s failed", item["id"])
            failsafe.bug("reminders", "A reminder could not be sent", e, "It is tried again on the next tick.")
            ok = False
        if ok:
            _confirm(item, lead)
            from uninotifier import feed
            feed.record("reminder", text)               # the phone too (web app); never raises
            sent += 1
            log.info("Sent reminder %s (%s h before)", item["id"], _hours(lead))
        else:
            _release(item, lead)                        # try again on the next tick
    return sent
