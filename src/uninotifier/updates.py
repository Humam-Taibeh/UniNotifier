"""
New versions of the project, and news from its developer — for a copy that was cloned with git.

Once a day the bot fetches the repository this copy was cloned from (its own `origin`: no address
is written here) and, when there is a newer RELEASE (a tag vX.Y.Z on the branch it follows; commits
that are not released yet reach nobody), says so ONCE per release: what is new — the entries of
NEWS.md that this copy does not have yet, written by the developer for the people who use the
project; the commit subjects when there are none — with Update Now. Nothing is ever installed
without that press.

Update Now: only a fast-forward of a clean copy (a file you changed yourself stops it, with its
name); the requirements are installed again when they changed; the new files must compile and every
module must load (tried in a separate process), or the copy goes back to the version it had. Then
the bot ends itself and its scheduled task starts it again on the new code (the monitor reads the
new code at its next check by itself).

NEWS.md, newest first:

    ## 2030-01-15 — A short title
    What changed or what people should know, in plain words.

A copy that was downloaded as a ZIP has no git history: it is not checked, and says how to update.
"""

import logging
import re
import subprocess
import sys
import time
from pathlib import Path

from uninotifier import fileio, gitsync, paths, selfheal
from uninotifier.notifier import escape_md, redact

log = logging.getLogger("uninotifier")

STATE_FILE = paths.DATA / "updates.json"
NEWS_FILE = "NEWS.md"
CHECK_EVERY = 24 * 3600
FIRST_CHECK_AFTER = 10 * 60          # after the bot starts: never in the way of its first minutes
GIT_TIMEOUT = 90
INSTALL_TIMEOUT = 15 * 60
START_TIMEOUT = 5 * 60               # loading every module of the new version (a slow PC compiles them first)
NEWS_SHOWN = 4                       # entries in one message
ENTRY_CHARS = 700
SUBJECTS_SHOWN = 8
_HEADING = re.compile(r"^##\s+(.+?)\s*$", re.M)
_VISIBLE = re.compile(r"^(feat|fix|perf)(\(.+?\))?:\s*", re.I)
_RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
# Run by the new version's Python in a process of its own (argv[1]: the project folder): every module is imported,
# from that folder. tools/ are run by hand and __main__ files run their command: neither is part of starting.
_START_CHECK = """
import ast, importlib, pkgutil, sys
from pathlib import Path
source = Path(sys.argv[1]) / "src"
sys.path.insert(0, str(source))
import uninotifier
assert Path(uninotifier.__file__).resolve().is_relative_to(source.resolve()), "another copy was loaded"
for module in pkgutil.walk_packages(uninotifier.__path__, "uninotifier."):
    if not module.name.startswith("uninotifier.tools") and not module.name.endswith("__main__"):
        importlib.import_module(module.name)
# the launchers (bot.py, monitor.py) are not run; what they import from the package must be there
for launcher in sorted(Path(sys.argv[1]).glob("*.py")):
    for node in ast.walk(ast.parse(launcher.read_bytes())):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "uninotifier":
            found = importlib.import_module(node.module)
            for alias in node.names:
                if not hasattr(found, alias.name):
                    raise ImportError(f"{launcher.name}: cannot import {alias.name} from {node.module}")
"""


class UpdateError(Exception):
    """Why an update could not be done, in words for the app."""


# ---------------------------------------------------------------- git

def _git(*args: str, timeout: float = GIT_TIMEOUT, root: Path | None = None) -> subprocess.CompletedProcess:
    return gitsync.run_bounded(["git", *args], timeout, cwd=root or paths.ROOT)


def _out(*args: str, root: Path | None = None) -> str | None:
    """A git command's output; None when it failed."""
    try:
        res = _git(*args, root=root)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout.strip() if res.returncode == 0 else None


def head(root: Path | None = None) -> str | None:
    """The version on disk (its commit), or None when this copy is not a clone."""
    sha = _out("rev-parse", "HEAD", root=root or paths.ROOT)
    return sha if sha and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def is_clone(root: Path | None = None) -> bool:
    """A git clone with a branch that follows a remote one."""
    root = root or paths.ROOT
    return (root / ".git").exists() and bool(_out("rev-parse", "--abbrev-ref", "@{u}", root=root))


# ---------------------------------------------------------------- news

def parse_news(text: str) -> list[dict]:
    """NEWS.md -> [{"id" (the heading), "title", "text"}], in the file's order."""
    entries = []
    marks = list(_HEADING.finditer(text or ""))
    for mark, following in zip(marks, [*marks[1:], None]):
        body = text[mark.end():following.start() if following else len(text)].strip()
        entries.append({"id": mark.group(1), "title": mark.group(1), "text": body})
    return entries


def new_entries(remote: str, local: str) -> list[dict]:
    """The entries of the remote NEWS.md that this copy's NEWS.md does not have."""
    have = {entry["id"] for entry in parse_news(local)}
    return [entry for entry in parse_news(remote) if entry["id"] not in have]


