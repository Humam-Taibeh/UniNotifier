"""The phone: Web Push (encrypted, signed, only to push services), subscribing through the server, your
devices (named, signed out with their notifications), and everything the bot tells reaching the phone."""

import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

from test_web import _Server, _isolated_auth, _isolated_feed


def app_css() -> str:
    from support import app_css as joined
    return joined()


def app_js() -> str:
    from support import app_js as joined
    return joined()


def test_phone_notifications_are_encrypted_signed_and_sent_only_to_push_services():
    """Web Push: each message is encrypted for its device as RFC 8291 says (its own test vector, byte for byte), signed
    with this PC's key (VAPID, no personal e-mail in it), sent only to the known push services, every feed entry once,
    oldest first, never a flood of old ones; a device its service says is gone is forgotten."""
    import requests
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from uninotifier.web import push

    # RFC 8291, Appendix A
    sender = ec.derive_private_key(int.from_bytes(push.unb64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
    body = push.encrypt(b"When I grow up, I want to be a watermelon",
                        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                        "BTBZMqHH6r4Tts7J_aSIgg", sender=sender, salt=push.unb64("DGv6ra1nlYgDCS1FRnbzlw"))
    assert push.b64(body) == ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tl"
                              "zAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Q"
                              "ulcy4a-fN")

    with tempfile.TemporaryDirectory() as tmp:
        keep = (push.KEY_FILE, push.STATE_FILE, requests.post)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "web_push_key.pem", Path(tmp) / "web_push.json"
        feed_mod, keep_feed = _isolated_feed(tmp)
        os.environ.update(WEB_HOST="app.example.invalid")
        try:
            assert push.public_key() == push.public_key() and push.KEY_FILE.exists(), "made once, then kept"
            header = push.vapid_header("https://web.push.apple.com/QGuQyavXutnMOw", now=1000)
            token, key = header[len("vapid t="):].split(", k=")
            head, claims, signature = token.split(".")
            claims = json.loads(push.unb64(claims))
            assert claims == {"aud": "https://web.push.apple.com", "exp": 1000 + 12 * 3600, "sub": "https://app.example.invalid"}
            raw = push.unb64(signature)
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.unb64(key)).verify(
                encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
                f"{head}.{token.split('.')[1]}".encode(), ec.ECDSA(hashes.SHA256()))       # raises if not this PC's

            phone = ec.generate_private_key(ec.SECP256R1())
            keys = {"p256dh": push.b64(push.raw_public(phone)), "auth": push.b64(os.urandom(16))}
            apple = "https://web.push.apple.com/abc"
            for bad in ("http://web.push.apple.com/abc", "https://evil.example/x", "https://push.apple.com.evil.example/x",
                        "https://127.0.0.1/x", None, "https://web.push.apple.com/" + "x" * 1001):
                assert push.subscribe(bad, keys), bad
            assert push.subscribe(apple, {"p256dh": "short", "auth": keys["auth"]})
            assert push.subscribe(apple, {"p256dh": keys["p256dh"], "auth": "QQ"}) and push.subscribe(apple, "x")
            assert push.devices() == 0
            assert push.subscribe(apple, keys, "iPhone Safari") == "" and push.devices() == 1
            assert push.subscribe("https://fcm.googleapis.com/fcm/send/x", keys) == "" and push.devices() == 2

            sent = []

            def fake_post(url, data=None, timeout=None, headers=None, allow_redirects=True):
                assert timeout == push.TIMEOUT, "every push request has a timeout"
                sent.append((url, data, headers))
                status = 410 if "fcm" in url else 201
                return type("R", (), {"status_code": status})()
            requests.post = fake_post
            assert push.test() == 1 and push.devices() == 1, "the gone device is forgotten"
            assert push._load()["subs"][push._id(apple)]["key"] == push.public_key(), "kept with the key it used"
            url, data, headers = sent[-1]
            assert headers["Content-Encoding"] == "aes128gcm" and headers["Authorization"].startswith("vapid t=")
            push.test()
            assert sent[-1][1][21:86] != data[21:86], "a fresh sender key for every message (bytes 21-86 of the body)"

            # the feed: only what came after the first device subscribed; each new entry once, by its id, oldest first
            sent.clear()
            push._seen_files.clear()
            since = push._load()["since"]
            feed_mod.add("moodle", "From before", now=since - 10)
            feed_mod.add("message", "Doctor's message", "Hello", now=since + 20)
            feed_mod.add("moodle", "New file", now=since + 10)
            feed_mod.add("other", "No check-in opened", now=since + 15, extra={"silent": True})
            assert push.tick(now=since + 30) == 2 and [s[0] for s in sent] == [apple, apple], "a silent one is never pushed"
            assert [e for e in feed_mod.recent(10) if e.get("silent")], "it stays in Updates"
            assert json.loads(sent[0][1] and push.message({"title": "x"})) and push.tick(now=since + 31) == 0, "each once"
            # the bot was off while the check sent: what it missed comes when it is back — one by itself, more as one
            sent.clear()
            feed_mod.add("moodle", "Missed one", now=since + 40)
            assert push.tick(now=since + 40 + push.MAX_AGE + 1) == 1 and len(sent) == 1
            later = since + 40 + push.MAX_AGE + 100
            sent.clear()
            for n in range(3):
                feed_mod.add("moodle", f"Missed {n}", now=later + n)
            assert push.tick(now=later + push.MAX_AGE + 10) == 3 and len(sent) == 1, "three missed: one notification"
            assert push.tick(now=later + push.MAX_AGE + 11) == 0, "and never again"
            assert b"3 updates you missed" in push.summary([{}, {}, {}], "{n} updates you missed")
            feed_mod.add("moodle", "Too old", now=later + 50)
            assert push.tick(now=later + 50 + push.MISSED_AGE + 1) == 0, "older than a day: Updates only"
            base = later + 50 + push.MISSED_AGE              # the clock goes on from here

            # no network: the entry waits for the next look, never lost, never doubled
            def offline(*a, **k):
                raise requests.ConnectionError("down")
            requests.post = offline
            feed_mod.add("message", "While offline", now=base + 5000)
            assert push.tick(now=base + 5001) == 0 and push._seen_files["retry"]
            requests.post = fake_post
            sent.clear()
            assert push.tick(now=base + 5002) == 1 and len(sent) == 1, "sent once the network is back"
            payload = json.loads(push.message({"title": "T", "text": "x" * 999, "id": "7"}))
            assert payload["url"] == "/#updates" and payload["body"] == "x" * 999, "whole: it fits one push"

            requests.post = offline
            assert push.send_all(b"{}") == (0, 1) and push.devices() == 1, "no network: nothing forgotten"
            assert push.unsubscribe(apple) and push.devices() == 0 and not push.unsubscribe(apple)
            push._seen_files.clear()
            assert push.tick(now=base + 6000) == 0, "no device: nothing to do"

            # back on after a pause: nothing from the pause floods in
            feed_mod.add("moodle", "During the pause", now=base + 7000)
            requests.post = fake_post
            sent.clear()
            assert push.subscribe(apple, keys, now=base + 8000) == ""
            push._seen_files.clear()
            assert push.tick(now=base + 8001) == 0 and not sent

            # a key the device subscribed with that this PC no longer has, or a service saying 401/403: forgotten
            state = push._load()
            next(iter(state["subs"].values()))["key"] = "another key"
            push._save(state)
            assert push.send_all(b"{}") == (0, 0) and push.devices() == 0
            assert push.allowed("https://[") is False and push.allowed(5) is False
        finally:
            push.KEY_FILE, push.STATE_FILE, requests.post = keep
            push._key_cache.clear()
            push._seen_files.clear()
            feed_mod.FEED_FILE = keep_feed
            os.environ.pop("WEB_HOST", None)



def test_a_quiet_hours_setting_left_from_before_holds_nothing_back():
    """Quiet hours had their screen removed, so a setting left in web_push.json could not be switched off: every
    notification goes at once, at any hour, and there is no address that sets it."""
    import requests
    from cryptography.hazmat.primitives.asymmetric import ec
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        keep = (push.KEY_FILE, push.STATE_FILE, requests.post)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "web_push_key.pem", Path(tmp) / "web_push.json"
        feed_mod, keep_feed = _isolated_feed(tmp)
        sent = []
        requests.post = lambda url, data=None, timeout=None, headers=None, allow_redirects=True: sent.append(data) or type("R", (), {"status_code": 201})()
        auth, keep_auth = _isolated_auth(tmp)
        srv = None
        try:
            at = lambda day, hhmm: datetime(2026, 12, day, *map(int, hhmm.split(":"))).timestamp()
            phone = ec.generate_private_key(ec.SECP256R1())
            keys = {"p256dh": push.b64(push.raw_public(phone)), "auth": push.b64(os.urandom(16))}
            assert push.subscribe("https://web.push.apple.com/q", keys, now=at(1, "22:00")) == ""
            kept = json.loads(push.STATE_FILE.read_text(encoding="utf-8"))
            push.STATE_FILE.write_text(json.dumps({**kept, "quiet": {"on": True, "from": "23:00", "to": "07:00"}}),
                                       encoding="utf-8")
            push._seen_files.clear()
            feed_mod.add("moodle", "New file", now=at(2, "01:00"))
            assert push.tick(now=at(2, "01:00") + 5) == 1 and len(sent) == 1, "in the night too"

            srv = _Server()
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            headers = {**jar, **srv.origin, "Content-Type": "application/json"}
            assert srv.ask("POST", "/api/push/quiet", headers=headers, body=b"{}")[0] == 404
        finally:
            if srv:
                srv.close()
            push.KEY_FILE, push.STATE_FILE, requests.post = keep
            push._key_cache.clear()
            push._seen_files.clear()
            feed_mod.FEED_FILE = keep_feed
            auth.STATE_FILE = keep_auth
            auth._cache.update(mtime=None, state=None)


