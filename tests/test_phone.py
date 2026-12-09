"""The phone: Web Push (encrypted, signed, only to push services), quiet hours, subscribing through the server, your
devices (named, signed out with their notifications), and everything the chat is told reaching the phone too."""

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
        os.environ.update(WEB_APP="true", WEB_HOST="app.example.invalid")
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
            assert push.tick(now=since + 30) == 2 and [s[0] for s in sent] == [apple, apple]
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
            for name in ("WEB_APP", "WEB_HOST"):
                os.environ.pop(name, None)



def test_quiet_hours_hold_the_phone_notifications():
    """Quiet hours (off until switched on): inside them only a reminder is pushed; the rest waits and comes as ONE
    notification when they end (a single one as itself, even after an hour); the window crosses midnight; bad times
    are refused; the setting is changed only through a paired device."""
    import requests
    from cryptography.hazmat.primitives.asymmetric import ec
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        keep = (push.KEY_FILE, push.STATE_FILE, requests.post)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "web_push_key.pem", Path(tmp) / "web_push.json"
        feed_mod, keep_feed = _isolated_feed(tmp)
        os.environ.update(WEB_APP="true")
        sent = []
        requests.post = lambda url, data=None, timeout=None, headers=None, allow_redirects=True: sent.append(data) or type("R", (), {"status_code": 201})()
        auth, keep_auth = _isolated_auth(tmp)
        srv = None
        try:
            assert push.quiet() == {"on": False, "from": "23:00", "to": "07:00"}, "off until you switch it on"
            for bad in ((True, "23:00", "23:00"), (True, "24:00", "07:00"), (True, "7:00", "07:00"), ("yes", "23:00", "07:00"),
                        (True, None, "07:00"), (True, "23:00", "07:60")):
                assert push.set_quiet(*bad), bad
            assert push.set_quiet(True, "23:00", "07:00") == "" and push.quiet()["on"] is True

            at = lambda day, hhmm: datetime(2026, 12, day, *map(int, hhmm.split(":"))).timestamp()
            q = push.quiet()
            assert push.last_window(q, at(1, "23:30")) == (at(1, "23:00"), at(2, "07:00"), True)
            assert push.last_window(q, at(2, "06:59")) == (at(1, "23:00"), at(2, "07:00"), True), "across midnight"
            assert push.last_window(q, at(2, "08:00")) == (at(1, "23:00"), at(2, "07:00"), False)
            assert push.last_window(q, at(2, "22:00"))[2] is False
            assert push.last_window({"on": True, "from": "13:00", "to": "15:00"}, at(2, "14:00")) == (at(2, "13:00"), at(2, "15:00"), True)

            phone = ec.generate_private_key(ec.SECP256R1())
            keys = {"p256dh": push.b64(push.raw_public(phone)), "auth": push.b64(os.urandom(16))}
            assert push.subscribe("https://web.push.apple.com/q", keys, now=at(1, "22:00")) == ""
            push._seen_files.clear()
            feed_mod.add("moodle", "New file", now=at(1, "23:10"))
            feed_mod.add("message", "A doctor's message", "Hello", now=at(2, "01:00"))
            feed_mod.add("reminder", "Your reminder", now=at(2, "02:00"))
            assert push.tick(now=at(2, "02:00") + 30) == 1 and len(sent) == 1, "inside: only the reminder"
            assert push.tick(now=at(2, "03:00")) == 0 and push._seen_files["retry"], "the rest waits, looked at again"
            sent.clear()
            assert push.tick(now=at(2, "07:00") + 10) == 2 and len(sent) == 1, "the end: what waited comes as one"
            assert push.tick(now=at(2, "07:01")) == 0 and len(sent) == 1, "once"
            summary = json.loads(push.summary([{"title": "A"}, {"title": "B"}]))
            assert summary["title"] == "2 updates while it was quiet" and summary["body"] == "A · B" and summary["url"] == "/#updates"

            sent.clear()
            feed_mod.add("moodle", "Alone in the night", now=at(2, "23:30"))
            assert push.tick(now=at(3, "06:00")) == 0
            assert push.tick(now=at(3, "07:05")) == 1 and len(sent) == 1, "a single one that waited goes as itself"

            sent.clear()
            assert push.set_quiet(False, "23:00", "07:00") == ""
            feed_mod.add("moodle", "Off again", now=at(4, "01:00"))
            assert push.tick(now=at(4, "01:00") + 5) == 1, "quiet hours off: at any hour"

            # only through a paired device, as JSON from the app's own origin; Settings shows them
            srv = _Server()
            body = json.dumps({"on": True, "from": "22:30", "to": "06:30"}).encode()
            assert srv.ask("POST", "/api/push/quiet", headers={**srv.origin, "Content-Type": "application/json"}, body=body)[0] == 401
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            status, _, answer = srv.ask("POST", "/api/push/quiet", headers={**jar, **srv.origin, "Content-Type": "application/json"}, body=body)
            assert status == 200 and json.loads(answer)["push"]["quiet"] == {"on": True, "from": "22:30", "to": "06:30"}
            status, _, answer = srv.ask("POST", "/api/push/quiet", headers={**jar, **srv.origin, "Content-Type": "application/json"},
                                        body=b'{"on": true, "from": "x", "to": "06:30"}')
            assert status == 400 and json.loads(answer)["error"] and push.quiet()["from"] == "22:30"
        finally:
            if srv:
                srv.close()
            push.KEY_FILE, push.STATE_FILE, requests.post = keep
            push._key_cache.clear()
            push._seen_files.clear()
            feed_mod.FEED_FILE = keep_feed
            os.environ.pop("WEB_APP", None)
            auth.STATE_FILE = keep_auth
            auth._cache.update(mtime=None, state=None)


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


