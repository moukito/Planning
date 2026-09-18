from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import DefaultDict

from icalendar import Calendar

from .models import Event

UTC = dt.timezone.utc


def as_utc(value: object) -> dt.datetime:
    if isinstance(value, dt.datetime):
        result = value
    elif isinstance(value, dt.date):
        result = dt.datetime.combine(value, dt.time())
    else:
        raise ValueError(f"Unsupported calendar value: {value!r}")
    return (result if result.tzinfo else result.replace(tzinfo=UTC)).astimezone(UTC)


def parse_ics(data: bytes, owner_id: int) -> DefaultDict[str, list[Event]]:
    calendar = Calendar.from_ical(data)
    events: DefaultDict[str, list[Event]] = defaultdict(list)
    for component in calendar.walk("VEVENT"):
        start = as_utc(component.get("dtstart").dt)
        end_value = component.get("dtend")
        end = as_utc(end_value.dt) if end_value else start + dt.timedelta(hours=1)
        title = str(component.get("summary", "Untitled event"))
        course = title.split(" - ", 1)[0].strip() or "Imported calendar"
        event = Event(
            id=None,
            owner_id=owner_id,
            uid=str(component.get("uid", f"import-{start.isoformat()}")),
            course=course,
            title=title,
            start_at=start,
            end_at=end,
            location=str(component.get("location", "")),
            description=str(component.get("description", "")),
        )
        events[course].append(event)
    return events
