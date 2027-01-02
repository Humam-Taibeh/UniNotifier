"""The course archive: downloads, folders, versions, what is announced."""

from support import (OUTBOX, _fresh_failsafe, _package)

import importlib
import json
import os
import tempfile
from pathlib import Path

from uninotifier import archive
from uninotifier import moodle
from uninotifier import media


def _archive_root() -> Path:
    """The throw-away home's archive folder (made when missing): a file the app may open lives inside it."""
    root = Path(archive.ARCHIVE_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_archive():
    assert archive.course_folder_name("20261-Big Data-AllSec-3-") == "Big Data"
    assert archive.course_folder_name("20261-Linear Algebra (1)-AllSec-3-F") == "Linear Algebra (1)"
    assert archive.course_folder_name("20261-الاتصال والتواصل باللغة العربية-ش31-3-ك") == "الاتصال والتواصل باللغة العربية"
    # the university renames a course mid-term, with another section tag: still the course's own name
    assert archive.course_folder_name("20261-Technical Writing-Sec12-3-E") == "Technical Writing"
    # a picture of the portal never hides the content it is taken of (it came out blank white)
    import inspect
    from uninotifier.monitor import items as monitor_items
    assert "e.contains(main)" in monitor_items._EXPAND_JS and "_SHOW_JS" in inspect.getsource(monitor_items.capture_screens)
    assert archive.categorize("quiz", "x") == archive.EXAMS
    assert archive.categorize("resource", "Midterm 2025") == archive.EXAMS
    assert archive.categorize("resource", "Course Syllabus") == archive.LECTURES
    assert archive.categorize("resource", "Chapter 3 slides") == archive.LECTURES
    assert archive.categorize("assign", "HW1") == archive.ASSIGNMENTS


def test_archive_layout():
    """English course folders with exactly three numbered subfolders. The semester
    root's 00_Schedules is the student's own: nothing is filed there."""
    assert (archive.GENERAL, archive.LECTURES, archive.ASSIGNMENTS, archive.EXAMS) == (
        "00_Schedules", "01_Lectures", "02_Assignments", "03_Exams")
    assert archive.SUBFOLDERS == (archive.LECTURES, archive.ASSIGNMENTS, archive.EXAMS)

    # portal names -> the English folder, whatever language or spelling the portal uses
    for portal_name, english in (
            ("20261-الاتصال والتواصل باللغة الإنجليزية-ش27-3-و", "English Communication Skills"),
            ("20261-الاتصال والتواصل باللغة العربية-ش31-3-ك", "Arabic Communication Skills"),
            ("20261-Databases-AllSec-3-F", "Database Systems"),
            ("20261-Numerical Analysis(1)-AllSec-3-", "Numerical Analysis (1)"),
            ("20261-Big Data-AllSec-3-", "Big Data"),
            ("20261-Some New Course-AllSec-3-", "Some New Course")):
        assert archive.english_course_name(portal_name) == english, portal_name
    assert archive.english_course_name("الاتصال والتواصل باللغة العربية") == "Arabic Communication Skills", \
        "a folder name already on disk maps the same way"

    # routing: what goes where
    assert archive.categorize("resource", "Exam Schedule") == archive.EXAMS
    assert archive.categorize("resource", "جدول الامتحانات النهائية") == archive.EXAMS
    assert archive.categorize("resource", "Midterm exam dates") == archive.EXAMS
    assert archive.categorize("resource", "Midterm 2025 solutions") == archive.EXAMS
    assert archive.categorize("quiz", "Exam schedule quiz") == archive.EXAMS
    for plan in ("Course Syllabus", "Big Data Course Plan for Bachelor program 0135321 (1)", "خطة المادة",
                 "Course Plan - Projects", "Final exam syllabus"):
        assert archive.categorize("resource", plan) == archive.LECTURES, plan
    assert archive.categorize("resource", "Lecture 3 slides") == archive.LECTURES
    assert archive.categorize("resource", "Homework 2") == archive.ASSIGNMENTS

    root = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
    with tempfile.TemporaryDirectory() as tmp:
        archive.ARCHIVE_ROOT = Path(tmp) / "01-First_Semester"
        archive._ARCHIVE_ROOT_RESOLVED = archive.ARCHIVE_ROOT.resolve()
        try:
            arabic = "20261-الاتصال والتواصل باللغة العربية-ش31-3-ك"
            base = archive.ensure_course_tree(arabic)
            assert base.name == "Arabic Communication Skills"
            assert sorted(p.name for p in base.iterdir()) == [
                "01_Lectures", "02_Assignments", "03_Exams"], "strictly three"
            assert sorted(p.name for p in archive.ARCHIVE_ROOT.iterdir()) == ["Arabic Communication Skills"]
            assert not (base / "00_Schedules").exists() and not list(base.glob("*chedules*"))

            assert archive.target(arabic, "resource", "Lecture 1") == base / archive.LECTURES
            assert archive.target(arabic, "resource", "Course Syllabus") == base / archive.LECTURES
            assert archive.target(arabic, "resource", "Exam dates") == base / archive.EXAMS
            assert archive.target("20261-Databases-AllSec-3-F", "assign", "Project 1") == \
                archive.ARCHIVE_ROOT / "Database Systems" / archive.ASSIGNMENTS
            assert not (archive.ARCHIVE_ROOT / archive.GENERAL).exists(), "the personal folder is never created or used"
            try:
                archive.ensure_inside_archive(Path(tmp) / "02-Other_Semester" / "x")
            except archive.ArchiveBoundaryError:
                pass
            else:
                raise AssertionError("the boundary guard must still hold")
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = root


def test_downloader_dedup_and_routing():
    class Resp:
        def __init__(self, body, url="https://x/pluginfile.php/1/mod_resource/content/1/Lecture.pdf", ctype="application/pdf"):
            self._body, self.url, self.ok = body, url, True
            self.headers = {"content-type": ctype, "last-modified": "Wed, 01 Jan 2025 00:00:00 GMT"}

        def body(self):
            return self._body

        def text(self):
            return ""

    class Ctx:
        def __init__(self, body):
            self.body = body
            self.request = self

        def get(self, url, timeout=0):
            return Resp(self.body)

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "Big Data" / "01_Lectures"
        folder.mkdir(parents=True)
        old_root = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        try:
            first = archive.download_resource(Ctx(b"PDF-A" * 100), "https://x/mod/resource/view.php?id=1", folder)
            assert first["path"].name == "Lecture.pdf" and not first.get("duplicate")
            # a second Moodle item with the very same bytes: nothing is written
            again = archive.download_resource(Ctx(b"PDF-A" * 100), "https://x/mod/resource/view.php?id=2", folder)
            assert again["duplicate"] and again["path"] == first["path"] and again["sha256"] == first["sha256"]
            assert [p.name for p in folder.iterdir()] == ["Lecture.pdf"], "no 'Lecture (1).pdf'"
            # different bytes under the same name: a real new file, numbered
            other = archive.download_resource(Ctx(b"PDF-B" * 100), "https://x/mod/resource/view.php?id=3", folder)
            assert not other.get("duplicate") and other["path"].name == "Lecture (1).pdf"
            # ...and its exact copy is recognised too, preferring the clean name when both match
            assert archive.download_resource(Ctx(b"PDF-B" * 100), "u", folder)["path"].name == "Lecture (1).pdf"
            # an instructor's re-upload (tag set) is never swallowed: the caller compares versions itself
            updated = archive.download_resource(Ctx(b"PDF-A" * 100), "u", folder, tag="updated 2026-10-12")
            assert not updated.get("duplicate") and "updated" in updated["path"].name

            # the shared general folder: only the same course's files count
            general = Path(tmp) / archive.GENERAL
            general.mkdir()
            a = archive.download_resource(Ctx(b"SYL"), "u", general, prefix="Big Data - ")
            b = archive.download_resource(Ctx(b"SYL"), "u", general, prefix="Linear Algebra (1) - ")
            c = archive.download_resource(Ctx(b"SYL"), "u", general, prefix="Big Data - ")
            assert not a.get("duplicate") and not b.get("duplicate") and c["duplicate"] and c["path"] == a["path"]
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = old_root

    # practice questions / problem sheets are assignment material, not lecture notes
    for name in ("اسئلة مقترحة", "أسئلة مقترحة", "Practice questions", "Suggested Questions", "Exercises 3",
                 "Problem sheet 2", "Worksheet", "تمارين الفصل الأول"):
        assert archive.categorize("resource", name) == archive.ASSIGNMENTS, name
    assert archive.categorize("resource", "Midterm questions") == archive.EXAMS, "exam words still win"
    assert archive.categorize("resource", "Chapter 2 lecture notes") == archive.LECTURES
    assert archive.categorize("resource", "Review") == archive.LECTURES and archive.categorize("resource", "ملخص المادة") == archive.LECTURES
    assert archive.categorize("resource", "Course Syllabus") == archive.LECTURES


def test_tidy_archive():
    from uninotifier.tools import tidy_archive as t

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "01-First_Semester"
        old = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = root, root.resolve()
        try:
            lectures = root / "Big Data" / archive.LECTURES
            general = root / archive.GENERAL
            lectures.mkdir(parents=True)
            general.mkdir()
            (lectures / "Notes.pdf").write_bytes(b"same")
            (lectures / "Notes (1).pdf").write_bytes(b"same")
            (lectures / "Notes (2).pdf").write_bytes(b"same")
            (lectures / "Derivative.docx").write_bytes(b"version one")
            (lectures / "Derivative (1).docx").write_bytes(b"a different document")   # NOT a duplicate
            (lectures / "Sheet.docx").write_bytes(b"questions")
            (general / "Big Data - Syllabus.docx").write_bytes(b"syl")
            (general / "Big Data - Syllabus (1).docx").write_bytes(b"syl")
            (general / "My timetable.pdf").write_bytes(b"mine")
            (general / "My timetable (1).pdf").write_bytes(b"mine")

            assert (t.base_name(Path("a (2).pdf")), t.base_name(Path("a.pdf")), t.base_name(Path("b (c).pdf"))) == \
                ("a.pdf", "a.pdf", "b (c).pdf")
            dupes = {k.name: sorted(c.name for c in cs) for k, cs in t.find_duplicates(root)}
            # the personal folder is never de-duplicated, whatever it holds
            assert dupes == {"Notes.pdf": ["Notes (1).pdf", "Notes (2).pdf"]}, dupes
            # the keeper is the clean name even when a numbered copy is older
            os.utime(lectures / "Notes.pdf", (2e9, 2e9))
            assert t.free_path(lectures / "New.pdf") == lectures / "New.pdf", "nothing there: the name as it is"
            assert t.free_path(lectures / "Notes.pdf") == lectures / "Notes (3).pdf", "never over a file"
            assert [k.name for k, _ in t.find_duplicates(root) if k.parent == lectures] == ["Notes.pdf"]

            course = "20261-Big Data-AllSec-3-"
            state = {"files": {"1": {"path": str(lectures / "Sheet.docx")},
                               "2": {"path": str(general / "Big Data - Syllabus (1).docx")},
                               "3": {"path": str(lectures / "Notes.pdf")}},
                     "content": {"1": {"type": "resource", "name": "اسئلة مقترحة", "course": course},
                                 "2": {"type": "resource", "name": "Course Syllabus", "course": course},
                                 "3": {"type": "resource", "name": "Lecture notes", "course": course}}}
            moves = t.misfiled(state, {})
            # a syllabus the bot once put in the shared folder goes back to its course, without the prefix;
            # the student's own files there (not in the state) are not touched
            assert moves == [(lectures / "Sheet.docx", root / "Big Data" / archive.ASSIGNMENTS / "Sheet.docx"),
                             (general / "Big Data - Syllabus (1).docx", lectures / "Syllabus (1).docx")], moves
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = old


def test_auto_done_for_material_never_for_work_of_yours():
    """"Mark as done" is ticked automatically only when the student chose it (AUTO_MARK_DONE=true; off by
    default), on material to read or watch (a saved file, a resolved link, a page, a label, a book); never on what
    you do yourself: assignments, quizzes, forums, feedback and the like."""
    from support import _with_env
    monitor = _package("uninotifier.monitor")
    ticked = []
    orig = monitor.moodle.set_completion
    monitor.moodle.set_completion = lambda ctx, key, cmid, done: ticked.append(cmid) or True
    keep_env = os.environ.get("AUTO_MARK_DONE")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "Lecture 1.pdf"
            saved.write_bytes(b"%PDF")

            def tick(kind, artifact, n):
                item = {"type": kind, "cmid": str(n), "manual": True, "done": False}
                monitor.auto_complete(None, "k", item, artifact)
                return item["done"]

            for off in (None, "", "false"):                 # not chosen: Moodle is never touched, even for a saved file
                assert not _with_env({"AUTO_MARK_DONE": off}, lambda: tick("resource", {"kind": "file", "path": str(saved)}, 0))
            assert ticked == [], "nothing ticked without AUTO_MARK_DONE=true"
            os.environ["AUTO_MARK_DONE"] = "true"
            assert tick("resource", {"kind": "file", "path": str(saved)}, 1)
            assert tick("folder", {"kind": "file", "path": tmp}, 2)
            assert tick("url", {"kind": "link", "target": "https://youtu.be/x"}, 3)
            assert not tick("resource", {"kind": "file", "path": str(Path(tmp) / "gone.pdf")}, 4)
            assert not tick("resource", {"kind": "unknown"}, 5)          # download failed
            assert not tick("url", {"kind": "unknown"}, 6)               # link not resolved
            assert tick("page", {"kind": "text"}, 7) and tick("label", {"kind": "text"}, 8)
            assert tick("book", {"kind": "activity"}, 9)
            assert not tick("page", {"kind": "unknown"}, 19)             # it could not be read: not announced whole
            for n, kind in enumerate(("assign", "quiz", "forum", "feedback", "choice", "lesson", "scorm", "h5pactivity",
                                      "workshop", "questionnaire", "attendance", "lti"), 30):
                assert not tick(kind, {"kind": "file", "path": str(saved)}, n), kind
            assert ticked == ["1", "2", "3", "7", "8", "9"], ticked
    finally:
        monitor.moodle.set_completion = orig
        if keep_env is None:
            os.environ.pop("AUTO_MARK_DONE", None)
        else:
            os.environ["AUTO_MARK_DONE"] = keep_env
    assert media.CONTAINER_TYPES == {"forum"}


def test_announce_first_run_and_duplicate_files():
    """monitor.py --announce reports an empty state's first scan; an empty forum
    stays silent, a second Moodle item for an already saved file is not attached again."""
    monitor = _package("uninotifier.monitor")
    course = "20261-Big Data-AllSec-3-"
    items = {"1-1": {"name": "Lecture 1", "type": "resource", "course": course, "cmid": "1", "url": "https://x/mod/resource/view.php?id=1"},
             "1-2": {"name": "Lecture 1 (again)", "type": "resource", "course": course, "cmid": "2", "url": "https://x/mod/resource/view.php?id=2"},
             "1-3": {"name": "Announcements", "type": "forum", "course": course, "cmid": "3", "url": "https://x/mod/forum/view.php?id=3"}}
    seen = {}

    def fake_scan(saved, notify_new, mfa_handler=None):
        seen["notify_new"] = notify_new
        return {"courses": {"1": {"name": course, "url": "https://x/c"}}, "content": dict(items),
                "deadlines": {}, "artifacts": {}, "updates": {}, "edits": {}, "posts": {},
                "forum_posts": {"1-3": []}, "submissions": {}, "link_changes": [], "seconds": 1.0,
                "browser_used": False}

    with tempfile.TemporaryDirectory() as tmp:
        keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD",
                                                 "run_scan", "notify_new_item", "send_schedule_messages",
                                                 "mfa_allowed", "notify_new_course")}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = lambda course: True
        monitor.run_scan = fake_scan
        sent = []
        monitor.notify_new_item = lambda it, deadline, art, submitted=None: sent.append(it["name"]) or True
        try:
            monitor.run()                                   # plain first run: silent baseline
            assert seen["notify_new"] is False and sent == []
            monitor.DATA_FILE.unlink()
            monitor.run(announce=True)                      # --announce: everything is reported
            assert seen["notify_new"] is True and sent == ["Lecture 1", "Lecture 1 (again)"], sent
            state = json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
            assert set(state["content"]) == set(items)      # the forum is known, just not announced
        finally:
            for k, v in keep.items():
                setattr(monitor, k, v)

    docs = []
    orig = monitor.deliver
    monitor.deliver = lambda header, body="", url=None, shots=(), app=None: docs.append((header, app)) or True
    try:
        with tempfile.TemporaryDirectory(dir=_archive_root()) as tmp:
            pdf = Path(tmp) / "Lecture 1.pdf"
            pdf.write_bytes(b"%PDF")
            item = items["1-1"]
            monitor.notify_new_item(item, None, {"kind": "file", "path": str(pdf), "size": 4})
            monitor.notify_new_item(item, None, {"kind": "file", "path": str(pdf), "size": 4, "duplicate": True})
    finally:
        monitor.deliver = orig
    assert docs[0][1]["file"].endswith("/Lecture 1.pdf") and "Same file" not in docs[0][0], docs
    assert "Same file as an item already told" in docs[1][0], "the second item says it is the same file"


