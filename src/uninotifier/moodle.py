"""
Everything that talks to the Moodle portal and returns plain data:
course list, course content tree, activity indexes, calendar deadlines.

Content discovery uses three complementary sources, merged by item id:
  1. core_courseformat_get_state — the complete section/activity tree of a
     course (every week, every module). This is the primary source;
     core_course_get_contents itself is not exposed on this instance's AJAX
     service, and get_state returns the same tree.
  2. The per-type activity indexes (/mod/assign/index.php, /mod/quiz/index.php)
     — a confirmation pass so no assignment or quiz can slip through.
  3. The rendered course page (DOM) — fallback if get_state fails.

The server-rendered course page (fetched over HTTP, no browser) adds what the
tree lacks: the HTML of labels ("Text and media area"), activity descriptions
and section summaries, plus which activities use manual completion.
Forum topics and replies come from each forum's discussion list and
mod_forum_get_discussion_posts.
"""

import html
import json
import logging
import re
from datetime import datetime
from urllib.parse import unquote, urlparse

from lxml import html as lxml_html
from playwright.sync_api import TimeoutError as PWTimeoutError

from uninotifier import failsafe, richtext
from uninotifier.httpctx import HttpContext, not_answered
from uninotifier.zuj_auth import BASE_URL
from uninotifier import paths

log = logging.getLogger("uninotifier")

AJAX_URL = f"{BASE_URL}/lib/ajax/service.php"
SESSION_FILE = paths.DATA / "auth_state.json"


class SessionExpiredError(Exception):
    """The saved portal session no longer logs in."""


def _swallowed(area: str, headline: str, exc: BaseException, what: str, *args) -> None:
    """What a catch-all here does with what it caught, so the check goes on. Moodle not answering is one warning line
    (no traceback: an evening of dropped connections filled the log with them) and is tried again at the next run.
    Anything else is a bug or a page that changed: its traceback is logged and the owner is told once
    (failsafe.bug), so a feature never stops in silence with only a log line to show for it."""
    if not_answered(exc):
        log.warning(what + " — Moodle did not answer (%s)", *args, type(exc).__name__)
        return
    log.error(what, *args, exc_info=exc)
    failsafe.bug(f"moodle:{area}", headline, exc)

# Only these (modname, eventtype) pairs are tracked for due-date reminders:
# assignment due dates, and a quiz's opening and closing times. This Moodle
# lists a quiz among the action events by its CLOSE event only; the opening
# time comes from the upcoming-events view (fetch_deadline_events).
DEADLINE_EVENT_TYPES = {
    "assign": ("due",),
    "quiz": ("open", "close"),
}

UNTITLED = "Untitled"            # what an item or a deadline is called when Moodle gives it no name

CONTENT_ITEM_SELECTOR = 'li[data-for="cmitem"]'
INDEXED_ACTIVITY_TYPES = ("assign", "quiz")


def extract_cmid(url: str) -> str | None:
    if not url:
        return None
    match = re.search(r"[?&]id=(\d+)", url)
    return match.group(1) if match else None


def ajax_call(context, sesskey: str, methodname: str, args: dict) -> dict:
    payload = [{"index": 0, "methodname": methodname, "args": args}]
    resp = context.request.post(
        f"{AJAX_URL}?sesskey={sesskey}&info={methodname}",
        data=json.dumps(payload),
        headers={"Content-Type": "application/json"},
    )
    answer = resp.json()
    if isinstance(answer, dict):        # a failure outside the call (database, session lock): one object, not a list
        return {"error": True, "exception": answer}
    return answer[0]


def ajax_batch(context, sesskey: str, calls: list[tuple[str, dict]]) -> list[dict]:
    """Several AJAX calls in one round trip. Moodle stops at the first failing
    call, so the result may be shorter than `calls`."""
    if not calls:
        return []
    payload = [{"index": n, "methodname": m, "args": a} for n, (m, a) in enumerate(calls)]
    resp = context.request.post(
        f"{AJAX_URL}?sesskey={sesskey}&info={calls[0][0]}",
        data=json.dumps(payload),
        headers={"Content-Type": "application/json"},
    )
    return resp.json()


def fetch_html(context, url: str) -> str | None:
    """A portal page's server-rendered HTML over plain HTTP (no rendering)."""
    resp = context.request.get(url, timeout=30000)
    if "/login/" in resp.url:
        raise SessionExpiredError(f"redirected to login while fetching {url}")
    text = resp.text() if resp.ok else ""
    return text if text.strip() else None          # an empty page is one that could not be read, not one to parse


