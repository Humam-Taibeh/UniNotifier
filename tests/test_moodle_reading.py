"""Reading Moodle: pages, the HTTP layer, sign-in and its second factor, the watchdogs."""

from support import (COURSE_PAGE, FAKE_MICROSOFT, _legacy_markdown_ok, monitor_failure_kind, _package,
                     _REAL_SYNC_PLAYWRIGHT, _resilience_checks)

import json
import logging
import tempfile
import time
from datetime import datetime
from pathlib import Path

from uninotifier import heartbeat
from uninotifier import archive
from uninotifier import media
from uninotifier import moodle
from uninotifier import notifier


def test_richtext_and_course_page():
    from uninotifier import richtext
    page = moodle.parse_course_page(COURSE_PAGE)
    assert page["manual"] == {"19793": False, "20770": True, "21747": False}
    assert set(page["bodies"]) == {"19793", "21747"}
    assert list(page["summaries"]) == ["11"]   # empty / "." summaries are ignored
    desc = richtext.to_text(page["bodies"]["21747"])
    assert desc.startswith("*Overview*") and "*Grades*" in desc, desc
    assert "1. 30% activities\n2. 30% midterm\n3. 40% final" in desc, desc
    label = page["bodies"]["19793"]
    assert richtext.first_line(label) == "Arabic Communication"
    assert richtext.image_paths(label) == ["/pluginfile.php/1/mod_label/intro/banner.jpg"]
    assert "Lecture time :" in richtext.to_text(label)
    summary = richtext.to_text(page["summaries"]["11"])
    assert "[Teams](https://teams.microsoft.com/l/meetup-join/abc)" in summary, summary
    assert richtext.links(page["summaries"]["11"]) == ["https://teams.microsoft.com/l/meetup-join/abc"]
    # fingerprints: markup / cache-buster churn is not an edit, a text change is
    assert richtext.digest(label) == richtext.digest(label.replace("?time=5", "?time=9").replace("<p>", "<p class='x'>"))
    assert richtext.digest(label) != richtext.digest(label.replace("Office hours :", "Office hours : Sun 10-12"))
    assert not richtext.is_meaningful("<p>.</p>") and richtext.is_meaningful(label)
    assert richtext.to_text("<p>a_b *c*</p>") == "a\\_b \\*c\\*"


def test_text_before_the_first_tag_is_part_of_a_description():
    """A description written as plain text followed by markup ("Read this <b>first</b>") lost its
    opening words: only the child elements were kept. (Measured on the recorded real pages: every
    body there starts with an element, so no fingerprint moves.)"""
    from uninotifier import richtext
    page = moodle.parse_course_page(
        '<ul><li data-for="cmitem" data-id="7"><div class="activity-altcontent">Bring a &lt;laptop&gt; and '
        '<b>your ID</b> on Sunday</div></li>'
        '<li data-for="cmitem" data-id="8"><div class="activity-altcontent">Only words</div></li></ul>')
    assert richtext.to_text(page["bodies"]["7"]) == "Bring a <laptop> and your ID on Sunday", page["bodies"]["7"]
    assert richtext.to_text(page["bodies"]["8"]) == "Only words"


def test_html_comments_are_not_text():
    """Text pasted from Word carries HTML comments ("<!--[if gte mso 9]>…<![endif]-->"). A comment is
    not an element: reading its class used to raise, which failed the whole course's read. It is
    skipped — only the text that follows it is kept."""
    from uninotifier import richtext
    pasted = ("<p>Hello</p><!--[if gte mso 9]><xml><o:Settings>JUNK</o:Settings></xml><![endif]-->"
              "<p>World <!-- a note -->again</p><?php echo 1 ?><p>End</p>")
    text = richtext.to_text(pasted)
    assert text == "Hello\nWorld again\nEnd", text
    assert richtext.plain_text(pasted) == "HelloWorld againEnd"
    assert richtext.digest(pasted) == richtext.digest(pasted.replace("JUNK", "OTHER")), "a comment is not content"


def test_display_names_and_completion_policy():
    item = {"name": ".", "type": "page", "section": "مقدمة المادة", "cmid": "1"}
    assert moodle._display_name(item, "") == "مقدمة المادة"
    assert moodle._display_name({**item, "type": "label", "name": "x ..."}, "<p>Office hours</p>") == "Office hours"
    assert moodle._display_name({**item, "name": "Week 1"}, "") == "Week 1"
    assert "quiz" in media.NEVER_DONE_TYPES and "assign" not in media.AUTO_DONE_TYPES
    from uninotifier.monitor import notify
    read = {"name": "n", "type": "page", "course": "c", "url": "u", "cmid": "1", "manual": True, "done": True,
            "section": "n"}
    msg = media.build_item_message(read, None)
    assert msg.splitlines() == ["*New Page*", "", "*n*", "c"], "no section that repeats the name, no tick line"
    assert notify.app_extra(read) == {"cmid": "1", "done": True}, "the app still knows it is done"


def test_forum_messages_and_state():
    forum = {"name": "Announcements", "course": "20261-Big Data-AllSec-3-", "type": "forum"}
    post = {"id": "9", "subject": "Midterm moved", "author": "Dr. Hani", "time": 2e9,
            "is_reply": False, "attachments": [("a.pdf", "u")], "html": "<p>Sunday</p>"}
    msg = media.build_forum_post_message(forum, post)
    assert "New Announcement" in msg and "Midterm moved" in msg and "Attachments:* 1" in msg
    assert "New Forum Reply" in media.build_forum_post_message(forum, {**post, "is_reply": True})
    assert "New Forum Topic" in media.build_forum_post_message({**forum, "name": "Q&A"}, post)
    monitor = _package("uninotifier.monitor")
    p = lambda i: {"id": str(i)}
    saved = {"forums": {"5-1": ["1", "2"]}, "content": {"5-1": {}, "5-2": {}}}
    fresh = monitor.new_forum_posts(saved, {"5-1": [p(1), p(2), p(3)], "5-2": [p(4)],
                                            "5-3": [p(5)], "5-4": None}, notify_new=True)
    # known forum -> only the unseen post; known-but-never-read forum -> baseline;
    # brand-new forum -> everything; unreadable -> nothing
    assert fresh == {"5-1": [p(3)], "5-3": [p(5)]}, fresh


def test_edit_detection():
    monitor = _package("uninotifier.monitor")
    saved = {"content": {"a": {"hash": "1"}, "b": {"hash": "2"}, "c": {}}}
    content = {"a": {"hash": "1"}, "b": {"hash": "3"}, "c": {"hash": "4"}, "d": {"hash": "5"}}
    assert monitor.edited_items(saved, content) == ["b"]
    assert monitor.public({"name": "x", "_body": "<p>", "hash": "1"}) == {"name": "x", "hash": "1"}


def test_mfa_flow():
    """The Microsoft sign-in, screen by screen, answered from the app: the phone is pushed what to do (the number to
    type travels only in that push, never in a kept message or a file); "text me a code instead" walks to the SMS
    code; a wrong code is asked for again, the right one gets through; a second timeout, a denial or no answer in
    time end the attempt, told in the app once."""
    from uninotifier import mfa
    from uninotifier.zuj_auth import MFARequiredError
    sync_playwright = _REAL_SYNC_PLAYWRIGHT            # a local page, on purpose: the guard is for accidents

    told, pushed = [], []
    with tempfile.TemporaryDirectory() as tmp:
        keep = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE, mfa._tell_app, notifier.send_message)
        mfa.MFA_REQUEST, mfa.MFA_RESPONSE = Path(tmp) / "req.json", Path(tmp) / "resp.json"
        mfa._tell_app = lambda title, body: pushed.append((title, body))
        notifier.send_message = lambda text, picture=None: told.append(text) or True
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page()
                page.set_content(FAKE_MICROSOFT)

                # 1. number matching -> the number goes to the phone's push alone, once
                page.evaluate("show('number')")
                handler = mfa.SignIn()
                handler.step(page)
                handler.step(page)
                assert len(pushed) == 1 and "47" in pushed[0][0] and "type 47" in pushed[0][1], pushed
                assert page.is_checked("#idChkBx_SAOTCAS_TD"), "'don't ask again' should be ticked"
                assert mfa.read_request()["expects"] == "choice" and mfa.read_request()["number"] is True
                # the file holds a random id, times, and whether a number shows: a "47" in the id or a time is chance
                kept = json.loads(mfa.MFA_REQUEST.read_text(encoding="utf-8"))
                assert set(kept) == {"id", "created", "expects", "number", "rejected", "step", "since", "until"}, kept
                assert all(isinstance(kept[k], float) for k in ("created", "since", "until")) \
                    and kept["number"] is True and told == [], "the number is never written down, nor kept as a message"

                # 2. "Text me a code instead" -> another way -> SMS -> code screen
                assert mfa.ask_for_sms()
                handler.step(page)                       # clicks "I can't use my Authenticator"
                assert mfa.detect(page) == "proofs"
                handler.step(page)                       # chooses OneWaySMS
                assert mfa.detect(page) == "code"
                handler.step(page)                       # asks for the code in the app
                assert "needs a code" in pushed[-1][0] and mfa.read_request()["expects"] == "code"

                # 3. a wrong code is asked for again, the right one gets through
                assert mfa.submit_code("000 000")
                handler.step(page)
                assert mfa.read_request()["expects"] == "checking" and not mfa.submit_code("111111"), "nothing asked meanwhile"
                handler.step(page)
                assert mfa.read_request()["expects"] == "code" and mfa.read_request()["rejected"] is True
                assert mfa.submit_code("123456")
                handler.step(page)
                assert page.locator("#finished").count() == 1
                handler.succeeded()
                assert not mfa.MFA_REQUEST.exists() and told == []

                # 4. timeout: one fresh request, then give up (told once)
                handler = mfa.SignIn()
                page.evaluate("show('timeout')")
                handler.step(page)
                assert mfa.detect(page) == "number", "a fresh request was sent"
                page.evaluate("show('timeout')")
                try:
                    handler.step(page)
                    raise AssertionError("second timeout should give up")
                except MFARequiredError as e:
                    assert e.notified and "No response" in told[-1] and "once an hour" in told[-1], told
                    assert "*Try now* on Today" in told[-1], "it says how to try again"

                # 5. denied, and 6. nobody answers before the deadline
                for screen, expected in (("denied", "denied"), ("number", "expired")):
                    handler = mfa.SignIn(wait_seconds=0 if screen == "number" else 300)
                    page.evaluate(f"show('{screen}')")
                    if screen == "number":
                        handler.started, handler.deadline = time.time(), time.monotonic() - 1
                    try:
                        handler.step(page)
                        raise AssertionError(f"{screen} should end the attempt")
                    except MFARequiredError as e:
                        assert e.notified and expected in told[-1].lower() and not mfa.MFA_REQUEST.exists(), told[-1]
                        # a wrong number tapped by mistake is "denied" too: how to get another one is the first thing said
                        assert "*Try now* on Today" in told[-1], told[-1]
                        if screen == "denied":
                            assert told[-1].index("wrong number") < told[-1].index("change your university password")
                assert not any("47" in text for text in told), "no kept message carries the number"
                browser.close()
        finally:
            mfa.MFA_REQUEST, mfa.MFA_RESPONSE, mfa._tell_app, notifier.send_message = keep


class _MicrosoftPage:
    """Microsoft's sign-in, screen by screen, for zuj_auth.login_via_sso. Screens: "portal" (back on Moodle),
    "email", "pick" (Use my password), "password", "wrong" (the password again, with an error), "kmsi" (Stay signed in?),
    "mfa" (the second-factor page, approved after `approve_after` waits), "change" (Update your password: three
    password boxes, left after `approve_after` waits), "again" (one password box, typed by the person, left the same
    way), "blank" (nothing to press).
    wait_for_timeout moves `clock`, so the time limits pass at once."""

    def __init__(self, clock, screens, approve_after=None):
        self.clock, self.screens, self.at, self.approve_after, self.mfa_waits = clock, screens, 0, approve_after, 0
        self.filled, self.url = {}, "about:blank"

    @property
    def screen(self):
        return self.screens[self.at]

    def advance(self):
        self.at = min(self.at + 1, len(self.screens) - 1)
        self.url = ("https://elearning.zuj.edu.jo/my/" if self.screen == "portal"
                    else "https://login.microsoftonline.com/common/oauth2")

    def goto(self, url, wait_until=None):               # the OIDC address redirects: back to Moodle, or to Microsoft
        self.url = ("https://elearning.zuj.edu.jo/my/" if self.screen == "portal"
                    else "https://login.microsoftonline.com/common/oauth2")

    def fill(self, selector, value):
        if selector == 'input[type="email"]' and self.screen != "email":
            raise TimeoutError(f'Page.fill: Timeout 30000ms exceeded: waiting for locator("{selector}")')
        self.filled[selector] = value

    def click(self, selector):
        self.advance()

    def wait_for_load_state(self, *args, **kwargs):
        pass

    def wait_for_timeout(self, ms):
        self.clock.now += ms / 1000
        if self.screen in ("mfa", "change", "again") and self.approve_after is not None:
            self.mfa_waits += 1
            if self.mfa_waits >= self.approve_after:
                self.advance()

    def locator(self, selector):
        shown = {'meta[name="PageID"]': self.screen == "mfa",
                 'input[type="email"]': self.screen == "email",
                 'input[type="password"]': self.screen in ("password", "wrong", "change", "again"),
                 'input[type="password"]:visible': {"password": 1, "wrong": 1, "change": 3, "again": 1}.get(self.screen, 0),
                 "#usernameError, #passwordError, #errorText": self.screen == "wrong",
                 "#idSIButton9": self.screen == "kmsi"}
        return _MicrosoftLocator(self, shown.get(selector, False))

    def get_by_text(self, text, exact=False):
        return _MicrosoftLocator(self, self.screen == "pick" and text == "Use my password")