def test_an_unreadable_devices_file_is_never_written_over():
    """A list of phones that exists but cannot be read is not an empty list: nothing is saved over it, nothing
    is marked as pushed, and the owner is told."""
    from uninotifier import failsafe
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        keep = (push.KEY_FILE, push.STATE_FILE, failsafe.report)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "key.pem", Path(tmp) / "web_push.json"
        feed_mod, keep_feed = _isolated_feed(tmp)
        told = []
        failsafe.report = lambda kind, *a, **k: told.append(kind)
        try:
            broken = '{"subs": {"abc": {"endpoint": "https://web.push.apple.com/q"'       # cut short
            push.STATE_FILE.write_text(broken, encoding="utf-8")
            keys = {"p256dh": push.b64(b"p" * 65), "auth": push.b64(b"a" * 16)}
            assert push.subscribe("https://web.push.apple.com/new", keys), "refused, with a reason"
            assert push.unsubscribe("https://web.push.apple.com/q") is False
            assert push.forget_session("s") == 0 and push.devices() == 0 and push.sessions() == []
            assert push.send_all(b"{}") == (0, 1), "not delivered: tried again later"
            push._seen_files.clear()
            feed_mod.add("moodle", "New file")
            assert push.tick() == 0 and push.tick() == 0 and told == [], "a passing hold is not worth an alert"
            assert push.tick() == 0 and push.tick() == 0 and told == ["bot:push-file"], "told once"
            assert push.STATE_FILE.read_text(encoding="utf-8") == broken
        finally:
            push.KEY_FILE, push.STATE_FILE, failsafe.report = keep
            push._key_cache.clear()
            push._seen_files.clear()
            feed_mod.FEED_FILE = keep_feed


def test_a_file_held_for_a_moment_neither_loses_nor_repeats_a_notification():
    """Windows refuses to open a file another program is replacing or scanning: the read is tried again, and what
    was pushed while the list could not be read is not pushed a second time."""
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        keep = (push.STATE_FILE, Path.read_text)
        push.STATE_FILE = Path(tmp) / "web_push.json"
        push.STATE_FILE.write_text('{"subs": {"a": {}}, "pushed": [], "since": 0}', encoding="utf-8")
        held = [2]

        def read(self, *args, **kwargs):
            if self == push.STATE_FILE and held[0]:
                held[0] -= 1
                raise PermissionError("in use")
            return keep[1](self, *args, **kwargs)
        push._seen_files.clear()
        try:
            Path.read_text = read
            assert push.devices() == 1 and not held[0], "read again after a moment"
            held[0] = 99
            push._remember(["sent-while-held"])
            held[0] = 0
            push._remember(["later"])
            assert json.loads(push.STATE_FILE.read_text(encoding="utf-8"))["pushed"] == ["sent-while-held", "later"]
        finally:
            push.STATE_FILE, Path.read_text = keep
            push._seen_files.clear()


