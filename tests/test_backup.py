"""The state backup: data/ as a private repository of its own (gitsync.py)."""

import json
import shutil
import tempfile
from pathlib import Path

from uninotifier import failsafe


def test_state_backup_lives_in_its_own_repository():
    """The code repository never holds your state. gitsync --init makes data/ a git repository of its
    own that commits only the tracker and your own data — never sessions or caches — and each check
    commits a change (kept locally while there is no remote)."""
    import subprocess
    from uninotifier import gitsync
    repo = Path(tempfile.mkdtemp(prefix="uninotifier-backup-"))
    (repo / "saved_items.json").write_text('{"courses": {}}', encoding="utf-8")
    (repo / "gpa.json").write_text("{}", encoding="utf-8")
    (repo / "auth_state.json").write_text('{"cookies": "secret"}', encoding="utf-8")
    (repo / "logs").mkdir()
    (repo / "logs" / "monitor.log").write_text("x", encoding="utf-8")
    keep = gitsync.STATE_REPO
    gitsync.STATE_REPO = repo
    try:
        assert not gitsync.enabled()
        gitsync.sync_state()                                   # off: does nothing, creates nothing
        assert not (repo / ".git").exists()
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            assert gitsync.init() == 0 and gitsync.enabled()

        def tracked():
            return sorted(subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True).stdout.split())
        assert tracked() == [".gitignore", "gpa.json", "saved_items.json"], tracked()
        with contextlib.redirect_stdout(io.StringIO()):
            assert gitsync.init() == 0, "running --init again is harmless"
        (repo / "saved_items.json").write_text('{"courses": {"1": "x"}}', encoding="utf-8")
        (repo / "reminders.json").write_text("[]", encoding="utf-8")
        gitsync.sync_state()
        log_lines = subprocess.run(["git", "log", "--format=%s"], cwd=repo, capture_output=True, text=True).stdout.split("\n")
        assert log_lines[0] == gitsync.COMMIT_MESSAGE and "reminders.json" in tracked() and "auth_state.json" not in tracked()
        status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout
        assert status == "", status
        # data/.gitignore edited away, a session file even staged by hand: the backup still uploads only the tracker files
        (repo / ".gitignore").unlink()
        (repo / "portal_session.json").write_text('{"JSESSIONID": "secret"}', encoding="utf-8")
        (repo / "chat_cache.json").write_text('{"messages": {}}', encoding="utf-8")
        subprocess.run(["git", "add", "-f", "auth_state.json"], cwd=repo, capture_output=True)
        (repo / "gpa.json").write_text('{"base": 1}', encoding="utf-8")
        reported = []
        keep_report = failsafe.report
        failsafe.report = lambda kind, headline, detail="", **k: reported.append((kind, detail)) or True
        try:
            gitsync.sync_state()
        finally:
            failsafe.report = keep_report
        committed = subprocess.run(["git", "show", "--name-only", "--format=", "HEAD"], cwd=repo, capture_output=True,
                                   text=True).stdout.split()
        assert committed == ["gpa.json"], committed
        assert (repo / ".gitignore").read_text(encoding="utf-8") == gitsync.STATE_GITIGNORE, "put back as --init wrote it"
        assert not {"auth_state.json", "portal_session.json", "chat_cache.json"} & set(tracked()), tracked()
        assert reported and reported[0][0] == "gitsync:stray" and "auth_state.json" in reported[0][1], reported
    finally:
        gitsync.STATE_REPO = keep
        shutil.rmtree(repo, ignore_errors=True)


