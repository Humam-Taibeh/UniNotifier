"""
The first-time setup as a short conversation in the console — no file to edit.

  python -m uninotifier.setup                  ask, check each answer, write .env
  python -m uninotifier.setup --offline        ask and write; check nothing over the network
  python -m uninotifier.setup --answers FILE   take the answers from a JSON file {"NAME": "value"}
                                               (automated installs; nothing is asked)
  python -m uninotifier.setup --app            the app on your phone from anywhere: Tailscale installed, signed
                                               in and opened to the app, step by step (also beside Slack/Telegram)
  python -m uninotifier.setup --slack          your messages on Slack instead of Telegram (a network that
                                               blocks Telegram): the app, its token, you — found by itself
  python -m uninotifier.setup --demo           try it with made-up answers: the same questions, Telegram
                                               played by the setup itself, nothing contacted, nothing
                                               written — at the end it shows what WOULD be in .env

install.bat runs it for a new student. It first asks where the messages go — 1 = the UniNotifier app
(Enter, the default: nothing else to make, and it works on every network), 2 = Slack or 3 = Telegram — then:

  1. the university e-mail            (the Moodle sign-in)
  2. its password                     (typed without being shown)
  3. the app: Tailscale, so the phone opens it from anywhere (installed, signed in and opened here) —
     Slack: the app (its settings copied for you to paste), its two tokens (checked with Slack at once),
     and you, found in the workspace — or, on Telegram, the bot's token (checked, its name shown)
  4. on Telegram only: who you are   (found by itself: you press Start in your bot — no Id to
                                       look up; typed by hand only when that cannot be done)
  5. the registration portal login    (optional: your timetable, transcript and balance — and
                                       whether to check you in to online lectures, with whose
                                       responsibility that is)

What it does with the answers: writes them into .env — made from .env.example, so every
explanation stays in the file, and an .env that already exists keeps everything else it holds —
then reads the file back with the same reader the program uses, to prove that every value
survived (a password with # or a quote in it), and limits the file to your Windows account.
Run it again at any time: Enter keeps what is saved.

Nothing typed here is logged or shown again, and nothing is sent anywhere — except the tokens to
Slack or Telegram themselves, which is the only way to check them.
"""

import getpass
import json
import os
import re
import subprocess
import sys

import requests
from dotenv import dotenv_values

from uninotifier import envcheck, fileio, paths

API = "https://api.telegram.org/bot{token}/{method}"
TIMEOUT = 15
HELLO = "✅ UniNotifier is connected to this chat. Setup goes on in the window on your PC."
_PLAIN = re.compile(r"[\w@.:/+\-%~]+")          # a value that needs no quotes in .env
_LINE = re.compile(r"^([A-Z][A-Z0-9_]*)=.*$")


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


# ------------------------------------------------------------------ Telegram

def _call(token: str, method: str, **params) -> dict | None:
    """Telegram's answer, or None when Telegram could not be reached at all."""
    try:
        return requests.get(API.format(token=token, method=method), params=params, timeout=TIMEOUT).json()
    except (requests.RequestException, ValueError):
        return None


def telegram_bot(token: str) -> tuple[str, str]:
    """("ok", the bot's username) / ("refused", "") / ("unreachable", "")."""
    answer = _call(token, "getMe")
    if answer is None:
        return "unreachable", ""
    return ("ok", answer["result"].get("username", "")) if answer.get("ok") else ("refused", "")


def telegram_people(token: str) -> list[dict] | None:
    """Who wrote to the bot lately, in a private chat, newest first: [{"id", "name"}] — how the
    setup finds your Id after you press Start. None when that cannot be told (Telegram not
    reached, or the bot is already running and holds the updates)."""
    answer = _call(token, "getUpdates", timeout=0)
    if answer is None or not answer.get("ok"):
        return None
    people: dict[str, dict] = {}
    for update in reversed(answer.get("result") or []):
        message = update.get("message") or {}
        chat, sender = message.get("chat") or {}, message.get("from") or {}
        if chat.get("type") != "private" or sender.get("is_bot") or "id" not in chat:
            continue
        name = " ".join(part for part in (sender.get("first_name"), sender.get("last_name")) if part)
        if sender.get("username"):
            name = f"{name} (@{sender['username']})".strip()
        people.setdefault(str(chat["id"]), {"id": str(chat["id"]), "name": name or "someone"})
    return list(people.values())