def test_a_file_whose_message_failed_is_sent_with_the_file_next_time():
    """A new file is saved and recorded before its message goes out. When that message failed, the
    next check processed the item again: the download found the bytes already in the folder and
    took them for ANOTHER item's file — the message then said "Same file as an item already sent —
    not attached again" about a file that had never been sent, and a folder was downloaded a second
    time as "name (1)". The item's own saved file is used as it is: attached, nothing downloaded."""
    from uninotifier.monitor import items
    course = "20261-Big Data-AllSec-3-"

    class NoDownload:
        request = None

        def __init__(self):
            self.request = self

        def get(self, *args, **kwargs):
            raise AssertionError("the file is already saved for this item: nothing may be downloaded again")

        head = post = get

    with tempfile.TemporaryDirectory(dir=_archive_root()) as tmp:
        pdf = Path(tmp) / "Lecture 1.pdf"
        pdf.write_bytes(b"%PDF-1.4 lecture")
        folder = Path(tmp) / "Sheets"
        folder.mkdir()
        (folder / "sheet.txt").write_text("x", encoding="utf-8")
        for kind, path, size in (("resource", pdf, 16), ("folder", folder, 1)):
            item = {"name": path.stem, "type": kind, "course": course, "cmid": "1",
                    "url": f"https://x/mod/{kind}/view.php?id=1"}
            record = {"path": str(path), "size": size, "sha256": "abc", "modified": 5.0}
            art = items.process_item(NoDownload(), "key", item, record)
            assert art["kind"] == "file" and art["path"] == str(path) and art["size"] == size, art
            assert not art.get("duplicate") and art["kept"] is True, art
            assert (art["sha256"], art["modified"]) == ("abc", 5.0)
        assert sorted(p.name for p in Path(tmp).iterdir()) == ["Lecture 1.pdf", "Sheets"], "nothing was saved twice"

        # the update now opens the file in the app
        monitor = _package("uninotifier.monitor")
        docs, orig = [], monitor.deliver
        monitor.deliver = lambda header, body="", url=None, shots=(), app=None: docs.append((header, app)) or True
        try:
            item = {"name": "Lecture 1", "type": "resource", "course": course, "cmid": "1",
                    "url": "https://x/mod/resource/view.php?id=1"}
            art = items.process_item(NoDownload(), "key", item, {"path": str(pdf), "size": 16})
            monitor.notify_new_item(item, None, art)
        finally:
            monitor.deliver = orig
        assert docs[0][1]["file"].endswith("/Lecture 1.pdf") and "Same file" not in docs[0][0], docs

        # a record whose file is gone from the disk is downloaded as before
        asked = []

        class Refuses:
            def __init__(self):
                self.request = self

            def get(self, url, **kwargs):
                asked.append(url)
                raise OSError("no connection")

        gone = {"path": str(Path(tmp) / "missing.pdf"), "size": 1}
        art = items.process_item(Refuses(), "key", item, gone)
        assert asked == [item["url"]] and art["kind"] == "unknown" and not art.get("kept"), (asked, art)