def fetch_courses(context, sesskey: str) -> dict:
    result = ajax_call(
        context, sesskey, "core_course_get_enrolled_courses_by_timeline_classification",
        {"classification": "all", "limit": 0, "offset": 0, "sort": "fullname"},
    )
    if result.get("error"):
        raise RuntimeError(f"Moodle AJAX error (course list): {result.get('exception')}")

    courses = {}
    for c in result["data"]["courses"]:
        courses[str(c["id"])] = {
            "name": c["fullname"],
            "url": c.get("viewurl") or f"{BASE_URL}/course/view.php?id={c['id']}",
        }
        # the portal's course code ("0420115", or "0420115_12" for one section): what joins a
        # Moodle course to its row of the portal's timetable (autoschedule.py)
        code = str(c.get("idnumber") or c.get("shortname") or "").strip()
        if re.fullmatch(r"\d{5,}(?:_\w+)?", code):
            courses[str(c["id"])]["code"] = code
    log.info("Found %d enrolled course(s)", len(courses))
    return courses


def fetch_course_content(page, course_id: str, course_url: str, course_name: str) -> dict:
    """Scan one course page for every piece of content (any module type),
    not just assignments. Content is rendered server-side regardless of
    whether its section is collapsed, so no "expand all" click is needed —
    but names are read via a JS-side text extraction that strips Moodle's
    hidden accessibility suffix (e.g. "Assignment"), which is more robust
    than Playwright's innerText() (which would return "" for anything
    inside a collapsed/display:none section)."""
    content = {}
    try:
        page.goto(course_url, wait_until="networkidle", timeout=30000)
    except PWTimeoutError:
        log.warning("Timed out loading course page: %s", course_name)
        return content

    items = page.locator(CONTENT_ITEM_SELECTOR)
    seen_hrefs = set()
    count = items.count()
    for i in range(count):
        item = items.nth(i)
        try:
            class_attr = item.get_attribute("class") or ""
            match = re.search(r"modtype_(\w+)", class_attr)
            if not match:
                continue
            modname = match.group(1)

            link = item.locator('a[href*="/mod/"][href*="view.php"]').first
            if link.count() == 0:
                continue  # e.g. labels: inline content with no detail page
            href = link.get_attribute("href")
            if not href or href in seen_hrefs:
                continue
            seen_hrefs.add(href)
            href = href.split("&", 1)[0]

            name = item.evaluate(
                """(el) => {
                    const nameEl = el.querySelector('.instancename');
                    if (!nameEl) return '';
                    const clone = nameEl.cloneNode(true);
                    clone.querySelectorAll('.accesshide').forEach(e => e.remove());
                    return clone.textContent.trim();
                }"""
            )
            name = re.sub(r"\s+", " ", name or "").strip() or UNTITLED

            cmid = extract_cmid(href) or str(item.get_attribute("data-id") or i)
            content[f"{course_id}-{cmid}"] = {
                "name": name,
                "type": modname,
                "course": course_name,
                "url": href,
                "cmid": cmid,
            }
        except Exception as e:
            _swallowed("content-item", "An item of a course on Moodle could not be read", e,
                       "Skipping a malformed content item in %s", course_name)

    log.info("  - %s: %d content item(s)", course_name, len(content))
    return content


def fetch_deadline_events(context, sesskey: str, limit: int = 50) -> list:
    # Moodle's core_calendar_get_action_events_by_timesort caps limitnum at 50.
    try:
        result = ajax_call(
            context, sesskey, "core_calendar_get_action_events_by_timesort",
            {"timesortfrom": 0, "limitnum": limit},
        )
    except Exception as e:
        _swallowed("deadlines", "Moodle's deadlines could not be read", e, "Could not reach the calendar deadlines endpoint")
        return []

    if result.get("error"):
        log.warning("Calendar deadlines not available: %s", result.get("exception"))
        return []
    events = result.get("data", {}).get("events", [])
    return events + _quiz_openings(context, sesskey, events)


def _quiz_openings(context, sesskey: str, action_events: list) -> list:
    """The OPEN events of the quizzes that appear among the action events (by
    their close event), from the upcoming-events view — the action list does
    not carry them. Each gets the action URL of its quiz, so update_deadlines
    can tell which quiz it belongs to. A failure only costs the opening times."""
    urls = {ev.get("instance"): (ev.get("action") or {}).get("url") or ev.get("url")
            for ev in action_events if ev.get("modulename") == "quiz"}
    if not urls:
        return []
    try:
        result = ajax_call(context, sesskey, "core_calendar_get_calendar_upcoming_view",
                           {"courseid": 1, "categoryid": 0})
    except Exception as e:
        _swallowed("quiz-openings", "Quiz opening times could not be read from Moodle", e,
                   "Could not read the upcoming events (quiz opening times)")
        return []
    if result.get("error"):
        log.warning("Upcoming events not available: %s", result.get("exception"))
        return []
    return [{**ev, "url": urls[ev.get("instance")]}
            for ev in (result.get("data") or {}).get("events", [])
            if ev.get("modulename") == "quiz" and ev.get("eventtype") == "open" and urls.get(ev.get("instance"))]


