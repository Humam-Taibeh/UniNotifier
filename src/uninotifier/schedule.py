"""
Class-schedule reminders, driven by schedule.json:
  - a text-only reminder N minutes before each online lecture
  - an actionable alert when it starts

Pure logic: `due_messages` returns what is due for a given moment; lectures.py
sends it (adding the join link to the start-of-lecture alert) and makes sure
nothing repeats.
"""

import copy
import hashlib
import json
import logging
import re
from datetime import date, datetime, timedelta
from functools import lru_cache

from uninotifier import coursenames, failsafe, fileio, paths
from uninotifier.archive import course_folder_name
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")

SCHEDULE_FILE = paths.SCHEDULE_FILE
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # datetime.weekday() order
MODE_EMOJI = {"In-Person": "🏫", "Blended": "🔀", "Online": "💻", "Activity": "🧩"}

# ZUJ writes a section's meetings as "[ 09:30_11:00 ] ن (و) ر (ك)": the time, then each day's
# letter with that day's teaching mode in brackets (the portal's timetable, some Moodle names).
CODE_DAYS = {"ح": "sun", "ن": "mon", "ث": "tue", "ر": "wed", "خ": "thu", "ج": "fri", "س": "sat"}
CODE_MODES = {"و": "In-Person",     # وجاهي: at the university
              "م": "Blended",       # the in-person day of a blended (مدمج) course
              "ن": "Activity",      # نشاط: no class, work the instructor sets
              "ك": "Online"}        # إلكتروني: a live lecture on Teams
_CODE_SLOT = re.compile(r"\[\s*(\d{1,2}:\d{2})\s*_\s*(\d{1,2}:\d{2})\s*\]((?:\s*[%s]\s*\(\s*[%s]\s*\))+)"
                        % ("".join(CODE_DAYS), "".join(CODE_MODES)))
_CODE_DAY = re.compile(r"([%s])\s*\(\s*([%s])\s*\)" % ("".join(CODE_DAYS), "".join(CODE_MODES)))


VIRTUAL_HALL = "60"       # the portal's "قاعة وهمية" (virtual hall): a section held there has no room at the university


def virtual_room(room: str | None) -> bool:
    """The room the portal lists is only the virtual hall ("60", never "60-م9104": that one has a real room too)."""
    parts = [part for part in re.split(r"[\s\-]+", str(room or "").strip()) if part]
    return bool(parts) and all(part == VIRTUAL_HALL for part in parts)


def held_mode(mode: str, room: str | None) -> str:
    """The mode a meeting really has, given the room the portal lists. A section whose only room is the virtual
    hall is not held on campus, whatever the day's letter says: its day is an activity (work done any time), so it
    is no day at the university and no lecture to remind of. A live lecture on Teams (ك) stays online."""
    return "Activity" if mode in ("In-Person", "Blended") and virtual_room(room) else mode


def parse_codes(text: str) -> list[dict]:
    """Every meeting written in ZUJ's codes: "[ 09:30_11:00 ] ن (ن) ر (ك)" ->
    [{"day": "mon", "start": "09:30", "end": "11:00", "mode": "Activity"},
     {"day": "wed", "start": "09:30", "end": "11:00", "mode": "Online"}]."""
    found = []
    for start, end, days in _CODE_SLOT.findall(text or ""):
        for day, mode in _CODE_DAY.findall(days):
            found.append({"day": CODE_DAYS[day], "start": start.zfill(5), "end": end.zfill(5),
                          "mode": CODE_MODES[mode]})
    return found


LAST_GOOD_FILE = paths.DATA / "schedule.last_good.json"     # the newest copy that passed validate()
AUTO_FILE = paths.DATA / "schedule.auto.json"               # built from the portal (autoschedule.py): used when there is no schedule.json

KNOWN_KEYS = {"semester", "lecture_reminder_minutes", "remind_modes", "link_modes",
              "portal_aliases", "course_codes", "teachers", "days", "finals", "degree_hours",
              "auto_check_in"}
_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _text_map(value, allow_list: bool = False) -> bool:
    ok = lambda v: isinstance(v, str) or (allow_list and isinstance(v, list) and all(isinstance(i, str) for i in v))
    return isinstance(value, dict) and all(isinstance(k, str) and ok(v) for k, v in value.items())


