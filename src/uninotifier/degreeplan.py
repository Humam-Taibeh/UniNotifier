"""
The student's own study plan, as the registration portal lists it («جميع خطة الطالب») — pure
parsing and text, no portal, no Telegram.

The page holds the plan as categories of requirements (university, faculty, major, supporting, …,
compulsory or elective). Each has its courses — code, name, credit hours and a status: مجتازة
passed, قيد الدراسة registered this term, راسب failed, معفاة exempted, or nothing yet — the courses
to pass before it (المتطلبات السابقة, kept as "prereqs": their codes) and the
portal's own totals: hours required, passed and left. Nothing here is fixed to one major or one
plan year: whatever plan the portal shows for the signed-in student is what is counted.

  parse()            the page -> {"categories": [{name, required, passed, remaining, courses}]}
  progress()         the figures of the summary: plan hours, passed, registered this term, failed
                     and not retaken, hours left now and after this term
  progress_lines()   those as message lines
  remaining_lines()  the courses still to take, category by category

Remedial courses (استدراكية) are the placement exams' other side: a new student sits a placement
exam in Arabic, English and computer skills, and is exempted (معفاة) from the remedial course of
each one passed. One that was not passed must be taken as a course ON TOP of the plan's hours. So
they are never part of the degree's figure, as the university counts it, and are shown on their
own (placement(), placement_lines()): each exam's outcome and the hours it adds, if any.
"""

import re

from lxml import html as lxml_html

from uninotifier.notifier import escape_md

LRM, FSI, PDI = "‎", "⁨", "⁩"
STATUSES = {"مجتازة": "passed", "قيد الدراسة": "in_progress", "راسب": "failed", "معفاة": "exempt"}
DONE = ("passed", "exempt")
REMEDIAL = "استدراكي"
_WORDS = (("متطلبات", ""), ("مواد", ""), ("م.", ""), ("جامعية", "University"), ("الجامعة", "University"),
          ("الكلية", "Faculty"), ("كلية", "Faculty"), ("عائلة تخصص", "Major Family"), ("تخصص", "Major"),
          ("التخصص", "Major"), ("مساندة", "Supporting"), ("استدراكية", "Remedial"), ("حرة", "Free"))
_KINDS = (("اجباري", "Compulsory"), ("إجباري", "Compulsory"), ("اختياري", "Elective"))


def _text(element) -> str:
    return re.sub(r"\s+", " ", element.text_content()).strip()


def _number(text: str) -> float | None:
    return float(text) if re.fullmatch(r"\d+(?:\.\d+)?", text or "") else None


def _columns(panel) -> dict[str, int]:
    """Where each column is, by its title; the order seen on the portal otherwise."""
    found = {"status": 0, "code": 1, "name": 2, "hours": 3}
    for index, title in enumerate(_text(th) for th in panel.xpath(".//thead//th")):
        for key, word in (("status", "الحالة"), ("code", "رمز"), ("name", "اسم"), ("hours", "الساعات"),
                          ("prereqs", "السابقة")):
            if word in title:
                found[key] = index
    return found


def _totals(panel) -> dict[str, float]:
    """The category's own footer: عدد الساعات المعتمدة 24 · اجتاز منها 15 · الساعات المتبقة 9."""
    labels = [_text(label) for label in panel.xpath('.//div[contains(@class, "ui-datatable-footer")]//label')]
    totals = {}
    for title, value in zip(labels, labels[1:]):
        number = _number(value)
        if number is None:
            continue
        for key, word in (("required", "المعتمدة"), ("passed", "اجتاز"), ("remaining", "المتبق")):
            if word in title:
                totals.setdefault(key, number)
    return totals


