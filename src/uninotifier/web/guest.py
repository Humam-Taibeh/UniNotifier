"""
Guest look-up in the web app: another student's record, once (the same pages and the same
summary and target rules of guest.py), plus their timetable for Free together (freetime.py) — on the owner's paired
device.

  start   {"action": "start", "user": student ID, "password": ...}: the sign-in starts in the background, holding
          the portal lock (one portal reading at a time, the owner's own included). The password is passed to that
          reading only: it is never kept here, never written to disk or a log, never put in an answer or an error.
  code    {"action": "code", "code": ...}: the verification code the portal sent to the guest's phone or e-mail.
  target  {"action": "target", "target": 40-100}: what they must average to reach a cumulative GPA (guest.trajectory).
  end     {"action": "end"}: sign out — everything of the guest is forgotten at once (a waiting sign-in stops).

The record lives in this process's memory only and is forgotten FORGET_AFTER seconds after it was read, at sign-out,
or when the bot stops. Nothing goes to the feed, a notification, gpa.json or portal_debug/.
Threat model: only a paired device reaches this (server.py: session cookie, the app's own origin, JSON only); the
look-up is one at a time; a student ID is checked against USER_RE; a password or a code has a
length limit; the portal's own errors are redacted before they reach the app.
"""

import logging
import queue
import re
import threading
import time

from uninotifier import failsafe, notifier

log = logging.getLogger("uninotifier")

FORGET_AFTER = 15 * 60          # a guest's record is forgotten this long after it was read
# The pages a guest look-up reads: their transcript, this term's marks (grades), the financial page ONLY for their
# major, and their home page for their timetable: Free together compares it with yours. The one sign-in the owner
# asked for; nothing is read again later.
GUEST_SECTIONS = ["transcript", "grades", "balance", "home"]


def _sections() -> list[str]:
    return list(GUEST_SECTIONS)


CODE_WAIT = 5 * 60              # how long a sign-in waits for the verification code
USER_RE = re.compile(r"\w{4,20}")          # a student ID
PASSWORD_MAX = 128
TARGET_RANGE = (40, 100)

_lock = threading.Lock()
_session: dict = {}             # state (signing | code | done | failed), user, run (this look-up's own object), ...


def _now(now: float | None) -> float:
    return time.time() if now is None else now


def _forget_if_old(now: float) -> None:
    """A finished look-up (its record, or why it failed, and the student ID) goes FORGET_AFTER after it ended. A timer
    does it on time (_read); this is the same rule for whoever asks first."""
    if _session.get("state") in ("done", "failed") and now - _session.get("read_at", now) > FORGET_AFTER:
        _session.clear()


