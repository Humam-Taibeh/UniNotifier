"""
The phone's way in, watched. Tailscale Funnel serves the app from this PC; when Tailscale stops connecting or the
Funnel is switched off, the app just does not open on the phone and nothing says why. The bot asks Tailscale here
once a minute (two local commands, nothing sent to any university site). After DOWN_LOOKS looks in a row with the
link shut you are told, by a phone notification, which does not use the link, and once more when it is open again.

Only a `*.ts.net` WEB_HOST is watched: another address is not Tailscale's to answer for. An answer Tailscale does
not give says neither open nor shut.
"""

import logging
import subprocess

from uninotifier import failsafe
from uninotifier.web import server, tunnel

log = logging.getLogger("uninotifier")

KIND = "tunnel:down"
DOWN_LOOKS = 5          # minutes in a row: a restart of the PC or of Tailscale is not told
WHY = {
    "off": "Tailscale on your PC is not connected. On the PC, open Tailscale from its icon by the clock, or from the "
           "Start menu.",
    "closed": "Tailscale is connected, but its link to the app (Funnel) is switched off. On the PC, open UniNotifier "
              "and choose 4.",
}
_down = 0


def look(run=subprocess.run) -> None:
    global _down
    host = server.public_host()
    if not host.endswith(".ts.net"):
        return
    exe = tunnel.find()
    shut = tunnel.shut(exe, host, run) if exe else "off"
    if shut is None:
        return
    if not shut:
        _down = 0
        failsafe.resolve(KIND, "Your phone can open the app again.", wait=False)
        return
    _down += 1
    if _down >= DOWN_LOOKS and not failsafe.is_open(KIND):          # once an outage, whatever the bot's restarts
        log.warning("The app cannot be opened from the phone (Tailscale: %s)", shut)
        failsafe.report(KIND, "Your phone cannot open the app", detail=WHY[shut], wait=False, cooldown=0)
