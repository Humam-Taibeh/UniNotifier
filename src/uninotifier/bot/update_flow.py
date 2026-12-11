"""
New versions (updates.py): the daily look, told in the app, and Update now, pressed in the app's Settings.
"""

import logging
import os
import threading
import time

from uninotifier import failsafe
from uninotifier import notifier
from uninotifier import selfheal
from uninotifier import updates

log = logging.getLogger("uninotifier")

_busy = threading.Lock()
VERSION = updates.head()            # the version this bot started on (the files on disk change before it restarts)


_restarting = threading.Event()     # installed: the bot is about to restart on it


def running() -> bool:
    """An update is being installed now, or the bot is restarting on it (the web app waits for that)."""
    return _busy.locked() or _restarting.is_set()


RESTART_WAIT = 2                    # seconds for the app's last answers to leave before the bot restarts


def _send(text: str) -> bool:
    """Told in the app (and on the phone at once): a new version, or why one was not installed."""
    if not notifier.send_message(text):
        return False
    from uninotifier import feed
    feed.record("other", text)
    return True


def loop() -> None:
    """Once a day (the first time a little after the bot starts): is there a new version?"""
    time.sleep(updates.FIRST_CHECK_AFTER)
    while True:
        try:
            if updates.due():
                updates.check(_send)
        except Exception as e:
            log.exception("The update check failed")
            failsafe.bug("bot:update-check", "The check for a new version failed", e,
                         "Nothing else is affected; `git pull` still updates by hand.")
        time.sleep(3600)


def restart() -> None:
    """End this process; its scheduled task starts the bot again on the new code a few seconds later
    (selfheal.start_after_exit). If that could not be arranged, the bot stays up on the old code in
    memory and says so — never a bot that is simply gone."""
    if not selfheal.start_after_exit():
        _send("⚠️ *The new version is installed, but the bot couldn't restart itself* — restart it (or the PC) to "
              "start using it.")
        return
    time.sleep(RESTART_WAIT)
    log.info("Update: restarting the bot")
    os._exit(0)


def run_update() -> None:
    """Installs the version the app showed. Nothing is said when it works: the app reloads on the new version. When it
    was not installed, Updates says why (the app's Settings sends you there)."""
    try:
        done = updates.apply(expected=updates.offered())
    except updates.UpdateError as e:
        _send(f"⚠️ *Not updated* — {e}.")
        return
    except Exception as e:
        log.exception("The update failed")
        failsafe.bug("bot:update", "Update now failed", e, "Update by hand with `git pull`, then restart the bot.")
        return
    finally:
        _busy.release()
    if done.startswith("Already"):
        _send(f"✅ {done}")
        return
    log.info("Update: %s", done)
    _restarting.set()
    try:
        restart()
    finally:
        _restarting.clear()                     # reached only when the restart could not be arranged


def start() -> bool:
    """Update now, pressed in the app's Settings: one update at a time (False when one is running already)."""
    if not _busy.acquire(blocking=False):
        return False
    threading.Thread(target=run_update, name="update", daemon=True).start()
    return True
