"""The repository itself: settings, the doctor, the READMEs, the license, what a new student gets."""

from support import (_fresh_failsafe, _HOME, OUTBOX, PUBLIC_REPO, REPO_PATH, _with_env)

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from uninotifier import archive
from uninotifier import failsafe
from uninotifier import paths


def test_every_test_file_is_run():
    """A topic file that the runner does not list would never run: every tests/test_*.py but the
    runner itself is one of its TOPICS, and no test function is defined twice."""
    import ast
    tests_dir = Path(__file__).resolve().parent
    runner = (tests_dir / "test_architecture.py").read_text(encoding="utf-8")
    topics = {path.stem for path in tests_dir.glob("test_*.py")} - {"test_architecture"}
    assert topics and all(f'"{topic}"' in runner for topic in topics), sorted(topics)
    names = [node.name for topic in sorted(topics)
             for node in ast.parse((tests_dir / f"{topic}.py").read_text(encoding="utf-8")).body
             if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    assert len(names) == len(set(names)) and len(names) > 100, len(names)
    lengths = {topic: len((tests_dir / f"{topic}.py").read_text(encoding="utf-8").splitlines()) for topic in topics}
    assert max(lengths.values()) < 2000, f"split the longest one: {lengths}"


def test_the_project_map_points_at_files_that_exist():
    """docs/PROJECT_MAP.md names each feature's code and tests: a path or test topic that no longer exists
    (a file renamed or removed without the map) fails here, so the map never goes stale quietly."""
    root = Path(__file__).resolve().parent.parent
    text = (root / "docs" / "PROJECT_MAP.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| ") and not line.startswith(("| Feature", "|---"))]
    assert len(rows) >= 15, len(rows)
    for row in rows:
        code, tests = row.split("|")[3], row.split("|")[4]
        for path in re.findall(r"`([^`]+)`", code):
            assert (root / path).exists(), f"the map names {path}, which does not exist"
        for topic in re.findall(r"`([^`]+)`", tests):
            assert (root / "tests" / f"{topic}.py").exists(), f"the map names the test topic {topic}, which does not exist"


def test_the_agent_rules_stay_short_and_true():
    """AGENTS.md is read at the start of every session: it stays short, keeps its sections, and every file it names
    exists (a bare module name such as `feed.py` is one of the package's; the owner's private files and folders
    are named but not in the repository)."""
    root = Path(__file__).resolve().parent.parent
    text = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 200, "AGENTS.md is read every session: keep it short"
    for section in ("## Commands", "## Invariants", "## Authorship", "## Conventions", "## Daily rules", "## Do not touch"):
        assert section in text, section
    private = {".env", "schedule.json", "assets/", "data/", "data/logs/", ".local/PLAN.md"}
    for path in re.findall(r"`((?:[\w.-]+/)*[\w.-]+\.(?:py|md|txt|json|ps1|toml)|(?:[\w.-]+/)+)`", text):
        if path not in private:
            places = [root / path] + ([root / "src" / "uninotifier" / path] if "/" not in path else [])
            assert any(place.exists() for place in places), f"AGENTS.md names {path}, which does not exist"
    assert "tests\\test_architecture.py" in text and "-m pyflakes src tests monitor.py bot.py" in text


def test_the_license_is_noncommercial():
    """The license file is the PolyForm Noncommercial text with the author's notice, and the README says so."""
    text = (paths.ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("# PolyForm Noncommercial License 1.0.0") and "Required Notice: Copyright (c)" in text
    assert "MIT License" not in text
    readme = (paths.ROOT / "README.md").read_text(encoding="utf-8")
    assert "license-PolyForm%20Noncommercial" in readme and "License: MIT" not in readme


def test_modules_import_quietly_and_names_resolve():
    """Importing any module is side-effect free (a tool once sent a message on
    import), and every `module.name` the code uses exists — the checks a split or a
    rename can silently break (the showcase tool lost monitor.deliver that way)."""
    import ast
    import importlib
    import subprocess

    probe = (
        "import importlib, pkgutil, socket, sys\n"
        "def blocked(*a, **k): raise AssertionError('network used while importing')\n"
        "socket.socket.connect = blocked\n"
        "socket.create_connection = blocked\n"
        "import uninotifier\n"
        "for m in pkgutil.walk_packages(uninotifier.__path__, 'uninotifier.'):\n"
        "    importlib.import_module(m.name)\n"
    )
    # ... and touches no file: the child imports everything into an empty state folder, which must
    # stay empty (a module that once read schedule.json at import wrote schedule.last_good.json)
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120,
                              env={**os.environ, "UNINOTIFIER_DATA": empty})
        assert done.returncode == 0 and not done.stdout.strip(), (done.stdout + done.stderr)[-600:]
        written = sorted(p.name for p in Path(empty).rglob("*"))
        assert written == [], ("importing wrote into the state folder", written)

    root = Path(importlib.import_module("uninotifier").__file__).parent
    missing = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and (node.module or "").startswith("uninotifier"):
                for a in node.names:
                    try:
                        mod = importlib.import_module(f"{node.module}.{a.name}")
                    except ImportError:
                        continue                       # a plain name, not a submodule
                    aliases[a.asname or a.name] = mod
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id in aliases and not hasattr(aliases[node.value.id], node.attr)):
                missing.append(f"{path.relative_to(root)}:{node.lineno} {node.value.id}.{node.attr}")
    assert not missing, missing


def test_settings_are_checked_before_anything_runs():
    """A missing or still-example setting stops a run with a plain list of what to fix (exit code 2):
    in the log, and in the app — never a traceback."""
    from uninotifier import envcheck
    assert envcheck.problems() == [], envcheck.problems()        # the made-up .env is complete

    # values copied unchanged from .env.example count as not set
    example = {k: v for k, v in __import__("dotenv").dotenv_values(paths.ENV_EXAMPLE).items() if v}
    for name in ("ZUJ_USERNAME", "ZUJ_PASSWORD"):
        assert name not in example or _with_env({name: example[name]}, lambda n=name: envcheck.value(n)) == "", name
    for raw in ("your_password", "https://hc-ping.com/your-check-uuid", "https://x.org/class/<class-id>/a",
                "C:\\path\\to\\your\\semester\\folder", "..."):
        assert _with_env({"HEALTHCHECK_URL": raw}, lambda: envcheck.value("HEALTHCHECK_URL")) == "", raw
    assert _with_env({"ZUJ_PASSWORD": " s3cret "}, lambda: envcheck.value("ZUJ_PASSWORD")) == "s3cret"

    # who needs what: the bot runs without the Moodle password, the check doesn't
    missing = _with_env({"ZUJ_PASSWORD": ""}, lambda: (envcheck.problems("bot"), envcheck.problems("monitor")))
    assert missing[0] == [] and len(missing[1]) == 1 and missing[1][0].startswith("ZUJ_PASSWORD is not set"), missing
    shape = _with_env({"WEB_HOST": "https://my-pc/", "ZUJ_USERNAME": "no-at-sign"}, envcheck.problems)
    assert any(p.startswith("WEB_HOST doesn't look right") for p in shape)
    assert any(p.startswith("ZUJ_USERNAME doesn't look right") for p in shape), shape
    warned = _with_env({"PORTAL_USERNAME": "u1234567", "PORTAL_PASSWORD": "", "CAMBRIDGE_UNTIL": "2020-01-31",
                        "CAMBRIDGE_ASSIGNMENTS_URL": "", "ARCHIVE_ROOT": "relative\\folder"}, envcheck.warnings)
    assert len(warned) == 4 and envcheck.problems() == [], warned

    # require(): the run ends with exit code 2 and the list; the app is told once
    _fresh_failsafe()

    def stopped(role):
        import contextlib
        import io
        try:
            with contextlib.redirect_stderr(io.StringIO()):      # the console copy of the list
                envcheck.require(role)
        except SystemExit as e:
            return e.code
        return None
    assert stopped("monitor") is None
    assert _with_env({"ZUJ_PASSWORD": ""}, lambda: stopped("monitor")) == envcheck.EXIT_CONFIG
    failsafe.wait_idle()
    assert len(OUTBOX) == 1 and "ZUJ\\_PASSWORD is not set" in OUTBOX[0], OUTBOX
    assert _with_env({"ZUJ_PASSWORD": ""}, lambda: stopped("monitor")) == envcheck.EXIT_CONFIG
    failsafe.wait_idle()
    assert len(OUTBOX) == 1, "repeated runs with the same mistake are held back"
    text = envcheck.report(["X is not set - y."])
    assert "  - X is not set - y." in text and str(paths.ENV_FILE) in text and "uninotifier.doctor" in text


