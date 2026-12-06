"""
The registration helper in the bot (autoregister.py has the rules and what it does). Off unless AUTO_REGISTER=true in .env
AND data/register_goal.json says "armed": true — then, within a minute, it starts, holding the portal lock so no other
look signs in meanwhile (one account, one session), and runs until it is done, out of time, or keeps failing. When it
ends it disarms the goal, so a finished or failed run never starts again by itself; you arm it again to try again.
Everything it does is told to you in the app (and your chat) — what it registered, what it could not, and why.
"""

import logging
import threading
import time

from uninotifier import autoregister, failsafe, fileio, notifier, portal
from uninotifier.bot import chat, portal_flow

log = logging.getLogger("uninotifier")

TICK = 60


def _tell(text: str) -> None:
    """To you: the app's feed and the chat, as a code block so the week's table keeps its shape."""
    from uninotifier import feed
    body = "```\n" + notifier.redact(text).replace("```", "'''") + "\n```"
    try:
        notifier.send_long_message(chat.BOT_TOKEN, chat.CHAT_ID, body)
    finally:
        feed.record("other", body)


def run_armed() -> str:
    """One armed run, start to end. Returns why it ended."""
    from uninotifier import regdriver
    goal, raw = autoregister.load_goal()
    creds = portal.credentials()
    if creds is None:
        raise autoregister.GoalError("the portal user name and password are not set in .env")
    autoregister.STOP_FILE.unlink(missing_ok=True)            # a stop asked for an earlier run is not for this one
    autoregister.APPROVAL_FILE.unlink(missing_ok=True)        # nor is a yes given to an earlier one
    try:
        with regdriver.Session(armed=True) as driver:
            return autoregister.run(driver, goal, raw, creds[1], _tell, still_armed=autoregister.armed)
    finally:
        disarm()
        autoregister.STOP_FILE.unlink(missing_ok=True)
        autoregister.APPROVAL_FILE.unlink(missing_ok=True)


def disarm() -> None:
    raw = autoregister._read(autoregister.GOAL_FILE)
    if raw.get("armed"):
        raw["armed"] = False
        fileio.write_json_atomic(autoregister.GOAL_FILE, raw)


def loop() -> None:
    while True:
        try:
            if autoregister.armed() and portal.credentials() is not None:
                with portal_flow._portal_lock:
                    if autoregister.armed():
                        log.info("Registration helper: started")
                        log.info("Registration helper: ended (%s)", run_armed())
        except autoregister.GoalError as e:
            disarm()
            _tell(f"Auto-register: it did not start: {e}.")
        except Exception as e:
            log.exception("The registration helper failed")
            disarm()
            failsafe.bug("bot:registration-helper", "The registration helper failed", e,
                         "It was switched off. Nothing unconfirmed was kept; check the schedule in the portal.")
        time.sleep(TICK)


def start() -> None:
    threading.Thread(target=loop, name="registration-helper", daemon=True).start()
