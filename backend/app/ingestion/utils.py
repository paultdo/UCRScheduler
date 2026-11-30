import re


def normalize_course_code(value: str) -> str:
    """`cs 10a`, `CS-010A` and `CS010A` all become UCR's `CS010A`."""
    match = re.fullmatch(r"([A-Z]{2,5})[\s\-_]*(\d{1,3})([A-Z]{0,3})", value.strip().upper())
    if not match:
        raise ValueError(f"'{value.strip()}' doesn't look like a course code. Try something like CS 111.")
    subject, number, suffix = match.groups()
    # UCR numbers fill four characters: CS010A, but CHEM01LA and MATH09HC.
    width = 2 if len(suffix) >= 2 else 3
    return f"{subject}{number.zfill(width)}{suffix}"
