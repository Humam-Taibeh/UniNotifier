"""
Settings for the scheduled check: credentials from .env, and the timings,
limits and thresholds the other parts of the check use.
"""

import logging
import os
import re

from dotenv import load_dotenv

from uninotifier import paths

log = logging.getLogger("uninotifier")


# Load explicitly from the script's own directory: a scheduled task's
# working directory is not this folder.
load_dotenv(paths.ENV_FILE)


USERNAME = os.getenv("ZUJ_USERNAME")


PASSWORD = os.getenv("ZUJ_PASSWORD")


STUDENT_ID = os.getenv("STUDENT_ID") or os.getenv("PORTAL_USERNAME") or ""   # for finding your marks in files


ATTACHMENT_MAX = 25 * 1024 * 1024            # bytes of a forum post's attachment kept and read for your mark (what the app opens; a bigger one: skipped)


LOCK_STALE_SECONDS = 30 * 60                 # ... or at once, when the PID in it is gone


EXIT_BUSY = 3


ERROR_ALERT_COOLDOWN = 6 * 3600  # seconds between repeats of the same error alert


# A check that fails on the network is retried within the same run, after
# these pauses, before the run counts as failed (each request is also retried,
# see httpctx.py). The scheduler's 15-minute limit leaves room for all three.
SCAN_RETRY_SECONDS = (20, 60)


# Consecutive failed runs before an error is reported. A run is a minute apart, but after a failed run the next
# ones wait FAILURE_BACKOFF_SECONDS, so a count of N means about N * 5 minutes of failing: the same wait as before
# (a network problem for 45 minutes, a bug or a layout change for 30). A single blip heals itself.
FAILURE_BACKOFF_SECONDS = 5 * 60
ALERT_AFTER_FAILURES = {"network": 9, "unexpected": 6, "mfa": 1, "login": 1, "maintenance": 1, "signin": 1,
                        "layout": 6}


# A notification that could not be sent is tried again on the next run. One that still fails
# after this many runs in a row (the app's file refusing it, not a blip) is reported.
UNDELIVERED_ALERT_RUNS = 45


SITE_NAME = "e-learning portal"


MAINTENANCE_FOLLOW_UP = "Checks carry on every few minutes — I'll tell you when it's back."


NETWORK_ERROR_RE = re.compile(
    r"net::ERR_|NAME_NOT_RESOLVED|INTERNET_DISCONNECTED|Timeout|timed out|"
    r"Connection(Error|Reset|Refused|Aborted)|getaddrinfo|Max retries exceeded", re.I)


REMINDER_WINDOWS = (("24h", 24 * 3600), ("1h", 1 * 3600))


# Marks of assignments and quizzes, read from their own pages (scan.check_grades)
GRADE_CHECK_SECONDS = 50                 # while there is no mark yet (under the one-minute run slot, so every run looks)
GRADE_OLD_AFTER_SECONDS = 14 * 86400     # ... for this long after the task; a mark still missing then is looked for
GRADE_OLD_CHECK_SECONDS = 110            # every other run
# A task handed in (a quiz attempted) is read again after DONE_RECHECK_SECONDS; on every run within
# DONE_WATCH_SECONDS of its due time, when taking it back would leave no time to notice. One still to do, and a
# new one, on every run.
DONE_RECHECK_SECONDS = 5 * 60 - 10       # under five one-minute run slots
DONE_WATCH_SECONDS = 3600
GRADE_RECHECK_SECONDS = 24 * 3600        # once there is one: has it been corrected?
HIDDEN_CHECK_SECONDS = 3600              # a task off its course page: is it hidden? (back on the page needs no asking)
GRADE_WATCH_SECONDS = 45 * 24 * 3600     # how long after the due / closing time a mark is waited for


# Microsoft verification asked in the app: an unanswered attempt is
# retried automatically at most hourly and never at night, so an ignored
# request can't turn into a stream of Authenticator pushes. A manual check
# (the bot sets UNINOTIFIER_MANUAL=1) always tries immediately.
MFA_RETRY_SECONDS = 3600


MFA_QUIET_HOURS = (0, 7)   # local time, [start, end)


MANUAL_RUN = os.getenv("UNINOTIFIER_MANUAL") == "1"


TEACHERS_REFRESH_SECONDS = 7 * 86400
TEACHERS_RETRY_SECONDS = 6 * 3600            # after a refresh that could not read any course's page


# A lecturer re-uploading a file is rare, but every run used to ask the portal about EVERY archived
# file (one HEAD request each: ~10 s of a 29 s run). Now each file is asked about once per
# FILE_PROBE_SECONDS, its turn spread over the runs (scan.probe_due) so no run is the heavy one.
# A manual check asks about all of them.
SCAN_SLOT_SECONDS = 60               # the scheduler's period: a "run slot"
FILE_PROBE_SECONDS = 15 * 60


# Speed: a check reads the portal over plain HTTP, a few requests at a time,
# and starts the browser only when it must. The activity-index "deep check"
# (which needs rendered pages) confirms nothing was missed every few hours
# instead of every run — it has never found anything the activity tree lacked.
HTTP_WORKERS = 4


DEEP_CHECK_SECONDS = 6 * 3600


# Screenshots: one long image per item, rendered at 2x and kept as it is,
# so text stays sharp when zoomed. Chromium can't render an image taller than ~16k device pixels, so
# only a taller block is cut — into as few equal parts as possible.
VIEWPORT = {"width": 1100, "height": 900}


SCALE = 2


MAX_SHOT_HEIGHT = 8000   # CSS px per image (x SCALE = 16000 device px)


MAX_SHOT_PARTS = 6