def state(now: float | None = None) -> dict:
    """What the app shows: idle, signing in, waiting for the code, failed (and why), or the record."""
    with _lock:
        _forget_if_old(_now(now))
        s = _session
        if not s:
            return {"state": "idle", "forget_minutes": FORGET_AFTER // 60}
        out = {"state": s["state"], "user": s["user"]}
        if s["state"] == "code":
            out.update(rejected=s.get("rejected", False), until=s.get("until"))
        elif s["state"] == "failed":
            out.update(error=s["error"], detail=s.get("detail", ""))
        elif s["state"] == "done":
            out.update(record=s["view"], forget_at=s["read_at"] + FORGET_AFTER)
        return out


def act(request: dict, now: float | None = None) -> tuple[dict | None, str]:
    """One step of the look-up: (the new state, "") or (None, what went wrong)."""
    action = request.get("action")
    if action == "start":
        problem = start(request.get("user"), request.get("password"))
    elif action == "code":
        problem = code(request.get("code"))
    elif action == "target":
        return target(request.get("target"))
    elif action == "end":
        end()
        problem = ""
    else:
        problem = "That is not a step of the guest look-up."
    return (None, problem) if problem else (state(now), "")


def start(user, password) -> str:
    """Begin a sign-in as the guest. "" when it started; otherwise why not."""
    from uninotifier.bot import portal_flow
    if not isinstance(user, str) or not USER_RE.fullmatch(user.strip()):
        return "Type their student ID (the portal username)."
    if not isinstance(password, str) or not password or len(password) > PASSWORD_MAX:
        return "Type their portal password."
    user = user.strip()
    with _lock:
        if _session.get("state") in ("signing", "code"):
            return "A guest look-up is already running."
        if not portal_flow._portal_lock.acquire(blocking=False):
            return "A portal request is already running — try again in a minute."
        run = object()
        _session.clear()
        _session.update(state="signing", user=user, run=run)
    try:
        threading.Thread(target=_read, args=(run, user, password), name="guest-web", daemon=True).start()
    except BaseException:
        portal_flow._portal_lock.release()               # never left held: every portal feature would wait for it
        with _lock:
            _session.clear()
        raise
    return ""


def code(text) -> str:
    """The verification code, while the sign-in waits for it."""
    from uninotifier.bot import portal_flow
    value = re.sub(r"[\s-]", "", text) if isinstance(text, str) and len(text) <= 14 else ""
    if not portal_flow.CODE_TEXT_RE.fullmatch(value):
        return "Type the code the portal sent them."
    with _lock:
        if _session.get("state") != "code":
            return "The sign-in is not waiting for a code."
        answers = _session["answers"]
        _session.update(state="signing", rejected=False)
    answers.put(value)
    return ""


def end() -> None:
    """Sign out of the guest: forgotten now. A sign-in still waiting for its code stops waiting."""
    with _lock:
        answers = _session.get("answers")
        _session.clear()
    if answers is not None:
        answers.put(None)


def target(value) -> tuple[dict | None, str]:
    from uninotifier import guest
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not TARGET_RANGE[0] <= value <= TARGET_RANGE[1]:
        return None, f"Pick a target between {TARGET_RANGE[0]} and {TARGET_RANGE[1]}."
    with _lock:
        _forget_if_old(time.time())
        semesters = _session.get("semesters") if _session.get("state") == "done" else None
    if semesters is None:
        return None, "This guest session has ended."
    plan = guest.trajectory(semesters, float(value))
    return {"target": float(value), "in_progress": plan["in_progress"], "term_hours": plan["term_hours"],
            "rows": [{"terms": n, "hours": hours, "needed": needed, "verdict": verdict}
                     for n, hours, needed, verdict in plan["rows"]]}, ""


# ------------------------------------------------------------------ the reading (a worker thread)

def _ours(run) -> bool:
    return _session.get("run") is run


def _ask_code(run, attempt: int, rejected: bool) -> str | None:
    """portal.fetch_many asks for the code: the app shows the code field until it is typed (or CODE_WAIT passes)."""
    answers: queue.Queue = queue.Queue()
    with _lock:
        if not _ours(run):
            return None                                  # signed out meanwhile: no code, the reading stops
        _session.update(state="code", answers=answers, rejected=rejected, until=time.time() + CODE_WAIT)
    try:
        return answers.get(timeout=CODE_WAIT)
    except queue.Empty:
        return None
    finally:
        with _lock:
            if _ours(run):
                _session.pop("answers", None)
                if _session.get("state") == "code":
                    _session["state"] = "signing"


def _read(run, user: str, password: str) -> None:
    """Sign in as the guest and keep what was read (in memory). The caller took the portal lock; it is released here,
    BEFORE the outcome shows: whoever sees it finished can start the next portal reading at once."""
    from uninotifier.bot import portal_flow
    outcome = {"state": "failed", "error": "crashed", "detail": ""}
    try:
        outcome = _fetch(run, user, password)
    finally:
        portal_flow._portal_lock.release()
        with _lock:
            if _ours(run):                               # signed out while it read: nothing is kept
                _session.update(outcome, read_at=time.time())
                timer = threading.Timer(FORGET_AFTER + 1, _forget, args=(run,))
                timer.daemon = True                      # forgotten on time even if no one looks again
                timer.start()


def _forget(run) -> None:
    with _lock:
        if _ours(run):
            _session.clear()


def _fetch(run, user: str, password: str) -> dict:
    """One portal reading as the guest -> what the session becomes: done (the record) or failed (and why)."""
    from uninotifier import maintenance, portal
    try:
        from uninotifier.web import register
        results = portal.fetch_many(_sections(), lambda a, r: _ask_code(run, a, r),
                                    creds=(user, password), keep_debug=False, extra=register.guest_look)
    except maintenance.PortalUnavailable:
        return {"state": "failed", "error": "down", "detail": ""}
    except portal.PortalError as e:                      # what the portal said; never the password, whatever the page said
        return {"state": "failed", "error": "refused",
                "detail": notifier.redact(str(e).replace(password, "•••"))[:300]}
    except Exception as e:
        log.exception("Web app: a guest look-up crashed")
        failsafe.bug("bot:web-guest", "A guest look-up in the web app crashed", e, "Try it again in a moment.")
        return {"state": "failed", "error": "crashed", "detail": ""}
    try:
        view, semesters = _view(results)
    except Exception as e:                               # an odd page must not leave the app spinning
        log.exception("Web app: a guest record could not be shown")
        failsafe.bug("bot:web-guest", "A guest record could not be shown in the web app", e, "Try it again in a moment.")
        return {"state": "failed", "error": "unreadable", "detail": ""}
    if view is None:
        return {"state": "failed", "error": "unreadable", "detail": ""}
    return {"state": "done", "view": view, "semesters": semesters}


def _view(results: dict) -> tuple[dict | None, list]:
    """The guest's record for the app, and the semesters the target calculator needs. (None, []) without a transcript."""
    from uninotifier import finals, gpa, gradebook, guest, portal_pages
    from uninotifier.web import data
    record = results.get("transcript")
    semesters = ((record.data or {}).get("semesters") or []) if record else []
    if not semesters:
        return None, []
    figures = record.figures or {}
    finance = results.get("balance")
    major = portal_pages.parse_major(finance.tables) if finance is not None and finance.found else None
    owed_now = (finance.figures or {}).get("balance") if finance is not None and finance.found else None
    fees = {"due": owed_now} if owed_now is not None else None        # positive: owed to the university; negative: in credit
    raw_status = (record.data or {}).get("status")
    overlay = finals.marks_overlay(results.get("grades"), semesters)
    in_progress = any(c.get("passed") is None for c in semesters[0]["courses"])
    done_terms = semesters[1:] if in_progress else semesters
    names = data.Names((record.data or {}).get("plan"), data._saved_state())
    owed = [{"code": str(c.get("code") or ""), "name_ar": str(c.get("name") or ""),
             "name_en": names.en.get(str(c.get("code") or "")), "mark": c.get("mark"), "term": c.get("term"),
             "retaking": in_progress and any(gradebook._same_course(c, r) for r in semesters[0]["courses"])}
            for c in guest._owed(done_terms)]
    view = {"cgpa": figures.get("record_cgpa", figures.get("cgpa")), "portal_cgpa": figures.get("cgpa"),
            "passed_hours": figures.get("passed_hours"), "record_hours": figures.get("record_hours"),
            "status": portal_pages.english_status(raw_status) if raw_status else None, "status_ar": raw_status,
            "major": major, "terms": data.terms_of(semesters, names, overlay), "owed": owed,
            "pass_mark": gpa.PASS_MARK, "together": None, "degree": None, "registration": None, "register": None, "fees": fees,
            "next_registered": _next_registered(record.data or {}, names)}
    plan, ahead = portal_pages.plan_of(record.data or {})
    parts = {"together": lambda: _together(results.get("home"), names),     # each on its own: one that fails
             "degree": lambda: _degree(plan, semesters, names, ahead),             # leaves the rest of the record
             "registration": lambda: data.registration_of(plan, semesters, names),
             "register": lambda: (results.get("extra").data if results.get("extra") is not None else None)}
    for key, build in parts.items():
        try:
            view[key] = build()
        except Exception as e:
            log.exception("Web app: the guest's %s could not be worked out", key)
            failsafe.bug(f"bot:web-guest-{key}", f"A guest's {key} could not be worked out in the web app", e,
                         "The friend's record still shows, without it.")
    return view, semesters


def _next_registered(found: dict, names) -> dict | None:
    """The courses they registered for the term ahead, as their transcript lists them; None when they registered none."""
    terms = [t for t in found.get("ahead") or [] if isinstance(t, dict) and t.get("courses")]
    if not terms:
        return None
    term = terms[-1]                                     # newest first: the last one is the nearest
    return {"term": str(term.get("term") or ""),
            "courses": [{"code": (code := str(c.get("code") or "")), "name_ar": str(c.get("name") or ""),
                         "name_en": names.en.get(code), "hours": c.get("hours")}
                        for c in term["courses"] if isinstance(c, dict)]}


def _degree(plan, semesters: list, names, ahead: dict | None = None) -> dict | None:
    """Their degree plan from their own study plan (the transcript page lists it): what is done, what is left, this
    term's courses, the placement exams, and when they may graduate — as your Degree plan shows yours."""
    from uninotifier.web import data
    if not isinstance(plan, dict) or not plan.get("categories"):
        return None
    return data.degree_of(plan, semesters, names, ahead)


def _together(home, names) -> dict | None:
    """Free together: their timetable (their portal home page) beside yours. None when theirs could not be read."""
    from uninotifier import classtable, freetime, schedule
    rows = (home.data or {}).get("timetable") if home is not None and home.found else None
    if not rows:
        return None
    slots = classtable.slots_from_rows(rows)
    mine = schedule.load_schedule()
    my_codes = {str(code): "" for code in (mine.get("course_codes") or {})}
    for slot in (classtable.load().get("slots") or []) if classtable.known() else []:     # a past term's: not trusted
        if isinstance(slot, dict) and slot.get("code"):
            my_codes[str(slot["code"])] = str(slot.get("section") or "")
    their_codes = {str(s["code"]): str(s.get("section") or "") for s in slots if s.get("code")}
    found = freetime.compare(freetime.week(mine.get("days") or {}), freetime.week(freetime.from_slots(slots)),
                             my_codes, their_codes)
    arabic = {str(s["code"]): s.get("course_ar") or "" for s in slots if s.get("code")}
    for course in found["shared"]:
        course.update(name_ar=arabic.get(course["code"], ""), name_en=names.en.get(course["code"]))
    return found
