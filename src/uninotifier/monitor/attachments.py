"""The files an instructor puts inside an assignment (the brief, a template, a data set): saved in the course's
Assignments folder and listed in Updates, one line each, with Open file.

An assignment's page is looked at once for them; after that only when the run reads it anyway for the submission
status (every check while it can still be done), so a file added later is found then, and pushed."""

import logging
import time

from uninotifier import archive, failsafe, feed, media, moodle, notifier
from uninotifier.monitor import notify
from uninotifier.notifier import escape_md

log = logging.getLogger("uninotifier")

TRIES = 3              # a download, or a page, that fails is tried again on the next checks this many times,
LATER = 6 * 3600       # then no more often than this: never every check, and never given up
_PAGE = "page"         # in a record: the assignment's page has not been readable yet (the other keys start with "/")


def _due(value, now: float) -> bool:
    """A kept value is the saved file's name, or [failures, when the last one was, added later] for one not saved."""
    return isinstance(value, list) and (value[0] < TRIES or now - value[1] >= LATER)


def _failed(value, now: float, later: bool) -> list:
    return [(value[0] if isinstance(value, list) else 0) + 1, now, later]


def fetch(http, content: dict, saved: dict, now: float | None = None) -> dict:
    """Download what is new. Returns item id -> (the keys on its page, or None when it could not be read;
    [(key, file name, where it was saved or None)]). saved["attachments"] is left to tell(), so a run that stops
    here does it all again."""
    now = time.time() if now is None else now
    read = dict(moodle.PAGE_FILES)
    moodle.PAGE_FILES.clear()
    kept, found = saved.get("attachments") or {}, {}
    for item_id, item in content.items():
        if item["type"] != "assign":
            continue
        known = kept.get(item_id)
        files = read.get(item["url"])
        if files is None:
            if known is not None and not any(_due(value, now) for value in known.values()):
                continue
            files = moodle.fetch_page_files(http, item["url"])
            if files is None:
                found[item_id] = (None, [])
                continue
        known = known or {}
        found[item_id] = ({key for _, _, key in files},
                          [(key, name, _save(http, item, name, url)) for name, url, key in files
                           if key not in known or _due(known[key], now)])
    return found


def _save(http, item: dict, name: str, url: str):
    post = {"attachments": [(name, url)]}
    notify.download_attachments(http, post, limit=float("inf"))          # a course file, like a lecture: whole
    if not post["_files"]:
        return None
    try:
        return archive.save_attachment(item["course"], name, post["_files"][0][1], archive.ASSIGNMENTS)
    except Exception as e:
        log.exception("Could not keep the assignment file %s", name)
        failsafe.bug("monitor:assignment-file", "A file of an assignment could not be saved", e,
                     "Open the assignment on Moodle to get it.")
        return None


def tell(saved: dict, content: dict, found: dict, first_run: bool = False, now: float | None = None) -> None:
    """One line in Updates for each new file. Silent for an assignment looked at for the first time (it is told
    itself, or was long ago); a file added afterwards is pushed. A first run lists nothing."""
    now = time.time() if now is None else now
    kept = saved.setdefault("attachments", {})
    for item_id, (on_page, files) in found.items():
        known = kept.get(item_id)
        looked = known is not None and _PAGE not in known               # its page has been read before
        if on_page is None:
            record = dict(known or {})
            if not looked:
                record[_PAGE] = _failed(record.get(_PAGE), now, False)
            else:                                                       # a file was waiting for this page
                record = {key: _failed(value, now, value[2]) if _due(value, now) else value
                          for key, value in record.items()}
            kept[item_id] = record
            continue
        # a file that failed and is no longer on the page is forgotten
        record = {key: value for key, value in (known or {}).items()
                  if key != _PAGE and (isinstance(value, str) or key in on_page)}
        for key, name, path in files:
            value = record.get(key)
            later = value[2] if isinstance(value, list) else looked
            if path is None:
                record[key] = _failed(value, now, later)
            elif first_run or _line(content[item_id], name, path, push=later):
                record[key] = name
            else:
                record[key] = [0, now, later]                           # not kept for the app: the next check
        kept[item_id] = record


def _line(item: dict, name: str, path, push: bool) -> bool:
    extra = notify.app_extra({}, path)
    if notify._already_told(extra.get("file"), item["url"]):
        return True                                             # a run that repeats: the line is there already
    where = archive.destination(path)
    text = "\n".join(["*Assignment File*", "", f"*{escape_md(name)}*", f"Assignment: {escape_md(item['name'])}",
                      f"{escape_md(media.clean_course_name(item['course']))}",
                      *([f"*Saved to:* {where}"] if where else [])])
    if not push:
        feed.record("moodle", text, item["url"], {**extra, "silent": True})
    elif notifier.send_message(text):
        feed.record("moodle", text, item["url"], extra)
    else:
        return False
    return True
