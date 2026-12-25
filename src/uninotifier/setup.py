"""
The first-time setup as a short conversation in the console — no file to edit.

  python -m uninotifier.setup                  ask, check each answer, write .env
  python -m uninotifier.setup --offline        ask and write; set nothing up over the network (the phone part
                                               is left for --app)
  python -m uninotifier.setup --answers FILE   take the answers from a JSON file {"NAME": "value"}
                                               (automated installs; nothing is asked)
  python -m uninotifier.setup --app            the app on your phone from anywhere: Tailscale installed, signed
                                               in and opened to the app, step by step
  python -m uninotifier.setup --account        only the university e-mail and password again, and the portal's if saved (a wrong or new one)
  python -m uninotifier.setup --demo           try it with made-up answers: the same questions, Tailscale
                                               played by the setup itself, nothing contacted, nothing
                                               written — at the end it shows what WOULD be in .env

install.bat runs it for a new student. Your messages reach you in the UniNotifier app, on your phone and on
this PC — nothing else to make, and it works on every network. It asks:

  1. the university e-mail            (the Moodle sign-in)
  2. its password                     (typed without being shown)
  3. the registration portal login    (optional: your timetable, transcript and balance — and
                                       whether to check you in to online lectures, with whose
                                       responsibility that is)
  4. your phone: Tailscale, so the phone opens the app from anywhere (installed, signed in and opened here)

Everything typed is saved before the phone step, the only long one: stopped there, nothing is typed again.

What it does with the answers: writes them into .env — made from .env.example, so every
explanation stays in the file, and an .env that already exists keeps everything else it holds —
then reads the file back with the same reader the program uses, to prove that every value
survived (a password with # or a quote in it), and limits the file to your Windows account.
Run it again at any time: Enter keeps what is saved.

Nothing typed here is logged or shown again, and nothing is sent anywhere.
"""

import getpass
import json
import os
import re
import subprocess
import sys
import time

from dotenv import dotenv_values

from uninotifier import envcheck, fileio, paths

_PLAIN = re.compile(r"[\w@.:/+\-%~]+")          # a value that needs no quotes in .env
_LINE = re.compile(r"^([A-Z][A-Z0-9_]*)=.*$")
_ARABIC = re.compile("[\u0600-\u06ff]")          # typed with the keyboard on Arabic: hidden, so it is not seen
_LOGINS = ("ZUJ_USERNAME", "ZUJ_PASSWORD", "PORTAL_USERNAME", "PORTAL_PASSWORD")
STUDENT_DOMAIN = "std-zuj.edu.jo"
SERVICE_WAIT = 15                                # looks, 2 s apart, for a just-installed Tailscale to answer


class SetupError(Exception):
    """Something the student has to know about; the message is the whole story."""


# ------------------------------------------------------------------ the .env file

def quoted(value: str) -> str:
    """The value as .env must hold it: as it is when that is safe, in single quotes otherwise
    (a space, #, a quote or a backslash would be read as something else)."""
    if value == "" or _PLAIN.fullmatch(value):
        return value
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def render(template: str, values: dict[str, str]) -> str:
    """`template` (.env.example, or the .env already there) with each NAME= line of `values`
    rewritten; a name the text does not hold is added at the end. Everything else is kept."""
    left = dict(values)
    lines = []
    for line in template.splitlines():
        found = _LINE.match(line)
        if found and found.group(1) in left:
            name = found.group(1)
            line = f"{name}={quoted(left.pop(name))}"
        lines.append(line)
    if left:
        lines += ["", "# Added by the setup"] + [f"{name}={quoted(value)}" for name, value in left.items()]
    return "\n".join(lines) + "\n"


def account_sid() -> str | None:
    """The security Id of the Windows account running this (S-1-5-21-...) — exact, where a name can
    be ambiguous (a domain account, a renamed account)."""
    try:
        done = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r'"(S-1-[\d-]+)"', done.stdout or "")
    return found.group(1) if done.returncode == 0 and found else None


