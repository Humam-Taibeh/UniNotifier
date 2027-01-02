# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Finished your lectures?** In a term's last weeks Today asks, with one notification, and "yes" stops the lecture
  reminders. The Week screen has the button too, both ways.
  The attendance question stops with them. They come back by themselves with a different
  timetable, or when the next term starts.

### Changed
- **Finals Watch is always on.** The app no longer had a switch for it, so without a finals window typed into the
  timetable no final grade was ever told. With the portal login set, grades are now read every 15 minutes all year,
  and it goes on after every mark is out, so a correction and the next term are seen. Outside the finals, a portal
  that cannot be read is mentioned only after a whole day.

### Fixed
- **The attendance question came for lectures that were not held.** It is quiet in the finals season with the alerts.
- **A break could undo what was known of the term.** A timetable is told apart by its lectures, not by the semester or
  course names Moodle shows at the moment.
- **Lecture alerts kept coming after the lectures were over.** In the finals season, and after it while the timetable
  is still that term's, Today showed no lectures but the phone was still told one was starting. No alert is sent now
  for the timetable the finals season began with; a new term's timetable still rings.
- **A late exam notice said the wrong time.** After the PC was off, "24 hours to go" could arrive two hours before
  the exam. A late notice now says what is really left, or that the time has passed.
- **A course read in the browser overwrote what was known.** When Moodle drops the connection the check reads the
  course page in the browser, which is much poorer: sections, wording and done marks were lost until the next good
  read, so an edit made in between went unannounced. Known items now stay as the last good read left them.
- **A Page that did not load could be told as edited.** It now keeps its last wording.
- **Replaced files could go unnoticed.** With checks five or more minutes apart most saved files were never asked
  whether they had changed, and checks that ran over their minute delayed others. Each is now asked every 15 minutes
  whatever the interval.

## [1.4.1] - 2027-01-02

### Fixed
- **Many exams could push every assignment off Today.** With eight or more exam reminders, Coming up showed none of the
  other things still ahead. At least three of them now stay.

## [1.4.0] - 2027-01-01

### Added
- **You are told when your phone cannot open the app.** When Tailscale stops connecting or its link to the app is
  switched off, a phone notification says so and what to do, and another when it is back. Before, the app just did not
  open.

### Fixed
- **An exam set far ahead was missing from Today.** Coming up shows eight rows and cut the rest without saying so, so
  the last exam of the season could be left out. Exams are now always on it, and it says how many more there are.

## [1.3.0] - 2026-12-31

### Changed
- **Fewer requests to the university, nothing important slower.** A task already handed in is read every 5 minutes
  instead of every check, and a mark missing for over two weeks every other check. Moodle messages now arrive within
  about a minute (was two).
- **Moodle messages could wait many minutes** when the checks ran back to back: the look for them was put off a
  whole period each time it met one. It now runs as soon as the check ends.
- **Update now offers releases only** (a tag `vX.Y.Z`), not the latest commit on `main`: unfinished work no longer
  reaches students. A release whose tag is deleted is no longer installed.
  The one-line install takes the latest release too.

### Fixed
- **An app shown in Arabic is answered in Arabic.** Why something was not done came back in English.
- A course's new name on Moodle is not missed when its file is rewritten twice within a few milliseconds.
- **An update that cannot start is taken back.** Only syntax was checked, so a version with a missing package or a
  wrong import was installed and the app went down. Every module is now loaded in a separate process first.
- **A Moodle folder is unpacked under safe names.** A file with a name Windows reserves was silently lost, and one
  very long name failed the whole folder on every check.
- **A file that will not download is no longer asked for every minute.** It is tried on the next ten checks,
  then once an hour, and you are told once. A manual check tries at once.

## [1.2.0] - 2026-12-31

### Security
- **Every installed package is pinned**, the ones the others bring with them too (`constraints.txt`).
- **Slow senders can no longer freeze the app.** A request has 20 seconds to arrive, and reading one no longer takes one
  of the places the app answers in, so senders that never finish keep nobody waiting. Before, 32 connections sending a
  byte every few seconds stopped the app for everyone.
- Wrong pairing codes no longer lock out the right one: your own link pairs even while a stranger is guessing.
- A guest's login is typed into a private form — never a chat message, never on disk, in memory only for the
  sign-in. What you type to the app is no longer written to the message map.
- The data backup adds its three files **by name**: an edited or deleted `data/.gitignore` can no longer let the
  Microsoft sign-in cookies, the portal session or the message map reach GitHub (anything else staged is taken
  out and you are told; the `.gitignore` is put back).
- ⬇️ Update Now installs exactly the version it was offered for — never a commit pushed after the message — and a
  refused update puts the old packages back too.
- The portal's menu fallback never clicks a link whose words say it does something (confirm, cancel, delete, add,
  drop, pay …): the bot only opens pages.
- The Cambridge One sign-in recorder hides logins, passwords and tokens in what it saves.
- A link address taken from a Moodle page can no longer end a message link early, relabel it or notify everyone.
- ⬇️ Update Now refuses to install code from an address without encryption (`http://`, `git://`):
  anyone on the same network could have changed it on its way. https, ssh and a folder on the PC are
  accepted, so a student who keeps a copy of their own can still update from it.
- The setup limits `.env` to your Windows account in two steps, by the account's exact security Id
  (not its name): your access is given first, and only then is everyone else's taken away, so the
  file can never end up open to nobody.
- `SECURITY.md` says what is kept, where, and who can see it.

### Added
- **Files inside assignments are downloaded**: what the instructor attaches to an assignment (the brief, a template,
  a data set) is saved in the course's Assignments folder, with its own line and *Open file* in Updates. Those of
  assignments already on Moodle are fetched once; a file added later is pushed while the assignment can still be done.
- **Short links**: a long address in an update shows as its site and opens when pressed; a phone notification shows
  the site only. Error messages no longer carry the browser's call log, and divider lines are not drawn in Updates.
- **Lecture slots in Register for me**: the time choices are the university's slots, an hour and a half each from
  8:00 to 17:00, and *Another time* opens the phone's own time picker for other timetables.
- *Mark as done by itself* also ticks new pages, labels and books, not only saved files and links. Assignments,
  quizzes, forums and other work of your own are still never ticked.
- **The installer finishes the job.** It reads your timetable while you wait (and asks for the portal password again
  if it was wrong), offers to keep the PC awake, helps switch off Tailscale's sign-out date, shows the phone's code
  until a phone really paired, and sends a test notification.
- **A UniNotifier menu**, opened by an icon on the desktop: connect a phone, check everything, change your password,
  change your settings, restart or stop, with no command to type.
- The doctor warns when the PC's clock is set to another time zone than Jordan's.
- The setup warns when Tailscale is signed in with a university account, which shares one network with every other
  student who did the same, and offers to switch to your own. The doctor warns of it too, and of a laptop that sleeps
  when its lid is closed.
- **One-line install**: `irm .../scripts/get.ps1 | iex` in PowerShell installs Git and Python when they are missing,
  downloads UniNotifier and runs the installer.
- A password the university refuses three times in a row is not tried again by itself (one try every 6 hours, or at
  once after you save a new one), so a changed or mistyped password cannot lock the account. The app says what to do.
- The doctor warns when the PC goes to sleep while plugged in, when Tailscale is signed out, and when Tailscale is
  going to sign the PC out on a date.
- **Labs between two times** in Register for me (My choices, Times): *Labs not before* and *Labs end by*. A lab that
  is a class of its own is offered only when it starts and ends inside them, and "none fits" suggests letting a lab
  go outside them. Always a must; a lab you hold can stay.
- **Weeks that drop a course the portal no longer shows** in Register for me: for each such course you hold, the best
  week that replaces it, marked *Drops for good* and warned about before the yes. The run drops it only when every
  section it adds can be had.
- **Try now after a missed Microsoft sign-in**: Today shows a banner while the scheduled check cannot get past
  Microsoft's verification and nothing waits for you, with a button that starts a manual check (always allowed,
  day or night). `web/data.signin_missed`.
- **Forum attachments are saved** in their course's folder (`archive.save_attachment`: named safely, inside the
  archive, the same bytes never twice) with a line of their own in Updates that opens the file. A sign-in page
  answered instead of a file is not kept as one.
