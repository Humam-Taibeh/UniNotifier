"""
The attendance question after your last lecture ("did you go today?"), told in the app: Today answers it in one
tap, and Attendance shows every course's count and its limit (attendance.py has the rules).
"""

import logging
import time
from datetime import date, datetime

from uninotifier import attendance, failsafe, finals, lectures_end, notifier, schedule

log = logging.getLogger("uninotifier")

TICK = 60                                   # seconds between looks at whether the question is due


def _day_name(day: date) -> str:
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"


def _clock(hhmm: str) -> str:
    hour, minute = map(int, hhmm.split(":"))
    return notifier.clock12(hour, minute)


def _course_lines(day: date) -> list[str]:
    return [f"• {lec['course']} · {_clock(lec['start'])}–{_clock(lec['end'])}" + (" · online" if lec.get("mode") == "Online" else "")
            for lec in attendance.classes_on(day)]


def question(day: date) -> str:
    """The question fits the day: a day on campus asks whether you went to university, a day of online lectures
    whether you attended."""
    campus = any(lec.get("mode") in attendance.CAMPUS_MODES for lec in attendance.classes_on(day))
    if len(attendance.courses_on(day)) == 1:
        asked = "Did you go to your lecture?" if campus else "Did you attend your online lecture?"
    else:
        asked = "Did you go to university today?" if campus else "Did you attend your online lectures today?"
    return "\n".join([f"*Attendance* — {_day_name(day)}", "", *_course_lines(day), "", asked,
                      "Answer it on Today in the app."])


# ------------------------------------------------------------------ the clock

def tick(now: datetime | None = None) -> bool:
    day = attendance.due(now)
    if day is None:
        return False
    moment, sched = now or datetime.now(), schedule.load_schedule()
    if finals.alerts_off(moment, sched) or lectures_end.stopped_day(day, moment, sched):
        return False                                        # no lectures to ask about: the finals, or your word
    text = question(day)
    notifier.send_message(text)
    attendance.mark_asked(day, now)
    from uninotifier import feed
    feed.record("other", text)                              # the phone told now: Today in the app answers it in one tap
    log.info("Attendance: asked about %s (time %s)", day, attendance.load()["asked"][day.isoformat()]["times"])
    return True


def loop() -> None:
    """The question comes an hour after the last counted lecture of the day, once more three hours later
    if unanswered; nothing is ever recorded without an answer."""
    while True:
        try:
            tick()
        except Exception as e:
            log.exception("The attendance clock failed")
            failsafe.bug("bot:attendance", "The attendance question could not be sent", e)
        time.sleep(TICK)
