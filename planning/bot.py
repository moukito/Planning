from __future__ import annotations

import datetime as dt
import logging

import discord
from discord.ext import commands, tasks

from .config import Settings
from .formatting import event_embed, sync_changes_text
from .repository import EventRepository
from .services import PlanningService
from .sync_views import NewCourseView
from .synchronization import CalendarSynchronizer, SyncChanges
from .weather_client import WeatherClient
from .weather_repository import WeatherRepository


class PlanningBot(commands.Bot):
    def __init__(
        self,
        settings: Settings,
        repository: EventRepository,
        service: PlanningService,
        logger: logging.Logger,
        synchronizer: CalendarSynchronizer,
        weather_repository: WeatherRepository | None = None,
        weather_client: WeatherClient | None = None,
    ) -> None:
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.settings = settings
        self.repository = repository
        self.service = service
        self.logger = logger
        self.synchronizer = synchronizer
        self.weather_repository = weather_repository or (
            WeatherRepository(settings.database_url) if settings.database_url else None
        )
        self.weather_client = weather_client or WeatherClient()

    async def setup_hook(self) -> None:
        await self.load_extension("planning.cogs.planning")
        await self.load_extension("planning.cogs.meteo")
        if self.settings.command_guild_id is not None:
            guild = discord.Object(id=self.settings.command_guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            self.logger.info(
                "Registered application commands in test guild %s",
                self.settings.command_guild_id,
            )
        else:
            await self.tree.sync()
        self.reminder_loop.start()
        self.synchronization_loop.change_interval(time=self.settings.sync_time)
        self.synchronization_loop.start()
        self.weekly_schedule_loop.change_interval(
            time=self.settings.weekly_schedule_time.replace(
                tzinfo=self.settings.timezone
            )
        )
        self.weekly_schedule_loop.start()

    async def on_ready(self) -> None:
        self.logger.info("Logged in as %s", self.user)

    @tasks.loop(minutes=1)
    async def reminder_loop(self) -> None:
        now = dt.datetime.now(dt.UTC)
        for event in self.repository.due_for_reminder(
            now, self.settings.reminder_minutes
        ):
            try:
                user = self.get_user(event.owner_id) or await self.fetch_user(
                    event.owner_id
                )
                embed = event_embed(
                    event,
                    self.settings.timezone,
                    title=f"Reminder: {event.course} - {event.subject}",
                    description=(
                        f"Your event starts "
                        f"{discord.utils.format_dt(event.start_at, 'R')}."
                    ),
                    color=discord.Color.orange(),
                )
                await user.send(embed=embed)
            except discord.HTTPException:
                self.logger.exception("Could not send reminder for event %s", event.id)
                continue
            self.repository.mark_reminder_sent(event.id or 0, now)

    @reminder_loop.before_loop
    async def before_reminder_loop(self) -> None:
        await self.wait_until_ready()

    @tasks.loop(time=dt.time(hour=7, minute=0, tzinfo=dt.UTC))
    async def synchronization_loop(self) -> None:
        planning_cog = self.get_cog("PlanningCog")
        if planning_cog is None:
            self.logger.error(
                "Could not send daily planning: PlanningCog is not loaded"
            )
        for owner_id in self.repository.synchronization_owners():
            user = self.get_user(owner_id) or await self.fetch_user(owner_id)
            for source_key, url in self.settings.ics_sources.items():
                try:
                    grouped, changes = await self.synchronizer.synchronize(
                        owner_id, source_key, url
                    )
                    if changes.added or changes.changed or changes.removed:
                        await self._send_sync_changes(user, changes)
                    elif grouped:

                        async def complete(
                            _interaction: discord.Interaction,
                            owner_id: int = owner_id,
                            source_key: str = source_key,
                            grouped: dict = grouped,
                            user: discord.abc.User = user,
                        ) -> None:
                            events = [
                                event
                                for course_events in grouped.values()
                                for event in course_events
                            ]
                            added, changed, removed = (
                                self.repository.synchronize_source(
                                    owner_id, source_key, events
                                )
                            )
                            await self._send_sync_changes(
                                user, SyncChanges(source_key, added, changed, removed)
                            )

                        await user.send(
                            f"New courses were found in **{source_key}**. "
                            "Choose which ones to add.",
                            view=NewCourseView(
                                owner_id,
                                source_key,
                                grouped,
                                self.synchronizer,
                                complete,
                            ),
                        )
                except Exception:
                    self.logger.exception(
                        "Automatic synchronization failed for %s", source_key
                    )

            try:
                await planning_cog.send_schedule_to_user(
                    user,
                    period="day",
                    reference=dt.datetime.now(self.settings.timezone),
                )
            except discord.HTTPException:
                self.logger.exception("Could not send daily planning to %s", owner_id)

    async def _send_sync_changes(self, user: discord.abc.User, changes) -> None:
        await user.send(sync_changes_text(changes, self.settings.timezone))

    @synchronization_loop.before_loop
    async def before_synchronization_loop(self) -> None:
        await self.wait_until_ready()

    @tasks.loop(time=dt.time(hour=12, minute=0, tzinfo=dt.UTC))
    async def weekly_schedule_loop(self) -> None:
        if dt.datetime.now(self.settings.timezone).weekday() != 5:
            return

        planning_cog = self.get_cog("PlanningCog")
        if planning_cog is None:
            self.logger.error(
                "Could not send weekly planning: PlanningCog is not loaded"
            )
            return

        reference = dt.datetime.now(self.settings.timezone) + dt.timedelta(days=7)
        for owner_id in self.repository.synchronization_owners():
            try:
                user = self.get_user(owner_id) or await self.fetch_user(owner_id)
                await planning_cog.send_schedule_to_user(
                    user,
                    period="week",
                    reference=reference,
                )
            except discord.HTTPException:
                self.logger.exception("Could not send weekly planning to %s", owner_id)

    @weekly_schedule_loop.before_loop
    async def before_weekly_schedule_loop(self) -> None:
        await self.wait_until_ready()
