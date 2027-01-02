"""
What the app can change — its switches and actions, through the code that does the work (never a second copy of the
rules):

  AUTO_CHECK_IN, AUTO_MARK_DONE   settings_flow.switch: written to .env, applied at once, with its own warnings
  MIDTERM_WATCH                   exams_watch.set_enabled: the Midterm Watch on or off
  FINALS_WATCH                    finals.json "off" (on unless switched off here)
  finals check                    finals_flow.run_finals_check: one reading of the grades, told in the app
  check                           checks.start_check: a manual check; what it finds is told in the app as usual
  record read                     portal_flow.start_record_read: the transcript and the balance, read now
  Mark as done                    moodle.http_set_completion for an Updates item
  new version                     updates.look / update_flow.start

Only a paired device reaches these (server.py), and only by a POST from the app's own origin.
"""

import threading
import time

from uninotifier import exams_watch, notifier
from uninotifier.bot import checks, settings_flow
from uninotifier.web import auth

ENV_SWITCHES = tuple(name for name, _, _ in settings_flow.SWITCHES)
SWITCHES = ENV_SWITCHES + ("AUTO_REGISTER", "MIDTERM_WATCH", "FINALS_WATCH")
UNKNOWN = "That setting is not known."


def is_on(name: str) -> bool:
    if name == "AUTO_REGISTER":
        from uninotifier import autoregister
        return autoregister.enabled()
    if name == "FINALS_WATCH":
        from uninotifier import finals
        return finals.watching()                     # on unless switched off
    return exams_watch.enabled() if name == "MIDTERM_WATCH" else settings_flow.is_on(name)


def state() -> dict:
    """The Settings screen: every switch, whether a check is running, the paired devices."""
    from uninotifier.web import push
    try:
        notifications = {"public_key": push.public_key(), "devices": push.devices(),
                         "sessions": push.sessions()}          # which signed-in devices get notifications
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
    if name == "AUTO_REGISTER":
        from uninotifier.web import register
        note = register.set_enabled(on)
    elif name == "MIDTERM_WATCH":
        exams_watch.set_enabled(on)
        note = ""
    elif name == "FINALS_WATCH":
        note = _finals_switch(on)
    else:
        note = notifier.plain_text(settings_flow.switch(name, on)).strip()
    return is_on(name) == on, note


MAX_AHEAD = 400 * 86400            # a reminder is set at most this far ahead


def reminder(request: dict, now: float | None = None) -> tuple[bool, str]:
    """Add, change, delete or snooze a reminder through reminders.py.
    add: {"note": text, "due": a timestamp ahead}; edit: {"id", "note", "due"} (reminders.update: a new time is a new
    delivery); delete / snooze: {"id": number}. (done?, what went wrong)."""
    from uninotifier import reminders
    now = time.time() if now is None else now
    action = request.get("action")
    if action in ("add", "edit"):
        note, due = request.get("note"), request.get("due")
        if not isinstance(note, str) or not note.strip():
            return False, "Write what to remind you of."
        if len(note) > reminders.NOTE_LIMIT:
            return False, f"Keep it under {reminders.NOTE_LIMIT} characters."
        if isinstance(due, bool) or not isinstance(due, (int, float)) or not now < due:
            return False, "Pick a time in the future."
        if due >= now + MAX_AHEAD:
            return False, f"Pick a time within the next {MAX_AHEAD // 86400} days."
        if action == "add":
            reminders.add(note, float(due))
            return True, ""
    reminder_id = request.get("id")
    if isinstance(reminder_id, bool) or not isinstance(reminder_id, int) or action not in ("edit", "delete", "snooze"):
        return False, "That reminder is not known."
    if action == "edit":
        old = reminders.get(reminder_id)
        moved = old is not None and abs(float(old["due"]) - float(due)) >= 1
        found = reminders.update(reminder_id, note, float(due) if moved else None)   # an unchanged time keeps its notices
    else:
        found = reminders.remove(reminder_id) if action == "delete" else reminders.snooze(reminder_id, now)
    return (True, "") if found else (False, "That reminder is not there any more.")