class _MicrosoftLocator:
    def __init__(self, page, shown):
        self.page, self.shown, self.first = page, shown, self

    def count(self):
        return int(self.shown)

    def is_visible(self):
        return bool(self.shown)

    def is_enabled(self):
        return True

    def get_attribute(self, name):
        return "ConvergedTFA"

    def text_content(self):
        return " Your account or password is incorrect. "

    def fill(self, value):
        self.page.filled["password"] = value

    def click(self):
        self.page.advance()


def test_the_microsoft_sign_in_reacts_to_each_screen():
    """zuj_auth.login_via_sso drives whatever Microsoft shows: still signed in (nothing filled), the e-mail, "Use my
    password", the password, "Stay signed in?". A refused password is said in Microsoft's own words, without the
    password. A second factor with nobody to relay it stops at once; with the chat relay it waits for the approval;
    a person at the window is given the time. A sign-in that never ends gives up. is_authenticated reads the address."""
    from uninotifier import zuj_auth

    class Clock:
        now = 500.0

        def monotonic(self):
            return self.now

    class Relay:
        def __init__(self):
            self.steps, self.done = 0, 0

        def step(self, page):
            self.steps += 1

        def succeeded(self):
            self.done += 1

    secret = "made-up-pass#3"
    keep = zuj_auth.time
    zuj_auth.time = clock = Clock()
    try:
        def sign_in(screens, **kwargs):
            page = _MicrosoftPage(clock, screens, kwargs.pop("approve_after", None))
            zuj_auth.login_via_sso(page, "student@example.edu", secret, **kwargs)
            return page

        relay = Relay()
        page = sign_in(["portal"], mfa_handler=relay)
        assert page.filled == {} and relay.done == 1, "Microsoft still remembered you: nothing is typed"

        # A day with the PC off: Microsoft remembers the password and opens straight at the second factor. There is no
        # e-mail box; waiting for one failed every run, and nothing was ever asked in the app.
        relay = Relay()
        page = sign_in(["mfa", "portal"], mfa_handler=relay, approve_after=3)
        assert page.screen == "portal" and page.filled == {}, "nothing to type at the second factor"
        assert relay.steps >= 1 and relay.done == 1, "the second factor was handed to the app"
        try:
            sign_in(["mfa"])
            raise AssertionError("a second factor with nobody to approve it must raise")
        except zuj_auth.MFARequiredError as raised:
            assert "login_refresh" in str(raised)

        # ...or straight at the password
        page = sign_in(["password", "portal"])
        assert page.filled == {"password": secret}

        page = sign_in(["email", "pick", "password", "kmsi", "portal"])
        assert page.filled == {'input[type="email"]': "student@example.edu", "password": secret}

        try:
            sign_in(["email", "password", "wrong"])
            raise AssertionError("a refused password must raise")
        except zuj_auth.InvalidCredentialsError as raised:
            assert str(raised) == "Your account or password is incorrect." and secret not in str(raised)

        # "Update your password" after a right one: never counted as a refusal; a person at the window does it
        try:
            sign_in(["email", "password", "change"])
            raise AssertionError("nobody there to change it: the sign-in must stop")
        except zuj_auth.PasswordChangeError as raised:
            assert "change your password" in str(raised) and "incorrect" not in str(raised)
        assert issubclass(zuj_auth.PasswordChangeError, zuj_auth.InvalidCredentialsError), "counted: not sent for ever"

        def walk(screens, waits=None):
            page = _MicrosoftPage(clock, screens, waits)
            changed = zuj_auth.login_via_sso(page, "student@example.edu", secret, interactive=True, timeout_seconds=900)
            return page.screen, changed

        assert walk(["email", "password", "change", "portal"], 30) == ("portal", True)
        assert walk(["email", "password", "change", "again", "portal"], 30) == ("portal", True), "the new one is yours"
        assert walk(["email", "password", "portal"]) == ("portal", False)

        try:
            sign_in(["email", "password", "mfa"])
            raise AssertionError("a second factor with nobody to approve it must raise")
        except zuj_auth.MFARequiredError as raised:
            assert "login_refresh" in str(raised)

        relay = Relay()
        sign_in(["email", "password", "mfa", "portal"], approve_after=2, mfa_handler=relay)
        assert relay.steps >= 1 and relay.done == 1, "the chat relay saw the second factor through"

        started = clock.now
        sign_in(["email", "password", "mfa", "portal"], approve_after=40, interactive=True, timeout_seconds=10)
        assert clock.now - started > 10, "a person at the window gets more than the usual time"

        try:
            sign_in(["email", "blank"], timeout_seconds=30)
            raise AssertionError("a sign-in that never ends must give up")
        except zuj_auth.MFARequiredError:
            raise AssertionError("nothing asked for a second factor")
        except zuj_auth.LoginError as raised:
            assert "did not reach the portal" in str(raised)
    finally:
        zuj_auth.time = keep

    class Lands:
        def __init__(self, url):
            self.url, self.landing = "about:blank", url

        def goto(self, url, wait_until=None):
            self.url = self.landing
    assert zuj_auth.is_authenticated(Lands("https://elearning.zuj.edu.jo/my/")) is True
    assert zuj_auth.is_authenticated(Lands("https://elearning.zuj.edu.jo/login/index.php")) is False

    sent = []

    class Context:
        def new_cdp_session(self, page):
            return type("Cdp", (), {"send": lambda self, method, params: sent.append((method, params))})()
    zuj_auth.install_virtual_authenticator(Context(), object())
    assert [m for m, _ in sent] == ["WebAuthn.enable", "WebAuthn.addVirtualAuthenticator"]
    assert sent[0][1] == {"enableUI": False}, "no Windows Hello window may ever open"


def test_the_browser_fallback_reads_a_course_and_its_activity_index():
    """When Moodle's quick HTTP route fails, the course is read from its rendered page: every module with a page of its
    own (a label has none), the hidden accessibility words taken off its name, a nameless one called Untitled, a link
    seen twice kept once. The confirmation pass reads the assignment and quiz indexes and adds only what the tree
    missed. A page that times out gives an empty course, never an error. A real headless Chromium reads pages served
    from memory: nothing goes on the network."""
    from uninotifier import moodle
    base = moodle.BASE_URL
    course_page = f"""<html><body><ul>
      <li data-for="cmitem" class="activity modtype_assign" data-id="501">
        <a href="{base}/mod/assign/view.php?id=501&forceview=1"><span class="instancename">Essay 1
          <span class="accesshide"> Assignment</span></span></a></li>
      <li data-for="cmitem" class="activity modtype_resource" data-id="502">
        <a href="{base}/mod/resource/view.php?id=502"><span class="instancename">  Week   1 slides </span></a></li>
      <li data-for="cmitem" class="activity modtype_label" data-id="503"><div>Welcome to the course</div></li>
      <li data-for="cmitem" class="activity modtype_quiz" data-id="504">
        <a href="{base}/mod/quiz/view.php?id=504"><span class="instancename"><span class="accesshide">Quiz</span></span></a></li>
      <li data-for="cmitem" class="activity modtype_resource" data-id="505">
        <a href="{base}/mod/resource/view.php?id=502"><span class="instancename">Same link again</span></a></li>
      <li data-for="cmitem" class="activity" data-id="506"><a href="{base}/mod/page/view.php?id=506">No type</a></li>
    </ul></body></html>"""
    indexes = {"assign": f'<a href="{base}/mod/assign/view.php?id=501">Essay 1</a>'
                         f'<a href="{base}/mod/assign/view.php?id=601&action=x"> Essay   2 </a><a href="{base}/mod/assign/view.php">no id</a>',
               "quiz": f'<a href="{base}/mod/quiz/view.php?id=602"></a>'}

    def serve(route):
        url = route.request.url
        if "/course/view.php" in url:
            return route.fulfill(body=course_page, content_type="text/html")
        for modname, links in indexes.items():
            if f"/mod/{modname}/index.php" in url:
                return route.fulfill(body=f"<html><body>{links}</body></html>", content_type="text/html")
        return route.abort()

    with _REAL_SYNC_PLAYWRIGHT() as pw:                  # a local page, on purpose: the guard is for accidents
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.route("**/*", serve)
            content = moodle.scan_course_in_browser(page, "77", {"url": f"{base}/course/view.php?id=77", "name": "Made Up Course"})
            assert content == {
                "77-501": {"name": "Essay 1", "type": "assign", "course": "Made Up Course", "url": f"{base}/mod/assign/view.php?id=501", "cmid": "501"},
                "77-502": {"name": "Week 1 slides", "type": "resource", "course": "Made Up Course", "url": f"{base}/mod/resource/view.php?id=502", "cmid": "502"},
                "77-504": {"name": moodle.UNTITLED, "type": "quiz", "course": "Made Up Course", "url": f"{base}/mod/quiz/view.php?id=504", "cmid": "504"},
            }, content
            added = moodle.deep_check(page, "77", "Made Up Course", content)
            assert added == 2 and content["77-601"]["name"] == "Essay 2" and content["77-601"]["url"].endswith("id=601")
            assert content["77-602"]["name"] == moodle.UNTITLED and content["77-602"]["type"] == "quiz"
            assert content["77-501"]["name"] == "Essay 1", "what the tree already had is kept as it was"

            slow = browser.new_page()
            slow.route("**/*", lambda route: None)          # never answered: the page times out
            slow.set_default_navigation_timeout(500)
            keep_goto = slow.goto
            slow.goto = lambda url, wait_until=None, timeout=None: keep_goto(url, wait_until=wait_until, timeout=500)
            assert moodle.fetch_course_content(slow, "78", f"{base}/course/view.php?id=78", "Slow Course") == {}
        finally:
            browser.close()


def test_mfa_policy_and_the_code_from_the_app():
    """Microsoft verification is tried at most hourly and never at night, a manual check always; a code from the
    app reaches only a fresh request that asks for one."""
    from uninotifier import mfa
    monitor = _package("uninotifier.monitor")
    saved = {"mfa": {}}
    monitor.MANUAL_RUN = False
    assert monitor.mfa_allowed(saved, datetime(2026, 10, 12, 14, 0))
    assert not monitor.mfa_allowed(saved, datetime(2026, 10, 12, 3, 0)), "quiet hours"
    saved["mfa"]["last_attempt"] = datetime(2026, 10, 12, 13, 30).timestamp()
    assert not monitor.mfa_allowed(saved, datetime(2026, 10, 12, 14, 0)), "hourly retry"
    assert monitor.mfa_allowed(saved, datetime(2026, 10, 12, 14, 31))
    monitor.MANUAL_RUN = True
    assert monitor.mfa_allowed(saved, datetime(2026, 10, 12, 3, 0)), "a manual check always may"
    monitor.MANUAL_RUN = False

    keep = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE)
    with tempfile.TemporaryDirectory() as tmp:
        mfa.MFA_REQUEST, mfa.MFA_RESPONSE = Path(tmp) / "req.json", Path(tmp) / "resp.json"
        try:
            assert not mfa.submit_code("123456"), "no pending request: not a code"
            mfa._write_json(mfa.MFA_REQUEST, {"id": "r1", "created": time.time(), "expects": "code"})
            assert not mfa.submit_code("hello") and not mfa.submit_code(123456)
            assert mfa.submit_code("123 456")
            assert json.loads(mfa.MFA_RESPONSE.read_text()) == {"id": "r1", "code": "123456"}
            mfa._write_json(mfa.MFA_REQUEST, {"id": "r2", "created": time.time() - 3600, "expects": "code"})
            assert not mfa.submit_code("654321"), "a stale request is ignored"
        finally:
            mfa.MFA_REQUEST, mfa.MFA_RESPONSE = keep


