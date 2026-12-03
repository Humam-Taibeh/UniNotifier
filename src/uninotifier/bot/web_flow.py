"""
📱 /app (or the word "app" on Slack): a one-time link that opens the web app on the device you tap it on — the easy way
to pair a phone (web/auth.py). The link works once, for 10 minutes, and only opens a page with a Pair button: a link
preview fetching it spends nothing. Without WEB_APP=true, or without WEB_HOST (the tunnel's https name), it says what
is missing instead.
"""

from uninotifier import media
from uninotifier.bot import chat
from uninotifier.web import __main__ as web_cli
from uninotifier.web import auth, server


def view() -> tuple[str, list]:
    if not server.enabled():
        return ("📱 *The App*\n" + media.DIVIDER + "\n\nThe web app is off. Add `WEB_APP=true` to `.env` and restart the "
                "bot.\n" + media.DIVIDER, [chat.BACK_ROW])
    if not server.public_host():
        return ("📱 *The App*\n" + media.DIVIDER + "\n\nThe app opens on this PC only for now: run "
                "`.venv\\Scripts\\python -m uninotifier.web pair` there. To open it on your phone anywhere, set "
                "`WEB_HOST` (the tunnel's name) in `.env`.\n" + media.DIVIDER, [chat.BACK_ROW])
    try:
        code = auth.new_pairing()
    except (auth.Unreadable, TimeoutError):
        return ("📱 *The App*\n" + media.DIVIDER + "\n\n⚠️ A link could not be made just now — try again in a moment.\n"
                + media.DIVIDER, [chat.BACK_ROW])
    text = ("📱 *Open UniNotifier on this device*\n" + media.DIVIDER + "\n\n"
            f"Tap the button on your phone (or computer) within {auth.PAIR_SECONDS // 60} minutes, then press *Pair*. "
            "The link works once. On an iPhone: Share → *Add to Home Screen*.\n\n"
            "_Only tap it on a device of your own._\n" + media.DIVIDER)
    return text, [[{"text": "📱 Open the App", "url": web_cli.link(code)}], chat.BACK_ROW]


def start() -> None:
    chat.send_view(*view())
