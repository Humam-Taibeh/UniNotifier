"""Updates in the app: the picture a message was sent with is kept beside it (the app has no chat to show it), each kind
offers its own buttons, a problem of the bot is red, and an update is read when you tap it, not when Updates opens.
Everything here is invented."""

import os
import tempfile
import time
from pathlib import Path

from test_web import _Server, _isolated_auth, app_js

PNG = b"\x89PNG\r\n\x1a\n" + b"invented-picture"


class _Feed:
    """The app alone (NOTIFY_VIA=app) with the feed and its pictures in a temporary folder; no network."""

    def __enter__(self):
        from uninotifier import feed, telegram
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {n: os.environ.get(n) for n in ("NOTIFY_VIA", "WEB_APP")}
        self.keep = (feed.FEED_FILE, feed.PICTURES, telegram.request)
        feed.FEED_FILE, feed.PICTURES = Path(self.tmp.name) / "web_feed.json", Path(self.tmp.name) / "pictures"
        telegram.request = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network"))
        os.environ.update(NOTIFY_VIA="app", WEB_APP="true")
        return feed

    def __exit__(self, *exc):
        from uninotifier import feed, telegram
        feed.FEED_FILE, feed.PICTURES, telegram.request = self.keep
        for name, value in self.env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self.tmp.cleanup()


def test_a_message_sent_with_a_picture_keeps_the_picture_for_the_app():
    """A screenshot sent with a caption is kept with that entry; one sent alone right after its message joins that
    message; only a real picture is kept, never twice on one entry, and it goes when its entry leaves the feed."""
    from uninotifier import notifier
    with _Feed() as feed:
        assert notifier.send_png_file("0:app", "app", PNG, "page.png", "⚠️ *Moodle looks different*\n\nThe page changed.")
        entry = feed.recent(1)[0]
        assert entry["title"] == "Moodle looks different" and entry["picture"] == entry["id"] + ".png"
        assert feed.picture_path(entry["id"]).read_bytes() == PNG
        assert notifier.send_message("0:app", "app", "📄 *New File*\n\nLecture 3")
        assert notifier.send_png_file("0:app", "app", PNG, "file.png")                # the picture alone, after its message
        assert feed.recent(1)[0]["title"] == "New File" and feed.recent(1)[0].get("picture")
        assert not feed.attach_picture(PNG), "an entry with a picture keeps its own"
        assert notifier.send_message("0:app", "app", "📄 *Not a picture*\n\nx")
        assert notifier.send_png_file("0:app", "app", b"<html>not a picture</html>", "x.png")
        assert not feed.recent(1)[0].get("picture")
        old = feed.recent(1)[0]
        assert not feed.attach_picture(PNG, now=time.time() + feed.ATTACH_WINDOW + 5), "too late to belong to it"
        assert feed.picture_path("../../etc") is None and feed.picture_path("0" * 16) is None
        assert feed.picture_kind(b"\xff\xd8\xffjpeg") == "jpg" and feed.picture_kind(b"") is None and feed.picture_kind("x") is None
        assert feed.picture_kind(PNG + b"0" * feed.PICTURE_MAX) is None, "too big"
        first = entry["picture"]
        for n in range(feed.KEEP):                                                    # the first entries leave the feed...
            feed.add("other", f"Filler {n}", picture=PNG if n == feed.KEEP - 1 else None)
        names = {p.name for p in feed.PICTURES.glob("*")}
        assert first not in names and len(names) == 1, "... and their pictures with them"
        assert old["id"] not in {e["id"] for e in feed.recent(feed.KEEP)}


def test_a_problem_of_the_bot_is_an_alert_with_its_picture_and_red():
    """A paused or app-only alert is kept first by the notifier (with its picture), then its sender keeps it as an
    alert: one entry, the alert's kind, the picture kept, marked as bad news."""
    with _Feed() as feed:
        assert feed.add_message("other", "⚠️ *Your session ended*\n\nSign in again.", held=True, picture=PNG)
        assert feed.record("alert", "⚠️ *Your session ended*\n\nSign in again.", extra={"danger": True})
        entries = feed.recent(5)
        assert len(entries) == 1 and entries[0]["kind"] == "alert" and entries[0]["danger"] is True and entries[0]["picture"]
        assert feed.record("other", "Hi", extra={"danger": "yes"}) and "danger" not in feed.recent(1)[0], "only a real True"


def test_an_updates_picture_is_served_by_its_entry_to_a_paired_device_only():
    from uninotifier import feed as feed_module
    with tempfile.TemporaryDirectory() as tmp, _Feed() as feed:
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        try:
            feed.add("notification", "A notice", picture=PNG)
            entry = feed.recent(1)[0]
            assert srv.ask("GET", f"/api/picture/{entry['id']}")[0] == 401, "a stranger sees nothing"
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            status, headers, body = srv.ask("GET", f"/api/picture/{entry['id']}", headers=jar)
            assert status == 200 and headers["content-type"] == "image/png" and body == PNG
            assert srv.ask("GET", "/api/picture/..%2F..%2Fweb_feed.json", headers=jar)[0] == 404
            (feed_module.PICTURES / entry["picture"]).write_bytes(b"<svg onload=alert(1)>")
            assert srv.ask("GET", f"/api/picture/{entry['id']}", headers=jar)[0] == 404, "only ever a picture"
        finally:
            srv.close()
            auth.STATE_FILE = keep


def test_each_kind_of_update_has_its_own_buttons_and_an_update_is_read_when_tapped():
    js = app_js()
    route = js[js.index("function route()"):js.index("function route()") + 900]
    assert "markRead()" not in route, "opening Updates marks nothing read"
    assert js.count("markRead()") == 2, "its definition and Mark all read: only Mark all read marks everything read (not opening, not starting on Updates)"
    card = js[js.index("function feedCard("):js.index("const savedFiles")]
    assert "onClick: () => markOneRead(e)" in card and '" fresh unread"' in card and '" danger"' in card
    assert 'kind: "feedpic"' in card and "url && !alert" in card and 't("attendanceRecord")' in card
    assert "FEED_REMIND.has(e.kind)" in card and "remindSheet(feedReminderNote(e))" in card
    remind = js[js.index("const FEED_REMIND"):js.index("const FEED_REMIND") + 120]
    for kind in ("alert", "lecture", "reminder", "signin"):
        assert f'"{kind}"' not in remind, kind
    note = js[js.index("function feedReminderNote("):js.index("function feedCard(")]
    assert '["message", "notification"].includes(e.kind) && e.text' in note and "GIST" in note, "a doctor's message: a short start"
    assert "function topActions() {\n  return [];" in js.replace("\r\n", "\n"), "no + on Today"
    assert 'store.set("readUpdates"' in js and 'store.get("readUpdates"' in js
    assert 'fresh ? [h("button"' in js, "Mark all read only when something is unread"
