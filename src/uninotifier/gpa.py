"""
ZUJ academic calculator: semester average, cumulative GPA, "what do I need
on the final", with the university's rules in one place.

ZUJ grades on a 100-point percentage scale (not 4.0):
  * a course is passed with at least PASS_MARK (50);
  * a course is 3 credit hours unless changed.

The hours in the CGPA are every attempted course, failed ones included (recorded at
35, the university's floor) — see gradebook.py, which reproduces the portal's figure.

  Semester average  = sum(grade * hours) / sum(hours)
  Cumulative GPA    = (CGPA * record hours + semester average * semester hours)
                      / (record hours + semester hours)
  Retake            = the new grade replaces the old one in the points and its
                      hours are not counted twice:
                      new points = old points - old grade * hours + new grade * hours

Pure functions plus a small JSON store (gpa.json, kept out of git: it holds
grades). Each course record:
  {"hours": 3, "grade": 85.0 | None, "retake": False, "old_grade": None,
   "syllabus": [["Midterm", 30.0], ["Final", 40.0], ...] | None,
   "marks": {"Midterm": 24.0}, "portal_grade": 81.0 | None}

"midterm": {"got": 24.0, "out_of": 30.0} (kept by exams_watch) lowers ceiling() — 94 at best — until a coursework
total is entered, which then takes over (it includes the midterm).

portal_grade is the official mark once the portal publishes it (/grades,
Finals Watch): it is locked — it wins over anything typed — and plan()
spreads the rest of a target over the courses still without a grade.
"""

import functools
import re
import threading

from uninotifier import paths
from uninotifier import userdata

PASS_MARK = 50.0
DEFAULT_HOURS = 3
HOUR_CHOICES = (1, 2, 3)
STATE_FILE = paths.DATA / "gpa.json"
FINAL_RE = re.compile(r"final|نهائي|نهائى", re.I)

# gpa.json is changed by more than one of the bot's threads (the Midterm Watch, the web app's server): a change is
# one load-modify-save under `lock`, so two at once cannot lose one.
lock = threading.RLock()


def _locked(change):
    """A load-modify-save of gpa.json, run under `lock`."""
    @functools.wraps(change)
    def run(*args, **kwargs):
        with lock:
            return change(*args, **kwargs)
    return run


class InputError(ValueError):
    """A user-entered value that can't be used; the message is shown to them."""


def fmt(value: float | None, digits: int = 2) -> str:
    """85 -> '85', 81.5 -> '81.5', 74.2143 -> '74.21'."""
    if value is None:
        return "—"
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------- store

def new_course() -> dict:
    return {"hours": DEFAULT_HOURS, "grade": None, "retake": False, "old_grade": None,
            "syllabus": None, "marks": {}, "portal_grade": None}


def load() -> dict:
    state = userdata.load(STATE_FILE, "your Grade Needed plan")
    state.setdefault("cgpa", None)
    state.setdefault("passed_hours", None)     # the hours behind cgpa: every attempted course
    state.setdefault("base_source", None)      # "portal" once synced from the transcript
    state.setdefault("base_synced", None)
    state.setdefault("courses", {})
    return state


@_locked
def set_base(cgpa: float, hours: float, source: str = "portal", at: float | None = None) -> bool:
    """The CGPA base the targets build on: the record *before* this semester —
    every attempted course, failures at 35, a retake counted once (gradebook).
    Synced from the portal's transcript whenever it is read. Returns whether
    it changed."""
    import time
    state = load()
    changed = (state["cgpa"], state["passed_hours"], state["base_source"]) != (round(cgpa, 4), hours, source)
    state.update(cgpa=round(cgpa, 4), passed_hours=hours, base_source=source, base_synced=at or time.time())
    save(state)
    return changed


def save(state: dict) -> None:
    userdata.save(STATE_FILE, state)


def sync_courses(state: dict, names: list[str]) -> list[str]:
    """Make the semester's courses match the portal's (in the timetable's order), keeping
    what was entered for the ones that remain. With no names known yet, the
    stored list is kept. Returns the course names in display order."""
    from uninotifier import schedule
    if names:
        state["courses"] = {n: state["courses"].get(n) or new_course() for n in schedule.sort_courses(set(names))}
    return list(state["courses"])