def test_an_announced_item_is_never_announced_again():
    """A run that reads a course incompletely (the browser fallback has no section
    descriptions) makes items vanish for one run. When they come back they are not new."""
    monitor = _package("uninotifier.monitor")
    course = "20261-Linear Algebra (1)-AllSec-3-F"
    full = {f"1-{n}": {"name": f"Item {n}", "type": "label", "course": course, "course_id": "1", "cmid": str(n),
                       "url": f"https://x/mod/label/view.php?id={n}"} for n in (1, 2)}
    reads = [full, {"1-1": full["1-1"]}, full]          # known, partial read, known again

    def fake_scan(saved, notify_new, mfa_handler=None):
        return {"courses": {"1": {"name": course, "url": "https://x/c"}}, "content": dict(reads.pop(0)),
                "deadlines": {}, "artifacts": {}, "updates": {}, "edits": {}, "posts": {}, "forum_posts": {},
                "submissions": {}, "link_changes": [], "seconds": 1.0, "browser_used": False}

    with tempfile.TemporaryDirectory() as tmp:
        keep = {k: getattr(monitor, k) for k in ("DATA_FILE", "USERNAME", "PASSWORD",
                                                 "run_scan", "notify_new_item", "send_schedule_messages",
                                                 "mfa_allowed", "notify_new_course")}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = lambda course: True
        monitor.run_scan = fake_scan
        sent = []
        monitor.notify_new_item = lambda it, deadline, art, submitted=None: sent.append(it["name"]) or True
        try:
            monitor.run()                                   # baseline
            monitor.run()                                   # Item 2 missing this time
            monitor.run()                                   # and back
            assert sent == [], sent
        finally:
            for k, v in keep.items():
                setattr(monitor, k, v)


def test_archive_boundary():
    root = archive.ARCHIVE_ROOT
    assert archive.ensure_inside_archive(root / "Big Data" / "x.pdf")
    for bad in (root.parent / "Other_Semester", root / ".." / "02-Second_Semester",
                Path("C:/Windows/x.txt")):
        try:
            archive.ensure_inside_archive(bad)
        except archive.ArchiveBoundaryError:
            continue
        raise AssertionError(f"{bad} should be rejected")
    assert archive._unique_path(root / "Big Data", "a.pdf", "updated 2026-10-10").name ==         "a (updated 2026-10-10).pdf"