def test_the_app_subscribes_a_device_through_the_server():
    """Subscribe, test and unsubscribe go through the paired session, the exact Origin and JSON, like every action."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_push = (push.KEY_FILE, push.STATE_FILE, push.send_all)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "key.pem", Path(tmp) / "push.json"
        push.send_all = lambda payload, urgent=False, budget=None: (push.devices(), 0)
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            state = json.loads(srv.ask("GET", "/api/settings", headers=jar)[2])
            assert state["push"]["public_key"] == push.public_key() and state["push"]["devices"] == 0
            keys = {"p256dh": push.b64(push.raw_public(ec.generate_private_key(ec.SECP256R1()))), "auth": push.b64(os.urandom(16))}
            ask = lambda path, body: srv.ask("POST", path, headers=post, body=json.dumps(body).encode())
            assert ask("/api/push/subscribe", {"endpoint": "https://evil.example/x", "keys": keys})[0] == 400
            status, _, body = ask("/api/push/subscribe", {"endpoint": "https://web.push.apple.com/x", "keys": keys})
            assert status == 200 and json.loads(body)["devices"] == 1
            assert json.loads(ask("/api/push/test", {})[2])["sent"] == 1
            assert json.loads(ask("/api/push/unsubscribe", {"endpoint": "https://web.push.apple.com/x"})[2])["devices"] == 0
            push.KEY_FILE.write_text("not a key", encoding="utf-8")
            push._key_cache.clear()
            status, _, body = srv.ask("GET", "/api/settings", headers=jar)
            assert status == 200 and json.loads(body)["push"] is None, "an unreadable key never breaks Settings"
            assert srv.ask("POST", "/api/push/test", headers={**srv.origin, "Content-Type": "application/json"}, body=b"{}")[0] == 401
        finally:
            srv.close()
            push.KEY_FILE, push.STATE_FILE, push.send_all = keep_push
            push._key_cache.clear()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_another_device_can_be_named_and_signed_out_for_good():
    """Settings lists each device by a public id that opens nothing and marks the one asking. A device can be given
    your own name (printable, short) and another one signed out: its session is gone (it must pair again) and so are
    its phone notifications — also the ones subscribed before devices were named. This device is never signed out
    this way, an unknown id changes nothing, and the request is the app's own JSON from a paired device."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_push = (push.KEY_FILE, push.STATE_FILE, push.send)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "key.pem", Path(tmp) / "push.json"
        sent = []
        push.send = lambda sub, payload, urgent=False: sent.append(sub["endpoint"]) or 201
        srv = _Server()
        try:
            phone = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            laptop = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            phone_token, laptop_token = phone["Cookie"].split("=", 1)[1], laptop["Cookie"].split("=", 1)[1]
            settings = json.loads(srv.ask("GET", "/api/settings", headers=phone)[2])
            ids = {d["id"] for d in settings["devices"]}
            assert settings["this_device"] == auth.session_id(phone_token) and settings["this_device"] in ids
            assert len(ids) == 2 and all(len(i) == auth.ID_LENGTH for i in ids)
            saved = auth.STATE_FILE.read_text(encoding="utf-8")
            assert phone_token not in saved and laptop_token not in saved, "only hashes are kept"

            keys = lambda: {"p256dh": push.b64(push.raw_public(ec.generate_private_key(ec.SECP256R1()))), "auth": push.b64(os.urandom(16))}
            ask = lambda jar, path, body: srv.ask("POST", path, headers={**jar, **srv.origin, "Content-Type": "application/json"},
                                                  body=json.dumps(body).encode())
            assert ask(phone, "/api/push/subscribe", {"endpoint": "https://web.push.apple.com/phone", "keys": keys()})[0] == 200
            assert ask(laptop, "/api/push/subscribe", {"endpoint": "https://wns2.notify.windows.com/laptop", "keys": keys()})[0] == 200
            assert push.subscribe("https://fcm.googleapis.com/old", keys()) == "", "subscribed before devices were named"
            assert sorted(push.sessions()) == sorted(ids)

            # a name of your own: printable text, cut to NAME_LIMIT; "" clears it; never anything else
            laptop_id = auth.session_id(laptop_token)
            status, _, body = ask(phone, "/api/devices", {"action": "rename", "id": laptop_id, "name": "  My‮ laptop\x00 " + "x" * 40})
            named = {d["id"]: d["name"] for d in json.loads(body)["devices"]}
            assert status == 200 and named[laptop_id].startswith("My laptop") and len(named[laptop_id]) == auth.NAME_LIMIT
            assert json.loads(body)["this_device"] == auth.session_id(phone_token)
            assert ask(phone, "/api/devices", {"action": "rename", "id": laptop_id, "name": 5})[0] == 400
            assert ask(phone, "/api/devices", {"action": "rename", "id": "0" * auth.ID_LENGTH, "name": "x"})[0] == 400
            status, _, body = ask(phone, "/api/devices", {"action": "rename", "id": laptop_id, "name": ""})
            assert status == 200 and {d["id"]: d["name"] for d in json.loads(body)["devices"]}[laptop_id] == ""

            # the request: paired, the app's own origin, JSON; odd ids and actions change nothing
            assert srv.ask("POST", "/api/devices", headers={**srv.origin, "Content-Type": "application/json"},
                           body=json.dumps({"action": "forget", "id": laptop_id}).encode())[0] == 401
            assert srv.ask("POST", "/api/devices", headers={**phone, "Origin": "https://evil.example", "Content-Type": "application/json"},
                           body=json.dumps({"action": "forget", "id": laptop_id}).encode())[0] == 403
            assert srv.ask("POST", "/api/devices", headers={**phone, **srv.origin, "Content-Type": "text/plain"},
                           body=b'{"action": "forget"}')[0] == 415
            assert srv.ask("POST", "/api/devices", headers={**phone, **srv.origin, "Content-Type": "application/json"}, body=b"[1]")[0] == 400
            shouted = "A" + laptop_id[1:]          # capitals: .upper() changes nothing in an id of digits only
            for odd in (laptop_id[:8], shouted, None, ["x"], "", "../" + laptop_id):
                assert ask(phone, "/api/devices", {"action": "forget", "id": odd})[0] == 400, odd
            assert ask(phone, "/api/devices", {"action": "explode", "id": laptop_id})[0] == 400
            assert ask(phone, "/api/devices", {"action": "forget", "id": auth.session_id(phone_token)})[0] == 400, \
                "this device signs out with its own button"
            assert srv.ask("GET", "/api/session", headers=laptop)[0] == 200, "nothing changed yet"

            # signed out for good: no session, no notifications; the phone untouched, and a subscription made before
            # devices were named left alone (it may be the phone you use: it names itself when the app next opens)
            status, _, body = ask(phone, "/api/devices", {"action": "forget", "id": laptop_id})
            assert status == 200 and [d["id"] for d in json.loads(body)["devices"]] == [auth.session_id(phone_token)]
            assert srv.ask("GET", "/api/session", headers=laptop)[0] == 401 and srv.ask("GET", "/api/today", headers=laptop)[0] == 401
            assert ask(laptop, "/api/push/subscribe", {"endpoint": "https://wns2.notify.windows.com/laptop", "keys": keys()})[0] == 401
            endpoints = sorted(sub["endpoint"] for sub in push._load()["subs"].values())
            assert endpoints == ["https://fcm.googleapis.com/old", "https://web.push.apple.com/phone"], endpoints
            assert ask(phone, "/api/devices", {"action": "forget", "id": laptop_id})[0] == 400, "already gone"
            assert srv.ask("GET", "/api/session", headers=phone)[0] == 200
            assert push.unsubscribe("https://fcm.googleapis.com/old")

            # a device that went without its notifications being dropped (signed out idle, or a crash) gets none
            state = push._load()
            state["subs"]["stale"] = {**next(iter(state["subs"].values())), "endpoint": "https://web.push.apple.com/stale",
                                      "session": "f" * auth.ID_LENGTH}
            push._save(state)
            assert push.send_all(b"{}") == (1, 0) and sent == ["https://web.push.apple.com/phone"]
            assert "stale" not in push._load()["subs"]
            auth.STATE_FILE.write_text("not json", encoding="utf-8")
            assert auth.live_ids() is None and push.send_all(b"{}") == (1, 0), "an unreadable devices file cuts nobody off"
            assert auth.forget(laptop_id, None) and auth.rename(laptop_id, "x"), "nothing is decided from it"
            auth.STATE_FILE.write_text("{}", encoding="utf-8")

            # this device's own sign-out drops its notifications too
            phone = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            assert ask(phone, "/api/push/subscribe", {"endpoint": "https://web.push.apple.com/phone", "keys": keys()})[0] == 200
            assert ask(phone, "/api/sign-out", {})[0] == 200 and push.devices() == 0
            assert push.forget_session("") == 0
        finally:
            srv.close()
            push.KEY_FILE, push.STATE_FILE, push.send = keep_push
            push._key_cache.clear()
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_what_the_bot_tells_reaches_the_phone():
    """Not only Moodle: a reminder, a lecture alert, a deadline from the check, a midterm or final mark, the attendance
    question, a check-in, an alert that something broke and a Microsoft sign-in that waits
    all go to the app's feed (so to the phone) once they were kept — never one that was not; a silent one is kept
    but marked so (never pushed); an alert about the feed itself is not fed back into it (no loop). A Microsoft sign-in is pushed straight to the
    phone with its number, and neither it nor the number is written down."""
    from datetime import date
    from uninotifier import attendance, checkin, failsafe, feed, mfa, notifier, reminders
    from uninotifier.bot import attendance_flow, exams_flow, finals_flow
    from uninotifier.monitor import alerts
    from uninotifier.web import push
    from uninotifier import lectures, lecturelinks, exams
    with tempfile.TemporaryDirectory() as tmp:
        keep = {"feed": feed.FEED_FILE, "r": (reminders.STATE_FILE, reminders.CLAIM_DIR),
                "send": notifier.send_message, "fs": failsafe.send,
                "att": (attendance.due, attendance.mark_asked, attendance.load),
                "shots": exams.screenshots, "entry": lecturelinks.entry, "bug": lectures.failsafe.bug,
                "mfa": (mfa.read_number, mfa.SignIn._check_remember)}
        feed.FEED_FILE = Path(tmp) / "web_feed.json"
        reminders.STATE_FILE = Path(tmp) / "r.json"
        reminders.CLAIM_DIR = Path(tmp) / "sent"
        out = {"ok": True}
        notifier.send_message = lambda text, picture=None: out["ok"]
        kinds = lambda: [(e["kind"], e["title"]) for e in sorted(feed.recent(100), key=lambda e: e["at"])]
        try:
            reminders.add("Buy the textbook", time.time() - 5, "Big Data", "https://x/post")
            assert reminders.send_due() == 1 and kinds()[-1] == ("reminder", "Reminder")
            assert "Buy the textbook" in feed.recent(1)[0]["text"]

            lecturelinks.entry = lambda course: {"url": "https://meet.example/abc"}
            lectures._to_app("🎥 *Lecture starts now*\n\nAlpha", "Alpha")
            assert feed.recent(1)[0]["url"] == "https://meet.example/abc" and feed.recent(1)[0]["kind"] == "lecture", "a lecture: Join and Attendance, no reminder"
            reported = []
            lectures.failsafe.bug = lambda *a, **k: reported.append(a[0])
            lecturelinks.entry = lambda course: 1 / 0
            lectures._to_app("🎥 *Lecture starts now*\n\nBeta", "Beta")
            assert feed.recent(1)[0]["url"] is None and reported == ["lectures:app-link"], "the alert still reaches the app"

            import importlib.util                               # other tests leave a stub on the monitor's sender
            spec = importlib.util.spec_from_file_location("fresh_alerts", alerts.__file__)
            alerts = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(alerts)
            assert alerts.send("⏰ *Due in 1 hour*\n\nHW", "https://x/hw", kind="reminder")
            assert feed.recent(1)[0]["kind"] == "reminder" and feed.recent(1)[0]["url"] == "https://x/hw"

            exams.screenshots = lambda *a: []
            item = {"course": "Alpha Course", "exam": "Midterm exam", "was": None, "now": "24.00", "mark": "24 / 30 (80%)",
                    "got": 24.0, "out_of": 30.0, "url": "https://exams.example/q", "course_url": "https://exams.example/c"}
            assert exams_flow._notify(item, {"courses": {}}, ("209900001", "pw"))
            assert feed.recent(1)[0]["kind"] == "grade" and feed.recent(1)[0]["url"] == "https://exams.example/c"
            finals_flow.send_finals([{"text": "🏁 *Final mark: Alpha*\n\n90", "rows": []}])
            assert kinds()[-1] == ("grade", "Final mark: Alpha")

            day = date(2030, 3, 4)
            attendance.due = lambda now=None: day
            attendance.mark_asked = lambda d, now=None: None
            attendance.load = lambda: {"asked": {day.isoformat(): {"times": 1}}, "courses": {}}
            assert attendance_flow.tick() and kinds()[-1][0] == "other" and "Attendance" in kinds()[-1][1]

            before = len(feed.recent(100))
            assert checkin._send("✍️ *Checked in*\n\nAlpha", None, {"course": "Alpha"})
            assert not feed.recent(1)[0].get("silent")
            assert checkin._send("✍️ *Ready*", None, {"course": "Alpha"}, silent=True)
            assert len(feed.recent(100)) == before + 2 and kinds()[-1] == ("other", "Ready")
            assert feed.recent(1)[0]["silent"] is True, "a silent one is kept in Updates, marked never to be pushed"
            assert checkin._send("⚠️ *Check In by hand*", b"\x89PNG", {"course": "Alpha", "url": "https://moodle.example/att"})
            assert feed.recent(1)[0]["url"] == "https://moodle.example/att", "the push opens where to check in"
            before = len(feed.recent(100))

            out["ok"] = False                                     # not sent: not in the app either
            assert not alerts.send("⚠️ *Lost*") and not exams_flow._notify(item, {"courses": {}}, ("209900001", "pw"))
            assert len(feed.recent(100)) == before
            out["ok"] = True

            failed = TimeoutError("Page.fill: Timeout 30000ms exceeded.\nCall log:\n  - waiting for locator(x)")
            said = failsafe.describe(failed)
            assert "Timeout 30000ms" in said and "Call log" not in said and "locator" not in said, said

            failsafe.send = lambda text, *a, **k: True
            assert failsafe.report("test:app-feed", "Something broke") and "UniNotifier needs attention" in kinds()[-1][1]
            count = len(feed.recent(100))
            assert failsafe.report("feed:unreadable:x", "The Inbox stopped") and len(feed.recent(100)) == count, "no loop"
            assert failsafe.report("bot:push:x", "Phone notifications are failing") and len(feed.recent(100)) == count

            mfa.read_number = lambda page: "47"
            mfa.SignIn._check_remember = lambda self, page: None
            keep_files = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE)
            mfa.MFA_REQUEST, mfa.MFA_RESPONSE = Path(tmp) / "req.json", Path(tmp) / "resp.json"
            keep_push = (push.send_all, push.devices)
            pushed = []
            push.send_all = lambda payload, urgent=False, budget=None: pushed.append((json.loads(payload), urgent)) or (1, 0)
            push.devices = lambda: 1
            sign_in = mfa.SignIn()
            before = len(feed.recent(100))
            threads = []
            keep_tell = mfa._tell_app
            mfa._tell_app = lambda title, body: threads.append(keep_tell(title, body))
            try:
                sign_in.deadline = time.monotonic() + 300
                sign_in._report_push(None, "number")
                for thread in threads:
                    thread.join(5)
                request = json.loads(mfa.MFA_REQUEST.read_text(encoding="utf-8"))
            finally:
                sign_in.close()
                mfa._tell_app = keep_tell
                mfa.MFA_REQUEST, mfa.MFA_RESPONSE = keep_files
                push.send_all, push.devices = keep_push
            (note, urgent), = pushed
            assert urgent and note["url"] == "/#signin" and "47" in note["title"] + note["body"], "the number, straight to the phone"
            assert len(feed.recent(100)) == before, "never kept in the feed"
            assert request["expects"] == "choice" and request["number"] is True
            assert "47" not in [str(v) for v in request.values()] and "4️⃣" not in json.dumps(request, ensure_ascii=False)
            assert {"reminder", "signin", "grade"} <= set(push.URGENT), "these are pushed at once"
        finally:
            feed.FEED_FILE = keep["feed"]
            reminders.STATE_FILE, reminders.CLAIM_DIR = keep["r"]
            notifier.send_message = keep["send"]
            failsafe.send = keep["fs"]
            attendance.due, attendance.mark_asked, attendance.load = keep["att"]
            exams.screenshots, lecturelinks.entry, lectures.failsafe.bug = keep["shots"], keep["entry"], keep["bug"]
            mfa.read_number, mfa.SignIn._check_remember = keep["mfa"]


