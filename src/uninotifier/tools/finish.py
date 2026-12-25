"""
The last steps of an installation, each one checked instead of left to a manual. install.ps1 runs them; the
UniNotifier menu (scripts/menu.ps1) runs "pair" again for another phone.

  python -m uninotifier.tools.finish timetable   before the bot starts: the timetable is read from the portal once,
                                                 so a wrong portal password is asked again now, not found days later
  python -m uninotifier.tools.finish phone       after the bot started: keep the PC awake, stop Tailscale from
                                                 signing it out, pair the phone (checked), a test notification
  python -m uninotifier.tools.finish pair        pair one more device

Every step can be skipped and none stops the installation: it always ends with exit code 0.
"""

import subprocess
import sys
import time
import urllib.request
import webbrowser

from dotenv import dotenv_values

from uninotifier import classtable, maintenance, notifier, paths, portal, setup
from uninotifier.web import __main__ as pairing
from uninotifier.web import auth, push, server, tunnel

PASSWORD_TRIES = 3
MACHINES = "https://login.tailscale.com/admin/machines"
APP_WAIT = 30                       # seconds the bot may take to open the app's door


def _ran(args: list[str]) -> None:
    subprocess.run(args, capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def app_answers(wait: float = APP_WAIT) -> bool:
    """The app is listening on this PC (the bot started and its port was free)."""
    until = time.monotonic() + wait
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.port()}/", timeout=5) as reply:
                return b"UniNotifier" in reply.read(4000)
        except OSError:
            if time.monotonic() >= until:
                return False
            time.sleep(2)


def saved(name: str) -> str:
    """What .env holds now — this process's own environment still has what it held when it started."""
    return dotenv_values(paths.ENV_FILE).get(name) or ""


def timetable(console: setup.Console) -> None:
    if portal.credentials() is None or classtable.known():
        return
    console.say("Reading your timetable from the registration portal (about a minute) ...")
    for attempt in range(1, PASSWORD_TRIES + 1):
        try:
            slots, unclear = classtable.read()
        except portal.PortalError as e:
            if portal.WRONG_PASSWORD not in str(e):
                break
            console.say("[WARN] The portal did not accept that user name and password.")
            if attempt == PASSWORD_TRIES or not new_portal_login(console):
                console.say("       Nothing else is tried now. To type it again: the UniNotifier menu, 3.")
                return
            continue
        except maintenance.PortalUnavailable:
            break
        if not slots:
            console.say("[ OK ] Signed in to the portal. It shows no timetable yet; it is read when there is one.")
            return
        before = classtable.load()
        classtable.keep(slots, unclear)
        classtable.announce(before)                # the app's Updates: the online days, the picture
        console.say(f"[ OK ] Your timetable is read: {len(slots)} class day(s) a week.")
        if unclear:
            console.say(f"[WARN] {len(unclear)} row(s) of it could not be read: the app's Updates says which.")
        return
    console.say("[WARN] The timetable could not be read now. UniNotifier tries again by itself, and the app tells you.")


def new_portal_login(console: setup.Console) -> bool:
    """Ask for the portal's login again. False when it was left as it was (the refused one is not sent again) or
    skipped, or could not be saved."""
    old = (saved("PORTAL_USERNAME"), saved("PORTAL_PASSWORD"))
    values: dict[str, str] = {}
    setup._ask_portal(console, values, saved, step="   ")
    if (values["PORTAL_USERNAME"], values["PORTAL_PASSWORD"]) == old:
        return False
    try:
        setup.write_env(values)
    except setup.SetupError as e:
        console.say(f"[WARN] {e}")
        return False
    return bool(values["PORTAL_PASSWORD"])


def keep_awake(console: setup.Console) -> None:
    """A sleeping PC checks nothing: offered here instead of a paragraph about Windows settings."""
    from uninotifier.doctor import _plugged_in
    if sys.platform != "win32":
        return
    sleeps, lid = _plugged_in("SUB_SLEEP", "STANDBYIDLE"), _plugged_in("SUB_BUTTONS", "LIDACTION")
    if not sleeps and not lid:
        return
    console.say("")
    console.say("While this PC sleeps, nothing is checked and no message reaches you.")
    if not setup._yes(console, "Keep it awake while it is plugged in (the screen still turns off)?", True):
        return
    for args in (["/change", "standby-timeout-ac", "0"], ["/change", "hibernate-timeout-ac", "0"],
                 *([["/setacvalueindex", "SCHEME_CURRENT", "SUB_BUTTONS", "LIDACTION", "0"],
                    ["/setactive", "SCHEME_CURRENT"]] if lid else [])):
        try:
            _ran(["powercfg", *args])
        except (OSError, subprocess.SubprocessError):
            break
    if _plugged_in("SUB_SLEEP", "STANDBYIDLE") or _plugged_in("SUB_BUTTONS", "LIDACTION"):
        console.say("[WARN] Windows did not let me. Settings -> System -> Power: set sleep (plugged in) to Never.")
    else:
        console.say("[ OK ] This PC stays awake while plugged in. On a laptop, leave the charger in.")


