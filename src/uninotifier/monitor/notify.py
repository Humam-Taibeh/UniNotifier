"""
Turning what was found into messages in the app: new items, forum posts, edits,
file updates, lecture links, new courses — each with its screenshot, its saved
file (the app opens it) and its Mark as done. Messages stay short: what an
instructor wrote is in the picture, not typed out again under it — the wording
is kept only when there is no picture or file to show it, and an edit says what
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
from uninotifier import richtext
from uninotifier.monitor import alerts, config
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")

LONG_PAGE = "📸 The picture shows the start of a long page; Open shows all of it."


def deliver(header: str, body: str = "", url: str | None = None, shots: list[bytes] = (),
            app: dict | None = None) -> bool:
    """Keep one notification for the app: its words, its first screenshot beside them, its link (Open), and what the
    app can do with it (`app`: app_extra — its saved file, its Mark as done). A page too tall for one picture
    (items.capture_screens) shows its start, and says so. Returns whether it was kept (what is not is tried again on
    the next run)."""
    if len(shots) > 1:
        header = f"{header}\n{LONG_PAGE}"
    full = media.compose(header, body)
    sent = notifier.send_message(full, shots[0] if shots else None)
    if sent:
        feed.record("moodle", full, url, app)            # one entry, with its kind and link; the phone told now
    return sent


def app_extra(item: dict, path: Path | None = None) -> dict:
    """For the app: the saved file (relative to the archive; a folder or a file elsewhere is left out) and the
    activity's Mark as done, when it has one (media.has_completion). Never fails a send."""
    extra = {}
    try:
        if media.has_completion(item):
            extra.update(cmid=item["cmid"], done=bool(item.get("done")))
        if path is not None and path.is_file():
            extra["file"] = archive.ensure_inside_archive(path).relative_to(archive.ARCHIVE_ROOT.resolve()).as_posix()
    except (OSError, ValueError, archive.ArchiveBoundaryError) as e:
        log.info("The app cannot open this item's file (%s)", type(e).__name__)
    return extra


def body_text(item: dict, shown: bool = False) -> str:
    """The item's own wording — only when nothing else shows it (`shown`: a picture or the file
    itself goes with the message)."""
    return "" if shown else richtext.to_text(item.get("_body", ""))


def marks_note(path: Path | None, item: dict, found: dict | None) -> str:
    return grades.unread_note(path, item.get("name", ""), found) if config.STUDENT_ID else ""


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
                     "The message still went out; type the mark in the app (Grades, Change marks).")
        return ""
    if not mark:
        return ""
    return (f"📝 *Saved in Midterm Watch:* {mark['got']:g} / {mark['out_of']:g} "
            f"({exams_watch.hundred(mark['got'], mark['out_of']):.1f} / 100)").replace(".0 /", " /")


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
    return deliver(f"{text}\n{note}" if note else text, url=item["url"], app=app_extra(item, path))


def notify_content_update(item: dict, artifact: dict) -> bool:
    header = media.build_content_update_message(item)
    changed = media.change_lines(artifact.get("old_text"), item.get("text"))
    if not changed and not artifact.get("shots"):
        changed = body_text(item)                      # nothing to compare with and no picture: the current wording
    return deliver(header, changed, item["url"], artifact.get("shots", []), app=app_extra(item))


def notify_grade(item: dict, grade: str, artifact: dict) -> bool:
    return deliver(media.build_grade_message(item, grade), url=item["url"], shots=artifact.get("shots", []))


def notify_new_item(item: dict, deadline: dict | None, artifact: dict,
                    submitted: bool | None = None) -> bool:
    kind = artifact.get("kind") or media.classify(item)
    url = item["url"]
    shots = artifact.get("shots", [])
    body = body_text(item, shown=bool(shots))
    app = app_extra(item)

    if kind == "link" and artifact.get("target"):
        return deliver(media.build_link_message(item, artifact["target"], deadline), body, url, app=app)

    if kind == "unknown":
        return deliver(media.build_unclassified_message(item), body, url, shots, app=app)

    if kind == "meeting":                               # Open: the meeting itself
        return deliver(media.build_meeting_message(item, artifact.get("meeting")), body,
                       (artifact.get("meeting") or {}).get("url") or url, shots, app=app)

    if kind == "attendance":                            # Open: the attendance page, to check in
        return deliver(media.build_attendance_message(item, artifact.get("sessions")), body, url, shots, app=app)

    grade = artifact.get("grade")
    status = None
    if item["type"] == "assign":
        done = submitted or (deadline or {}).get("submitted")
        status = media.STATUS_SUBMITTED if done else media.STATUS_PENDING
    saved_path = Path(artifact["path"]) if artifact.get("path") else None
    # the same file under a second Moodle item: it was already told, say where it is
    duplicate = bool(artifact.get("duplicate"))
    where = archive.destination(saved_path) if saved_path else None
    notes = ["📎 Same file as an item already told." if duplicate else "",
             f"📂 *Saved to:* {where}" if where else "",
             marks_note(saved_path, item, grade) if kind == "file" else "",
             midterm_note(item.get("course", ""), [saved_path.name if saved_path else "", item.get("name", "")], grade) if kind == "file" else ""]
    header = media.build_item_message(item, deadline, "\n".join(n for n in notes if n), grade, status)
    shown = bool(shots) or bool(saved_path and saved_path.is_file() and not duplicate)   # the file shows the wording
    return deliver(header, body_text(item, shown=shown), url, shots, app=app_extra(item, saved_path))


def notify_forum_post(forum: dict, post: dict) -> bool:
    """The post itself; then, for an attachment that holds your mark (or might, but could not be read), a line that
    says so (best effort: the post already says how many attachments there are). Open goes to the post."""
    shots = post.get("_shots") or []
    if not deliver(media.build_forum_post_message(forum, post), "" if shots else richtext.to_text(post["html"]),
                   post["url"], shots):
        return False
    for filename, data in post.get("_files", []):
        tmp = paths.DATA / f"_attachment_{post['id']}_{archive.safe_name(filename, 'file')}"
        try:
            tmp.write_bytes(data)
            name, caption = f"📎 {escape_md(filename)}", None
            marks = grades.extract_grade(tmp, config.STUDENT_ID) if config.STUDENT_ID else None
            if marks:
                kept = midterm_note(forum["course"], [filename, post["subject"] or ""], marks)
                caption = "\n".join([f'🎉 *Marks Detected:* *{escape_md(marks["summary"])}*', name,
                                     *media.grade_details(marks), *([kept] if kept else [])])
            elif config.STUDENT_ID:
                unread = grades.unread_note(tmp, f'{filename} {post["subject"]}', None)
                caption = f"{name}\n{unread}" if unread else None
            if caption and notifier.send_message(caption):          # nothing to say about it: no message
                feed.record("moodle", caption, post["url"])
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
              "Every reminder for this lecture now carries its meeting link: Join, in the app."]
    return lectures.send_with_link("\n".join(lines), change["course"], hint=False)


def download_attachments(context, post: dict) -> None:
    post["_files"] = []
    for filename, url in post.get("attachments", []):
        try:
            resp = context.request.get(url, timeout=60000)
            data = resp.body() if resp.ok else b""
            if data and len(data) <= config.ATTACHMENT_MAX:
                post["_files"].append((filename, data))
        except Exception:
            log.exception("Could not download forum attachment %s", filename)


def notify_new_course(course: dict) -> bool:
    return alerts.send(f'📚 *New Course*\n\n{media.course_line(course["name"])}', course["url"], kind="moodle")
