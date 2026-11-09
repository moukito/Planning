from __future__ import annotations

import asyncio
import datetime as dt
import logging

import discord
from discord import app_commands
from discord.app_commands import Choice
from discord.ext import commands

from ..formatting import event_embed, sync_changes_text
from ..ics_importer import parse_ics
from ..image_renderer import render_schedule_image
from ..sync_views import NewCourseView
from ..views import CourseSelectionView


def period_bounds(
    period: str, reference: dt.datetime
) -> tuple[dt.datetime, dt.datetime]:
    start = reference.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        return start, start + dt.timedelta(days=1)
    monday = start - dt.timedelta(days=start.weekday())
    return monday, monday + dt.timedelta(days=7)


def parse_user_datetime(value: str, timezone: dt.tzinfo) -> dt.datetime:
    try:
        parsed = dt.datetime.strptime(value, "%H:%M %d-%m-%Y")
    except ValueError as error:
        raise ValueError(
            "Date and time must use the HH:MM DD-MM-YYYY format."
        ) from error
    return parsed.replace(tzinfo=timezone).astimezone(dt.UTC)


def parse_schedule_date(value: str, timezone: dt.tzinfo) -> dt.datetime:
    try:
        parsed = dt.datetime.strptime(value, "%d-%m-%Y").date()
    except ValueError as error:
        raise ValueError("Date must use the DD-MM-YYYY format.") from error
    return dt.datetime.combine(parsed, dt.time.min, tzinfo=timezone)


async def course_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[Choice[str | int | float]]:
    repository = interaction.client.repository
    courses = repository.list_courses(interaction.user.id)
    return [
        Choice(name=course, value=course)
        for course in courses
        if current.lower() in course.lower()
    ][:25]


class PlanningCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.logger = logging.getLogger("planning.commands")

    @app_commands.command(name="day", description="DM your schedule for a day.")
    @app_commands.describe(date="Date to show, in DD-MM-YYYY format.")
    async def today(
        self, interaction: discord.Interaction, date: str | None = None
    ) -> None:
        try:
            reference = (
                parse_schedule_date(date, self.bot.settings.timezone)
                if date is not None
                else None
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await self._send_schedule(interaction, "day", reference=reference)

    @app_commands.command(name="next_day", description="DM your schedule for tomorrow.")
    async def next_day(self, interaction: discord.Interaction) -> None:
        await self._send_schedule(
            interaction,
            "tomorrow",
            reference=dt.datetime.now(self.bot.settings.timezone)
            + dt.timedelta(days=1),
        )

    @app_commands.command(name="week", description="DM your schedule for a week.")
    @app_commands.describe(date="Any date in the week to show, in DD-MM-YYYY format.")
    async def week(
        self, interaction: discord.Interaction, date: str | None = None
    ) -> None:
        try:
            reference = (
                parse_schedule_date(date, self.bot.settings.timezone)
                if date is not None
                else None
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await self._send_schedule(interaction, "week", reference=reference)

    @app_commands.command(
        name="sync", description="Synchronize configured ICS calendars."
    )
    async def sync(self, interaction: discord.Interaction) -> None:
        if not self.bot.settings.ics_sources:
            await interaction.response.send_message(
                "No ICS sources are configured. Add ICS_SOURCES to .env.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        pending: list[str] = []
        for source_key, url in self.bot.settings.ics_sources.items():
            try:
                _grouped, changes = await self.bot.synchronizer.synchronize(
                    interaction.user.id, source_key, url
                )
            except Exception as error:
                self.logger.exception("Could not synchronize %s", source_key)
                await interaction.followup.send(
                    f"Could not synchronize **{source_key}**: `{error}`",
                    ephemeral=True,
                )
                continue
            if changes is None:
                pending.append(source_key)
            else:
                await self._notify_changes(interaction.user, changes)
        if pending:
            await self._continue_pending_sync(interaction, interaction.user, pending)
        else:
            await interaction.followup.send(
                "ICS synchronization complete.", ephemeral=True
            )

    async def _continue_pending_sync(
        self,
        interaction: discord.Interaction,
        user: discord.abc.User,
        pending: list[str],
        index: int = 0,
    ) -> None:
        if index >= len(pending):
            await interaction.followup.send(
                "ICS synchronization complete.", ephemeral=True
            )
            return

        source_key = pending[index]
        url = self.bot.settings.ics_sources[source_key]
        try:
            grouped, changes = await self.bot.synchronizer.synchronize(
                user.id, source_key, url
            )
        except Exception as error:
            self.logger.exception("Could not synchronize %s", source_key)
            await interaction.followup.send(
                f"Could not synchronize **{source_key}**: `{error}`",
                ephemeral=True,
            )
            await self._continue_pending_sync(interaction, user, pending, index + 1)
            return

        if changes is not None:
            await self._notify_changes(user, changes)
            await self._continue_pending_sync(interaction, user, pending, index + 1)
            return

        await interaction.followup.send(
            f"New courses were found in **{source_key}**. Select the courses to track.",
            view=NewCourseView(
                user.id,
                source_key,
                grouped,
                self.bot.synchronizer,
                lambda item: self._continue_pending_sync(item, user, pending, index),
            ),
            ephemeral=True,
        )

    async def _notify_changes(self, user: discord.abc.User, changes) -> None:
        if not changes.added and not changes.changed and not changes.removed:
            return
        await user.send(sync_changes_text(changes, self.bot.settings.timezone))

    @app_commands.command(
        name="next_week",
        description="DM your schedule for next week.",
    )
    async def next_week(self, interaction: discord.Interaction) -> None:
        await self._send_schedule(
            interaction,
            "next week",
            reference=dt.datetime.now(self.bot.settings.timezone)
            + dt.timedelta(days=7),
        )

    async def _send_schedule(
        self,
        interaction: discord.Interaction,
        period: str,
        reference: dt.datetime | None = None,
    ) -> None:
        await interaction.response.send_message(
            "I sent your schedule by DM.", ephemeral=True
        )
        try:
            await self.send_schedule_to_user(
                interaction.user, period, reference=reference
            )
        except discord.HTTPException:
            await interaction.followup.send(
                "I could not DM you. Please enable DMs from server members.",
                ephemeral=True,
            )

    async def send_schedule_to_user(
        self,
        user: discord.abc.User,
        period: str = "day",
        reference: dt.datetime | None = None,
    ) -> None:
        is_day = period in {"day", "tomorrow"}
        start, end = period_bounds(
            "day" if is_day else "week",
            reference or dt.datetime.now(self.bot.settings.timezone),
        )
        events = self.bot.repository.list_between(
            user.id, start.astimezone(dt.UTC), end.astimezone(dt.UTC)
        )
        image = await asyncio.to_thread(
            render_schedule_image,
            "day" if is_day else "week",
            start,
            end,
            events,
            self.bot.settings.timezone,
        )
        filename = f"{period.replace(' ', '_')}_schedule.png"
        await user.send(file=discord.File(image, filename=filename))

    @app_commands.command(name="add", description="Add an event manually.")
    @app_commands.describe(
        title="Event title",
        start="Start, e.g. 09:00 18-09-2026",
        end="End, e.g. 10:00 18-09-2026",
        course="Course name",
        location="Room or meeting link",
        description="Additional information",
    )
    async def add(
        self,
        interaction: discord.Interaction,
        title: str,
        start: str,
        end: str,
        course: str = "Personal",
        location: str = "",
        description: str = "",
    ) -> None:
        try:
            event_id = self.bot.service.create_event(
                interaction.user.id,
                title,
                parse_user_datetime(start, self.bot.settings.timezone),
                parse_user_datetime(end, self.bot.settings.timezone),
                course,
                location,
                description,
            )

            await self.send_schedule_to_user(
                interaction.user,
                period="day",
                reference=parse_user_datetime(start, self.bot.settings.timezone),
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await interaction.response.send_message(
            f"Added event `#{event_id}`.", ephemeral=True
        )

    @app_commands.command(name="delete", description="Delete one of your events.")
    async def delete(self, interaction: discord.Interaction, event_id: int) -> None:
        deleted = self.bot.repository.delete(interaction.user.id, event_id)
        message = (
            f"Deleted event `#{event_id}`." if deleted else "That event does not exist."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(
        name="remove_course",
        description="Remove all events belonging to one course.",
    )
    @app_commands.describe(course="Course code to remove, for example IAV or IAR")
    @app_commands.autocomplete(course=course_autocomplete)
    async def remove_course(
        self, interaction: discord.Interaction, course: str
    ) -> None:
        removed = self.bot.repository.delete_course(interaction.user.id, course.strip())
        if removed:
            message = f"Removed **{removed}** event(s) from course **{course}**."
        else:
            message = f"No events found for course **{course}**."
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="modify", description="Modify one of your events.")
    @app_commands.describe(
        start="New start, e.g. 09:00 18-09-2026",
        end="New end, e.g. 10:00 18-09-2026",
    )
    async def modify(
        self,
        interaction: discord.Interaction,
        event_id: int,
        title: str | None = None,
        start: str | None = None,
        end: str | None = None,
        location: str | None = None,
        description: str | None = None,
    ) -> None:
        values: dict[str, str] = {}
        if title is not None:
            values["title"] = title
        if location is not None:
            values["location"] = location
        if description is not None:
            values["description"] = description
        try:
            if start is not None:
                values["start_at"] = parse_user_datetime(
                    start, self.bot.settings.timezone
                ).isoformat()
            if end is not None:
                values["end_at"] = parse_user_datetime(
                    end, self.bot.settings.timezone
                ).isoformat()
            if not values:
                raise ValueError("Provide at least one field to modify.")
            updated = self.bot.service.update_event(
                interaction.user.id, event_id, values
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        message = (
            f"Updated event `#{event_id}`." if updated else "That event does not exist."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(
        name="import_ics", description="Import a course from an ICS file."
    )
    async def import_ics(
        self, interaction: discord.Interaction, calendar_file: discord.Attachment
    ) -> None:
        if not calendar_file.filename.lower().endswith((".ics", ".ical")):
            await interaction.response.send_message(
                "Please attach an `.ics` calendar file.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            events = parse_ics(await calendar_file.read(), interaction.user.id)
        except (ValueError, KeyError, TypeError) as error:
            self.logger.warning("Invalid ICS upload: %s", error)
            await interaction.followup.send(
                "I could not read that calendar file.", ephemeral=True
            )
            return
        if not events:
            await interaction.followup.send(
                "The calendar contains no events.", ephemeral=True
            )
            return
        await interaction.followup.send(
            "Choose the course to import.",
            view=CourseSelectionView(interaction.user.id, self.bot.repository, events),
            ephemeral=True,
        )

    @app_commands.command(name="get_embed", description="Get an embed for an event.")
    async def get_embded(self, interaction: discord.Interaction, event_id: int) -> None:
        event = self.bot.repository.get(interaction.user.id, event_id)
        if not event:
            await interaction.response.send_message(
                "That event does not exist.", ephemeral=True
            )
            return
        embed = event_embed(
            event,
            self.bot.settings.timezone,
            title=f"Reminder: {event.course} - {event.subject}",
            description=(
                f"Your event starts {discord.utils.format_dt(event.start_at, 'R')}."
            ),
            color=discord.Color.orange(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="get_id", description="Get the ID of an event by date/hour."
    )
    async def get_id(self, interaction: discord.Interaction, date: str) -> None:
        date = parse_user_datetime(date, self.bot.settings.timezone)
        events = self.bot.repository.get_list_events_from_date(
            interaction.user.id, date.astimezone(dt.UTC)
        )
        if not events:
            await interaction.response.send_message(
                "No events found with that date.", ephemeral=True
            )
            return
        message = "\n".join(f"ID: {event.id}, Title: {event.title}" for event in events)
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(
        name="get_log",
        description="Get the log from the server (only work with specific discord ID).",
    )
    async def get_log(self, interaction: discord.Interaction) -> None:
        admins = [373570810754891777]
        if interaction.user.id not in admins:
            await interaction.response.send_message(
                "You are not authorized to use this command.", ephemeral=True
            )
            return
        try:
            await interaction.response.send_message(
                file=discord.File("discord.log"), ephemeral=True
            )
        except FileNotFoundError:
            await interaction.response.send_message(
                "Log file not found.", ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"An error occurred: {e}", ephemeral=True
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PlanningCog(bot))
