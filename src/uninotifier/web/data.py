"""
What the web app shows, as plain JSON-ready data — read from what the bot already keeps on this PC. Nothing here
signs in or reads Moodle or the portal: a screen never costs a request to the university.

  today()   the next lecture (or the one on now), today's lectures, the open tasks closest first, and the GPA.
  inbox()   what the bot told you lately (the feed: Moodle files and posts, doctors' messages, notifications).
  degree()  the study plan from the last transcript the bot read: what is left, this term, the placement exams.
  courses_screen()  each course of this term in one place: next lecture, absences, marks, open tasks, updates.
  grades_screen()   the GPA, each course's marks (gpa.json) and Finals Watch.
  record()  every term of the transcript and the tuition balance, from the portal answers the bot keeps.
  week()    the timetable, the absences, and the days whose attendance can be recorded at once.
"""

import logging
import re
import time
from datetime import date, datetime, timedelta

from uninotifier import attendance, autoschedule, degreeplan, feed, fileio, finals, gpa, paths, registration, registration_watch, reminders, schedule, tasks
from uninotifier.portal_pages import plan_of, record_of

log = logging.getLogger("uninotifier")

STATE_FILE = paths.DATA / "saved_items.json"      # what the scheduled check last read from Moodle
TRANSCRIPT_FILE = paths.DATA / "portal_cache" / "transcript.json"   # the last transcript read (portal_flow keeps it)
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")      # datetime.weekday() order
TASKS_SHOWN = 8
REMINDERS_SHOWN = 8


def _saved_state() -> dict:
    try:
        state = fileio.read_json_cached(STATE_FILE)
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
    found = [_lecture(lec, day) for lec in days.get(DAY_KEYS[day.weekday()]) or []
             if isinstance(lec, dict) and not lec.get("virtual")]       # a virtual-hall lab has no real time to show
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


def _me() -> dict:
    """Your name and photo for the top of Me (profile.py); empty until the bot has read Moodle's dashboard once."""
    from uninotifier import profile
    return profile.summary()


def tasks_screen(now: datetime | None = None) -> dict:
    """Tasks & Reminders: every open task (closest first), the reminders still to come, and the two quick times a
    new reminder can take — the next campus day, the next lecture."""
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


def registration_plan() -> dict:
    """Registration Plan for the term after this one, from the last transcript's study plan (registration.py — pure
    rules, no portal): every course still to take, open or not yet and why, and a suggestion for each number of hours
    offered. Reasons go as codes (the app words them in its language); never registers anything."""
    try:
        saved = fileio.read_json_cached(TRANSCRIPT_FILE)
        found = saved["result"]["data"]
        plan, semesters = plan_of(found)[0], record_of(found)            # next term, if registered, is not this term
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"available": False}
    return registration_of(plan, semesters, None)


def registration_of(plan, semesters: list, names: "Names | None") -> dict:
    """registration_plan() for any study plan: yours or a guest's. Pure rules; never registers anything."""
    try:
        if not isinstance(plan, dict) or not plan.get("categories") or any(
                "prereqs" not in c for cat in plan["categories"] for c in cat["courses"]):
            return {"available": False}
        term, kind = registration.next_term(registration.latest_term(semesters))
        advice = registration.advise(plan, kind)
    except (KeyError, TypeError, AttributeError, ValueError):      # a plan of an older shape: none rather than a crash
        return {"available": False}
    names = names or Names(plan, _saved_state())

    def entry(e: dict) -> dict:
        course = e["course"]
        return {"code": course["code"], "name_en": names.en.get(course["code"]), "name_ar": course["name"],
                "hours": course["hours"], "kind": e["kind"], "state": e["state"], "reason": e.get("reason"),
                "waits": [{"name_en": names.en.get(w["code"]), "name_ar": w["name"]} for w in e.get("waits") or []],
                "unknown": list(e.get("unknown") or []), "approval": bool(e.get("approval"))}
    proposals = []
    for hours, label in registration.options(advice) if advice["left"] else []:
        picked = registration.propose(advice, hours)
        proposals.append({"hours": hours, "codes": [e["course"]["code"] for e in picked["entries"]],
                          "total": picked["total"], "short": picked["short"]})
    return {"available": True, "term": term, "kind": kind, "left": advice["left"], "open_hours": advice["open_hours"],
            "graduating": advice["graduating"], "entries": [entry(e) for e in advice["entries"]], "proposals": proposals}


def register_screen() -> dict:
    """The Register page (web/register.py): your goal, the helper's state, the last look, the rehearsals."""
    from uninotifier.web import register
    return register.screen()


def finals_screen() -> dict:
    """Finals Watch as the bot keeps it: on or off (by hand, or inside the timetable's finals window), and this
    term's grades from the last reading — each course with its mark, or none while it is not published."""
    state = finals.load()
    window = finals.window()
    return {"on": finals.active(state=state), "enabled": bool(state["enabled"]), "complete": bool(state["complete"]),
            "interval_minutes": finals.interval_seconds() // 60, "window": {"from": window.get("from"), "to": window.get("to")},
            "term": state["term"], "published": state["published"], "total": state["total"], "pass_mark": gpa.PASS_MARK,
            "courses": [{"code": c.get("code"), "name_en": finals.display_name(c.get("code"), c.get("name") or ""),
                         "name_ar": c.get("name") or "", "mark": c.get("mark")} for c in state.get("courses") or []]}


WEEK = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")


def week(now: datetime | None = None) -> dict:
    """The weekly timetable (Sunday first) and the absences counted per course:
    used, allowed (the rule's number or the one you set), left, and the state (ok, last, limit, deprived)."""
    now = now or datetime.now()
    sched = schedule.load_schedule()
    names = Names(_transcript_plan()[0], _saved_state())
    days = []
    for key in WEEK:
        lectures = []
        for lec in (sched.get("days") or {}).get(key) or []:
            if isinstance(lec, dict) and lec.get("start") and lec.get("end") and not lec.get("virtual"):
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
    return {"now": now.timestamp(), "days": days, "attendance": counted,
            "question": attend_question(now, sched, record, names), "recent": recent_days(now, sched, record, names),
            "history": attendance_history(now, sched, record)}


