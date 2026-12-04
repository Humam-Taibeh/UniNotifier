"""
Is everything set up? One command that checks the whole installation and says
what to do next, in plain words:

    .venv\\Scripts\\python -m uninotifier.doctor            all checks (asks Telegram who your bot is)
    .venv\\Scripts\\python -m uninotifier.doctor --offline  no network
    .venv\\Scripts\\python -m uninotifier.doctor --send     ... and send yourself a test message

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
               f"copy {paths.ENV_EXAMPLE.name} to .env and fill it in:  copy .env.example .env")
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
                         "(send /check to read it at once)")
        else:
            r.line(FAIL, "No timetable",
                   "put PORTAL_USERNAME and PORTAL_PASSWORD in .env (the bot then reads your timetable from "
                   f"the portal), or copy {paths.SCHEDULE_EXAMPLE.name} to {name} and enter your own classes")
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
                     "are what the bot's Weekly Timetable button sends)")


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


def check_telegram(r: Report, send: bool) -> None:
    import requests
    token, chat = envcheck.value("TELEGRAM_BOT_TOKEN"), envcheck.value("TELEGRAM_CHAT_ID")
    if not (token and chat):
        r.line(INFO, "Telegram not checked (token or chat id missing above)")
        return
    api = f"https://api.telegram.org/bot{token}"
    try:
        me = requests.get(f"{api}/getMe", timeout=15).json()
        if not me.get("ok"):
            r.line(FAIL, "Telegram refused the bot token", "copy the token again from @BotFather (/mybots -> API Token)")
            return
        r.line(OK, f"Telegram bot: @{me['result'].get('username')}")
        chat_info = requests.get(f"{api}/getChat", params={"chat_id": chat}, timeout=15).json()
        if not chat_info.get("ok"):
            r.line(FAIL, "The bot can't reach your chat yet",
                   f"open t.me/{me['result'].get('username')} on Telegram and press Start, then run this again")
            return
        r.line(OK, "The bot can message you")
        if send:
            sent = requests.post(f"{api}/sendMessage", timeout=15, data={
                "chat_id": chat, "text": "✅ UniNotifier is set up on this PC - this is a test message from the doctor."}).json()
            r.line(OK if sent.get("ok") else FAIL, "Test message sent" if sent.get("ok") else
                   f"Test message refused: {sent.get('description', '?')}")
    except requests.RequestException as e:
        from uninotifier import slack
        if slack.active():
            r.line(WARN, f"Couldn't reach Telegram ({e.__class__.__name__}) - your messages go to Slack meanwhile; "
                         "the Telegram menus answer once Telegram is reachable")
        elif internet_works():
            r.line(FAIL, "Your internet works, but this network blocks Telegram - nothing can reach your phone",
                   "some providers and routers block Telegram's address: try another network (a phone hotspot) "
                   "to be sure, or turn on a VPN such as Cloudflare WARP (1.1.1.1) on this PC. Nothing is lost "
                   "meanwhile: what could not be sent goes out once Telegram is reachable")
        else:
            r.line(WARN, f"Couldn't reach Telegram ({e.__class__.__name__}) - check the internet connection")


def check_slack(r: Report, send: bool) -> None:
    """Slack, when it is chosen (NOTIFY_VIA=slack) or set up: the token, and the conversation."""
    import requests

    from uninotifier import slack
    found = slack.settings()
    if slack.mode() != "slack" and not found:
        return
    if not found:
        r.line(FAIL, "NOTIFY_VIA=slack, but Slack is not set up", "run .venv\\Scripts\\python -m uninotifier.setup --slack")
        return
    token, channel = found
    try:
        info = slack.who(token)
        r.line(OK, f"Slack app in \"{info['team']}\"" + (" - your messages go to Slack" if slack.active() else
                                                          " (not used: NOTIFY_VIA is telegram)"))
        if send:
            slack.post(token, channel, "✅ UniNotifier is set up on this PC - this is a test message from the doctor.")
            r.line(OK, "Test message sent to Slack")
    except slack.SlackError as e:
        r.line(FAIL if slack.active() else WARN, f"Slack refused the app ({e})",
               "run .venv\\Scripts\\python -m uninotifier.setup --slack again")
    except requests.RequestException as e:
        r.line(FAIL if slack.active() else WARN, f"Couldn't reach Slack ({e.__class__.__name__})",
               "check the internet connection")


def check_app(r: Report, send: bool) -> None:
    """The app, when it is chosen (NOTIFY_VIA=app) or switched on (WEB_APP=true): its https name (to open it
    anywhere), the devices paired, and which of them get notifications. Nothing here is a FAIL but the app being off
    when it is the only way in: a device is paired after the bot runs, so the setup's own doctor run cannot have one."""
    from uninotifier.web import auth, push, server
    alone = envcheck.app_only()
    if not (alone or server.enabled()):
        return
    if not server.enabled():
        r.line(FAIL, "NOTIFY_VIA=app, but the app is off", "run .venv\\Scripts\\python -m uninotifier.setup")
        return
    host = server.public_host()
    if host:
        r.line(OK, f"The app: https://{host}" + (" - your messages go to the app" if alone else ""))
    else:
        r.line(WARN, "The app opens on this PC only (no tunnel yet: WEB_HOST is empty)",
               "run .venv\\Scripts\\python -m uninotifier.setup --app to open it from your phone anywhere")
    try:
        paired, notified = len(auth.devices()), push.devices()
    except Exception as e:                            # unreadable files are the app's own to report; say so here too
        r.line(WARN, f"The app's devices could not be read ({e.__class__.__name__})", "run this again in a minute")
        return
    if paired:
        r.line(OK, f"{paired} device(s) paired with the app")
    else:
        r.line(WARN if alone else INFO, "No device is paired with the app yet",
               "run .venv\\Scripts\\python -m uninotifier.web pair and scan the code with your phone's camera")
    if notified:
        r.line(OK, f"{notified} device(s) get phone notifications")
    elif paired:
        r.line(WARN if alone else INFO, "No device gets phone notifications yet",
               "in the app: Settings -> Notifications -> on (on an iPhone, open the app from the Home Screen first)")
    if send and alone:
        from uninotifier import feed
        ok = feed.add("other", "UniNotifier is set up on this PC", "This is a test message from the doctor.")
        r.line(OK if ok else FAIL, "Test message sent to the app" if ok else "The test message could not be kept",
               "" if ok else "run this again in a minute: the app's file was busy")


NEUTRAL_SITE = "https://elearning.zuj.edu.jo/"      # what the bot reads anyway: no other address is contacted


def internet_works() -> bool:
    """Whether this PC reaches the university's own site. Asked only once Telegram failed: when the
    site answers and Telegram does not, it is the network that holds Telegram back, not the internet."""
    import requests
    try:
        requests.head(NEUTRAL_SITE, timeout=10, allow_redirects=False)
        return True
    except requests.RequestException:
        return False


def check_state(r: Report) -> None:
    from uninotifier import gitsync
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
    fix = "powershell -ExecutionPolicy Bypass -File scripts\\setup_tasks.ps1"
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
    if not offline:
        if not envcheck.app_only():                  # the app alone: no chat to check
            check_telegram(r, send)
            check_slack(r, send)
    check_app(r, send)
    check_state(r)
    check_cambridge(r)
    check_tasks(r)
    print("\n" + ("All set." if not r.failed else f"{r.failed} problem(s) to fix - see the arrows above."))
    return 1 if r.failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")      # a console that can't show a character gets "?"
    sys.exit(main(sys.argv[1:]))
