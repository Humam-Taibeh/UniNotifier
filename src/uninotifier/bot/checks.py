"""
A manual check (the app's /api/check): the monitor runs at once, and so does everything else the bot watches.
What it finds is told in the app as usual; the Settings card shows "Checking now…" meanwhile.
"""

import logging
import subprocess
import sys
import threading

from uninotifier import envcheck
from uninotifier import failsafe
from uninotifier import gitsync
from uninotifier import paths

log = logging.getLogger("uninotifier")


MONITOR = paths.MONITOR_SCRIPT


CHECK_TIMEOUT = 15 * 60


_check_lock = threading.Lock()


def _read_timetable() -> None:
    """A manual check also reads the portal's timetable again (when automatic check-in is on): the way to tell the bot
    that your courses changed. It says so only if something changed."""
    try:
        from uninotifier import classtable
        from uninotifier.bot import portal_flow
        classtable.update(portal_flow._portal_lock, force=True)
    except Exception as e:
        log.exception("Reading the timetable failed")
        failsafe.bug("bot:classtable", "Reading your timetable from the portal is failing", e,
                     "Automatic check-in goes on with the codes in Moodle and schedule.json.")


PORTAL_WAIT = 5 * 60        # how long a manual check waits for a command of yours that is using the portal


def _step(area: str, headline: str, work) -> None:
    """One part of a manual check: a failure is reported and never stops the parts after it."""
    try:
        work()
    except Exception as e:
        log.exception("%s", headline)
        failsafe.bug(area, headline, e)


def _with_portal(work) -> None:
    """`work` while holding the portal lock (one portal session at a time); skipped when a command of
    yours has kept the portal for PORTAL_WAIT."""
    from uninotifier.bot import portal_flow
    if not portal_flow._portal_lock.acquire(timeout=PORTAL_WAIT):
        log.info("Manual check: the portal is in use — that part is left to its own schedule")
        return
    try:
        work()
    finally:
        portal_flow._portal_lock.release()


def _read_the_rest() -> None:
    """A manual check looks at everything the bot watches, now, whatever its own schedule says: the
    Cambridge One assignments, the Midterm marks, the timetable, the final grades, the tuition balance
    and registration. Each one speaks only when it has news; nothing new is sent when it has none."""
    from uninotifier import cambridge, exams_watch, finals, portal
    from uninotifier.bot import balance_flow, exams_flow, finals_flow, registration_watch_flow

    if cambridge.configured():
        _step("bot:check-cambridge", "Reading Cambridge One in a manual check failed",
              lambda: cambridge.tick(cambridge.Watcher()))
    if portal.credentials() is None:
        return
    if exams_watch.enabled():
        _step("bot:check-exams", "Reading the Midterm marks in a manual check failed", exams_flow.check_once)
    _step("bot:check-timetable", "Reading the timetable in a manual check failed", _read_timetable)

    def finals_part():
        from uninotifier.bot import portal_flow
        if not portal_flow._portal_lock.acquire(timeout=PORTAL_WAIT):
            return
        if finals.watching():
            finals_flow.run_finals_check(manual=True)          # you are here: it may ask a code; releases the lock
        else:
            portal_flow._portal_lock.release()
    _step("bot:check-finals", "Reading the final grades in a manual check failed", finals_part)
    _step("bot:check-balance", "Reading the balance in a manual check failed",
          lambda: _with_portal(balance_flow.check_once))
    _step("bot:check-registration", "Reading registration in a manual check failed",
          lambda: _with_portal(registration_watch_flow.watch_once))


def run_check() -> None:
    """Runs in a worker thread. Nothing is said at the end: what is new is told as it is found, and a part that fails
    reports itself (the monitor through failsafe, each part here through _step)."""
    if not _check_lock.acquire(blocking=False):
        return
    try:
        log.info("Manual check started")
        rest = threading.Thread(target=_step, args=("bot:check-rest", "A manual check could not look at everything", _read_the_rest),
                                name="check-rest", daemon=True)
        rest.start()
        try:
            # run_bounded: past the time limit the monitor AND what it started (Playwright's driver,
            # Chromium) are ended together — subprocess.run would end the monitor alone and then wait
            # on the browser holding its output open, so the check itself would never finish
            code = gitsync.run_bounded(
                [sys.executable, str(MONITOR)], CHECK_TIMEOUT, cwd=paths.ROOT,
                # you are right here: a Microsoft verification may be asked in the app now
                env=envcheck.child_env(UNINOTIFIER_MANUAL="1")).returncode
        except subprocess.TimeoutExpired:
            code = None
            failsafe.report("bot:check-timeout", "A manual check took too long and was stopped",
                            f"It ran for {CHECK_TIMEOUT // 60} minutes; the scheduled check carries on as usual.",
                            wait=False)
        rest.join(timeout=PORTAL_WAIT * 3)          # "Checking now…" lasts until every part has looked
        log.info("Manual check finished (exit %s)", code)
    except Exception as e:
        log.exception("Manual check failed")
        failsafe.bug("bot:check", "A manual check failed", e)
    finally:
        _check_lock.release()


def running() -> bool:
    """Whether a manual check is running."""
    return _check_lock.locked()


def start_check() -> bool:
    """A manual check, in the background. False when one is already running."""
    if _check_lock.locked():
        return False
    threading.Thread(target=run_check, name="check", daemon=True).start()
    return True
