"""
Moodle Inbox Watch: a doctor's private message on Moodle, or a Moodle notification (the bell), reaches
you in the app (and on your phone) — the phone's Moodle app does not always tell you.

  how it reads  inside the 2-minute probe's ONE batched request (probe.py): the latest conversations
                (core_message_get_conversations) and the latest notifications
                (message_popup_get_popup_notifications). No request of its own, no new polling. Only when
                a conversation has a new message are that conversation's last messages read (one more
                request), so several messages sent between two looks all arrive.
  what is told  every message someone else wrote (your own replies are not news), and every notification
                except a forum post's (the scheduled check tells each post) and a due-date reminder
                (the bot's own reminders tell those). "Something is new in the course" is the check's to
                tell: it is dropped once the check knows the item, and told only when the check has not
                within WAIT_FOR_CHECK seconds, so nothing is lost.
  how it reads  a notification is told in a few lines: what it is about, and the file, the person or the
                date that matters; Moodle's breadcrumbs, addresses and settings links are left out.
  what it is not  an action on Moodle: reading never marks anything as read, nothing is ever sent there.

The first look only remembers what is there (no flood of old messages), and a message older than that look is
never news (an old conversation that was not among the latest ones read). A notification already read on
Moodle is not told. A message that could not be sent is
not remembered, so the next look tries it again. Needs the Moodle user id (read from the same dashboard page
that carries the session key); without it the watch waits.

State: data/inbox_watch.json — {"started": when, "conversations": {conversation id: newest message id told},
"notification": newest notification id told, "waiting": [new-item notifications the check has not told yet]}.
"""

import json
import logging
import re
import time
from datetime import datetime

import requests
from lxml import etree
from lxml import html as lxml_html

from uninotifier import fileio, moodle, paths, richtext
from uninotifier.notifier import escape_md
from uninotifier.zuj_auth import BASE_URL

log = logging.getLogger("uninotifier")

STATE_FILE = paths.DATA / "inbox_watch.json"
CHECKED_FILE = paths.DATA / "saved_items.json"      # the scheduled check's state: read only
CONVERSATIONS = 20                 # conversations read per look (newest first)
NOTIFICATIONS = 20                 # notifications read per look (newest first)
MESSAGES_PER_CONVERSATION = 10     # at most this many new messages of one conversation are told at once
TEXT_LIMIT = 1500                  # a longer message is cut, with a link to read the rest on Moodle
SKIPPED_COMPONENTS = {"mod_forum"}   # every post is already told by the scheduled check
SKIPPED_EVENTS = {                   # due-date reminders: the bot's own reminders already tell them
    ("mod_assign", "assign_due_soon"), ("mod_assign", "assign_overdue"), ("mod_assign", "assign_due_digest"),
    ("mod_quiz", "quiz_open_soon"), ("moodle", "calendarevent"),
}

# Where a Moodle page names the signed-in user: the notification and message popovers, the message drawer.
USER_ID_RES = (re.compile(r'data-userid="(\d+)"'), re.compile(r'data-user-id="(\d+)"'))


def user_id_in(page: str) -> int | None:
    """The signed-in user's Moodle id, from a dashboard page; None when the page does not show it."""
    for pattern in USER_ID_RES:
        found = pattern.search(page or "")
        if found and int(found.group(1)) > 0:
            return int(found.group(1))
    return None


def calls(user_id: int) -> list[tuple[str, dict]]:
    """The two reads the probe appends to its batch, in this order."""
    return [("core_message_get_conversations", {"userid": user_id, "limitfrom": 0, "limitnum": CONVERSATIONS}),
            ("message_popup_get_popup_notifications",
             {"useridto": user_id, "newestfirst": True, "limit": NOTIFICATIONS, "offset": 0})]


def load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state = state if isinstance(state, dict) else {}
    if not isinstance(state.get("conversations"), dict):
        state["conversations"] = {}
    return state


def save(state: dict) -> None:
    fileio.write_json_atomic(STATE_FILE, state)


def _data(result) -> dict | None:
    """An answer's data, or None when Moodle refused that call (not exposed, an error)."""
    if not isinstance(result, dict) or result.get("error"):
        return None
    data = result.get("data")
    return data if isinstance(data, dict) else None


