# UniNotifier — reference

How every part behaves, in depth. To install and run it, see the [README](../README.md). What is finished, what is waiting and what
comes next: [ROADMAP.md](ROADMAP.md).

- [Authentication](#authentication) · [Silent operation](#silent-operation) · [Local archive](#local-archive)
- [Deep check & smart handling](#deep-check--smart-handling) · [How it works](#how-it-works) · [Project layout](#project-layout)
- [Settings check and the doctor](#settings-check-and-the-doctor) · [Scheduled tasks](#scheduled-tasks) · [Moving to a new PC](#moving-to-a-new-pc)
- [Testing](#testing) · [Security notes](#security-notes) · [The always-on bot](#the-always-on-bot)

## Authentication

This Moodle instance doesn't use a plain username/password form — login
goes through Microsoft's real sign-in flow (`login.microsoftonline.com`),
which can include:

1. A passkey/FIDO nudge screen. Playwright's CDP `WebAuthn` domain is used
   to register a virtual authenticator for the browser session, so this
   never reaches out to a real OS-level authenticator (which otherwise
   could pop up a native Windows Hello dialog, even during a headless
   background run). The virtual authenticator has no matching credential,
   so the ceremony fails fast and the flow falls through to password sign-in.
2. Email + password.
3. For accounts with it enabled, a genuine second factor (Microsoft
   Authenticator push notification or an SMS code). **No script can
   complete this on your behalf** — it requires your phone.

Not every sign-in shows all of these, or in this order. Microsoft remembers a password longer than it remembers a
second factor, so after the PC was off a while it can open straight at the second factor, with no e-mail box.
`login_via_sso` answers each screen by what it shows and never waits for one that is not there.

### Second factor, answered in the app

When the saved session expires and Microsoft asks for verification, `monitor.py` asks you in the app
(`mfa.py`) instead of failing. The moment it waits, it pushes a notification straight to the paired devices
(`mfa._tell_app`: urgent, never kept in the feed), with the number to type when Authenticator
shows one, so the number shows on the lock screen: the push is encrypted for each device and the number is never
written down.

| Microsoft shows | You get |
|---|---|
| Authenticator number matching | `Approve the Microsoft sign-in` with the number. Enter it in Authenticator; the check carries on by itself |
| A plain "approve" push | The same, asking you to tap **Approve** |
| An SMS / app code | The app's **Microsoft sign-in** sheet asks for the digits |
| "We didn't hear from you" | One fresh request is sent automatically |
| A screen it does not know | A notification to open Authenticator; the page's HTML and a screenshot are kept in `mfa_debug/` |

A tap opens the app's **Microsoft sign-in** sheet (it also opens by itself; Today's data carries `mfa.waiting()`,
`GET /api/signin`): approve in Authenticator, or **Text me a code instead**, then type the code. `POST /api/signin`
takes `{"choice": "sms"}` or `{"code": ...}` from a paired device only and hands it on through `mfa.ask_for_sms` /
`mfa.submit_code`; it is refused when no sign-in waits or it expects the other answer. The sheet follows the sign-in
(a code asked next, a refused code) and closes when it ends. A wrong code is reported and can be sent again. "Don't
ask again for N days" is ticked whenever offered, and the renewed session is saved to `auth_state.json`.

The monitor and the bot meet in two small files (git-ignored): the monitor writes `mfa_request.json` while it waits —
only what it expects (`choice` or `code`), whether a number shows, whether a code was refused, a step counter, and
until when — and the bot writes your code or choice from the app to `mfa_response.json`. So **`bot.py` must be
running** to type a code (number matching works without it).

One attempt waits up to 5 minutes. An unanswered attempt is retried automatically at most **once an hour** and
**never between 00:00 and 07:00** (`alerts.mfa_allowed`), so an ignored request can't become a stream of
Authenticator pushes. When an attempt was missed and nothing waits for you, Today shows **Microsoft sign-in is
waiting** with **Try now** (`web/data.signin_missed`: the kept failure is of kind `mfa`): it starts a check the bot
runs on request (`POST /api/check`, which sets `UNINOTIFIER_MANUAL`) and that always tries at once, day or night.
The banner goes when a check signs in. Each message about an attempt that ended (a wrong number counts as denied)
says to press it.

`python -m uninotifier.tools.login_refresh` remains as a last resort: it opens a real, visible
browser window so you can complete the sign-in yourself. The window waits 15 minutes, enough to
set up sign-in protection for the first time; Microsoft's *Update your password* page is left to you, and it then
ends with 4, so the installer asks for the new password. Unattended, that page counts like a refused password, so
the old one is not sent for ever. A value still copied from `.env.example` never reaches
Microsoft, and it ends with 0 (signed in), 2 (the e-mail or password was refused) or 1 (anything else).

### A refused password

A mistyped or changed password sent every few minutes can lock the account, so `signin_guard.py` counts refusals in a
row for the Moodle sign-in, the portal's and the exams site's (your own, never a friend's look-up). After 3, the
unattended sign-ins stop (the check, the balance, registration and timetable watches, Midterm Watch, Register for me)
and the app says what to do (for the
exams site: that it may not know your account, and that Midterm Watch can be switched off). One try is made every
6 hours and at once after `.env` is saved; a new check or **Read
from the portal** that you ask for tries all the same. A sign-in that works forgets the count.
`data/signin_refused.json` holds only the count and the times. The bot reads a new password from `.env` without a
restart: the portal login is read from the file first, and a check it starts is given no login of the bot's own.

## Silent operation

The scheduled run is fully silent: headless browser, no windows. Updates reach
the app **only** when:

1. a new item, assignment, file, forum topic or reply is detected;
2. an instructor edits existing text (a label, page, description or
   section summary);
3. a deadline reminder is due (24 h and 1 h before);
4. an error has **persisted**: a network outage is reported after 3
   consecutive failed checks, any other unexpected error after 2, and an
   expired session / manual verification at once. Repeats are throttled to
   one per 6 hours, and a `Back to normal` message follows once checks
   succeed again;
   a portal **under maintenance** (`maintenance.py` recognises "قيد الصيانة", "تحت الصيانة",
   "Under Maintenance", "Service Unavailable", "Bad Gateway", …) is reported at once with a
   screenshot of the page (`maintenance_snapshot.png`), and the run ends cleanly — exit 0,
   state untouched, healthchecks.io gets a success ping noting the maintenance. Any other
   sign-in failure that isn't a wrong password or a Microsoft verification also comes with
   the screenshot — and when the browser was already inside Moodle (past the sign-in page) the
   alert says so, that the password is fine and that the next check retries, instead of
   printing the raw timeout. If Moodle's own session lapses while Microsoft's is still valid,
   the sign-in simply lands back on the dashboard and counts as signed in. The registration portal (Finals Watch) does the same.

**Network hiccups.** The university server drops connections now and then (WinError
10054, TLS handshake timeouts). Each request is retried twice with backoff (2 s, 4 s,
`httpctx.py`), and a check that still fails on the network is run again twice (after
20 s and 60 s) before the run counts as failed — so healthchecks.io gets a failure
entry only when all of that failed. A run killed while holding `monitor.lock` (the
scheduler's 15-minute limit, a shutdown) no longer blocks the next checks: a lock
whose process is gone is taken over at once. The Git backup can't stall a run either
— git gets a hard time limit with the whole process tree killed, gives up on a stalled
transfer, and is never allowed to open a credential window (pin the account with
`git config --local credential.https://github.com.username <you>` when the credential
manager holds more than one GitHub account).

The very first run saves a silent baseline. An update that could not be
kept for the app is tried again on the next run rather than lost. Every value
from `.env` is masked in every log line, including network tracebacks.

## Local archive

Every course gets a folder under `ARCHIVE_ROOT` (set in `.env`; without it,
`University` in the Documents folder Explorer shows — OneDrive's when OneDrive backs up
Documents) with this structure:

```
<Course in English>/
  01_Lectures                   lectures, slides, and the syllabus / course plan
  02_Assignments
  03_Exams                      exam papers, solutions, exam dates
00_Schedules/                   your own timetables and notes — the bot never
                                files, renames or de-duplicates anything here
```

Course folders always carry the **English** name (`schedule.json` knows the
Arabic portal names and aliases such as "Databases" → "Database Systems"), so a
file never lands in a second folder for the same course, and each course
holds exactly those three subfolders. Every downloaded file stays inside its course:
a syllabus or course plan goes with the lectures, an exam schedule or dates file
with the exams.

**No duplicate files.** Two Moodle items often point at the very same file. Before
anything is written, the download is compared (size, then SHA-256) with the files in its
destination folder; identical bytes are never saved again, and no `name (1).pdf` is
created — the item simply points at the existing file. (A file the instructor
re-uploads with different content takes the file's place, and the version it replaces moves,
unchanged, into an `_Old_Versions` folder beside it — created only then — as `<name>_v<n> (<date>)`;
the record keeps both, so neither is downloaded again.) `python -m uninotifier.tools.tidy_archive` cleans up an archive that already has copies
(dry run by default, `--apply` to do it): it collapses byte-identical copies that share a
base name, keeping the clean name, and re-routes misfiled files — it never deletes a
file whose content differs.

**Practice questions** ("suggested questions", exercises, worksheets, problem sheets;
Arabic أسئلة / تمارين too) go to `02_Assignments`; `01_Lectures`
is for lecture notes, chapter slides and course material. Exam words (midterm, final,
quiz…) still send a file to `03_Exams`.

New files (resources; folders are extracted from their zip) are downloaded
with the existing session, filed by type/name keywords, and recorded
(id + size) in `saved_items.json` so they're never downloaded twice. A saved
file opens straight from its update in the app (`/api/file/`), beside *Mark as
done* when the item has one; every update opens its Moodle page.

A file that does not download is tried on the next checks ten times, then once an hour, and you are told once
(`items.file_due`, `items.fetch_item`); a manual check tries it at once. A
folder's zip is unpacked member by member under `archive.safe_name`.

## Deep check & smart handling

Each run scans every course three ways and merges the results: the full
section/activity tree (`core_courseformat_get_state` — every week;
`core_course_get_contents` itself isn't exposed on this server), the
assignment and quiz activity indexes (`/mod/assign/index.php`,
`/mod/quiz/index.php`) as a confirmation pass, and the rendered page as a
fallback. The server-rendered course page (one plain HTTP request, no
browser) adds what the tree doesn't carry: the content of labels ("Text and
media area" — e.g. an instructor's bio card), every activity's description,
section summaries, and which activities have a manual "Mark as done" toggle.

| Item kind | Handling |
|---|---|
| Files (PDF, Word, PPTX, Zip…) and folders | Downloaded, filed into the course's archive folder by type (lectures & slides, assignments, exams); the message opens the file (an edited file's also says where it was saved) |
| URL / video links | Not downloaded. `New Video` (video hosts) or `New Link` with the direct link |
| Labels, pages, section summaries | Full formatted text **plus** screenshots of exactly that part of the portal |
| Assignments, quizzes, other activities | Screenshots of the activity page + deadline + its description as text |
| Files inside an assignment | Saved in the course's Assignments folder (`monitor/attachments.py`, never twice), each with a line in Updates that opens it. Only the instructor's files, never a submission. An assignment is looked at once; after that only when its page is read anyway for the submission status, so a file added (or uploaded again) while it can still be done is saved and pushed. A download or a page that fails is tried on the next three checks, then every six hours |
| Forum topics and replies | Subject, author, time and the full post. Each attachment is saved in the course's folder (`archive.save_attachment`, filed like any course file, never twice) and gets a line of its own in Updates that opens it; one that holds your mark (or might) says so and is pushed, the others are kept without a notification |
| Unrecognised type, or a file/link that couldn't be handled | `Unclassified Item` with the link |

In the app an address in an update's text shows as its site and opens when pressed; a phone notification carries
the site only, and an error message never carries the browser's call log (the log files do).

Every update carries the item's own text in full. The screenshot is one
full-length image of exactly that block, rendered at 2x and kept as a PNG
beside the words, so the text stays sharp when zoomed. Only a block taller than
Chromium's ~16k-pixel limit is split, into the fewest equal parts. Untitled items
get a real title: a page named "." is shown under its section's title, a
label under its first line.

### Edits and forum posts

Each label / page / description / section summary is fingerprinted (its
visible text and image files). When an instructor edits one — e.g. fills in
the empty "lecture time" in a bio card — you get `Content Updated` with a
picture of the current version and what changed, line by line: *Was* (−) and
*Now* (+). The item's wording is kept between runs for this (up to 6000
characters, in `saved_items.json`); an edit of a picture or the layout alone
says so. Every forum (including each course's Announcements) is read on each
run; new topics arrive as `New Announcement` (Announcements forum) or
`New Forum Topic`, replies as `New Forum Reply` — each as a picture of
the post itself.

Messages stay short: what an instructor wrote is in the picture, not typed out
again under it. The wording is sent as text only when there is no picture or
file to show it.

### A course renamed on Moodle

The timetable, the instructor, the archive folder and the calculator know a
course by its name in `schedule.json`. Moodle's name can change mid-term. A new
section tag (`-Sec12-3-E`) is stripped like `-AllSec-`, the same words in
another order are the same course, and for any other new name the course is
tied to its Moodle id, which does not change: every check remembers which
timetable course each id is (`course_names.json`), so a name that matches
nothing under a known id becomes an alias of that course — before a folder is
made or anything is named in a message.

### Teams lectures and attendance

Two activity types ZUJ uses for online teaching are read from their own pages
(`activities.py`):

* **Teams meeting** (`teamscheduler`) — `New Online Lecture` with the meeting's
  details (repeat days, period, time, organizer); the update opens the meeting itself (the
  raw link is never pasted). The join link also becomes the course's lecture link, so the
  lecture alerts open the meeting too. A meeting
  saved before its link was read is read again, quietly, until the link is known.
* **Attendance** (`attendance`) — `Attendance Check-in` with the next session; the
  update opens the attendance page, where check-in opens during each session.

### Automatic check-in

With Auto Check-In on — Settings in the app, or `AUTO_CHECK_IN=true` in `.env` (a true/false there wins;
when it is empty, `"auto_check_in"` in a `schedule.json` of your own decides: `schedule.auto_check_in`) — `checkin.py` checks you
in to every session that is an **online lecture** — live on Teams. It is off by default; the setup asks. Never an in-person day
(your instructor marks you there) nor an activity day (no class at all).

ZUJ writes a section's meetings in codes: `[ 19:00_20:30 ] ن (ن) ر (ك)` is the time, then
each day's letter with that day's mode in brackets (`schedule.parse_codes`):

| Day | ح | ن | ث | ر | خ | س |
|---|---|---|---|---|---|---|
| | Sunday | Monday | Tuesday | Wednesday | Thursday | Saturday |

| Mode | Means | Checked in |
|---|---|---|
| **ك** إلكتروني | a live lecture on Teams | yes |
| **و** وجاهي | at the university | — |
| **م** مدمج | the in-person day of a blended course (its other day is **ن**) | — |
| **ن** نشاط | an activity day: no class, work the instructor sets | — |

A course meets on a pair of days (Sunday + Tuesday, or Monday + Wednesday), each with its
own mode — a blended course is in person on one day and an activity on the other (in either
order). Each session's day is decided by, in order:

1. **the portal's own timetable** (`classtable.py`, below): the class that starts then, on
   that weekday — whatever its course is called, since two classes never overlap;
2. the codes in the attendance activity's own name, when it has them;
3. that course's slot on that day in `schedule.json` (its `mode`);
4. the course itself, for any session the rules above say nothing of: Moodle shows an
   online course by the **ك** at the end of its name (`20261-…-ش12-3-ك`; **و** or **F** in
   person, nothing blended) and by its Teams meeting.

**The portal's timetable.** The portal's home page lists every section you take with its
meetings in those codes. For every student whose `PORTAL_USERNAME` / `PORTAL_PASSWORD` are in
`.env` — automatic check-in on or off — the bot reads that table by itself, as soon as there is
none (a new student, or a new semester: Moodle lists a course of a newer term than the table's; then once a day until the portal shows that term), and keeps it in `data/class_table.json`, so nothing needs
to be typed in for it. Once is enough: it is not read again until you press **Read from the portal** in the app (the
way to tell the bot that your courses changed) or the table is 120 days old (a past semester's). It
tells you what it found — the online lectures, and how many days are in person or activities —
on the first look and whenever the timetable changed, with the drawn timetable under the
message (see *Class schedule* below).

A section whose only room is `60` (the portal's virtual hall, "قاعة وهمية"; `60-م9104` has a real room too) is not held
on campus whatever its day letter says: such a lab shows a placeholder time (a Monday lab at 21:00), so it is read as an
activity (`schedule.held_mode`, marked `virtual`) — no campus day, no lecture alert, no check-in; the drawn timetable
lists it under the week without a time row. A live Teams lecture (ك) in that room stays online. A table kept by an
older version is read the same way when it is loaded, without a new look at the portal.

The table keeps every day the portal lists, a Saturday lab included: the timetable shows them.
For the check-in only the university days count — Sunday to Wednesday, and Thursday for a student with a class on
campus that day (`reminders.campus_days`: not every faculty keeps it free). A student's
courses are split over them: Sunday + Tuesday, Monday + Wednesday, or all four, each course on
two of those days with its own mode on each (a blended course: in person one day and an
activity the other, in either order), or on one day only. Friday and Saturday (a Saturday
lab) are never checked in. A row with a code the bot does not know — an unknown day or mode letter,
no codes at all — is never dropped silently: the message names its course and says the
check-in uses the codes in Moodle and `schedule.json` for those days. It signs in with your own portal session (never while
another reading of yours is using the portal), sets the table to 15 rows a page so one look reads
them all, and never answers a verification code on its own: if the portal ever asks for one,
you are told once and the check-in goes on with rules 2–4. A table older than 120 days is
not trusted. A course whose sessions are none of them online by that table is marked idle and
its attendance page is not read again until the table changes. `python -m uninotifier.classtable`
reads it now.

**Said up front.** Once the attendance pages have been read, you get one message —
**Auto Check-In — Your Online Courses** — with every online course and whether the check-in can
work for it: its attendance page lists online sessions (and how many are ahead); the course has
no attendance activity on Moodle (the instructor takes attendance another way); its attendance
activity has not one online session by the timetable; it lists no session yet (the instructor adds
them — it is looked at again every 6 hours). What can only be known when a session opens — a password or a QR code —
is said in the message. It is sent again only when a course's state changes (a course added, sessions
added); sessions running out at the end of a term change nothing. `data/checkin_told.json` keeps what
was told.

Then:

1. The sessions come from the attendance page itself (read every 6 hours), so a moved or
   an extra session is followed too.
2. From 10 minutes before a session to 30 minutes after it, the page is read once a
   minute. When the instructor opens check-in (the *Submit attendance* link in your row),
   the form behind it is filled in as you would: **Present**, then *Save changes*.
3. The page is read again — only Moodle showing you as taken counts — and you get
   **Checked In** with a screenshot of your row (highlighted), or **Recorded as
   Late/Absent/…** when it was taken some other way.
4. When it cannot be done for you — the session asks for a password or a QR code, the
   form has no *Present* choice, Moodle does not record it, or the page cannot be read
   for 10 minutes — you get **Check In by Hand** at once: why, and the page it saw; the
   update opens the attendance page. It goes on watching, and a confirmation
   follows once you have checked in yourself.
5. An online lecture whose check-in never opened ends with **No Check-in Opened**, kept
   in Updates without a phone notification. In-person and activity days are never touched or reported,
   even when check-in opens there.

The lecture alert at the start says that auto check-in is on. A saved session that has
expired starts a check (which signs in again). The bot does this on its own thread; a
monitor run is the fallback while the bot is down, and claim files in `data/daily_sent/`
make each message — and each attempt — happen once. The check-in page of every attempt is
kept, its session key removed, in `data/checkin_pages/`. Checking in says you are
there: switch it off (`false`) for a lecture you will miss.

### Moodle messages and notifications

A doctor's private message on Moodle, a group conversation, or a notification from the bell (an
assignment graded, a quiz opening, ...) is forwarded as **New Moodle Message** (who, when, the text)
or as a notification in a few lines, opening it on Moodle (`inbox.py`): **Submission Received** (the
assignment and your files), **Instructor Feedback** (the assignment and who wrote), **Changed on
Moodle** / **New on Moodle** (the item, the course, its dates), and **New Moodle Notification** for
anything else, without Moodle's breadcrumbs, addresses or settings link. The phone's Moodle app does not
always ring; this does.

Moodle's notice that something is *new* in a course is the scheduled check's to tell, so it is not told
twice: it waits, is dropped once the check knows the item, and is told after ten minutes when the check
still does not.

It costs no request of its own: the two reads (`core_message_get_conversations`,
`message_popup_get_popup_notifications`) ride on the one-minute probe's batched request, last, so a
refusal stops only them. Only when a conversation has a new message are its last 10 messages read (one
more request), so several messages sent between two looks all arrive, in order. The Moodle user id the
reads need comes from the dashboard page that already gives the session key.

Not forwarded: your own replies, forum-post notifications (the scheduled check tells each post), due-date
reminders (the bot's own reminders tell those), and a
notification you already read on Moodle. The first look only remembers what is there, and nothing
older than it is ever sent. A message that could not be sent is sent at the next look. Reading never
marks anything as read on Moodle. State: `data/inbox_watch.json`.

### Mark as done

| Item | Behaviour |
|---|---|
| Files, folders, links (saved or resolved); pages, labels and books (once announced) | Ticked **automatically** — only with `AUTO_MARK_DONE=true` in `.env` or Settings (off by default: the tick shows in the instructor's completion report); the update in the app can take it back. Without it, the update has *Mark as done* |
| Forums, feedback, choices, lessons and other work of your own | Never automatic; the update has *Mark as done* |
| Assignments and quizzes | **Never touched** — Moodle completes them on submission/attempt |

Only activities whose completion is manual on the portal can be marked. A press in Updates goes to
`POST /api/done` (`actions.mark_done`), which names the activity from the kept update (never from the
request) and calls the portal over plain HTTP with the saved session (refreshed in `auth_state.json`
after every run).

### Grade finder

Every downloaded `.xlsx/.xls/.docx/.pdf/.txt/.csv` (and every such file inside
an extracted folder) is searched for the student number (`STUDENT_ID` in
`.env`, else `PORTAL_USERNAME`; without either, files aren't searched). If found, the row's marks are put in the
notification: `Marks Detected: 36/40` with the row's columns. So are a new version an instructor
uploads over a file, and a file attached to a forum post. In a PDF (whose tables come out as plain
lines) and anywhere else the number is only part of a line, that whole line is shown. A scanned PDF
— pictures of pages — has no text to search.

The mark of a quiz or an assignment needs no file: its own page is read once there can be a mark
(a quiz that has opened, an assignment handed in or past its due date): on every check for the first 14 days, then
every other one, for 45 days, and the mark is told once as `Grade Posted`. A task already dated longer ago than that when first
seen (a course copied from an earlier year keeps its old due dates) is read then, and once a day for 45 days after.

### Class schedule

Each online lecture produces two alerts in the app (`lectures.py`, sent on the
minute by the bot and, as a fallback when the bot is down, by the monitor — a
claim file guarantees each goes out once):

1. **One hour before** — words only: `Reminder: <course> starts in 1 hour`.
2. **At the start** — the alert opens the meeting itself, with a screenshot of the post
   where the link was published beside it (or a note that no link has been posted yet),
   and says when automatic check-in will check you in. A late start (PC was off) says
   "in progress, started N min ago".

`schedule.json` holds the weekly timetable (days, times, rooms, mode). Only
`Online` slots get alerts (`remind_modes`), 60 minutes ahead
(`lecture_reminder_minutes`); automatic check-in is switched on with `auto_check_in`
(see above). These work even when the portal check fails.

**No `schedule.json` is needed** (`autoschedule.py`). When there is none, the schedule in force is
the one the bot builds itself, `data/schedule.auto.json`, from two things it already reads: the
portal's timetable above (each section's code, Arabic name, section, room, and every day's time
and mode) and Moodle's course list, whose `idnumber` is the portal's course code (`0420115`, or
`0420115_12` for one section — measured on the live site) and whose name,
`20261-Big Data-AllSec-3`, carries the name students know, the semester and the credit hours.
The two are joined by the course code, never by comparing names; a course Moodle does not list
keeps the portal's Arabic name. It is built again after every read of the timetable and at the
end of every check, and rewritten only when it changes. A `schedule.json` you wrote always wins;
`doctor` says which of the two is in force. With neither, and no portal login, you are told what
to do; with the login set, nothing is reported — the timetable is on its way.

**The drawn timetable** (`timetable_image.py`). The app's timetable (`/api/timetable.png`, `.pdf`) shows your own files
from `assets\` when you keep any; otherwise the timetable drawn from the schedule in force — a PNG at
twice the size and a one-page PDF in `data\timetable\`: one column per day that has a class
(the week starting on Saturday), one row per start–end pair (so a lab with its own hours has its
own row), a break row for a gap of an hour or more, and a card per class with both names, the
section, the mode and the room; the header counts the courses and, when every course's are
known, the credit hours. It is drawn by the Chromium Playwright installed, from a page with no
script and the network refused, every text escaped; and drawn again only when the schedule
changes (`data\timetable\drawn.json` remembers what the files were made from). The university's
logo is not part of the project: put a `logo.png` of your own in `assets\` and it appears in the
header. `python -m uninotifier.timetable_image --preview` draws it now and opens it.

### Online lecture links

Courses with an `"Online"` slot in `schedule.json` get a meeting link for
the semester (`lecturelinks.py`). Every run looks for Teams / Zoom /
Google Meet links in everything that course publishes — labels, section
summaries, descriptions, pages, URL activities and forum posts. The first
time a link appears it is saved and announced (`Lecture Link Saved`), and
from then on each lecture alert opens the meeting (Teams / Zoom directly), with a
screenshot of the post, section or item the link was found in beside it, so you can
check the context at a glance. The screenshot is taken during the run
that finds the link and kept in `lecture_link_shots/`. Without a link, the
reminder says it hasn't been posted yet and the next one carries it once it is.

The newest link wins: every link ever seen is remembered, so an old link
left in a label never overrides a newer one posted later. Today and the course's page in the app
show it for an online lecture; the lecture alert is where it is used. Links are kept in
`lecture_links.json` (git-ignored).

### Guest look-up

To let someone else see what the bot does with *their* record — once, in the app (Me, then *Look up a friend*;
`web/guest.py`, with the summary and target rules of `guest.py`):

1. Their student ID and password, typed into the app on your paired device. The password is handed to that one
   portal reading only: never kept, never written to disk or a log, never put in an answer or an error. The
   look-up holds the portal lock (one reading at a time, yours included). A sign-in the portal refuses (a wrong ID
   or password) says why, with the portal's own words.
2. If the portal sends them a verification code, read it from their phone and type it in the app.
3. Their record, laid out like your own: this term's marks, their degree plan from **their own study plan** on
   the portal, what is left and when they can graduate, their transcript, and whether they registered. The major
   is read from the financial page of their portal, which is used for nothing else and shown nowhere.
4. **Target GPA**: pick what they want to reach (40–100) and see the average they need over the coming terms —
   the university's rules (marks under 35 count as 35, a retake replaces the old attempt).
5. **Free together** (`freetime.py`): the best time to meet between your lectures on campus, your weeks side by
   side, and the courses you share.
6. **Sign out**: everything of theirs is forgotten at once. It is also forgotten 15 minutes after it was read, or
   when the bot stops. Nothing is stored or synced at any point: not your GPA base, retakes, grades, saved state,
   the feed, a notification or `portal_debug/`.

The same report is available on this PC: `.venv\Scripts\python -m uninotifier.guest`.

### Registration rules

Which courses you may register next term (`registration.py`, `data.registration_plan`) is worked out from the study
plan the last transcript read brought — every course's status and its prerequisites (المتطلبات السابقة), as the portal
lists them — so it works for any major and plan year, and it contacts nothing: **Read from the portal** refreshes what
it knows. **Register for me** offers the courses it finds open, the most important first (a remedial course owed, then
a retake, then the compulsory course the most others wait for); a guest look-up reads a friend's plan the same way
(`data.registration_of`).

This term's courses are counted as passed: the answer is for the term after them. When a final mark comes out as a
fail, the portal's plan shows the course as failed, and the next transcript read puts it back as a retake — with
whatever it was the prerequisite of closed again.

The portal's own list of allowed courses does not apply two of the university's rules, so the program does, and shows
why on the Register page:

- *after 90 hrs passed* — field training, the graduation project and its methodology course, each with the
  department head's approval;
- *graduation term only* — military science.

The term is the one after your transcript's newest. It is your **graduation term** when everything left fits in the
term's highest load (21 hours, or 12 in a summer) and none of it is held back. The rules are constants at the top of
`registration.py`.

**With the registration period**, the bot watches the portal's registration page and tells you the moment it
opens (`registration_watch.py`), and **Register for me** (below) can register the week you choose.

### Registration helper (opt-in, `autoregister.py`)

Registers the schedule you chose, by itself. It is the one part of the project that changes something on the
university's system (`regdriver.py` is the only place that does), so it is off until **both** `AUTO_REGISTER=true`
(`.env`) and `"armed": true` (`data/register_goal.json`) say so, and it disarms itself when a run ends.

- **The goal** (`data/register_goal.json`; `python -m uninotifier.tools.register example` prints one): wanted
  courses best first (`must` for one that comes before everything), `exclude`, `hours` [least, most], `prefs`
  (`earliest`, `latest`, `max_days`, `avoid_days`, `prefer_days`, `compact`, `lab_from`, `lab_to`), `substitutes` (off unless you say so), `mode` and `until`.
  `fill` only adds around what you hold; `improve` may swap it for something better. The app's rules always save
  `fill`: only a yes to a week swaps. In either mode, no run takes a course out of your week unless that yes or your
  `exclude` named it: anything else asks first, and the approval covers exactly the plan it showed, once. A course with one part the app cannot tie to the
  list (a lab under another code) is kept whole.
- **Choosing** (`regplanner.py`, pure): a schedule never has a clash (every day counts, online or not), a closed or
  full section, a course the portal does not allow, or more hours than the page's maximum. Within that, in this order:
  every `must` course, the least hours, the most hours, fewer broken preferences (a preference that cannot hold is
  relaxed as little as possible and named), more wanted courses, then fewer days, gaps and hours away. Blended `(م)` is
  on campus on that day only; `(ن)` is from home. A wanted course that cannot be had is replaced by another the
  portal allows; the chooser also computes the schedule it would make if every section were open (`ideal`) so the run
  keeps waiting for it.
- **In the app** (Me, then *Register for me*; `web/register.py`, `regsim.py`): the Choices tab is one list, as Settings is
  (`regChoicesPage`, `regPrefSpecs` in `93-register-rules.js`): groups (Courses and hours, Days, Times, Teachers, What
  must hold, If nothing fits exactly), each row saying what the choice is set to and opening a sheet to change it
  (`sheetRegPref`: its note, its editor, the live count, Done); the hours, the switches and the last question change
  in place. A change in a sheet is the draft at once (`regRedraw` draws the page and the sheet); Save is off until the
  draft differs from what is saved (`regGoalKey`), and saving opens Schedule scrolled to the options made for the new
  choices. The choices: which courses (tick the ones your study plan lets you take now, or let the app choose among
  them) and how many hours; the days you like, would rather skip or never come, the most days on campus and how to
  arrange the week; the earliest first lecture and the time you want to leave (chips for the university's lecture slots, an hour and a
  half each from 8:00 to 17:00, and "Another time", the phone's own time picker, for other timetables), times kept
  free (the same slots and picker) and the longest wait; teachers to avoid; which of these are a must; what to do when nothing fits exactly (ask
  you first, the default, or take the closest and tell you). The hours follow the term (`hours_rule`, from the study plan's `registration.advise`):
  12 to 18 in a regular term and 21 in the graduation term; up to 9 in a summer term and 12 only in the last one. The
  term is the study plan's guess (the one after the last transcript term; a student may register for another) and the
  rules cannot see a CGPA, so the page names the term and the rule under the hours and warns past it, while `save`
  refuses only past `hard`: the portal's own most from a look under 14 days old (it knows an excellent CGPA or a
  warning), else 21. + stops at `hard`; a first choice starts inside the rule. The live count and a rehearsal are not
  refused for the hours. A look, which the page takes by itself, only reads (a look keeps 20 weeks, `PLAN_KEEP`; a run keeps the
  planner's 5): it shows five schedules as a week table (`OPTIONS`; `_varied`: the planner's best first, always; then
  other courses, other days, other sections of the same courses, each keeping as many must courses as the best and
  reaching your hours when it does), what each one drops and adds and what it gives up; every other week that fits
  exactly (your hours, no wish broken) follows behind one button, the most different first, up to `FIT_KEEP` weeks
  beside the waiting ones (`_listed`; those options carry `more`, keep their number and their yes, and come after the
  waiting weeks; the week you hold as it is never goes behind the button). A cell
  of the week shows a course name in at most three lines (whole in the list of changes). When you hold courses, the
  weeks are found twice (`_weeks`): with your choices as saved, then with what you hold free to move to other sections
  or make way for another course you chose (`_wider`: improve mode, never fewer hours than you hold unless you chose
  fewer, then the hours you chose; at most the portal's), so a fill-mode choice with nothing left to add still shows every other week the sections allow, not only
  *Same as now*. When the hours you chose start below the ones you hold (6 to 12 while holding 12), a week that only
  drops what you hold comes only if it breaks fewer of your wishes than every week with more hours that keeps your
  musts, the one you hold as it is included, and keeps every must you hold itself (`_fewer`, in either mode; the
  planner's best stays first; a trade for a lighter course of your list, in improve mode, stays as found). It
  searches level by level (the most hours under a cap, then under those), so a level with many weeks never hides the
  one below, and it stops at the first level that keeps every wish: a course you hold is offered to drop only as the
  way to the days or times you asked for, never for nothing and never more of them than that needs. Such a week is
  your courses less some, which `_varied` keeps for last unless, as here, it breaks fewer wishes: it is among the
  first options. A course the portal lists with no sections (not given this term, often a course with more than one
  activity) is never in a week: it has no time and nothing to register (`regplanner._combos`), and the notes say it
  has no sections yet, also once the options are made again from the look (`_from_look` adds it back from the look's
  course list, since the catalog keeps only courses with sections). Beside them come up to two weeks that need a section full or closed now (`_waiting`, `solve(closed=True)`,
  not a section you hold; only one better than the best offered now or with a course none of them has, so a course that
  is only closed can be added): `waits` is set and `drops_now` is empty, so saying yes keeps all your week until the
  seat opens (a course the week drops leaves in that same step), as *Watch* on Courses does. A waiting week is never
  counted as one that fits. Weeks found with different goals are compared by course, not by each goal's score: your
  musts by their codes (`_musts`), and how good a week is by `_rank` (musts, hours, rules kept, days, waits). Each
  search of other weeks stops at `OTHER_BUDGET` nodes, and the look lets go of the portal lock as soon as the page is
  closed, so working out the weeks never holds the watches back. A week short of your
  hours carries `asked` and says so; when nothing fits, or even the best is short, `help` names the single rule you
  could let go of (`key`, `x`, worded by the page in its language) for a week that works (that reaches your hours, when
  short), never "take fewer hours" when short. `over` says you hold more hours than you chose: the options below come
  down to them, each naming the course it drops (waiting weeks never do: `_wider(down=False)`). The options are made
  by `_choices` from a snapshot: the look's own, or after *Save* one made again from the last look (`_from_look`,
  `_replan`: nothing is asked of the portal; from any look that shows options, however old, since a yes still asks
  for a recent one), so saved choices show in Schedule at once. Saved while the portal is read (the page reads it by
  itself every few minutes while registration is open), the look under way, which began with the choices before,
  works its options out with the saved ones as it ends (`_state["replan"]`, `_saved_since`; one saved as it is
  written, by `_look_ends` under `_replan_lock` before "looking" ends, so the page waits for it and nothing writes the
  look in between). The live count (`_count`) counts the weeks Schedule lists once the choices are saved (`_listed`
  on `_from_look`, as `_replan` makes them): "N weeks fit" shows N there, or "N or more" when more fit than it lists.
  (A fresh look with substitutes allowed is made by the run's own `gather`, which may offer another course in place
  of a full one; the count never does.) Every open option carries `drops_now` (`_drops_now`: a course it
  drops that nothing new meets at the time of and that would still fit under the run's most hours, `max(now, new)`
  within the portal's; for a week you built, under the portal's most), which becomes the run's `exclude`, so the run
  drops exactly what the option shows instead of keeping a course the hours allow, and a one-for-one swap is still
  made in one step. A section you hold on a day you never come counts against a week (`regplanner._measure`), so a
  week that moves it ranks first. Each option has `key` (`_key` of its pins): the confirm sheet sends
  it and `use` refuses a yes whose option a newer look has moved. The week you are building survives a new look
  (`_carry` in `_look_thread`: made again by `_custom` from the old look's `draft` on the new seats; let go when one of
  its sections is no longer listed or what you hold changed since; kept aside as `carry` through a look with no
  options), and the page's own look (`regAutoLook`) never starts while a sheet is open. Choices cannot contradict each other: a day chosen as wanted leaves the skipped and
  never-come days and the other way round (`regOneSide`), and a first start at or after the last end is said on the
  page (`regTimesClash`) and refused on saving. The live count (`_count`) leaves out the week you hold as it is:
  `kept` when nothing else is found ("nothing changes"). When sections cannot be chosen, Courses says why
  (`regLocked`: it is on, no portal login, registration shut, or the look is too old); the Open filter keeps a
  course of yours with another open section, and a free time in your week offers moving a course of yours there.
  Under the options, *Courses on the portal* lists every course the portal shows you and, for the ones read,
  each section with its instructor, times, room and seats; the Courses tab (`91-register-courses.js`) shows your totals read back from the portal (`rows` of the look: hours, courses confirmed, days you come), filters, *Your courses*, *You can take* (open or full; *Watch* on a course whose every section is full chooses its best-fitting section) and *Can't take* with the reason, and each section as a card with its days as boxes, the seats, its `notes` (clash, broken rule, lab) and one action; the one *Check the portal now* button (always a deep look, up to 30 courses, paced,
  read only) reads them all. Schedule (`94-register-schedule.js`) lists the options as one list, *Pick a week*:
  a row each (its head a disclosure, `aria-expanded`) with its name, how many changes, the new week in a line (hours, days on campus, first to last lecture)
  and what to know before picking it (*Waits for a seat*, *Breaks a rule*, *Add a course first*). One is picked
  (`reg.pick`, the option's `key`, so it stays picked through a new look, and the week you build has its own even
  when it equals an offered one; else the week you are building, else the first that changes something; a picked
  week among the other weeks stays when they fold away) and only it is open: the totals that change (`regDeltas`: *Days on campus 2 → 1*),
  the week as *Now*, *New* or *Changes* (a new class filled, a class that leaves struck through,
  `now`/`new`/`changes` in the look), and each change in words: a course added, dropped, or moved to another
  section (from, to). One bar at the foot of the screen (`regActionBar`) names the week picked and holds its one
  button; a week that changes nothing or is short of hours has none. A course you hold that the portal's list does not show is locked: it is in both weeks and no
  change, so an identical week reads *Same as now* with nothing to press. The one exception is a week marked *Drops for
  good* (`_releases`): for one locked course at a time, the best week that replaces it with a course you do not have,
  keeping your hours and every choice, with seats open now. It warns that the course may not come back, the yes must
  say `gone: true`, and the run gets it as `release`, honoured only when every section said yes to can be had
  (`autoregister._release`); Edit my week still refuses to drop a locked course. *Choose* turns one section into an option (`choose`: checked from the look for the seat,
  clashes and the portal's hour limit, never asking the portal); a full or closed one is *watched* and swapped to
  when a seat opens. A section that clashes with a course you hold is a question, not a refusal: the answer carries
  `clash` (the course, its open sections that fit, its hours) and the page offers *Move it* to one of those sections,
  *Drop it*, or *Cancel*, one course at a time (`resolve` in the next `choose`; only a course that really clashes, only
  an open section of its own, a course you hold that is not in the portal's list never). The bar's *Register this
  one* and *Watch and swap* open a sheet with every change, what happens to a full seat and how long to watch (8 hours to a
  week, `hours` of `use`, `until` in the goal), and Yes or Cancel: nothing reaches the portal from the button itself.
  The goal it saves allows the hours of the week you hold as well as the new ones, so while the seat is full the week
  you hold stays the best one and nothing is dropped before the new seat is yours.
  Names: `names_en` in the screen maps each portal code the look shows to its English name where `data.Names` knows
  one; the English page uses it everywhere on Register and shows an Arabic-only name right to left. The course list
  puts your courses first, then those in your choices (*Your choice*), then the rest. If
  registration is closed, *Start watching* waits for it (every 30 s) and starts the moment it opens. A schedule
  that gives up something you asked for is never registered without your yes (`ask_first`): it tells you, shows the
  schedule, and waits in the app (*Yes, register it*); a yes is bound to that exact schedule (`autoregister.plan_signature`).
  The page no longer shows it, but `regsim.py` (used by the tests) plays the helper, with the same code as a real run, against a made-up page in nine
  situations and shows the messages you would get, what it did and your week at the end; it writes none of the
  helper's real files and none of its log lines.
- **A friend's registration** (Look up a friend, tab *Registration*): read on the same sign-in as their record, by a
  driver that is `guest=True`: it cannot be armed, never signs in with your login and cannot add, drop or confirm. It
  shows what they hold now and the schedules their open courses would allow. The one click that is not a plain read is
  the portal's own "start registration" button, which opens the page; it registers nothing.
- **Running** (`bot/autoregister_flow.py`, once a minute it looks whether the goal is armed): one browser, one signed-in
  session, holding the portal lock; it polls every 30 s while registration is closed or a wanted section is closed
  (`POLL_GAP`), at least 3 s between two clicks that ask the portal for something (`ACTION_GAP`), and when it is
  already inside it re-reads only sections. It drops, adds, checks that the staged schedule is exactly the plan,
  confirms with the portal password, reads the schedule back and checks every row shows confirmed; any difference
  throws the staged changes away (reloading the page) and confirms nothing. A timeout or a changed page is an error
  it retries (the page is opened from the start); a confirming step that fails stops the run at once (a wrong password
  must never be tried again). It refuses to act on a search that hit its limit. It ends when the plan equals the ideal
  one (and holds at least one course), at `until` (8 hours when absent), after 5 errors in a row, when you disarm it
  or when `data/register_stop` exists. The portal or the network not answering is not one of those errors: it keeps
  trying, tells you once when it has not read the page for 3 minutes (`BLIND_AFTER`), and once it reads it again.
  A sign-in that does not finish is tried again only every 5 minutes (`SIGN_IN_GAP`), and after 12 in a row with no
  maintenance notice it stops (`SIGN_IN_TRIES`): a password was sent each time.
  While it runs it holds the portal lock, so the bot's other portal looks wait.
- **What must hold** (`93-register-rules.js`; `prefs`: `never_days`, `free` [{day, from, to}], `max_gap` minutes, 0 = no breaks, `lab_from` / `lab_to` (a lab you come to starts and ends inside them: always firm,
  and only for a course that is only a lab, since the lab part of a lecture course is not a class you come to),
  `avoid_teachers`, `firm` of earliest, latest, max_days, avoid_days, max_gap, avoid_teachers): a firm rule removes a
  section before the search (`regplanner.allowed_by`; a section you hold is exempt, a lab you do not go to keeps them
  all but the teacher, a time kept free counts online classes; a teacher made a must leaves out every new section,
  lab included, whose teacher has exactly that name, so a longer name that begins the same stays) or a
  whole week at its end (`_breaks_firm`: the most days, the longest wait); the longest wait and teachers are otherwise
  wishes, named in `violations` (a week with more hours may still break one: it says so). Saving keeps only these keys (at most 6 free
  times, 10 teachers). `count` solves the choices on the page against the last look only (up to 20 weeks) and says
  how many fit exactly and how many come close; nothing is saved or asked of the portal.
- **A new read never empties the page**: while the portal is read again (`looking`), the last look stays on the
  screen with a "Checking the portal for changes" line, and only the steps that need the portal wait (`regBusy`); an
  answer that arrived by itself and changes the page is drawn at once, with no motion; one that changes
  nothing leaves it as it is.
- **Edit my week** (`92-register-week.js`, actions `drop` and `clear`, `keep` on `choose`/`drop`): a row on the
  Schedule tab that opens (a `details`, open while a week is being built and again at each step of building one, `regEditFollow`; *Undo all* inside) to the week
  being built (the option of your choice, else what you hold) with every time any section meets; each step picks that
  week in the list, so the bar at the foot shows it at once; a
  class opens a sheet with its other sections and *Drop*, a free time one with every section of a course you may take
  that meets exactly then. With `keep` a step starts from the look's `draft` (the courses and sections of your
  choice so far, each read again from the look) instead of what you hold, so the steps make one option; `clear`
  throws the draft away. A dropped course goes at once (`drops_now`, which `use` puts in the goal's `exclude`) only
  when nothing waits on it: it is not at the time of anything new and the portal's most hours leave room for it
  beside everything new (always: a seat open in the look can fill before the run). Otherwise it stays until what
  replaces it is yours, and the run drops it in the same confirmed step. A week that breaks the most days or the
  longest wait you made a must is refused with the reason (the run would only end doing nothing), and the part picked
  with a new two-part course keeps your musts too. A pin leaves the sections you hold possible as a whole
  (`regplanner._combos`), and the sections you chose win as soon as they can be taken (`_score`), so a course you move
  to a full section, or to one a firm rule refuses, keeps the section you hold instead of being dropped. The run of a
  yes (`_run_goal`) also carries `stay`, the courses you hold that the option drops: each stays only in the sections
  you hold or leaves, never moved to another of its sections (which kept it, and its hours, where the option showed
  it dropped), and a stay is no choice of yours in the score. Every course of the option is a must of
  the run, which also carries `follow` (`regplanner._followed`): once every course of it can be taken in its chosen
  sections (one you hold counts as yours), the ones you hold are no longer kept beside them, so a week that keeps
  yours with more hours never wins over the one you said yes to. While one chosen seat cannot be had (the option
  waits for it, or it filled since the look), every course keeps what you hold as a whole and only the courses you
  hold are musts: a new course, or a course moved alone, never takes the time of a section you hold that the week
  keeps before the whole week can be had (a course the option drops may give way at once to a new one at its time,
  as the plan's "now" changes show), and once it can, every course of it is a must again. A look made later reads
  your choices without `stay` and `follow` (`register._wishes`): they stay in the goal file after the run stops, but
  only the run is told to keep a course as it is.
  A random check of thousands of invented pages (each option said yes to, and each waiting one played until its seat
  opens) found these; each case is now a test. A section that
  breaks a firm rule carries `firm` (the rule, in words) in `notes`, its button is off and `choose` refuses it. The
  week and the sections can be tapped only when `editable` (a recent look, the helper off: what `choose` accepts). A
  step under the portal's least hours is kept with `short` and `use` refuses it. A draft identical to what you hold is
  no option at all. A section chosen on Courses is a step of the same draft (the page always sends `keep`): the
  choices add up, a toast says where they went and a *Your new week* bar at the foot of Courses (changes, Undo,
  Review) opens Schedule with it picked. A section's *Swap*, *Choose* or *Watch* sits on the line of its time.
- **What happens at once**: an option that waits for a seat is not all-or-nothing. As the page asks (`screen`,
  `_timing`), the chooser runs with the goal `use` would switch on (`_run_goal`, the rules saved now, the portal's most
  hours applied as the run does) on the look, giving `at_once`, the changes the helper's first round makes (a plain
  drop, an open seat); the page marks each change *Now* or *When the seat opens* and its sheet says so (seats as the
  last look saw them). When it cannot be worked out (`None`, reported through failsafe) the page says only that part
  of it waits. Right after switching on, before the first round, the status follows the watch (open: working, shut:
  waiting); switched on while shut, Schedule offers only *Turn off*. Switching on again is refused while a run you
  turned off has not seen its stop yet (the stop file is there and a run holds the portal): it would carry on with
  the old choice and switch the new one off as it ends.
- **Rule sentences in Arabic**: the planner words a broken rule in English (`_measure`, `firm_reason`); the Arabic app
  says each through `REG_RULE_WORDS` in `93-register-rules.js`, a test checks every sentence the planner can make. The
  registration picture opens in the app's sheet (a home-screen app shares no sign-in with the browser).
- **States on Register**: a look only reads, so changes staged on the portal and not confirmed (you may be registering
  by hand) are left alone: the look is `unconfirmed`, the page lists them and offers no option on top of them (a run
  you switched on still throws them away and starts from what is confirmed). A run that ended is shown by how it
  ended: `failed` (confirming went wrong; it does not try again), `errors` (five failures in a row), `ended` (the
  watching time is over), `done`. A portal that did not answer says so and that nothing was changed; a term with
  nothing held yet points to Schedule. Courses says when the seats were read.
- **How a day is held, in a section's time**: the codes of the table above (`regsections.parse_slots`). A day held
  **ك** (a live lecture on Teams, as Military Science is) is *online*: at its time, so it clashes, and never a
  day you come. A day held **ن** is an *activity* (no class, work done any time), as in the timetable; a blended
  course's other day is one. It clashes too, as on the portal. An Arabic letter the app does not know yet is read as in person (the day may be one you come), so the
  section keeps its time; before, such a section had no time and was never in a week. A day's letter starts a word:
  the end of one (`مختبر (أ)`) is no day.
- **What a lecture's status says**: a lecture whose course has a lab is answered with "register one of these lab
  sections" (`regsections.asks_for_part`), not "open": it is open while its seats say so (`parse_section`). A closed
  or full sentence beside it keeps it closed.
- **The hours of a course held**: the most of its rows (`autoregister._course_hours`), since the schedule table lists a
  course with a lab as several rows (the lab with 0 hours, the lecture with 3, sometimes the lab again with 3). The
  page's own total (`regdriver.total`, read only below the schedule table's heading) is read too: when it is more than
  the courses add up to, the look carries a note and the difference is taken off the page's most (`autoregister.gather`;
  the limits a look keeps are the most left for your courses, so the weeks, the run and a week you build all weigh the
  same hours; `Goal.portal_extra` carries the difference for the words), because the portal's count decides what it
  accepts: a page that counts 18 for 15 of courses takes no more, and says so, instead of a run that stages a course
  each cycle only to be refused. A lecture that names the sections of its other part ("lab - Section : 1", or several)
  is taken only with one of them (`Section.parts`, `regplanner._paired`); a section you already hold stays possible
  whatever its lecture names.
- **A course with more than one activity** ('more than one activity', no sections button in its row) is read from
  inside its row (`regdriver._open_part`): the toggler opens a small table with one row for the main activity (the
  lecture) and one for each sub activity (the lab), each with its own button; the heading over the sections table must
  end with that part's name before the sections are read. Staging goes the same way, the lecture and then its lab
  (`Driver._open_for_add`, which remembers which part a section was read from). A part that does not show (the portal's
  server error leaves the spinner on, or the table never changes) puts the course in `Driver.incomplete`: it is never
  planned from half of it (`Offer.seen = False`, kept in a saved look as `unreadable`), the page is opened again, and
  the missing list says the portal did not show its sections this time. `tools/driver_smoke` runs all of this, and dropping a course, confirming
  and discarding, against a made-up copy of the page in a real browser; run it after a change to `regdriver.py`.
- **Why a course is left out** (`regplanner._why_left_out`): the hours when it would pass them (fill mode), else the firm
  rules it fits without, each loosened alone with the course the only one wanted (a quick look of `EXPLAIN_BUDGET`
  nodes, the first `EXPLAINED` courses only; a quick look that runs out of nodes gives no verdict); else the old
  sentence. Only a look searches again to explain (`gather(explain=...)`): a run, which races for a seat, does not.
- **A course with a lab**: both parts are registered (the portal asks for them) and both are checked for clashes,
  but a lab part (`regsections.is_lab`: عملي, مختبر; a part named lecture and lab at once, نظري/عملي, is a lecture)
  of a course that also has a lecture never counts as a day you come or against your earliest and latest times, a day
  you would rather skip or the most days (`Pick.attended`, `regplanner.has_lecture`): students do not go to the lab
  that sits alone on a Saturday or a Thursday. A course that is only a lab is a class you come to. A picked option pins each part by itself (`"activity|number"`; a plain number
  saved by an older version allows any part). A course whose rows cannot all be tied to the list is kept whole and
  locked (`Pick.also` names the list's course), so it is never half held and added a second time. Choosing a lecture
  of a new two-part course in the app picks a lab that fits too (an open one with the most seats first, else a full
  one that is then watched); none fitting is said. `notes` in the screen marks each section of the last look with the
  courses you hold it clashes with, the rules of yours it would break that your week keeps, and whether it is a lab.
- **What I did**: `autoregister.remember` keeps one line per change of the run's state (`save_state` with a new
  status, or with a note: the schedule it registered) and each start from the app in `data/register_history.json`
  (when, what, a note of at most 300 characters through `notifier.redact`; the last 40). The screen sends the newest
  15 as `history`; Schedule shows them. `regsim.rehearse` points it at its throw-away folder like the other files.
  The latest "registered" or "confirm failed" line is never pushed out of the file (`autoregister.changed_at`): a look
  read before it is not shown or used, by the Register page (only the portal's hour limits are kept) or the Degree
  plan, until the portal is read again. A run with a course to drop for good (`Goal.release`) is not done while you
  still hold it.
- **Names**: the portal's schedule can show a course under another code and name than its list; the first time it
  adds such a course, or a look ties a held row to it by its section and times (`_learn_ties`), it learns that face
  (`data/register_aliases.json`), so later looks tie it by the code even after its room changed. A list course
  numbers its own sections, so a row under another code is the list's section of that number only at the same
  times too (and never another course's section); else the course is kept as the portal writes it (locked), no section
  of the list reads as yours, and, when the list shows that number at other times, no week drops it for good. A held course
  it cannot match is kept, warned about, and its hours are taken off the limits; when its code, a learned face or its
  name still names a course of the list (`_course_of`), that course is never added beside it. The app's page gets what
  you hold under the list's codes (`register.listed`: `rows` and `held` with `portal_code`/`portal_name` where they
  differ, `also_named` {list code: the schedule's other name}) and shows that name in brackets (`regName`); the look
  file keeps the portal's own words. A locked course is listed under the list's code too (`locked: true`, from
  `Pick.also`), so it counts as yours on Courses and says it can only be changed on the portal (`regLockedHold`, no
  button; `_choose` refuses it). Edit my week offers it no move and no drop (`regFixed`). A held course no list
  shows at all is in *Your courses* too, from your schedule, marked *not on the list* (`regUnlisted`). A held course no section, face or name ties to anything can be paired by you with a
  course of your study plan (`pair`, `register._pair`: one you hold, a plan course still to take with the same hours
  that you do not hold already, never one tied to another course; `plan` null takes it back, even once the course is
  gone from the look). A pair is kept in its own file (`data/register_pairs.json`, `autoregister.PAIRS_FILE`), never
  with the faces sections are tied by: `_split_held` keeps the course locked and only names it (`Pick.also` via
  `paired_with`), so the planner counts it as held and never adds the plan course beside it, and no option or run
  ever moves or drops it, even when the plan course is on the list at other times. It is listed under the plan's code
  (`paired`), is no longer "missing" in the notes, and the options are worked out again (`_replan`, which does nothing
  before choices are saved; while a look runs, that look works them out as it ends). `held_back` (the study plan's training/project and military-science rules, which
  the portal's list does not apply) takes away Choose and Watch, and `_choose` refuses them too.
- **Look first**: `python -m uninotifier.tools.register plan` opens the page without changing anything and prints
  the best options. `arm`, `disarm` and `stop` do what they say.
- **Know**: while it runs, do not sign in to the portal yourself (one account, one session: the portal may end the
  other). It was written from one real registration; labs (a second activity per course), a clash the portal itself
  refuses and the exact wording of its confirmation are handled by the checks above, not by wording, and have not
  been seen on the real page.

### New versions and news

A copy that was cloned with git is told when a new **release** is out: a tag `vX.Y.Z` on the branch it follows.
Commits that are not released yet reach nobody. Once a day (and whenever
Settings → **New version** looks, `POST /api/update`) the bot fetches the repository the copy was cloned from — its own `origin`; no address is written
in the code — and, when the copy is behind, tells you **once** per new version in Updates:

- what is new: the entries of [`NEWS.md`](../NEWS.md) the copy does not have yet — written by the
  developer for the people who use the project, so a notice (a known problem, something to do)
  reaches everyone the same way; when a version brings no entry, the subjects of its `feat` / `fix`
  commits;
- in Settings → **New version**, **Update now** — it installs only the version whose news you were shown
  (a newer one offered since is refused until you have seen it).

Nothing is installed without that press. Update now only fast-forwards a clean copy: a project file
you changed yourself stops it, with the file's name (`git pull` by hand then). A copy that follows an
address without encryption (`http://`, `git://`) is refused before anything is fetched. When
`requirements.txt` or `constraints.txt` changed, the requirements are installed again (and Playwright's Chromium is
refreshed). Then the new version is tried: its files must compile and every module must load in a
separate process (`updates.start_problem`); otherwise the copy goes back to the version it had, and
says so. This catches a missing package or a name that is not there; a fault that shows only while the
bot runs is not caught (the check's self-heal and `git` are the way back). A release whose tag is deleted on GitHub
is no longer offered or installed. Then the bot ends itself and its scheduled task starts it again a few seconds later on the
new code; the next check (a minute later) reads the new code by itself. `.env`, `schedule.json` and `data\` are
not part of the repository and are never touched.

A copy downloaded as a ZIP has no git history and is not checked: Settings → New version says how to update it.
State: `data/updates.json` (when it last looked, which version it told you about).

### Saved portal answers and session reuse

**Transcript** and **Balance** are kept for the app (`portal_flow`, `data/portal_cache/`) and shown at
once, with when they were read; **Read from the portal** (`POST /api/record`, `portal_flow.start_record_read`)
reads them again, and your timetable with them (`classtable.update(force=True)`, after a good read only). A read
that fails leaves the kept copy and says so. Grades (the Finals Watch check) are always read fresh. The balance watch refreshes the saved balance on every readable look, so the app never shows an older amount than the watch knows.

Every portal read of your own keeps the session (`data/portal_session.json`) and the next read
within 15 minutes reuses it — no sign-in, measured 9.3 s → 4.1 s. Measured on 2026-10-20: a
session survives 20 idle minutes but not 40, and the portal has never asked for a code; its
cookies end with the browser, so it has no "trusted device" to keep. An ended session simply
signs in again. A guest look-up never uses or replaces your session.

A term registered before it starts is listed on top of the transcript (no marks yet). It is kept apart from the record
(`portal_pages.split_ahead`, `data["ahead"]`) until its term starts (`TERM_STARTS`: First 15 September, Second
15 February, Summer 1 July), so the term in progress stays the newest block everything reads: Register plans the term
after it, the retakes are its own, Finals Watch reads its marks.

One account, one session: your own sign-in (on your phone) ends the bot's session, and the bot signing in ends yours.
So a **watch** (registration, balance, the timetable, Finals Watch's own checks: `fetch_many(..., unattended=True)`)
whose kept session answers with the sign-in form (another sign-in ended it) raises `PortalBusy` and **steps back** for
30 minutes (`data/portal_step_back.json`): meanwhile no watch signs in, though one may still use a session that is
alive; after it, a watch signs in again. A session that cannot be opened (the network, a maintenance page) is not a
sign-in of yours: the watch goes on as before. A read you ask for in the app signs in as always. A session that ends part way through a read leaves the portal
answering every address with its sign-in form at that same address: that form is never read as the page. A read you
asked for signs in again once and opens the page again (a second end fails the read); a watch steps back.

### Finals Watch

Finals Watch is **always on** once the portal login is set: every 15 minutes, all year, the bot reads your grades
and the transcript (`finals.py`) and tells you (the portal's other unattended looks are listed under *Official portal
data* below):

* `Grade Released` — one message per course the moment its mark appears
  (`Grade Updated` if the portal changes it), marking a retake and what it replaces;
* `Semester Results` — once every course has a mark: the semester average and
  your **new cumulative GPA**, which becomes the base of *What do I need?* by itself.

It goes on after every mark is out, so a later correction is told and the next term is picked up by itself. Only the
`FINALS_WATCH` switch of `POST /api/settings` turns it off (`finals.set_enabled`); the app shows no switch. The Grades
screen's data has what it read (`GET /api/finals`).

The finals window of `schedule.json` is optional (`"finals": {"from": "2027-01-04", "to": "2027-01-31",
"interval_minutes": 30}`). It marks the exam season: Today shows no lectures and the lecture alerts are quiet, and a
reading that fails is told at once and then every 6 hours; half of the term's marks or more being out counts as the
season too (one early mark does not). Outside the season
an automatic reading that fails is told only once nothing has been read for 24 hours, then daily
(`finals.failure_due`): the portal is often away for a while. A postponed term (no courses) is not a failure, and a
mark missing from one reading of a term is not taken back.

The first check of a term only reports how many grades are already out. An unattended check never waits for a
verification code; it says so once every few hours in the season and once a day outside it
(`finals_flow.auto_ask_code`): **Read from the portal** in the
app asks for the code, and the sign-in it makes is kept for the next checks.

Each reading is compared with the last one kept in `finals.json` (`seen`: course code →
mark), so a new or changed grade is announced exactly once.

The new CGPA is computed from your **full course record** (`gradebook.py`), not the
portal's cumulative field, which updates late. The rules, verified against the portal
(the record reproduces its cumulative average at every semester): every attempted
course counts — passed or failed — with its credit hours; a mark below 35 is recorded
as 35; a retaken course replaces its old attempt (matched by code or name) and its
hours aren't counted twice. So the hours behind your CGPA are *all* attempted hours,
not only passed ones — the transcript shows both.

That rule is **proved on every record, every time it is read** (`gradebook.agreement`): the
newest finished semester that prints a cumulative average is recomputed from the attempts up to
it, and the two must agree to the portal's one printed decimal. When they do, the bot's finer
figure is shown and becomes the Grade Needed base. When they do not — a record with a kind of
course or a regulation the rule has not met — the transcript shows the **portal's own** figure
with a line saying the bot's calculation does not match, and the Grade Needed base is left
as it was. A term whose marks are all in while the portal's field still shows last term's
figure is not a disagreement: the comparison moves to the semester before it.

The study plan's hours (the degree, passed, left, per category — electives and free courses
included) are never computed: they are the portal's own totals for the signed-in student. A
course whose status there is a word the bot does not know is shown with that word, is not
counted as this term's or as failed, and is never offered as one to register.

### Grade Needed and Course Adjustments

ZUJ grades on a 100-point scale. The rules, all in `gpa.py`: pass mark 50 per
course; courses are 3 credit hours unless changed; semester average = Σ(grade × hours) / Σ hours;
CGPA = (CGPA × passed hours + semester average × semester hours) /
(passed hours + semester hours). A **retake** replaces its old grade in the
points and adds no hours: new points = old points − old grade × hours + new
grade × hours.

* **What do I need?** (the app, `POST /api/gpa-plan`): a target semester average or cumulative GPA. The
  plan locks every course that already has a grade (official marks from the portal or Finals Watch win over
  typed ones) and shares the rest of
  the target equally over the courses still open: the mark each needs, the semester average
  and CGPA it leads to, and — for a course with a coursework total — the final-exam mark it takes.
  A course that already lost marks is never asked for more than it can still reach (coursework
  30 of 50 leaves 80 at best: Best possible); it is asked for that, and the other courses for
  the difference. A target is out of reach when the courses' best marks together fall short.
  When the graded courses alone reach it, it is secured: any final does, so no average or CGPA
  "at that pace" is shown (every final at zero is no pace). On the app, when the open courses
  need different marks, the headline says the figure is an average and the table gives each one.
  A cumulative target uses your base (CGPA and record hours) and treats retakes correctly.
* **A course's marks** (the app's course page and Grades, `POST /api/marks`, `actions.marks`): its hours, a
  retake with its previous grade, and its **coursework total** — your marks before the final and what they are
  out of (usually 60; the final is the rest of the 100) — or its parts (no midterm, quizzes), and the midterm
  you know yourself. The course then shows the best mark it can still end on and what the final must bring to
  pass; its final grade once you know it. The base (CGPA and record hours) comes from the transcript. It shows
  the semester average, projected CGPA and any course below the 50 pass mark.

Everything is kept in `gpa.json` (git-ignored: it holds grades). The "record hours"
you give it are all attempted hours, failed courses included (see Finals Watch);
They are **synced automatically**: every transcript read (**Read from the portal**) and every Finals Watch check sets the base to the record *before the current term*
— all attempted hours, failures at 35, a retake counted once — so this term's grades,
locked into the planner as they are published (`portal_grade`), are never counted twice.

### Official portal data (on demand)

**Read from the portal** in the app (your record) and each Finals Watch check sign in to
[portal.zuj.edu.jo](https://portal.zuj.edu.jo/faces/ui/login.xhtml) and read the pages: the transcript, the
balance and the timetable, kept for the app (see *Saved portal answers* above); the screenshots are kept too.

With the portal login set, the bot also looks by itself — each look one ordinary sign-in, reading only:
the timetable once a semester (again on Read from the portal); Midterm Watch on `exams.zuj.edu.jo` every
minute while it is on (`exams_watch.py`, switched in the app); the tuition balance every 30 minutes (`balance_watch.py`, told
only when it changes); whether registration has opened every minute (`registration_watch.py`, told once);
and Finals Watch every 15 minutes, all year. Never while another portal request runs, and a look
that would need a verification code is skipped. The menu fallback that finds a moved page never clicks a
link whose words say it does something (`portal.ACTION_WORDS`: confirm, cancel, delete, add, drop, pay …).

Midterm Watch tells a mark that appears, one that changes (was → now), and one the site takes off again
(`exams_watch._removed`: a row that had a number now shows `-`, or its row is gone from the grade table, unless a
row of a new name has a number, which is the exam renamed): *Midterm Mark Removed*, with what it was, once. The
calculator then no longer uses that mark (one you typed yourself stays), and a mark that comes back is posted
again. A grade the site cannot give for a moment ("Error" while it recalculates, a word) keeps the mark it had;
a page that is no grade table at all (a maintenance or sign-in page answered without an error) takes nothing away
and is read again at the next look. With the watch off (`exams_watch.set_enabled`; the app shows no switch) the site is read only by a check started
with `POST /api/check`, so a mark taken off is noticed at that look. A look takes seconds; what you change in the
app meanwhile (a midterm typed or taken back, the watch switched off) is what stays: those changes are written under
`exams_watch.lock`, and a look saves what it found with your choices as they are on disk then
(`exams_watch.save_look`, `with_yours`; `apply_to_gpa` reads them again under `gpa.lock`).

Put the login in `.env` (never in the app; it is re-read on every request, so no
restart is needed):

    PORTAL_USERNAME=your portal username
    PORTAL_PASSWORD=your portal password

When the portal sends a verification code after the password, the app asks for it (`POST /api/portal-code`)
and the bot types it in. Reading the transcript also re-syncs the Grade Needed
base and retakes (see below).

Each page is opened by its address (read from the portal's own menu) and, should an
address ever change, found by its Arabic / English menu text; the screenshot is the
source of truth. If a page isn't found, the
bot tells you what it saw (and the menu entries) and keeps a dump in
`portal_debug/` (git-ignored; it holds personal data) so the navigation can
be tightened.

### Speed

A check reads the portal over plain HTTP with the saved session cookies
(`httpctx.py`), a few courses and forums at a time, and starts the browser only
when something needs it: signing in, a screenshot of something new, the weekly
teacher refresh, or the **deep check** every 6 hours (the one pass that needs
rendered pages: it confirms through the activity indexes that no assignment or
quiz was missed — it has never found anything the activity tree lacked). The
log line `Portal read in … s (no browser)` shows how long a check's reading took.

### Layout watchdog

A changed page rarely raises an error — it just reads as *less*. After every check
`watchdog.py` compares what was read with what was known, course by course: a course that
suddenly reads far fewer items (under half of at least 4), page text that is no longer
readable, forums that can't be read, or an empty course list. Such a course is treated as
unreadable for that run — its known items are kept, so nothing goes missing and nothing is
announced twice later — and you get **Moodle looks different** (repeated at most every
6 hours), then **Moodle reads normally again**. A shortfall that lasts 3 days is taken
as real (the instructor removed the items) and said so. An empty course list fails the run
and leaves the state untouched. Only a course that was read is judged: one whose page did not load at all (a timeout,
a reset connection) is not a changed page; it keeps its items, raises no alert, keeps its 3-day clock as it was, and
holds back "reads normally again" until it is read.

### Alerts are recorded as they are sent

Every ID — a new item, a forum post, a file update, an edit, a deadline reminder — is
written to `saved_items.json` the moment it is kept for the app, not at the
end of the run. A run that dies half-way (killed by a manual check's time limit, the PC
going to sleep, a second run taking over a stale lock) therefore never makes the next
cycle announce the same things again. Saving state also refreshes the run lock, so a
long run that keeps delivering is never mistaken for a dead one.

### Heartbeat (healthchecks.io)

`monitor.py` pings your [healthchecks.io](https://healthchecks.io) check, so you
hear about what the bot itself can't tell you: the PC off or asleep, the
scheduled task stopped, a hung run, or the session failing for hours.

1. Create a check there. Suggested settings: **Period 15 minutes** (a check runs
   every minute; the longer period lets a slow run pass) and **Grace time 45 minutes**, so an
   alert comes after about an hour without a successful check. Add your e-mail as its integration.
2. Put its ping URL in `.env` as `HEALTHCHECK_URL=https://hc-ping.com/<uuid>`
   (leave it unset to disable). Treat the URL as a secret; it is never logged.

Each run sends `/start`, then a success ping when it finishes cleanly. A failed
run only adds an entry to the check's log and does **not** reset the countdown,
so one network blip stays quiet while a persistent failure alerts after the
grace time. Pings never raise and never delay a run by more than a few seconds.

### Who can use it

Only you. The app opens only on devices you paired yourself (`python -m uninotifier.web pair`: a one-time link,
valid 10 minutes, once; `web/auth.py`). Each device keeps a key of its own — only its hash is kept, in
`data/web_auth.json` — and every request carries it in a cookie; a device you sign out is refused at once, and one
not seen for 90 days must pair again. The bot is single-user by design: there are no roles and no other users' data.
The app's threat model is under *The web app* below.

### Messages and the feed (`notifier.py`, `feed.py`)

Everything the bot has for you goes through one door, `notifier.send_message(text, picture)`: it is kept in the
app's feed (`feed.add_message`, held), with its picture beside it — bytes, or a function that reads them only then,
so a screenshot is taken only for a message that is kept. The sender then names its kind and link (`feed.record`),
and the two become one entry (within `feed.HELD_MERGE`, 30 seconds), which wakes the phone. A held entry alone does
not wake the phone; a silent one (`{"silent": True}`, a check-in that never opened) is kept in Updates and never
pushed. A message the feed cannot keep (busy or unreadable) counts as not delivered, so its sender tries again. The
feed keeps the last 200 entries. The Microsoft sign-in's number never comes here (see *Second factor*).

### The web app (`web/`)

The one way in: the app in a browser, on the phone (added to the Home Screen) and on the computer, in English or
Arabic (right to left), light or dark (or as the device is), in Readex Pro (SIL OFL 1.1,
`web/static/fonts/OFL.txt`). It is always on while the bot runs: the bot serves it on this PC,
`http://127.0.0.1:WEB_PORT` (8765 by default), and through the tunnel below from anywhere.

**Four places** on the phone's bar — Today, Courses, Updates, Me — and on a wide screen a sidebar (`45-sidebar.js`,
`80-desktop.css`), in the theme's colours, with every screen in three groups (Study, Academic, Tools), your photo and name
(the way to Me), Settings and whether a check runs. It never moves; only the mark on your screen changes. Beside it
every screen starts at one edge and height in a column in the middle of the window, so a title never jumps: its screens
have no Back link and no switch that repeats it, and the scroll bar's room is always kept (`scrollbar-gutter`). From
1280 px a page's cards flow into two columns, each card whole; a narrower window keeps one, and one list in time order
(Updates), a form and an empty screen stay one column too (`.single`). Changing screens (`moveTo`, `arrive`), the new
one is drawn at the tap and settles from faint, never from blank: nothing fades out first, which left an empty beat that
read as slow. On a phone it only fades where it stands (0.12 s): nothing slides or rises, since anything that travels
there reads as the whole app moving. Beside the sidebar its title and the rest also settle a few pixels, together
(`easeIn`, 0.2 s); a day, a filter or a tab of the same screen eases in the same way there (`turn`). Cards rising one by
one read as the page loading again. Every movement that answers a tap is over in about a third of a second. The
browser's View Transitions are never used: leaving a long screen through one crashed Safari's engine, and so every
iPhone browser. With Reduce motion the screen is simply drawn. Delete asks in the app's own sheet (`sheetAsk`), never
the browser's
`confirm`. A change of screen waits up to `ROUTE_WAIT` (300 ms) for data it does not have yet, so it goes straight
to it, and opens it at its top. `render()` replaces a screen only when its shape or its data objects changed
(`shapeOf`, `dataVersion`; `adopt` keeps an answer equal apart from its clock); the tab bar and an open sheet are
likewise rebuilt only when they change. A switch or choice drawn again in a new state moves from its old look, and a
move the redraw cut carries on on the same clock (`holdMoving`); a Settings switch shows the asked state at once and
goes back if the PC refuses. A tap on the screen you are on (or Today at the bare address) changes nothing (`route`
returns early). Hover colours
apply only with a mouse (`@media (hover: hover) and (pointer: fine)`), never where a finger rested. A pressed row darkens
while pressed (`:active`); bars fill as a screen opens (`.enter`). A fraction is drawn by `frac()` inside an
isolate, so "1 / 5" reads left to right on the Arabic app too. A few seconds after
the start the app reads the other screens' answers from the PC (`prefetchTabs`: files only, no portal or Moodle) so
a first visit is drawn whole. `web_smoke` checks all of this with motion on. Each thing has one home:

- **Today**: the day as a rail — the day's lectures (past ones faded), the deadlines and reminders due today, a
  Now mark, and the next lecture as a card (when nothing is left today, the next day's first lecture), with Join
  for an online lecture whose meeting link the bot saved (`lecturelinks.py`, https only; also on its course page).
  A banner counts the updates that are new since you last opened Updates. **Did you attend today?** comes once the day's
  last counted lecture is over (the day of the last three still unanswered): All, None, or Missed some (tap the
  ones you missed) — one save for the whole day, `attendance.record_day`.
  Coming up lists the tasks and reminders still ahead, eight rows, and says how many more there are; a reminder that
  reads as an exam is never one of those left out, however far ahead, and at least three other things stay beside them. A Today / Week switch sits on top (a new reminder is made from Reminders or
  an update); refreshing is only in Settings. After the term (`finals.lectures_off`): in the finals season (inside the finals
  window, or half the marks or more out but not all) Today shows no lectures and no Did you attend?, with a Finals season
  banner; once every mark is out it stays so while the timetable is the one in force when the season began
  (`term_end.json`), so a next term's timetable published during the exams shows only after the last final. The
  lecture alerts are stricter (`finals.alerts_off`): quiet only for the very timetable the season was seen to start
  with, so a new term's timetable, or a season first noticed after it ended, still rings.
- **Finished your lectures?** (`lectures_end.py`, `POST /api/lectures` with `"do": "stop" | "resume" | "later"`): from
  27 December to 14 February, 25 May to 30 June and 20 August to 14 September, while lecture alerts would still ring,
  Today asks, and one notification between 15:00 and 21:00 points there. "Yes" stops the alerts and empties Today's
  lectures; "Not yet" asks again in a week. They come back with a different timetable (semester or days) or on the day
  the next term starts (`portal_pages.TERM_STARTS`), whichever is first. The Week screen has the button whenever there is something
  to stop or turn back on (not while the finals quiet the alerts anyway). The attendance question stops with them,
  except about the day you said it.
  The dates only decide when to ask: nothing stops without your answer. State: `data/lectures_end.json`.
- **Week**: the timetable one day at a time (a day picker, today marked), each lecture with its room or online.
  Timetable picture opens the timetable's files (`/api/timetable.png` and `.pdf`,
  `data.timetable_file`: yours in `assets/` when you keep one, else the drawn one, never one of each): the picture
  in a sheet (press and hold to save it on a phone) and Save as PDF. The picture is kept on the device and shown at
  once; the PC answers 304 to its `ETag` when it did not change (`server._file`), so a new one replaces it only then.
- **Courses**: each course of the term (the timetable's, then any other in `gpa.json`) with its next lecture, the
  one thing it needs from you (an absence limit close, or the nearest task) and its marks so far; the colour bar is
  olive when fine, amber when it needs you soon. Absences are green while one more is allowed, orange when none is
  left and red over the limit. **One course** has everything about it on one page: the next
  lecture, the absences with one more / one fewer (`attendance.adjust`), the marks part by part (`gpa.breakdown`:
  the coursework you copied from the site, the midterm from the Midterm Watch, or for a course marked "no midterm"
  the quizzes you typed (`gpa.set_parts`, up to 10, stored as `no_midterm` and `quizzes` in `gpa.json`),
  participation as the rest of the coursework, the final exam as the official mark less the coursework; when your
  own parts add up to more than the site's coursework the page says so and the site's figure stays the one used;
  e-learning quizzes the check already read (`data.online_quizzes`, from `saved_items.json` "grades") count too,
  and one with the same mark as a typed quiz asks "same quiz?" (`gpa.set_link`: same counts it once, separate
  counts both; not counted until answered); Clear marks also clears the typed quizzes; typed quizzes are taken for any course, as part of participation;
  every e-learning quiz of the course is listed and opens on Moodle (`data.course_quizzes`); without the site's
  coursework the course list shows the parts known added up (`breakdown` "sofar") and `gpa.ceiling` takes off what
  was lost in the midterm and every quiz; a coursework equal to the midterm is pointed out; an "i" explains it) with the best it can still reach (`gpa.ceiling`) and
  Change marks, its open tasks (each with Remind me), and the latest updates that name it.
- **Updates**: what the bot told you lately (the feed below), grouped New / Today / Earlier, filtered by Messages,
  Moodle, Marks or Other (Moodle is its items and its own notifications, such as a submission received). Marks
  starts with the marks themselves, course by course (`data.all_marks`: the midterm, each marked quiz and
  assignment), then the updates about marks: the exams sites', Moodle's grades posted, marks found in a file and an
  instructor's feedback. Every chip filters all the feed keeps. No update says when Moodle sent it (the app says how
  long ago); an old entry is shown as today's are (`data._tidy`). Each update has the picture of what it is (`feedLook`): a Moodle item by the kind of page its
  address names (assignment, quiz, link, video, announcement, folder, page, file), a notice of the bot by its subject
  (balance, attendance, registration, a problem). New holds what is unread: an update is read when you tap it (`markOneRead`, the ids kept on
  the device as `readUpdates`) or with Mark all read (`seenUpdates`, shown only while something is unread); opening
  Updates never marks anything. Buttons by kind: a problem of the bot (`alert`, from `failsafe` and the check's error
  alerts, `danger` in the entry) is red with its Picture only; a lecture about to start (`lecture`) has Join and
  Attendance record; notices, messages, Moodle items and marks have Picture, Open and Remind me; a reminder made
  from an update holds all of it, its title and its text (`feedReminderNote`), and the Reminders screen shows the
  whole note behind Read more. A week written in an update as a text table is drawn as one (`weekTable`, which also
  draws Register's week grids): three days or fewer fit the card (`.fit`, the names wrap); a longer week scrolls in `.week-wrap`, whose edge is shaded
  while more of it is beside it. A title is the message's first line without its icon or a closing colon
  (`feed.split`). Pictures: `notifier.send_message(words, picture)` keeps a message's
  picture beside its words; a picture sent alone joins the entry kept in the last `ATTACH_WINDOW` seconds
  (`feed.attach_picture`). Kept in `data/feed_pictures/<entry id>.png|jpg`, only
  when the bytes are a PNG or JPEG under `PICTURE_MAX`, pruned with their entries, served at
  `GET /api/picture/<entry id>` by the entry (never a path from the request) as the type the bytes say.
  A Moodle item the check saved also has **Open file** and, when the activity has Moodle's own toggle, **Mark as
  done**. The feed keeps the file relative to the archive and the activity's id (`notify.app_extra`, checked again by
  `feed._extra`: never absolute, never climbing out); the app sees only the file's name and whether it is done.
  `GET /api/file/<entry id>` serves the file by the entry, never by a path from the request, only if it still resolves
  inside the archive (`archive.ensure_inside_archive`; above `MAX_FILE`, 25 MB, it answers 413 and the app says to
  open it on Moodle). Only a PDF or a picture is marked to show in place; anything else (a saved web page too) is
  only ever a download. The app fetches it with its session and hands it to the phone as a file to preview, share or
  save, as the timetable's PDF. `POST /api/done {"id", "done"}` sets the completion on Moodle
  (`moodle.http_set_completion`, then `set_item_done`, which also updates the feed and the saved state); a refusal, Moodle out of reach (502) or an
  expired session (409) is told and changes nothing. It is your press, never automatic: Auto Mark as done stays its own
  setting.
- **Me**: your name and photo (`profile.py`: read from the Moodle dashboard the check opens for its session key, the
  picture linked to your own profile only, downloaded again only when its address changes, from Moodle's own site,
  kept only when its bytes are a picture under 2 MB, served at `/api/photo` with the type its bytes say; initials
  when there is none; the app keeps the picture on the device as a `data:` URL, `freshPicture`/`keptPicture`, and
  draws it whole at once, asking with `If-None-Match` whether it changed), the GPA and the hours done, then Degree plan, Transcript & balance, Register for me, Look up a
  friend and Settings. A transcript term with no courses (postponed) says Postponed instead of a GPA.
- **Grades**: the GPA and with this term so far; this term's marks as bars (each opens its course); + Add or change
  a mark yourself (your marks before the final and what they are out of — the final is the rest of the 100 —
  `gpa.set_coursework`); Finals Watch (`GET /api/finals`: this term's grades as
  last read; each reading through `finals_flow.run_finals_check`, one portal reading at a time).
- **What do I need?**: in one course, the final mark needed for 50…90 from your marks before the final (worked out
  on the device as you type); for a GPA, what this term's courses without a grade need for a target — this term or
  cumulative — through `gpa.plan` (a course that already lost marks gives all it can, the others make up for it).
  Nothing is saved.
- **Degree plan**: the hours left, **Plan your terms** (`data.graduation`, this term's courses counted as passed,
  by the university's rules on hours in `registration.py`: a regular term 12–18, the graduation term up to 21 and
  fewer than 12 allowed; a summer 6 or 9, 12 only when it is the last). It starts from the quickest plan without
  summer terms (No summer) or with them (Fastest); each term ahead offers only the hours it may take, says what is
  left after it, and the term where nothing is left is the graduation term. Nothing is saved; it assumes every
  course passed and offered when needed. Below it, this term's courses, then, folded away, everything still to take
  and the placement exams; the next term itself is built in Register for me. **Next term** (`data._registered_next`, `degree_of(registered=)`): the
  courses Register's last look found registered on the portal (`register_look.json` rows under the course list's
  codes via `register.listed`, else matched to the plan by name in `_in_plan`; nothing new asked of the portal) show
  between this term and what is still to take, which no longer lists them, each in its group with the schedule's
  other name in brackets (`also`); a group they
  finish says so. One the plan does not have carries `choices` (plan courses still to take with its hours, none
  placed or registered, and only for a course that is not one of the plan's; first those of the department its
  code's department moved to, as the other courses you hold
  under older codes show: an order, never a guess), says *Not tied to your study plan*, and its *Which plan course?* sheet pairs it (`pair`, see Register's Names); a paired one
  says so and can be taken back, and the hours left after next term are given. A course taken now or passed is never next term, so a
  look from this term's add and drop adds nothing. The portal's study plan marks a course registered for next term
  "in progress" like this term's, so every reader of the plan takes it through `portal_pages.plan_of`: a course that
  the transcript lists only under a term still ahead is next term's (also shown without any look), never this term's.
  A list you open or close stays so when the screen is drawn anew
  and when you come back (`keepLists`, by screen and list); opening pours it in, closing folds it away.
- **Reminders**: today's and later ones (change the words or the time — `reminders.update`: a
  new time is a new delivery, the same time keeps its notices — snooze an hour past its own time or from now, whichever
  is later, delete; a time up to 400 days ahead, the picker and the server agree), + New reminder in a sheet with quick times (in an
  hour, tonight, tomorrow, before it is due, the next campus day, before the next lecture, or one you pick), kept
  in the bot's own `reminders.json` through `reminders.py`; and every open task with Remind me.
- **Attendance**: Did you attend? when it is due; every course's absences with one more / one fewer; then
  *Lecture by lecture* (each course's lectures with date, day and present, absent or not answered) and *Week by
  week* (Sunday first, newest open), both from `data.attendance_history`: every day with counted lectures since the
  first answer kept (at most `HISTORY_DAYS` back), up to the last one that is over, absent where you said so,
  present on an answered day, not answered otherwise.
- **Transcript & balance**: the tuition balance and every term (its average and the cumulative, each course's
  mark) from the portal answers the bot keeps (`portal_cache/`) — nothing is read from the portal here until
  you press **Read from the portal** (`POST /api/record`), which reads them and your timetable again.
- **Look up a friend** (`web/guest.py`): the guest look-up, in the app. Their student ID and portal
  password start one sign-in in the background (`portal.fetch_many` with their login, `keep_debug=False`, holding
  the portal lock — one portal reading at a time — the guest look-up's pages and their home page for their timetable); when
  the portal sends them a verification code, a code field
  appears (the app looks every 2 s while it waits, up to 5 minutes). Their page is laid out as yours, in four tabs:
  **Overview** (this term's marks as published, with how many are out and the average so far; when they may
  graduate; the Target GPA calculator), **Degree** (their own study plan, as your Degree plan: hours passed, this
  term and left, when they may graduate, what they registered for next term, everything still to take, this
  term's courses, the placement exams — `data.degree_of`), **Transcript** (the courses
  failed and not passed yet, every term), **Meet** (Free together, below) and **Registration** (read only: what they
  registered for next term from their transcript, open or closed, and their registration page). Above the tabs: the cumulative GPA
  (the record's own, and the portal's when it differs), passed hours, status and major, **Free together**
  (`freetime.py`: their timetable beside yours, Sunday to Thursday, 8 am – 8 pm — the stretches of at least 30
  minutes when neither has a lecture, an online one counting as busy; you meet at the university, so only those
  between both people's campus lectures count; the best time to meet is the longest of those, else, on a day you
  are both on campus, the short wait between one's last lecture and the other's first (90 minutes at most) — a day
  with no lectures, like Thursday, is never offered; with Remind me; the days you are both on campus; the courses
  you both take, by code, and whether in the same section when both sections are known), the Target GPA calculator
  (70–90 or any 40–100: the average they need this term, this + the next, this + the next two — `guest.trajectory`,
  the university's rules), the courses failed and not passed yet (and whether they are retaking them now), and
  every term as on Transcript & balance (this term's published marks filled in). The password is passed to that
  one reading and kept nowhere: not in the session, not on disk, not in a log, an answer or an error (a portal
  error that repeats it is blanked). The password field is a text field drawn as dots where the browser can, so the
  browser never offers to save a friend's password in your own keychain. The record (or why the look-up failed, and
  the student ID) lives only in the bot's memory and is forgotten 15 minutes after the look-up ended — by a timer,
  whether or not the app is open — at Sign out of their account, or when the bot stops; leaving the screen drops it
  from the page. Signing out while it waits for the code stops the sign-in; signing out while it reads lets that one
  reading finish (the portal stays busy until then) and keeps nothing of it. Nothing of it goes to the
  feed, a notification or your own files.
- **Your portal code**: when your own portal sign-in (a check, Check my grades now, …) waits for the verification
  code the portal sent you, the phone gets a notification ("The portal needs your code") and the app opens a code
  sheet by itself (Today's data carries the wait: `portal_flow.code_waiting`). The code typed there goes to the
  waiting sign-in through `portal_flow.submit_code`; it is accepted only while a sign-in waits, only from a paired
  device, and it is never kept, logged or repeated. The sheet closes by itself when the code was answered or the
  wait ran out. A guest's sign-in never shows here.
- **Settings**: phone notifications (no check button: everything is looked at every minute; the one Try now is on
  Today, after a missed Microsoft sign-in), Auto Check-In
  with its warning and Auto Mark as done (`settings_flow.switch`: written to `.env`, applied at once),
  language, theme, motion, the paired devices, signing this device out, and **New version**.
- **Arabic answers**: the app sends `X-Language` with what it asks and does, and an Arabic one gets why something was
  not done, and why the record could not be read, in Arabic, the reason inside a message too (`web/arabic.py`; a test
  keeps the messages listed there). What the portal itself says is shown as it says it.
- **New version** (Settings; `updates.py`, `bot/update_flow.py`). **Check**
  (`POST /api/update {"action": "look"}`, `actions.update`) runs `updates.look` and shows what is waiting: the
  NEWS.md entries this copy does not have (as plain text, up to three) or the visible commit
  subjects, or why it cannot look (a ZIP copy, GitHub out of reach); one look runs at a time. The version shown is
  offered (`updates.offer`) and sent back by **Update now** (`{"action": "install", "sha"}`): it installs only while
  that is still the version offered (one offered since by the daily look is refused, its news was not
  shown), through `update_flow.start` (one update at a time). Its steps are told in Updates. The app then
  asks `{"action": "status"}` every few seconds: whether it is still installing or restarting
  (`update_flow.running`) and which version the bot started on (`update_flow.VERSION`). It reloads itself once
  another version runs (its own files are fetched fresh), says "Not updated" when the update ended on the old
  version (Updates says why), and stops waiting after five minutes.
- **Devices** (Settings): this device first, marked; each one by what its browser says it is (an iPhone never tells
  its model; the Home Screen app is told apart from Safari) or by the name you gave it, with a bell when it gets
  notifications. Tapping one opens its sheet: when it paired and was last used, a name of your own (printable, at
  most 30 characters), and **Sign this device out** — two taps, then its session is deleted (it must pair again
  with a new link from this PC) and its phone notifications stop: each subscription carries the public id of the
  device that made it (`auth.session_id`, the start of its token's hash — it opens nothing), `push.forget_session`
  drops it, and a subscription whose device is no longer signed in (signed out, or unused for 90 days) is never
  sent to. A subscription made before devices were named is left alone — it may be the phone in use; each device
  names its own the next time the app opens there, and the push service drops the rest. This device
  signs out with its own button. `POST /api/devices {action: forget | rename, id, name}`.
- **Instant**: the app keeps the screens it saw last on the device (IndexedDB, at most 3 days old; a friend's
  record never; wiped when this device signs out or is found unpaired) and opens and moves between screens with
  them at once, the fresh data replacing them a moment later. Never `localStorage`: on the iPhone a read of it
  stops the whole page until the phone answers, and at the Home Screen app's start that took exactly 60 seconds.
  The app asks the PC first and reads what the device keeps alongside, waiting on it `STORE_WAIT` (0.5 s) at most;
  its preferences and when Updates were last read are kept there too. Each answer is shown as soon as it arrives, never all
  of them awaited, and every request has a time limit (15 seconds to read, 90 for an action that may wait on
  Moodle or GitHub: `POST_TIMEOUT`), so one that hangs (a phone waking, a network changing)
  never holds the app. A screen whose data takes the PC more than a second is logged by its own name
  (`server.SLOW_SCREEN`). On a wide screen each run of cards is laid into two balanced columns whose first cards
  stand level (`flowColumns`); a page of one thing (a form, an empty state) stays one centred column.
- **An app, not a web page**: on the Home Screen it opens standalone and upright (`manifest.webmanifest`); it never
  zooms by a pinch or a double tap (`maximum-scale=1, user-scalable=no`, `touch-action: manipulation`, and the app's scripts
  stops the iPhone's own gesture events, which ignore the viewport), never rubber-bands sideways, and neither selects
  its own words nor opens a long-press menu on them. What you type and a message's words still select and copy; the
  timetable picture keeps press-and-hold to save; text fields are 16px or more so the iPhone never zooms into one; a
  sheet's scroll never moves the screen behind it. The phone's own Zoom (Accessibility) still works.
- **The phone's tab bar** is a floating capsule of glass (backdrop blur; a solid bar where the browser has none):
  it shrinks to its icons while you scroll down and comes back when you scroll up. One glass lens (`.nav-lens`,
  `placeLens`) marks the screen you are on and flows to another tab with a short stretch. Pressing the bar lifts it
  into a clear lens under your finger (`lensDown`, the bar's pointer captured); dragging carries it, stretched by
  your speed, and the tab beneath it grows (`lensFollow`); letting go opens that tab (the link's own click is
  dropped) or, on the tab you are on, scrolls back to its top. The links stay ordinary links for the keyboard and
  screen readers, cannot be dragged away, and with motion reduced the lens simply moves. Less motion (Settings'
  `data-motion="reduce"` or the phone's own setting) stops every animation and transition, drawn parts before and
  after an element included.

A change goes through the bot's own code (`settings_flow.switch`, `exams_watch.set_enabled`, `checks.start_check`,
`attendance`, `gpa`, `reminders` — `web/actions.py`), only from a paired device and only as a JSON POST from the
app's own origin (no HTML form can send one). `gpa.json` is changed under `gpa.lock` (the Midterm Watch, the
transcript sync and the app), `attendance.json` under `attendance.lock`.

- **Phone notifications** (`web/push.py`, Web Push). Settings → Notifications switches them on for the device
  (on an iPhone, in the app on the Home Screen). The browser subscribes at its push service (Apple, Google,
  Mozilla, Microsoft — no other address is accepted) with this PC's public key; the bot's push thread then sends
  every new feed entry, oldest first, each once (it looks every second, and at once when the bot itself keeps an
  entry, `push.wake`). A notification carries the whole message, as far as one push may (`PAYLOAD_MAX`, 3800
  bytes, under the 4096 a push service takes once encrypted); a longer one is cut where a word ends, with "…"
  (`feed.clip`, which also keeps Updates' text, up to `feed.TEXT_LIMIT`, and a forwarded Moodle message). The
  phone shows a few lines at first; holding the notification shows all of it. Each is encrypted for that device alone (RFC 8291 aes128gcm, checked
  against the RFC's own test vector) and signed with this PC's key (VAPID ES256, a 12-hour token whose `sub` is
  the app's https name, never an e-mail). A device its service reports gone (404/410) is forgotten. Every
  notification leaves one line in `bot.log` — `Push: "<title>" delivered to N device(s)` (or that it waits for the
  network) — so one that never arrived can be traced. One that no device took (none subscribed any more, or the
  service refused it) is a warning and is told once through `failsafe` (`bot:push-nobody`), and the next that
  arrives says it is fixed. The key is
  `data/web_push_key.pem`, made once; the devices `data/web_push.json` (one that cannot be read is never taken as
  empty or written over: pushes wait and you are told, `bot:push-file`). It uses the `cryptography` package
  (PyCA). A tap opens the app on Updates. **Missed while the bot was off**: the scheduled
  check keeps sending (and writing the feed) while the bot, which pushes, is stopped; when the bot is back, what it
  never pushed comes too — an entry up to `MAX_AGE` (an hour) old by itself, older ones up to `MISSED_AGE` (a day)
  together as one notification ("N updates you missed", a single one as itself). Older than that: Updates only.
  While no push service answers, the push thread looks every five seconds instead of every second.
- **The Updates feed** (`feed.py`, `data/web_feed.json`): every notification the scheduled check delivered
  (`monitor/notify.deliver`, and its own messages through `alerts.send`: deadline reminders, closed
  assignments, a new course, health alerts), every Moodle message or notification the Inbox Watch forwarded, your
  reminders and lecture alerts (with the meeting link), Midterm and Finals Watch marks, the attendance question, a
  check-in's result with its link (a silent one stays silent), Cambridge One's assignments
  and reminders, a tuition balance that changed, a timetable the portal changed, the daily news of a new version and
  a failsafe alert (never one about the feed itself) — as plain text, its leading emoji dropped, the last 200 only,
  https links only. Both processes write it under a file lock; an unreadable feed reads as empty and is never
  overwritten. It is also what the push notifications are sent from (see *Messages and the feed*).

- **From anywhere (the tunnel).** Tailscale Funnel (free for personal use) gives this PC a fixed https name,
  `<pc>.<tailnet>.ts.net`, and relays it to `127.0.0.1:WEB_PORT`: `tailscale funnel --bg 8765` (approved once in
  the Tailscale admin page), then `WEB_HOST=<that name>` in `.env` — `setup --app` does all of it (see *The
  setup*). The original Host reaches the server, so the
  Host check and the Secure cookie work as they should. Nothing is opened on the router. The tunnel opens a dozen
  connections at once for the app's files, so the server queues 128 waiting connections (`Server.request_queue_size`;
  the base class's 5 made Windows refuse the last scripts, shown as 502 and a page stuck on its spinner).
- **The link is watched** (`linkwatch.py`). When Tailscale stops connecting or the Funnel is switched off, the app
  just does not open, so once a minute the bot asks Tailscale on this PC (`status` and `funnel status`, nothing sent
  to any university site). Shut for five looks in a row, you are told by a phone notification, which does not use the
  link, once for each time it happens; and once more when it opens again. Only a `*.ts.net` `WEB_HOST` is watched,
  and an answer Tailscale does not give says neither. It cannot speak while the PC is off or without internet
  (`HEALTHCHECK_BOT_URL` covers that).
- **Only your devices.** `python -m uninotifier.web pair` prints a one-time link (10 minutes, once): this PC's
  own address until the tunnel gives the app its https name (`WEB_HOST`), then that one, drawn above it as a QR
  code for the phone's camera (`segno`). The installer and the UniNotifier menu run it through `tools.finish`. The link opens a page
  with a Pair button, and only the press spends the code: a link preview or a scanner that fetches the link
  cannot use it up or take the session. The device then holds a long random token in an HttpOnly,
  SameSite=Strict cookie (behind https also Secure, under the `__Host-` name), renewed while it is used.
  `data/web_auth.json` keeps only SHA-256 hashes; the bot and the pair command change it under a file lock, and
  a file that cannot be read is never taken as empty (that would sign every device out). A device unseen for 90
  days, signed out, or pushed out by ten newer ones must pair again.
- **Guards.** Pages are a fixed list (`server.STATIC`): no request path reaches the disk. `/api/` answers 401
  without a session. A Host that is not this PC (or `WEB_HOST`) is refused, so a web page elsewhere cannot reach
  the app through DNS rebinding (the tunnel must pass the original Host on); a POST must carry exactly one of the
  app's own origins (scheme, name and port). A body is at most 16 KB, a silent connection is dropped after 15 s,
  a whole request has 20 s to arrive, only a request that is all here takes one of the 32 places (given back before
  its answer is sent), and at most 64 are being read, the longest one let go for a newer, so a sender that never
  finishes keeps nobody waiting. After ten wrong pairing codes in
  a minute the next wrong ones get 429; the right code still pairs. A failure inside a request is logged redacted and
  reported, never printed raw. Every answer has a strict
  Content-Security-Policy (no inline script or style, nothing from other sites), no framing, no referrer. No
  request line is logged (a pairing code travels in one).
- **No cost to the university.** A screen reads the bot's own files (`web/data.py`: the timetable, the last
  check's deadlines, `gpa.json`, `attendance.json`, the saved portal answers); it never signs in anywhere. The
  app refreshes every minute while open.
- **Built safely.** The app (`web/static/`) has no framework and no build step; every text goes in with
  `textContent`, so nothing from Moodle can run as code. The service worker keeps the app's own files only,
  never data.
- **Opens without the network.** The service worker answers the app's own files from the phone first, never
  waiting on the PC (a slow tunnel or a weak signal used to hold every opening); only a file it lacks goes to the
  PC. Its cache is named after a hash of the files the running server serves (`server.BUILD_MARK` in `sw.js`), so
  a new version is a new worker: it fetches the new files fresh (`cache: "reload"`), takes over, and the app
  reloads once (at once, or when you leave the app if you are typing or a sheet is open). Over the network the
  files go gzipped (about 530 KB down to 220 KB) with an ETag, and a file the browser already has is a 304.
- **How long it took to open.** Once per opening, the device tells the PC how long its parts took
  (`POST /api/timing`: the page, the scripts, the first screen, the fresh data; a service worker or not; the page
  from the network or not), and `bot.log` says so: `Web app: opened on a device in page 0.1 s, app.js 0.2 s,
  first screen 0.3 s, fresh data 4.3 s (worker yes, page from the phone)`. Only a paired device; only numbers
  and yes/no are logged, never a text from the request.

### The bot's heartbeat, and being told when something breaks

The always-on bot has two loops that must keep turning — its main loop, which beats only while the app's server
thread runs (`bot/app.alive_beat`: the app is the one way in, so a server that stopped goes quiet and is restarted),
and the 20-second clock (lecture and reminder alerts). Each stamps `data/bot_heartbeat.json`.

- **Locally**, every scheduled check reads that pulse. If a loop has been silent for
  10 minutes you get *"The bot isn't responding"* (at most every 6 hours while it lasts)
  and *"The bot is back"* afterwards. The first 10 minutes after Windows starts are skipped,
  because the bot has not had time to start.
- **Remotely**, a second healthchecks.io check (`BOT_HEALTHCHECK_URL`, suggested period
  **5 minutes**, grace **15 minutes**) is pinged by the bot only while both loops are
  turning — so a hung bot, or a PC that is off, is noticed even when nothing local can speak.

**The bot heals itself** (`selfheal.py`). Before alerting, the scheduled check does what you
would do by hand: it ends the stuck process (only if its command line is this project's
`bot.py`) and starts the `UniNotifier_BotListener` task — up to 3 times, 10+ minutes apart.
You hear *"I restarted it and it is working again"* when it worked, and *"isn't responding"*
only when it did not. A check the bot started itself (`POST /api/check`) never restarts the bot.
A bot stopped on purpose (maintenance) is left alone while self-heal is paused:
`.venv\Scripts\python.exe -m uninotifier.selfheal pause [minutes]` (30 unless asked otherwise, two hours
at most) writes `data/selfheal_pause.json`; the checks then neither restart the bot nor tell you, and
leave no trace for a "back" message. The pause ends by itself, with `... selfheal resume`, or when the bot
starts again; a time in the file further away than two hours, or one that cannot be read, is no pause.
A healthchecks.io check of the bot (`BOT_HEALTHCHECK_URL`), if you set one, is outside the PC and still alerts
on its own schedule (5 minutes plus 15 of grace, as suggested) during a pause.

**A broken file is told at once** (`selfheal.code_problem`). An edit that breaks a project
file — a stray space before the first line of `bot.py`, say — does not stop the bot that is
running; it stops the *next start* (after Windows restarts), when every attempt dies on the
same line, silently (`pythonw` has no window). So every scheduled check compiles the project's
files in memory (about 0.2 s, nothing written or run) and, the moment one does not compile,
tells you *"A project file is broken"* with the file, the line and `git restore <file>` — once
per mistake, and *"fine again"* when it is fixed. The *"isn't responding"* alert names that
cause when there is one, instead of the general advice.

A check that **crashed on a bug** tells you once (`failsafe.report`, kind `monitor:fatal:<where>`), and the first run
that goes through afterwards says *"The scheduled check works again"* (`failsafe.resolve_matching`) — one message,
however many different crashes were open.

A read of Moodle that fails inside the check (a submission status, a grade, quiz dates, a file's new version …)
lets the check go on. Moodle not answering (`httpctx.not_answered`: a dropped connection or a time limit after the
retries, a browser's `net::ERR_` or its error page, a page that is no API answer, Moodle's own error object instead of an answer, a
blank page) is one warning line, tried again at the next run. A request that could not even be made (an empty or
relative link: requests' `MissingSchema`, `InvalidURL`) is not that: it would fail every run. Anything else is a
bug or a page that changed, logged with its traceback and told to you (`failsafe.bug`, kinds `moodle:<what>` and
`archive:probe`; the same error at most once in 6 hours), so a feature never stops with only a log line to show
for it. A course's participants page without its `table#participants` says so by name in the log.

**Surviving Windows restarts** (`scripts/windows_recovery.ps1`; optional, never called by anything else,
run by hand from an administrator PowerShell). The bot and the check are ordinary scheduled tasks
(`setup_tasks.ps1`) that only run while you are signed in, so a restart used to silence everything until
you signed in. The script edits a few documented settings, shows each one with its current and new value
before touching it (`-Preview`: only that, no administrator needed), asks you to type `YES` (`-Yes` skips
the question) and logs every change in `data/windows_recovery.log`. Earlier values are kept in
`data/windows_recovery.before.json` (a value already recorded is never overwritten), and `-Undo` restores
them (`-Undo -KeepUpdatePolicy` keeps the update policy).

- **Default** — Windows no longer restarts the PC by itself while you are signed in
  (`NoAutoRebootWithLoggedOnUsers`; updates install at 03:00 and you choose the restart).
- **`-AutoSignIn`** — sign the account in automatically after a restart (`AutoAdminLogon`, an empty
  `DefaultPassword`), so the tasks come back by themselves. Only for an account with **no password**: the
  script tests that with an interactive sign-in using an empty password (`PasswordRequired = False` only
  says a blank password is *allowed*) and refuses otherwise; no password is ever stored. It also sets
  `DevicePasswordLessBuildVersion` to 0: with "only allow Windows Hello sign-in" (value 2) Windows ignores
  automatic sign-in.
- **`-LockAfterSignIn`** (with `-AutoSignIn`) — a small task (`UniNotifier_LockAfterAutoLogon`) locks the
  screen right after such an automatic sign-in, only when the PC booted less than 4 minutes ago.

Without the script, a restart only means you sign in once; the checks catch up by themselves and
healthchecks.io tells you if it takes long.

Bugs no longer fail silently (`failsafe.py`). A handler that raises, a background clock that
keeps failing, a check that crashes on a bug, or a launcher that cannot import its code sends
you *UniNotifier needs attention* with the error and where it happened — each kind of
problem at most once per 6 hours (and again at once if it is a different problem; the
hold-back record is `data/failsafe.json`). The university's site not answering is not a bug, whichever part met
it (`httpctx.unreachable`: a refused or dropped connection, a time limit, the browser's `net::ERR_` or its
`chrome-error://` page, a page that did not load in time): it is one warning line. When Moodle stays unreachable
the check tells you *Cannot reach the portal*; an outage of the registration portal or the exams site alone is
only logged by the watches that read them. A page the site moves while it is read (`httpctx.page_moved`) is told
only from the fifth time within 36 hours. A button that fails still answers you with
*"Something went wrong"*, and what you typed is never written to the log.

`schedule.json` is validated every time it changes and when the bot starts: a misspelt
setting, a day that does not exist, a time like `7:00 PM`, a lecture without an end time, a
bad mode or finals dates are each named in a message. **A broken file never switches the
reminders off** — the last good copy (`data/schedule.last_good.json`) stays in force until
you fix it, and you are told when it is valid again.

### State backup and recovery

Besides the Git backup below, after every good run `saved_items.json` is copied to
`data/backups/` as `saved_items.latest.json` and one file per day (14 days kept). Writes are
atomic **and flushed to the disk**, so a power cut cannot leave half a file. If the file is
ever unreadable, the damaged one is kept in `data/backups/` as `saved_items.corrupt-…json`,
the newest good backup is put back, and you are told (with no backup the run starts a fresh
baseline and says so). An *empty* `saved_items.json` is not damage — it is how
`monitor.py --announce` is used.

### How fast a check is

A scheduled check is almost all waiting for the portal, so how long it takes is the portal's doing: from a few
seconds to over a minute. What is new or still to do is read on every check, and what can wait takes turns
(spread evenly over the runs; a manual check reads all of it at once):

| Read | How often |
|---|---|
| Course pages, deadlines, forums, a task still to do, a mark missing for under 14 days | every check |
| A mark missing for longer (`GRADE_OLD_CHECK_SECONDS`) | every other check |
| The status of a task already handed in (`DONE_RECHECK_SECONDS`; every check within `DONE_WATCH_SECONDS` of its due time) | every 5 minutes |
| Whether a saved file was uploaded again (`FILE_PROBE_SECONDS`) | every 15 minutes |

A saved file is asked at the first check after its moment in each 15 minutes, so the interval holds however far
apart the checks are. A course whose tree cannot be read is read in the browser; that read is much poorer, so
everything already known stays as the last good read left it, and a Page whose own text did not load keeps its wording.

A new file is found by the course pages, so at once. The one-minute look for messages waits while a check runs
and is made as soon as it ends. The two **healthchecks.io pings** are sent by a background
worker beside the work, in order, and the process ends only after the last one is out.

### Cloud state backup

Optional, and never in the code repository: `data/` is git-ignored. `python -m uninotifier.gitsync --init
<url of an empty PRIVATE repository>` makes `data/` a git repository of its own, whose `.gitignore` admits
only `saved_items.json`, `gpa.json` and `reminders.json` — sessions, cookies, caches and logs never leave the
PC. After each run a change is committed (`sync: update tracker state`) and pushed; when the only change is the
time a mark was last looked for, a task's page was last read or the saved files were last looked over, there is
nothing to commit. After a commit git
packs the repository when it is due
(`git gc --auto`, asked for by name and in the foreground: the lock an interrupted run leaves behind switches git's own
tidy-up off for good). With no network (or no
remote: run `--init` without a URL for local history only) the commit stays local and a later run pushes it;
the check never fails because of git. A credential-account pin of the code repository
(`credential.https://github.com.username`) is copied, so a credential manager holding several GitHub
accounts never opens a picker in the hidden task. Without `data/.git` nothing happens.

## How it works

1. **Session check.** Reuse the cached session (`auth_state.json`) if
   present and still valid; otherwise run the SSO flow (see
   [Authentication](#authentication)).
2. **Course list.** Fetched via Moodle's
   `core_course_get_enrolled_courses_by_timeline_classification` AJAX
   call — the same one the dashboard uses.
3. **Content scan.** Each course page is visited and every content item
   (`li[data-for="cmitem"]`) is read directly from the server-rendered
   HTML — Moodle renders all sections server-side regardless of whether
   they're visually collapsed, so no "expand all" interaction is needed.
4. **Deadlines.** Assignment due dates and quiz closing times are fetched in
   one batch via `core_calendar_get_action_events_by_timesort` (the same data
   source as the dashboard's "Timeline" block — this Moodle lists a quiz there
   by its *close* event only); a quiz's opening time comes from
   `core_calendar_get_calendar_upcoming_view`. Each open assignment's page says
   whether it is submitted, each open quiz's page whether you attempted it —
   also for those without any date (kept under `undated`).
5. **Diff & notify.** Everything is compared against `saved_items.json`.
   New courses/content are told in the app at once; tracked
   deadlines are checked against the current time and trigger a 24h and/or
   1h reminder exactly once each.
6. **Persist.** The full current state — including which reminders have
   already fired — is written back to `saved_items.json`.

## Project layout

```
UniNotifier/
├── monitor.py, bot.py        launchers — the two scheduled tasks start these (they never change)
├── src/uninotifier/          the code
│   ├── monitor/              the scheduled check: config · state · alerts · timed · items · notify · scan · run
│   ├── web/                  the web app: server (127.0.0.1) · auth (paired devices) · data · guest · static (the app)
│   ├── bot/                  the always-on bot: app (its loops) · checks · portal_flow · finals_flow ·
│   │                         registration_watch_flow · autoregister_flow · exams_flow · balance_flow ·
│   │                         attendance_flow · settings_flow · update_flow
│   ├── moodle.py, httpctx.py, richtext.py, media.py, activities.py, probe.py, inbox.py   reading Moodle, wording messages
│   ├── archive.py, grades.py                                           the archive and marks in files
│   ├── lectures.py, lectures_end.py, lecturelinks.py, schedule.py, reminders.py, daily.py   time-based messages (daily.py: the once-only claims)
│   ├── tasks.py              every open task, for the app's Tasks & Reminders
│   ├── userdata.py           what you typed (reminders, the grade plan), written whole, with daily copies
│   ├── checkin.py            automatic attendance check-in for the online lectures
│   ├── classtable.py         your weekly timetable, read from the portal (which days are online)
│   ├── setup.py              the first-time setup: four questions, Tailscale for the phone; .env written and proved
│   │                         (its last steps, each one checked: tools/finish.py)
│   ├── autoschedule.py       the schedule built from it and Moodle's course list, when there is no schedule.json
│   ├── timetable_image.py    the weekly timetable drawn as a picture and a PDF
│   ├── gpa.py, gradebook.py, portal.py, portal_pages.py, finals.py, guest.py   grades, GPA, the portal (portal_pages: its pages read, no browser)
│   ├── updates.py            a new version of the project: the daily look, NEWS.md, Update Now
│   ├── degreeplan.py, registration.py                                  the study plan, and what to register next term
│   ├── autoregister.py, regdriver.py, regplanner.py, regsections.py, regsim.py   Register for me (opt-in)
│   ├── feed.py, freetime.py, profile.py                   the app's Updates feed; Free together; your name and photo
│   ├── cambridge.py                                                    Cambridge One assignments (optional)
│   ├── watchdog.py, maintenance.py, healthcheck.py, gitsync.py          keeping itself honest; state backup
│   ├── failsafe.py, heartbeat.py, selfheal.py, fileio.py   fail-loud alerts, the bot's pulse, its self-restart, crash-safe writes
│   ├── exams.py, exams_watch.py                           Midterm Watch: the exams site, a mark the moment it appears
│   ├── linkwatch.py                                       the phone's way in, watched: told when it is shut
│   ├── attendance.py                                      your absences per course (asked after the day's last lecture)
│   ├── balance_watch.py, registration_watch.py            the tuition balance and the registration period, watched
│   ├── coursenames.py                                     a course known by its Moodle id when Moodle renames it
│   ├── envcheck.py, doctor.py                             the settings checked before a run; the setup check
│   ├── zuj_auth.py, mfa.py, notifier.py, paths.py                      sign-in, keeping messages for the app, where files live
│   └── tools/                finish · login_refresh · record_pages · readme_shots · register ·
│                             tidy_archive · web_smoke · driver_smoke   (python -m uninotifier.tools.<name>)
├── install.bat               the double-click installer (runs scripts/install.ps1)
├── UniNotifier.bat           the everyday menu, what the desktop icon opens (runs scripts/menu.ps1)
├── backup_usb.bat            double-click: copies the whole project to a USB drive (runs scripts/backup_usb.ps1)
├── scripts/                  get.ps1 · install.ps1 · menu.ps1 · backup_usb.ps1 · setup_tasks.ps1 · remove_tasks.ps1 · windows_recovery.ps1
├── tests/                    test_architecture.py (the runner) · support.py (the isolated home, guards,
│                             helpers) · test_<topic>.py, one per topic; fixtures/ (a fixed tracker and timetable);
│                             recorded/ (your real pages, kept out of Git)
├── docs/REFERENCE.md         this file (docs/ROADMAP.md: what is planned; docs/PROJECT_MAP.md: where each feature lives)
├── .github/                  CI (the suite + pyflakes on Python 3.11, 3.13, 3.14 and 3.15, and the installer, on Windows),
│                             CodeQL, dependency review on pull requests (actions pinned to commits),
│                             Dependabot (weekly), issue forms with a privacy promise, a pull request template
├── requirements.txt          exact package versions (requirements-dev.txt adds pyflakes, pylint and coverage)
├── constraints.txt           exact versions of what those packages bring with them
├── SECURITY.md, CONTRIBUTING.md   reporting a vulnerability privately; the rules the tests enforce
├── DISCLAIMER.md             not official; the university's record counts; the student's own responsibility
├── CODE_OF_CONDUCT.md, CHANGELOG.md   how people treat each other here; what changed in each version
├── .env.example, schedule.example.json   the templates — copied to .env and schedule.json (git-ignored)
├── assets/                   your timetable PDF / PNG (git-ignored, optional)
└── data/                     everything the program writes (git-ignored): saved_items.json, sessions,
                              GPA, reminders, caches, claim files, backups/, logs/ (monitor.log, bot.log);
                              optionally its own private backup repository (see Cloud state backup)
```

Every path comes from `paths.py`. `pip install --no-deps -e .` (README step 3, and the installer) makes the
package importable in editable mode, so the tools run with `python -m`; the launchers and the tests work
without it too. `requirements.txt` holds only exact pins, which Dependabot can update. `UNINOTIFIER_ENV`,
`UNINOTIFIER_DATA`, `UNINOTIFIER_SCHEDULE` and `UNINOTIFIER_ASSETS` move the settings, the state folder,
the timetable and its pictures elsewhere — the tests use them; never set them system-wide.

## Settings check and the doctor

`envcheck.py` lists every `.env` variable once: who needs it (the check needs the Moodle login; the bot needs
nothing more), what a valid value looks like, and where it comes from. Both launchers call `envcheck.require()`
first: a missing value — or one still copied from `.env.example` — ends the run with exit code 2 and a plain list
of what to fix, written to `data/logs/` and kept for the app (once per 6 hours, through `failsafe.py`). With no
`schedule.json` and no portal login there is no timetable: you are told once, lecture reminders stay off and
everything else works (with the login, the bot reads the timetable itself; see *Class schedule*).

**The setup** (`setup.py`, `python -m uninotifier.setup`; `install.bat` runs it for a new student) fills
`.env` in as a conversation, so nobody edits a file: four questions — the university e-mail and its password, the
optional portal login (and whether to check you in to online lectures), then the phone link. Everything typed is saved
before the phone link, the one long step. The university number alone is completed to the student address; a login
typed with the keyboard on Arabic is asked again (it is hidden, so it would not be seen), and an address that is not
the university's is confirmed. The portal user name offered is the university number of a student address, and
Enter at its password skips the portal. `--account` asks only the e-mail and password, and the portal's when one is
saved. The phone link
(`converse_tunnel`, also alone as `setup --app`) does Tailscale's steps itself through `web/tunnel.py`: finds
`tailscale.exe` or installs it with `winget` (Windows asks to allow it), runs `tailscale up` when it is not signed
in (a browser page; your own Google, Microsoft or GitHub account — a university sign-in would put every
student who uses one into a single shared network, so the setup says so and offers `tailscale logout` and a second
sign-in), `tailscale funnel --bg WEB_PORT` (the first time
Tailscale prints a link to enable HTTPS and Funnel, and waits), then reads the PC's name from
`tailscale status --json` — only a `*.ts.net` name is taken — and writes it as `WEB_HOST`. Every call is an
argument list with fixed programs and a numeric port. A step that cannot be done leaves the app on this PC and says
to run `setup --app` again.
Each answer is asked again until it has the shape `envcheck` expects; a password is never
shown. The answers go into `.env` made from `.env.example` — every explanation stays — or into the
`.env` already there, which keeps everything else it holds; a value with a space, `#` or a quote is
written in single quotes. The file is then read back with the reader the program uses, and if any value
did not come back exactly (a `${...}` in a password) it is put back as it was and you are told. Last,
the file is limited to your own Windows account (`icacls`). Run it again at any time: Enter keeps what
is saved. `--offline` checks nothing over the network; `--answers file.json` takes the answers from a
file, for automated installs; `--demo` is a try-out with made-up answers — the same questions, Tailscale
played by the setup itself, nothing contacted and nothing written — that ends by showing what `.env`
would hold (passwords only as their length). After the doctor, `install.ps1` offers to finish — the Moodle sign-in,
the first check and the scheduled tasks — so a new student's whole installation is one line and a few answers. A
refused e-mail or password is asked for again (up to 3 tries); a first check that does not finish is a warning, as the
task runs it again every minute; a phone step left unfinished is done again by running the installer once more.
`install.ps1` offers to install Python with `winget` when there is none, and finds one installed without "Add to
PATH"; a 32-bit Python and Anaconda's are passed over (packages or environments fail with them). `scripts/get.ps1` (the README's one line) installs Git when it is missing, clones into `%USERPROFILE%\UniNotifier`
(or updates the copy there), takes the latest release and runs `install.ps1`; `UNINOTIFIER_DIR` and `UNINOTIFIER_REPO` name another folder or copy.

**The last steps** (`tools/finish.py`) are checked, not described. `finish timetable` (before the tasks start) reads
the timetable from the portal once and, when the portal refuses the login, asks for it again (up to 3 tries).
`finish phone` (after they start) offers to keep the PC awake while plugged in (`powercfg`: sleep, hibernate and the
lid), opens Tailscale's machines page when the PC has a sign-out date and looks again, waits for the app to answer on
this PC, shows the pairing code until a device has really paired (`n` for a new code, `s` to skip), then waits for
phone notifications and sends a test message. Every step can be skipped and none fails the installation. The
installer also writes `UniNotifier.cmd` on the desktop (a `.cmd`, since a Windows shortcut cannot be saved for a
folder named in Arabic), which opens `UniNotifier.bat` → `scripts/menu.ps1`: connect a phone, check, change the
password, change the settings, restart, stop.

`python -m uninotifier.doctor` checks the whole installation — Python, `.env`, `schedule.json`, the
archive folder (written to), Chromium, the app (its https name, the paired devices and those that get
notifications; `--send` keeps a test message in Updates, `--offline` looks at nothing over the network), Tailscale
(signed in, not with a university account, and the day it would sign this PC out), whether the PC sleeps when
plugged in or when its lid is closed, a clock set to another time zone than Jordan's (the timetable's times are
Jordan's), a refused password, the
Moodle session, the state backup and the scheduled tasks — and prints one
`[ OK ]` / `[FAIL]` / `[WARN]` line each, with the fix under every failure. Exit code 0 means nothing
blocks a run; `scripts/setup_tasks.ps1` runs it before registering anything. A `schedule.json` whose
classes are all still `schedule.example.json`'s fails (it would announce lectures the student doesn't
have); a few example classes left among real ones are a warning. `schedule.json` may carry a UTF-8
byte-order mark (Notepad's "UTF-8 with BOM"): the doctor and the bot both read it.

## Scheduled tasks

`scripts/setup_tasks.ps1` (no administrator rights; `-IntervalMinutes`, `-SkipCheck`, `-NoStart`) finds
the project from its own location and uses `.venv\Scripts\pythonw.exe` (no console window). It registers,
for the signed-in user (logon type *Interactive*, *Limited*):

| Task | Trigger | Settings |
|---|---|---|
| `UniNotifier` → `monitor.py` | once, repeating every minute indefinitely (`-IntervalMinutes`, default 1) | start when available (a missed run starts right after the PC wakes), only with a network, `IgnoreNew` (one run at a time; `monitor.lock` too), 15-minute time limit, allowed on battery and not stopped when unplugged |
| `UniNotifier_BotListener` → `bot.py` | at sign-in (and started at once) | no time limit, `IgnoreNew`, restarted every minute up to 10 times on failure, not stopped when idle, allowed on battery |

Running it again replaces both tasks and restarts the bot on the current code. `selfheal.py` restarts
the bot task by name, so keep the default names. `scripts/remove_tasks.ps1` stops and removes both and
touches nothing else. The tasks run while you are signed in to Windows; see *Surviving Windows restarts*
above for update restarts.

## Moving to a new PC

1. Follow the README's *Getting started* (`.env` and `schedule.json` are yours to copy over by hand).
2. With a state backup repository: `git clone <your private backup repo> data` **before** the first run,
   so the tracker, GPA plan and reminders come back (then `python -m uninotifier.gitsync --init` to keep
   backing up). Without one, the first run simply records a fresh, silent baseline.
3. Sign in once with `python -m uninotifier.tools.login_refresh`, then run `scripts/setup_tasks.ps1`.

## Testing

```powershell
.venv\Scripts\python tests\test_architecture.py
```

runs the whole suite offline: no portal, no network. The tests are one file per topic (`tests/test_portal.py`, `test_archive.py`, `test_bot.py`, …); `test_architecture.py` runs every `test_*` function of each, in order, and `support.py` holds what they share. Every state file a test writes goes
to a temporary folder and nothing reaches `data/logs/`, so running it never touches your data. The
timetable is a fixture (`tests/fixtures/schedule.json`) and the timetable pictures are stand-ins, so a
fresh clone with no `.env`, `schedule.json` or `assets/` passes exactly like a configured PC.

**Your real pages, replayed.** `python -m uninotifier.tools.record_pages` records every
answer Moodle gives a full read (with your saved session, read-only) into
`tests/recorded/` — kept out of Git. From then on the suite replays them: today's code must
read your real pages exactly as it did when they were recorded — every course, item, name,
text fingerprint, forum post, deadline, Teams link and attendance session. Record again
whenever you want the tests to check the pages as they are now. Together with the layout
watchdog (which notices the *site* changing while the bot runs), this catches a change in
the code that would read your pages differently.

## Security notes

`.env` (passwords), `data/` (the Moodle and portal sessions, your grades, the tracker),
`schedule.json`, `assets/` and every log are git-ignored, and `test_no_personal_files_are_tracked` fails
if any of them is ever tracked; `test_no_personal_values_in_the_code` fails if your student ID or a
personal path appears in the code, the scripts or the docs. Every `.env` value is masked in logs and
alerts (`notifier.redact`). Before pushing anywhere, check that `git status` lists none of them.

## The always-on bot

`bot.py` is a separate process (the scheduled `monitor.py` is unchanged), started at logon by the
`UniNotifier_BotListener` task without a console window (`.venv\Scripts\pythonw.exe bot.py`). It serves the app
(*The web app* above), runs the 20-second clock (lecture alerts, reminders), the watches (Midterm
and Finals Watch, the balance, the registration period, Cambridge One), automatic check-in, the one-minute Moodle
probe, and the phone's push thread. There is no manual-check button: the check every minute covers it, and a check
started on request (`POST /api/check`, `checks.start_check`) launches `monitor.py`, which holds `monitor.lock`, so a
manual check and the scheduled task never overlap.

### Tasks & Reminders

The app's Tasks & Reminders (`data.tasks_screen`) lists every open task (`tasks.py`) — assignments not submitted,
quizzes not attempted (with their opening and closing times), Cambridge One assignments with activities left, and
those without a due date — each with its course, countdown and link, then your own reminders.
An assignment whose page gives an opening time still ahead says when it opens (kept under `opens`), as a
quiz does, and so does its `New Assignment` message.

A message about an item says its name, its course, its section when that differs from the name, and its
dates. Several new pages of one name in one section (an instructor splitting a unit) are one message with
their number, opening the course.

**An assignment is over only when it is handed in.** One whose date has passed while Moodle still
takes a submission (a due date left over from last year's copy of the course, or late work accepted)
is read on every check and stays, marked overdue. Its 24 h / 1 h reminders cannot be sent — that moment
is already behind. Moodle's own *done* mark does not end it: opening the page can set that mark by
itself. It leaves the list when it is handed in — or when it can no longer be:

- `Assignment Closed — Not Submitted` — Moodle stopped accepting it (told once, when it was open
  before or its date passed in the last two days);
- `Assignment Removed` — the instructor took it out of the course while it was still to do (the
  assignment's own address answers that it does not exist; an unreachable page is never taken for that).

A quiz whose closing time has passed leaves the list.

**A moved time.** Moodle sends nothing when an instructor moves a quiz or a due date, so the check compares the
dates each activity's own page shows (the page it already reads for the submission or the attempt: no extra
request) with what it showed before (`monitor/times.py`, kept under `times`) and sends `Time Changed`: the new
times and what they were. A time added where there was none is told too, as is an opening time taken away, a date
pulled back into the past, and closed work that is extended; more than three changes in one check are
one message. Nothing is told the first time an activity is seen, for work already handed in or attempted, or when
both the old and the new time are past. A change not delivered stays owed (`time_changes`). Once told, the 24 h /
1 h reminders count to the new time. Not covered: a closing or due date the instructor removes altogether (or the only
date it had), and a time moved on a quiz that had already closed and is missing from Moodle's calendar.

**Hidden by the instructor.** An assignment or quiz hidden after it was published stays in Moodle's
calendar but leaves the course page. Asked for by its own address, it then leads back to the course (or
answers that it does not exist): it is no task and gets no reminder, and it is one again the moment it is
back on the course page (`scan.check_hidden`; one with a date that Moodle only restricts stays, and is asked
about hourly). The 6-hourly look at the activity indexes adds only what opens for you (`scan.drop_closed`): work
kept for another group is never listed, and anything closed to you comes in the moment it opens.
The mark of a quiz that left the course page stays in the course's quizzes and in the grade calculator.

**Your reminders** (`reminders.py`; `POST /api/reminders`, `actions.reminder`). A note you type, or the bell on an
update (the update's whole wording, up to `NOTE_LIMIT`, 2000 characters), for:

- **Next Campus Day** — an hour before your first class on campus (in person or a blended course's day) of the next
  campus day: Sunday to Wednesday, and Thursday for a student with such a class on it; weekend labs never count;
- **Before Next Lecture** — 30 minutes before your next lecture *on campus* (online sessions and activity slots are
  ignored);
- or a day and time you pick, up to 400 days ahead.

At the exact minute the bot keeps `Reminder` for the app and tells the phone. A note that speaks of an exam, a midterm or a quiz (`reminders.is_exam`) is told three times: 24 hours
before, an hour before and when it starts — each notice once, a notice whose time had already passed when it was
set never, and after a time the bot was off only the latest one that is due. A notice more than 10 minutes late
says how long is really left (or that the time has passed), not its usual "24 hours to go". In the app a reminder is changed (its
words or its time: a new time is a new delivery, the same time keeps its notices), snoozed an hour past its own time
or from now, whichever is later, or deleted. The scheduled monitor sends due reminders too when the bot is down; a
claim file (`data/reminders_sent/`) makes sure each goes out once. State: `reminders.json`, git-ignored; a
delivered reminder is forgotten after a week.

A forum is announced itself when its own description carries an announcement (instructors write them straight into
a forum's intro); an empty forum stays silent and only its posts are sent.

### Your record and degree plan

Right after the transcript, the same portal session reads the student's own study plan
(`/pages/student/plan/`, "جميع خطة الطالب" — `degreeplan.py`), which lists every requirement group of *that*
student's major and plan year with its courses, each one's status (مجتازة / قيد الدراسة / راسب / معفاة) and the
group's own totals. Those hours are not a setting: the degree is the sum of the groups' required hours. Remedial
courses (استدراكية) are the placement exams' other side — Arabic, English and computer skills: exempted (معفاة)
when the exam was passed, a course to take *on top of* the plan's hours when it was not. They are never part of the
degree's figure, as the university counts it, and are shown on their own. A plan course the portal marks exempted
counts as done, as the portal's own totals have it. An elective registered beyond what its group still needs does
not lower "after this term".

The app's **Degree plan** and **Transcript** (`data.degree_of`, `data.terms_of`) show the record as last read: the
term in progress first, then each semester with its average and cumulative, every course passed, failed, or
replaced by a later retake; and what the plan still asks for, group by group, with how many to pick where a group
offers more than it requires. Behind it, each reading silently re-syncs the Grade Needed base (the record before
this term: every attempted hour, failures at 35) and this term's **retakes**: a course already attempted (same code
or name) is flagged with its old recorded grade, so its new mark replaces the old one in the weighted sum and its
hours count once. A retake set by hand is left alone.

Submitted assignments are detected from the portal's submission-status
table; they are marked `Submitted` and their 24h / 1h reminders stop.

Instructor names come from each course's participants page (refreshed weekly). Courses that
don't list a teacher can be filled in by hand in `schedule.json`:
`"teachers": {"Numerical Analysis (1)": "Dr. Name"}`. The app's timetable shows
`assets/Weekly_Academic_Schedule.pdf` and `assets/Weekly_Schedule.png` when you keep them. Lab slots use an
optional `"kind": "Lab"` field.
