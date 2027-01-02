"""
Finals Watch in the bot: the automatic checks (all year unless switched off), and the one a manual check runs. Each
grade it finds is told in the app (and on your phone).
"""

import logging
import time

from uninotifier import failsafe
from uninotifier import finals
from uninotifier import maintenance
from uninotifier import notifier
from uninotifier import portal
from uninotifier.bot import portal_flow
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")


# ------------------------------------------------------------ finals season

FINALS_TICK = 60                      # seconds between looks at whether a check is due


def send_finals(messages: list[dict]) -> None:
    from uninotifier import feed
    for m in messages:
        if notifier.send_message(m["text"]):
            feed.record("grade", m["text"])                  # a grade: kept as one, and the phone told now; never raises


def auto_ask_code(attempt: int, rejected: bool) -> str | None:
    """An unattended check never waits for an answer; it says, now and then, that the portal wants a code and how to
    give it: a read you start yourself asks for it, and the sign-in it makes is kept for the next checks."""
    if finals.note_code_asked():
        notifier.send_message("*Finals Watch needs a verification code*\n\nThe portal asked for one. Press Read from the "
                              "portal in the app (Transcript & balance) and type the code when it asks.")
    return None


def run_finals_check(manual: bool) -> None:
    """One reading of the portal for the finals watcher. The caller holds _portal_lock; it is released here. A check
    you started tells you in the app when the portal could not be read; an automatic one only now and then."""
    try:
        started = time.time()
        state = finals.load()
        ask = portal_flow.ask_portal_code if manual else auto_ask_code
        unavailable = None
        try:
            messages, state = finals.check(lambda sections: portal.fetch_many(sections, ask, unattended=not manual), state)
        except portal.PortalBusy as e:                      # its own check stepped back for your sign-in: nothing to tell
            log.info("Finals Watch: %s", e)
            state["last_check"] = time.time()
            finals.save_reading(state, started)
            return
        except maintenance.PortalUnavailable as e:
            problem, unavailable = e.detail, e
        except portal.PortalError as e:
            problem = notifier.redact(str(e))
        except Exception:
            log.exception("Finals check failed")
            problem = "the portal couldn't be read — see data/logs/bot.log"
        else:
            problem = None
        if problem:
            state["last_check"] = time.time()               # try again after the interval
            state["failing_since"] = state["failing_since"] or state["last_check"]
            if manual or finals.failure_due(state):
                state["failure_notice"] = time.time()
                if unavailable:
                    portal_flow.send_unavailable(unavailable, "Finals Watch tries again at its next check.")
                else:
                    notifier.send_message(f"*Finals Watch couldn't read the portal*\n\n{escape_md(problem)}")
            finals.save_reading(state, started)          # never undoes a switch or a notice made meanwhile
            return
        unpublished = {c["code"]: None for c in state.get("courses") or [] if c.get("mark") is None}
        if unpublished:                                      # a retake starts clean of the mark it failed with
            portal_flow.lock_grades(unpublished)
        portal_flow.lock_grades(state.get("seen", {}))
        if state.get("base") and state["base"][0] is not None:
            portal_flow.sync_base(*state["base"])
        if state.get("retakes") is not None:
            portal_flow.sync_retakes(state["retakes"])
        send_finals(messages)
    except Exception as e:
        log.exception("Finals check crashed")
        failsafe.bug("bot:finals", "A Finals Watch check crashed", e)
    finally:
        portal_flow._portal_lock.release()


def finals_loop() -> None:
    """Look for final marks on the portal every few minutes, once the portal login is set (see finals.py)."""
    while True:
        try:
            if portal.credentials() is not None and finals.due() and portal_flow._portal_lock.acquire(blocking=False):
                run_finals_check(manual=False)
        except Exception as e:
            log.exception("Finals ticker failed")
            failsafe.bug("bot:finals-clock", "The Finals Watch clock is failing", e,
                         "Automatic grade checks may not run until it is fixed.")
        time.sleep(FINALS_TICK)