- **A midterm mark taken off is told**: a mark the exams site showed and now shows as "-" again (or no longer lists in a course's grade table) went in silence: the calculator lost it unsaid. Midterm Watch now says *Midterm Mark Removed* once, with what it was; the calculator stops using it (a mark you typed yourself stays), and one that comes back is posted again. An exam renamed, a grade the site cannot give for a moment ("Error" while it recalculates) and a page that did not load right take nothing away; such a page is read again at the next look. With the watch off the site is read only by Check Now, so a mark taken off is noticed there. Midterm Watch also says how often it really looks (every minute, not every 2 minutes).
- **Self-heal can be paused**: a bot stopped on purpose for maintenance was restarted by the next checks and you were told it had stopped responding. `python -m uninotifier.selfheal pause [minutes]` leaves it alone and quiet for 30 minutes unless asked otherwise (two hours at most); the pause ends by itself, with `resume`, or when the bot starts again.
- **Next term on the Degree plan**: the courses you registered on the portal for next term (as Register last read them; nothing new is asked of the portal) show under This term, with the hours left after next term and the groups they finish, and leave the courses still to take. They change when your registration does.
- **Quizzes for every course, each opening on Moodle**: quizzes from the lecture can be typed for any course (part of participation), not only one without a midterm; a course lists every quiz it has on e-learning, marked or not, and a tap opens it.
- **The course list adds the parts up**: without the site's coursework, a course shows every part known so far together (midterm 28/30 and a quiz 2/5 read 30/35).
- **E-learning quizzes on the course page**: the quiz marks the check already reads from each quiz's page (nothing new is asked of Moodle) show under Marks so far and count in the course's parts. One with the same mark as a quiz you typed asks "same quiz?" and is not counted until you answer: Same counts it once, Different counts both.
- **No breaks, on Register's choices**: the longest wait between classes can be none: each class of a day starts when the one before ends (the university's times touch). As a wish a week with a break says so; made a must, a course that would leave a break stays out, and when nothing fits, letting breaks back in is suggested. Zero is kept as a choice everywhere, never read as "let the app choose".
- **What I did, on Register's Schedule**: every step of the helper as one line, newest first: when you switched it on, registration closed or the portal not answering, a schedule registered (with what it registered), waiting for your yes, finished, stopped by you, out of time, or stopped by a failure (in red). The same state twice is one line, the last 40 are kept (`data/register_history.json`), notes pass the log's redaction, and a rehearsal never writes it.
- **What must hold, on Register's choices**: days you never come, times kept free (online classes too), your earliest and latest times, days or longest wait made firm (never broken by a new section; a section you hold stays until you change it; a lab you do not go to breaks none), and two wishes: the longest wait between classes and teachers to avoid (named when a week breaks them). A live line under the choices says how many weeks fit them with the seats of the last look, or how many come close; it reads only that look and saves nothing.
- **Edit my week on Register**: the week you are building as a grid in Schedule. Tap a class to move it to another of its sections (each saying what it clashes with or breaks) or drop it; tap a free time to see every section that meets exactly then, open ones first. Each step builds on the last into one option with every change listed, Undo all goes back to the week you hold, and nothing reaches the portal until that option is registered after its sheet. A course you drop with nothing new at its time leaves as soon as you say yes (the watch excludes it); one that leaves because a new section takes its time stays until that seat is yours. A step under the portal's least hours is kept but cannot be registered until a course is added.
- **The README shows the app in iPhone frames**: 12:00, full signal, battery 100 and the Dynamic Island, drawn by `tools/readme_shots.py` on invented data: the main screens, a row for Register for me (courses, one course's sections, Edit my week, choices) and a row for Updates, the degree plan, Grades and Attendance. The old chat pictures are gone: the app is what students use.
- **More explanations**: an "i" next to the GPA, this term's marks, a course's marks, the absences and the record's terms says in plain words how each figure is worked out.
- **A course's marks part by part**: the coursework from the site, the midterm (or, for a course you mark as having no midterm, the quizzes you type: a name, the mark, what it is out of), participation as the rest of the coursework, and the final exam as the course mark less the coursework once results are out. When your own parts add up to more than the site's coursework the page says so; the site's figure is the one used. An "i" next to Marks so far explains it.
- **Attendance lecture by lecture and week by week**: under Absences, each course opens to a table of its lectures since the bot started asking (date, day, present, absent or not answered), and each week (Sunday first, the newest open) lists its days with every course marked. A (?) says where the answers come from.
- **Updates keep the picture a message came with**: with the app alone there is no chat to show the screenshot an alert, a notice or Moodle looking different was sent with, so the feed keeps it beside the entry (a picture sent right after its message joins it) and a Picture button opens it. Only real PNG or JPEG pictures under 8 MB are kept, a picture goes when its entry leaves the feed, and it is served to paired devices only, by the entry's id.
- **Me shows your name and photo**: from the Moodle dashboard the check already reads at its start (nothing new is asked of Moodle); the photo is downloaded only when its address changes, only from Moodle's own site, only when it is a picture under 2 MB, and served to paired devices only. Without a photo, your initials stand in.
- **Today says when the term is finished**: once every final mark is published, a card on Today says so and leads to the marks; the next term shows as soon as the portal has it.
- **Register for me no longer offers courses that have nothing to register**: after a full read, graduation project, field training, project method and military science without any section are listed under *Can't take* with a reason, not among the available courses.
- **Every average also shows its out-of-4 value**: the 100-point figure stays as it is, and a small line under it says the same on the 4-point scale (the figure divided by 25), on Me, Courses, the target result, the transcript's terms and a guest's page.
- **Registration banner on Today**, only while registration is open (the watch looked within ten minutes and saw it open); it leads to Register for me and disappears when registration closes.
- **Register for me: the portal's courses, with every section.** After a check, a list shows each course the portal
  lists for you; open one to see its sections: instructor, days and times, room and seats left (*Open*, *Full*,
  *Closed*, or *You have it*). *Read every course* opens each course you may take once (a few minutes, paced, read
  only) so all of them can be shown. A course the portal does not allow shows the portal's own reason.
- **Choose a section yourself.** *Choose* on a section makes it an option (checked for the seat, clashes with what you
  hold, and the portal's hour limit). A full or closed section can be *watched*: the app swaps to it if a seat opens.
  Nothing changes on the portal until you register that option, and it needs the switch on as before.
- A week drawn as a table keeps whole words in its cells and scrolls sideways instead of breaking them.
- **A friend's fees** show first in Look up a friend, tab Registration (nothing due, an amount due, or in credit),
  read from the financial page already read for their record.
- **Settings: Register for me** switch. Off, nothing watches the portal and a run that is going on stops; it is also what
  *Start watching* turns on. Watching only ever runs between pressing Start and its end time (8 hours to 1 week), and
  ends by itself when done.
- **Register for me, in the app** (Me), one question at a time: your courses (or let the app choose), the days you like and
  skip, the earliest and latest time, and what to do when nothing fits exactly. *Check the portal now* only reads and
  shows the schedules with what each drops, adds and gives up (and what to let go of when nothing fits); *Register this
  one* pins exactly those sections. A schedule that gives up something you asked for waits for your yes in the app
  (`ask_first`). The helper can be played against a made-up portal in nine situations (tests). `web/register.py`, `regsim.py`.
- **A friend's registration, read only** (Look up a friend, tab Registration): what they hold now and the schedules their
  open courses would allow, through a guest driver that can never add, drop or confirm anything.
- **Registration helper** (opt-in: `AUTO_REGISTER=true` in `.env` and `"armed": true` in `data/register_goal.json`, both off
  by default). From a goal (wanted courses best first, hours, earliest and latest time, most days on campus, days to
  avoid) it reads the registration page, chooses the best schedule from the sections open right now
  (`regplanner`: no clash, hours within the page's maximum, preferences relaxed as little as possible and named),
  makes the changes, checks the staged schedule is the plan, confirms it and reads it back. It waits for registration to
  open in one browser, keeps looking while a wanted section is closed and swaps when it opens (`"mode": "improve"`),
  replaces a course that cannot be had by another the portal allows, and learns a course the portal shows under
  another name. `python -m uninotifier.tools.register plan` shows the options without changing anything.
- Phone notifications leave a record: one `bot.log` line each (`Push: "<title>" delivered to N device(s)`), and
  one that no device took is a warning told to the owner once, with how to pair again (`push._record`).
- **The app alone**: no chat bot to make. Every message the bot and the check send is kept for the app and pushed
  to the phone (never the sign-in's number), alerts and the settings check need no chat, and the doctor checks the
  app instead (its https name, paired devices, notifications).
- The app's way through the setup asks four things and sets up Tailscale itself: installed with winget, signed in,
  its Funnel opened, and the PC's https name written to `WEB_HOST` (`web/tunnel.py`). `setup --app` runs that part
  again.
- `python -m uninotifier.web pair` draws the pairing link as a QR code for the phone's camera (new dependency:
  `segno`, pure Python, none of its own), and the installer pairs the phone at its end when the app is on.
- Web app: on the Arabic app, Updates entries are titled in Arabic when the bot's heading is one of its fixed ones
  (`TITLES_AR`; what follows a colon stays as it is), and the transcript's term names read in Arabic too.
- Web app: each opening tells the PC how long its parts took (page, app.js, first screen, fresh data), and
  `bot.log` says so, numbers only (`POST /api/timing`): a slow opening on the phone is read, not guessed.
- Web app: it behaves like an app, not a web page — no pinch or double-tap zoom (the iPhone's gesture events are
  stopped too), no sideways rubber band, no selection or long-press menu on its own words, upright and standalone.
- Web app: a Settings switch to keep the bot's own notifications in the app only (error alerts still reached the
  chat). Phone notifications go out within a second, at once for what the bot itself sends (`push.wake`).
- Web app: the phone's tab bar has a **liquid glass lens** — it flows between tabs, lifts under your finger, follows
  a drag across the bar and opens the tab where you let go (`placeLens`, `lensDown`, `lensFollow`, `lensUp`).
- Web app: **New version** in Settings — look for a new version and install it, as /update and Update Now in the
  chat (`/api/update`, `actions.update`); the app reloads itself once the bot is back on it.
- Web app: **lecture files and Mark as done in Updates**. A file the check saved opens from its card
  (`/api/file/<entry id>`: found by the feed entry, inside the archive only; a PDF or picture in place, the rest
  downloads), and Mark as done goes to Moodle as the chat's button does (`/api/done`, `feed.set_done`).
- Web app: **answer a Microsoft sign-in in the app**. The phone is told at once with the number to type (an encrypted
  push, never kept), and a sheet lets you ask for a text message and type the code (`/api/signin`, `mfa.waiting`,
  `mfa.submit_code`, `mfa.ask_for_sms`). The sign-in is no longer kept in the feed.
- **Phone notifications now carry everything the chat is told**, not only Moodle: reminders and lecture alerts
  (with the meeting link), deadline reminders, Midterm and Finals marks, the attendance question, check-in results,
  the open-tasks summary and alerts that something broke. Reminders come through quiet hours; marks and reminders
  are pushed as urgent.
  The phone tests moved to `tests/test_phone.py`.
- Web app: **Devices** in Settings — this device marked, each device by what it is (iPhone, Home Screen app,
  Windows · Edge…) or a name you give it, a bell on those that get notifications; **sign another device out for
  good** (two taps): its session is deleted and its phone notifications stop with it (`POST /api/devices`,
  `auth.forget`, `auth.rename`, `push.forget_session`; subscriptions now carry their device's public id).
- Web app: the phone's tab bar is a **floating glass capsule** that shrinks to its icons while you scroll down.
  Update cards are calmer (a quiet Open link, Remind me as an icon); shorter texts in Settings.
- Web app: **your portal verification code** can be typed in the app — a notification tells the phone, a sheet
  opens by itself, the code goes to the waiting sign-in (`/api/portal-code`, `portal_flow.submit_code`); accepted only
  while your sign-in waits, never kept or logged.
- **Plan your terms** on the Degree plan (yours and a friend's): split the hours left over the terms ahead, by the
  university's rules (a regular term 12–18, the graduation term up to 21; a summer 6 or 9, 12 only when it is the
  last); No summer and Fastest to start from. It replaces "Expected to graduate at this term's pace", which was wrong
  for a last term (19 hours left graduates next term, in 21 hours). A summer term now takes 6 or 9 hours
  (`registration.SUMMER_HOURS`), the university's rule.
- Free together counts only time on campus together; a day off (Thursday) is no longer offered; when there is no
  gap, the short wait between one person's last lecture and the other's first.
- Web app on a wide screen: two columns of cards from 1280 px; one centred column on a laptop.
- Web app: **quiet hours** for phone notifications (Settings, off by default): only reminders come in them; the
  rest comes as one notification when they end.
- Web app: the timetable picture on Week (🖼️), the weekly timetable's files, with Save as PDF.
- Web app: a reminder can be changed (✏️ on Reminders: its words and its time, through `reminders.update`).
- **A friend's page is laid out as yours**: Overview (this term's marks, when they may graduate, a target GPA),
  Degree (their study plan: passed, this term, left, the Registration Plan for their next term, everything still to
  take), Transcript and Meet. The degree and registration screens are now built for any plan (`data.degree_of`,
  `data.registration_of`).
- **Expected to graduate** (`data.graduation`) on the Degree plan, yours and a friend's: the last term at this
  term's pace, and sooner with summer terms when that helps.
- **Free together** (`freetime.py`), in Look up a friend: their timetable (read from their portal home page in the
  same sign-in) beside yours — the best time to meet (between lectures when you are both on campus, else a day
  off for both) with Remind me, the week as three lanes (you, them, free together), the days you are both on
  campus or both off, and the courses you both take (same section or not, when known).
- Web app: moving between screens cross-fades and the bar's pill glides (View Transitions; off with Reduce
  motion); a guest's new step comes in with the screen's entrance. The browser check runs two of its rounds with
  motion on and fails on any console error.
- **Look up a friend in the web app** (`web/guest.py`, `/api/guest`): `/guest` on the phone — their student ID and
  password, the verification code the portal sends them, then their GPA, passed hours, status and major, the
  Target GPA calculator, the courses failed and not passed yet, and every term. One portal reading at a time; the
  password is kept nowhere; the record lives in memory only and is forgotten 15 minutes after it was read or at
  sign-out. The transcript's terms are built once for your record and a guest's (`data.terms_of`); the term in
  progress now says so on Transcript & balance instead of showing an empty average.
- **The web app, redesigned** around four places — Today, Courses, Updates, Me — in an olive look (light and dark,
  Readex Pro, a new icon). Today is the day as a rail with the next lecture as a card (with Join when the bot has
  saved its meeting link), *Did you attend today?*
  (All / Missed some / None, one save for the whole day) and what is coming up; Week shows one day at a time.
  Each course has its own page (next lecture, absences with one more / one fewer, marks and the best it can still
  reach, its tasks with Remind me, the updates that name it). Updates are grouped New / Today / Earlier with a
  count on the bar. Me leads to Grades (marks as bars, typing your marks before the final, Finals Watch), What do
  I need? (the final mark needed in one course; what a target GPA needs, through `gpa.plan`), the Degree plan,
  Reminders (a sheet with quick times), Attendance (record a whole day of the last 14), Transcript & balance
  (from the portal answers the bot keeps) and Settings. New server data: `/api/courses`, `/api/grades`,
  `/api/record`; actions `/api/attend-day`, `/api/marks`, `/api/gpa-plan`. Nothing new is read from the
  university. Phone notifications now open Updates.
- **Web app, first part** (`web/`): UniNotifier in the browser, on the phone (Add to Home Screen) and the
  computer, English or Arabic (right to left), light or dark. Today shows the next lecture, the open tasks and the
  GPA; Inbox, what the bot told you lately; Degree, the plan from the last transcript, laid out as Remaining
  Courses; Settings, with Check now and the switches (Auto Check-In, Auto Mark as done, Midterm Watch) through the
  bot's own code.
  Tasks & reminders: every open task; add, snooze and delete reminders in the bot's own store. Reminder changes are
  serialised, so two at once cannot lose one.
  Week & absences: the timetable and each course's absences, one more or fewer; attendance changes are serialised
  the same way.
  Finals Watch on the Grades screen and the Registration Plan on Degree.
  A one-time link opens the app on the phone; with a Tailscale Funnel name in `WEB_HOST` it opens from anywhere.
  Phone notifications (Web Push): every message, on the phone even with the app closed — encrypted for the device,
  signed with this PC's key, sent only to the known push services. New package: `cryptography` (PyCA). Only devices
  paired with a one-time link (`python -m uninotifier.web pair`) get in; no request to the university.
- **Moodle Inbox Watch** (`inbox.py`): private and group messages on Moodle and the bell's notifications are
  forwarded to the chat within 2 minutes, with an *Open on Moodle* button. The reads ride on the 2-minute probe's
  request (no new polling); forum-post notifications (already told), your own replies and notifications already
  read are skipped; nothing from before the first look is sent; nothing is marked as read on Moodle.
- **Midterm Watch** (`/midterms`): with the portal login, the exams site (`exams.zuj.edu.jo`, the same sign-in) is
  read every 2 minutes and each midterm mark is told as it appears or changes — with a picture, out of 100 and the
  best mark the course can still reach; marks can be typed by hand; a summary screen; on and off.
- **Absences, counted** (`/attendance`): after the day's last lecture the bot asks whether you went (again at 10 PM),
  counts per course (5 allowed; blended and once-a-week courses 2; limits settable per course) and warns before a
  course's limit; earlier absences can be entered.
- **Balance and registration watches**: told when the tuition balance changes, and once when course registration
  opens on the portal; a Register button reads the registration page.
- A pinned announcement keeps its whole wording and its picture; 🖼️ Show Original brings it back.
- `tools.resend_post` sends a forum discussion's notification again.
- `AUTO_MARK_DONE` in `.env`: ticking *Mark as done* on Moodle by itself for saved files is now a choice.
- `PRIVACY.md`: what is kept and why, for how long, how to delete it all, and other people's data
  (`/guest`, Moodle posts); `SECURITY.md` points to it instead of repeating it.
- `DISCLAIMER.md` (and a Disclaimer section in the README): unofficial; it assists and never decides; your
  attendance is your instructor's; your account, your responsibility.
- A `commit-msg` hook (`core.hooksPath .githooks`): a commit names only the person who makes it.
- ⚙️ **Settings**: Auto Check-In and Auto Mark as Done on or off (written to `.env`, seen at once), and 🆕 Check
  for Updates. `AUTO_CHECK_IN` in `.env` now wins over a `schedule.json`'s `auto_check_in` (an empty value still
  leaves it to `schedule.json`).
