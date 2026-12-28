"""
Open tasks: every Moodle assignment and quiz — and every Cambridge One assignment —
that still needs you, for the ⏳ Upcoming Tasks screen.

Open means
  • an assignment that is not submitted, with its due date ahead — or with no due
    date at all — or OVERDUE while Moodle still takes a submission (a date left
    from last year's copy of the course, late work accepted). An assignment
    leaves the list only when it is handed in, closed or removed from the
    course: Moodle's "done" mark does not end it (opening the page can set it);
  • a quiz not attempted yet whose closing time is ahead (or that has none);
  • a Cambridge One assignment with activities left and its due date ahead.
Any other due date that has passed is no longer a task: its reminders have had their turn. Nor is one the
instructor hid (scan.check_hidden): it is not on the course page and its own address leads away from it.
"""

import json
import time

from uninotifier import cambridge, moodle


def _task(kind: str, name: str, course: str, url: str | None, due: float | None,
          opens: float | None = None, progress: str | None = None, late: bool = False) -> dict:
    return {"kind": kind, "name": name, "course": course, "url": url, "due": due, "opens": opens,
            "progress": progress, "late": late}


def _moodle(state: dict, now: float) -> list[dict]:
    deadlines = state.get("deadlines") or {}
    undated = state.get("undated") or {}
    later = {key: at for key, at in (state.get("opens") or {}).items() if at > now}     # assignments not open yet
    found = []
    for key, d in deadlines.items():
        if d.get("submitted") or d.get("notice") == "removed" or d.get("hidden"):
            continue
        name, course, url = d.get("name", "?"), d.get("course", ""), d.get("url")
        if d.get("type") == "assign":
            if d.get("timestamp", 0) > now:
                found.append(_task("assign", name, course, url, d["timestamp"], later.get(key)))
            elif d.get("late_open"):                                 # overdue, and Moodle still takes it
                found.append(_task("assign", name, course, url, d["timestamp"], late=True))
        elif d.get("type") == "quiz":
            opens, closes = moodle.quiz_times(d)
            if closes and closes > now:
                found.append(_task("quiz", name, course, url, closes, opens))
            elif not closes and opens and opens > now:      # only the opening time is known
                found.append(_task("quiz", name, course, url, None, opens))
    for item in (state.get("content") or {}).values():
        kind = item.get("type")
        if kind not in ("assign", "quiz"):
            continue
        key = f'{kind}-{moodle.extract_cmid(item.get("url", ""))}'
        if key in deadlines or undated.get(key):
            continue
        if item.get("done") and (kind != "assign" or key not in undated):
            continue        # a quiz marked done; an assignment marked done and not read yet (the next check reads it)
        found.append(_task(kind, item.get("name", "?"), item.get("course", ""), item.get("url"), None, later.get(key)))
    return found


def _read_json(path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _cambridge(now: float) -> list[dict]:
    """Read as they are: cambridge.py owns these files (and repairs them), this only looks."""
    if not cambridge.active():
        return []
    seen = _read_json(cambridge.SEEN_FILE).get("seen") or {}
    feed = {"assignmentsData": _read_json(cambridge.FEED_FILE)}       # the feed as last read
    progress = {a["id"]: cambridge._progress(a) for a in cambridge.parse(feed)}
    url = cambridge.assignments_url()
    found = []
    for ident, a in seen.items():
        due = a.get("due")
        if a.get("submitted") is not True and due and due > now:
            found.append(_task("cambridge", a.get("title", "Assignment"), cambridge.COURSE, url, due,
                               progress=progress.get(ident, "not submitted yet")))
    return found


def open_tasks(state: dict, now: float | None = None) -> list[dict]:
    """Every open task, the closest date first; those without a date last."""
    now = time.time() if now is None else now
    found = _moodle(state, now) + _cambridge(now)
    return sorted(found, key=lambda t: (t["due"] or t["opens"] or float("inf"), t["name"]))