def test_windows_device_names_are_saved_as_files():
    """A lecturer's file called "CON", "nul.pdf" or "Com1.txt" would be written to a Windows device
    (or fail) instead of the archive: such names get a "_" in front; ordinary names are untouched,
    and no name can still climb out of its folder."""
    for reserved in ("CON", "nul.pdf", "Com1.txt", "LPT9", "aux .doc", "PRN.tar.gz", "CONOUT$"):
        assert archive.safe_name(reserved) == "_" + reserved, reserved
    for ordinary in ("console.pdf", "Lecture CON.pdf", "auxiliary.docx", "com10.txt", "nullable.py", "Big Data"):
        assert archive.safe_name(ordinary) == ordinary, ordinary
    assert archive.safe_name("../../x") == "_.._x" and archive.safe_name("..") == "item"
    assert archive.safe_name("a" * 300) == "a" * 120
    # a long name is cut before its extension, or the file would open with nothing
    assert archive.safe_name("a" * 130 + ".pdf") == "a" * 116 + ".pdf"
    assert archive.safe_name("Lecture 1. " + "a" * 130) == "Lecture 1. " + "a" * 109, "a dot in a title is no extension"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / archive.safe_name("CON")
        path.write_bytes(b"lecture")
        assert path.read_bytes() == b"lecture" and [p.name for p in Path(tmp).iterdir()] == ["_CON"]


def test_a_course_file_is_saved_whole_or_not_at_all():
    """A power cut half-way through a download must not leave half a lecture under its real name: the next check
    would take it as the file and never fetch it again."""
    real = os.fsync
    old_root = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED

    def cut(_fd):
        raise OSError("the power went")

    with tempfile.TemporaryDirectory() as tmp:
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        try:
            os.fsync = cut
            try:
                archive.save_attachment("Big Data", "Lecture.pdf", b"PDF" * 100)
                raise AssertionError("the failure must reach the caller")
            except OSError as e:
                assert "power went" in str(e)
            assert [p for p in Path(tmp).rglob("*") if p.is_file()] == []
        finally:
            os.fsync = real
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = old_root


def test_a_leftover_temporary_file_is_never_taken_for_the_course_file():
    """A power cut between writing and moving leaves a whole copy under a temporary name. It is not the file: the
    next check saves the real one."""
    old_root = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
    with tempfile.TemporaryDirectory() as tmp:
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        try:
            folder = archive.save_attachment("Big Data", "Lecture.pdf", b"PDF" * 100).parent
            (folder / "Lecture.pdf").rename(folder / "~123.456.tmp")
            assert archive.save_attachment("Big Data", "Lecture.pdf", b"PDF" * 100).name == "Lecture.pdf"
            (folder / "staged.pdf").write_bytes(b"PDF" * 100)
            (folder / "Lecture.pdf").unlink()
            new, _old = archive.put_new_version(folder / "staged.pdf", "Lecture.pdf", folder, None, {})
            assert new.name == "Lecture.pdf", new.name
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = old_root


def test_replaced_files_move_to_old_versions():
    """An instructor's new version takes the file's place in its folder; the old one moves, unchanged,
    into _Old_Versions beside it (created only then) as <name>_v<n> (<its date>). The record keeps the
    latest file and every retired one, so neither is downloaded again. A run that repeats (its
    announcement failed) moves and copies nothing twice; the same bytes with a new date change no
    file; a new version under another name retires the old name. The tidy tool leaves the old
    versions alone, and the message says where the previous file went. A file two items share is
    never retired: the updated item's new version goes beside it."""
    from datetime import datetime
    from uninotifier.tools import tidy_archive
    items = importlib.import_module("uninotifier.monitor.items")

    class Resp:
        def __init__(self, body, name):
            self._body, self.ok = body, True
            self.url = f"https://x/pluginfile.php/1/mod_resource/content/1/{name}"
            self.headers = {"content-type": "application/pdf", "last-modified": "Wed, 01 Jan 2025 00:00:00 GMT"}

        def body(self):
            return self._body

        def text(self):
            return ""

    class Ctx:
        def __init__(self, body, name="Lecture.pdf"):
            self._resp = Resp(body, name)
            self.request = self

        def get(self, url, timeout=0):
            return self._resp

    def day(ts):
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")

    item = {"course": "20261-Big Data-AllSec-3-F", "type": "resource", "name": "Chapter 1", "url": "https://x/mod/resource/view.php?id=7"}
    t1, t2, t3 = 1_790_000_000, 1_790_500_000, 1_791_000_000
    with tempfile.TemporaryDirectory() as tmp:
        keep = (archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, archive.probe_resource)
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        probe = {"modified": t2, "size": None}
        archive.probe_resource = lambda context, url: dict(probe)
        try:
            folder = archive.target(item["course"], "resource", item["name"])
            first = archive.download_resource(Ctx(b"V1" * 200), item["url"], folder)
            record = {"path": str(first["path"]), "size": 400, "sha256": first["sha256"], "modified": t1}
            old_versions = folder / archive.OLD_VERSIONS
            assert not old_versions.exists(), "no _Old_Versions until a file is actually replaced"

            # version 2: in the file's place; version 1 retired, unchanged
            art = items.check_file_update(Ctx(b"V2" * 200), item, record)
            main = folder / "Lecture.pdf"
            retired_1 = old_versions / f"Lecture_v1 ({day(t1)}).pdf"
            assert main.read_bytes() == b"V2" * 200 and retired_1.read_bytes() == b"V1" * 200
            assert sorted(p.name for p in folder.iterdir()) == sorted([archive.OLD_VERSIONS, "Lecture.pdf"]), "no stray copies"
            assert art["path"] == str(main.resolve()) and art["old_path"] == str(retired_1.resolve())
            assert art["versions"] == [{"path": str(retired_1.resolve()), "size": 400, "sha256": record["sha256"], "modified": t1}]

            # the announcement failed, the record stayed: the next run finds everything in place
            again = items.check_file_update(Ctx(b"V2" * 200), item, record)
            assert again["path"] == art["path"] and again["versions"] == art["versions"]
            assert sorted(p.name for p in folder.iterdir()) == sorted([archive.OLD_VERSIONS, "Lecture.pdf"])
            assert [p.name for p in old_versions.iterdir()] == [retired_1.name], "nothing moved or copied twice"

            # recorded as run.py does; version 3 retires version 2 beside version 1
            record = {"path": art["path"], "size": art["size"], "sha256": art["sha256"], "modified": art["modified"],
                      "versions": art["versions"]}
            probe["modified"] = t3
            art = items.check_file_update(Ctx(b"V3" * 200), item, record)
            assert main.read_bytes() == b"V3" * 200
            assert sorted(p.name for p in old_versions.iterdir()) == sorted([retired_1.name, f"Lecture_v2 ({day(record['modified'])}).pdf"]), "named after the replaced file's own date"
            assert [v["sha256"] for v in art["versions"]] == [first["sha256"], record["sha256"]], "both old versions tracked"

            # the same bytes with a newer date: no file changes, only the record's date
            record = {**record, "path": art["path"], "sha256": art["sha256"], "modified": t3, "versions": art["versions"]}
            probe["modified"] = t3 + 60
            assert items.check_file_update(Ctx(b"V3" * 200), item, record) is None and record["modified"] == t3 + 60
            assert len(list(folder.iterdir())) == 2 and len(list(old_versions.iterdir())) == 2

            # a new version under another name: the old name is retired, the new one takes the folder
            probe["modified"] = t3 + 3600
            art = items.check_file_update(Ctx(b"V4" * 200, "Lecture-revised.pdf"), item, record)
            assert sorted(p.name for p in folder.iterdir()) == sorted([archive.OLD_VERSIONS, "Lecture-revised.pdf"])
            assert (old_versions / f"Lecture_v3 ({day(record['modified'])}).pdf").read_bytes() == b"V3" * 200
            again = items.check_file_update(Ctx(b"V4" * 200, "Lecture-revised.pdf"), item, record)
            assert again["path"] == art["path"] and sorted(p.name for p in folder.iterdir()) == \
                sorted([archive.OLD_VERSIONS, "Lecture-revised.pdf"]), "repeated: no 'Lecture-revised (1).pdf'"

            # the message: where the previous file went
            text = media.build_update_message(item, t3, t3 + 3600, old_name=Path(art["old_path"]).name,
                                              new_name="Lecture-revised.pdf", where=archive.destination(Path(art["path"])),
                                              retired_to=archive.retired_to(Path(art["old_path"])))
            assert f"*Previous version:* `Big Data/01_Lectures/{archive.OLD_VERSIONS}/{Path(art['old_path']).name}`" in text
            assert "no longer in the folder" not in text and "beside the previous file" not in text
            assert "(no longer in the folder)" in media.build_update_message(item, t1, t2, new_name="x.pdf")

            # the tidy tool never "de-duplicates" history
            (old_versions / "Lecture_v1 (copy).pdf").write_bytes(b"V1" * 200)
            assert not [k for k, _ in tidy_archive.find_duplicates(Path(tmp)) if archive.OLD_VERSIONS in k.parts]

            # one file, two items: a new version of one goes beside it; the file stays for the other
            got = archive.download_resource(Ctx(b"S1" * 200, "Shared.pdf"), item["url"], folder)
            shared_file = Path(got["path"])
            rec_a = {"path": str(shared_file), "size": 400, "sha256": got["sha256"], "modified": t1}
            files = {"a": rec_a, "b": dict(rec_a), "c": {"path": art["path"]}}
            shared = archive.shared_paths(files)
            assert shared == {os.path.normcase(str(shared_file))}
            assert archive.is_shared(rec_a, shared) and not archive.is_shared(files["c"], shared)
            probe["modified"] = t3 + 7200
            moved = items.check_file_update(Ctx(b"S2" * 200, "Shared.pdf"), item, rec_a, shared=True)
            assert shared_file.read_bytes() == b"S1" * 200, "the other item's file is untouched"
            new_file = Path(moved["path"])
            assert new_file.parent == folder.resolve() and new_file != shared_file.resolve()
            assert new_file.read_bytes() == b"S2" * 200
            assert moved["versions"] == [] and moved["old_path"] == rec_a["path"]
            assert not [p for p in old_versions.iterdir() if p.name.startswith("Shared")], "nothing retired"
            again = items.check_file_update(Ctx(b"S2" * 200, "Shared.pdf"), item, rec_a, shared=True)
            assert again["path"] == moved["path"]
            assert len([p for p in folder.iterdir() if p.name.startswith("Shared")]) == 2, "repeated: no third copy"
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, archive.probe_resource = keep


