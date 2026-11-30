"""Interpret Banner availability without assuming eligibility for reserved seats."""
import time

SEAT_TTL = 300


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def seat_details(section, reserved_ok=False):
    """Availability for someone who may (`reserved_ok`) or may not use reserved seats."""
    summary = getattr(section, "reservedSeatSummary", None)
    updated = getattr(section, "availability_updated_at", None)
    known = updated is not None
    wait_count = count(getattr(section, "waitCount", None))
    if summary is None:
        unreserved = section.seatsAvailable if known else None
        reserved = 0 if known else None
        unreserved_capacity = section.maximumEnrollment if known else None
        reserved_capacity = 0 if known else None
        wait_available = count(getattr(section, "waitAvailable", None))
        queue, reserved_wait = wait_count, 0
    else:
        summary = summary if isinstance(summary, dict) else {}
        get = lambda name: count(summary.get(name))
        unreserved, reserved = get("seatsAvailableUnreserved"), get("seatsAvailableReserved")
        unreserved_capacity, reserved_capacity = get("maximumEnrollmentUnreserved"), get("maximumEnrollmentReserved")
        wait_available, reserved_wait = get("waitAvailableUnreserved"), get("waitAvailableReserved")
        capacity = get("waitCapacityUnreserved")
        queue = max(0, capacity - wait_available) if capacity is not None and wait_available is not None else wait_count

    usable = unreserved
    if reserved_ok and unreserved is not None and reserved is not None:
        usable = max(0, unreserved) + max(0, reserved)
        if wait_available is not None:
            wait_available += reserved_wait or 0
    stale = not known or time.time() - updated > SEAT_TTL
    open_seats = (usable is not None and usable > 0
                  and section.seatsAvailable > 0
                  and section.enrollment < section.maximumEnrollment
                  and wait_count == 0)
    if stale:
        status = "unknown"
    elif open_seats:
        status = "open"
    elif wait_available is not None and wait_available > 0:
        status = "waitlist"
    elif reserved is not None and reserved > 0 and not reserved_ok:
        status = "reserved_only"
    elif usable is None or wait_count is None:
        status = "unknown"
    elif wait_count > 0:
        status = "waitlist_full"
    else:
        status = "closed"
    return dict(availability_status=status, availability_stale=stale,
                usableSeats=usable, waitQueue=queue,
                seatsAvailableUnreserved=unreserved, seatsAvailableReserved=reserved,
                maximumEnrollmentUnreserved=unreserved_capacity,
                maximumEnrollmentReserved=reserved_capacity,
                waitAvailableUnreserved=wait_available)


def bundle_status(sections, reserved_ok=False, enrolled=frozenset()):
    """Combine linked sections: open, waitlist, reserved, full, or unknown.

    UCR puts the waitlist on only one linked activity, so a full lecture without
    its own waitlist is still reachable through a discussion or lab waitlist.
    """
    needed = [(s, seat_details(s, reserved_ok)) for s in sections if s.crn not in enrolled]
    statuses = {d["availability_status"] for _, d in needed}
    if statuses <= {"open"}:
        return "open"
    if "unknown" in statuses:
        return "unknown"
    if "waitlist" in statuses and all(
            d["availability_status"] in {"open", "waitlist"}
            or (d["availability_status"] == "closed" and s.waitCapacity == 0)
            for s, d in needed):
        return "waitlist"
    return "reserved" if statuses <= {"open", "reserved_only"} else "full"


def seat_safety(section, reserved_ok=False):
    """0–1: how likely a seat is still there when you register. A heuristic, not odds."""
    d = seat_details(section, reserved_ok)
    if d["availability_status"] == "open":
        seats, capacity = d["usableSeats"], max(section.maximumEnrollment, 1)
        # Twenty spare seats, or a quarter of the room, counts as comfortable.
        return 0.35 + 0.65 * min(1.0, max(seats / 20, seats / (0.25 * capacity)) ** 0.7)
    if d["availability_status"] == "waitlist":
        queue = d["waitQueue"] or 0
        return 0.3 * max(0.1, 1 - queue / max(0.15 * section.maximumEnrollment, 1))
    return {"unknown": 0.2, "reserved_only": 0.05}.get(d["availability_status"], 0.0)
