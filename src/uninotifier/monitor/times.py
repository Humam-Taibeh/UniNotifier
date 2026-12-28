"""
A quiz or an assignment whose time the instructor moved. Moodle sends nothing about it, so the check keeps the times
each activity's own page shows (the page it reads anyway, for the submission or the attempt) and tells when one differs.

saved["times"][key]          the times last seen: "opens" and "closes" of a quiz, "opens" and "due" of an assignment
saved["time_changes"][key]   a change still owed to you; dropped once it is told
"""

import logging
import time

from uninotifier import media
from uninotifier import moodle
from uninotifier.monitor import config, notify

log = logging.getLogger("uninotifier")

SAME = 60           # seconds: the calendar keeps seconds a page does not print
ONE_BY_ONE = 3      # more changes than this in one go are told in one message


def _moved(before: float | None, now: float | None) -> bool:
    return bool(now) and (not before or abs(before - now) >= SAME)


def _differs(before: float | None, now: float | None) -> bool:
    """Another time than before: moved, added or taken away."""
    return _moved(before, now) or bool(before and not now)


def _known(kind: str, entry: dict | None) -> dict:
    """What the deadline entry says, for a page that shows no dates."""
    if not entry:
        return {}
    found = ({"due": entry.get("timestamp")} if kind == "assign"
             else dict(zip(("opens", "closes"), moodle.quiz_times(entry))))
    return {field: at for field, at in found.items() if at}


def _closed_before(old: dict | None, kind: str, current: dict, now: float) -> dict | None:
    """Work whose date had passed before its page was ever read, and now has one ahead: it was extended. What the
    entry of the last run said is what to compare with; None for anything else."""
    past = _known(kind, old)
    if past and max(past.values()) <= now < max(current.values(), default=0):
        return {**current, **past}
    return None


def _correct(kind: str, entry: dict, page: dict, now: float, no_opening: bool) -> None:
    """The page is what Moodle enforces: the entry (its task, its reminders) takes its times. A quiz that is open
    and was entered without an opening time keeps none, so its reminders still count down to its closing."""
    if kind == "assign":
        if _moved(entry.get("timestamp"), page.get("due")):
            entry["timestamp"] = page["due"]
        return
    opens, closes = moodle.quiz_times(entry)
    shown = page.get("opens")
    if shown:
        entry.pop("no_opening", None)
    elif no_opening and opens:
        entry["no_opening"] = opens         # the calendar may still list it: update_deadlines skips that one
    new_opens = None if no_opening else shown if shown and (opens or shown > now) else opens
    new_closes = page.get("closes") or closes
    if _differs(opens, new_opens) or _differs(closes, new_closes):
        entry.update(opens=new_opens, closes=new_closes, timestamp=new_opens or new_closes,
                     event="open" if new_opens else "close")


def _rearm(change: dict, entry: dict | None, now: float) -> None:
    """Once you are told: the reminders (and an assignment's "closed") were about the old time. A window the new time
    is already inside counts as sent, the message has just said it."""
    at = (entry or {}).get("timestamp")
    moved = [change["now"].get(field) for field in change["was"]]          # None: that time was taken away
    if not at or not any(time_ is None or abs(time_ - at) < SAME for time_ in moved):
        return
    for flag, window in config.REMINDER_WINDOWS:
        entry[f"reminded_{flag}"] = at - now <= window
    if change["type"] == "assign" and at > now:
        entry.pop("late_open", None)
        entry.pop("notice", None)


def watch(saved: dict, deadlines: dict, pages: dict, finished: set) -> None:
    """`pages`: {key: (content item, the dates its page shows)} for every activity page read this run; `finished`:
    the keys handed in or attempted. Compares with what was last seen and keeps what is to be told. An activity
    seen for the first time is only kept."""
    now = time.time()
    seen = saved.setdefault("times", {})
    owed = saved.setdefault("time_changes", {})
    for key, (item, page) in pages.items():
        kind, entry = item["type"], deadlines.get(key)
        before, known = seen.get(key), _known(kind, entry)
        # the page shows its dates and no opening one, where an opening time lay ahead: the instructor took it away
        ahead = max((before or {}).get("opens") or 0, known.get("opens") or 0) > now
        no_opening = bool(page) and "opens" not in page and ahead
        if no_opening:
            known.pop("opens", None)
        current = {**known, **page}
        if entry:
            _correct(kind, entry, page, now, no_opening)
        if before is None:
            before = _closed_before((saved.get("deadlines") or {}).get(key), kind, current, now)
        seen[key] = {**(before or {}), **current}
        gone = no_opening and bool((before or {}).get("opens"))
        if no_opening:
            seen[key].pop("opens", None)
        if key in finished or (entry or {}).get("submitted") or (entry or {}).get("hidden"):
            owed.pop(key, None)
            continue
        if before is None:
            continue
        moved = [field for field, at in current.items() if _moved(before.get(field), at)]
        moved += ["opens"] if gone else []
        # a time that was and is in the past asks nothing of you (an old date tidied up)
        if not any(max(before.get(field) or 0, current.get(field) or 0) > now for field in moved):
            continue
        was = dict(owed.get(key, {}).get("was", {}))
        for field in moved:
            was.setdefault(field, before.get(field))
        was = {field: at for field, at in was.items() if _differs(at, seen[key].get(field))}
        if not was:                                 # moved back before it was told
            owed.pop(key, None)
            continue
        owed[key] = {"type": kind, "name": item.get("name", "?"), "course": item.get("course", ""),
                     "url": item.get("url"), "now": dict(seen[key]), "was": was}
        log.info("  %s: its time was changed", item.get("name"))


def tell(saved: dict, on_sent=None) -> None:
    """One message per change, or one for all of them when there are many. What could not be sent stays owed."""
    owed = saved.get("time_changes") or {}
    groups = [list(owed)] if len(owed) > ONE_BY_ONE else [[key] for key in owed]
    for keys in groups:
        try:
            changes = [owed[key] for key in keys]
            url = changes[0].get("url") if len(changes) == 1 else None
            sent = notify.deliver(media.build_time_change_message(changes), url=url)
        except Exception:
            log.exception("Could not tell that a time was changed")
            continue
        if sent:
            for key in keys:            # here, and not when it was found: a run tried again starts from old entries
                _rearm(owed.pop(key), (saved.get("deadlines") or {}).get(key), time.time())
            if on_sent:
                on_sent()