def test_a_folder_download_that_fails_leaves_nothing_behind():
    """A Moodle folder arrives as a zip. When it is not a readable zip (cut off on the way, an error
    page), the extraction folder stayed behind, empty — and every later check, trying again, made
    "Sheets (1)", "Sheets (2)", … beside it. A failed download removes what it made."""
    class Resp:
        ok, headers = True, {"content-type": "application/zip"}

        def __init__(self, body):
            self._body = body

        def body(self):
            return self._body

    class Ctx:
        def __init__(self, body):
            self.request, self._body = self, body

        def get(self, url, timeout=0):
            return Resp(self._body)

    import io
    import zipfile
    with tempfile.TemporaryDirectory() as tmp:
        keep = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        try:
            for _ in range(2):
                try:
                    archive.download_folder(Ctx(b"PK\x03\x04 cut short"), "key", "5", "Sheets", Path(tmp))
                    raise AssertionError("a broken zip must fail")
                except zipfile.BadZipFile:
                    pass
            assert list(Path(tmp).iterdir()) == [], list(Path(tmp).iterdir())
            good = io.BytesIO()
            with zipfile.ZipFile(good, "w") as zf:
                zf.writestr("sheet 1.pdf", b"%PDF")
            folder = archive.download_folder(Ctx(good.getvalue()), "key", "5", "Sheets", Path(tmp))
            assert folder.name == "Sheets" and [p.name for p in folder.iterdir()] == ["sheet 1.pdf"]
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = keep


def test_a_folder_zip_is_unpacked_under_safe_names():
    """A Moodle folder's zip was unpacked with the names inside it: a file called "nul" vanished without a word,
    and one very long name failed the whole folder, on every check."""
    import io
    import zipfile

    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as zf:
        for name, data in (("nul", b"device name"), ("x" * 300 + ".txt", b"long"), ("Week 1/notes.txt", b"one"),
                           ("Week 1/Notes.txt", b"two"), ("../escape.txt", b"outside"), ("_download.zip", b"theirs"),
                           ("Week 2/", b""), ("twin.", b"the file"), ("Twin/inside.txt", b"in the folder")):
            zf.writestr(name, data)

    class Resp:
        ok, headers = True, {"content-type": "application/zip"}

        def body(self):
            return body.getvalue()

    class Ctx:
        def __init__(self):
            self.request = self

        def get(self, url, timeout=0):
            return Resp()

    with tempfile.TemporaryDirectory() as tmp:
        keep = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        try:
            folder = archive.download_folder(Ctx(), "key", "5", "Sheets", Path(tmp))
            files = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
            assert files.pop("_nul") == b"device name", files
            assert {files.pop("Week 1/notes.txt"), files.pop("Week 1/Notes (1).txt")} == {b"one", b"two"}, files
            assert files.pop("escape.txt") == b"outside" and files.pop("_download (1).zip") == b"theirs", files
            assert files.pop("twin") == b"the file" and files.pop("Twin (1)/inside.txt") == b"in the folder", files
            [(long_name, data)] = files.items()
            assert data == b"long" and len(long_name) <= archive.NAME_LIMIT and long_name.endswith(".txt")
            assert (folder / "Week 2").is_dir()
            assert [p.name for p in Path(tmp).iterdir()] == ["Sheets"], "nothing beside the folder"
        finally:
            archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = keep