def telegram_hello(token: str, chat_id: str) -> str:
    """"ok" when the bot's first message reached the chat, "blocked" when Telegram refused it
    (Start was not pressed in the bot, or the Id is wrong), "unreachable"."""
    answer = _call(token, "sendMessage", chat_id=chat_id, text=HELLO)
    if answer is None:
        return "unreachable"
    return "ok" if answer.get("ok") else "blocked"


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


def find_chat(console: Console, token: str, bot: str, current: str = "") -> str:
    """Your Telegram Id: found from the Start you press in your bot; typed only as a last resort."""
    console.say(f"   Open your bot in Telegram - t.me/{bot} - and press START (or send it any message).")
    for _ in range(5):
        console.ask("   Then press Enter here: ")
        people = telegram_people(token)
        if people is None:
            console.say("   I cannot read the bot's messages just now (it may already be running).")
            break
        if len(people) == 1 and _yes(console, f"I see {people[0]['name']}. Is that you?", True):
            return people[0]["id"]
        if len(people) > 1:
            for number, person in enumerate(people, 1):
                console.say(f"     {number}. {person['name']}")
            pick = console.ask("   Which one are you? Type the number: ")
            if pick.isdigit() and 1 <= int(pick) <= len(people):
                return people[int(pick) - 1]["id"]
        if not people:
            console.say("   No message has reached the bot yet. Press START in the bot, then try again.")
    console.say("   Then type your Telegram Id instead: send any message to @userinfobot and it replies with it.")
    return _ask(console, "TELEGRAM_CHAT_ID", "Your Telegram Id", current)


def _ask_university(console: Console, values: dict[str, str], saved, of: int = 5) -> None:
    console.say(f"1/{of}  Your university e-mail - the one you open Moodle (e-learning) with")
    values["ZUJ_USERNAME"] = _ask(console, "ZUJ_USERNAME", "E-mail", saved("ZUJ_USERNAME"))
    console.say(f"2/{of}  The password of that e-mail")
    values["ZUJ_PASSWORD"] = _ask(console, "ZUJ_PASSWORD", "Password", saved("ZUJ_PASSWORD"), secret=True)


def _ask_portal(console: Console, values: dict[str, str], saved, step: str = "5/5") -> None:
    console.say(f"{step}  The registration portal (portal.zuj.edu.jo) - optional. With it the bot reads your")
    console.say("     timetable by itself and draws it, and shows your transcript and balance when you ask.")
    values["PORTAL_USERNAME"] = _ask(console, "PORTAL_USERNAME", "Portal user name (usually your university number)",
                                     saved("PORTAL_USERNAME"), optional=True)
    if values["PORTAL_USERNAME"]:
        values["PORTAL_PASSWORD"] = _ask(console, "PORTAL_PASSWORD", "Portal password", saved("PORTAL_PASSWORD"), secret=True)
        console.say("     Automatic check-in marks you Present whether or not you attend - your responsibility;")
        console.say("     your attendance is always what your instructor decides (see DISCLAIMER.md).")
        on = _yes(console, "Check you in to your ONLINE lectures automatically (with a screenshot as proof)?",
                  saved("AUTO_CHECK_IN").lower() == "true")
        values["AUTO_CHECK_IN"] = "true" if on else "false"
    else:
        values["PORTAL_PASSWORD"], values["AUTO_CHECK_IN"] = "", ""
        console.say("   Skipped: you can run this setup again later to add it.")


def converse_tunnel(console: Console, saved=envcheck.value, tunnel=None) -> dict[str, str]:
    """The app on your phone from anywhere: Tailscale found or installed, signed in and its Funnel opened, each step
    done here. Returns WEB_APP=true, and WEB_HOST once this PC's https name is known; when a step cannot be done the
    app still opens on this PC, and the setup says how to finish (`--app` runs this part again)."""
    from uninotifier.web import server
    if tunnel is None:
        from uninotifier.web import tunnel
    values = {"WEB_APP": "true"}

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
    now = tunnel.state(exe)
    if not now.get("on"):
        console.say("     Sign in to Tailscale: a page opens in your browser (if not, open the link shown below).")
        console.say("     Use any account you already have - Google, Microsoft or GitHub - then come back here.")
        tunnel.sign_in(exe)
        now = tunnel.state(exe)
        if not now.get("on"):
            return later("Tailscale is not signed in yet.")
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


