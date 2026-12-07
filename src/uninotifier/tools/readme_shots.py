"""
The README's phone pictures: the web app on invented data (the same throw-away home as the browser check), each
screen inside an iPhone frame with its status bar as a picture of a phone shows it: 12:00, full signal, battery
100, the Dynamic Island. Nothing of yours is read.

    .venv\\Scripts\\python -m uninotifier.tools.readme_shots [OUT.png]

OUT defaults to docs/images/preview-app-phone.png. Needs the browser the browser check uses (Playwright).
"""

import base64
import sys
import threading
from pathlib import Path
from urllib.parse import quote

from uninotifier.tools import web_smoke         # never uninotifier.paths up here: it would point at your own data

SCREENS = (("today", "Today"), ("courses", "Courses"), ("course/" + quote(web_smoke.COURSE), "A course"), ("me", "Me"))
WIDTH, STATUS, HEIGHT = 390, 54, 844          # an iPhone screen in CSS pixels; the status bar is drawn above the app
SCALE = 2
OUT = Path(__file__).resolve().parents[3] / "docs" / "images" / "preview-app-phone.png"

SIGNAL = ('<svg width="19" height="12" viewBox="0 0 19 12"><rect x="0" y="8" width="3.2" height="4" rx="1"/>'
          '<rect x="5" y="5.5" width="3.2" height="6.5" rx="1"/><rect x="10" y="3" width="3.2" height="9" rx="1"/>'
          '<rect x="15" y="0" width="3.2" height="12" rx="1"/></svg>')
BATTERY = ('<svg width="30" height="13" viewBox="0 0 30 13"><rect x="0.5" y="0.5" width="25" height="12" rx="3.8" '
           'fill="currentColor"/><text x="13" y="9.6" font-size="8.5" font-weight="700" text-anchor="middle" '
           'fill="#f3f2ec" font-family="-apple-system, Segoe UI, sans-serif">100</text>'
           '<path d="M27.5 4.3v4.4c.9-.3 1.5-1.2 1.5-2.2s-.6-1.9-1.5-2.2z" fill="currentColor" opacity=".45"/></svg>')

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
body { margin: 0; background: #ecebe4; font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif; }
.row { display: flex; gap: 36px; padding: 40px 44px; width: max-content; }
.phone { width: {w}px; height: {h}px; padding: 12px; background: #1b1c1a; border-radius: 64px; position: relative;
  box-shadow: 0 0 0 2px #3a3b37, 0 24px 48px rgba(0,0,0,.18); }
.screen { width: {w}px; height: {h}px; border-radius: 52px; overflow: hidden; position: relative; background: #f3f2ec; }
.status { height: {s}px; display: flex; align-items: center; justify-content: space-between; padding: 0 30px 0 44px;
  font-weight: 600; font-size: 17px; color: #121311; box-sizing: border-box; padding-top: 4px; }
.status .right { display: flex; gap: 6px; align-items: center; fill: #121311; color: #121311; }
.island { position: absolute; top: 11px; left: 50%; width: 124px; height: 36px; margin-left: -62px; border-radius: 20px;
  background: #000; }
.screen img { display: block; width: {w}px; height: {app}px; }
</style></head><body><div class="row">{phones}</div></body></html>"""


def _phone(png: bytes) -> str:
    data = base64.b64encode(png).decode("ascii")
    return (f'<div class="phone"><div class="screen"><div class="status"><span>12:00</span>'
            f'<span class="right">{SIGNAL}{BATTERY}</span></div><div class="island"></div>'
            f'<img src="data:image/png;base64,{data}" alt=""></div></div>')


def page_html(shots: list[bytes]) -> str:
    css = {"{w}": str(WIDTH), "{h}": str(HEIGHT), "{s}": str(STATUS), "{app}": str(HEIGHT - STATUS)}
    html = PAGE
    for key, value in css.items():
        html = html.replace(key, value)
    return html.replace("{phones}", "".join(_phone(png) for png in shots))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[0]) if argv else OUT
    web_smoke._home()
    from uninotifier.web import auth, server
    from playwright.sync_api import sync_playwright

    httpd = server.make_server(0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT - STATUS}, device_scale_factor=SCALE)
            page.goto(f"http://127.0.0.1:{port}/pair?code={auth.new_pairing()}")
            page.click("button[type=submit]")
            for _ in range(100):
                if page.evaluate("() => typeof booted !== 'undefined' && booted"):
                    break
                page.wait_for_timeout(100)
            page.evaluate(web_smoke.SET_PREFS, {"lang": "en", "theme": "light", "motion": "reduce"})
            page.reload()
            page.wait_for_timeout(1200)
            shots = []
            for route, _label in SCREENS:
                page.evaluate(f"location.hash = '#{route}'")
                page.wait_for_timeout(900)
                shots.append(page.screenshot())
            frame = browser.new_page(viewport={"width": 1900, "height": HEIGHT + 120}, device_scale_factor=SCALE)
            frame.set_content(page_html(shots))
            frame.wait_for_timeout(300)
            out.parent.mkdir(parents=True, exist_ok=True)
            frame.locator(".row").screenshot(path=str(out))
            browser.close()
    finally:
        httpd.shutdown()
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