def test_a_microsoft_sign_in_is_answered_in_the_app():
    """While the monitor waits for a Microsoft sign-in, the app shows what it needs (approve, a number to type, or a
    code; never the number itself) and takes the answer: "text me a code instead", then the code,
    handed to the monitor and never kept. Nothing waits: the app is told so; a wrong code, a stale request or a code
    while only approval is asked go nowhere; a device not paired is refused."""
    from uninotifier import mfa
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_files = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE)
        mfa.MFA_REQUEST, mfa.MFA_RESPONSE = Path(tmp) / "req.json", Path(tmp) / "resp.json"
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda body: srv.ask("POST", "/api/signin", headers=post, body=json.dumps(body).encode())
            assert json.loads(srv.ask("GET", "/api/signin", headers=jar)[2]) == {"waiting": None}
            assert ask({"choice": "sms"})[0] == 409 and ask({"code": "123456"})[0] == 409, "nothing waits"

            now = time.time()
            mfa._write_json(mfa.MFA_REQUEST, {"id": "r1", "created": now, "expects": "choice", "number": True,
                                              "since": now - 30, "until": now + 270})
            waiting = json.loads(srv.ask("GET", "/api/signin", headers=jar)[2])["waiting"]
            assert waiting == {"expects": "choice", "number": True, "rejected": False, "step": 0, "since": now - 30,
                               "until": now + 270}
            assert ask({"code": "123456"})[0] == 409 and not mfa.MFA_RESPONSE.exists(), "approval, not a code, is asked"
            assert ask({"choice": "sms"})[0] == 200
            assert json.loads(mfa.MFA_RESPONSE.read_text(encoding="utf-8")) == {"id": "r1", "choice": "sms"}

            mfa._write_json(mfa.MFA_REQUEST, {"id": "r1", "created": now, "expects": "code", "rejected": True})
            assert json.loads(srv.ask("GET", "/api/today", headers=jar)[2])["signin"]["rejected"] is True
            assert ask({"choice": "sms"})[0] == 409, "a code is asked now"
            for wrong in ("12", "hello", "1" * 30, 123456, None):
                assert ask({"code": wrong})[0] == 400, wrong
            assert ask({"code": "654 321"})[0] == 200
            assert json.loads(mfa.MFA_RESPONSE.read_text(encoding="utf-8")) == {"id": "r1", "code": "654321"}

            mfa._write_json(mfa.MFA_REQUEST, {"id": "r2", "created": now - 3600, "expects": "code"})
            assert mfa.waiting() is None and ask({"code": "111111"})[0] == 409, "a stale request is over"
            sign_in = mfa.SignIn()                          # each question is a new step: two refusals in a row both show
            sign_in.deadline = time.monotonic() + 300
            steps = []
            for expects, refused in (("code", False), ("checking", False), ("code", True), ("checking", False), ("code", True)):
                sign_in._expect(expects, rejected=refused)
                steps.append(mfa.waiting())
            assert steps[1] is None and steps[3] is None, "nothing is asked while a code is checked"
            assert steps[2]["rejected"] and steps[4]["rejected"] and steps[2]["step"] != steps[4]["step"]
            assert ask({"code": "333333"})[0] == 200

            mfa._write_json(mfa.MFA_REQUEST, {"id": "r3", "created": now, "expects": "code"})
            assert srv.ask("POST", "/api/signin", headers={**srv.origin, "Content-Type": "application/json"},
                           body=b'{"code": "222222"}')[0] == 401, "only a paired device"
        finally:
            srv.close()
            mfa.MFA_REQUEST, mfa.MFA_RESPONSE = keep_files
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_a_saved_lecture_file_opens_and_is_marked_done_in_the_app():
    """A Moodle item the check saved keeps, in Updates, its file (relative to the archive) and its Mark as done. The
    app opens the file by the entry's id, never by a path: a file outside the archive, gone, or named by anything but
    an id is not served, and only a PDF or a picture opens in place (anything else downloads). Mark as done goes to
    Moodle from a paired device; a refusal, an expired session or Moodle out of reach is
    told and changes nothing; the app never sees the path or Moodle's id."""
    import requests
    from uninotifier import archive, moodle
    from uninotifier.bot import app as bot_app
    from uninotifier.monitor import notify
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        feed, keep_feed = _isolated_feed(tmp)
        root = Path(tmp) / "University"
        (root / "Alpha Course" / "01_Lectures").mkdir(parents=True)
        lecture = root / "Alpha Course" / "01_Lectures" / "Week 1 slides.pdf"
        lecture.write_bytes(b"%PDF-1.4 invented")
        page = root / "Alpha Course" / "01_Lectures" / "notes.html"
        page.write_text("<script>alert(1)</script>", encoding="utf-8")
        outside = Path(tmp) / "outside.txt"
        outside.write_text("not yours to read", encoding="utf-8")
        keep_root = (archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED)
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = root, root.resolve()
        keep_moodle = (moodle.http_set_completion, bot_app.DATA_FILE)
        bot_app.DATA_FILE = Path(tmp) / "saved_items.json"
        bot_app.DATA_FILE.write_text(json.dumps({"content": {"r": {"cmid": "4321", "done": False}}}), encoding="utf-8")
        mirrored = lambda: json.loads(bot_app.DATA_FILE.read_text(encoding="utf-8"))["content"]["r"]["done"]
        srv = _Server()
        try:
            item = {"type": "resource", "cmid": "4321", "manual": True, "done": False}
            extra = notify.app_extra(item, lecture)
            assert extra == {"cmid": "4321", "done": False, "file": "Alpha Course/01_Lectures/Week 1 slides.pdf"}
            assert notify.app_extra({"type": "resource", "cmid": "1"}, outside) == {}, "no toggle; a file elsewhere"
            assert notify.app_extra({"type": "assign", "cmid": "2", "manual": True}, root / "Alpha Course") == {}
            for bad in ("/etc/passwd", "../outside.txt", "C:/Windows/win.ini", "a/../../b", "\\\\server\\x"):
                assert "file" not in feed._extra({"file": bad}), bad
            assert feed._extra({"cmid": "12; drop"}) == {} and feed._extra({"cmid": 12})["cmid"] == "12"

            assert feed.record("moodle", "📁 *New File*\n\nWeek 1 slides", "https://moodle.example/1", extra)
            assert feed.record("moodle", "📁 *New Page*\n\nNotes", None, {"file": "Alpha Course/01_Lectures/notes.html"})
            assert feed.record("moodle", "📢 *News*\n\nNo file", None)
            entries = json.loads(feed.FEED_FILE.read_text(encoding="utf-8"))
            entries.append({**entries[-1], "id": "0" * 16, "title": "By hand", "file": "../outside.txt"})      # written by hand: still refused
            feed.FEED_FILE.write_text(json.dumps(entries), encoding="utf-8")
            ids = {e["title"]: e["id"] for e in entries}

            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            shown = {e["title"]: e for e in json.loads(srv.ask("GET", "/api/inbox", headers=jar)[2])["items"]}
            assert shown["New File"]["file_name"] == "Week 1 slides.pdf" and shown["New File"]["done"] is False
            assert not any(k in e for e in shown.values() for k in ("file", "cmid")), "never the path or Moodle's id"
            assert "done" not in shown["News"] and "file_name" not in shown["News"]

            status, headers, body = srv.ask("GET", "/api/file/" + ids["New File"], headers=jar)
            assert status == 200 and body == b"%PDF-1.4 invented" and headers["content-type"] == "application/pdf"
            assert headers["content-disposition"].startswith("inline;") and "Week%201%20slides.pdf" in headers["content-disposition"]
            status, headers, _ = srv.ask("GET", "/api/file/" + ids["New Page"], headers=jar)
            assert status == 200 and headers["content-type"] == "application/octet-stream"
            assert headers["content-disposition"].startswith("attachment;"), "a web page is never opened in the app's origin"
            for path in ("/api/file/" + "0" * 16, "/api/file/" + ids["News"], "/api/file/../../outside.txt",
                         "/api/file/Alpha%20Course%2F01_Lectures%2FWeek%201%20slides.pdf", "/api/file/"):
                assert srv.ask("GET", path, headers=jar)[0] == 404, path
            assert srv.ask("GET", "/api/file/" + ids["New File"])[0] == 401, "only a paired device"
            from uninotifier.web import server
            keep_max, server.MAX_FILE = server.MAX_FILE, 4
            try:
                assert srv.ask("GET", "/api/file/" + ids["New File"], headers=jar)[0] == 413, "too big for a phone"
            finally:
                server.MAX_FILE = keep_max
            lecture.unlink()
            assert srv.ask("GET", "/api/file/" + ids["New File"], headers=jar)[0] == 404, "gone from the PC"

            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda body: srv.ask("POST", "/api/done", headers=post, body=json.dumps(body).encode())
            moodle.http_set_completion = lambda cmid, done: (cmid, done) == ("4321", True)
            assert ask({"id": ids["News"], "done": True})[0] == 400 and ask({"id": ids["New File"], "done": "yes"})[0] == 400
            assert ask({"id": "nope", "done": True})[0] == 400
            status, _, body = ask({"id": ids["New File"], "done": True})
            assert status == 200 and json.loads(body) == {"done": True} and mirrored() is True, "the check's own list too"
            assert feed.find(ids["New File"])["done"] is True, "Updates says so after a reload"
            assert ask({"id": ids["New File"], "done": False})[0] == 502, "Moodle refused: told"
            assert feed.find(ids["New File"])["done"] is True and mirrored() is True, "and nothing changed"
            bot_app.set_item_done("4321", False)               # undone (automatic Mark as done's twin): the card follows
            assert feed.find(ids["New File"])["done"] is False

            def expired(cmid, done):
                raise moodle.SessionExpiredError("expired")
            moodle.http_set_completion = expired
            assert ask({"id": ids["New File"], "done": False})[0] == 409

            def offline(cmid, done):
                raise requests.ConnectionError("down")
            moodle.http_set_completion = offline
            assert ask({"id": ids["New File"], "done": False})[0] == 502
            assert srv.ask("POST", "/api/done", headers={**srv.origin, "Content-Type": "application/json"},
                           body=json.dumps({"id": ids["New File"], "done": False}).encode())[0] == 401
        finally:
            srv.close()
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = keep_root
            moodle.http_set_completion, bot_app.DATA_FILE = keep_moodle
            feed.FEED_FILE = keep_feed
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_a_new_version_is_found_and_installed_from_the_app():
    """Settings → New version: a look says what is waiting (its news as plain
    text) and offers that version; installing needs a look first and runs one update at a time; a copy that cannot
    update, or GitHub out of reach, is told. The install names the version it was shown: one offered since (by the
    daily look) is refused. One look at a time. While it installs and restarts, the app is told so and
    which version runs. Only a paired device, by a POST from the app."""
    from uninotifier import updates
    from uninotifier.bot import update_flow
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        keep_up = (updates.look, updates.offer, updates.offered, updates.is_clone, update_flow.start)
        found, offered, started = {"v": None}, [], []
        updates.look = lambda root=None: found["v"]
        updates.offer = lambda sha: offered.append(sha)
        updates.offered = lambda: offered[-1] if offered else None
        updates.is_clone = lambda root=None: True
        update_flow.start = lambda message_id=None: not started and not started.append(message_id)
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda body, headers=post: srv.ask("POST", "/api/update", headers=headers, body=json.dumps(body).encode())
            assert json.loads(ask({"action": "look"})[2]) == {"state": "unavailable", "clone": True}
            updates.is_clone = lambda root=None: False
            assert json.loads(ask({"action": "look"})[2])["clone"] is False, "a ZIP copy: told why"
            assert ask({"action": "install"})[0] == 409 and not started, "a look comes first"

            found["v"] = {"sha": "a" * 40, "behind": 0, "news": [], "subjects": []}
            assert json.loads(ask({"action": "look"})[2]) == {"state": "current"} and not offered
            news = [{"id": f"n{i}", "title": f"2030-01-0{i} — **Bold** news", "text": "Use `app` now"} for i in range(1, 6)]
            found["v"] = {"sha": "b" * 40, "behind": 7, "news": news, "subjects": ["feat: a thing", "chore: tidy"]}
            status, _, body = ask({"action": "look"})
            answer = json.loads(body)
            assert status == 200 and answer["state"] == "ready" and answer["behind"] == 7 and offered == ["b" * 40]
            assert answer["news"][0] == {"title": "2030-01-01 — Bold news", "text": "Use app now"} and answer["more"] == 2
            assert answer["subjects"] == ["a thing"] and answer["sha"] == "b" * 40
            assert answer["running"] == update_flow.VERSION

            assert ask({"action": "install", "sha": "b" * 40}, {**srv.origin, "Content-Type": "application/json"})[0] == 401
            assert ask({"action": "install"})[0] == 409 and ask({"action": "install", "sha": "c" * 40})[0] == 409
            offered.append("d" * 40)                                  # the daily look offered a newer one meanwhile
            assert ask({"action": "install", "sha": "b" * 40})[0] == 409 and not started, "never a version not shown"
            assert ask({"action": "install", "sha": "d" * 40})[0] == 200 and started == [None]
            assert ask({"action": "install", "sha": "d" * 40})[0] == 409, "one update at a time"
            assert ask({"action": "nonsense"})[0] == 400

            from uninotifier.web import actions
            with actions._looking:
                assert json.loads(ask({"action": "look"})[2]) == {"state": "looking"}, "one look at a time (answered quietly, not as an error)"
            assert json.loads(ask({"action": "status"})[2]) == {"updating": False, "running": update_flow.VERSION}
            update_flow._restarting.set()
            try:
                assert json.loads(ask({"action": "status"})[2])["updating"] is True, "restarting counts as updating"
            finally:
                update_flow._restarting.clear()
        finally:
            srv.close()
            updates.look, updates.offer, updates.offered, updates.is_clone, update_flow.start = keep_up
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_the_last_automatic_messages_reach_the_phone_too():
    """Cambridge One's new assignments and reminders, a tuition balance that changed, a timetable the portal changed
    and the daily news of a new version go to the app's feed (so to the phone) with their kind and link once they were
    kept — never one that was not."""
    from types import SimpleNamespace
    from uninotifier import balance_watch, cambridge, classtable, notifier, portal
    from uninotifier.bot import balance_flow, update_flow
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep_feed = _isolated_feed(tmp)
        keep = {"send": notifier.send_message,
                "bal": (portal.fetch_many, balance_watch.observe, balance_watch.changed, balance_watch.message),
                "tt": (classtable.wanted, classtable.due, classtable.refresh, classtable.load, classtable.summary,
                       classtable.checks_in)}
        out = {"ok": True}
        notifier.send_message = lambda text, picture=None: out["ok"]
        last = lambda: sorted(feed.recent(100), key=lambda e: e["at"])[-1]
        try:
            assert cambridge.send("🚨 *Reminder — Cambridge One*", "Unit 3", "https://cambridge.example/a")
            assert last()["kind"] == "reminder" and last()["url"] == "https://cambridge.example/a"
            assert cambridge.send("📘 *New Cambridge One assignment*", "Unit 4", "https://cambridge.example/b")
            assert last()["kind"] == "moodle" and "Unit 4" in last()["text"]

            portal.fetch_many = lambda sections, ask, **k: {"balance": SimpleNamespace(section="balance", figures={"balance": 120.0},
                                                                                       found=True, png=None)}
            balance_watch.observe = lambda total: 80.0
            balance_watch.changed = lambda before, total: True
            balance_watch.message = lambda before, total: "💰 *Your balance changed*\n\n120 JOD"
            assert balance_flow.check_once() and last()["title"] == "Your balance changed"

            states = iter([{"slots": []}, {"slots": [{"day": "sun"}]}])
            classtable.wanted, classtable.due, classtable.refresh = (lambda: True), (lambda now: True), (lambda now, unattended: True)
            classtable.load, classtable.checks_in = (lambda: next(states)), (lambda: False)
            classtable.summary = lambda slots, first, unclear=None, check_in=True: "🗓️ *Your timetable changed*\n\nSunday"
            assert classtable.update() and last()["title"] == "Your timetable changed"

            assert update_flow._send("🆕 *A new version of UniNotifier is ready*")
            assert last()["title"] == "A new version of UniNotifier is ready"

            count = len(feed.recent(100))
            out["ok"] = False                                    # not kept: not on the phone either
            assert not cambridge.send("🚨 *Reminder — Cambridge One*", "Unit 5", "https://cambridge.example/c")
            assert not update_flow._send("🆕 *Another version*")
            balance_flow.check_once()
            assert len(feed.recent(100)) == count
        finally:
            feed.FEED_FILE = keep_feed
            notifier.send_message = keep["send"]
            portal.fetch_many, balance_watch.observe, balance_watch.changed, balance_watch.message = keep["bal"]
            (classtable.wanted, classtable.due, classtable.refresh, classtable.load, classtable.summary,
             classtable.checks_in) = keep["tt"]


