"""Your name and photo on the app's Me page: read from the Moodle page the bot already reads, the photo downloaded only
when its address changes, from Moodle's own site only, and only when it is a picture. Names and ids are invented."""

import tempfile
from pathlib import Path

from test_web import _Server, _isolated_auth, app_js

PNG = b"\x89PNG\r\n\x1a\n" + b"invented"
SITE = "https://elearning.zuj.edu.jo"


def _page(user_id=42, picture_of=42, src=f"{SITE}/pluginfile.php/99/user/icon/mb2nl/f1?rev=7", name="Sami &amp; Co Invented"):
    return (f'<div><a href="{SITE}/user/view.php?id=5&amp;course=1"><img src="{SITE}/pluginfile.php/1/user/icon/mb2nl/f1?rev=1"'
            f' class="userpicture" alt="A Teacher" title="A Teacher" /></a>'
            f'<a href="{SITE}/user/profile.php?id={picture_of}" class="d-inline-block"><img src="{src}" class="userpicture"'
            f' width="80" height="80" alt="{name}" title="{name}" /></a></div>')


class _Http:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get(self, url, timeout=30000, max_redirects=None):
        self.asked.append((url, max_redirects))
        status, body = self.answers.get(url, (404, b""))

        class R:
            ok = 200 <= status < 300

            def body(self):
                return body
        return R()


def _sandbox(tmp):
    from uninotifier import profile
    old = (profile.PROFILE_FILE, profile.PHOTO_FILE)
    profile.PROFILE_FILE, profile.PHOTO_FILE = Path(tmp) / "profile.json", Path(tmp) / "photo"
    return profile, old


def test_your_name_and_photo_come_only_from_a_picture_linked_to_your_own_profile():
    """The dashboard may show other people's pictures (a teacher's): only the one linked to your own profile counts,
    its name is unescaped, and an address off Moodle's site or not a user picture is never kept."""
    from uninotifier import profile
    found = profile.read(_page(), 42)
    assert found == {"name": "Sami & Co Invented", "picture": f"{SITE}/pluginfile.php/99/user/icon/mb2nl/f1?rev=7"}
    assert profile.read(_page(), 7) is None, "nobody else's picture is taken for yours"
    assert profile.read(_page(), None) is None and profile.read("", 42) is None
    assert profile.read(_page(src="https://elsewhere.example/pluginfile.php/99/user/icon/mb2nl/f1?rev=7"), 42)["picture"] is None
    assert profile.read(_page(src=f"{SITE}/theme/image.php/mb2nl/core/1/u/f1"), 42)["picture"] is None, "the default icon is not a photo"
    assert profile.read(_page(src="http://elearning.zuj.edu.jo/pluginfile.php/99/user/icon/mb2nl/f1"), 42)["picture"] is None
    assert len(profile.read(_page(name="x" * 500), 42)["name"]) == profile.MAX_NAME


