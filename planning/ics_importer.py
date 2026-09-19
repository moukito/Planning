from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import DefaultDict

from icalendar import Calendar

from .models import Event

UTC = dt.timezone.utc


def course_and_subject(summary: str) -> tuple[str, str]:
    """Extract course and subject from the website's slash-separated summary."""
    parts = [part.strip() for part in summary.split("/") if part.strip()]
    if not parts:
        return "unknown", "unknown"

    course_parts = parts[0].split("-", 2)
    course = course_parts[1] if len(course_parts) > 1 else parts[0]
    subject = parts[-1] if len(parts) > 3 else "unknown"
    return course or "unknown", subject or "unknown"

def get_location(location="") -> str:
    """Get the location of an event, defaulting to an empty string."""
    if location:
        location = [part.strip() for part in location.split("-")]
        location = location[1] if len(location) > 1 else location[0]
        return str(location)
    else:
        return ""


def as_utc(value: object) -> dt.datetime:
    if isinstance(value, dt.datetime):
        result = value
    elif isinstance(value, dt.date):
        result = dt.datetime.combine(value, dt.time())
    else:
        raise ValueError(f"Unsupported calendar value: {value!r}")
    return (result if result.tzinfo else result.replace(tzinfo=UTC)).astimezone(UTC)


def parse_ics(
    data: bytes, owner_id: int, source_key: str = "manual"
) -> DefaultDict[str, list[Event]]:
    calendar = Calendar.from_ical(data)
    events: DefaultDict[str, list[Event]] = defaultdict(list)
    for component in calendar.walk("VEVENT"):
        start = as_utc(component.get("dtstart").dt)
        end_value = component.get("dtend")
        end = as_utc(end_value.dt) if end_value else start + dt.timedelta(hours=1)
        title = str(component.get("summary", "Untitled event"))
        course, subject = course_and_subject(title)
        location = get_location(str(component.get("location", "")))
        event = Event(
            id=None,
            owner_id=owner_id,
            uid=str(component.get("uid", f"import-{start.isoformat()}")),
            source_key=source_key,
            course=course,
            subject=subject,
            title=subject,
            start_at=start,
            end_at=end,
            location=location,
            description=str(component.get("description", "")),
        )
        events[course].append(event)
    return events