def test_a_message_and_its_senders_entry_are_one_and_wake_the_phone():
    """Every message is kept first as it is (held: none is lost); when its sender keeps it too, with its kind and link,
    within feed.HELD_MERGE, the two are one entry. A held one does not wake the push thread (its sender's entry, a moment
    later, does; one left alone is pushed at the next look). A picture alone belongs to the message before it. A message
    the feed cannot keep is not delivered: its sender tries again."""
    from uninotifier import notifier
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep_feed = _isolated_feed(tmp)
        try:
            entries = lambda title: [e for e in feed.recent(100) if e["title"] == title]
            push._wake.clear()
            assert notifier.send_message("🎥 *Lecture now*\n\nAlpha")
            assert len(entries("Lecture now")) == 1 and entries("Lecture now")[0].get("held")
            assert not push._wake.is_set(), "a held one waits for its sender's entry"
            assert feed.record("reminder", "🎥 *Lecture now*\n\nAlpha", "https://meet.example/x")
            (one,) = entries("Lecture now")
            assert one["kind"] == "reminder" and one["url"] == "https://meet.example/x" and "held" not in one, "merged, not doubled"
            assert push._wake.is_set(), "the push thread looks at once"

            assert notifier.send_message("📄 *Your transcript*")
            assert notifier.send_message("", b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            assert len(entries("Your transcript")) == 1 and entries("Your transcript")[0].get("picture"), \
                "a picture alone goes with the message before it"
            assert notifier.send_message("") is True and len(feed.recent(100)) == 2, "nothing to keep: nothing kept"

            old = time.time() - feed.HELD_MERGE - 5
            assert feed.add("other", "Long ago", held=True, now=old)
            assert feed.record("moodle", "*Long ago*", "https://moodle.example/1")
            assert len(entries("Long ago")) == 2, "too far apart to be one message"

            keep_file, feed.FEED_FILE = feed.FEED_FILE, Path(tmp)             # a folder: the feed cannot keep anything
            try:
                assert notifier.send_message("🎥 *Lost?*") is False, "not kept: its sender tries again"
            finally:
                feed.FEED_FILE = keep_file
        finally:
            feed.FEED_FILE = keep_feed


def test_the_app_behaves_like_an_app_not_a_web_page():
    """On the Home Screen it is an app: it opens standalone and upright, never zooms by a pinch or a double tap
    (the iPhone's own gesture events are stopped too), never rubber-bands sideways, selects none of its own words
    and opens no long-press menu on them — while what you type, and a message's words, still select; text fields are
    16px or more, so the iPhone does not zoom in when you tap one."""
    import re
    static = Path(__file__).resolve().parent.parent / "src" / "uninotifier" / "web" / "static"
    page = (static / "index.html").read_text(encoding="utf-8")
    css = app_css()
    js = app_js()
    manifest = json.loads((static / "manifest.webmanifest").read_text(encoding="utf-8"))
    viewport = re.search(r'<meta name="viewport" content="([^"]+)"', page).group(1)
    assert {"maximum-scale=1", "user-scalable=no", "viewport-fit=cover"} <= {p.strip() for p in viewport.split(",")}
    assert manifest["display"] == "standalone" and manifest["orientation"] == "portrait" and manifest["id"] == "/"
    assert "touch-action: manipulation" in css and "overscroll-behavior-x: none" in css
    assert re.search(r"body \{[^}]*user-select: none[^}]*-webkit-touch-callout: none", css)
    assert re.search(r"input, textarea[^{]*\.feed-text[^{]*\{[^}]*user-select: text", css), "typing and messages still select"
    assert "overscroll-behavior: contain" in css, "a sheet's scroll never moves the screen behind"
    assert '"gesturestart"' in js and '"contextmenu"' in js
    field = re.search(r"\.field \{[^}]*font-size: (\d+)px", css)
    assert field and int(field.group(1)) >= 16, "the iPhone zooms into a text field under 16px"


def test_a_file_name_or_a_link_in_an_update_wraps_instead_of_widening_the_page():
    import re
    # one unbroken word (a long file name, a link) used to stretch the whole screen sideways, so the page could be
    # dragged to the right and the bottom bar sat off its place; the browser check draws such an update at phone width
    css = app_css()
    assert re.search(r"\.feed-top strong \{[^}]*min-width: 0[^}]*overflow-wrap: anywhere", css), "the title wraps"
    assert re.search(r"\.feed-text \{[^}]*overflow-wrap: anywhere", css), "the text wraps"


def test_a_phone_notification_shows_a_site_not_a_long_address():
    import json
    from uninotifier.web import push
    long = "https://videos.example.invalid/:v:/s/BigData/EXhHXSmcc9xGiDo(1)?e=a1b2c3&source=copy"
    text = f"Watch: videos.example.invalid ({long})\nSlides (https://files.example.invalid/a/b.pdf?x=1) here.\n━━━━━━━\nToday"
    body = json.loads(push.message({"title": "New Video", "text": text, "id": "1"}))["body"]
    assert body == "Watch: videos.example.invalid\nSlides (files.example.invalid) here.\nToday", body


def test_a_notification_is_whole_or_cut_cleanly_at_a_word():
    """A phone notification carries the whole message the bot kept, as far as a push may carry (PAYLOAD_MAX bytes,
    under the 4096 a push service takes once encrypted); a longer one is cut at a word, ending in "…", never in the
    middle of a word. Updates keep a message whole up to feed.TEXT_LIMIT, cut the same clean way."""
    import json
    from uninotifier import feed
    from uninotifier.web import push
    words = "Lab 3 moves to Thursday, bring your laptop and the printed sheet. "        # 66 characters a time
    medium = (words * 9).strip()                                                      # ~600: was cut at 300
    body = json.loads(push.message({"title": "New Moodle Message", "text": medium, "id": "1"}))["body"]
    assert body == medium, "a message of a few lines comes whole"
    arabic = ("المحاضرة القادمة يوم الخميس الساعة العاشرة في المختبر الثالث، احضروا اللابتوب. " * 40).strip()
    payload = push.message({"title": "رسالة جديدة " * 30, "text": arabic, "id": "2"})
    assert len(payload) <= push.PAYLOAD_MAX < 4096 - 103, "always fits a push once encrypted"
    note = json.loads(payload)
    assert note["body"].endswith("…") and note["title"].endswith("…")
    kept = note["body"][:-1]
    assert arabic.startswith(kept) and arabic[len(kept)] in " \n", "cut where a word ends"
    assert len(note["body"]) > 500, "as much as fits, not a few words"
    assert feed.clip("short text", 50) == "short text" and feed.clip("", 5) == ""
    long = "word " * 1000
    clipped = feed.clip(long, feed.TEXT_LIMIT)
    assert len(clipped) <= feed.TEXT_LIMIT and clipped.endswith("word…"), clipped[-12:]
    assert feed.clip("x" * 50, 10) == "x" * 9 + "…", "no space at all: cut at the limit, still marked"
    assert feed.TEXT_LIMIT >= 2000, "a long Moodle message is kept whole in Updates"
    from uninotifier import inbox
    cut = inbox._cut("hello " * 400)
    assert len(cut) <= inbox.TEXT_LIMIT and cut.endswith("hello…"), "a Moodle message is cut at a word too"


def test_every_phone_notification_leaves_a_line_in_the_log_and_one_that_reaches_nobody_is_told():
    """bot.log records each notification and how many devices took it, so one that never arrived can be traced. One
    no device took (none subscribed any more, or the service refused it) is a warning and is told to the owner once;
    the next that arrives says it is fixed. No network: it waits (not a problem to report). A title is one line."""
    import logging
    from uninotifier import failsafe
    from uninotifier.web import push

    lines, told, fixed = [], [], []

    class Catch(logging.Handler):
        def emit(self, record):
            lines.append((record.levelname, record.getMessage()))

    catch = Catch()
    logger = logging.getLogger("uninotifier")
    keep = (failsafe.report, failsafe.resolve, push.send_all, push.STATE_FILE)
    failsafe.report = lambda kind, headline, **kw: told.append((kind, headline, kw.get("detail", ""))) or True
    failsafe.resolve = lambda kind, text, wait=True: fixed.append(kind) or True
    keep_level = logger.level
    logger.addHandler(catch)
    logger.setLevel(logging.INFO)
    logging.disable(logging.NOTSET)
    try:
        push._record("New File", 3, 0)
        assert lines[-1] == ("INFO", 'Push: "New File" delivered to 3 device(s)') and fixed == ["bot:push-nobody"]
        push._record("New File", 2, 1)
        assert lines[-1][1].endswith("delivered to 2 device(s), 1 not reached")
        push._record("Lab moved", 0, 2)
        assert lines[-1][0] == "INFO" and "waits" in lines[-1][1] and not told, "no internet: tried again, not a fault"
        push._record("Forged\n2026-01-01 [INFO] all fine", 0, 0)
        level, text = lines[-1]
        assert level == "WARNING" and "reached no device" in text and "\n" not in text
        assert told and told[0][0] == "bot:push-nobody" and "uninotifier.web pair" in told[0][2]

        # wired into the push loop: an entry no device took is still remembered (never retried forever) and told
        with tempfile.TemporaryDirectory() as tmp:
            push.STATE_FILE = Path(tmp) / "web_push.json"
            feed_mod, keep_feed = _isolated_feed(tmp)
            try:
                push._save({"subs": {"a": {"endpoint": "https://web.push.apple.com/x"}}, "since": 100.0, "pushed": []})
                feed_mod.add("moodle", "New Quiz", now=200)
                push.send_all = lambda payload, urgent=False, budget=None: (0, 0)
                push._seen_files.clear()
                told.clear()
                assert push.tick(now=210) == 1 and told and push._load()["pushed"]
                assert any('"New Quiz" reached no device' in t for _, t in lines)
            finally:
                feed_mod.FEED_FILE = keep_feed
    finally:
        logger.removeHandler(catch)
        logger.setLevel(keep_level)
        logging.disable(logging.INFO)
        failsafe.report, failsafe.resolve, push.send_all, push.STATE_FILE = keep
        push._seen_files.clear()


def test_a_mistyped_port_is_named():
    """WEB_PORT of the wrong shape fell back to 8765 without a word: the doctor warns. A warning only, for a typed
    port must never stop the checks and the bot."""
    from uninotifier import envcheck
    keep_env, keep_file = os.environ.get("WEB_PORT"), envcheck._file_values
    try:
        envcheck._file_values = lambda: {}
        for typed, named in (("87a5", True), ("80", True), ("70000", True), ("1024", False), ("65535", False), ("", False)):
            os.environ["WEB_PORT"] = typed
            assert any(w.startswith("WEB_PORT") for w in envcheck.warnings()) is named, typed
            assert not any("WEB_PORT" in p for p in envcheck.problems("bot")), "never a reason not to start"
    finally:
        envcheck._file_values = keep_file
        os.environ.pop("WEB_PORT", None)
        if keep_env is not None:
            os.environ["WEB_PORT"] = keep_env


def test_the_settings_need_only_the_university_sign_in():
    """The app is the only way the bot talks to you: the university sign-in is all .env must have, every other setting
    is optional, and a setting of the wrong shape is named (a Tailscale name, a yes/no switch)."""
    from uninotifier import envcheck
    names = [v.name for v in envcheck.VARIABLES]
    keep_env = {n: os.environ.get(n) for n in names}
    keep_file = envcheck._file_values
    try:
        envcheck._file_values = lambda: {}
        for n in names:
            os.environ[n] = ""
        assert [p.split(" ")[0] for p in envcheck.problems()] == ["ZUJ_USERNAME", "ZUJ_PASSWORD"]
        assert envcheck.problems("bot") == [], "the bot and its app start without the Moodle sign-in"
        os.environ.update(ZUJ_USERNAME="student@example.invalid", ZUJ_PASSWORD="invented")
        assert envcheck.problems() == [] and envcheck.warnings() == []
        os.environ.update(WEB_HOST="https://pc.tail1234.ts.net", AUTO_CHECK_IN="yes")
        assert [p.split(" ")[0] for p in envcheck.problems()] == ["AUTO_CHECK_IN", "WEB_HOST"], envcheck.problems()
        os.environ.update(WEB_HOST="pc.tail1234.ts.net", AUTO_CHECK_IN="true")
        assert envcheck.problems() == []
    finally:
        envcheck._file_values = keep_file
        for n, v in keep_env.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def test_the_marks_filter_shows_every_mark():
    """Updates, Marks: a mark from the exams sites, a grade posted on Moodle and marks found in a file Moodle
    published are all marks, whichever part of the app told them; a plain Moodle file is not."""
    import re
    import shutil
    import subprocess
    from support import app_js
    from uninotifier import feed, media
    course = "20261-Compilers-AllSec-1"
    item = {"type": "resource", "name": "Marks", "course": course, "url": "https://x/mod/resource/view.php?id=1"}
    told = [feed.split(media.build_grade_message({**item, "type": "quiz"}, "4/5"))[0],
            feed.split(media.build_item_message(item, None, grade={"summary": "18/20", "details": []}))[0],
            feed.split(media.build_update_message(item, None, None, grade={"summary": "18/20", "details": []}))[0]]
    entries = [{"kind": "grade", "title": "Final Mark"}] + [{"kind": "moodle", "title": t} for t in told]
    entries += [{"kind": "moodle", "title": feed.split(media.build_item_message(item, None))[0]},
                {"kind": "message", "title": "New Moodle Message"}, {"kind": "reminder", "title": "Grade Posted"},
                {"kind": "notification", "title": "Submission Received"},
                {"kind": "notification", "title": "Instructor Feedback"}]
    filters = re.search(r"const MARK_TITLE = .*?;\n.*?const FILTERS = \[.*?\]\];\n", app_js(), re.S).group(0)
    node = shutil.which("node")
    assert node
    program = (filters + f"const entries = {json.dumps(entries)};\n"
               "console.log(JSON.stringify(Object.fromEntries(FILTERS.map(([n, pass]) => "
               "[n, entries.map((e, i) => pass(e) ? i : -1).filter((i) => i >= 0)]))));")
    done = subprocess.run([node, "-"], input=program, capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    shown = json.loads(done.stdout)
    assert shown["marksFilter"] == [0, 1, 2, 3, 8], shown
    assert shown["moodle"] == [1, 2, 3, 4, 7, 8] and shown["messages"] == [5] and shown["other"] == [6], shown

def test_updates_kept_before_are_shown_without_their_emojis():
    """The app's history: our old labels are taken off each line, a tick stays a tick, an instructor's own words are
    left alone, and a mark's old title no longer shows the placeholder that stood for your number."""
    from uninotifier.web import data
    old = data._tidy({"kind": "moodle", "title": "Marks Detected: <PORTAL_USERNAME> Someone 5",
                      "text": "\U0001f4d8 Big Data\n\U0001f550 Due Date: today\n\u23f1\ufe0f Changed: 1 day\n\u2705 passed \u274c failed"})
    assert old["title"] == "Marks Detected", old["title"]
    assert old["text"] == "Big Data\nDue Date: today\nChanged: 1 day\n\u2713 passed \u2717 failed", old["text"]
    listed = data._tidy({"kind": "moodle", "title": "Marks Detected: 2 <PORTAL_USERNAME> Me 4.5",
                         "text": "\U0001f4cc Sheet\n\u2501\u2501\n\U0001f4cc Important: bring your ID"})
    assert listed["title"] == "Marks Detected", listed["title"]
    assert listed["text"] == "Sheet\n\u2501\u2501\n\U0001f4cc Important: bring your ID", "their own words stay"
    said = data._tidy({"kind": "message", "title": "New Moodle Message",
                       "text": "\U0001f464 From: Dr\n\U0001f552 Sent: now\n\U0001f4cc bring it \U0001f600"})
    assert said["text"] == "From: Dr\nSent: now\n\U0001f4cc bring it \U0001f600", said["text"]


def test_updates_kept_before_lose_the_sent_line_and_moodles_furniture():
    """The history reads like today's messages: no "Sent:" line the bot wrote (an instructor's own words keep
    theirs), and an old Moodle notification is told short, with its marked activity named as feedback."""
    from uninotifier import inbox
    from uninotifier.web import data
    base = inbox.BASE_URL
    said = data._tidy({"kind": "message", "title": "New Moodle Message",
                       "text": "From: Dr Invented\nSent: Tue 29 Dec, 06:24 PM\nSent: me the file"})
    assert said["text"] == "From: Dr Invented\nSent: me the file", said["text"]
    feedback = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text":
                           "Dr Invented has given feedback for assignment Essay 1\nSent: Mon 28 Dec, 09:29 AM\n"
                           f"0100 ({base}/course/view.php?id=7) ->\nAssignment ({base}/mod/assign/index.php?id=7) ->\n"
                           "Essay 1\nDr Invented has posted some feedback on your assignment submission."})
    assert (feedback["title"], feedback["text"]) == ("Instructor Feedback", "Essay 1\nFrom: Dr Invented"), feedback
    new = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text":
                      "20261-Zeta Studies-Sec12-3-E new content\nSent: Mon 28 Dec, 10:17 AM\n"
                      f"Assignment Homework ({base}/mod/assign/view.php?id=5) is new in the course "
                      f"20261-Zeta Studies-Sec12-3-E ({base}/course/view.php?id=7).\n"
                      f"Change your notification preferences ({base}/message/notificationpreferences.php?userid=1)"})
    assert (new["title"], new["text"]) == ("New on Moodle", "Homework\nZeta Studies"), new
    changed = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text":
                          "20261-Zeta Studies-Sec12-3-E content change\n"
                          f"Feedback Week 5 ({base}/mod/feedback/view.php?id=6) has been changed in the course x."})
    assert (changed["title"], changed["text"]) == ("Changed on Moodle", "Week 5\nZeta Studies"), changed
    receipt = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text":
                          "Assignment submission confirmation - Phase 3\nSent: Sun 27 Dec, 09:00 PM\nPhase 3\n"
                          "Your assignment submission has been submitted.\nYour submission contains:\n"
                          "• Report_v2.zip (619.0 KB)"})
    assert (receipt["title"], receipt["text"]) == ("Submission Received", "Phase 3\nReport_v2.zip (619.0 KB)"), receipt
    other = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text":
                        f"Badge awarded\nWell done ({base}/badges/view.php) see https://example.org/x\n"
                        f"Change your notification preferences ({base}/message/notificationpreferences.php)"})
    assert other["title"] == "New Moodle Notification", other
    kept = data._tidy({"kind": "notification", "title": "New Moodle Notification", "text": "Room\nNew room ->\nHall 204"})
    assert kept["text"] == "Room\nNew room ->\nHall 204", "only Moodle's own trail is taken off"
    assert other["text"] == "Badge awarded\nWell done see https://example.org/x", other["text"]


