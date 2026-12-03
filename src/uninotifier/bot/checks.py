"""
A manual check (/check runs the monitor and reports what it found) and the
Microsoft verification code typed in reply.
"""

import logging
import os
import re
import subprocess
import sys
import threading

from uninotifier import failsafe
from uninotifier import gitsync
from uninotifier import media
from uninotifier import mfa
from uninotifier import paths
from uninotifier.bot import chat
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")


MONITOR = paths.MONITOR_SCRIPT


MONITOR_LOCK = paths.DATA / "monitor.lock"


EXIT_BUSY = 3            # monitor.py's "another run holds the lock"


CHECK_TIMEOUT = 15 * 60


_check_lock = threading.Lock()


def _read_timetable() -> None:
    """A manual check also reads the portal's timetable again (when automatic check-in is on):
    the way to tell the bot that your courses changed. It says so only if something changed."""
    try:
        from uninotifier import classtable
        from uninotifier.bot import portal_flow
        classtable.update(chat.BOT_TOKEN, chat.CHAT_ID, portal_flow._portal_lock, force=True)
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
        if finals.active():
            finals_flow.run_finals_check(manual=False)         # releases the lock itself
        else:
            portal_flow._portal_lock.release()
    _step("bot:check-finals", "Reading the final grades in a manual check failed", finals_part)
    _step("bot:check-balance", "Reading the balance in a manual check failed",
          lambda: _with_portal(balance_flow.check_once))
    _step("bot:check-registration", "Reading registration in a manual check failed",
          lambda: _with_portal(registration_watch_flow.watch_once))


def summary_text(code: int) -> str:
    run = chat.load_last_run()
    if code == EXIT_BUSY:
        return "⏳ *Another check is already running* — try again in a few minutes."
    if code == 0 and run.get("maintenance"):
        return ("🛠️ *The e-learning portal is under maintenance* — the screenshot is above; "
                "checks carry on automatically.")
    if code != 0 or not run.get("ok"):
        return "❌ *Check Failed* — see `data/logs/monitor.log` for the reason."
    lines = [
        "✅ *Check Complete*", "",
        f'📚 *Courses:* {run.get("courses", 0)}   📦 *Items:* {run.get("items", 0)}',
        f'🆕 *New:* {len(run.get("new_items", [])) + run.get("new_courses", 0)}   '
        f'🔄 *Updated files:* {run.get("updated_files", 0)}',
        f'📢 *New posts:* {run.get("new_posts", 0)}   ✏️ *Edited:* {run.get("edited", 0)}',
        f'⏳ *Pending tasks:* {run.get("pending", 0)}',
    ]
    if run.get("seconds") is not None:
        lines.append(f'⏱️ *Took:* {run["seconds"]:g} s')
    for it in run.get("new_items", [])[:8]:
        emoji = media.CONTENT_TYPE_LABELS.get(it["type"], ("📎", ""))[0]
        lines.append(f'   {emoji} {escape_md(it["name"])} — {escape_md(it["course"])}')
    if len(run.get("new_items", [])) > 8:
        lines.append(f'   … +{len(run["new_items"]) - 8}')
    if not run.get("new_items") and not run.get("new_courses"):
        lines.append("\nNothing new 👌")
    return "\n".join(lines)


# ------------------------------------------------------------------ check

@chat.with_action("typing")
def run_check(message_id: int | None) -> None:
    """Runs in a worker thread: the polling loop stays responsive meanwhile."""
    if not _check_lock.acquire(blocking=False):
        return
    try:
        wait_text, rows = "🔄 *Checking the portal…*\nThis may take a minute or more.", []
        if message_id is None:
            sent = chat.send_view(wait_text, rows)
            message_id = sent["message_id"] if isinstance(sent, dict) else None
        else:
            chat.edit_view(message_id, wait_text, rows)

        log.info("Manual check started")
        rest = threading.Thread(target=_step, args=("bot:check-rest", "A manual check could not look at everything", _read_the_rest),
                                name="check-rest", daemon=True)
        rest.start()
        try:
            # run_bounded: past the time limit the monitor AND what it started (Playwright's driver,
            # Chromium) are ended together — subprocess.run would end the monitor alone and then wait
            # on the browser holding its output open, so /check itself would never finish
            code = gitsync.run_bounded(
                [sys.executable, str(MONITOR)], CHECK_TIMEOUT, cwd=paths.ROOT,
                # the user is right here: a Microsoft verification may be relayed now
                env={**os.environ, "UNINOTIFIER_MANUAL": "1"}).returncode
        except subprocess.TimeoutExpired:
            code = 1
        rest.join(timeout=PORTAL_WAIT * 3)          # "Check Complete" is said when every part has looked
        log.info("Manual check finished (exit %s)", code)

        result = (summary_text(code), [[{"text": "⏳ Tasks & Reminders", "callback_data": "tasks"}], chat.BACK_ROW])
        if message_id:
            chat.edit_view(message_id, *result)
        else:
            chat.send_view(*result)
    except Exception as e:
        log.exception("Manual check failed")
        failsafe.bug("bot:check", "/check failed", e)
        try:                                       # never leave "Checking the portal…" on screen
            failed = ("❌ *Check Failed* — something went wrong; it has been reported.", [chat.BACK_ROW])
            chat.edit_view(message_id, *failed) if message_id else chat.send_view(*failed)
        except Exception:
            log.exception("Could not show that the check failed")
    finally:
        _check_lock.release()


def running() -> bool:
    """Whether a /check is running now."""
    return _check_lock.locked()


def start_check(message_id: int | None) -> bool:
    if _check_lock.locked():
        return False
    threading.Thread(target=run_check, args=(message_id,), daemon=True).start()
    return True


# -------------------------------------------------------------- dispatching

CODE_RE = re.compile(r"\d{4,8}")


def handle_mfa_code(text: str) -> bool:
    """A reply with just a verification code, while the monitor waits for
    one, is handed over to it. Returns True when the text was consumed."""
    digits = re.sub(r"[\s-]", "", text)
    req = mfa.read_request()
    if not (req and req.get("expects") == "code" and CODE_RE.fullmatch(digits)):
        return False
    mfa.answer_request(code=digits)
    chat.send_view("🔑 *Code received* — entering it on the Microsoft sign-in page…", [])
    return True