# ------------------------------------------------------------ calculations

def course_grade(course: dict) -> float | None:
    """The grade to count: the portal's official mark, else the one entered by
    hand, else the sum of the marks once every syllabus component (final
    included) has one."""
    if course.get("portal_grade") is not None:
        return course["portal_grade"]
    if course.get("grade") is not None:
        return course["grade"]
    syllabus, marks = course.get("syllabus"), course.get("marks") or {}
    if syllabus and all(name in marks for name, _ in syllabus):
        return round(sum(marks[name] for name, _ in syllabus), 2)
    return None


def graded(courses: dict) -> list[tuple[str, dict, float]]:
    return [(n, c, g) for n, c in courses.items() if (g := course_grade(c)) is not None]


def semester_average(courses: dict) -> float | None:
    """Weighted average over the courses that have a grade."""
    rows = graded(courses)
    hours = sum(c["hours"] for _, c, _ in rows)
    return sum(g * c["hours"] for _, c, g in rows) / hours if hours else None


def cumulative(courses: dict, cgpa: float | None, passed_hours: float | None) -> float | None:
    """Projected CGPA. A retake takes its old grade out of the old points and
    adds no hours; every other graded course adds its points and hours.
    None when the current CGPA / passed hours aren't known (a student with 0
    passed hours needs no CGPA)."""
    if passed_hours is None or (cgpa is None and passed_hours):
        return None
    points = (cgpa or 0) * passed_hours
    hours = passed_hours
    for _, c, g in graded(courses):
        points += g * c["hours"]
        if c.get("retake") and c.get("old_grade") is not None:
            points -= c["old_grade"] * c["hours"]
        else:
            hours += c["hours"]
    return points / hours if hours else None


# ------------------------------------------------------------ text parsing

NUMBER = r"-?\d+(?:\.\d+)?"


def parse_number(text: str, low: float = 0, high: float = 100, what: str = "value") -> float:
    match = re.fullmatch(rf"\s*({NUMBER})\s*%?\s*", text or "")
    if not match:
        raise InputError("Send just a number, e.g. 85.")
    value = float(match.group(1))
    if not low <= value <= high:
        raise InputError(f"The {what} must be between {fmt(low)} and {fmt(high)}.")
    return value


def parse_cgpa(text: str) -> tuple[float, float]:
    """'71.26 72' -> (CGPA 71.26, hours in the record 72)."""
    nums = re.findall(NUMBER, text or "")
    if len(nums) != 2:
        raise InputError("Send two numbers: your current CGPA, then the hours in your record — e.g. 71.26 72")
    cgpa, hours = float(nums[0]), float(nums[1])
    if not 0 <= cgpa <= 100:
        raise InputError("The CGPA must be between 0 and 100.")
    if not 0 <= hours <= 300:
        raise InputError("The record hours must be between 0 and 300.")
    return cgpa, hours


def _items(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;،\n]+", text or "") if part.strip()]


def parse_syllabus(text: str) -> list[list]:
    """'Midterm 30, Assignments 10, Final 40' -> [["Midterm", 30.0], ...].
    The weights are out of 100 and must add up to it, with exactly one Final."""
    components: list[list] = []
    for item in _items(text):
        match = re.fullmatch(rf"(.+?)\s*[:=\-]?\s*({NUMBER})\s*%?", item)
        if not match:
            raise InputError(f"Couldn't read “{item}”. Use: name weight, e.g. Midterm 30")
        name, weight = match.group(1).strip(" :=-"), float(match.group(2))
        if not name or weight <= 0:
            raise InputError(f"Couldn't read “{item}”. Use: name weight, e.g. Midterm 30")
        if any(n.lower() == name.lower() for n, _ in components):
            raise InputError(f"“{name}” is listed twice.")
        components.append([name, weight])
    if len(components) < 2:
        raise InputError("List at least two parts, e.g. Midterm 30, Final 40, Assignments 30")
    total = sum(w for _, w in components)
    if abs(total - 100) > 0.01:
        raise InputError(f"The weights add up to {fmt(total)}, but must add up to 100.")
    if sum(1 for n, _ in components if FINAL_RE.search(n)) != 1:
        raise InputError("Exactly one part must be the final exam — name it “Final”.")
    return components