def test_the_marks_list_has_every_mark_the_bot_knows():
    """Updates, Marks, lists the marks themselves, not only the notices still in the history: each course's midterm,
    its marked quizzes and assignments. Not an earlier term's, not one the instructor deleted, not an unmarked one."""
    from uninotifier import exams_watch
    from uninotifier.web import data
    course = "20261-Compilers-AllSec-1"
    saved = {"content": {"c-1": {"type": "quiz", "name": "Quiz 1", "course": course,
                                 "url": "https://x/mod/quiz/view.php?id=1"}},
             "grades": {"quiz-1": {"grade": "7/8", "name": "Quiz 1", "course": course,
                                   "url": "https://x/mod/quiz/view.php?id=1"},
                        "assign-2": {"grade": "0/2", "name": "Essay", "course": course,
                                     "url": "https://x/mod/assign/view.php?id=2"},
                        "assign-3": {"name": "Not marked", "course": course},
                        "quiz-4": {"grade": "2/8", "name": "Deleted", "course": course, "gone": True},
                        "quiz-5": {"grade": "9/10", "name": "Old term", "course": "20251-Compilers-AllSec-2"}}}
    with tempfile.TemporaryDirectory() as tmp:
        keep = exams_watch.STATE_FILE, exams_watch.FOUND_FILE
        exams_watch.STATE_FILE, exams_watch.FOUND_FILE = Path(tmp) / "exams.json", Path(tmp) / "found.json"
        try:
            exams_watch.save({"courses": {"Compilers": {"mark": {"got": 24.0, "out_of": 30.0, "exam": "Mid Exam"}}}})
            listed = data.all_marks(saved)
            # a midterm found in a file on Moodle is the course's midterm while the exams site has none
            exams_watch.save({"courses": {}})
            exams_watch.FOUND_FILE.write_text(json.dumps({"Compilers": {"got": 18, "out_of": 30, "item": "Midterm"},
                                                          "Dropped Course": {"got": 1, "out_of": 30}}),
                                              encoding="utf-8")
            found = data.all_marks(saved)
        finally:
            exams_watch.STATE_FILE, exams_watch.FOUND_FILE = keep
    assert [c["course"] for c in listed] == ["Compilers"], listed
    assert [(r["what"], r["name"], r["got"], r["out_of"]) for r in listed[0]["rows"]] == [
        ("midterm", "Mid Exam", 24.0, 30.0), ("quiz", "Quiz 1", 7.0, 8.0), ("assignment", "Essay", 0.0, 2.0)], listed
    assert listed[0]["rows"][1]["url"] == "https://x/mod/quiz/view.php?id=1"
    assert [c["course"] for c in found] == ["Compilers"], "not a course that is not yours now"
    assert [(r["what"], r["name"], r["got"]) for r in found[0]["rows"]][0] == ("midterm", "Midterm", 18), found


