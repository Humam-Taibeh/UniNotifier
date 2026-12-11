# UniNotifier — reference

How every part behaves, in depth. To install and run it, see the [README](../README.md). What is finished, what is waiting and what
comes next: [ROADMAP.md](ROADMAP.md).

- [Authentication](#authentication) · [Silent operation](#silent-operation) · [Local archive](#local-archive)
- [Deep check & smart handling](#deep-check--smart-handling) · [How it works](#how-it-works) · [Project layout](#project-layout)
- [Settings check and the doctor](#settings-check-and-the-doctor) · [Scheduled tasks](#scheduled-tasks) · [Moving to a new PC](#moving-to-a-new-pc)
- [Testing](#testing) · [Security notes](#security-notes) · [Interactive bot](#interactive-bot)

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

### Second factor from your chat

When the saved session expires and Microsoft asks for verification,
`monitor.py` relays it to your chat — Slack or Telegram (`mfa.py`) — instead of failing:

| Microsoft shows | You get in your chat |
|---|---|
| Authenticator number matching | `🔐 Microsoft Sign-in Approval` with the number (e.g. 4️⃣7️⃣) and a screenshot of the sign-in box. Enter it in Authenticator; the check carries on by itself |
| A plain "approve" push | The same message, asking you to tap **Approve** |
| An SMS / app code | `📱 Verification Code Needed`; reply in the chat with the digits |
| "We didn't hear from you" | One fresh request is sent automatically |

Every approval message has a **📱 Text me a code instead** button: the
monitor switches Microsoft to SMS and then waits for the code you reply
with. A wrong code is reported and can be re-sent. "Don't ask again for N
days" is ticked whenever offered, and the renewed session is saved to
`auth_state.json`. Success ends with `✅ Signed in`.

One attempt waits up to 5 minutes. An unanswered attempt is retried
automatically at most **once an hour** and **never between 00:00 and
07:00**, so an ignored request can't become a stream of Authenticator
pushes; the expiry message has a **🔄 Try again now** button, and `/check`
always tries immediately. Only `bot.py` reads Telegram; it hands your code
or choice to the waiting monitor through `mfa_request.json` /
`mfa_response.json` (git-ignored), so **`bot.py` must be running** for SMS
codes (number matching works without it). An unrecognised verification
screen is still sent to you as a screenshot, and its HTML is kept in
`mfa_debug/` for diagnosis.

**In the web app** (`WEB_APP=true`), the same sign-in is answered without the chat. The moment it waits, the monitor
pushes a notification straight to the paired devices (`mfa._tell_app`: urgent, through quiet hours, never kept in the
feed), with the number to type when Authenticator shows one (so the number shows on the lock screen, as it does in the
chat's notification): the push is encrypted for each device and the number is never written down — `mfa_request.json` says only what is expected (`choice` or `code`), whether a number shows,
whether a code was refused, a step counter (each new question; "checking" while a typed code is checked), and until
when. A tap opens the app's **Microsoft sign-in** sheet (it also opens by
itself; Today's data carries `mfa.waiting()`, `GET /api/signin`): approve in Authenticator, or **Text me a code
instead**, then type the code. `POST /api/signin` takes `{"choice": "sms"}` or `{"code": ...}` from a paired device
only and hands it on through `mfa.ask_for_sms` / `mfa.submit_code`, the functions the chat uses; it is refused when no
sign-in waits or it expects the other answer. The sheet follows the sign-in (a code asked next, a refused code) and
closes when it ends.

`python -m uninotifier.tools.login_refresh` remains as a last resort: it opens a real, visible
browser window so you can complete the sign-in yourself.

## Silent operation

The scheduled run is fully silent: headless browser, no windows. Telegram
messages are sent **only** when:

1. a new item, assignment, file, forum topic or reply is detected;
2. an instructor edits existing text (a label, page, description or
   section summary);
3. a deadline reminder is due (24 h and 1 h before);
4. an error has **persisted**: a network outage is reported after 3
   consecutive failed checks, any other unexpected error after 2, and an
   expired session / manual verification at once. Repeats are throttled to
   one per 6 hours, and a `✅ Back to normal` message follows once checks
   succeed again;
   a portal **under maintenance** (`maintenance.py` recognises "قيد الصيانة", "تحت الصيانة",
   "Under Maintenance", "Service Unavailable", "Bad Gateway", …) is reported at once with a
   screenshot of the page (`maintenance_snapshot.png`), and the run ends cleanly — exit 0,
   state untouched, healthchecks.io gets a success ping noting the maintenance. Any other
   sign-in failure that isn't a wrong password or a Microsoft verification also comes with
   the screenshot — and when the browser was already inside Moodle (past the sign-in page) the
   alert says so, that the password is fine and that the next check retries, instead of
   printing the raw timeout. If Moodle's own session lapses while Microsoft's is still valid,
   the sign-in simply lands back on the dashboard and counts as signed in. The registration portal (`/grades`, Finals Watch) does the same.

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

The very first run saves a silent baseline. A message that fails to
deliver (after 3 attempts with backoff) is retried on the next run rather
than lost. The bot token is masked (`bot<redacted>`) in every log line,
including network tracebacks.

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

`python -m uninotifier.tools.migrate_archive` moved an existing archive to this layout (dry run by
default, `--apply` to do it; it only renames or moves inside the semester
folder, never overwrites, and takes the monitor's run lock).

New files (resources; folders are extracted from their zip) are downloaded
with the existing session, filed by type/name keywords, and recorded
(id + size) in `saved_items.json` so they're never downloaded twice. Files
up to 45 MB are attached to the Telegram message; anything else gets a
full-page screenshot of the portal page. Every message has a
**🔗 Open in Portal** button.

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
| Files (PDF, Word, PPTX, Zip…) and folders | Downloaded, filed into the course's archive folder by type (lectures & slides, assignments, exams), attached to Telegram with `📂 Saved to: <course>/<folder>` |
| URL / video links | Not downloaded. `🎥 New Video` (video hosts) or `🔗 New Link` with the direct link |
| Labels, pages, section summaries | Full formatted text **plus** screenshots of exactly that part of the portal |
| Assignments, quizzes, other activities | Screenshots of the activity page + deadline + its description as text |
| Forum topics and replies | Subject, author, time and the full post; attachments forwarded as files |
| Unrecognised type, or a file/link that couldn't be handled | `⚠️ Unclassified Item` with the link |

Every message carries the item's own text in full (long text is split into
numbered parts). The screenshot is one full-length image of exactly that
block, rendered at 2x and sent as a **PNG file**, so Telegram keeps it
uncompressed and the text stays sharp when zoomed. Only a block taller than
Chromium's ~16k-pixel limit is split, into the fewest equal parts. Untitled items
get a real title: a page named "." is shown under its section's title, a
label under its first line.

### Edits and forum posts

Each label / page / description / section summary is fingerprinted (its
visible text and image files). When an instructor edits one — e.g. fills in
the empty "lecture time" in a bio card — you get `✏️ Content Updated` with a
picture of the current version and what changed, line by line: *Was* (➖) and
*Now* (➕). The item's wording is kept between runs for this (up to 6000
characters, in `saved_items.json`); an edit of a picture or the layout alone
says so. Every forum (including each course's Announcements) is read on each
run; new topics arrive as `📢 New Announcement` (Announcements forum) or
`🗣️ New Forum Topic`, replies as `💬 New Forum Reply` — each as a picture of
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

* **Teams meeting** (`teamscheduler`) — `💻 New Online Lecture` with the meeting's
  details (repeat days, period, time, organizer) and a **🔗 Join Teams Lecture** button
  that opens the meeting itself (the raw link is never pasted). The join link also becomes
  the course's lecture link, so the lecture reminders carry 🎥 Join Meeting. A meeting
  saved before its link was read is read again, quietly, until the link is known.
* **Attendance** (`attendance`) — `📝 Attendance Check-in` with the next session and a
  **✍️ Check In / تأكيد الحضور** button to the attendance page, where check-in opens
  during each session.

### Automatic check-in

With Auto Check-In on — ⚙️ Settings in the bot, or `AUTO_CHECK_IN=true` in `.env` (a true/false there wins;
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
| **ك** إلكتروني | a live lecture on Teams | ✅ |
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
none (a new student, a new semester), and keeps it in `data/class_table.json`, so nothing needs
to be typed in for it. Once is enough: it is not read again until you send `/check` (the way to
tell the bot that your courses changed) or the table is 120 days old (a past semester's). It
tells you what it found — the online lectures, and how many days are in person or activities —
on the first look and whenever the timetable changed, with the drawn timetable under the
message (see *Class schedule* below).

The table keeps every day the portal lists, a Saturday lab included: the timetable shows them.
For the check-in only the university days count — Sunday to Wednesday (`reminders.CAMPUS_DAYS`). A student's
courses are split over them: Sunday + Tuesday, Monday + Wednesday, or all four, each course on
two of those days with its own mode on each (a blended course: in person one day and an
activity the other, in either order), or on one day only. Thursday to Saturday (a Saturday
lab) are never checked in. A row with a code the bot does not know — an unknown day or mode letter,
no codes at all — is never dropped silently: the message names its course and says the
check-in uses the codes in Moodle and `schedule.json` for those days. It signs in with your own portal session (never while
a command of yours is using the portal), sets the table to 15 rows a page so one look reads
them all, and never answers a verification code on its own: if the portal ever asks for one,
you are told once and the check-in goes on with rules 2–4. A table older than 120 days is
not trusted. A course whose sessions are none of them online by that table is marked idle and
its attendance page is not read again until the table changes. `python -m uninotifier.classtable`
reads it now.

**Said up front.** Once the attendance pages have been read, you get one message —
**🤖 Auto Check-In — Your Online Courses** — with every online course and whether the check-in can
work for it: ✅ its attendance page lists online sessions (and how many are ahead); ⚠️ the course has
no attendance activity on Moodle (the instructor takes attendance another way); ⚠️ its attendance
activity has not one online session by the timetable; ⏳ it lists no session yet (the instructor adds
them — it is looked at again every 6 hours). A button opens each attendance page, which also shows
the sessions you attended. What can only be known when a session opens — a password or a QR code —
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
   **✅ Checked In** with a screenshot of your row (highlighted), or **⚠️ Recorded as
   Late/Absent/…** when it was taken some other way.
4. When it cannot be done for you — the session asks for a password or a QR code, the
   form has no *Present* choice, Moodle does not record it, or the page cannot be read
   for 10 minutes — you get **🚨 Check In by Hand** at once: why, the page it saw, and a
   **✍️ Check In by Hand** button to the attendance page. It goes on watching, so ✅
   follows once you have checked in yourself.
5. An online lecture whose check-in never opened ends with a silent
   **ℹ️ No Check-in Opened**. In-person and activity days are never touched or reported,
   even when check-in opens there.

The lecture alert at the start says that auto check-in is on. A saved session that has
expired starts a check (which signs in again). The bot does this on its own thread; a
monitor run is the fallback while the bot is down, and claim files in `data/daily_sent/`
make each message — and each attempt — happen once. The check-in page of every attempt is
kept, its session key removed, in `data/checkin_pages/`. Checking in says you are
there: switch it off (`false`) for a lecture you will miss.

### Moodle messages and notifications

A doctor's private message on Moodle, a group conversation, or a notification from the bell (an
assignment graded, a quiz opening, ...) is forwarded as **💬 New Moodle Message** (who, when, the text)
or **🔔 New Moodle Notification** (the subject and its text), with an *Open on Moodle* button
(`inbox.py`). The phone's Moodle app does not always ring; this does.

It costs no request of its own: the two reads (`core_message_get_conversations`,
`message_popup_get_popup_notifications`) ride on the 2-minute probe's batched request, last, so a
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
| Files, folders, links (saved or resolved) | Ticked **automatically** once delivered — only with `AUTO_MARK_DONE=true` in `.env` (off by default: the tick shows in the instructor's completion report); the message has a `↩️ Undo Done` button. Without it, a `✅ Mark as Done` button |
| Forums and other activities | Never automatic; the message has a `✅ Mark as Done` button |
| Assignments and quizzes | **Never touched** — Moodle completes them on submission/attempt |

Only activities whose completion is manual on the portal get a button. The
buttons are handled by `bot.py`, which calls the portal over plain HTTP with
the saved session (refreshed in `auth_state.json` after every run).

### Grade finder

Every downloaded `.xlsx/.xls/.docx/.pdf/.txt/.csv` (and every such file inside
an extracted folder) is searched for the student number (`STUDENT_ID` in
`.env`, else `PORTAL_USERNAME`; without either, files aren't searched). If found, the row's marks are put in the
notification: `🎉 Marks Detected: 36/40` with the row's columns. So are a new version an instructor
uploads over a file, and a file attached to a forum post. In a PDF (whose tables come out as plain
lines) and anywhere else the number is only part of a line, that whole line is shown. A scanned PDF
— pictures of pages — has no text to search.

The mark of a quiz or an assignment needs no file: its own page is read once there can be a mark
(a quiz that has opened, an assignment handed in or past its due date), every 50 seconds (so every one-minute check looks) for 45
days, and the mark is told once as `🎉 Grade Posted`.

### Class schedule

Each online lecture produces two Telegram messages (`lectures.py`, sent on the
minute by the bot and, as a fallback when the bot is down, by the monitor — a
claim file guarantees each goes out once):

1. **One hour before** — plain text, no buttons: `⏰ Reminder: <course> starts in 1 hour`.
2. **At the start** — the actionable alert: **🎥 Join Meeting**, **🌐 Open Course
   Page**, a screenshot of the post where the link was published (or a note
   that no link has been posted yet) and **✍️ Check In** for each attendance
   activity of that course — whichever online course it is. A late start (PC was off) says "in progress,
   started N min ago".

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

**The drawn timetable** (`timetable_image.py`). 📅 Weekly Timetable sends your own files from
`assets\` when you keep any; otherwise the timetable drawn from the schedule in force — a PNG at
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
time a link appears it is saved and announced (`📌 Lecture Link Saved`), and
from then on each lecture reminder carries two buttons — **🎥 Join Meeting**
(opens Teams / Zoom directly) and **🌐 Open Course Page** (the exact post,
section or item the link was found in) — plus a screenshot of that post, so
you can check the context at a glance. The screenshot is taken during the run
that finds the link and kept in `lecture_link_shots/`. Without a link, the
reminder says it hasn't been posted yet and the next one carries it once it is.

The newest link wins: every link ever seen is remembered, so an old link
left in a label never overrides a newer one posted later. There is no screen or
command for links — the lecture reminder is where the link is used. Links are kept in
`lecture_links.json` (git-ignored).

### Guest look-up (`/guest`)

To let someone else see what the bot does with *their* record — once, from the chat:

1. `/guest` (or 👤 Guest Look-up under 📜 Academic Record & Balance).
2. Their login. **In Slack** an app can never delete a message you typed, so the bot never asks for it
   in the chat: 🔑 Enter Their Login opens a private Slack form (a modal) for the student ID and the
   password — what is typed there never becomes a message, is never written to disk, and is kept in
   memory only for the sign-in. **In Telegram** they are two messages; the bot **deletes the password
   message at once** (and asks you to delete it by hand if Telegram does not confirm). A sign-in the portal
   refuses (a wrong ID or password) ends in ONE message: why, with a picture of the portal's own page,
   🔁 Try Again and the way back — no session panel, since there was no session.
3. If the portal sends them a verification code, read it from their phone and reply with it.
4. Their record arrives in the layout of your own transcript: the screenshot with an executive
   summary — 📘 major, 🎓 cumulative GPA, 📌 status and the degree progress from **their own study
   plan** on the portal (see the 📜 Transcript below) — and the same two buttons: ✅ Courses Taken
   (the semesters, the term in progress first, this term's published marks filled in) and
   📚 Remaining Courses. The major is read from the financial page of their portal, which is used
   for nothing else and shown nowhere.
5. **🎯 Target GPA** (under the record): pick 60–90% or type your own, and see the average they need
   over this term, this + the next, and this + the next two terms — the university's rules (marks
   under 35 count as 35, a retake replaces the old attempt), the same numbers the planner gives for
   the term in progress.
6. **🚪 Sign Out & Delete Messages** removes the whole session from the chat (or **Sign Out,
   Keep Messages**). Nothing is stored or synced at any point: not your GPA base, retakes,
   grades, saved state or `portal_debug/`. No alerts are set up for them.

The same report is available on this PC without Telegram: `.venv\Scripts\python -m uninotifier.guest`.

### Registration Plan (`/register`)

🗓️ **Registration Plan**, under 📜 Academic Record & Balance: what to register next term. It is
worked out from the study plan the last 📜 Transcript read brought — every course's status and its
prerequisites (المتطلبات السابقة), as the portal lists them — so it works for any major and plan
year, and it contacts nothing: open 📜 Transcript to refresh what it knows. A guest look-up has the
same button for a friend's plan.

This term's courses are counted as passed: the plan is for the term after them. When a final mark
comes out as a fail, the portal's plan shows the course as failed, and the next transcript read
puts it back here as a retake — with whatever it was the prerequisite of closed again.

The screen says the hours left, how many of them are open to you and how many are not yet (hours
and courses — the two add up to what is left), when the plan was read (🔄 Update My Plan reads it
again), then offers two ways to the term's courses: **✨ a suggestion** for the hours you choose,
and **✋ Choose Courses Myself**.

| Term | Choices |
|------|---------|
| Regular (first, second) | 12 · 15 · 18 · 21 — 21 only in your graduation term or with an excellent CGPA (said on the proposal) |
| Summer | 3 · 6 · 9 — 12 only when it is your last term at the university |
| Graduation term | the choices below what is left, and *all that is left* |

The term is the one after your transcript's newest; 🔁 plans the summer term (or the regular one)
instead. It is your **graduation term** when everything left fits in the term's highest load and
none of it is held back.

The suggestion fills the hours in this order, never with a course that is not open to you:

1. a remedial course you still owe (on top of the plan's hours);
2. a failed course (retake);
3. compulsory courses — first the one the most other courses wait for (`opens 6 courses`), then the
   lower year;
4. electives, only up to the hours their category still needs.

How hard a course is cannot be known for every major and plan, so the suggestion does not pretend
to balance it: **✋ Choose Courses Myself** (also ✋ Change These Courses under a suggestion, which
it starts from) lists every open course as a button — a tap adds it or takes it out — and says the
total as you go, with what the rules say: fewer than 12 hours, more than 18 or than the term
takes at all, an elective beyond what its group still needs (`adds nothing to your plan`).

A course whose prerequisite you are taking now is offered as `if you pass … this term`. **✅ What I
Can Take** lists the open courses under what they are (retake first, compulsory, each group of
electives with the hours to choose). **⛔ Not Yet — Why** lists every other course under its reason:

- 🔗 *Another course comes first* — each course with the one to pass first named under it;
- 🎓 *After 90 hrs passed* — field training, the graduation project and its methodology course (a
  plan with one project or two reads the same), each with the department head's approval; the
  screen says how many hours you will have passed;
- 🏁 *Graduation term only* — military science.

A prerequisite the plan does not list is said (`⚠️ needs 0900999 — not on your plan, check it`),
never guessed. The rules are constants at the top of `registration.py`.

**With the registration period** (the portal's registration page only exists then, so this part is
built against the real page when it opens — the screen says so until then):

- it opens the portal's own page (التسجيل → التسجيل الإلكتروني); when the portal does not let you
  register — an unpaid balance to settle with the finance department, a closed period — it says so
  with a picture of what the portal shows, and registers nothing;
- the days you want to attend (Sun/Tue, Mon/Wed, or every day) and the courses you want: must-have
  courses, and alternates to use when a must-have has no section that fits;
- a course with no section on your days is said, with the ways out: change your days to the ones it
  is taught on, attend all four days, or leave it for an alternate;
- the sections that make that timetable with no clash, closed sections marked;
- after you approve the timetable, registering those sections for you, and watching a closed
  section every few minutes to take a seat the moment one frees — with a message each time, and a
  switch that shows whether the watch is running and stops it.

Two rules it will keep: it registers only a section of a course you approved by name, and it never
drops a course.

### Registration helper (opt-in, `autoregister.py`)

Registers the schedule you chose, by itself. It is the one part of the project that changes something on the
university's system (`regdriver.py` is the only place that does), so it is off until **both** `AUTO_REGISTER=true`
(`.env`) and `"armed": true` (`data/register_goal.json`) say so, and it disarms itself when a run ends.

- **The goal** (`data/register_goal.json`; `python -m uninotifier.tools.register example` prints one): wanted
  courses best first (`must` for one that comes before everything), `exclude`, `hours` [least, most], `prefs`
  (`earliest`, `latest`, `max_days`, `avoid_days`, `prefer_days`, `compact`), `substitutes` (off unless you say so), `mode` and `until`.
  `fill` only adds around what you hold; `improve` may swap it for something better.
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
  arrange the week; the earliest first lecture and the time you want to leave (chips every half hour), times kept
  free and the longest wait; teachers to avoid; which of these are a must; what to do when nothing fits exactly (ask
  you first, the default, or take the closest and tell you). The hours follow the term (`hours_rule`, from the study plan's `registration.advise`):
  12 to 18 in a regular term and 21 in the graduation term; up to 9 in a summer term and 12 only in the last one. The
  term is the study plan's guess (the one after the last transcript term; a student may register for another) and the
  rules cannot see a CGPA, so the page names the term and the rule under the hours and warns past it, while `save`
  refuses only past `hard`: the portal's own most from a look under 14 days old (it knows an excellent CGPA or a
  warning), else 21. + stops at `hard`; a first choice starts inside the rule. The live count and a rehearsal are not
  refused for the hours. *Check the portal now* only reads (a look keeps 20 weeks, `PLAN_KEEP`; a run keeps the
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
  button; a week that changes nothing or is short of hours has none. A course you hold that the portal's list does not show is locked: it is in both weeks and never a
  change, so an identical week reads *Same as now* with nothing to press. *Choose* turns one section into an option (`choose`: checked from the look for the seat,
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
  or when `data/register_stop` exists. While it runs it holds the portal lock, so the bot's other portal looks wait.
- **What must hold** (`93-register-rules.js`; `prefs`: `never_days`, `free` [{day, from, to}], `max_gap` minutes, 0 = no breaks,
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
  answer that arrived by itself and changes the page eases in (`renderSoft`, a View Transition), one that changes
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
  **ك** (a live lecture on Teams, as Military Science is) is read as online: at its time, so it clashes, and never a
  day you come. An Arabic letter the app does not know yet is read as in person (the day may be one you come), so the
  section keeps its time; before, such a section had no time and was never in a week. A day's letter starts a word:
  the end of one (`مختبر (أ)`) is no day.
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
- **Names**: the portal's schedule can show a course under another code and name than its list; the first time it
  adds such a course, or a look ties a held row to it by its section and times (`_learn_ties`), it learns that face
  (`data/register_aliases.json`), so later looks tie it by the code even after its room or time changed. A held course
  it cannot match is kept, warned about, and its hours are taken off the limits; when its code, a learned face or its
  name still names a course of the list (`_course_of`), that course is never added beside it. The app's page gets what
  you hold under the list's codes (`register.listed`: `rows` and `held` with `portal_code`/`portal_name` where they
  differ, `also_named` {list code: the schedule's other name}) and shows that name in brackets (`regName`); the look
  file keeps the portal's own words. A locked course is listed under the list's code too (`locked: true`, from
  `Pick.also`), so it counts as yours on Courses and says it can only be changed on the portal (`regLockedHold`, no
  button; `_choose` refuses it). A held course no section, face or name ties to anything can be paired by you with a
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

### New versions and news (`/update`)

A copy that was cloned with git is told when a new version is ready. Once a day (and on `/update`)
the bot fetches the repository the copy was cloned from — its own `origin`; no address is written
in the code — and, when the copy is behind, sends **one** message per new version:

- what is new: the entries of [`NEWS.md`](../NEWS.md) the copy does not have yet — written by the
  developer for the people who use the project, so a notice (a known problem, something to do)
  reaches everyone the same way; when a version brings no entry, the subjects of its `feat` / `fix`
  commits;
- **⬇️ Update Now** and **⏰ Later**.

Nothing is installed without that press. Update Now only fast-forwards a clean copy: a project file
you changed yourself stops it, with the file's name (`git pull` by hand then). A copy that follows an
address without encryption (`http://`, `git://`) is refused before anything is fetched. When
`requirements.txt` changed, the requirements are installed again (and Playwright's Chromium is
refreshed). The new files must compile; otherwise the copy goes back to the version it had, and
says so. Then the bot ends itself and its scheduled task starts it again a few seconds later on the
new code; the next check (a minute later) reads the new code by itself. `.env`, `schedule.json` and `data\` are
not part of the repository and are never touched.

A copy downloaded as a ZIP has no git history and is not checked: `/update` says how to update it.
State: `data/updates.json` (when it last looked, which version it told you about).

### Saved portal answers and session reuse

**Transcript** and **Balance** answer at once from the last read, stamped `🕒 As of`. When that
copy is 15 minutes old or more, the portal is read right behind it and the same message is
updated in place: only the stamp when nothing changed, the screenshot and text when something
did (`🔄 updated`). A refresh that fails leaves the saved copy and says so. Grades (the Finals
Watch check) are always read fresh. Saved answers live in `data/portal_cache/`. The hourly balance watch refreshes the saved balance on every readable look, so the app never shows an older amount than the watch knows.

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
sign-in of yours: the watch goes on as before. A read you ask for (a button, a command) signs in as always. A session that ends part way through a read leaves the portal
answering every address with its sign-in form at that same address: that form is never read as the page. A read you
asked for signs in again once and opens the page again (a second end fails the read); a watch steps back.

### Finals Watch (`/finals`)

While **finals mode** is on, the bot signs in every 15 minutes (`finals.py`) and tells you
(the portal's other unattended looks are listed under *Official portal data* below):

* `🎓 Grade Released` — one message per course the moment its mark appears
  (`✏️ Grade Updated` if the portal changes it), marking a retake and what it replaces;
* `🏁 Semester Results` — once every course has a mark: the semester average and
  your **new cumulative GPA**, with a button to make it your CGPA in `/gpa`.

Turn it on with `/finals on` (off: `/finals off`; `/finals check` reads the portal
now), or let `schedule.json` do it: `"finals": {"from": "2027-01-04", "to": "2027-01-31",
"interval_minutes": 30}`. The first check of a term only reports how many grades are
already out. An unattended check never waits for a verification code; it says so once
every few hours and leaves it to `/finals check`.

Each reading is compared with the last one kept in `finals.json` (`seen`: course code →
mark), so a new or changed grade is announced exactly once. When every course of the term
has its grade, Finals Watch **pauses itself** (`⏸️ Finals Watch Paused`, with a ▶️ Resume
button) and stops signing in to the portal; `/finals on` resumes it — a late correction
isn't noticed while paused. A `schedule.json` window with a new `from` date arms it again.

The new CGPA is computed from your **full course record** (`gradebook.py`), not the
portal's cumulative field, which updates late. The rules, verified against the portal
(the record reproduces its cumulative average at every semester): every attempted
course counts — passed or failed — with its credit hours; a mark below 35 is recorded
as 35; a retaken course replaces its old attempt (matched by code or name) and its
hours aren't counted twice. So the hours behind your CGPA are *all* attempted hours,
not only passed ones — `/transcript` shows both.

That rule is **proved on every record, every time it is read** (`gradebook.agreement`): the
newest finished semester that prints a cumulative average is recomputed from the attempts up to
it, and the two must agree to the portal's one printed decimal. When they do, the bot's finer
figure is shown and becomes the Grade Needed base. When they do not — a record with a kind of
course or a regulation the rule has not met — the transcript shows the **portal's own** figure
with a ⚠️ line saying the bot's calculation does not match, and the Grade Needed base is left
as it was. A term whose marks are all in while the portal's field still shows last term's
figure is not a disagreement: the comparison moves to the semester before it.

The study plan's hours (the degree, passed, left, per category — electives and free courses
included) are never computed: they are the portal's own totals for the signed-in student. A
course whose status there is a word the bot does not know is shown with that word (❔), is not
counted as this term's or as failed, and is never offered in the Registration Plan.

### Grade Needed and Course Adjustments

ZUJ grades on a 100-point scale. The rules, all in `gpa.py`: pass mark 50 per
course; courses are 3 credit hours unless changed; semester average = Σ(grade × hours) / Σ hours;
CGPA = (CGPA × passed hours + semester average × semester hours) /
(passed hours + semester hours). A **retake** replaces its old grade in the
points and adds no hours: new points = old points − old grade × hours + new
grade × hours.

* **🎯 Grade Needed** (`/need`, all buttons): pick **📊 Target Semester GPA** or
  **🎓 Target Cumulative CGPA**, then a target — 50, 60, 70, 75, 80, 85, 90 or
  ✏️ Custom Value. The plan locks every course that already has a grade (🔒
  official marks from `/grades` or Finals Watch win over typed ones) and shares the rest of
  the target equally over the courses still open: the mark each needs, the semester average
  and CGPA it leads to, and — for a course with a coursework total — the final-exam mark it takes.
  A course that already lost marks is never asked for more than it can still reach (coursework
  30 of 50 leaves 80 at best: 🔝 Best possible); it is asked for that, and the other courses for
  the difference. A target is out of reach when the courses' best marks together fall short.
  When the graded courses alone reach it, it is secured: any final does, so no average or CGPA
  "at that pace" is shown (every final at zero is no pace). On the app, when the open courses
  need different marks, the headline says the figure is an average and the table gives each one.
  A cumulative target uses your base (CGPA and record hours) and treats retakes correctly.
* **⚙️ Course Adjustments** (the calculator): tap a course to set its hours (1 / 2 / 3),
  flag it as a retake (it asks for the previous grade), and enter its **📝 Coursework Total** —
  your marks before the final and what they are out of, typed once as `42/60` (`42 of 60` and
  Arabic digits work too; the final is the rest of the 100). The panel then shows the best mark
  the course can still end on and what the final must bring to pass. **✏️ Final Grade** is the
  course's mark out of 100 once you know it; **⚙️ CGPA & Record Hours** sets the base. It shows the
  semester average, projected CGPA and any course below the 50 pass mark.

Everything is kept in `gpa.json` (git-ignored: it holds grades). The "record hours"
you give it are all attempted hours, failed courses included (see Finals Watch);
They are **synced automatically**: every transcript read (`/transcript`, 📜 Academic Record &
Balance) and every Finals Watch check sets the base to the record *before the current term*
— all attempted hours, failures at 35, a retake counted once — so this term's grades,
locked into the planner as they are published (`portal_grade`), are never counted twice.

### Official portal data (on demand)

`/transcript` and `/balance` (and 🔄 Check Grades Now in Finals Watch, also `/grades`) sign in to
[portal.zuj.edu.jo](https://portal.zuj.edu.jo/faces/ui/login.xhtml) and read the page. The answer is
**one message** — the page's screenshot with its summary (and, for a balance, every figure) in the
caption; only a transcript's semesters follow as a single text — and the hub you came from returns
under it as the menu. While it works the chat shows "typing…", not a status message.

With the portal login set, the bot also looks by itself — each look one ordinary sign-in, reading only:
the timetable once a semester (again on `/check`); Midterm Watch on `exams.zuj.edu.jo` every minute
while it is on (`/midterms`, `exams_watch.py`); the tuition balance every minute (`balance_watch.py`, told
only when it changes); whether registration has opened every minute (`registration_watch.py`, told once);
and Finals Watch every 15 minutes while you have it on. Never while another portal request runs, and a look
that would need a verification code is skipped. The menu fallback that finds a moved page never clicks a
link whose words say it does something (`portal.ACTION_WORDS`: confirm, cancel, delete, add, drop, pay …).

Midterm Watch tells a mark that appears, one that changes (was → now), and one the site takes off again
(`exams_watch._removed`: a row that had a number now shows `-`, or its row is gone from the grade table, unless a
row of a new name has a number, which is the exam renamed): *Midterm Mark Removed*, with what it was, once. The
calculator then no longer uses that mark (one you typed yourself stays), and a mark that comes back is posted
again. A grade the site cannot give for a moment ("Error" while it recalculates, a word) keeps the mark it had;
a page that is no grade table at all (a maintenance or sign-in page answered without an error) takes nothing away
and is read again at the next look. With the watch off the site is read only by Check Now, so a mark taken off is
noticed at that look.

Put the login in `.env` (never in chat; it is re-read on every request, so no
restart is needed):

    PORTAL_USERNAME=your portal username
    PORTAL_PASSWORD=your portal password

The portal sends a verification code after the password; the bot asks for it
in the chat and types it in. Reading the transcript also re-syncs the Grade Needed
base and retakes (see below).

Each page is opened by its address (read from the portal's own menu) and, should an
address ever change, found by its Arabic / English menu text; the screenshot is the
source of truth. If a page isn't found, the
bot sends what it saw (and the menu entries) and keeps a dump in
`portal_debug/` (git-ignored; it holds personal data) so the navigation can
be tightened.

### Speed

A check reads the portal over plain HTTP with the saved session cookies
(`httpctx.py`), a few courses and forums at a time, and starts the browser only
when something needs it: signing in, a screenshot of something new, the weekly
teacher refresh, or the **deep check** every 6 hours (the one pass that needs
rendered pages: it confirms through the activity indexes that no assignment or
quiz was missed — it has never found anything the activity tree lacked). A
routine check with nothing new takes about **9 seconds** end to end (it was
about 50) and the log line `Portal read in … s (no browser)` shows it; `/check`
reports the time too.

### Layout watchdog

A changed page rarely raises an error — it just reads as *less*. After every check
`watchdog.py` compares what was read with what was known, course by course: a course that
suddenly reads far fewer items (under half of at least 4), page text that is no longer
readable, forums that can't be read, or an empty course list. Such a course is treated as
unreadable for that run — its known items are kept, so nothing goes missing and nothing is
announced twice later — and you get **🧩 Moodle looks different** (repeated at most every
6 hours), then **✅ Moodle reads normally again**. A shortfall that lasts 3 days is taken
as real (the instructor removed the items) and said so. An empty course list fails the run
and leaves the state untouched. Only a course that was read is judged: one whose page did not load at all (a timeout,
a reset connection) is not a changed page; it keeps its items, raises no alert, keeps its 3-day clock as it was, and
holds back "reads normally again" until it is read.

### Alerts are recorded as they are sent

Every ID — a new item, a forum post, a file update, an edit, a deadline reminder — is
written to `saved_items.json` the moment its Telegram message is delivered, not at the
end of the run. A run that dies half-way (killed by `/check`'s time limit, the PC
going to sleep, a second run taking over a stale lock) therefore never makes the next
cycle announce the same things again. Saving state also refreshes the run lock, so a
long run that keeps delivering is never mistaken for a dead one.

### Heartbeat (healthchecks.io)

`monitor.py` pings your [healthchecks.io](https://healthchecks.io) check, so you
hear about what the bot itself can't tell you: the PC off or asleep, the
scheduled task stopped, a hung run, or the session failing for hours.

1. Create a check there. Suggested settings: **Period 15 minutes** (a check runs
   every minute; the longer period lets a slow run pass) and **Grace time 45 minutes**, so an
   alert comes after about an hour without a successful check. Add Telegram / e-mail as its integration.
2. Put its ping URL in `.env` as `HEALTHCHECK_URL=https://hc-ping.com/<uuid>`
   (leave it unset to disable). Treat the URL as a secret; it is never logged.

Each run sends `/start`, then a success ping when it finishes cleanly. A failed
run only adds an entry to the check's log and does **not** reset the countdown,
so one network blip stays quiet while a persistent failure alerts after the
grace time. Pings never raise and never delay a run by more than a few seconds.

### Who can use the bot (`access.py`)

Only you. On Slack you are `SLACK_USER` (the setup finds it); anyone else in the workspace reaches the
bot as `slack:<their id>` — never the owner's number — and is dropped like any stranger. With no Telegram
id set, the Slack owner is given the number `access.SLACK_OWNER_ID`, so a Slack-only install starts (a bot
that cannot tell who you are says so through `failsafe` before it stops).

On Telegram, `ADMIN_USER_ID` in `.env` is your Telegram user id; an update is served only when it comes
from that user (`from.id`), the sender is not a bot, and the conversation is your private chat with
that same id. Everyone else — a stranger who found the bot, a group it was added to, a forwarded or
channel post — is **dropped silently**: no reply, no button answer, nothing that shows the bot exists.
You are told when an unknown id tries (the id, the username and name Telegram shows, never what was
typed): once per id per day, at most 5 a day in all. With no valid `ADMIN_USER_ID` nobody is served and
the bot refuses to start (it falls back to `TELEGRAM_CHAT_ID`, with a warning, when the line is missing).
`TELEGRAM_CHAT_ID` must be your private chat — the same number. The bot is single-user by design: there are
no roles and no other users' data.

### How the chat behaves (`telegram.py`, `bot/chat.py`)

- **One menu, always at the bottom.** A screen with buttons replaces the previous one (the old
  message is deleted — or, if Telegram will not delete it, loses its buttons). Pressing a button on
  an old screen puts the answer at the bottom and removes the old screen. Files the bot sends on
  request (the timetable) are followed by the menu again, silently. Alerts and their buttons (Join
  Meeting, Mark as Done, SMS code) are not menus and are never touched; an automatic alert that
  lands under the menu leaves it where it is until you use the bot again. Which message is the menu
  lives in `data/ui_state.json`.
- **Buttons answer at once** with the toast at the top of the chat; the same button pressed twice
  within a second is handled once. *Mark as Done* no longer waits for the portal before answering:
  after 2.5 s it says "updating…" and the outcome shows on the button (a late failure says
  "tap to retry"). Long jobs show *typing…* / *sending a document…* instead of a message.
- **Files are uploaded once.** Uploads to Telegram can be as slow as ~0.35 MB/s, so the timetable album (1.4 MB) took
  5-9 s every time. Telegram remembers a file it has received: the first upload's `file_id` is kept by the file's
  *content* (SHA-256 + size, `data/file_ids.json`) and every later send uses it — nothing is uploaded, the album
  arrives in a fraction of a second. A changed file is uploaded again; an id Telegram no longer accepts is dropped
  and the file uploaded afresh (`fileids.py`, used by `send_document` / `send_document_group`).
- **One door to Telegram.** Connections are kept alive and reused (0.28 s per call instead of 0.78 s,
  and far fewer failures), a dead pooled connection is replaced and the call repeated (never a send),
  sends to one chat are paced, a "slow down" (HTTP 429) is honoured, and every outcome is counted per
  hour in `data/telegram_stats.json` — read it to see how the connection really behaves
  (`python -c "from uninotifier import telegram; print(telegram.summary(24))"`). The long poll is 20 s
  (`BOT_POLL_TIMEOUT` in `.env` changes it); an outage is logged once when it starts and once when it ends.

### Messages on Slack instead (`slack.py`)

For a network that blocks Telegram (measured in Jordan in November 2026: the connection is cut as soon
as it names telegram.org), or a student who prefers Slack. `python -m uninotifier.setup --slack` makes
it with you: a free workspace, an app made from `docs/slack-app-manifest.json` (copied to the clipboard
for pasting; scopes `chat:write`, `files:write`, `im:write`, `im:history`, `users:read`; the Home tab,
Socket Mode, interactivity and the `app_home_opened` / `message.im` events), its Bot User OAuth Token
checked with Slack (`auth.test`), you found among the workspace's people, your private conversation
with the app opened (`conversations.open`) and greeted, and its App-Level Token checked
(`apps.connections.open`). It writes `SLACK_BOT_TOKEN`, `SLACK_CHANNEL`, `SLACK_USER`, `SLACK_APP_TOKEN`
and `NOTIFY_VIA=slack`.

With `NOTIFY_VIA=slack`, `notifier._request` — the one door every message, file and album goes
through — hands each Telegram call to `slack.deliver`, which says it in Slack's words: Telegram's
Markdown as mrkdwn (`*bold*`, `_italic_` and `` `code` `` are written the same; `[label](address)` becomes
`<address|label>`; `& < >` are escaped), the buttons that open a page as links under the message,
files with Slack's two-step upload (`files.getUploadURLExternal`, then one `files.completeUploadExternal`
that shares an album as one message; the next message waits until the files show in the conversation,
read with `conversations.history`, so a menu never lands above them). Telegram's remembered file Ids
are not used. New messages are paced to about one a second (edits are not); every call goes over one
connection kept open per thread (`slack._post`: a fresh HTTPS connection to Slack costs about a second).
A network failure, a server error or a "slow down" is tried again, a refusal is not; either way the call
counts as not delivered and is tried again on the next check, as with Telegram. The Microsoft sign-in
picture goes to Slack too. The doctor checks the app and, while messages go to Slack, a Telegram it
cannot reach is only a warning.

### The app alone (`NOTIFY_VIA=app`)

No chat at all: what the setup chooses by default. `notifier._for_app` stops every Telegram call before any network
use; a message (its text or a file's caption) is kept in the feed instead (`feed.add_message`), and the feed pushes
it to the phone. A picture alone and the later parts of a long message are not kept twice. A message the feed cannot
keep (busy or unreadable) counts as not delivered, so its sender tries again, as with a chat that cannot be reached.
The Microsoft sign-in's own messages are sent inside `notifier.private()` and never kept: the app gets the number by
its encrypted push only. A wrong-shaped `WEB_APP` or `WEB_HOST` stops a run only here; beside a chat it is a warning. The bot
runs all its jobs as usual (reminders, the watches, check-in, the timetable, the app and its pushes), but polls no
chat: its main thread only beats the heartbeat. It registers no chat commands and has no chat owner to check (only
paired devices open the app). `envcheck` needs no Telegram or Slack setting, only
`WEB_APP=true`; `bot_token()` and `chat_id()` give the stand-ins `0:app` and `app` that the senders pass along
(also on Slack alone: `0:slack` and the Slack user, so alerts reach Slack there too). The doctor checks the app
instead of a chat: its https name, paired devices, and devices with notifications (`--send` keeps a test entry).

**How a message looks** (`slack.blocks`, then the first look Slack takes, in `_layouts`). The text
is read into Block Kit: the first line `emoji *Title*` a header (`emoji *Title* • more`: the rest as
a subtitle), `*Label:* value` lines in two columns, italic lines small. Then:

1. **a card** (`notice`) — a notification that fits ALL of it into Slack's card: the title, the
   course as the subtitle, the details as the body (≤ 200 characters), "Detected" and the notes as
   small print, at most three buttons. Anything that would not fit, or a screen (it has the way back),
   is never cut down to a card;
2. **a box** (`boxed`) — Slack's container: the title on it, a line under it, everything else inside
   (at most 10 blocks: neighbouring button rows, then paragraphs, are joined until it fits);
3. **a coloured frame** (`framed`: attachments in short pieces, the colour from `tone`), then plain
   text — for a Slack that refuses the newer blocks.

Nothing is sent as attachments while a box is taken: Slack folds a tall attachment under "Show more".

**The whole bot in Slack** (`slackbot.py`). With `SLACK_APP_TOKEN` (an App-Level Token, scope
`connections:write`) and `SLACK_USER` as well, the bot opens Slack's Socket Mode — a connection from
this PC to Slack, so nothing listens to the internet — and `notifier.call_api` / `notifier.upload` hand
the bot's Telegram calls to it: `sendMessage` / `editMessage*` / `deleteMessage` become cards posted,
updated in place and deleted, each given a Telegram-like number (kept with its Slack timestamp in
`data/slack_messages.json`, shared under a lock with the scheduled check). A press arrives as Telegram's
`callback_query` carrying the button's callback data; a typed message as a message (`menu`, `tasks`,
`check` … read as the commands — Slack keeps a leading "/" for itself). Only `SLACK_USER` is the owner;
anyone else in the workspace is a stranger to `access.py`. The app's **Home** page is the bot's screen
(message number `HOME_ID`): drawn with the main menu at start and when opened empty, redrawn by
`views.publish` at every press there. The menu state for Slack is kept apart (`data/ui_state.slack.json`).

### The web app (`web/`)

A third way in, beside Telegram and Slack: the app in a browser, on the phone (added to the Home Screen) and on
the computer, in English or Arabic (right to left), light or dark (or as the device is), in Readex Pro (SIL OFL
1.1, `web/static/fonts/OFL.txt`). It is on with `WEB_APP=true` in `.env`; the bot then serves it on this PC,
`http://127.0.0.1:WEB_PORT` (8765 by default), and through the tunnel below from anywhere.

**Four places** on the phone's bar — Today, Courses, Updates, Me — and a sidebar on a wide screen that lists every
screen. On a wide screen (1280 px and more) a page's cards flow into two columns, each card whole, its title and
tabs across both; a laptop below that keeps one centred column. Moving between screens cross-fades and the bar's pill glides to its place (View Transitions, where the
browser has them and copes with them, `SMOOTH_SWAP`; never with Reduce motion). Safari's engine, and so every iPhone
browser, crashed leaving a long screen through one: there `swapScreen` draws the new screen and fades it in itself
(news on the screen you look at simply shows). Delete asks in the app's own sheet (`sheetAsk`), never the browser's
`confirm`. The change draws the new screen only once the browser has its picture of
the old one (`moveTo`, `navPending`), waits up to `ROUTE_WAIT` (300 ms) for the next screen's data so it goes straight
to it, and opens it at its top. `render()` replaces a screen only when its shape or its data objects changed
(`shapeOf`, `dataVersion`; `adopt` keeps an answer equal apart from its clock); the tab bar and an open sheet are
likewise rebuilt only when they change. A switch or choice drawn again in a new state moves from its old look, and a
move the redraw cut carries on on the same clock (`holdMoving`); a Settings switch shows the asked state at once and
goes back if the PC refuses. A tap on the screen you are on (or Today at the bare address) changes nothing (`route`
returns early); the fade's overlay lets taps through (`::view-transition { pointer-events: none }`). Hover colours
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
  ones you missed) — one save for the whole day, `attendance.record_day`, as Slack's 🎒 question records it.
  Coming up lists the tasks due later. A Today / Week switch sits on top (a new reminder is made from Reminders or
  an update); refreshing is only in Settings. After the term (`data.lectures_off`): in the finals season (Finals
  Watch on, or some marks out but not all) Today shows no lectures and no Did you attend?, with a Finals season
  banner; once every mark is out it stays so while the timetable is the one in force when the season began
  (`term_end.json`), so a next term's timetable published during the exams shows only after the last final.
- **Week**: the timetable one day at a time (a day picker, today marked), each lecture with its room or online.
  🖼️ Timetable picture opens the same files as Slack's Weekly Timetable button (`/api/timetable.png` and `.pdf`,
  `data.timetable_file`: yours in `assets/` when you keep one, else the drawn one, never one of each): the picture
  in a sheet (press and hold to save it on a phone) and Save as PDF. The picture is kept on the device and shown at
  once; the PC answers 304 to its `ETag` when it did not change (`server._file`), so a new one replaces it only then.
- **Courses**: each course of the term (the timetable's, then any other in `gpa.json`) with its next lecture, the
  one thing it needs from you (an absence limit close, or the nearest task) and its marks so far; the colour bar is
  olive when fine, amber when it needs you soon. **One course** has everything about it on one page: the next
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
  Moodle, Marks or Other. Each update has the picture of what it is (`feedLook`): a Moodle item by the kind of page its
  address names (assignment, quiz, link, video, announcement, folder, page, file), a notice of the bot by its subject
  (balance, attendance, registration, a problem). New holds what is unread: an update is read when you tap it (`markOneRead`, the ids kept on
  the device as `readUpdates`) or with Mark all read (`seenUpdates`, shown only while something is unread); opening
  Updates never marks anything. Buttons by kind: a problem of the bot (`alert`, from `failsafe` and the check's error
  alerts, `danger` in the entry) is red with its Picture only; a lecture about to start (`lecture`) has Join and
  Attendance record; notices, messages, Moodle items and marks have Picture, Open and Remind me; a reminder from a
  message or a notice is its title and the start of its first line (`feedReminderNote`, `GIST` 70 characters, cut at
  a word), never the whole text. A week written in an update as a text table is drawn as one (`weekTable`, which also
  draws Register's week grids): three days or fewer fit the card (`.fit`, the names wrap); a longer week scrolls in `.week-wrap`, whose edge is shaded
  while more of it is beside it. A title is the message's first line without its icon or a closing colon
  (`feed.split`). Pictures: `notifier._request` hands the picture a call sends (a photo,
  a file, an album's first) to the feed when it keeps the words for the app (`_for_app`, `held`); a picture sent alone
  joins the entry kept in the last `ATTACH_WINDOW` seconds. Kept in `data/feed_pictures/<entry id>.png|jpg`, only
  when the bytes are a PNG or JPEG under `PICTURE_MAX`, pruned with their entries, served at
  `GET /api/picture/<entry id>` by the entry (never a path from the request) as the type the bytes say.
  A Moodle item the check saved also has **Open file** and, when the activity has Moodle's own toggle, **Mark as
  done**. The feed keeps the file relative to the archive and the activity's id (`notify.app_extra`, checked again by
  `feed._extra`: never absolute, never climbing out); the app sees only the file's name and whether it is done.
  `GET /api/file/<entry id>` serves the file by the entry, never by a path from the request, only if it still resolves
  inside the archive (`archive.ensure_inside_archive`; above `MAX_FILE`, 25 MB, it answers 413 and the app says to
  open it on Moodle). Only a PDF or a picture is marked to show in place; anything else (a saved web page too) is
  only ever a download. The app fetches it with its session and hands it to the phone as a file to preview, share or
  save, as the timetable's PDF. `POST /api/done {"id", "done"}` sets the completion on Moodle as the chat's ✅ button does
  (`moodle.http_set_completion`, then `set_item_done`, which also updates the feed: the chat's button and the app's
  stay in step); a refusal, Moodle out of reach (502) or an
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
  `gpa.set_coursework`, as Slack's Coursework); 🏁 Finals Watch (on/off as `/finals on|off`, this term's grades as
  last read, Check my grades now through `finals_flow.run_finals_check` — one portal reading at a time).
- **What do I need?**: in one course, the final mark needed for 50…90 from your marks before the final (worked out
  on the device as you type); for a GPA, what this term's courses without a grade need for a target — this term or
  cumulative — through `gpa.plan` (a course that already lost marks gives all it can, the others make up for it).
  Nothing is saved.
- **Degree plan**: the hours left, **Plan your terms** (`data.graduation`, this term's courses counted as passed,
  by the university's rules on hours in `registration.py`: a regular term 12–18, the graduation term up to 21 and
  fewer than 12 allowed; a summer 6 or 9, 12 only when it is the last). It starts from the quickest plan without
  summer terms (No summer) or with them (Fastest); each term ahead offers only the hours it may take, says what is
  left after it, and the term where nothing is left is the graduation term. Nothing is saved; it assumes every
  course passed and offered when needed. The 🗓️ Registration Plan for the next term (a suggestion for each number of
  hours offered; the courses not open yet with their reasons — pure rules over the saved plan, `registration.py`;
  nothing is ever registered), Open the registration portal, and, folded away, everything still to take, this
  term's courses and the placement exams. **Next term** (`data._registered_next`, `degree_of(registered=)`): the
  courses Register's last look found registered on the portal (`register_look.json` rows under the course list's
  codes via `register.listed`, else matched to the plan by name in `_in_plan`; nothing new asked of the portal) show
  between this term and what is still to take, which no longer lists them, each in its group with the schedule's
  other name in brackets (`also`); a group they
  finish says so. One the plan does not have carries `choices` (plan courses still to take with its hours, none
  placed or registered, and only for a course that is not one of the plan's; first those of the department its
  code's department moved to, as the other courses you hold
  under older codes show: an order, never a guess), says *Not tied to your study plan*, and its *Which plan course?* sheet pairs it (`pair`, see Register's Names); a paired one
  says so and can be taken back, and the hours left after next term are given. A course taken now or passed is never next term, so a
  look from this term's add and drop adds nothing. A list you open or close stays so when the screen is drawn anew
  and when you come back (`keepLists`, by screen and list); opening pours it in, closing folds it away.
- **Reminders**: today's and later ones (✏️ change the words or the time — `reminders.update`, as Slack's Edit: a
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
  mark) from the portal answers the bot keeps (`portal_cache/`, the same saved copies Slack answers from) —
  nothing is read from the portal here.
- **Look up a friend** (`web/guest.py`): the guest look-up of `/guest`, in the app. Their student ID and portal
  password start one sign-in in the background (`portal.fetch_many` with their login, `keep_debug=False`, holding
  the portal lock — one portal reading at a time — /guest's pages and their home page for their timetable); when
  the portal sends them a verification code, a code field
  appears (the app looks every 2 s while it waits, up to 5 minutes). Their page is laid out as yours, in four tabs:
  **Overview** (this term's marks as published, with how many are out and the average so far; when they may
  graduate; the Target GPA calculator), **Degree** (their own study plan, as your Degree plan: hours passed, this
  term and left, when they may graduate, the Registration Plan for their next term, everything still to take, this
  term's courses, the placement exams — `data.degree_of`, `data.registration_of`), **Transcript** (the courses
  failed and not passed yet, every term) and **Meet** (Free together, below). Above the tabs: the cumulative GPA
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
  reading finish (the portal stays busy until then) and keeps nothing of it. Nothing of it goes to the chat, the
  feed, a notification or your own files.
- **Your portal code**: when your own portal sign-in (a check, Check my grades now, …) waits for the verification
  code the portal sent you, the phone gets a notification ("The portal needs your code") and the app opens a code
  sheet by itself (Today's data carries the wait: `portal_flow.code_waiting`). The code typed there goes to the
  waiting sign-in through `portal_flow.submit_code`, as a reply in the chat does; it is accepted only while a sign-in
  waits, only from a paired device, and it is never kept, logged or repeated in the chat. The sheet closes by itself
  when the code was answered in the chat or the wait ran out. A guest's sign-in never shows here.
- **Settings**: phone notifications (no check button: everything is looked at every minute), the
  same switches as Slack's Settings (Auto Check-In with its warning, Auto Mark as done), Midterm and Finals
  Watch, language, theme, motion, the paired devices, signing this device out, and **New version**.
- **New version** (Settings): what /update and ⬇️ Update Now do in the chat, through the same code. **Check**
  (`POST /api/update {"action": "look"}`, `actions.update`) runs `updates.look` and shows what is waiting: the
  NEWS.md entries this copy does not have (as plain text, as long as the chat shows them) or the visible commit
  subjects, or why it cannot look (a ZIP copy, GitHub out of reach); one look runs at a time. The version shown is
  offered (`updates.offer`) and sent back by **Update now** (`{"action": "install", "sha"}`): it installs only while
  that is still the version offered (one offered since by the daily look or the chat is refused, its news was not
  shown), through `update_flow.start` (one update at a time). Its steps are told in the chat as usual. The app then
  asks `{"action": "status"}` every few seconds: whether it is still installing or restarting
  (`update_flow.running`) and which version the bot started on (`update_flow.VERSION`). It reloads itself once
  another version runs (its own files are fetched fresh), says "Not updated" when the update ended on the old
  version (the chat says why), and stops waiting after five minutes.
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
app's own origin (no HTML form can send one). `gpa.json` is changed under `gpa.lock` (the Midterm Watch, Slack's
GPA screen and the app), `attendance.json` under `attendance.lock`.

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
  `data/web_push_key.pem`, made once; the devices `data/web_push.json`. It uses the `cryptography` package
  (PyCA). A tap opens the app on Updates. **Quiet hours** (Settings → Notifications, off until switched on,
  23:00–07:00 until changed, kept in `web_push.json`): inside them only a reminder or a Microsoft sign-in is pushed; everything else waits
  and comes as one notification ("N updates while it was quiet") when they end — a single one as itself; the window
  may cross midnight. The chat (Slack, Telegram) is not affected. **Missed while the bot was off**: the scheduled
  check keeps sending (and writing the feed) while the bot, which pushes, is stopped; when the bot is back, what it
  never pushed comes too — an entry up to `MAX_AGE` (an hour) old by itself, older ones up to `MISSED_AGE` (a day)
  together as one notification ("N updates you missed", a single one as itself). Older than that: Updates only.
  **Pause Slack notifications** (Settings → Notifications, `push.chat_paused`, kept in `web_push.json`): the bot's
  own notifications go to the app only. They are held at the one place every message leaves (`notifier.held`, in
  `_request`, `call_api` and `upload`): a new message (send methods only, never an edit) from the scheduled check
  (`monitor.py` sets `notifier.ROUTINE_PROCESS`) or from one of the bot's background clocks (its thread's name in
  `notifier.ROUTINE_THREADS`) is not sent and counts as delivered. Its words are kept in the feed right there, so
  none is lost even when its sender keeps nothing; when the sender keeps it too (the same title within
  `HELD_MERGE`, 30 seconds), the two become one entry with the sender's kind and link (`feed.add`, `held`); a held
  entry does not wake the push thread, so the sender's details are usually merged before it is pushed. A long
  message's later parts, and a file's "Description" that follows it, belong to its first. When the feed cannot keep
  it (busy, unreadable), the message goes to the chat after all. Replies to you, a /check you asked for, error alerts
  (the check's `alert_error`, failsafe's alerts and their "fixed" follow-ups), the Microsoft sign-in's own
  conversation (it may carry the number, never kept in the feed; the phone gets its own push) and edits still go to
  the chat (`notifier.always`). It holds only while the web app is on and a device gets
  notifications; it cannot be switched on before one does. While no push service answers, or quiet hours hold
  something, the push thread looks every five seconds instead of every second.
- **The Updates feed** (`feed.py`, `data/web_feed.json`): every notification the scheduled check delivered
  (`monitor/notify.deliver`, and its own messages through `alerts.send_telegram`: deadline reminders, closed
  assignments, a new course, health alerts), every Moodle message or notification the Inbox Watch forwarded, your
  reminders and lecture alerts (with the meeting link), Midterm and Finals Watch marks, the attendance question, a
  check-in's result with its link (a silent one stays silent), the open-tasks summary, Cambridge One's assignments
  and reminders, a tuition balance that changed, a timetable the portal changed, the daily news of a new version and
  a failsafe alert (never one about the feed itself) — each kept once it went out — as plain text, its leading emoji dropped, the last 200 only, https links only. Kept only while
  `WEB_APP=true`; both processes write it under a file lock; an unreadable feed reads as empty and is never
  overwritten. It is also what the push notifications will be sent from.

- **From anywhere (the tunnel).** Tailscale Funnel (free for personal use) gives this PC a fixed https name,
  `<pc>.<tailnet>.ts.net`, and relays it to `127.0.0.1:WEB_PORT`: `tailscale funnel --bg 8765` (approved once in
  the Tailscale admin page), then `WEB_HOST=<that name>` in `.env` — `setup --app` does all of it (see *The
  setup*). The original Host reaches the server, so the
  Host check and the Secure cookie work as they should. Nothing is opened on the router. The tunnel opens a dozen
  connections at once for the app's files, so the server queues 128 waiting connections (`Server.request_queue_size`;
  the base class's 5 made Windows refuse the last scripts, shown as 502 and a page stuck on its spinner).
- **Pairing a phone.** `/app` (the word `app` on Slack) sends a 📱 Open the App button with a one-time link to
  the tunnel's name; tapping it on the phone shows the Pair page.
- **Only your devices.** `python -m uninotifier.web pair` prints a one-time link (10 minutes, once): this PC's
  own address until the tunnel gives the app its https name (`WEB_HOST`), then that one, drawn above it as a QR
  code for the phone's camera (`segno`). `install.ps1` runs it at its end when the app is on. The link opens a page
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
  and a failure inside a request is logged redacted and reported, never printed raw. Every answer has a strict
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

The always-on bot has two loops that must keep turning — listening to Telegram and the
20-second clock (lecture and reminder alerts). Each stamps `data/bot_heartbeat.json`.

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
only when it did not. A check the bot started itself (`/check`) never restarts the bot.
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
retries, a browser's `net::ERR_`, a page that is no API answer, Moodle's own error object instead of an answer, a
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
you *🚨 UniNotifier needs attention* with the error and where it happened — each kind of
problem at most once per 6 hours (and again at once if it is a different problem; the
hold-back record is `data/failsafe.json`). A button that fails still answers you with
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

A scheduled check is almost all waiting for the portal and now takes about 15 s (it was 29 s). Two things were
trimmed, measured with a profiler on a real run: the **file update check** asked the portal about every archived
file on every run (32 HEAD requests, ~10 s) — now each file is asked about **once per 2 hours**, its turn fixed by
its id and spread evenly over the runs (a lecturer re-uploading a file is therefore noticed within two hours; `/check`
asks about all of them at once; `FILE_PROBE_SECONDS` in `monitor/config.py`) — and the two **healthchecks.io pings** are
sent by a background worker beside the work, in order, and the process ends only after the last one is out.

### Cloud state backup

Optional, and never in the code repository: `data/` is git-ignored. `python -m uninotifier.gitsync --init
<url of an empty PRIVATE repository>` makes `data/` a git repository of its own, whose `.gitignore` admits
only `saved_items.json`, `gpa.json` and `reminders.json` — sessions, cookies, caches and logs never leave the
PC. After each run a change is committed (`sync: update tracker state`) and pushed. With no network (or no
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
   New courses/content trigger an immediate Telegram message; tracked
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
│   ├── bot/                  the bot (Slack or Telegram): chat · views · gpa_flow · reminder_flow · portal_flow ·
│   │                         guest_flow · finals_flow · registration_flow · registration_watch_flow ·
│   │                         exams_flow · balance_flow · attendance_flow · update_flow · checks · app
│   ├── moodle.py, httpctx.py, richtext.py, media.py, activities.py, probe.py, inbox.py   reading Moodle, wording messages
│   ├── archive.py, grades.py                                           the archive and marks in files
│   ├── lectures.py, lecturelinks.py, schedule.py, reminders.py, daily.py   time-based messages (daily.py: the once-only claims)
│   ├── tasks.py              every open task: the Upcoming Tasks list and the noon digest
│   ├── checkin.py            automatic attendance check-in for the online lectures
│   ├── classtable.py         your weekly timetable, read from the portal (which days are online)
│   ├── setup.py              the first-time setup: Slack or Telegram, then a few questions; .env written and proved
│   ├── autoschedule.py       the schedule built from it and Moodle's course list, when there is no schedule.json
│   ├── timetable_image.py    the weekly timetable drawn as a picture and a PDF
│   ├── gpa.py, gpa_ui.py, gradebook.py, transcript.py, portal.py, portal_pages.py, finals.py, guest.py   grades, GPA, the portal (portal_pages: its pages read, no browser)
│   ├── updates.py            a new version of the project: the daily look, NEWS.md, Update Now
│   ├── degreeplan.py, registration.py                                  the study plan, and what to register next term
│   ├── cambridge.py                                                    Cambridge One assignments (optional)
│   ├── watchdog.py, maintenance.py, healthcheck.py, gitsync.py          keeping itself honest; state backup
│   ├── failsafe.py, heartbeat.py, selfheal.py, fileio.py   fail-loud alerts, the bot's pulse, its self-restart, crash-safe writes
│   ├── telegram.py, access.py, fileids.py                 the one door to Telegram; who may use the bot; uploaded-once files
│   ├── slack.py, slackbot.py, slackhome.py, slackfiles.py   Slack: messages and cards; the live bot (Socket Mode),
│   │                         its Home page; the timetable uploaded once and shown from Slack's copy
│   ├── exams.py, exams_watch.py                           Midterm Watch: the exams site, a mark the moment it appears
│   ├── attendance.py                                      your absences per course (asked after the day's last lecture)
│   ├── balance_watch.py, registration_watch.py            the tuition balance and the registration period, watched
│   ├── coursenames.py                                     a course known by its Moodle id when Moodle renames it
│   ├── envcheck.py, doctor.py                             the settings checked before a run; the setup check
│   ├── zuj_auth.py, mfa.py, notifier.py, paths.py                      sign-in, sending (Slack or Telegram), where files live
│   └── tools/                login_refresh · send_test_message · showcase · record_pages ·
│                             migrate_archive · tidy_archive · upload_benchmark   (python -m uninotifier.tools.<name>)
├── install.bat               the double-click installer (runs scripts/install.ps1)
├── backup_usb.bat            double-click: copies the whole project to a USB drive (runs scripts/backup_usb.ps1)
├── scripts/                  install.ps1 · backup_usb.ps1 · setup_tasks.ps1 · remove_tasks.ps1 · windows_recovery.ps1
├── tests/                    test_architecture.py (the runner) · support.py (the isolated home, guards,
│                             helpers) · test_<topic>.py, one per topic; fixtures/ (a fixed tracker and timetable);
│                             recorded/ (your real pages, kept out of Git)
├── docs/REFERENCE.md         this file (docs/ROADMAP.md: what is planned; docs/slack-app-manifest.json: the Slack app)
├── .github/                  CI (the suite + pyflakes on Python 3.11, 3.13, 3.14 and 3.15, and the installer, on Windows),
│                             CodeQL, dependency review on pull requests (actions pinned to commits),
│                             Dependabot (weekly), issue forms with a privacy promise, a pull request template
├── requirements.txt          exact package versions (requirements-dev.txt adds pyflakes, pylint and coverage)
├── SECURITY.md, CONTRIBUTING.md   reporting a vulnerability privately; the rules the tests enforce
├── DISCLAIMER.md             not official; it assists and never decides; the student's own responsibility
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

`envcheck.py` lists every `.env` variable once: who needs it (the check needs the Moodle login and
Telegram; the bot needs Telegram), what a valid value looks like, and where it comes from. Both
launchers call `envcheck.require()` first: a missing value — or one still copied from `.env.example` —
ends the run with exit code 2 and a plain list of what to fix, written to `data/logs/` and, when the
Telegram settings themselves are fine, sent to you (once per 6 hours, through `failsafe.py`). A missing
`schedule.json` is reported the same way only when the portal login is missing too — with it, the bot
reads the timetable itself (see *Class schedule*).

**The setup** (`setup.py`, `python -m uninotifier.setup`; `install.bat` runs it for a new student) fills
`.env` in as a conversation, so nobody edits a file. It first asks where the messages go — **the app** (Enter,
the default: the e-mail and password, then the phone link, then the optional portal login and check-in; it writes
`NOTIFY_VIA=app`, `WEB_APP=true` and `WEB_HOST`), **Slack** (the e-mail and password, then the Slack app made from
the manifest with you, its two tokens checked, you found in the workspace, the optional portal login and
check-in) or **Telegram**. The phone link (`converse_tunnel`, also alone as `setup --app`, beside Slack or
Telegram) does Tailscale's steps itself through `web/tunnel.py`: finds `tailscale.exe` or installs it with
`winget` (Windows asks to allow it), runs `tailscale up` when it is not signed in (a browser page; any Google,
Microsoft or GitHub account), `tailscale funnel --bg WEB_PORT` (the first time Tailscale prints a link to enable
HTTPS and Funnel, and waits), then reads the PC's name from `tailscale status --json` — only a `*.ts.net` name is
taken. Every call is an argument list with fixed programs and a numeric port. A step that cannot be done leaves
`WEB_APP=true` (the app on this PC) and says to run `setup --app` again. In Telegram's way: the university
e-mail and its password, the bot's token — checked with Telegram at once, the bot's name shown — then *who you are on Telegram*, found by
itself from the Start you press in your bot (`getUpdates`; typed by hand only when Telegram cannot be
reached or the bot already runs), the optional portal login, and whether to check you in to online
lectures. Each answer is asked again until it has the shape `envcheck` expects; a password is never
shown. The answers go into `.env` made from `.env.example` — every explanation stays — or into the
`.env` already there, which keeps everything else it holds; a value with a space, `#` or a quote is
written in single quotes. The file is then read back with the reader the program uses, and if any value
did not come back exactly (a `${...}` in a password) it is put back as it was and you are told. Last,
the file is limited to your own Windows account (`icacls`). Run it again at any time: Enter keeps what
is saved. `--offline` checks nothing over the network; `--answers file.json` takes the answers from a
file, for automated installs; `--demo` is a try-out with made-up answers — the same questions, Telegram
played by the setup itself, nothing contacted and nothing written — that ends by showing what `.env`
would hold (passwords and the token only as their length). After the doctor, `install.ps1` offers to finish — the Moodle sign-in,
the first check and the scheduled tasks — so a new student's whole installation is one double-click
and a few answers.

`python -m uninotifier.doctor` checks the whole installation — Python, `.env`, `schedule.json`, the
archive folder (written to), Chromium, the bot token and your chat (`--offline` skips Telegram, `--send`
sends a test message), the Moodle session, the state backup and the scheduled tasks — and prints one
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

1. Follow the README's *Install in 3 steps* (`.env` and `schedule.json` are yours to copy over by hand).
2. With a state backup repository: `git clone <your private backup repo> data` **before** the first run,
   so the tracker, GPA plan and reminders come back (then `python -m uninotifier.gitsync --init` to keep
   backing up). Without one, the first run simply records a fresh, silent baseline.
3. Sign in once with `python -m uninotifier.tools.login_refresh`, then run `scripts/setup_tasks.ps1`.

## Testing

```powershell
.venv\Scripts\python tests\test_architecture.py
```

runs the whole suite offline: no portal, no Telegram. The tests are one file per topic (`tests/test_portal.py`, `test_archive.py`, `test_bot_chat.py`, …); `test_architecture.py` runs every `test_*` function of each, in order, and `support.py` holds what they share. Every state file a test writes goes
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

`.env` (passwords, the bot token), `data/` (the Moodle and portal sessions, your grades, the tracker),
`schedule.json`, `assets/` and every log are git-ignored, and `test_no_personal_files_are_tracked` fails
if any of them is ever tracked; `test_no_personal_values_in_the_code` fails if your student ID or a
personal path appears in the code, the scripts or the docs. Every `.env` value is masked in logs and
alerts (`notifier.redact`). Before pushing anywhere, check that `git status` lists none of them.

## Interactive bot

`bot.py` is a separate long-polling process (the scheduled `monitor.py` is
unchanged). `/start` opens a two-line dashboard — semester, monitor status (🟢 live,
🟡 paused when the last check is over 45 min old, 🟠 last check failed) and the number of
courses — above a four-row menu:

| Row | Buttons |
|-----|---------|
| 1 | 📚 My Courses & Schedule (📋 Course List & Details · 📅 Weekly Timetable) · ⏳ Upcoming Tasks & Reminders |
| 2 | 📊 GPA & Grade Hub (🎯 Grade Needed — ⚙️ Course Adjustments inside it · 🏁 Finals Watch — 🔄 Check Grades Now and the background switch) · 📜 Academic Record & Balance (📜 Transcript · 💰 Balance · 🗓️ Registration Plan · 👤 Guest Look-up) |

There is no manual-check button: the check every minute and the status line cover it
(`/check` still works when typed — the Microsoft-verification alert relies on it).
📅 Weekly Timetable sends just the PDF and the PNG preview — your own from `assets\`, or the drawn ones.

### Upcoming Tasks & Reminders

The planner (`/tasks`) lists every open task (`tasks.py`) — assignments not submitted,
quizzes not attempted (with their opening and closing times), Cambridge One assignments
with activities left, and those without a due date — each with course, countdown and a
**🔗 Open Task** button, then your own reminders.

**An assignment is over only when it is handed in.** One whose date has passed while Moodle still
takes a submission (a due date left over from last year's copy of the course, or late work accepted)
is read on every check and stays, marked `⚠️ Overdue — Moodle still accepts it` (its own block in
the noon message). Its 24 h / 1 h reminders cannot be sent — that moment is already behind — so the
noon message is its reminder, every day. Moodle's own *done* mark does not end it: opening the page
can set that mark by itself. It leaves the list when it is handed in — or when it can no longer be:

- `🔒 Assignment Closed — Not Submitted` — Moodle stopped accepting it (told once, when it was open
  before or its date passed in the last two days);
- `🗑️ Assignment Removed` — the instructor took it out of the course while it was still to do (the
  assignment's own address answers that it does not exist; an unreachable page is never taken for that).

A quiz whose closing time has passed leaves the list.

**📋 Your Open Tasks** — every day at noon one message lists what can be worked on now,
closest first, every day until it is done; anything due within 24 hours comes first under a
loud **🚨 LAST DAY** heading. A quiz that has not opened yet is left out (its 24 h / 1 h
reminders come before it opens), and a day with nothing open gets no message. The bot sends
it on its clock; a check that runs later that day sends it if the bot could not (a claim file
in `data/daily_sent/` makes sure it goes out once). A day the PC was off is not caught up.

* **📌 Add to Reminders** sits under every notification except assignments and quizzes
  (those are tracked here by themselves): announcements, forum posts, course pages, files,
  links, syllabi, Teams lectures, attendance, re-uploaded files and edited content. A forum
  is announced itself when its own description carries an announcement (instructors write
  them straight into a forum's intro); an empty forum stays silent and only its posts are sent. Tapping it offers **🏫 Next Campus Day** (an hour before
  your first in-person class of the next campus day — Sunday to Wednesday only; Thursday to
  Saturday, weekend labs included, never count), **⏰ Before Next Lecture** (30 minutes before
  that course's next *in-person* lecture — online sessions and activity slots are ignored; an
  online-only course uses your next class on campus) or **🗓️ Custom Date & Time**.
* **➕ New Custom Reminder** (or `/remind`): type a short note, then pick a day (Today,
  Tomorrow, Next Sunday, the rest of the week) or **✏️ Type a Date** (`26/11`, `26/11/2026`, `26 Nov`; without
  a year it is the next such day) and an hour — or type a time like `18:45`.
* At the exact minute the bot sends `⏰ Reminder` with **⏰ Snooze 1 h** and **✅ Done**
  (and 🌐 Open on Moodle when it came from a post). A reminder pinned from a message
  remembers that message: it is delivered as a **reply quoting it**, and in Upcoming Tasks
  **🔗 View Original Post (n)** — n is the reminder's number in the list, renumbered as the list changes — sends a reply to it — tap the quote and Telegram jumps straight
  to the announcement and its screenshot (private chats have no message links). If that
  message was deleted, the Moodle link is offered instead. That reply is the menu itself: at the bottom of
  the chat, replacing the previous menu, with ⏳ Tasks & Reminders and 🔙 Main Menu under it. The scheduled monitor sends due reminders
  too when the bot is down; a claim file makes sure each goes out once.
* ✏️ Manage Reminders: tap a reminder to read it whole, then **✏️ Edit Text**, **🗓️ Change Date**, **🕐 Change Time**
  or **🗑️ Delete** (which asks first — a tap never deletes). State: `reminders.json` (bot), `reminder_sources.json`
  (what each 📌 refers to, written by the monitor) — both git-ignored.

`/help` answers with a link to the README: the guide is the project's page (this file and the
README), not screens in the chat. Commands are left to Telegram's own / menu.

The 📜 Transcript is ONE message — the page's screenshot with an executive summary: 🎓 Cumulative GPA
(with the portal's own rounded figure), 📌 Academic Status (the portal's "الحالة", e.g. منتظم → Regular /
Good Standing) and the degree progress:

```
📊 Degree Plan: 132 hrs
✅ Passed: 72 hrs
⏳ This Term: 15 hrs · 5 courses (1 retake)
❌ Failed, Must Retake: Data Structures (3h)
🔁 Repeated Courses: 3 (2 already retaken · 1 this term)
🏁 Remaining: 60 hrs · 45 after this term
📝 Placement Exams: all 3 exempt — nothing added to the plan
📚 Total Attempted Hours: 81 hrs
```

Those hours are not a setting: right after the transcript, the same portal session reads the
student's own study plan (`/pages/student/plan/`, "جميع خطة الطالب" — `degreeplan.py`), which lists
every requirement group of *that* student's major and plan year with its courses, each one's status
(مجتازة / قيد الدراسة / راسب / معفاة) and the group's own totals. The degree is the sum of the groups'
required hours. Remedial courses (استدراكية) are the placement exams' other side — Arabic, English
and computer skills: exempted (معفاة) when the exam was passed, a course to take *on top of* the
plan's hours when it was not. They are never part of the degree's figure, as the university counts
it, and are said on their own: `📝 Placement Exams` in the summary (`Arabic ✅ · English ⏳ · Computer
Skills ▫️ — +9 hrs on top of the plan (6 still to pass)` when some are owed, with `+6 remedial`
beside the remaining hours) and each exam with its outcome in 📚 Remaining Courses. A plan course
the portal marks exempted counts as done, as the portal's own totals have it. An elective
registered beyond what its group still needs does not lower "after this term". If the plan page
cannot be read, the summary falls back to the hours counted from the record — ⏱️ Passed Hours (with
⏳ in progress · ❌ to repeat · 🔁 retaken), 📚 Total Attempted Hours, and 🏁 Remaining Hours only when
`"degree_hours"` is set in `schedule.json`.

Two buttons sit under it, answered from the transcript as last read (no new portal request):
**✅ Courses Taken** — the semester blocks: the term in progress first (⏳), then each semester with
its average and cumulative, every course marked ✅ passed · ❌ failed · 🔁 replaced by a later retake,
with mark and hours (`transcript.py`; an Arabic course name is Unicode-isolated so it cannot reorder
the mark beside it) — and **📚 Remaining Courses** — what the plan still asks for, in the order a
student plans it: first 📋 what is still to take *after this term*, group by group (❌ a failed course
first, "must retake"; ▫️ the rest); an elective group that offers more than it requires says how many to
pick ("pick 1 course (3 hrs) from:") and lists only the choices, and only while something is still to
pick; then ⏳ this term's courses apart, each with its group; then ✅ the groups this term completes;
then, when they added hours, the placement exams in words ("did not pass the exam, so took the course
and passed it"). The summary names a failed course ("❌ Failed, Must Retake: …"). Behind it, each
reading silently re-syncs the Grade Needed base (the record before this term: every
attempted hour, failures at 35) and this term's **retakes**: a course already attempted
(same code or name) is flagged with its old recorded grade, so its new mark replaces the
old one in the weighted sum and its hours count once. A retake set by hand is left alone.

Commands: `/start`, `/help`, `/courses`, `/tasks`, `/remind`, `/schedule`, `/need`
(Grade Needed), `/gpa` (GPA & Grade Hub), `/record`
(Academic Record & Balance), `/grades`, `/transcript`, `/balance` (portal, on demand), `/register` (Registration Plan), `/update` (a new version),
`/finals`, `/midterms`, `/attendance`, `/guest`. Only you are answered (*Who can use the bot*). `/check` launches `monitor.py`, which holds `monitor.lock`, so a
manual check and the scheduled task never overlap.

Start it without a console window:
`.venv\Scripts\pythonw.exe bot.py` (the "UniNotifier_BotListener" task does it at logon).

Submitted assignments are detected from the portal's submission-status
table; they are marked `✅ Submitted` and their 24h / 1h reminders stop.

Instructor names come from each course's participants page (refreshed weekly). Courses that
don't list a teacher can be filled in by hand in `schedule.json`:
`"teachers": {"Numerical Analysis (1)": "Dr. Name"}`. `/schedule` sends
`assets/Weekly_Academic_Schedule.pdf` and `assets/Weekly_Schedule.png` together as one Telegram album. Lab slots use an optional `"kind": "Lab"` field.