def settings() -> dict:
    """The switches the app can change, whether a check runs, the paired devices (web/actions.py)."""
    from uninotifier.web import actions                 # imports the bot's Settings: only when asked
    return actions.state()


# What messages kept before began their lines with (code points: no emoji stands in the source). An instructor's own
# words keep theirs: only the labels of a message's first lines are taken off it.
_OLD_LABEL = ("\u2139\u21a9\u23e9\u23ed\u23ee\u23f0\u23f1\u23f3\u231b\u25b6\u26a0\u270f\u2753\ufe0f"
              "\U0001f310\U0001f381\U0001f382\U0001f393\U0001f3a5\U0001f3af\U0001f3c1\U0001f3c6\U0001f3eb"
              "\U0001f3f7\U0001f464\U0001f465\U0001f4b0\U0001f4bb\U0001f4c1\U0001f4c2\U0001f4c3\U0001f4c4"
              "\U0001f4c5\U0001f4c6\U0001f4c8\U0001f4c9\U0001f4ca\U0001f4cb\U0001f4cc\U0001f4cd\U0001f4ce"
              "\U0001f4d6\U0001f4d8\U0001f4da\U0001f4dd\U0001f4e2\U0001f4f8\U0001f504\U0001f50e\U0001f510"
              "\U0001f517\U0001f522\U0001f527\U0001f534\U0001f501\U0001f512\U0001f514\U0001f51d\U0001f552"
              "\U0001f550\U0001f558\U0001f5c2\U0001f5c3\U0001f5c4\U0001f5d1\U0001f5d3\U0001f5bc\U0001f6a8"
              "\U0001f6e0\U0001f916\U0001f9e9\u270d"
              "\U0001f195\U0001f4ac\U0001f4af\U0001f4e3\U0001f556\U0001f5e3\U0001f7e0\U0001f7e2\U0001f9fe\U0001f9ea")
_OLD_LINE = re.compile(rf"(?m)^(\s*(?:\u2514 )?)[{_OLD_LABEL}]+ ?")
_OLD_RULE = re.compile("(?m)^\u2501+$")                    # under it stands the item's own text
_OLD_SENDER = re.compile("(?m)^[\U0001f464\U0001f465\U0001f552] ?")


# the "Sent:" line messages and notifications were kept with (the app says how long ago itself)
_SENT_LINE = re.compile(r"(?m)^Sent: (?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{1,2} \w{3}, \d{1,2}:\d{2} [AP]M(?:\n|$)")
_CHANGED_ITEM = re.compile(r"(?m)^(?:Text and media area|External tool|\S+) (.+?)(?: \(https://\S+\))? (?:is new in|has been changed in)")


def _short_notification(text: str) -> tuple[str, str]:
    """(title, text) of a Moodle notification kept as the whole page it arrived as, told as they are today."""
    from uninotifier import inbox, media
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    subject = lines[0] if lines else ""
    if subject.startswith(inbox.RECEIPT):
        files = inbox.FILE_LINE_RE.findall("\n".join(lines))
        return "Submission Received", "\n".join([subject[len(inbox.RECEIPT):], *files[:5]])
    feedback = inbox.FEEDBACK_RE.fullmatch(subject)
    if feedback:
        return "Instructor Feedback", f"{feedback.group(2)}\nFrom: {feedback.group(1)}"
    for kind, heading in inbox.COURSE_UPDATES.items():
        found = _CHANGED_ITEM.search(text) if subject.endswith(kind) else None
        if found:
            return heading.strip("*"), f"{found.group(1)}\n{media.clean_course_name(subject[:-len(kind)].strip())}"
    moodle_address = re.escape(inbox.BASE_URL)
    kept = [re.sub(rf" ?\({moodle_address}[^\s)]*\)|{moodle_address}\S*", "", line) for line in lines
            if "notificationpreferences" not in line
            and not (line.endswith("->") and inbox.BASE_URL in line)]          # Moodle's trail, not your own arrow
    return "New Moodle Notification", "\n".join(kept)


def _tidy(entry: dict) -> dict:
    """An entry as it is shown today."""
    text, title = str(entry.get("text") or ""), str(entry.get("title") or "")
    if entry.get("kind") == "message":
        text = _OLD_SENDER.sub("", text)
    else:
        cut = _OLD_RULE.search(text)
        head, own = (text[:cut.start()], text[cut.start():]) if cut else (text, "")
        text = _OLD_LINE.sub(r"\1", head).replace("\u2705", "\u2713").replace("\u274c", "\u2717") + own
    if title.startswith("Marks Detected:") and "<" in title:        # your number stood where the mark belongs
        title = "Marks Detected"
    if entry.get("kind") in ("message", "notification"):
        text = _SENT_LINE.sub("", text, count=1).strip("\n")
    if entry.get("kind") == "notification" and title == "New Moodle Notification":
        title, text = _short_notification(text)
    return {**entry, "title": title, "text": text}


def inbox(limit: int = feed.KEEP) -> dict:
    """What the bot told you lately (feed.py), newest first — all it keeps, so each chip filters the whole history —
    and every mark it knows (all_marks). A saved file shows by its name only (the app opens it by the entry's id) and
    Mark as done as whether it can be pressed."""
    items = []
    for entry in feed.recent(limit):
        shown = {k: v for k, v in _tidy(entry).items() if k not in ("file", "cmid", "done")}
        if entry.get("file"):
            shown["file_name"] = str(entry["file"]).rsplit("/", 1)[-1]
        if entry.get("cmid"):
            shown["done"] = bool(entry.get("done"))
        items.append(shown)
    try:
        marks = all_marks(_saved_state())
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:    # the updates still show without them
        log.warning("The marks list could not be made (%s)", type(e).__name__)
        marks = []
    return {"items": items, "marks": marks, "generated": time.time()}


