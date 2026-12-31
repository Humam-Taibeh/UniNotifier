# Contributing

Thanks for helping! UniNotifier is built for Al-Zaytoonah University's Moodle and student portal,
running on a student's own Windows PC. Fixes and improvements within that scope are very welcome;
for anything bigger, open a feature request first so we can agree on the shape. Everyone taking part
agrees to the [Code of Conduct](CODE_OF_CONDUCT.md).

Where the project stands and what is planned next: [docs/ROADMAP.md](docs/ROADMAP.md).

## Set up

```powershell
.\install.bat                                         # or follow the README's setup steps
.venv\Scripts\pip install -r requirements-dev.txt     # pyflakes, pylint and coverage
```

## Before you open a pull request

```powershell
.venv\Scripts\python tests\test_architecture.py
.venv\Scripts\python -m pyflakes src tests monitor.py bot.py
```

Both must pass — CI runs them on Windows with Python 3.11, 3.13, 3.14 and 3.15, and runs the student installer.
To run them (and [gitleaks](https://github.com/gitleaks/gitleaks), if it is installed) before every commit,
turn on the project's hooks once: `git config core.hooksPath .githooks`. The same setting also
turns on a message check: a commit names only the person who commits it, so a `Co-authored-by:`
line is refused.

To see which lines and branches the tests reach, per module (the settings are in `pyproject.toml`):

```powershell
.venv\Scripts\python -m coverage run tests\test_architecture.py
.venv\Scripts\python -m coverage report
```

The report fails below the floor in `pyproject.toml` (`fail_under`), and so does CI. A change that adds
tests may raise the floor; nothing lowers it.

The offline suite cannot start a browser, so CI also opens every screen of the app and drives a made-up
registration page in real browsers. Run them before a change to the app's pages or to `regdriver.py`
(once: `.venv\Scripts\python -m playwright install webkit`):

```powershell
.venv\Scripts\python -m uninotifier.tools.web_smoke
.venv\Scripts\python -m uninotifier.tools.driver_smoke
```

## The rules the tests enforce

1. **Tests are offline.** No test may reach Moodle, the portal, a push service or any other host, or start a
   real browser: guards refuse it and fail the run. Use local fixtures (`tests/fixtures/`) and loopback
   servers. The suite runs on a made-up `.env` in a temporary folder and uses the made-up student ID
   `SID`, never a real one. A new test is a `def test_…()` in the topic file it belongs to
   (`tests/test_<topic>.py`); the runner, `tests/test_architecture.py`, finds it by its name. A new topic
   file is added to the runner's `TOPICS`.
2. **No personal data, ever.** Never commit `.env`, `schedule.json`, `data/`, `assets/` timetables, logs or
   `tests/recorded/` (real pages). Tests fail if a personal path, a real ID, or one of those files shows up.
3. **The README stays true.** Its badges, clone address and relative links are tested. Documentation is
   written in English.
4. **The bot speaks English.** Every button, alert and message the bot writes is in English; content
   from Moodle or the portal stays as it was published.
5. **Fail loudly.** In code that runs unattended, a catch-all `except` must tell the owner through
   `failsafe`, and state files are written through `fileio` — guard tests check both.

## Dependencies

Versions are pinned exactly in `requirements.txt`, and what those packages bring in `constraints.txt`. Dependabot proposes updates every Monday, each one at
least a week old (security fixes come at once). Once its
CI is green, the maintainer applies the same version change in an ordinary commit and closes the pull
request, so the project's history and contributors stay human. Playwright updates arrive on their own
because they change the browser that signs in — after applying one, watch the next real check.

## License of contributions

The project is under the [PolyForm Noncommercial License 1.0.0](LICENSE). By opening a pull request you agree
that your contribution is licensed under the same terms.

## Telling users about a release

Installed copies are offered **releases** only: a tag `vX.Y.Z` on `main` (`gh release create`). A merged change
reaches nobody until it is released; a release that turns out broken is withdrawn by deleting its tag.
Every copy shows its owner the entries of `NEWS.md` it does not have yet when it finds a new release.
Add an entry at the top for anything a user should know — `## YYYY-MM-DD — Title`, then a few plain
lines — in the same push as the change. A notice with no code change needs a release too (a patch one).

## Commit messages

A short prefix and an imperative summary: `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `deps:`, `refactor:`.