def test_a_file_that_never_downloads_is_backed_off():
    """A file that could not be downloaded was asked for again on every check, a request a minute for ever, and
    its owner never heard: some tries, then once an hour, and told once."""
    import requests
    from uninotifier import failsafe
    from uninotifier.monitor import config, items, state

    item = {"type": "resource", "course": "C", "name": "Notes",
            "url": "https://example.invalid/mod/resource/view.php?id=1"}
    answer, asked = [None], []

    def download(context, url, dest):
        asked.append(url)
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]

    def tries(saved, *, at):
        return items.fetch_item(None, "s", "1", item, saved, at)

    def told():
        failsafe.wait_idle()
        return [t for t in OUTBOX if "could not be downloaded" in t]

    def fail(saved, times, at):
        for n in range(times):
            assert tries(saved, at=at + n * 60)["kind"] == "unknown"
        return at + (times - 1) * 60

    assert "downloads" in state.STATE_KEYS
    with tempfile.TemporaryDirectory() as tmp:
        keep = archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, archive.download_resource, config.MANUAL_RUN
        archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED = Path(tmp), Path(tmp).resolve()
        archive.download_resource, config.MANUAL_RUN = download, False
        _fresh_failsafe()
        try:
            # a dropped or cut connection counts too: a server can do that for one file, every time
            for error in (None, requests.ConnectionError("closed"), requests.exceptions.ChunkedEncodingError("cut"),
                          requests.ReadTimeout("too slow")):
                saved, answer[0] = {"files": {}, "downloads": {}}, error
                last = fail(saved, items.FILE_TRIES - 1, 1_000_000.0)
                assert items.file_due(saved, "1", last + 60), "a few failures are tried again at once"
                last = fail(saved, 1, last + 60)
                assert not items.file_due(saved, "1", last + 60), "no more every check"
                assert items.file_due(saved, "1", last + items.FILE_LATER)
            assert len(told()) == 1 and "Notes" in told()[0], OUTBOX

            # not due: nothing is asked, also when the item is read again as new
            before = len(asked)
            assert tries(saved, at=last + 60) == {"kind": "unknown"} and len(asked) == before
            # ... except by a manual check
            config.MANUAL_RUN = True
            tries(saved, at=last + 60)
            assert len(asked) == before + 1
            config.MANUAL_RUN = False
            tries(saved, at=last + 3 * items.FILE_LATER)
            assert len(told()) == 1, "told once"

            # it arrives after all: forgotten
            path = Path(tmp) / "notes.txt"
            path.write_bytes(b"text")
            answer[0] = {"path": path, "sha256": "x", "modified": None}
            assert tries(saved, at=last + 5 * items.FILE_LATER)["path"] == str(path)
            assert saved["downloads"] == {}

            # a message that could not be sent is tried again, not lost
            saved, answer[0] = {"files": {}, "downloads": {}}, None
            _fresh_failsafe()
            send, fallback = failsafe.send, failsafe.fallback
            failsafe.send = failsafe.fallback = lambda text: False
            try:
                fail(saved, items.FILE_TRIES, 1_000_000.0)
                failsafe.wait_idle()
            finally:
                failsafe.send, failsafe.fallback = send, fallback
            tries(saved, at=2_000_000.0)
            assert len(told()) == 1, OUTBOX
        finally:
            (archive.ARCHIVE_ROOT, archive._ARCHIVE_ROOT_RESOLVED, archive.download_resource,
             config.MANUAL_RUN) = keep


def test_a_long_name_never_ends_in_a_space_or_a_dot():
    """Windows drops a file name's trailing spaces and dots when it creates the file, so a name that
    ends in one is not the name on the disk. A long title was cut at 120 characters after those were
    removed, and the cut could end on one again."""
    for title in ("a" * 119 + " lecture notes.pdf", "b" * 119 + ".final version", "c" * 118 + " . rest"):
        name = archive.safe_name(title)
        assert len(name) <= 120 and name == name.rstrip(" ."), repr(name[-5:])
    assert archive.safe_name(" . ") == "item" and archive.safe_name("nul. ") == "_nul"


def test_screenshots_are_cut_into_parts_and_every_item_kind_is_handled():
    """capture_screens pictures one part of a page: in equal parts when it is taller than one image, cut at the most
    parts allowed (and says so), the main region when the part is missing, the whole page when neither is there, and
    nothing — never an error — when the page cannot be opened. A real headless Chromium reads pages from memory.
    process_item handles every kind: a link it cannot resolve is shown instead, a folder is downloaded, a meeting's
    join link feeds the lecture reminders, an attendance page gives its sessions, a page that cannot be read gives
    none, and a download that fails leaves the item to be shown."""
    import struct
    from types import SimpleNamespace
    from support import _REAL_SYNC_PLAYWRIGHT, ATTENDANCE_PAGE, TEAMS_PAGE
    from uninotifier.monitor import config, items
    pages = {"/tall": '<div id="region-main"><div id="part" style="height:1000px;width:400px">tall</div></div>',
             "/main": '<div id="region-main" style="height:200px;width:300px">main</div>',
             "/bare": '<p style="margin:0">nothing marked</p>'}

    def serve(route):
        body = next((html for path, html in pages.items() if route.request.url.endswith(path)), None)
        return route.fulfill(body=f"<html><body style='margin:0'>{body}</body></html>", content_type="text/html") if body else route.abort()

    def size(png):
        return struct.unpack(">II", png[16:24])                      # a PNG's width and height
    keep = (config.MAX_SHOT_HEIGHT, config.MAX_SHOT_PARTS)
    config.MAX_SHOT_HEIGHT, config.MAX_SHOT_PARTS = 300, 3
    try:
        with _REAL_SYNC_PLAYWRIGHT() as pw:                  # a local page, on purpose: the guard is for accidents
            browser = pw.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 800, "height": 600})
                page.route("**/*", serve)
                shots, truncated = items.capture_screens(page, "https://example.invalid/tall", "#part")
                assert truncated and len(shots) == 3 and all(size(s)[1] == 300 for s in shots), [size(s) for s in shots]
                config.MAX_SHOT_PARTS = 6
                shots, truncated = items.capture_screens(page, "https://example.invalid/tall", "#part")
                assert not truncated and len(shots) == 4 and sum(size(s)[1] for s in shots) >= 1000
                shots, _ = items.capture_screens(page, "https://example.invalid/main", "#missing")
                assert len(shots) == 1 and size(shots[0]) == (316, 216), size(shots[0])     # the main region, 8 px around it
                shots, _ = items.capture_screens(page, "https://example.invalid/bare", "#missing")
                assert shots and all(size(s)[0] >= 800 for s in shots), "neither there: the whole page, all its width"
                assert items.capture_screens(page, "https://example.invalid/gone", "#part") == ([], False)
            finally:
                browser.close()
    finally:
        config.MAX_SHOT_HEIGHT, config.MAX_SHOT_PARTS = keep

    keep = (media.resolve_url_target, archive.download_folder, archive.target)
    work = Path(tempfile.mkdtemp())
    try:
        archive.target = lambda course, kind, name: work / name
        media.resolve_url_target = lambda context, url: None
        item = {"type": "url", "course": "C", "name": "Reading list", "url": "https://elearning.example/mod/url/view.php?id=1"}
        assert items.process_item(None, "s", item) == {"kind": "unknown"}, "an unresolved link is shown instead"
        media.resolve_url_target = lambda context, url: "https://example.invalid/list.pdf"
        assert items.process_item(None, "s", item) == {"kind": "link", "target": "https://example.invalid/list.pdf"}

        folder = work / "Week 1"
        folder.mkdir()
        (folder / "a.txt").write_text("abc", encoding="utf-8")
        archive.download_folder = lambda context, sesskey, cmid, name, dest: folder if cmid == "7" else None
        got = items.process_item(None, "s", {"type": "folder", "course": "C", "name": "Week 1",
                                             "url": "https://elearning.example/mod/folder/view.php?id=7"})
        assert got["kind"] == "file" and got["path"] == str(folder) and got["size"] == 3
        archive.download_folder = lambda *a: 1 / 0
        assert items.process_item(None, "s", {"type": "folder", "course": "C", "name": "Broken",
                                              "url": "https://elearning.example/mod/folder/view.php?id=8"})["kind"] == "unknown"

        def context(answer):
            def get(url, timeout=None):
                if isinstance(answer, Exception):
                    raise answer
                return SimpleNamespace(ok=True, text=lambda: answer)
            return SimpleNamespace(request=SimpleNamespace(get=get))
        meeting = items.process_item(context(TEAMS_PAGE), "s", {"type": "teamscheduler", "course": "C", "name": "Lecture",
                                                               "url": "https://elearning.example/mod/teamscheduler/view.php?id=9"})
        assert meeting["kind"] == "meeting" and meeting["target"].startswith("https://teams.microsoft.com/l/meetup-join/")
        sessions = items.process_item(context(ATTENDANCE_PAGE), "s", {"type": "attendance", "course": "C", "name": "Attendance",
                                                                      "url": "https://elearning.example/mod/attendance/view.php?id=10"})
        assert sessions["kind"] == "attendance" and sessions["sessions"]
        unread = items.process_item(context(ConnectionError("cut")), "s", {"type": "attendance", "course": "C", "name": "A",
                                                                            "url": "https://elearning.example/mod/attendance/view.php?id=11"})
        assert unread == {"kind": "attendance", "sessions": []} and items.needs_screenshot(unread)
    finally:
        media.resolve_url_target, archive.download_folder, archive.target = keep
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def test_what_failed_to_send_is_sent_by_the_next_run_and_only_then_remembered():
    """A changed file, an edited text, a new mark and a forum post whose message did not go out are not lost: the
    run keeps the old record (the old fingerprint, no mark told, the post unseen), so the next run finds them
    again and sends them — and only then remembers them, so each goes out exactly once."""
    import json as _json
    monitor = _package("uninotifier.monitor")
    course = "20261-Linear Algebra (1)-AllSec-3-F"
    label = {"name": "Week 1", "type": "label", "course": course, "course_id": "1", "cmid": "1", "url": "https://x/1", "hash": "h1"}
    forum = {"name": "News", "type": "forum", "course": course, "course_id": "1", "cmid": "2", "url": "https://x/2"}
    lecture = {"name": "Lecture 1", "type": "resource", "course": course, "course_id": "1", "cmid": "3", "url": "https://x/3"}
    post1, post2 = {"id": "11", "subject": "Hello"}, {"id": "12", "subject": "Quiz moved"}
    runs = []

    def fake_scan(saved, notify_new, mfa_handler=None):
        n = len(runs)
        runs.append(n)
        changed = n > 0
        saved.setdefault("grades", {})
        if changed:
            saved["grades"]["grade-1"] = {"grade": "9 / 10"}
        content = {"1-1": dict(label, hash="h2" if changed else "h1"), "1-2": dict(forum), "1-3": dict(lecture)}
        return {"courses": {"1": {"name": course, "url": "https://x/c"}}, "content": content, "deadlines": {},
                "artifacts": {}, "submissions": {}, "link_changes": [], "seconds": 1.0, "browser_used": False,
                "updates": {"1-3": {"path": "C:/made/up/Lecture 1.pdf", "size": 9, "sha256": "new", "modified": 2}} if changed else {},
                "edits": {"1-1": {"shots": [], "truncated": False, "old_text": "Week 1"}} if changed else {},
                "grades": {"grade-1": {"item": lecture, "grade": "9 / 10", "shots": []}} if changed else {},
                "posts": {"1-2": [post2]} if changed else {},
                "forum_posts": {"1-2": [post1, post2] if changed else [post1]}}
    delivered = {"ok": False}
    sent = []

    def notifier_of(kind):
        return lambda *a, **k: sent.append(kind) or delivered["ok"]
    with tempfile.TemporaryDirectory() as tmp:
        names = ("DATA_FILE", "USERNAME", "PASSWORD", "run_scan", "notify_new_item",
                 "send_schedule_messages", "mfa_allowed", "notify_new_course", "notify_file_update",
                 "notify_content_update", "notify_grade", "notify_forum_post")
        keep = {k: getattr(monitor, k) for k in names}
        monitor.DATA_FILE = Path(tmp) / "saved_items.json"
        monitor.USERNAME = monitor.PASSWORD = "x"
        monitor.send_schedule_messages = lambda saved: None
        monitor.mfa_allowed = lambda saved: False
        monitor.notify_new_course = monitor.notify_new_item = lambda *a, **k: True
        monitor.run_scan = fake_scan
        for kind in ("file_update", "content_update", "grade", "forum_post"):
            setattr(monitor, f"notify_{kind}", notifier_of(kind))

        def state():
            return _json.loads(monitor.DATA_FILE.read_text(encoding="utf-8"))
        try:
            monitor.run()                                            # the baseline: post 11 known, nothing to send
            monitor.DATA_FILE.write_text(_json.dumps({**state(), "files": {"1-3": {"path": "old.pdf", "size": 1,
                                                                                    "sha256": "old", "modified": 1}}}),
                                         encoding="utf-8")
            monitor.run()                                            # everything changed, nothing goes out
            saved = state()
            assert sorted(sent) == ["content_update", "file_update", "forum_post", "grade"], sent
            assert saved["content"]["1-1"]["hash"] == "h1", "the edit keeps its old fingerprint"
            assert saved["files"]["1-3"]["sha256"] == "old" and "told" not in saved["grades"]["grade-1"]
            assert saved["forums"]["1-2"] == ["11"], "the post that did not go out is not remembered as seen"
            sent.clear()
            delivered["ok"] = True
            monitor.run()                                            # the same changes, delivered now
            saved = state()
            assert sorted(sent) == ["content_update", "file_update", "forum_post", "grade"], "each exactly once"
            assert saved["content"]["1-1"]["hash"] == "h2" and saved["files"]["1-3"]["sha256"] == "new"
            assert saved["grades"]["grade-1"]["told"] == "9 / 10" and saved["forums"]["1-2"] == ["11", "12"]
        finally:
            for k, v in keep.items():
                setattr(monitor, k, v)