def update_deadlines(saved_deadlines: dict, events: list) -> dict:
    """Merge freshly-fetched due dates into the existing deadline state,
    keeping each item's reminder flags so a reminder already sent is never
    repeated. Any event with an unexpected shape is skipped, not fatal.

    A quiz has one entry with "opens" and "closes"; its "timestamp" (what the
    24 h / 1 h reminders count down to) is the opening time while that is
    known, else the closing time, and "event" says which. When that changes,
    the reminder flags start again: they were about the other moment."""
    deadlines = {k: dict(v) for k, v in saved_deadlines.items()}
    for ev in events:
        try:
            modname = ev.get("modulename")
            eventtype = ev.get("eventtype")
            if eventtype not in DEADLINE_EVENT_TYPES.get(modname, ()):
                continue
            timestamp = ev.get("timesort") or ev.get("timestart")
            if not timestamp:
                continue

            action = ev.get("action") or {}
            url = action.get("url") or ev.get("url") or ""
            cmid = extract_cmid(url)
            if not cmid:
                continue

            key = f"{modname}-{cmid}"
            course = ev.get("course") or {}
            existing = deadlines.get(key, {})
            if eventtype == "open" and abs(existing.get("no_opening", 0) - timestamp) < 60:
                continue        # the quiz's page no longer shows this opening (monitor/times.py): the calendar is behind
            entry = {
                "name": _event_title(ev.get("name")) or existing.get("name") or UNTITLED,
                "course": course.get("fullname") or existing.get("course") or "",
                "url": url or existing.get("url", ""),
                "type": modname,
                "timestamp": timestamp,
                "reminded_24h": existing.get("reminded_24h", False),
                "reminded_1h": existing.get("reminded_1h", False),
                "submitted": existing.get("submitted", False),
            }
            for kept in ("late_open", "notice", "hidden", "asked", "no_opening"):   # an overdue assignment that still takes one;
                if kept in existing:                    # a "closed" / "removed" notice still to be delivered; hidden
                    entry[kept] = existing[kept]
            if modname == "quiz":
                opens, closes = quiz_times(existing) if existing else (None, None)
                if eventtype == "open":
                    opens = timestamp
                else:
                    closes = timestamp
                    entry["name"] = existing.get("name") or entry["name"]
                entry.update(opens=opens, closes=closes, timestamp=opens or closes,
                             event="open" if opens else "close")
                if existing and existing.get("event", "open") != entry["event"]:
                    entry.update(reminded_24h=False, reminded_1h=False)
            deadlines[key] = entry
        except Exception as e:
            _swallowed("deadline-event", "A deadline on Moodle could not be read", e,
                       "Skipping a malformed calendar event: %r", ev)
    return deadlines


_MARKS = "[ً-ْٰ]*"      # Arabic vowel marks: the calendar writes "يُفتح", not "يفتح"
EVENT_SUFFIX_RE = re.compile(
    r"\s+(?:is due|opens|closes|" + "|".join(_MARKS.join(word) for word in ("مستحق", "يفتح", "يغلق")) + r")\s*$",
    re.I)


def _event_title(name: str | None) -> str:
    """The calendar names an event after its activity plus what happens
    ("Quiz 4 closes", "اختبار 1 يُفتح"); the activity's own name reads better in a list."""
    return EVENT_SUFFIX_RE.sub("", (name or "").strip()).strip()


_QUIZ_TIME_RE = re.compile(
    r"(Opens|Opened|Closes|Closed|Due):\s*(?:[A-Za-z]+,\s*)?(\d{1,2})\s+([A-Za-z]+)\s+(\d{4}),?\s+(\d{1,2}):(\d{2})\s*([AaPp][Mm])?")


def _printed_times(text: str) -> dict:
    """{"Opens" | "Opened" | "Closes" | "Closed" | "Due": when} for the first of each printed in `text`."""
    found = {}
    for label, day, month, year, hour, minute, half in _QUIZ_TIME_RE.findall(re.sub(r"\s+", " ", text)):
        try:
            clock = f"{hour}:{minute} {half.upper()}" if half else f"{hour}:{minute}"
            when = datetime.strptime(f"{day} {month} {year} {clock}",
                                     "%d %B %Y %I:%M %p" if half else "%d %B %Y %H:%M")
        except ValueError:
            continue
        found.setdefault(label, when.timestamp())
    return found


def quiz_page_times(html: str) -> tuple[float | None, float | None]:
    """(opens, closes) as a quiz page prints them — "Opens: Monday, 16 November 2026, 8:00 PM"
    (in the portal's own time zone, which is this PC's) — each None when not printed or not readable.
    The calendar can lag behind a quiz that was only just published; the page never does."""
    found = _printed_times(lxml_html.fromstring(html).text_content())
    return found.get("Opens"), found.get("Closes")


def fetch_quiz_times(context, quiz_url: str) -> tuple[float | None, float | None]:
    """quiz_page_times of the quiz's page; (None, None) when it could not be read."""
    try:
        html = fetch_html(context, quiz_url)
        return quiz_page_times(html) if html else (None, None)
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("quiz-dates", "A quiz's dates could not be read from its page", e,
                   "Quiz dates could not be read from %s", quiz_url)
        return None, None