def test_http_layer():
    import http.server
    import threading

    from uninotifier import httpctx
    from uninotifier.httpctx import HttpContext

    class Handler(http.server.BaseHTTPRequestHandler):
        dashboard_asked: list[str] = []

        def log_message(self, *args):
            pass

        def _reply(self, status=200, body=b"", headers=None):
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?")[0] == "/my/":
                Handler.dashboard_asked.append(self.path)
                self._reply(body=b'<script>M.cfg = {"sesskey":"abc123XY"}</script>')
            elif self.path == "/redir":
                self._reply(302, headers={"Location": "/file.bin"})
            elif self.path == "/file.bin":
                self._reply(body=b"DATA", headers={"Last-Modified": "Wed, 01 Jan 2025 00:00:00 GMT"})
            elif self.path == "/cookie":
                self._reply(body=self.headers.get("Cookie", "").encode())
            elif self.path == "/missing":
                self._reply(404, b"nope")
            else:
                self._reply(404)

        do_HEAD = do_GET

        def do_POST(self):
            size = int(self.headers.get("Content-Length", 0))
            payload = self.rfile.read(size)
            self._reply(body=json.dumps({"got": payload.decode(), "ctype": self.headers.get("Content-Type")}).encode())

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        http_ctx = HttpContext.from_cookie_list([{"name": "MoodleSession", "value": "s1", "domain": "127.0.0.1", "path": "/"}])
        assert http_ctx.request is http_ctx
        assert http_ctx.get(f"{base}/cookie").text() == "MoodleSession=s1", "saved cookies are sent"

        resp = http_ctx.get(f"{base}/redir")                      # followed, like Playwright's default
        assert resp.ok and resp.body() == b"DATA" and resp.url.endswith("/file.bin")
        resp = http_ctx.get(f"{base}/redir", max_redirects=0)     # not followed: the Location is readable
        assert not resp.ok and resp.status == 302 and resp.headers.get("location") == "/file.bin"
        head = http_ctx.head(f"{base}/redir")
        assert head.ok and head.headers.get("content-length") == "4" and head.headers.get("last-modified")
        assert not http_ctx.get(f"{base}/missing").ok

        out = http_ctx.post(f"{base}/ajax", data='[{"a":1}]', headers={"Content-Type": "application/json"}).json()
        assert out == {"got": '[{"a":1}]', "ctype": "application/json"}

        old_base, httpctx.BASE_URL = httpctx.BASE_URL, base
        try:
            assert http_ctx.sesskey() == "abc123XY"
            assert Handler.dashboard_asked[-1] == "/my/?lang=en", \
                "the bot reads Moodle in English whatever language the owner uses (the session keeps it; measured 2026-11-12)"
            assert HttpContext.from_cookie_list([]).sesskey() == "abc123XY"   # the fake portal needs no login
        finally:
            httpctx.BASE_URL = old_base

        # a failing request raises like Playwright's: the monitor's network-error rule recognises it
        # (after httpctx's own retries — sped up and kept out of monitor.log here)
        server.shutdown()
        server.server_close()
        backoff, httpctx.BACKOFF_SECONDS = httpctx.BACKOFF_SECONDS, 0
        logging.disable(logging.WARNING)
        try:
            http_ctx.get(f"{base}/my/", timeout=2000)
        except Exception as e:
            assert monitor_failure_kind(e) == "network", repr(e)
        else:
            raise AssertionError("expected a connection error")
        finally:
            httpctx.BACKOFF_SECONDS = backoff
            logging.disable(logging.INFO)
    finally:
        server.shutdown()

    # a 5xx from the dashboard is the portal failing, not an ended session: a network-kind error (retried, no false sign-in alert)
    class Down:
        status, ok, url = 503, False, "x"
    failing = HttpContext.from_cookie_list([])
    failing.get = lambda *a, **k: Down()
    try:
        failing.sesskey()
    except Exception as e:
        assert monitor_failure_kind(e) == "network", repr(e)
    else:
        raise AssertionError("expected an error for HTTP 503")

    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "auth_state.json"
        state.write_text(json.dumps({"cookies": [
            {"name": "MoodleSession", "value": "old", "domain": "elearning.zuj.edu.jo", "path": "/"},
            {"name": "other", "value": "keep", "domain": "login.microsoftonline.com", "path": "/"}],
            "origins": [{"origin": "x"}]}), encoding="utf-8")
        ctx = HttpContext.from_state_file(state)
        assert HttpContext.from_state_file(Path(tmp) / "none.json") is None
        ctx._session().cookies.set("MoodleSession", "new", domain="elearning.zuj.edu.jo", path="/")
        ctx.save_cookies(state)
        saved = json.loads(state.read_text(encoding="utf-8"))
        assert saved["cookies"][0]["value"] == "new" and saved["cookies"][1]["value"] == "keep"
        assert saved["origins"] == [{"origin": "x"}], "the rest of the saved browser state is untouched"


def test_fast_scan_helpers():
    monitor = _package("uninotifier.monitor")

    done = monitor.pmap(lambda x: 10 // x, [5, 0, 2, 1])
    assert [(i, r) for i, r, e in done] == [(5, 2), (0, None), (2, 5), (1, 10)], "order is kept"
    assert isinstance(done[1][2], ZeroDivisionError) and done[0][2] is None, "an error is returned, not raised"

    class Fake:
        def __init__(self, url, ok=True):
            self.url, self.ok = url, ok

        def text(self):
            return PAGE

    class FakeContext:
        class request:
            @staticmethod
            def get(url, timeout=0):
                return Fake(url)

    PAGE = '<div class="submissionstatustable"><table><tr><td>Submission status</td><td class="submissionstatussubmitted">Submitted for grading</td></tr></table></div>'
    assert moodle.fetch_submission_status(FakeContext, "https://x/mod/assign/view.php?id=1") is True
    PAGE = '<div class="submissionsummarytable"><table><tr><td>Submission status</td><td>No attempt</td></tr></table></div>'
    assert moodle.fetch_submission_status(FakeContext, "https://x/mod/assign/view.php?id=1") is False
    PAGE = "<p>no status block here</p>"
    assert moodle.fetch_submission_status(FakeContext, "https://x/mod/assign/view.php?id=1") is None
    PAGE = "<p>login</p>"
    FakeContext.request.get = staticmethod(lambda url, timeout=0: Fake("https://x/login/index.php"))
    try:
        moodle.fetch_submission_status(FakeContext, "https://x/mod/assign/view.php?id=1")
    except moodle.SessionExpiredError:
        pass
    else:
        raise AssertionError("an expired session must surface")

    # check_submissions: only upcoming or brand-new assignments are read; results flag the deadline
    now = time.time()
    content = {"1-10": {"type": "assign", "url": "https://x/mod/assign/view.php?id=10", "name": "HW1"},
               "1-11": {"type": "assign", "url": "https://x/mod/assign/view.php?id=11", "name": "HW2 (old)"},
               "1-12": {"type": "assign", "url": "https://x/mod/assign/view.php?id=12", "name": "HW3 (new)"},
               "1-13": {"type": "page", "url": "https://x/mod/page/view.php?id=13", "name": "P"}}
    deadlines = {"assign-10": {"timestamp": now + 3600}, "assign-11": {"timestamp": now - 3600}}
    saved = {"content": {"1-10": {}, "1-11": {}}}
    read = []
    orig = moodle.fetch_submission_status
    moodle.fetch_submission_status = lambda ctx, url: read.append(url) or (None if url.endswith("12") else True)
    try:
        result = monitor.check_submissions(object(), content, deadlines, saved)
    finally:
        moodle.fetch_submission_status = orig
    assert sorted(read) == ["https://x/mod/assign/view.php?id=10", "https://x/mod/assign/view.php?id=12"]
    assert result == {"assign-10": True} and deadlines["assign-10"]["submitted"] is True
    assert "submitted" not in deadlines["assign-11"], "a past deadline is not re-read"

    # the browser is started lazily: building the object costs nothing
    browser = monitor.Browser()
    assert not browser.started
    browser.close()                                    # closing a never-started browser is harmless
    assert monitor.HTTP_WORKERS >= 2 and monitor.DEEP_CHECK_SECONDS >= 3600
    assert "deep" in monitor.STATE_KEYS


def test_resource_page_file_link():
    """A resource's intermediate page lists the theme's favicon through
    pluginfile.php before the real file; the file is the mod_resource one."""
    page = ('<link rel="shortcut icon" href="https://x.jo/pluginfile.php/2/theme_mb2nl/favicon/0/favicon.ico">'
            '<a href="https://x.jo/pluginfile.php/204704/mod_resource/content/4/The%20Bisection%20Method.pdf?forcedownload=1&amp;a=b">file</a>')
    assert archive._file_link(page) == "https://x.jo/pluginfile.php/204704/mod_resource/content/4/The%20Bisection%20Method.pdf?forcedownload=1&a=b"
    # no mod_resource link: still never the theme's icon
    other = ('<a href="https://x.jo/pluginfile.php/2/theme_mb2nl/favicon/0/favicon.ico">i</a>'
             '<a href="https://x.jo/pluginfile.php/9/mod_folder/content/0/a.pdf">f</a>')
    assert archive._file_link(other) == "https://x.jo/pluginfile.php/9/mod_folder/content/0/a.pdf"
    assert archive._file_link('<a href="https://x.jo/pluginfile.php/2/theme_x/favicon/0/favicon.ico">i</a>') is None
    assert archive._file_link("<p>nothing</p>") is None


def test_network_resilience():
    """A dropped connection is retried (per request, then per check); a stalled git
    push can't outlive its time limit; a run killed holding the lock doesn't block
    the next ones; a retried check still attaches the files it downloaded."""
    import subprocess
    import sys

    import requests

    from uninotifier import gitsync
    from uninotifier import httpctx
    monitor = _package("uninotifier.monitor")

    logging.disable(logging.WARNING)      # the simulated failures stay out of monitor.log
    try:
        _resilience_checks(subprocess, sys, requests, gitsync, httpctx, monitor)
    finally:
        logging.disable(logging.INFO)


def test_sign_in_needs_no_form_when_microsoft_still_remembers_you():
    """Moodle's own session can lapse while Microsoft's has not: the OIDC redirect then comes straight
    back to the dashboard and no e-mail form exists. That is signed in (nothing is filled — it used to
    wait 30 s for the field and fail every run); a real Microsoft page still gets the e-mail filled."""
    from uninotifier import zuj_auth

    class Page:
        def __init__(self, lands_on):
            self.url, self.lands_on, self.filled = "about:blank", lands_on, []

        def goto(self, url, **kwargs):
            self.url = self.lands_on

        def fill(self, selector, text):
            self.filled.append((selector, text))
            raise zuj_auth.LoginError("stop here: the form was reached")

        click = fill

        def wait_for_load_state(self, *args, **kwargs):
            pass

        wait_for_timeout = wait_for_load_state

        def locator(self, selector, **kwargs):
            return Shown(selector == 'input[type="email"]' and not self.filled)

        def get_by_text(self, text, **kwargs):
            return Shown(False)

    class Shown:
        def __init__(self, shown):
            self.shown, self.first = shown, self

        def count(self):
            return int(self.shown)

        def is_visible(self):
            return self.shown

    class Handler:
        done = 0

        def succeeded(self):
            self.done += 1

    for landed in ("https://elearning.zuj.edu.jo/my/", "https://elearning.zuj.edu.jo/"):
        page, handler = Page(landed), Handler()
        zuj_auth.login_via_sso(page, "me@std-zuj.edu.jo", "pw", mfa_handler=handler)
        assert page.filled == [] and handler.done == 1, (landed, page.filled, handler.done)
    for form in ("https://login.microsoftonline.com/common/oauth2/authorize",
                 "https://elearning.zuj.edu.jo/auth/oidc/?source=loginpage",
                 "https://elearning.zuj.edu.jo/login/index.php"):
        page = Page(form)
        try:
            zuj_auth.login_via_sso(page, "me@std-zuj.edu.jo", "pw")
            raise AssertionError(f"{form} needs the form")
        except zuj_auth.LoginError:
            pass
        assert page.filled == [('input[type="email"]', "me@std-zuj.edu.jo")], (form, page.filled)

    # After the form: coming back to the site's own sign-in pages (Moodle's "sign-in failed" page
    # lives under /auth/oidc/) is not being signed in — only a page past them is.
    class After(Page):
        def __init__(self, ends_on):
            super().__init__("https://login.microsoftonline.com/common/oauth2/authorize")
            self.ends_on = ends_on

        def fill(self, selector, text):
            self.filled.append((selector, text))

        def click(self, selector):
            self.url = self.ends_on                       # the form was sent: Microsoft answers

    for ends_on, signed_in in (("https://elearning.zuj.edu.jo/my/", True),
                               ("https://elearning.zuj.edu.jo/auth/oidc/?error=access_denied", False),
                               ("https://elearning.zuj.edu.jo/login/index.php", False)):
        page, handler = After(ends_on), Handler()
        try:
            zuj_auth.login_via_sso(page, "me@std-zuj.edu.jo", "pw", mfa_handler=handler, timeout_seconds=0.2)
            reached = True
        except zuj_auth.LoginError:
            reached = False
        assert reached is signed_in and handler.done == int(signed_in), (ends_on, reached, handler.done)


def test_layout_watchdog():
    """A page that suddenly reads short (the site changed) keeps its known items and is
    reported once; when it reads normally again; a shortfall that lasts 3 days is
    accepted as the new normal; an empty course list fails the run without touching state."""
    monitor = _package("uninotifier.monitor")
    from uninotifier import watchdog

    course = "20261-Numerical Analysis(1)-AllSec-3-"

    def items(n, start=1, text=False):
        return {f"8802-{i}": {"name": f"Item {i}", "type": "resource", "course": course, "cmid": str(i),
                              "url": f"https://x/mod/resource/view.php?id={i}", **({"hash": "h"} if text else {})}
                for i in range(start, start + n)}
    courses = {"8802": {"name": course, "url": "https://x/c"}}

    gone, findings = watchdog.check_courses(courses, items(2), items(46))
    assert gone == ["8802"] and findings == ["Numerical Analysis (1): 2 item(s) read, 46 known"], findings
    assert watchdog.check_courses(courses, items(30), items(46)) == ([], []), "a normal change"
    assert watchdog.check_courses(courses, items(1), items(3)) == ([], []), "too small to judge"
    assert watchdog.check_courses(courses, items(5), items(5, text=True))[1] == [
        "Numerical Analysis (1): the course page's text could not be read"]
    assert watchdog.check_forums({"a": None, "b": None}) == ["none of the 2 forums could be read"]
    assert watchdog.check_forums({"a": None, "b": []}) == []
    assert _legacy_markdown_ok(watchdog.alert_text(findings))

    with tempfile.TemporaryDirectory() as tmp:
        keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD",
                                                 "run_scan", "notify_new_item", "send_schedule_messages",
                                                 "mfa_allowed", "notify_new_course", "send")}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = lambda c: True
        # No bot pulse on disk: these runs move the clock on by days, and a pulse left by an earlier test
        # would then look dead — the run would try to restart "the bot" and report it, depending on how
        # long the machine has been up.
        heartbeat.FILE.unlink(missing_ok=True)
        announced, said = [], []
        monitor.notify_new_item = lambda it, deadline, art, submitted=None: announced.append(it["name"]) or True
        monitor.send = lambda text, url=None, kind="other", picture=None: said.append(text) or True
        reading = {"courses": dict(courses), "content": items(2)}

        def fake_scan(saved, notify_new, mfa_handler=None):
            # the same steps run_scan takes, on a fixed reading
            failed = list(reading.get("failed", []))         # pages that did not load (the network)
            content = {i: it for i, it in reading["content"].items() if watchdog.course_id(i) not in failed}
            read = {cid: c for cid, c in reading["courses"].items() if cid not in failed}
            gone, anomalies = watchdog.check_courses(read, content, saved["content"])
            protect, accepted = watchdog.review(saved["layout"], gone, anomalies, reading["courses"], clock["now"],
                                                skipped=failed)
            for cid in protect:
                failed.append(cid)
                content = {i: it for i, it in content.items() if watchdog.course_id(i) != cid}
            for iid, it in saved["content"].items():
                if watchdog.course_id(iid) in failed:
                    content.setdefault(iid, it)
            return {"courses": reading["courses"], "content": content, "deadlines": {}, "artifacts": {},
                    "updates": {}, "edits": {}, "posts": {}, "forum_posts": {}, "submissions": {},
                    "link_changes": [], "seconds": 1.0, "browser_used": False,
                    "anomalies": anomalies, "accepted": accepted}
        monitor.run_scan = fake_scan
        clock = {"now": time.time()}
        keep_time = monitor.time.time
        monitor.time.time = lambda: clock["now"]
        try:
            monitor.save_data({**monitor.load_saved_data(), "courses": dict(courses), "content": items(46)})

            def run():
                try:
                    monitor.run()
                except SystemExit as e:
                    return e.code
                return 0
            assert run() == 0
            saved = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
            assert len(saved["content"]) == 46 and announced == [], "known items kept, nothing announced"
            assert said[-1].startswith("*Moodle looks different*") and "2 item(s) read, 46 known" in said[-1]
            def alerts_said() -> int:      # the layout alert only: with the clock moved on by hours, the run
                return sum(1 for text in said if text.startswith("*Moodle looks different*"))   # may say other things too
            n = alerts_said()
            clock["now"] += 3600
            run()
            assert alerts_said() == n, "not repeated within 6 hours"
            clock["now"] += watchdog.REPEAT_SECONDS
            run()
            assert alerts_said() == n + 1, "repeated after 6 hours"

            first = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))["layout"]["short_since"]["8802"]
            reading["failed"] = ["8802"]                        # its page did not load: not read, so not a recovery
            clock["now"] += 900
            run()
            kept = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
            assert kept["layout"]["short_since"]["8802"] == first, "its 3-day clock is neither reset nor moved on"
            assert watchdog.RECOVERED_TEXT not in said and alerts_said() == n + 1 and len(kept["content"]) == 46
            reading["failed"] = []

            reading["content"] = items(46)                     # the page reads normally again
            clock["now"] += 900
            run()
            assert said[-1] == watchdog.RECOVERED_TEXT and announced == []
            run()
            assert said[-1] == watchdog.RECOVERED_TEXT and said.count(watchdog.RECOVERED_TEXT) == 1

            reading["content"] = items(10)                     # the instructor really removed 36 items
            for _ in range(13):                                 # 3 days of checks, 6 h apart
                clock["now"] += 6 * 3600
                run()
            assert any(t.startswith("*Accepted as the new normal:* Numerical Analysis (1)") for t in said)
            assert len(json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))["content"]) == 10

            before = monitor.DATA_FILE.read_text(encoding="utf-8")
            reading["courses"] = {}

            def empty_scan(saved, notify_new, mfa_handler=None):
                if not reading["courses"] and saved["courses"]:
                    raise watchdog.LayoutChanged("the list of your enrolled courses came back empty")
            monitor.run_scan = empty_scan
            assert run() == 1
            after = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
            assert after["content"] == json.loads(before)["content"], "state untouched"
            assert after["failures"]["kind"] == "layout" and after["failures"]["count"] == 1, "alert after 2 runs"
        finally:
            for k, v in keep.items():
                setattr(monitor, k, v)
            monitor.time.time = keep_time


