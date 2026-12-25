"""
Is everything set up? One command that checks the whole installation and says
what to do next, in plain words:

    .venv\\Scripts\\python -m uninotifier.doctor            all checks
    .venv\\Scripts\\python -m uninotifier.doctor --offline  no network
    .venv\\Scripts\\python -m uninotifier.doctor --send     ... and send yourself a test message in the app

Exit code 0 when nothing blocks the scheduled check and the bot, 1 otherwise.
scripts/setup_tasks.ps1 runs it before registering the scheduled tasks.
Output is plain ASCII, so it reads the same in any console.
"""

import json
import re
import subprocess
import sys
import time

from uninotifier import envcheck, paths

OK, FAIL, WARN, INFO = "[ OK ]", "[FAIL]", "[WARN]", "[ -- ]"
TASKS = ("UniNotifier", "UniNotifier_BotListener")


class Report:
    def __init__(self) -> None:
        self.failed = 0

    def line(self, mark: str, text: str, fix: str = "") -> None:
        self.failed += mark == FAIL
        print(f"{mark} {text}")
        if fix:
            print(f"       -> {fix}")


def check_python(r: Report) -> None:
    v = sys.version_info
    if v >= (3, 11):
        r.line(OK, f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        r.line(FAIL, f"Python {v.major}.{v.minor} is too old", "install Python 3.11 or newer and re-create .venv")


def check_env(r: Report) -> None:
    if not paths.ENV_FILE.is_file():
        r.line(FAIL, f"No settings file ({paths.ENV_FILE})",
               f"open UniNotifier and choose 4, or copy {paths.ENV_EXAMPLE.name} to .env and fill it in:  "
               "copy .env.example .env")
        return
    found = envcheck.problems()
    for problem in found:
        r.line(FAIL, problem)
    for warning in envcheck.warnings():
        r.line(WARN, warning)
    if not found:
        r.line(OK, "Settings (.env): everything required is filled in")


def example_classes(days: dict) -> int:
    """How many of these classes are still copied unchanged from schedule.example.json."""
    try:
        example = json.loads(paths.SCHEDULE_EXAMPLE.read_text(encoding="utf-8-sig")).get("days") or {}
    except (OSError, ValueError):
        return 0
    return sum(lecture in example.get(day, []) for day, lectures in days.items() for lecture in lectures)


def check_schedule(r: Report) -> None:
    from uninotifier import schedule
    name = paths.SCHEDULE_FILE.name
    if not paths.SCHEDULE_FILE.is_file():
        # no timetable written by hand: the bot's own, read from the portal (autoschedule.py)
        try:
            built = json.loads(schedule.AUTO_FILE.read_text(encoding="utf-8"))
            lectures = sum(len(v) for v in (built.get("days") or {}).values())
        except (OSError, ValueError, AttributeError):
            built, lectures = None, 0
        if built and lectures and not schedule.validate(built):
            r.line(OK, f"Timetable: read from the portal - {built.get('semester') or '(no semester name)'}, "
                       f"{lectures} weekly classes")
        elif schedule._portal_will_build():
            r.line(INFO, "Timetable: the bot reads it from the portal by itself, a few minutes after it starts "
                         "(press Read from the portal in the app (Transcript & balance) to read it at once)")
        else:
            # the portal is optional, so this never stops the installation: everything but the timetable works
            r.line(WARN, "No timetable: lecture reminders stay off until there is one (everything else works)",
                   "open UniNotifier and choose 4 to add your portal login (the bot then reads your "
                   f"timetable), or copy {paths.SCHEDULE_EXAMPLE.name} to {name} and enter your own classes")
        return
    try:
        data = json.loads(paths.SCHEDULE_FILE.read_text(encoding="utf-8-sig"))    # Notepad may add a BOM
    except (OSError, ValueError) as e:
        r.line(FAIL, f"{name} is not valid JSON: {e}")
        return
    found = schedule.validate(data)
    for problem in found[:10]:
        r.line(FAIL, f"{name}: {problem}")
    if not found:
        days = data.get("days") or {}
        lectures = sum(len(v) for v in days.values())
        copied = example_classes(days)
        if copied and copied == lectures:
            # left as installed, it would announce lectures the student doesn't have
            r.line(FAIL, f"{name} still holds the example classes",
                   f"open it (notepad {name}) and replace them with your own week - README, Installing by hand, c.")
        else:
            r.line(OK, f"Timetable: {data.get('semester') or '(no semester name)'}, {lectures} weekly classes")
            if copied:
                r.line(WARN, f"{copied} class(es) in {name} are still the example's",
                       f"replace or delete them (notepad {name})")
    if not (paths.SCHEDULE_PDF.is_file() or paths.SCHEDULE_IMAGE.is_file()):
        r.line(INFO, f"No timetable picture in assets/ (optional: {paths.SCHEDULE_PDF.name} / {paths.SCHEDULE_IMAGE.name} "
                     "are what the app's Timetable picture shows)")


def check_archive(r: Report) -> None:
    from uninotifier import archive
    root = archive.ARCHIVE_ROOT
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".uninotifier-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        r.line(OK, f"Course files are saved to {root}")
    except OSError as e:
        r.line(FAIL, f"Can't write to the archive folder {root} ({e.__class__.__name__})",
               "set ARCHIVE_ROOT in .env to a folder you own")


def check_browser(r: Report) -> None:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            exe = p.chromium.executable_path
        from pathlib import Path
        if Path(exe).is_file():
            r.line(OK, "Chromium for Playwright is installed")
        else:
            r.line(FAIL, "Chromium for Playwright is missing", ".venv\\Scripts\\python -m playwright install chromium")
    except Exception as e:                 # the doctor must report, never crash
        r.line(FAIL, f"Playwright doesn't work ({e.__class__.__name__}: {str(e)[:120]})",
               ".venv\\Scripts\\pip install -r requirements.txt, then: .venv\\Scripts\\python -m playwright install chromium")


def check_app(r: Report, send: bool) -> None:
    """The app, the one way in: its https name (to open it anywhere), the devices paired, and which of them get
    notifications. Nothing here is a FAIL: a device is paired after the bot runs, so the setup's own doctor run cannot
    have one."""
    from uninotifier.web import auth, push, server
    host = server.public_host()
    if host:
        r.line(OK, f"The app: https://{host}")
    else:
        r.line(WARN, "The app opens on this PC only (no tunnel yet: WEB_HOST is empty)",
               "to open it from your phone anywhere: open UniNotifier and choose 4 "
               "(or .venv\\Scripts\\python -m uninotifier.setup --app)")
    try:
        paired, notified = len(auth.devices()), push.devices()
    except Exception as e:                            # unreadable files are the app's own to report; say so here too
        r.line(WARN, f"The app's devices could not be read ({e.__class__.__name__})", "run this again in a minute")
        return
    if paired:
        r.line(OK, f"{paired} device(s) paired with the app")
    else:
        r.line(WARN, "No device is paired with the app yet",
               "open UniNotifier and choose 1 (or .venv\\Scripts\\python -m uninotifier.web pair), then scan the "
               "code with your phone's camera")
    if notified:
        r.line(OK, f"{notified} device(s) get phone notifications")
    elif paired:
        r.line(WARN, "No device gets phone notifications yet",
               "in the app: Settings -> Notifications -> on (on an iPhone, open the app from the Home Screen first)")
    if send:
        from uninotifier import feed
        ok = feed.add("other", "UniNotifier is set up on this PC", "This is a test message from the doctor.")
        r.line(OK if ok else FAIL, "Test message sent to the app" if ok else "The test message could not be kept",
               "" if ok else "run this again in a minute: the app's file was busy")


def check_tunnel(r: Report) -> None:
    """The way from the phone to this PC, as Tailscale is now. Nothing here is a FAIL: the checks run without it."""
    from uninotifier.web import server, tunnel
    if not server.public_host():
        return                                        # check_app already said it
    again = "open UniNotifier and choose 4 (or .venv\\Scripts\\python -m uninotifier.setup --app)"
    exe = tunnel.find()
    if not exe:
        r.line(WARN, "Tailscale is not on this PC: your phone cannot reach the app", again)
        return
    now = tunnel.state(exe)
    if not now:
        return                                        # no answer: said by nobody rather than guessed
    if not now.get("on"):
        r.line(WARN, "Tailscale is signed out or switched off: your phone cannot reach the app",
               f"open Tailscale (its icon by the clock) and sign in, or {again}")
    elif tunnel.shared_account(now):
        r.line(WARN, "Tailscale is signed in with a university account: other students' devices share your network",
               "sign out from the Tailscale icon by the clock, sign in with your own account (Google), then " + again)
    elif now.get("expires"):
        r.line(WARN, f"Tailscale will sign this PC out on {now['expires']}, and the app will stop opening on the phone",
               "switch that off once: https://login.tailscale.com/admin/machines -> the three dots beside this PC "
               "-> Disable key expiry")
    else:
        r.line(OK, "Tailscale is signed in and stays signed in")


def _plugged_in(group: str, setting: str) -> int | None:
    """The current power plan's value of one setting while plugged in; None when Windows does not say."""
    try:
        out = subprocess.run(["powercfg", "/q", "SCHEME_CURRENT", group, setting], capture_output=True,
                             timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    # the words are in the PC's language; the numbers are not: the last two are "plugged in" and "on battery"
    values = re.findall(rb"0x[0-9a-fA-F]{8}", out or b"")
    return int(values[-2], 16) if len(values) >= 2 else None


def check_power(r: Report) -> None:
    """A PC that sleeps checks nothing: the most common reason a message never comes."""
    if sys.platform != "win32":
        return
    lid = _plugged_in("SUB_BUTTONS", "LIDACTION")      # nothing on a PC with no lid; 0 is "do nothing"
    if lid:
        r.line(WARN, "Closing the lid puts this laptop to sleep: nothing is checked while it is closed",
               "Control Panel -> Power Options -> 'Choose what closing the lid does': set 'Plugged in' to Do nothing")
    seconds = _plugged_in("SUB_SLEEP", "STANDBYIDLE")
    if seconds is None:
        return
    if seconds:
        r.line(WARN, f"This PC sleeps after {max(1, seconds // 60)} minutes when plugged in: nothing is checked while it sleeps",
               "Windows Settings -> System -> Power -> Screen and sleep: set 'put my device to sleep' (plugged in) to Never")
    else:
        r.line(OK, "This PC stays awake when plugged in")


def check_clock(r: Report, offset: int | None = None) -> None:
    """The timetable's times are Jordan's (UTC+3 all year): a PC set to another zone reminds at the wrong hour."""
    offset = time.localtime().tm_gmtoff if offset is None else offset
    if offset != 3 * 3600:
        r.line(WARN, "This PC's time zone is not Jordan's: reminders and lecture alerts come at the wrong hour",
               "Windows Settings -> Time & language -> Date & time -> Time zone: (UTC+03:00) Amman")


def check_state(r: Report) -> None:
    from uninotifier import gitsync, signin_guard
    for site, what in signin_guard.SITES.items():
        if signin_guard.blocked(site):
            r.line(WARN, f"The password for {what} was refused: not tried again for now", signin_guard.advice(site))
    if (paths.DATA / "auth_state.json").is_file():
        r.line(OK, "Moodle session saved")
    else:
        r.line(INFO, "No Moodle session yet - sign in once:  .venv\\Scripts\\python -m uninotifier.tools.login_refresh")
    if not (paths.DATA / "saved_items.json").is_file():
        r.line(INFO, "No baseline yet - the first check records what is on Moodle now, quietly:  .venv\\Scripts\\python monitor.py")
    r.line(INFO, "State backup: " + ("on (data/ is its own git repository)" if gitsync.enabled() else
                                     "off (optional: python -m uninotifier.gitsync --init <private repo URL>)"))


ENGLISH_COURSE = re.compile(r"english|الإنجليزية|الانجليزية|انجليزي", re.I)


def has_english_course() -> bool | None:
    """Is an English course among the courses Moodle listed? None when the tracker has none yet."""
    try:
        courses = json.loads((paths.DATA / "saved_items.json").read_text(encoding="utf-8")).get("courses")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(courses, dict) or not courses:
        return None
    names = [c if isinstance(c, str) else str(c.get("name", "")) for c in courses.values() if isinstance(c, (str, dict))]
    return any(ENGLISH_COURSE.search(name) for name in names)


def check_cambridge(r: Report) -> None:
    """Cambridge One is for the English course only: off unless its two settings are filled in."""
    from uninotifier import cambridge
    closed = cambridge.closed_on() if cambridge.configured() else None
    if closed is not None:
        r.line(INFO, f"Cambridge One: off - your class stopped opening, so it was taken as ended on "
                     f"{time.strftime('%Y-%m-%d', time.localtime(closed))} "
                     f"(python -m uninotifier.cambridge --login watches it again)")
        return
    if not cambridge.active():
        if not (envcheck.value(cambridge.ENV_URL) or envcheck.value(cambridge.ENV_UNTIL)):
            r.line(INFO, "Cambridge One: off (only for an English course that uses it - see .env.example, section 6)")
        return                                  # half set up: check_env already warned
    until = cambridge.until()
    if cambridge.credentials():
        r.line(OK, f"Cambridge One: watching until {until}, and it signs in again by itself")
    else:
        r.line(OK, f"Cambridge One: watching until {until} (the session ends every ~3 days: add {cambridge.ENV_EMAIL} "
                   f"and {cambridge.ENV_PASSWORD} to .env, or sign in again when the bot asks)")
    if has_english_course() is False:
        r.line(WARN, "Cambridge One is on, but none of your Moodle courses looks like an English course",
               f"is {cambridge.ENV_URL} yours? Remove it and {cambridge.ENV_UNTIL} from .env to switch it off")


def check_tasks(r: Report) -> None:
    if sys.platform != "win32":
        return
    fix = "open UniNotifier and choose 5 (or powershell -ExecutionPolicy Bypass -File scripts\\setup_tasks.ps1)"
    # PowerShell, not schtasks: schtasks prints in the console code page, which garbles a non-ASCII path
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; foreach ($n in '" + "','".join(TASKS) + "') {"
              " $t = Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue;"
              " if ($t) { $n + [char]9 + $t.Actions[0].Arguments } else { $n + [char]9 } }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                             timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        r.line(INFO, "Couldn't read the scheduled tasks")
        return
    arguments = dict((line.split("\t", 1) + [""])[:2] for line in out.splitlines() if "\t" in line)
    launchers = {TASKS[0]: paths.MONITOR_SCRIPT, TASKS[1]: paths.ROOT / "bot.py"}
    missing = [name for name in TASKS if not arguments.get(name)]
    elsewhere = [name for name in TASKS if arguments.get(name)
                 and arguments[name].strip().strip('"').lower() != str(launchers[name]).lower()]
    if missing:
        r.line(INFO, f"Scheduled tasks not registered: {', '.join(missing)}", fix)
    elif elsewhere:
        r.line(WARN, f"The scheduled tasks run another copy: {arguments[elsewhere[0]].strip()}", fix + "  (points them here)")
    else:
        r.line(OK, "Scheduled tasks are registered: " + ", ".join(TASKS))


def main(argv: list[str]) -> int:
    offline, send = "--offline" in argv, "--send" in argv
    print(f"UniNotifier doctor - {paths.ROOT}\n")
    r = Report()
    check_python(r)
    check_env(r)
    check_schedule(r)
    check_archive(r)
    check_browser(r)
    check_app(r, send and not offline)
    if not offline:
        check_tunnel(r)
    check_power(r)
    check_clock(r)
    check_state(r)
    check_cambridge(r)
    check_tasks(r)
    print("\n" + ("All set." if not r.failed else f"{r.failed} problem(s) to fix - see the arrows above."))
    return 1 if r.failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")      # a console that can't show a character gets "?"
    sys.exit(main(sys.argv[1:]))