def quiz_times(deadline: dict) -> tuple[float | None, float | None]:
    """(opens, closes) of a quiz entry. An entry written before quizzes had
    both carried only the opening time, as "timestamp"."""
    if "event" not in deadline:
        return deadline.get("timestamp"), None
    return deadline.get("opens"), deadline.get("closes")


def course_url(course_id: str) -> str:
    return f"{BASE_URL}/course/view.php?id={course_id}"


def screenshot_target(item: dict) -> tuple[str, str]:
    """(page url, CSS selector) of the part of the portal that shows an item:
    its card on the course page for labels, descriptions and URL activities
    (whose own page would redirect away), the main region of its own page
    otherwise."""
    course_page = course_url(item.get("course_id") or "")
    if item["type"] == "section":
        return course_page, f'li[data-id="{item["sectionid"]}"] [data-for="sectioninfo"]'
    if item["type"] in ("label", "url", "subsection") or (item["type"] == "page" and not item.get("_own_body")):
        return course_page, f'#module-{item["cmid"]}'
    return item["url"], "#region-main"


def fetch_course_tree(context, sesskey: str, course_id: str, course_name: str) -> tuple[dict, dict]:
    """The full activity tree of one course (all sections/weeks) via
    core_courseformat_get_state. Returns (content, sections); labels have no
    detail page, so their link points at their anchor on the course page."""
    result = ajax_call(context, sesskey, "core_courseformat_get_state", {"courseid": int(course_id)})
    if result.get("error"):
        raise RuntimeError(f"course state unavailable: {result.get('exception')}")
    state = json.loads(result["data"])
    sections = {
        str(s["id"]): {"title": re.sub(r"\s+", " ", html.unescape(s.get("title", ""))).strip(),
                       "url": s.get("sectionurl") or course_url(course_id)}
        for s in state.get("section", []) if s.get("visible", True)
    }

    content = {}
    for cm in state.get("cm", []):
        if not cm.get("uservisible", True):
            continue
        cmid = str(cm["id"])
        url = cm.get("url") or f"{course_url(course_id)}#module-{cmid}"
        content[f"{course_id}-{cmid}"] = {
            "name": re.sub(r"\s+", " ", html.unescape(cm.get("name", ""))).strip(),
            "type": cm.get("module", ""),
            "course": course_name,
            "url": url.split("&", 1)[0],
            "section": sections.get(str(cm.get("sectionid")), {}).get("title", ""),
            "course_id": course_id,
            "cmid": cmid,
            "done": bool(cm.get("isoverallcomplete")) or cm.get("completionstate") in (1, 2),
        }
    log.info("  - %s: %d item(s) in the course tree", course_name, len(content))
    return content, sections


def _inner_html(el) -> str:
    """The element's content as HTML: its own leading text (escaped again — lxml hands it over
    decoded), then every child with the text that follows it."""
    return html.escape(el.text or "", quote=False) + "".join(
        lxml_html.tostring(child, encoding="unicode") for child in el)


def parse_course_page(page_html: str) -> dict:
    """What only the rendered course page shows:
      bodies    cmid -> HTML of the label / activity description
      summaries sectionid -> HTML of the section summary
      manual    cmid -> done? for every activity with a manual completion toggle"""
    root = lxml_html.fromstring(page_html)
    bodies, summaries, manual = {}, {}, {}
    for li in root.xpath('//li[@data-for="cmitem"]'):
        boxes = li.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " activity-altcontent ")]')
        if boxes:
            bodies[str(li.get("data-id"))] = _inner_html(boxes[0])
    for sec in root.xpath('//li[@data-for="section"]'):
        info = sec.xpath('.//div[@data-for="sectioninfo"]')
        if not info:
            continue
        for availability in info[0].xpath('.//div[contains(@class, "section_availability")]'):
            availability.getparent().remove(availability)
        summary = _inner_html(info[0])
        if richtext.is_meaningful(summary):
            summaries[str(sec.get("data-id"))] = summary
    for btn in root.xpath('//button[@data-action="toggle-manual-completion"]'):
        manual[str(btn.get("data-cmid"))] = btn.get("data-toggletype") == "manual:undo"
    return {"bodies": bodies, "summaries": summaries, "manual": manual}


def fetch_page_body(context, url: str) -> str | None:
    """The main text of a Page module (its own content, not its description). None: the page could not be read."""
    page_html = fetch_html(context, url)
    if not page_html:
        return None
    boxes = lxml_html.fromstring(page_html).xpath(
        '//div[@role="main"]//div[contains(concat(" ", normalize-space(@class), " "), " generalbox ")]')
    if not boxes:
        return ""
    for modified in boxes[0].xpath('.//div[contains(@class, "modified")]'):
        modified.getparent().remove(modified)
    return _inner_html(boxes[0])