def converse_app(console: Console, saved=envcheck.value, tunnel=None) -> dict[str, str]:
    """The app alone (NOTIFY_VIA=app): the university, the phone link, the portal - no Slack or Telegram to make."""
    values: dict[str, str] = {}
    _ask_university(console, values, saved, of=4)
    console.say("3/4  Your phone - so the app opens there, wherever you are")
    values.update(converse_tunnel(console, saved, tunnel))
    values["NOTIFY_VIA"] = "app"
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "ADMIN_USER_ID"):    # one kept for later stays; no example text
        values[name] = saved(name)
    _ask_portal(console, values, saved, step="4/4")
    return values


def converse_choice(console: Console, saved=envcheck.value, tunnel=None) -> dict[str, str]:
    """The setup a student runs: it asks where the messages should go (the app is the default: nothing else to make,
    and it works on every network), then the questions for that way of reaching you."""
    console.say("UniNotifier setup - a few short questions. Passwords are not shown while you type.")
    console.say("")
    console.say("Where do you want your messages?")
    console.say("   1. The UniNotifier app on your phone (recommended - the easiest, nothing else to set up)")
    console.say("   2. Slack (a free chat app, with menus and buttons)")
    console.say("   3. Telegram (some networks in Jordan block it)")
    while True:
        pick = console.ask("   Type 1, 2 or 3 [1]: ") or "1"
        if pick in ("1", "2", "3"):
            break
    console.say("")
    if pick == "1":
        return converse_app(console, saved, tunnel)
    if pick == "3":
        return converse(console, saved=saved)
    values: dict[str, str] = {}
    _ask_university(console, values, saved)
    console.say("3/5  Your Slack - a free private workspace and a small app of your own")
    values.update(converse_slack(console, saved, whole=True))
    values.update(TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="", ADMIN_USER_ID="")      # not used: no example text is left behind in .env
    _ask_portal(console, values, saved)
    return values


def converse(console: Console, offline: bool = False, saved=envcheck.value) -> dict[str, str]:
    """Ask everything and return {NAME: value} for .env. `saved(name)` gives what is already kept."""
    values: dict[str, str] = {}
    console.say("UniNotifier setup - five short questions. Passwords are not shown while you type.")
    console.say("")
    _ask_university(console, values, saved)

    console.say("3/5  Your Telegram bot. In Telegram open @BotFather, send /newbot, choose a name,")
    console.say("     and copy the token it gives you (it looks like 123456789:AAH...).")
    bot, reached = "", False
    while True:
        token = _ask(console, "TELEGRAM_BOT_TOKEN", "Token", saved("TELEGRAM_BOT_TOKEN"), secret=True)
        if offline:
            break
        state, bot = telegram_bot(token)
        if state == "ok":
            console.say(f"   [ OK ] Your bot: @{bot}")
            reached = True
            break
        if state == "unreachable":
            console.say("   [WARN] Telegram cannot be reached from this PC right now - the token is saved as typed;")
            console.say("          the doctor checks it later. If your internet works, this network may block")
            console.say("          Telegram: try a phone hotspot, or a VPN such as Cloudflare WARP (1.1.1.1) - or")
            console.say("          get your messages on Slack: .venv\\Scripts\\python -m uninotifier.setup --slack")
            break
        console.say("   Telegram does not know this token. Copy it again from @BotFather (/mybots - API Token).")
    values["TELEGRAM_BOT_TOKEN"] = token

    console.say("4/5  Who you are on Telegram - the bot answers you and nobody else")
    if reached:
        chat = find_chat(console, token, bot, saved("TELEGRAM_CHAT_ID"))
        state = telegram_hello(token, chat)
        if state == "ok":
            console.say("   [ OK ] Look at Telegram: your bot just wrote to you.")
        elif state == "blocked":
            console.say(f"   [WARN] The bot could not write to you yet: press START in t.me/{bot}. The doctor checks again.")
    else:
        console.say("   Send any message to @userinfobot on Telegram: it replies with your Id (a number).")
        chat = _ask(console, "TELEGRAM_CHAT_ID", "Your Telegram Id", saved("TELEGRAM_CHAT_ID"))
    values["TELEGRAM_CHAT_ID"] = values["ADMIN_USER_ID"] = chat

    _ask_portal(console, values, saved)
    return values