- **No `schedule.json` is needed any more.** With the portal login in `.env`, the bot reads the weekly
  timetable from the registration portal for every student (not only with automatic check-in on) and
  builds its own schedule from it and Moodle's course list, joined by the course code
  (`autoschedule.py`, `data/schedule.auto.json`): the course names, sections, rooms, modes, the
  semester and the credit hours. A `schedule.json` written by hand still wins.
- **The weekly timetable is drawn by the bot** (`timetable_image.py`): a picture and a one-page PDF
  made from the schedule in force — a column per day, a row per time, a card per class, breaks, the
  courses and credit hours in the header. 📅 Weekly Timetable sends them when `assets\` holds no
  timetable of your own, and the *Timetable read from the portal* message carries the picture. A
  `logo.png` of your own in `assets\` appears in its header; the project ships no logo.
- **A setup that asks instead of a file to edit** (`python -m uninotifier.setup`, run by `install.bat`): short
  questions in the console — the university e-mail and password, the optional portal login and automatic
  check-in. It writes `.env` itself, keeps every explanation and everything an existing `.env` holds, proves that
  every value reads back exactly, and limits the file to your Windows account. The installer no longer opens
  Notepad or writes a `schedule.json`, and after the doctor it offers to finish: the Moodle sign-in, the first
  check and the scheduled tasks.
- 🤖 Auto Check-In — Your Online Courses: one message, once the attendance pages are read, with every
  online course and whether the check-in can work for it (✅, or ⚠️/⏳ with the reason: no attendance
  activity, no online session, no session listed yet) and a button to each attendance page. Sent
  again only when a course's state changes.
- `python -m uninotifier.setup --demo`: the setup tried with made-up answers — nothing contacted,
  nothing written; it shows what `.env` would hold.
- `AUTO_CHECK_IN=true` in `.env` switches automatic attendance check-in on — the place for it when
  there is no `schedule.json`. A `schedule.json` that sets `auto_check_in` is still obeyed.
- The portal's timetable keeps every day it lists: a Saturday lab is shown in the timetable (the
  check-in still counts Sunday to Wednesday only).
- Manage Reminders: a reminder opens to its full text with Edit Text, Change Date, Change Time and Delete
  (Delete asks first). The day picker has ✏️ Type a Date, because the buttons reach only the coming week.
- 🔒 Assignment Closed — Not Submitted and 🗑️ Assignment Removed: told once when an assignment you
  have not handed in stops accepting work, or is taken out of the course.
- 🎓 Class Ended — Cambridge One: when the class has not opened for two days while the account still
  signs in (or Cambridge answers that there is no such class), the watch stops by itself and says so
  once — no more sign-ins or *sign in again* alerts after the course is over. `--login` turns it back on.

### Changed
- The doctor says when `WEB_PORT` is not a port number; the USB backup says when its copy is on the same disk as the
  project, and that it holds your passwords.
- **The tuition balance is read every 30 minutes** instead of every minute: it changes rarely, and each look
  opens a browser and reads the university's site.
- **Quicker screens**: a new screen is there the moment you tap, instead of after the old one has faded out, and the
  tab bar, lists and sheets move faster.
- **Calmer motion on a phone**: changing screens no longer slides the whole app in from the side; the new screen fades
  in where it stands, the same on every phone. A screen's first showing fades in as a whole, instead of its cards
  rising one after another.
- **A reminder made from an update holds all of it**, not the first 70 characters, and the Reminders screen opens
  the whole note with *Read more*.
- **Updates, Marks starts with every mark**, course by course: the midterm, each marked quiz and assignment.
- An instructor's feedback is under *Marks*, and Moodle's own notifications (a submission received) under *Moodle*
  instead of *Other*. Messages and notifications no longer say when Moodle sent them.
- **Messages are words, not emojis**: every notification, alert and screen says what it is, the item's name, its course
  and then its facts (*Due Thu …*, *Opens …*); the app's own icons mark the kind. Instructors' own words are left as
  written, and messages already in Updates are shown the same way.
- The message about a new version of a file is a few facts: the new file, where it was saved, where the previous one
  is kept and how long after it changed.
- **A new look on a computer**: a sidebar in the theme's colours that never moves, its screens in three groups with your photo
  and Settings at the bottom; every screen starts at one edge in the middle of the window; courses are a card each;
  the switches that repeated the sidebar are gone.
- **New motion on a computer**: the new screen is there at once and settles into place, its title and everything under
  it together; a day, a filter or a tab eases in the same way; cards lift under the pointer and boxes open over a
  softened page. Cards no longer rise one by one, and nothing moves with *Reduce motion*.
- **One door for every message**: `notifier.send_message(text, picture)` keeps each message for the app, with its
  picture beside it (a screenshot is taken only for a message that is kept); the sender's `feed.record` adds its
  kind and link, and the two become one entry that wakes the phone.
- **Read from the portal reads your timetable too** (`classtable.update(force=True)`, after a good read only), as
  the way to tell the bot that your courses changed.
- **The setup asks four questions** — the university e-mail and its password, the phone link, the portal login —
  and always sets up the app.
- **A check-in that never opened** is kept in Updates without a phone notification (a silent feed entry).
- **Portal answers kept by an older version still load**, without the chat text they carried.
- **Docs describe the app only**: the README, the reference, the privacy notice, the disclaimer, the security
  policy and the news. The README and the disclaimer now also say that Register for me registers only when it is
  switched on, and only the week you said yes to.
- **The bot's pulse follows the app**: the main loop beats only while the app's server runs, so a server that
  stopped (its port taken, a crash) is noticed and self-heal restarts the bot — the app is the one way in now.
- **A page too tall for one picture** says so in its message: the app shows its start, and Open shows all of it.
- **Register: one list to pick a week from, one button**: Schedule drew a whole card per week, each with four totals, a Now / New / Changes switch, an (i) and its own button at the bottom (*Register this one*, *Watch and swap*, or a dead *Nothing to register*), so a few weeks made a long page of buttons. The weeks are now one list (`94-register-schedule.js`): a row per week, whose head opens it, with its name, how many changes, the new week in a line (hours, days on campus, first to last lecture) and what to know before picking it (*Waits for a seat*, *Breaks a rule*, *Add a course first*). Only the week picked opens, with what it does to your totals (only those that change: *Days on campus 2 → 1*), the week as Now / New / Changes, each change in words and the rules it keeps or breaks; one bar at the foot of the screen names it and registers it, through the same confirm sheet. A week that changes nothing or is short of hours has no button at all. The week you build is picked by itself and the bar shows it at once, so *Review the changes* is gone from Schedule; *Edit my week* folds to one row and opens by itself at each step of building a week, and keeps only *Undo all*; Courses keeps its new week, *Undo* and *Review* in a bar at the foot as well; a section's *Swap*, *Choose* or *Watch* sits beside its time instead of a full-width row; the registration card is one line with a *Portal page* button that opens the portal's picture. Opening a week pours it in and folds the one before; with less motion it simply opens. A message after a choice rises above the bar instead of covering its button.
- **Clear marks also clears the quizzes you typed** (the e-learning site's stay).
- **Register's Courses tab is redesigned**: your totals read back from the portal (hours, courses confirmed, days you come, a lab day not counted), filters (All, Mine, Open, Full), Your courses (the section you hold, confirmed or not, how many other sections are open), You can take (open or full; how many sections are open, whether one fits your week or which clashes, + Lab, and Watch on a course whose every section is full, which picks the section that fits best), and Can't take with the reason. A course opens to a card per section: its days as boxes (on campus, online, blended), the time, the seats, a clash or a broken rule, and one action (Choose, Swap to, Watch, Watch for it to open); Fits my week hides the rest. Arabic day names are whole words and times read left to right.
- **Each section on Register says what it would do to your week**: the course you hold it clashes with, a rule of yours it would break that your week keeps, and whether it is a lab (worked out from the last look, nothing asked of the portal).
- **A list of course names is never half English, half Arabic**: the transcript, the degree plan, the failed-courses note and a friend's record show English names on the English app only when every course of that list has one; otherwise the whole list is in Arabic.
- **Today stops the lectures for the finals**: in the finals season Today shows no lectures and no attendance question, with a Finals season banner; when every final mark is out it keeps them off while the timetable is still that term's, and a next term's timetable published during the exams shows only after the last final.
- **An update is read when you tap it**: opening Updates (or starting the app on it) no longer marks everything read; unread updates are tinted with a dot, and Mark all read appears only while something is unread.
- **Each kind of update has its own buttons**: a problem of the bot is red with its picture and no reminder; a lecture about to start offers Join and Attendance record; notices, messages and Moodle items keep picture, link and reminder. Today has no + reminder button any more (Reminders has it).
- **GPA on Me reads in two lines**, like its neighbour: the number, then "GPA · ≈ 3.10 / 4" (the out-of-4 figure reads left to right on the Arabic app too).
- **A postponed term says Postponed** in the transcript instead of repeating the term before's GPA.
- **Register names courses in the app's language and puts your choices next**: on the English app a course shows its English name wherever one is known (by its portal code: the courses Moodle or your timetable know), in the course list, the week, the changes and the clash and confirm sheets; a course with only its Arabic name reads right to left. The course list shows your courses first, then the ones in your choices (marked Your choice), then the rest.
- **Register asks before it starts, and a clash is a question**: choosing a section that clashes with a course you hold offers to move that course to one of its open sections that fits, to drop it, or to cancel, instead of refusing. *Register this one* and *Watch and swap* open a sheet with every change, what happens to a full seat (checked every 30 seconds, taken at once, your week kept until then) and how long to watch, with Yes or Cancel. A watch on a full section never drops a course before the new seat is yours: the hours of the week you hold stay allowed while it waits.
- **Register compares the week you hold with the new one**: each option shows hours, days on campus and first and last lecture now and after, the week as Now, New or Changes (a new class filled with what was there before, a class that leaves struck through), and each change in words, a section swap as one change from and to (it used to read as an add). A week identical to yours says Same as now and has nothing to press. Time ranges read left to right in Arabic too, and the totals and the week fit a phone.
- **The registration page no longer shows the portal's picture on the page**: it says whether registration is open and when it was last checked, and a Show the portal's page button opens the picture only when you ask.
- **Register shows what the minute watch saw, with nothing to press**: the Check the portal button and the Open the registration portal button are gone; the page says whether registration is open, when the portal was last read, and shows the registration page as the last look saw it. The three tabs stay at the top, the switched-off pill is hidden, and when registration is open the courses are read once by themselves as the page opens. The Degree plan no longer repeats next term (Register has it) and shows this term first, counted as passed.
- **The web app is lighter and tighter after an independent review**: the bot's state files (saved items, transcript, feed) are parsed again only when they changed, wrong pairing codes are turned away after ten in a minute, at most 32 requests are handled at once, scripts and styles are always checked with the server (a new build never meets old scripts), and a phone notification never follows a redirect.
- **Courses on a wide screen**: the Courses / Marks / Absences switch is a compact switch, and the courses are laid in two columns.
- **The web app's stylesheet is split into seven parts** (tokens, frame, page, Today and Courses, Me, sheets and motion, Register), kept in order and sent as the same one `app.css`; nothing changes for a student.
- **The web app's script is split into twelve small files** (strings, routes, core, data, sheets, Today, Courses, Me, a friend's record, Settings, Register, the frame), loaded in order; nothing changes for a student, and the page, the worker and the server list the same files.
- **One portal button, no Check now**: Settings no longer has a Check now button (Moodle and the portal are looked at every minute by themselves), and Register for me has a single Check the portal now button that always reads every course; Read every course is gone.
- **Courses, Marks and Absences are one place**: a switch at the top of each, and the Courses tab stays lit on all three.
  Reminders belong to Today (its *Coming up* list). **Me** is the person: GPA and hours, then Academic (degree plan,
  transcript and balance), then Tools (register, look up a friend), then Settings, once.
- **Everything is checked every minute.** The Moodle check (assignments, files, marks, new courses), the exams site,
  the tuition balance and the registration page are each looked at once a minute, all year, with no switch to press.
  After a look that fails (portal down, a code asked) the next ones wait five minutes, then the minute rhythm
  resumes; alerts for a problem that lasts still come after about the same wait as before. Run
  `scripts\setup_tasks.ps1` once to make the scheduled check run every minute. Files already saved are asked about
  again every 15 minutes instead of every 2 hours. Finals Watch keeps its own 15 minutes.
- **Time left on every task and reminder.** Exact: days and hours from a day on (2 d 5 h), hours and minutes under a day
  (5 h 20 min), minutes under an hour. Reminders show it too, with their day and time beside the note.
- The English "Registration is open now" tag on Register for me is gone.
- **Register for me is one page with three tabs** (*Courses*, *Schedule*, *Choices*) instead of six steps. Every
  question is on the *Choices* page and can be changed and saved from there, no walking back. *Courses* lists the
  portal's courses and sections; *Schedule* shows the options (yours first) and the watch/register buttons.
- **Course page**: the instructor's name sits under the title; the details card is gone. The timetable picture button
  is on Today as well as Week, and the plus button no longer shows on Courses. Moving between Today and Week (and every
  other screen) uses one smooth slide, with the other screens' data fetched early so nothing waits.
- **Allowed absences can be changed** per course (*Change allowed absences*), for an instructor who allows more or
  fewer; *Use the usual number* goes back to the rule's.
- **A final mark typed by hand can be removed** (*Remove* beside it); the portal's own mark is never touched.
- **Courses: a barred course is red.** Over the absence limit now shows a red bar, a red note and a *Barred* tag
  (amber stays for "none left"). A course page lists everything about the course in one card: instructor, section,
  credit hours and each lecture's day, time and place.
- **Marks: only what is real is shown as the mark.** A final mark typed by hand no longer hides the midterm or the
  coursework in the Courses list; it shows after them, labelled *typed by you*.
- **Today lists every reminder to come** with the tasks under *Coming up*, not only today's.
- **Open file hands the file to the phone from the tap itself** (share sheet, else a download) and changes only its own
  label meanwhile; it no longer redraws the page. If the phone wants a fresh tap, the button says *Tap to open*.
- **A sheet no longer opens the keyboard by itself** (Edit marks and the others).
- **Screens slide in from the side they belong to** (deeper and later tabs from the end side, back from the start side;
  mirrored in Arabic) instead of a plain fade.
- The explaining lines under the Courses list, Updates, Attendance, the grade calculator and the week are gone.
- **Register for me: how to arrange the week.** A new wish in step 3: *Let the app choose* (the default, usually the
  fewest days), *Fewest days* or *Lighter days* (more days, none long). It only breaks ties: your courses and the
  times you set come first. The hours are now worded as a ceiling ("up to"). `prefs.style` in the goal.
- **A timetable is drawn as a table**, in Register for me and in Updates (it was typed text that ran off the screen).
  Register for me offers *Keep watching* only while registration is closed; when it is open it says so and shows the
  schedules to register. The *Optional* / *Needed* tags on the steps are gone: *Let the app choose* says it already.
- **Register for me, clearer**: your choices are split into *Rules* (courses, hours, asking you first) and *Wishes*
  (days and times, which it may bend). Each step says whether it is needed or optional, every optional answer has
  *Let the app choose*, and the status note explains only the state you are in. *Practice on a pretend portal* is
  removed from the page (the engine stays for the tests).
- **Updates: long messages open in place.** A card shows at most four lines; when the text is longer, *Read more*
  shows all of it and *Show less* folds it back. A short text has no button.
- **Register for me looks and works like the rest of the app**: even spacing, the Back and Next buttons stay at the
  bottom of the screen, and a short note behind an (i) replaces the grey explanation lines under each item. A saved
  choice now shows *Your choices* with **Change my choices** (when it is watching, that turns it off first, so nothing
  happens while you edit) next to *Turn off*, whatever the status is. The selected days are easy to read.
- **Refresh lives in Settings only**: the refresh icon at the top of Today and *Check now* in the desktop side bar are
  gone; *Check now* stays in Settings.
- **Remaining Courses reads the way you plan**: what is still to take after this term comes first, group by group;
  an elective group says how many courses to pick and lists the choices only while something is left to pick
  (this term's electives no longer leave a long list of options); this term's courses are listed apart; the
  groups this term completes are named; placement exams say in words what happened. The transcript summary names
  the failed course to retake ("Failed, Must Retake") instead of only counting it.
- **`/check` looks at everything**: besides Moodle it now reads the Cambridge One assignments, the Midterm marks, the
  timetable, the final grades, the tuition balance and registration at once, whatever their own schedules say, and
  says *Check Complete* when every part has looked. Each part speaks only when it has news.
- **The weekly timetable is drawn and sent once, then reused**: no upload and no waiting until a new timetable
  arrives.
- Connections are pooled and shared by every thread, so a press no longer pays fresh TLS handshakes.
- Automatic *Mark as done* is off unless `AUTO_MARK_DONE=true` (an existing install that wants it sets it).
- Screens follow one layout: title, line, the whole content, line, controls, line, Back + Main Menu; a screen you
  leave is removed.
- Finals Watch looks like Midterm Watch; notifications no longer carry a Detected time or Status line.
- The cumulative average the bot computes is checked against the portal on every record: it is shown,
  and feeds Grade Needed, only when the same rule gives the newest finished semester the figure the
  portal itself prints. A record it does not reproduce gets the portal's own figure and a ⚠️ line, and
  the Grade Needed base is left alone — never a figure that is wrong for that student.
- A study-plan course whose status is a word the bot does not know is shown with the portal's own word
  (❔) and is never offered in the Registration Plan; it used to be listed as a course still to take.
- An old transcript row without a result (withdrawn, never graded) is no longer counted as *in progress*.
- The test suite is one file per topic instead of a single 9,000-line file; it runs the same way.
- The README now also lists the project's limits and roadmap, and how to contribute.

### Fixed
- **A watch started from the rules could drop a course you hold without naming it.** After one yes to a week, the next
  "Start watching" silently kept that run's "swap what I hold" and "do not ask", and a course added by hand during a
  run could be removed to make room. The rules now only add around what you hold, and no run takes a course out of your
  week unless your yes (or your `exclude`) named it: anything else is asked about first, and the approval covers
  exactly the plan it showed, once. A course whose lab the portal lists under a second code is kept whole.
- **Register** lists every course you hold: one the portal's list no longer shows was missing from *Your courses*.
  Edit my week no longer offers to move or drop a course the app cannot change, and a course with a lab no longer
  shows the lab's name in brackets after its own.
- **Register for me** no longer reads a course your schedule names by an older code as the course list's section of
  the same number when the times differ. It drew your week wrong, showed a clash that was not there and could offer
  to drop the course.
- **The documents say what Register for me does.** A watch you start registers by itself a week that meets your rules,
  without asking again, and a yes that names a course can drop it for good. The README, the disclaimer and the
  roadmap said only "the week you said yes to" and "never drops a course".
- **The state backup no longer grows by hundreds of megabytes.** Every check noted when it last looked for each mark,
  and that alone was committed, about a thousand times a day, into a repository git never packed. Only a real change
  is committed now, and git packs the repository when it is due.
- **A damaged list of phones is never written over.** `web_push.json` that could not be read counted as empty, so the
  next write switched every phone's notifications off without a word. It is now left as it is, nothing is marked as
  sent, and you are told.
- **A long file name keeps its extension**, so the file still opens.
- While a sheet is open, the keyboard and a screen reader stay in it instead of reaching the page behind.
- **A course file is saved whole or not at all**: a power cut during a download no longer leaves half a lecture under
  its real name, which the next check took for the file.
- **Tidy narrow and Arabic screens**: in *Register for me*, the *Fits my week* switch no longer
  breaks in two; the five tabs of *Look up a friend* stay on one row, a reminder's buttons go
  under its title instead of squeezing it, a mark is no longer cut in two, an English line in an Arabic list keeps its
  bullet on the right side, the 4-point average sits under its figure, a device's details show in full, and all five
  Updates filters fit a phone 360 points wide or more.
- The README no longer describes the next-term suggestion screen that the redesign removed.
- **Marks of work dated long ago are read**: a course copied from an earlier year keeps its old due dates, so the
  marks of its assignments and quizzes were never looked at.
- Updates showed only its newest 60 entries, so older messages and marks were missing from the filters.
- A mark found in a line of a file is told as the mark, not as your number and name.
- Folder and file names keep their `_` in Updates (`01_Lectures` was shown as `01Lectures`).
- The university site not answering is no longer told as *needs attention*: it is logged and tried again, and a
  page the site moves while it is read is told only when it keeps happening.
- Register for me no longer switches itself off when the portal stops answering: it keeps trying until its time
  ends, tells you once it has not read the page for 3 minutes, and again when it can. A sign-in that does not
  finish is tried every 5 minutes, and after 12 in a row with no maintenance notice it stops and says so.
- On a computer, Updates was squeezed into the right half of the window: it is one column in time order.
- On a computer titles start at the same place on every screen: long screens no longer shift sideways, and the
  sidebar's screens have no Back link.
- *Me* is in the computer's sidebar, a sheet shades the whole window, blocked notifications say where to allow them
  in the browser (not in a phone's Settings), and Reminders no longer says "0 coming up".
- A sign-in that was not approved (a wrong number tapped, no answer) says how to get a new one: *Try now* on Today.
- **Signing in works when Microsoft asks for the second factor straight away** (after the PC was off a while). The
  sign-in waited for an e-mail box that was not there, failed every few minutes, never asked you to approve, and
  nothing new was read from Moodle.
- A quiz or due date the instructor moves is now told (**Time Changed**, with what it was), and its reminders
  count to the new time. Before, the new time was taken silently and no reminder came for it.
- An assignment that is not open yet says when it opens, in Tasks and in its message.
- Moodle notifications are a few lines: no breadcrumbs, addresses or settings link, and Moodle's own notice of a
  new item is not told again when the check has told it.
- Messages about new items dropped the field names, the kind the heading already says, the folder line and the
  "marked as done" line.
- Several pages of one name (one unit split into pages) are one message, not one each.
- Thursday counts as a campus day for a student with a class on campus on it, and a blended course's day counts for
  the "next campus day" reminder.
- Work closed to you (another group's assignment) is no longer listed for one run after each 6-hourly check.
- An assignment or quiz the instructor hid is no longer a task and gets no reminder (it stayed listed because
  Moodle keeps it in the calendar).
- A marked quiz that left the course page keeps its mark: it was missing from the course's quizzes and from the grade
  calculator.
- The Marks filter in Updates shows Moodle's grades and the marks found in files; it showed nothing for them.
- Absences are green while one more is allowed, orange when none is left and red over the limit (one left was orange).
- "I changed my university password" asks for the portal's password too, when one is saved.
- The installer passes over Anaconda's Python, whose environments fail outside Anaconda.
- An empty course list, as between two semesters, is no longer announced as "Moodle looks different".
- A password that must be changed is no longer reported as a wrong one, and the sign-in window waits 15 minutes, so
  setting up Microsoft's sign-in protection for the first time is not cut off. A password changed in that window
  is asked for, so the next sign-in does not use the old one.
- The timetable is read from the portal again when Moodle lists a course of a new semester. It was kept for four
  months from the day it was read, so someone who installed between two semesters kept the old one.
- Switching away from a university Tailscale account is checked: a browser that signs the same one in again is told.
- Ctrl+V in an older PowerShell window no longer saves a stray character as your password.
- An exams site that does not know your account no longer tells you to change a password that works.
- The installer passes over a 32-bit Python, which some packages are not published for.
- Installing without the registration portal login, which is optional, no longer stops the installer: a missing
  timetable is a warning, and UniNotifier is switched on.
- Running the installer again finishes a phone (Tailscale) step that did not finish. It was skipped, so the phone
  could never open the app.
- What you type in the setup is saved before the phone step: closing the window there no longer loses it.
- A wrong e-mail or password is asked for again inside the installer. A first check that does not finish no longer
  stops the installation.
- The sign-in helper no longer sends the example address of `.env.example` to Microsoft when the settings are empty.
- The setup completes a university number typed alone, and asks again when a password was typed with the keyboard on
  Arabic.
- Register for me's messages no longer ask you to press *Check the portal*: there is no such button, the page reads the
  portal by itself. They say what happens instead.
- Register for me called a day with no lecture "online" (the other day of a blended course). It says *activity*, as
  the timetable does; *online* is a live lecture on Teams, whose day the section's day boxes now also show.
- After a Register for me run changed your week (or could not confirm it), the weeks read before it are no longer
  shown or usable, in the app and in the Degree plan: the portal is read again. The portal's hour limits stay.
- A yes that drops a course for good is not marked done while you still hold that course: when another course of the
  same week was added first, the run keeps waiting for the seat it needs.
- The "the portal counts N hours, your courses add up to M" warning no longer counts a course the run is about to
  drop as missing. A week that drops a course for good is never the one selected for you.
- Register for me now reads, plans and stages a course with more than one activity (a lecture and a lab, for example
  Large Language Models or Machine Learning Applications). The portal gives such a course no sections button: its row has
  a toggler that opens a small table, with a button for the lecture and one for each lab. The helper opens the row,
  reads each part's sections, and stages the lecture and then the lab it goes with. A part the portal fails to show (its
  spinner never ends, or the table does not change) is never half-planned: the course is marked "not shown this time",
  the page is opened again, and the next look tries again. `tools/driver_smoke` runs the driver against a made-up copy
  of that page in a real browser.
- Register for me read a lecture whose course has a lab as closed: the portal answers such a lecture with "register one
  of these lab sections" where a plain lecture says "open", so the course came out as "every section is closed or full"
  with seats left. It is a lecture you can take while its seats say so, in the app and in a look kept on disk.
- A course held with a lab weighed nothing when the helper could not tie it to the list: it took the hours of its first
  row, and the first row of such a course is the lab with 0 hours, so a table of 15 hours counted as 12. A course's hours
  are now the most of its rows, in the planner and in the check before confirming. When the portal's own total is more
  than the courses add up to (a lab it lists again with hours), a note says so and the difference counts against the
  maximum like the courses, because the portal's count decides what it accepts: nothing is staged each cycle only to be
  refused. A lecture that names the sections of its lab is taken only with one of them.
- A course left out of a week said "it clashes with something more important or would pass the maximum hours" whatever
  the cause. It now says the true one: the hours with the numbers (you hold 12, it would make 15, more than 12 allowed),
  or the firm rules of yours that are in the way, each tried alone ("it fits only if you give up one of your firm rules:
  ends by 15:30, or at most 3 days on campus"). A course the list shows only as a note, whose parts the portal opens inside
  its row, says so and that it must be registered on the portal, instead of "no sections yet".
- Updates with one long word in them, a file name or a link, stretched the whole screen sideways: the page could be
  dragged to the right like a web page and the bottom bar sat off its place. The word now wraps inside its card, and
  the browser check draws such an update on a phone, a laptop and a wide screen.
- A lab held in the portal's virtual hall (room 60, "قاعة وهمية") was drawn as a lecture in person, at a placeholder
  time such as 21:00, and made its day count as a day at the university. It is now an activity: its day is no day on
  campus, nothing is checked in or reminded, and the drawn timetable lists it under the week ("Virtual hall — no
  fixed time") instead of giving it a row at the placeholder time and a long break before it. The app's Today, Week
  and Courses no longer list a class at that time, and the lab no longer makes its course count as a blended one (2
  absences instead of 5). A lecture with a real room beside the virtual one (`60-م9104`) is unchanged, and so is a
  live Teams lecture.
- A check that ran in the first seconds after the bot had started took it for a stuck one, ended it and told you it
  had stopped responding: its lecture clock had not turned once yet. A new bot gets three minutes to do that.
- Cambridge One stopped watching a class that was still running: after the automatic sign-in, Cambridge's redirect to
  its dashboard took the class page away, and two days of that was read as the end of the course. The class page is
  opened once the sign-in has landed; only Cambridge answering that the class does not exist ends the watch; a class
  that will not open is told and kept trying. A watch switched off by the old guess comes back by itself.
- A course registered for next term was counted with this term's in the Degree plan, yours and a friend's: the portal's
  study plan marks both "in progress". It now shows as Next term, in its own colour, and nothing shows when no course
  is registered ahead. A friend's Registration tab lists what they registered for next term, open or closed.
- **A midterm typed in the app while the Midterm Watch was reading the exams site** is kept: the look no longer
  writes back what it read before (`exams_watch.save_look`, `with_yours`), and the grade calculator gets your mark.
  Taking one back, or switching the watch off, during a look is kept the same way.
- **A Moodle read that breaks is told, a dropped connection is not**: thirteen reads in the scheduled check (submission status, grades, quiz dates and attempts, deadlines, pages, a file's new version …) caught every error and only logged it with a traceback. An evening of the university's server dropping connections wrote hundreds of tracebacks to the log, while a bug or a page that changed would have switched the feature off with only those lines to show. Moodle not answering (also with its own error object, or a blank page) is now one warning line, tried again at the next run; anything else, a link that cannot even be requested included, is logged with its traceback and told (the same error at most once in 6 hours), and the guard that finds silent catch-alls covers these files too.
- **A week in an update fits its card**: a timetable inside an update (Register's "Your schedule is already the best one possible") kept 92 px for every day, so on a phone even two days were wider than the card and the last name was cut at its edge with nothing saying the table scrolls. Three days or fewer now fit, the names wrapping (Register's own week grids too, drawn by the same table); a longer week scrolls with a soft shade on the edge that has more beside it. The update's title no longer ends in the colon that led into the table.
- **Less motion stops everything**: with less motion asked (in Settings or on the phone), the light on the tab bar's lens still faded in, because the rule covered drawn parts before an element but not after it. It covers both now.
- **The Register tabs stay below the clock**: the tabs that stick on top while Register scrolls stuck 8 px from the very top, which in a phone's own app window is under the clock and battery. They stick below that edge now, and a card scrolled to stops below them.
- **The check's interval is told right**: the reference, `.env.example`, the disclaimer, setup's console text and several code notes still said the scheduled check runs every 15 minutes; it runs every minute (`setup_tasks.ps1 -IntervalMinutes`, default 1). The 15-minute time limit of a run, Finals Watch and the portal session's reuse are 15 minutes and stay so.
- **The Moodle probe takes any calendar answer**: a calendar answer whose data is not an object (text, a page), holds an event that is not one, or has an event without an id or time beside one with them could stop that look with an error. Now such data gives no fingerprint, an event that is not an object is skipped, one without an id or time is still read, and the look goes on.
- **A yes does exactly the option, also while a seat waits**: a random check of thousands of invented registration pages, with every option said yes to and played through the helper (also with one of its seats filling between the look and the run), found three ways a run ended elsewhere. An option that dropped a course could keep it instead, moved to another of its sections (you held more hours than the option showed): such a course now only stays as it is or leaves. An option that moved the lecture of a course whose lab you hold (full) left the old week as it was: the lab you hold counts as yours now, and once every seat of an option can be taken the week you hold no longer wins on its hours. And while a seat of an option could not be had yet (it waited for a full seat, or the seat filled after the look), a new seat open at once could take the time of a course you hold that the option keeps, dropping that course before its own new seat was there: until the whole week can be had, the courses you hold that it keeps come first. What only the run is told (keep a dropped course as it is) stays with the run: a later look still offers every week for your choices.
- **Register counts only weeks you can really register**: checked against a read of the portal, course by course and week by week. A course the portal lists with no sections this term (often one marked "a course with more than one activity") was taken in weeks with no time and its hours counted, so the count of weeks that fit was too high; such a course is now never in a week, and the notes say it has no sections yet (also after a save, where they said the portal did not offer it). Military Science's sections, held as a live lecture on Teams (the letter ك), were read with no time and could never be offered: that letter is read as online now, an unknown Arabic letter as in person instead of no time at all, and a word that ends in a day's letter is no longer read as a day. And with hours chosen from below the ones you hold (6 to 12 while holding 12), a week with fewer hours was never offered, even when it was the only way to the days you asked for: such weeks now come, among the first options, only when they break fewer of your wishes than every week with more hours, never dropping a must you hold or more courses than needed; and in "improve" mode a week that only drops a course for nothing is no longer offered.
- **Every week that fits is shown, and choices saved during a look count**: the live count said "16 weeks fit" while Schedule listed five; every other week that fits exactly now follows behind *Show N more weeks*, and the count is worked out from the very list Schedule shows. Choices saved while the page read the portal (it does so by itself every few minutes while registration is open) were lost: that look ended with the options of the choices it began with. It now works them out with the saved ones, and saving redraws the options from an older look too (a yes still asks for a recent one).
- **Easier to read and to tap on a phone**: a long course name made a cell of the week up to eight lines tall (three now, whole in the list of changes); the (i) notes and the small links get a finger's worth of room around them, drawn the same; the absences card loses a gap above *Change allowed absences*; Arabic counts of weeks read as said (أسبوعين، 11 أسبوع).
- **Each update has its own picture**: every Moodle item had the same file icon and every notice the same bell. An assignment, a quiz, a link, a video, an announcement, a folder and a page now each have theirs, and a notice shows its subject (balance, attendance, registration, a problem).
- **Saving your choices shows the new options**: Save opened the course list, so the options made for the new choices (worked out at once since the last release) stayed out of sight; it now opens Schedule, scrolled to them, and says so. Save is off until something changed.
- **My choices is one tidy list**: the choices were six stacked questions and ten cards (3,700 px on a phone, a time box cutting "Let the app choose" short). They are now a list like Settings: a group per subject, each row saying what it is set to and opening a sheet to change it (with its note, the count of weeks that fit as you change it, and Done); times are chips.
- **Avoiding a teacher can be a must**: a teacher to avoid was only a wish, so a week with more hours could still take their section (saying so). A new switch, *Avoiding my teachers is a must*, leaves out every new section they give, labs included, matched by the whole name; one you already hold stays until you change it.
- **A course you hold under an older name is never "still to take"**: the portal's schedule names some courses by the old study plan. One whose section is not on the course list (held, so locked) was shown on Register's Courses as a course you could take, with Choose on its sections; it is now yours there, under the list's code, saying it can only be changed on the portal. One whose old name and code nothing ties to the plan (the app never guesses which course it is) stayed "still to take" in the Degree plan and "missing" in Register's notes while you held it: the Degree plan's Next term now offers *Which plan course?* and lists the plan courses still to take with the same hours (first those of the department the old code moved to, as the other courses you hold show); your answer is kept (and can be taken back), and the course counts as that one in the Degree plan and in Register (its options and notes, at once when your choices are saved, else from the next look). A pair only says which course it is: the helper never moves or drops the course because of it, nor adds the plan course beside it.
- **Register's buttons do what they show**: four faults made them look dead. The page reads the portal by itself every few minutes while registration is open, and that look threw away the week you were building (*Swap to S2*, Edit my week): it is now made again on the new look, and goes only when one of its sections is no longer listed. That look no longer starts while a sheet is open, and the Yes of the confirm sheet names the option it shows, so a look in between cannot put another option under it. An option that dropped a course you hold was registered as no change (the run kept the course, as the hours allowed): it now drops exactly what the option shows. And choosing fewer hours than you hold (12 while holding 18) found only your week as it is: the look and the live count now offer weeks that come down to the hours you chose, each saying which course it drops. A week the app found drops a course at once only where it would otherwise stay (a one-for-one swap happens in one step), and a week that waits for a closed seat never comes down below the hours you hold. The week you build goes when what you hold changed on the portal since, and stays aside through a look that shows no options.
- **Saving your choices updates Schedule at once**: the options were made only when the portal was read, so a day closed or the hours changed showed nothing until the next look. Saving now works the options out again from the last look's seats, keeping the week you build. The live count under the choices counts the same weeks Schedule offers (it said "nothing changes" whenever no course could be added, while Schedule offered your courses in other sections). A week on a day you never come now counts against it, so a week that moves a course you hold off that day ranks first (a run set to ask first now asks before a change that leaves you on such a day). Weeks with more of your must courses than the first option are no longer hidden.
- **Register shows the other weeks you could really have, and weeks that wait for a closed section**: with courses already registered and choices set to "only add what is missing" (or fewer hours than you hold, an older choice), a look found nothing to add and offered only *Same as now*, however many sections there were. A look now also finds the weeks where what you hold moves to other sections or makes way for another course you chose (never fewer hours than you hold), and offers up to two weeks that need a section that is full or closed now: say yes and the app keeps checking and changes your week the moment it opens, keeping yours until then. A course whose only section is closed can be added this way too. The notes say "full or closed" where they said "full".
- **The watches wait instead of signing you out of the portal**: the portal keeps one session per account, and the registration and balance watches read it every minute. Your own sign-in (on your phone) ended the bot's session and the next watch signed in again, which ended yours: on registration day you would have been signed out again and again. A watch (registration, balance, the timetable, Finals Watch's own checks) whose session answers with the sign-in form now steps back for 30 minutes: no watch signs in meanwhile, though one may use a session that is alive. After that a watch signs in again (once, not every minute, if you are still signed in). A session that cannot be opened (the network, a maintenance page) is not taken for your sign-in. A read you ask for signs in as before.
- **Next term, once registered, is never taken for this term**: the portal lists a term registered before it starts on top of the record (six courses without marks, above the term in progress). Everything takes the newest block for this term, so Register would have planned the summer (and its 9-hour rule) for the term being registered, this term's retakes would have been next term's, and Finals Watch would have read next term in January. Such a block is now kept apart (`data["ahead"]`) until its term starts (`portal_pages.TERM_STARTS`: late enough for the term before to finish its results), and a kept copy is split again each time it is used, so an older copy and a term that has started since are right too.
- **The sign-in page is never read as a page**: when the portal ended a session part way through a read, it answered every address with its sign-in form at that same address, and that form was read as the page asked for: registration "open", no grades, no timetable, no balance, no study plan. A read now notices the form, signs in again once and opens the page again; a session that ends a second time fails the read (and a watch steps back instead).
- **No "Moodle looks different" for a page that did not load**: a course whose page could not be read (the network: timeouts, a reset connection) was judged with the courses that were read, as a course that suddenly had none of its items, so a slow Moodle sent "the university may have changed the site". Only a course that was read is judged now; one that was not keeps its items as before, its 3-day clock toward accepting removed items is neither reset nor moved on, and "Moodle reads normally again" waits until it is read.
- **Words that say what the numbers mean**: Attendance said "a course is close" with a course already over its limit (it now says one, or how many, are over); Me said "57 / 133 hours done · 58 left" where 58 is what is left after this term (it says so now, as the Degree plan does); the Arabic app showed rooms as "Room 9147" (now "قاعة 9147").
- **Register's hours follow the term**: any number up to 21 could be chosen in any term with no word. The page now names the coming term and its rule under the hours (12 to 18; 21 in the graduation term; up to 9 in a summer, 12 in the last one) and warns past it; the term is a guess from the transcript and the rules cannot see a CGPA, so saving is refused only past the portal's own limits (once a recent look read them) or 21.
- **Options that differ, and honest about hours**: a look offered up to three weeks that were often the same courses in other sections. It now offers up to five: the planner's best first, then the most different (other courses, other days, other sections), each keeping your must courses. A week short of the hours you asked for says so; when even the best is short (a must that leaves too little), the page names the one rule to let go of for a week that reaches your hours, in the app's language. Holding more hours than you chose is said, as nothing you hold is dropped for you.
- **Register's choices cannot contradict each other, and say why a button is off**: a day could be both wanted and skipped (or never come), and a first start at or after the last end was saved, leaving no time for any lecture; choosing a day on one side now takes it off the other, and the times say so on the page and are refused on saving. The live count no longer counts the week you already hold as a week found ("nothing changes with these choices" instead). Courses says why sections cannot be chosen (it is on, no portal login, registration shut, or what was read is too old); the Open filter keeps a course of yours with another open section; a free time in your week offers moving a course of yours to a section meeting then; one Arabic word was misspelt.
- **A course you hold under an older code is yours**: the portal's registered schedule names some courses by an older code and title (the course list and the study plan use the new ones). Register compared the codes as they were, so it showed none of your courses as yours (Mine 0, "You can take", Watch and Choose on your own sections), Edit my week could neither move nor drop a class, and the Degree plan counted next term's courses twice (still to take, and the hours left after next term too high). The page now gets what you hold under the course list's codes (tied as the helper ties them), and a course with two names shows the other one in brackets, on Register and on the Degree plan's Next term.
- **The helper remembers a renamed course**: once a schedule row is tied to its course by its section and times, the older code is kept as that course's face, so a later look still ties it after its room or time changed; and a row no section ties is still known as its course, so the chooser never adds the course a second time beside it.
- **Saying yes with nothing registered yet**: an option registered when you held no course failed with "That does not work" (its goal asked for at least 0 hours); it now asks for the option's own hours.
- **Courses the plan holds back cannot be chosen or watched**: field training, the project and its method (before 90 passed hours) and military science (in the graduation term only) had live Watch and Choose buttons on their sections, and the server accepted them. Both now follow the study plan's rule, with its own reason (military science said "needs 90 hours" before); the week editor leaves their times out.
- **Smaller fixes on Register and the Degree plan**: the Full filter counted courses with no sections; a course you hold that the plan's rules would not suggest (taken beside a prerequisite you retake) can stay in your choices; Arabic counts read as they are said (18 ساعة، ساعتين، مادتين، شعبة) and section badges are Arabic (ش1); an Arabic course name is never cut in the middle of a word in the week grid; Today no longer throws an error on its first showing when there is no attendance question.
- **Turn off, then a new yes, cannot run the old choice**: a run you turned off sees its stop only when it wakes (up to 30 seconds); saying yes to another option before then let that old run carry on with the old choice, and switch the new one off as it ended. Switching on is now refused until the old run has stopped ("try again in half a minute").
- **Register says what happens at once**: an option with a full section and other changes no longer claims "your week stays exactly as it is": the helper's first round makes the plain drops and open seats at once and waits only for the full one. The page now marks each change *Now* or *When the seat opens*, worked out with the same chooser and goal the run uses.
- **Choices on Register's Courses add up and say so**: choosing, swapping or watching a section on Courses gave no sign and replaced the choice before; each one is now added to your new week, with a note and a *Your new week* bar (Undo all, Review).
- **Register's smaller dead ends**: the portal's picture opens in the app (a link out had no sign-in in a home-screen app); a free time that ends before it starts, or is there already, cannot be added (the Add button followed nothing before); the count of weeks that fit follows the earliest and latest times; switched on while registration is shut, Schedule offers Turn off instead of a Start that refused; right after switching on while registration is open it says Working, not "waiting for registration to open"; the page's own refresh is no longer put off by every tap.
- **Register in one language**: the sentences about a rule a section or a week breaks were English on the Arabic app; they are said in Arabic now.
- **The app answers every tap on an iPhone**: leaving a long screen (Courses, Week, Marks) through the browser's View Transitions crashed Safari's engine, which every iPhone browser uses; the page reloaded at once, so taps seemed lost. On that engine the app now changes screens itself: the new screen fades in from the side it comes from, and news on the screen you look at simply shows. `web_smoke` walks the app on an iPhone (WebKit) too, and fails on a crash.
- **Delete asks in the app**: deleting a reminder asks in the app's own sheet, naming the reminder, with a red Delete and Cancel, instead of the browser's grey box.
- **A reminder from an update is short**: one made from a doctor's message or a notice keeps its title and the start of its first line (up to 70 characters, cut at a word), never the whole message; Updates keeps all of it.
- **Every button, pressed once more**: Need started from the midterm while Grades showed the coursework (or a midterm and a quiz added up); it now starts from the mark Grades shows. Snoozing a reminder that was not due yet moved it to an hour from now, earlier than asked; it now moves an hour past its own time. A reminder more than 400 days ahead was refused without saying the limit (the picker now stops there too, and the server says it). An already secured GPA target showed what the term "ends at" with every final at zero, on the app and in the chat; it no longer projects a pace, and when the courses need different marks the headline says the figure is an average. A page closed before its answer arrived was reported as a failure of the app. A few messages (an empty quiz, a half-filled mark, a custom target) were English on the Arabic app.
- **A look over every screen, on a phone, in both languages**: a mark or a count ("1 / 5" absences, "22 / 30") read backwards on the Arabic app ("5 / 1"): every one now reads left to right inside its sentence. A transcript with no terms says so instead of an empty card. The GPA's (i) sits beside its label. Register's course rows keep room for the name (a long tag wraps under itself), Now, New and Changes show four days on a phone, and the row that keeps a time free has room for both times.
- **The app answers a finger**: a row, a course or a list's title darkens while pressed (and only while pressed), and a screen that opens fills its bars, marks and absences one after another (never with Reduce motion).
- **Times read in days and hours**: a time a day or more away read "40 hours ago"; it now reads "1 day 16 hours ago" (hours under a day, minutes under an hour), in the app and in the bot's status lines.
- **Register never empties while it reads the portal again**: opening it read the portal anew and hid everything until the answer came; the last look now stays, with a line saying it checks for changes, and a change eases in when it arrives.
- **Your photo and the timetable picture show at once**: the photo was downloaded on every visit to Me and drawn as it arrived, and the timetable picture on Today was downloaded on every tap. The app now keeps both on the device and shows them whole at the first draw; it asks the PC whether they changed (an `ETag`, answered with 304 when not) and swaps the picture only when it did. The timetable picture is fetched once, a few seconds after the app opens.
- **Touch no longer leaves things green**: hover colours applied on a phone where a finger had rested, as if a mouse pointed there. They now apply only with a mouse or trackpad.
- **Tapping the screen you are on does nothing**: a second tap on a tab (or Today opened at the bare address) faded the screen into itself. The screen now stays; a tap on the bar during a change goes through instead of being swallowed, and the change is quicker (the old screen out in 0.12 s, the new one in by 0.31 s).
- **Each screen is ready before you open it**: a few seconds after the app opens it reads the PC's answers for the other screens (files on the PC only; nothing is asked of the portal or Moodle), so the first visit draws its whole screen instead of growing as answers arrive.
- **Edit my week reads whole words on a phone**: a course name broke mid-word ("Databa se"); a day no section meets on now takes no column, the others keep a width for whole words (a sixth day scrolls the grid sideways), and a cell says S1 for its section. Register's tabs fill the width as they stay on top, and the count of weeks that fit sits with Save in one bar instead of floating over the list.
- **One lecture, one hour**: attendance said "1 lectures" and the degree plan "1 hours"; both count properly in English and Arabic.
- **Found in review**: a sign-in notification tapped while you are on Today opens the code again (tapping the screen you are on had skipped it), as does a screen still missing its data; your kept photo and timetable leave the device when you sign out; a list closed while the screen is redrawn stays closed; an option is never registered by number while the portal is read again; and Next term uses a registration look only while it is under 100 days old, counting a course listed in two groups once.
- **A list you open stays open**: Still to take, This term and the others closed by themselves whenever the screen was drawn again; they now stay as you left them, also when you come back, and open and close with an animation.
- **The app moves smoothly between screens**: a screen change drew the new screen before the browser took its picture of the old one, so the old one vanished and the new one faded into itself, and the old one jumped to the top before fading. The change now waits a moment for the next screen's data (no spinner, then the screen rising again), keeps the old screen where it was while it fades, and the new one opens at its top. The wide screen's sidebar pill slides with the change, and two quick taps never let the older change draw over the newer one.
- **Nothing blinks when nothing changed**: every refresh drew the whole screen again (a row of chips lost its scroll, a picture loaded again, an animation was cut, a sheet slid up again when a time was picked). A screen, the tab bar and an open sheet are drawn again only when what they show changed; a refresh that only moves the clock keeps the screen as it is.
- **Sheets and notes leave smoothly**: a closing sheet slides away (fades on a wide screen) instead of vanishing, can no longer be pressed while it goes (the focus leaves it, so Enter never sends a second request), and opening or closing one never draws the screen behind it again; the note at the bottom sinks away and rises only once.
- **Switches move at once and slide**: a switch in Settings waited, dimmed, for the PC's answer and then jumped; it now moves the moment it is tapped, slides all the way even when the screen is drawn again under it, and slides back if the PC says no. A choice (a day, a tab) fades to its new state instead of jumping.
- **The tab bar no longer appears empty at the start**: it waits for its tabs and rises with them.
- **Text in the other language keeps the screen's side**: on the Arabic app an English room, course, teacher or notice (or Arabic text on the English app) was aligned to its own side, away from its column, so a card could have its title on one side and its lines on the other; the rule that kept a course row's name in place was also ignored by Chrome (`-webkit-match-parent` added). A field you type in still follows what you type.
- **The app opens through the tunnel again**: the web server accepted only 5 waiting connections, and the tunnel opens a dozen at once for the app's files, so the last scripts came back as 502 and the page stayed on its spinner. It now accepts 128.
- **Best you can still reach counts every quiz**: a quiz lost on e-learning or typed by you lowers it (28/30 and 2/5 leave 95), where it stayed at 100. A coursework that is exactly the midterm, saved by the old Change marks, is pointed out; "Before the final" reads "Coursework (site)".
- **A course's To do shows its Moodle tasks**: Moodle names a course "20261-Big Data-AllSec-3-" where the timetable says "Big Data"; the course page compared the two as they were and listed no task. E-learning quizzes are matched the same way.
- **An answer to "same quiz?" remembers which quiz it was about**: when your typed mark or the e-learning mark changes the question comes back, and two quizzes with one mark are paired one to one, so no quiz counts twice.
- **Registering a change never drops a course you hold before what replaces it is yours**: moving a course to a full section, or to one a rule you made a must refuses, kept nothing and dropped the course on the first try; the section you hold now stays until the new one can really be taken, and a course is never half old sections and half new. A course you drop to make room for a full one stays until that seat is yours; a drop that makes no room for anything still goes at once. A section that breaks a must says which and cannot be chosen, the week and the sections cannot be tapped while a tap would be refused (an old look, the helper on), a course that is only a lab counts as a day you come, and wrong shapes in the choices get a sentence instead of an error.
- **Registering a change never drops a course you hold before what replaces it is yours**: moving a course to a full section, or to one a rule you made a must refuses, kept nothing and dropped the course on the first try; the section you hold now stays until the new one can really be taken, and a course is never half old sections and half new. A course you drop to make room for another stays until that seat is yours, even when it was open at the look (it can fill before the run); a drop that makes no room for anything still goes at once. A week that breaks the most days or the longest wait you made a must is refused with the reason instead of starting a run that would do nothing. A section that breaks a must says which and cannot be chosen, the week and the sections cannot be tapped while a tap would be refused (an old look, the helper on), a course that is only a lab counts as a day you come, and wrong shapes in the choices get a sentence instead of an error.
- **A look at the portal never throws away changes you have not confirmed**: if you are registering by hand on the portal while the app looks, what you staged is left alone and shown as not confirmed, and nothing is offered on top of it (a run you switched on still starts from what is confirmed). A run that ended because confirming failed, after repeated errors or because its time was over now says so on Register instead of looking switched off.
- **A course with a lab works end to end**: the lab part is still registered and checked for clashes, but its day (a lab alone on Saturday or Thursday that students do not go to) no longer counts as a day on campus or against your times; an option pins the lecture and the lab each by itself (lecture 1 with lab 2 is never taken as lecture 2 with lab 1); a course whose lab row cannot be read is kept whole instead of being added a second time; and a new two-part course can be chosen in the app (a lab that fits is picked with the lecture).
- **A course's parts never show impossible figures**: participation larger than what it is out of, or a final above 40, is no longer shown; any disagreement with the site's coursework is said (with both figures out of their totals), the final is worked out only when every part before it has its mark, saving quizzes alone no longer rewrites a detailed syllabus, and half a coursework typed is asked again instead of saved.
- **The browser check refuses to start on your own data**: it stops when the project's folders were loaded before its throw-away home was set.
- **Change marks no longer turns the midterm into the whole coursework**: the sheet opened with the midterm in "Before the final", so saving stored 22 of 30 as everything before the final. Its note under the fields showed as "needNote" in both languages; a test now checks that every text the app asks for exists in English and Arabic.
- **A sentence that names something twice fills both places**: "What should happen to {y}?" no longer shows a bare {y}.
- **Register no longer calls a course you already hold an add**: a course you hold that the portal's course list does not show is kept as it is, and an option used to list it as "Add: <course>" although the week was identical. Only the screen was wrong: the step that registers already left such a course alone.
- **Register shows the open courses again while registration is open**: the page reads every course and its sections by itself (also when no choices are saved yet; nothing is saved by that), and says it is reading. Graduation project, field training, project method and military science need 90 passed hours: under 90 they are always under Can't take, with the reason and your hours.
- **The registration picture no longer fills the screen**: the portal's full-page screenshot is shown as a small thumbnail inside its card (it had made the page thousands of pixels wide, so the tabs could not be tapped on a phone). The browser check now loads a huge picture to prove it.
- **Register for me showed an old run's "Done" for new choices**: saving new choices now clears the old run's state.
- **The app's bottom bar vanished when the PC could not be reached at the start** (a phone waking up, a weak
  connection): the last data showed but the bar was hidden until a first answer came. The bar now stays whenever a
  screen is shown, a bar above says the PC cannot be reached and the app tries again every few seconds, and it looks
  again at once when the app is brought back or the network returns.
- The app showed a days-old balance: the hourly balance look updated only the watch's own note, not the saved
  copy the app reads. Every readable look now refreshes that copy too (`balance_flow.check_once`).
- Alerts and Cambridge One notices on one kind of install were only written to the log; they are sent now.
- Phone notifications were cut at 300 characters in the middle of a word, with no sign of it; Updates at 800 and a
  forwarded Moodle message at 1,500 the same way. A notification now carries the whole message as far as one push
  may (3,800 bytes), Updates keep 2,500 characters, and anything longer is cut where a word ends, with "…".
- Web app: on the iPhone it stood still for exactly a minute at every start. The device's own timings showed the
  script running at once and the first screen at 60.0 s: its synchronous `localStorage` reads stopped the page
  until the phone answered. What the device keeps (preferences, the last screens, when Updates were read) is now
  in IndexedDB, read alongside the PC's answer and never waited on more than half a second. Preferences set
  before are not carried over (reading them is what stopped the page): language and theme are chosen once again.
  The old localStorage copy is wiped once, only while the app is left (hidden), and again after signing out.
- Web app: the screens are kept as soon as Today's answer arrives, not after every other answer, so an app closed
  a moment after opening still opens at once the next time.
- Web app: it could stay on its spinner at first open until a tap, as it waited for every answer with no time
  limit; now each answer shows as it arrives, requests have a 15-second limit, and the last screens seen open at
  once. On wide screens the two columns' first cards stand level and a one-form page is centred.
- Web app: slow to open on the phone, as the service worker fetched every file of the app from the PC (through the
  tunnel) before showing anything, and used its own copy only when the network failed outright. It now answers
  from the phone's copy first; a new version is a new worker (its cache is named after the files' hash) that
  takes over and reloads the app once (also after Settings → New version). The files go gzipped with an ETag (304
  for a copy the browser has). An action (a POST) has a time limit too, 90 seconds, so none can hang the app.
- Phone notifications the bot missed while it was off (up to a day) now arrive when it is back, together as one
  notification, instead of only showing in Updates (`push.MISSED_AGE`).
- The last messages that reached only the chat now reach the phone too: Cambridge One assignments and
  reminders, a tuition balance that changed, a timetable the portal changed, and the news of a new version.
- A log line never carries text from a request: a switch's name and a failed web action are logged by the program's
  own names (three CodeQL log-injection alerts).
- Two tests no longer fail by chance: Record today read the clock twice (it failed between 23:59 and 00:02; the
  screen now reads it once, `attendance_flow.view_today(now)`), and the Mark as done test gave the monitor's save
  too little time under load and hid why it failed.
- `gpa.json` is changed under one lock (`gpa.lock`) by the Midterm Watch, the GPA screen and the web app: a mark
  typed while the watch saves is no longer lost.
- Web app: moving to another screen could leave it on its spinner until a reload (a notice that called
  itself). `tools.web_smoke` now clicks through every screen in a real browser and fails on any page error.
- Finals Watch: a reading no longer undoes a switch made while it read (turning it off during a check could
  turn it back on), the "needs a verification code" notice is not repeated every 15 minutes, and turning it off
  inside the timetable's finals window now pauses that window. Its file is changed under a lock.
- A server error (HTTP 5xx) on the e-learning dashboard is no longer taken for an ended session: it is retried like
  any dropped connection, so it no longer ends in a false "portal sign-in" alert.
- The 2-minute Moodle probe no longer crashes on an answer whose data is text instead of an object.
- A bot that cannot tell who you are says so before it stops (it used to exit silently).
- Only the older copies of answers that are one living copy (portal answers, the timetable) are removed — never
  last week's attendance proof or another course's file with the same name; a message that was taken is never
  reported unsent, so never sent twice.
- An announcement's kept pictures go when it leaves the remembered list.
- A guest look-up the portal refuses (a wrong ID or password) ends in one message — why, with a picture of the
  portal's page, and 🔁 Try Again — instead of an empty "Guest session finished" panel.
- A student ID typed is read as typed; Show Original sends its picture with its words and the post's whole page.
- A message whose sender was stopped half-way (the bot restarted, an update, a power cut) is no longer
  held back for up to a week: a claim taken before a send records its process and is confirmed once the
  message is out; one left by a process that is gone is taken over and the message goes out on the next
  tick. Lecture alerts, reminders, the noon digest and the check-in messages use it, through one shared
  claim code (`daily.claim_in`) instead of three copies.
- When the chat service cannot be reached but the internet works, the doctor says the network blocks it and what
  to do, instead of "check the internet connection" followed by "All set."
- A `/check` past its 15-minute limit now ends the browser the check started as well; before, Chromium
  was left running and `/check` could wait on it for ever.
- The bot and the monitor take turns writing `failsafe.json`, so one no longer writes back a copy
  without the other's record (an alert told twice, or a "fine again" never sent).
- A quiz published a minute before a check was announced, and listed, with "No due date set": Moodle's
  calendar did not list it yet. A quiz the calendar does not list is now dated from its own page
  (`Opens:` / `Closes:`), so it comes with its times and gets its reminders from the first message.
- The calendar's Arabic event words are taken off a task's name also when they carry vowel marks
  ("اختبار 1 يُفتح" was kept whole).
- 🔗 View Original Post buttons say which reminder they are for — `(1)`, `(2)`, as the list numbers
  them — instead of a cut-off title, and follow the list when a reminder is done.
- 🔗 View Original Post no longer leaves the menu above its reply: the reply is the bottom screen, takes the
  previous menu out and has 🔙 Main Menu under it. A test now fails when a screen is sent around the menu.
- Upcoming Tasks & Reminders shows each reminder whole: only its first line was listed, so a note of several
  lines (a pasted announcement with its date, time and place) looked cut off. If ten long reminders would not fit
  in one message, whole reminders are left off the end and the screen says how many.
- The bot reads Moodle in English whatever language you use there: dates and attendance choices were
  only understood in English, so an Arabic Moodle would have made it miss lectures. It asks for English
  in its own session (`?lang=en`); your own Moodle language is not touched.
- An assignment leaves the task list only when it is handed in: Moodle's own *done* mark (which opening
  the page can set) no longer hides one that is still to do.
- A course text that holds an HTML comment (text pasted from Word) no longer fails the course's read.
- A description keeps the words before its first formatting tag.
- A saved Moodle session cut short by a power loss no longer stops every check until it is deleted by
  hand: the check signs in again, and the session is now written in one step.
- `saved_items.json` that another process holds open for a moment is read again instead of being set
  aside as damaged and replaced by an older backup.
- A new file whose message failed is sent WITH the file on the next check (it said "same file as an
  item already sent" about a file never sent; a folder was saved twice).
- An assignment or quiz first seen less than an hour before its time gets one reminder, saying the
  minutes really left — not a "24 hours" and a "1 hour" reminder in the same minute.
- Moodle's own "sign-in failed" page is no longer taken for a successful sign-in.
- Two writers of the same state file (the bot and a check) no longer share one temporary file.
- Unreadable instructor pages no longer start the browser on every check (tried again after 6 h).
- An unexpected error reading the portal timetable no longer signs in to the portal every 10 minutes.
- A folder download that fails leaves no empty folder (each retry used to add "name (1)", "(2)", …).
- A long file name is never cut so that it ends in a space or a dot (Windows drops those).
- A nameless Moodle item or deadline is called "Untitled" (it was the Arabic "بدون اسم").
- The portal-setup and verification-code messages say when the portal is really contacted, in full sentences.

### Removed
- **Quiet hours.** Their screen went long ago, so a setting saved before could not be switched off; nothing is held
  back now, whatever the file says.
- `tools.migrate_archive` (the one-time move of an old archive to today's folders) and `tools.resend_post`.
- The noon *Your Open Tasks* message. Tasks stay listed in the app, and the reminders 24 h and 1 h ahead are
  unchanged.
- The note about passwords at the foot of Settings.
- **One place for everything**: UniNotifier talks to you only in its own app now. The other ways messages could be
  delivered, with their setup, settings, caches, package, screens and the text builders only they used
  (`transcript.py`, `gpa_ui.py`, the plan, registration and portal text lines), are gone. Every feature stays, in
  the app. An older `.env` still starts (settings no longer used are ignored). Pair a phone before updating:
  `setup --app`, then `python -m uninotifier.web pair`.
- **Controls that the app does by itself are gone**: Watches (midterm and final marks are watched by themselves), Quiet hours, the switch that paused chat notifications, the Register for me switch, the New version Check button (the app looks once when Settings opens and shows the card only when a version is ready), the Finals Watch block and its switch, Add or change a mark yourself, the "with this term so far" GPA line and Record a whole day.
- The Arabic README (`README.ar.md`): the documentation is now in English only, in one README.

## [1.1.0] - 2026-11-11

### Changed
- The license is now PolyForm Noncommercial 1.0.0: free for any noncommercial use, with the copyright
  notice kept; selling it needs the author's permission. Version 1.0.0 stays under MIT.

### Added
- The bot tells you when a new version is ready (once a day, and on `/update`), with what is new from
  `NEWS.md`, and ⬇️ Update Now installs it and restarts the bot — only on your press, only a clean
  clone, and a version that does not start is taken back.
- 🗓️ Registration Plan (`/register`, under 📜 Academic Record & Balance, and in a guest look-up): what to
  register next term, from your study plan and its prerequisites as the portal lists them — choose the
  hours the term allows and get the courses, the most important first; every course that is not open
  yet is listed with its reason (a prerequisite, final year only, graduation term only).
- Automatic attendance check-in for online lectures (`"auto_check_in": true` in `schedule.json`):
  only a day that is an online lecture (ZUJ's ك), never an in-person (و, م) or activity (ن) day —
  read from the portal's own timetable (the bot reads it by itself, once — and again on `/check` —
  with `auto_check_in` on, and tells you what it found, and any row it could not read; Sunday to
  Wednesday only), else from ZUJ's codes in Moodle, `schedule.json`, or the ك at the end of
  the Moodle course name; Present as soon as the instructor opens it, checked on Moodle, with a screenshot of your row as
  proof — or a 🚨 with the reason, the page and a button to check in by hand.
- Every day at noon, one message with every open assignment, quiz and Cambridge One task, closest
  first, until it is done; anything due within a day comes first under a loud 🚨 LAST DAY heading.
- Your mark on a quiz or an assignment is told the moment Moodle shows it on the activity's own page
  (🎉 Grade Posted, with a picture of the page); a corrected mark is told again.
- Your marks are found in PDF files too, in a new version an instructor uploads over a file, in a
  file attached to a forum post, in a line of text and in lists typed with Arabic digits.
- The transcript counts your degree from your own study plan on the portal — any major, any plan
  year — instead of a number typed into `schedule.json`: the plan's hours, passed, this term (and
  how many are retakes), failed and not retaken yet, and what is left now and after this term. A
  guest look-up gets the same from the guest's plan.
- 📝 Placement Exams in the transcript's summary and in Remaining Courses (and a guest's): the
  Arabic, English and computer-skills exams from the plan's remedial courses — exempt, or a course
  to take on top of the plan's hours, with those hours said apart from the degree's.
- 📚 Remaining Courses under the transcript (and a guest's): what the plan still asks for, group by
  group; an elective group lists what can be chosen.
- 📝 Coursework Total in a course's panel (⚙️ Course Adjustments): type your marks before the final
  once, as `42/60`, and the panel shows the best mark the course can still end on and what the
  final must bring to pass. It replaces the Set Syllabus and Enter Marks buttons.
- Grade Needed knows what a course can still reach: with its coursework total (30 of 50), it shows
  🔝 Best possible: 80, asks that course for no more
  than that and the other courses for the difference, and says a target is out of reach from the
  real ceilings.
- Upcoming Tasks lists every open task: Cambridge One assignments and tasks without a due date too.
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1, adapted) with a private way to report.
- A pull request template with the checks the repository relies on.
- An "unofficial, use at your own risk" notice in both READMEs.

### Changed
- Messages are shorter: what an instructor wrote is in the picture, not typed out again under it
  (the wording is sent only when there is no picture or file). A forum post or announcement arrives
  as a picture of the post. An edit says what changed — *Was* / *Now*, line by line — instead of
  repeating the whole text.
- A file that looks like a marks list in which your mark was not found (a scanned PDF, or your
  number is not in it) says so, so you open it.
- A transcript is one message — the screenshot with the summary — with ✅ Courses Taken and
  📚 Remaining Courses as buttons, instead of a second long message with every semester.
- `scripts/windows_recovery.ps1` is safer to hand to other people: by default it only stops Windows Update
  from restarting the PC while you are signed in; automatic sign-in (`-AutoSignIn`) and the lock task
  (`-LockAfterSignIn`) are opt-in; `-Preview` shows every setting it would change without changing or
  needing administrator rights; it asks you to type YES (`-Yes` skips it); it tests that the account really
  has a blank password (`PasswordRequired = False` does not mean that); it now sets and, with `-Undo`,
  restores the "only Windows Hello" setting that made Windows ignore automatic sign-in. The READMEs explain
  the three ways to run the project (scheduled tasks, by hand, tasks plus this script) and why none of it
  is dangerous.

### Removed
- 📖 System Guide: the button, its five pages and `guide.py`. The guide is the README and
  `docs/REFERENCE.md`; `/help` says where they are.
- The date line above the first message of each day and the 11:59 PM "Daily Recap" (and the
  next-morning catch-up): they filled the chat on quiet days. Only real news, lecture alerts and
  reminders are sent now.
- The optional morning overview (`morning_summary_hour` in `schedule.json`): it was off by default, listed online
  lectures only and duplicated the reminder an hour before each one. A `schedule.json` that still has the line is
  told so — delete the line.
- The Lecture Links screen and `/setlink`: a meeting link only matters on the lecture alert, which finds
  it in the course by itself.

### Fixed
- An assignment whose due date had already passed when it appeared (a date left over from last year's
  copy of the course) is listed in Upcoming Tasks and the noon digest for as long as Moodle still accepts
  a submission, and one handed in after its date is no longer shown as pending.
- The reminders list keeps an Arabic note, the course and the time on lines of their own.
- A picture of a quiz or assignment page no longer comes out blank white: on those pages the
  wrapper around the content is the floating one, and it was hidden with the floating widgets.
- A course the university renames in Moodle mid-term keeps its timetable, instructor and folder:
  another section tag (`-Sec12-`) or the same words in another order are recognised, and any other
  new name is tied to the course by its Moodle id, which does not change (`course_names.json`).
- The transcript and the balance carry their own way back (🔙 Academic Record · 🏠 Main Menu); the
  menu is no longer repeated under them, and each course list ends with the other list.
- When a check crashed on a bug you were told, but never that it works again: the first run that
  goes through now says so, once.
- A broken project file (a stray space in `bot.py` once kept the bot from starting after a Windows
  restart) is now told the moment it happens — file, line and how to restore it — instead of when the
  bot fails to start hours later; the "bot isn't responding" alert names that cause too.
- A check no longer stops when Windows refuses for a moment to save its state (the file was open
  elsewhere, e.g. in an antivirus scan): the save waits a little and tries again.
- Quizzes had no date and no reminders: this Moodle lists a quiz by its closing event, which was
  ignored. A quiz now has its opening and closing times, and one you have attempted stops reminding.
- A quiz you had taken stayed "not attempted": Moodle 5 lists attempts in a different block than the
  one that was looked for. It is read after the quiz closes too.
- A reminder for something published less than a day ahead said "in 24 hours"; it says the time
  really left. Every reminder sent is written to the log.
- A finished Cambridge One assignment stayed in the open tasks: an activity opened again after it
  was handed in, or one waiting for the teacher's mark, did not count as done. Handed in once is
  done, as on Cambridge's own Completed list; progress reads "8 of 10 activities done — 2 left".
- The two-minute look at Moodle crashed when Moodle answered with one error object instead of its
  list of answers; that now counts as a failed look, tried again at the next one.
- The same items were announced as new again and again: when the portal dropped a connection the
  course was read through the browser, which has no section descriptions, so they were forgotten and
  "new" on the next check. What that read lacks is now kept, and an item that was announced once is
  never announced as new again.
- "Content Updated" arrived over and over for a block that holds files or assignments: the theme's
  own icons carry a cache number in their address, which counted as an edit whenever the portal
  cleared its cache. Only pictures of the content itself count now.
- The picture of an edited sub-section showed the whole course page; it shows that block only.
- Names with `&` in them read `&amp;`.

### Security
- `certifi` is pinned to a release newer than 2026.10.18 (pip-audit: PYSEC-2026-4320): the older
  bundle trusted a root certificate whose intermediate certificates were revoked after their private
  keys leaked, which would let someone on the network path impersonate a site to `requests`.

## 1.0.0 - 2026-10-28

Published under the MIT license; its release was withdrawn when the license changed in 1.1.0.

First public release.

### Added
- Moodle monitoring every 15 minutes: new files, assignments, quizzes, announcements and forum posts, each
  with its full text and a screenshot; course files saved into a tidy folder per course.
- Deadline reminders 24 h and 1 h ahead, online-lecture alerts with a Join button, attendance check-in,
  and personal reminders.
- Grades and GPA: transcript and balance on demand, a "grade needed" planner, and Finals Watch.
- Microsoft sign-in (including 2FA) relayed to your phone, a bot that restarts itself, and alerts when something
  needs attention.
- Optional Cambridge One watching for English courses, with automatic sign-in when credentials are set.
- A double-click installer (`install.bat`), a USB backup helper (`backup_usb.bat`), and `doctor`, which
  checks a setup.
- English and Arabic READMEs, with previews drawn from invented sample data.

[Unreleased]: https://github.com/Humam-Taibeh/UniNotifier/compare/v1.4.1...HEAD
[1.4.1]: https://github.com/Humam-Taibeh/UniNotifier/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/Humam-Taibeh/UniNotifier/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/Humam-Taibeh/UniNotifier/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/Humam-Taibeh/UniNotifier/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/Humam-Taibeh/UniNotifier/releases/tag/v1.1.0
