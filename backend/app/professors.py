"""Read public RMP search data, matching only unique UCR instructor names."""
from concurrent.futures import ThreadPoolExecutor, wait
import json
import math
import re
import time
import unicodedata
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup
from sqlalchemy import JSON, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.cache import write_lock
from app.database import Base

BASE_URL = "https://www.ratemyprofessors.com"
SCHOOL_ID = 1076
MAX_LOOKUPS = 40


class ProfessorCache(Base):
    __tablename__ = "professor_cache"
    name: Mapped[str] = mapped_column(String(200), primary_key=True)
    result: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[float] = mapped_column(Float)


def normalize_instructor(name: str) -> str:
    return " ".join(name.casefold().split())


def display_name(name):
    if "," in name:
        last, first = name.split(",", 1)
        return " ".join((first + " " + last).split())
    return " ".join(name.split())


def name_key(name):
    name = unicodedata.normalize("NFKD", display_name(name)).casefold()
    return " ".join("".join(c for c in name if c.isalnum() or c.isspace()).split())


def without_middle(name):
    """First given name plus the whole last name, for Banner-style `Last, First Middle`."""
    if "," not in name:
        return None
    last, given = name.split(",", 1)
    given = name_key(given).split()
    return (given[0], name_key(last)) if given else None


def search_url(name):
    return f"{BASE_URL}/search/professors/{SCHOOL_ID}?{urlencode({'q': display_name(name)})}"


def parse_rating(html, name):
    soup = BeautifulSoup(html, "html.parser")
    script = next((s.get_text() for s in soup.find_all("script")
                   if "window.__RELAY_STORE__" in s.get_text()), None)
    if script is None:
        raise ValueError("RMP search data is missing")
    match = re.search(r"window\.__RELAY_STORE__\s*=\s*", script)
    if not match:
        raise ValueError("RMP search data is missing")
    store = json.JSONDecoder().raw_decode(script[match.end():])[0]
    if not isinstance(store, dict):
        raise ValueError("Invalid RMP search data")
    exact, relaxed, key = [], [], without_middle(name)
    for teacher in store.values():
        if not isinstance(teacher, dict) or teacher.get("__typename") != "Teacher":
            continue
        school = store.get((teacher.get("school") or {}).get("__ref"), {})
        if school.get("legacyId") != SCHOOL_ID:
            continue
        first, last = teacher.get("firstName") or "", teacher.get("lastName") or ""
        if name_key(f"{first} {last}") == name_key(name):
            exact.append(teacher)
        elif key and without_middle(f"{last}, {first}") == key:
            relaxed.append(teacher)
    # Banner often includes a middle name RMP lacks. Accept that only when unique.
    candidates = exact or relaxed
    if len(candidates) != 1:
        return {"status": "ambiguous" if candidates else "not_found"}
    teacher = candidates[0]
    score, reviews, identifier = teacher.get("avgRating"), teacher.get("numRatings"), teacher.get("legacyId")
    if not isinstance(identifier, int) or identifier <= 0:
        raise ValueError("Invalid professor id")
    result = {"url": f"{BASE_URL}/professor/{identifier}", "num_ratings": reviews,
              "matched_name": f"{teacher['firstName']} {teacher['lastName']}"}
    for key, source in (("difficulty", "avgDifficulty"), ("would_take_again", "wouldTakeAgainPercent")):
        value = teacher.get(source)
        # RMP reports -1 when it has too few answers.
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 and math.isfinite(value):
            result[key] = round(value, 1)
    if not isinstance(reviews, int) or reviews < 0:
        raise ValueError("Invalid review count")
    if reviews == 0:
        return dict(result, status="unrated")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score) or not 1 <= score <= 5:
        raise ValueError("Invalid professor score")
    return dict(result, status="matched", score=score)


def fetch_rating(name):
    try:
        response = requests.get(search_url(name), headers={"User-Agent": "Mozilla/5.0"}, timeout=(3, 6))
        response.raise_for_status()
        return dict(parse_rating(response.text, name), fetched_at=time.time())
    except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
        return {"status": "unavailable"}


def is_person(name):
    return bool(name) and not re.search(r"\b(staff|tba|to be announced)\b", name.casefold())


def get_professor_ratings(db, names, budget=7.0):
    """Cached ratings, plus as many new lookups as fit in `budget` seconds."""
    results, pending = {}, []
    now = time.time()
    for name in dict.fromkeys(n for n in names if is_person(n)):
        cached = db.get(ProfessorCache, normalize_instructor(name), populate_existing=True)
        if cached and cached.expires_at > now:
            results[name] = dict(cached.result)
        else:
            pending.append(name)
    if pending:
        pool = ThreadPoolExecutor(max_workers=8)
        futures = {pool.submit(fetch_rating, name): name for name in pending[:MAX_LOOKUPS]}
        done, _ = wait(futures, timeout=budget)
        pool.shutdown(wait=False, cancel_futures=True)
        with write_lock:
            for future in done:
                name, result = futures[future], future.result()
                cached = db.get(ProfessorCache, normalize_instructor(name))
                if result["status"] == "unavailable" and cached and cached.result.get("score") is not None:
                    result = dict(cached.result, status="stale")
                ttl = 300 if result["status"] in {"unavailable", "stale"} else 86400
                db.merge(ProfessorCache(name=normalize_instructor(name), result=result, expires_at=now + ttl))
                results[name] = dict(result)
            db.commit()
        for name in pending:
            results.setdefault(name, {"status": "deferred"})
    for name, result in results.items():
        result["search_url"] = search_url(name)
    return results