def test_what_the_chat_is_told_reaches_the_phone_too():
    """Not only Moodle: a reminder, a lecture alert, a deadline from the check, a midterm or final mark, the attendance
    question, a check-in, the open-tasks summary, an alert that something broke and a Microsoft sign-in that waits
    all go to the app's feed (so to the phone) once they went out — never one that did not go out, never a silent
    one; an alert about the feed itself is not fed back into it (no loop). A Microsoft sign-in is pushed straight to the
    phone with its number, and neither it nor the number is written down. A sign-in and a reminder come through quiet
    hours."""
    from datetime import date
    from uninotifier import attendance, checkin, failsafe, feed, mfa, notifier, reminders
    from uninotifier.bot import attendance_flow, exams_flow, finals_flow
    from uninotifier.monitor import alerts
    from uninotifier.web import push
    from uninotifier import lectures, lecturelinks, exams
    with tempfile.TemporaryDirectory() as tmp:
        keep = {"feed": feed.FEED_FILE, "r": (reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR),
                "send": notifier.send_message, "png": notifier.send_png_file, "fs": (failsafe.send, failsafe._credentials),
                "att": (attendance.due, attendance.mark_asked, attendance.load, attendance_flow.chat.send_view),
                "shots": exams.screenshots, "entry": lecturelinks.entry, "bug": lectures.failsafe.bug,
                "mfa": (mfa.read_number, mfa.TelegramMFA._send_screen, mfa.TelegramMFA._check_remember)}
        feed.FEED_FILE = Path(tmp) / "web_feed.json"
        reminders.STATE_FILE, reminders.SOURCES_FILE = Path(tmp) / "r.json", Path(tmp) / "s.json"
        reminders.CLAIM_DIR = Path(tmp) / "sent"
        os.environ["WEB_APP"] = "true"
        out = {"ok": True}
        notifier.send_message = lambda *a, **k: out["ok"]
        notifier.send_png_file = lambda *a, **k: out["ok"]
        kinds = lambda: [(e["kind"], e["title"]) for e in sorted(feed.recent(100), key=lambda e: e["at"])]
        try:
            reminders.add("Buy the textbook", time.time() - 5, "Big Data", "https://x/post")
            assert reminders.send_due("t", "c") == 1 and kinds()[-1] == ("reminder", "Reminder")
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
            assert alerts.send_telegram("⏰ *Due in 1 hour*\n\nHW", "https://x/hw", kind="reminder")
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
            attendance_flow.chat.send_view = lambda *a, **k: None
            assert attendance_flow.tick() and kinds()[-1][0] == "other" and "Attendance" in kinds()[-1][1]

            before = len(feed.recent(100))
            assert checkin._send("t", "c", "✍️ *Checked in*\n\nAlpha", [], None, {"course": "Alpha"})
            assert checkin._send("t", "c", "✍️ *Ready*", [], None, {"course": "Alpha"}, silent=True)
            assert len(feed.recent(100)) == before + 1 and kinds()[-1] == ("other", "Checked in"), "a silent one stays silent"
            assert checkin._send("t", "c", "⚠️ *Check In by hand*", [[{"text": "Open", "url": "https://moodle.example/att"}]],
                                 b"\x89PNG", {"course": "Alpha"})
            assert feed.recent(1)[0]["url"] == "https://moodle.example/att", "the push opens where to check in"
            before += 1

            out["ok"] = False                                     # not sent: not in the app either
            assert not alerts.send_telegram("⚠️ *Lost*") and not exams_flow._notify(item, {"courses": {}}, ("209900001", "pw"))
            assert len(feed.recent(100)) == before + 1
            out["ok"] = True

            failsafe.send = lambda token, chat, text: True
            failsafe._credentials = lambda: ("t", "c")
            assert failsafe.report("test:app-feed", "Something broke") and "UniNotifier needs attention" in kinds()[-1][1]
            count = len(feed.recent(100))
            assert failsafe.report("feed:unreadable:x", "The Inbox stopped") and len(feed.recent(100)) == count, "no loop"
            assert failsafe.report("bot:push:x", "Phone notifications are failing") and len(feed.recent(100)) == count

            from uninotifier import tasks
            keep_tasks = (tasks.digest, tasks.open_tasks)
            tasks.digest = lambda found, now: ("📋 *Open tasks*\n\nHW", [])
            tasks.open_tasks = lambda state, now=None: []
            try:
                assert tasks.send_digest("t", "c", {}, datetime(2031, 1, 6, 12, 0))
            finally:
                tasks.digest, tasks.open_tasks = keep_tasks
            assert kinds()[-1] == ("other", "Open tasks"), "a summary: quiet hours hold it"

            mfa.read_number = lambda page: "47"
            mfa.TelegramMFA._send_screen = lambda self, page, caption, rows: None
            mfa.TelegramMFA._check_remember = lambda self, page: None
            keep_files = (mfa.MFA_REQUEST, mfa.MFA_RESPONSE)
            mfa.MFA_REQUEST, mfa.MFA_RESPONSE = Path(tmp) / "req.json", Path(tmp) / "resp.json"
            keep_push = (push.send_all, push.devices)
            pushed = []
            push.send_all = lambda payload, urgent=False, budget=None: pushed.append((json.loads(payload), urgent)) or (1, 0)
            push.devices = lambda: 1
            sign_in = mfa.TelegramMFA("t", "c")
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
            assert {"reminder", "signin"} <= set(push.QUIET_BYPASS) and {"reminder", "signin", "grade"} <= set(push.URGENT)
        finally:
            del os.environ["WEB_APP"]
            feed.FEED_FILE = keep["feed"]
            reminders.STATE_FILE, reminders.SOURCES_FILE, reminders.CLAIM_DIR = keep["r"]
            notifier.send_message, notifier.send_png_file = keep["send"], keep["png"]
            failsafe.send, failsafe._credentials = keep["fs"][0], keep["fs"][1]
            attendance.due, attendance.mark_asked, attendance.load, attendance_flow.chat.send_view = keep["att"]
            exams.screenshots, lecturelinks.entry, lectures.failsafe.bug = keep["shots"], keep["entry"], keep["bug"]
            mfa.read_number, mfa.TelegramMFA._send_screen, mfa.TelegramMFA._check_remember = keep["mfa"]


