"""
What the bot does by itself, switched on and off in the app's Settings — no file to edit.

  Auto Check-In       AUTO_CHECK_IN in .env   checks you in to your online lectures (marks you Present)
  Auto Mark as Done   AUTO_MARK_DONE in .env  ticks new material as done on Moodle

(Midterm Watch and Finals Watch are switched on the app's Grades — not here.)

A switch is written to .env through setup.write_env (the file read back to prove it, kept to your Windows
account) and set in this process at once: the bot's own threads see it immediately, the scheduled check at
its next run. A value in .env wins over an "auto_check_in" a schedule.json of your own may hold.
"""

import logging
import os
import threading

from uninotifier import envcheck, schedule

log = logging.getLogger("uninotifier")
_write_lock = threading.Lock()

# (.env name, its name, what it does)
SWITCHES = (
    ("AUTO_CHECK_IN", "Auto Check-In",
     "checks you in to your *online* lectures by itself. It marks you Present whether or not you attend — "
     "turn it off for a lecture you will miss."),
    ("AUTO_MARK_DONE", "Auto Mark as Done",
     "ticks *Mark as done* on Moodle for new files, links and pages, never for assignments or quizzes. "
     "Your instructor's completion report shows it."),
)


def is_on(name: str) -> bool:
    if name == "AUTO_CHECK_IN":
        return schedule.auto_check_in()
    return envcheck.value(name).lower() == "true"


def switch(name: str, on: bool) -> str:
    """Turn one switch on or off. "" when done, else why not (in words for the screen)."""
    known = next((n for n, _, _ in SWITCHES if n == name), None)
    if known is None:
        return "⚠️ That setting is not known."
    name = known                                   # our own name from here on: what reaches .env and the log is never the request's text
    from uninotifier import setup
    value = "true" if on else "false"
    try:
        with _write_lock:                          # the app and the registration helper: one .env write at a time
            setup.write_env({name: value})
    except (setup.SetupError, OSError) as e:
        log.warning("Settings: %s could not be saved (%s)", name, type(e).__name__)
        return "⚠️ The settings file could not be saved — nothing was changed."
    os.environ[name] = value                       # this process sees it at once (.env is read at the start only)
    log.info("Settings: %s turned %s", name, "on" if on else "off")
    if name == "AUTO_CHECK_IN" and on and not (envcheck.value("PORTAL_USERNAME") and envcheck.value("PORTAL_PASSWORD")):
        return "⚠️ Auto Check-In needs the portal login (`PORTAL_USERNAME`, `PORTAL_PASSWORD`) to know your online days."
    return ""
