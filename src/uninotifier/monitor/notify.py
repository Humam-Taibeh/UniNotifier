"""
Turning what was found into Telegram messages: new items, forum posts, edits,
file updates, lecture links, new courses — each with its screenshot or file and
its buttons (Mark as Done, Add to Reminders, …). Messages stay short: what an
instructor wrote is in the picture, not typed out again under it — the wording
is sent only when there is no picture or file to show it, and an edit says what
changed (what was there, what is there now).
"""

from pathlib import Path
import logging

from uninotifier import archive
from uninotifier import failsafe
from uninotifier import feed
from uninotifier import grades
from uninotifier import lecturelinks
from uninotifier import lectures
from uninotifier import media
from uninotifier import notifier
from uninotifier import paths
from uninotifier import reminders
from uninotifier import richtext
from uninotifier.monitor import alerts, config, items
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")


def deliver(header: str, body: str = "", url: str | None = None, rows: list | None = None,
            shots: list[bytes] = (), shot_name: str = "screenshot.png",
            document: Path | None = None, app: dict | None = None) -> bool:
    """Send one notification in the clearest shape Telegram allows:
      * a file goes as a document, captioned with the header (the full text
        follows separately when it doesn't fit a caption);
      * the screenshot goes as an uncompressed PNG file — captioned with the
        whole message when it fits, otherwise followed by the full text;
      * long text is split into parts; buttons ride on the last message.
    Returns whether the text reached Telegram (that is what gets retried). What went out is also kept in the
    web app's feed (feed.py), once, when it was delivered, with what the app can do with it (`app`: app_extra)."""
    sent = _send(header, body, url, rows, shots, shot_name, document)
    if sent:
        feed.record("moodle", media.compose(header, body), url, app)     # never raises: the message is out
    return sent


def app_extra(item: dict, path: Path | None = None) -> dict:
    """For the web app: the saved file (relative to the archive; a folder or a file elsewhere is left out) and the
    activity's Mark as done, when it has one (the same rule as the chat's button). Never fails a send."""
    extra = {}
    try:
        if media.completion_rows(item):
            extra.update(cmid=item["cmid"], done=bool(item.get("done")))
        if path is not None and path.is_file():
            extra["file"] = archive.ensure_inside_archive(path).relative_to(archive.ARCHIVE_ROOT.resolve()).as_posix()
    except (OSError, ValueError, archive.ArchiveBoundaryError) as e:
        log.info("The app cannot open this item's file (%s)", type(e).__name__)
    return extra


def _send(header: str, body: str, url: str | None, rows: list | None, shots, shot_name: str,
          document: Path | None) -> bool:
    full = media.compose(header, body)
    if document is not None:
        if len(full) <= notifier.CAPTION_LIMIT:
            if notifier.send_document(config.BOT_TOKEN, config.CHAT_ID, document, full, url, rows):
                return True
        elif len(header) <= notifier.CAPTION_LIMIT and notifier.send_document(
                config.BOT_TOKEN, config.CHAT_ID, document, header):
            return notifier.send_long_message(
                config.BOT_TOKEN, config.CHAT_ID, media.compose("📝 *Description*", body), url, rows)
    if len(shots) == 1 and len(full) <= notifier.CAPTION_LIMIT:
        if notifier.send_png_file(config.BOT_TOKEN, config.CHAT_ID, shots[0], shot_name, full, url, rows):
            return True
    elif shots:
        notifier.send_png_files(config.BOT_TOKEN, config.CHAT_ID, list(shots), shot_name)  # best effort
    return notifier.send_long_message(config.BOT_TOKEN, config.CHAT_ID, full, url, rows)


def body_text(item: dict, shown: bool = False) -> str:
    """The item's own wording — only when nothing else shows it (`shown`: a picture or the file
    itself goes with the message)."""
    return "" if shown else richtext.to_text(item.get("_body", ""))


def marks_note(path: Path | None, item: dict, found: dict | None) -> str:
    return grades.unread_note(path, item.get("name", ""), found) if config.STUDENT_ID else ""


def shot_filename(item: dict) -> str:
    """'Arabic Communication Skills - مقدمة المادة.png'"""
    title = f'{media.clean_course_name(item.get("course", ""))} - {item.get("name") or "Untitled"}'
    return archive.safe_name(title, "screenshot")[:120] + ".png"


