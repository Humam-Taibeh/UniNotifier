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
    exists (a bare module name such as `access.py` is one of the package's; the owner's private files and folders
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
    """Importing any module is side-effect free (a tool once sent a Telegram message on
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
    # stay empty (views.py once read schedule.json at import and wrote schedule.last_good.json)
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
    in the log, and on Telegram when Telegram itself is set up — never a traceback."""
    from uninotifier import envcheck
    assert envcheck.problems() == [], envcheck.problems()        # the made-up .env is complete

    # values copied unchanged from .env.example count as not set
    example = {k: v for k, v in __import__("dotenv").dotenv_values(paths.ENV_EXAMPLE).items() if v}
    for name in ("ZUJ_USERNAME", "ZUJ_PASSWORD", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        assert name not in example or _with_env({name: example[name]}, lambda n=name: envcheck.value(n)) == "", name
    for raw in ("your_password", "https://hc-ping.com/your-check-uuid", "https://x.org/class/<class-id>/a",
                "C:\\path\\to\\your\\semester\\folder", "..."):
        assert _with_env({"HEALTHCHECK_URL": raw}, lambda: envcheck.value("HEALTHCHECK_URL")) == "", raw
    assert _with_env({"ZUJ_PASSWORD": " s3cret "}, lambda: envcheck.value("ZUJ_PASSWORD")) == "s3cret"

    # who needs what: the bot runs without the Moodle password, the check doesn't
    missing = _with_env({"ZUJ_PASSWORD": ""}, lambda: (envcheck.problems("bot"), envcheck.problems("monitor")))
    assert missing[0] == [] and len(missing[1]) == 1 and missing[1][0].startswith("ZUJ_PASSWORD is not set"), missing
    shape = _with_env({"TELEGRAM_BOT_TOKEN": "not a token", "ZUJ_USERNAME": "no-at-sign"}, envcheck.problems)
    assert any(p.startswith("TELEGRAM_BOT_TOKEN doesn't look right") for p in shape)
    assert any(p.startswith("ZUJ_USERNAME doesn't look right") for p in shape), shape
    other = _with_env({"ADMIN_USER_ID": "7"}, envcheck.problems)
    assert other == ["TELEGRAM_CHAT_ID must be your private chat with the bot - the same number as ADMIN_USER_ID."], other
    warned = _with_env({"PORTAL_USERNAME": "u1234567", "PORTAL_PASSWORD": "", "CAMBRIDGE_UNTIL": "2020-01-31",
                        "CAMBRIDGE_ASSIGNMENTS_URL": "", "ARCHIVE_ROOT": "relative\\folder"}, envcheck.warnings)
    assert len(warned) == 4 and envcheck.problems() == [], warned

    # require(): the run ends with exit code 2 and the list; Telegram hears about it once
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
    # without Telegram there is no one to tell: the log and the console only
    _fresh_failsafe()
    assert _with_env({"TELEGRAM_BOT_TOKEN": ""}, lambda: stopped("bot")) == envcheck.EXIT_CONFIG
    failsafe.wait_idle()
    assert OUTBOX == []
    text = envcheck.report(["X is not set - y."])
    assert "  - X is not set - y." in text and str(paths.ENV_FILE) in text and "uninotifier.doctor" in text


def test_the_setup_asks_five_things_and_writes_the_settings_file():
    """setup.py: a new student answers in the console and never edits a file. Each answer is asked again
    until it has the right shape, the token is checked with Telegram, the Telegram Id is found from the
    Start pressed in the bot, a password is never shown, and what is written to .env is read back to prove
    every value survived."""
    from dotenv import dotenv_values
    from uninotifier import setup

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
    keep = (setup.restrict, setup.telegram_bot, setup.telegram_people, setup.telegram_hello, setup.requests.get,
            paths.ENV_FILE)
    setup.restrict = lambda path: True
    try:
        # --- what is written: every explanation of .env.example stays, only the values change
        env = tmp / ".env"
        tricky = {"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "p#ss w'ord \"x\" back\\slash",
                  "TELEGRAM_BOT_TOKEN": "111111111:AAAAAAAA-bbbb_cc", "TELEGRAM_CHAT_ID": "555", "ADMIN_USER_ID": "555",
                  "PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "كلمة $ign=100%", "AUTO_CHECK_IN": "true"}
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
        setup.write_env({"ZUJ_PASSWORD": "another one", "BOT_POLL_TIMEOUT": "30"}, env)
        again = dotenv_values(env)
        assert again["ZUJ_PASSWORD"] == "another one" and again["HEALTHCHECK_URL"] == "https://hc-ping.com/made-up"
        assert again["MY_OWN"] == "1" and again["BOT_POLL_TIMEOUT"] == "30" and "# my own note" in env.read_text(encoding="utf-8")
        # a value the file format would change is refused, and the file is put back as it was
        before = env.read_text(encoding="utf-8")
        try:
            setup.write_env({"ZUJ_PASSWORD": "${HOME}x"}, env)
            raise AssertionError("a value that does not survive must be refused")
        except setup.SetupError as e:
            assert "ZUJ_PASSWORD" in str(e) and "Nothing was changed" in str(e)
        assert env.read_text(encoding="utf-8") == before
        assert setup.render("A=1\nB=2\n", {"B": "x y", "C": "3"}) == "A=1\nB='x y'\n\n# Added by the setup\nC=3\n"

        # --- the conversation, with Telegram answering
        bots = [("refused", ""), ("ok", "my_uni_bot")]
        people = [[], [{"id": "555", "name": "Sam (@sam)"}]]
        hello = []
        setup.telegram_bot = lambda token: bots.pop(0)
        setup.telegram_people = lambda token: people.pop(0)
        setup.telegram_hello = lambda token, chat: hello.append(chat) or "ok"
        console = Script(["not-an-email", "209900001@std-zuj.edu.jo",       # 1: asked again until it is an e-mail
                          "", "pa ss#1",                                    # 2: needed
                          "123", "111111111:AAAAAAAAAAAA", "222222222:BBBBBBBBBBBB",   # 3: a shape, a refusal, the real one
                          "", "", "",                                       # 4: Enter (nobody yet), Enter, "is that you?" -> yes
                          "209900001", "portal pw", "y"])                   # 5: the portal and automatic check-in
        values = setup.converse(console, saved=nothing)
        assert values == {"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "pa ss#1",
                          "TELEGRAM_BOT_TOKEN": "222222222:BBBBBBBBBBBB", "TELEGRAM_CHAT_ID": "555", "ADMIN_USER_ID": "555",
                          "PORTAL_USERNAME": "209900001", "PORTAL_PASSWORD": "portal pw", "AUTO_CHECK_IN": "true"}, values
        assert console.answers == [] and hello == ["555"], "the bot's first message goes to the chat that was found"
        said = "\n".join(console.said)
        for line in ("it should be an e-mail address", "This one is needed.", "Telegram does not know this token",
                     "[ OK ] Your bot: @my_uni_bot", "t.me/my_uni_bot", "No message has reached the bot yet",
                     "[ OK ] Look at Telegram"):
            assert line in said, line
        assert any("I see Sam (@sam). Is that you?" in prompt for prompt, _ in console.asked)
        hidden_prompts = [prompt.strip() for prompt, hidden in console.asked if hidden]
        assert {p.split(":")[0].split(" [")[0] for p in hidden_prompts} == {"Password", "Token", "Portal password"}, hidden_prompts
        assert all(hidden for prompt, hidden in console.asked if "assword" in prompt or "Token" in prompt), "never echoed"
        assert not any("userinfobot" in line for line in console.said), "no Id to look up when the bot can be asked"

        # --- offline (or Telegram not reachable): nothing is checked, the Id is typed; the portal is skipped
        def never(*a, **k):
            raise AssertionError("no network in an offline setup")
        setup.telegram_bot = setup.telegram_people = setup.telegram_hello = never
        console = Script(["209900001@std-zuj.edu.jo", "pw", "222222222:BBBBBBBBBBBB", "abc", "555", ""])
        values = setup.converse(console, offline=True, saved=nothing)
        assert values["TELEGRAM_CHAT_ID"] == "555" and values["PORTAL_USERNAME"] == "" and values["AUTO_CHECK_IN"] == ""
        assert any("userinfobot" in line for line in console.said) and any("should be a number" in line for line in console.said)
        setup.telegram_bot = lambda token: ("unreachable", "")
        console = Script(["209900001@std-zuj.edu.jo", "pw", "222222222:BBBBBBBBBBBB", "555", ""])
        assert setup.converse(console, saved=nothing)["TELEGRAM_BOT_TOKEN"] == "222222222:BBBBBBBBBBBB"
        assert any("cannot be reached" in line for line in console.said), "saved as typed; the doctor checks it later"

        # --- the bot already runs (its updates cannot be read), or several people wrote to it
        setup.telegram_bot = lambda token: ("ok", "my_uni_bot")
        setup.telegram_hello = lambda token, chat: "blocked"
        setup.telegram_people = lambda token: None
        console = Script(["209900001@std-zuj.edu.jo", "pw", "222222222:BBBBBBBBBBBB", "", "777", ""])
        assert setup.converse(console, saved=nothing)["ADMIN_USER_ID"] == "777"
        assert any("press START in t.me/my_uni_bot" in line for line in console.said), "told when the bot could not write yet"
        setup.telegram_people = lambda token: [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}]
        console = Script(["209900001@std-zuj.edu.jo", "pw", "222222222:BBBBBBBBBBBB", "", "2", ""])
        assert setup.converse(console, saved=nothing)["TELEGRAM_CHAT_ID"] == "2"

        # --- run again: Enter keeps what is saved, and a saved password is never shown
        kept = dict(values, ZUJ_PASSWORD="the saved secret", PORTAL_USERNAME="209900001", PORTAL_PASSWORD="portal secret",
                    AUTO_CHECK_IN="true", TELEGRAM_CHAT_ID="555")
        console = Script(["", "", "", "", "", "", ""])
        again = setup.converse(console, offline=True, saved=lambda name: kept.get(name, ""))
        assert again["ZUJ_PASSWORD"] == "the saved secret" and again["PORTAL_PASSWORD"] == "portal secret"
        assert again["AUTO_CHECK_IN"] == "true", "Enter keeps the choice that was made"
        shown = "\n".join(console.said + [prompt for prompt, _ in console.asked])
        assert "the saved secret" not in shown and "portal secret" not in shown and "Enter keeps the saved one" in shown

        # --- Telegram's answers, read
        class Answer:
            def __init__(self, data):
                self.data = data

            def json(self):
                return self.data
        updates = {"ok": True, "result": [
            {"message": {"chat": {"id": 555, "type": "private"}, "from": {"first_name": "Sam", "username": "sam"}}},
            {"message": {"chat": {"id": -100, "type": "group"}, "from": {"first_name": "Group"}}},
            {"message": {"chat": {"id": 9, "type": "private"}, "from": {"first_name": "Bot", "is_bot": True}}},
            {"message": {"chat": {"id": 777, "type": "private"}, "from": {"first_name": "Lina", "last_name": "K"}}},
            {"message": {"chat": {"id": 555, "type": "private"}, "from": {"first_name": "Sam", "username": "sam"}}},
            {"edited_message": {}}]}
        asked = []
        setup.requests.get = lambda url, params=None, timeout=None: asked.append((url, params)) or Answer(updates)
        assert keep[2]("111:tok") == [{"id": "555", "name": "Sam (@sam)"}, {"id": "777", "name": "Lina K"}], "newest first, once each"
        assert asked[0][0].endswith("/bot111:tok/getUpdates")
        setup.requests.get = lambda url, params=None, timeout=None: Answer({"ok": True, "result": {"username": "my_uni_bot"}})
        assert keep[1]("t") == ("ok", "my_uni_bot") and keep[3]("t", "555") == "ok"
        setup.requests.get = lambda url, params=None, timeout=None: Answer({"ok": False, "error_code": 409})
        assert keep[1]("t") == ("refused", "") and keep[2]("t") is None and keep[3]("t", "555") == "blocked"

        def down(url, params=None, timeout=None):
            raise setup.requests.ConnectionError("no route")
        setup.requests.get = down
        assert keep[1]("t") == ("unreachable", "") and keep[2]("t") is None and keep[3]("t", "555") == "unreachable"

        # --- python -m uninotifier.setup --demo: the whole conversation with made-up answers — Telegram played
        # by the setup itself, nothing contacted (requests.get still raises "no route" here), nothing written
        paths.ENV_FILE = tmp / "demo" / ".env"
        setup.telegram_bot, setup.telegram_people, setup.telegram_hello = keep[1], keep[2], keep[3]
        console = Script(["fake@std-zuj.edu.jo", "fake password", "123456789:FAKEFAKEFAKE",
                          "", "",                                           # Enter after Start; "is that you?" -> yes
                          "209900001", "fake portal", "y"])
        assert setup.main(["--demo"], console) == 0 and console.answers == []
        said = "\n".join(console.said)
        assert not paths.ENV_FILE.exists() and not paths.ENV_FILE.parent.exists(), "a try-out writes nothing"
        assert "[ OK ] Your bot: @your_uni_bot" in said and "Look at Telegram" in said and "nothing was written" in said
        assert "ZUJ_USERNAME=fake@std-zuj.edu.jo" in said and "ZUJ_PASSWORD=<13 characters, hidden>" in said
        assert "AUTO_CHECK_IN=true" in said and "TELEGRAM_CHAT_ID=123456789" in said
        assert "fake password" not in said and "FAKEFAKEFAKE" not in said and "fake portal" not in said, \
            "a password or token is never shown again"
        assert (setup.telegram_bot, setup.telegram_people, setup.telegram_hello) == keep[1:4], "Telegram is real again after"
        assert setup.main(["--demo"], Script([])) == 0, "stopped half-way (no more answers): nothing changed, no error"

        # --- python -m uninotifier.setup --answers FILE: an automated install; a wrong answer changes nothing
        paths.ENV_FILE = tmp / "auto" / ".env"
        paths.ENV_FILE.parent.mkdir()
        answers = tmp / "answers.json"
        answers.write_text(json.dumps({"ZUJ_USERNAME": "209900001@std-zuj.edu.jo", "ZUJ_PASSWORD": "pw",
                                       "TELEGRAM_BOT_TOKEN": "222222222:BBBBBBBBBBBB", "TELEGRAM_CHAT_ID": "555"}), encoding="utf-8")
        console = Script([])
        assert setup.main(["--answers", str(answers)], console) == 0 and "[ OK ] Saved to .env" in console.said[-1]
        assert dotenv_values(paths.ENV_FILE)["TELEGRAM_CHAT_ID"] == "555"
        answers.write_text(json.dumps({"TELEGRAM_CHAT_ID": "not a number"}), encoding="utf-8")
        console = Script([])
        assert setup.main(["--answers", str(answers)], console) == 1 and console.said[-1].startswith("[FAIL] TELEGRAM_CHAT_ID")
        answers.write_text(json.dumps({"NO_SUCH_SETTING": "1"}), encoding="utf-8")
        assert setup.main(["--answers", str(answers)], Script([])) == 1
        assert dotenv_values(paths.ENV_FILE)["TELEGRAM_CHAT_ID"] == "555", "a refused file changes nothing"

        # --- --slack: the app's settings copied for pasting, the token checked, you found, a first message
        from uninotifier import slack
        keep_slack = (slack.who, slack.people, slack.conversation, slack.post, setup.copy_to_clipboard, slack.call)
        clipboard, posted = [], []

        def app_check(token, method, data=None, timeout=None):
            assert method == "apps.connections.open"
            if token != "xapp-good-token-2222":
                raise slack.SlackError("invalid_auth")
            return {"ok": True, "url": "wss://made.up/"}

        def who(token):
            if token != "xoxb-good-token-1111":
                raise slack.SlackError("invalid_auth")
            return {"team": "UniNotifier", "bot": "uninotifier"}
        try:
            slack.who = who
            slack.people = lambda token: [{"id": "U1", "name": "Someone Else"}, {"id": "U2", "name": "Sam"}]
            slack.conversation = lambda token, user: {"U2": "D0999ZZZZ"}[user]
            slack.post = lambda token, channel, text: posted.append((channel, text)) or {"ok": True}
            setup.copy_to_clipboard = lambda text: clipboard.append(text) or True
            slack.call = app_check
            console = Script(["not-a-slack-token",                   # not the shape: asked again
                              "xoxb-bad-token-0000",                 # refused by Slack: asked again
                              "xoxb-good-token-1111",
                              "2",                                   # which of the two people you are
                              "xapp-bad-token-0000",                 # the app-level token, refused: asked again
                              "xapp-good-token-2222",
                              ""])                                   # messages to Slack: yes (the default)
            assert setup.main(["--slack"], console) == 0, console.said
            assert json.loads(clipboard[0])["oauth_config"]["scopes"]["bot"], "the manifest is what was copied"
            assert all(secret for prompt, secret in console.asked if "Token" in prompt), "the token is never shown"
            assert posted == [("D0999ZZZZ", setup.SLACK_HELLO)]
            saved = dotenv_values(paths.ENV_FILE)
            assert (saved["SLACK_BOT_TOKEN"], saved["SLACK_CHANNEL"], saved["NOTIFY_VIA"]) == (
                "xoxb-good-token-1111", "D0999ZZZZ", "slack")
            assert (saved["SLACK_APP_TOKEN"], saved["SLACK_USER"]) == ("xapp-good-token-2222", "U2")
            assert all(secret for prompt, secret in console.asked if "App-Level" in prompt)
            assert any("Buttons and menus: on" in line for line in console.said)
            assert saved["TELEGRAM_CHAT_ID"] == "555", "the Telegram settings stay as they were"
            assert any("setup_tasks.ps1" in line for line in console.said), "it says how the bot picks it up"
        finally:
            slack.who, slack.people, slack.conversation, slack.post, setup.copy_to_clipboard, slack.call = keep_slack
    finally:
        (setup.restrict, setup.telegram_bot, setup.telegram_people, setup.telegram_hello, setup.requests.get,
         paths.ENV_FILE) = keep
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
        assert code == 1 and "copy schedule.example.json to no-such-schedule.json" in text, text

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

        # Telegram not reached: a network that blocks Telegram is told apart from no internet at all
        import requests
        keep_net = (requests.get, requests.head)

        def no_telegram(url, **kw):
            raise requests.ConnectionError("cut")
        try:
            requests.get = no_telegram
            requests.head = lambda url, **kw: object()                       # the university's site answers
            report = doctor.Report()
            with contextlib.redirect_stdout(io.StringIO()) as out:
                _with_env({"TELEGRAM_BOT_TOKEN": "123456789:AAAAAAAAAA", "TELEGRAM_CHAT_ID": "1"},
                          lambda: doctor.check_telegram(report, send=False))
            assert report.failed == 1 and "this network blocks Telegram" in out.getvalue(), out.getvalue()
            assert "VPN" in out.getvalue() and "Nothing is lost" in out.getvalue()
            requests.head = no_telegram                                      # nothing answers: the internet is down
            report = doctor.Report()
            with contextlib.redirect_stdout(io.StringIO()) as out:
                _with_env({"TELEGRAM_BOT_TOKEN": "123456789:AAAAAAAAAA", "TELEGRAM_CHAT_ID": "1"},
                          lambda: doctor.check_telegram(report, send=False))
            assert report.failed == 0 and "check the internet connection" in out.getvalue(), out.getvalue()
        finally:
            requests.get, requests.head = keep_net
    finally:
        doctor.check_browser, doctor.check_tasks = keep


def test_the_doctor_checks_the_connections_the_browser_and_the_tasks():
    """The doctor's online and system checks, each with its plain-words fix: Telegram (token refused, chat not
    started, reachable, the test message), Slack (not set up though chosen, working, refused, unreachable),
    Chromium (there, missing, Playwright broken), the scheduled tasks (registered here, missing, another copy's,
    unreadable), and the settings, timetable, archive, session and Cambridge One cases the offline run never meets."""
    import contextlib
    import io
    import subprocess
    import requests
    import playwright.sync_api as sync_api
    from types import SimpleNamespace
    from uninotifier import archive, cambridge, doctor, schedule, slack

    def report_of(check, *args):
        report, out = doctor.Report(), io.StringIO()
        with contextlib.redirect_stdout(out):
            check(report, *args)
        return report.failed, out.getvalue()

    def answer(**data):
        return SimpleNamespace(json=lambda: data)
    keep = (requests.get, requests.post, slack.settings, slack.mode, slack.who, slack.post, slack.active,
            sync_api.sync_playwright, doctor.subprocess, paths.ENV_FILE, paths.SCHEDULE_FILE, schedule.AUTO_FILE,
            archive.ARCHIVE_ROOT, paths.DATA, cambridge.configured, cambridge.closed_on)
    telegram = {"TELEGRAM_BOT_TOKEN": "123456789:AAAAAAAAAA", "TELEGRAM_CHAT_ID": "1"}
    try:
        requests.get = lambda url, **kw: answer(ok=False)
        failed, text = _with_env(telegram, lambda: report_of(doctor.check_telegram, False))
        assert failed == 1 and "refused the bot token" in text and "@BotFather" in text
        requests.get = lambda url, **kw: answer(ok=True, result={"username": "made_up_bot"}) if "getMe" in url else answer(ok=False)
        failed, text = _with_env(telegram, lambda: report_of(doctor.check_telegram, False))
        assert failed == 1 and "t.me/made_up_bot" in text and "press Start" in text
        requests.get = lambda url, **kw: answer(ok=True, result={"username": "made_up_bot"})
        requests.post = lambda url, **kw: answer(ok=True)
        failed, text = _with_env(telegram, lambda: report_of(doctor.check_telegram, True))
        assert failed == 0 and "@made_up_bot" in text and "Test message sent" in text
        requests.post = lambda url, **kw: answer(ok=False, description="Forbidden")
        assert "Test message refused: Forbidden" in _with_env(telegram, lambda: report_of(doctor.check_telegram, True))[1]
        assert "Telegram not checked" in _with_env({"TELEGRAM_BOT_TOKEN": ""}, lambda: report_of(doctor.check_telegram, False))[1]

        slack.settings, slack.mode = lambda: None, lambda: "slack"
        failed, text = report_of(doctor.check_slack, False)
        assert failed == 1 and "setup --slack" in text
        slack.mode = lambda: "telegram"
        assert report_of(doctor.check_slack, False) == (0, ""), "Slack neither chosen nor set up: not mentioned"
        posted = []
        slack.settings, slack.mode, slack.active = lambda: ("xoxb-made-up", "D0999ZZZZ"), lambda: "slack", lambda: True
        slack.who, slack.post = lambda token: {"team": "Made Up Team"}, lambda token, channel, text: posted.append(channel)
        failed, text = report_of(doctor.check_slack, True)
        assert failed == 0 and '"Made Up Team" - your messages go to Slack' in text and posted == ["D0999ZZZZ"]

        def refused(token):
            raise slack.SlackError("invalid_auth")
        slack.who = refused
        failed, text = report_of(doctor.check_slack, False)
        assert failed == 1 and "Slack refused the app (invalid_auth)" in text

        def unreachable(token):
            raise requests.ConnectionError("cut")
        slack.who, slack.active = unreachable, lambda: False
        failed, text = report_of(doctor.check_slack, False)
        assert failed == 0 and "[WARN] Couldn't reach Slack" in text, "not the way in use: a warning"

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
        paths.ENV_FILE = keep[9]

        work = Path(tempfile.mkdtemp(prefix="uninotifier-doctor-"))
        paths.SCHEDULE_FILE = work / "schedule.json"
        paths.SCHEDULE_FILE.write_text("{ not json", encoding="utf-8")
        assert "schedule.json is not valid JSON" in report_of(doctor.check_schedule)[1]
        paths.SCHEDULE_FILE.write_text(json.dumps({"days": {"mon": [{"start": "25:00"}]}}), encoding="utf-8")
        failed, text = report_of(doctor.check_schedule)
        assert failed >= 1 and "[FAIL] schedule.json:" in text
        paths.SCHEDULE_FILE = work / "absent.json"
        schedule.AUTO_FILE = work / "schedule.auto.json"
        schedule.AUTO_FILE.write_text(json.dumps(json.loads(keep[10].read_text(encoding="utf-8"))), encoding="utf-8")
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
        (requests.get, requests.post, slack.settings, slack.mode, slack.who, slack.post, slack.active,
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
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][\w.]*", p) for p in pins), pins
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


def test_a_student_on_slack_needs_no_telegram_at_all():
    """The messages go to Slack: a missing Telegram token or Id is no problem (the monitor and the bot start), and
    with the Telegram settings absent the programs still get plain strings to pass around. Telegram stays required
    when Telegram is the way."""
    from uninotifier import envcheck
    slack_only = {"NOTIFY_VIA": "slack", "SLACK_BOT_TOKEN": "xoxb-good-token-1111", "SLACK_CHANNEL": "D0999ZZZZ",
                  "SLACK_USER": "U0999ZZZZ", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "ADMIN_USER_ID": ""}
    assert _with_env(slack_only, envcheck.problems) == [], "Slack alone is a complete setup"
    assert _with_env({**slack_only, "ZUJ_PASSWORD": ""}, envcheck.problems), "...but the university password is still needed"
    half = {**slack_only, "SLACK_CHANNEL": ""}
    assert any("TELEGRAM_BOT_TOKEN is not set" in p for p in _with_env(half, envcheck.problems)), "Slack half set up: Telegram is still asked for"
    telegram = {**slack_only, "NOTIFY_VIA": "telegram"}
    assert any("TELEGRAM_BOT_TOKEN is not set" in p for p in _with_env(telegram, envcheck.problems))


def test_the_setup_begins_by_asking_where_the_messages_go_and_slack_is_choice_two():
    """The student's setup: 1 = the app (the default, its own test), 2 = Slack (one conversation — e-mail, password,
    the Slack app, the portal), 3 = Telegram. In Slack's way no Telegram question is asked, the buttons' token is required, and
    the file written has NOTIFY_VIA=slack with the Slack settings and no Telegram ones."""
    from dotenv import dotenv_values
    from uninotifier import setup, slack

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

    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-choice-"))
    keep = (setup.restrict, paths.ENV_FILE, slack.who, slack.people, slack.conversation, slack.post,
            setup.copy_to_clipboard, slack.call)
    setup.restrict = lambda path: True
    paths.ENV_FILE = tmp / ".env"
    slack.who = lambda token: {"team": "My Uni", "bot": "uninotifier"}
    slack.people = lambda token: [{"id": "U2", "name": "Sam"}]
    slack.conversation = lambda token, user: "D0999ZZZZ"
    slack.post = lambda token, channel, text: {"ok": True}
    setup.copy_to_clipboard = lambda text: True
    slack.call = lambda token, method, data=None, timeout=None: {"ok": True}
    try:
        console = Script(["2",                                             # where: 2 = Slack
                          "209900001@std-zuj.edu.jo", "pass-word-1",         # the university
                          "xoxb-good-token-1111", "y",                       # the Slack app; "I see Sam. Is that you?"
                          "xapp-good-token-2222",                            # the buttons' token — required here
                          "209900001", "portal-pass", "n"])                  # the portal; no automatic check-in
        assert setup.main([], console) == 0, console.said
        saved = dotenv_values(paths.ENV_FILE)
        assert (saved["NOTIFY_VIA"], saved["SLACK_USER"], saved["SLACK_APP_TOKEN"]) == ("slack", "U2", "xapp-good-token-2222")
        assert not saved.get("TELEGRAM_BOT_TOKEN") and not any("Telegram bot" in l or "BotFather" in l for l in console.said)
        assert saved["ZUJ_USERNAME"] == "209900001@std-zuj.edu.jo" and saved["PORTAL_USERNAME"] == "209900001"
        assert all(secret for prompt, secret in console.asked if "Token" in prompt or "Password" in prompt or "password" in prompt)
        # the buttons' token cannot be skipped in this way (without it the bot has no menus)
        paths.ENV_FILE = tmp / "second.env"
        console = Script(["2", "209900001@std-zuj.edu.jo", "pass-word-1", "xoxb-good-token-1111", "y", "", "xapp-good-token-2222",
                          "", ])
        assert setup.main([], console) == 0
        assert sum("App-Level Token" in prompt for prompt, _ in console.asked) == 2, "an empty answer asks again"
        # 3 = Telegram: the old conversation, unchanged
        paths.ENV_FILE = tmp / "third.env"
        telegram = Script(["3", "209900001@std-zuj.edu.jo", "pass-word-1"])      # then the window closes at the bot token
        assert setup.main([], telegram) == 1 and any("Telegram bot" in l for l in telegram.said), telegram.said
    finally:
        (setup.restrict, paths.ENV_FILE, slack.who, slack.people, slack.conversation, slack.post,
         setup.copy_to_clipboard, slack.call) = keep
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_app_is_the_default_and_the_setup_opens_it_to_the_phone():
    """Enter = the app: e-mail, password, Tailscale (installed, signed in and its Funnel opened, each step done by the
    setup), the portal. The file holds NOTIFY_VIA=app, WEB_APP=true and the PC's https name, no Telegram example
    text, and nothing about Slack or Telegram is asked. A step that cannot be done still leaves a working app on this
    PC and says how to finish (`--app`). The Tailscale calls are argument lists with fixed programs."""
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

    def open_funnel(exe, port):
        calls.append(("funnel", port))
        return box["funnel"]

    def fresh(**kw):
        box.clear()
        box.update({"exe": None, "on": False, "can_sign_in": True, "funnel": True, "name": "my-pc.tail1234.ts.net", **kw})
        calls.clear()

    keep = (tunnel.find, tunnel.install, tunnel.state, tunnel.sign_in, tunnel.open_funnel, setup.restrict, paths.ENV_FILE)
    tunnel.find, tunnel.install, tunnel.sign_in, tunnel.open_funnel = lambda: box["exe"], install, sign_in, open_funnel
    tunnel.state = lambda exe: {"on": box["on"], "name": box["name"] if box["on"] else ""}
    setup.restrict = lambda path: True
    tmp = Path(tempfile.mkdtemp(prefix="uninotifier-app-"))
    try:
        # a new PC: Tailscale is installed, signed in and opened, all from the setup
        fresh()
        paths.ENV_FILE = tmp / ".env"
        console = Script(["",                                              # where: Enter = the app
                          "209900001@std-zuj.edu.jo", "pass-word-1",         # the university
                          "",                                                # "Install Tailscale now?" Enter = yes
                          "209900001", "portal-pass", "n"])                  # the portal; no automatic check-in
        assert setup.main([], console) == 0, console.said
        assert calls == ["install", "up", ("funnel", server.port())], calls
        saved = dotenv_values(paths.ENV_FILE)
        assert (saved["NOTIFY_VIA"], saved["WEB_APP"], saved["WEB_HOST"]) == ("app", "true", "my-pc.tail1234.ts.net")
        assert not any(envcheck._PLACEHOLDER.search(saved.get(n) or "") for n in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")), \
            "no example text is left (a real one already kept stays, for going back to Telegram)"
        assert not any(w in l for l in console.said for w in ("BotFather", "xoxb", "Slack workspace")), console.said
        assert any("1/4" in l for l in console.said) and any("4/4" in l for l in console.said), "four steps, numbered so"
        assert "   [ OK ] Your app's address: https://my-pc.tail1234.ts.net" in console.said
        assert _with_env(dict(saved), envcheck.problems) == [], "the app alone is a complete setup"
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
            assert values == {"WEB_APP": "true"}, (case, values)
            assert any("setup --app" in l for l in console.said), (case, console.said)
        # --app alone (Slack or Telegram kept): only the tunnel, and where the messages go is not changed
        fresh(exe="C:/ts.exe", on=True)
        paths.ENV_FILE = tmp / "slack.env"
        paths.ENV_FILE.write_text("NOTIFY_VIA=slack\nWEB_HOST=\n", encoding="utf-8")
        console = Script([])
        assert setup.main(["--app"], console) == 0, console.said
        saved = dotenv_values(paths.ENV_FILE)
        assert (saved["NOTIFY_VIA"], saved["WEB_APP"], saved["WEB_HOST"]) == ("slack", "true", "my-pc.tail1234.ts.net")
        assert any("uninotifier.web pair" in l for l in console.said)
    finally:
        (tunnel.find, tunnel.install, tunnel.state, tunnel.sign_in, tunnel.open_funnel, setup.restrict, paths.ENV_FILE) = keep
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
    assert setup.from_answers({"NOTIFY_VIA": "app", "WEB_APP": "true", "WEB_HOST": "my-pc.tail1234.ts.net"})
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

    keep = (server.enabled, server.public_host, auth.new_pairing, sys.modules.get("segno"))
    server.enabled, auth.new_pairing = (lambda: True), (lambda: "made-up-code")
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
        server.enabled, server.public_host, auth.new_pairing, segno = keep
        if segno is None:
            sys.modules.pop("segno", None)
        else:
            sys.modules["segno"] = segno


def test_a_slack_only_install_gives_the_programs_plain_values_not_telegram_examples():
    """With Slack set up and the Telegram settings empty (or still the .env.example texts), the bot and the monitor
    get a stand-in token and the Slack user as the chat — never 'your_telegram_bot_token'."""
    import subprocess
    env = {**os.environ, "NOTIFY_VIA": "slack", "SLACK_BOT_TOKEN": "xoxb-good-token-1111", "SLACK_CHANNEL": "D0999ZZZZ",
           "SLACK_USER": "U0999ZZZZ", "TELEGRAM_BOT_TOKEN": "your_telegram_bot_token", "TELEGRAM_CHAT_ID": "",
           "ADMIN_USER_ID": "", "PYTHONUTF8": "1"}                    # as the setup writes them for Slack
    code = ("from uninotifier.bot import chat; from uninotifier.monitor import config; "
            "print(chat.BOT_TOKEN, chat.CHAT_ID, config.BOT_TOKEN, config.CHAT_ID)")
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60, cwd=str(paths.ROOT))
    assert out.stdout.split() == ["0:slack", "1", "0:slack", "U0999ZZZZ"], (out.stdout, out.stderr[-300:])
    # ... and the bot starts there and serves its owner (the start-up check once stopped a Slack-only bot for good:
    # no Telegram id meant no owner, and nobody was told). Anyone else in the workspace is still nobody.
    check = ("import json; from uninotifier import access, slackbot; from uninotifier.bot import chat\n"
             "me, mine = slackbot._person('U0999ZZZZ'); other, theirs = slackbot._person('U0123OTHER')\n"
             "print(json.dumps([access.problems(chat.CHAT_ID), access.from_chat_id,\n"
             "  access.is_owner({'message': {'from': me, 'chat': mine, 'text': 'menu'}}),\n"
             "  access.is_owner({'message': {'from': other, 'chat': theirs, 'text': 'menu'}}),\n"
             "  str(mine['id']) == chat.CHAT_ID]))")
    for telegram_id in ("", "your_telegram_chat_id"):
        out = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, timeout=60, cwd=str(paths.ROOT),
                             env={**env, "TELEGRAM_CHAT_ID": telegram_id, "ADMIN_USER_ID": telegram_id})
        assert out.stdout.strip() and json.loads(out.stdout) == [[], False, True, False, True], (telegram_id, out.stdout,
                                                                                               out.stderr[-400:])
    # a Telegram id that is set keeps its meaning, also with Slack chosen (an install that moved to Slack)
    out = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, timeout=60, cwd=str(paths.ROOT),
                         env={**env, "TELEGRAM_CHAT_ID": "209900001", "ADMIN_USER_ID": "209900001"})
    assert json.loads(out.stdout)[0] == [] and json.loads(out.stdout)[2] is True, out.stdout


