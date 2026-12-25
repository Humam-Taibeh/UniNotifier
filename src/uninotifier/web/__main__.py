"""
`python -m uninotifier.web pair` — a one-time link that pairs a device with the web app (valid 10 minutes, once).
Open it on the device you want to use and press Pair. Until the app has its https name (WEB_HOST, set by the
tunnel) the link is this PC's own address, so only a browser on this PC can use it.
"""

import io
import sys

from uninotifier.web import auth, server


def link(code: str) -> str:
    host = server.public_host()
    return f"https://{host}/pair?code={code}" if host else f"http://127.0.0.1:{server.port()}/pair?code={code}"


def main(argv: list[str]) -> int:
    if argv[:1] != ["pair"]:
        print("Usage: python -m uninotifier.web pair")
        return 2
    try:
        code = auth.new_pairing()
    except (auth.Unreadable, TimeoutError) as e:
        print(f"Could not make a link: data/web_auth.json cannot be read or written now ({type(e).__name__}). Try again.")
        return 1
    address = link(code)
    picture = qr(address) if server.public_host() else ""
    if picture:
        print("Point your phone's camera at this square, tap the link that appears, then press Pair")
        print(f"(valid {auth.PAIR_SECONDS // 60} minutes, once):")
        print(picture)
        print("Or open this link on the device:")
    else:
        print(f"Open this link on the device, then press Pair (valid {auth.PAIR_SECONDS // 60} minutes, once):")
    print(f"  {address}")
    if server.public_host():
        print("The phone says the page cannot be opened? A new address takes up to 10 minutes to work the first time:")
        print("wait, then make a new one (UniNotifier menu: 1, or .venv\\Scripts\\python -m uninotifier.web pair)")
    if not server.public_host():
        print("This is your PC's own address: open it in a browser on this PC. For your phone, first run:")
        print("  .venv\\Scripts\\python -m uninotifier.setup --app")
    elif not picture:
        print("To get it to your phone, send it to yourself (for example in WhatsApp) and open it there.")
    return 0


def qr(text: str) -> str:
    """`text` as a QR code drawn in the console (dark on light, as phone cameras read it); "" without segno."""
    try:
        import segno
    except ImportError:
        return ""
    out = io.StringIO()
    try:
        segno.make(text, error="m").terminal(out=out, compact=True)
    except (TypeError, ValueError):           # another segno than the one pinned: the link alone still pairs
        return ""
    return out.getvalue().rstrip("\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
