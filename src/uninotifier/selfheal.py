"""
Self-healing for the always-on bot. When a scheduled check finds the bot's
heartbeat stale (heartbeat.py), it does what you would do by hand: end the stuck
process (only if it really is this project's bot.py — a recycled process id must
never cost an innocent program its life) and start the "UniNotifier_BotListener"
task again. It starts the task; it never edits its definition.

Policy (monitor/alerts.py: check_bot): at most MAX_ATTEMPTS restarts per outage,
spaced RETRY_AFTER apart, then a plain "isn't responding" alert to a human.

code_problem() is the other half: a broken edit to a project file does not stop the bot
that is running — it stops the NEXT start (after Windows restarts, or a restart here), when
every attempt dies on the same line, silently (pythonw has no window). It finds that file
while the bot is still up, so a person is told the moment it happens, not at the next
reboot. Never raises.

A pause is for a bot stopped on purpose (maintenance): while it lasts the checks leave the bot
alone and say nothing. `python -m uninotifier.selfheal pause [minutes]` starts one (PAUSE_MINUTES
unless asked otherwise, never past PAUSE_LONGEST); it ends by itself, with `resume`, or when the bot
starts again. State: data/selfheal_pause.json — {"until": when}.
"""

import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from uninotifier import fileio, gitsync, paths

log = logging.getLogger("uninotifier")

TASK_NAME = "UniNotifier_BotListener"
MAX_ATTEMPTS = 3
RETRY_AFTER = 10 * 60
PAUSE_FILE = paths.DATA / "selfheal_pause.json"
PAUSE_MINUTES = 30
PAUSE_LONGEST = 2 * 3600          # seconds: a pause forgotten never leaves a stuck bot alone for long


def pause(minutes: float = PAUSE_MINUTES, now: float | None = None) -> float:
    """Leave the bot alone for `minutes` (one minute at least, PAUSE_LONGEST at most). Returns when it ends."""
    now = time.time() if now is None else now
    until = now + min(max(float(minutes) * 60, 60), PAUSE_LONGEST)
    fileio.write_json_atomic(PAUSE_FILE, {"until": until})
    log.info("Self-heal paused until %s", time.strftime("%H:%M", time.localtime(until)))
    return until


def resume() -> bool:
    """End a pause. True when there was one. Never raises: the bot calls it as it starts."""
    try:
        PAUSE_FILE.unlink()
    except FileNotFoundError:
        return False
    except OSError as e:                  # held open for a moment (a check reading it, antivirus): it ends by itself
        log.warning("Could not end the self-heal pause (%s); it ends by itself", type(e).__name__)
        return False
    log.info("Self-heal resumed")
    return True


CLOCK_LEEWAY = 60                 # seconds: a clock set back a little right after a pause starts does not void it


def paused(now: float | None = None) -> float | None:
    """When the pause ends, while there is one. A time further away than PAUSE_LONGEST (a wrong clock, a hand-made
    file) or one that cannot be read is no pause: self-heal is never switched off for good."""
    now = time.time() if now is None else now
    try:
        until = json.loads(PAUSE_FILE.read_text(encoding="utf-8")).get("until")
    except (OSError, ValueError, AttributeError):
        return None
    if isinstance(until, bool) or not isinstance(until, (int, float)):
        return None
    return float(until) if now < until <= now + PAUSE_LONGEST + CLOCK_LEEWAY else None


def main(argv: list[str], say=print, now: float | None = None) -> int:
    """pause [minutes] | resume."""
    if argv[:1] == ["resume"] and len(argv) == 1:
        say("Self-heal resumed: a bot that stops is restarted again." if resume() else "Self-heal was not paused.")
        return 0
    if argv[:1] == ["pause"] and len(argv) <= 2:
        try:
            minutes = float(argv[1]) if len(argv) == 2 else PAUSE_MINUTES
        except ValueError:
            minutes = None
        if minutes is not None and minutes >= 1:                # NaN, nought and less are refused
            until = pause(minutes, now=now)
            left = round((until - (time.time() if now is None else now)) / 60)
            say(f"Self-heal paused for {left} minute{'' if left == 1 else 's'} (until "
                f"{time.strftime('%H:%M', time.localtime(until))}): a bot stopped on purpose is left alone. It ends by "
                "itself, when the bot starts again, or with: resume")
            return 0
    say("Use: python -m uninotifier.selfheal pause [minutes]   or   python -m uninotifier.selfheal resume")
    return 2


def code_problem(root: Path | None = None) -> str | None:
    """The first project file the bot would not start from — a launcher or a module with a
    syntax error ("bot.py line 1: IndentationError: unexpected indent") — or None. The files
    are only compiled in memory (nothing is written, nothing is run)."""
    root = Path(root or paths.ROOT)
    try:
        files = [*sorted(root.glob("*.py")), *sorted((root / "src").rglob("*.py"))]
        for path in files:
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except SyntaxError as e:                       # IndentationError and TabError are SyntaxErrors
                where = path.relative_to(root).as_posix()
                return f"{where} line {e.lineno or '?'}: {type(e).__name__}: {e.msg}"
            except (OSError, ValueError) as e:             # unreadable, or not text at all
                return f"{path.relative_to(root).as_posix()}: {type(e).__name__}"
    except Exception:
        log.exception("Could not check the project files")
    return None


def _run(cmd: list[str], timeout: float):
    return gitsync.run_bounded(cmd, timeout)


def is_our_bot(pid) -> bool:
    """Is `pid` a process started from THIS project's bot.py?"""
    if os.name != "nt" or isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    res = _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"], 30)
    line = res.stdout.lower()
    return "bot.py" in line and str(paths.ROOT).lower() in line


RESTART_DELAY = 4        # seconds the helper waits for the bot to be gone before it starts the task


def start_after_exit() -> bool:
    """For a bot that is about to end itself (an update): have its scheduled task start it again a
    few seconds from now. The task is 'Ready' once the bot has ended, so the start is a real one —
    the new bot is the task's own process, as after a boot. A small hidden helper does the waiting
    (it is not the task's process, and outlives it). Without the task — a bot started by hand — the
    new bot is started directly. True when one of the two was set going. (A task does NOT start
    again by itself after a failed exit when it was started on demand: measured.)"""
    try:
        if os.name == "nt" and _run(["schtasks", "/Query", "/TN", TASK_NAME], 20).returncode == 0:
            subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command",
                              f"Start-Sleep -Seconds {RESTART_DELAY}; schtasks /Run /TN {TASK_NAME}"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=gitsync.NO_WINDOW)
        else:
            subprocess.Popen([sys.executable, str(paths.ROOT / "bot.py")], cwd=paths.ROOT, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=gitsync.NO_WINDOW)
        return True
    except Exception:
        log.exception("Could not arrange the bot's restart")
        return False


def restart_bot(pid) -> bool:
    """End the stuck bot (if `pid` is really it) and start its task. True when the
    task was started."""
    try:
        if is_our_bot(pid):
            log.warning("Ending the unresponsive bot (pid %s)", pid)
            _run(["taskkill", "/PID", str(pid), "/T", "/F"], 20)
            time.sleep(2)
        res = _run(["schtasks", "/Run", "/TN", TASK_NAME], 20)
        if res.returncode != 0:
            log.error("Could not start the %s task: %s", TASK_NAME, (res.stderr or res.stdout).strip()[:200])
        return res.returncode == 0
    except Exception:
        log.exception("Restarting the bot failed")
        return False


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
