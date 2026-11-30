# UniNotifier — working rules for anyone changing this code

A Slack (or Telegram) assistant for students of Al-Zaytoonah University: Moodle monitoring, reminders, grades,
GPA, attendance. Python 3.11+, Windows. Read `docs/PROJECT_MAP.md` to find the code and tests of a feature, and
`docs/REFERENCE.md` for how each part works. Open only the files you need.

## Commands
- Run every check: `.venv\Scripts\python.exe tests\test_architecture.py` (offline, no network, nothing of yours
  is read or written) and `.venv\Scripts\python.exe -m pyflakes src tests monitor.py bot.py`.
- The pre-commit hook runs both plus gitleaks; the `commit-msg` hook refuses `Co-authored-by` lines. Never
  bypass hooks (`--no-verify`).
- After changing bot code, restart the bot: `Stop-ScheduledTask` then `Start-ScheduledTask UniNotifier_BotListener`.

## Layout
`src/uninotifier/` (the package; `monitor/` is the scheduled check, `bot/` the chat flows), `tests/` (one file per
topic, listed in `tests/test_architecture.py`), `docs/`, `scripts/` (Windows install and tasks), `.github/`.

## Invariants (a test or a review enforces each)
- Every subprocess call takes an argument list; never `shell=True`; nothing from Moodle, Slack, the portal or
  `.env` goes onto a command line.
- A file name from remote content goes through `archive.safe_name` and stays inside the archive.
- Only the owner is served (`access.py`, the Slack owner check). Strangers are dropped and reported.
- Passwords and codes are never written to disk or logs and never become chat messages.
- Every log line and alert goes through `notifier.redact`. Every `requests` call has a timeout. Every catch-all
  reports through `failsafe`.
- Actions that change something on university systems (attendance check-in, Mark as done) are opt-in settings,
  off by default, and never touch assignments, quizzes or registration.
- Portal and Moodle reads keep their documented intervals; no new polling without the owner's approval.
- Caching: a file is uploaded once while its content is unchanged (`fileids.py`, the Slack file cache); a drawn
  timetable is redrawn only when `timetable_image.signature()` changes; portal answers use the stale-while-
  revalidate cache (`portal_flow`, 15 min); HTTP sessions are pooled; a state file is re-read only when its
  modification time changed.

## Conventions
- One concern per commit, Conventional Commits. A commit names only the person who makes it.
- Nothing personal in the repository: fixtures, tests, examples and docs use invented names, ids and figures.
- Bot screens are English: title, line, content, line, controls, line, Back + Main Menu; a test for every layout fix.
  No new routine or summary messages.
- Patch files with an editor, not shell heredocs (they halve backslashes on Windows).
- No formatter, ruff or mypy: the owner declined them.
- Docs change with the code: README, `docs/REFERENCE.md`, `CHANGELOG.md` ("Unreleased"), `.env.example`.

## Daily rules
Start of every task
1. Read the matching rows in `docs/PROJECT_MAP.md`; open only those files and tests.
2. Run the check commands above. If something already fails, say so first.
3. State what will change, which tests, and what can go wrong.

While working
4. Every change ships with its tests; a bug gets a failing test first. Never skip, delete or weaken a check.
5. Login, data, input, files, network or a new package: think how it could be abused and test that.
6. Never expose secrets or personal data. No tool or assistant signatures in commits or files.
7. Push, merge, delete, deploy or change settings only after the owner says yes. Never test on live data.

Finishing
8. Run the check commands again. Update the project map, the CHANGELOG and any docs the change touches.
9. Reply in plain words: what was done, how to try it, what is left.

## Do not touch
`.env`, `schedule.json`, `data/`, `logs/` (the owner's own files, git-ignored); `LICENSE` (the owner's decision).
