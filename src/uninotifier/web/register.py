"""
The app's Register page: your goal, a look at the portal, rehearsals, and the switch — all through the same code the
bot's registration helper uses (autoregister.py, regplanner.py), never a second copy of the rules.

  screen()   what the page shows: the goal, whether the helper is armed or running, the last look, the rehearsals
  act()      save | look | rehearse | arm | disarm | stop

Nothing here confirms a schedule. A look only reads the page; a rehearsal runs the helper against a made-up page
(regsim.py) and touches no real file and no portal. Only the bot, armed, ever changes the registration.
"""

import logging
import threading
import time
from datetime import datetime

from uninotifier import autoregister, failsafe, fileio, notifier, paths, portal, regsim
from uninotifier import regplanner as rp
from uninotifier import regsections as rs

log = logging.getLogger("uninotifier")

LOOK_FILE = paths.DATA / "register_look.json"
MAX_WANTS = 12
_state = {"looking": False}


def _goal_view(raw: dict) -> dict:
    """The goal as the page edits it: only the fields the page knows."""
    prefs = raw.get("prefs") if isinstance(raw.get("prefs"), dict) else {}
    hours = raw.get("hours") if isinstance(raw.get("hours"), list) and len(raw["hours"]) == 2 else [12, 18]
    return {"wants": [{"code": str(w.get("code") or ""), "name": str(w.get("name") or ""), "must": bool(w.get("must"))}
                      for w in raw.get("wants") or [] if isinstance(w, dict)],
            "hours": hours, "mode": raw.get("mode") or "fill", "substitutes": bool(raw.get("substitutes", False)),
            "until": str(raw.get("until") or ""),
            "prefs": {"earliest": str(prefs.get("earliest") or ""), "latest": str(prefs.get("latest") or ""),
                      "max_days": prefs.get("max_days") or None, "avoid_days": list(prefs.get("avoid_days") or []),
                      "prefer_days": list(prefs.get("prefer_days") or []), "compact": bool(prefs.get("compact", True))}}


def _look_view() -> dict | None:
    saved = autoregister._read(LOOK_FILE)
    if not saved:
        return None
    return {key: saved.get(key) for key in ("at", "state", "text", "options", "ideal", "missing", "notes", "courses")}


def _courses() -> list:
    """The courses the page offers to pick from: the study plan's open ones, then whatever the last look saw."""
    seen: dict = {}
    try:
        from uninotifier.web import data
        plan = data.registration_plan()
        for entry in plan.get("entries") or []:
            if entry.get("state") == "open":
                seen[entry["code"]] = {"code": entry["code"], "name": entry.get("name_en") or entry["name_ar"],
                                       "name_ar": entry["name_ar"], "hours": entry["hours"]}
    except Exception as e:                                  # a missing plan only means a shorter list
        log.info("Register page: the study plan could not be read (%s)", type(e).__name__)
    for item in autoregister._read(LOOK_FILE).get("catalog") or []:
        if isinstance(item, dict) and item.get("code") and item["code"] not in seen:
            seen[item["code"]] = {"code": item["code"], "name": item.get("name") or "", "name_ar": item.get("name") or "",
                                  "hours": item.get("hours")}
    return list(seen.values())


def screen() -> dict:
    from uninotifier.bot import portal_flow
    raw = autoregister._read(autoregister.GOAL_FILE)
    return {"goal": _goal_view(raw) if raw else None,
            "armed": autoregister.armed(raw), "flagged": bool(raw.get("armed")), "allowed": autoregister.enabled(),
            "run": autoregister._read(autoregister.STATE_FILE), "look": _look_view(), "looking": _state["looking"],
            "busy": portal_flow._portal_lock.locked(), "login": portal.credentials() is not None,
            "courses": _courses(), "scenarios": [{"id": k, "title": t, "about": a} for k, t, a in regsim.SCENARIOS],
            "days": list(rs.WEEK)}


def _clean_goal(request_goal) -> tuple:
    """(the goal as it will be stored, a problem): checked by the same rules the helper uses."""
    if not isinstance(request_goal, dict):
        return None, "Choose the courses you want first."
    wants = request_goal.get("wants")
    if not isinstance(wants, list) or not wants:
        return None, "Choose at least one course."
    if len(wants) > MAX_WANTS:
        return None, f"Choose at most {MAX_WANTS} courses."
    keep = {"wants": [{"code": str(w.get("code") or "")[:12], "name": str(w.get("name") or "")[:120], "must": bool(w.get("must"))}
                      for w in wants if isinstance(w, dict) and (w.get("code") or w.get("name"))],
            "hours": request_goal.get("hours"), "mode": request_goal.get("mode") or "fill",
            "substitutes": request_goal.get("substitutes") is True,
            "prefs": request_goal.get("prefs") if isinstance(request_goal.get("prefs"), dict) else {}}
    until = str(request_goal.get("until") or "").strip()
    if until:
        try:
            datetime.fromisoformat(until)
        except ValueError:
            return None, "The end time is not a date and time."
        keep["until"] = until
    prefs = keep["prefs"]
    for key in ("earliest", "latest"):
        if prefs.get(key):
            try:
                rs.parse_clock(prefs[key])
            except (ValueError, TypeError):
                return None, "Write times like 9:30."
    try:
        rp.goal_from_dict(keep)
    except (ValueError, TypeError, KeyError) as e:
        return None, f"The goal cannot be used: {e}"
    return keep, ""