def test_the_setup_asks_four_things_and_writes_the_settings_file():
    """setup.py: a new student answers in the console and never edits a file. Each answer is asked again until it
    has the right shape, a password is never shown, and what is written to .env is read back to prove every value
    survived. Run again, Enter keeps what is saved; --demo tries it all and writes nothing; --answers takes a file of
    answers and refuses a wrong one, changing nothing."""
    from dotenv import dotenv_values
    from uninotifier import envcheck, setup

    class Script(setup.Console):
        def __init__(self, answers):
            self.answers, self.said, self.asked = list(answers), [], []

        def say(self, text=""):
            self.said.append(text)

        def ask(self, prompt, secret=False):
            self.asked.append((prompt, secret))
            if not self.answers:
                raise EOFError                  # what input() raises when the window is closed half-way
            return self.answers.pop(0)

    nothing = lambda name: ""                                   # noqa: E731 — no .env yet
    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-setup-"))
    keep = (setup.restrict, paths.ENV_FILE)
    setup.restrict = lambda path: True
    try:
        # --- what is written: every explanation of .env.example stays, only the values change
        env = tmp / ".env"
        tricky = {"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "p#ss w'ord \"x\" back\\slash",
                  "WEB_HOST": "my-pc.tail1234.ts.net", "PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "كلمة $ign=100%",
                  "AUTO_CHECK_IN": "true"}
        assert setup.write_env(tricky, env) is True
        assert {k: dotenv_values(env)[k] for k in tricky} == tricky, "read back exactly, by the reader the program uses"
        text = env.read_text(encoding="utf-8")
        example = paths.ENV_EXAMPLE.read_text(encoding="utf-8")
        assert [l for l in text.splitlines() if l.startswith("#")] == [l for l in example.splitlines() if l.startswith("#")]
        assert "ZUJ_USERNAME=209900001@std-zuj.edu.jo\n" in text and "your_password" not in text
        assert setup.quoted("plain-1.2") == "plain-1.2" and setup.quoted("a b") == "'a b'" and setup.quoted("") == ""
        # an .env that is already there keeps everything else it holds
        env.write_text(text.replace("HEALTHCHECK_URL=", "HEALTHCHECK_URL=https://hc-ping.com/made-up", 1)
                       + "# my own note\nMY_OWN=1\n", encoding="utf-8")
        setup.write_env({"ZUJ_PASSWORD": "another one", "WEB_PORT": "8800"}, env)
        again = dotenv_values(env)
        assert again["ZUJ_PASSWORD"] == "another one" and again["HEALTHCHECK_URL"] == "https://hc-ping.com/made-up"
        assert again["MY_OWN"] == "1" and again["WEB_PORT"] == "8800" and "# my own note" in env.read_text(encoding="utf-8")
        # a value the file format would change is refused, and the file is put back as it was
        before = env.read_text(encoding="utf-8")
        try:
            setup.write_env({"ZUJ_PASSWORD": "${HOME}x"}, env)
            raise AssertionError("a value that does not survive must be refused")
        except setup.SetupError as e:
            assert "ZUJ_PASSWORD" in str(e) and "Nothing was changed" in str(e)
        assert env.read_text(encoding="utf-8") == before
        assert setup.render("A=1\nB=2\n", {"B": "x y", "C": "3"}) == "A=1\nB='x y'\n\n# Added by the setup\nC=3\n"

        # --- the conversation (offline: the phone part is left for --app, its own test)
        console = Script(["not-an-email", "209900001@std-zuj.edu.jo",       # 1: asked again until it is an e-mail
                          "", "pa ss#1",                                    # 2: needed
                          "209900001", "portal pw", "y"])                   # 3: the portal and automatic check-in
        values = setup.converse(console, offline=True, saved=nothing)
        assert values == {"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "pa ss#1",
                          "PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "portal pw", "AUTO_CHECK_IN": "true"}, values
        assert console.answers == []
        said = "\n".join(console.said)
        for line in ("it should be an e-mail address", "This one is needed.", "Skipped (offline)", "setup --app",
                     "DISCLAIMER.md", "1/4", "4/4"):
            assert line in said, line
        hidden_prompts = [prompt.strip() for prompt, hidden in console.asked if hidden]
        assert {p.split(":")[0].split(" [")[0] for p in hidden_prompts} == {"Password", "Portal password"}, hidden_prompts
        assert all(hidden for prompt, hidden in console.asked if "assword" in prompt), "never echoed"
        # the portal is optional: Enter takes the university number offered, Enter at its password skips it
        values = setup.converse(Script(["209900001@std-zuj.edu.jo", "pw", "", ""]), offline=True, saved=nothing)
        assert (values["PORTAL_USERNAME"], values["PORTAL_PASSWORD"], values["AUTO_CHECK_IN"]) == ("", "", "")
        console = Script(["209900001@std-zuj.edu.jo", "pw", "", "portal pw", "n"])
        values = setup.converse(console, offline=True, saved=nothing)
        assert (values["PORTAL_USERNAME"], values["PORTAL_PASSWORD"]) == ("209900001", "portal pw"), values
        assert any("[209900001]" in prompt for prompt, _ in console.asked)

        # --- the slips a student makes: the number alone, a keyboard left on Arabic, an address that is not the
        # university's (asked about, never refused)
        console = Script(["ضصث", "209900001", "صشسي", "pw one", "", ""])
        values = setup.converse(console, offline=True, saved=nothing)
        assert (values["ZUJ_USERNAME"], values["ZUJ_PASSWORD"]) == ("209900001@std-zuj.edu.jo", "pw one"), values
        assert sum("keyboard is on Arabic" in line for line in console.said) == 2
        console = Script(["209900001", "\x16", "pw one", "", ""])                # Ctrl+V in an old window: not a password
        assert setup.converse(console, offline=True, saved=nothing)["ZUJ_PASSWORD"] == "pw one"
        assert any("right-click" in line for line in console.said)
        console = Script(["me@example.com", "n", "209900001@std-zuj.edu.jo", "pw", "", ""])
        assert setup.converse(console, offline=True, saved=nothing)["ZUJ_USERNAME"] == "209900001@std-zuj.edu.jo"
        console = Script(["me@example.com", "y", "pw", ""])
        assert setup.converse(console, offline=True, saved=nothing)["ZUJ_USERNAME"] == "me@example.com"

        # --- --account: only the e-mail and password, for a wrong or new one; the rest of .env stays
        keep_env, paths.ENV_FILE = paths.ENV_FILE, tmp / "account.env"
        try:
            paths.ENV_FILE.write_text("PORTAL_USERNAME=209900001\nWEB_HOST=a.tail1.ts.net\n", encoding="utf-8")
            assert setup.main(["--account"], Script(["209900001", "new pw"])) == 0
            saved_now = dotenv_values(paths.ENV_FILE)
            assert saved_now["ZUJ_PASSWORD"] == "new pw" and saved_now["WEB_HOST"] == "a.tail1.ts.net"
            assert saved_now["PORTAL_USERNAME"] == "209900001"
            # a saved portal password is asked about too: Enter keeps it, a new one replaces it
            paths.ENV_FILE.write_text("ZUJ_USERNAME=209900001@std-zuj.edu.jo\nZUJ_PASSWORD=old\n"
                                      "PORTAL_USERNAME=209900001\nPORTAL_PASSWORD=old portal\n", encoding="utf-8")
            keep_value, envcheck.value = envcheck.value, lambda name: dotenv_values(paths.ENV_FILE).get(name) or ""
            try:
                console = Script(["", "new pw", "", "new portal", ""])
                assert setup.main(["--account"], console) == 0 and console.answers == []
            finally:
                envcheck.value = keep_value
            saved_now = dotenv_values(paths.ENV_FILE)
            assert (saved_now["ZUJ_PASSWORD"], saved_now["PORTAL_PASSWORD"]) == ("new pw", "new portal"), saved_now
        finally:
            paths.ENV_FILE = keep_env

        # --- run again: Enter keeps what is saved, and a saved password is never shown
        kept = {"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "the saved secret",
                "PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "portal secret", "AUTO_CHECK_IN": "true"}
        console = Script(["", "", "", "", ""])
        assert setup.converse(console, offline=True, saved=lambda name: kept.get(name, "")) == kept, \
            "Enter keeps every saved answer, the choice of automatic check-in too"
        shown = "\n".join(console.said + [prompt for prompt, _ in console.asked])
        assert "the saved secret" not in shown and "portal secret" not in shown and "Enter keeps the saved one" in shown

        # --- python -m uninotifier.setup --demo: the whole conversation with made-up answers — Tailscale played by
        # the setup itself, nothing contacted, nothing written
        paths.ENV_FILE = tmp / "demo" / ".env"
        console = Script(["fake@std-zuj.edu.jo", "fake password", "209900001", "fake portal", "y"])
        assert setup.main(["--demo"], console) == 0 and console.answers == []
        said = "\n".join(console.said)
        assert not paths.ENV_FILE.exists() and not paths.ENV_FILE.parent.exists(), "a try-out writes nothing"
        assert re.search(r"https://your-pc\.example\.ts\.net(?![\w.-])", said) and "nothing was written" in said
        assert "ZUJ_USERNAME=fake@std-zuj.edu.jo" in said and "ZUJ_PASSWORD=<13 characters, hidden>" in said
        assert "AUTO_CHECK_IN=true" in said and "WEB_HOST=your-pc.example.ts.net" in said
        assert "fake password" not in said and "fake portal" not in said, "a password is never shown again"
        assert setup.main(["--demo"], Script([])) == 0, "stopped half-way (no more answers): nothing changed, no error"

        # --- python -m uninotifier.setup --answers FILE: an automated install; a wrong answer changes nothing
        paths.ENV_FILE = tmp / "auto" / ".env"
        paths.ENV_FILE.parent.mkdir()
        answers = tmp / "answers.json"
        answers.write_text(json.dumps({"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "pw",
                                       "WEB_HOST": "my-pc.tail1234.ts.net"}), encoding="utf-8")
        console = Script([])
        assert setup.main(["--answers", str(answers)], console) == 0 and "[ OK ] Saved to .env" in console.said[-1]
        assert dotenv_values(paths.ENV_FILE)["WEB_HOST"] == "my-pc.tail1234.ts.net"
        answers.write_text(json.dumps({"WEB_HOST": "my pc/../x"}), encoding="utf-8")
        console = Script([])
        assert setup.main(["--answers", str(answers)], console) == 1 and console.said[-1].startswith("[FAIL] WEB_HOST")
        answers.write_text(json.dumps({"NO_SUCH_SETTING": "1"}), encoding="utf-8")
        assert setup.main(["--answers", str(answers)], Script([])) == 1
        assert setup.main(["--answers"], Script([])) == 1, "no file named"
        assert dotenv_values(paths.ENV_FILE)["WEB_HOST"] == "my-pc.tail1234.ts.net", "a refused file changes nothing"
    finally:
        setup.restrict, paths.ENV_FILE = keep
        shutil.rmtree(tmp, ignore_errors=True)


def test_archive_root_defaults_to_documents_university():
    """ARCHIVE_ROOT is optional: unset, files go to University in the Documents folder Explorer shows
    (OneDrive's when OneDrive backs up Documents); set, %VARS% and ~ are expanded, so one .env line
    works on any PC."""
    empty = _HOME / "empty.env"
    empty.write_text("", encoding="utf-8")
    keep = paths.ENV_FILE, archive._shell_documents
    paths.ENV_FILE = empty
    try:
        assert archive.DEFAULT_ARCHIVE_ROOT == archive.documents_folder() / "University"
        assert _with_env({"ARCHIVE_ROOT": None}, archive._archive_root) == archive.DEFAULT_ARCHIVE_ROOT
        assert _with_env({"ARCHIVE_ROOT": "  "}, archive._archive_root) == archive.DEFAULT_ARCHIVE_ROOT
        # which Documents: Windows' shell folder first, then OneDrive's, then the home folder's
        shell, onedrive = _HOME / "ShellDocs", _HOME / "OneDrive - ZUJ"
        shell.mkdir(exist_ok=True)
        (onedrive / "Documents").mkdir(parents=True, exist_ok=True)
        archive._shell_documents = lambda: str(shell)
        assert _with_env({"OneDrive": str(onedrive)}, archive.documents_folder) == shell
        archive._shell_documents = lambda: ""
        assert _with_env({"OneDrive": str(onedrive)}, archive.documents_folder) == onedrive / "Documents"
        archive._shell_documents = lambda: str(_HOME / "gone")       # a shell folder that doesn't exist is skipped
        assert _with_env({"OneDrive": None}, archive.documents_folder) == Path.home() / "Documents"
        got = _with_env({"ARCHIVE_ROOT": "%UNINOTIFIER_T%\\Semester_1", "UNINOTIFIER_T": str(_HOME)}, archive._archive_root)
        assert got == _HOME / "Semester_1", got
        assert _with_env({"ARCHIVE_ROOT": "~/Uni"}, archive._archive_root) == Path.home() / "Uni"
    finally:
        paths.ENV_FILE, archive._shell_documents = keep
    assert archive.ARCHIVE_ROOT == _HOME / "archive", "the tests never touch the real archive"


def test_doctor_says_what_to_fix():
    """python -m uninotifier.doctor: every check in plain words, exit 0 when nothing blocks a run."""
    import contextlib
    import io
    from uninotifier import doctor
    keep = doctor.check_browser, doctor.check_tasks
    doctor.check_browser = lambda r: r.line(doctor.OK, "Chromium (stubbed in the tests)")
    doctor.check_tasks = lambda r: None

    def run(*argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = doctor.main(list(argv))
        return code, out.getvalue()
    try:
        code, text = run("--offline")
        assert code == 0 and "[ OK ] Settings (.env)" in text and "[ OK ] Timetable: First Semester" in text, text
        assert f"[ OK ] Course files are saved to {_HOME / 'archive'}" in text and "All set." in text, text
        assert "[ -- ] Cambridge One: off" in text, "nothing set: the feature is off and says so"

        # Cambridge One is for the English course: on only when asked, with or without its own sign-in,
        # and a warning when no course of yours looks like an English one
        on = {"CAMBRIDGE_ASSIGNMENTS_URL": "https://www.cambridgeone.org/class/learner/o/class/c/assignments",
              "CAMBRIDGE_UNTIL": "2099-12-31"}
        code, text = _with_env(on, lambda: run("--offline"))
        assert code == 0 and "[ OK ] Cambridge One: watching until 2099-12-31 (the session ends every ~3 days" in text, text
        assert "Cambridge One is on, but" not in text, "the tracker lists an English course"
        code, text = _with_env({**on, "CAMBRIDGE_EMAIL": "me@example.invalid", "CAMBRIDGE_PASSWORD": "pw"},
                               lambda: run("--offline"))
        assert "watching until 2099-12-31, and it signs in again by itself" in text, text
        keep_data = paths.DATA
        paths.DATA = Path(tempfile.mkdtemp(prefix="uninotifier-doctor-data-"))
        try:
            (paths.DATA / "saved_items.json").write_text(json.dumps({"courses": {"1": {"name": "20261-Big Data-AllSec-3-"}}}),
                                                         encoding="utf-8")
            code, text = _with_env(on, lambda: run("--offline"))
            assert code == 0 and "[WARN] Cambridge One is on, but none of your Moodle courses looks like an English course" in text, text
            (paths.DATA / "saved_items.json").write_text(json.dumps({"courses": {"1": "20261-English Communication-1"}}),
                                                         encoding="utf-8")
            assert "Cambridge One is on, but" not in _with_env(on, lambda: run("--offline"))[1]
            (paths.DATA / "saved_items.json").unlink()
            assert "Cambridge One is on, but" not in _with_env(on, lambda: run("--offline"))[1], "no tracker yet: no guess"
        finally:
            shutil.rmtree(paths.DATA, ignore_errors=True)
            paths.DATA = keep_data

        code, text = _with_env({"ZUJ_PASSWORD": ""}, lambda: run("--offline"))
        assert code == 1 and "[FAIL] ZUJ_PASSWORD is not set" in text and "1 problem(s) to fix" in text, text
        keep_schedule = paths.SCHEDULE_FILE
        paths.SCHEDULE_FILE = _HOME / "no-such-schedule.json"
        try:
            code, text = run("--offline")
        finally:
            paths.SCHEDULE_FILE = keep_schedule
        # the portal is optional: skipping it must not stop the installer, which switches on only when this passes
        assert code == 0 and "[WARN] No timetable" in text and "lecture reminders stay off" in text, text
        assert "copy schedule.example.json to no-such-schedule.json" in text, text

        # the example left as it was installed (and saved by Notepad with a BOM): fails, so no fake lecture alerts
        tmp = Path(tempfile.mkdtemp(prefix="uninotifier-doctor-"))
        example = json.loads(paths.SCHEDULE_EXAMPLE.read_text(encoding="utf-8"))
        own = json.loads(keep_schedule.read_text(encoding="utf-8"))
        paths.SCHEDULE_FILE = tmp / "schedule.json"
        try:
            paths.SCHEDULE_FILE.write_text("﻿" + json.dumps(example, ensure_ascii=False), encoding="utf-8")
            code, text = run("--offline")
            assert code == 1 and "[FAIL] schedule.json still holds the example classes" in text, text
            assert "not valid JSON" not in text and "[ OK ] Timetable" not in text, text
            own["days"].setdefault("mon", []).append(example["days"]["mon"][0])     # one example class left behind
            paths.SCHEDULE_FILE.write_text(json.dumps(own), encoding="utf-8")
            code, text = run("--offline")
            assert code == 0 and "[ OK ] Timetable" in text and "[WARN] 1 class(es) in schedule.json are still the example's" in text, text
        finally:
            paths.SCHEDULE_FILE = keep_schedule
            shutil.rmtree(tmp, ignore_errors=True)
        assert all(ord(ch) < 128 for line in text.splitlines() if line.startswith("[") for ch in line[:6])

    finally:
        doctor.check_browser, doctor.check_tasks = keep


def test_the_doctor_checks_the_app_the_browser_and_the_tasks():
    """The doctor's online and system checks, each with its plain-words fix: the app (its https name or this PC only,
    the devices paired and notified, the test message kept or not, devices that cannot be read), Chromium (there,
    missing, Playwright broken), the scheduled tasks (registered here, missing, another copy's, unreadable), and the
    settings, timetable, archive, session and Cambridge One cases the offline run never meets."""
    import contextlib
    import io
    import subprocess
    import playwright.sync_api as sync_api
    from types import SimpleNamespace
    from uninotifier import archive, cambridge, doctor, feed, schedule
    from uninotifier.web import auth, push, server

    def report_of(check, *args):
        report, out = doctor.Report(), io.StringIO()
        with contextlib.redirect_stdout(out):
            check(report, *args)
        return report.failed, out.getvalue()

    keep = (server.public_host, auth.devices, push.devices, feed.add,
            sync_api.sync_playwright, doctor.subprocess, paths.ENV_FILE, paths.SCHEDULE_FILE, schedule.AUTO_FILE,
            archive.ARCHIVE_ROOT, paths.DATA, cambridge.configured, cambridge.closed_on)
    try:
        server.public_host, auth.devices, push.devices = (lambda: ""), (lambda: []), (lambda: 0)
        failed, text = report_of(doctor.check_app, False)
        assert failed == 0 and "this PC only" in text and "setup --app" in text, text
        assert "No device is paired" in text and "uninotifier.web pair" in text and "notifications" not in text
        server.public_host, auth.devices = (lambda: "my-pc.tail1234.ts.net"), (lambda: [{"name": "Phone"}])
        failed, text = report_of(doctor.check_app, False)
        assert "[ OK ] The app: https://my-pc.tail1234.ts.net" in text and "1 device(s) paired" in text
        assert failed == 0 and "No device gets phone notifications yet" in text and "Settings -> Notifications" in text
        push.devices, kept = (lambda: 1), []
        feed.add = lambda kind, title, text="", *a, **k: kept.append(title) or True
        failed, text = report_of(doctor.check_app, True)
        assert failed == 0 and "1 device(s) get phone notifications" in text and "Test message sent to the app" in text
        assert kept == ["UniNotifier is set up on this PC"]
        feed.add = lambda *a, **k: False
        failed, text = report_of(doctor.check_app, True)
        assert failed == 1 and "could not be kept" in text

        def unreadable():
            raise OSError("locked")
        auth.devices = unreadable
        failed, text = report_of(doctor.check_app, False)
        assert failed == 0 and "could not be read (OSError)" in text

        class Browser:
            def __init__(self, exe):
                self.chromium = SimpleNamespace(executable_path=exe)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        sync_api.sync_playwright = lambda: Browser(str(paths.ENV_EXAMPLE))
        assert report_of(doctor.check_browser) == (0, "[ OK ] Chromium for Playwright is installed\n")
        sync_api.sync_playwright = lambda: Browser(str(_HOME / "no-chromium.exe"))
        assert "playwright install chromium" in report_of(doctor.check_browser)[1]
        sync_api.sync_playwright = lambda: 1 / 0
        failed, text = report_of(doctor.check_browser)
        assert failed == 1 and "Playwright doesn't work (ZeroDivisionError" in text

        def tasks(listing):
            def run(cmd, **kw):
                assert cmd[0] == "powershell" and "shell" not in kw
                return SimpleNamespace(stdout=listing.encode("utf-8"))
            return run
        here = f"{doctor.TASKS[0]}\t\"{paths.MONITOR_SCRIPT}\"\n{doctor.TASKS[1]}\t\"{paths.ROOT / 'bot.py'}\"\n"
        def shell(run):                         # the doctor's own name for subprocess: never subprocess.run itself
            return SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)
        doctor.subprocess = shell(tasks(here))
        assert "[ OK ] Scheduled tasks are registered" in report_of(doctor.check_tasks)[1]
        doctor.subprocess = shell(tasks(f"{doctor.TASKS[0]}\t\n{doctor.TASKS[1]}\t\n"))
        assert "Scheduled tasks not registered" in report_of(doctor.check_tasks)[1]
        doctor.subprocess = shell(tasks(here.replace(str(paths.ROOT), "D:\\Old copy")))
        assert "[WARN] The scheduled tasks run another copy" in report_of(doctor.check_tasks)[1]

        def stuck(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 60)
        doctor.subprocess = shell(stuck)
        assert "Couldn't read the scheduled tasks" in report_of(doctor.check_tasks)[1]

        paths.ENV_FILE = _HOME / "no-such.env"
        failed, text = report_of(doctor.check_env)
        assert failed == 1 and "copy .env.example .env" in text
        paths.ENV_FILE = keep[6]

        work = Path(tempfile.mkdtemp(prefix="uninotifier-doctor-"))
        paths.SCHEDULE_FILE = work / "schedule.json"
        paths.SCHEDULE_FILE.write_text("{ not json", encoding="utf-8")
        assert "schedule.json is not valid JSON" in report_of(doctor.check_schedule)[1]
        paths.SCHEDULE_FILE.write_text(json.dumps({"days": {"mon": [{"start": "25:00"}]}}), encoding="utf-8")
        failed, text = report_of(doctor.check_schedule)
        assert failed >= 1 and "[FAIL] schedule.json:" in text
        paths.SCHEDULE_FILE = work / "absent.json"
        schedule.AUTO_FILE = work / "schedule.auto.json"
        schedule.AUTO_FILE.write_text(json.dumps(json.loads(keep[7].read_text(encoding="utf-8"))), encoding="utf-8")
        assert "Timetable: read from the portal" in report_of(doctor.check_schedule)[1]
        schedule.AUTO_FILE.unlink()
        assert "reads it from the portal by itself" in _with_env({"PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "x"},
                                                                  lambda: report_of(doctor.check_schedule))[1]

        (work / "a-file").write_text("", encoding="utf-8")
        archive.ARCHIVE_ROOT = work / "a-file" / "archive"
        failed, text = report_of(doctor.check_archive)
        assert failed == 1 and "set ARCHIVE_ROOT" in text

        paths.DATA = work
        assert "sign in once" in report_of(doctor.check_state)[1] and "No baseline yet" in report_of(doctor.check_state)[1]
        cambridge.configured, cambridge.closed_on = lambda: True, lambda: 1_790_000_000
        assert "Cambridge One: off - your class stopped opening" in report_of(doctor.check_cambridge)[1]
    finally:
        (server.public_host, auth.devices, push.devices, feed.add,
         sync_api.sync_playwright, doctor.subprocess, paths.ENV_FILE, paths.SCHEDULE_FILE, schedule.AUTO_FILE,
         archive.ARCHIVE_ROOT, paths.DATA, cambridge.configured, cambridge.closed_on) = keep
        if "work" in locals():
            shutil.rmtree(work, ignore_errors=True)


def test_the_repository_is_ready_for_students():
    """What a student and a contributor rely on stays in place: exact pins that match pyproject.toml,
    Dependabot for packages and actions, the double-click installer (with Windows line endings), CI that
    runs that installer, issue forms that refuse to be sent without the privacy promise, and the
    security and contributing guides."""
    import subprocess
    project = Path(__file__).resolve().parents[1]

    def lines(name):
        return [l.strip() for l in (project / name).read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.strip().startswith("#")]
    pins = lines("requirements.txt")
    assert pins.count("-c constraints.txt") == 1, "what the packages bring with them is pinned too"
    pins.remove("-c constraints.txt")
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][\w.]*", p) for p in pins), pins
    also = lines("constraints.txt")
    assert also and all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][\w.]*", p) for p in also), also
    assert not {p.split("==")[0].lower() for p in also} & {p.split("==")[0].lower() for p in pins}, "pinned twice"
    assert lines("requirements-dev.txt")[0] == "-r requirements.txt"
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][\w.]*", p) for p in lines("requirements-dev.txt")[1:])
    declared = re.search(r"^dependencies = \[(.*?)\]", (project / "pyproject.toml").read_text(encoding="utf-8"), re.S | re.M)
    names = {re.split(r"[<>=!~ ]", d.strip().strip('",'))[0].lower() for d in declared.group(1).split(",") if d.strip()}
    assert names == {p.split("==")[0].lower() for p in pins}, ("pyproject.toml and requirements.txt list different packages", names)

    # coverage of the core has a floor CI enforces; it only ever goes up
    floor = re.search(r"^fail_under = (\d+)$", (project / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert floor and int(floor.group(1)) >= 89, "the coverage floor in pyproject.toml is never lowered"
    tests_ci = (project / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    assert "python -m coverage run tests/test_architecture.py" in tests_ci and "python -m coverage report" in tests_ci

    dependabot = (project / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert "package-ecosystem: pip" in dependabot and "package-ecosystem: github-actions" in dependabot
    assert dependabot.count("interval: weekly") == 2
    assert 'patterns: ["github/codeql-action/*"]' in dependabot, "CodeQL's two steps move together: apart, the scan fails"
    steps = re.findall(r"github/codeql-action/\w+@(\w+)", (project / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8"))
    assert len(steps) == 2 and len(set(steps)) == 1, steps
    # a brand-new release waits a week before it is proposed (security updates are not held back)
    cooldowns = re.findall(r"^\s+cooldown:\s*\n\s+default-days: 7\s*$", dependabot, re.M)
    assert len(cooldowns) == 2, "each ecosystem needs a 7-day cooldown"

    bat = (project / "install.bat").read_bytes()
    assert b"-ExecutionPolicy Bypass" in bat and b'scripts\\install.ps1"' in bat and b"pause" in bat
    attributes = (project / ".gitattributes").read_text(encoding="utf-8")
    assert "*.bat text eol=crlf" in attributes and "*.ps1 text eol=crlf" in attributes
    if (project / ".git").exists():
        checked = subprocess.run(["git", "check-attr", "eol", "install.bat", "scripts/install.ps1"], cwd=project,
                                 capture_output=True, text=True).stdout
        assert checked.count("eol: crlf") == 2, checked
    installer = (project / "scripts" / "install.ps1").read_text(encoding="utf-8")
    assert all(ord(ch) < 128 for ch in installer), "Windows PowerShell 5.1 misreads a BOM-less non-ASCII script"
    for step in ("'3.11'", "'-r', 'requirements.txt'", "'--no-deps', '-e', '.'", "'playwright', 'install', 'chromium'",
                 "'.env.example'", "-m uninotifier.setup", "-m uninotifier.doctor",
                 # the finish it offers: sign in, the first check, the scheduled tasks
                 "-m uninotifier.tools.login_refresh", "'monitor.py'", "'setup_tasks.ps1'"):
        assert step in installer, f"the installer lost: {step}"
    assert "notepad" not in installer.lower() and "schedule.example.json" not in installer, \
        "a student edits no file: the settings are asked for, the timetable is read from the portal"
    ci = (project / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    assert "installer:" in ci and "scripts\\install.ps1 -NoEditor" in ci and "pip install --no-deps -e ." in ci
    assert "-m uninotifier.setup --answers" in ci and "-m uninotifier.timetable_image" in ci, \
        "CI answers the setup and draws a timetable on a clean Windows"
    for workflow in sorted((project / ".github" / "workflows").glob("*.yml")):
        text = workflow.read_text(encoding="utf-8")
        assert re.search(r"^permissions:\n  contents: read$", text, re.M), (workflow.name, "read-only token by default")
        for action in re.findall(r"uses: (\S+)", text):
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", action), (workflow.name, "pin to a commit", action)
    hook = (project / ".githooks" / "pre-commit").read_text(encoding="utf-8")
    assert "unset $(git rev-parse --local-env-vars)" in hook, "the checks must run without git's own variables"
    assert 'nogit "$py" tests/test_architecture.py' in hook, "or a test would write into this repository"
    for step in ("-m pyflakes src tests monitor.py bot.py", "tests/test_architecture.py", "gitleaks git --pre-commit --staged"):
        assert step in hook and (step.startswith("gitleaks") or step.split()[-1] in ci), f"the pre-commit hook lost: {step}"
    message_hook = (project / ".githooks" / "commit-msg").read_text(encoding="utf-8")
    assert "co-authored-by:" in message_hook.lower() and "exit 1" in message_hook, \
        "a commit names only the person who commits it"
    if (project / ".git").exists():
        for name in ("pre-commit", "commit-msg"):
            checked = subprocess.run(["git", "check-attr", "eol", f".githooks/{name}"], cwd=project,
                                     capture_output=True, text=True).stdout
            assert "eol: lf" in checked, f"a CRLF checkout would break {name}'s #!/bin/sh line"
        shell = shutil.which("sh")
        if shell:
            for text, verdict in (("fix: a thing\n\nCo-authored-by: Someone <a@b.c>\n", 1), ("fix: a thing\n", 0)):
                with tempfile.TemporaryDirectory() as folder:
                    msg = Path(folder) / "MSG"
                    msg.write_text(text, encoding="utf-8")
                    ran = subprocess.run([shell, str(project / ".githooks" / "commit-msg"), str(msg)],
                                         capture_output=True, text=True)
                    assert ran.returncode == verdict, (text, ran.stdout)

    promise = "I have verified that no passwords, student IDs, or private tokens are included."
    for form in ("bug_report.yml", "feature_request.yml"):
        text = (project / ".github" / "ISSUE_TEMPLATE" / form).read_text(encoding="utf-8")
        assert re.search(rf"- label: {re.escape(promise)}\n\s+required: true", text), form
    config = (project / ".github" / "ISSUE_TEMPLATE" / "config.yml").read_text(encoding="utf-8")
    assert "blank_issues_enabled: false" in config and "/security/advisories/new" in config
    security = (project / "SECURITY.md").read_text(encoding="utf-8")
    assert "/security/advisories/new" in security and "Don't open a public issue" in security
    # the privacy notice: what is kept and why, for how long, how to delete it all, and other people's data
    privacy = (project / "PRIVACY.md").read_text(encoding="utf-8")
    for part in ("## What is kept, where, and who sees it", "## Why", "## How long it is kept",
                 "## Deleting everything", "## Other people's data", "not legal advice"):
        assert part in privacy, part
    assert "(PRIVACY.md)" in security and "(PRIVACY.md)" in (project / "README.md").read_text(encoding="utf-8")
    contributing = (project / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for rule in ("Tests are offline", "No personal data", "The README stays true", "The bot speaks English"):
        assert rule in contributing, rule


def test_the_readme_stays_true():
    """README.md keeps its badges, its clone address and working relative links, the tests badge is the
    live status of the CI workflow that runs this suite, and it says a check-in never replaces attending."""
    project = Path(__file__).resolve().parents[1]
    text = (project / "README.md").read_text(encoding="utf-8")
    head = text.split("\n## ", 1)[0]
    labels = " ".join(line for line in head.splitlines() if line.startswith("[!["))
    for label in ("Python 3.11+", "Platform: Windows", "Code style: pyflakes clean", "License: PolyForm Noncommercial"):
        assert f"[![{label}](" in labels, label
    workflow = f"https://{REPO_PATH}/actions/workflows/tests.yml"
    assert f"[![Tests]({workflow}/badge.svg)]({workflow})" in labels, "the tests badge is the CI workflow's own"
    ci = (project / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    for step in ("runs-on: windows-latest", '"3.11"', "python tests/test_architecture.py",
                 "python -m pyflakes src tests monitor.py bot.py", "python -m playwright install chromium"):
        assert step in ci, f"the CI workflow lost: {step}"
    for target in re.findall(r"\]\(([^)#]+?)\)", text):
        if not target.startswith(("http://", "https://")):
            assert (project / target).exists(), target
    assert f"git clone {PUBLIC_REPO}\n" in text and "%USERPROFILE%" in text, "clone address and placeholder"
    assert "does not replace being in the lecture" in text
    # the owner's house order: the same sections, in the same order, in every repository
    order = ("Screenshots", "Overview", "Features", "Tech stack", "Getting started", "Everyday use", "Troubleshooting",
             "Architecture", "Testing and development", "Security and privacy", "Limitations and roadmap", "Disclaimer",
             "Contributing", "How it was built", "License and legal")
    sections = re.findall(r"^## (.+)$", text, re.M)
    assert all(name in sections for name in order), [name for name in order if name not in sections]
    assert [s for s in sections if s in order] == list(order), sections


def test_the_app_is_the_only_way_messages_arrive():
    """The two chat services the bot once used are gone for good: no tracked file names them, in its
    name or its text, so no old setting, screen or instruction comes back. The names are spelled in parts so this file passes its own check."""
    import subprocess
    project = Path(__file__).resolve().parents[1]
    gone = re.compile("sl" "ack|tele" "gram", re.I)
    if (project / ".git").exists():
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=project, capture_output=True, text=True,
                                encoding="utf-8", timeout=60)
        assert listed.returncode == 0, listed.stderr
        names = [name for name in listed.stdout.split("\0") if name]
    else:                                               # a copy without git: the folders a student gets
        names = [str(path.relative_to(project)).replace("\\", "/") for folder in ("src", "tests", "scripts", "docs", ".github")
                 for path in (project / folder).rglob("*") if path.is_file() and "__pycache__" not in path.parts]
        names += [path.name for path in project.iterdir() if path.is_file() and not path.name.startswith(".env")]
    assert len(names) > 50, names
    found = []
    for name in names:
        if gone.search(name):
            found.append((name, "file name"))
            continue
        path = project / name
        if not path.is_file():                          # listed but deleted in this working copy
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:                      # a picture or other binary file
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if gone.search(line):
                found.append((name, number))
    assert not found, found


def test_the_setup_opens_the_app_to_the_phone():
    """The setup's third step: Tailscale installed, signed in and its Funnel opened, each step done by the setup; the
    file holds the PC's https name. A step that cannot be done still leaves a working app on this PC and says how to
    finish (`--app`). The Tailscale calls are argument lists with fixed programs."""
    import subprocess
    import types
    from dotenv import dotenv_values
    from uninotifier import envcheck, setup
    from uninotifier.web import server, tunnel

    class Script(setup.Console):
        def __init__(self, answers):
            self.answers, self.said, self.asked = list(answers), [], []

        def say(self, text=""):
            self.said.append(text)

        def ask(self, prompt, secret=False):
            self.asked.append((prompt, secret))
            if not self.answers:
                raise EOFError
            return self.answers.pop(0)

    calls = []
    box = {}

    def install():
        calls.append("install")
        box["exe"] = "C:/Program Files/Tailscale/tailscale.exe"
        return True

    def sign_in(exe):
        calls.append("up")
        box["on"] = box["can_sign_in"]
        return box["on"]

    def sign_out(exe):
        calls.append("out")
        if not box.get("stuck"):                                  # "stuck": the browser signs the same one in again
            box["on"], box["account"] = False, "me@example.com"
        return True

    def open_funnel(exe, port):
        calls.append(("funnel", port))
        return box["funnel"]

    def fresh(**kw):
        box.clear()
        box.update({"exe": None, "on": False, "can_sign_in": True, "funnel": True, "name": "my-pc.tail1234.ts.net",
                    "account": "me@example.com", **kw})
        calls.clear()

    keep = (tunnel.find, tunnel.install, tunnel.state, tunnel.sign_in, tunnel.open_funnel, setup.restrict, paths.ENV_FILE,
            tunnel.sign_out)
    tunnel.find, tunnel.install, tunnel.sign_in, tunnel.open_funnel = lambda: box["exe"], install, sign_in, open_funnel
    tunnel.sign_out = sign_out
    tunnel.state = lambda exe: {"on": box["on"], "name": box["name"] if box["on"] else "", "account": box["account"]}
    setup.restrict = lambda path: True
    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-app-"))
    try:
        # a new PC: Tailscale is installed, signed in and opened, all from the setup
        fresh()
        paths.ENV_FILE = tmp / ".env"
        console = Script(["209900001@std-zuj.edu.jo", "pass-word-1",         # the university
                          "209900001", "portal-pass", "n",                   # the portal; no automatic check-in
                          ""])                                               # "Install Tailscale now?" Enter = yes
        assert setup.main([], console) == 0, console.said
        assert calls == ["install", "up", ("funnel", server.port())], calls
        saved = dotenv_values(paths.ENV_FILE)
        assert saved["WEB_HOST"] == "my-pc.tail1234.ts.net" and saved["PORTAL_USERNAME"] == "209900001"
        assert any("1/4" in l for l in console.said) and any("4/4" in l for l in console.said), "four steps, numbered so"
        assert "   [ OK ] Your app's address: https://my-pc.tail1234.ts.net" in console.said
        assert _with_env(dict(saved), envcheck.problems) == [], "a complete setup"
        # the window closed at the phone step: everything typed is already saved, and the way to finish is told
        fresh()
        paths.ENV_FILE = tmp / "closed.env"
        console = Script(["209900001@std-zuj.edu.jo", "pass-word-1", "209900001", "portal-pass", "n"])
        assert setup.main([], console) == 1
        saved = dotenv_values(paths.ENV_FILE)
        assert (saved["ZUJ_PASSWORD"], saved["PORTAL_PASSWORD"]) == ("pass-word-1", "portal-pass"), saved
        assert "setup --app" in console.said[-1] and "saved" in console.said[-1]
        # from the installer, --app does not tell to restart and pair: the installer does both
        fresh(exe="C:/ts.exe", on=True)
        console = Script([])
        assert setup.main(["--app", "--from-installer"], console) == 0
        assert not any("uninotifier.web pair" in l for l in console.said)
        # signed in with a university account (every student who does so shares one network): told, and offered
        # the way out; "no" is the student's to say
        student = "209900001@std-zuj.edu.jo"
        fresh(exe="C:/ts.exe", on=True, account=student)
        console = Script([""])                                             # "use your own account instead?" yes
        assert setup.converse_tunnel(console, saved=lambda n: "")["WEB_HOST"] == "my-pc.tail1234.ts.net"
        assert calls == ["out", "up", ("funnel", server.port())], calls
        assert any("university account" in l for l in console.said)
        assert any("NOT your university e-mail" in l for l in console.said), "said before signing in too"
        fresh(exe="C:/ts.exe", on=True, account=student, stuck=True)
        console = Script([""])
        assert setup.converse_tunnel(console, saved=lambda n: "") == {}, "still the university one: not saved"
        assert any("still signed in with the university account" in l for l in console.said)
        fresh(exe="C:/ts.exe", on=True, account=student)
        assert setup.converse_tunnel(Script(["n"]), saved=lambda n: "")["WEB_HOST"]
        assert calls == [("funnel", server.port())], calls
        # already installed and signed in: nothing is installed again, nothing extra is asked
        fresh(exe="C:/ts.exe", on=True)
        values = setup.converse_tunnel(Script([]), saved=lambda n: "")
        assert calls == [("funnel", server.port())] and values["WEB_HOST"] == "my-pc.tail1234.ts.net"
        # each step that cannot be done: the app stays on (this PC), no name is written, the way to finish is told
        for case, answers in ((dict(), ["n"]),                         # the student says no to installing it
                              (dict(exe="C:/ts.exe", can_sign_in=False), []),    # the sign-in is not finished
                              (dict(exe="C:/ts.exe", on=True, funnel=False), [])):   # Funnel is not approved
            fresh(**case)
            console = Script(answers)
            values = setup.converse_tunnel(console, saved=lambda n: "")
            assert values == {}, (case, values)
            assert any("setup --app" in l for l in console.said), (case, console.said)
        # --app alone: only the tunnel; everything else in .env stays
        fresh(exe="C:/ts.exe", on=True)
        paths.ENV_FILE = tmp / "again.env"
        paths.ENV_FILE.write_text("PORTAL_USERNAME=209900001\nWEB_HOST=\n", encoding="utf-8")
        console = Script([])
        assert setup.main(["--app"], console) == 0, console.said
        saved = dotenv_values(paths.ENV_FILE)
        assert (saved["PORTAL_USERNAME"], saved["WEB_HOST"]) == ("209900001", "my-pc.tail1234.ts.net")
        assert any("uninotifier.web pair" in l for l in console.said)
    finally:
        (tunnel.find, tunnel.install, tunnel.state, tunnel.sign_in, tunnel.open_funnel, setup.restrict, paths.ENV_FILE,
         tunnel.sign_out) = keep
        shutil.rmtree(tmp, ignore_errors=True)

    # the real calls: argument lists, fixed programs, the port a number; a name that is not Tailscale's is refused
    ran = []

    def run(args, **kw):
        ran.append((args, kw))
        return types.SimpleNamespace(returncode=0, stdout=box_out[0])

    box_out = ['{"BackendState": "Running", "Self": {"DNSName": "My-PC.tail1234.ts.net."}}']
    assert tunnel.state("C:/ts.exe", run) == {"on": True, "name": "my-pc.tail1234.ts.net"}
    assert ran[-1][1].get("encoding") == "utf-8", "read as UTF-8 whatever the PC's language (an Arabic name)"
    raw = '{"BackendState": "Running", "User": {"1": {"DisplayName": "فاطمة"}}, "Self": {"DNSName": "pc.tail1.ts.net."}}'
    real = lambda args, **kw: subprocess.run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
                                             input=raw, **{k: v for k, v in kw.items() if k != "text"},
                                             text=True)                            # noqa: E731
    assert tunnel.state("C:/ts.exe", real)["name"] == "pc.tail1.ts.net"
    box_out[0] = ('{"BackendState": "Running", "User": {"7": {"LoginName": "209900001@std-zuj.edu.jo"}}, '
                  '"Self": {"DNSName": "pc.tail1.ts.net.", "UserID": 7}}')
    assert tunnel.shared_account(tunnel.state("C:/ts.exe", run))
    for login, shared in (("x@zuj.edu.jo", True), ("x@STD-ZUJ.EDU.JO", True), ("me@gmail.com", False),
                          ("x@notzuj.edu.jo", False), ("someone@github", False), ("", False)):
        assert tunnel.shared_account({"account": login}) is shared, login
    assert tunnel.sign_out("C:/ts.exe", run) and ran[-1][0] == ["C:/ts.exe", "logout"]
    for odd in ('{"BackendState": "Running", "Self": {"DNSName": "evil.example.com."}}',
                '{"BackendState": "Running", "Self": {"DNSName": "x.ts.net/../y"}}', "not json", "[]"):
        box_out[0] = odd
        assert not tunnel.state("C:/ts.exe", run).get("name"), odd
    assert tunnel.open_funnel("C:/ts.exe", 8765, run) and tunnel.sign_in("C:/ts.exe", run) and tunnel.install(run)
    assert all(isinstance(args, list) and "shell" not in kw for args, kw in ran)
    assert [args for args, _ in ran][-3:] == [["C:/ts.exe", "funnel", "--bg", "8765"], ["C:/ts.exe", "up"], tunnel.WINGET]

    def broken(args, **kw):
        raise subprocess.TimeoutExpired(args, 1)
    assert tunnel.open_funnel("C:/ts.exe", 8765, broken) is False and tunnel.state("C:/ts.exe", broken) == {}
    # --answers knows the app's settings, and checks their shape
    assert setup.from_answers({"WEB_HOST": "my-pc.tail1234.ts.net"}) == {"WEB_HOST": "my-pc.tail1234.ts.net"}
    try:
        setup.from_answers({"WEB_HOST": "my pc/../x"})
        raise AssertionError("a WEB_HOST that is not a name was taken")
    except setup.SetupError as e:
        assert "WEB_HOST" in str(e)


def test_the_pairing_link_comes_as_a_square_for_the_phone_camera():
    """`python -m uninotifier.web pair`: with the https name, a QR code the phone's camera opens (and the link under
    it); without the QR library the link alone, with a way to get it to the phone; on this PC only, the way to reach
    the phone (`setup --app`)."""
    import contextlib
    import io
    import types
    from uninotifier.web import __main__ as pair, auth, server

    class Code:
        def __init__(self, text, error):
            self.text, self.error = text, error

        def terminal(self, out, compact):
            out.write(f"[QR {self.error} compact={compact}: {self.text}]\n")

    keep = (server.public_host, auth.new_pairing, sys.modules.get("segno"))
    auth.new_pairing = lambda: "made-up-code"
    try:
        sys.modules["segno"] = types.SimpleNamespace(make=Code)
        server.public_host = lambda: "my-pc.tail1234.ts.net"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert pair.main(["pair"]) == 0
        text = out.getvalue()
        assert "[QR m compact=True: https://my-pc.tail1234.ts.net/pair?code=made-up-code]" in text and "camera" in text
        assert "https://my-pc.tail1234.ts.net/pair?code=made-up-code" in text.split("]", 1)[1], "the link too, under it"
        sys.modules["segno"] = None                                           # not installed: import fails
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert pair.main(["pair"]) == 0
        assert "[QR" not in out.getvalue() and "WhatsApp" in out.getvalue()
        server.public_host = lambda: ""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert pair.main(["pair"]) == 0
        assert "http://127.0.0.1:" in out.getvalue() and "setup --app" in out.getvalue()
    finally:
        server.public_host, auth.new_pairing, segno = keep
        if segno is None:
            sys.modules.pop("segno", None)
        else:
            sys.modules["segno"] = segno


def test_the_settings_file_is_locked_to_you_in_two_safe_steps():
    """setup.restrict: your account is given full access to .env first, and only when that worked is everyone else's
    access taken away — a failed first step never leaves the file open to nobody. No account Id, no change."""
    import subprocess
    from types import SimpleNamespace
    from uninotifier import setup
    calls, outcome = [], {}

    def run(cmd, **kw):
        calls.append(cmd[0] if cmd[0] != "icacls" else f"icacls {cmd[2]}")
        assert "shell" not in kw and isinstance(cmd, list)
        if cmd[0] == "whoami":
            return SimpleNamespace(returncode=0, stdout='"PC\\student","S-1-5-21-111-222-333-1001"\n')
        return SimpleNamespace(returncode=outcome.get(cmd[2], 0), stdout="")
    keep_subprocess = setup.subprocess                  # the module's own name: never subprocess.run itself
    setup.subprocess = SimpleNamespace(run=run, SubprocessError=subprocess.SubprocessError)
    try:
        assert setup.account_sid() == "S-1-5-21-111-222-333-1001"
        if os.name == "nt":
            assert setup.restrict(Path("C:/made/up/.env")) is True
            assert calls[-2:] == ["icacls /grant:r", "icacls /inheritance:r"], "your access first, then the others' goes"
            calls.clear()
            outcome["/grant:r"] = 5
            assert setup.restrict(Path("C:/made/up/.env")) is False and calls[-1] == "icacls /grant:r", \
                "the first step failed: nobody's access is taken away"
            outcome.clear()
            outcome["/inheritance:r"] = 5
            assert setup.restrict(Path("C:/made/up/.env")) is False

        def broken(cmd, **kw):
            raise OSError("whoami is missing")
        setup.subprocess = SimpleNamespace(run=broken, SubprocessError=subprocess.SubprocessError)
        assert setup.account_sid() is None and setup.restrict(Path("C:/made/up/.env")) is False
    finally:
        setup.subprocess = keep_subprocess


def test_the_sign_in_tool_never_sends_an_example_value_and_says_why_it_failed():
    """python -m uninotifier.tools.login_refresh: a value still copied from .env.example is refused before any browser
    opens; a refused password has its own exit code (the installer asks for it again); no traceback for a closed window
    or no internet."""
    import contextlib
    import io
    from unittest.mock import MagicMock
    from uninotifier.tools import login_refresh
    from uninotifier.zuj_auth import InvalidCredentialsError

    keep = login_refresh.sign_in
    sent = []

    def run():
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = login_refresh.main()
        return code, out.getvalue()
    try:
        login_refresh.sign_in = lambda user, password: sent.append(user) or 0
        code, text = _with_env({"ZUJ_USERNAME": "your_student_id@std-zuj.edu.jo", "ZUJ_PASSWORD": "your_password"}, run)
        assert code == 1 and sent == [] and "uninotifier.setup" in text, text
        assert run() == (0, "") and sent == ["tester@example.invalid"]

        def closed(user, password):
            raise RuntimeError("Target page, context or browser has been closed")
        login_refresh.sign_in = closed
        code, text = run()
        assert code == 1 and "could not finish (RuntimeError)" in text and "Traceback" not in text, text
        assert login_refresh.REFUSED == 2 and issubclass(InvalidCredentialsError, Exception)
        # a password changed in the window: signed in, and its own exit code so the installer asks for the new one
        login_refresh.sign_in = keep
        kept = (login_refresh.sync_playwright, login_refresh.login_via_sso, login_refresh.install_virtual_authenticator,
                login_refresh.SESSION_FILE)
        folder = Path(tempfile.mkdtemp(prefix="uninotifier-signin-"))
        try:
            browser = MagicMock()
            browser.new_context.return_value.storage_state.return_value = {"cookies": []}
            playwright = MagicMock()
            playwright.return_value.__enter__.return_value.chromium.launch.return_value = browser
            login_refresh.sync_playwright, login_refresh.SESSION_FILE = playwright, folder / "auth_state.json"
            login_refresh.install_virtual_authenticator = lambda context, page: None
            for changed, code in ((False, 0), (True, login_refresh.CHANGED)):
                login_refresh.login_via_sso = lambda *a, _changed=changed, **k: _changed
                got, text = run()
                assert got == code and ("save the new one" in text) is changed, (got, text)
            installer = (paths.ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
            assert f"$signed -eq {login_refresh.CHANGED}" in installer
        finally:
            (login_refresh.sync_playwright, login_refresh.login_via_sso, login_refresh.install_virtual_authenticator,
             login_refresh.SESSION_FILE) = kept
            shutil.rmtree(folder, ignore_errors=True)
    finally:
        login_refresh.sign_in = keep


def test_the_doctor_warns_of_what_stops_the_app_later():
    """A PC that sleeps checks nothing, and Tailscale signs a PC out after a while unless that is switched off: both
    are said with what to press, neither stops the installation."""
    import contextlib
    import io
    from types import SimpleNamespace
    from uninotifier import doctor, signin_guard
    from uninotifier.web import server, tunnel

    def report_of(check):
        report, out = doctor.Report(), io.StringIO()
        with contextlib.redirect_stdout(out):
            check(report)
        assert report.failed == 0
        return out.getvalue()

    keep = doctor.subprocess, server.public_host, tunnel.find, tunnel.state, signin_guard.blocked
    said = {}

    def powercfg(args, **kw):
        assert args[0] == "powercfg"
        if said["power"] is None:
            raise OSError("no powercfg")
        return SimpleNamespace(stdout=said["lid" if args[-1] == "LIDACTION" else "power"])
    try:
        doctor.subprocess = SimpleNamespace(run=powercfg, SubprocessError=Exception)
        # the words are the PC's language (Arabic here), the numbers are not
        arabic = "الحد الأدنى: 0x00000000\nالأقصى: 0xffffffff\nالزيادة: 0x00000001\n".encode("utf-8")
        said["lid"] = b"Power Scheme GUID: made-up\n"                   # a PC with no lid says nothing about it
        said["power"] = arabic + "التيار: 0x00000708\nالبطارية: 0x00000258\n".encode("utf-8")
        text = report_of(doctor.check_power)
        assert "sleeps after 30 minutes" in text and "lid" not in text, text
        said["lid"] = b"Current AC: 0x00000001\nCurrent DC: 0x00000001\n"     # closing it sleeps
        assert "Closing the lid" in report_of(doctor.check_power)
        said["lid"] = b"Current AC: 0x00000000\nCurrent DC: 0x00000001\n"     # plugged in: do nothing
        assert "lid" not in report_of(doctor.check_power)
        said["power"] = arabic + b"AC: 0x00000000\nDC: 0x00000258\n"
        assert "stays awake" in report_of(doctor.check_power)
        for nothing in (b"", None):
            said["power"] = nothing
            assert report_of(doctor.check_power) == ""

        server.public_host = lambda: ""
        assert report_of(doctor.check_tunnel) == ""
        server.public_host = lambda: "my-pc.tail1.ts.net"
        tunnel.find = lambda: None
        assert "not on this PC" in report_of(doctor.check_tunnel)
        tunnel.find = lambda: "C:/ts.exe"
        for state, words in (({"on": False, "name": ""}, "signed out"),
                             ({"on": True, "name": "x", "expires": "2027-06-01"}, "Disable key expiry"),
                             ({"on": True, "name": "x"}, "stays signed in"), ({}, ""),
                             ({"on": True, "name": "x", "account": "a@std-zuj.edu.jo"}, "university account")):
            tunnel.state = lambda exe, state=state: state
            text = report_of(doctor.check_tunnel)
            assert words in text if words else text == "", (state, text)
        signin_guard.blocked = lambda site, now=None: site == "moodle"
        text = report_of(doctor.check_state)
        assert "was refused" in text and "I changed my university password" in text, text
    finally:
        doctor.subprocess, server.public_host, tunnel.find, tunnel.state, signin_guard.blocked = keep

    ran = lambda args, **kw: SimpleNamespace(returncode=0, stdout='{"BackendState": "Running", "Self": '
                                             '{"DNSName": "a.tail1.ts.net.", "KeyExpiry": "2027-06-01T10:00:00Z"}}')
    assert tunnel.state("C:/ts.exe", ran)["expires"] == "2027-06-01"


def test_the_installer_finishes_the_last_steps_and_checks_each():
    """tools/finish.py: the portal password is tried during the installation and asked again when refused; the PC is
    kept awake and stays signed in to Tailscale; a phone counts as connected only when it paired; a test message goes
    once notifications are on. Every step can be skipped and none ends the installation."""
    from types import SimpleNamespace
    from dotenv import dotenv_values
    from uninotifier import classtable, doctor, maintenance, notifier, portal, setup
    from uninotifier.tools import finish
    from uninotifier.web import __main__ as pairing, auth, push, server, tunnel

    class Script(setup.Console):
        def __init__(self, answers):
            self.answers, self.said, self.asked = list(answers), [], []

        def say(self, text=""):
            self.said.append(text)

        def ask(self, prompt, secret=False):
            self.asked.append(prompt)
            if not self.answers:
                raise EOFError
            answer = self.answers.pop(0)
            return answer() if callable(answer) else answer

        def heard(self, words):
            return any(words in line for line in self.said)

    keep = (classtable.read, classtable.keep, classtable.known, classtable.announce, portal.credentials,
            paths.ENV_FILE, doctor._plugged_in, finish._ran, finish.sys, finish.webbrowser, finish.app_answers,
            tunnel.find, tunnel.state, auth.devices, push.devices, pairing.main, notifier.send_message,
            server.public_host)
    tmp = Path(tempfile.mkdtemp(prefix="finish-"))
    try:
        # --- the timetable: a wrong portal password is asked again, what was just typed offered (not what the process
        # started with), and the right one's table is kept and told
        paths.ENV_FILE = tmp / ".env"
        paths.ENV_FILE.write_text("PORTAL_USERNAME=209900001\nPORTAL_PASSWORD=old\nAUTO_CHECK_IN=false\n",
                                  encoding="utf-8")
        refused = portal.PortalError(f"The portal refused the sign-in: {portal.WRONG_PASSWORD}")
        outcomes, kept, told = [], [], []

        def read():
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        classtable.read, classtable.known, portal.credentials = read, (lambda: False), (lambda: ("209900001", "old"))
        classtable.keep = lambda slots, unclear: kept.append(slots)
        classtable.announce = told.append

        outcomes = [refused, refused, ([{"day": "sun"}], [{"code": "0110"}])]
        console = Script(["209900002", "second", "y", "", "third", ""])
        finish.timetable(console)
        now = dotenv_values(paths.ENV_FILE)
        assert (now["PORTAL_USERNAME"], now["PORTAL_PASSWORD"], now["AUTO_CHECK_IN"]) == ("209900002", "third", "true"), \
            (now, console.asked)
        assert kept == [[{"day": "sun"}]] and len(told) == 1 and console.answers == []
        assert any("[209900002]" in prompt for prompt in console.asked), "the new name is offered"
        assert console.heard("did not accept") and console.heard("1 class day") and console.heard("could not be read:")

        outcomes, console = [refused], Script(["", "", ""])      # Enter keeps the refused one: it is not sent again
        finish.timetable(console)
        assert console.heard("Nothing else is tried") and outcomes == [] and len(kept) == 1
        outcomes = [refused, refused, refused]
        console = Script(["", "a", "", "", "b", ""])
        finish.timetable(console)
        assert outcomes == [] and console.heard("Nothing else is tried") and console.answers == [], console.said
        outcomes, console = [refused], Script(["", "has ${HOME} in it", ""])      # .env cannot keep it: said why
        finish.timetable(console)
        assert console.heard("[WARN]") and dotenv_values(paths.ENV_FILE)["PORTAL_PASSWORD"] == "b", console.said
        for outcome, words in ((maintenance.PortalUnavailable("registration portal", "maintenance"), "could not be read"),
                               (portal.PortalError("a code is needed"), "could not be read"), (([], []), "no timetable yet")):
            outcomes, console = [outcome], Script([])
            finish.timetable(console)
            assert console.heard(words) and not console.asked and len(kept) == 1, (outcome, console.said)
        classtable.known = lambda: True
        console = Script([])
        finish.timetable(console)
        assert console.said == [], "read already"

        # --- staying awake: asked only when the PC sleeps; no leaves it as it is
        ran, sleeping = [], {"STANDBYIDLE": 1800, "LIDACTION": 1}
        finish.sys = SimpleNamespace(platform="win32")
        doctor._plugged_in = lambda group, setting: sleeping[setting]
        finish._ran = ran.append
        finish.keep_awake(Script(["n"]))
        assert ran == []

        def obey(args):
            ran.append(args)
            if "standby-timeout-ac" in args:
                sleeping["STANDBYIDLE"] = 0
            if "LIDACTION" in args:
                sleeping["LIDACTION"] = 0
        finish._ran = obey
        console = Script([""])
        finish.keep_awake(console)
        assert console.heard("stays awake") and ["powercfg", "/setactive", "SCHEME_CURRENT"] in ran, (console.said, ran)
        console = Script([])
        finish.keep_awake(console)
        assert console.said == [] and not console.asked, "nothing to change"
        sleeping["STANDBYIDLE"], finish._ran = 600, lambda args: None          # Windows says no (a managed PC)
        console = Script([""])
        finish.keep_awake(console)
        assert console.heard("did not let me")

        # --- Tailscale's sign-out date: its page opened, checked again
        opened, expires = [], {"expires": "2027-05-31"}
        finish.webbrowser = SimpleNamespace(open=opened.append)
        tunnel.find, tunnel.state = (lambda: "ts.exe"), (lambda exe: dict(expires))
        console = Script([lambda: expires.clear() or ""])
        finish.stay_signed_in(console)
        assert opened == [finish.MACHINES] and console.heard("stays signed in")
        console = Script([])
        finish.stay_signed_in(console)
        assert console.said == [] and len(opened) == 1

        # --- the phone: connected only when a device really paired; a test message only once that device gets them
        devices, links, subscribed, sent = [], [], [], []
        finish.app_answers = lambda: True
        auth.devices = lambda: list(devices)
        push.devices = lambda: len(subscribed)
        notifier.send_message = sent.append
        pairing.main = lambda argv: links.append(argv) or 0
        server.public_host = lambda: ""
        console = Script([])
        finish.connect(console, again=True)
        assert console.heard("cannot reach this PC yet") and links == [] and console.asked == []
        server.public_host = lambda: "your-pc.example.ts.net"

        console = Script(["", "n", lambda: devices.append("phone") or "",        # not yet, a new code, paired
                          "", lambda: subscribed.append(1) or ""])               # not on yet, then on
        finish.connect(console)
        assert links == [["pair"], ["pair"]] and console.heard("Not connected yet") and console.heard("is connected")
        assert console.heard("Not on yet") and len(sent) == 1 and "ready" in sent[0]
        console = Script([])
        finish.connect(console)                              # the installer run again: all done, nothing sent twice
        assert console.heard("already connected") and len(links) == 2 and len(sent) == 1

        console = Script(["s"])                              # another device, skipped: nothing is claimed or sent
        finish.connect(console, again=True)
        assert len(links) == 3 and not console.heard("is connected") and len(sent) == 1
        console = Script([lambda: devices.append("laptop") or "", "", "s"])     # the first phone's count is not enough
        finish.connect(console, again=True)
        assert console.heard("Not on yet") and len(sent) == 1

        subscribed.clear()                                   # connected before, notifications never switched on
        console = Script([lambda: subscribed.append(1) or ""])
        finish.connect(console)
        assert len(sent) == 2
        finish.app_answers = lambda: False
        console = Script([])
        finish.connect(console, again=True)
        assert console.heard("did not start") and len(links) == 4

        # --- the whole of it: a closed window or an unexpected error never fails the installation
        finish.app_answers = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        console = Script([""])
        assert finish.main(["phone"], console) == 0 and console.heard("could not be done")
        finish.app_answers = lambda: True
        devices.clear()
        console = Script([])                                    # closed at the first question
        assert finish.main(["pair"], console) == 0 and console.heard("UniNotifier menu")
        assert finish.main(["nonsense"], Script([])) == 2
    finally:
        (classtable.read, classtable.keep, classtable.known, classtable.announce, portal.credentials,
         paths.ENV_FILE, doctor._plugged_in, finish._ran, finish.sys, finish.webbrowser, finish.app_answers,
         tunnel.find, tunnel.state, auth.devices, push.devices, pairing.main, notifier.send_message,
         server.public_host) = keep
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_menu_and_the_desktop_icon_open_real_commands():
    """UniNotifier.bat opens scripts/menu.ps1; every command of the menu and of the installer's last steps exists,
    so a renamed module cannot leave a student with a number that does nothing."""
    import importlib
    menu = (paths.ROOT / "scripts" / "menu.ps1").read_text(encoding="utf-8")
    installer = (paths.ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
    assert "menu.ps1" in (paths.ROOT / "UniNotifier.bat").read_text(encoding="utf-8")
    assert "'UniNotifier.bat'" in installer and "AddDesktopIcon" in installer
    for text in (menu, installer):
        for module in re.findall(r"-m (uninotifier[\w.]*)", text):
            importlib.import_module(module if module != "uninotifier.web" else "uninotifier.web.__main__")
        for script in re.findall(r"'(\w+\.ps1)'", text):
            assert (paths.ROOT / "scripts" / script).is_file(), script
    for number in "0123456":
        assert f"'{number}' {{" in menu and f"  {number}  " in menu, number


def test_the_doctor_says_when_the_clock_is_another_countrys():
    """The timetable's times are Jordan's: a PC set to another zone reminds at the wrong hour."""
    import contextlib
    import io
    from uninotifier import doctor
    for offset, warned in ((3 * 3600, False), (2 * 3600, True), (0, True)):
        report, out = doctor.Report(), io.StringIO()
        with contextlib.redirect_stdout(out):
            doctor.check_clock(report, offset)
        assert ("Amman" in out.getvalue()) is warned and report.failed == 0, offset

def test_nothing_the_app_says_carries_an_emoji():
    """Messages, screens and the news a new version brings are words; the app draws its own icons. Plain typographic
    marks (a tick, a cross, a star) are not emojis."""
    import re
    emoji = re.compile("[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u2604\u2606-\u2712\u2714\u2716\u2718-\u27BF"
                       "\u2B00-\u2BFF\uFE0F\u25B6\u25C0\u2139\u203C\u2049\u21A9]")
    files = [path for pattern in ("*.py", "*.js", "*.css", "*.html", "*.webmanifest")
             for path in (paths.ROOT / "src").rglob(pattern)]
    assert len(files) > 50, "the sources were not found"
    found = [f"{path.name}:{number}" for path in [*files, paths.ROOT / "NEWS.md"]
             for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if emoji.search(line)]
    assert not found, f"emojis in what the app says: {found[:12]}"
