"""
"I have finished my lectures": stops the term's lecture alerts at your word, for when the classes are over and
nothing else tells the app so. Around the end of each term Today asks, and one notification points there; the Week
screen has the button at any time.

A lecture nobody rang for is worse than one alert too many, so the alerts come back by themselves: with a different
timetable, or on the day the next term starts.

State: data/lectures_end.json — {"timetable": key, "from": "YYYY-MM-DD", "until": "YYYY-MM-DD", "later": when,
"told": "YYYY-MM-DD"}.
"""

import json
import threading
from datetime import date, datetime

from uninotifier import fileio, finals, paths, portal_pages

STATE_FILE = paths.DATA / "lectures_end.json"
# the weeks a term's classes end in, as (month, day) from and to: when to ask, never when to stop by itself
ASK_BETWEEN = (((12, 27), (2, 14)), ((5, 25), (6, 30)), ((8, 20), (9, 14)))
ASK_AGAIN_SECONDS = 7 * 86400                 # after "not yet"
TELL_HOURS = range(15, 21)                    # the one notification: after the day's lectures

lock = threading.RLock()


def load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    return state if isinstance(state, dict) else {}


def _change(**values) -> None:
    with lock:
        fileio.write_json_atomic(STATE_FILE, {**load(), **values})


def next_term(today: date) -> date:
    """The first day a term starts after `today`."""
    return min(day for year in (today.year, today.year + 1)
               for day in (date(year, month, first) for month, first in portal_pages.TERM_STARTS.values())
               if day > today)


def ended(now: datetime, sched: dict) -> bool:
    """You said the lectures are over, and this is still that term and that timetable."""
    state = load()
    return state.get("timetable") == finals.timetable_key(sched) and now.date().isoformat() < str(state.get("until") or "")


def stopped_day(day: date, now: datetime, sched: dict) -> bool:
    """Whether a day is after your "yes", so nothing is asked about it. The day you said it still counts: you may
    have said it before that day's last lecture."""
    return ended(now, sched) and day.isoformat() > str(load().get("from") or "")


def stop(now: datetime, sched: dict) -> None:
    _change(timetable=finals.timetable_key(sched), until=next_term(now.date()).isoformat(), **{"from": now.date().isoformat()})


def resume(now: datetime) -> None:
    """The alerts back on; you are not asked again right away."""
    _change(timetable=None, until=None, later=now.timestamp())


def later(now: datetime) -> None:
    """Not yet: asked again in a week."""
    _change(later=now.timestamp())


def season(today: date) -> str | None:
    """The first day of the asking weeks `today` is in, or None outside them."""
    for (month, day), (last_month, last_day) in ASK_BETWEEN:
        for year in (today.year - 1, today.year):
            first = date(year, month, day)
            if first <= today <= date(year + (last_month < month), last_month, last_day):
                return first.isoformat()
    return None


def rings(sched: dict) -> bool:
    """Whether the timetable has a lecture that is announced at all (schedule.due_messages: "remind_modes")."""
    modes = sched.get("remind_modes", ["Online"])
    return any(lec.get("mode") in modes for found in (sched.get("days") or {}).values() for lec in found)


def asking(now: datetime, sched: dict) -> bool:
    """Whether Today asks: the term is about over, there are lectures that still ring, and no "not yet" this week."""
    if not season(now.date()) or not rings(sched):
        return False
    put_off = load().get("later")
    if isinstance(put_off, (int, float)) and now.timestamp() - put_off < ASK_AGAIN_SECONDS:
        return False
    return not ended(now, sched) and not finals.alerts_off(now, sched)


def question(now: datetime, sched: dict) -> str | None:
    """The notification that is due: once in a term's asking weeks, in the afternoon."""
    if now.hour not in TELL_HOURS or not asking(now, sched) or load().get("told") == season(now.date()):
        return None
    return "\n".join([
        "*Finished your lectures?*", "",
        "If your classes are over, I can stop the lecture reminders until next term: answer on Today in the app."])


def told(now: datetime) -> None:
    _change(told=season(now.date()))
