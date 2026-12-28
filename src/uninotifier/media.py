"""
Smart media handling: decide how each new item should be treated and build
the text of its message for it.

  file      resource / folder      -> download, archive, attach
  link      url module             -> never downloaded; send title + direct link
                                      (🎥 for video hosts, 🔗 otherwise)
  text      label, page, section   -> full formatted text + screenshots
  activity  assign, quiz, forum... -> screenshot of the portal page
  meeting   a Microsoft Teams meeting (teamscheduler) -> details + its join link
  attendance  an attendance activity           -> next session + its check-in
  unknown   unrecognised module type, or a file/link we failed to handle
                                   -> ⚠️ "unclassified item" alert

Every message carries the item's own text (description, label, page body)
in full, and the app offers Mark as done when the activity has one.
"""

import difflib
import re
import time
from datetime import datetime
from urllib.parse import urlparse

from uninotifier import richtext
from uninotifier import schedule
from uninotifier.archive import course_folder_name
from uninotifier.moodle import quiz_times
from uninotifier.notifier import audit_timestamp, escape_md, format_timestamp

# modname -> (emoji, English type label)
CONTENT_TYPE_LABELS = {
    "assign": ("📝", "Assignment"),
    "quiz": ("📋", "Quiz / Exam"),
    "resource": ("📄", "File"),
    "folder": ("🗂️", "File (Folder)"),
    "url": ("🔗", "Link"),
    "forum": ("📢", "Announcement"),
    "page": ("📃", "Page"),
    "book": ("📖", "Book"),
    "lesson": ("🎓", "Lesson"),
    "choice": ("🗳️", "Poll"),
    "feedback": ("🧾", "Survey"),
    "workshop": ("🛠️", "Workshop"),
    "lti": ("🔌", "External Tool"),
    "data": ("🗃️", "Database"),
    "wiki": ("📚", "Wiki"),
    "glossary": ("📑", "Glossary"),
    "scorm": ("🎮", "Interactive Module"),
    "label": ("🏷️", "Text & Media"),
    "section": ("🗂️", "Section Description"),
    "teamscheduler": ("👥", "Microsoft Teams Meeting"),
    "attendance": ("⏱️", "Attendance Check-in"),
}

# modname -> new-item heading; anything else gets a generic one
NEW_ITEM_HEADINGS = {
    "assign": "📝 *New Assignment*",
    "resource": "📁 *New File*",
    "folder": "📁 *New File*",
    "quiz": "📊 *New Quiz / Exam*",
    "forum": "📢 *New Announcement*",
    "page": "📃 *New Page*",
    "label": "🏷️ *New Course Info*",
    "section": "🗂️ *New Section Description*",
    "teamscheduler": "💻 *New Online Lecture*",
    "attendance": "📝 *Attendance Check-in*",
}
STATUS_SUBMITTED = "✅ Submitted"
STATUS_PENDING = "⏳ Pending"
DIVIDER = "━━━━━━━━━━━━━━━━━━"

FILE_TYPES = {"resource", "folder"}
LINK_TYPES = {"url"}
TEXT_TYPES = {"label", "page", "section"}
MEETING_TYPES = {"teamscheduler"}     # read by activities.py: details + join link
ATTENDANCE_TYPES = {"attendance"}     # read by activities.py: the sessions

# Completion policy. Material to read or watch is ticked automatically: a file or
# folder once it is saved in the archive, a link once it was resolved, a page,
# label or book once it is announced. Work of the student's own is never ticked:
# assignments, quizzes (Moodle ticks those on submission/attempt), forums,
# feedback and every other activity. Those get Mark as done in the app.
SHOWN_TYPES = {"page", "label", "book", "imscp"}       # nothing to download: reading them is all there is
AUTO_DONE_TYPES = {"resource", "folder", "url"} | SHOWN_TYPES
NEVER_DONE_TYPES = {"assign", "quiz"}
# A forum is only a container (every course has an empty "Announcements"):
# it is never announced itself — only the posts published inside it are —
# unless its own description carries text: instructors also write an
# announcement straight into a forum's intro (see silent_container).
CONTAINER_TYPES = {"forum"}
# Assignments and quizzes are tracked in Tasks by themselves.
VIDEO_HOST_RE = re.compile(
    r"(youtube\.com|youtu\.be|vimeo\.com|zoom\.us|teams\.microsoft\.com|"
    r"teams\.live\.com|meet\.google\.com|drive\.google\.com|panopto|"
    r"kaltura|loom\.com|dailymotion\.com|\.mp4($|\?)|\.m3u8($|\?))",
    re.I,
)


