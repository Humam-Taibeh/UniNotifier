"""
What the web app shows, as plain JSON-ready data — read from what the bot already keeps on this PC. Nothing here
signs in or reads Moodle or the portal: a screen never costs a request to the university.

  today()   the next lecture (or the one on now), today's lectures, the open tasks closest first, and the GPA.
  inbox()   what the bot told you lately (the feed: Moodle files and posts, doctors' messages, notifications).
  degree()  the study plan from the last transcript the bot read: what is left, this term, the placement exams.
"""

import json
import time
from datetime import datetime, timedelta

from uninotifier import attendance, autoschedule, degreeplan, feed, gpa, paths, reminders, schedule, tasks

STATE_FILE = paths.DATA / "saved_items.json"      # what the scheduled check last read from Moodle
TRANSCRIPT_FILE = paths.DATA / "portal_cache" / "transcript.json"   # the last transcript read (portal_flow keeps it)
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


def tasks_screen(now: datetime | None = None) -> dict:
    """Tasks & Reminders: every open task (closest first), the reminders still to come, and the two quick times a
    new reminder can take — the next campus day, the next lecture — as on Slack."""
    now = now or datetime.now()
    saved = _saved_state()
    names = Names(_transcript_plan()[0], saved)
    lecture = reminders.before_next_lecture(None, now)
    campus = reminders.next_campus_day(now)
    return {"now": now.timestamp(),
            "tasks": [{**_task(t), "course_ar": names.ar_by_en.get(str(t["course"]), "")}
                      for t in tasks.open_tasks(saved, now.timestamp())],
            "reminders": [{"id": r["id"], "note": r.get("note", ""), "due": r.get("due"), "course": r.get("course") or "",
                           "url": r.get("url")} for r in reminders.pending(now.timestamp())],
            "choices": {"campus": campus.timestamp() if campus else None,
                        "lecture": {"at": lecture[0].timestamp(), "course": lecture[1]} if lecture else None},
            "note_limit": reminders.NOTE_LIMIT}


WEEK = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")


def week(now: datetime | None = None) -> dict:
    """The weekly timetable (Sunday first) and the absences counted per course, as 🎒 Attendance shows them on Slack:
    used, allowed (the rule's number or the one you set), left, and the state (ok, last, limit, deprived)."""
    now = now or datetime.now()
    sched = schedule.load_schedule()
    names = Names(_transcript_plan()[0], _saved_state())
    days = []
    for key in WEEK:
        lectures = []
        for lec in (sched.get("days") or {}).get(key) or []:
            if isinstance(lec, dict) and lec.get("start") and lec.get("end"):
                course = str(lec.get("course") or "")
                lectures.append({"course": course, "course_ar": str(lec.get("course_ar") or names.ar_by_en.get(course, "")),
                                 "start": str(lec["start"]), "end": str(lec["end"]), "mode": str(lec.get("mode") or ""),
                                 "place": str(lec.get("place") or ""), "section": str(lec.get("section") or "")})
        days.append({"day": key, "today": DAY_KEYS[now.weekday()] == key,
                     "lectures": sorted(lectures, key=lambda lec: _minutes(lec["start"]) or 0)})
    record = attendance.load()
    kinds = attendance.kinds(sched)
    counted = [{"course": course, "course_ar": names.ar_by_en.get(course, ""), "kind": kinds[course],
                **attendance.status(course, kinds[course], record)} for course in attendance.ordered(sched)]
    return {"now": now.timestamp(), "days": days, "attendance": counted}


def settings() -> dict:
    """The switches the app can change, whether a check runs, the paired devices (web/actions.py)."""
    from uninotifier.web import actions                 # imports the bot's Settings: only when asked
    return actions.state()


def inbox(limit: int = 60) -> dict:
    """What the bot told you lately (feed.py), newest first."""
    return {"items": feed.recent(limit), "generated": time.time()}


