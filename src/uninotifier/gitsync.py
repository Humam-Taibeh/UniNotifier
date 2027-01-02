"""
Cloud backup of the tracker state — opt-in, into a private repository of its own.

The code repository never holds your state: data/ is git-ignored. To keep an
off-PC copy, make data/ a git repository of its own (once):

    python -m uninotifier.gitsync --init https://github.com/<you>/<private-repo>.git

From then on, when one of the backed-up files (saved_items.json, gpa.json,
reminders.json — never sessions or secrets) has changed, each check commits and
pushes it. A file whose only change is when something was last looked at
(VOLATILE) is not worth a commit. After a commit git packs the repository when
it needs to: the lock an interrupted run leaves behind switches git's own tidy-up
off for good, so it is asked for by name. The files are added by name, so an
edited or deleted data/.gitignore can never let a session in (the .gitignore
itself is put back). Never raises and never blocks long: with no network (or no
remote yet) the commit simply stays local and is pushed by the first run that
has a connection. Without data/.git, nothing happens.

"Never blocks long" needs care on Windows: a stalled HTTPS push leaves git's
helpers (git-remote-https, the credential manager) holding the output pipes,
and subprocess.run's timeout then waits for them forever — a 60 s timeout
once held the run lock for 13 minutes and made the scheduler skip the next
checks. So git writes to temporary files instead of pipes, a timeout kills
the whole process tree, git itself gives up on a transfer that stalls, and
the credential manager may never open a window.
"""

import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from uninotifier import failsafe, paths

log = logging.getLogger("uninotifier")

ROOT_DIR = paths.ROOT
STATE_REPO = paths.DATA        # the backup repository: data/ itself, once --init has made it one
# What the backup repository commits: everything else in data/ is a cache, a session or a secret.
BACKED_UP = ("saved_items.json", "gpa.json", "reminders.json")
STATE_GITIGNORE = ("# UniNotifier state backup: only the files listed with ! are committed;\n"
                   "# sessions, cookies, caches and logs never leave this PC.\n*\n!.gitignore\n"
                   + "".join(f"!{name}\n" for name in BACKED_UP))
ALLOWED = (".gitignore", *BACKED_UP)   # the only names a backup commit may ever hold — whatever data/.gitignore says
COMMIT_MESSAGE = "sync: update tracker state"
# per file: (section, field) of its records that is new on every check and says nothing worth keeping
VOLATILE = {"saved_items.json": ("grades", "checked")}     # when each mark was last looked for
# whole sections of such times: when a task was last read, when the saved files were last looked over
VOLATILE_SECTIONS = {"saved_items.json": ("status_read", "probed")}
GIT_TIMEOUT = 45
GC_TIMEOUT = 600               # seconds a packing may take (the first one of a long-neglected repository)
# abort a transfer slower than 1 KB/s for 20 s, instead of waiting on a dead connection
STALL_OPTIONS = ("-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=20")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                       creationflags=NO_WINDOW)
    else:
        proc.kill()