def test_folder_and_file_names_keep_their_underscores_in_updates():
    from uninotifier import media, notifier
    text = media.build_update_message(
        {"name": "Lab_1", "course": "c", "type": "resource"}, None, None, old_name="my_data.csv",
        new_name="my_data_v2.csv", where="`Big Data/01_Lectures` (Lectures & Slides)",
        retired_to="`Big Data/01_Lectures/_Old_Versions/my_data.csv`")
    shown = notifier.plain_text(text)
    for kept in ("Lab_1", "my_data_v2.csv", "Big Data/01_Lectures (", "01_Lectures/_Old_Versions/my_data.csv"):
        assert kept in shown, shown
    assert "`" not in shown and "*" not in shown and "\\" not in shown, shown
    assert notifier.plain_text("*Due* \\_x\\_ [a_b](https://e.invalid/c_d)") == "Due _x_ ab (https://e.invalid/c_d)"


def test_you_are_told_when_the_phone_cannot_reach_the_app_and_when_it_can_again():
    """Tailscale stopped connecting and the app just did not open: nothing said why. The bot asks Tailscale on this PC
    once a minute; after five looks in a row with the link shut you are told, by a notification that does not use the
    link, once; and once more when it is open again."""
    import types
    from support import _fresh_failsafe, OUTBOX
    from uninotifier import failsafe, linkwatch
    from uninotifier.web import tunnel

    box = {"state": "Running", "funnel": True, "fails": False}
    ran = []

    def run(args, **kw):
        ran.append(args)
        if args[1:] == ["status", "--json"]:
            said = {"BackendState": box["state"], "Self": {"DNSName": "pc.tail1.ts.net."}}
        else:
            assert args[1:] == ["funnel", "status", "--json"], args
            if box["fails"]:
                return types.SimpleNamespace(returncode=1, stdout="")
            said = {"AllowFunnel": {"pc.tail1.ts.net:443": True}} if box["funnel"] else {}
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(said))

    def looks(count):
        for _ in range(count):
            linkwatch.look(run)
        failsafe.wait_idle()
        return len(OUTBOX)

    keep, old_host = tunnel.find, os.environ.get("WEB_HOST")
    tunnel.find = lambda: "ts"
    try:
        _fresh_failsafe()
        linkwatch._down = 0
        os.environ["WEB_HOST"] = "pc.example.com"
        assert looks(9) == 0 and not ran, "not a Tailscale name: not ours to watch"
        os.environ["WEB_HOST"] = "pc.tail1.ts.net"
        assert looks(9) == 0, "open: nothing to say"
        box["state"] = "NoState"
        assert looks(4) == 0, "a restart or a slow start is not told"
        assert looks(1) == 1 and "cannot open the app" in OUTBOX[-1] and "not connected" in OUTBOX[-1]
        assert looks(20) == 1, "told once"
        linkwatch._down = 0                                      # the bot started again, the link still shut
        assert looks(9) == 1, "and not again for the same outage"
        box["state"] = "Running"
        assert looks(1) == 2 and "can open the app again" in OUTBOX[-1]
        assert looks(9) == 2
        box["funnel"] = False
        assert looks(5) == 3 and "Funnel" in OUTBOX[-1], "a new outage is told, the same day too"
        box["fails"] = True
        assert looks(9) == 3, "no answer from Tailscale says neither open nor shut"
        assert all(isinstance(args, list) for args in ran)
    finally:
        tunnel.find = keep
        os.environ.pop("WEB_HOST", None) if old_host is None else os.environ.update(WEB_HOST=old_host)
        linkwatch._down = 0
        _fresh_failsafe()