def restrict(path) -> bool:
    """Only your own Windows account may open the file (it holds your passwords). False when
    that could not be done — the file is still written, and still git-ignored.
    In two steps, so the file can never end up open to nobody: your account is given full access
    first, and only when that worked is everyone else's inherited access taken away."""
    if os.name != "nt":
        return False
    sid = account_sid()
    if not sid:
        return False
    try:
        granted = subprocess.run(["icacls", str(path), "/grant:r", f"*{sid}:F"], capture_output=True, timeout=30)
        if granted.returncode != 0:
            return False
        done = subprocess.run(["icacls", str(path), "/inheritance:r"], capture_output=True, timeout=30)
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def write_env(values: dict[str, str], path=None, example=None) -> bool:
    """Keep `values` in .env. The file is read back the way the program reads it; if any value
    did not come back exactly, the file is put back as it was and SetupError says which.
    Returns whether the file could be limited to your own Windows account (restrict)."""
    path = paths.ENV_FILE if path is None else path
    example = paths.ENV_EXAMPLE if example is None else example
    try:
        before = path.read_text(encoding="utf-8-sig") if path.is_file() else None
        template = before if before is not None else example.read_text(encoding="utf-8")
    except OSError as e:
        raise SetupError(f"The settings file could not be read ({type(e).__name__}).") from e
    fileio.write_text_atomic(path, render(template, values))
    read_back = dotenv_values(path)
    lost = [name for name, value in values.items() if (read_back.get(name) or "") != value]
    if lost:
        if before is None:
            path.unlink(missing_ok=True)
        else:
            fileio.write_text_atomic(path, before)
        raise SetupError(f"{', '.join(lost)} cannot be kept in .env as typed (it holds a combination of symbols "
                         "the file format changes, such as ${...}). Nothing was changed.")
    return restrict(path)


# ------------------------------------------------------------------ the conversation

class Console:
    """The window the student types in."""

    def say(self, text: str = "") -> None:
        print(text)

    def ask(self, prompt: str, secret: bool = False) -> str:
        return (getpass.getpass(prompt) if secret else input(prompt)).strip()


def shape_problem(name: str, value: str) -> str:
    """"" when `value` looks like what `name` holds, else what it should look like."""
    var = next(v for v in envcheck.VARIABLES if v.name == name)
    return "" if not var.pattern or re.fullmatch(var.pattern, value) else var.shape


def _ask(console: Console, name: str, prompt: str, current: str = "", secret: bool = False,
         optional: bool = False) -> str:
    """One answer, asked again until it has the right shape. Enter keeps `current`."""
    kept = " [Enter keeps the saved one]" if current and secret else f" [{current}]" if current else \
           " [Enter to skip]" if optional else ""
    while True:
        answer = console.ask(f"   {prompt}{kept}: ", secret) or current
        if answer != current and name in _LOGINS and any(ord(c) < 32 for c in answer):   # Ctrl+V in an old window
            console.say("   The paste did not work in this window: right-click to paste, or type it.")
            continue
        if answer != current and name in _LOGINS and _ARABIC.search(answer):
            console.say("   Your keyboard is on Arabic: switch it to English (Alt+Shift) and type it again.")
            continue
        if name == "ZUJ_USERNAME" and answer.isdigit():          # the university number alone
            answer = f"{answer}@{STUDENT_DOMAIN}"
            console.say(f"   Using {answer}")
        if not answer:
            if optional:
                return ""
            console.say("   This one is needed.")
            continue
        problem = shape_problem(name, answer)
        if not problem:
            return answer
        console.say(f"   That does not look right: it should be {problem}.")


def _yes(console: Console, question: str, default: bool) -> bool:
    answer = console.ask(f"   {question} [{'Y/n' if default else 'y/N'}]: ").lower()
    return default if not answer else answer.startswith("y")


def _ask_university(console: Console, values: dict[str, str], saved, of: int = 4) -> None:
    console.say(f"1/{of}  Your university e-mail - the one you open Moodle (e-learning) with")
    while True:
        email = _ask(console, "ZUJ_USERNAME", "E-mail", saved("ZUJ_USERNAME"))
        if email == saved("ZUJ_USERNAME") or email.lower().endswith("zuj.edu.jo") or \
                _yes(console, f"{email} is not a university address. Use it anyway?", False):
            break
    values["ZUJ_USERNAME"] = email
    console.say(f"2/{of}  The password of that e-mail")
    values["ZUJ_PASSWORD"] = _ask(console, "ZUJ_PASSWORD", "Password", saved("ZUJ_PASSWORD"), secret=True)