def midterm_note(course: str, titles: list[str], grade: dict | None) -> str:
    """A mark found for you in something named like a midterm is kept as the course's midterm mark (Midterm Watch,
    the grade calculator): the line that says so. Never fails a send."""
    if not grade:
        return ""
    try:
        from uninotifier import exams_watch
        mark = exams_watch.midterm_mark_from_moodle(media.clean_course_name(course), titles, grade.get("summary", ""))
    except Exception as e:
        log.exception("Could not keep a midterm mark found on Moodle")
        failsafe.bug("monitor:midterm", "A midterm mark found on Moodle could not be kept", e,
                     "The message still went out; add the mark with Midterm Watch ✍️.")
        return ""
    if not mark:
        return ""
    return (f"📝 *Saved in Midterm Watch:* {mark['got']:g} / {mark['out_of']:g} "
            f"({exams_watch.hundred(mark['got'], mark['out_of']):.1f} / 100)").replace(".0 /", " /")


def screenshot_note(artifact: dict) -> str:
    if artifact.get("truncated"):
        return (f"📸 The screenshot covers the first {config.MAX_SHOT_PARTS} parts of a very long page; "
                "open the portal for the rest.")
    return ""


def notify_file_update(item: dict, artifact: dict) -> bool:
    path = Path(artifact["path"])
    old = Path(artifact["old_path"]).name if artifact.get("old_path") else None
    retired = artifact.get("old_path") if Path(artifact.get("old_path") or "").parent.name == archive.OLD_VERSIONS else None
    text = media.build_update_message(item, artifact.get("old_modified"), artifact.get("modified"),
                                      old_name=old, new_name=path.name, where=archive.destination(path),
                                      retired_to=archive.retired_to(Path(retired)) if retired else None,
                                      grade=artifact.get("grade"))
    note = "\n".join(n for n in (marks_note(path, item, artifact.get("grade")),
                                  midterm_note(item.get("course", ""), [path.name, item.get("name", "")], artifact.get("grade"))) if n)
    return deliver(f"{text}\n{note}" if note else text, url=item["url"], rows=reminder_rows(item, "u"),
                   document=path if items.uploadable(path) else None, app=app_extra(item, path))


def notify_content_update(item: dict, artifact: dict) -> bool:
    header = media.build_content_update_message(item)
    note = screenshot_note(artifact)
    changed = media.change_lines(artifact.get("old_text"), item.get("text"))
    if not changed and not artifact.get("shots"):
        changed = body_text(item)                      # nothing to compare with and no picture: the current wording
    return deliver(f"{header}\n{note}" if note else header, changed, item["url"],
                   media.completion_rows(item) + reminder_rows(item, "e", artifact.get("shots", [])),
                   artifact.get("shots", []), shot_filename(item), app=app_extra(item))


def notify_grade(item: dict, grade: str, artifact: dict) -> bool:
    return deliver(media.build_grade_message(item, grade), url=item["url"],
                   shots=artifact.get("shots", []), shot_name=shot_filename(item))


def reminder_rows(item: dict, prefix: str = "i", shots=()) -> list[list[dict]]:
    """📌 Add to Reminders for anything but an assignment or a quiz (those are
    in Upcoming Tasks already). prefix keeps a new item, a file update and an
    edit of the same activity apart: i / u / e + cmid."""
    if item["type"] in media.TASK_TYPES:
        return []
    key = f"{prefix}{item.get('cmid') or item.get('sectionid') or ''}"
    body = richtext.to_text(item.get("_body", "")).strip()
    note = f'{item["name"]}\n{body}' if body and body != item["name"] else item["name"]     # the title, then what it says
    return pin_rows(key, note, item["course"], item["url"], shots)


def notify_new_item(item: dict, deadline: dict | None, artifact: dict,
                    submitted: bool | None = None) -> bool:
    kind = artifact.get("kind") or media.classify(item)
    url = item["url"]
    shots, shot_name = artifact.get("shots", []), shot_filename(item)
    rows = media.completion_rows(item) + reminder_rows(item, shots=shots)
    body = body_text(item, shown=bool(shots))
    app = app_extra(item)

    if kind == "link" and artifact.get("target"):
        return deliver(media.build_link_message(item, artifact["target"], deadline), body, url, rows, app=app)

    if kind == "unknown":
        return deliver(media.build_unclassified_message(item), body, url, rows, shots, shot_name, app=app)

    if kind == "meeting":
        return deliver(media.build_meeting_message(item, artifact.get("meeting")), body, url,
                       media.meeting_rows(item, artifact.get("meeting")) + rows, shots, shot_name, app=app)

    if kind == "attendance":
        return deliver(media.build_attendance_message(item, artifact.get("sessions")), body, url,
                       media.attendance_rows(item) + rows, shots, shot_name, app=app)

    grade = artifact.get("grade")
    status = None
    if item["type"] == "assign":
        done = submitted or (deadline or {}).get("submitted")
        status = media.STATUS_SUBMITTED if done else media.STATUS_PENDING
    saved_path = Path(artifact["path"]) if artifact.get("path") else None
    # the same file under a second Moodle item: it was already sent, say where it is
    duplicate = bool(artifact.get("duplicate"))
    document = saved_path if items.uploadable(saved_path) and not duplicate else None
    where = archive.destination(saved_path) if saved_path else None
    notes = ["📎 Same file as an item already sent — not attached again." if duplicate else
             "💾 Saved locally (file is large or a folder)." if saved_path and not document else "",
             f"📂 *Saved to:* {where}" if where else "",
             marks_note(saved_path, item, grade) if kind == "file" else "",
             midterm_note(item.get("course", ""), [saved_path.name if saved_path else "", item.get("name", "")], grade) if kind == "file" else "",
             screenshot_note(artifact)]
    header = media.build_item_message(item, deadline, "\n".join(n for n in notes if n), grade, status)
    return deliver(header, body_text(item, shown=bool(shots or document)), url, rows, shots, shot_name, document,
                   app=app_extra(item, saved_path))


