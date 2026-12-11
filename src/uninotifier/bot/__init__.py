"""
UniNotifier's always-on bot: the app's server and its phone notifications, and every clock that watches for you
(lectures, reminders, Finals Watch, Midterm Watch, the balance, registration, attendance, Moodle, check-in, the
timetable). A process of its own beside the scheduled monitor.py; a "fresh check" from the app simply launches
monitor.py as a subprocess (monitor.py holds a run lock, so a manual check can never overlap a scheduled one).

Run:  .venv\\Scripts\\pythonw.exe bot.py        (no console window)
"""

from uninotifier.bot.app import main

__all__ = ["main"]