def lectures(request: dict) -> tuple[bool, str]:
    """"I have finished my lectures" and back (lectures_end): {"do": "stop" | "resume" | "later"}."""
    from datetime import datetime
    from uninotifier import lectures_end, schedule
    do, now = request.get("do"), datetime.now()
    if do == "stop":
        lectures_end.stop(now, schedule.load_schedule())
    elif do == "resume":
        lectures_end.resume(now)
    elif do == "later":
        lectures_end.later(now)
    else:
        return False, UNKNOWN
    return True, ""


def absence(request: dict) -> tuple[bool, str]:
    """One absence more or fewer in a counted course (attendance.adjust): an earlier
    absence the bot did not count, or one counted by mistake. {"course": name, "delta": 1 | -1}."""
    from uninotifier import attendance
    course, delta = request.get("course"), request.get("delta")
    if not isinstance(course, str) or course not in attendance.kinds():
        return False, "That course is not one whose absences are counted."
    if "limit" in request:                  # how many this course allows (your instructor may allow more or fewer); null: the rule's
        limit = request.get("limit")
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 12):
            return False, "Choose between 1 and 12 absences."
        attendance.set_limit(course, limit)
        return True, ""
    if isinstance(delta, bool) or delta not in (1, -1):
        return False, "Add or remove one absence at a time."
    attendance.adjust(course, delta)
    return True, ""


def attend_day(request: dict, now: float | None = None) -> tuple[bool, str]:
    """A whole day's attendance at once (attendance.record_day): the courses
    missed that day; every other counted course of that day is attended. {"day": "YYYY-MM-DD", "absent": [names]}.
    Only a day of the last RECORD_DAYS that had counted lectures; answering it again replaces the earlier answer."""
    from datetime import date, datetime, timedelta
    from uninotifier import attendance
    from uninotifier.web import data
    stamp, absent = request.get("day"), request.get("absent")
    try:
        day = date.fromisoformat(stamp) if isinstance(stamp, str) else None
    except ValueError:
        day = None
    moment = datetime.fromtimestamp(time.time() if now is None else now)
    today = moment.date()
    if day is None or not today - timedelta(days=data.RECORD_DAYS - 1) <= day <= today:
        return False, "Pick a day of the last two weeks."
    courses = attendance.courses_on(day)
    if not courses:
        return False, "That day had no lectures that count."
    first = attendance.classes_on(day)[0]
    if datetime.combine(day, datetime.min.time()) + timedelta(minutes=data._minutes(first["start"]) or 0) > moment:
        return False, "That day's lectures have not started yet."       # the same days the app offers (recent_days)
    if not isinstance(absent, list) or len(absent) > 50 or any(not isinstance(c, str) or c not in courses for c in absent):
        return False, "Pick the lectures of that day you missed."
    attendance.record_day(day, list(dict.fromkeys(absent)))        # each course once
    return True, ""


