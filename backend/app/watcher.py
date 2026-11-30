"""Polls watched sections in the background while the server runs."""
import subprocess
import sys
import threading
import time
from collections import defaultdict

from sqlalchemy import func, select

from app.cache import put
from app.database import SessionLocal
from app.ingestion.ingest import ingest_courses
from app.models import CacheEntry, Watch

DEFAULTS = {"desktop_notifications": False, "interval": 60}
MAX_BACKOFF = 600
BROWSER_IDLE = 60
NOTIFY = {"opened", "waitlist_opened", "reserved_opened", "cancelled", "almost_full", "filled", "waitlist_moved"}
SCRIPT = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"\nend run'


def load_settings(db):
    entry = db.get(CacheEntry, "settings", populate_existing=True)
    return {**DEFAULTS, **(entry.value if entry else {})}


def save_settings(db, **changes):
    settings = {**load_settings(db), **{k: v for k, v in changes.items() if v is not None}}
    put(db, "settings", settings)
    return settings


def desktop_supported():
    return sys.platform == "darwin"


def notify(title, body):
    if desktop_supported():
        # Text travels as arguments, never as part of the script.
        subprocess.run(["osascript", "-e", SCRIPT, title, body], timeout=10, capture_output=True, check=False)


class Watcher:
    def __init__(self, sessions=SessionLocal):
        self.sessions = sessions
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.thread = None
        self.last_poll = self.next_poll = self.error = None
        self.failures = 0
        self.browser_seen = 0.0

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True, name="seat-watcher")
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=2)

    def nudge(self):
        """Re-read watches and settings now."""
        self.wake.set()

    def run(self):
        while not self.stop_event.is_set():
            delay, watching = 60, False
            try:
                with self.sessions() as db:
                    delay = load_settings(db)["interval"]
                    watching = bool(db.scalar(select(func.count()).select_from(Watch)))
                    due = self.next_poll is None or time.time() >= self.next_poll
                    if watching and due:
                        self.poll(db)
                        self.next_poll = time.time() + self.delay(delay)
            except Exception as exc:  # The thread must survive anything, including a locked database.
                self.failed(exc)
                self.next_poll = time.time() + self.delay(delay)
            if not watching and not self.failures:
                self.next_poll = None
            remaining = max(1, self.next_poll - time.time()) if self.next_poll else 3600
            self.wake.wait(remaining)
            self.wake.clear()

    def delay(self, interval):
        return min(MAX_BACKOFF, interval * 2 ** self.failures) if self.failures else interval

    def failed(self, exc):
        self.failures = min(self.failures + 1, 8)
        self.error = f"UCR could not be reached ({type(exc).__name__}). Retrying automatically."

    def poll(self, db):
        terms, watched = defaultdict(set), set()
        for watch in db.scalars(select(Watch)):
            terms[watch.term_code].add(watch.course_code)
            watched.add((watch.term_code, watch.crn))
        events = []
        try:
            for term, codes in terms.items():
                events += ingest_courses(db, sorted(codes), term)
        except Exception as exc:
            db.rollback()
            self.failed(exc)
        else:
            self.failures, self.error = 0, None
            self.last_poll = time.time()
        self.announce(db, [e for e in events if (e.term_code, e.crn) in watched and e.kind in NOTIFY])
        return events

    def announce(self, db, events):
        # An open tab shows its own notifications; don't send every alert twice.
        if not events or not load_settings(db)["desktop_notifications"] or time.time() - self.browser_seen < BROWSER_IDLE:
            return
        for event in events[:5]:
            notify(event.label, f"{event.detail} (CRN {event.crn})")

    def status(self, db):
        settings = load_settings(db)
        return {"watching": db.scalar(select(func.count()).select_from(Watch)), "interval": settings["interval"],
                "last_poll": self.last_poll, "next_poll": self.next_poll, "error": self.error,
                "desktop_notifications": settings["desktop_notifications"],
                "desktop_supported": desktop_supported()}


watcher = Watcher()