# ------------------------------------------------------------------ Slack (--slack)

SLACK_MANIFEST = paths.ROOT / "docs" / "slack-app-manifest.json"
SLACK_ICON = paths.ROOT / "docs" / "images" / "uninotifier-icon.png"      # Slack lets only the owner set it
SLACK_HELLO = "✅ UniNotifier is connected to Slack. Setup goes on in the window on your PC."


def copy_to_clipboard(text: str) -> bool:
    """Windows' clipboard, so the student pastes instead of opening a file. False when it cannot be done."""
    if os.name != "nt":
        return False
    try:
        return subprocess.run(["clip"], input=text.encode("ascii"), capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError, UnicodeEncodeError):     # the manifest is plain ASCII
        return False


def converse_slack(console: Console, saved=envcheck.value, whole: bool = False) -> dict[str, str]:
    """Slack as the way messages reach you: the app made from the manifest, its token checked, you found
    in the workspace by yourself, a first message sent. Returns the .env values. whole: it is part of the
    full setup — the buttons' token is needed and Slack is simply the way (no question about it)."""
    from uninotifier import slack
    if not whole:
        console.say("UniNotifier on Slack - for a network that blocks Telegram, or if you prefer Slack.")
        console.say("")
    console.say("1. Make a free Slack workspace if you have none: slack.com/get-started")
    console.say("2. Open api.slack.com/apps -> Create New App -> From a manifest -> pick your workspace")
    try:
        manifest = SLACK_MANIFEST.read_text(encoding="utf-8")
    except OSError as e:
        raise SetupError(f"{SLACK_MANIFEST.name} is missing from the project - get the project again.") from e
    if copy_to_clipboard(manifest):
        console.say("3. Choose JSON, delete what is there and paste (Ctrl+V): the app's settings are copied for you")
    else:
        console.say(f"3. Choose JSON, delete what is there and paste the whole of {SLACK_MANIFEST}")
    console.say("4. Next -> Create -> Install to Workspace -> Allow")
    console.say("5. OAuth & Permissions -> copy the Bot User OAuth Token (it starts with xoxb-)")
    console.say("")
    while True:
        token = _ask(console, "SLACK_BOT_TOKEN", "Bot User OAuth Token", saved("SLACK_BOT_TOKEN"), secret=True)
        try:
            info = slack.who(token)
            console.say(f"   [ OK ] Your app in the workspace \"{info['team']}\"")
            break
        except slack.SlackError:
            console.say("   Slack does not accept this token. Copy it again (OAuth & Permissions - Bot User OAuth Token).")
        except requests.RequestException:
            raise SetupError("Slack cannot be reached from this PC right now - nothing was changed. Try again later.")
    try:
        found = slack.people(token)
    except (slack.SlackError, requests.RequestException) as e:
        raise SetupError(f"The people of your workspace could not be read ({e}) - nothing was changed.") from e
    if not found:
        raise SetupError("Your workspace has nobody in it yet - open Slack once, then run this again.")
    person = None
    if len(found) == 1 and _yes(console, f"I see {found[0]['name']}. Is that you?", True):
        person = found[0]
    while person is None:
        for number, someone in enumerate(found, 1):
            console.say(f"     {number}. {someone['name']}")
        pick = console.ask("   Which one are you? Type the number: ")
        if pick.isdigit() and 1 <= int(pick) <= len(found):
            person = found[int(pick) - 1]
    try:
        channel = slack.conversation(token, person["id"])
        slack.post(token, channel, SLACK_HELLO)
    except (slack.SlackError, requests.RequestException) as e:
        raise SetupError(f"The app could not write to you on Slack ({e}) - nothing was changed. "
                         "Was it installed to the workspace (Install to Workspace - Allow)?") from e
    console.say("   [ OK ] Look at Slack: UniNotifier just wrote to you (under Apps).")
    console.say(f"   Its picture (optional): Basic Information -> App icon -> upload {SLACK_ICON}")
    console.say("")
    console.say("6. The buttons and menus: Basic Information -> App-Level Tokens -> Generate Token and Scopes,")
    console.say("   name it socket, Add Scope connections:write, Generate, and copy the token (it starts with xapp-)")
    while True:
        app = _ask(console, "SLACK_APP_TOKEN", "App-Level Token" + ("" if whole else " (Enter = messages only, no buttons)"),
                   saved("SLACK_APP_TOKEN"), secret=True, optional=not whole)
        if not app:
            console.say("   Messages only: run this again with the token to get the buttons and menus.")
            break
        try:
            slack.call(app, "apps.connections.open")
            console.say("   [ OK ] Buttons and menus: on - you can also type to the bot (menu, tasks, check ...)")
            break
        except slack.SlackError:
            console.say("   Slack does not accept this token. It is the App-Level Token (xapp-), with connections:write.")
        except requests.RequestException:
            raise SetupError("Slack cannot be reached from this PC right now - nothing was changed. Try again later.")
    on = True if whole else _yes(console, "Send your notifications to Slack from now on (instead of Telegram)?", True)
    return {"SLACK_BOT_TOKEN": token, "SLACK_CHANNEL": channel, "SLACK_USER": person["id"],
            "SLACK_APP_TOKEN": app, "NOTIFY_VIA": "slack" if on else "telegram"}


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


