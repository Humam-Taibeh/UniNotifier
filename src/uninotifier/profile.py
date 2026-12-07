"""
Your name and photo as Moodle shows them, for the top of the app's Me page.

Nothing new is asked of Moodle to learn them: the dashboard page the bot reads at the start of every check (for the
session key) already names you and links your picture. The name and the picture's address are kept in
data/profile.json; the picture itself is downloaded once, and again only when its address changes (Moodle gives a
changed picture a new address), from Moodle's own site only, and kept only when it really is a picture of a sane size.
"""

import html
import logging
import re
from urllib.parse import urlsplit

from uninotifier import fileio, paths
from uninotifier.zuj_auth import BASE_URL

log = logging.getLogger(__name__)

PROFILE_FILE = paths.DATA / "profile.json"
PHOTO_FILE = paths.DATA / "profile_photo"
MAX_PHOTO = 2 * 1024 * 1024
MAX_NAME = 120

# <a href=".../user/view.php?id=7&course=1"><img src=".../pluginfile.php/9/user/icon/theme/f1?rev=3" class="userpicture"
#  alt="Name" title="Name" /></a>: the picture inside a link to your own profile, never another person's.
_LINKED = re.compile(r'<a\b[^>]*href="[^"]*/user/(?:view|profile)\.php\?id=(\d+)[^"]*"[^>]*>\s*(<img\b[^>]*>)', re.I | re.S)
_ATTR = re.compile(r'\b(src|class|alt|title)\s*=\s*"([^"]*)"', re.I)
_LARGE = re.compile(r"/f\d(?=\?|$)")
_ICON = re.compile(r"^/pluginfile\.php/\d+/user/icon/[\w-]+/f\d(?:\?rev=\d+)?$")

KINDS = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"GIF87a": "image/gif", b"GIF89a": "image/gif"}


def read(page: str, user_id: int | None) -> dict | None:
    """{"name", "picture"} of the signed-in user from a Moodle page, or None when the page does not show them. Only a
    picture linked to the user's own profile counts, and only one on Moodle's own site."""
    if not user_id:
        return None
    for found in _LINKED.finditer(page or ""):
        if int(found.group(1)) != user_id:
            continue
        attrs = {k.lower(): html.unescape(v) for k, v in _ATTR.findall(found.group(2))}
        if "userpicture" not in attrs.get("class", "").split():
            continue
        name = re.sub(r"\s+", " ", attrs.get("title") or attrs.get("alt") or "").strip()[:MAX_NAME]
        return {"name": name, "picture": _picture(attrs.get("src", ""))}
    return None


def _picture(src: str) -> str | None:
    """The large version of a picture on Moodle's own site, or None for anything else (another site, a default icon)."""
    parts, home = urlsplit(src), urlsplit(BASE_URL)
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    if parts.scheme != "https" or parts.netloc != home.netloc or not _ICON.match(path):
        return None
    return BASE_URL + path


def kind(data: bytes) -> str | None:
    return next((media for magic, media in KINDS.items() if data.startswith(magic)), None)


def keep(http, found: dict | None) -> None:
    """Remember what the dashboard showed; download the picture when its address is new (or it was never kept)."""
    if not found:
        return
    saved = fileio.read_json_cached(PROFILE_FILE) if PROFILE_FILE.is_file() else {}
    if not isinstance(saved, dict):
        saved = {}
    fresh = {"name": found.get("name") or saved.get("name") or "", "picture": found.get("picture")}
    have_photo = PHOTO_FILE.is_file()
    if fresh["picture"] and (fresh["picture"] != saved.get("picture") or not have_photo):
        data = _download(http, fresh["picture"])
        if data is not None:
            fileio.write_bytes_atomic(PHOTO_FILE, data)
            have_photo = True
        else:
            fresh["picture"] = saved.get("picture")          # try again next time; keep the old one meanwhile
    if not fresh["picture"] and have_photo:
        PHOTO_FILE.unlink(missing_ok=True)                   # you took your picture away on Moodle
    if fresh != {k: saved.get(k) for k in fresh}:
        fileio.write_json_atomic(PROFILE_FILE, fresh)


def _download(http, url: str) -> bytes | None:
    """The picture's bytes: its large size (f3) when Moodle has one, else the size the page showed."""
    data = b""
    for address in dict.fromkeys((_LARGE.sub("/f3", url), url)):
        try:
            resp = http.get(address, timeout=30000, max_redirects=0)
            data = resp.body() if resp.ok else b""
        except Exception as e:
            log.info("Profile: the picture could not be read (%s)", type(e).__name__)
            data = b""
        if data and kind(data):
            break
    if not data or len(data) > MAX_PHOTO or kind(data) is None:
        log.info("Profile: the picture was not kept (not a picture, or too big)")
        return None
    return data


def summary() -> dict:
    """What the Me page shows: your name and whether there is a photo (and its version, so a new one is fetched)."""
    saved = fileio.read_json_cached(PROFILE_FILE) if PROFILE_FILE.is_file() else {}
    if not isinstance(saved, dict):
        saved = {}
    photo = PHOTO_FILE.is_file()
    return {"name": str(saved.get("name") or ""), "photo": photo,
            "v": int(PHOTO_FILE.stat().st_mtime) if photo else 0}