def parse(html: str) -> dict | None:
    """The plan on the page, or None when it does not read as one. The page repeats the categories
    under each of its tabs; every category is taken once, in the page's order."""
    root = lxml_html.fromstring(html)
    for title in root.xpath('//td//span[contains(@class, "ui-column-title")]'):   # the phone layout's copy of the header
        title.drop_tree()
    panels = {panel.get("id"): panel for panel in root.xpath("//div[@id]")}
    categories, seen = [], set()
    for link in root.xpath('//ul[contains(@class, "ui-tabs-nav")]//a[@href]'):
        name, panel = _text(link), panels.get(link.get("href").lstrip("#"))
        if panel is None or not name or name in seen:
            continue
        if panel.xpath('.//ul[contains(@class, "ui-tabs-nav")]'):
            continue                                        # a tab that holds the categories, not one of them
        at = _columns(panel)
        courses = []
        for row in panel.xpath(".//tbody/tr"):
            cells = [_text(cell) for cell in row.xpath("./td")]
            if len(cells) <= max(at[key] for key in ("status", "code", "name", "hours")):
                continue
            hours = _number(cells[at["hours"]])
            if hours is None or not cells[at["code"]]:
                continue
            before = cells[at["prereqs"]] if "prereqs" in at and len(cells) > at["prereqs"] else ""
            word = cells[at["status"]]
            course = {"code": cells[at["code"]], "name": cells[at["name"]], "hours": hours,
                      "status": STATUSES.get(word, "open" if not word else "other"),
                      "prereqs": prerequisites(before)}
            if course["status"] == "other":
                course["status_text"] = word        # a status not met before: shown as published, never guessed
            courses.append(course)
        totals = _totals(panel)
        if not courses or len(totals) < 3:
            continue
        seen.add(name)
        categories.append({"name": name, **totals, "courses": courses})
    for category in categories:
        _count_exempt(category)
    return {"categories": categories} if categories else None


def _count_exempt(category: dict) -> None:
    """A course you are exempt from counts as passed. The portal does that in its own totals (the remedial category: 9 hrs required,
    9 passed — all of it exempt); if a category's `passed` does not include its exempt courses' hours, they are added here and the
    hours left lowered by them, so what is required of you is never over-stated whichever way the portal counts."""
    if is_remedial(category):
        return
    exempt = sum(c["hours"] for c in category["courses"] if c["status"] == "exempt")
    taken = sum(c["hours"] for c in category["courses"] if c["status"] == "passed")
    if exempt and category["passed"] < taken + exempt - 1e-6:
        category["passed"] += exempt
        category["remaining"] = max(category["remaining"] - exempt, 0)
        category["exempt_added"] = exempt


def prerequisites(cell: str) -> list[str]:
    """'(0112120 مبادئ البرمجة)' -> ['0112120']: the codes of the courses to pass first (المتطلبات
    السابقة), each written as (code name) — a name may hold brackets of its own, 'تفاضل وتكامل (1)'."""
    return list(dict.fromkeys(re.findall(r"[(]\s*([0-9]{5,})", cell or "")))


def english(name: str) -> str:
    """'متطلبات تخصص (اجبارية)' -> 'Major · Compulsory'. A name with an unknown word stays as published."""
    base, _, kind = name.partition("(")
    kind = next((en for ar, en in _KINDS if ar in kind), "")
    rest = base.strip()
    words = []
    for ar, en in _WORDS:
        if ar in rest:
            rest = rest.replace(ar, " ", 1)
            if en:
                words.append(en)
    if rest.strip() or not words:
        return name
    return " · ".join([" ".join(dict.fromkeys(words)), kind] if kind else [" ".join(dict.fromkeys(words))])


def is_remedial(category: dict) -> bool:
    return REMEDIAL in category["name"]


def _counted(plan: dict) -> list[dict]:
    return [c for c in plan["categories"] if not is_remedial(c)]


def _term_hours(category: dict) -> float:
    """This term's hours that count towards the category: an elective taken beyond what the
    category still needs adds nothing to the degree."""
    registered = sum(c["hours"] for c in category["courses"] if c["status"] == "in_progress")
    return min(registered, category["remaining"])


def after_term(category: dict) -> float:
    """The category's hours still to take once this term's courses are passed."""
    return category["remaining"] - _term_hours(category)