def test_files_put_inside_an_assignment_are_saved_and_listed():
    """The instructor's files on an assignment page are course files: saved in the course's Assignments folder and
    listed in Updates. Silently for an assignment looked at for the first time; a file added later is pushed."""
    from lxml import html as lxml_html
    from uninotifier.monitor import attachments, notify

    def li(href, when="6 November 2026, 6:32 PM"):
        return (f'<li><div><div class="fileuploadsubmission"><a href="{href}">x</a></div>'
                f'<div class="fileuploadsubmissiontime">{when}</div></div></li>')

    base = f"{moodle.BASE_URL}/pluginfile.php/7/mod_assign"
    brief = li(f"{base}/introattachment/0/Brief%201.docx?forcedownload=1")
    data_set = li(f"{base}/introattachment/0/data.csv?forcedownload=1")
    others = (li(f"{moodle.BASE_URL}/pluginfile.php/7/assignsubmission_file/submission_files/1/mine.docx")
              + li("https://elsewhere.example/pluginfile.php/7/mod_assign/introattachment/0/x.docx"))
    page = f"<html><ul>{brief}{others}</ul></html>"
    found = moodle.page_files(lxml_html.fromstring(page))
    assert [name for name, _, _ in found] == ["Brief 1.docx"], "only the instructor's own files, only from Moodle"
    again = moodle.page_files(lxml_html.fromstring(page.replace("6:32 PM", "7:00 PM")))
    assert found[0][2] != again[0][2], "a file uploaded again under its name is a new file"

    class Response:
        def __init__(self, url, body, kind):
            self.url, self.ok, self._body, self.headers = url, body is not None, body or b"", {"content-type": kind}

        def body(self):
            return self._body

        def text(self):
            return self._body.decode()

    class Site:
        def __init__(self):
            self.request, self.pages, self.files, self.asked = self, {}, {}, []

        def get(self, url, timeout=0):
            self.asked.append(url)
            if url in self.pages:
                return Response(url, self.pages[url].encode(), "text/html")
            return Response(url, self.files.get(url.split("?")[0].rsplit("/", 1)[-1]), "application/octet-stream")

    site = Site()
    url = f"{moodle.BASE_URL}/mod/assign/view.php?id=1"
    item = {"type": "assign", "name": "Assignment 1", "course": "20261-Big Data-AllSec-3-", "url": url, "cmid": "1"}
    content = {"5-1": item, "5-2": {**item, "type": "resource", "url": "https://x/r"}}
    site.pages[url], site.files["Brief%201.docx"] = page, b"the brief"
    kept, sent, saved = [], [], {}
    keep = notify.notifier.send_message, notify.feed.record, notify.feed.recent
    notify.notifier.send_message = lambda text, photo=None: sent.append(text) or True
    notify.feed.record = lambda kind, text, link=None, extra=None: kept.append((text, link, extra)) or True
    notify.feed.recent = lambda limit=0: [{"url": link, **extra} for _, link, extra in kept]
    moodle.PAGE_FILES.clear()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            old_root = notify.archive.ARCHIVE_ROOT, notify.archive._ARCHIVE_ROOT_RESOLVED
            notify.archive.ARCHIVE_ROOT = Path(tmp)
            notify.archive._ARCHIVE_ROOT_RESOLVED = Path(tmp).resolve()
            try:
                # an assignment already on Moodle when this is first looked for: saved, listed, no notification
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                folder = Path(tmp) / "Big Data" / notify.archive.ASSIGNMENTS
                assert (folder / "Brief 1.docx").read_bytes() == b"the brief"
                (text, link, extra), = kept
                assert not sent and extra["silent"] and link == url and extra["file"].endswith("Brief 1.docx"), extra
                assert "*Assignment File*" in text and "Brief 1.docx" in text and "Assignment 1" in text, text

                # looked at already: its page is not asked for again unless this run read it anyway
                site.asked.clear()
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                assert site.asked == [] and len(kept) == 1, site.asked

                # a file added later, seen while the submission status was read: saved and pushed
                moodle.PAGE_FILES[url] = moodle.page_files(lxml_html.fromstring(f"<html><ul>{brief}{data_set}</ul></html>"))
                site.files["data.csv"] = None                          # Moodle does not answer this time
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                assert len(kept) == 1 and not sent, "a file that did not download is not announced"
                site.files["data.csv"] = b"a,b"
                site.asked.clear()
                site.pages[url] = f"<html><ul>{brief}{data_set}</ul></html>"
                attachments.tell(saved, content, attachments.fetch(site, content, saved))       # tried again
                assert (folder / "data.csv").read_bytes() == b"a,b" and len(kept) == 2, kept
                assert len(sent) == 1 and "data.csv" in sent[0], "added later: pushed, even when saved on a later try"
                assert not any("Brief" in asked for asked in site.asked), "what was saved is not downloaded again"
                third = li(f"{base}/introattachment/0/more.pdf")
                moodle.PAGE_FILES[url] = moodle.page_files(lxml_html.fromstring(f"<html><ul>{third}</ul></html>"))
                site.files["more.pdf"] = b"%PDF"
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                assert len(sent) == 2 and "more.pdf" in sent[1] and not kept[-1][2].get("silent"), sent

                # whatever its name says, an assignment's file is filed with the assignments; a push that is not kept
                # is tried again
                named = li(f"{base}/introattachment/0/Final%20Project%20test%20data.csv")
                moodle.PAGE_FILES[url] = moodle.page_files(lxml_html.fromstring(f"<html><ul>{named}</ul></html>"))
                site.files["Final%20Project%20test%20data.csv"] = b"x"
                notify.notifier.send_message = lambda text, photo=None: False
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                assert (folder / "Final Project test data.csv").is_file(), list(folder.iterdir())
                notify.notifier.send_message = lambda text, photo=None: sent.append(text) or True
                site.pages[url] = f"<html><ul>{named}</ul></html>"
                attachments.tell(saved, content, attachments.fetch(site, content, saved))
                assert len(sent) == 3 and "Final Project" in sent[2], sent

                # a new install: the files are saved, Updates does not start with a list of them
                before, fresh = len(kept), {}
                attachments.tell(fresh, content, attachments.fetch(site, content, fresh), first_run=True)
                assert len(kept) == before and len(sent) == 3 and fresh["attachments"]["5-1"], fresh

                def check(state, at):
                    site.asked.clear()
                    attachments.tell(state, content, attachments.fetch(site, content, state, now=at), now=at)
                    return len(site.asked)

                # one that never downloads, or a page that never opens, is asked a few times, then rarely: never every run
                never = f"<html><ul>{li(base + '/introattachment/0/never.zip')}</ul></html>"
                for page_now in (never, None):
                    stuck = {}
                    site.pages.pop(url, None)
                    if page_now:
                        site.pages[url] = page_now
                    asked = [check(stuck, 1000 + run) for run in range(attachments.TRIES + 3)]
                    assert all(asked[:attachments.TRIES]) and not any(asked[attachments.TRIES:]), asked
                    assert check(stuck, 1000 + attachments.LATER + 60), "and again hours later"

                # a file that failed and is gone from the page is forgotten: the page is not asked for it any more
                gone = {}
                site.pages[url] = never
                check(gone, 1)
                site.pages[url] = f"<html><ul>{brief}</ul></html>"
                assert check(gone, 2) == 2 and check(gone, 3) == 0, gone

                # a page read for a late submission carries its files too, and no address may climb out of its folder
                moodle.PAGE_FILES.clear()
                site.pages[url] = f'<html><div class="submissionstatustable">x</div><ul>{brief}</ul></html>'
                moodle.fetch_submission_state(site, url)
                assert [name for name, _, _ in moodle.PAGE_FILES[url]] == ["Brief 1.docx"], moodle.PAGE_FILES
                climbing = li(f"{base}/introattachment/0/%2E%2E/%2E%2E/x.php")
                assert moodle.page_files(lxml_html.fromstring(f"<html><ul>{climbing}</ul></html>")) == []
            finally:
                notify.archive.ARCHIVE_ROOT, notify.archive._ARCHIVE_ROOT_RESOLVED = old_root
    finally:
        notify.notifier.send_message, notify.feed.record, notify.feed.recent = keep
        moodle.PAGE_FILES.clear()