def marks(request: dict) -> tuple[bool, str]:
    """Your marks before the final in one course, typed by you:
    {"course": name, "got": 42, "out_of": 60} — the final is the rest of the 100 — or {"course": name, "clear": true}.
    With "parts": {"no_midterm": bool, "quizzes": [{"name", "got", "out_of"}]} (gpa.set_parts) the course's own
    parts are saved too, or alone when no coursework is sent. With "midterm": {"got": 24, "out_of": 30} the midterm
    mark you know yourself (a doctor posted it somewhere else) is used instead of the site's; "midterm": null takes
    it back."""
    from uninotifier import gpa
    course = request.get("course")
    problem = _midterm_problem(request.get("midterm")) if "midterm" in request else ""
    if problem:
        return False, problem
    online = []
    if "quiz" in request and isinstance(course, str):            # read before the lock: saved_items.json is big
        from uninotifier.web import data
        online = data.online_quizzes(data._saved_state(), course)
    with gpa.lock:
        state = gpa.load()
        found = state["courses"].get(course) if isinstance(course, str) else None
        if found is None:
            return False, "That course is not one of this term's."
        if request.get("clear_grade") is True:                    # a final mark typed by hand, taken back (the portal's is never touched)
            found["grade"] = None
        elif request.get("clear") is True:
            gpa.clear_coursework(found)
        elif "quiz" in request:                                   # "is the quiz you typed this e-learning one?"
            quiz = request.get("quiz")
            asked = {q["key"]: q for q in gpa.breakdown(found, online)["ask"]}
            if not isinstance(quiz, dict) or not isinstance(quiz.get("key"), str) or quiz["key"] not in asked:
                return False, "That quiz is not waiting for an answer."
            try:
                gpa.set_link(found, asked[quiz["key"]], quiz.get("answer"))
            except gpa.InputError as e:
                return False, str(e)
        elif ("parts" in request or "midterm" in request) and "got" not in request:
            pass
        else:
            got, out_of = request.get("got"), request.get("out_of")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (got, out_of)):
                return False, "Type your marks and what they are out of."
            if not 0 < out_of < 100:
                return False, "The marks before the final are out of less than 100 (the final is the rest)."
            if not 0 <= got <= out_of:
                return False, "Your marks cannot be more than what they are out of."
            gpa.set_coursework(found, float(got), float(out_of))
        if "parts" in request:
            parts = request.get("parts")
            if not isinstance(parts, dict):
                return False, "Those marks are not known."
            try:
                gpa.set_parts(found, parts.get("no_midterm", False), parts.get("quizzes", []))
            except gpa.InputError as e:
                return False, str(e)
        if "midterm" in request:                                  # last: nothing above can refuse it any more
            _keep_midterm(course, request.get("midterm"), found)
        gpa.save(state)
    return True, ""


def _midterm_problem(mid) -> str:
    """Why a typed midterm mark cannot be kept ("" when it can; None takes yours back)."""
    if mid is None:
        return ""
    got, out_of = (mid.get("got"), mid.get("out_of")) if isinstance(mid, dict) else (None, None)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (got, out_of)):
        return "Type the midterm mark and what it is out of."
    if not 0 < out_of <= 100:
        return "A midterm is out of 1 to 100, e.g. 24 out of 30."
    if not 0 <= got <= out_of:
        return "Your midterm mark cannot be more than what it is out of."
    return ""


def _keep_midterm(course: str, mid, found: dict) -> None:
    """The midterm mark you typed (exams_watch "manual": it wins over the site's until you take it back), and the
    one now in use handed to the grade calculator at once, as apply_to_gpa would."""
    from uninotifier import exams_watch
    if mid is None:
        exams_watch.clear_manual(course)
    else:
        exams_watch.set_manual(course, float(mid["got"]), float(mid["out_of"]))
    mark = exams_watch.effective(exams_watch.load(), course)
    if mark:
        found["midterm"] = {"got": mark["got"], "out_of": mark["out_of"]}
    else:
        found.pop("midterm", None)


def gpa_plan(request: dict) -> tuple[dict | None, str]:
    """What this term's courses without a grade need for a target (gpa.plan):
    {"target": 0-100, "scope": "semester" | "cgpa"}. Changes nothing."""
    from uninotifier import gpa
    target, scope = request.get("target"), request.get("scope")
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not 0 < target <= 100:
        return None, "Pick a target between 1 and 100."
    if scope not in ("semester", "cgpa"):
        return None, "Pick this term or the cumulative GPA."
    state = gpa.load()
    found = gpa.plan(state["courses"], float(target), scope, state.get("cgpa"), state.get("passed_hours"))
    return {"target": float(target), "scope": scope, "status": found["status"], "needed": found["needed"],
            "each": found["each"], "semester": found["semester"], "cgpa": found["cgpa"],
            "ceilings": {name: gpa.ceiling(c) for name, c in found["open"]}}, ""


def _finals_switch(on: bool) -> str:
    """Finals Watch on or off: the first check comes at once."""
    from uninotifier import finals, portal
    finals.set_enabled(on)
    if on and portal.credentials() is None:
        return "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env) to read your grades."
    return ""