def test_the_photo_is_downloaded_once_and_again_only_when_it_changes():
    """The large size first, the page's size when there is no large one; no redirects followed. The same address is not
    downloaded again; a new one is; something that is not a picture, or too big, is never kept; a removed one is
    removed."""
    with tempfile.TemporaryDirectory() as tmp:
        profile, old = _sandbox(tmp)
        try:
            small = f"{SITE}/pluginfile.php/99/user/icon/mb2nl/f1?rev=7"
            large = f"{SITE}/pluginfile.php/99/user/icon/mb2nl/f3?rev=7"
            http = _Http({small: (200, PNG)})
            profile.keep(http, {"name": "Sami Invented", "picture": small})
            assert [u for u, _ in http.asked] == [large, small] and all(r == 0 for _, r in http.asked)
            assert profile.PHOTO_FILE.read_bytes() == PNG
            assert profile.summary()["name"] == "Sami Invented" and profile.summary()["photo"] is True
            http.asked.clear()
            profile.keep(http, {"name": "Sami Invented", "picture": small})
            assert http.asked == [], "the same picture: not downloaded again"
            newer = small.replace("rev=7", "rev=8")
            http = _Http({newer.replace("/f1", "/f3"): (200, b"\xff\xd8\xff" + b"jpeg")})
            profile.keep(http, {"name": "Sami Invented", "picture": newer})
            assert profile.PHOTO_FILE.read_bytes().startswith(b"\xff\xd8\xff") and profile.kind(profile.PHOTO_FILE.read_bytes()) == "image/jpeg"
            worse = small.replace("rev=7", "rev=9")
            profile.keep(_Http({worse: (200, b"<html>login</html>")}), {"name": "Sami Invented", "picture": worse})
            assert profile.PHOTO_FILE.read_bytes().startswith(b"\xff\xd8\xff"), "a page instead of a picture is not kept"
            profile.keep(_Http({worse: (200, PNG + b"0" * profile.MAX_PHOTO)}), {"name": "Sami Invented", "picture": worse})
            assert profile.PHOTO_FILE.read_bytes().startswith(b"\xff\xd8\xff"), "too big: not kept"
            profile.keep(_Http({}), {"name": "Sami Invented", "picture": None})
            assert not profile.PHOTO_FILE.exists() and profile.summary()["photo"] is False, "taken away on Moodle: gone here too"
            profile.keep(_Http({}), None)
            assert profile.summary()["name"] == "Sami Invented", "a page that does not show it changes nothing"
        finally:
            profile.PROFILE_FILE, profile.PHOTO_FILE = old


def test_the_photo_is_served_to_a_paired_device_only_with_its_own_type():
    from uninotifier.web import data
    with tempfile.TemporaryDirectory() as tmp:
        profile, old = _sandbox(tmp)
        auth, keep = _isolated_auth(tmp)
        srv = _Server()
        try:
            jar = {"Cookie": srv.pair(auth.new_pairing())[1]["set-cookie"].split(";")[0]}
            assert srv.ask("GET", "/api/photo", headers=jar)[0] == 404, "no photo yet"
            profile.PHOTO_FILE.write_bytes(PNG)
            assert srv.ask("GET", "/api/photo")[0] == 401, "a stranger sees nothing"
            status, headers, body = srv.ask("GET", "/api/photo", headers=jar)
            assert status == 200 and headers["content-type"] == "image/png" and body == PNG
            profile.PHOTO_FILE.write_bytes(b"<svg onload=alert(1)>")
            assert srv.ask("GET", "/api/photo", headers=jar)[0] == 404, "never served as anything but a picture"
            assert data._me() == profile.summary()
        finally:
            srv.close()
            auth.STATE_FILE = keep
            profile.PROFILE_FILE, profile.PHOTO_FILE = old


def test_me_shows_your_name_and_photo_and_the_gpa_in_two_lines_and_a_postponed_term_says_so():
    from uninotifier.web import data
    js = app_js()
    me = js[js.index("function viewMe("):js.index("function initials(")]
    assert "avatar(me, 64)" in me and "head, who, stats" in me
    avatar = app_js()[app_js().index("function avatar("):][:400]
    assert "me.photo && photoSrc(me) ?" in avatar and "initials(me.name)" in avatar
    kept = js[js.index("function photoSrc("):]
    assert "/api/photo?v=" in kept and "pictures.photo" in kept, "the photo is drawn whole from this device's copy"
    assert 'h("span", { class: "cap" }, t("gpaNow")' in me, "GPA and its out-of-4 share one line under the number"
    assert "term.postponed ?" in js and 't("postponed")' in js

    class Names:
        en = {}
    terms = data.terms_of([{"term": "Second 2025", "average": None, "cumulative": 80.1, "courses": []},
                           {"term": "First 2025", "average": 80.1, "cumulative": 80.1,
                            "courses": [{"code": "1", "name": "مادة", "mark": 80, "passed": True}]}], Names())
    assert [t["postponed"] for t in terms] == [True, False]
    assert 'class: "four num", dir: "ltr"' in js, "≈ 3.10 / 4 reads left to right on the Arabic app too"
