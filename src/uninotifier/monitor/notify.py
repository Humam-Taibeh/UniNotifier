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
from uninotifier import richtext
from uninotifier.monitor import alerts, config
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")

LONG_PAGE = "The picture shows the start of a long page; Open shows all of it."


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
    return (f"*Saved in Midterm Watch:* {mark['got']:g} / {mark['out_of']:g} "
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
    notes = ["Same file as an item already told." if duplicate else "",
             marks_note(saved_path, item, grade) if kind == "file" else "",
             midterm_note(item.get("course", ""), [saved_path.name if saved_path else "", item.get("name", "")], grade) if kind == "file" else ""]
    header = media.build_item_message(item, deadline, "\n".join(n for n in notes if n), grade, status)
    shown = bool(shots) or bool(saved_path and saved_path.is_file() and not duplicate)   # the file shows the wording
    return deliver(header, body_text(item, shown=shown), url, shots, app=app_extra(item, saved_path))


def _already_told(file: str | None, url: str) -> bool:
    """Whether Updates already has this saved file for this post (a run that repeats must not add it again)."""
    return bool(file) and any(e.get("file") == file and e.get("url") == url for e in feed.recent(feed.KEEP))


def notify_forum_post(forum: dict, post: dict) -> bool:
    """The post itself; then each attachment, saved in its course's folder with a line of its own in Updates that opens
    the file (best effort; the post already says how many there are). An attachment that holds your mark (or might,
    but could not be read) says so and is pushed; the others are kept without a notification. Open goes to the post."""
    shots = post.get("_shots") or []
    if not deliver(media.build_forum_post_message(forum, post), "" if shots else richtext.to_text(post["html"]),
                   post["url"], shots):
        return False
    for filename, data in post.get("_files", []):
        try:
            saved = archive.save_attachment(forum["course"], filename, data)
            name, told = f"*{escape_md(filename)}*\n{media.course_line(forum['course'])}", False
            where = archive.destination(saved)
            caption = "\n".join(["*Forum Attachment*", name, f"*Saved to:* {where}" if where else ""]).strip()
            marks = grades.extract_grade(saved, config.STUDENT_ID) if config.STUDENT_ID else None
            if marks:
                kept = midterm_note(forum["course"], [filename, post["subject"] or ""], marks)
                caption = "\n".join([f'*Marks Detected:* *{escape_md(marks["summary"])}*', name,
                                     *([f"*Saved to:* {where}"] if where else []),
                                     *media.grade_details(marks), *([kept] if kept else [])])
                told = True
            elif config.STUDENT_ID:
                unread = grades.unread_note(saved, f'{filename} {post["subject"]}', None)
                if unread:
                    caption, told = f"{caption}\n{unread}", True
            extra = app_extra({}, saved)
            if _already_told(extra.get("file"), post["url"]):
                continue                                    # this run is a repeat: the line is in Updates already
            if told:
                if notifier.send_message(caption):
                    feed.record("moodle", caption, post["url"], extra)
            else:
                feed.record("moodle", caption, post["url"], {**extra, "silent": True})
        except Exception as e:                           # one bad file never makes the post be told again
            log.exception("Could not keep attachment %s", filename)
            failsafe.bug("monitor:attachment", "A forum attachment could not be saved", e,
                         "The post itself was told; open it on Moodle to get the file.")
    return True


def notify_lecture_link(change: dict) -> bool:
    slots = lecturelinks.online_slots(change["course"])
    lines = ["*Lecture Link Saved*", "",
             f'{escape_md(change["course"])}']
    if slots:
        lines.append(f"*Online lecture:* {slots}")
    lines += [f'*Found in:* {escape_md(change["origin"])}', "",
              "Every reminder for this lecture now carries its meeting link: Join, in the app."]
    return lectures.send_with_link("\n".join(lines), change["course"], hint=False)


def download_attachments(context, post: dict, limit: float | None = None) -> None:
    limit = config.ATTACHMENT_MAX if limit is None else limit
    post["_files"] = []
    for filename, url in post.get("attachments", []):
        try:
            resp = context.request.get(url, timeout=60000)
            data = resp.body() if resp.ok else b""
            page = "text/html" in (getattr(resp, "headers", None) or {}).get("content-type", "")
            page = page or data[:200].lstrip().lower().startswith((b"<!doctype html", b"<html"))
            if page and not filename.lower().endswith((".htm", ".html")):
                data = b""                                # Moodle answered with a sign-in page, not the file
            if data and len(data) <= limit:
                post["_files"].append((filename, data))
        except Exception:
            log.exception("Could not download forum attachment %s", filename)


def notify_new_course(course: dict) -> bool:
    return alerts.send(f'*New Course*\n\n{media.course_line(course["name"])}', course["url"], kind="moodle")