class Demo:
    """--demo: Telegram as the setup would find it, played here — any token of the right shape is
    'your bot', and the Start you are asked to press is 'seen' — so the whole conversation can be
    tried with made-up answers. Nothing leaves the PC."""
    BOT = "your_uni_bot"

    def __enter__(self):
        global telegram_bot, telegram_people, telegram_hello
        self.kept = (telegram_bot, telegram_people, telegram_hello)
        telegram_bot = lambda token: ("ok", self.BOT)                               # noqa: E731
        telegram_people = lambda token: [{"id": "123456789", "name": "You (a made-up account)"}]  # noqa: E731
        telegram_hello = lambda token, chat: "ok"                                   # noqa: E731
        return self

    def __exit__(self, *exc):
        global telegram_bot, telegram_people, telegram_hello
        telegram_bot, telegram_people, telegram_hello = self.kept
        return False


def preview(values: dict[str, str]) -> list[str]:
    """What .env would hold, a password or a token shown only as its length."""
    hidden = ("ZUJ_PASSWORD", "PORTAL_PASSWORD", "TELEGRAM_BOT_TOKEN")
    return [f"   {name}=" + (f"<{len(value)} characters, hidden>" if name in hidden and value else value)
            for name, value in values.items()]


def main(argv: list[str], console: Console | None = None) -> int:
    console = console or Console()
    if "--demo" in argv:
        console.say("TRY-OUT - answer with anything made up. Nothing is checked online, nothing is saved,")
        console.say("and your real settings are not touched.")
        console.say("")
        try:
            with Demo():
                values = converse(console, saved=lambda name: "")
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
    try:
        if "--slack" in argv:
            values = converse_slack(console)
        elif "--app" in argv:
            values = converse_tunnel(console)
        elif "--answers" in argv:
            source = argv[argv.index("--answers") + 1:][:1]
            if not source:
                raise SetupError("--answers needs the path of a JSON file.")
            with open(source[0], encoding="utf-8-sig") as f:
                values = from_answers(json.load(f))
        elif "--telegram" in argv or "--offline" in argv:
            values = converse(console, offline="--offline" in argv)
        else:
            values = converse_choice(console)
        private = write_env(values)
    except SetupError as e:
        console.say(f"[FAIL] {e}")
        return 1
    except (OSError, ValueError) as e:
        console.say(f"[FAIL] The answers could not be read or saved ({type(e).__name__}: {e}).")
        return 1
    except (KeyboardInterrupt, EOFError):
        console.say("\nStopped. Nothing was changed.")
        return 1
    console.say("")
    console.say(f"[ OK ] Saved to {paths.ENV_FILE.name}"
                + (" - only your Windows account can open it, and" if private else " -") + " it never leaves this PC.")
    if "--app" in argv:
        console.say("       Restart the bot to use it: powershell -ExecutionPolicy Bypass -File scripts\\setup_tasks.ps1 -SkipCheck")
        console.say("       Then pair your phone: .venv\\Scripts\\python -m uninotifier.web pair")
    if "--slack" in argv:
        console.say("       The 15-minute check uses it from its next run. For the bot's own reminders, start it")
        console.say("       again: powershell -ExecutionPolicy Bypass -File scripts\\setup_tasks.ps1 -SkipCheck")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
