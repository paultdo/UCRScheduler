"""Read public RMP search data, matching only unique UCR instructor names."""
from concurrent.futures import ThreadPoolExecutor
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

from app.database import Base
from app.scheduler.ranker import normalize_instructor

BASE_URL = "https://www.ratemyprofessors.com"
SCHOOL_ID = 1076


class ProfessorCache(Base):
    __tablename__ = "professor_cache"
    name: Mapped[str] = mapped_column(String(200), primary_key=True)
    result: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[float] = mapped_column(Float)


def display_name(name):
    if "," in name:
        last, first = name.split(",", 1)
        return " ".join((first + " " + last).split())
    return " ".join(name.split())


def name_key(name):
    name = unicodedata.normalize("NFKD", display_name(name)).casefold()
    return " ".join("".join(c for c in name if c.isalnum() or c.isspace()).split())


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
    candidates = []
    for teacher in store.values():
        if not isinstance(teacher, dict) or teacher.get("__typename") != "Teacher":
            continue
        school = store.get((teacher.get("school") or {}).get("__ref"), {})
        if school.get("legacyId") != SCHOOL_ID:
            continue
        full_name = f"{teacher.get('firstName', '')} {teacher.get('lastName', '')}"
        if name_key(full_name) == name_key(name):
            candidates.append(teacher)
    if len(candidates) != 1:
        return {"status": "ambiguous" if candidates else "not_found"}
    teacher = candidates[0]
    score, reviews, identifier = teacher.get("avgRating"), teacher.get("numRatings"), teacher.get("legacyId")
    if not isinstance(identifier, int) or identifier <= 0:
        raise ValueError("Invalid professor id")
    result = {"url": f"{BASE_URL}/professor/{identifier}", "num_ratings": reviews,
              "matched_name": f"{teacher['firstName']} {teacher['lastName']}"}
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


def get_professor_ratings(db, names):
    results, pending = {}, []
    now = time.time()
    for name in names:
        cached = db.get(ProfessorCache, normalize_instructor(name))
        if cached and cached.expires_at > now:
            results[name] = dict(cached.result)
        else:
            pending.append(name)
    # Bound work for unusually large searches; subsequent requests fill the cache.
    batch = pending[:32]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, result in zip(batch, pool.map(fetch_rating, batch)):
            cached = db.get(ProfessorCache, normalize_instructor(name))
            if result["status"] == "unavailable" and cached and cached.result.get("score") is not None:
                result = dict(cached.result, status="stale")
            ttl = 300 if result["status"] in {"unavailable", "stale"} else 86400
            db.merge(ProfessorCache(name=normalize_instructor(name), result=result, expires_at=now + ttl))
            results[name] = result
    if batch:
        db.commit()
    for name in pending[32:]:
        results[name] = {"status": "deferred"}
    for name, result in results.items():
        result["search_url"] = search_url(name)
    return results