def validate(data) -> list[str]:
    """Everything wrong with a parsed schedule.json, as plain sentences (an empty
    list = fine). Strict on purpose: a misspelt setting or a lecture without an end
    time would otherwise be ignored — or raise — and take the reminders with it."""
    if not isinstance(data, dict):
        return ["the file must hold one JSON object ({ ... })"]
    errors = [f'unknown setting "{key}" (misspelt?)' for key in data
              if not key.startswith("_") and key not in KNOWN_KEYS]

    days = data.get("days")
    if not isinstance(days, dict):
        errors.append('"days" is missing or is not an object')
        days = {}
    for day, lectures in days.items():
        if day not in DAY_KEYS:
            errors.append(f'"days": unknown day "{day}" (use {", ".join(DAY_KEYS)})')
            continue
        if not isinstance(lectures, list):
            errors.append(f'"{day}" must be a list of lectures')
            continue
        for n, lec in enumerate(lectures, 1):
            where = f"{day} #{n}"
            if not isinstance(lec, dict):
                errors.append(f"{where}: must be an object")
                continue
            for field in ("start", "end", "course", "course_ar", "section", "mode"):
                if not isinstance(lec.get(field), str) or not lec[field].strip():
                    errors.append(f'{where}: "{field}" is missing')
            times = [lec.get(f) for f in ("start", "end")]
            for field, value in zip(("start", "end"), times):
                if isinstance(value, str) and value.strip() and not _TIME.match(value):
                    errors.append(f'{where}: "{field}" must look like 09:30 (24-hour), not "{value}"')
            if all(isinstance(t, str) and _TIME.match(t) for t in times) and times[0] >= times[1]:
                errors.append(f"{where}: it ends ({times[1]}) before it starts ({times[0]})")
            if isinstance(lec.get("mode"), str) and lec["mode"] not in MODE_EMOJI:
                errors.append(f'{where}: "mode" must be one of {", ".join(MODE_EMOJI)}, not "{lec["mode"]}"')
            for field in ("label", "place"):
                if field in lec and not isinstance(lec[field], str):
                    errors.append(f'{where}: "{field}" must be text')

    minutes = data.get("lecture_reminder_minutes", 60)
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 720:
        errors.append('"lecture_reminder_minutes" must be a whole number from 1 to 720')
    for key in ("remind_modes", "link_modes"):
        if key in data and not (isinstance(data[key], list) and all(m in MODE_EMOJI for m in data[key])):
            errors.append(f'"{key}" must be a list of: {", ".join(MODE_EMOJI)}')
    if "auto_check_in" in data and not isinstance(data["auto_check_in"], bool):
        errors.append('"auto_check_in" must be true or false')
    degree = data.get("degree_hours")
    if degree is not None and (isinstance(degree, bool) or not isinstance(degree, (int, float)) or not 30 <= degree <= 400):
        errors.append('"degree_hours" must be null or the number of credit hours of the whole degree plan (30 to 400)')
    if "semester" in data and not isinstance(data["semester"], str):
        errors.append('"semester" must be text')
    for key in ("portal_aliases", "course_codes"):
        if key in data and not _text_map(data[key]):
            errors.append(f'"{key}" must map text to text')
    if "teachers" in data and not _text_map(data["teachers"], allow_list=True):
        errors.append('"teachers" must map a course to a name (or a list of names)')

    if "finals" in data:
        finals = data["finals"]
        if not isinstance(finals, dict):
            errors.append('"finals" must be an object: {"from": "2027-01-04", "to": "2027-01-31", ...}')
        else:
            try:
                start, end = date.fromisoformat(finals["from"]), date.fromisoformat(finals["to"])
                if end < start:
                    errors.append('"finals": "to" is before "from"')
            except (KeyError, TypeError, ValueError):
                errors.append('"finals" needs "from" and "to" as YYYY-MM-DD dates')
            interval = finals.get("interval_minutes", 30)
            if isinstance(interval, bool) or not isinstance(interval, int) or not 1 <= interval <= 1440:
                errors.append('"finals": "interval_minutes" must be a whole number from 1 to 1440')
    return errors