def final_part(syllabus: list[list]) -> list | None:
    return next((c for c in syllabus if FINAL_RE.search(c[0])), None)


def parse_marks(text: str, syllabus: list[list]) -> dict[str, float]:
    """'Midterm 24, Assignments 8' (or '24/30') -> {"Midterm": 24.0, ...}.
    A part is matched by name (a prefix is enough); marks are points out of
    that part's weight."""
    marks: dict[str, float] = {}
    for item in _items(text):
        match = re.fullmatch(rf"(.+?)\s*[:=\-]?\s*({NUMBER})\s*(?:/\s*({NUMBER}))?", item)
        if not match:
            raise InputError(f"Couldn't read “{item}”. Use: name mark, e.g. Midterm 24")
        key = re.sub(r"\W", "", match.group(1)).lower()
        hits = [(n, w) for n, w in syllabus
                if key and (re.sub(r"\W", "", n).lower().startswith(key)
                            or key.startswith(re.sub(r"\W", "", n).lower()))]
        if len(hits) != 1:
            names = ", ".join(n for n, _ in syllabus)
            raise InputError(f"“{match.group(1).strip()}” doesn't match one part of the syllabus ({names}).")
        name, weight = hits[0]
        value = float(match.group(2))
        if match.group(3):                       # "12/15" on a part worth 30
            out_of = float(match.group(3))
            if out_of <= 0:
                raise InputError(f"“{item}” is out of zero.")
            value = value / out_of * weight
        if not 0 <= value <= weight + 1e-9:
            raise InputError(f"{name} is worth {fmt(weight)}, so the mark can't be {fmt(value)}.")
        marks[name] = round(value, 2)
    if not marks:
        raise InputError("Send at least one mark, e.g. Midterm 24")
    return marks


# -------------------------------------------------------------------- /need

def need_for(course: dict, target: float) -> dict | None:
    """What one course needs on its final to end on `target`.
    None without a syllabus. The result has: weight (of the final), earned
    (points from the other parts), required (points on the final, may be <= 0
    or above the weight), missing (parts with no mark yet, counted as 0)."""
    syllabus = course.get("syllabus")
    final = final_part(syllabus) if syllabus else None
    if not final:
        return None
    marks = course.get("marks") or {}
    others = [(n, w) for n, w in syllabus if n != final[0]]
    earned = sum(marks.get(n, 0) for n, _ in others)
    return {"weight": final[1], "earned": earned, "out_of": 100 - final[1],
            "required": target - earned,
            "missing": [n for n, _ in others if n not in marks]}


COURSEWORK = "Coursework"


def parse_coursework(text: str) -> tuple[float, float]:
    """ "42/60", "42 of 60", "42 من 60", "42 60" -> (42.0, 60.0): your marks before the final, and
    what they are out of. The final is the rest of the 100."""
    numbers = re.findall(r"\d+(?:\.\d+)?", text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
    if len(numbers) != 2:
        raise InputError("Send your marks and what they are out of, e.g. 42/60")
    got, out_of = float(numbers[0]), float(numbers[1])
    if not 0 < out_of < 100:
        raise InputError("The coursework is out of less than 100 (the final is the rest), e.g. 42/60")
    if got > out_of:
        raise InputError(f"{fmt(got)} is more than {fmt(out_of)} — send it as marks/out of, e.g. 42/60")
    return got, out_of


def set_coursework(course: dict, got: float, out_of: float) -> None:
    """Everything before the final as one figure: 42 of 60, the final being the other 40."""
    course["syllabus"] = [[COURSEWORK, out_of], ["Final", 100 - out_of]]
    course["marks"] = {COURSEWORK: got}


MAX_QUIZZES = 10
QUIZ_NAME = 40                                   # characters of a quiz's name


def set_parts(course: dict, no_midterm: bool, quizzes: list) -> None:
    """A course without a midterm, and the quizzes you typed for it ({"name", "got", "out_of"} each; marks the
    e-learning site does not hold, as quizzes in the lecture). Raises InputError on anything else."""
    if not isinstance(no_midterm, bool) or not isinstance(quizzes, list) or len(quizzes) > MAX_QUIZZES:
        raise InputError(f"Up to {MAX_QUIZZES} quizzes.")
    kept = []
    for n, quiz in enumerate(quizzes, 1):
        got, out_of = (quiz.get("got"), quiz.get("out_of")) if isinstance(quiz, dict) else (None, None)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (got, out_of)) or not 0 < out_of <= 100:
            raise InputError(f"Quiz {n}: type its mark and what it is out of.")
        if not 0 <= got <= out_of:
            raise InputError(f"Quiz {n}: the mark cannot be more than what it is out of.")
        name = quiz.get("name") if isinstance(quiz.get("name"), str) else ""
        kept.append({"name": " ".join(name.split())[:QUIZ_NAME] or f"Quiz {n}", "got": float(got), "out_of": float(out_of)})
    course["no_midterm"], course["quizzes"] = no_midterm, kept