def _transcript_plan() -> tuple[dict | None, float | None]:
    """The study plan read with the last transcript (the portal answer the bot keeps), and when it was read."""
    try:
        saved = json.loads(TRANSCRIPT_FILE.read_text(encoding="utf-8"))
        plan = saved["result"]["data"].get("plan")
        return (plan if isinstance(plan, dict) and plan.get("categories") else None), float(saved["at"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


PLACEMENT_AR = {"Arabic": "اللغة العربية", "English": "اللغة الإنجليزية", "Computer Skills": "مهارات الحاسوب"}


class Names:
    """Each course's name in both languages, joined by the portal's course code — never by comparing names:
    English from your schedule.json's course_codes, then from Moodle (its course list carries the portal's code and
    the name students know); Arabic from the study plan the portal lists. A course Moodle has never shown you (one
    still to take) has no English name here yet: `en` lacks it, and the app says so rather than guessing."""

    def __init__(self, plan: dict | None = None, saved: dict | None = None):
        sched = schedule.load_schedule()
        self.en = {str(code): str(name) for code, name in (sched.get("course_codes") or {}).items() if name}
        for code, found in autoschedule.course_index((saved or {}).get("courses") or {}).items():
            self.en.setdefault(code, found["name"])
        self.ar = {str(c["code"]): str(c["name"]) for cat in (plan or {}).get("categories") or []
                   for c in cat.get("courses") or [] if isinstance(c, dict) and c.get("code") and c.get("name")}
        self.ar_by_en = {self.en[code]: self.ar[code] for code in self.en if code in self.ar}
        for lectures in (sched.get("days") or {}).values():
            for lec in lectures or []:
                if isinstance(lec, dict) and lec.get("course") and lec.get("course_ar"):
                    self.ar_by_en.setdefault(str(lec["course"]), str(lec["course_ar"]))


def _course(course: dict, names: Names | None = None) -> dict:
    code = str(course.get("code") or "")
    arabic = str(course.get("name") or code)
    return {"name": arabic, "name_ar": arabic, "name_en": names.en.get(code) if names else None, "code": code,
            "hours": course.get("hours"), "status": course.get("status")}


def _subject(course: dict) -> str:
    for word, english in degreeplan._SUBJECTS:
        if word in (course.get("name") or ""):
            return english
    return str(course.get("name") or course.get("code") or "")


def degree() -> dict:
    """The degree plan the way a student plans it (as 📚 Remaining Courses on Slack): what is still to take after
    this term group by group (a failed course first; an elective group says how many to pick), this term's
    courses, the groups this term completes, and the placement exams when they added hours."""
    plan, read_at = _transcript_plan()
    if not plan:
        return {"available": False}
    progress = degreeplan.progress(plan)
    names = Names(plan, _saved_state())
    groups, this_term, completes = [], [], []
    for category in degreeplan._counted(plan):
        title = degreeplan.english(category["name"])
        if category["remaining"] <= 0:
            continue
        this_term += [{**_course(c, names), "group": title, "group_ar": category["name"]}
                      for c in category["courses"] if c["status"] == "in_progress"]
        left = degreeplan.after_term(category)
        if left <= 0:
            completes.append({"title": title, "title_ar": category["name"]})
            continue
        others = sorted((c for c in category["courses"] if c["status"] not in degreeplan.DONE and c["status"] != "in_progress"),
                        key=lambda c: c["status"] != "failed")
        choice = degreeplan.is_choice(category)
        sizes = {c["hours"] for c in others}
        pick = int(-(-left // next(iter(sizes)))) if choice and len(sizes) == 1 and next(iter(sizes)) > 0 else None
        groups.append({"title": title, "title_ar": category["name"], "left": left, "choice": choice, "pick": pick,
                       "courses": [_course(c, names) for c in others]})
    exams = degreeplan.placement(plan)
    placement = None
    if exams and exams["extra"]:
        placement = {"extra": exams["extra"], "left": exams["left"],
                     "exams": [{"subject": _subject(c), "subject_ar": PLACEMENT_AR.get(_subject(c), c.get("name") or ""), "status": c["status"], "hours": c["hours"]} for c in exams["courses"]]}
    counted = progress["remaining"] - progress["after"]      # this term's hours that count (an extra elective does not)
    return {"available": True, "read_at": read_at,
            "progress": {**{k: progress[k] for k in ("degree", "passed", "remaining", "term", "after", "failed")},
                         "term_counted": counted},
            "groups": groups, "this_term": this_term, "completes": completes, "placement": placement}


def today(now: datetime | None = None) -> dict:
    now = now or datetime.now()
    days = (schedule.load_schedule().get("days") or {})
    saved = _saved_state()
    names = Names(_transcript_plan()[0], saved)
    open_now = tasks.open_tasks(saved, now.timestamp())
    nxt = next_lecture(days, now)
    if nxt and not nxt["course_ar"]:
        nxt["course_ar"] = names.ar_by_en.get(nxt["course"], "")
    return {"now": now.timestamp(),
            "next": nxt,
            "today": lectures_on(days, now),
            "tasks": [{**_task(t), "course_ar": names.ar_by_en.get(str(t["course"]), "")} for t in open_now[:TASKS_SHOWN]],
            "task_count": len(open_now),
            "gpa": _gpa(),
            "generated": time.time()}
