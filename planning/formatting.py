from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import discord

from .models import Event
from .synchronization import SyncChanges


def local_time(value: dt.datetime, timezone: ZoneInfo) -> dt.datetime:
    return value.astimezone(timezone)


def event_text(event: Event, timezone: ZoneInfo) -> str:
    location = f"\nLocation: {event.location}" if event.location else ""
    return (
        f"`#{event.id}` **{event.course} - {event.subject}**\n"
        f"{discord.utils.format_dt(local_time(event.start_at, timezone), 't')} - "
        f"{discord.utils.format_dt(local_time(event.end_at, timezone), 't')}{location}"
    )


def schedule_text(period: str, events: list[Event], timezone: ZoneInfo) -> str:
    body = "\n\n".join(event_text(event, timezone) for event in events)
    return f"**Your {period}**\n\n{body or 'No events scheduled.'}"


def sync_changes_text(changes: SyncChanges, timezone: ZoneInfo) -> str:
    lines = [f"**Planning changes ({changes.source})**"]
    lines += [f"Added: {event_text(event, timezone)}" for event in changes.added]
    lines += [f"Updated: {event_text(event, timezone)}" for event in changes.changed]
    lines += [f"Removed: {event_text(event, timezone)}" for event in changes.removed]
    return "\n\n".join(lines)[:2000]