LINK_ANSWERS = ("same", "separate")


def set_link(course: dict, asked: dict, answer: str) -> None:
    """Your answer to the question breakdown() asked (`asked`, one of its "ask"): "same" (counted once, as you typed
    it) or "separate" (both count). The answer remembers which typed quiz and which marks it was about: when either
    changes, the question comes back instead of a stale answer counting a quiz twice or not at all."""
    if answer not in LINK_ANSWERS:
        raise InputError("Answer same or separate.")
    course.setdefault("quiz_links", {})[asked["key"]] = {
        "answer": answer, "typed": asked["typed"], "online": {"got": asked["got"], "out_of": asked["out_of"]}}


def _own(course: dict, parts: dict) -> list[tuple[float, float]]:
    """(got, out of) of every part you have a mark in outside the coursework total: the midterm and the quizzes."""
    mid = parts["midterm"]
    return ([(mid["got"], mid["out_of"])] if mid else []) + [(q["got"], q["out_of"]) for q in parts["quizzes"] + parts["online"]]


def _same_mark(a, b) -> bool:
    try:
        return abs(float(a["got"]) - float(b["got"])) <= 1e-9 and abs(float(a["out_of"]) - float(b["out_of"])) <= 1e-9
    except (KeyError, TypeError, ValueError):
        return False