def progress(plan: dict) -> dict:
    """The summary's figures (hours): degree (the whole plan), passed, remaining (left now), term
    (registered this term) with term_courses, after (left once this term is passed), failed (failed
    and not registered again) with failed_courses."""
    counted = _counted(plan)
    current = [c for cat in counted for c in cat["courses"] if c["status"] == "in_progress"]
    failed = [c for cat in counted for c in cat["courses"] if c["status"] == "failed"]
    remaining = sum(cat["remaining"] for cat in counted)
    return {"degree": sum(cat["required"] for cat in counted),
            "passed": sum(cat["passed"] for cat in counted),
            "remaining": remaining,
            "term": sum(c["hours"] for c in current), "term_courses": len(current),
            "after": remaining - sum(_term_hours(cat) for cat in counted),
            "failed": sum(c["hours"] for c in failed), "failed_courses": len(failed)}


def unknown_statuses(plan: dict) -> list[dict]:
    """The courses whose status on the portal is a word this program does not know. The hours
    of the summary are still right — they are the portal's own totals — but such a course is
    neither counted as this term's nor as failed, and it is never suggested for registration."""
    return [c for cat in plan["categories"] for c in cat["courses"] if c["status"] == "other"]


def unknown_line(plan: dict) -> str | None:
    courses = unknown_statuses(plan)
    if not courses:
        return None
    words = " · ".join(dict.fromkeys(f"{FSI}{escape_md(c.get('status_text') or '?')}{PDI}" for c in courses))
    return (f"⚠️ {_count(len(courses), 'course')} with a status I do not know ({words}) — "
            "shown as the portal writes it; the hours above are the portal's own.")


def exempted(plan: dict) -> dict | None:
    """The plan's own courses the student is EXEMPT from (a placement exam above 80% exempts from the course itself: Arabic or English
    Communication Skills, the remedial computer course...): {"courses": [...], "hours"}. Their hours count as passed (_count_exempt).
    None when there are none. (A remedial course marked exempt adds nothing: see placement.)"""
    courses = [c for cat in _counted(plan) for c in cat["courses"] if c["status"] == "exempt"]
    return {"courses": courses, "hours": sum(c["hours"] for c in courses)} if courses else None


def _course_name(course: dict) -> str:
    """The course in English when the timetable knows its number, else as the portal writes it."""
    try:
        from uninotifier import schedule
        known = schedule.load_schedule().get("course_codes", {}).get(course["code"])
    except Exception:
        known = None
    return escape_md(known) if known else f"{FSI}{escape_md(course['name'] or course['code'])}{PDI}"


def exempted_line(plan: dict) -> str | None:
    found = exempted(plan)
    if not found:
        return None
    names = " · ".join(_course_name(c) for c in found["courses"])
    return f"🎓 *Exempt Courses:* {names} — {_n(found['hours'])} hrs counted as passed"


def placement(plan: dict) -> dict | None:
    """The placement exams, from the plan's remedial courses: {"courses": [...], "extra" (hours they
    add on top of the plan: every one not exempted), "left" (of those, still to pass), "term"
    (registered this term)}. None when the plan lists none."""
    courses = [c for cat in plan["categories"] if is_remedial(cat) for c in cat["courses"]]
    if not courses:
        return None
    owed = [c for c in courses if c["status"] != "exempt"]
    return {"courses": courses,
            "extra": sum(c["hours"] for c in owed),
            "left": sum(c["hours"] for c in owed if c["status"] != "passed"),
            "term": sum(c["hours"] for c in owed if c["status"] == "in_progress")}


_SUBJECTS = (("عربي", "Arabic"), ("نجليزي", "English"), ("حاسوب", "Computer Skills"))
_OUTCOMES = {"exempt": ("✅", "exempt (passed the exam)"),
             "passed": ("✅", "did not pass the exam, so took the course and passed it"),
             "in_progress": ("⏳", "did not pass the exam: taking the course this term"),
             "failed": ("❌", "did not pass the exam, failed the course: must retake it"),
             "open": ("▫️", "did not pass the exam: the course is still to take"),
             "other": ("▫️", "did not pass the exam: the course is still to take")}