_read = {"path": None, "text": None, "data": None}   # the last file content seen and the schedule it gave
_good: dict | None = None                            # the newest valid schedule seen by this process
_broken = False                                      # the file on disk is currently reported as broken


def _last_good_from_disk() -> dict | None:
    try:
        data = json.loads(LAST_GOOD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if not validate(data) else None


def _auto_text() -> str | None:
    """The timetable the bot built from the portal (autoschedule.py), as text — None when there is
    none, or it would not pass validate() (then it is as if it were not there)."""
    try:
        text = AUTO_FILE.read_text(encoding="utf-8")
        return text if not validate(json.loads(text)) else None
    except (OSError, ValueError):
        return None


def auto_check_in(current: dict | None = None) -> bool:
    """Automatic attendance check-in is switched on. AUTO_CHECK_IN in .env decides when it says true or
    false (⚙️ Settings writes it); when it is empty, an "auto_check_in" a schedule.json of your own holds
    is obeyed; otherwise it is off."""
    from uninotifier import envcheck
    said = envcheck.value("AUTO_CHECK_IN").lower()
    if said in ("true", "false"):
        return said == "true"
    current = load_schedule() if current is None else current
    chosen = current.get("auto_check_in")
    return chosen if isinstance(chosen, bool) else False


def _portal_will_build() -> bool:
    """The portal login is in .env: the bot reads the timetable there by itself (classtable.py)."""
    from uninotifier import envcheck
    return bool(envcheck.value("PORTAL_USERNAME") and envcheck.value("PORTAL_PASSWORD"))


def load_schedule() -> dict:
    """The schedule in force: your own schedule.json — or, when there is none, the timetable the
    bot built from the portal (AUTO_FILE). A schedule.json that is not valid JSON or fails
    validate() does NOT switch the reminders off: the last good copy stays in force
    and you are told in the app what to fix (once per version of the broken file —
    and again when it is valid). Only with no earlier copy at all is the schedule
    empty. With no schedule.json and nothing built yet you are told what to do — unless the
    portal login is set, when the bot is about to read the timetable itself. Reading is by
    content, so an edit takes effect on the next call."""
    global _good, _broken
    path, text, failure = str(SCHEDULE_FILE), None, None
    try:
        text = SCHEDULE_FILE.read_text(encoding="utf-8-sig")     # Notepad may save it with a BOM
    except OSError as e:
        failure = e
        if isinstance(e, FileNotFoundError):
            text = _auto_text()                           # no schedule.json: the bot's own, from the portal
            if text is not None:
                path = str(AUTO_FILE)
    if text is None:
        if _read["path"] == path and _read["text"] is None and _read["data"] is not None:
            return copy.deepcopy(_read["data"])           # still missing: already reported
        if isinstance(failure, FileNotFoundError) and _portal_will_build() and not (_good or _last_good_from_disk()):
            _read.update(path=path, text=None, data={"days": {}})     # nothing to fix: it is on its way
            _arabic_to_english.cache_clear()
            log.info("No %s yet — the timetable will be read from the portal", SCHEDULE_FILE.name)
            return {"days": {}}
        problems = [f"there is no {SCHEDULE_FILE.name} yet — put PORTAL_USERNAME and PORTAL_PASSWORD in .env and the "
                    f"bot reads your timetable from the portal by itself, or copy {paths.SCHEDULE_EXAMPLE.name} to "
                    f"{SCHEDULE_FILE.name} and put your own timetable in it"
                    if isinstance(failure, FileNotFoundError) else f"the file cannot be read ({type(failure).__name__})"]
    else:
        if _read["path"] == path and _read["text"] == text:
            return copy.deepcopy(_read["data"])
        try:
            data = json.loads(text)
            problems = validate(data)
        except ValueError as e:
            problems = [f"not valid JSON — {e}"]

    if not problems:
        _good = data
        _read.update(path=path, text=text, data=data)
        _arabic_to_english.cache_clear()
        try:
            fileio.write_json_atomic(LAST_GOOD_FILE, data)
        except OSError:
            log.warning("Could not keep a copy of the good schedule.json")
        if _broken:
            _broken = False
            failsafe.resolve("schedule", "✅ *Your timetable was read from the portal* — lecture reminders use it now."
                             if path == str(AUTO_FILE) else
                             "✅ *schedule.json is valid again* — lecture reminders use it now.", wait=False)
        return copy.deepcopy(data)

    fallback = _good or _last_good_from_disk()
    result = fallback or {"days": {}}
    _read.update(path=path, text=text, data=result)
    _arabic_to_english.cache_clear()
    _broken = True
    fingerprint = hashlib.sha1((text or "<missing>").encode("utf-8")).hexdigest()[:10]
    log.error("schedule.json is invalid (%s) — %s", "; ".join(problems[:3]),
              "using the last good copy" if fallback else "no earlier copy: reminders are off")
    never_had_one = text is None and isinstance(failure, FileNotFoundError) and not fallback
    failsafe.report(
        "schedule", "No timetable yet" if never_had_one else "schedule.json needs fixing",
        detail=("Lecture reminders keep using the last good copy until you fix it:" if fallback else
                "Everything else works; lecture reminders are OFF until there is a timetable:" if never_had_one else
                "There is no earlier copy, so lecture reminders are OFF until you fix it:")
               + "\n" + "\n".join(f"• {p}" for p in problems[:8]) + (f"\n• … and {len(problems) - 8} more" if len(problems) > 8 else ""),
        fingerprint=fingerprint, wait=False)
    return copy.deepcopy(result)


def _at(day: datetime, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return day.replace(hour=h, minute=m, second=0, microsecond=0)


def _when(lec: dict) -> str:
    """When, and what kind of session, and where — the same layout as the course list."""
    from uninotifier import timetable
    return "\n".join(timetable.lecture_lines(lec))


def _in(minutes: int) -> str:
    """'1 hour', '45 min' — a reminder a few minutes late still reads naturally."""
    return "1 hour" if minutes >= 55 else f"{max(1, minutes)} min"


def due_messages(schedule: dict, now: datetime) -> list[tuple[str, str, str, str | None]]:
    """What is due right now, as (dedupe key, kind, text, course):

      pre      a text-only heads-up `lecture_reminder_minutes` before the lecture
      start    the actionable alert from the lecture's start until it ends — the
               caller adds the Join / Course Page buttons and the link screenshot

    Only modes in `remind_modes` (online sessions) are announced. Each key
    appears once per day and lecture, so a message already sent is never
    repeated. Pure logic: nothing is sent here."""
    day_key = DAY_KEYS[now.weekday()]
    lectures = [l for l in schedule.get("days", {}).get(day_key, [])
                if l["mode"] in schedule.get("remind_modes", ["Online"])]
    if not lectures:
        return []

    today = now.strftime("%Y-%m-%d")
    out = []

    lead = timedelta(minutes=schedule.get("lecture_reminder_minutes", 60))
    for lec in lectures:
        start, end = _at(now, lec["start"]), _at(now, lec["end"])
        course = escape_md(lec["course"])
        if start - lead <= now < start:
            minutes = round((start - now).total_seconds() / 60)
            out.append((f'{today}-pre-{lec["start"]}-{lec["course"]}', "pre",
                        f'⏰ *Reminder:* {course} starts in {_in(minutes)}\n{_when(lec)}', lec["course"]))
        elif start <= now < end:
            late = int((now - start).total_seconds() // 60)
            head = (f"🎥 *Lecture starting now:* {course}" if late < 5
                    else f"🎥 *Lecture in progress:* {course} (started {late} min ago)")
            out.append((f'{today}-start-{lec["start"]}-{lec["course"]}', "start",
                        f"{head}\n{_when(lec)}", lec["course"]))
    return out


@lru_cache(maxsize=1)
def _arabic_to_english() -> dict[str, str]:
    lectures = (l for day in load_schedule().get("days", {}).values() for l in day)
    return {l["course_ar"]: l["course"] for l in lectures}


def _norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


_FILLER_WORDS = {"in", "of", "the", "and", "to", "for"}


def _words(name: str) -> frozenset[str]:
    """The words of a name that carry its meaning, whatever their order."""
    return frozenset(re.findall(r"[^\W_]+", name.lower())) - _FILLER_WORDS


def canonical_course(name: str) -> str:
    """Map a portal course name to the English name used in schedule.json:
    Arabic names via their Arabic title, English ones via the `portal_aliases`
    table, a spacing-insensitive match, then the same words in another order
    ('Communication Skills in Arabic' is 'Arabic Communication Skills') when
    exactly one course has them, then a name learnt for a course that was renamed
    on Moodle (coursenames). Unknown names pass through."""
    if name in _arabic_to_english():
        return _arabic_to_english()[name]
    english = set(_arabic_to_english().values())
    known = {_norm(en): en for en in english}
    alias = load_schedule().get("portal_aliases", {}).get(name, name)
    if _norm(alias) in known:
        return known[_norm(alias)]
    same_words = [en for en in english if _words(en) == _words(alias)]
    if len(same_words) == 1 and _words(alias):
        return same_words[0]
    learnt = coursenames.alias(name)
    return learnt if learnt in english else name


def known_courses() -> set[str]:
    """Every course of the timetable, by its name there."""
    return set(_arabic_to_english().values())


def learn_course_names(courses: dict) -> list[tuple[str, str]]:
    """After a check: remember which timetable course each Moodle course is, by its Moodle id, so
    a course renamed later is still that course. `courses`: {id: {"name": Moodle's full name}}."""
    names = {cid: course_folder_name(course["name"]) for cid, course in courses.items()}
    return coursenames.learn(names, canonical_course, known_courses())


def teachers_for(course_en: str, section: str | None, by_course: dict, courses: dict) -> list[str]:
    """Instructor names for a course. A `teachers` entry in schedule.json wins;
    otherwise the portal's teachers, narrowed to the user's section when the
    portal tags teachers with groups like '0101221_2'."""
    manual = load_schedule().get("teachers", {}).get(course_en)
    if manual:
        return [manual] if isinstance(manual, str) else list(manual)
    for cid, course in courses.items():
        if canonical_course(course_folder_name(course["name"])) != course_en:
            continue
        listed = by_course.get(cid, [])
        mine = [t for t in listed if section and any(
            g.strip().rsplit("_", 1)[-1].lstrip("0") == section.lstrip("0")
            for g in t.get("groups", "").split(","))]
        return [t["name"].title() if t["name"].islower() else t["name"] for t in (mine or listed)]
    return []

DAY_ABBR = {"sun": "Sun", "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat"}


def lectures_for(course_en: str) -> list[tuple[str, dict]]:
    """Every weekly slot of a course as (day_key, lecture), in week order."""
    days = load_schedule().get("days", {})
    return [(day, lec) for day in DAY_KEYS[6:] + DAY_KEYS[:6]
            for lec in days.get(day, []) if lec["course"] == course_en]


WEEK = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")      # a student's week: Sunday first


def course_order(sched: dict | None = None) -> list[str]:
    """The courses in THE order of the timetable — the one whose first lecture of the week comes first
    (Sunday morning on top). Every screen that lists the courses uses it, so they are never in one order
    here and another there; only the Finals Watch brings a published grade to the top."""
    sched = sched if sched is not None else load_schedule()
    first: dict[str, tuple] = {}
    for day, lectures in sched.get("days", {}).items():
        for lec in lectures:
            key = (WEEK.index(day) if day in WEEK else len(WEEK), lec.get("start", ""))
            if lec["course"] not in first or key < first[lec["course"]]:
                first[lec["course"]] = key
    return sorted(first, key=lambda course: (first[course], course))


def sort_courses(items, name=lambda item: item) -> list:
    """`items` in the timetable's order. `name(item)` is the course's name as the item has it (the portal's
    spelling is mapped to the timetable's); a course the timetable does not have goes last, by name."""
    order = {course: n for n, course in enumerate(course_order())}

    def rank(item):
        text = name(item)
        n = order.get(text, order.get(canonical_course(text), len(order)))
        return (n, str(text).lower())

    return sorted(items, key=rank)
