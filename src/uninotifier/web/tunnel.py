"""
The tunnel: Tailscale Funnel (free for personal use) gives this PC a fixed https name, <pc>.<tailnet>.ts.net, and
relays it to the app on 127.0.0.1:WEB_PORT, so the phone opens the app from anywhere. The setup uses these to do
each step for the student instead of sending them to a manual:

  find()         tailscale.exe, wherever Windows put it (None: not installed)
  install()      installs it with winget, Windows' own installer (Windows asks the student to allow it)
  state()        signed in or not, as whom, this PC's https name, and the day Tailscale will sign it out
  shut()         why the app cannot be opened from outside just now, if it cannot (linkwatch)
  shared_account() a university sign-in: Tailscale puts everyone with that domain in one network
  sign_out()     `tailscale logout`, to sign in with another account
  sign_in()      `tailscale up`: a browser page opens to sign in (any Google, Microsoft or GitHub account)
  open_funnel()  `tailscale funnel --bg PORT`: the first time, it prints a link to allow Funnel and waits for it

Every call is an argument list (no shell) with fixed programs and a port that is a number: nothing typed by anyone
reaches a command line. Tailscale's own messages (its sign-in and Funnel links) go straight to the window.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

WAIT = 600                    # seconds a step may wait for the student (a sign-in page, the Funnel approval)
INSTALL_WAIT = 900
WINGET = ["winget", "install", "--id", "Tailscale.Tailscale", "-e",
          "--accept-package-agreements", "--accept-source-agreements"]
UNIVERSITY = ("zuj.edu.jo", "std-zuj.edu.jo")       # staff, students
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)       # the bot asks every minute: no window flashes
_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+ts\.net")


def find() -> str | None:
    """tailscale.exe: on PATH, else where its installer puts it."""
    found = shutil.which("tailscale")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if base and (Path(base) / "Tailscale" / "tailscale.exe").is_file():
            return str(Path(base) / "Tailscale" / "tailscale.exe")
    return None


def _ran(args: list[str], timeout: float, run=subprocess.run) -> bool:
    try:
        return run(args, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install(run=subprocess.run) -> bool:
    return _ran(WINGET, INSTALL_WAIT, run)


def state(exe: str, run=subprocess.run) -> dict:
    """{"on": signed in and running, "name": this PC's https name or ""}; {} when it cannot be read."""
    try:
        done = run([exe, "status", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=30, creationflags=NO_WINDOW)      # UTF-8 whatever the PC's language (names in Arabic)
        data = json.loads(done.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    me = data.get("Self") if isinstance(data.get("Self"), dict) else {}
    name = str(me.get("DNSName") or "").rstrip(".").lower()
    found = {"on": data.get("BackendState") == "Running", "name": name if _NAME.fullmatch(name) else ""}
    users = data.get("User") if isinstance(data.get("User"), dict) else {}
    user = users.get(str(me.get("UserID")))
    if isinstance(user, dict) and user.get("LoginName"):
        found["account"] = str(user["LoginName"])
    if re.match(r"\d{4}-\d{2}-\d{2}", str(me.get("KeyExpiry") or "")):    # the day Tailscale signs this PC out
        found["expires"] = str(me["KeyExpiry"])[:10]
    return found


def shut(exe: str, host: str, run=subprocess.run) -> str | None:
    """Why https://host cannot be opened from outside, as Tailscale says: "off" (not connected), "closed" (connected,
    the Funnel for this name off), "" when it can; None when Tailscale does not say."""
    now = state(exe, run)
    if not now:
        return None
    if not now["on"]:
        return "off"
    try:
        done = run([exe, "funnel", "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                   errors="replace", timeout=30, creationflags=NO_WINDOW)
        if done.returncode != 0:
            return None
        data = json.loads(done.stdout or "{}")
        allowed = {str(name).lower(): on for name, on in (data.get("AllowFunnel") or {}).items()}
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None
    return "" if allowed.get(f"{host.lower()}:443") else "closed"


def sign_in(exe: str, run=subprocess.run) -> bool:
    return _ran([exe, "up"], WAIT, run)


def shared_account(now: dict) -> bool:
    """Signed in with a university address: every student who does the same lands in one network with this PC."""
    domain = str(now.get("account") or "").rpartition("@")[2].lower()
    return any(domain == u or domain.endswith("." + u) for u in UNIVERSITY)


def sign_out(exe: str, run=subprocess.run) -> bool:
    return _ran([exe, "logout"], 60, run)


def open_funnel(exe: str, port: int, run=subprocess.run) -> bool:
    return _ran([exe, "funnel", "--bg", str(int(port))], WAIT, run)