def _subject(course: dict) -> str:
    """'اللغة العربية الاستدراكية' -> 'Arabic'; a subject not known here keeps its published name."""
    for word, english_name in _SUBJECTS:
        if word in course["name"]:
            return english_name
    return f"{FSI}{escape_md(course['name'] or course['code'])}{PDI}"


_SHORT = {"exempt": "exempt", "passed": "course passed", "in_progress": "course this term", "failed": "course failed",
          "open": "course to take", "other": "course to take"}


def _mark(course: dict) -> str:
    """One exam in the summary line: its subject, the outcome, and — when it is a course on top of the plan — its hours."""
    icon = _OUTCOMES[course["status"]][0]
    extra = "" if course["status"] == "exempt" else f" +{_n(course['hours'])}h"
    return f"{_subject(course)} {icon} {_SHORT[course['status']]}{extra}"


def placement_line(plan: dict) -> str | None:
    """One line for the summary: the exams and, when any was not passed, the hours on top of the plan."""
    p = placement(plan)
    if not p:
        return None
    if not p["extra"]:                                   # 80% or more in every exam: exempt — the normal case
        return f"📝 *Placement Exams:* all {len(p['courses'])} exempt — nothing added to the plan"
    marks = " · ".join(_mark(c) for c in p["courses"])
    return f"📝 *Placement Exams:* {marks} — *+{_n(p['extra'])} hrs on top of the plan*"


def placement_lines(plan: dict) -> list[str]:
    """The exams one by one, for the list of what is left: each says in words what happened."""
    p = placement(plan)
    if not p:
        return []
    head = "nothing added to the plan" if not p["extra"] else (
        f"+{_n(p['extra'])} hrs on top of the plan" + (f", {_n(p['left'])} still to pass" if p["left"] else " — all done"))
    lines = ["", f"📝 *Placement Exams* — {head}"]
    for course in p["courses"]:
        icon, outcome = _OUTCOMES[course["status"]]
        hours = "" if course["status"] == "exempt" else f" · {_n(course['hours'])}h"
        lines.append(f"{LRM}{icon} {_subject(course)}{hours} — {outcome}")
    return lines


def _n(value: float) -> str:
    return f"{value:g}"


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


MAX_NAMED = 3                     # the summary names up to this many failed courses, else counts them


def failed_courses(plan: dict) -> list[dict]:
    """The plan's courses failed and not registered again (remedial ones are the placement exams' line)."""
    return [c for cat in _counted(plan) for c in cat["courses"] if c["status"] == "failed"]


def progress_lines(plan: dict, retakes: int = 0, repeated: int = 0) -> list[str]:
    """The degree progress for the summary. `retakes`: how many of this term's courses are retakes;
    `repeated`: how many courses of the record were ever taken again (both from the transcript)."""
    p = progress(plan)
    exams = placement(plan)
    on_top = f" (+{_n(exams['extra'])} placement = {_n(p['degree'] + exams['extra'])} hrs)" if exams and exams["extra"] else ""
    lines = [f"📊 *Degree Plan:* {_n(p['degree'])} hrs{on_top}", f"✅ *Passed:* {_n(p['passed'])} hrs"]
    if p["term_courses"]:
        again = f" ({_count(retakes, 'retake')})" if retakes else ""
        lines.append(f"⏳ *This Term:* {_n(p['term'])} hrs · {_count(p['term_courses'], 'course')}{again}")
    if p["failed_courses"]:
        failed = failed_courses(plan)
        named = " · ".join(f"{_course_name(c)} ({_n(c['hours'])}h)" for c in failed) if len(failed) <= MAX_NAMED else \
            f"{_n(p['failed'])} hrs · {_count(p['failed_courses'], 'course')}"
        lines.append(f"❌ *Failed, Must Retake:* {named}")
    if repeated:
        passed_again = max(repeated - retakes, 0)
        detail = " · ".join(part for part in (f"{passed_again} already retaken" if passed_again else "",
                                              f"{retakes} this term" if retakes else "") if part)
        lines.append(f"🔁 *Repeated Courses:* {repeated}" + (f" ({detail})" if detail else ""))
    left = f"🏁 *Remaining:* {_n(max(p['remaining'], 0))} hrs"
    if p["term_courses"] and p["after"] != p["remaining"]:
        left += f" · {_n(max(p['after'], 0))} after this term"
    exams = placement(plan)
    if exams and exams["left"]:
        left += f" · +{_n(exams['left'])} remedial"
    return lines + [left] + [line for line in (placement_line(plan), exempted_line(plan), unknown_line(plan)) if line]