def visible_subjects(subjects: list[str]) -> list[str]:
    """Commit subjects a user would care about (feat / fix / perf), without the prefix."""
    return [_VISIBLE.sub("", s).strip() for s in subjects if _VISIBLE.match(s)]


def message(found: dict) -> str:
    """The one message about a new version."""
    lines = ["*A new version of UniNotifier is ready*"]
    for entry in found["news"][:NEWS_SHOWN]:
        body = entry["text"] if len(entry["text"]) <= ENTRY_CHARS else entry["text"][:ENTRY_CHARS].rstrip() + "…"
        lines += ["", f"*{escape_md(entry['title'])}*"] + ([escape_md(body)] if body else [])
    if len(found["news"]) > NEWS_SHOWN:
        lines.append(f"… and {len(found['news']) - NEWS_SHOWN} more in `{NEWS_FILE}`")
    if not found["news"]:
        subjects = visible_subjects(found["subjects"])
        if subjects:
            lines += ["", "*What changed:*"] + [f"• {escape_md(s)}" for s in subjects[:SUBJECTS_SHOWN]]
            if len(subjects) > SUBJECTS_SHOWN:
                lines.append(f"… and {len(subjects) - SUBJECTS_SHOWN} more")
        else:
            lines += ["", "Small improvements under the hood."]
    lines += ["", "Install it in the app's Settings: it restarts the bot, about a minute. Your settings and data stay as they are."]
    return "\n".join(lines)


def _remote(root: Path | None = None) -> str | None:
    """The name of the remote the branch follows ("origin")."""
    upstream = _out("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", root=root)
    return upstream.split("/", 1)[0] if upstream and "/" in upstream else None


def releases(root: Path | None = None) -> list[str] | None:
    """The commits released on the branch this copy follows (tags vX.Y.Z), oldest version first; None when the remote
    cannot be asked. Asked of the remote itself, so a withdrawn release is gone and no tag of yours is touched."""
    remote = _remote(root)
    listed = _out("ls-remote", "--tags", remote, root=root) if remote else None
    if listed is None:
        return None
    commits: dict = {}
    for line in listed.splitlines():
        sha, _, ref = line.partition("\t")
        name, _, peeled = ref.removeprefix("refs/tags/").partition("^{}")
        match = _RELEASE.fullmatch(name)
        if match and (name not in commits or peeled or ref.endswith("^{}")):    # "^{}": the commit of an annotated tag
            commits[name] = (tuple(map(int, match.groups())), sha)
    return [sha for _, sha in sorted(commits.values())
            if _out("merge-base", "--is-ancestor", sha, "@{u}", root=root) is not None]


# ---------------------------------------------------------------- the check

def load() -> dict:
    try:
        import json
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _fetch(root: Path) -> bool:
    try:
        return _git("fetch", "--quiet", root=root).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def look(root: Path | None = None) -> dict | None:
    """Fetch, and say what is waiting: {"sha", "behind", "news", "subjects"} of the latest release — None when
    this copy is not a clone or the remote could not be reached; "behind" 0 when it is up to date."""
    root = root or paths.ROOT
    if not is_clone(root) or not _fetch(root):
        return None
    found = releases(root)
    if found is None:
        return None
    release = found[-1] if found else _out("rev-parse", "HEAD", root=root)
    behind, sha = _out("rev-list", "--count", f"HEAD..{release}", root=root), release
    if behind is None or not sha or not behind.isdigit():
        return None
    try:
        local = (root / NEWS_FILE).read_text(encoding="utf-8")
    except OSError:
        local = ""
    subjects = (_out("log", "--format=%s", f"HEAD..{release}", root=root) or "").splitlines()
    return {"sha": sha, "behind": int(behind), "subjects": subjects,
            "news": new_entries(_out("show", f"{release}:{NEWS_FILE}", root=root) or "", local)}


def due(now: float | None = None, state: dict | None = None) -> bool:
    now = time.time() if now is None else now
    return now - (load() if state is None else state).get("checked", 0) >= CHECK_EVERY


def check(send, now: float | None = None, root: Path | None = None) -> dict | None:
    """The daily look. `send(text)` is called once per new version. Returns what was found."""
    now = time.time() if now is None else now
    state = load()
    found = look(root)
    state["checked"] = now
    if found and found["behind"] and state.get("told") != found["sha"]:
        if send(message(found)):
            state["told"] = state["offered"] = found["sha"]
            log.info("Update: told about %s (%d commits behind)", found["sha"][:7], found["behind"])
    _save(state)
    return found


def _save(state: dict) -> None:
    try:
        fileio.write_json_atomic(STATE_FILE, state)
    except OSError:
        log.warning("Update: could not save the check's state")


def offer(sha: str) -> None:
    """The version the app's Update now stands for (what its Settings showed): that one — the version whose news you
    read — is what the press installs, never something pushed after it."""
    state = load()
    state["offered"] = sha
    _save(state)


def offered() -> str | None:
    sha = load().get("offered")
    return sha if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) else None


# ---------------------------------------------------------------- the update

INSECURE = ("http://", "git://")         # anyone on the same network could change the code on its way