def _ask_portal(console: Console, values: dict[str, str], saved, step: str = "3/4") -> None:
    console.say(f"{step}  The registration portal (portal.zuj.edu.jo) - optional. With it the bot reads your")
    console.say("     timetable by itself and draws it, and shows your transcript and balance when you ask.")
    number = values.get("ZUJ_USERNAME", "").partition("@")[0]
    number = number if number.isdigit() else ""                 # a student address starts with the number
    values["PORTAL_USERNAME"] = _ask(console, "PORTAL_USERNAME", "Portal user name (usually your university number)",
                                     saved("PORTAL_USERNAME") or number, optional=True)
    password = ""
    if values["PORTAL_USERNAME"]:
        password = _ask(console, "PORTAL_PASSWORD", "Portal password", saved("PORTAL_PASSWORD"), secret=True,
                        optional=True)
    if password:
        values["PORTAL_PASSWORD"] = password
        console.say("     Automatic check-in marks you Present whether or not you attend - your responsibility;")
        console.say("     your attendance is always what your instructor decides (see DISCLAIMER.md).")
        on = _yes(console, "Check you in to your ONLINE lectures automatically (with a screenshot as proof)?",
                  saved("AUTO_CHECK_IN").lower() == "true")
        values["AUTO_CHECK_IN"] = "true" if on else "false"
    else:
        values["PORTAL_USERNAME"], values["PORTAL_PASSWORD"], values["AUTO_CHECK_IN"] = "", "", ""
        console.say("   Skipped: you can run this setup again later to add it.")


def converse_tunnel(console: Console, saved=envcheck.value, tunnel=None) -> dict[str, str]:
    """The app on your phone from anywhere: Tailscale found or installed, signed in and its Funnel opened, each step
    done here. Returns WEB_HOST once this PC's https name is known; when a step cannot be done the app still opens on
    this PC, and the setup says how to finish (`--app` runs this part again)."""
    from uninotifier.web import server
    from uninotifier.web.tunnel import shared_account
    if tunnel is None:
        from uninotifier.web import tunnel
    values: dict[str, str] = {}

    def later(why: str) -> dict[str, str]:
        console.say(f"   [WARN] {why}")
        console.say("          The app still opens on this PC. To reach it from your phone, run this part again later:")
        console.say("          .venv\\Scripts\\python -m uninotifier.setup --app")
        return values

    console.say("     Tailscale (free) gives your PC its own private https address, so your phone opens the app")
    console.say("     anywhere - at home, at university, on mobile data. Only the app is shared, nothing else.")
    exe = tunnel.find()
    if not exe:
        if not _yes(console, "Tailscale is not on this PC yet. Install it now?", True):
            return later("Tailscale was not installed.")
        console.say("     Installing Tailscale - if Windows asks whether to allow it, press Yes.")
        tunnel.install()
        exe = tunnel.find()
        if not exe:
            return later("Tailscale could not be installed here - get it from tailscale.com/download.")
        console.say("   [ OK ] Tailscale is installed.")
        for _ in range(SERVICE_WAIT):                    # its service needs a moment to start
            if tunnel.state(exe):
                break
            time.sleep(2)
    now = tunnel.state(exe)

    def sign_in() -> dict:
        console.say("     Sign in to Tailscale: a page opens in your browser (if not, open the link shown below).")
        console.say("     Use your OWN account (Google is the easiest; GitHub or a personal Microsoft one also work),")
        console.say("     NOT your university e-mail: everyone who signs in with it shares one network.")
        tunnel.sign_in(exe)
        return tunnel.state(exe)

    if not now.get("on"):
        now = sign_in()
        if not now.get("on"):
            return later("Tailscale is not signed in yet.")
    if shared_account(now):
        console.say("   [WARN] Tailscale is signed in with a university account. You share one private network with")
        console.say("          every student who did the same, and their devices can try to reach this PC.")
        if _yes(console, "Sign out and use your own account instead?", True):
            console.say("     If the page still shows the university account, sign out there first.")
            tunnel.sign_out(exe)
            now = sign_in()
            if not now.get("on"):
                return later("Tailscale is not signed in yet.")
            if shared_account(now):
                return later("Tailscale is still signed in with the university account: sign out on "
                             "login.tailscale.com in your browser first.")
    console.say("   [ OK ] Tailscale is signed in.")
    console.say("     Opening the app to your phone. The first time only, Tailscale shows a link below: open it,")
    console.say("     press Enable (HTTPS and Funnel), and come back - this window goes on by itself.")
    if not tunnel.open_funnel(exe, server.port()):
        return later("Tailscale Funnel could not be switched on.")
    name = now.get("name") or tunnel.state(exe).get("name")
    if not name:
        return later("This PC's Tailscale name could not be read.")
    values["WEB_HOST"] = name
    console.say(f"   [ OK ] Your app's address: https://{name}")
    return values


def converse(console: Console, offline: bool = False, saved=envcheck.value, tunnel=None,
             keep=None) -> dict[str, str]:
    """Ask everything and return {NAME: value} for .env. `saved(name)` gives what is already kept. `offline`: the
    phone part is left for `--app` (it installs and signs in to Tailscale). `keep(values)` saves what was typed
    before the phone step, the only one that can take long or be given up."""
    values: dict[str, str] = {}
    console.say("UniNotifier setup - four short questions. Passwords are not shown while you type.")
    console.say("Your messages reach you in the UniNotifier app, on your phone and on this PC.")
    console.say("")
    _ask_university(console, values, saved)
    _ask_portal(console, values, saved)
    if keep:
        keep(dict(values))
    console.say("4/4  Your phone - so the app opens there, wherever you are")
    if offline:
        console.say("   Skipped (offline). Later: .venv\\Scripts\\python -m uninotifier.setup --app")
    else:
        values.update(converse_tunnel(console, saved, tunnel))
    return values