def _course(course: dict, choice: bool = False) -> str:
    failed = " — failed before (you can pick it again)" if choice else " — failed: must retake"
    icon, note = {"in_progress": ("⏳", ""), "failed": ("❌", failed)}.get(course["status"], ("▫️", ""))
    if course["status"] == "other":
        icon, note = "❔", f" — {FSI}{escape_md(course.get('status_text') or '?')}{PDI} on the portal"
    return f"{LRM}{icon} {FSI}{escape_md(course['name'] or course['code'])}{PDI} · {_n(course['hours'])}h{note}"


def is_choice(category: dict) -> bool:
    """A category that offers more than it requires: you pick some of its courses (an elective list)."""
    return sum(c["hours"] for c in category["courses"]) > category["required"]


def _pick(hours: float, options: list[dict]) -> str:
    """'pick 1 course (3 hrs)' when the options all have the same hours, else 'pick 4 hrs'."""
    sizes = {c["hours"] for c in options}
    if len(sizes) == 1 and next(iter(sizes)) > 0:
        n = -(-hours // next(iter(sizes)))
        return f"pick {_count(int(n), 'course')} ({_n(hours)} hrs)"
    return f"pick {_n(hours)} hrs"


def remaining_lines(plan: dict) -> list[str]:
    """What is left, in the order a student plans it:
      1. what is still to take once this term is passed, category by category — a compulsory category
         lists its courses (a failed one first, to retake); an elective list says how many to pick and
         lists the choices, and only while something is still to pick;
      2. this term's courses, apart (they count once passed);
      3. the categories this term completes;
      4. the placement exams, in words, when they added hours."""
    p = progress(plan)
    term = p["term_courses"] > 0
    after = max(p["after"], 0)
    if term:
        head = f"🏁 *{_n(after)} hrs* left after this term — {_n(max(p['remaining'], 0))} now, {_n(p['term'])} of them this term"
    else:
        head = f"🏁 *{_n(max(p['remaining'], 0))} hrs* left of {_n(p['degree'])}"
    lines = ["📚 *Remaining Courses*", head]
    todo, now, completes = [], [], []
    for category in _counted(plan):
        title = escape_md(english(category["name"]))
        if category["remaining"] <= 0:
            continue
        current = [c for c in category["courses"] if c["status"] == "in_progress"]
        now += [(c, title) for c in current]
        left = after_term(category)
        if left <= 0:
            completes.append(title)
            continue
        others = sorted((c for c in category["courses"] if c["status"] not in DONE and c["status"] != "in_progress"),
                        key=lambda c: c["status"] != "failed")
        if is_choice(category):
            todo += ["", f"*{title}* — {_n(left)} hrs: {_pick(left, others)} from:"] + [_course(c, choice=True) for c in others]
        else:
            todo += ["", f"*{title}* — {_n(left)} hrs"] + [_course(c) for c in others]
    if todo:
        lines += ["", f"📋 *Still to take{' after this term' if term else ''} — {_n(after if term else max(p['remaining'], 0))} hrs*"] + todo
    if now:
        lines += ["", f"⏳ *This Term — {_n(p['term'])} hrs* (they count once passed)"]
        lines += [f"{LRM}⏳ {FSI}{escape_md(c['name'] or c['code'])}{PDI} · {_n(c['hours'])}h · {title}" for c, title in now]
    if completes:
        lines += ["", f"✅ *Complete once this term is passed:* {' · '.join(completes)}"]
    exams = placement(plan)
    if exams and exams["extra"]:                   # exempt in every exam: finished, nothing to show among what is left
        lines += placement_lines(plan)
    return lines