def _display_name(item: dict, body: str) -> str:
    """Moodle allows titles like "." — fall back to something a person can
    recognise: the label's first line, or the section's title."""
    name = item["name"]
    if len(re.findall(r"\w", name)) >= 2 and item["type"] != "label":
        return name
    if item["type"] == "label":
        return richtext.first_line(body) or name or "Text & Media"
    return item.get("section") or name or UNTITLED


TEXT_KEPT = 6000        # characters of an item's wording kept between runs, to say what an edit changed


def enrich_with_page(context, course_id: str, course_name: str, content: dict, sections: dict) -> None:
    """Attach bodies, readable names, fingerprints and manual-completion flags
    to the tree items, and add one item per section that has a summary.
    The body HTML is kept under "_body" (not persisted); its fingerprint is
    persisted as "hash" so an edit can be detected on a later run, and its
    wording as "text" so that edit can be said: what it was, what it is now."""
    page_html = fetch_html(context, course_url(course_id))
    if not page_html:
        # Without the page, bodies and fingerprints would look "removed";
        # failing makes the caller keep last run's items for this course.
        raise RuntimeError(f"course page {course_id} unavailable")
    page = parse_course_page(page_html)
    for item_id, item in list(content.items()):
        cmid = item.get("cmid")
        body = page["bodies"].get(cmid, "")
        if item["type"] == "page":
            try:
                own = fetch_page_body(context, item["url"])
            except SessionExpiredError:
                raise
            except Exception as e:  # one unreadable page must not hide the rest
                _swallowed("page", "A page on Moodle could not be read", e, "Could not read page %s", item["url"])
                own = None
            if own is None:
                item["_unread"] = True      # the description alone is not what it said last run (scan.keep_unread)
            if richtext.is_meaningful(own):
                body = f"{body}<hr>{own}" if richtext.is_meaningful(body) else own
                item["_own_body"] = True
        if item["type"] == "label" and not richtext.is_meaningful(body):
            del content[item_id]  # an empty spacer label: nothing to report
            continue
        if cmid in page["manual"]:
            item["manual"] = True
            item["done"] = page["manual"][cmid]
        item["name"] = _display_name(item, body)
        if richtext.is_meaningful(body):
            item["_body"] = body
            item["text"] = richtext.to_text(body)[:TEXT_KEPT]
            item["hash"] = richtext.digest(body)
            item["hv"] = richtext.DIGEST_VERSION
    for sid, summary in page["summaries"].items():
        sec = sections.get(sid)
        if not sec:
            continue
        content[f"{course_id}-section-{sid}"] = {
            "name": sec["title"] or "Section",
            "type": "section",
            "course": course_name,
            "url": sec["url"],
            "section": sec["title"],
            "course_id": course_id,
            "sectionid": sid,
            "_body": summary,
            "text": richtext.to_text(summary)[:TEXT_KEPT],
            "hash": richtext.digest(summary),
            "hv": richtext.DIGEST_VERSION,
        }