def _save_goal(request: dict) -> tuple:
    if autoregister.armed():
        return None, "It is armed now: switch it off first, then change the goal."
    goal, problem = _clean_goal(request.get("goal"))
    if problem:
        return None, problem
    goal["armed"] = False
    fileio.write_json_atomic(autoregister.GOAL_FILE, goal)
    return screen(), ""


def _look_thread(goal: rp.Goal, lock) -> None:
    from uninotifier import regdriver
    result: dict = {"at": time.time()}
    try:
        with regdriver.Session(armed=False) as driver:
            outcome = autoregister.cycle(driver, goal, None)
        snapshot = outcome.snapshot
        result.update(state=outcome.kind, text=notifier.redact(outcome.text))
        if snapshot is not None:
            plan = snapshot.plan
            result.update(
                options=[{"summary": rp.describe(s), "grid": rp.grid(s)} for s in plan.schedules],
                ideal=({"summary": rp.describe(plan.ideal), "grid": rp.grid(plan.ideal)}
                       if plan.ideal is not None and (plan.best is None or plan.ideal.signature() != plan.best.signature()) else None),
                missing=[{"want": m.want, "reason": m.reason} for m in plan.missing],
                notes=[notifier.redact(n) for n in snapshot.notes],
                courses=[{"code": o.code, "name": o.name, "hours": o.hours, "allowed": o.allowed} for o in snapshot.offers],
                catalog=regsim.catalog_to_dict([o for o in snapshot.offers if o.activities]))
    except Exception as e:
        log.exception("Register page: the look at the portal failed")
        failsafe.bug("bot:register-look", "The registration look failed", e, "Try the look again; nothing was changed.")
        result.update(state="error", text=notifier.redact(f"The look failed: {type(e).__name__}"))
    finally:
        try:
            fileio.write_json_atomic(LOOK_FILE, result)
        finally:
            _state["looking"] = False
            lock.release()


def _look() -> tuple:
    from uninotifier.bot import portal_flow
    if autoregister.armed():
        return None, "The helper is armed: it looks at the portal itself."
    if portal.credentials() is None:
        return None, "The portal user name and password are not set."
    try:
        goal, _ = autoregister.load_goal()
    except autoregister.GoalError as e:
        return None, f"Save your goal first ({e})."
    if not portal_flow._portal_lock.acquire(blocking=False):
        return None, "The portal is busy with another look: try again in a minute."
    _state["looking"] = True
    try:
        threading.Thread(target=_look_thread, args=(goal, portal_flow._portal_lock), name="register-look", daemon=True).start()
    except Exception:
        _state["looking"] = False
        portal_flow._portal_lock.release()
        raise
    return screen(), ""


def _rehearse(request: dict) -> tuple:
    from uninotifier.bot import portal_flow
    if autoregister.armed() or portal_flow._portal_lock.locked():
        return None, "Not while the helper is armed or the portal is being read: try again in a minute."
    goal = request.get("goal")
    if goal is None:
        goal = autoregister._read(autoregister.GOAL_FILE)
    cleaned, problem = _clean_goal(goal)
    if problem:
        return None, problem
    catalog = None
    if request.get("real") is True:
        catalog = autoregister._read(LOOK_FILE).get("catalog") or None
        if not catalog:
            return None, "There is no look at the portal yet: press Look first."
    try:
        return regsim.rehearse(cleaned, str(request.get("scenario") or ""), catalog), ""
    except ValueError as e:
        return None, str(e)


def _arm(on: bool) -> tuple:
    raw = autoregister._read(autoregister.GOAL_FILE)
    if not on:
        raw["armed"] = False
        if raw:
            fileio.write_json_atomic(autoregister.GOAL_FILE, raw)
        return screen(), ""
    try:
        autoregister.load_goal()
    except autoregister.GoalError as e:
        return None, f"Save your goal first ({e})."
    if portal.credentials() is None:
        return None, "The portal user name and password are not set."
    if not autoregister.enabled():
        from uninotifier import setup
        from uninotifier.bot import settings_flow
        try:
            with settings_flow._write_lock:
                setup.write_env({"AUTO_REGISTER": "true"})
        except (setup.SetupError, OSError):
            return None, "The settings file could not be saved: nothing was changed."
        import os
        os.environ["AUTO_REGISTER"] = "true"
        log.info("Settings: AUTO_REGISTER turned on")
    autoregister.STOP_FILE.unlink(missing_ok=True)
    raw["armed"] = True
    fileio.write_json_atomic(autoregister.GOAL_FILE, raw)
    log.info("Register page: the helper was armed")
    return screen(), ""


def act(request: dict) -> tuple:
    """(answer, problem)"""
    action = request.get("action")
    if action == "save":
        return _save_goal(request)
    if action == "look":
        return _look()
    if action == "rehearse":
        return _rehearse(request)
    if action == "arm":
        return _arm(True)
    if action == "disarm":
        return _arm(False)
    if action == "stop":
        autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
        _arm(False)
        return screen(), ""
    return None, "Unknown action."