def pin_rows(key: str, note: str, course: str, url: str, shots=()) -> list[list[dict]]:
    """📌 Add to Reminders under an announcement or course page; the bot looks
    the key up in reminder_sources.json when it is tapped. Never fails a send."""
    try:
        reminders.remember_source(key, note, media.clean_course_name(course), url, shots)
    except Exception as e:
        log.exception("Could not file the reminder source %s", key)
        failsafe.bug("monitor:pin", "📌 Add to Reminders could not be attached", e,
                     "Notifications go out without the 📌 button until it is fixed.")
        return []
    return [reminders.pin_row(key)]


def notify_forum_post(forum: dict, post: dict) -> bool:
    """The post itself, then its attachments as files (best effort: the
    message already says how many there are)."""
    shots = post.get("_shots") or []
    title = post["subject"] or forum["name"]
    said = richtext.to_text(post["html"]).strip()
    rows = pin_rows(f"p{post['id']}", f"{title}\n{said}" if said and said != title else title,
                    forum["course"], post["url"], shots)
    if not deliver(media.build_forum_post_message(forum, post), "" if shots else richtext.to_text(post["html"]),
                   post["url"], rows, shots, archive.safe_name(post["subject"] or forum["name"], "post")[:120] + ".png"):
        return False
    for filename, data in post.get("_files", []):
        tmp = paths.DATA / f"_attachment_{post['id']}_{archive.safe_name(filename, 'file')}"
        try:
            tmp.write_bytes(data)
            caption = f"📎 {escape_md(filename)}"
            marks = grades.extract_grade(tmp, config.STUDENT_ID) if config.STUDENT_ID else None
            if marks:
                kept = midterm_note(forum["course"], [filename, post["subject"] or ""], marks)
                caption = "\n".join([f'🎉 *Marks Detected:* *{escape_md(marks["summary"])}*', caption,
                                     *media.grade_details(marks), *([kept] if kept else [])])
            elif config.STUDENT_ID:
                unread = grades.unread_note(tmp, f'{filename} {post["subject"]}', None)
                if unread:
                    caption = caption + chr(10) + unread
            notifier.send_document(config.BOT_TOKEN, config.CHAT_ID, tmp, caption, post["url"])
        except OSError:
            log.exception("Could not forward attachment %s", filename)
        finally:
            tmp.unlink(missing_ok=True)
    return True


def notify_lecture_link(change: dict) -> bool:
    slots = lecturelinks.online_slots(change["course"])
    lines = ["📌 *Lecture Link Saved*", "",
             f'📘 *Course:* {escape_md(change["course"])}']
    if slots:
        lines.append(f"🗓️ *Online lecture:* {slots}")
    lines += [f'🔎 *Found in:* {escape_md(change["origin"])}', "",
              "Every reminder for this lecture now carries the 🎥 *Join Meeting* and "
              "🌐 *Open Course Page* buttons."]
    return lectures.send_with_link(config.BOT_TOKEN, config.CHAT_ID, "\n".join(lines), change["course"], hint=False)


def download_attachments(context, post: dict) -> None:
    post["_files"] = []
    for filename, url in post.get("attachments", []):
        try:
            resp = context.request.get(url, timeout=60000)
            data = resp.body() if resp.ok else b""
            if data and len(data) <= notifier.MAX_UPLOAD_BYTES:
                post["_files"].append((filename, data))
        except Exception:
            log.exception("Could not download forum attachment %s", filename)


def notify_new_course(course: dict) -> bool:
    return alerts.send_telegram(
        f'📚 *New Course*\n\n{media.course_line(course["name"])}', course["url"], kind="moodle")