def test_recorded_real_pages():
    """Your real Moodle, replayed: the pages recorded by tools.record_pages are read
    again by today's code and must give exactly what they gave when recorded — every
    course, item, name, text fingerprint, forum post, deadline, Teams link and
    attendance session. Skipped when nothing has been recorded on this PC."""
    from uninotifier.tools import record_pages

    if not record_pages.MOODLE_FILE.exists():
        print("  (skipped: no recorded pages — run python -m uninotifier.tools.record_pages)")
        return
    recording = json.loads(record_pages.MOODLE_FILE.read_text(encoding="utf-8"))
    replay = record_pages.Replay(recording["calls"])
    got = record_pages.read_everything(replay, record_pages.PLACEHOLDER)
    expected = recording["expected"]
    assert got["courses"] == expected["courses"]
    for cid, items in expected["content"].items():
        assert got["content"][cid] == items, f"course {expected['courses'][cid]} reads differently"
    for key in ("deadlines", "forums", "meetings", "sessions"):
        assert got[key] == expected[key], key
    assert sum(len(c) for c in got["content"].values()) > 0


def test_the_moodle_probe():
    """The 2-minute look: one batched request (updates since the last look + the calendar). The
    first look is the baseline; a new change starts ONE check; our own Mark as done (completion)
    is no change; a moved deadline is; a refused key or session is read afresh, an expired session
    waits for the monitor; nothing starts while a check runs, nor more than once per MIN_TRIGGER_GAP."""
    import requests
    from uninotifier import probe

    def updates(*pairs):
        return {"data": {"instances": [{"contextlevel": "module", "id": cm, "updates": [{"name": area, "timeupdated": t}]}
                                       for cm, area, t in pairs], "warnings": []}}

    courses = probe.course_ids()
    assert len(courses) == 6, courses                         # from the fixture state
    quiet = [updates() for _ in courses]
    calendar = {"data": {"events": [{"id": 1, "timesort": 100, "name": "HW1"}]}}

    # reading one answer
    found, fp, refused = probe.signals([updates((5, "configuration", 9), (5, "completion", 9))] + quiet[1:] + [calendar], courses)
    assert found == {f"{courses[0]}:5:configuration:9"} and fp and not refused
    assert probe.signals(quiet[:3], courses)[2], "a short answer (Moodle stopped at an error) is refused"
    assert probe.signals(quiet + [{"error": True, "exception": {"errorcode": "invalidsesskey"}}], courses)[2]
    # one error object instead of the list (seen 2026-11-05: it crashed the look): refused, not a crash
    assert probe.signals({"error": "servicerequireslogin", "errorcode": "servicerequireslogin"}, courses) == (set(), None, True)
    assert probe.signals(["<html>", "502"], courses) == (set(), None, True)
    # an answer whose data is text, not an object (seen 2026-11-05: AttributeError): nothing found, no crash
    assert probe.signals([{"data": "oops"}] + quiet[1:] + [calendar], courses)[0] == set()
    # the same for the calendar's answer, and for an event that is not an object: no fingerprint from it, no crash
    assert probe.signals(quiet + [{"data": "oops"}], courses) == (set(), None, False)
    assert probe.signals(quiet + [{"data": {"events": ["oops", {"id": 2, "timesort": 5, "name": "Q"}]}}], courses)[1] == \
        '[[2, 5, "Q"]]'
    # an event without an id or time beside one with them is still read (None and a number cannot be compared)
    odd = probe.signals(quiet + [{"data": {"events": [{"id": 3, "timesort": 9, "name": "R"}, {"name": "S"}]}}], courses)
    assert odd[2] is False and odd[1] is not None and '"S"' in odd[1] and '"R"' in odd[1]

    class FakeHttp:
        def __init__(self, key="k"):
            self.key = key

        def sesskey(self):
            return self.key

    answers, launched = [], []
    keep = (probe.HttpContext.from_state_file, moodle.ajax_batch, probe.launch_check, probe.MONITOR_LOCK)
    probe.HttpContext.from_state_file = staticmethod(lambda path: FakeHttp())
    moodle.ajax_batch = lambda http, key, calls: answers.pop(0)
    probe.launch_check = lambda: launched.append(1) or type("P", (), {"poll": lambda self: 0})()
    with tempfile.TemporaryDirectory() as tmp:
        probe.MONITOR_LOCK = Path(tmp) / "monitor.lock"
        try:
            p, t = probe.Probe(), 1_000_000.0
            answers[:] = [quiet + [calendar]]
            assert not probe.look(p, t) and p.since == t, "the first look is the baseline"
            answers[:] = [[updates((7, "contentfiles", 50))] + quiet[1:] + [calendar]]
            assert probe.look(p, t + 120), "a new file"
            answers[:] = [[updates((7, "contentfiles", 50))] + quiet[1:] + [calendar]]
            assert not probe.look(p, t + 240), "the same change (the overlap asks back) counts once"
            answers[:] = [[updates((7, "completion", 300))] + quiet[1:] + [calendar]]
            assert not probe.look(p, t + 360), "our own Mark as done is not a change"
            answers[:] = [quiet + [{"data": {"events": [{"id": 1, "timesort": 200, "name": "HW1"}]}}]]
            assert probe.look(p, t + 480), "a deadline moved"
            answers[:] = [quiet + [{"error": True}]]
            assert not probe.look(p, t + 600) and p.sesskey is None and p.http is None, "refused: read afresh"
            probe.HttpContext.from_state_file = staticmethod(lambda path: FakeHttp(None))
            assert not probe.look(p, t + 720) and p.wait_until == t + 720 + probe.SESSION_RETRY, \
                "an expired session waits for the monitor, never signs in"

            # tick: only when due, never while a check runs, one check per MIN_TRIGGER_GAP
            probe.HttpContext.from_state_file = staticmethod(lambda path: FakeHttp())
            q, t = probe.Probe(), 2_000_000.0
            answers[:] = [quiet + [calendar]]
            assert not probe.tick(q, t)                                   # baseline
            assert not probe.tick(q, t + 30) and not answers, "not due yet: no request at all"
            probe.MONITOR_LOCK.write_text("1")
            assert not probe.tick(q, t + probe.PROBE_SECONDS), "a check is running: no look"
            probe.MONITOR_LOCK.unlink()
            # ... and the look it put off runs as soon as the check ends, not a whole period later: the checks run
            # back to back, and only this look reads Moodle's messages
            answers[:] = [quiet + [calendar]]
            probe.tick(q, t + probe.PROBE_SECONDS + 5)
            assert not answers, "looked right after the check"
            for n, at in enumerate((2, 3, 4), 1):
                answers[:] = [[updates((9, "configuration", n))] + quiet[1:] + [calendar]]
                probe.tick(q, t + at * probe.PROBE_SECONDS)
            assert launched == [1], "three changes 2 min apart: one check (MIN_TRIGGER_GAP)"
            answers[:] = [[updates((9, "configuration", 99))] + quiet[1:] + [calendar]]
            later = t + 2 * probe.PROBE_SECONDS + probe.MIN_TRIGGER_GAP + probe.PROBE_SECONDS   # due, and past the gap
            assert probe.tick(q, later) and launched == [1, 1]

            # no network: logged, nothing raised, the next look reads afresh
            def offline(*a):
                raise requests.ConnectionError("down")
            moodle.ajax_batch = offline
            assert not probe.tick(q, t + 100 * probe.PROBE_SECONDS) and q.http is None
        finally:
            probe.HttpContext.from_state_file, moodle.ajax_batch, probe.launch_check, probe.MONITOR_LOCK = keep