def test_a_page_that_could_not_be_read_is_not_an_edit():
    """A Page's own text is a second request. When only that one fails (the university drops the connection), the
    item keeps the wording and fingerprint of the last good read: otherwise it is told as edited, and again when it
    reads well. One never read before is left without a fingerprint, to be baselined silently."""
    from uninotifier.monitor import scan

    course_page = ('<ul><li data-for="cmitem" data-id="7"><div class="activity-altcontent">'
                   '<p>Description of the page</p></div></li></ul>')

    class Response:
        def __init__(self, url, body):
            self.url, self.ok, self._body = url, True, body

        def text(self):
            return self._body

    class Site:
        def __init__(self, own):
            self.request, self.own = self, own

        def get(self, url, timeout=30000):
            if "/course/view.php" in url:
                return Response(url, course_page)
            if isinstance(self.own, Exception):
                raise self.own
            return Response(url, self.own)

    def read(own):
        content = {"1-7": {"name": "Syllabus", "type": "page", "cmid": "7", "course": "C",
                           "url": "https://elearning.zuj.edu.jo/mod/page/view.php?id=7"}}
        keep = moodle._swallowed
        moodle._swallowed = lambda *a, **k: None
        try:
            moodle.enrich_with_page(Site(own), "1", "C", content, {})
        finally:
            moodle._swallowed = keep
        return content

    good = '<div role="main"><div class="box generalbox"><p>The page itself</p></div></div>'
    before = read(good)
    assert "The page itself" in before["1-7"]["text"]
    for broken in (ConnectionError("reset"), ""):                          # dropped, or an empty answer
        now = read(broken)
        scan.keep_unread(now, before)
        assert {k: now["1-7"][k] for k in ("text", "hash", "hv")} == {k: before["1-7"][k] for k in ("text", "hash", "hv")}
        assert scan.edited_items({"content": before}, now) == [], "not an edit"
        new = read(broken)
        scan.keep_unread(new, {})
        assert "hash" not in new["1-7"] and "_unread" not in new["1-7"], "baselined by the next good read"
