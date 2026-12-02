"""
What the web app can change — the same switches and actions as Slack's ⚙️ Settings and /check, through the same
code (never a second copy of the rules):

  AUTO_CHECK_IN, AUTO_MARK_DONE   settings_flow.switch: written to .env, applied at once, with its own warnings
  MIDTERM_WATCH                   exams_watch.set_enabled: the Midterm Watch on or off
  check                           checks.start_check: an ordinary /check; its result arrives in the chat as usual

Only a paired device reaches these (server.py), and only by a POST from the app's own origin.
"""

from uninotifier import exams_watch, notifier
from uninotifier.bot import checks, settings_flow
from uninotifier.web import auth

ENV_SWITCHES = tuple(name for name, _, _ in settings_flow.SWITCHES)
SWITCHES = ENV_SWITCHES + ("MIDTERM_WATCH",)
UNKNOWN = "That setting is not known."


def is_on(name: str) -> bool:
    return exams_watch.enabled() if name == "MIDTERM_WATCH" else settings_flow.is_on(name)


def state() -> dict:
    """The Settings screen: every switch, whether a check is running, the paired devices."""
    return {"switches": [{"name": name, "on": is_on(name)} for name in SWITCHES],
            "checking": checks.running(), "devices": auth.devices()}


def switch(name: str, on: bool) -> tuple[bool, str]:
    """Turn one switch on or off: (saved, what to say). It counts as saved when the switch now reads as asked —
    a switch that was saved with a warning (Auto Check-In without the portal login) is saved, and says why it
    may not act yet; one that was not saved says why not."""
    if name not in SWITCHES or not isinstance(on, bool):
        return False, UNKNOWN
    if name == "MIDTERM_WATCH":
        exams_watch.set_enabled(on)
        note = ""
    else:
        note = notifier.plain_text(settings_flow.switch(name, on)).removeprefix("⚠️").strip()
    return is_on(name) == on, note


def check_now() -> bool:
    """Start /check. False when one is already running."""
    return checks.start_check(None)
