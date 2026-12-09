# Project map

One row per feature: what it does, where the code is, which tests cover it. Paths are relative to the repository
root; `tests/test_project.py` fails when a path here does not exist. Keep a row in the same commit as its code.

Tests live in `tests/`, one file per topic; `python tests/test_architecture.py` runs them all, offline.

| Feature | What it does | Code | Tests |
|---|---|---|---|
| Scheduled check | Reads Moodle, downloads new files, tells what is new | `monitor.py`, `src/uninotifier/monitor/` | `test_moodle_reading`, `test_archive`, `test_reliability` |
| Moodle reading | HTTP session, sesskey, courses, deadlines, forums, submissions | `src/uninotifier/moodle.py`, `src/uninotifier/httpctx.py`, `src/uninotifier/zuj_auth.py` | `test_moodle_reading` |
| 2-minute probe | Light look at Moodle between checks; starts a check on a change | `src/uninotifier/probe.py` | `test_moodle_reading` |
| Web app | The app in a browser (phone and desktop): paired devices (name one, sign another out with its notifications); the glass tab bar; Today (day rail, Did you attend?), Week, Courses and one course, Updates (open a saved lecture file, Mark as done), Me, Grades, What do I need?, Degree plan, Reminders, Attendance, Transcript & balance, Look up a friend, Settings, Check now and New version; the feed it shows; `tools/web_smoke.py` (browser check, `--shots`), `tools/readme_shots.py` (the README's three rows of phone pictures in iPhone frames, Register's among them, on invented data) | `src/uninotifier/web/`, `src/uninotifier/feed.py` | `test_web`, `test_phone` |
| Your name and photo | The top of Me: your name and photo from the Moodle dashboard the check already reads, the photo downloaded only when it changes | `src/uninotifier/profile.py`, `src/uninotifier/monitor/scan.py`, `src/uninotifier/web/server.py` (the photo at /api/photo) | `test_profile` |
| Phone notifications | Web Push, quiet hours, devices and their subscriptions; every message the chat is told (reminders, lecture alerts, deadlines, marks, attendance, check-in, alerts) also kept in the feed and pushed; a Microsoft sign-in pushed with its number and answered in the app | `src/uninotifier/web/push.py`, `src/uninotifier/feed.py`, `src/uninotifier/mfa.py` | `test_phone` |
| Moodle Inbox Watch | Forwards Moodle messages and notifications, on the probe's request | `src/uninotifier/inbox.py` | `test_moodle_reading` |
| Archive | Per-course folders, safe file names, uploads once by content | `src/uninotifier/archive.py`, `src/uninotifier/fileids.py`, `src/uninotifier/media.py` | `test_archive`, `test_telegram_transport` |
| Bot | Telegram polling, routing, every screen and button | `bot.py`, `src/uninotifier/bot/` | `test_bot_chat` |
| Slack bot | The same bot on Slack: screens, modals, Home page, file cache | `src/uninotifier/slack.py`, `src/uninotifier/slackbot.py`, `src/uninotifier/slackhome.py`, `src/uninotifier/slackfiles.py` | `test_slack` |
| Manual check (`/check`) | Looks at everything now: Moodle, Cambridge One, Midterm marks, timetable, final grades, balance, registration | `src/uninotifier/bot/checks.py` | `test_bot_chat` |
| Tasks and reminders | Open assignments and quizzes, personal reminders, exam reminders | `src/uninotifier/tasks.py`, `src/uninotifier/reminders.py`, `src/uninotifier/bot/reminder_flow.py` | `test_tasks_and_reminders` |
| Cambridge One | English course assignments, read from its feed | `src/uninotifier/cambridge.py` | `test_cambridge` |
| Lectures and schedule | Timetable, lecture alerts, meeting links, automatic schedule | `src/uninotifier/schedule.py`, `src/uninotifier/lectures.py`, `src/uninotifier/lecturelinks.py`, `src/uninotifier/autoschedule.py`, `src/uninotifier/classtable.py` | `test_lectures_and_schedule` |
| Check-in and attendance | Online-lecture check-in with proof; absences counted | `src/uninotifier/checkin.py`, `src/uninotifier/attendance.py`, `src/uninotifier/bot/attendance_flow.py` | `test_lectures_and_schedule` |
| Registration portal | Grades, transcript (a term registered ahead kept apart), balance, registration plan, on demand; watches that step back for your own sign-in | `src/uninotifier/portal.py`, `src/uninotifier/portal_pages.py`, `src/uninotifier/bot/portal_flow.py` | `test_portal`, `test_portal_sign_in`, `test_grades_and_gpa` |
| Finals Watch | Tells when each final grade is released | `src/uninotifier/finals.py`, `src/uninotifier/bot/finals_flow.py` | `test_portal`, `test_grades_and_gpa` |
| Midterm Watch | Reads the exams site every minute, tells each mark | `src/uninotifier/exams.py`, `src/uninotifier/exams_watch.py`, `src/uninotifier/bot/exams_flow.py` | `test_tasks_and_reminders` |
| Balance and registration watches | Tuition balance changes; registration opens | `src/uninotifier/balance_watch.py`, `src/uninotifier/registration_watch.py` | `test_portal` |
| Registration helper (opt-in) | Registers the schedule you chose when registration opens, swaps to a better section when one opens, substitutes a course that cannot be had; also the read-only `plan` look | `src/uninotifier/regsections.py`, `src/uninotifier/regplanner.py`, `src/uninotifier/regdriver.py`, `src/uninotifier/autoregister.py`, `src/uninotifier/bot/autoregister_flow.py`, `src/uninotifier/tools/register.py`; in the app: `src/uninotifier/web/register.py`, `src/uninotifier/regsim.py` (steps, check, practice, start); a friend's read-only look in `src/uninotifier/web/guest.py` | `test_registrar`, `test_register_choices` (the term's hours, varied options, short weeks), `test_web` |
| GPA | Semester and cumulative average, grade needed, adjustments | `src/uninotifier/gpa.py`, `src/uninotifier/gpa_ui.py`, `src/uninotifier/gradebook.py` | `test_grades_and_gpa` |
| Guest look-up | Another student's record, once, nothing kept (Slack, Telegram and the web app's Look up a friend, with Free together) | `src/uninotifier/guest.py`, `src/uninotifier/bot/guest_flow.py`, `src/uninotifier/web/guest.py`, `src/uninotifier/freetime.py` | `test_portal`, `test_security_and_privacy`, `test_web` |
| Reliability | Fail-loud reports, atomic files, self-heal, heartbeat, backups | `src/uninotifier/failsafe.py`, `src/uninotifier/fileio.py`, `src/uninotifier/selfheal.py`, `src/uninotifier/heartbeat.py`, `src/uninotifier/gitsync.py` | `test_reliability` |
| Security and privacy | Owner-only access, redaction, no secrets on disk | `src/uninotifier/access.py`, `src/uninotifier/notifier.py`, `src/uninotifier/envcheck.py` | `test_security_and_privacy` |
| Setup and tools | First-time setup (the app, Slack or Telegram; Tailscale for the app), doctor, install and task scripts | `src/uninotifier/setup.py`, `src/uninotifier/web/tunnel.py`, `src/uninotifier/doctor.py`, `src/uninotifier/tools/`, `scripts/`, `install.bat` | `test_project` |
| Updates | A new version noticed daily, `/update` | `src/uninotifier/updates.py`, `src/uninotifier/bot/update_flow.py` | `test_project` |
