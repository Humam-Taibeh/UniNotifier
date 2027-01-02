"""
Sends the lecture messages that schedule.due_messages says are due.

Each online lecture produces two messages:
  one hour before — plain text;
  at the start    — the actionable alert: Join opens its meeting in the app, with
                       a screenshot of the post that published the link beside it
                       (or a note that no link has been posted yet).

Two processes can send these — the always-running bot, which checks every
few seconds so a message lands on the minute, and the scheduled monitor as a
fallback when the bot is down. Whoever claims a message first sends it: a claim
is an exclusively-created marker file, which is atomic, so the other one skips
it. A message that fails to send releases its claim and is retried on the next
tick. Needs no portal access.
"""

import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path

from uninotifier import checkin
from uninotifier import daily
from uninotifier import failsafe
from uninotifier import finals
from uninotifier import lectures_end
from uninotifier import lecturelinks
from uninotifier import media
from uninotifier import notifier, paths
from uninotifier import schedule

log = logging.getLogger("uninotifier")

CLAIM_DIR = paths.DATA / "lecture_sent"
STATE_FILE = paths.DATA / "saved_items.json"     # the attendance activities, from the monitor
CLAIM_KEEP_SECONDS = 3 * 86400
NO_LINK_NOTE = ("No meeting link has been posted yet — I'll send it as soon as it appears, "
                "and the next reminder will carry it.")


def _marker(key: str) -> Path:
    return CLAIM_DIR / (re.sub(r"[^\w.-]+", "_", key) + ".sent")


def claim(key: str, pending: bool = False) -> bool:
    """True for exactly one caller per key (daily.py's claims, in this folder; pending: confirm it once sent)."""
    return daily.claim_in(CLAIM_DIR, _marker(key).stem, pending)


def confirm(key: str) -> None:
    daily.confirm_in(CLAIM_DIR, _marker(key).stem)


def release(key: str) -> None:
    daily.release_in(CLAIM_DIR, _marker(key).stem)

def prune() -> None:
    cutoff = time.time() - CLAIM_KEEP_SECONDS
    for path in CLAIM_DIR.glob("*.sent") if CLAIM_DIR.is_dir() else []:
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass


def has_attendance(course: str) -> bool:
    """Whether the course has an attendance activity on Moodle (whichever online course it is)."""
    try:
        content = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("content", {})
    except (OSError, ValueError):
        return False
    return any(it.get("type") in media.ATTENDANCE_TYPES and media.clean_course_name(it.get("course", "")) == course
               for it in content.values())


def send_with_link(text: str, course: str, hint: bool = True, check_in: bool = False) -> bool:
    """A lecture message for the app, where Join opens its meeting; when the link came from the portal, the screenshot
    of the post or section that published it is kept beside it. check_in adds, when checkin.py checks that course in
    by itself, a line saying so. Without a link yet, a line saying it comes."""
    link = lecturelinks.entry(course)
    done = bool(check_in) and checkin.recorded_today(course)        # already checked in: it was told, with its proof
    if check_in and has_attendance(course) and checkin.covers(course) and not done:
        text += f"\n\n{checkin.LECTURE_NOTE}"
    if not link.get("url"):
        return notifier.send_message(f"{text}\n\n{NO_LINK_NOTE}")
    if hint and not done:
        text += "\n\nJoin, below, opens the meeting."
    return notifier.send_message(text, lambda: lecturelinks.shot_bytes(course))


def _to_app(text: str, course: str | None) -> None:
    """A lecture alert, kept as one (the phone told now), with its meeting link when it starts. Never raises: the
    alert itself is already kept."""
    from uninotifier import feed
    try:
        url = lecturelinks.entry(course).get("url") if course else None
    except Exception as e:
        log.exception("Lecture alert: its link could not be read for the app")
        failsafe.bug("lectures:app-link", "A lecture alert reached the app without its link", e)
        url = None
    feed.record("lecture", text, url)


def send_due(now: datetime | None = None) -> int:
    """Send every lecture message that is due and not yet sent; returns how
    many went out."""
    sent = 0
    now = now or datetime.now()
    sched = schedule.load_schedule()
    # asked every tick, due or not: it keeps the timetable that was in force when the finals season began
    over = finals.alerts_off(now, sched)
    over = lectures_end.ended(now, sched) or over
    for key, kind, text, course in [] if over else schedule.due_messages(sched, now):
        if not claim(key, pending=True):
            continue
        try:
            ok = (send_with_link(text, course, check_in=True) if kind == "start"
                  else notifier.send_message(text))
        except Exception as e:
            log.exception("Lecture message %s failed", key)
            failsafe.bug("lectures", "A lecture alert could not be sent", e)
            ok = False
        if ok:
            confirm(key)
            _to_app(text, course if kind == "start" else None)
            sent += 1
            log.info("Sent lecture message: %s", key)
        else:
            release(key)       # try again on the next tick
    sent += _ask_if_finished(now, sched)
    prune()
    return sent


def _ask_if_finished(now: datetime, sched: dict) -> int:
    """The one notification of a term's last weeks: have you finished your lectures? (lectures_end)."""
    text = lectures_end.question(now, sched)
    key = f"finished-{lectures_end.season(now.date())}"
    if not text or not claim(key, pending=True):
        return 0
    try:
        ok = notifier.send_message(text)
    except Exception as e:
        log.exception("The question about the end of the lectures failed")
        failsafe.bug("lectures:ended", "The question about the end of your lectures could not be sent", e)
        ok = False
    if not ok:
        release(key)
        return 0
    lectures_end.told(now)
    confirm(key)
    _to_app(text, None)
    return 1