def all_marks(saved: dict) -> list[dict]:
    """Every mark of this term's courses, course by course: the midterm (yours, the exams site's or one found on
    Moodle), then each marked quiz and assignment (saved_items.json "grades"). Nothing new is read here.
    [{"course", "course_ar", "rows": [{"what", "name", "got", "out_of", "url"}]}], courses without a mark left out."""
    from uninotifier import exams_watch, media

    def named(course: str) -> str:
        return schedule.canonical_course(media.clean_course_name(course))

    content = [item for item in (saved.get("content") or {}).values() if isinstance(item, dict)]
    current = {str(item.get("course")) for item in content}
    exams = exams_watch.load()
    midterms: dict[str, dict] = {}
    rank = {"you": 0, "site": 1, "moodle": 2}              # one midterm a course, under either spelling of its name
    mine = {named(course) for course in current}
    for course in dict.fromkeys([*exams["courses"], *(exams.get("manual") or {}), *exams_watch.found_courses()]):
        mark, key = exams_watch.effective(exams, course), named(course)
        if not mark or (mark["source"] == "moodle" and key not in mine):      # found marks outlive their term
            continue
        if key not in midterms or rank[mark["source"]] < rank[midterms[key]["source"]]:
            midterms[key] = mark
    found: dict[str, list[dict]] = {
        key: [{"what": "midterm", "name": mark.get("exam") or "", "got": mark["got"], "out_of": mark["out_of"],
               "url": None}] for key, mark in midterms.items()}
    on_page = {f'{item.get("type")}-{moodle_cmid(str(item.get("url") or ""))}': item for item in content}
    for key, record in (saved.get("grades") or {}).items():
        mark = _quiz_mark(record) if isinstance(record, dict) else None
        if not mark or record.get("gone"):
            continue
        known = {**on_page.get(key, {}), **record}           # a record names itself once the check has seen it again
        if str(known.get("course")) not in current:                              # an earlier term's mark
            continue
        url = str(known.get("url") or "")
        found.setdefault(named(str(known["course"])), []).append(
            {"what": "quiz" if key.startswith("quiz-") else "assignment", "name": str(known.get("name") or "")[:80],
             "got": mark[0], "out_of": mark[1], "url": url if url.startswith("https://") else None})
    if not found:
        return []
    names = Names(_transcript_plan()[0], saved)
    order = {"midterm": 0, "quiz": 1, "assignment": 2}
    return [{"course": course, "course_ar": names.ar_by_en.get(course, ""),
             "rows": sorted(found[course], key=lambda r: (order[r["what"]], r["name"]))}
            for course in _course_names(schedule.load_schedule(), found) if course in found]


