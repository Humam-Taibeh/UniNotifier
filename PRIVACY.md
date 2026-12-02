# Privacy

UniNotifier runs on **your own PC**, for you. There is no UniNotifier server and no account with the
developer: nothing you type, and nothing the bot reads, is sent to the developer or to anyone else.
Each student who installs it runs their own copy, with their own data.

This is a plain-language notice of what the program does with data. It is not legal advice.

## What is kept, where, and who sees it

| What | Where | Who can open it |
|---|---|---|
| Your passwords and the app's tokens (`xoxb-`, `xapp-`, or the Telegram bot token) | `.env` in the project folder | Only your Windows account (the setup limits the file to it); never in Git |
| Your sign-in sessions (Moodle, the portal) | `data\` | Only your Windows account (your user folder); never in Git, never in the backup |
| What the bot found: tasks, grades, your timetable and its picture | `data\` | The same; never in Git |
| Pages and screenshots kept for checking later (portal pages, sign-in steps, check-in pages, lecture links, pinned posts, a maintenance notice) | `data\` (`portal_debug\`, `mfa_debug\`, `checkin_pages\`, `lecture_link_shots\`, `reminder_shots\`, `maintenance_snapshot.png`) | The same; never in Git |
| Logs | `data\logs\` | The same. Every value from `.env` is masked in them |
| With the web app on (`WEB_APP=true`): the devices you paired (only a hash of each one's key and the browser's name) and the last 200 messages it sent you, as plain text, for its Inbox | `data\web_auth.json`, `data\web_feed.json`; for notifications, this PC's push key and each device's push address (`data\web_push_key.pem`, `data\web_push.json`) | The same; never in Git. The app is served on this PC only and opens only on devices you paired |
| The messages it sent you (marks, balance, screenshots) | your own Slack workspace (or Telegram chat) | You — like any message you receive there; Slack or Telegram stores it on their servers |
| The course files it downloads | `ARCHIVE_ROOT` (`Documents\University` by default) | Your Windows account |
| The optional backup | your own **private** GitHub repository | You. Only `saved_items.json`, `gpa.json` and `reminders.json`, added by name: never a session, a cookie or a password |

With phone notifications on, each message also goes, encrypted for your device alone, to that device's push service
(Apple for an iPhone), which carries it and cannot read it.

What leaves the PC, and to whom: the sign-ins go to the university's own sites (Moodle, Microsoft,
the portal, the exams site) and to Cambridge One, and the messages to **your** Slack app (or Telegram bot),
which answers only you — `SLACK_USER` in Slack, your own Telegram Id in Telegram. What you type to the app is
never written to disk. The optional health check (`HEALTHCHECK_URL`) receives only a short status — how many
courses and items a check read and how long it took, that the portal is under maintenance, or an exit code —
never a name, a mark or a message. Update Now downloads new code only from the address you cloned.

## Why

Each item is kept for one reason: to tell you what is new without telling you twice (what the bot found),
to sign in without asking you every time (the sessions), to show you a page as it was (the screenshots),
and to find out what went wrong when something does (the logs and the kept pages). Nothing is used for
anything else, and nothing is collected about how you use the bot.

## How long it is kept

- **Logs:** a log starts a new file at 2 MB and the last four are kept — about 10 MB per log; older lines are gone.
- **Daily copies of the bot's state** (`data\backups\`): one per day for 14 days, plus the latest.
- **The portal session:** reused for up to 15 minutes after its last use, and deleted when a read fails.
- **Portal pages kept for checking** (`portal_debug\`): the latest page of each section; each read replaces it.
- **The web app's Inbox** (`web_feed.json`): the last 200 messages; older ones are dropped. A paired device is
  forgotten after 90 days without a visit, or when you sign it out.
- **Everything else in `data\`, your course files and your Slack or Telegram messages:** until you delete them.

## Deleting everything

1. Remove the scheduled tasks: `powershell -ExecutionPolicy Bypass -File scripts\remove_tasks.ps1`.
2. Delete the project folder. That removes `.env`, every session, the logs and everything in `data\`.
3. Delete your archive folder (`ARCHIVE_ROOT`) if you no longer want the course files.
4. In Slack, delete the app (api.slack.com/apps → your app → *Delete App*) and its messages if you want them
   gone; in Telegram, delete the chat and, with @BotFather, the bot.
5. If you made the optional backup, delete that private GitHub repository; if you set `HEALTHCHECK_URL`,
   delete the check on healthchecks.io.

## Other people's data

- **`/guest`** reads a friend's record with their login, once: the login is typed into a private Slack form
  (on Telegram, the message is deleted at once), kept only in memory and never saved, and nothing of theirs is written to `data\`. Use it only with your
  friend's consent.
- **Moodle content** that names other people (forum posts, announcements, an instructor's name) is copied
  to your PC and your chat exactly as Moodle showed it to you. Keep it to yourself as you would on Moodle.

## The law

Jordan's Personal Data Protection Law (No. 24 of 2023) does not apply to a person who processes data for
their own personal purposes, which is how UniNotifier is meant to be used: by a student, for their own
studies, on their own PC. The developer receives no one's data. If you use it in any other way (for
example, for other people as a service), the law's duties may apply to you; get advice first.

Questions about privacy, or a problem you found: see [SECURITY.md](SECURITY.md) for the private way to
report it.
