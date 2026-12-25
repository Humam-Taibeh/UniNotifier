"""
Your weekly timetable as the registration portal writes it, read by the bot by itself.

The portal's home page lists every section you take with its meetings in ZUJ's codes:
"[ 19:00_20:30 ] ن (ن) ر (ك)" is the time, then each day's letter with that day's mode
(schedule.parse_codes). The bot keeps that table in data/class_table.json, so it knows
which days are online lectures — for any student, without a schedule.json. The same table is
what the bot's own schedule (autoschedule.py) and the drawn timetable (timetable_image.py)
are made from.

When   for every student whose PORTAL_USERNAME / PORTAL_PASSWORD are in .env — putting them
       there is what lets the bot sign in to the portal for you. ONCE: as soon as there is no
       table (a new student, or the first look of a new semester: Moodle lists a course of a term
       newer than the table's — then once every NEW_TERM_RETRY until the portal shows that term's
       classes — or the table is STALE_AFTER old), and again whenever you press Read from the portal in the app (Transcript &
       balance) — the way to tell the bot that your courses changed. After a failed look it waits RETRY_AFTER.
       It never starts while a command of yours is using the portal.
Tells  what it found, on the first look and whenever the timetable changed: the online
       lectures, and how many days are in person or activities — so you can see it understood —
       with the drawn timetable under it, unless you keep a timetable of your own in assets/.
How    the owner's own portal session (portal.fetch_many, the page's rows-per-page set to 15 so
       one look reads every row). If the portal asks for a verification code nobody can
       answer — it never did, in 26 measured sign-ins — you are told once (failsafe) and the
       check-in falls back to the codes in Moodle and schedule.json.
Use    mode_at(start): the mode of the class that day and time, whatever its course — a
       lecture is never two courses at once, so the day and the time are enough.
Days   the table keeps every day the portal lists — a Saturday lab is part of your week and
       is shown in the timetable. mode_at(), which decides the check-in, counts the university
       days only (reminders.campus_days: Sunday to Wednesday, and Thursday for a student with a
       class in person on it): a student's courses are split
       over them — Sun + Tue, Mon + Wed, or all four, each course on two of them with its own
       mode on each (a blended course: in person one day, an activity the other, in either
       order). Friday and Saturday never count there.
Reads  every "(x)" in a row's time must be understood: a row with a code the bot does not
       know is not silently dropped — it is listed in the message and in data/class_table.json.
"""

import json
import logging
import re
import time
from collections import Counter
from datetime import datetime, timedelta

from uninotifier import failsafe, fileio, notifier, paths, schedule
from uninotifier.reminders import campus_days

log = logging.getLogger("uninotifier")

CACHE_FILE = paths.DATA / "class_table.json"
STATE_FILE = paths.DATA / "saved_items.json"        # the monitor's state: the Moodle courses
_TERM = re.compile(r"^(\d{5})-")                     # "20262-Big Data-AllSec-3": the year, then the semester
RETRY_AFTER = 6 * 3600              # a failed look is tried again this long after
STALE_AFTER = 120 * 86400           # a table this old is a past semester's: not trusted, read again
NEW_TERM_RETRY = 24 * 3600          # Moodle is a term ahead of the table: look again this often
MATCH = timedelta(minutes=30)       # a session this close to a class's start is that class
TICK = 600                          # seconds between the bot thread's looks


def slots_from_rows(rows: list[dict]) -> list[dict]:
    """The portal's rows (portal_pages.timetable_rows) as one slot per day, every day the portal
    lists: {"day", "start", "end", "mode", "code", "course_ar", "section", "activity", "room"}."""
    slots = []
    for row in rows:
        for slot in schedule.parse_codes(row.get("time", "")):
            slots.append(_held({**slot, "code": row.get("code", ""), "course_ar": row.get("name", ""),
                                "section": row.get("section", ""), "activity": row.get("activity", ""),
                                "room": row.get("room", "")}))
    return slots


def unreadable(rows: list[dict]) -> list[dict]:
    """The rows with a "(x)" the bot does not understand — an unknown day letter or mode letter,
    or no codes at all: [{"code", "time"}]. Never left out silently."""
    return [{"code": row.get("code", ""), "time": row.get("time", "")} for row in rows
            if not row.get("time", "").count("(")
            or len(schedule.parse_codes(row["time"])) != row["time"].count("(")]


def _held(slot):
    """The slot as it is held (schedule.held_mode): a virtual-hall lab written "in person" is an activity. Every slot
    of the virtual hall that is not a live lecture is marked "virtual": its time is a placeholder. Also applied to a
    table an older version kept. Idempotent."""
    if isinstance(slot, dict) and schedule.virtual_room(slot.get("room")) and slot.get("mode") != "Online":
        return {**slot, "mode": "Activity", "virtual": True}
    return slot


def load() -> dict:
    try:
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(cache, dict):
        return {}
    if isinstance(cache.get("slots"), list):
        cache["slots"] = [_held(slot) for slot in cache["slots"]]
    return cache