def run_bounded(cmd: list[str], timeout: float, env: dict | None = None,
                cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run cmd; past `timeout` kill it and everything it started, then raise
    subprocess.TimeoutExpired. Output goes through temporary files, so a
    child left behind can't keep the wait open."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, cwd=cwd or ROOT_DIR, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=err, env=env, creationflags=NO_WINDOW)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            raise
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(cmd, code, out.read().decode("utf-8", "replace"),
                                           err.read().decode("utf-8", "replace"))


def _git(*args: str, timeout: int = GIT_TIMEOUT, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """git in the backup repository, with a hard time limit. Raises subprocess.TimeoutExpired."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0",   # fail instead of hanging on a credential prompt
           "GCM_INTERACTIVE": "never"}                 # ... or on a credential-manager window
    return run_bounded(["git", *STALL_OPTIONS, *args], timeout, env, cwd or STATE_REPO)


def enabled() -> bool:
    """The backup is on when data/ is a git repository of its own (see --init)."""
    return (STATE_REPO / ".git").is_dir()


def _stage() -> list[str]:
    """Stage the backed-up files BY NAME — never `add -A` on the folder: data/ also holds the Microsoft sign-in
    cookies, the portal session and the app's own files, and a .gitignore that was edited or deleted must not
    be able to send them to GitHub. Anything else found staged (an old index, a hand-made `git add`) is taken out
    again and you are told. The staged backed-up names."""
    present = [name for name in ALLOWED if (STATE_REPO / name).exists()]
    if present:
        _git("add", "-A", "--", *present)
    staged = [n for n in _git("diff", "--cached", "--name-only").stdout.splitlines() if n.strip()]
    stray = [n for n in staged if n not in ALLOWED]
    if stray:
        _git("rm", "--cached", "-q", "--ignore-unmatch", "--", *stray)
        failsafe.report("gitsync:stray", "The cloud backup kept files out that must never leave this PC",
                        detail="Not uploaded: " + ", ".join(stray[:10]) + ". Only " + ", ".join(BACKED_UP)
                               + " are ever backed up.", wait=False)
    return [n for n in staged if n in ALLOWED]


def _meaning(name: str, text: str):
    """A backed-up file's content without what only says when something was last looked at."""
    data = json.loads(text)
    section, field = VOLATILE[name]
    for record in (data.get(section) or {}).values():
        record.pop(field, None)
    for section in VOLATILE_SECTIONS.get(name, ()):
        data.pop(section, None)
    return data


def _worth_a_commit() -> bool:
    """Whether a backed-up file says something the last commit does not."""
    for line in _git("status", "--porcelain", "--", *ALLOWED).stdout.splitlines():
        name = line[3:].strip()
        if not name or not (STATE_REPO / name).exists():     # a deletion is never staged: the backup keeps its copy
            continue
        if name not in VOLATILE:
            return True
        last = _git("show", f"HEAD:{name}")
        if last.returncode != 0:
            return True                          # never committed yet
        try:
            now = (STATE_REPO / name).read_text(encoding="utf-8")
            if _meaning(name, last.stdout) != _meaning(name, now):
                return True
        except (OSError, ValueError, AttributeError):
            return True                          # it cannot be compared: kept as it is
    return False


def _tidy() -> None:
    """Pack the repository when git says it is due (a no-op otherwise). Stopped half-way it loses nothing."""
    try:
        _git("-c", "gc.autoDetach=false", "gc", "--auto", "--quiet", timeout=GC_TIMEOUT)
    except subprocess.TimeoutExpired:
        log.warning("Packing the state backup took over %d s — tried again after the next commit", GC_TIMEOUT)


def sync_state() -> None:
    try:
        if not enabled():
            return
        ignore = STATE_REPO / ".gitignore"
        if not ignore.is_file() or ignore.read_text(encoding="utf-8", errors="replace") != STATE_GITIGNORE:
            ignore.write_text(STATE_GITIGNORE, encoding="utf-8")       # deleted or edited: put back as --init wrote it

        if _git("diff", "--cached", "--name-only").stdout.strip() or _worth_a_commit():
            if not _stage():
                return
            # git's own tidy-up would run inside the commit, under its short limit: _tidy does it, with its own
            res = _git("-c", "maintenance.auto=false", "-c", "gc.auto=0", "commit", "-m", COMMIT_MESSAGE)
            if res.returncode != 0:
                log.warning("git commit failed: %s", (res.stderr or res.stdout).strip()[:200])
                return
            log.info("State committed (%s)", COMMIT_MESSAGE)
            _tidy()

        if not _git("remote").stdout.strip():
            log.info("No git remote configured — backup stays local")
            return

        upstream = _git("rev-list", "--count", "@{u}..HEAD")
        if upstream.returncode == 0:
            if upstream.stdout.strip() == "0":
                return
            push = _git("push")
        else:  # branch has no upstream yet
            push = _git("push", "-u", "origin", "HEAD")

        if push.returncode == 0:
            log.info("State pushed to remote")
        else:
            log.warning("git push failed (offline?) — will retry next run: %s",
                        (push.stderr or "").strip()[:200])
    except subprocess.TimeoutExpired as e:
        if {"add", "commit"} & set(e.cmd):
            # the killed git can't remove its own index lock; left behind, it would block every later commit
            (STATE_REPO / ".git" / "index.lock").unlink(missing_ok=True)
        log.warning("git %s timed out after %g s (slow or no connection to GitHub) — "
                    "the state stays committed locally and is pushed by a later run",
                    " ".join(a for a in e.cmd[1:] if a not in STALL_OPTIONS), e.timeout)
    except Exception as e:
        log.exception("Git state sync failed — continuing")
        failsafe.bug("gitsync", "The cloud backup to GitHub failed", e,
                     "Your tracker state stays on this PC only until it is fixed.")


def init(remote: str | None = None) -> int:
    """Make data/ the backup repository (idempotent): its own .gitignore, a first commit,
    and — given a remote — a push. A credential-account pin of the code repository is
    copied, so a credential manager holding several GitHub accounts never shows a picker."""
    def ok(res: subprocess.CompletedProcess, what: str) -> bool:
        if res.returncode != 0:
            print(f"{what} failed: {(res.stderr or res.stdout).strip()[:300]}")
        return res.returncode == 0

    STATE_REPO.mkdir(parents=True, exist_ok=True)
    if not enabled() and not ok(_git("init", "-b", "main"), "git init"):
        return 1
    (STATE_REPO / ".gitignore").write_text(STATE_GITIGNORE, encoding="utf-8")
    pin = _git("config", "--get", "credential.https://github.com.username", cwd=ROOT_DIR).stdout.strip()
    if pin:
        _git("config", "--local", "credential.https://github.com.username", pin)
    for key, fallback in (("user.name", "UniNotifier"), ("user.email", "uninotifier@localhost")):
        if not _git("config", "--get", key).stdout.strip():      # a PC where git was never given a name
            _git("config", "--local", key, fallback)
    if _stage() and not ok(_git("commit", "-m", "backup: first state snapshot"), "git commit"):
        return 1
    if remote:
        has_origin = _git("remote", "get-url", "origin").returncode == 0
        if not ok(_git("remote", "set-url" if has_origin else "add", "origin", remote), "git remote"):
            return 1
        if not ok(_git("push", "-u", "origin", "HEAD", timeout=120), "git push"):
            print("The backup repository is set up; the push is retried by every check.")
            return 1
    print(f"State backup is on: {STATE_REPO}" + (f" -> {remote}" if remote else " (local only: add a remote with --init <url>)"))
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] != "--init" or len(args) > 2:
        sys.exit("Usage: python -m uninotifier.gitsync --init [https://github.com/<you>/<private-repo>.git]")
    sys.exit(init(args[1] if len(args) == 2 else None))