def breakdown(course: dict, online: list[dict] | None = None) -> dict:
    """A course's marks part by part, as the university gives them: the midterm (or, without one, the quizzes you
    typed), the quizzes the e-learning site marked (`online`: {"key", "name", "got", "out_of"}, read by the check),
    participation (the rest of the coursework), the final (the official mark less the coursework). The coursework
    total you copied from the site is the truth: when your own parts add up to more than it, `mismatch` says so
    and participation is not guessed. An e-learning quiz with the same mark as one you typed is asked about
    (`ask`) and not counted until you answer; one you called the same is not counted twice."""
    work = coursework(course)
    no_mid = bool(course.get("no_midterm"))
    mid = course.get("midterm") if isinstance(course.get("midterm"), dict) and not no_mid else None
    quizzes = [q for q in course.get("quizzes") or [] if isinstance(q, dict)]
    links = course.get("quiz_links") if isinstance(course.get("quiz_links"), dict) else {}
    counted, ask = [], []
    free = list(range(len(quizzes)))                 # typed quizzes not yet paired with an e-learning one (one to one)
    for quiz in online or []:
        link = links.get(quiz["key"])
        if not (isinstance(link, dict) and link.get("answer") in LINK_ANSWERS and _same_mark(link.get("online"), quiz)):
            link = None                              # never answered, or the e-learning mark changed since
        if link and link["answer"] == "same":
            at = next((i for i in free if quizzes[i]["name"] == link["typed"] and _same_mark(quizzes[i], quiz)), None)
            if at is not None:
                free.remove(at)
                continue
        rejected = link["typed"] if link and link["answer"] == "separate" else None
        candidates = [i for i in free if _same_mark(quizzes[i], quiz) and quizzes[i]["name"] != rejected]
        if candidates:
            free.remove(candidates[0])
            ask.append({**quiz, "typed": quizzes[candidates[0]]["name"]})
            continue
        counted.append(quiz)
    own = [(mid["got"], mid["out_of"])] if mid else []
    own += [(q["got"], q["out_of"]) for q in quizzes + counted]
    own_got, own_out = sum(g for g, _ in own), sum(o for _, o in own)
    # what the course list shows: the site's coursework, else every part known so far added up (28/30 + 2/5 = 30/35)
    sofar = {"got": work[0], "out_of": work[1]} if work else {"got": own_got, "out_of": own_out} if own else None
    participation = mismatch = final = None
    eps = 1e-9
    if work and own:
        rest_got, rest_out = work[0] - own_got, work[1] - own_out
        if rest_got < -eps or rest_out < -eps or rest_got > rest_out + eps or (rest_out <= eps and abs(rest_got) > eps):
            mismatch = {"own": own_got, "own_out": own_out, "site": work[0], "site_out": work[1]}
        elif rest_out > eps:
            participation = {"got": rest_got, "out_of": rest_out}
    official = course.get("portal_grade")
    syllabus = course.get("syllabus") or []
    last = final_part(syllabus) if syllabus else None
    complete = bool(work and last and abs(work[1] - (100.0 - last[1])) <= eps)     # every part before the final has its mark
    if complete and isinstance(official, (int, float)) and -eps <= official - work[0] <= 100.0 - work[1] + eps:
        final = {"got": float(official) - work[0], "out_of": 100.0 - work[1]}
    return {"no_midterm": no_mid, "midterm": {"got": mid["got"], "out_of": mid["out_of"]} if mid else None,
            "quizzes": quizzes, "online": counted, "ask": ask, "sofar": sofar,
            # the coursework is exactly the midterm: saved by mistake (Change marks once filled it with the midterm)
            "suspect": bool(work and mid and _same_mark({"got": work[0], "out_of": work[1]}, mid)), "participation": participation, "final": final, "mismatch": mismatch}


def clear_coursework(course: dict) -> None:
    """Clear marks: the coursework and the quizzes you typed go (the e-learning site's stay, they are its own)."""
    course["syllabus"], course["marks"] = None, {}
    if course.get("quizzes") or course.get("quiz_links"):
        course["quizzes"], course["quiz_links"] = [], {}


def coursework(course: dict) -> tuple[float, float] | None:
    """(marks so far, out of) before the final, once any mark is in; None before that."""
    syllabus, marks = course.get("syllabus"), course.get("marks") or {}
    final = final_part(syllabus) if syllabus else None
    if not final or not marks:
        return None
    others = [(n, w) for n, w in syllabus if n != final[0]]
    return sum(marks.get(n, 0) for n, _ in others), sum(w for n, w in others if n in marks)


def ceiling(course: dict, online: list[dict] | None = None) -> float:
    """The highest mark the course can still end on: 100 minus what was already lost in the
    parts that have a mark (coursework 30 of 50 leaves 80 at best). Without the coursework from the site, what was
    lost in the midterm and every quiz known (typed, or marked on e-learning: `online`) counts: 28/30 and 2/5
    leave 95 at best."""
    syllabus = course.get("syllabus")
    if not syllabus:
        lost = sum(max(o - g, 0.0) for g, o in _own(course, breakdown(course, online)))
        return float(max(0.0, 100.0 - lost))
    marks = course.get("marks") or {}
    return float(sum(min(marks.get(name, weight), weight) for name, weight in syllabus))


def share_out(open_: list[tuple[str, dict]], needed: float) -> tuple[dict[str, float], bool]:
    """The mark each open course must reach for them to average `needed` (by hours), when
    some cannot go above their ceiling: those give all they can, the others make up for it.
    Returns ({name: mark}, reachable?)."""
    points = needed * sum(c["hours"] for _, c in open_)
    capped: dict[str, float] = {}
    while True:
        free = [(n, c) for n, c in open_ if n not in capped]
        if not free:
            return capped, points <= sum(capped[n] * c["hours"] for n, c in open_) + 1e-9
        level = (points - sum(capped[n] * c["hours"] for n, c in open_ if n in capped)) / sum(c["hours"] for _, c in free)
        over = [(n, c) for n, c in free if ceiling(c) < level - 1e-9]
        if not over:
            return {**capped, **{n: level for n, _ in free}}, True
        for n, c in over:
            capped[n] = ceiling(c)


