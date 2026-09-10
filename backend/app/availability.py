"""Interpret Banner availability without assuming eligibility for reserved seats."""
import time

SEAT_TTL = 300


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def seat_details(section):
    summary = getattr(section, "reservedSeatSummary", None)
    updated = getattr(section, "availability_updated_at", None)
    known = updated is not None
    if summary is None:
        unreserved = section.seatsAvailable if known else None
        reserved = 0 if known else None
        unreserved_capacity = section.maximumEnrollment if known else None
        reserved_capacity = 0 if known else None
        wait_available = count(getattr(section, "waitAvailable", None))
    else:
        summary = summary if isinstance(summary, dict) else {}
        unreserved = count(summary.get("seatsAvailableUnreserved"))
        reserved = count(summary.get("seatsAvailableReserved"))
        unreserved_capacity = count(summary.get("maximumEnrollmentUnreserved"))
        reserved_capacity = count(summary.get("maximumEnrollmentReserved"))
        wait_available = count(summary.get("waitAvailableUnreserved"))
    wait_count = count(getattr(section, "waitCount", None))
    stale = not known or time.time() - updated > SEAT_TTL
    open_seats = (unreserved is not None and unreserved > 0
                  and section.seatsAvailable > 0
                  and section.enrollment < section.maximumEnrollment
                  and wait_count == 0)
    if stale:
        status = "unknown"
    elif open_seats:
        status = "open"
    elif wait_available is not None and wait_available > 0:
        status = "waitlist"
    elif reserved is not None and reserved > 0:
        status = "reserved_only"
    elif unreserved is None or wait_count is None:
        status = "unknown"
    elif wait_count > 0:
        status = "waitlist_full"
    else:
        status = "closed"
    return dict(availability_status=status, availability_stale=stale,
                seatsAvailableUnreserved=unreserved, seatsAvailableReserved=reserved,
                maximumEnrollmentUnreserved=unreserved_capacity,
                maximumEnrollmentReserved=reserved_capacity,
                waitAvailableUnreserved=wait_available)