def _moodle_courses() -> list[tuple[str, str]]:
    """(the portal's course code, the term) of each course Moodle lists with a term in its name."""
    found = []
    try:
        for course in fileio.read_json_cached(STATE_FILE)["courses"].values():
            term = _TERM.match(str(course.get("name", "")))
            if term:        # Moodle's idnumber is the portal's code, "_<section>" after it (autoschedule.course_code)
                found.append((str(course.get("code") or "").split("_", 1)[0].strip(), term.group(1)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return found


def moodle_term() -> str:
    """The newest term Moodle lists a course of ("20262"); "" when it lists none."""
    return max((term for _, term in _moodle_courses()), default="")


def table_term(slots: list[dict]) -> str:
    """The term these classes belong to: Moodle's for the same course codes, never just its newest — the portal can
    still show last term's table when Moodle has moved on. "" when Moodle lists none of them."""
    listed = _moodle_courses()
    if not any(code for code, _ in listed):
        return moodle_term()
    codes = {str(slot.get("code") or "") for slot in slots}
    matched = Counter(term for code, term in listed if code and code in codes)
    return matched.most_common(1)[0][0] if matched else ""


def known(now: float | None = None) -> bool:
    """A table is on file and recent enough to trust."""
    cache = load()
    now = time.time() if now is None else now
    return bool(cache.get("slots")) and now - cache.get("read", 0) < STALE_AFTER


def mode_at(start: datetime, now: float | None = None) -> str | None:
    """The mode ("Online", "In-Person", "Blended", "Activity") of the class that starts
    near `start` on its weekday, or None when the table has none (or no table)."""
    if not known(now):
        return None
    day = schedule.DAY_KEYS[start.weekday()]
    best = None
    slots = load()["slots"]
    counted = campus_days({"thu": [slot for slot in slots if slot.get("day") == "thu"]})
    for slot in slots:
        if slot.get("day") != day or day not in counted:          # a table kept by an older version may hold a Saturday
            continue
        try:
            at = datetime.combine(start.date(), datetime.strptime(slot["start"], "%H:%M").time())
        except (KeyError, ValueError):
            continue
        gap = abs(at - start)
        if gap <= MATCH and (best is None or gap < best[0]):
            best = (gap, slot.get("mode"))
    return best[1] if best else None


# ------------------------------------------------------------------ reading

def wanted() -> bool:
    """Every student whose portal login is in .env."""
    from uninotifier import portal
    return portal.credentials() is not None


def checks_in() -> bool:
    return schedule.auto_check_in(schedule.load_schedule())


def due(now: float) -> bool:
    """No table (or a past semester's), or Moodle a term ahead of it — and not tried lately."""
    cache = load()
    if cache.get("slots") and "term" not in cache:              # kept by an older version
        cache["term"] = table_term(cache["slots"])
        fileio.write_json_atomic(CACHE_FILE, cache)
    since = now - cache.get("tried", 0)
    if not known(now):
        return since >= RETRY_AFTER
    return moodle_term() > str(cache.get("term", "")) and since >= NEW_TERM_RETRY


def _no_code(attempt: int, rejected: bool) -> None:
    return None                       # nobody can type a code for a background look


def read(unattended: bool = False) -> tuple[list[dict], list[dict]]:
    """(the slots, the rows not understood) on the portal's home page now. Raises
    portal.PortalError (something to read) or maintenance.PortalUnavailable (try later).
    unattended: the bot's own look, not one you asked for — it never signs you out (portal.PortalBusy)."""
    from uninotifier import portal
    rows = portal.fetch_many(["home"], _no_code, unattended=unattended)["home"].data.get("timetable") or []
    return slots_from_rows(rows), unreadable(rows)


def keep(slots: list[dict], unclear: list[dict], now: float | None = None) -> None:
    """Keep a table just read, and build the schedule from it."""
    now = time.time() if now is None else now
    fileio.write_json_atomic(CACHE_FILE, {**load(), "tried": now, "read": now, "slots": slots, "unreadable": unclear,
                                          "term": table_term(slots)})
    log.info("Timetable: read %d class day(s) from the portal%s", len(slots),
             f", {len(unclear)} row(s) not understood" if unclear else "")
    build_schedule()


def refresh(now: float | None = None, unattended: bool = False) -> bool:
    """Read the portal and keep the table. True when a table was saved."""
    from uninotifier import maintenance, portal
    now = time.time() if now is None else now
    cache = load()
    cache["tried"] = now
    # the attempt is on file before the portal is opened: an error nobody expected (raised to the
    # bot's loop, which reports it) must not make the next tick sign in again 10 minutes later
    fileio.write_json_atomic(CACHE_FILE, cache)
    try:
        slots, unclear = read(unattended)
    except portal.PortalBusy as e:                  # you are signed in yourself: tried again once the watches may
        log.info("Timetable: %s", e)
        cache["tried"] = now - RETRY_AFTER + portal.STEP_BACK_SECONDS
    except maintenance.PortalUnavailable as e:
        log.info("Timetable: the portal is not available (%s) — trying again later", e)
    except portal.PortalError as e:
        log.warning("Timetable: %s", e)
        failsafe.report("classtable:portal", "The bot could not read your timetable from the portal",
                        detail=f"{e} Automatic check-in goes on with the codes in Moodle and schedule.json; "
                               f"press Read from the portal in the app (Transcript & balance) to try again, or the bot tries by itself in "
                               f"{RETRY_AFTER // 3600} hours.", wait=False)
    else:
        if slots:
            keep(slots, unclear, now)
            return True
        log.warning("Timetable: the portal's home page showed no timetable")
    fileio.write_json_atomic(CACHE_FILE, cache)
    return False


def build_schedule() -> None:
    """The bot's own schedule, built again from the table just kept (autoschedule.py). A failure
    here is reported and costs only that: the table itself is safe."""
    try:
        from uninotifier import autoschedule
        autoschedule.refresh()
    except Exception as e:
        log.exception("Building the timetable from the portal's table failed")
        failsafe.bug("classtable:schedule", "Your timetable could not be built from the portal's table", e,
                     "Lecture alerts and the drawn timetable use the last one that was built.")


def summary(slots: list[dict], first: bool, unclear: list[dict] | None = None, check_in: bool = True) -> str:
    """What the bot understood, for the app. `check_in`: automatic check-in is on, so the
    message says what the bot does with each kind of day."""
    online = sorted((s for s in slots if s["mode"] == "Online"),
                    key=lambda s: (schedule.DAY_KEYS.index(s["day"]), s["start"]))
    lines = ["🗓️ *Timetable read from the portal*" if first else "🗓️ *Your timetable on the portal changed*", ""]
    if online:
        lines.append("💻 *Online lectures*" + (" (I check you in to these):" if check_in else ":"))
        lines += [f"• {schedule.DAY_ABBR[s['day']]} · {notifier.hhmm12(s['start'])} – {notifier.hhmm12(s['end'])}"
                  for s in online]
    else:
        lines.append("💻 No online lectures" + (" — there is nothing for me to check in to." if check_in else "."))
    campus = sum(s["mode"] in ("In-Person", "Blended") for s in slots)
    activity = sum(s["mode"] == "Activity" for s in slots)
    lines += ["", f"🏫 {campus} in-person day(s) · 🧩 {activity} activity day(s)"
                  + (" — I leave those alone." if check_in else "")]
    if unclear:
        lines += ["", f"⚠️ I could not read {len(unclear)} row(s) of the timetable (course "
                      f"{', '.join(r['code'] or '?' for r in unclear)})"
                      + (": for those days the check-in uses the codes in Moodle and your schedule.json."
                         if check_in else " — they are not in your timetable; look at them on the portal.")]
    lines.append("Courses changed? Press Read from the portal in the app (Transcript & balance) and I read it again.")
    return "\n".join(lines)


def drawn_picture() -> bytes | None:
    """The drawn timetable, kept beside the message that says what was read — only when the drawn files are the ones
    the app shows (you keep no timetable of your own in assets/). None otherwise; never fails the read."""
    if paths.SCHEDULE_PDF.is_file() or paths.SCHEDULE_IMAGE.is_file():
        return None
    try:
        from uninotifier import autoschedule, timetable_image
        current = schedule.load_schedule()
        files = timetable_image.ensure(current, autoschedule.hours_for(current))
        return files[0].read_bytes() if files else None
    except Exception as e:
        log.exception("Drawing the timetable failed")
        failsafe.bug("classtable:picture", "Your timetable could not be drawn", e,
                     "The app's timetable tries again when you open it.")
        return None


def update(lock=None, now: float | None = None, force: bool = False) -> bool:
    """Read the portal's timetable when it is due — or whenever `force` (you asked) — and
    tell what it found when it is new or changed. True when it was read."""
    now = time.time() if now is None else now
    if not wanted() or not (force or due(now)):
        return False
    if lock is not None and not lock.acquire(blocking=False):
        return False                  # a command of yours is using the portal: the next look
    try:
        before = load()
        if not refresh(now, unattended=not force):
            return False
        announce(before)
        return True
    finally:
        if lock is not None:
            lock.release()


def announce(before: dict) -> None:
    """Tell what the table kept now says, when it is new or changed from `before`."""
    after = load()
    if (after.get("slots"), after.get("unreadable")) != (before.get("slots"), before.get("unreadable")):
        told = summary(after["slots"], first=not before.get("slots"), unclear=after.get("unreadable"),
                       check_in=checks_in())
        if notifier.send_message(told, drawn_picture):
            from uninotifier import feed
            feed.record("other", told)                  # told on the phone now


def loop(lock=None) -> None:
    """The bot's timetable thread."""
    while True:
        try:
            update(lock)
        except Exception as e:
            log.exception("Reading the timetable failed")
            failsafe.bug("bot:classtable", "Reading your timetable from the portal is failing", e,
                         "Automatic check-in goes on with the codes in Moodle and schedule.json.")
        time.sleep(TICK)


if __name__ == "__main__":         # python -m uninotifier.classtable — read it now
    print("read" if refresh() else "not read (see the log)")
