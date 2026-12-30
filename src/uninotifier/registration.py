"""
What you may register next term — pure rules over the study plan (degreeplan.py): no portal,
nothing sent.

The plan says what is left, what each course needs first (prereqs) and how every course stands.
advise() reads that for the term after this one: every course still to take, open to you or not,
the most important first. The Register page offers only the open ones, and holds back what the
university's rules do (constants below), which the portal's own list does not apply.

This term's courses are counted as passed. A course that ends up failed shows as failed on the
plan, and comes back here by itself as a retake — with whatever it was the prerequisite of closed
again.

The rules (the university's, as its students know them):
  - a regular term: 12 to 18 hours; 21 in the graduation term, or with an excellent CGPA
  - a summer term: up to 9 hours; 12 only when it is the student's last term at the university
  - the graduation term: everything left fits in the term and nothing is held back by a prerequisite
  - field training and the graduation project: once SENIOR_HOURS of the plan are passed, with the
    department head's approval
  - military science: the graduation term
  - a failed course is retaken first; then a course that opens the most courses after it; an
    elective only up to what its category still needs
"""

import re

from uninotifier import degreeplan

REGULAR, SUMMER = "regular", "summer"
REGULAR_HOURS = (12, 15, 18)
REGULAR_TOP = 21                    # the graduation term, or an excellent CGPA
SUMMER_HOURS = (6, 9)              # the university's rule (owner, 2026-12-03): 6 or 9; SUMMER_TOP only when graduating
SUMMER_TOP = 12                     # only the student's last term
SENIOR_HOURS = 90                   # passed, before training and the graduation project

_SENIOR = re.compile(r"تدريب|مشروع\s*(?:ال)?تخرج|منهجية.*مشروع")
_MILITARY = re.compile(r"العلوم العسكرية|علوم عسكرية")
_TERMS = ("First semester", "Second semester", "Summer semester")
_ORDER = {"remedial": 0, "retake": 1, "compulsory": 2, "elective": 3}


# ---------------------------------------------------------------- the term

def term_key(term: str) -> tuple[int, int]:
    """'Second semester 2025/2026' -> (2025, 1): terms in the order they are studied."""
    year = re.search(r"(\d{4})/\d{4}", term or "")
    return (int(year.group(1)) if year else 0, next((n for n, name in enumerate(_TERMS) if name in (term or "")), 0))


def latest_term(semesters: list[dict]) -> str | None:
    """The newest term of a transcript."""
    names = [s.get("term") or "" for s in semesters or []]
    return max(names, key=term_key) if names else None


def next_term(term: str | None) -> tuple[str, str]:
    """The term after `term` and its kind: First -> Second -> Summer -> First of the next year."""
    year = re.search(r"(\d{4})/(\d{4})", term or "")
    if not year:
        return "Next term", REGULAR
    start, at = int(year.group(1)), term_key(term)[1]
    if at == 2:
        return f"{_TERMS[0]} {start + 1}/{start + 2}", REGULAR
    return f"{_TERMS[at + 1]} {start}/{start + 1}", SUMMER if at == 1 else REGULAR

# ---------------------------------------------------------------- the advice

def _level(course: dict) -> int:
    """The year a course belongs to, from its code (0142[3]51): lower years first."""
    code = course["code"]
    return int(code[4]) if len(code) > 4 and code[4].isdigit() else 9


def _is_choice(category: dict) -> bool:
    return sum(c["hours"] for c in category["courses"]) > category["required"]


def _prerequisites(course: dict, by_code: dict) -> str:
    """"open" | "if" (this term's courses must be passed first) | "blocked". A code the plan does not list holds
    nothing back."""
    pending = False
    for code in course.get("prereqs") or []:
        before = by_code.get(code)
        if before is None or before["status"] in degreeplan.DONE:
            continue
        if before["status"] != "in_progress":
            return "blocked"
        pending = True
    return "if" if pending else "open"


def _unlocks(plan: dict) -> dict[str, int]:
    """How many courses still to take wait, directly or through others, for each course."""
    left = [c for cat in plan["categories"] for c in cat["courses"] if c["status"] not in degreeplan.DONE]
    waits_for = {c["code"]: set(c.get("prereqs") or []) for c in left}
    counts: dict[str, int] = {}
    for course in left:
        seen, queue = set(), list(waits_for[course["code"]])
        while queue:
            code = queue.pop()
            if code in seen:
                continue
            seen.add(code)
            queue += list(waits_for.get(code, ()))
        for code in seen:
            counts[code] = counts.get(code, 0) + 1
    return counts


def advise(plan: dict, kind: str = REGULAR) -> dict:
    """Where the student stands for the term after this one, and every course still to take:

      {"left": hours left once this term is passed (remedial courses owed included),
       "graduating": the term can be the last one,
       "entries": [{"course", "category", "kind": remedial | retake | compulsory | elective,
                    "state": open | if | blocked, "approval": bool,
                    "reason": "senior" | "military" when that rule holds it back, else ""}]  — the most important first}
    """
    by_code = {c["code"]: c for cat in plan["categories"] for c in cat["courses"]}
    unlocks = _unlocks(plan)
    entries, needs = [], {}
    left = passed = 0.0
    for category in plan["categories"]:
        remedial = degreeplan.is_remedial(category)
        if remedial:
            need = sum(c["hours"] for c in category["courses"]
                       if c["status"] not in degreeplan.DONE and c["status"] != "in_progress")
        else:
            need = max(degreeplan.after_term(category), 0)
            passed += category["required"] - need
        left += need
        if need <= 0:
            continue
        choice = not remedial and _is_choice(category)
        if choice:
            needs[category["name"]] = need
        for course in category["courses"]:
            if course["status"] in degreeplan.DONE or course["status"] == "in_progress":
                continue
            entries.append({"course": course, "category": category["name"],
                            "kind": ("remedial" if remedial else "retake" if course["status"] == "failed"
                                     else "elective" if choice else "compulsory"),
                            "state": _prerequisites(course, by_code), "reason": "", "approval": False})
    for entry in entries:
        if _SENIOR.search(entry["course"]["name"]):
            entry["approval"] = True
            if passed < SENIOR_HOURS:
                entry["state"], entry["reason"] = "blocked", "senior"
    # the last term: all that is left fits in it, with nothing held back (military science waits for this very term)
    top = REGULAR_TOP if kind == REGULAR else SUMMER_TOP
    graduating = 0 < left <= top and _reachable(entries, needs) >= left
    for entry in entries:
        if _MILITARY.search(entry["course"]["name"]) and not graduating:
            entry["state"], entry["reason"] = "blocked", "military"
        if entry["course"]["status"] == "other":      # a status this program does not know: never offered
            entry["state"], entry["reason"] = "blocked", ""      # the status blocks it, not a rule
    entries.sort(key=lambda e: (_ORDER[e["kind"]], -unlocks.get(e["course"]["code"], 0), _level(e["course"]),
                                e["course"]["code"]))
    return {"left": left, "graduating": graduating, "entries": entries}


def _reachable(entries: list[dict], needs: dict) -> float:
    """The hours these courses can bring towards the plan: an elective category only up to its need."""
    total, chosen = 0.0, dict.fromkeys(needs, 0.0)
    for entry in entries:
        if entry["state"] == "blocked":
            continue
        hours = entry["course"]["hours"]
        if entry["category"] in needs:
            room = needs[entry["category"]] - chosen[entry["category"]]
            if room <= 0:
                continue
            hours = min(hours, room)
            chosen[entry["category"]] += hours
        total += hours
    return total