def fetch_activity_index(page, course_id: str, course_name: str) -> dict:
    """Confirmation pass over /mod/<type>/index.php for assignments and
    quizzes. Moodle 5 redirects these to the course activity overview, which
    lists the activities as links."""
    found = {}
    for modname in INDEXED_ACTIVITY_TYPES:
        try:
            page.goto(f"{BASE_URL}/mod/{modname}/index.php?id={course_id}",
                      wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(800)
            links = page.locator(f'a[href*="/mod/{modname}/view.php"]')
            for i in range(links.count()):
                href = links.nth(i).get_attribute("href") or ""
                cmid = extract_cmid(href)
                if not cmid:
                    continue
                name = re.sub(r"\s+", " ", links.nth(i).inner_text() or "").strip()
                found.setdefault(f"{course_id}-{cmid}", {
                    "name": name or UNTITLED,
                    "type": modname,
                    "course": course_name,
                    "url": href.split("&", 1)[0],
                    "section": "",
                    "cmid": cmid,
                })
        except Exception as e:
            _swallowed("activity-index", "A course's list of assignments or quizzes could not be read from Moodle", e,
                       "Activity index check failed (%s, %s)", modname, course_name)
    return found


def scan_course(context, sesskey: str, course_id: str, course: dict) -> dict:
    """One course over plain HTTP: its activity tree plus the text only the
    rendered course page carries. Raises when the tree can't be read — the
    caller then falls back to scan_course_in_browser."""
    name = course["name"]
    content, sections = fetch_course_tree(context, sesskey, course_id, name)
    enrich_with_page(context, course_id, name, content, sections)
    return content


def scan_course_in_browser(page, course_id: str, course: dict) -> dict:
    """Fallback when the tree is unavailable: read the course page's DOM."""
    return fetch_course_content(page, course_id, course["url"], course["name"])


def deep_check(page, course_id: str, course_name: str, content: dict) -> int:
    """Confirmation pass through the browser-rendered activity indexes; adds
    any assignment/quiz the tree missed to `content` and returns how many."""
    added = 0
    for item_id, item in fetch_activity_index(page, course_id, course_name).items():
        if item_id not in content:
            log.info("  + index check found an item the tree missed: %s", item["name"])
            content[item_id] = item
            added += 1
    return added


# ------------------------------------------------- submission status

SUBMITTED_RE = re.compile(r"submitted\s+for\s+grading|تم\s+التسليم\s+للتقييم", re.I)


def parse_submission_status(table_text: str, has_submitted_cell: bool = False) -> bool:
    """True when the submission-status block says the work was handed in.
    Only that block is inspected, so "Submitted" elsewhere on the page
    (a lecturer's feedback, a due-date note) can't trigger it."""
    return has_submitted_cell or bool(SUBMITTED_RE.search(table_text or ""))


def _with_class(tree, *classes: str) -> list:
    """Elements carrying any of the CSS classes."""
    return tree.xpath("//*[" + " or ".join(
        f"contains(concat(' ', normalize-space(@class), ' '), ' {c} ')" for c in classes) + "]")


# activity address -> the dates its page shows, as the submission or attempt reading last saw it
PAGE_DATES: dict[str, dict] = {}

_DATE_FIELDS = {"Opens": "opens", "Opened": "opens", "Closes": "closes", "Closed": "closes", "Due": "due"}


def page_dates(tree) -> dict:
    """{"opens" | "closes" | "due": when} from an activity page's own dates block ("Opened: … Due: …"); empty when
    the page has none."""
    blocks = tree.xpath('//*[@data-region="activity-dates"]')
    if not blocks:
        return {}
    text = " ".join(blocks[0].itertext())
    return {_DATE_FIELDS[label]: at for label, at in _printed_times(text).items()}


# An assignment page's address -> the instructor's files on it (page_files), for those the run reads anyway.
PAGE_FILES: dict[str, list] = {}

_ATTACHED_RE = re.compile(r"/mod_assign/(?:introattachment|intro|activityattachment)/")


def page_files(tree) -> list[tuple[str, str, str]]:
    """(name, address, key) of the files an instructor put on an assignment page: never your own submission, and only
    from Moodle itself (the address is fetched with your session). The key changes when a file is uploaded again."""
    found = {}
    for link in tree.xpath('//a[contains(@href, "/pluginfile.php/")]'):
        url = link.get("href")
        path = urlparse(url).path
        if not url.startswith(BASE_URL + "/") or not _ATTACHED_RE.search(path) or "/../" in unquote(path):
            continue
        stamp = link.xpath('ancestor::li[1]//*[contains(@class, "fileuploadsubmissiontime")]//text()')
        key = f'{path}|{" ".join(" ".join(stamp).split())}'
        found.setdefault(key, (unquote(path.rsplit("/", 1)[-1]), url, key))
    return list(found.values())


def fetch_page_files(context, assign_url: str) -> list | None:
    """page_files of one assignment; None when its page could not be read."""
    try:
        html = fetch_html(context, assign_url)
        return page_files(lxml_html.fromstring(html)) if html else None
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("page-files", "An assignment's files could not be read", e, "Reading the files of %s failed",
                   assign_url)
        return None


def fetch_submission_status(context, assign_url: str) -> bool | None:
    """True = submitted for grading, False = still pending, None = the page
    could not be read (the caller keeps the previous knowledge). The status
    block is part of the server-rendered page, so no browser is needed."""
    try:
        html = fetch_html(context, assign_url)
        if not html:
            return None
        tree = lxml_html.fromstring(html)
        blocks = _with_class(tree, "submissionstatustable", "submissionsummarytable")
        if not blocks:
            return None
        PAGE_DATES[assign_url] = page_dates(tree)
        PAGE_FILES[assign_url] = page_files(tree)
        text = " ".join(b.text_content() for b in blocks)
        return parse_submission_status(text, bool(_with_class(tree, "submissionstatussubmitted")))
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("submission-status", "An assignment's submission status could not be read", e,
                   "Submission status check failed for %s", assign_url)
        return None


def read_submission(html: str) -> dict | None:
    """An assignment page -> {"submitted", "accepting"}: was the work handed in, and does the page
    still take a submission (its Add / Edit submission button — the form that posts
    action=editsubmission, whatever the language)? None when it is not a readable assignment page."""
    tree = lxml_html.fromstring(html)
    blocks = _with_class(tree, "submissionstatustable", "submissionsummarytable")
    if not blocks:
        return None
    text = " ".join(b.text_content() for b in blocks)
    accepting = bool(tree.xpath("//form[.//input[@name='action' and @value='editsubmission']]"
                                " | //a[contains(@href, 'action=editsubmission')]"))
    return {"submitted": parse_submission_status(text, bool(_with_class(tree, "submissionstatussubmitted"))),
            "accepting": accepting}


def fetch_submission_state(context, assign_url: str) -> dict | None:
    """read_submission of the assignment's page; None when it could not be read."""
    try:
        html = fetch_html(context, assign_url)
        state = read_submission(html) if html else None
        if state is not None:
            PAGE_FILES[assign_url] = page_files(lxml_html.fromstring(html))     # an overdue one's files, from here
        return state
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("submission-state", "An assignment's submission could not be read", e,
                   "Submission state check failed for %s", assign_url)
        return None


def activity_exists(context, url: str) -> bool | None:
    """False when Moodle answers that the activity is not there any more (deleted: 404), True when
    its page opens, None when that could not be told (the network, another error)."""
    try:
        resp = context.request.get(url, timeout=30000)
    except Exception:
        return None
    if "/login/" in resp.url:
        raise SessionExpiredError(f"redirected to login while fetching {url}")
    return False if resp.status == 404 else True if resp.ok else None


def activity_state(context, url: str) -> str | None:
    """What an activity's own address says: "gone" (deleted: 404), "hidden" (it leads back to the course page),
    "restricted" (on the course, but closed to you: another group's, or not open yet), "shown" (it opens). None when
    that could not be told."""
    try:
        resp = context.request.get(url, timeout=30000)
    except Exception:
        return None
    if "/login/" in resp.url:
        raise SessionExpiredError(f"redirected to login while fetching {url}")
    if resp.status == 404:
        return "gone"
    if "/course/view.php" in resp.url:
        return "hidden"
    if resp.url.split("?", 1)[0].endswith("/restricted"):
        return "restricted"
    return "shown" if resp.ok else None


def quiz_attempted(html: str) -> bool | None:
    """True once the quiz page lists an attempt of yours ("Summary of your
    previous attempts" — the quizattemptsummary table), False when it is a
    readable quiz page without one, None when it is not a quiz page at all."""
    tree = lxml_html.fromstring(html)
    # Moodle 5 shows one card per attempt (quizreviewsummary); older ones a single table
    if _with_class(tree, "quizreviewsummary", "quizattemptsummary"):
        return True
    return False if _with_class(tree, "quizinfo", "quizattempt") else None


GRADE_HEADERS = {"grade", "العلامة", "الدرجة"}
_FRACTION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:/|out of|من)\s*(\d+(?:\.\d+)?)", re.I)