def _id(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _names(conversation: dict) -> dict[int, str]:
    return {_id(m.get("id")): str(m.get("fullname") or "").strip()
            for m in conversation.get("members") or [] if isinstance(m, dict)}


def new_messages(conversations: list, state: dict, me: int) -> tuple[list[dict], list[int]]:
    """(messages already in the answer that are news, conversations whose newest message is news). A
    conversation seen for the first time is news only after the first look; its told mark starts below
    its newest message, so that message is told."""
    found, stale = [], []
    for conversation in conversations:
        if not isinstance(conversation, dict):
            continue
        conv_id = _id(conversation.get("id"))
        messages = [m for m in conversation.get("messages") or [] if isinstance(m, dict)]
        if not conv_id or not messages:
            continue
        newest = max(_id(m.get("id")) for m in messages)
        told = _id(state["conversations"].get(str(conv_id)))
        if newest > told:
            stale.append(conv_id)
            names = _names(conversation)
            found += [{"conversation": conv_id, "id": _id(m.get("id")), "from": _id(m.get("useridfrom")),
                       "name": names.get(_id(m.get("useridfrom"))) or str(conversation.get("name") or ""),
                       "text": m.get("text") or "", "at": _id(m.get("timecreated")),
                       "group": conversation.get("name") if conversation.get("type") == 2 else None}
                      for m in messages if _id(m.get("id")) > told and _id(m.get("useridfrom")) != me]
    return found, stale


def conversation_messages(answer, conv_id: int, told: int, me: int, group: str | None) -> list[dict] | None:
    """The new messages of one conversation from core_message_get_conversation_messages; None if refused."""
    data = _data(answer)
    if data is None:
        return None
    names = _names(data)
    return [{"conversation": conv_id, "id": _id(m.get("id")), "from": _id(m.get("useridfrom")),
             "name": names.get(_id(m.get("useridfrom")), ""), "text": m.get("text") or "",
             "at": _id(m.get("timecreated")), "group": group}
            for m in data.get("messages") or []
            if isinstance(m, dict) and _id(m.get("id")) > told and _id(m.get("useridfrom")) != me]


def new_notifications(notifications: list, state: dict) -> list[dict]:
    told = _id(state.get("notification"))
    return [n for n in notifications if isinstance(n, dict) and _id(n.get("id")) > told]


def _when(ts: int) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%a %d %b, %I:%M %p") if ts else ""
    except (OSError, OverflowError, ValueError):     # an odd timestamp: the message still goes, without it
        return ""


def _cut(text: str) -> str:
    """Whole up to TEXT_LIMIT; a longer message is cut where a word ends, with "…" (its link reads the rest)."""
    from uninotifier.feed import clip
    return clip(text, TEXT_LIMIT)


def _plain(html: str) -> str:
    """An HTML text as plain words (links as "label (url)"), cut to TEXT_LIMIT, ready for escape_md."""
    from uninotifier import notifier
    return _cut(notifier.plain_text(richtext.to_text(str(html or ""))))


def message_text(item: dict) -> str:
    lines = ["💬 *New Moodle Message*", "",
             f"👤 *From:* {escape_md(str(item['name'] or 'Someone on Moodle'))}"]
    if item.get("group"):
        lines.append(f"👥 *Group:* {escape_md(str(item['group']))}")
    if _when(item["at"]):
        lines.append(f"🕒 *Sent:* {escape_md(_when(item['at']))}")
    lines += ["", escape_md(_plain(item["text"]) or "(no text)")]
    return "\n".join(lines)


def message_url(item: dict) -> str:
    return f"{BASE_URL}/message/index.php?convid={item['conversation']}"


RECEIPT = "Assignment submission confirmation - "
FEEDBACK_RE = re.compile(r"(.+?) has given feedback for assignment (.+)", re.S)
COURSE_UPDATES = {"new content": "🆕 *New on Moodle*", "content change": "✏️ *Changed on Moodle*"}
DATE_LINE_RE = re.compile(r"(?:Opens|Closes|Due):\s.+")
FILE_LINE_RE = re.compile(r"^\s*(?:•|\*)\s*(.+?\.\w{1,5}\b.*)$", re.M)
WAIT_FOR_CHECK = 600      # seconds the check has to tell a new item before Moodle's own notice of it is told
OLD = 3600                # a notification told this long after Moodle sent it says when that was


def _subject(item: dict) -> str:
    return str(item.get("subject") or item.get("shortenedsubject") or "Moodle notification").strip()


def _page(item: dict):
    """The notification's HTML as a tree; None when there is none or it cannot be read."""
    try:
        return lxml_html.fragment_fromstring(str(item.get("fullmessagehtml") or ""), create_parent="div")
    except (ValueError, TypeError, etree.ParserError):
        return None


def _course_update(item: dict) -> str | None:
    """"new content" / "content change" for Moodle's notice that something in a course is new or edited."""
    if item.get("eventtype") != "coursecontentupdated":
        return None
    return next((kind for kind in COURSE_UPDATES if _subject(item).endswith(kind)), None)


def _words(item: dict) -> str:
    """A notification's own text without Moodle's furniture: its links read as their words, and the breadcrumb
    trail, the rule lines and the link to the notification settings are gone. An address outside Moodle stays.
    With no HTML, or none with words in it, the plain text it carries."""
    plain = str(item.get("smallmessage") or item.get("fullmessage") or "")
    page = _page(item)
    text = ""
    if page is not None:
        for link in page.xpath(".//a[@href]"):
            if "notificationpreferences" in link.get("href"):
                link.text = ""
                link.drop_tree()
            elif link.get("href").startswith(BASE_URL + "/"):
                link.drop_tag()
        text = _plain(lxml_html.tostring(page, encoding="unicode"))
    text = text if text.strip() else plain
    moodle_address = re.escape(BASE_URL)
    text = re.sub(rf" ?\({moodle_address}[^\s)]*\)|{moodle_address}\S*", "", text)     # written out, not linked
    kept = [line.strip() for line in text.splitlines() if line.strip().strip("-=_ ")]
    steps = 0
    while steps < len(kept) and kept[steps].endswith("->"):
        steps += 1
    if steps >= 2:                                  # "course -> Assignment -> name", on top
        kept = kept[steps + 1:]
    return _cut("\n".join(kept))


def _short(item: dict) -> tuple[str, list[str]] | None:
    """(heading, lines) for the notifications that say one thing; None for any other, told in its own words."""
    subject = _subject(item)
    if subject.startswith(RECEIPT):
        files = FILE_LINE_RE.findall(_words(item))
        return "✅ *Submission Received*", [f"📌 *{escape_md(subject[len(RECEIPT):])}*",
                                           *(f"📎 {escape_md(name)}" for name in files[:5]),
                                           *([f"… and {len(files) - 5} more"] if len(files) > 5 else [])]
    feedback = FEEDBACK_RE.fullmatch(subject)
    if feedback:
        return "📝 *Instructor Feedback*", [f"📌 *{escape_md(feedback.group(2))}*", f"👤 {escape_md(feedback.group(1))}"]
    update, page = _course_update(item), _page(item)
    if update is None or page is None:
        return None
    links = {("course" if "/course/view.php" in a.get("href") else "activity" if "/mod/" in a.get("href") else ""):
             a.text_content().strip() for a in page.xpath(".//a[@href]")}
    if not links.get("activity"):
        return None
    lines = [f"📌 *{escape_md(links['activity'])}*"]
    if links.get("course"):
        from uninotifier import media
        lines.append(f"📘 {escape_md(media.clean_course_name(links['course']))}")
    for block in page.xpath(".//div"):
        said = " ".join(block.text_content().split())
        if DATE_LINE_RE.fullmatch(said):
            lines.append(f"🕐 {escape_md(said)}")
    return COURSE_UPDATES[update], lines


def notification_text(item: dict, now: float | None = None) -> str:
    short = _short(item)
    if short is None:
        subject, body = _subject(item), _words(item)
        short = "🔔 *New Moodle Notification*", [f"📌 *{escape_md(subject)}*",
                                                *([escape_md(body)] if body and body != subject else [])]
    head, lines = short
    sent = _id(item.get("timecreated"))
    if _when(sent) and (time.time() if now is None else now) - sent > OLD:
        lines.append(f"🕒 *Sent:* {escape_md(_when(sent))}")
    return "\n".join([head, "", *lines])


def check_key(item: dict) -> str | None:
    """"courseid-cmid", as the scheduled check names an item, for Moodle's notice of a new one; else None."""
    if _course_update(item) != "new content":
        return None
    try:
        course = _id(json.loads(item.get("customdata") or "{}").get("courseid"))
    except (ValueError, TypeError, AttributeError):
        return None
    cmid = re.search(r"/mod/\w+/view\.php\?id=(\d+)", str(item.get("contexturl") or ""))
    return f"{course}-{cmid.group(1)}" if course and cmid else None


def known_to_check() -> set[str]:
    """The items the scheduled check has told (or recorded on its first run); empty when that cannot be read,
    and then Moodle's own notice is told after its wait."""
    try:
        saved = fileio.read_json_cached(CHECKED_FILE)
        return set(saved.get("announced") or {}) | set(saved.get("content") or {})
    except (OSError, ValueError, AttributeError, TypeError):
        return set()


def notification_url(item: dict) -> str:
    url = str(item.get("contexturl") or "")
    if url.startswith(BASE_URL + "/"):
        return url
    return f"{BASE_URL}/message/output/popup/notifications.php?notificationid={_id(item.get('id'))}"


def skipped(item: dict) -> bool:
    """A notification that is not news: already read on Moodle, or something the bot already tells."""
    return bool(item.get("read")) or item.get("component") in SKIPPED_COMPONENTS \
        or (item.get("component"), item.get("eventtype")) in SKIPPED_EVENTS


def _send(text: str, url: str) -> bool:
    """Told in the app, where Open goes to it on Moodle."""
    from uninotifier import feed, notifier
    sent = notifier.send_message(text)
    if sent:                                            # kept as a message or a notification, with its link
        feed.record("message" if text.startswith("💬") else "notification", text, url)
    return sent


def _full_reads(http, sesskey: str, me: int, stale: list[int]) -> list:
    """The last messages of each conversation with news (one request); [] when it could not be read."""
    try:
        more = moodle.ajax_batch(http, sesskey, [
            ("core_message_get_conversation_messages",
             {"currentuserid": me, "convid": c, "limitfrom": 0, "limitnum": MESSAGES_PER_CONVERSATION, "newest": True})
            for c in stale])
    except (requests.RequestException, ValueError) as e:     # no network, a maintenance page: the newest ones still go
        log.info("Moodle inbox watch: conversation read failed (%s)", type(e).__name__)
        return []
    return more if isinstance(more, list) else []


def handle(http, sesskey: str, me: int, answers: list, send=_send, now: float | None = None) -> int:
    """The inbox part of one probe look: `answers` are the results of calls(me). Tells what is new and
    remembers it (after every message sent, so nothing is told twice). Once a send fails, nothing more is
    sent this look: the rest is told, in order, at the next one. Returns how many messages went out."""
    conversations = (_data(answers[0]) if len(answers) > 0 else None)
    notifications = (_data(answers[1]) if len(answers) > 1 else None)
    if conversations is None and notifications is None:
        return 0                                     # both refused (an older Moodle, an ended session): nothing learnt
    state = load()
    looked = time.time() if now is None else now
    first = not state.get("started")
    if first:
        state["started"] = looked
    started = _id(state.get("started"))
    sent, down = 0, False
    if conversations is not None:
        convs = conversations.get("conversations") or []
        found, stale = new_messages(convs, state, me)
        if not first and stale:
            more = _full_reads(http, sesskey, me, stale)
            for n, conv_id in enumerate(stale):
                group = next((m["group"] for m in found if m["conversation"] == conv_id), None)
                full = conversation_messages(more[n] if n < len(more) else None, conv_id,
                                             _id(state["conversations"].get(str(conv_id))), me, group)
                if full is not None:                 # the full list replaces the newest-only one
                    found = [m for m in found if m["conversation"] != conv_id] + full
        newest = {}
        for conversation in convs:
            if isinstance(conversation, dict) and _id(conversation.get("id")):
                ids = [_id(m.get("id")) for m in conversation.get("messages") or [] if isinstance(m, dict)]
                if ids:
                    newest[str(_id(conversation["id"]))] = max(ids)
        if first:
            state["conversations"].update(newest)
        else:
            waiting = set()                          # conversations with a message not sent yet
            for item in sorted(found, key=lambda m: (m["at"], m["id"])):
                if item["at"] < started:
                    continue                         # before the watch began: an old conversation, not news
                if down or item["conversation"] in waiting or not send(message_text(item), message_url(item)):
                    down = True
                    waiting.add(item["conversation"])     # told again next look, in order
                    continue
                sent += 1
                key = str(item["conversation"])
                state["conversations"][key] = max(_id(state["conversations"].get(key)), item["id"])
                save(state)
            for key, top in newest.items():
                if int(key) not in waiting:
                    state["conversations"][key] = max(_id(state["conversations"].get(key)), top)
    if notifications is not None:
        items = [n for n in notifications.get("notifications") or [] if isinstance(n, dict)]
        if "notification" not in state:              # never read before (also when it was refused at the first look)
            state["notification"] = max([_id(n.get("id")) for n in items] + [0])
        else:
            for item in sorted(new_notifications(items, state), key=lambda n: _id(n.get("id"))):
                if skipped(item) or _id(item.get("timecreated")) < started:
                    state["notification"] = _id(item.get("id"))
                    continue
                key = check_key(item)
                if key:                              # the check's to tell: kept aside until it has, or cannot
                    state.setdefault("waiting", []).append(
                        {"key": key, "since": looked, "text": notification_text(item), "url": notification_url(item)})
                    state["notification"] = _id(item.get("id"))
                    continue
                if down or not send(notification_text(item), notification_url(item)):
                    down = True
                    break                            # told again (with the ones after it) next look
                sent += 1
                state["notification"] = _id(item.get("id"))
                save(state)
    if state.get("waiting"):
        told = known_to_check()                          # what the check has said needs no saying again
        state["waiting"] = [w for w in state["waiting"] if isinstance(w, dict) and w.get("key") not in told]
        for one in list(state["waiting"]):
            if down or looked - _id(one.get("since")) < WAIT_FOR_CHECK or not send(one.get("text"), one.get("url")):
                continue
            sent += 1
            state["waiting"].remove(one)
            save(state)
    if first:
        log.info("Moodle inbox watch: on (%d conversation(s) known)", len(state["conversations"]))
    elif sent:
        log.info("Moodle inbox watch: told %d new message(s) or notification(s)", sent)
    save(state)
    return sent
