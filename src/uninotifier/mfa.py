"""
Microsoft second-factor sign-in, completed from the app.

When the saved session expires, Microsoft shows a verification page
(PageID "ConvergedTFA"). Instead of failing, the monitor hands that page to
SignIn, which reacts to whatever sub-screen is showing:

  number      Authenticator push with number matching -> the phone is told the
              number; you type it into Authenticator and the page moves on by
              itself
  push        a plain "approve the request" push -> same, without a number
  code        an SMS / app code is expected -> the app's sign-in sheet asks for
              it and the monitor types it in
  proofs      the "verify your identity" method picker -> picks SMS when you
              asked for it, otherwise the Authenticator app
  timeout     "we didn't hear from you" -> sends one fresh request
  denied      you denied the request -> stops

The monitor and the bot (which serves the app) meet in two small files: the
monitor writes MFA_REQUEST while it waits (what it expects, never the number);
the bot writes your code / choice from the app's sign-in sheet to MFA_RESPONSE.
The phone is told at once (_tell_app), the number included: an encrypted push,
never kept.
"""

import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path

from uninotifier import fileio
from uninotifier import notifier
from uninotifier.zuj_auth import MFARequiredError
from uninotifier import paths

log = logging.getLogger("uninotifier")

MFA_REQUEST = paths.DATA / "mfa_request.json"
MFA_RESPONSE = paths.DATA / "mfa_response.json"
DEBUG_DIR = paths.DATA / "mfa_debug"

WAIT_SECONDS = 5 * 60          # how long one sign-in attempt waits for the user
UNKNOWN_SCREEN_SECONDS = 10    # an unrecognised screen this long is reported
REQUEST_TTL = 10 * 60          # the bot ignores a request file older than this
AGAIN = ("Open the app and press *Try now* on Today when you are ready. Otherwise I try again by itself, "
         "at most once an hour and never at night.")

# Microsoft's sign-in markup; several selectors each, as ids differ between
# page versions.
NUMBER = "#idRichContext_DisplaySign, .displaySign"
PUSH = "#idDiv_SAOTCAS_Title, #idDiv_SAOTCAS_Description"
CODE_INPUT = "#idTxtBx_SAOTCC_OTC, input[name='otc'], input[autocomplete='one-time-code']"
CODE_SUBMIT = "#idSubmit_SAOTCC_Continue"
CODE_ERROR = "#idSpan_SAOTCC_Error_OTC"
PROOFS = "#idDiv_SAOTCS_Proofs [data-value], div[role='button'][data-value]"
SMS_PROOF = "[data-value='OneWaySMS']"
APP_PROOFS = ("[data-value='PhoneAppNotification']", "[data-value='PhoneAppOTP']")
TIMEOUT = "#idDiv_SAASTO_Title"
RESEND = "#idA_SAASTO_Resend"
DENIED = "#idDiv_SAASDS_Title"
REMEMBER = "#idChkBx_SAOTCAS_TD, #idChkBx_SAOTCC_TD, input[name='rememberMFA']"
ANOTHER_WAY = "#signInAnotherWay"
ANOTHER_WAY_TEXT = re.compile(r"can.t use my Microsoft Authenticator|sign in another way|"
                              r"different verification option|other ways to sign in", re.I)


def _visible(page, selector: str) -> bool:
    loc = page.locator(selector)
    try:
        return loc.count() > 0 and loc.first.is_visible()
    except Exception:
        return False


def detect(page) -> str:
    """Which second-factor sub-screen is showing."""
    if _visible(page, DENIED):
        return "denied"
    if _visible(page, TIMEOUT):
        return "timeout"
    if _visible(page, CODE_INPUT):
        return "code"
    if _visible(page, NUMBER):
        return "number"
    if _visible(page, PROOFS):
        return "proofs"
    if _visible(page, PUSH):
        return "push"
    return "other"


def read_number(page) -> str | None:
    try:
        text = page.locator(NUMBER).first.inner_text().strip()
    except Exception:
        return None
    return text if re.fullmatch(r"\d{1,3}", text) else None


def _tell_app(title: str, body: str):
    """The phone's notification that the sign-in waits: pushed straight to the paired devices, encrypted for them,
    through quiet hours, and never kept in the feed, so the number to type can travel in it without being written
    down. A tap opens the app's sign-in sheet. Returns the sending thread (None when no device gets notifications)."""
    try:
        from uninotifier.web import push
        if not push.devices():
            return None
        payload = json.dumps({"title": title, "body": body, "url": "/#signin", "tag": "signin"},
                             ensure_ascii=False).encode("utf-8")
        thread = threading.Thread(target=_push, args=(push, payload), name="push-signin")
        thread.start()                       # not a daemon: a monitor that ends at once still lets it go out
        return thread
    except Exception as e:
        from uninotifier import failsafe
        failsafe.bug("bot:push-signin", "The phone could not be told about a Microsoft sign-in", e,
                     "Open the app: its sign-in sheet still asks.")
        return None