def classify(item: dict) -> str:
    modname = item["type"]
    if modname in FILE_TYPES:
        return "file"
    if modname in LINK_TYPES:
        return "link"
    if modname in TEXT_TYPES:
        return "text"
    if modname in MEETING_TYPES:
        return "meeting"
    if modname in ATTENDANCE_TYPES:
        return "attendance"
    if modname in CONTENT_TYPE_LABELS:
        return "activity"
    return "unknown"


def silent_container(item: dict) -> bool:
    """An empty forum: no news by itself (its posts are announced instead)."""
    return item["type"] in CONTAINER_TYPES and not richtext.is_meaningful(item.get("_body", ""))


def has_completion(item: dict) -> bool:
    """Whether the app offers Mark as done for it: a manual completion on Moodle, never on graded work."""
    return bool(item.get("manual") and item.get("cmid") and item["type"] not in NEVER_DONE_TYPES)


def is_video_url(url: str) -> bool:
    return bool(url and VIDEO_HOST_RE.search(url))


def resolve_url_target(context, view_url: str) -> str | None:
    """Find where a Moodle URL module points, without following it."""
    try:
        resp = context.request.get(view_url, max_redirects=0, timeout=30000)
        location = resp.headers.get("location")
        if location and not urlparse(location).path.endswith("/login/index.php"):
            return location
        match = re.search(r'class="urlworkaround"[^>]*>.*?href="([^"]+)"', resp.text(), re.S)
        if match:
            return match.group(1).replace("&amp;", "&")
    except Exception:
        return None
    return None


# ---------------------------------------------------------------- messages
# Bilingual layout: field names and types in English, the sentence in formal
# Arabic, and an exact detection time as an audit trail.

def clean_course_name(full_name: str) -> str:
    """'20261-Big Data-AllSec-3-' -> 'Big Data'. Arabic-only portal names are
    mapped to their English name via schedule.json when it knows them."""
    return schedule.canonical_course(course_folder_name(full_name))


def _label(item: dict) -> tuple[str, str]:
    return CONTENT_TYPE_LABELS.get(item["type"], ("📎", "Item"))


def course_line(full_name: str) -> str:
    return f"📘 *Course:* {escape_md(clean_course_name(full_name))}"


def _fields(item: dict, deadline: dict | None = None, status: str | None = None) -> list[str]:
    """What a message about an item says, and no more: its name, its course, its section when that says something
    else, its dates and whether it is handed in. The heading above already says what kind of thing it is."""
    name = item["name"]
    copies = item.get("_copies", 1)          # several items of one name, told as one (monitor/run.py)
    lines = [f'📌 *{escape_md(name)}*' + (f" ({copies})" if copies > 1 else ""),
             f"📘 {escape_md(clean_course_name(item['course']))}"]
    section = str(item.get("section") or "").strip()
    if section and section.casefold() != str(name).strip().casefold():
        lines.append(f"🗓️ {escape_md(section)}")
    if item.get("_opens") and item["type"] == "assign":
        lines.append(f'🕐 *Opens:* {format_timestamp(item["_opens"])}')
    if deadline:
        lines += deadline_lines(deadline)
        status = status or (STATUS_SUBMITTED if deadline.get("submitted") else STATUS_PENDING)
    if status:
        lines.append(status)
    return lines


_TIME_LABELS = (("opens", "Opens"), ("closes", "Closes"), ("due", "Due Date"))


