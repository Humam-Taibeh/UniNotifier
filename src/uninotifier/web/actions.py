"""
What the web app can change — the same switches and actions as Slack's ⚙️ Settings and /check, through the same
code (never a second copy of the rules):

  AUTO_CHECK_IN, AUTO_MARK_DONE   settings_flow.switch: written to .env, applied at once, with its own warnings
  MIDTERM_WATCH                   exams_watch.set_enabled: the Midterm Watch on or off
  FINALS_WATCH                    finals.json "enabled", as /finals on|off does (the timetable's window still applies)
  finals check                    finals_flow.run_finals_check: one reading of the grades; the result goes to the chat
  check                           checks.start_check: an ordinary /check; its result arrives in the chat as usual

Only a paired device reaches these (server.py), and only by a POST from the app's own origin.
"""

import time

from uninotifier import exams_watch, notifier
from uninotifier.bot import checks, settings_flow
from uninotifier.web import auth

ENV_SWITCHES = tuple(name for name, _, _ in settings_flow.SWITCHES)
SWITCHES = ENV_SWITCHES + ("MIDTERM_WATCH", "FINALS_WATCH")
UNKNOWN = "That setting is not known."


def is_on(name: str) -> bool:
    if name == "FINALS_WATCH":
        from uninotifier import finals
        return finals.active()                       # on by hand, or inside the timetable's finals window
    return exams_watch.enabled() if name == "MIDTERM_WATCH" else settings_flow.is_on(name)


def state() -> dict:
    """The Settings screen: every switch, whether a check is running, the paired devices."""
    from uninotifier.web import push
    try:
        notifications = {"public_key": push.public_key(), "devices": push.devices()}
    except (OSError, ValueError):                      # an unreadable push key: Settings still work, without push
        notifications = None
    return {"switches": [{"name": name, "on": is_on(name)} for name in SWITCHES],
            "checking": checks.running(), "devices": auth.devices(), "push": notifications}


def switch(name: str, on: bool) -> tuple[bool, str]:
    """Turn one switch on or off: (saved, what to say). It counts as saved when the switch now reads as asked —
    a switch that was saved with a warning (Auto Check-In without the portal login) is saved, and says why it
    may not act yet; one that was not saved says why not."""
    if name not in SWITCHES or not isinstance(on, bool):
        return False, UNKNOWN
    if name == "MIDTERM_WATCH":
        exams_watch.set_enabled(on)
        note = ""
    elif name == "FINALS_WATCH":
        note = _finals_switch(on)
    else:
        note = notifier.plain_text(settings_flow.switch(name, on)).removeprefix("⚠️").strip()
    return is_on(name) == on, note


MAX_AHEAD = 400 * 86400            # a reminder is set at most this far ahead


def reminder(request: dict, now: float | None = None) -> tuple[bool, str]:
    """Add, delete or snooze a reminder through reminders.py (the same store and delivery as Slack's).
    add: {"note": text, "due": a timestamp ahead}; delete / snooze: {"id": number}. (done?, what went wrong)."""
    from uninotifier import reminders
    now = time.time() if now is None else now
    action = request.get("action")
    if action == "add":
        note, due = request.get("note"), request.get("due")
        if not isinstance(note, str) or not note.strip():
            return False, "Write what to remind you of."
        if len(note) > reminders.NOTE_LIMIT:
            return False, f"Keep it under {reminders.NOTE_LIMIT} characters."
        if isinstance(due, bool) or not isinstance(due, (int, float)) or not now < due < now + MAX_AHEAD:
            return False, "Pick a time in the future."
        reminders.add(note, float(due))
        return True, ""
    reminder_id = request.get("id")
    if isinstance(reminder_id, bool) or not isinstance(reminder_id, int) or action not in ("delete", "snooze"):
        return False, "That reminder is not known."
    found = reminders.remove(reminder_id) if action == "delete" else reminders.snooze(reminder_id, now)
    return (True, "") if found else (False, "That reminder is not there any more.")


def absence(request: dict) -> tuple[bool, str]:
    """One absence more or fewer in a counted course (attendance.adjust, as 🎒 Attendance's +/- on Slack): an earlier
    absence the bot did not count, or one counted by mistake. {"course": name, "delta": 1 | -1}."""
    from uninotifier import attendance
    course, delta = request.get("course"), request.get("delta")
    if not isinstance(course, str) or course not in attendance.kinds():
        return False, "That course is not one whose absences are counted."
    if isinstance(delta, bool) or delta not in (1, -1):
        return False, "Add or remove one absence at a time."
    attendance.adjust(course, delta)
    return True, ""


def _finals_switch(on: bool) -> str:
    """/finals on|off, as finals_flow.handle_finals does it: the first check comes at once."""
    from uninotifier import finals, portal
    finals.set_enabled(on)
    if on and portal.credentials() is None:
        return "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env) to read your grades."
    return ""


def finals_check() -> tuple[bool, str]:
    """🔄 Check Grades Now: one reading of the portal, in the background; its result arrives in the chat.
    (done?, why not)."""
    import threading
    from uninotifier import portal
    from uninotifier.bot import finals_flow, portal_flow
    if portal.credentials() is None:
        return False, "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env)."
    if not portal_flow._portal_lock.acquire(blocking=False):
        return False, "A portal request is already running — try again in a minute."
    try:
        threading.Thread(target=finals_flow.run_finals_check, args=(True, None), name="finals-web", daemon=True).start()
    except BaseException:
        portal_flow._portal_lock.release()          # never left held: every portal feature would wait for it
        raise
    return True, ""        # run_finals_check releases the portal lock


def check_now() -> bool:
    """Start /check. False when one is already running."""
    return checks.start_check(None)
