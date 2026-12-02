"""
What the web app shows, as plain JSON-ready data — read from what the bot already keeps on this PC. Nothing here
signs in or reads Moodle or the portal: a screen never costs a request to the university.

  today()   the next lecture (or the one on now), today's lectures, the open tasks closest first, and the GPA.
"""

import json
import time
from datetime import datetime, timedelta

from uninotifier import gpa, paths, schedule, tasks

STATE_FILE = paths.DATA / "saved_items.json"      # what the scheduled check last read from Moodle
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")      # datetime.weekday() order
TASKS_SHOWN = 8


def _saved_state() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _minutes(hhmm: str) -> int | None:
    try:
        hours, minutes = str(hhmm).split(":")
        return int(hours) * 60 + int(minutes)
    except ValueError:
        return None


def _lecture(lecture: dict, day: datetime) -> dict | None:
    """One timetable entry on a given date, with its start and end as timestamps; None when unreadable."""
    start, end = _minutes(lecture.get("start", "")), _minutes(lecture.get("end", ""))
    if start is None or end is None:
        return None
    midnight = day.replace(hour=0, minute=0, second=0, microsecond=0)
    return {"course": str(lecture.get("course") or ""), "course_ar": str(lecture.get("course_ar") or ""),
            "mode": str(lecture.get("mode") or ""), "place": str(lecture.get("place") or ""),
            "section": str(lecture.get("section") or ""), "start": lecture.get("start"), "end": lecture.get("end"),
            "starts": (midnight + timedelta(minutes=start)).timestamp(),
            "ends": (midnight + timedelta(minutes=end)).timestamp()}


def lectures_on(days: dict, day: datetime) -> list[dict]:
    found = [_lecture(lec, day) for lec in days.get(DAY_KEYS[day.weekday()]) or [] if isinstance(lec, dict)]
    return sorted((lec for lec in found if lec), key=lambda lec: lec["starts"])


def next_lecture(days: dict, now: datetime) -> dict | None:
    """The lecture on now, else the next one within a week; with "live" and "in_minutes"."""
    for offset in range(8):
        for lec in lectures_on(days, now + timedelta(days=offset)):
            if lec["ends"] > now.timestamp():
                live = lec["starts"] <= now.timestamp()
                return {**lec, "live": live, "in_minutes": 0 if live else int((lec["starts"] - now.timestamp()) // 60)}
    return None


def _task(task: dict) -> dict:
    return {"kind": task["kind"], "name": str(task["name"]), "course": str(task["course"]), "url": task.get("url"),
            "due": task.get("due"), "opens": task.get("opens"), "late": bool(task.get("late")),
            "progress": task.get("progress")}


def _gpa() -> dict:
    state = gpa.load()
    courses = state.get("courses") or {}
    return {"cumulative": state.get("cgpa"),
            "projected": gpa.cumulative(courses, state.get("cgpa"), state.get("passed_hours")),
            "semester": gpa.semester_average(courses)}


def today(now: datetime | None = None) -> dict:
    now = now or datetime.now()
    days = (schedule.load_schedule().get("days") or {})
    open_now = tasks.open_tasks(_saved_state(), now.timestamp())
    return {"now": now.timestamp(),
            "next": next_lecture(days, now),
            "today": lectures_on(days, now),
            "tasks": [_task(t) for t in open_now[:TASKS_SHOWN]],
            "task_count": len(open_now),
            "gpa": _gpa(),
            "generated": time.time()}
