"""
Free together: when you and a friend are both free, from your two timetables. Pure: nothing is read or sent here.

For each university day (Sunday to Thursday) it puts the two weeks side by side:
  kind      "both"  both of you have a lecture on campus that day      (you can meet there)
            "one"   only one of you is on campus                        (the other is online or off)
            "away"  neither is on campus, but there are online lectures
            "off"   no lecture for either of you
  free      every stretch of at least MIN_GAP minutes between DAY_FROM and DAY_TO when neither has a lecture (online
            lectures count: you are busy, wherever you are); "campus" when you are both already there by then and
            both still have a campus lecture after it — the time between lectures you can actually meet in.
  best      the longest such stretch on campus, else the longest on a day off for both, else none.
  shared    the courses you both take (by the portal's course code), and whether in the same section (None: one
            of the two sections is not known, so nothing is said).
"""

DAYS = ("sun", "mon", "tue", "wed", "thu")
DAY_FROM, DAY_TO = "08:00", "20:00"
MIN_GAP = 30                                  # minutes: shorter is not time to meet
ON_CAMPUS = ("In-Person", "Blended")          # online lectures and activity slots are not on campus


def _min(hhmm) -> int | None:
    try:
        hours, minutes = str(hhmm).split(":")
        value = int(hours) * 60 + int(minutes)
    except (ValueError, TypeError):
        return None
    return value if 0 <= value <= 24 * 60 else None


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def week(lectures_by_day: dict) -> dict:
    """{day: [(start, end, on_campus)]} from either a schedule's "days" ({day: [{start, end, mode}]}) — sorted, the
    unreadable ones left out, and activity slots too (no class meets: work the instructor sets, done any time)."""
    out = {}
    for day in DAYS:
        found = []
        for lec in (lectures_by_day or {}).get(day) or []:
            if not isinstance(lec, dict) or lec.get("mode") == "Activity":
                continue
            start, end = _min(lec.get("start")), _min(lec.get("end"))
            if start is not None and end is not None and end > start:
                found.append((start, end, lec.get("mode") in ON_CAMPUS))
        out[day] = sorted(found)
    return out


def from_slots(slots: list[dict]) -> dict:
    """The portal's timetable slots (classtable.slots_from_rows) grouped by day, as week() reads them."""
    days: dict = {}
    for slot in slots or []:
        if isinstance(slot, dict) and slot.get("day") in DAYS:
            days.setdefault(slot["day"], []).append(slot)
    return days


def _free(busy: list[tuple[int, int]]) -> list[tuple[int, int]]:
    start, end = _min(DAY_FROM), _min(DAY_TO)
    gaps, at = [], start
    for b_start, b_end in sorted(busy):
        if b_start > at:
            gaps.append((at, min(b_start, end)))
        at = max(at, b_end)
        if at >= end:
            break
    if at < end:
        gaps.append((at, end))
    return [(a, b) for a, b in gaps if b - a >= MIN_GAP]


def _campus_span(day: list) -> tuple[int, int] | None:
    campus = [(s, e) for s, e, here in day if here]
    return (min(s for s, _ in campus), max(e for _, e in campus)) if campus else None


def compare(mine: dict, theirs: dict, my_courses: dict | None = None, their_courses: dict | None = None) -> dict:
    """Your week and theirs (each as week() gives it) -> the days, the best time and the courses you share.
    my_courses / their_courses: {course code: section} (the section may be "")."""
    days = []
    for day in DAYS:
        a, b = mine.get(day) or [], theirs.get(day) or []
        span_a, span_b = _campus_span(a), _campus_span(b)
        kind = ("both" if span_a and span_b else "one" if span_a or span_b else "away" if a or b else "off")
        free = []
        for start, end in _free([(s, e) for s, e, _ in a + b]):
            campus = kind == "both" and start >= max(span_a[0], span_b[0]) and end <= min(span_a[1], span_b[1])
            free.append({"from": _hhmm(start), "to": _hhmm(end), "minutes": end - start, "campus": campus})
        days.append({"day": day, "kind": kind, "free": free,
                     "mine": [{"from": _hhmm(s), "to": _hhmm(e), "campus": c} for s, e, c in a],
                     "theirs": [{"from": _hhmm(s), "to": _hhmm(e), "campus": c} for s, e, c in b]})
    on_campus = [(f["minutes"], d["day"], f) for d in days for f in d["free"] if f["campus"]]
    off_days = [(f["minutes"], d["day"], f) for d in days if d["kind"] == "off" for f in d["free"]]
    pick = max(on_campus, key=lambda x: x[0]) if on_campus else (off_days[0] if off_days else None)
    best = {"day": pick[1], **pick[2], "why": "campus" if on_campus else "off"} if pick else None
    shared = []
    for code, section in sorted((my_courses or {}).items()):
        if code and code in (their_courses or {}):
            other = (their_courses or {})[code]
            shared.append({"code": code, "same_section": section == other if section and other else None})
    return {"days": days, "best": best, "both_days": [d["day"] for d in days if d["kind"] == "both"],
            "off_days": [d["day"] for d in days if d["kind"] == "off"], "shared": shared,
            "available": any(d["theirs"] for d in days)}