def _push(push, payload: bytes) -> None:
    try:
        push.send_all(payload, urgent=True, budget=20)
    except Exception as e:
        from uninotifier import failsafe
        failsafe.bug("bot:push-signin", "The phone could not be told about a Microsoft sign-in", e,
                     "Open the app: its sign-in sheet still asks.")


def waiting() -> dict | None:
    """The sign-in waiting for you, for the web app: what it expects ("choice": approve in Authenticator, or ask for a
    text message instead; "code": type the code Microsoft sent), whether Authenticator shows a number, and until when.
    Never the number or a code."""
    req = read_request()
    if not req or req.get("expects") not in ("choice", "code"):
        return None
    return {"expects": req["expects"], "number": bool(req.get("number")), "rejected": bool(req.get("rejected")),
            "step": req.get("step") or 0, "since": req.get("since") or req.get("created"),
            "until": req.get("until") or req.get("created", 0) + WAIT_SECONDS}


CODE_RE = re.compile(r"\d{4,8}")


def submit_code(text) -> bool:
    """A verification code for the sign-in waiting for one, from the app's sign-in sheet ("123456", "123 456").
    False when nothing waits for a code or it is no code. Handed to the monitor, never logged."""
    if not isinstance(text, str) or len(text) > 20:
        return False
    digits = re.sub(r"[\s-]", "", text)
    req = read_request()
    if not (req and req.get("expects") == "code" and CODE_RE.fullmatch(digits)):
        return False
    return answer_request(code=digits)


def ask_for_sms() -> bool:
    """"Text me a code instead", from the app's sign-in sheet; False when no sign-in waits."""
    req = read_request()
    return bool(req and req.get("expects") == "choice") and answer_request(choice="sms")


def _write_json(path: Path, data: dict) -> None:
    fileio.write_json_atomic(path, data)


