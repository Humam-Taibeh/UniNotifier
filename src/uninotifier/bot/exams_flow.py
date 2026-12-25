"""
Midterm Watch in the bot (exams_watch.py has the rules, exams.py reads the site; the app's Grades shows the marks and
switches it):

  * every INTERVAL_SECONDS (while it is on) the exams site is read with the portal login, and each mark that appears
    or changes is told in the app — with the picture of the grade page, the mark, the mark out of 100, and the most
    the course can still reach;
  * every mark in use is handed to the grade calculator, which then knows the most each course can reach.
"""

import logging
import threading
import time

from uninotifier import exams, exams_watch, failsafe, gpa, notifier, portal, signin_guard
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")

TICK = 15                                   # seconds between looks at whether a look is due


def g(value: float) -> str:
    return f"{value:g}"


def best_possible(course: str, mark: dict) -> float:
    """The most the course can end on: the calculator's own figure when it knows the course, else 100 minus what the
    mark already lost."""
    known = gpa.load()["courses"].get(course)
    if known is not None:
        return gpa.ceiling(known)
    return max(0.0, 100.0 - max(mark["out_of"] - mark["got"], 0.0))


# ------------------------------------------------------------------ the watch itself

def _notify(item: dict, state: dict, creds: tuple[str, str]) -> bool:
    """One mark: its message, with the picture of the grade page when it can be taken."""
    mark = exams_watch.effective(state, item["course"])
    shown = {**item, "best": best_possible(item["course"], mark) if mark else None}
    if mark and mark["source"] == "you":
        shown["yours"] = f"{g(mark['got'])} / {g(mark['out_of'])}"
    text = exams_watch.message(shown)
    sent = notifier.send_message(text, lambda: next(iter(exams.screenshots(*creds, item["course_url"])), None))
    if sent:
        from uninotifier import feed
        feed.record("grade", text, item.get("course_url"))          # the phone too (web app); never raises
    return sent


def check_once(manual: bool = False) -> int:
    """One look. Returns how many marks you were told about (the first look says the watch is on)."""
    creds = portal.credentials()
    if creds is None:
        return 0
    # the portal's login: a password either site refuses is left alone
    if not manual and (signin_guard.blocked("portal") or signin_guard.blocked("exams")):
        exams_watch.skipped()
        return 0
    state = exams_watch.load()
    try:
        known = {name: found for name, found in state["courses"].items()       # a graded course kept before marks were stored is read again
                 if not (exams.number(found.get("overview", "")) is not None and "mark" not in found)}
        courses = exams.read(*creds, known=known)
    except exams.ExamsError as e:
        log.info("Midterm watch: not read (%s)", notifier.redact(str(e)))
        if "did not accept the sign-in" in str(e):           # the login, not the site being away
            signin_guard.refused("exams")
        exams_watch.skipped()
        if manual:
            notifier.send_message(f"⚠️ *Midterm Watch couldn't read the exams site*\n\n{escape_md(notifier.redact(str(e)))}")
        return 0
    signin_guard.accepted("exams")
    first = not state.get("started")
    news, new_state = exams_watch.compare(state, courses)
    exams_watch.apply_to_gpa(new_state)                       # the marks are known to the calculator before you are told
    sent, failed = 0, False
    if first:
        failed = not notifier.send_message(exams_watch.intro(courses))
    for item in news:
        if _notify(item, new_state, creds):
            sent += 1
            log.info("Midterm watch: told about %s — %s", item["course"], item["exam"])
        else:
            failed = True
    if failed:                                # something did not go out: nothing is remembered, the next look tells again
        exams_watch.skipped()
        return sent
    exams_watch.save_look(new_state)          # what you changed in the app meanwhile stays
    return sent + (1 if first else 0)


def loop() -> None:
    while True:
        try:
            if portal.credentials() is not None and exams_watch.due():
                check_once()
        except Exception as e:
            log.exception("The midterm watch failed")
            failsafe.bug("bot:exams-watch", "The Midterm Watch is failing", e,
                         "You may not be told when a midterm mark appears until it is fixed.")
        time.sleep(TICK)


def start() -> None:
    threading.Thread(target=loop, name="exams", daemon=True).start()
