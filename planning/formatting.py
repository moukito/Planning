from __future__ import annotations

import datetime as dt

import discord

from .models import Event


def local_time(value: dt.datetime) -> dt.datetime:
    return value.astimezone()


def event_text(event: Event) -> str:
    location = f"\nLocation: {event.location}" if event.location else ""
    return (
        f"`#{event.id}` **{event.course} - {event.subject}**\n"
        f"{discord.utils.format_dt(local_time(event.start_at), 't')} - "
        f"{discord.utils.format_dt(local_time(event.end_at), 't')}{location}"
    )


def schedule_text(period: str, events: list[Event]) -> str:
    body = "\n\n".join(event_text(event) for event in events)
    return f"**Your {period}**\n\n{body or 'No events scheduled.'}"
