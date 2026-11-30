"""Final exam times from the registrar's published matrix.

The registrar assigns finals by lecture meeting pattern, so most finals are known
before the term starts. Anything the matrix does not cover stays unknown.
"""
import re
from datetime import datetime

import requests
from bs4 import BeautifulSoup

from app.scraper.parser import DAYS

URL = "https://registrar.ucr.edu/registering/plan-for-final-exams"
LETTERS = dict(zip(DAYS, "MTWRFSU"))
QUARTERS = {"Winter": "10", "Spring": "20", "Fall": "40"}
LANGUAGES = {"ARBC", "CHN", "FREN", "GER", "ITAL", "JPN", "KOR", "LATN", "PORT", "RUSN", "SPN", "TAG", "VNM", "GRK"}

TIME = re.compile(r"(\d{1,2}):(\d{2})\s*([ap])\.?\s*m", re.I)
DATE = re.compile(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s+([A-Z][a-z]+ \d{1,2})")


def minutes(match):
    hour, minute, half = match
    return (int(hour) % 12 + (12 if half.lower() == "p" else 0)) * 60 + int(minute)


def parse_slot(text, year):
    """`Monday, March 15, 8:00 a.m. - 11:00 a.m.` → date plus minutes."""
    date, times = DATE.search(text), TIME.findall(text)
    if not date or len(times) < 2:
        return None
    try:
        day = datetime.strptime(f"{date.group(1)} {year}", "%B %d %Y").date()
    except ValueError:
        return None
    return {"date": day.isoformat(), "start": minutes(times[0]), "end": minutes(times[1])}


def parse_course_list(text):
    """`CHEM 001A, 001B` → [CHEM001A, CHEM001B]."""
    codes, subject = [], None
    for part in re.split(r"[,&]", text):
        match = re.search(r"(?:([A-Z]{2,5})\s+)?(\d{2,3})([A-Z]{0,2})", part)
        if match:
            subject = match.group(1) or subject
            if subject:
                codes.append(f"{subject}{match.group(2)}{match.group(3)}")
    return codes


def parse_matrix(html):
    """{term_code: {"patterns": {"MWF|600": slot}, "courses": {code: slot}, "languages": slot}}"""
    result = {}
    for table in BeautifulSoup(html, "html.parser").find_all("table"):
        heading = table.find_previous(["h2", "h3", "h4"], string=None)
        term = None
        while heading is not None and not term:
            term = re.fullmatch(r"(Fall|Winter|Spring) (\d{4})", " ".join(heading.get_text().split()))
            heading = heading.find_previous(["h2", "h3", "h4"])
        if not term:
            continue
        quarter, year = term.groups()
        entry = result.setdefault(f"{year}{QUARTERS[quarter]}", {"patterns": {}, "courses": {}, "languages": None})
        for row in table.find_all("tr"):
            cells = [" ".join(c.get_text(" ").split()) for c in row.find_all(["td", "th"])]
            if len(cells) != 3:
                continue
            first, second, third = cells
            if re.fullmatch(r"[MTWRFS]{1,5}", first):
                slot = parse_slot(third, year)
                starts = [minutes(m) for m in TIME.findall(second)][::2]
                if slot and starts:
                    key = f"{first}|{'/'.join(map(str, sorted(starts)))}"
                    ends = [minutes(m) for m in TIME.findall(second)][1::2]
                    entry["patterns"].setdefault(key, slot)
                    entry["patterns"][f"{key}-{'/'.join(map(str, sorted(ends)))}"] = slot
            else:
                slot = parse_slot(f"{second}, {third}", year)
                if slot and "LANGUAGE" in first.upper():
                    entry["languages"] = slot
                elif slot:
                    for code in parse_course_list(first):
                        entry["courses"][code] = slot
    if not result:
        raise ValueError("The registrar's finals page no longer has a readable matrix")
    return result


def fetch_matrix():
    response = requests.get(URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    response.raise_for_status()
    return parse_matrix(response.text)


def final_for(section, code, matrix):
    """The final for a lecture section, or None when the matrix does not determine it."""
    term = (matrix or {}).get(section.term_code)
    if not term or not is_primary(section):
        return None
    if code in term["courses"]:
        return dict(term["courses"][code], source="special")
    subject, number = re.match(r"([A-Z]+)(\d+)", code).groups()
    if term["languages"] and subject in LANGUAGES and int(number) <= 25:
        return dict(term["languages"], source="special")
    timed = [m for m in section.meetings if m.begin_time and m.end_time]
    if not timed:
        return None
    to_minutes = lambda t: t.hour * 60 + t.minute
    days = "".join(LETTERS[d] for d in DAYS if any(getattr(m, d) for m in timed))
    starts = "/".join(map(str, sorted({to_minutes(m.begin_time) for m in timed})))
    ends = "/".join(map(str, sorted({to_minutes(m.end_time) for m in timed})))
    slot = term["patterns"].get(f"{days}|{starts}-{ends}") or term["patterns"].get(f"{days}|{starts}")
    return dict(slot, source="matrix") if slot else None


def is_primary(section):
    """Only lecture-like sections have finals; linked discussions and labs do not."""
    kind = section.scheduleTypeDescription.casefold()
    if section.link_type:
        return section.link_type == "L" or "lecture" in kind
    return "lecture" in kind
