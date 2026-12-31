# UniNotifier — where the project stands, and what comes next

Read this first when you pick the project up after a break. It says what is finished, what is still
unproven or waiting for something outside the code, and the decisions already taken. The details of
every feature are in [REFERENCE.md](REFERENCE.md), where each one lives in
[PROJECT_MAP.md](PROJECT_MAP.md), and the history in [../CHANGELOG.md](../CHANGELOG.md).

## 1. State

Finished and in daily use: Moodle monitoring (new items, edits, moved times, deadlines, forum posts,
grades), the local archive with assignment files, tasks and reminders, lecture alerts and automatic
attendance check-in, absences, GPA and "grade needed" tools, the portal look-ups (transcript, balance,
timetable, finals), the guest look-up, Register for me, the app on phone and computer in English and
Arabic, the one-line installer, self-healing, failure alerts and state backup.

## 2. Not yet proven on the real thing

- **Register for me** was written from one real registration. Labs (a second activity per course), a
  clash the portal itself refuses and the exact wording of its confirmation have not been seen on the
  real page.
- **A registration period during a portal outage**: the waiting and retrying are tested against made-up
  pages only.
- **The installer on another student's PC**: CI runs it on a clean Windows; the first friend to install
  it is the first real test.

## 3. To confirm with the university

The app holds these as constants in `registration.py`. They came from the owner and are **not yet
checked against the university's regulations**. Check them in the student guide or with the registrar,
then correct the constants and the tests that name them. Where the portal shows its own hour limits,
those are used.

| Question | What the code assumes |
|---|---|
| Regular term load | 12 to 18 hours |
| 21 hours | Only in the graduation term, or with an excellent CGPA. The CGPA threshold is unknown |
| Summer load | Up to 9 hours; 12 only in the student's last term. Does a high CGPA also allow 12? |
| Course conditions | The prerequisites read from the study plan. Is there a minimum mark or passed-hours condition for some courses, besides the department head's approval? |
| Training and graduation project | 90 hours **passed**, with the department head's approval. Is 90 right, and do registered hours count? |
| Military science | Graduation term only |
| Days | Sunday to Wednesday, and Thursday for a student with a class on campus on it. Are there faculties this gets wrong? |

## 4. Decisions already taken

Do not reopen them without the owner.

- License: PolyForm Noncommercial 1.0.0.
- No formatter or style linter is adopted (the first reformat would touch about 12,000 lines of
  history for no behaviour gain). `pyflakes` and the test suite are the gates.
- Moodle is read in English, always, from the program's own session (`?lang=en`), whatever language
  the owner uses; it never changes the account's language.
- The app's screens come in English and Arabic. Messages (updates and notifications) are written in
  English, with instructors' own words left as written.
- Campus days are Sunday to Wednesday (`reminders.CAMPUS_DAYS`), and Thursday only for a student with
  a class on campus on it (`reminders.campus_days`). The timetable itself shows every day the portal
  lists, a Saturday lab included.
- The university's logo is not shipped with the project; a student's own `assets\logo.png` is used in
  the drawn timetable when it is there.
- A `schedule.json` and timetable files written by the student always win over what the program builds
  and draws.
- Every change of a university system is opt-in. Register for me changes nothing until you say yes to a week or
  start a watch with your rules, and drops a course only after a yes that names it.

## 5. Left on purpose (known, small)

Judged not worth the risk of changing without a real case:

- Data file paths are declared in several modules.
- A Teams meeting whose join link was never read is read again on every check until it is.
- Session dates in `checkin`/`activities` are parsed in English only — safe because of the English
  session above.
- An instructor who marks attendance without offering self-marking is only known when a session opens,
  so it reaches the student as *Check In by Hand*.

## 6. How the project is kept in order

See [../CONTRIBUTING.md](../CONTRIBUTING.md) for commits, tests and dependencies. Besides it:

- Nothing personal in the repository: `.env`, `schedule.json`, `data/` and `tests/recorded/` are never
  committed; tests use made-up names and ids. gitleaks runs in the pre-commit hook
  (`git config core.hooksPath .githooks`).
- Measure before assuming: reproduce a bug against recorded real pages or a local fake before changing
  code, and say which level a change reached: tested by the suite, run for real, or seen by the owner
  in the app.
- After changing bot code, restart the scheduled task `UniNotifier_BotListener` and check it runs.
- After a push, wait for CI and fix a red run at once.
