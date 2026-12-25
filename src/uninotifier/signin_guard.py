"""
A password the university refused is not tried again and again. A mistyped or changed password, sent every few
minutes day and night, can lock the account. After LIMIT refusals in a row the unattended sign-ins stop, you are told
what to do, and one try is made every WAIT (a refusal shown by mistake heals itself). Saving .env (the setup, a new
password) lifts it at once. Only the count and the times are kept, never the password or anything made from it.
"""

import json
import logging
import time

from uninotifier import failsafe, fileio, paths

log = logging.getLogger("uninotifier")

FILE = paths.DATA / "signin_refused.json"
LIMIT = 3
WAIT = 6 * 3600
SITES = {"moodle": "your university e-mail (Moodle)", "portal": "the registration portal", "exams": "the exams site"}
FIX = ("On your PC, open UniNotifier (the desktop icon, or UniNotifier.bat in its folder) and choose "
       "\"I changed my university password\".")
# the exams site uses the portal's login and may not know every account: that is not a wrong password
EXAMS = ("If the rest of UniNotifier works, your password is fine and there is nothing to change: the exams site may "
         "not know your account. You can switch Midterm Watch off on the app's Grades screen.")


def advice(site: str) -> str:
    return EXAMS if site == "exams" else FIX


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _stamp() -> float:
    """When .env was last saved: a new password makes a new one."""
    try:
        return paths.ENV_FILE.stat().st_mtime
    except OSError:
        return 0.0


def _entry(site: str) -> dict:
    """The refusals of this .env's password; {} when there are none or .env was saved since."""
    entry = _load().get(site)
    return entry if isinstance(entry, dict) and entry.get("env") == _stamp() else {}


def blocked(site: str, now: float | None = None) -> bool:
    """True while an unattended sign-in to `site` must not be tried."""
    entry = _entry(site)
    now = time.time() if now is None else now
    return int(entry.get("count") or 0) >= LIMIT and now - float(entry.get("at") or 0) < WAIT


def refused(site: str, now: float | None = None) -> None:
    """`site` refused the saved password. Never raises."""
    now = time.time() if now is None else now
    count = int(_entry(site).get("count") or 0) + 1
    try:
        fileio.write_json_atomic(FILE, {**_load(), site: {"count": count, "at": now, "env": _stamp()}})
    except OSError:
        log.warning("Could not keep the refused sign-in in %s", FILE.name)
    log.warning("The password for %s was refused (%d in a row)", SITES[site], count)
    if count >= LIMIT:
        failsafe.report(f"signin:{site}", f"The password for {SITES[site]} was refused",
                        detail=f"I stopped trying, so your account is not locked. {advice(site)}", wait=False)


def accepted(site: str) -> None:
    """`site` took the saved password: forget the refusals, and say so when you were told of them. Never raises."""
    data = _load()
    if data.pop(site, None) is None:
        return
    try:
        fileio.write_json_atomic(FILE, data)
    except OSError:
        log.warning("Could not clear the refused sign-in in %s", FILE.name)
    failsafe.resolve(f"signin:{site}", f"✅ *Signed in again*: the password for {SITES[site]} works.", wait=False)
