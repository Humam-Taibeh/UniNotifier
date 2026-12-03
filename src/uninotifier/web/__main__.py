"""
`python -m uninotifier.web pair` — a one-time link that pairs a device with the web app (valid 10 minutes, once).
Open it on the device you want to use and press Pair. Until the app has its https name (WEB_HOST, set by the
tunnel) the link is this PC's own address, so only a browser on this PC can use it.
"""

import sys

from uninotifier.web import auth, server


def link(code: str) -> str:
    host = server.public_host()
    return f"https://{host}/pair?code={code}" if host else f"http://127.0.0.1:{server.port()}/pair?code={code}"


def main(argv: list[str]) -> int:
    if argv[:1] != ["pair"]:
        print("Usage: python -m uninotifier.web pair")
        return 2
    if not server.enabled():
        print("The web app is off: add WEB_APP=true to .env and restart the bot first.")
        return 1
    try:
        code = auth.new_pairing()
    except (auth.Unreadable, TimeoutError) as e:
        print(f"Could not make a link: data/web_auth.json cannot be read or written now ({type(e).__name__}). Try again.")
        return 1
    print(f"Open this link on the device, then press Pair (valid {auth.PAIR_SECONDS // 60} minutes, once):")
    print(f"  {link(code)}")
    if not server.public_host():
        print("This is your PC's own address: open it in a browser on this PC. Phones need the tunnel (coming next).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
