"""
The web app: UniNotifier as a phone and desktop app (a PWA you add to the Home Screen), beside Slack and Telegram.

  server.py   the small HTTP server inside the bot (127.0.0.1 only; WEB_APP=true in .env)
  auth.py     the owner's devices: one-time pairing links, session cookies
  data.py     what the screens show, read from the bot's own files (never a request to the university)
  static/     the app itself: HTML, CSS and JavaScript with no build step

`python -m uninotifier.web pair` prints a pairing link for a new device.
"""
