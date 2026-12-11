"""
The student's own study plan, as the registration portal lists it («جميع خطة الطالب») — pure
parsing and figures, no portal.

The page holds the plan as categories of requirements (university, faculty, major, supporting, …,
compulsory or elective). Each has its courses — code, name, credit hours and a status: مجتازة
passed, قيد الدراسة registered this term, راسب failed, معفاة exempted, or nothing yet — the courses
to pass before it (المتطلبات السابقة, kept as "prereqs": their codes) and the
portal's own totals: hours required, passed and left. Nothing here is fixed to one major or one
plan year: whatever plan the portal shows for the signed-in student is what is counted.

  parse()            the page -> {"categories": [{name, required, passed, remaining, courses}]}
  progress()         the figures of the summary: plan hours, passed, registered this term, failed
                     and not retaken, hours left now and after this term

Remedial courses (استدراكية) are the placement exams' other side: a new student sits a placement
exam in Arabic, English and computer skills, and is exempted (معفاة) from the remedial course of
each one passed. One that was not passed must be taken as a course ON TOP of the plan's hours. So
they are never part of the degree's figure, as the university counts it, and are shown on their
own (placement()): each exam's outcome and the hours it adds, if any.
"""

import re

from lxml import html as lxml_html

FSI, PDI = "⁨", "⁩"                # an isolated name (registration.py)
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
def is_choice(category: dict) -> bool:
    """A category that offers more than it requires: you pick some of its courses (an elective list)."""
    return sum(c["hours"] for c in category["courses"]) > category["required"]