def from_answers(answers: dict) -> dict[str, str]:
    """A JSON file's answers as .env values: only names the program knows, each of the right shape."""
    known = {var.name for var in envcheck.VARIABLES}
    values = {}
    for name, value in answers.items():
        if name not in known or not isinstance(value, str):
            raise SetupError(f"{name}: not a setting UniNotifier has (or its value is not text).")
        problem = shape_problem(name, value) if value else ""
        if problem:
            raise SetupError(f"{name} does not look right: it should be {problem}.")
        values[name] = value
    return values


class DemoTunnel:
    """--demo: Tailscale as the setup would find it, played here — already installed and signed in, its Funnel opened
    for a made-up name — so the whole conversation can be tried with made-up answers. Nothing is installed, nothing
    leaves the PC."""
    NAME = "your-pc.example.ts.net"

    @staticmethod
    def find():
        return "tailscale.exe"

    @classmethod
    def state(cls, exe):
        return {"on": True, "name": cls.NAME}

    @staticmethod
    def open_funnel(exe, port):
        return True

    @staticmethod
    def install():
        return None

    @staticmethod
    def sign_in(exe):
        return None


def preview(values: dict[str, str]) -> list[str]:
    """What .env would hold, a password or a token shown only as its length."""
    hidden = ("ZUJ_PASSWORD", "PORTAL_PASSWORD")
    return [f"   {name}=" + (f"<{len(value)} characters, hidden>" if name in hidden and value else value)
            for name, value in values.items()]


def main(argv: list[str], console: Console | None = None) -> int:
    console = console or Console()
    if "--demo" in argv:
        console.say("TRY-OUT - answer with anything made up. Nothing is checked online, nothing is saved,")
        console.say("and your real settings are not touched.")
        console.say("")
        try:
            values = converse(console, saved=lambda name: "", tunnel=DemoTunnel)
        except (KeyboardInterrupt, EOFError):
            console.say("\nStopped. This was only a try-out: nothing was changed.")
            return 0
        console.say("")
        console.say("This is what a real setup would write to .env:")
        for line in preview(values):
            console.say(line)
        console.say("")
        console.say("[ OK ] Try-out finished - nothing was written. For real: .venv\\Scripts\\python -m uninotifier.setup")
        return 0
    kept: list = []                                    # what the conversation already saved, if anything

    def keep(typed: dict[str, str]) -> None:
        write_env(typed)
        kept.append(True)

    try:
        if "--app" in argv:
            values = converse_tunnel(console)
        elif "--account" in argv:
            values = {}
            portal = bool(envcheck.value("PORTAL_PASSWORD"))      # asked only of who has it: it may have changed too
            _ask_university(console, values, envcheck.value, of=3 if portal else 2)
            if portal:
                _ask_portal(console, values, envcheck.value, step="3/3")
        elif "--answers" in argv:
            source = argv[argv.index("--answers") + 1:][:1]
            if not source:
                raise SetupError("--answers needs the path of a JSON file.")
            with open(source[0], encoding="utf-8-sig") as f:
                values = from_answers(json.load(f))
        else:
            values = converse(console, offline="--offline" in argv, keep=keep)
        private = write_env(values)
    except SetupError as e:
        console.say(f"[FAIL] {e}")
        return 1
    except (OSError, ValueError) as e:
        console.say(f"[FAIL] The answers could not be read or saved ({type(e).__name__}: {e}).")
        return 1
    except (KeyboardInterrupt, EOFError):
        console.say("\nStopped. What you typed is saved. To finish the phone part: "
                    ".venv\\Scripts\\python -m uninotifier.setup --app" if kept else "\nStopped. Nothing was changed.")
        return 1
    console.say("")
    console.say(f"[ OK ] Saved to {paths.ENV_FILE.name}"
                + (" - only your Windows account can open it, and" if private else " -") + " it never leaves this PC.")
    if "--app" in argv and "--from-installer" not in argv:
        console.say("       Restart the bot to use it: powershell -ExecutionPolicy Bypass -File scripts\\setup_tasks.ps1 -SkipCheck")
        console.say("       Then pair your phone: .venv\\Scripts\\python -m uninotifier.web pair")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
