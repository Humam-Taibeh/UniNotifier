"""
The registration portal for the app: one request at a time (_portal_lock), the verification code typed in the app
(the phone is told when one is asked for), and the answers the app shows — your transcript and balance, kept in
data/portal_cache, which also sync the Grade Needed base, this term's retakes and published grades. The app's Record
reads them again when you ask (start_record_read); the registration watch's news goes to the app.
"""

import json
import logging
import queue
import re
import threading
import time
from dataclasses import fields
from pathlib import Path

from uninotifier import balance_watch
from uninotifier import failsafe
from uninotifier import fileio
from uninotifier import finals
from uninotifier import gpa
from uninotifier import maintenance
from uninotifier import notifier
from uninotifier import paths
from uninotifier import portal

log = logging.getLogger("uninotifier")


_portal_lock = threading.Lock()


_portal_code: queue.Queue | None = None        # set while a portal sign-in waits for its code


PORTAL_TITLES = {"grades": ("🎓", "Grades"), "transcript": ("📜", "Transcript"),
                 "balance": ("💰", "Tuition Balance")}


PORTAL_WAIT_FOR_CODE = 5 * 60


CODE_TEXT_RE = re.compile(r"(?=[A-Za-z]*\d)[A-Za-z0-9]{3,10}")   # has a digit: ordinary words are not codes


_code_wait: dict = {}                          # while YOUR sign-in waits: since, until, rejected (the app shows it)


def submit_code(text) -> bool:
    """A verification code for the sign-in waiting for one, typed in the app: a short text with a digit ("481516",
    "481 516"). False when nothing waits or it is no code. It is handed over, never kept or logged."""
    if not isinstance(text, str) or len(text) > 14:
        return False
    code = re.sub(r"[\s-]", "", text)
    waiting = _portal_code
    if waiting is None or not CODE_TEXT_RE.fullmatch(code):
        return False
    waiting.put(code)
    return True


def code_waiting() -> dict | None:
    """Your own sign-in waiting for its code ({since, until, rejected}), for the app."""
    snapshot = dict(_code_wait)                       # copied first: the wait may end between two looks
    return snapshot if snapshot and _portal_code is not None else None


def _tell_the_app() -> None:
    """A phone notification: the portal needs your code (never fails the sign-in)."""
    try:
        from uninotifier.web import push
        if push.devices():
            threading.Thread(target=push.send_all, args=(json.dumps({
                "title": "🔐 The portal needs your code", "body": "Open the app and type the code it sent you.",
                "url": "/#code", "tag": "portal-code"}).encode("utf-8"), True), name="push-code", daemon=True).start()
    except Exception as e:
        failsafe.bug("bot:push-code", "The phone could not be told about the portal code", e,
                     "The app still asks for it when you open it.")


def ask_portal_code(attempt: int, rejected: bool) -> str | None:
    """Called from the portal worker thread: the app asks you for the code (your phone is told), and this waits for
    it, up to PORTAL_WAIT_FOR_CODE."""
    global _portal_code
    answers: queue.Queue = queue.Queue()
    _portal_code = answers
    _code_wait.update(since=time.time(), until=time.time() + PORTAL_WAIT_FOR_CODE, rejected=rejected)
    _tell_the_app()
    try:
        return answers.get(timeout=PORTAL_WAIT_FOR_CODE)
    except queue.Empty:
        return None
    finally:
        _portal_code = None
        _code_wait.clear()


def apply_syncs(result: portal.Result) -> None:
    """Under the hood of a fresh read: the Grade Needed base, this term's retakes, published grades."""
    if result.section == "transcript" and result.found:
        f = result.figures
        if "base_cgpa" in f and "base_hours" in f:
            sync_base(f["base_cgpa"], f["base_hours"])
        if "retakes" in result.data:              # only a record that was read: never clear on a failed parse
            sync_retakes(result.data["retakes"])
    if result.section == "balance" and result.found and result.figures.get("balance") is not None:
        balance_watch.observe(result.figures["balance"])      # what you read yourself is not news later
    if result.section == "grades":
        lock_grades({r["code"]: r["mark"] for r in result.data.get("results", []) if r.get("mark") is not None})


# ---------------------------------------------------------------- the answers the app shows
#
# Transcript and Balance, as last read: the app's Record, Degree plan and Grade Needed show this copy, with how old
# it is. The balance watch keeps the balance new; the transcript is read again when you ask (start_record_read).

SWR_SECTIONS = ("transcript", "balance")
CACHE_DIR = paths.DATA / "portal_cache"


def _cache_files(section: str) -> tuple[Path, Path]:
    return CACHE_DIR / f"{section}.json", CACHE_DIR / f"ZUJ Portal - {PORTAL_TITLES[section][1]}.png"


def _content(result: portal.Result) -> str:
    """What the answer says (not the screenshot's pixels): equal = nothing changed."""
    return json.dumps({f.name: getattr(result, f.name) for f in fields(result) if f.name != "png"},
                      ensure_ascii=False, sort_keys=True, default=str)


def save_cached(result: portal.Result) -> None:
    if result.section not in SWR_SECTIONS or not result.found or not result.png:
        return
    meta, png = _cache_files(result.section)
    try:
        CACHE_DIR.mkdir(exist_ok=True)
        png.write_bytes(result.png)
        fileio.write_json_atomic(meta, {"at": time.time(), "result": json.loads(_content(result))})
    except OSError as e:
        log.warning("Portal: could not keep the %s answer (%s)", result.section, e)


