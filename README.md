<a name="top"></a>

<div align="center">

<img src="docs/images/logo.png" width="96" alt="UniNotifier logo">

# UniNotifier

**Your university, on your phone: the moment anything changes.**

[![Back to profile](https://img.shields.io/badge/%E2%86%90%20Profile-24292f?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Humam-Taibeh)
[![Quick start](https://img.shields.io/badge/Quick%20start-0969da?style=for-the-badge)](#getting-started)
[![Report a bug](https://img.shields.io/badge/Report%20a%20bug-b35900?style=for-the-badge)](https://github.com/Humam-Taibeh/UniNotifier/issues/new/choose)

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)](https://www.microsoft.com/windows)
[![Tests](https://github.com/Humam-Taibeh/UniNotifier/actions/workflows/tests.yml/badge.svg)](https://github.com/Humam-Taibeh/UniNotifier/actions/workflows/tests.yml)
[![Code style: pyflakes clean](https://img.shields.io/badge/code%20style-pyflakes%20clean-brightgreen)](https://github.com/PyCQA/pyflakes)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)](LICENSE)

</div>

## Screenshots

<p align="center">
  <img src="docs/images/preview-app-phone.png" width="100%" alt="The web app in four iPhone frames: Today with the day's lectures, the attendance question and what is due; Courses with each course's mark; one course with its absences and marks so far; and Me with your name, photo and GPA">
</p>

**The app on your phone:** what is next today, your courses with their marks and absences, registration help, and your degree and settings, all in one place. It looks at Moodle and the portal every minute by itself.

<p align="center">
  <img src="docs/images/preview-app-register.png" width="100%" alt="Register for me in four iPhone frames: the courses you hold with your hours and confirmed courses; one course's sections with their days, seats and a clash; the weeks to pick from, the picked one open with what it changes and the one button to register it; and your choices with how many weeks fit them">
</p>

**Register for me:** it watches the portal's seats and registers your courses for you, even while you sleep. See every
section with its days, seats and clashes, edit your week class by class and set the rules that must hold. It changes
nothing until you say yes to a week, or start a watch that registers by your rules.

<p align="center">
  <img src="docs/images/preview-app-more.png" width="100%" alt="The web app in four iPhone frames: Updates with a released grade, a message and new files; the degree plan with this term and next term; Grades with the GPA; and Attendance course by course">
</p>

**Everything else in one place:** updates as they happen, your degree plan (this term, next term and what is left),
your grades and GPA, and your attendance.

<p align="center">
  <img src="docs/images/preview-app-desktop.png" width="100%" alt="The web app on a wide screen: the sidebar, today's lectures and tasks, and the attendance question beside them">
</p>

**On a computer:** the same app with a sidebar and two columns.

*Every picture shows invented sample data: the people, courses and marks are made up.*

## Overview

UniNotifier watches Al-Zaytoonah University of Jordan's Moodle (`elearning.zuj.edu.jo`) from your
own Windows PC and brings everything that matters to the UniNotifier app on your phone: new files,
assignments, quizzes, announcements and forum posts, deadline reminders, online-lecture alerts that open
the meeting, your transcript and balance, and a GPA planner. Every course file is saved into a tidy folder
per course.

It runs quietly in the background through two Windows scheduled tasks, needs no server and no
subscription, and nothing about you ever leaves your PC except what it shows on *your* paired devices.
The installer sets the app up by itself, and it works on every network.

Every behaviour is described in depth in **[docs/REFERENCE.md](docs/REFERENCE.md)**.

## Features

| | |
|---|---|
| 📚 **Everything on Moodle, as it happens** | Files, folders, links, pages, labels, quizzes, assignments, forum posts and announcements, Teams lectures and attendance — each as a sharp screenshot of the item itself, or the file itself, saved on your PC (the app opens one up to 25 MB; a bigger one opens on Moodle), in a short message. An edit says what changed (*Was* / *Now*); re-uploaded files are reported too. |
| 📱 **An app of its own** | UniNotifier on your phone's Home Screen and on the computer, in English or Arabic, light or dark. Four places — Today (your day as a timeline, and *Did you attend?* in one tap), Courses (everything about one course on one page: absences, marks, what is due), Updates, and Me (grades, *What do I need?*, the degree plan, reminders, attendance, transcript and balance, settings). Only devices you pair yourself get in. The installer sets it up, Tailscale included, so it opens from anywhere and sends phone notifications even when it is closed. |
| 💬 **Moodle messages, never missed** | A doctor's message on Moodle, or a notification from the bell (an assignment graded, a quiz opening), reaches the app usually within a minute or two, with the text and a link that opens it on Moodle — even when the phone's Moodle app stays silent. It reads nothing extra: it rides on the one-minute look. |
| 🗂️ **A tidy archive** | Every file lands in `<Course>\01_Lectures`, `02_Assignments` or `03_Exams`, never twice; an instructor's new version takes its place and the old one moves to `_Old_Versions`. |
| 📅 **Your timetable, read and drawn for you** | With the portal login in `.env`, the bot reads your weekly timetable from the registration portal by itself — every day, time, section, room and mode — builds its lecture alerts from it, and draws it as a picture and a PDF for the app's timetable. No file to write; a `schedule.json` or a timetable picture of your own still wins. |
| ⏰ **Deadlines & lectures** | Assignment and quiz reminders 24 h and 1 h ahead (stopped by your submission, or by the instructor hiding the item), and every open task — Cambridge One too — listed in the app; online-lecture alerts an hour before and at the start, opening the meeting itself — and, if you switch it on, automatic attendance check-in with a screenshot as proof (or an alert to do it by hand). At the end of a term it asks whether you have finished your lectures, and stops their alerts if you say so. Checking in does not replace attending: [you must be in the lecture](#disclaimer). |
| 📌 **Your own reminders** | The bell on any update, or a note you type — for the next campus day, before the next lecture, or any time you pick; told at the exact minute, and an exam three times (a day, an hour, and when it starts). |
| 🎉 **Your marks, found for you** | The mark of a quiz or assignment the moment Moodle shows it, with a picture of the page; and your row in any marks file an instructor uploads (Excel, Word, PDF, text) — found by the `STUDENT_ID` in your `.env`. A marks file it could not read says so. |
| 📊 **Grades & GPA** | Grade Needed for a semester or cumulative target; enter a course's coursework total once (42 of 60) to see the best mark it can still reach and what the final needs. Transcript and balance when you ask, Finals Watch announcing each released grade. |
| 🎓 **Your degree, from your own plan** | The transcript counts your study plan as the portal lists it — any major, any plan year: hours passed, this term, failed and not retaken, left now and after this term, the placement exams, and everything still to take, group by group. A guest look-up does the same for a friend. |
| 🗓️ **Planning ahead** | **Degree plan** splits the hours you have left over the terms ahead (12–18 a regular term, up to 21 in your graduation term, 6 or 9 in a summer, 12 in your last one) and says which term you finish in; this term's courses count as passed and nothing is saved. For the term itself, **Register for me** shows the courses you can take and why the others are not open to you yet, and the bot tells you when the portal's registration opens. It changes nothing until you say yes to a week, or start a watch that then registers by itself a week that meets your rules (`AUTO_REGISTER`, off by default). |
| 📝 **Midterm marks, the moment they appear** | With the portal login set, the bot reads the exams site (`exams.zuj.edu.jo`, the same sign-in) every minute and sends each mark as it appears — the exam, the mark out of its maximum, the percentage — and tells you if a mark is changed later, or taken off again. It starts by saying which courses already have a mark and which it is waiting for. |
| 🎒 **Absences, counted for you** | After your last lecture of the day the app asks whether you went (once more at 10 PM if you did not answer), keeps the count per course, and warns you before a course's absence limit. With the portal login it also tells you when your tuition balance changes and when course registration opens. |
| 🛡️ **Quiet and self-healing** | Plain-HTTP checks every minute, retries, maintenance detection, Microsoft 2FA answered in the app, a bot that restarts itself, and alerts when something needs you. |

## Tech stack

| Area | Technology |
|---|---|
| Language | Python 3.11+ |
| Portal sign-in and browser automation | Playwright (Chromium) |
| The app | its own web app (a Home Screen app with Web Push), reached from anywhere through Tailscale Funnel |
| Reading course files and marks | openpyxl, xlrd, python-docx, pypdf, lxml |
| Scheduling | Windows Task Scheduler |
| Quality | Offline test suite and pyflakes in GitHub Actions on Windows, CodeQL, dependency review |

## Getting started

UniNotifier lives on **your own Windows PC** and reaches you in the **UniNotifier app**: an app on your
phone's Home Screen (and on the PC), with notifications, in English or Arabic. **You paste one line**, the
installer sets up everything — the app's way to your phone included — asks you a few short questions, and checks
each step before it goes on. It takes about 15 minutes, once.

> **While you type a password in the installer, nothing appears on the screen.** That is normal: it is
> hidden so nobody can read it over your shoulder. Type it, then press **Enter**. To paste in the installer's
> window, **right-click** (in newer windows **Ctrl+V** works too).

### Before you start

- A **Windows 10 or 11** PC that is on and online for most of the day. UniNotifier runs on it: while the PC is
  off or asleep nothing is checked (it catches up when it wakes). Windows in **S mode** cannot run it.
- Your **university Microsoft account** — the e-mail and password you open Moodle with — and your phone, if
  Microsoft asks you to approve sign-ins.
- Your phone (iPhone with iOS 16.4 or newer, or Android).

### Step 1 — Paste one line

1. Press the **Start** button, type `PowerShell`, and open **Windows PowerShell** (a blue or black window where
   you type commands).
2. Copy this line, paste it into the window (**Ctrl+V**, or right-click) and press **Enter**:

```powershell
irm https://github.com/Humam-Taibeh/UniNotifier/raw/main/scripts/get.ps1 | iex
```

It gets **Git** and **Python** if your PC does not have them (press **Yes** if Windows asks to allow it),
downloads UniNotifier into a folder named `UniNotifier` in your user folder, and starts the installer. The
first time it takes a few minutes. Wait until it says **"UniNotifier setup - four short questions"** — then go
on below. It installs the latest release.
The line runs [scripts/get.ps1](scripts/get.ps1); you can read it first. Running the line again is
safe: it updates the copy and keeps everything you typed.

<details>
<summary><b>Without the one line</b> — install Python and Git yourself</summary>

<br>

1. Install **[Python](https://www.python.org/downloads/)** 3.11 or newer with its default choices (tick **"Add
   python.exe to PATH"** if you see it).
2. Install **[Git for Windows](https://git-scm.com/download/win)** with its default choices, then open
   PowerShell again.
3. Type these four lines, pressing **Enter** after each one:

```powershell
cd $HOME
git clone https://github.com/Humam-Taibeh/UniNotifier.git
cd UniNotifier
.\install.bat
```

This takes the newest code, which can be ahead of the latest release; the one line above takes the release.

> **Use `git clone`, not Download ZIP:** only a cloned copy is told about new versions and fixes and can install
> them with one tap (see [Updating](#updating-pausing-uninstalling)). Keep the project in your user folder, not
> inside OneDrive: syncing breaks it.

</details>

### Answer four questions

The app opens on your phone from anywhere — at home, at university, on mobile data. For that, the installer
sets up **Tailscale** for you: a free, well-known service that gives your PC its own private web address.
Only the UniNotifier app is shared through it, nothing else on your PC, and only phones you pair yourself can
open it.

**Step 2 — Your university account.**
- *1/4 Your university e-mail*: type it (for example `202312345@std-zuj.edu.jo`) and press **Enter**.
- *2/4 The password of that e-mail*: type it (nothing shows on the screen) and press **Enter**.
  Typing only your university number also works. If the password is wrong, the installer asks for it again when it
  signs in (step 5).

**Step 3 — The registration portal (optional, but recommended).**
- *3/4 The registration portal*: type your portal user name (usually your university number) and press
  **Enter**, then its password. With it, UniNotifier reads your timetable by itself, and shows your transcript,
  balance and marks. (Press **Enter** at the password to skip it — you can add it later.) The installer tries this
  password after signing in to Moodle, and asks again if the portal refuses it.
- *"Check you in to your ONLINE lectures automatically?"* — press **Enter** for no, or type `y` for yes. Read
  the note on the screen first: a check-in by the bot does not replace being in the lecture.

**Step 4 — Your phone (Tailscale).** The installer says *4/4 Your phone* and does these one after another:
1. *"Tailscale is not on this PC yet. Install it now?"* — press **Enter** (yes). If Windows asks
   **"Do you want to allow this app to make changes?"**, press **Yes**. Wait until it says
   `[ OK ] Tailscale is installed.`
2. **A page opens in your browser to sign in to Tailscale.** Use **your own** account: **Google** is the easiest,
   and GitHub or a personal Microsoft account also work. **Do not use your university e-mail:** Tailscale puts
   everyone who signs in with the same university into one shared network, where other students' devices can try
   to reach your PC. (The installer tells you if that happened and offers to switch.) If Tailscale asks
   to **Connect** this device, press it. Then go back to the installer's window — it goes on by itself.
   (No page opened? The window shows a link starting with `https://login.tailscale.com/` — hold **Ctrl** and
   click it.)
3. **The first time only**, Tailscale writes a link in the window to switch on its sharing (*Funnel*, and
   *HTTPS*). Hold **Ctrl** and click the link, press **Enable** on the page that opens (once or twice), and go
   back to the window. It goes on by itself.
4. It ends with `[ OK ] Your app's address: https://…ts.net` — your app's own address.

If this step stops half-way, nothing you typed is lost: double-click `install.bat` again and it goes on from here.

**Step 5 — Sign in to Moodle and switch it on.** The installer checks your answers, then asks *"Sign in to
Moodle and switch UniNotifier on now?"* — press **Enter**.
1. A browser window opens on the Microsoft sign-in. If Microsoft asks, approve it on your phone (the
   Authenticator app or the code by SMS). The window closes by itself.
   The first time, Microsoft may ask you to set up this protection or to change your password: do it in that
   window (it waits 15 minutes). After a password change, the installer asks you to type the new one.
2. *The first check* records what is on Moodle now, quietly (a minute or two). Nothing is announced: only what
   appears from now on is.
3. *Your timetable* is read from the registration portal (about a minute), if you gave its password.
4. *Switching it on* starts UniNotifier in the background, now and every time you sign in to Windows, and puts a
   **UniNotifier** icon on your desktop.

**Step 6 — This PC.** A sleeping PC checks nothing, so the installer asks *"Keep it awake while it is plugged
in?"* — press **Enter** (the screen still turns off). On a laptop, leave the charger in. Then it may open
[Tailscale's machines page](https://login.tailscale.com/admin/machines): press the three dots beside your PC →
**Disable key expiry** (otherwise Tailscale signs the PC out after some months), and press **Enter** in the
installer's window.

**Step 7 — Pair your phone.** The installer shows a **square code** (a QR code) and a link under it.
1. Open your phone's **Camera** and point it at the square. Tap the link that appears.
   (The camera does not react? Send the link to yourself — for example in WhatsApp Web — and tap it on the
   phone.) The link works for 10 minutes, once.
2. The page says **Pair this device**. Press **Pair this device**. The app opens.
   (Opened inside WhatsApp or another app? Open the page in Safari or Chrome before pressing: the link works once.
   *"This site can't be reached"*? A new address takes up to 10 minutes to work the first time: wait, then type
   `n` and **Enter** in the installer's window for a new code.)
3. Press **Enter** in the installer's window: it says `[ OK ] Your device is connected.`

**Step 8 — Put it on your Home Screen and turn on notifications.**
- **iPhone** (in **Safari**): press the **Share** button (the square with an arrow) → **Add to Home Screen** →
  **Add**. Close Safari and open **UniNotifier** from your Home Screen — notifications only work from there.
- **Android** (in **Chrome**): press the menu **⋮** → **Install app** (or **Add to Home screen**) → **Install**,
  then open **UniNotifier** from your Home Screen.
- In the app, open **Me → Settings**, and under **Notifications** turn on **Phone notifications**. When the
  phone asks, press **Allow**.
- Press **Enter** in the installer's window: a test message arrives on your phone.

**That's it.** Everything UniNotifier finds now reaches the app, with a notification. A step you skipped is never
lost: the **UniNotifier** icon on your desktop does it any time.

### The UniNotifier menu

Double-click the **UniNotifier** icon on your desktop (or `UniNotifier.bat` in the project folder), type a number
and press **Enter**:

| Number | What it does |
|---|---|
| **1** | Connect a phone, a tablet or another laptop |
| **2** | Check that everything works, and say what to do if not |
| **3** | You changed your university password (or the portal's): type the new one |
| **4** | Change your answers: portal login, phone, automatic online check-in (**Enter** keeps each one) |
| **5** | Restart UniNotifier |
| **6** | Stop UniNotifier from running on this PC (your files stay; **5** starts it again) |

> The first check never floods you: everything already on Moodle becomes the baseline. Only what appears
> afterwards is announced.

<details>
<summary><b>Installing by hand, step by step</b> — if you prefer it, or the installer stopped</summary>

<br>

**a. The private Python environment** (in the project folder):

```powershell
py -3 -m venv .venv
```

`.venv` is a private copy of Python for this project only; nothing is installed system-wide.

**b. The packages and the browser:**

```powershell
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install --no-deps -e .
.venv\Scripts\python -m playwright install chromium
```

`requirements.txt` pins the exact package versions UniNotifier is tested with; the third line installs
UniNotifier itself, and the last one downloads the headless Chromium (~150 MB) used to sign in and take
screenshots.

**c. Your settings** — the same questions the installer asks:

```powershell
.venv\Scripts\python -m uninotifier.setup
```

It writes `.env` for you. Every setting is also explained in that file, if you ever want to change one
by hand; an empty value means "off". Course files go to `Documents\University` unless you set another
folder in `ARCHIVE_ROOT` (`%USERPROFILE%` works there).

**Your timetable needs no file** when the portal login is set: the bot reads it from the registration
portal by itself, tells you what it found, and draws it for the app's timetable (press **Read from the
portal** in the app whenever your courses change). Without the portal login — or to write the timetable your own
way — make a `schedule.json`; one you wrote always wins over the portal's:

```powershell
copy schedule.example.json schedule.json
notepad schedule.json
```

Replace the example classes with your own week: for each class its day, start and end
time (24-hour), English and Arabic course name, section, and mode (`In-Person`, `Online` or
`Activity`). Online classes get lecture alerts. Optionally put a timetable picture of your own in
`assets\` as `Weekly_Academic_Schedule.pdf` / `Weekly_Schedule.png` — it is shown instead of the drawn
one (see [assets/README.md](assets/README.md)).

**d. Let the doctor check everything:**

```powershell
.venv\Scripts\python -m uninotifier.doctor
```

```
[ OK ] Python 3.12.7
[ OK ] Settings (.env): everything required is filled in
[ OK ] Timetable: read from the portal - First Semester 2026/2027, 12 weekly classes
[ OK ] Course files are saved to C:\Users\you\Documents\University
[ OK ] Chromium for Playwright is installed
[ OK ] The app: https://your-pc.example.ts.net
[ OK ] 1 device(s) paired with the app
...
All set.
```

Every `[FAIL]` line comes with an arrow telling you exactly what to do.

**e. First sign-in, first run, and switch it on:**

```powershell
# 1. sign in to Moodle once, in a visible browser window (approve Microsoft on your phone if asked)
.venv\Scripts\python -m uninotifier.tools.login_refresh

# 2. the first check: records what is on Moodle now, quietly, and says "monitoring activated"
.venv\Scripts\python monitor.py

# 3. a test message, to see it arrive in the app
.venv\Scripts\python -m uninotifier.doctor --send

# 4. switch it on: the one-minute check and the always-on bot, as Windows scheduled tasks
powershell -ExecutionPolicy Bypass -File scripts\setup_tasks.ps1

# 5. pair your phone (a one-time link, 10 minutes)
.venv\Scripts\python -m uninotifier.web pair
```

`setup_tasks.ps1` finds the project and its `.venv` by itself, runs the doctor once more, and
registers both tasks for your Windows account — no administrator rights needed:

| Task | Runs | Settings |
|---|---|---|
| `UniNotifier` | `monitor.py` every minute | catches up right after the PC wakes, waits for the network, one run at a time, 15-minute limit, runs on battery; after a failed run it waits five minutes |
| `UniNotifier_BotListener` | `bot.py` at every sign-in, and right now | no time limit, restarted every minute if it fails, runs on battery |

</details>

## Everyday use

Everything is in the app, on four tabs: **Today** (your day as a timeline, *Did you attend?*, what is due),
**Courses** (each course on one page: absences, marks, what is due), **Updates** (every message, newest first,
with its file or link) and **Me** (grades and GPA, *What do I need?*, the degree plan, registration, reminders,
attendance, your record from the portal, and **Settings**). Moodle and the portal are looked at by
themselves, so there is no check button; press **Read from the portal** when you want your transcript,
balance and timetable fresh.

Only you get in: the app opens only on devices you paired yourself. A device you lose, or no longer use, is
signed out in **Me → Settings → Devices**.

## Optional extras

**Registration portal** — set `PORTAL_USERNAME` / `PORTAL_PASSWORD` for your timetable, Transcript,
Balance, Midterm Watch and Finals Watch. With them, the bot signs in to the university's sites by itself
only at these times — each look is one ordinary sign-in with your own account, and only reads:

| What | How often |
|---|---|
| your timetable (the portal's home page) | once a semester, and again when you press Read from the portal |
| Midterm Watch (`exams.zuj.edu.jo`) | every minute, while it is on |
| the tuition balance | every 30 minutes |
| whether course registration has opened | every minute |
| Finals Watch | every 15 minutes, all year |
| Transcript and Balance | when you ask |

**Automatic attendance check-in** — **Settings** in the app, or `AUTO_CHECK_IN=true` in `.env` (the setup
asks you; off by default):
the bot checks you in to every *online* lecture as soon as the instructor opens attendance and sends a
screenshot as proof, or tells you to do it by hand when it cannot. Never an in-person or activity day. It
needs the portal login above, which is how it knows which days are online. **You must still attend: a check-in by the bot does not replace being in the lecture.** It marks you
Present whether or not you attend, so switch it off for a lecture you will miss; your attendance is always
what your instructor decides (see [DISCLAIMER.md](DISCLAIMER.md)).

**Mark as done by itself** — **Settings** in the app, or `AUTO_MARK_DONE=true` in `.env` (off by default):
when the bot has saved a
new file, opened a new link or read a new page for you, it ticks *Mark as done* on Moodle. Your
instructor's completion report then shows it as done, so it is your choice. Without it, every such
update in the app still has a Mark as done button you can press yourself. Assignments, quizzes, forums
and other work of your own are never ticked.

**Health monitoring** — a free [healthchecks.io](https://healthchecks.io) account tells you when your
PC is off or the program stopped. Create two checks and put their ping URLs in `HEALTHCHECK_URL`
(period 15 min, grace 45 min) and `BOT_HEALTHCHECK_URL` (period 5 min, grace 15 min).

**Off-PC backup of your state** — keep a copy of your tracker, GPA plan and reminders in a
**private** GitHub repository of its own (create an empty private repo first):

```powershell
.venv\Scripts\python -m uninotifier.gitsync --init https://github.com/<you>/<private-repo>.git
```

From then on every check commits and pushes changes to `saved_items.json`, `gpa.json` and
`reminders.json` — never sessions, cookies or logs. Run it without a URL for local history only.

**Cambridge One** (English courses) — set `CAMBRIDGE_ASSIGNMENTS_URL` and `CAMBRIDGE_UNTIL`, then
sign in once with `.venv\Scripts\python -m uninotifier.cambridge --login`. Cambridge ends a session
after about three days; add `CAMBRIDGE_EMAIL` and `CAMBRIDGE_PASSWORD` and the bot signs in again by
itself, otherwise the app asks you to repeat `--login`. It stops by itself after
`CAMBRIDGE_UNTIL`, or earlier once Cambridge One has answered for two days that your class does not
exist (you are told once, and `--login` turns it back on). If the class only fails to open, it keeps
trying and tells you.

**Surviving Windows restarts (optional — you decide, nothing here runs by itself)**

The bot and the check are two ordinary Windows *scheduled tasks* — `UniNotifier` and
`UniNotifier_BotListener`, visible in Task Scheduler, created by `setup_tasks.ps1` without
administrator rights and removed by `remove_tasks.ps1`. They run while you are signed in. You can:

1. **Use the scheduled tasks** (recommended) — `setup_tasks.ps1`, as in the install steps.
2. **Run it by hand, with nothing installed in Windows** — `.venv\Scripts\python monitor.py` makes
   one check, `.venv\Scripts\python bot.py` starts the bot (it stops when you close it).
3. **Add restart protection to the tasks** — `scripts\windows_recovery.ps1`, below.

`windows_recovery.ps1` is a plain-text PowerShell file you can read in full. Nothing else in the project
calls it, it downloads nothing, uses no network and stores no password. It shows exactly which Windows
settings it will change (with `-Preview` it changes nothing and needs no administrator), asks you to
type `YES`, needs your UAC consent, logs every change in `data\windows_recovery.log` and is fully
reversed by `-Undo`. By default it does one thing: Windows Update stops restarting the PC by itself
while you are signed in. Signing in automatically after a restart is a separate, explicit
`-AutoSignIn`, only for an account that has **no** password (the script checks, and refuses otherwise).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows_recovery.ps1 -Preview   # look first: nothing is changed
powershell -ExecutionPolicy Bypass -File scripts\windows_recovery.ps1            # Windows Update never restarts the PC while you are signed in
powershell -ExecutionPolicy Bypass -File scripts\windows_recovery.ps1 -Undo      # put everything back
```

Details in [docs/REFERENCE.md](docs/REFERENCE.md).

## Where everything lives

| Path | What | In Git? |
|---|---|---|
| `.env` | your settings and passwords (from `.env.example`) | **never** |
| `schedule.json` | a timetable you wrote yourself (from `schedule.example.json`) — optional: without it the bot reads the portal's | **never** |
| `assets\` | a timetable PDF / PNG of your own, or a `logo.png` for the drawn one (optional) | **never** |
| `data\` | everything the program writes: tracker state, Moodle / portal sessions, caches | **never** |
| `data\logs\` | `monitor.log`, `bot.log` — the first place to look | **never** |
| `ARCHIVE_ROOT` (default `Documents\University`) | your course files, per course | outside the project |
| `src\uninotifier\` | the code | yes |
| `monitor.py`, `bot.py` | the two launchers the scheduled tasks start | yes |
| `install.bat` | the double-click installer (runs `scripts\install.ps1`) | yes |
| `UniNotifier.bat` | the menu the desktop icon opens (runs `scripts\menu.ps1`) | yes |
| `scripts\` | `get.ps1`, `install.ps1`, `menu.ps1`, `setup_tasks.ps1`, `remove_tasks.ps1`, `windows_recovery.ps1` | yes |

`data\` and `data\logs\` are created automatically on the first run. You can move the whole
project folder: double-click `install.bat` there again, so the tasks and the desktop icon point at the new place.

## Updating, pausing, uninstalling

**The app tells you when a new release is ready** — once a day the bot looks at the repository you cloned and tells you in **Updates** what is new, in plain words (the developer writes these notes in [NEWS.md](NEWS.md); a notice about a known problem reaches you the same way). In **Me → Settings → New version**, **Update now** installs it and restarts the bot — about a minute, your `.env`, `schedule.json` and data untouched — and the same place looks at once whenever you open it. Only finished releases are offered. Nothing is ever installed without your press, and a version whose code does not load is taken back. This needs a copy made with `git clone`. By hand, it is:

```powershell
# update to the latest release (its tag is on GitHub's Releases page)
git fetch --tags
git merge --ff-only v1.4.1
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m playwright install chromium               # a new Playwright needs its own Chromium
powershell -ExecutionPolicy Bypass -File scripts\setup_tasks.ps1     # restarts the bot on the new code

# pause / resume everything
Disable-ScheduledTask UniNotifier; Stop-ScheduledTask UniNotifier_BotListener
Enable-ScheduledTask UniNotifier; Start-ScheduledTask UniNotifier_BotListener

# remove the scheduled tasks (your settings, data and course files stay)
powershell -ExecutionPolicy Bypass -File scripts\remove_tasks.ps1
```

**Downloaded the ZIP instead of cloning?** `git pull` only works in a clone. Download and extract the
new ZIP, copy `.env`, `schedule.json`, `assets\` and `data\` from your old folder into the new one,
double-click `install.bat` there, then run `scripts\setup_tasks.ps1` from the new folder so the tasks
point at it, and delete the old folder. Or switch to a clone once (*Getting started*, *Without the one line*): every later update is then
the four lines above.

To uninstall completely: choose **6** in the UniNotifier menu (it removes the two tasks), run
`tailscale funnel reset` to close the app's public address (or uninstall Tailscale, if nothing else of yours uses
it), then delete the project folder, the **UniNotifier** icon on your desktop, and your archive folder if you no
longer want the course files.

## Troubleshooting

Start with **2** in the UniNotifier menu (or `.venv\Scripts\python -m uninotifier.doctor`) — it checks everything
and says what to do. Then look at `data\logs\monitor.log` and `data\logs\bot.log`.

| Symptom | Fix |
|---|---|
| *"The password … was refused"* in the app | you changed your university password, or typed it wrong: choose **3** in the UniNotifier menu. After three refusals UniNotifier stops trying, so your account is not locked |
| *"'irm' is not recognized"* | you are in **Command Prompt**: press **Start**, type `PowerShell`, open **Windows PowerShell**, and paste the line there |
| You signed in to Tailscale with your university e-mail | click the Tailscale icon by the clock and sign out, then choose **4** in the UniNotifier menu and sign in with your own account |
| The app stopped opening after some months | Tailscale signed the PC out: open Tailscale (by the clock), sign in again, then disable key expiry (step 6 of *Getting started*) |
| Messages arrive late, or only when you touch the PC | the PC is going to sleep: **Settings → System → Power**, set sleep when plugged in to **Never**; on a laptop keep the charger in, and set closing the lid to *Do nothing* (**Control Panel → Power Options**) |
| *"UniNotifier can't start - some settings in .env need your attention"* | the list under it names each setting; fix `.env` and run the doctor |
| The app does not open on the phone | is the PC on, and UniNotifier running (`Get-ScheduledTask UniNotifier*`)? Is Tailscale running (its icon by the clock)? Choose **4** in the UniNotifier menu: it repeats only the steps still missing |
| The app says it is not paired, or the link says it expired | choose **1** in the UniNotifier menu for a new code (10 minutes, once) |
| No notifications from the app | iPhone: open the app from the Home Screen, not Safari. Then **Me → Settings → Phone notifications**; if the phone refused, allow UniNotifier in the phone's Settings → Notifications |
| The app shows nothing new, or says the bot is not running | is `UniNotifier_BotListener` running? (`Get-ScheduledTask UniNotifier*`) — `data\logs\bot.log` says why it stopped |
| *"running scripts is disabled on this system"* | start the script as shown: `powershell -ExecutionPolicy Bypass -File scripts\setup_tasks.ps1` |
| `No module named uninotifier` | run `.venv\Scripts\pip install --no-deps -e .` **from the project folder** (or double-click `install.bat` again) |
| `Executable doesn't exist … chromium` | `.venv\Scripts\python -m playwright install chromium` |
| Microsoft asks for verification | the app tells you — approve it on your phone (or type the SMS code in the app). Last resort: `.venv\Scripts\python -m uninotifier.tools.login_refresh` |
| The doctor says *"schedule.json still holds the example classes"* | replace them with your own week (*Installing by hand*, c.) — left as they are, the bot would announce lectures you don't have |
| *"schedule.json needs fixing"* in the app | the message lists each mistake; reminders keep using the last good copy until it is fixed |
| Nothing happens after a restart | sign in to Windows — the tasks run while you are signed in; checks catch up by themselves |

## Architecture

```
  UNIVERSITY SITES          YOUR WINDOWS PC                                                                YOU

+----------------------+    +------------------------------------------------+
| Moodle e-learning    |    | monitor.py     task "UniNotifier"              |
| elearning.zuj.edu.jo |<---| every minute: scan > diff > download > alert   |----+
| Microsoft SSO + 2FA  |    | sign-in, screenshots: headless Chromium        |    |
+----------------------+    +------------------------------------------------+    |
                                    |                            |                |
                                    | course files               | state          |
                                    v                            v                |    +----------------+
                            +------------------+    +------------------------+    +----> UniNotifier    |---> your phone:
                            | ARCHIVE_ROOT\    |    | data\  (git-ignored)   |         | app (served    |     alerts, files
                            |  <Course>\       |    |  saved_items.json      |    +<---> from this PC)  |<--- taps, settings
                            |   01_Lectures    |    |  sessions, caches      |    |    +----------------+
                            |   02_Assignments |    |  logs\                 |    |
                            |   03_Exams       |    +------------------------+    |
                            +------------------+                 ^                |
+----------------------+                                         |                |
| Registration portal  |    +------------------------------------------------+    |
| portal.zuj.edu.jo    |<---| bot.py   task "UniNotifier_BotListener"        |    |
| transcript, balance  |    | always on: the app, reminders, lecture alerts, |<---+
+----------------------+    | 2-min Moodle probe that starts monitor.py,     |
| Cambridge One        |    | portal answers kept for the app,               |
| class assignments    |<---| Cambridge One every 30 min (optional)          |
| (optional)           |    +------------------------------------------------+
+----------------------+
```

- **`monitor.py` — the check.** Every minute it reads all your courses (plain HTTP with the
  saved session; Chromium only to sign in and take screenshots), compares them with what it saw
  last time (`data\saved_items.json`), files new documents into your archive, and sends what is new.
- **`bot.py` — the assistant.** Always on: serves the app, sends lecture and reminder alerts on the
  minute, takes a ~1 KB look at Moodle every minute (and starts a check at once when something is
  new), reads the registration portal when you ask and keeps the answer for the app, plus the few
  unattended looks listed under [Optional extras](#optional-extras) (timetable, Midterm Watch,
  balance, registration), and, if you turn it on, watches Cambridge One.
- **The app** is served from your PC to the devices you paired; Tailscale carries it to your phone
  anywhere, and a phone notification goes through the phone's own push service, encrypted for it alone.

## Testing and development

```powershell
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python tests\test_architecture.py          # the whole suite, offline: no portal, no network
.venv\Scripts\python -m pyflakes src tests monitor.py bot.py
```

The suite runs in a throw-away folder with a made-up `.env`, a fixture timetable and no network
(any outside connection fails the run), so it never reads your settings or touches your data — and a
fresh clone passes exactly like a configured PC. Architecture, every module and every behaviour:
**[docs/REFERENCE.md](docs/REFERENCE.md)**.

## Security and privacy

- **Your passwords stay in `.env`** on your PC. It is git-ignored, and every value in it is masked in
  logs and in error alerts.
- **Only your devices.** The app opens only on devices you pair yourself with a one-time link; anyone
  else gets nothing. A lost device is signed out in **Me → Settings → Devices**.
- **No personal file is tracked.** `.env`, `schedule.json`, `assets\`, `data\` and logs are all
  git-ignored, and a test fails if one ever is. Before you `git push`, `git status` should list none of them.
- **It reads; it changes only what you switch on.** On Moodle it presses nothing by itself unless you
  chose it: *Mark as done* for new material (`AUTO_MARK_DONE`) and online-lecture check-in
  (`AUTO_CHECK_IN`) — both off by default. The *Mark as done* button you press yourself always works.
  Assignments and quizzes are never touched. On the portal it only reads, unless you switch on Register
  for me (`AUTO_REGISTER`, off by default), which registers the week you said yes to, or, once you start a watch,
  a week that meets your rules.
- **Your messages stay on your PC.** What the bot sends you — marks, balance, screenshots — is kept on
  your PC for the app's Inbox; a phone notification travels encrypted for your device alone. A friend's
  login for Guest is typed into the app, used once and never saved.
- **What is kept, for how long, and how to delete it all** — see [PRIVACY.md](PRIVACY.md).
- **Unofficial, and yours to use responsibly** — see [Disclaimer](#disclaimer).
- **Found a security problem?** Please report it privately — see [SECURITY.md](SECURITY.md).

## Limitations and roadmap

- **Windows only, and your PC must be on.** The checks run as Windows scheduled tasks on your own PC;
  while it is off or offline nothing is checked, and it catches up when the PC wakes.
- **Al-Zaytoonah University only.** It is built around ZUJ's Moodle, registration portal and exams site
  (and Cambridge One for ZUJ's English courses); another university's sites would need new readers.
- **Unofficial, so a page change can break a reader.** When the university changes a page, the part that
  reads it can stop working until it is fixed. You are told when that happens; it is never skipped quietly.
- **Registration rules are not yet confirmed.** The term-load limits and course conditions **Register for me**
  uses are the author's understanding, not yet checked against the university's regulations; check them with
  the registrar before relying on them.

Where the project stands and what comes next: **[docs/ROADMAP.md](docs/ROADMAP.md)**.

## Disclaimer

UniNotifier is an independent student project that helps a student keep up with their own courses. It is
not affiliated with, endorsed or supported by Al-Zaytoonah University of Jordan, Moodle, Microsoft,
Tailscale or Cambridge. It signs in with *your own* account, the way you would, at a gentle pace.

- **The university's record is what counts.** Your attendance, marks and registration are always what your
  instructors and the university record. Automatic check-in only does what you could do yourself — it
  marks you Present whether or not you attend, so switch it off for a lecture you will miss.
- **You must attend.** Automatic check-in is a reminder-and-button helper, not a replacement for attending.
  Even when the bot has checked you in, you have to be in the lecture. Using it for a lecture you do not
  attend may break university rules, and that responsibility is yours.
- **Your responsibility.** Use it only with your own account (and a friend's only with their consent), in
  line with the university's rules, and at your own risk. It comes with no warranty (see [LICENSE](LICENSE)).

The full text: **[DISCLAIMER.md](DISCLAIMER.md)**.

## Contributing

Want to help? **[CONTRIBUTING.md](CONTRIBUTING.md)** has the rules the tests enforce, on one page. Bugs and
ideas go to the [issue forms](https://github.com/Humam-Taibeh/UniNotifier/issues/new/choose); security
problems go privately through [SECURITY.md](SECURITY.md).

## How it was built

**AI coding tools wrote almost all of the code in this project.** I decide what to build, direct
the tools with requirements and prompts, and refine the result. I am a third-year Artificial
Intelligence student, still building my own programming fundamentals.

## License and legal

[PolyForm Noncommercial 1.0.0](LICENSE): free to use, study, change and share for any noncommercial purpose, with the copyright notice kept. Selling it, or using it in a paid product or service, is not allowed without the author's written permission. Version 1.0.0 was published under the MIT license; everything after it is under this one.

| Document | What it covers |
|---|---|
| [License](LICENSE) | What you may do with the code |
| [Disclaimer](DISCLAIMER.md) | Limits, risks and your responsibility |
| [Privacy](PRIVACY.md) | What is kept, why, for how long, and how to delete it |
| [Security](SECURITY.md) | How to report a vulnerability privately |
| [Contributing](CONTRIBUTING.md) | How to propose a change |
| [Code Of Conduct](CODE_OF_CONDUCT.md) | Expected behaviour |
| [Changelog](CHANGELOG.md) | What changed, by version |

---

<div align="center">

[![Back to top](https://img.shields.io/badge/%E2%86%91%20Back%20to%20top-57606a?style=for-the-badge)](#top)
[![Back to profile](https://img.shields.io/badge/%E2%86%90%20Profile-24292f?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Humam-Taibeh)

</div>
