"""
The bot: the always-on part of UniNotifier on this PC. It serves the app (web/server.py) and its phone notifications
(web/push.py), and runs every clock that watches for you, each in its own thread: lectures and reminders (every 20 s), Finals Watch, Midterm Watch, the balance, registration, attendance, the one-minute look at Moodle,
a new version, check-in, the timetable and Cambridge One. The main thread only says the bot is alive.
"""

import json
import logging
import threading
import time

from uninotifier import checkin
from uninotifier import classtable
from uninotifier import paths
from uninotifier import envcheck
from uninotifier import failsafe
from uninotifier import fileio
from uninotifier import healthcheck
from uninotifier import heartbeat
from uninotifier import lectures
from uninotifier import linkwatch
from uninotifier import notifier
from uninotifier import probe
from uninotifier import cambridge          # temporary (this semester): remove with its thread below
from uninotifier import reminders
from uninotifier import schedule
from uninotifier import selfheal
from uninotifier.web import push as web_push
from uninotifier.web import server as web_server
from uninotifier.bot import (attendance_flow, autoregister_flow, balance_flow, exams_flow, finals_flow, portal_flow,
                             registration_watch_flow, update_flow)

log = logging.getLogger("uninotifier")

ALIVE_BEAT = 20          # seconds between "alive" beats of the main thread (every job runs in its own thread)
DATA_FILE = paths.DATA / "saved_items.json"      # what the scheduled check tracks on Moodle (monitor/state.py)


def _load_state() -> dict:
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_item_done(cmid: str, done: bool) -> None:
    """Mirror a "Mark as done" from the app into saved_items.json, so the next look shows it at once (the next
    monitor run would read the same state back from the portal). The read and the write happen under the file's
    write lock, which the monitor's saves take too: the bot never writes back a copy older than the monitor's latest
    save (that would make the next check announce again what it had just announced). The app's Updates say so too
    (feed.set_done)."""
    from uninotifier import feed
    feed.set_done(cmid, done)                         # never raises; a busy feed only leaves the app's card stale
    try:
        with fileio.write_lock(DATA_FILE):
            state = _load_state()
            if not state:
                return        # unreadable right now: never write back an empty state
            for item in state.get("content", {}).values():
                if item.get("cmid") == cmid:
                    item["done"] = done
            fileio.write_json_atomic(DATA_FILE, state)
    except OSError:
        log.exception("Could not record completion of cm %s", cmid)


LECTURE_TICK = 20   # seconds between looks at the clock


def lecture_loop() -> None:
    """Lecture messages on the minute: an hour before and at the start (the meeting link, the course page). The
    scheduled monitor sends the same messages as a fallback when this bot is down; lectures.py makes sure each goes
    out once. Personal reminders the same way (reminders.py)."""
    while True:
        for name, job in (("lectures", lambda: lectures.send_due()),
                          ("reminders", lambda: reminders.send_due())):
            try:
                job()
            except Exception as e:
                log.exception("The %s ticker failed", name)
                failsafe.report(f"bot:ticker:{name}:{failsafe.signature(e)}", f"The bot's {name} clock is failing",
                                detail="Alerts of this kind may be late or missing until it is fixed.", exc=e, wait=False)
        heartbeat.beat("ticker")
        time.sleep(LECTURE_TICK)


PULSE_TICK = 60          # seconds between the pulse thread's looks
PING_EVERY = 300         # seconds between pings of the bot's healthchecks.io check


def pulse_loop() -> None:
    """Watches the phone's way in (linkwatch.py). Pings the bot's healthchecks.io check, but only while BOTH loops (alive, clock) have turned recently — so a
    hung bot stops pinging and you are alerted by healthchecks.io itself, even when the whole PC is off and nothing
    local can speak."""
    last_ping = 0.0
    while True:
        try:
            if heartbeat.fresh_in_memory() and time.time() - last_ping >= PING_EVERY:
                healthcheck.ping_bot()
                last_ping = time.time()
        except Exception:
            log.exception("Pulse thread failed")
        try:
            linkwatch.look()
        except Exception as e:
            log.exception("Watching the app's link failed")
            failsafe.bug("bot:link", "Watching the app's link is failing", e,
                         "You are not told if your phone cannot open the app until it is fixed.")
        time.sleep(PULSE_TICK)


def main() -> None:
    notifier.setup_logging(paths.LOGS / "bot.log")
    failsafe.install_excepthooks("bot")
    envcheck.require("bot")
    schedule.load_schedule()          # a broken schedule.json is reported now, not at the first lecture
    heartbeat.beat("poll")
    selfheal.resume()                             # started again: a pause for a stop on purpose is over
    threading.Thread(target=lecture_loop, name="lectures", daemon=True).start()
    threading.Thread(target=finals_flow.finals_loop, name="finals", daemon=True).start()
    exams_flow.start()                                     # tells you when a midterm mark appears on the exams site
    balance_flow.start()                                   # tells you when your tuition balance changes
    autoregister_flow.start()                              # registers your chosen schedule when armed (off by default)
    threading.Thread(target=registration_watch_flow.watch_loop, name="registration-watch", daemon=True).start()   # ... and when registration opens
    threading.Thread(target=attendance_flow.loop, name="attendance", daemon=True).start()   # "did you go today?"
    threading.Thread(target=pulse_loop, name="pulse", daemon=True).start()
    threading.Thread(target=probe.loop, name="probe", daemon=True).start()     # the one-minute look at Moodle
    threading.Thread(target=update_flow.loop, name="updates", daemon=True).start()   # a new version, once a day
    threading.Thread(target=checkin.loop, name="checkin", daemon=True).start()     # attendance check-in
    threading.Thread(target=classtable.loop, args=(portal_flow._portal_lock,), name="classtable",
                     daemon=True).start()                                       # the timetable, from the portal
    if cambridge.configured():          # Cambridge One assignments, until CAMBRIDGE_UNTIL or the class ends
        threading.Thread(target=cambridge.loop, name="cambridge", daemon=True).start()
    web = web_server.start()            # the app, on this PC and through its tunnel
    web_push.start()                    # ... and its phone notifications
    log.info("Bot started: the app, on this PC and through its tunnel")
    while True:
        alive_beat(web)
        time.sleep(ALIVE_BEAT)


def alive_beat(web) -> bool:
    """The main loop's pulse, given only while the app's server runs: the app is the one way in, so a server that
    stopped (its port taken, a crash) goes quiet, and self-heal restarts the bot (monitor/alerts.py: check_bot)."""
    if not web.is_alive():
        return False
    heartbeat.beat("poll")
    return True