def test_the_moodle_inbox_watch():
    """A doctor's Moodle message, or a Moodle notification, is forwarded as a chat message. It rides on the
    probe's one request; the first look only remembers; your own replies, forum posts (told by the check)
    and notifications already read are not news; several messages between two looks all arrive, in order;
    a message that could not be sent is tried again; a refused read changes nothing; old conversations
    never flood in."""
    import requests
    from uninotifier import httpctx, inbox, probe

    assert inbox.user_id_in('<a data-region="popover" data-userid="4321">') == 4321
    assert inbox.user_id_in('<div data-user-id="77" data-region="message-drawer">') == 77
    assert inbox.user_id_in("<html>no user here</html>") is None and inbox.user_id_in('data-userid="0"') is None
    assert [m for m, _ in inbox.calls(5)] == ["core_message_get_conversations", "message_popup_get_popup_notifications"]

    ME, DOCTOR = 5, 900

    def conv(cid, *msgs, kind=1, name=""):
        return {"id": cid, "type": kind, "name": name,
                "members": [{"id": DOCTOR, "fullname": "Dr. Invented Person"}, {"id": ME, "fullname": "Student"}],
                "messages": [{"id": mid, "useridfrom": who, "text": f"<p>{text}</p>", "timecreated": at}
                             for mid, who, text, at in msgs]}

    def convs(*items):
        return {"data": {"conversations": list(items)}}

    def notes(*items):
        return {"data": {"notifications": list(items), "unreadcount": len(items)}}

    def note(nid, subject, component="mod_assign", read=False):
        return {"id": nid, "subject": subject, "smallmessage": f"{subject} body", "component": component,
                "timecreated": 3_000_000, "read": read, "contexturl": f"{inbox.BASE_URL}/mod/assign/view.php?id=3"}

    sent, outcome, extra = [], [], []

    def send(text, url):
        ok = outcome.pop(0) if outcome else True
        if ok:
            sent.append((text, url))
        return ok

    keep = (inbox.STATE_FILE, moodle.ajax_batch)
    moodle.ajax_batch = lambda http, key, calls: extra.append(calls) or [
        {"data": {"id": c[1]["convid"], "members": [{"id": DOCTOR, "fullname": "Dr. Invented Person"}],
                  "messages": [{"id": 12, "useridfrom": DOCTOR, "text": "first", "timecreated": 2_000_100},
                               {"id": 13, "useridfrom": ME, "text": "my reply", "timecreated": 2_000_150},
                               {"id": 14, "useridfrom": DOCTOR, "text": "second", "timecreated": 2_000_200},
                               {"id": 10, "useridfrom": DOCTOR, "text": "already told", "timecreated": 1_000_000}]}}
        for c in calls]
    with tempfile.TemporaryDirectory() as tmp:
        inbox.STATE_FILE = Path(tmp) / "inbox_watch.json"
        try:
            # the first look only remembers
            first = [convs(conv(1, (10, DOCTOR, "old", 1_000_000))), notes(note(50, "Old grade"))]
            assert inbox.handle(None, "k", ME, first, send=send, now=2_000_000) == 0 and not sent
            assert inbox.load()["conversations"] == {"1": 10} and inbox.load()["notification"] == 50
            assert inbox.handle(None, "k", ME, first, send=send, now=2_000_100) == 0 and not sent and not extra

            # two new doctor messages and my reply in between: the conversation is read in full, both told in order
            look = [convs(conv(1, (14, DOCTOR, "second", 2_000_200))), notes(note(50, "Old grade"))]
            assert inbox.handle(None, "k", ME, look, send=send) == 2
            assert extra[-1][0][0] == "core_message_get_conversation_messages" and extra[-1][0][1]["convid"] == 1
            assert "first" in sent[0][0] and "second" in sent[1][0] and "my reply" not in "".join(s[0] for s in sent)
            assert "Dr. Invented Person" in sent[0][0] and sent[0][1].endswith("/message/index.php?convid=1")
            assert inbox.load()["conversations"]["1"] == 14
            for text, _ in sent:
                assert _legacy_markdown_ok(text), text
            sent.clear()
            assert inbox.handle(None, "k", ME, look, send=send) == 0, "told once"

            # notifications: a new one is told; a forum post and one already read are skipped
            look = [convs(conv(1, (14, DOCTOR, "second", 2_000_200))),
                    notes(note(53, "Assignment graded"), note(52, "Already seen", read=True), note(51, "New post", "mod_forum"))]
            assert inbox.handle(None, "k", ME, look, send=send) == 1
            assert "Assignment graded" in sent[0][0] and sent[0][1].endswith("/mod/assign/view.php?id=3")
            assert inbox.load()["notification"] == 53
            sent.clear()

            # a failed send is remembered as not told: the next look tells it again
            look = [convs(conv(1, (14, DOCTOR, "second", 2_000_200))), notes(note(54, "Quiz opens"))]
            outcome[:] = [False]
            assert inbox.handle(None, "k", ME, look, send=send) == 0 and inbox.load()["notification"] == 53
            assert inbox.handle(None, "k", ME, look, send=send) == 1 and inbox.load()["notification"] == 54
            sent.clear()

            # an old conversation that was not among those read at the start: nothing from before the watch
            moodle.ajax_batch = lambda http, key, calls: [{"error": True}]       # the full read refused: newest only
            look = [convs(conv(1, (14, DOCTOR, "second", 2_000_200)), conv(2, (8, DOCTOR, "ancient", 900_000))),
                    notes(note(54, "Quiz opens"))]
            assert inbox.handle(None, "k", ME, look, send=send) == 0 and inbox.load()["conversations"]["2"] == 8
            look[0] = convs(conv(1, (14, DOCTOR, "second", 2_000_200)), conv(2, (9, DOCTOR, "fresh", 2_500_000)))
            assert inbox.handle(None, "k", ME, look, send=send) == 1 and "fresh" in sent[0][0]
            sent.clear()

            # the text reads cleanly: no doubled escapes, a link as "label (url)", Markdown that parses
            text = inbox.message_text({"name": "Dr_X", "group": None, "at": 10**20, "conversation": 1,
                                       "text": '<p>see <b>file_1</b> at <a href="https://x.y/a_b">link</a> *c*</p>'})
            assert "\\\\" not in text and "file\\_1" in text and "link (https://x.y/a\\_b)" in text, text
            assert _legacy_markdown_ok(text) and "Sent" not in text, "an odd timestamp is left out, not a crash"

            # due-date reminders are the bot's own job; a network blip on the full read is quiet, the newest still goes
            assert inbox.skipped({"component": "mod_assign", "eventtype": "assign_due_soon"})
            assert not inbox.skipped({"component": "mod_assign", "eventtype": "assign_notification"})

            def offline(*a):
                raise requests.ConnectionError("down")
            moodle.ajax_batch = offline
            look = [convs(conv(1, (15, DOCTOR, "while offline", 2_600_000))), notes(note(54, "Quiz opens"))]
            assert inbox.handle(None, "k", ME, look, send=send) == 1 and "while offline" in sent[0][0]
            sent.clear()

            # once a send fails nothing more goes this look; the rest follow, in order, at the next
            look = [convs(conv(1, (16, DOCTOR, "a", 2_700_000)), conv(3, (30, DOCTOR, "b", 2_700_001))),
                    notes(note(55, "Graded"))]
            moodle.ajax_batch = lambda http, key, calls: [{"error": True}]
            outcome[:] = [False]
            assert inbox.handle(None, "k", ME, look, send=send) == 0 and outcome == [], "one try, then it waits"
            assert inbox.handle(None, "k", ME, look, send=send) == 3
            assert ["a" in sent[0][0], "b" in sent[1][0], "Graded" in sent[2][0]] == [True, True, True]
            sent.clear()

            # refused reads (an older Moodle, an ended session) and odd answers change nothing and never crash
            before = inbox.load()
            assert inbox.handle(None, "k", ME, [{"error": True}, {"error": True}], send=send) == 0
            assert inbox.handle(None, "k", ME, [], send=send) == 0
            assert inbox.handle(None, "k", ME, [{"data": "oops"}, {"data": {"notifications": ["x", None]}}], send=send) == 0
            assert inbox.load()["conversations"] == before["conversations"] and not sent

            # notifications refused at the first look: their first good read only remembers (no flood of old ones)
            inbox.STATE_FILE.unlink()
            assert inbox.handle(None, "k", ME, [convs(), {"error": True}], send=send, now=5_000_000) == 0
            assert inbox.handle(None, "k", ME, [convs(), notes(note(70, "Old one"), note(71, "Older"))], send=send) == 0
            assert inbox.load()["notification"] == 71 and not sent

            # in the probe: the same request; the probe still reads its own part when the inbox calls are refused
            class FakeHttp:
                user_id = ME

                def sesskey(self):
                    return "k"

            handled = []
            keep_probe = (probe.HttpContext.from_state_file, probe.inbox.handle)
            probe.HttpContext.from_state_file = staticmethod(lambda path: FakeHttp())
            probe.inbox.handle = lambda http, key, me, answers: handled.append(answers)
            try:
                courses = probe.course_ids()
                quiet = [{"data": {"instances": []}} for _ in courses] + [{"data": {"events": []}}]
                asked = []
                moodle.ajax_batch = lambda http, key, calls: asked.append(calls) or quiet + [{"error": True}]
                p = probe.Probe()
                assert not probe.look(p, 1_000_000.0) and p.sesskey == "k", "a refused inbox call is not a refused probe"
                assert [m for m, _ in asked[0][-2:]] == [m for m, _ in inbox.calls(ME)]
                assert handled == [[{"error": True}]]

                def broken(*a):
                    raise KeyError("odd answer")
                probe.inbox.handle = broken
                reported = []
                keep_bug = probe.failsafe.bug
                probe.failsafe.bug = lambda *a, **k: reported.append(a[0])
                try:
                    assert not probe.look(p, 1_000_120.0) and reported == ["bot:inbox"], "a failing inbox is reported, the probe goes on"
                finally:
                    probe.failsafe.bug = keep_bug
            finally:
                probe.HttpContext.from_state_file, probe.inbox.handle = keep_probe
        finally:
            inbox.STATE_FILE, moodle.ajax_batch = keep

    # the dashboard page that gives the session key also gives the user id
    class Page:
        status, ok, url = 200, True, f"{inbox.BASE_URL}/my/"

        def text(self):
            return '"sesskey":"abc123" <a data-userid="4321">'
    http = httpctx.HttpContext(None)
    http.get = lambda url, timeout=30000: Page()
    assert http.sesskey() == "abc123" and http.user_id == 4321


def test_unreadable_instructor_pages_do_not_start_the_browser_every_check():
    """The instructors' names are read with the browser once a week. When no course's participants
    page could be read, nothing was kept, so EVERY check started the browser and waited up to 90 s
    per course again. A failed refresh now waits TEACHERS_RETRY_SECONDS before it is tried again."""
    from uninotifier.monitor import config, scan

    class NoBrowser:
        @property
        def page(self):
            raise AssertionError("the browser was started")

    class Browser:
        page = object()

    calls = []
    keep = moodle.fetch_teachers
    try:
        moodle.fetch_teachers = lambda page, course_id: calls.append(course_id)    # None: unreadable
        saved = {"teachers": {}}
        scan.refresh_teachers(Browser(), {"1": {}, "2": {}}, saved)
        assert calls == ["1", "2"] and saved["teachers"]["by_course"] == {}
        scan.refresh_teachers(NoBrowser(), {"1": {}, "2": {}}, saved)          # the next check: left alone
        saved["teachers"]["fetched"] -= config.TEACHERS_RETRY_SECONDS + 1
        scan.refresh_teachers(Browser(), {"1": {}, "2": {}}, saved)            # ... until the retry is due
        assert calls == ["1", "2", "1", "2"], calls
        moodle.fetch_teachers = lambda page, course_id: [{"name": "Dr. Invented", "role": "Teacher", "groups": ""}]
        saved["teachers"]["fetched"] -= config.TEACHERS_RETRY_SECONDS + 1
        scan.refresh_teachers(Browser(), {"1": {}}, saved)
        assert saved["teachers"]["by_course"]["1"][0]["name"] == "Dr. Invented"
        saved["teachers"]["fetched"] -= config.TEACHERS_RETRY_SECONDS + 1
        scan.refresh_teachers(NoBrowser(), {"1": {}}, saved)                   # a good read waits a week
    finally:
        moodle.fetch_teachers = keep


def test_mark_as_done_from_the_chat_uses_the_shared_http_layer():
    """The ✅ Mark as Done button used a requests session of its own, without the retries every other
    Moodle request has (a dropped connection failed the press). It now goes through HttpContext, and a
    missing or expired session says "expired" rather than "the portal didn't accept"."""
    posted = []

    class Response:
        def json(self):
            return [{"error": False, "data": {"status": True}}]

    class Http:
        def __init__(self, key):
            self.key, self.request = key, self

        def sesskey(self):
            return self.key

        def post(self, url, data=None, headers=None, timeout=30000):
            posted.append((url, json.loads(data)))
            return Response()

    keep = moodle.HttpContext.from_state_file
    try:
        moodle.HttpContext.from_state_file = classmethod(lambda cls, path: Http("K1"))
        assert moodle.http_set_completion("57", True) is True
        assert "sesskey=K1" in posted[0][0] and posted[0][1][0]["args"] == {"cmid": 57, "completed": True}
        for http in (None, Http(None)):
            moodle.HttpContext.from_state_file = classmethod(lambda cls, path, http=http: http)
            try:
                moodle.http_set_completion("57", False)
                raise AssertionError("no session must read as expired")
            except moodle.SessionExpiredError:
                pass
    finally:
        moodle.HttpContext.from_state_file = keep
    assert not hasattr(moodle, "http_session"), "one HTTP layer"