def test_the_settings_file_is_locked_to_you_in_two_safe_steps_and_slack_setup_says_what_failed():
    """setup.restrict: your account is given full access to .env first, and only when that worked is everyone else's
    access taken away — a failed first step never leaves the file open to nobody. No account Id, no change. The Slack
    part of the setup: a token Slack refuses is asked again, a person picked from a list, the buttons' token skipped
    (messages only) or refused then accepted, the manifest path said when the clipboard fails; and each thing that
    cannot be reached or read stops with a plain sentence, nothing changed."""
    import subprocess
    import requests
    from types import SimpleNamespace
    from uninotifier import setup, slack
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
        assert setup.copy_to_clipboard("x") is False
    finally:
        setup.subprocess = keep_subprocess

    class Script(setup.Console):
        def __init__(self, answers):
            self.answers, self.said = list(answers), []

        def say(self, text=""):
            self.said.append(text)

        def ask(self, prompt, secret=False):
            return self.answers.pop(0)

    def raises(error):
        def fail(*a, **k):
            raise error
        return fail
    keep = (slack.who, slack.people, slack.conversation, slack.post, slack.call, setup.copy_to_clipboard)
    tokens = iter([slack.SlackError("invalid_auth"), {"team": "My Uni"}])

    def who(token):
        answer = next(tokens)
        if isinstance(answer, Exception):
            raise answer
        return answer
    try:
        slack.who = who
        slack.people = lambda token: [{"id": "U1", "name": "Alex"}, {"id": "U2", "name": "Sam"}]
        slack.conversation = lambda token, user: "D0999ZZZZ"
        slack.post = lambda token, channel, text: {"ok": True}
        setup.copy_to_clipboard = lambda text: False
        console = Script(["xoxb-made-up-1111", "xoxb-made-up-2222", "9", "2", "", "n"])
        values = setup.converse_slack(console, saved=lambda name: "")
        assert values == {"SLACK_BOT_TOKEN": "xoxb-made-up-2222", "SLACK_CHANNEL": "D0999ZZZZ", "SLACK_USER": "U2",
                          "SLACK_APP_TOKEN": "", "NOTIFY_VIA": "telegram"}
        said = "\n".join(console.said)
        assert "does not accept this token" in said and "paste the whole of" in said and "Messages only" in said

        app_tokens = iter([slack.SlackError("not_allowed"), {"ok": True}])
        slack.who = lambda token: {"team": "My Uni"}
        slack.people = lambda token: [{"id": "U2", "name": "Sam"}]
        def call(token, method, data=None, timeout=None):        # refused once, then accepted
            answer = next(app_tokens)
            if isinstance(answer, Exception):
                raise answer
            return answer
        slack.call = call
        console = Script(["xoxb-made-up-2222", "y", "xapp-made-up-1", "xapp-made-up-2", "y"])
        values = setup.converse_slack(console, saved=lambda name: "")
        assert values["SLACK_APP_TOKEN"] == "xapp-made-up-2" and values["NOTIFY_VIA"] == "slack"
        assert "It is the App-Level Token" in "\n".join(console.said)

        for broken, words in ((("who", requests.ConnectionError("cut")), "cannot be reached"),
                              (("people", slack.SlackError("missing_scope")), "could not be read"),
                              (("people", None), "nobody in it yet"),
                              (("conversation", slack.SlackError("not_in_channel")), "could not write to you")):
            slack.who = lambda token: {"team": "My Uni"}
            slack.people = lambda token: [{"id": "U2", "name": "Sam"}]
            slack.conversation = lambda token, user: "D0999ZZZZ"
            name, error = broken
            setattr(slack, name, raises(error) if error else (lambda token: []))
            try:
                setup.converse_slack(Script(["xoxb-made-up-2222", "y"]), saved=lambda n: "")
                raise AssertionError(f"{name} should stop the setup")
            except setup.SetupError as stop:
                assert words in str(stop) and "xoxb" not in str(stop), stop
        slack.conversation = lambda token, user: "D0999ZZZZ"
        slack.call = raises(requests.ConnectionError("cut"))
        try:
            setup.converse_slack(Script(["xoxb-made-up-2222", "y", "xapp-made-up-1"]), saved=lambda n: "")
            raise AssertionError("an unreachable Slack should stop the setup")
        except setup.SetupError as stop:
            assert "cannot be reached" in str(stop)
    finally:
        slack.who, slack.people, slack.conversation, slack.post, slack.call, setup.copy_to_clipboard = keep
