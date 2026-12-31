# UniNotifier — working rules for anyone changing this code

An app for students of Al-Zaytoonah University, served from their own Windows PC: Moodle updates, course files,
reminders, grades, GPA, attendance. Python 3.11+, Windows. Read `docs/PROJECT_MAP.md` to find the code and tests of a
feature, and `docs/REFERENCE.md` for how each part works. Open only the files you need.

## Commands
- Run every check: `.venv\Scripts\python.exe tests\test_architecture.py` (offline, no network, nothing of yours
  is read or written) and `.venv\Scripts\python.exe -m pyflakes src tests monitor.py bot.py`.
- Coverage (CI fails below the floor in `pyproject.toml`, which is never lowered):
  `.venv\Scripts\python.exe -m coverage run tests\test_architecture.py`, then `... -m coverage report`.
- The pre-commit hook runs both plus gitleaks; the `commit-msg` hook refuses `Co-authored-by` lines. Never
  bypass hooks (`--no-verify`).
- After changing the web app's pages (`src/uninotifier/web/static/`), run the browser check too (the offline suite
  cannot start a browser): `.venv\Scripts\python.exe -m uninotifier.tools.web_smoke`. After changing
  `src/uninotifier/regdriver.py`, run the driver check too (a made-up registration page, no portal, nothing of yours):
  `.venv\Scripts\python.exe -m uninotifier.tools.driver_smoke`.
- After changing bot code, restart the bot: `Stop-ScheduledTask` then `Start-ScheduledTask UniNotifier_BotListener`.
  To keep it stopped for longer (maintenance), pause self-heal first, or the checks restart it and tell the owner:
  `.venv\Scripts\python.exe -m uninotifier.selfheal pause [minutes]` (ends by itself, or when the bot starts).

## Layout
`src/uninotifier/` (the package: `src/uninotifier/monitor/` is the scheduled check, `src/uninotifier/bot/` the
always-on bot, `src/uninotifier/web/` the app it serves), `tests/` (one file per topic, listed in
`tests/test_architecture.py`), `docs/`, `scripts/` (Windows install and tasks), `.github/`.

## Invariants (a test or a review enforces each)
- Every subprocess call takes an argument list; never `shell=True`; nothing from Moodle, the app, the portal or
  `.env` goes onto a command line.
- A file name from remote content goes through `archive.safe_name` and stays inside the archive.
- Only the owner is served (`src/uninotifier/web/auth.py`: the devices the owner paired with a one-time link).
  Anything else is refused.
- Passwords and codes are never written to disk or logs and never become messages: a code typed in the app goes
  straight to the sign-in waiting for it, and a Microsoft sign-in number reaches the phone only by encrypted push.
- Every log line and alert goes through `notifier.redact`. Every `requests` call has a timeout. Every catch-all
  reports through `failsafe`.
- Actions that change something on university systems (attendance check-in, Mark as done, Register for me) are
  opt-in settings, off by default, and never touch assignments or quizzes. Only Register for me changes a
  registration (`src/uninotifier/regdriver.py` is the only place that does): after the owner's yes to a week, or by a
  watch the owner started, within its rules. A held course is dropped only after a yes, or an `exclude`, that names it.
- Portal and Moodle reads keep their documented intervals; no new polling without the owner's approval.
- Caching: a drawn timetable is redrawn only when `timetable_image.signature()` changes; portal answers are kept
  for the app (`portal_flow`) and read again when you ask; HTTP sessions are pooled; a state file is re-read only
  when its modification time changed.

## Authorship
- A commit names only the person who makes it, with the owner's GitHub noreply address; a personal e-mail never
  reaches history.
- No AI or assistant attribution anywhere: no `Co-authored-by` trailer, no "Generated with" line, no tool or
  vendor name in commit messages, code, comments, docs, pull request text or release notes. The README's
  "How it was built" section says honestly how the project is made.
- Before every commit, read the added lines of the staged diff for attribution and personal values.

## Conventions
- One concern per commit, Conventional Commits, a body that says why.
- Nothing personal in the repository: fixtures, tests, examples and docs use invented names, ids and figures.
- App screens come in English and Arabic (`src/uninotifier/web/static/js/10-strings.js`, the same keys in both);
  a test for every layout fix. No new routine or summary messages.
- Patch files with an editor, not shell heredocs (they halve backslashes on Windows).
- No formatter, ruff or mypy: the owner declined them.
- Docs change with the code: README (its section order is test-guarded), `docs/REFERENCE.md`, `CHANGELOG.md`
  ("Unreleased"), `.env.example`, and `NEWS.md` for what a student would notice.

## Daily rules
Start of every task
1. Read the owner's plan (`.local/PLAN.md`, private, not in the repository) and the matching rows in
   `docs/PROJECT_MAP.md`; open only those files and tests.
2. Run the check commands above. If something already fails, say so first.
3. State what will change, which tests, and what can go wrong.

While working
4. Every change ships with its tests; a bug gets a failing test first. Never skip, delete or weaken a check.
5. An app screen change keeps its loading, empty and error states, in English and Arabic, on a phone and a desktop
   (the browser check shows them).
6. Login, data, input, files, network or a new package: think how it could be abused and test that.
7. Never expose secrets or personal data. No tool or assistant signatures in commits or files.
8. Work that is finished and checked (step 9) is pushed, merged and deployed without asking again. Ask first
   before a force-push, deleting anything, changing a repository or account setting, or any new request to a
   university site. Never test on live data.

Finishing
9. Run the check commands again. For anything non-trivial, have a separate reviewer with a fresh context look.
10. Update the project map, the plan, the CHANGELOG and any docs the change touches.
11. Reply in plain words: what was done, how to try it, what is left.

## Do not touch
`.env`, `schedule.json`, `assets/`, `data/` (the owner's own files, git-ignored; logs live in `data/logs/`);
`LICENSE` (the owner's decision).