def test_a_microsoft_sign_in_is_answered_in_the_app():
    """While the monitor waits for a Microsoft sign-in, the app shows what it needs (approve, a number to type, or a
    code; never the number itself) and takes the answer the chat takes: "text me a code instead", then the code,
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
            sign_in = mfa.TelegramMFA("t", "c")             # each question is a new step: two refusals in a row both show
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
    Moodle as the chat's button does, from a paired device; a refusal, an expired session or Moodle out of reach is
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
        keep_moodle = (moodle.http_set_completion, bot_app.chat.DATA_FILE)
        bot_app.chat.DATA_FILE = Path(tmp) / "saved_items.json"
        bot_app.chat.DATA_FILE.write_text(json.dumps({"content": {"r": {"cmid": "4321", "done": False}}}), encoding="utf-8")
        mirrored = lambda: json.loads(bot_app.chat.DATA_FILE.read_text(encoding="utf-8"))["content"]["r"]["done"]
        os.environ["WEB_APP"] = "true"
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
            assert status == 200 and json.loads(body) == {"done": True} and mirrored() is True, "the chat's lists too"
            assert feed.find(ids["New File"])["done"] is True, "Updates says so after a reload"
            assert ask({"id": ids["New File"], "done": False})[0] == 502, "Moodle refused: told"
            assert feed.find(ids["New File"])["done"] is True and mirrored() is True, "and nothing changed"
            bot_app.set_item_done("4321", False)               # the chat's own button: the app's card follows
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
            del os.environ["WEB_APP"]
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = keep_root
            moodle.http_set_completion, bot_app.chat.DATA_FILE = keep_moodle
            feed.FEED_FILE = keep_feed
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


def test_a_new_version_is_found_and_installed_from_the_app():
    """Settings → New version does what /update and ⬇️ Update Now do: a look says what is waiting (its news as plain
    text) and offers that version; installing needs a look first and runs one update at a time; a copy that cannot
    update, or GitHub out of reach, is told. The install names the version it was shown: one offered since (by the
    daily look or the chat) is refused. One look at a time. While it installs and restarts, the app is told so and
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
    and the daily news of a new version go to the app's feed (so to the phone) once they went out — never one that
    did not go out."""
    from types import SimpleNamespace
    from uninotifier import balance_watch, cambridge, classtable, notifier, portal
    from uninotifier.bot import balance_flow, update_flow
    with tempfile.TemporaryDirectory() as tmp:
        feed, keep_feed = _isolated_feed(tmp)
        keep = {"send": (notifier.send_message, notifier.send_long_message, notifier.send_png_file),
                "bal": (portal.fetch_many, balance_watch.observe, balance_watch.changed, balance_watch.message),
                "tt": (classtable.wanted, classtable.due, classtable.refresh, classtable.load, classtable.summary,
                       classtable.checks_in, classtable.send_picture),
                "view": update_flow.chat.send_view}
        os.environ["WEB_APP"] = "true"
        out = {"ok": True}
        notifier.send_message = notifier.send_long_message = lambda *a, **k: out["ok"]
        notifier.send_png_file = lambda *a, **k: False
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
            classtable.send_picture = lambda token, chat_id: False
            assert classtable.update("t", "c") and last()["title"] == "Your timetable changed"

            update_flow.chat.send_view = lambda text, rows: 7
            assert update_flow._send("🆕 *A new version of UniNotifier is ready*", [])
            assert last()["title"] == "A new version of UniNotifier is ready"

            count = len(feed.recent(100))
            out["ok"] = False                                    # not sent: not on the phone either
            update_flow.chat.send_view = lambda text, rows: None
            assert not cambridge.send("🚨 *Reminder — Cambridge One*", "Unit 5", "https://cambridge.example/c")
            assert not update_flow._send("🆕 *Another version*", [])
            balance_flow.check_once()
            assert len(feed.recent(100)) == count
        finally:
            del os.environ["WEB_APP"]
            feed.FEED_FILE = keep_feed
            notifier.send_message, notifier.send_long_message, notifier.send_png_file = keep["send"]
            portal.fetch_many, balance_watch.observe, balance_watch.changed, balance_watch.message = keep["bal"]
            (classtable.wanted, classtable.due, classtable.refresh, classtable.load, classtable.summary,
             classtable.checks_in, classtable.send_picture) = keep["tt"]
            update_flow.chat.send_view = keep["view"]


def test_slack_can_be_paused_for_the_phone_and_still_answers():
    """Settings → Pause Slack notifications: the bot's own notifications (the scheduled check, its background clocks)
    are not sent to the chat and count as delivered — the app has them — while a reply to you, an edit and an error
    alert still go. Only with the web app on and a device that gets notifications; the switch is refused before one
    does. A feed entry wakes the push thread at once."""
    import threading
    from cryptography.hazmat.primitives.asymmetric import ec
    from uninotifier import failsafe, notifier, slack, slackbot, telegram
    from uninotifier.web import push
    with tempfile.TemporaryDirectory() as tmp:
        auth, keep = _isolated_auth(tmp)
        feed, keep_feed = _isolated_feed(tmp)
        keep_push = (push.KEY_FILE, push.STATE_FILE)
        push.KEY_FILE, push.STATE_FILE = Path(tmp) / "key.pem", Path(tmp) / "push.json"
        keep_out = (telegram.request, slack.active, slackbot.interactive)
        went = []
        telegram.request = lambda token, method, **k: went.append(method) or type(
            "R", (), {"ok": True, "status_code": 200, "json": lambda self: {"ok": True, "result": {"message_id": 1}}})()
        slack.active = slackbot.interactive = lambda: False
        os.environ["WEB_APP"] = "true"
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            post = {**jar, **srv.origin, "Content-Type": "application/json"}
            ask = lambda on: srv.ask("POST", "/api/push/chat", headers=post, body=json.dumps({"on": on}).encode())
            assert ask(True)[0] == 400 and not push.chat_paused(), "no device gets notifications yet: refused"
            keys = {"p256dh": push.b64(push.raw_public(ec.generate_private_key(ec.SECP256R1()))), "auth": push.b64(os.urandom(16))}
            assert push.subscribe("https://web.push.apple.com/x", keys) == ""
            assert ask("yes")[0] == 400
            status, _, body = ask(True)
            assert status == 200 and json.loads(body)["push"]["chat_paused"] is True and push.chat_paused()

            def in_thread(name, job):
                out = []
                worker = threading.Thread(target=lambda: out.append(job()), name=name)
                worker.start()
                worker.join(5)
                return out[0]

            went.clear()
            assert in_thread("lectures", lambda: notifier.send_message("t", "c", "🎥 Lecture now")) and went == []
            assert in_thread("attendance", lambda: notifier.call_api("t", "sendMessage", {"text": "x"})) == {}
            assert in_thread("cambridge", lambda: notifier.upload("t", "sendPhoto", {}, "photo", "a.png", b"x")) == {}
            assert went == [], "the bot's own notifications: the app only"
            entries = lambda title: [e for e in feed.recent(100) if e["title"] == title]
            assert len(entries("Lecture now")) == 1 and entries("Lecture now")[0].get("held"), "kept even if its sender keeps nothing"
            assert feed.record("reminder", "🎥 Lecture now", "https://meet.example/x")
            (one,) = entries("Lecture now")
            assert one["kind"] == "reminder" and one["url"] == "https://meet.example/x" and "held" not in one, "merged, not doubled"
            assert in_thread("finals", lambda: notifier.send_long_message("t", "c", "🏁 *Finals Watch*\n" + "line\n" * 2000))
            assert len(entries("Finals Watch")) == 1 and len(feed.recent(100)) <= 4, "a long message is one entry"
            assert in_thread("lectures", lambda: notifier.send_message("t", "c", "📝 *Description*\n\nThe file's words"))
            assert not entries("Description") and went == [], "a file's description belongs to its file"
            keep_file, feed.FEED_FILE = feed.FEED_FILE, Path(tmp)             # a folder: the feed cannot keep anything
            try:
                assert in_thread("lectures", lambda: notifier.send_message("t", "c", "🎥 Lost?")) and went == ["sendMessage"], \
                    "not kept for the app: it goes to the chat after all"
            finally:
                feed.FEED_FILE = keep_file
            went.clear()
            assert in_thread("lectures", lambda: notifier.call_api("t", "editMessageText", {"text": "x"})), "an edit goes"
            assert notifier.send_message("t", "c", "Your transcript") and went[-1] == "sendMessage", "a reply to you goes"
            with notifier.always():
                assert in_thread("probe", lambda: notifier.routine()) is True       # the flag is per thread
            notifier.ROUTINE_PROCESS = True
            try:
                went.clear()
                assert notifier.send_message("t", "c", "📁 New file") and went == [], "the scheduled check"
                with notifier.always():
                    assert notifier.send_message("t", "c", "⚠️ broke") and went == ["sendMessage"], "an alert still goes"
                keep_fs = (failsafe._credentials,)
                failsafe._credentials = lambda: ("t", "c")
                try:
                    assert failsafe.report("test:pause", "Something broke") and went[-1] == "sendMessage"
                finally:
                    failsafe._credentials = keep_fs[0]
                from uninotifier import mfa
                went.clear()
                before = len(feed.recent(100))
                mfa.TelegramMFA("t", "c")._say("🔐 Type 47 in Authenticator")
                assert went == ["sendMessage"] and len(feed.recent(100)) == before, \
                    "the sign-in stays in the chat: its number is never kept in the feed"
            finally:
                notifier.ROUTINE_PROCESS = False

            del os.environ["WEB_APP"]
            assert not push.chat_paused(), "the web app off: nothing is paused"
            os.environ["WEB_APP"] = "true"
            assert ask(False)[0] == 200 and not push.chat_paused()
            went.clear()
            assert in_thread("lectures", lambda: notifier.send_message("t", "c", "🎥 Lecture now")) and went == ["sendMessage"]

            push._wake.clear()
            assert feed.add("moodle", "New file") and push._wake.is_set(), "the push thread looks at once"
        finally:
            srv.close()
            os.environ.pop("WEB_APP", None)
            telegram.request, slack.active, slackbot.interactive = keep_out
            push.KEY_FILE, push.STATE_FILE = keep_push
            push._key_cache.clear()
            feed.FEED_FILE = keep_feed
            auth.STATE_FILE = keep
            auth._cache.update(mtime=None, state=None)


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


def test_a_notification_is_whole_or_cut_cleanly_at_a_word():
    """A phone notification carries the whole message the chat got, as far as a push may carry (PAYLOAD_MAX bytes,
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
            keep_app = os.environ.get("WEB_APP")
            os.environ["WEB_APP"] = "true"                       # the feed keeps entries only with the app on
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
                if keep_app is None:
                    os.environ.pop("WEB_APP", None)
                else:
                    os.environ["WEB_APP"] = keep_app
    finally:
        logger.removeHandler(catch)
        logger.setLevel(keep_level)
        logging.disable(logging.INFO)
        failsafe.report, failsafe.resolve, push.send_all, push.STATE_FILE = keep
        push._seen_files.clear()


def test_the_app_alone_needs_no_chat_and_keeps_every_message():
    """NOTIFY_VIA=app: no Slack or Telegram is needed (only the app, WEB_APP=true); every message, a reply or an alert
    too, is kept for the app and never goes to the network; an edit or a button's answer simply does nothing. An alert
    finds its way on Slack alone and on the app alone (it needed a Telegram token before, and was lost without one)."""
    import os
    from pathlib import Path
    from uninotifier import envcheck, failsafe, feed, notifier, telegram
    names = ("NOTIFY_VIA", "WEB_APP", "WEB_HOST", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SLACK_BOT_TOKEN", "SLACK_CHANNEL",
             "SLACK_USER", "ZUJ_USERNAME", "ZUJ_PASSWORD")
    keep_env = {n: os.environ.get(n) for n in names}
    keep_feed, keep_request = feed.FEED_FILE, telegram.request
    with tempfile.TemporaryDirectory() as tmp:
        try:
            for n in names:
                os.environ[n] = ""
            os.environ.update(NOTIFY_VIA="app", ZUJ_USERNAME="student@example.invalid", ZUJ_PASSWORD="invented")
            assert any("WEB_APP=true" in p for p in envcheck.problems()), "the app alone needs the app"
            os.environ["WEB_APP"] = "true"
            assert envcheck.app_only() and envcheck.problems() == [], envcheck.problems()
            assert (envcheck.bot_token(), envcheck.chat_id()) == ("0:app", "app") == failsafe.where()

            feed.FEED_FILE = Path(tmp) / "web_feed.json"
            called = []
            telegram.request = lambda *a, **k: called.append(a) or (_ for _ in ()).throw(AssertionError("network"))
            assert notifier.send_message("0:app", "app", "📢 *New Announcement*\n\nLab moves to Thursday.")
            with notifier.always():                       # an alert or a reply: kept too, there is no chat
                assert notifier.send_message("0:app", "app", "⚠️ *The bot isn't responding*\n\nDetails.")
            assert notifier.call_api("0:app", "editMessageText", {"text": "x"}) == {}
            assert notifier.call_api("0:app", "answerCallbackQuery", {}) == {}
            titles = [e["title"] for e in feed.recent(10)]
            assert "New Announcement" in titles and "The bot isn't responding" in titles and not called
            # the Microsoft sign-in's number is never kept in the feed (the app has its own push for it)
            from uninotifier import mfa
            with notifier.private():
                assert notifier.upload("0:app", "sendPhoto", {"caption": mfa.approval_text("47", "1 min")}, "photo",
                                       "sign-in.png", b"png") == {}
                assert notifier.send_message("0:app", "app", "🔐 *Microsoft Sign-in* enter this number: 47")
            assert not any("Sign-in" in f"{e.get('title')} {e.get('text')}" for e in feed.recent(20)), "the sign-in reached the feed"
            # a message the feed cannot keep is NOT delivered: its sender tries again (and still no network)
            keep_add = feed.add_message
            feed.add_message = lambda *a, **k: False
            try:
                assert notifier.send_message("0:app", "app", "📄 *New File*\n\nLecture 3") is False
                assert notifier.call_api("0:app", "sendMessage", {"text": "📄 *New File*\n\nLecture 4"}) is None
                assert notifier.call_api("0:app", "editMessageText", {"text": "x"}) == {}, "an edit has nothing to keep"
            finally:
                feed.add_message = keep_add
            assert not called

            # a WEB_APP / WEB_HOST of the wrong shape stops only the app alone; beside a chat it is a warning
            os.environ.update(WEB_APP="yes")
            assert any(p.startswith("WEB_APP") for p in envcheck.problems())
            os.environ.update(NOTIFY_VIA="slack", SLACK_BOT_TOKEN="xoxb-invented", SLACK_CHANNEL="D0INVENTED",
                              SLACK_USER="U0INVENTED", WEB_HOST="https://pc.tail1234.ts.net")
            assert not any(p.startswith(("WEB_APP", "WEB_HOST")) for p in envcheck.problems()), envcheck.problems()
            assert sum(w.startswith(("WEB_APP", "WEB_HOST")) for w in envcheck.warnings()) == 2, envcheck.warnings()
            os.environ.update(WEB_APP="", WEB_HOST="")
            assert failsafe.where() == ("0:slack", "U0INVENTED"), "Slack alone: alerts are not lost"
            from uninotifier import cambridge
            assert cambridge._credentials() == failsafe.where(), "Cambridge One's notices too"
        finally:
            feed.FEED_FILE, telegram.request = keep_feed, keep_request
            for n, v in keep_env.items():
                if v is None:
                    os.environ.pop(n, None)
                else:
                    os.environ[n] = v