def stay_signed_in(console: setup.Console) -> None:
    exe = tunnel.find()
    if not exe or not tunnel.state(exe).get("expires"):
        return
    console.say("")
    console.say("One click so your phone never loses this PC (Tailscale signs a PC out after some months):")
    console.say(f"   a page opens ({MACHINES}). Press the three dots beside this PC -> Disable key expiry.")
    webbrowser.open(MACHINES)
    console.ask("Press Enter here when you have done it: ")
    if tunnel.state(exe).get("expires"):
        console.say("[WARN] It still has a sign-out date. You can do it later at that page.")
    else:
        console.say("[ OK ] This PC stays signed in.")


def pair(console: setup.Console, again: bool = False) -> bool:
    """True when a device was paired just now."""
    if not server.public_host():
        console.say("[WARN] Your phone cannot reach this PC yet. In the UniNotifier menu, choose 4 to finish the")
        console.say("       phone step (Tailscale), then 1.")
        return False
    if not app_answers():
        console.say("[WARN] The app did not start on this PC yet. Look at data\\logs\\bot.log, or restart it from the")
        console.say("       UniNotifier menu, then choose 'Connect a phone' there.")
        return False
    before = len(auth.devices())
    if before and not again:
        console.say(f"[ OK ] {before} device(s) already connected.")
        return False
    console.say("")
    console.say("Now your phone. A square code appears: point the phone's camera at it, then press Pair on the phone.")
    while True:
        pairing.main(["pair"])
        while True:
            answer = console.ask("Press Enter when the app is open on your phone "
                                 "(n = a new code, s = skip): ").strip().lower()
            if answer.startswith("s"):
                return False
            if len(auth.devices()) > before:
                console.say("[ OK ] Your device is connected.")
                return True
            if answer.startswith("n"):
                break
            console.say("   Not connected yet. Scan the code and press Pair; a new address can take 10 minutes to open.")


def notifications(console: setup.Console, had: int) -> None:
    """Wait until one device more than `had` gets notifications, then send it a test message."""
    console.say("")
    console.say("On the phone: add the app to the Home Screen (iPhone: Share -> Add to Home Screen; Android: menu ->")
    console.say("Install app), open it from there, then Me -> Settings -> Phone notifications -> on -> Allow.")
    while push.devices() <= had:
        if console.ask("Press Enter when notifications are on (s = skip): ").strip().lower().startswith("s"):
            return
        if push.devices() <= had:
            console.say("   Not on yet: switch them on in the app opened from the Home Screen (already on? type s).")
    notifier.send_message("✅ *UniNotifier is ready*\n\nYour messages reach you here.")
    console.say("[ OK ] A test message is on its way to your phone.")


def connect(console: setup.Console, again: bool = False) -> None:
    """Pair a device, then its notifications — asked too when a device was connected before without them."""
    had = push.devices()
    paired = pair(console, again)
    if paired or (not again and auth.devices() and not had):
        notifications(console, had)


def main(argv: list[str], console: setup.Console | None = None) -> int:
    console = console or setup.Console()
    steps = {"timetable": (timetable,),
             "phone": (keep_awake, stay_signed_in, connect),
             "pair": (lambda c: connect(c, again=True),)}.get(argv[0] if argv else "")
    if not steps:
        print("Usage: python -m uninotifier.tools.finish timetable|phone|pair")
        return 2
    for step in steps:
        try:
            step(console)
        except (KeyboardInterrupt, EOFError):
            console.say("\nSkipped. The UniNotifier menu on your desktop does this any time.")
            break
        except Exception as e:                  # a helper must never end an installation with a traceback
            console.say(f"[WARN] That step could not be done ({type(e).__name__}). The rest is installed.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:]))