def test_the_state_backup_commits_only_what_is_worth_keeping():
    """Every check notes when it last looked for each mark. Committed each time, that filled the backup with about a
    thousand commits a day and hundreds of megabytes: a look time alone makes no commit, anything else does, and
    git is asked to pack what a commit added (a lock left by an interrupted run switches its own tidy-up off)."""
    import contextlib
    import io
    import subprocess
    from uninotifier import gitsync
    repo = Path(tempfile.mkdtemp(prefix="uninotifier-churn-"))
    keep = (gitsync.STATE_REPO, gitsync.run_bounded)
    gitsync.STATE_REPO = repo

    def state(checked, mark="7/10", when=5, read=1):
        record = {"grade": mark, "checked": checked, "since": when}
        data = {"grades": {"quiz-1": record}, "status_read": {"task-1": read}}
        (repo / "saved_items.json").write_text(json.dumps(data), encoding="utf-8")

    def commits():
        return int(subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=repo, capture_output=True,
                                  text=True).stdout)
    try:
        state(1)
        (repo / "gpa.json").write_text("{}", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            assert gitsync.init() == 0
        ran, real = [], gitsync.run_bounded
        gitsync.run_bounded = lambda cmd, *a, **k: ran.append(cmd) or real(cmd, *a, **k)
        state(2)
        gitsync.sync_state()
        assert commits() == 1 and not any("gc" in cmd for cmd in ran), "only the look time moved: nothing to keep"
        state(2, read=2)
        gitsync.sync_state()
        assert commits() == 1, "nor when only a task's page was read again"
        state(3, mark="9/10")
        gitsync.sync_state()
        assert commits() == 2, "a mark changed"
        tidy = [cmd for cmd in ran if "gc" in cmd]
        assert len(tidy) == 1 and "--auto" in tidy[0] and "gc.autoDetach=false" in tidy[0], tidy
        state(4, mark="9/10", when=6)
        gitsync.sync_state()
        assert commits() == 3, "another field is not a look time"
        (repo / "saved_items.json").write_text("{cut short", encoding="utf-8")
        gitsync.sync_state()
        assert commits() == 4, "a file that cannot be compared is committed as it is"
        assert all("maintenance.auto=false" in cmd for cmd in ran if "commit" in cmd), "packing has its own time limit"
        state(7, mark="9/10")
        gitsync.sync_state()
        (repo / "gpa.json").unlink()                    # deleted by hand: kept in the backup, and no reason to commit
        before = commits()
        state(8, mark="9/10")
        gitsync.sync_state()
        assert commits() == before, "a deleted file never brings the look-time commits back"
    finally:
        gitsync.STATE_REPO, gitsync.run_bounded = keep
        shutil.rmtree(repo, ignore_errors=True)


def test_the_state_backup_pushes_and_survives_a_bad_connection():
    """With a remote (a local bare repository stands in for the private GitHub one; nothing goes on the network):
    --init pushes the first snapshot, a check pushes a new commit and nothing when there is nothing new, a remote
    that cannot be reached only logs (the commit waits for the next run). A git that times out during a commit
    leaves no index.lock behind to block the next one; anything unexpected is told, never raised."""
    import contextlib
    import io
    import subprocess
    from uninotifier import gitsync
    home = Path(tempfile.mkdtemp(prefix="uninotifier-push-"))
    repo, remote = home / "data", home / "remote.git"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, capture_output=True)
    (repo / "saved_items.json").write_text('{"courses": {}}', encoding="utf-8")

    def on_remote():
        return subprocess.run(["git", "log", "--format=%s", "main"], cwd=remote, capture_output=True, text=True).stdout.split("\n")

    keep = (gitsync.STATE_REPO, gitsync.ROOT_DIR, gitsync.run_bounded, failsafe.bug)
    told = []
    gitsync.STATE_REPO, gitsync.ROOT_DIR = repo, home
    failsafe.bug = lambda area, headline, exc, detail="": told.append((area, type(exc).__name__)) or True
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            assert gitsync.init(str(remote)) == 0
        assert on_remote()[0] == "backup: first state snapshot"
        (repo / "saved_items.json").write_text('{"courses": {"1": "x"}}', encoding="utf-8")
        gitsync.sync_state()
        assert on_remote()[0] == gitsync.COMMIT_MESSAGE, "the new commit reached the remote"
        pushes = []
        real = gitsync.run_bounded
        gitsync.run_bounded = lambda cmd, timeout, env=None, cwd=None: (pushes.append(cmd) if "push" in cmd else None) or real(cmd, timeout, env, cwd)
        gitsync.sync_state()
        assert pushes == [], "nothing new: no push"

        # the remote is gone: the commit stays here, a warning is logged, nothing is raised
        gitsync.run_bounded = real
        subprocess.run(["git", "remote", "set-url", "origin", str(home / "missing.git")], cwd=repo, check=True)
        (repo / "saved_items.json").write_text('{"courses": {"2": "y"}}', encoding="utf-8")
        gitsync.sync_state()
        here = subprocess.run(["git", "log", "--format=%s", "-1"], cwd=repo, capture_output=True, text=True).stdout.strip()
        assert here == gitsync.COMMIT_MESSAGE and told == []
        with contextlib.redirect_stdout(io.StringIO()):
            assert gitsync.init(str(home / "missing.git")) == 1, "--init says when the first push failed"

        # a commit that times out: the lock it leaves is removed, so the next commit can run
        (repo / "saved_items.json").write_text('{"courses": {"3": "z"}}', encoding="utf-8")

        def slow_commit(cmd, timeout, env=None, cwd=None):
            if "commit" in cmd:
                (repo / ".git" / "index.lock").write_text("", encoding="utf-8")
                raise subprocess.TimeoutExpired(cmd, timeout)
            return real(cmd, timeout, env, cwd)
        gitsync.run_bounded = slow_commit
        gitsync.sync_state()
        assert not (repo / ".git" / "index.lock").exists() and told == []

        gitsync.run_bounded = lambda *a, **k: 1 / 0
        gitsync.sync_state()
        assert told == [("gitsync", "ZeroDivisionError")], told
    finally:
        gitsync.STATE_REPO, gitsync.ROOT_DIR, gitsync.run_bounded, failsafe.bug = keep
        shutil.rmtree(home, ignore_errors=True)