def finals_check() -> tuple[bool, str]:
    """One Finals Watch reading of the portal, in the background; what it finds is told in the app.
    (done?, why not)."""
    import threading
    from uninotifier import portal
    from uninotifier.bot import finals_flow, portal_flow
    if portal.credentials() is None:
        return False, "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env)."
    if not portal_flow._portal_lock.acquire(blocking=False):
        return False, "A portal request is already running — try again in a minute."
    try:
        threading.Thread(target=finals_flow.run_finals_check, args=(True,), name="finals-web", daemon=True).start()
    except BaseException:
        portal_flow._portal_lock.release()          # never left held: every portal feature would wait for it
        raise
    return True, ""        # run_finals_check releases the portal lock


def record_read() -> tuple[bool, str]:
    """Transcript & balance → Read from the portal: both read now, in the background (portal_flow.start_record_read);
    the Record screen says when it is done. (started?, why not)."""
    from uninotifier.bot import portal_flow
    return portal_flow.start_record_read()


def mark_done(request: dict) -> tuple[dict, int]:
    """Mark as done on Moodle for an item the app shows (a press of yours, never by itself): the feed entry names the
    activity, never the request. (answer, HTTP status)."""
    import requests
    from uninotifier import feed, moodle
    from uninotifier.bot import app as bot_app
    entry = feed.find(request.get("id"))
    done = request.get("done")
    if not entry or not entry.get("cmid") or not isinstance(done, bool):
        return {"error": "This item has no Mark as done."}, 400
    try:
        ok = moodle.http_set_completion(entry["cmid"], done)
    except moodle.SessionExpiredError:
        return {"error": "Moodle's session has expired. It renews on the next check; try again after it."}, 409
    except requests.RequestException:
        return {"error": "Moodle cannot be reached right now. Try again later."}, 502
    if not ok:
        return {"error": "Moodle did not accept the change. Try again later."}, 502
    bot_app.set_item_done(entry["cmid"], done)        # the app's lists and Updates say so at once
    return {"done": done}, 200


NEWS_SHOWN = 3                      # entries of NEWS.md the app shows for a new version


_looking = threading.Lock()        # one look at GitHub at a time (two fetches fight over git's locks)


def _plain(text) -> str:
    """A NEWS.md entry as the app shows it: its own marks dropped, at most updates.ENTRY_CHARS long."""
    import re
    from uninotifier import updates
    text = re.sub(r"\*\*|`", "", str(text)).strip()
    return text if len(text) <= updates.ENTRY_CHARS else text[:updates.ENTRY_CHARS].rstrip() + "…"


def update(request: dict) -> tuple[dict, int]:
    """Settings → New version (updates.py, update_flow): "look" fetches and says what is waiting, with the version it
    describes and the one running; "install" takes that version back and installs it only while it is still the one
    offered (a newer one offered since, by the daily look, is refused: its news was not shown), then restarts the bot;
    when it was not installed, Updates says why. (answer, HTTP status)."""
    from uninotifier import updates
    from uninotifier.bot import update_flow
    if request.get("action") == "look":
        if not _looking.acquire(blocking=False):
            return {"state": "looking"}, 200            # another look is running: this one waits for its answer next time
        try:
            found = updates.look()
        finally:
            _looking.release()
        if found is None:
            return {"state": "unavailable", "clone": updates.is_clone()}, 200
        if not found["behind"]:
            return {"state": "current"}, 200
        updates.offer(found["sha"])
        return {"state": "ready", "behind": found["behind"], "sha": found["sha"], "running": update_flow.VERSION,
                "news": [{"title": _plain(e["title"]), "text": _plain(e["text"])} for e in found["news"][:NEWS_SHOWN]],
                "more": max(0, len(found["news"]) - NEWS_SHOWN),
                "subjects": updates.visible_subjects(found["subjects"])[:updates.SUBJECTS_SHOWN]}, 200
    if request.get("action") == "install":
        offered = updates.offered()
        if not offered or request.get("sha") != offered:
            return {"error": "Look for the new version again first."}, 409
        if not update_flow.start():
            return {"error": "An update is already running."}, 409
        return {"started": True}, 200
    if request.get("action") == "status":         # while it installs: is it still running, and which version runs
        return {"updating": update_flow.running(), "running": update_flow.VERSION}, 200
    return {"error": "Unknown update action."}, 400


def check_now() -> bool:
    """Start a manual check. False when one is already running."""
    return checks.start_check()
