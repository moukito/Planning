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


def event_embed(
    event: Event,
    timezone: ZoneInfo,
    *,
    title: str | None = None,
    description: str | None = None,
    color: discord.Color = discord.Color.blue(),
) -> discord.Embed:
    embed = discord.Embed(
        title=title or event.title,
        description=description or event.description or "No description provided.",
        color=color,
    )
    embed.add_field(name="Course", value=event.course, inline=True)
    embed.add_field(
        name="Starts",
        value=discord.utils.format_dt(local_time(event.start_at, timezone), "F"),
    )
    embed.add_field(
        name="Ends",
        value=discord.utils.format_dt(local_time(event.end_at, timezone), "F"),
    )
    if event.location:
        embed.add_field(name="Location", value=event.location, inline=False)
    return embed


def schedule_text(period: str, events: list[Event], timezone: ZoneInfo) -> str:
    body = "\n\n".join(event_text(event, timezone) for event in events)
    return f"**Your {period}**\n\n{body or 'No events scheduled.'}"


def sync_changes_text(changes: SyncChanges, timezone: ZoneInfo) -> str:
    lines = [f"**Planning changes ({changes.source})**"]
    lines += [f"Added: {event_text(event, timezone)}" for event in changes.added]
    lines += [f"Updated: {event_text(event, timezone)}" for event in changes.changed]
    lines += [f"Removed: {event_text(event, timezone)}" for event in changes.removed]
    return "\n\n".join(lines)[:2000]
