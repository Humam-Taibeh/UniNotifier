"""
A lecture as text: the hour, then what kind of session it is, then its room hanging from it.

  - words are short: In-Person, Online, Activity (a lab stays "Lab"); a room is "📍 Room <number>" and
    nothing else (no building or faculty name, no block prefix), and only for a session held in a room.

The lecture alerts build their lines here (schedule.due_messages); room() is also what the timetable read
from the portal keeps (autoschedule.py).
"""

import re

from uninotifier.notifier import escape_md, hhmm12
from uninotifier.schedule import MODE_EMOJI

LAST = "└"
REMOTE_MODES = ("Activity", "Online")      # self-study and remote: no room
ROOM_WORD = re.compile(r"room\s*([\w\-]+)", re.I)     # a room may carry a letter of its own, also an Arabic one: م9135
NB = "\u00a0"                      # indentation that survives: ordinary leading spaces may be trimmed


def pad(n: int) -> str:
    return NB * n

def time_range(lec: dict) -> str:
    """'9:30–11:00 AM' (the AM/PM said once when both ends share it), '11:00 AM–12:30 PM' otherwise."""
    start, end = hhmm12(lec["start"]), hhmm12(lec["end"])
    return f"{start[:-3]}–{end}" if start[-2:] == end[-2:] else f"{start}–{end}"


def _kind(lec: dict) -> str:
    word = "Lab" if "lab" in (lec.get("label") or "").lower() else lec["mode"]
    return f"{MODE_EMOJI.get(lec['mode'], '')} {escape_md(word)}".strip()


def room(place: str | None) -> str:
    """A place as 'Room <number>' — nothing else, so a location line is always short and never wraps on a
    phone: 'Building 5, Room 2147' -> 'Room 2147', 'Engineering College, Room 32123' -> 'Room 32123',
    'Room 60-2104' -> 'Room 2104', 'Room 60-م9104' -> 'Room م9104' (a numeric block prefix goes; a lettered
    room like 'A-12' is kept as it is). A place that names no room is left as written."""
    if not place or not place.strip():
        return ""
    found = ROOM_WORD.search(place)
    if not found:
        return place.strip()
    token = found.group(1)
    block = re.fullmatch(r"\d{1,3}-([^\W\d_]?\d+)", token)
    return f"Room {block.group(1) if block else token}"


def _place(lec: dict) -> str:
    """The room line of a lecture — never for a session that is not in a room (Activity, Online)."""
    if lec["mode"] in REMOTE_MODES or not room(lec.get("place")):
        return ""
    return f"📍 {escape_md(room(lec.get('place')))}"

def lecture_lines(lec: dict) -> list[str]:
    """The same template for ONE lecture of today (an alert): the hour, then the kind of
    session, then its room hanging from it."""
    place = _place(lec)
    return [f"🕘 {time_range(lec)}", f"{pad(3)}{LAST} {_kind(lec)}"] + ([f"{pad(5)}{LAST} {place}"] if place else [])
