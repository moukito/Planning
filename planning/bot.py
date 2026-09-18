from __future__ import annotations

import datetime as dt
import logging

import discord
from discord.ext import commands, tasks

from .config import Settings
from .formatting import local_time
from .repository import EventRepository
from .services import PlanningService


class PlanningBot(commands.Bot):
    def __init__(
        self,
        settings: Settings,
        repository: EventRepository,
        service: PlanningService,
        logger: logging.Logger,
    ) -> None:
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.settings = settings
        self.repository = repository
        self.service = service
        self.logger = logger

    async def setup_hook(self) -> None:
        await self.load_extension("planning.cogs.planning")
        await self.tree.sync()
        self.reminder_loop.start()

    async def on_ready(self) -> None:
        self.logger.info("Logged in as %s", self.user)

    async def on_message(self, message):
        print(f'Message from {message.author}: {message.content}')

    @tasks.loop(minutes=1)
    async def reminder_loop(self) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        for event in self.repository.due_for_reminder(
            now, self.settings.reminder_minutes
        ):
            try:
                user = self.get_user(event.owner_id) or await self.fetch_user(event.owner_id)
                embed = discord.Embed(
                    title=f"Reminder: {event.course} - {event.subject}",
                    description=f"Your event starts in {self.settings.reminder_minutes} minutes.",
                    color=discord.Color.orange(),
                )
                embed.add_field(name="Course", value=event.course, inline=True)
                embed.add_field(
                    name="Starts",
                    value=discord.utils.format_dt(local_time(event.start_at), "F"),
                )
                if event.location:
                    embed.add_field(name="Location", value=event.location, inline=False)
                if event.description:
                    embed.add_field(name="Details", value=event.description[:1024], inline=False)
                await user.send(embed=embed)
            except discord.HTTPException:
                self.logger.exception("Could not send reminder for event %s", event.id)
                continue
            self.repository.mark_reminder_sent(event.id or 0, now)

    @reminder_loop.before_loop
    async def before_reminder_loop(self) -> None:
        await self.wait_until_ready()
