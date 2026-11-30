"""Client for UCR's public (no-login) class search."""
import re
import threading
import time
from html import unescape

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://registrationssb.ucr.edu/StudentRegistrationSsb/ssb"
PAGE_SIZE = 500
SESSION_TTL = 600

DETAIL_ENDPOINTS = {
    "description": "getCourseDescription",
    "prerequisites": "getSectionPrerequisites",
    "corequisites": "getCorequisites",
    "restrictions": "getRestrictions",
    "fees": "getFees",
}


class UpstreamError(RuntimeError):
    """UCR answered, but not with usable data."""


class BannerClient:
    """One Banner web session. Banner keeps the selected term server-side, so a
    session is bound to a term and its searches must not interleave."""

    def __init__(self):
        self.session = requests.Session()
        self.token = None
        self.term = None
        self.selected_at = 0.0
        self.lock = threading.RLock()

    def start_session(self):
        response = self.session.get(f"{BASE_URL}/classSearch/classSearch", timeout=30)
        response.raise_for_status()
        meta_tag = BeautifulSoup(response.text, "html.parser").find("meta", attrs={"name": "synchronizerToken"})
        if not meta_tag:
            raise UpstreamError("Could not find synchronizer token")
        self.token = meta_tag["content"]

    def select_term(self, term_code: str):
        response = self._request("POST", "/term/search", params={"mode": "search"}, data={"term": term_code})
        self.term, self.selected_at = term_code, time.time()
        return response

    def reset(self):
        """Start the next search on a brand-new session."""
        self.term = None

    def _request(self, method, path, **kwargs):
        response = self.session.request(method, f"{BASE_URL}{path}", timeout=45,
                                        headers={"X-Synchronizer-Token": self.token or ""}, **kwargs)
        response.raise_for_status()
        return response

    def _prepare(self, term_code):
        if self.term == term_code and time.time() - self.selected_at < SESSION_TTL:
            # Banner repeats the previous search's results unless it is reset.
            self._request("POST", "/classSearch/resetDataForm")
            return
        self.session = requests.Session()
        self.start_session()
        self.select_term(term_code)

    def search(self, term_code: str, **filters) -> list[dict]:
        """All sections matching `filters` (Banner form fields such as txt_subject)."""
        with self.lock:
            for attempt in (1, 2):
                try:
                    self._prepare(term_code)
                    return self._search_pages(term_code, filters)
                except (requests.RequestException, UpstreamError, ValueError):
                    self.reset()  # Sessions expire without warning; retry once on a new one.
                    if attempt == 2:
                        raise

    def _search_pages(self, term_code, filters):
        data = []
        while True:
            params = {**filters, "txt_term": term_code, "pageOffset": len(data), "pageMaxSize": PAGE_SIZE}
            page = self._request("GET", "/searchResults/searchResults", params=params).json()
            if not isinstance(page, dict) or not page.get("success", True) or "totalCount" not in page:
                raise UpstreamError("UCR returned an unusable search response")
            rows = page.get("data") or []
            data += rows
            if len(data) >= page["totalCount"]:
                return data
            if not rows:
                raise UpstreamError("UCR returned an incomplete page of course data")

    def search_subject(self, subject, term_code):
        return self.search(term_code, txt_subject=subject)

    def search_courses(self, codes, term_code):
        return self.search(term_code, txt_subjectcoursecombo=",".join(codes))

    def lookup(self, name: str, term_code: str = "", query: str = "", limit: int = 500) -> list[dict]:
        """Banner's select-box data: getTerms, get_subject, get_attribute, ..."""
        with self.lock:
            params = {"searchTerm": query, "offset": 1, "max": limit}
            if term_code:
                params["term"] = term_code
            rows = self.session.get(f"{BASE_URL}/classSearch/{name}", params=params, timeout=30)
            rows.raise_for_status()
            rows = rows.json()
            if not isinstance(rows, list):
                raise UpstreamError("UCR returned an unusable list")
            return [{"code": r["code"], "description": unescape(r["description"]).strip()} for r in rows]

    def section_details(self, term_code: str, crn: str) -> dict:
        with self.lock:
            result = {}
            for key, endpoint in DETAIL_ENDPOINTS.items():
                response = self.session.post(f"{BASE_URL}/searchResults/{endpoint}", timeout=30,
                                             data={"term": term_code, "courseReferenceNumber": crn})
                response.raise_for_status()
                result[key] = clean_detail(key, response.text)
            return result


def clean_detail(key: str, html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.find_all(["h3", "h4", "thead", "script", "style"]):
        node.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    lines = [" ".join(line.split()) for line in soup.get_text("\n").splitlines()]
    text = "\n".join(line for line in lines if line)
    lowered = text.casefold()
    if not text or "information is available" in lowered or "information available" in lowered:
        return None
    if key == "prerequisites":
        lines = [l for l in text.splitlines()
                 if not l.startswith(("Catalog Prerequisites", "Area Prerequisites", "Prerequisites:"))]
        text = " ".join(lines).replace("Course or Test: ", "").replace("May not be taken concurrently.", "")
        text = re.sub(r"\s*Minimum Grade of (\S+)", r" with \1 or better", text)
        text = re.sub(r"\s+", " ", text).replace("( ", "(").replace(" )", ")").strip()
    return text or None


_clients: dict[str, BannerClient] = {}
_clients_lock = threading.Lock()


def client_for(purpose: str) -> BannerClient:
    """Shared sessions, so a slow catalog crawl never delays live seat counts."""
    with _clients_lock:
        return _clients.setdefault(purpose, BannerClient())