def test_one_check_reads_a_whole_course_from_moodle():
    """run_scan() from start to finish against a made-up Moodle answering over plain HTTP: the course
    list, the deadlines, the course tree, the course page's texts, a forum, an assignment's status
    and a file. The first check is the silent baseline (no browser, the file saved); the next one
    finds an edited text and a new forum post — and only then starts the browser, for their pictures."""
    from uninotifier import archive, schedule
    from uninotifier.monitor import config, items, scan, state

    base, due = "https://elearning.zuj.edu.jo", time.time() + 3 * 86400
    welcome = {"text": "<p>Welcome to the course</p>"}
    posts = [{"id": 9000, "discussionid": 900, "subject": "Course outline", "author": {"fullname": "Dr. Invented"},
              "timecreated": 1_800_000_000, "message": "<p>Outline</p>", "hasparent": False,
              "urls": {"view": f"{base}/mod/forum/discuss.php?d=900#p9000"}, "attachments": []}]
    cms = [{"id": 501, "name": ".", "module": "label", "sectionid": 10, "url": ""},
           {"id": 502, "name": "Announcements", "module": "forum", "sectionid": 10, "url": f"{base}/mod/forum/view.php?id=502"},
           {"id": 503, "name": "Homework 1", "module": "assign", "sectionid": 10, "url": f"{base}/mod/assign/view.php?id=503"},
           {"id": 504, "name": "Lecture 1", "module": "resource", "sectionid": 10, "url": f"{base}/mod/resource/view.php?id=504"}]
    pdf = {"content-type": "application/pdf", "content-disposition": 'attachment; filename="Lecture 1.pdf"',
           "last-modified": "Wed, 01 Jan 2025 00:00:00 GMT", "content-length": "16"}

    class Response:
        def __init__(self, url, body="", status=200, headers=None, data=None):
            self.url, self.status, self.ok = url, status, 200 <= status < 300
            self.headers = {"content-type": "text/html"} if headers is None else headers
            self._body, self._data = body, data

        def text(self):
            return self._body if isinstance(self._body, str) else self._body.decode()

        def body(self):
            return self._body if isinstance(self._body, bytes) else self._body.encode()

        def json(self):
            return self._data

    class Moodle:
        """Moodle as the check sees it: AJAX calls by method name, pages by address."""
        def __init__(self):
            self.request, self.pages, self.methods = self, [], []

        def sesskey(self):
            return "KEY"

        def save_cookies(self, path):
            pass

        def post(self, url, data=None, headers=None, timeout=30000):
            answers = []
            for call in json.loads(data):
                method, args = call["methodname"], call["args"]
                self.methods.append(method)
                if method == "core_course_get_enrolled_courses_by_timeline_classification":
                    answers.append({"error": False, "data": {"courses": [
                        {"id": 8801, "fullname": "20261-Big Data-AllSec-3-", "viewurl": f"{base}/course/view.php?id=8801",
                         "idnumber": "0900321_4", "shortname": "0900321_4"}]}})
                elif method == "core_calendar_get_action_events_by_timesort":
                    answers.append({"error": False, "data": {"events": [
                        {"modulename": "assign", "eventtype": "due", "timesort": due, "name": "Homework 1 is due",
                         "action": {"url": f"{base}/mod/assign/view.php?id=503"},
                         "course": {"fullname": "20261-Big Data-AllSec-3-"}}]}})
                elif method == "core_courseformat_get_state":
                    answers.append({"error": False, "data": json.dumps({
                        "section": [{"id": 10, "title": "Week 1", "visible": True}], "cm": cms})})
                elif method == "mod_forum_get_discussion_posts":
                    answers.append({"error": False, "data": {
                        "posts": [p for p in posts if p["discussionid"] == args["discussionid"]]}})
                else:
                    raise AssertionError(f"unexpected AJAX call {method}")
            return Response(url, data=answers)

        def get(self, url, timeout=30000, max_redirects=None):
            self.pages.append(url.replace(base, ""))
            if "/course/view.php?id=8801" in url:
                return Response(url, '<ul><li data-for="section" data-id="10"><div data-for="sectioninfo"></div><ul>'
                                     '<li data-for="cmitem" data-id="501"><div class="activity-altcontent">'
                                     + welcome["text"] + "</div></li></ul></li></ul>")
            if "/mod/forum/view.php" in url:
                return Response(url, f'<a href="{base}/mod/forum/discuss.php?d=900">Course outline</a>')
            if "/mod/assign/view.php" in url:
                return Response(url, '<table class="submissionstatustable"><tr><td>Submission status</td>'
                                     '<td>No attempt</td></tr></table>'
                                     '<form><input name="action" value="editsubmission"></form>')
            if "/mod/resource/view.php" in url:
                return Response(f"{base}/pluginfile.php/1/mod_resource/content/1/Lecture%201.pdf",
                                b"%PDF-1.4 lecture", headers=pdf)
            raise AssertionError(f"unexpected page {url}")

        def head(self, url, timeout=30000, max_redirects=None):
            return Response(url, b"", headers=pdf)

    started, pictured = [], []

    class Browser:
        def __init__(self):
            self.started = False

        @property
        def page(self):
            self.started = True
            started.append(1)
            return "page"

        def save_state(self):
            pass

        def close(self):
            pass

    site = Moodle()
    keep = (scan.HttpContext.from_state_file, scan.Browser, items.capture_screens, config.FILE_PROBE_SECONDS,
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            scan.HttpContext.from_state_file = classmethod(lambda cls, path: site)
            scan.Browser = Browser
            items.capture_screens = lambda page, url, selector: (pictured.append((url, selector)) or [b"PNG"], False)
            config.FILE_PROBE_SECONDS = config.SCAN_SLOT_SECONDS          # every saved file is asked about each check
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
            saved = {key: {} for key in state.STATE_KEYS}
            saved["deep"] = {"at": time.time()}                            # the browser-only checks are not due
            saved["teachers"] = {"fetched": time.time(), "by_course": {"8801": []}}

            first = scan.run_scan(saved, notify_new=False)
            assert first["browser_used"] is False and started == [], "a routine check needs no browser"
            assert set(first["content"]) == {"8801-501", "8801-502", "8801-503", "8801-504"}, set(first["content"])
            assert first["courses"]["8801"]["code"] == "0900321_4", "Moodle's idnumber: the portal's course code and section"
            label = first["content"]["8801-501"]
            assert label["name"] == "Welcome to the course" and label["text"] == "Welcome to the course" and label["hash"]
            assert first["deadlines"]["assign-503"]["name"] == "Homework 1"
            assert first["submissions"] == {"assign-503": False}
            assert first["posts"] == {} and [p["id"] for p in first["forum_posts"]["8801-502"]] == ["9000"]
            lecture = first["artifacts"]["8801-504"]
            assert lecture["kind"] == "file" and Path(lecture["path"]).read_bytes() == b"%PDF-1.4 lecture"
            assert Path(lecture["path"]).parent.name == archive.LECTURES and set(first["artifacts"]) == {"8801-504"}

            # what run.run() keeps after a good first check
            saved.update(courses=first["courses"], content={k: state.public(v) for k, v in first["content"].items()},
                         files={"8801-504": {k: lecture[k] for k in ("path", "size", "sha256", "modified")}},
                         forums={"8801-502": ["9000"]}, deadlines=first["deadlines"])
            welcome["text"] = "<p>Welcome to the course</p><p>The quiz moved to Sunday</p>"
            posts.append({**posts[0], "id": 9001, "subject": "Quiz on Sunday", "timecreated": 1_800_000_500,
                          "urls": {"view": f"{base}/mod/forum/discuss.php?d=900#p9001"}})
            site.pages.clear()

            second = scan.run_scan(saved, notify_new=True)
            assert list(second["edits"]) == ["8801-501"], second["edits"]
            assert second["edits"]["8801-501"]["old_text"] == "Welcome to the course"
            assert [p["id"] for p in second["posts"]["8801-502"]] == ["9001"], second["posts"]
            assert second["browser_used"] is True and started, "pictures need the browser"
            assert (f"{base}/course/view.php?id=8801", "#module-501") in pictured, pictured
            assert any(selector == "#p9001" for _, selector in pictured), "the new post is pictured as it looks on Moodle"
            assert second["artifacts"] == {} and second["updates"] == {}, "the saved file is unchanged"
            assert not any("/mod/resource/view.php" in page for page in site.pages), "and is not downloaded again"

            # the course tree cannot be read: the browser reads the page instead; when that fails too, the course
            # keeps every item it had, so nothing is announced again (or lost) on the next good read
            saved.update(content={k: state.public(v) for k, v in second["content"].items()}, forums={"8801-502": ["9000", "9001"]})
            known = set(saved["content"])
            broken_tree, browser_reads, deep, told = [True], [], [], []
            real_post = site.post

            def post(url, data=None, headers=None, timeout=30000):
                if broken_tree[0] and any(c["methodname"] == "core_courseformat_get_state" for c in json.loads(data)):
                    return Response(url, data=[{"error": True, "exception": {"message": "the tree is gone"}}])
                return real_post(url, data, headers, timeout)
            site.post = post
            keep_more = (scan.moodle.scan_course_in_browser, scan.moodle.deep_check, scan.refresh_teachers,
                         schedule.learn_course_names, items.process_item, scan.failsafe.bug)
            scan.failsafe.bug = lambda area, headline, exc, detail="": told.append(area) or True
            try:
                def browser_fails(page, course_id, course):
                    browser_reads.append(course_id)
                    raise RuntimeError("the page did not load")
                scan.moodle.scan_course_in_browser = browser_fails
                third = scan.run_scan(saved, notify_new=True)
                assert browser_reads == ["8801"] and set(third["content"]) == known
                assert third["artifacts"] == {} and third["edits"] == {}, "a course that could not be read announces nothing"
                # a page that did not load (the network) is not a page that changed: no "Moodle looks different", and
                # no day counted toward accepting its items as removed
                assert third["anomalies"] == [] and saved["layout"].get("short_since", {}) == {}, third["anomalies"]

                lecture_only = {"8801-504": dict(saved["content"]["8801-504"])}
                scan.moodle.scan_course_in_browser = lambda page, course_id, course: dict(lecture_only)
                fourth = scan.run_scan(saved, notify_new=True)
                assert set(fourth["content"]) == known, "what the browser read leaves out stays as last known"

                # ... and so does what it returns: it has no sections, wording or done marks, and reads some names and
                # kinds differently, so writing it over the last good read would lose the baseline of every edit
                poorer = {iid: {"name": ".", "type": "subsection", "course": it["course"], "url": it["url"],
                                "cmid": iid.split("-", 1)[1]} for iid, it in saved["content"].items()}
                scan.moodle.scan_course_in_browser = lambda page, course_id, course: dict(poorer)
                again = scan.run_scan(saved, notify_new=True)
                assert {iid: state.public(it) for iid, it in again["content"].items()} == saved["content"]
                assert again["edits"] == {} and again["artifacts"] == {}

                # the weekly deep check; a broken name list, instructor read and item are each told, the check goes on
                broken_tree[0] = False
                saved["deep"] = {"at": 0}
                scan.moodle.deep_check = lambda page, course_id, name, content: deep.append(course_id) or 0
                scan.refresh_teachers = lambda browser, courses, saved: 1 / 0
                schedule.learn_course_names = lambda courses: 1 / 0
                items.process_item = lambda *a, **k: 1 / 0
                cms.append({"id": 505, "name": "Lecture 2", "module": "resource", "sectionid": 10,
                            "url": f"{base}/mod/resource/view.php?id=505"})
                fifth = scan.run_scan(saved, notify_new=True)
                assert deep == ["8801"] and saved["deep"]["at"] > 0
                assert fifth["artifacts"]["8801-505"]["kind"] == "unknown", "announced without its file, never skipped"
                assert told == ["monitor:names", "monitor:teachers", "monitor:item"], told
            finally:
                (scan.moodle.scan_course_in_browser, scan.moodle.deep_check, scan.refresh_teachers,
                 schedule.learn_course_names, items.process_item, scan.failsafe.bug) = keep_more
                site.post = real_post
        finally:
            (scan.HttpContext.from_state_file, scan.Browser, items.capture_screens, config.FILE_PROBE_SECONDS,
             archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED) = keep
            schedule.load_schedule()


def test_each_notification_goes_out_in_the_clearest_shape():
    """deliver() keeps one notification for the app: its words, its first screenshot beside them, its link (Open) and
    what the app can do with it; one that could not be kept is not recorded, so the next run tries again. A forum
    post's attachments are read for your mark, said in a line of its own when found, and leave no copy behind."""
    from uninotifier.monitor import config, notify

    told, kept = [], []
    ok = {"send": True}
    keep = (notify.notifier.send_message, notify.feed.record, config.STUDENT_ID)
    try:
        notify.notifier.send_message = lambda text, picture=None: told.append((text, picture)) or ok["send"]
        notify.feed.record = lambda kind, text, url=None, extra=None: kept.append((kind, text, url, extra)) or True
        assert notify.deliver("*New File*", "short", "https://x/u", app={"cmid": "5"})
        assert told == [(media.compose("*New File*", "short"), None)] and "short" in told[0][0]
        assert kept == [("moodle", told[0][0], "https://x/u", {"cmid": "5"})]
        told.clear()
        kept.clear()
        assert notify.deliver("*New Course Info*", "", "https://x/u", shots=[b"1"])
        assert told == [("*New Course Info*", b"1")], "the screenshot beside the words"
        told.clear()
        assert notify.deliver("*New Course Info*", "", "https://x/u", shots=[b"1", b"2"])
        assert told == [(f"*New Course Info*\n{notify.LONG_PAGE}", b"1")], "a long page: its start, and Open for all"
        told.clear()
        kept.clear()
        ok["send"] = False
        assert not notify.deliver("*New Course Info*", "", "https://x/u") and kept == [], "not kept: tried again"
        ok["send"] = True
        told.clear()

        # a forum post's attachments: read for your mark, said in a line of its own when found
        config.STUDENT_ID = "209911111"
        post = {"id": "77", "subject": "Quiz 1 marks", "url": "https://x/p77", "attachments": [("a", "b"), ("c", "d")],
                "html": "<p>Marks</p>", "author": "Dr. Invented", "time": 1_800_000_000, "is_reply": False,
                "_shots": [b"PNG"],
                "_files": [("Quiz 1.csv", "ID,Name,Mark (/10)\n209911111,Invented Student,9\n".encode()),
                           ("Notes.txt", b"nothing about marks")]}
        forum = {"name": "Announcements", "course": "20261-Big Data-AllSec-3-", "cmid": "5", "url": "https://x/f"}
        with tempfile.TemporaryDirectory() as tmp:
            old_root = notify.archive.ARCHIVE_ROOT, notify.archive._ARCHIVE_ROOT_RESOLVED
            notify.archive.ARCHIVE_ROOT = Path(tmp) / "Semester"
            notify.archive._ARCHIVE_ROOT_RESOLVED = notify.archive.ARCHIVE_ROOT.resolve()
            try:
                assert notify.notify_forum_post(forum, post)
                assert told[0][1] == b"PNG" and "Quiz 1 marks" in told[0][0]
                lines = [text for text, _ in told[1:]]
                assert len(lines) == 2 and lines[0].startswith("*Marks Detected:* *9/10*") and "Quiz 1.csv" in lines[0], lines
                assert lines[1].startswith("*Forum Attachment*") and "Notes.txt" in lines[1] and "could not find your mark" in lines[1], "a marks list without you"
                assert [k[1] for k in kept[-2:]] == lines and kept[-1][2] == "https://x/p77", "Open: the post"
                course = notify.archive.ARCHIVE_ROOT / "Big Data"
                folder = course / notify.archive.LECTURES
                assert (course / notify.archive.EXAMS / "Quiz 1.csv").is_file() and (folder / "Notes.txt").is_file(), \
                    "kept in the course's folder, filed like any course file"
                assert [k[3].get("file") for k in kept[-2:]] == [f"Big Data/{notify.archive.EXAMS}/Quiz 1.csv",
                                                                 f"Big Data/{notify.archive.LECTURES}/Notes.txt"], "Open file"
                assert all("Saved to" in k[1] for k in kept[-2:])
                assert not list(notify.archive.paths.DATA.glob("_attachment_77_*")), "no temporary copy stays in data/"

                # an attachment with nothing to say about it: a line in Updates, no notification, the file kept
                told.clear()
                kept.clear()
                config.STUDENT_ID = ""
                quiet = {**post, "id": "78", "_shots": [], "_files": [("Slides week 3.pdf", b"%PDF-invented"),
                                                                     ("../../evil.txt", b"x")]}
                assert notify.notify_forum_post(forum, quiet)
                assert len(told) == 1, "only the post itself is pushed"
                mine = [k for k in kept if (k[3] or {}).get("silent")]
                assert len(mine) == 2 and all(k[3]["file"].startswith("Big Data/") for k in mine), kept
                assert len(list(folder.iterdir())) == 3 and "Slides week 3.pdf" in {p.name for p in folder.iterdir()}
                assert sorted(p.name for p in Path(tmp).rglob("*") if p.is_file()).count("Slides week 3.pdf") == 1
                assert all(notify.archive.ARCHIVE_ROOT in p.parents for p in Path(tmp).rglob("*.txt")), \
                    "a name from Moodle never leaves the course folder"
                told.clear()
                before = len(kept)
                real_feed = notify.feed.recent
                notify.feed.recent = lambda limit=50: [{"file": k[3]["file"], "url": k[2]} for k in kept if (k[3] or {}).get("file")]
                try:
                    assert notify.notify_forum_post(forum, quiet)
                finally:
                    notify.feed.recent = real_feed
                assert len(list(folder.iterdir())) == 3, "told again: the same bytes are not saved twice"
                assert len(kept) == before + 1, "told again: the post's own line only, not the files' again"
            finally:
                notify.archive.ARCHIVE_ROOT, notify.archive._ARCHIVE_ROOT_RESOLVED = old_root
    finally:
        notify.notifier.send_message, notify.feed.record, config.STUDENT_ID = keep

    # downloading them: what Moodle sends, small enough to read, and a failure costs only that file
    class Response:
        def __init__(self, ok, body):
            self.ok, self._body = ok, body

        def body(self):
            return self._body

    class Moodle:
        def __init__(self):
            self.request = self

        def get(self, url, timeout=0):
            if url == "boom":
                raise OSError("connection reset")
            signin = Response(True, b"<html>sign in</html>")
            signin.headers = {"content-type": "text/html; charset=utf-8"}
            bare = Response(True, b"  <!DOCTYPE html><title>sign in</title>")
            return {"good": Response(True, b"data"), "gone": Response(False, b""), "signin": signin, "bare": bare,
                    "huge": Response(True, b"x" * (config.ATTACHMENT_MAX + 1))}[url]

    post = {"attachments": [("a.pdf", "good"), ("b.pdf", "gone"), ("c.pdf", "huge"), ("d.pdf", "boom"), ("e.pdf", "signin"), ("f.pdf", "bare")]}
    keep_max, config.ATTACHMENT_MAX = config.ATTACHMENT_MAX, 10
    try:
        notify.download_attachments(Moodle(), post)
    finally:
        config.ATTACHMENT_MAX = keep_max
    assert post["_files"] == [("a.pdf", b"data")], post["_files"]


def test_the_readers_a_decision_hangs_on():
    """The answers the check acts on, and what they are when Moodle does not answer plainly.
    activity_exists() alone decides that an assignment was REMOVED (a notice, and the task leaves the
    list): only a 404 says so — an error, a dropped connection or a redirect to the sign-in must
    never read as "removed". The task readers give None (keep what was known) on an unreadable page,
    and the forum reader re-asks the discussions a batch never reached (Moodle stops a batch at the
    first failing call)."""
    class Response:
        def __init__(self, status, url="https://x/mod/assign/view.php?id=1", body=""):
            self.status, self.ok, self.url, self._body = status, 200 <= status < 300, url, body

        def text(self):
            return self._body

    class Site:
        def __init__(self, answer):
            self.request, self.answer = self, answer

        def get(self, url, timeout=0):
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

    url = "https://x/mod/assign/view.php?id=1"
    assert moodle.activity_exists(Site(Response(404)), url) is False
    assert moodle.activity_exists(Site(Response(200)), url) is True
    assert moodle.activity_exists(Site(Response(500)), url) is None, "a server error is not a removal"
    assert moodle.activity_exists(Site(OSError("reset")), url) is None, "nor is a dropped connection"
    try:
        moodle.activity_exists(Site(Response(200, url="https://x/login/index.php")), url)
        raise AssertionError("a sign-in page means the session ended")
    except moodle.SessionExpiredError:
        pass

    submitted = ('<table class="submissionstatustable"><tr><td>Submission status</td>'
                 '<td>Submitted for grading</td></tr></table>')
    assert moodle.fetch_submission_state(Site(Response(200, body=submitted)), url) == {"submitted": True, "accepting": False}
    assert moodle.fetch_submission_state(Site(Response(500)), url) is None
    assert moodle.fetch_submission_state(Site(Response(200, body="<p>a page without the status block</p>")), url) is None
    assert moodle.fetch_submission_state(Site(ValueError("odd")), url) is None, "an odd answer keeps what was known"

    quiz = "https://x/mod/quiz/view.php?id=2"
    taken = '<div class="quizreviewsummary"><table><tr><th>Grade</th><td>8.00 out of 10.00</td></tr></table></div>'
    page = f'<div role="main">{taken}</div>'
    assert moodle.fetch_task_page(Site(Response(200, url=quiz, body=page)), quiz) == (True, "8/10")
    assert moodle.fetch_task_page(Site(Response(200, body=submitted)), url) == (None, None), "no mark yet"
    assert moodle.fetch_task_page(Site(OSError("reset")), quiz) == (None, None)
    assert moodle.fetch_quiz_attempted(Site(Response(200, url=quiz, body=page)), quiz) is True
    assert moodle.fetch_quiz_attempted(Site(Response(200, url=quiz, body='<div class="quizinfo">Opens</div>')), quiz) is False
    assert moodle.fetch_quiz_attempted(Site(OSError("reset")), quiz) is None

    # the forum: three discussions, the batch stops at the second (Moodle's way): the third is asked again
    batches = []

    def ajax_batch(context, sesskey, calls):
        ids = [args["discussionid"] for _, args in calls]
        batches.append(ids)
        out = []
        for d in ids:
            if d == 2 and len(batches) == 1:
                out.append({"error": True, "exception": {"message": "no access"}})
                break
            out.append({"error": False, "data": {"posts": [{"id": d * 10, "discussionid": d, "subject": f"Topic {d}",
                                                            "timecreated": 100 + d, "message": "", "urls": {}}]}})
        return out

    class Forum:
        def __init__(self):
            self.request = self

        def get(self, url, timeout=0):
            return Response(200, url=url, body="".join(f'<a href="discuss.php?d={d}">t</a>' for d in (1, 2, 3)))

    keep = moodle.ajax_batch
    try:
        moodle.ajax_batch = ajax_batch
        posts = moodle.fetch_forum_posts(Forum(), "KEY", "https://x/mod/forum/view.php?id=5")
    finally:
        moodle.ajax_batch = keep
    assert batches == [[1, 2, 3], [3]], batches
    assert [p["id"] for p in posts] == ["10", "30"], "the unreadable discussion is skipped, not the rest"


def test_the_second_factor_relay_handles_screens_it_does_not_know():
    """mfa.SignIn on Microsoft screens the main flow never meets: an unfamiliar screen is kept for diagnosis and the
    phone is told (once, after a few seconds), a list of methods without the app or SMS is treated the same way, a
    wish for SMS on a screen with no other method says so, a code screen without a button submits with Enter, and an
    approval with no number asks to tap Approve. A real headless Chromium shows pages from memory."""
    from uninotifier import mfa
    pushed = []
    keep = (mfa._tell_app, mfa.MFA_REQUEST, mfa.MFA_RESPONSE, mfa.DEBUG_DIR)
    with tempfile.TemporaryDirectory() as tmp:
        mfa.MFA_REQUEST, mfa.MFA_RESPONSE, mfa.DEBUG_DIR = Path(tmp) / "req.json", Path(tmp) / "resp.json", Path(tmp) / "mfa_debug"
        mfa._tell_app = lambda title, body: pushed.append((title, body))
        try:
            with _REAL_SYNC_PLAYWRIGHT() as pw:              # a local page, on purpose: the guard is for accidents
                browser = pw.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    page.set_content("<div>A screen Microsoft added last week</div>")
                    handler = mfa.SignIn()
                    handler.step(page)
                    assert pushed == [] and handler.unknown_since is not None, "a moment to settle first"
                    handler.unknown_since -= mfa.UNKNOWN_SCREEN_SECONDS + 1
                    handler.step(page)
                    assert "unfamiliar screen" in pushed[-1][1]
                    assert {p.suffix for p in mfa.DEBUG_DIR.iterdir()} == {".html", ".png"}
                    assert mfa.read_request()["expects"] == "choice"
                    count = len(pushed)
                    handler.unknown_since -= mfa.UNKNOWN_SCREEN_SECONDS + 1
                    handler.step(page)
                    assert len(pushed) == count, "told once"

                    page.set_content('<div id="idDiv_SAOTCS_Proofs"><div data-value="FIDO">A security key</div></div>')
                    handler = mfa.SignIn()
                    handler.step(page)
                    assert mfa.detect(page) == "proofs" and handler.unknown_since is not None

                    page.set_content('<div id="idRichContext_DisplaySign">47</div>')
                    handler = mfa.SignIn()
                    handler.want_sms = True
                    handler.step(page)
                    assert handler.want_sms is False and "didn't offer a text message" in pushed[-1][1]

                    page.set_content('<input id="idTxtBx_SAOTCC_OTC"><script>document.querySelector("input")'
                                     '.addEventListener("keydown", e => { if (e.key === "Enter") document.body.dataset.sent = "1"; })</script>')
                    handler = mfa.SignIn()
                    handler._expect("code")
                    assert mfa.submit_code("424242")
                    handler.step(page)
                    assert page.evaluate("document.body.dataset.sent") == "1" and mfa.read_request()["expects"] == "checking"

                    page.set_content('<div id="idDiv_SAOTCAS_Title">Approve sign in request</div>')
                    handler = mfa.SignIn()
                    handler.step(page)
                    assert pushed[-1] == ("Approve the Microsoft sign-in",
                                          "Your portal session expired. Open Microsoft Authenticator and tap Approve.")
                finally:
                    browser.close()
        finally:
            mfa._tell_app, mfa.MFA_REQUEST, mfa.MFA_RESPONSE, mfa.DEBUG_DIR = keep


def test_mark_as_done_and_the_readers_fail_safely():
    """Mark as done changes something on Moodle, so it is checked closely: done only when Moodle says so, refused or
    failed is False (never an error), and the bot's own button needs a session that still signs in. The readers around
    the check fail safely: the deadlines (and the quiz opening times beside them) are empty when the calendar cannot
    be read, a quiz page that fails gives no dates, an unreadable course page makes the course fail (so its known items
    are kept), one unreadable Page does not hide the rest, and the instructors' page that will not open is None."""
    from types import SimpleNamespace
    from uninotifier import moodle
    answers = {}

    def ajax(context, sesskey, method, args):
        answer = answers[method]
        if isinstance(answer, Exception):
            raise answer
        return answer
    keep = (moodle.ajax_call, moodle.fetch_html, moodle.HttpContext.__dict__["from_state_file"])   # the classmethod itself
    moodle.ajax_call = ajax
    try:
        method = moodle.COMPLETION_METHOD
        answers[method] = {"error": False, "data": {"status": True}}
        assert moodle.set_completion("http", "KEY", "42", True) is True
        answers[method] = {"error": False, "data": {"status": False}}
        assert moodle.set_completion("http", "KEY", "42", True) is False
        answers[method] = {"error": True, "exception": {"message": "not allowed"}}
        assert moodle.set_completion("http", "KEY", "42", True) is False
        answers[method] = ConnectionError("cut")
        assert moodle.set_completion("http", "KEY", "42", True) is False

        moodle.HttpContext.from_state_file = classmethod(lambda cls, path: None)
        try:
            moodle.http_set_completion("42", True)
            raise AssertionError("no session: the button must say the session expired")
        except moodle.SessionExpiredError:
            pass
        moodle.HttpContext.from_state_file = classmethod(lambda cls, path: SimpleNamespace(sesskey=lambda: "KEY"))
        answers[method] = {"error": False, "data": {"status": True}}
        assert moodle.http_set_completion("42", False) is True

        events = "core_calendar_get_action_events_by_timesort"
        answers[events] = ConnectionError("cut")
        assert moodle.fetch_deadline_events("http", "KEY") == []
        answers[events] = {"error": True, "exception": {"message": "calendar off"}}
        assert moodle.fetch_deadline_events("http", "KEY") == []
        quiz = {"modulename": "quiz", "instance": 7, "action": {"url": "https://x/mod/quiz/view.php?id=7"}}
        answers[events] = {"error": False, "data": {"events": [quiz]}}
        answers["core_calendar_get_calendar_upcoming_view"] = ConnectionError("cut")
        assert moodle.fetch_deadline_events("http", "KEY") == [quiz], "no opening times: the deadlines still come"
        answers["core_calendar_get_calendar_upcoming_view"] = {"error": True, "exception": {}}
        assert moodle.fetch_deadline_events("http", "KEY") == [quiz]

        def html_of(pages):
            def fetch(context, url):
                page = next((body for key, body in pages.items() if key in url), None)
                if isinstance(page, Exception):
                    raise page
                return page
            return fetch
        moodle.fetch_html = html_of({"quiz": RuntimeError("the page broke")})
        assert moodle.fetch_quiz_times("http", "https://x/mod/quiz/view.php?id=7") == (None, None)
        moodle.fetch_html = html_of({"quiz": moodle.SessionExpiredError("expired")})
        try:
            moodle.fetch_quiz_times("http", "https://x/mod/quiz/view.php?id=7")
            raise AssertionError("an expired session must reach the check, which signs in again")
        except moodle.SessionExpiredError:
            pass

        moodle.fetch_html = html_of({})
        try:
            moodle.enrich_with_page("http", "5", "Course", {}, {})
            raise AssertionError("an unreadable course page must fail the course")
        except RuntimeError:
            pass
        course_page = ('<ul><li data-for="section" data-id="10"><div data-for="sectioninfo"></div><ul>'
                       '<li data-for="cmitem" data-id="61"><div class="activity-altcontent"><p>Read chapter 2</p></div></li>'
                       '</ul></li></ul>')
        moodle.fetch_html = html_of({"course/view.php": course_page, "mod/page": RuntimeError("the page broke")})
        content = {"5-60": {"name": ".", "type": "label", "cmid": "60", "url": ""},
                   "5-61": {"name": "Notes", "type": "label", "cmid": "61", "url": ""},
                   "5-62": {"name": "Syllabus", "type": "page", "cmid": "62", "url": "https://x/mod/page/view.php?id=62"}}
        moodle.enrich_with_page("http", "5", "Course", content, {})
        assert "5-60" not in content, "an empty spacer label is no news"
        assert content["5-61"]["text"] == "Read chapter 2" and "5-62" in content, "one broken Page hides nothing else"

        class Closed:
            def goto(self, *a, **k):
                raise TimeoutError("the page did not open")
        assert moodle.fetch_teachers(Closed(), "5") is None
    finally:
        moodle.ajax_call, moodle.fetch_html, moodle.HttpContext.from_state_file = keep


def test_an_empty_course_list_is_not_called_a_changed_page():
    """Between two semesters Moodle may list no course at all: the message says that, not that the site changed."""
    from uninotifier import watchdog
    empty = watchdog.alert_text([watchdog.NO_COURSES])
    assert "lists none of your courses" in empty and "looks different" not in empty
    assert "looks different" in watchdog.alert_text(["Big Data: 2 item(s) read, 40 known"])


def test_moodle_notifications_are_told_in_a_few_lines():
    """Moodle's notification is a page of breadcrumbs, addresses and settings links. What reaches the phone is what
    it is about, and the file, the person or the date that matters; an address outside Moodle stays."""
    from uninotifier import inbox
    base = inbox.BASE_URL

    def note(subject, html, **extra):
        return {"id": 1, "subject": subject, "fullmessagehtml": html, "timecreated": 3_000_000, **extra}

    crumbs = (f'<p><a href="{base}/course/view.php?id=7">0100</a> -&gt;<br/><a href="{base}/mod/assign/index.php?id=7">'
              f'Assignment</a> -&gt;<br/><a href="{base}/mod/assign/view.php?id=5">Phase 3</a></p><hr/>')
    receipt = inbox.notification_text(note(
        "Assignment submission confirmation - Phase 3", crumbs +
        "<p>Your assignment submission has been submitted.</p><p>Your submission contains:</p>"
        "<ul><li>Report_v2.zip (619.0 KB)</li></ul>"))
    assert receipt == "*Submission Received*\n\n*Phase 3*\nReport\\_v2.zip (619.0 KB)", receipt
    feedback = inbox.notification_text(note(
        "Dr. Invented Person has given feedback for assignment Essay 1", crumbs + "<p>...posted some feedback</p>"))
    assert feedback == "*Instructor Feedback*\n\n*Essay 1*\nFrom: Dr. Invented Person", feedback
    new = note("20261-Zeta Studies-Sec12-3-E new content",
               f'<p>Assignment <a href="{base}/mod/assign/view.php?id=5">Homework</a> is new in the course '
               f'<a href="{base}/course/view.php?id=7">20261-Zeta Studies-Sec12-3-E</a>.</p>'
               f'<p><a href="{base}/message/notificationpreferences.php?userid=1">Change your notification preferences</a>'
               f"</p><div>Opens: Monday, 28 December 2037, 7:00 PM</div>",
               eventtype="coursecontentupdated", customdata='{"courseid": "7"}',
               contexturl=f"{base}/mod/assign/view.php?id=5")
    said = inbox.notification_text(new)
    assert said == ("*New on Moodle*\n\n*Homework*\nZeta Studies\n"
                    "Opens: Monday, 28 December 2037, 7:00 PM"), said
    assert inbox.check_key(new) == "7-5" and inbox.check_key({**new, "eventtype": "other"}) is None
    other = inbox.notification_text(note(
        "Badge awarded", crumbs + f'<p>Well done. <a href="{base}/badges/view.php">See it</a> or '
        f'<a href="https://example.org/x">the guide</a>.</p><p><a href="{base}/message/notificationpreferences.php">'
        f"Change your notification preferences</a></p>"))
    assert "https://example.org/x" in other and base not in other and "->" not in other, other
    assert "notification preferences" not in other and "Well done. See it" in other and "Sent" not in other, other
    assert "Sent" not in inbox.notification_text(note("Late", "<p>x</p>")), "never when it was sent"
    told = inbox.message_text({"name": "Dr Invented", "group": None, "at": 3_000_000, "text": "<p>Hello</p>"})
    assert told == "*New Moodle Message*\n\n*From:* Dr Invented\n\nHello", told
    for empty in ("", "<p> </p>"):
        bare = inbox.notification_text(note("Room changed", empty, fullmessage="Exam moved to hall 204"))
        assert "Exam moved to hall 204" in bare, bare
    arrow = inbox.notification_text(note("Room", "<p>New room -&gt;</p><p>Hall 204</p>"))
    assert "New room ->" in arrow and "Hall 204" in arrow, arrow
    many = "".join(f"<li>part{n}.zip</li>" for n in range(7))
    full = inbox.notification_text(note("Assignment submission confirmation - X", f"<ul>{many}</ul>"))
    assert full.count(".zip") == 5 and "and 2 more" in full, full
    typed = inbox.notification_text(note("Note", f"<p>Call main() first ({base}/a) then {base}/b</p>"))
    assert "main()" in typed and base not in typed and "()" not in typed.replace("main()", ""), typed


def test_moodles_new_item_notice_is_not_told_twice():
    """"X is new in the course" is the scheduled check's to tell. Moodle's notice of it waits: dropped once the check
    knows the item, told after WAIT_FOR_CHECK when the check still does not."""
    from uninotifier import inbox
    base = inbox.BASE_URL

    def new(nid, cmid):
        return {"id": nid, "subject": "Zeta new content", "eventtype": "coursecontentupdated", "component": "moodle",
                "timecreated": 3_000_000, "customdata": '{"courseid": "7"}', "read": False,
                "contexturl": f"{base}/mod/assign/view.php?id={cmid}", "smallmessage": "new"}

    sent, known = [], set()
    keep = (inbox.STATE_FILE, inbox.known_to_check, inbox.CHECKED_FILE)
    with tempfile.TemporaryDirectory() as tmp:
        inbox.CHECKED_FILE = Path(tmp) / "saved_items.json"
        assert inbox.known_to_check() == set(), "no state yet: nothing is taken for told"
        inbox.CHECKED_FILE.write_text("{damaged", encoding="utf-8")
        assert inbox.known_to_check() == set()
        inbox.CHECKED_FILE.write_text('{"announced": {"7-1": 1}, "content": {"7-2": {}}}', encoding="utf-8")
        assert inbox.known_to_check() == {"7-1", "7-2"}
        inbox.STATE_FILE = Path(tmp) / "inbox_watch.json"
        inbox.known_to_check = lambda: known
        try:
            look = lambda notes, now: inbox.handle(None, "k", 5, [{"error": True}, {"data": {"notifications": notes}}],
                                                   send=lambda text, url: sent.append(url) or True, now=now)
            look([], 2_000_000)
            known.add("7-1")                                             # told by the check before Moodle's notice
            assert look([new(1, 1), new(2, 2), new(3, 3)], 3_000_000) == 0 and not sent
            known.add("7-2")                                             # told by the check meanwhile
            assert look([], 3_000_000 + inbox.WAIT_FOR_CHECK - 1) == 0 and not sent
            assert look([], 3_000_000 + inbox.WAIT_FOR_CHECK) == 1 and sent == [f"{base}/mod/assign/view.php?id=3"]
            assert look([], 3_000_000 + 2 * inbox.WAIT_FOR_CHECK) == 0 and inbox.load()["waiting"] == []
            # two due at once, the second fails: the first is written off, the second waits for the next look
            assert look([new(4, 4), new(5, 5)], 4_000_000) == 0
            answers = [True, False]
            due = 4_000_000 + inbox.WAIT_FOR_CHECK
            assert inbox.handle(None, "k", 5, [{"error": True}, {"data": {"notifications": []}}],
                                send=lambda text, url: answers.pop(0), now=due) == 1
            assert [w["key"] for w in inbox.load()["waiting"]] == ["7-5"]
            assert look([], due + 1) == 1 and sent[-1].endswith("id=5") and inbox.load()["waiting"] == []
        finally:
            inbox.STATE_FILE, inbox.known_to_check, inbox.CHECKED_FILE = keep
