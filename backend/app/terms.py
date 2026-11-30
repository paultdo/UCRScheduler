"""Registration terms, and the finals matrix that depends on them."""
import re
import threading
import time
from datetime import date

from app.cache import cached
from app.finals import fetch_matrix
from app.scraper.client import client_for

QUARTER_NAMES = {"10": "Winter", "20": "Spring", "30": "Summer", "40": "Fall"}
_matrix_retry_at = 0.0
_matrix_lock = threading.Lock()


def term_label(code):
    return f"{QUARTER_NAMES.get(code[4:], 'Term')} {code[:4]}"


def upcoming_term(today: date) -> str:
    """The term students are most likely planning, used only when UCR is unreachable."""
    if today.month >= 10:
        return f"{today.year + 1}10"
    quarter = "10" if today.month == 1 else "20" if today.month <= 4 else "40"
    return f"{today.year}{quarter}"


def parse_terms(rows):
    return [{"code": r["code"], "label": re.sub(r"\s*\(view only\)\s*$", "", r["description"], flags=re.I),
             "view_only": "view only" in r["description"].casefold()} for r in rows]


def get_terms(db):
    fetch = lambda: parse_terms(client_for("lookup").lookup("getTerms", limit=14))
    try:
        terms, stale = cached(db, "terms", 6 * 3600, fetch)
    except Exception:
        code = upcoming_term(date.today())
        return {"terms": [{"code": code, "label": term_label(code), "view_only": False}], "default": code, "stale": True}
    default = next((t["code"] for t in terms if not t["view_only"]), terms[0]["code"] if terms else None)
    return {"terms": terms, "default": default, "stale": stale}


def get_matrix(db):
    """Finals are a bonus: when the registrar's page is unreadable, go without them."""
    global _matrix_retry_at
    with _matrix_lock:
        if time.time() < _matrix_retry_at:
            return None
        try:
            return cached(db, "finals", 24 * 3600, fetch_matrix)[0]
        except Exception:
            _matrix_retry_at = time.time() + 300
            return None