def _transcript_plan() -> tuple[dict | None, float | None]:
    """The study plan read with the last transcript (the portal answer the bot keeps), and when it was read."""
    try:
        saved = fileio.read_json_cached(TRANSCRIPT_FILE)
        plan = plan_of(saved["result"]["data"])[0]
        return (plan if isinstance(plan, dict) and plan.get("categories") else None), float(saved["at"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


def _registered_ahead() -> dict:
    """{code: course} of the study plan that the last transcript lists under a term still ahead."""
    try:
        return plan_of(fileio.read_json_cached(TRANSCRIPT_FILE)["result"]["data"])[1]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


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
    """The degree plan the way a student plans it: what is still to take after
    this term group by group (a failed course first; an elective group says how many to pick), this term's
    courses, the groups this term completes, the placement exams when they added hours, and when you may graduate."""
    plan, read_at = _transcript_plan()
    if not plan:
        return {"available": False}
    from uninotifier import portal
    try:
        semesters = record_of(fileio.read_json_cached(TRANSCRIPT_FILE)["result"]["data"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        semesters = []
    return {**degree_of(plan, semesters, Names(plan, _saved_state()),
                        {**_in_plan(_registered_ahead(), plan), **_in_plan(_registered_next(), plan)}), "read_at": read_at,
            "portal_url": portal.LOGIN_URL}


NEXT_TERM_DAYS = 100           # a registration's look counts for next term this long (terms are four months apart or more)


def _registered_next() -> dict:
    """{code: the course as registered} on the portal, as Register's last look read it (nothing new is read): what you
    hold for the coming term. A course you are taking now or have passed is left out by degree_of, so a look made in
    this term's own add and drop adds nothing; a look older than NEXT_TERM_DAYS belongs to an earlier registration
    (a course you then failed or withdrew from would show as registered) and is not used, nor is one read before the
    helper changed your week. Each course is keyed by the
    course list's code (register.listed): the portal's schedule names some by an older code and title."""
    from uninotifier.web import register
    try:
        look = fileio.read_json_cached(register.LOOK_FILE)
        if time.time() - float(look.get("at") or 0) > NEXT_TERM_DAYS * 86400 or register._outdated(look):
            return {}
        rows = register.listed(look)[0]
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
    held = {}
    for row in rows:
        if isinstance(row, dict) and row.get("code") and str(row["code"]) not in held:
            held[str(row["code"])] = row
    return held


def _in_plan(registered: dict, plan: dict) -> dict:
    """`registered` keyed by the study plan's codes: a course the plan lists under another code is found by its name
    (regplanner.same_course), so it is counted once, under its group. One the plan does not have stays as it is."""
    from uninotifier import regplanner
    courses = [c for cat in plan.get("categories") or [] for c in cat.get("courses") or [] if isinstance(c, dict)]
    codes = {str(c.get("code") or "") for c in courses}
    out: dict = {}
    for code, row in registered.items():
        if code not in codes:
            name = str(row.get("portal_name") or row.get("name") or "")
            found = next((c for c in courses if c.get("status") not in degreeplan.DONE
                          and regplanner.same_course(code, name, str(c.get("code") or ""), str(c.get("name") or ""))), None)
            if found is not None:
                code, row = str(found["code"]), {**row, "code": found["code"], "portal_code": row.get("portal_code") or code,
                                                 "portal_name": name}
        out.setdefault(code, row)
    return out


def _other_name(row: dict, course: dict) -> str:
    """The name the portal's schedule gives a registered course when it is not the study plan's ("" when the same)."""
    from uninotifier import regplanner
    other = str(row.get("portal_name") or row.get("name") or "")
    return other if other and regplanner.norm(other) != regplanner.norm(str(course.get("name") or "")) else ""


PLAN_TERMS = 12                 # terms laid out for the graduation planner (four years with summers)


def plan_terms(left: float, terms: list[dict], summers: bool) -> dict | None:
    """The quickest way through `left` hours: each regular term the most it may take (REGULAR_TOP when it can be the
    last), each summer too when `summers` (SUMMER_TOP when it can be the last), else skipped. {"term": the graduation
    term, "hours": [per term, up to it]} or None when it takes longer than the terms laid out."""
    hours = []
    for term in terms:
        summer = term["kind"] == registration.SUMMER
        if summer and not summers:
            hours.append(0.0)
            continue
        top = registration.SUMMER_TOP if summer else registration.REGULAR_TOP
        usual = (registration.SUMMER_HOURS if summer else registration.REGULAR_HOURS)[-1]
        take = left if left <= top else float(usual)
        hours.append(float(take))
        left -= take
        if left <= 0:
            return {"term": term["term"], "hours": hours}
    return None


def graduation(progress: dict, semesters: list) -> dict | None:
    """When the degree may be finished, by the university's rules on hours (registration.py), counting this term's
    courses as passed: the terms ahead, the quickest plan without summer terms and with them, and the rules, for the
    app's planner (you split the hours yourself). None when the transcript's terms have no year to count from."""
    left = max(float(progress.get("after") or 0), 0.0)
    current = registration.latest_term(semesters) if semesters else None
    if not current or registration.next_term(current)[0] == "Next term":
        return None
    in_progress = (progress.get("term") or 0) > 0
    terms, term = [], current
    for _ in range(PLAN_TERMS):
        term, kind = registration.next_term(term)
        terms.append({"term": term, "kind": kind})
    rules = {"regular": list(registration.REGULAR_HOURS), "regular_top": registration.REGULAR_TOP,
             "summer": list(registration.SUMMER_HOURS), "summer_top": registration.SUMMER_TOP}
    if left <= 0:
        return {"left": 0.0, "current": current, "done": current if in_progress else None, "terms": [], "rules": rules,
                "no_summer": None, "fastest": None}
    return {"left": left, "current": current, "done": None, "terms": terms, "rules": rules,
            "no_summer": plan_terms(left, terms, False), "fastest": plan_terms(left, terms, True)}


def degree_of(plan: dict, semesters: list, names: Names, registered: dict | None = None) -> dict:
    """degree() for any study plan: yours (the saved transcript) or a guest's (read once, in memory). `registered`:
    {code: course} registered for the coming term (yours only): shown as next term's courses, and no longer among what
    is still to take."""
    progress = degreeplan.progress(plan)
    groups, this_term, completes = [], [], []
    registered = _in_plan(registered or {}, plan)
    next_term, completes_next, placed, next_hours = [], [], set(), 0.0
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
        ahead = [c for c in category["courses"] if c["status"] not in degreeplan.DONE and c["status"] != "in_progress"
                 and str(c.get("code") or "") in registered and str(c.get("code") or "") not in placed]
        if ahead:
            next_term += [{**_course(c, names), "group": title, "group_ar": category["name"],
                           "also": _other_name(registered[str(c.get("code"))], c),
                           **({"paired": True, "portal_code": registered[str(c.get("code"))].get("portal_code")}
                              if registered[str(c.get("code"))].get("paired") else {})} for c in ahead]
            placed.update(str(c.get("code")) for c in ahead)
            counts = min(sum(float(c.get("hours") or 0) for c in ahead), left)   # an elective beyond the group's need adds nothing
            next_hours += counts
            left -= counts
            if left <= 0:
                completes_next.append({"title": title, "title_ar": category["name"]})
                continue
        others = sorted((c for c in category["courses"] if c["status"] not in degreeplan.DONE and c["status"] != "in_progress"
                         and str(c.get("code") or "") not in placed), key=lambda c: c["status"] != "failed")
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
    taken = {str(c.get("code") or "") for cat in plan["categories"] for c in cat["courses"]
             if c["status"] in degreeplan.DONE or c["status"] == "in_progress"}
    still = [c for cat in plan["categories"] for c in cat["courses"] if c["status"] not in degreeplan.DONE
             and c["status"] != "in_progress" and str(c.get("code") or "") not in placed and str(c.get("code") or "") not in registered]
    # where the department of an older code went, from the courses you hold that are tied to the plan (0900… -> 1000…)
    in_plan = {str(c.get("code") or "") for cat in plan["categories"] for c in cat["courses"]}
    went: dict = {}
    for code, row in registered.items():
        old = str(row.get("portal_code") or "")
        if old and old != code:
            went.setdefault(old[:4], set()).add(code[:4])
    for code, row in registered.items():                      # registered, but in none of the groups still open
        if code not in placed and code not in taken:
            arabic = str(row.get("name") or code)
            # an older name the app cannot tie to the plan: you may say which course of it this is (same hours), the
            # courses of the department its code moved to first (an order, never a guess)
            near = went.get(str(row.get("portal_code") or code)[:4], set())
            choices = None if row.get("paired") or code in in_plan else sorted(
                ({**_course(c, names)} for c in still if float(c.get("hours") or 0) == float(row.get("hours") or -1)),
                key=lambda c: str(c.get("code") or "")[:4] not in near)
            next_term.append({"name": arabic, "name_ar": arabic, "name_en": names.en.get(code), "code": code,
                              "hours": row.get("hours"), "status": "registered", "group": "", "group_ar": "",
                              "portal_code": row.get("portal_code") or code,
                              **({"paired": True} if row.get("paired") else {}),
                              **({"choices": choices} if choices is not None else {})})
    return {"available": True,
            "progress": {**{k: progress[k] for k in ("degree", "passed", "remaining", "term", "after", "failed")},
                         "term_counted": counted, "next": next_hours},
            "groups": groups, "this_term": this_term, "completes": completes, "placement": placement,
            "next_term": next_term, "completes_next": completes_next,
            "graduation": graduation({**progress, "term": counted}, semesters)}


def _join_links() -> dict:
    """Each online course's meeting link as the bot saved it from Moodle (lecturelinks.py, the link the lecture
    alert opens): https only. Nothing is read from Moodle here."""
    from uninotifier import lecturelinks
    found, saved_links = {}, lecturelinks.load()
    for course, saved in (saved_links.items() if isinstance(saved_links, dict) else []):
        url = saved.get("url") if isinstance(saved, dict) else None
        if isinstance(url, str) and url.lower().startswith("https://"):
            found[str(course)] = url
    return found


ATTEND_LOOKBACK_DAYS = 3         # "Did you attend?" waits on Today this long for an answer (the bot asks twice, then stops)
RECORD_DAYS = 14                  # a whole day's attendance can be recorded (or corrected) this far back


def _attend_day(day, sched: dict, record: dict, names: Names) -> dict:
    return {"day": day.isoformat(), "answered": record["answered"].get(day.isoformat()),
            "courses": [{"course": c, "course_ar": names.ar_by_en.get(c, ""),
                         "absent": day.isoformat() in record["absences"].get(c, [])}
                        for c in attendance.courses_on(day, sched)]}


def attend_question(now: datetime, sched: dict, record: dict, names: Names) -> dict | None:
    """The latest day whose counted lectures are over and that has no answer yet (today first, then up to
    ATTEND_LOOKBACK_DAYS back): what Today asks — "Did you attend?" — as the bot's attendance question does."""
    for back in range(ATTEND_LOOKBACK_DAYS):
        day = (now - timedelta(days=back)).date()
        over = attendance.day_over_at(day, sched)
        if over is None or over > now or day.isoformat() in record["answered"]:
            continue
        return _attend_day(day, sched, record, names)
    return None


HISTORY_DAYS = 140                # the attendance tables go back this far at most (a term and its exams)


def attendance_history(now: datetime, sched: dict, record: dict) -> list[dict]:
    """Every day with counted lectures since the first day the bot kept an answer, up to the last one that is over,
    newest first: each course of that day as present, absent or not answered. What the attendance tables show, per
    course and per week."""
    stamps = [d for d in record["answered"]] + [d for days in record["absences"].values() for d in days]
    try:
        first = min(date.fromisoformat(d) for d in stamps) if stamps else None
    except ValueError:
        first = None
    if first is None:
        return []
    first = max(first, (now - timedelta(days=HISTORY_DAYS)).date())
    out, day = [], now.date()
    while day >= first:
        over = attendance.day_over_at(day, sched)
        courses = attendance.courses_on(day, sched)
        if courses and over is not None and over <= now:
            answered = record["answered"].get(day.isoformat())
            out.append({"day": day.isoformat(), "courses": [
                {"course": c, "state": "absent" if day.isoformat() in record["absences"].get(c, [])
                 else "present" if answered else "unknown"} for c in courses]})
        day -= timedelta(days=1)
    return out


def recent_days(now: datetime, sched: dict, record: dict, names: Names) -> list[dict]:
    """The days of the last RECORD_DAYS with counted lectures that have begun, newest first: a whole day can be
    recorded at once (attendance.record_day), or corrected."""
    found = []
    for back in range(RECORD_DAYS):
        day = (now - timedelta(days=back)).date()
        lectures = attendance.classes_on(day, sched)
        if lectures and datetime.combine(day, datetime.min.time()) + timedelta(
                minutes=_minutes(lectures[0]["start"]) or 0) <= now:
            found.append(_attend_day(day, sched, record, names))
    return found


def today(now: datetime | None = None) -> dict:
    now = now or datetime.now()
    sched = schedule.load_schedule()
    days = (sched.get("days") or {})
    saved = _saved_state()
    names = Names(_transcript_plan()[0], saved)
    open_now = tasks.open_tasks(saved, now.timestamp())
    links = _join_links()
    off = lectures_off(now, sched)
    if off:
        days = {}                                      # the term's lectures are over: none on Today
    nxt = next_lecture(days, now)
    if nxt:
        nxt["course_ar"] = nxt["course_ar"] or names.ar_by_en.get(nxt["course"], "")
        nxt["join"] = links.get(nxt["course"]) if "online" in nxt["mode"].lower() else None
    lectures = lectures_on(days, now)
    waiting = reminders.pending(now.timestamp())
    end_of_day = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
    for lec in lectures:
        lec["course_ar"] = lec["course_ar"] or names.ar_by_en.get(lec["course"], "")
        lec["join"] = links.get(lec["course"]) if "online" in lec["mode"].lower() else None
    return {"now": now.timestamp(),
            "next": nxt,
            "today": lectures,
            "tasks": [{**_task(t), "course_ar": names.ar_by_en.get(str(t["course"]), "")} for t in open_now[:TASKS_SHOWN]],
            "task_count": len(open_now),
            "gpa": _gpa(),
            "me": _me(),
            "attend": None if off else attend_question(now, sched, attendance.load(), names),
            "lectures_off": off,
            "reminders": len(waiting),
            "reminders_today": [{"id": r["id"], "note": r.get("note", ""), "due": r.get("due")} for r in waiting
                                if r.get("due") and r["due"] < end_of_day],
            "reminders_later": [{"id": r["id"], "note": r.get("note", ""), "due": r.get("due")} for r in waiting
                                if not r.get("due") or r["due"] >= end_of_day][:REMINDERS_SHOWN],
            "code": portal_code()["waiting"],
            "signin": microsoft_signin()["waiting"],
            "signin_missed": signin_missed(),
            "registration_open": registration_is_open(now.timestamp()),
            "term_done": _term_done(),
            "generated": time.time()}


TERM_END_FILE = paths.DATA / "term_end.json"    # the timetable in force when the term's last final mark came out


def _timetable_key(sched: dict) -> str:
    import hashlib
    import json
    shown = {"semester": sched.get("semester"), "days": sched.get("days")}
    return hashlib.sha1(json.dumps(shown, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def lectures_off(now: datetime, sched: dict) -> str | None:
    """Why Today shows no lectures, or None when it shows them. "exams": the finals season (Finals Watch is on, or
    some final marks are out but not all); "done": every final mark is out and the timetable is still the one in force
    when the season began. The timetable of that moment is kept (TERM_END_FILE), so a new term's timetable published
    during the exams waits until every final is out, and shows from then on."""
    state = finals.load()
    key = _timetable_key(sched)
    try:
        kept = fileio.read_json_cached(TERM_END_FILE) if TERM_END_FILE.is_file() else {}
    except (OSError, ValueError):
        kept = {}
    kept = kept if isinstance(kept, dict) else {}

    def keep(value: dict) -> None:
        try:
            fileio.write_json_atomic(TERM_END_FILE, value)
        except OSError:
            import logging
            logging.getLogger("uninotifier").warning("Today: the end of the term could not be kept")
    season = finals.active(now, state, sched) or (state.get("published") and not state.get("complete"))
    if season:
        if not kept or kept.get("closed"):                # a season begins: the timetable of this moment is the old one
            keep({"timetable": key, "closed": False})
        return "exams"
    if not state.get("complete"):
        return None
    if not kept:                                          # every mark was out before this was ever kept
        kept = {"timetable": key, "closed": True}
        keep(kept)
    elif not kept.get("closed"):
        kept = {**kept, "closed": True}
        keep(kept)
    return "done" if kept.get("timetable") == key else None


def _term_done() -> dict | None:
    """Every final mark of the term is published (Finals Watch's own reading): the term is over. None until then."""
    state = finals.load()
    if not state.get("complete") or not state.get("total"):
        return None
    return {"term": state.get("term"), "total": state["total"]}


REGISTRATION_STALE = 10 * 60     # seconds: a "registration is open" older than this is not shown (the watch looks every minute)


def registration_is_open(now: float) -> bool:
    """True only while the registration watch has just seen the portal's registration open; a watch that has gone quiet
    (the PC was off) shows nothing rather than an old yes."""
    seen = registration_watch.load()
    return seen.get("open") is True and now - float(seen.get("checked") or 0) <= REGISTRATION_STALE


def portal_code() -> dict:
    """Your own portal sign-in waiting for its verification code ({since, until, rejected}) or None: the app asks for
    it (portal_flow.code_waiting; a guest's code never shows here)."""
    from uninotifier.bot import portal_flow
    return {"waiting": portal_flow.code_waiting()}


def signin_missed() -> bool:
    """The scheduled check could not get past Microsoft's verification and nothing is waiting for you now: Moodle is not
    looked at until a sign-in is approved. The next automatic try is at most an hour away and never at night; Today
    offers Try now (the same manual check as /api/check). False once a check signs in again."""
    failing = (_saved_state().get("failures") or {}).get("kind") == "mfa"
    return failing and microsoft_signin()["waiting"] is None


def microsoft_signin() -> dict:
    """A Microsoft sign-in waiting for you ({expects, number, rejected, since, until}) or None: the app asks for the
    code, or to approve in Authenticator (mfa.waiting; never the number or a code)."""
    from uninotifier import mfa
    return {"waiting": mfa.waiting()}


# ---------------------------------------------------------------- courses, grades, the record

def _quizzes(saved: dict, course: str) -> list[tuple[str, dict, tuple[float, float] | None]]:
    """(key, the quiz, its mark) of one course: first the marked ones that have left the course page (an instructor
    may close a quiz off once it is marked — the mark was still earned), then the page's own, in its order."""
    grades = saved.get("grades") if isinstance(saved.get("grades"), dict) else {}
    records = {k: v for k, v in grades.items() if isinstance(v, dict)}
    content = [item for item in (saved.get("content") or {}).values() if isinstance(item, dict)]
    shown = [(f'quiz-{moodle_cmid(str(item.get("url") or ""))}', item) for item in content
             if item.get("type") == "quiz" and _course_matches(str(item.get("course") or ""), course)]
    # this term's courses only: an earlier term's record of the same course is not this one's mark
    current = {str(item.get("course")) for item in content if _course_matches(str(item.get("course") or ""), course)}
    on_page = {key for key, _ in shown}
    gone = [(key, record) for key, record in records.items() if key.startswith("quiz-") and key not in on_page
            and str(record.get("course")) in current and not record.get("gone") and _quiz_mark(record)]
    return [(key, quiz, _quiz_mark(records.get(key, {}))) for key, quiz in gone + shown]


def course_quizzes(saved: dict, course: str) -> list[dict]:
    """Every quiz of one course on the e-learning site, marked or not ({"name", "url", "got", "out_of"}, the marks
    None while there is none), as the check last read them: the course page lists them, each opening on Moodle."""
    found = []
    for _, item, mark in _quizzes(saved, course):
        url = str(item.get("url") or "")
        found.append({"name": str(item.get("name") or "Quiz")[:80], "url": url if url.startswith("https://") else None,
                      "got": mark[0] if mark else None, "out_of": mark[1] if mark else None})
    return found


def _quiz_mark(record: dict) -> tuple[float, float] | None:
    numbers = re.fullmatch(r"(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)", str(record.get("grade") or ""))
    if numbers and 0 < float(numbers.group(2)) <= 100 and float(numbers.group(1)) <= float(numbers.group(2)):
        return float(numbers.group(1)), float(numbers.group(2))
    return None


def online_quizzes(saved: dict, course: str) -> list[dict]:
    """The quizzes of one course the e-learning site has marked, as the check read them from each quiz's page
    (saved_items.json: "content" for the quiz, "grades" for its mark, e.g. "8/10"); nothing new is read here.
    Each {"key", "name", "got", "out_of"}."""
    return [{"key": key, "name": str(item.get("name") or "Quiz")[:80], "got": mark[0], "out_of": mark[1]}
            for key, item, mark in _quizzes(saved, course) if mark]


def _course_matches(moodle_name: str, course: str) -> bool:
    """A Moodle course ('20261-Big Data-AllSec-3-', or its Arabic title) is the app's course ('Big Data', the
    timetable's or the GPA store's name): the name the archive gives its folder, as schedule.json knows it."""
    if _same(moodle_name, course):
        return True
    from uninotifier import media
    try:
        clean = media.clean_course_name(moodle_name)
        return _same(clean, course) or _same(clean, schedule.canonical_course(course))
    except (OSError, ValueError, KeyError, TypeError):   # an unreadable schedule.json: the plain comparison stands
        return False


def moodle_cmid(url: str) -> str:
    from uninotifier import moodle
    return moodle.extract_cmid(url) or ""


def _follow_moodle_courses(saved: dict) -> None:
    """This term's courses in the grade calculator (gpa.json) follow your courses on Moodle: one added there
    appears, one you dropped goes, and what you typed for the rest stays (gpa.sync_courses). Saved only when the
    list changed; with no courses read yet, it is kept."""
    from uninotifier import media
    names = [media.clean_course_name(c["name"]) for c in (saved.get("courses") or {}).values()
             if isinstance(c, dict) and isinstance(c.get("name"), str) and c["name"].strip()]
    if not names:
        return
    with gpa.lock:
        state = gpa.load()
        before = list(state["courses"])
        if gpa.sync_courses(state, names) != before:
            gpa.save(state)


def _typed_midterms() -> dict:
    """The midterm marks you typed yourself, by course (exams_watch "manual")."""
    from uninotifier import exams_watch
    mine = exams_watch.load().get("manual")
    return mine if isinstance(mine, dict) else {}


def _marks(course: dict | None, online: list[dict] | None = None, mine: dict | None = None) -> dict | None:
    """One course of gpa.json as the app shows it: the official mark (portal) or the one typed, the midterm the
    Midterm Watch read (or `mine`, the one you typed), the coursework before the final, and the best the course can
    still end on."""
    if not course:
        return None
    work = gpa.coursework(course)
    mid = course.get("midterm") if isinstance(course.get("midterm"), dict) else None
    return {"hours": course.get("hours"), "grade": gpa.course_grade(course),
            "official": course.get("portal_grade") is not None,
            "typed": course.get("portal_grade") is None and course.get("grade") is not None,     # a final mark typed by hand
            "midterm": {"got": mid.get("got"), "out_of": mid.get("out_of")} if mid else None,
            "typed_midterm": {"got": mine.get("got"), "out_of": mine.get("out_of")} if isinstance(mine, dict) else None,
            "coursework": {"got": work[0], "out_of": work[1]} if work else None,
            "ceiling": gpa.ceiling(course, online), "retake": bool(course.get("retake")),
            "parts": gpa.breakdown(course, online)}                          # midterm or quizzes, participation, final


def _timetable_names(sched: dict) -> set[str]:
    return {str(lec["course"]) for lectures in (sched.get("days") or {}).values() for lec in lectures or []
            if isinstance(lec, dict) and lec.get("course")}


def _course_names(sched: dict, marks: dict) -> list[str]:
    """This term's courses: the timetable's, then any the GPA store has that the timetable does not."""
    found = _timetable_names(sched)
    ordered = schedule.sort_courses(found) if found else []
    return list(ordered) + [name for name in marks if name not in found and schedule.canonical_course(name) not in found]


def _marks_key(name: str, marks: dict) -> str | None:
    """The name a timetable course is kept under in gpa.json (the timetable's spelling or the portal's)."""
    if name in marks:
        return name
    return next((key for key in marks if schedule.canonical_course(key) == name), None)


def _page_name(key: str, found: set[str]) -> str:
    """The name a gpa.json course has on the Courses screen (the timetable's spelling when it has one)."""
    if key in found:
        return key
    canonical = schedule.canonical_course(key)
    return canonical if canonical in found else key


def _owner(entry: dict, names: list[str]) -> str | None:
    """The course an update is about: the longest course name it mentions as whole words, so a post about
    "Physics Lab" belongs to that course and not to "Physics"."""
    text = f"{entry.get('title', '')} {entry.get('text', '')}"
    found = [n for n in names if n and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text, re.I)]
    return max(found, key=len) if found else None


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def _teachers(name: str, slots: list[dict], by_course: dict, courses: dict) -> list[str]:
    """The instructors of one course (the user's section when the portal tags them), as the app's course page shows."""
    section = next((s["section"] for s in slots if s.get("section")), None)
    try:
        return schedule.teachers_for(name, section, by_course, courses)
    except (KeyError, TypeError, AttributeError):          # a saved state of an older shape: no names, not a broken screen
        return []


def courses_screen(now: datetime | None = None) -> dict:
    """Courses: each course of this term with everything about it in one place — the next lecture, the absences,
    the marks, what is open in it, and the latest updates that name it."""
    now = now or datetime.now()
    sched = schedule.load_schedule()
    days = sched.get("days") or {}
    saved = _saved_state()
    _follow_moodle_courses(saved)
    names = Names(_transcript_plan()[0], saved)
    marks = gpa.load().get("courses") or {}
    typed = _typed_midterms()
    kinds = attendance.kinds(sched)
    record = attendance.load()
    open_now = tasks.open_tasks(saved, now.timestamp())
    recent = [_tidy(e) for e in feed.recent(60)]
    term = _course_names(sched, marks)
    owners = {e.get("id"): _owner(e, term) for e in recent}
    links = _join_links()
    by_course = (saved.get("teachers") or {}).get("by_course") or {}
    moodle_courses = saved.get("courses") or {}
    courses = []
    for name in term:
        upcoming = None
        for offset in range(8):
            upcoming = next((lec for lec in lectures_on(days, now + timedelta(days=offset))
                             if _same(lec["course"], name) and lec["ends"] > now.timestamp()), None)
            if upcoming:
                break
        week_slots = [{"day": key, "start": str(lec.get("start")), "end": str(lec.get("end")),
                       "mode": str(lec.get("mode") or ""), "place": str(lec.get("place") or ""),
                       "section": str(lec.get("section") or "")}
                      for key in WEEK for lec in days.get(key) or []
                      if isinstance(lec, dict) and not lec.get("virtual") and _same(str(lec.get("course") or ""), name)]
        courses.append({
            "name": name, "name_ar": names.ar_by_en.get(name, ""),
            "next": {**upcoming, "join": links.get(name) if "online" in upcoming["mode"].lower() else None} if upcoming else None,
            "slots": week_slots,
            "teachers": _teachers(name, week_slots, by_course, moodle_courses),
            "absences": {**attendance.status(name, kinds[name], record), "kind": kinds[name], "rule": attendance.ALLOWED[kinds[name]]}
            if name in kinds else None,
            "marks": {**_marks(marks[key], online_quizzes(saved, key), typed.get(key)), "key": key}
            if (key := _marks_key(name, marks)) else None,
            "quizzes": course_quizzes(saved, name),
            "tasks": [{**_task(t), "course_ar": names.ar_by_en.get(name, "")} for t in open_now if _course_matches(str(t["course"]), name)],
            "updates": [e for e in recent if owners.get(e.get("id")) == name][:4]})
    return {"now": now.timestamp(), "courses": courses}


def grades_screen() -> dict:
    """Grades: the GPA now and with this term, each course's marks (gpa.json, kept by the Midterm Watch, the Finals
    Watch and what you typed), and Finals Watch as finals_screen() has it."""
    saved = _saved_state()
    _follow_moodle_courses(saved)
    state = gpa.load()
    courses = state.get("courses") or {}
    names = Names(_transcript_plan()[0], saved)
    found = _timetable_names(schedule.load_schedule())
    typed = _typed_midterms()
    return {"cumulative": state.get("cgpa"), "passed_hours": state.get("passed_hours"),
            "semester": gpa.semester_average(courses),
            "projected": gpa.cumulative(courses, state.get("cgpa"), state.get("passed_hours")),
            "pass_mark": gpa.PASS_MARK,
            "courses": [{"name": name, "page": (page := _page_name(name, found)),
                         "name_ar": names.ar_by_en.get(name) or names.ar_by_en.get(page, ""),
                         **_marks(c, online_quizzes(saved, name), typed.get(name))}
                        for name, c in courses.items()],
            "finals": finals_screen()}


def _cached(section: str) -> tuple[dict, float] | None:
    try:
        saved = fileio.read_json_cached(TRANSCRIPT_FILE.parent / f"{section}.json")
        result = saved["result"]
        if section == "transcript" and isinstance(result.get("data"), dict):     # a new dict: the cached one stays
            result = {**result, "data": {**result["data"], "semesters": record_of(result["data"])}}
        return result, float(saved["at"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _replaced(semesters: list[dict], index: int, course: dict) -> bool:
    """Whether a NEWER term holds another attempt of the course (the portal's own "repeated" column is honoured
    too)."""
    from uninotifier import gradebook
    return bool(course.get("repeated")) or any(gradebook._same_course(course, other)
                                               for term in semesters[:index] for other in term["courses"])


def terms_of(semesters, names: Names, overlay: dict | None = None) -> list[dict]:
    """A transcript's terms for the app, newest first as the portal lists them: each course with its mark and
    whether a newer term holds another attempt. `overlay`: this term's published
    marks ({code: mark}, finals.marks_overlay), shown on the term in progress."""
    semesters = [{**term, "courses": [c for c in term.get("courses") or [] if isinstance(c, dict)]}
                 for term in semesters or [] if isinstance(term, dict)]
    terms = []
    for index, term in enumerate(semesters):
        current = index == 0 and any(c.get("passed") is None for c in term["courses"])
        terms.append({"term": str(term.get("term") or ""), "average": term.get("average"),
                      "cumulative": term.get("cumulative"), "in_progress": current,
                      # a term you postponed has no courses: the portal repeats the GPA of the term before, the app says Postponed
                      "postponed": not term["courses"],
                      "courses": [{"code": (code := str(c.get("code") or "")), "name_ar": str(c.get("name") or ""),
                                   "name_en": names.en.get(code), "hours": c.get("hours"),
                                   "mark": (overlay or {}).get(code, c.get("mark")) if current else c.get("mark"),
                                   "passed": c.get("passed"),
                                   "repeated": _replaced(semesters, index, c)}
                                  for c in term["courses"]]})
    return terms


def timetable_file(kind: str):
    """The weekly timetable as the app's Timetable picture shows it: your own file in assets/ when you keep one,
    else the one the bot draws from the schedule in force (timetable_image.ensure: drawn again only when the schedule
    changed). kind: "png" | "pdf". None when there is none."""
    from uninotifier import paths
    if kind == "photo":                               # your photo as Moodle shows it (profile.py)
        from uninotifier import profile
        return profile.PHOTO_FILE if profile.PHOTO_FILE.is_file() else None
    if kind == "registration":                        # the registration page as the watch last saw it
        return registration_watch.PICTURE_FILE if registration_watch.PICTURE_FILE.is_file() else None
    own = {"png": paths.SCHEDULE_IMAGE, "pdf": paths.SCHEDULE_PDF}[kind]
    if own.is_file():
        return own
    if paths.SCHEDULE_IMAGE.is_file() or paths.SCHEDULE_PDF.is_file():
        return None                                   # you keep the other one only: the drawn one is not mixed in
    from uninotifier import autoschedule, timetable_image
    current = schedule.load_schedule()
    drawn = timetable_image.ensure(current, autoschedule.hours_for(current))
    return (drawn[0] if kind == "png" else drawn[1]) if drawn else None


def guest() -> dict:
    """The guest look-up in the app (web/guest.py): where it stands, and the record once it is read. In memory only."""
    from uninotifier.web import guest as guest_session
    return guest_session.state()


def record() -> dict:
    """Transcript & balance from the last portal answers the bot keeps (portal_flow's cache): every term with its
    courses and averages, and the tuition balance, and how the last Read from the portal went ("reading"). Nothing is
    read from the portal here."""
    names = Names(_transcript_plan()[0], _saved_state())
    transcript, balance = _cached("transcript"), _cached("balance")
    terms = terms_of((transcript[0].get("data") or {}).get("semesters"), names) if transcript else []
    total = ((balance[0].get("figures") or {}).get("balance") if balance else None)
    figures = (transcript[0].get("figures") or {}) if transcript else {}
    from uninotifier.bot import portal_flow
    return {"transcript": {"at": transcript[1], "terms": terms, "cgpa": figures.get("cgpa"),
                           "passed_hours": figures.get("passed_hours")} if transcript else None,
            "balance": {"at": balance[1], "total": total} if balance and total is not None else None,
            "pass_mark": gpa.PASS_MARK, "reading": portal_flow.record_reading()}