def build_time_change_message(changes: list[dict]) -> str:
    """Quizzes and assignments whose times the instructor moved (monitor/times.py): the new times, and under each
    one that moved, what it was."""
    now = time.time()
    lines = ["⏰ *Time Changed*" if len(changes) == 1 else "⏰ *Times Changed*"]
    for change in changes:
        lines += ["", f'📌 *{escape_md(change["name"])}*', f'📘 {escape_md(clean_course_name(change["course"]))}']
        for field, label in _TIME_LABELS:
            at, moved = change["now"].get(field), field in change["was"]
            if moved and not at:                        # the opening time was taken away
                lines += [f"🕐 *{label}:* open now", f"↩️ was {format_timestamp(change['was'][field])}"]
                continue
            if not at or not (moved or at > now):       # "Opened last week" says nothing
                continue
            passed = " · ⚠️ already passed" if field != "opens" and at <= now else ""
            lines.append(f"🕐 *{label}:* {format_timestamp(at)}{passed}")
            if moved:
                was = change["was"][field]
                lines.append(f"↩️ was {format_timestamp(was)}" if was else "↩️ was not set")
    return "\n".join(lines)


def build_assignment_notice(deadline: dict, kind: str) -> str:
    """An assignment that closed ("closed") or was taken out of the course ("removed") before it was handed in."""
    head, tail = {
        "closed": ("🔒 *Assignment Closed — Not Submitted*", "Moodle no longer accepts a submission for it."),
        "removed": ("🗑️ *Assignment Removed*", "The instructor removed it from the course — there is nothing to hand in."),
    }[kind]
    return "\n".join([head, "", f"📘 *Course:* {escape_md(clean_course_name(deadline.get('course', '')))}",
                      f"📌 *Title:* {escape_md(deadline.get('name', '?'))}", tail])


def deadline_lines(deadline: dict) -> list[str]:
    """🕐 Due Date for an assignment; 🕐 Opens and/or Closes for a quiz."""
    if deadline.get("type") != "quiz":
        passed = " · ⚠️ already passed" if deadline["timestamp"] <= time.time() else ""
        return [f'🕐 *Due Date:* {format_timestamp(deadline["timestamp"])}{passed}']
    opens, closes = quiz_times(deadline)
    return [f"🕐 *{field}:* {format_timestamp(ts)}" for field, ts in (("Opens", opens), ("Closes", closes)) if ts]


def compose(header: str, body: str) -> str:
    """A message header followed by the item's own formatted text
    (description, label, page body, forum post)."""
    return f"{header}\n{DIVIDER}\n{body}" if body else header


def grade_details(grade: dict | None) -> list[str]:
    """The columns of your row in a marks file (grades.py), one per line."""
    return [f"   • {escape_md(header)}: {escape_md(value)}" for header, value in (grade or {}).get("details", [])[:8]]


def build_item_message(item: dict, deadline: dict | None, note: str = "",
                       grade: dict | None = None, status: str | None = None) -> str:
    emoji, label = _label(item)
    if grade:
        head = f'🎉 *Marks Detected:* *{escape_md(grade["summary"])}*'
    else:
        head = NEW_ITEM_HEADINGS.get(item["type"], "🆕 *New Content*")
    kind = [] if item["type"] in NEW_ITEM_HEADINGS else [f"{emoji} {label}"]      # a generic heading says no kind
    lines = [head, "", *_fields(item, deadline, status), *kind, *grade_details(grade)]
    if note:
        lines += ["", note]
    return "\n".join(lines)


CHANGE_LINES = 8          # lines shown of what was removed, and of what was added
CHANGE_LINE_CHARS = 220


def change_lines(old: str | None, new: str | None) -> str:
    """What an edit changed, line by line: ➖ what was there, ➕ what is there now. Empty when the
    earlier wording was never kept (the picture shows the current version)."""
    if old is None or new is None:
        return ""
    before = [line.strip() for line in old.splitlines() if line.strip()]
    after = [line.strip() for line in new.splitlines() if line.strip()]
    removed, added = [], []
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag != "equal":
            removed += before[a1:a2]
            added += after[b1:b2]
    if not removed and not added:
        return "🖼️ The wording is the same — only the layout or a picture changed."

    def shown(lines: list[str], mark: str) -> list[str]:
        out = [f"{mark} {line[:CHANGE_LINE_CHARS]}{'…' if len(line) > CHANGE_LINE_CHARS else ''}"
               for line in lines[:CHANGE_LINES]]
        return out + ([f"    … and {len(lines) - CHANGE_LINES} more"] if len(lines) > CHANGE_LINES else [])

    parts = []
    if removed:
        parts += ["*Was:*", *shown(removed, "➖")]
    if added:
        parts += ["*Now:*", *shown(added, "➕")]
    return "\n".join(parts)