def _plain_number(text: str) -> str:
    """'5.00' -> '5', '4.50' -> '4.5'."""
    return text.rstrip("0").rstrip(".") if "." in text else text


def parse_grade(text: str) -> str | None:
    """'5.00 out of 5.00 (100%)', '80.00 / 100.00' -> '5/5', '80/100'."""
    match = _FRACTION_RE.search(text or "")
    return f"{_plain_number(match.group(1))}/{_plain_number(match.group(2))}" if match else None


def task_grade(html: str) -> str | None:
    """Your mark as an assignment or quiz page shows it, or None while there is
    none: a quiz's "Your final grade for this quiz is 5.00/5.00" (else the best
    "Grade" row of its attempts), an assignment's "Grade" row under Feedback."""
    tree = lxml_html.fromstring(html)
    for box in tree.xpath('//*[@role="main"]//*[@id="feedback"]'):
        grade = parse_grade(box.text_content())
        if grade:
            return grade
    found = []
    for row in tree.xpath('//*[@role="main"]//table//tr'):
        cells = [re.sub(r"\s+", " ", c.text_content()).strip() for c in row.xpath("./th|./td")]
        if len(cells) >= 2 and cells[0].rstrip(":").strip().lower() in GRADE_HEADERS:
            grade = parse_grade(cells[1])
            if grade:
                found.append(grade)

    def share(grade: str) -> float:
        got, top = (float(n) for n in grade.split("/"))
        return got / top if top else 0.0
    return max(found, key=share) if found else None


def fetch_task_page(context, url: str) -> tuple[bool | None, str | None]:
    """(attempted?, grade) of a quiz page, (None, grade) of an assignment's;
    (None, None) when the page could not be read."""
    try:
        html = fetch_html(context, url)
        if not html:
            return None, None
        return (quiz_attempted(html) if "/mod/quiz/" in url else None), task_grade(html)
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("grade", "A task's grade could not be read from its page", e, "Grade check failed for %s", url)
        return None, None


def fetch_quiz_attempted(context, quiz_url: str) -> bool | None:
    """Whether a quiz has been attempted (see quiz_attempted); None = unreadable."""
    try:
        html = fetch_html(context, quiz_url)
        if not html:
            return None
        PAGE_DATES[quiz_url] = page_dates(lxml_html.fromstring(html))
        return quiz_attempted(html)
    except SessionExpiredError:
        raise
    except Exception as e:
        _swallowed("quiz-attempt", "A quiz's attempts could not be read from its page", e,
                   "Quiz attempt check failed for %s", quiz_url)
        return None


# --------------------------------------------------------------- forums

