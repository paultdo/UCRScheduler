from datetime import date, datetime, time
from html import unescape
from time import time as timestamp

from app.models.section import Section
from app.models.meeting import Meeting

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def parse_time(time_string: str) -> time | None:
    if not time_string:
        return None
    return time(int(time_string[0:2]), int(time_string[2:]))


def parse_date(value: str | None) -> date | None:
    try:
        return datetime.strptime(value, "%m/%d/%Y").date() if value else None
    except ValueError:
        return None


def parse_units(data: dict) -> tuple[float | None, float | None]:
    low, high, fixed = (data.get(k) for k in ("creditHourLow", "creditHourHigh", "creditHours"))
    if data.get("creditHourIndicator") == "TO":
        return low, high
    # "OR" courses list 0 for students enrolled through a cross-listing.
    value = fixed if fixed is not None else (high or low)
    return value, value


def parse_meeting(meet: dict) -> Meeting:
    building = meet.get("building")
    online = building == "ONLINE"
    return Meeting(
        begin_time=parse_time(meet.get("beginTime")),
        end_time=parse_time(meet.get("endTime")),
        building=building,
        building_name=unescape(meet.get("buildingDescription") or "") or None,
        room=None if online else meet.get("room"),
        start_date=parse_date(meet.get("startDate")),
        end_date=parse_date(meet.get("endDate")),
        meeting_type=meet.get("meetingType"),
        **{day: bool(meet.get(day)) for day in DAYS},
    )


def parse_section(data: dict) -> Section:
    link = data["linkIdentifier"]
    faculty = sorted(data["faculty"], key=lambda f: not f.get("primaryIndicator"))
    names = list(dict.fromkeys(" ".join(unescape(f["displayName"]).split()) for f in faculty if f.get("displayName")))
    low, high = parse_units(data)
    return Section(
        crn=data["courseReferenceNumber"],
        term_code=data["term"],
        sequenceNumber=data["sequenceNumber"],
        scheduleTypeDescription=data["scheduleTypeDescription"].strip(),
        link_type=link[0] if link else None,
        link_group=link[1:] if link else None,
        maximumEnrollment=data["maximumEnrollment"],
        seatsAvailable=data["seatsAvailable"],
        enrollment=data["enrollment"],
        instructor=names[0] if names else None,
        instructors=names,
        title=unescape(data.get("courseTitle") or "").strip() or None,
        units_low=low,
        units_high=high,
        online="online" in (data.get("instructionalMethodDescription") or "").casefold(),
        waitCapacity=data.get("waitCapacity"),
        waitCount=data.get("waitCount"),
        waitAvailable=data.get("waitAvailable"),
        reservedSeatSummary=data.get("reservedSeatSummary", {}),
        availability_updated_at=timestamp(),
        meetings=[parse_meeting(m["meetingTime"]) for m in data["meetingsFaculty"]],
    )