def build_content_update_message(item: dict) -> str:
    """An instructor edited a label, a page or a description; what changed follows as the body
    and the picture shows the current version."""
    return "\n".join(["✏️ *Content Updated*", "", *_fields(item)])


def build_grade_message(item: dict, grade: str) -> str:
    """Your mark appeared on an assignment's or a quiz's own page."""
    got, _, top = grade.partition("/")
    try:
        percent = f" ({float(got) / float(top) * 100:.0f}%)" if float(top) else ""
    except ValueError:
        percent = ""
    return "\n".join(["🎉 *Grade Posted*", "", f'📌 *{escape_md(item["name"])}*',
                      f"📘 {escape_md(clean_course_name(item['course']))}",
                      f"🏆 *Grade:* *{escape_md(grade)}*{percent}"])


def build_forum_post_message(forum: dict, post: dict) -> str:
    """A new topic or reply in a course forum. Topics in the Announcements
    forum are the instructor's announcements."""
    is_news = forum["name"].strip().lower() in ("announcements", "news forum", "الإعلانات", "أخبار")
    if post["is_reply"]:
        head = "💬 *New Forum Reply*"
    else:
        head = "📢 *New Announcement*" if is_news else "🗣️ *New Forum Topic*"
    where = clean_course_name(forum["course"]) + ("" if is_news else f' · {forum["name"]}')
    lines = [
        head, "",
        f'📌 *{escape_md(post["subject"] or "(no subject)")}*',
        f"📘 {escape_md(where)}",
    ]
    if post.get("author"):
        lines.append(f'👤 {escape_md(post["author"])}')
    if post.get("attachments"):
        lines.append(f'📎 *Attachments:* {len(post["attachments"])}')
    return "\n".join(lines)