def source(root: Path | None = None) -> str | None:
    """The address the new version would come from (the remote the branch follows), or None."""
    upstream = _out("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", root=root)
    if not upstream or "/" not in upstream:
        return None
    return _out("remote", "get-url", upstream.split("/", 1)[0], root=root)


def start_problem(root: Path, python: str | None = None) -> str | None:
    """Why the version in `root` would not start — a launcher that does not compile, or a module that does not load
    (tried in a new process, so nothing of the running bot is touched) — or None."""
    broken = selfheal.code_problem(root)
    if broken:
        return broken
    if not (root / "src" / "uninotifier").is_dir():
        return None
    try:
        done = gitsync.run_bounded([python or sys.executable, "-B", "-c", _START_CHECK, str(root)], START_TIMEOUT, cwd=root)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"it could not be tried ({type(e).__name__})"
    if done.returncode == 0:
        return None
    log.error("Update: the new version does not load: %s", redact(done.stderr.strip()[-1500:]))
    lines = done.stderr.strip().splitlines()
    return redact(lines[-1])[:200] if lines else f"it stopped with code {done.returncode}"


def apply(root: Path | None = None, python: str | None = None, expected: str | None = None) -> str:
    """Bring this copy to the latest release. Returns one line about what was done; raises
    UpdateError with the reason when nothing was changed (the copy is as it was).
    Code is installed only from an address that is protected on its way here (https, ssh, or a
    folder on this PC): one over plain http:// or git:// is refused before anything is fetched.
    `expected` (the version the button was offered for): exactly that commit is installed — never one
    released after the message was read — and only while it is still a release on the remote branch."""
    root = root or paths.ROOT
    if not is_clone(root):
        raise UpdateError("this copy was not cloned with git — download the new ZIP as the README's *Updating* says")
    if (source(root) or "").strip().lower().startswith(INSECURE):
        raise UpdateError("this copy follows an address without encryption (http:// or git://) — "
                          "clone it again from the https address in the README")
    changed = _out("status", "--porcelain", "--untracked-files=no", root=root)
    if changed is None:
        raise UpdateError("git could not read this copy")
    if changed:
        names = ", ".join(f"`{line.split(maxsplit=1)[-1]}`" for line in changed.splitlines()[:5])
        raise UpdateError(f"you changed project files yourself ({names}) — update by hand with `git pull`")
    old = _out("rev-parse", "HEAD", root=root)
    if not old or not _fetch(root):
        raise UpdateError("GitHub could not be reached — try again later")
    found = releases(root)
    if found is None:
        raise UpdateError("GitHub could not be reached — try again later")
    if expected and expected not in found:
        raise UpdateError("the version I offered is no longer the one on GitHub — look for the new version again in the app's Settings")
    target = expected or (found[-1] if found else None)
    if not target or _out("rev-list", "--count", f"HEAD..{target}", root=root) == "0":
        return "Already on the newest version."
    if _out("merge", "--ff-only", "--quiet", target, root=root) is None:
        raise UpdateError("this copy has commits of its own — update by hand with `git pull`")
    requirements_changed = bool(_out("diff", "--name-only", old, "HEAD", "--", "requirements.txt", "constraints.txt",
                                     root=root))

    def pip_install() -> subprocess.CompletedProcess:
        return gitsync.run_bounded([python or sys.executable, "-m", "pip", "install", "--quiet",
                                    "--disable-pip-version-check", "-r", "requirements.txt"], INSTALL_TIMEOUT, cwd=root)

    def back(reason: str) -> UpdateError:
        _out("reset", "--hard", "--quiet", old, root=root)          # the copy was clean: nothing of yours is lost
        if requirements_changed:                                    # ... and its own packages again, not the new ones
            try:
                pip_install()
            except (OSError, subprocess.TimeoutExpired):
                log.warning("Update: the old requirements could not be put back — run `pip install -r requirements.txt`")
        return UpdateError(reason + " — the copy is back on the version it had")

    if requirements_changed:
        try:
            installed = pip_install()
        except (OSError, subprocess.TimeoutExpired):
            raise back("the new requirements could not be installed") from None
        if installed.returncode != 0:
            log.error("Update: pip failed: %s", installed.stderr.strip()[-400:])
            raise back("the new requirements could not be installed")
        try:                                # a new Playwright needs its own Chromium; nothing to do when it is there
            gitsync.run_bounded([python or sys.executable, "-m", "playwright", "install", "chromium"],
                                INSTALL_TIMEOUT, cwd=root)
        except (OSError, subprocess.TimeoutExpired):
            log.warning("Update: the browser could not be refreshed — run `python -m playwright install chromium`")
    if expected and _out("rev-parse", "HEAD", root=root) != expected:
        raise back("the copy did not land on the version I offered")
    broken = start_problem(root, python)
    if broken:
        raise back("the new version does not start (" + broken.replace("`", "'") + ")")
    new = _out("rev-parse", "--short", "HEAD", root=root) or "the newest version"
    log.info("Update: %s -> %s", old[:7], new)
    return f"Updated to `{new}`."
