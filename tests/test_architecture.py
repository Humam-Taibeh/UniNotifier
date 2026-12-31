"""The whole suite, offline: no Moodle, no portal, no push service, nothing of yours read or written.

Run:  .venv\\Scripts\\python tests\\test_architecture.py

The tests live beside this file, one file per topic (TOPICS); support.py holds what they share. Every
function named test_* in a topic file is run, in the file's order — there is no list to forget a
test in.
"""

import importlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import GUARD_HITS, _REMINDER_TMP, _package, heartbeat      # noqa: E402 - sets the throw-away home up first

TOPICS = ("test_cambridge",
          "test_security_and_privacy",
          "test_project",
          "test_reliability",
          "test_backup",
          "test_bot",
          "test_lectures_and_schedule",
          "test_tasks_and_reminders",
          "test_grades_and_gpa",
          "test_portal",
          "test_portal_sign_in",
          "test_registrar",
          "test_register_choices",
          "test_register_parts",
          "test_archive",
          "test_moodle_reading",
          "test_web",
          "test_web_review",
          "test_profile",
          "test_updates",
          "test_phone")


def collect() -> list:
    """Every test of every topic file, in order."""
    found = []
    for topic in TOPICS:
        module = importlib.import_module(topic)
        found += [fn for name, fn in vars(module).items()
                  if name.startswith("test_") and callable(fn) and fn.__module__ == topic]
    return found


if __name__ == "__main__":
    _HEARTBEAT = heartbeat.FILE
    for fn in collect():
        _bot = _package("uninotifier.bot")
        _bot.MONITOR = _REMINDER_TMP / "never-run-the-real-monitor.py"     # Check now in a test must not start a real check
        shutil.rmtree(_bot.CACHE_DIR, ignore_errors=True)    # a portal answer saved by one test is not the next one's
        importlib.import_module("uninotifier.portal").drop_session()   # ... nor its portal session
        _HEARTBEAT.unlink(missing_ok=True)   # a bot pulse left by one test would look like a dead bot to the next one's check
        fn()
        if GUARD_HITS:                     # caught even when the code under test swallowed the refusal
            raise SystemExit(f"FAIL {fn.__name__} tried to reach the outside world: {GUARD_HITS}")
        print("ok", fn.__name__)