def read_request() -> dict | None:
    """The monitor's pending request, if fresh (read by the bot for the app)."""
    try:
        req = json.loads(MFA_REQUEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return req if time.time() - req.get("created", 0) < REQUEST_TTL else None


def answer_request(**response) -> bool:
    """The bot: hand your code / choice from the app to the waiting monitor."""
    req = read_request()
    if not req:
        return False
    _write_json(MFA_RESPONSE, {"id": req["id"], **response})
    return True


class SignIn:
    def __init__(self, wait_seconds: int = WAIT_SECONDS):
        self.request_id = uuid.uuid4().hex
        self.started: float | None = None
        self.deadline = 0.0
        self.shown: tuple | None = None       # (screen, number) last reported
        self.want_sms = False
        self.awaiting_code = False
        self.submitted_code: str | None = None
        self.resent = False
        self.unknown_since: float | None = None
        self.steps = 0                        # each new question to the user (the app's sheet comes back for each)
        self.wait_seconds = wait_seconds

    # ------------------------------------------------------- coordination

    def _expect(self, expects: str, number: bool = False, rejected: bool = False) -> None:
        """What the waiting sign-in needs, for bot.py and the web app; whether a number shows, never the number."""
        now = time.time()
        self.steps += 1
        _write_json(MFA_REQUEST, {"id": self.request_id, "created": now, "expects": expects, "number": number,
                                  "rejected": rejected, "step": self.steps, "since": self.started or now,
                                  "until": now + max(0.0, self.deadline - time.monotonic())})

    def _take_response(self) -> dict | None:
        try:
            resp = json.loads(MFA_RESPONSE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        MFA_RESPONSE.unlink(missing_ok=True)
        return resp if resp.get("id") == self.request_id else None

    def close(self) -> None:
        MFA_REQUEST.unlink(missing_ok=True)
        MFA_RESPONSE.unlink(missing_ok=True)

    # -------------------------------------------------------------- flow

    def step(self, page) -> None:
        """Called repeatedly by the sign-in loop while Microsoft shows its
        verification page. Raises MFARequiredError when the attempt ends
        without success (denied, expired)."""
        now = time.monotonic()
        if self.started is None:
            self.started, self.deadline = time.time(), now + self.wait_seconds
            log.info("Microsoft verification requested — handing it to the app")
        if now > self.deadline:
            self._fail("⌛ *Sign-in request expired*\n\nNo answer within "
                       f"{self.wait_seconds // 60} minutes. {AGAIN}", "verification timed out")

        response = self._take_response()
        if response and response.get("choice") == "sms":
            self.want_sms = True
        screen = detect(page)
        if screen != "other":
            self.unknown_since = None

        if self.want_sms and screen in ("number", "push"):
            self._open_other_methods(page)
        elif screen == "proofs":
            self._choose_method(page)
        elif screen in ("number", "push"):
            self._report_push(page, screen)
        elif screen == "code":
            self._handle_code(page, response)
        elif screen == "timeout":
            if self.resent or not _visible(page, RESEND):
                self._fail(f"⌛ *No response to the Authenticator request.*\n\n{AGAIN}", "push request timed out")
            page.locator(RESEND).first.click()
            self.resent, self.shown = True, None
            log.info("No answer in Authenticator yet: sent a fresh request")
        elif screen == "denied":
            self._fail("🚫 *Sign-in request denied* in Authenticator.\n\n"
                       "Tapped the wrong number? Open the app and press *Try now* on Today for a new one.\n"
                       "If you did not ask to sign in, change your university password.", "request denied")
        else:
            self._report_unknown(page, now)

    def _report_push(self, page, screen: str) -> None:
        number = read_number(page) if screen == "number" else None
        if (screen, number) == self.shown:
            return
        self.shown = (screen, number)
        self._check_remember(page)
        self._expect("choice", number=bool(number))
        _tell_app(f"🔐 Type {number} in Microsoft Authenticator" if number else "🔐 Approve the Microsoft sign-in",
                  "Your portal session expired. Open Microsoft Authenticator"
                  + (f" and type {number}." if number else " and tap Approve."))
        log.info("Told the phone about the sign-in %s", "number" if number else "approval request")

    def _handle_code(self, page, response: dict | None) -> None:
        code = (response or {}).get("code")
        if code:
            self._check_remember(page)
            page.locator(CODE_INPUT).first.fill(code)
            submit = page.locator(CODE_SUBMIT)
            if submit.count() and submit.first.is_visible():
                submit.first.click()
            else:
                page.locator(CODE_INPUT).first.press("Enter")
            self.submitted_code = code
            self._expect("checking")             # no code is asked while this one is checked; a refusal asks anew
            log.info("Submitted the verification code from the app")
            return
        rejected = self.submitted_code and _visible(page, CODE_ERROR)
        if self.awaiting_code and not rejected:
            return
        if rejected:
            self.submitted_code = None               # the app's sheet says it was refused and asks again
        else:
            _tell_app("🔐 Microsoft sign-in needs a code",
                      "Microsoft sent you a verification code. Tap to type it in the app.")
        self.awaiting_code = True
        self._expect("code", rejected=bool(rejected))

    def _open_other_methods(self, page) -> None:
        link = page.locator(ANOTHER_WAY)
        if not (link.count() and link.first.is_visible()):
            link = page.get_by_text(ANOTHER_WAY_TEXT)
        if link.count() and link.first.is_visible():
            link.first.click()
        else:
            self.want_sms = False
            _tell_app("🔐 Approve the Microsoft sign-in in Authenticator",
                      "Microsoft didn't offer a text message on this screen. Open Microsoft Authenticator instead.")

    def _choose_method(self, page) -> None:
        options = (SMS_PROOF, *APP_PROOFS) if self.want_sms else (*APP_PROOFS, SMS_PROOF)
        for selector in options:
            if _visible(page, selector):
                page.locator(selector).first.click()
                log.info("Chose verification method %s", selector)
                return
        self._report_unknown(page, time.monotonic())

    def _check_remember(self, page) -> None:
        """Tick "Don't ask again for N days" when offered: fewer prompts."""
        try:
            box = page.locator(REMEMBER)
            if box.count() and box.first.is_visible() and not box.first.is_checked():
                box.first.check()
        except Exception:
            pass  # cosmetic: never let it break the sign-in

    def _report_unknown(self, page, now: float) -> None:
        """A verification screen this module doesn't recognise: keep its
        HTML for diagnosis, and tell the phone that Microsoft is asking."""
        if self.unknown_since is None:
            self.unknown_since = now
            return
        if now - self.unknown_since < UNKNOWN_SCREEN_SECONDS or self.shown == ("other", None):
            return
        self.shown = ("other", None)
        try:
            DEBUG_DIR.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            (DEBUG_DIR / f"{stamp}.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=str(DEBUG_DIR / f"{stamp}.png"), full_page=True)
        except Exception:
            log.exception("Could not save the unrecognised sign-in page")
        log.warning("Unrecognised Microsoft verification screen (saved to %s)", DEBUG_DIR.name)
        self._expect("choice")
        _tell_app("🔐 Approve the Microsoft sign-in",
                  "Microsoft is asking for verification on an unfamiliar screen. Open Microsoft Authenticator.")

    # ----------------------------------------------------------- outcome

    def _fail(self, text: str, reason: str):
        """Told in the app (no number in it): the monitor then says nothing more about this sign-in."""
        notifier.send_message(text)
        self.close()
        err = MFARequiredError(f"Microsoft verification not completed: {reason}")
        err.notified = True
        raise err

    def succeeded(self) -> None:
        """The portal was reached after verification."""
        if self.started is None:
            return
        log.info("Microsoft verification completed from the app")
        self.close()