@_locked
def record_portal_grades(marks: dict[str, float]) -> list[str]:
    """Lock the official marks the portal published ({course name: mark});
    courses not in the calculator are ignored. Returns the names that changed."""
    state = load()
    changed = [name for name, mark in marks.items()
               if name in state["courses"] and state["courses"][name].get("portal_grade") != mark]
    for name in changed:
        state["courses"][name]["portal_grade"] = marks[name]
    if changed:
        save(state)
    return changed


@_locked
def sync_retakes(old_grades: dict[str, float]) -> list[str]:
    """This term's courses that repeat an earlier attempt, from the portal record
    ({course name: the old attempt as recorded, floor 35 included}): flagged as
    retakes, so the new mark replaces the old one in the weighted sum and the
    hours count once. A retake set by hand is left alone. Returns what changed."""
    state = load()
    changed = []
    for name, c in state["courses"].items():
        if name in old_grades:
            if (c.get("retake"), c.get("old_grade"), c.get("retake_source")) != (True, old_grades[name], "portal"):
                c.update(retake=True, old_grade=old_grades[name], retake_source="portal")
                changed.append(name)
        elif c.get("retake_source") == "portal":       # no longer a retake on the portal
            c.update(retake=False, old_grade=None, retake_source=None)
            changed.append(name)
    if changed:
        save(state)
    return changed


def plan(courses: dict, target: float, scope: str, cgpa: float | None = None,
         record_hours: float | None = None) -> dict:
    """What the courses still without a grade must average for the semester
    average (scope "semester") or the cumulative GPA (scope "cgpa") to reach
    `target`. Graded courses are locked; the rest share the target equally.
    A course that already lost marks cannot go above its ceiling(): it is asked for
    all it can give and the others for more (share_out).
    Returns {"needed", "status", "locked", "open", "semester", "cgpa", "each"}:
      needed    the average the open courses need (None: nothing left open)
      each      {name: the mark that course needs} — its ceiling where that is lower
      status    secured | reachable | out_of_reach | done | no_base
      semester / cgpa   what they come to when every open course scores `needed`
                        (clamped to 0–100), or the final figures when all are graded;
                        None when secured (any final reaches the target)"""
    locked = [(n, c, g) for n, c, g in graded(courses)]
    open_ = [(n, c) for n, c in courses.items() if course_grade(c) is None]
    open_hours = sum(c["hours"] for _, c in open_)
    result = {"needed": None, "status": "done", "locked": locked, "open": open_,
              "semester": None, "cgpa": None, "each": {}}
    if scope == "cgpa" and (record_hours is None or (cgpa is None and record_hours)):
        result["status"] = "no_base"
        return result

    if open_:
        locked_points = sum(g * c["hours"] for _, c, g in locked)
        if scope == "semester":
            needed = (target * sum(c["hours"] for c in courses.values()) - locked_points) / open_hours
        else:
            # cumulative points: the record, minus every retaken course's old attempt,
            # plus the new grades; a retake adds no hours (see cumulative())
            total_hours = record_hours + sum(c["hours"] for c in courses.values() if not c.get("retake"))
            old = sum((c.get("old_grade") or 0) * c["hours"] for c in courses.values() if c.get("retake"))
            needed = (target * total_hours - (cgpa or 0) * record_hours + old - locked_points) / open_hours
        result["needed"] = needed
        each, reachable = share_out(open_, needed)
        result["each"] = each
        result["status"] = "secured" if needed <= 0 else "reachable" if reachable else "out_of_reach"
        filled = {n: dict(c, grade=min(max(each[n], 0.0), ceiling(c)), portal_grade=None) for n, c in open_}
        projected = {**courses, **filled}
    else:
        projected = courses
    if result["status"] == "secured":
        return result               # any final reaches the target: no one pace to project (0 everywhere is not one)
    result["semester"] = semester_average(projected)
    result["cgpa"] = cumulative(projected, cgpa, record_hours)
    return result
