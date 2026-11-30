from app.models.meeting import Meeting
from app.scraper.parser import DAYS


def meetings_conflict(a: Meeting, b: Meeting) -> bool:
    if not (a.begin_time and a.end_time and b.begin_time and b.end_time):
        return False
    if a.start_date and b.end_date and (a.start_date > b.end_date or (b.start_date and a.end_date and b.start_date > a.end_date)):
        return False
    return (any(getattr(a, d) and getattr(b, d) for d in DAYS)
            and a.begin_time < b.end_time and b.begin_time < a.end_time)