def elapsed(seconds: float) -> str:
    """3 days 4 hours / 2 hours 5 minutes / 12 minutes / under a minute."""
    minutes = int(seconds // 60)
    days, hours, mins = minutes // 1440, minutes % 1440 // 60, minutes % 60
    plural = lambda n, unit: f"{n} {unit}{'' if n == 1 else 's'}"
    if days:
        return plural(days, "day") + (f" {plural(hours, 'hour')}" if hours else "")
    if hours:
        return plural(hours, "hour") + (f" {plural(mins, 'minute')}" if mins else "")
    return plural(mins, "minute") if mins else "under a minute"


def _file_name(name: str) -> str:
    return f"`{name.replace('`', chr(39))}`"


def build_update_message(item: dict, old_modified: float | None, new_modified: float | None,
                         old_name: str | None = None, new_name: str | None = None,
                         where: str | None = None,
                         retired_to: str | None = None, grade: dict | None = None) -> str:
    """A re-uploaded document: the previous file, the new file and where it was
    saved, where the previous one went (retired_to: its _Old_Versions folder),
    and how long after the previous version the change was made."""
    lines = [f'🎉 *Marks Detected:* *{escape_md(grade["summary"])}*', "🔄 *File Updated*"] if grade else ["🔄 *File Updated*"]
    lines += ["", *_fields(item), *grade_details(grade), ""]
    previous = f"⏮️ *Previous file:* {_file_name(old_name)}" if old_name else "⏮️ *Previous version*"
    lines.append(previous + (f" — {audit_timestamp(old_modified)}" if old_modified else ""))
    if new_name:
        lines.append(f"⏭️ *New file:* {_file_name(new_name)}"
                     + (f" — {audit_timestamp(new_modified)}" if new_modified else ""))
    elif new_modified:
        lines.append(f"⏭️ *Modified at:* {audit_timestamp(new_modified)}")
    if where:
        lines.append(f"📂 *Saved to:* {where}")
    if retired_to:
        lines.append(f"🗄️ *Previous version moved to:* {retired_to}")
    if old_modified and new_modified and new_modified >= old_modified:
        lines.append(f"⏱️ *Changed:* {elapsed(new_modified - old_modified)} after the previous version")
    lines += ["", "The instructor uploaded a new version. It takes the previous file's place; the previous "
                  "file was moved, unchanged, into `_Old_Versions`." if retired_to else
                  "The instructor uploaded a new version. The previous file was no longer in the folder, "
                  "so nothing was moved."]
    return "\n".join(lines)


def build_link_message(item: dict, target: str, deadline: dict | None = None) -> str:
    video = is_video_url(target)
    head = "🎥 *New Video*" if video else "🔗 *New Link*"
    lines = [head, "", *_fields(item, deadline)]
    lines.append(f"{'▶️ *Watch:*' if video else '🌐 *URL:*'} "
                 f"[{escape_md(urlparse(target).netloc or 'open')}]({target})")
    return "\n".join(lines)


def build_meeting_message(item: dict, meeting: dict | None) -> str:
    """A Teams meeting activity: its details from the portal; the join link
    is the message's own link (Open), never raw text."""
    from uninotifier import activities
    meeting = meeting or {}
    lines = [NEW_ITEM_HEADINGS["teamscheduler"], "", *_fields(item)]
    if meeting.get("details"):
        lines.append("")
        lines += [f"{activities.meeting_icon(k)} *{escape_md(k)}:* {escape_md(v)}" for k, v in meeting["details"]]
    lines += ["", "Open, below, joins the meeting in Teams."
              if meeting.get("url") else "The join link opens from the meeting's portal page (Open, below)."]
    return "\n".join(lines)


def build_attendance_message(item: dict, sessions: list[dict] | None, now: datetime | None = None) -> str:
    """An attendance activity: the next session and what checking in means.
    The instructor's own note (e.g. "الرجاء تأكيد الحضور …") follows as the body."""
    from uninotifier import activities
    lines = [NEW_ITEM_HEADINGS["attendance"], "", *_fields(item)]
    upcoming = activities.next_session(sessions or [], now)
    if upcoming:
        lines.append(f'🗓️ *Next session:* {escape_md(upcoming["date"])}'
                     + (f' · {escape_md(upcoming["time"])}' if upcoming["time"] else ""))
        if upcoming["points"]:
            lines.append(f'🎯 *Points:* {escape_md(upcoming["points"].replace("?", "–"))}')
    if sessions:
        lines.append(f"📋 *Sessions listed:* {len(sessions)}")
    lines += ["", "Check-in opens on the portal during each session — open it then (Open, below)."]
    return "\n".join(lines)


def build_reminder_message(deadline: dict, flag: str) -> str:
    """flag is '24h' or '1h'. Never sent for a submitted assignment."""
    is_quiz = deadline.get("type") == "quiz"
    emoji, label = ("📋", "Quiz / Exam") if is_quiz else ("📝", "Assignment")
    head = "🚨 *Final Reminder*" if flag == "1h" else "⏰ *Reminder*"
    hours = "1 hour" if flag == "1h" else "24 hours"
    left = deadline.get("timestamp", 0) - time.time()
    if flag == "24h" and 0 < left < 23 * 3600:      # published less than a day ahead: say what is really left
        hours = f"about {max(round(left / 3600), 1)} hour{'s' if round(left / 3600) > 1 else ''}"
    elif flag == "1h" and 0 < left < 50 * 60:       # ... or less than an hour ahead
        hours = f"about {max(round(left / 60), 1)} minute{'s' if round(left / 60) > 1 else ''}"
    action = ("Closes" if deadline.get("event") == "close" else "Opens") if is_quiz else "Due"
    return "\n".join([
        head, "",
        course_line(deadline.get("course", "")),
        f"{emoji} *Type:* {label}",
        f'📌 *Title:* {escape_md(deadline.get("name", ""))}',
        *deadline_lines(deadline),
        "",
        f"{action} in {hours}.",
    ])


def build_unclassified_message(item: dict) -> str:
    return "\n".join([
        "⚠️ *Unclassified Item*", "",
        course_line(item["course"]),
        f'📌 *Title:* {escape_md(item["name"])}' + (f" ({item['_copies']})" if item.get("_copies", 1) > 1 else ""),
        f'🏷️ *Type:* `{item["type"]}`',
        item["url"],
    ])