DISCUSSION_RE = re.compile(r"discuss\.php\?d=(\d+)")
POSTS_PER_BATCH = 25


def _post(raw: dict, forum_url: str) -> dict:
    return {
        "id": str(raw["id"]),
        "discussion": str(raw.get("discussionid", "")),
        "subject": re.sub(r"\s+", " ", raw.get("subject") or "").strip(),
        "author": ((raw.get("author") or {}).get("fullname") or "").strip(),
        "time": raw.get("timecreated") or 0,
        "html": raw.get("message") or "",
        "is_reply": bool(raw.get("hasparent") or raw.get("parentid")),
        "url": ((raw.get("urls") or {}).get("view") or forum_url),
        "attachments": [(a.get("filename") or "attachment", a.get("url") or a.get("fileurl"))
                        for a in raw.get("attachments") or [] if a.get("url") or a.get("fileurl")],
    }


def fetch_forum_posts(context, sesskey: str, forum_url: str) -> list[dict] | None:
    """Every post (topic openers and replies) of one forum, oldest first.
    None when the forum couldn't be read at all; a discussion that fails on
    its own is skipped and simply retried on the next run."""
    page_html = fetch_html(context, forum_url)
    if page_html is None:
        return None
    ids = list(dict.fromkeys(DISCUSSION_RE.findall(page_html)))
    posts, pending = [], [int(d) for d in ids]
    while pending:
        batch, pending = pending[:POSTS_PER_BATCH], pending[POSTS_PER_BATCH:]
        calls = [("mod_forum_get_discussion_posts",
                  {"discussionid": d, "sortby": "created", "sortdirection": "ASC"}) for d in batch]
        results = ajax_batch(context, sesskey, calls)
        if not results:
            log.warning("Forum %s: empty response for its discussions", forum_url)
            break
        for n, result in enumerate(results):
            if result.get("error"):
                log.warning("Forum discussion %s unreadable: %s", batch[n], result.get("exception"))
                continue
            posts += [_post(p, forum_url) for p in (result.get("data") or {}).get("posts", [])]
        # Moodle stops a batch after its first failing call (which is the
        # last result): requeue the calls that never ran.
        pending = batch[len(results):] + pending
    return sorted(posts, key=lambda p: (p["time"], int(p["id"])))


# ----------------------------------------------------------- completion

COMPLETION_METHOD = "core_completion_update_activity_completion_status_manually"


def set_completion(context, sesskey: str, cmid: str, done: bool) -> bool:
    """Tick or untick an activity's manual "Mark as done" toggle."""
    try:
        result = ajax_call(context, sesskey, COMPLETION_METHOD, {"cmid": int(cmid), "completed": done})
    except Exception as e:
        _swallowed("completion", "Mark as done could not be changed on Moodle", e, "Completion update failed for cm %s", cmid)
        return False
    ok = not result.get("error") and (result.get("data") or {}).get("status") is True
    if not ok:
        log.warning("Completion update refused for cm %s: %s", cmid, result.get("exception"))
    return ok


def http_set_completion(cmid: str, done: bool) -> bool:
    """set_completion without a browser (the bot's Mark as Done), over the same HTTP layer as
    every other Moodle request — with its retries. Raises SessionExpiredError when there is no
    saved session, or it no longer signs in."""
    http = HttpContext.from_state_file(SESSION_FILE)
    sesskey = http.sesskey() if http else None
    if not sesskey:
        raise SessionExpiredError("the saved portal session has expired")
    result = ajax_call(http, sesskey, COMPLETION_METHOD, {"cmid": int(cmid), "completed": done})
    return not result.get("error") and (result.get("data") or {}).get("status") is True


# ------------------------------------------------------------ teachers

_TEACHERS_JS = """() => [...document.querySelectorAll('table#participants tbody tr')]
    .map(tr => [...tr.querySelectorAll('th,td')].map(c => c.innerText.trim()))
    .filter(c => c.length >= 4 && c[1] && /teacher/i.test(c[2]))
    .map(c => ({name: c[1], role: c[2], groups: c[3]}))"""


def fetch_teachers(page, course_id: str) -> list | None:
    """Teachers listed on a course's participants page, as
    [{'name', 'role', 'groups'}]. Courses that don't list their teachers give
    []; None means the page could not be read."""
    try:
        page.goto(f"{BASE_URL}/user/index.php?id={course_id}&perpage=5000",
                  wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector("table#participants", timeout=30000)
        except PWTimeoutError:
            if "/login/" in (page.url or ""):
                raise
            # the page came and its table did not: a course that hides it, or Moodle renamed table#participants
            log.warning("Course %s: no table#participants on its participants page; teachers not read", course_id)
            return None
        return page.evaluate(_TEACHERS_JS)
    except Exception as e:
        _swallowed("teachers", "The teachers of a course could not be read from Moodle", e,
                   "Could not read the teachers of course %s", course_id)
        return None
