"""
Writing a state file so that a power cut or a forced restart cannot leave it
half-written: the data goes to a temporary file next to it, is flushed to the
disk, and only then replaces the real file in one step. (Without the flush,
Windows may replace the file with one the disk has not filled in yet, and a
power loss leaves it empty.) Windows also refuses the replace while another
process has the file open — the bot reading it, an antivirus scan — so the
replace is tried again for a few seconds before it gives up.
"""

import contextlib
import json
import os
import re
import threading
import time
from pathlib import Path

LOCK_STALE_SECONDS = 10      # a write lock this old belongs to a process that died holding it
LOCK_WAIT_SECONDS = 15       # longer than LOCK_STALE_SECONDS: a dead holder's lock is always taken over in time
REPLACE_TRIES = 6            # a replace Windows refuses (the file is open elsewhere) is tried this often,
REPLACE_WAIT = 0.25          # waiting 0.25, 0.5, … s in between (about 4 s in all; a reader holds it for ms)


def write_text_atomic(path: Path, text: str) -> None:
    path = Path(path)
    # A temporary file of this writer's own: the bot and a check write some of the same files, and
    # with one shared name each could cut short the other's half-written copy or find it moved away.
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(REPLACE_WAIT * (attempt + 1))
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()                      # a write that failed leaves nothing behind
        raise


_LEFTOVER = re.compile(r"~\d+\.\d+\.tmp\Z")


def is_leftover(path: Path) -> bool:
    """A temporary file of write_bytes_atomic that a power cut or a scanner left behind: never a file of yours."""
    return bool(_LEFTOVER.match(Path(path).name))


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """A binary file (a picture, a course file) written the same way: complete or not there at all."""
    path = Path(path)
    # a short name of its own: a course file's long name plus a suffix could pass Windows' path limit
    tmp = path.with_name(f"~{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(REPLACE_WAIT * (attempt + 1))
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def write_json_atomic(path: Path, data) -> None:
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2))


@contextlib.contextmanager
def write_lock(path: Path, wait: float = LOCK_WAIT_SECONDS):
    """`with write_lock(file):` — one writer at a time across processes (the monitor saving
    its state, the bot changing one field of it). Held for milliseconds: it guards a single
    read-modify-write, never a whole run. Raises TimeoutError when it cannot be had in time."""
    lock = Path(path).with_name(Path(path).name + ".lock")
    deadline = time.monotonic() + wait
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
                    lock.unlink(missing_ok=True)          # its holder died mid-write
                    continue
            except OSError:
                continue                                  # released in the meantime
            if time.monotonic() >= deadline:
                raise TimeoutError(f"{lock.name} is held by another process")
            time.sleep(0.02)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


_read_cache: dict = {}
_read_lock = threading.Lock()
FRESH_SECONDS = 2        # a file changed this recently is always read again: the clock ticks ~15 ms on Windows


def read_json_cached(path: Path):
    """The parsed JSON in `path`, parsed again only when the file's modification time or size changed (a file changed
    in the last two seconds is always read again). Returns a private copy; raises like `json.loads` and
    `Path.read_text` (FileNotFoundError, OSError, ValueError) when the file is missing or unreadable."""
    info = path.stat()
    key = (info.st_mtime_ns, info.st_size)
    with _read_lock:
        hit = _read_cache.get(path)
        if hit is not None and hit[0] == key and time.time() - info.st_mtime >= FRESH_SECONDS:
            return json.loads(hit[1])
    text = path.read_text(encoding="utf-8")
    value = json.loads(text)
    with _read_lock:
        _read_cache[path] = (key, text)
    return value
