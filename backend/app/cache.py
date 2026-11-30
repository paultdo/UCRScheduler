"""Small persistent cache for slow-changing upstream data."""
import threading
import time

from app.models.tracking import CacheEntry

# Serialises check-then-insert writes from request threads and the watcher.
write_lock = threading.RLock()


def cached(db, key, ttl, fetch, errors=(Exception,)):
    """Return (value, stale). Falls back to the last good value when fetching fails."""
    entry = db.get(CacheEntry, key)
    if entry and time.time() - entry.fetched_at < ttl:
        return entry.value, False
    try:
        value = fetch()
    except errors:
        if entry:
            return entry.value, True
        raise
    put(db, key, value)
    return value, False


def put(db, key, value):
    with write_lock:
        db.merge(CacheEntry(key=key, value=value, fetched_at=time.time()))
        db.commit()
