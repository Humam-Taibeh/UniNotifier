"""
Run this by hand whenever monitor.py reports that it needs a fresh login
(an "MFA required" alert in the app, or MFARequiredError in data/logs/monitor.log).

It opens a real, visible browser window and walks through the university's
Microsoft sign-in. If a second factor is requested, approve it yourself
(Authenticator push on your phone, or an SMS/Authenticator code) in that
window. Once you land on the dashboard, the session — including Microsoft's
"this device is trusted" cookie, typically good for ~30 days — is saved to
auth_state.json, which monitor.py's scheduled runs then reuse automatically
without prompting for MFA again until it expires.

Exit code: 0 signed in, 2 the e-mail or password was refused (the installer asks for them again), 4 signed in
after changing your password (the installer asks for the new one), 1 anything else.
"""

import sys

from playwright.sync_api import sync_playwright

from uninotifier.zuj_auth import InvalidCredentialsError, LoginError, install_virtual_authenticator, login_via_sso
from uninotifier import envcheck, fileio, paths, signin_guard

SESSION_FILE = paths.DATA / "auth_state.json"
REFUSED = 2
CHANGED = 4


def sign_in(username: str, password: str) -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        install_virtual_authenticator(context, page)

        print("Opening the sign-in window...")
        print("If asked for a second factor, approve it on your phone or enter the code.")
        print("If Microsoft asks you to set up sign-in protection or to change your password, do it in that")
        print("window: it waits up to 15 minutes.")
        try:
            changed = login_via_sso(page, username, password, interactive=True, timeout_seconds=900)
        except InvalidCredentialsError as e:
            print(f"Login failed: {e}")
            browser.close()
            signin_guard.refused("moodle")      # counted like the check's own, so the two together stay few
            return REFUSED
        except LoginError as e:
            print(f"Login failed: {e}")
            browser.close()
            return 1

        fileio.write_json_atomic(SESSION_FILE, context.storage_state())    # never half a file (see monitor/scan.py)
        signin_guard.accepted("moodle")
        print(f"\nSession saved to {SESSION_FILE.name} — monitor.py will reuse it from now on.")
        browser.close()
    if changed:
        print("You changed your password: save the new one with  .venv\\Scripts\\python -m uninotifier.setup")
        return CHANGED
    return 0


def main() -> int:
    # envcheck: a value still copied from .env.example counts as not set, and never reaches Microsoft
    username, password = envcheck.value("ZUJ_USERNAME"), envcheck.value("ZUJ_PASSWORD")
    if not username or not password:
        print("Your university e-mail and password are not set yet. Run:  .venv\\Scripts\\python -m uninotifier.setup")
        return 1
    try:
        return sign_in(username, password)
    except Exception as e:                   # no internet, the window closed: one line, not a traceback
        print(f"Login failed: the sign-in could not finish ({type(e).__name__}). Check the internet connection, "
              "leave the window open, and try again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