def load_cached(section: str) -> tuple[portal.Result, float] | None:
    if section not in SWR_SECTIONS:
        return None
    meta, png = _cache_files(section)
    try:
        saved = json.loads(meta.read_text(encoding="utf-8"))
        known = {f.name for f in fields(portal.Result)} - {"png"}      # a copy kept by an older version may hold more
        result = portal.Result(**{k: v for k, v in saved["result"].items() if k in known}, png=png.read_bytes())
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if section == "transcript" and isinstance(result.data, dict) and result.data.get("semesters"):
        from uninotifier.portal_pages import split_ahead
        whole = [s for s in list(result.data.get("ahead") or []) + list(result.data["semesters"]) if isinstance(s, dict)]
        result.data["semesters"], ahead = split_ahead(whole)          # as of today, not as of the read
        result.data.pop("ahead", None)
        if ahead:
            result.data["ahead"] = ahead
    return result, float(saved["at"])


# ---------------------------------------------------------------- Record → Read from the portal
#
# One read of your transcript and balance, in the background, while the app shows it is reading (record_reading). A
# code the portal asks for is typed in the app. When it ends, the app shows the new copy, or why it could not.

_record_read: dict = {}                     # {"since"} while reading; {"done", "error"} after (the app shows it)


def record_reading() -> dict:
    """The last Read from the portal, for the app: {} (none yet), {"since"} while it runs, {"done", "error"} after."""
    return dict(_record_read)


def _read_record() -> None:
    """Worker thread: the read itself. The caller holds _portal_lock; it is released here."""
    error = ""
    try:
        try:
            results = portal.fetch_many(list(SWR_SECTIONS), ask_portal_code)
        except maintenance.PortalUnavailable as e:
            error = notifier.redact(e.detail or str(e))
        except portal.PortalError as e:
            error = notifier.redact(str(e))
        else:
            for result in results.values():
                apply_syncs(result)
                save_cached(result)
            if not any(r.found for r in results.values()):
                error = "the portal's pages were not found"
            else:
                _read_timetable()
    except Exception as e:
        log.exception("Reading the record failed")
        failsafe.bug("bot:record-read", "Reading your transcript and balance failed", e,
                     "The app shows the copy read before until it is fixed.")
        error = "the portal could not be read"
    finally:
        _record_read.clear()
        _record_read.update(done=time.time(), error=error)
        _portal_lock.release()
    log.info("Record: transcript and balance %s", f"not read ({error})" if error else "read")


def _read_timetable() -> None:
    """Read from the portal also reads your timetable again (classtable.py), with the sign-in just made: the way to
    tell the bot your courses changed. The app is told only when something changed. The caller holds _portal_lock."""
    try:
        from uninotifier import classtable
        classtable.update(force=True)
    except Exception as e:
        log.exception("Reading the timetable failed")
        failsafe.bug("bot:classtable", "Reading your timetable from the portal is failing", e,
                     "Automatic check-in goes on with the codes in Moodle and schedule.json.")


def start_record_read() -> tuple[bool, str]:
    """Record → Read from the portal: (started?, why not)."""
    if portal.credentials() is None:
        return False, "Reading your record needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env)."
    if not _portal_lock.acquire(blocking=False):
        return False, "A portal request is already running — try again in a minute."
    try:
        _record_read.clear()
        _record_read.update(since=time.time())
        threading.Thread(target=_read_record, name="record-read", daemon=True).start()
    except BaseException:
        _record_read.clear()
        _portal_lock.release()          # never left held: every portal feature would wait for it
        raise
    return True, ""


def sync_base(cgpa: float, hours: float) -> None:
    """The portal's record (before this term) becomes the Grade Needed base."""
    try:
        if gpa.set_base(cgpa, hours, "portal"):
            log.info("CGPA base synced from the portal: %.2f over %g hours", cgpa, hours)
    except Exception as e:
        log.exception("Could not sync the CGPA base")
        failsafe.bug("bot:sync-base", "The CGPA base could not be updated from the transcript", e,
                     "Grade Needed works from the previous base until it is fixed.")


def sync_retakes(old_by_code: dict[str, float]) -> None:
    """Retaken courses (from the portal record) become retakes in Grade Needed."""
    try:
        changed = gpa.sync_retakes({finals.display_name(code, code): old for code, old in old_by_code.items()})
        if changed:
            log.info("Retakes synced from the portal: %s", ", ".join(changed))
    except Exception as e:
        log.exception("Could not sync the retakes")
        failsafe.bug("bot:sync-retakes", "This term's retakes could not be updated from the transcript", e)


def lock_grades(marks_by_code: dict[str, float]) -> None:
    """Official marks from the portal become locked grades in Grade Needed."""
    try:
        changed = gpa.record_portal_grades({finals.display_name(code, code): mark
                                            for code, mark in marks_by_code.items()})
        if changed:
            log.info("Locked portal grades for: %s", ", ".join(changed))
    except Exception as e:
        log.exception("Could not lock the portal grades")
        failsafe.bug("bot:lock-grades", "Published grades could not be locked into Grade Needed", e)


def send_unavailable(error: maintenance.PortalUnavailable, follow_up: str) -> None:
    """A failed portal sign-in, told in the app with the screenshot of what the portal shows."""
    notifier.send_message(maintenance.alert_text(error, follow_up), error.png)


def send_registration_answer(result: portal.Result) -> None:
    """The registration watch found the portal's registration page open: told once, with the screenshot."""
    text = ("🚨 *Registration is open!*\n\nThe portal's registration page no longer says it is closed. "
            "Open Register for me in the app, or the portal itself.")
    if notifier.send_message(text, result.png):
        from uninotifier import feed
        feed.record("other", text, portal.LOGIN_URL)    # kept with the portal's link, and the phone told now
