from __future__ import annotations

import discord

from .models import Event
from .repository import EventRepository
from .synchronization import CalendarSynchronizer


class NewCourseSelect(discord.ui.Select):
    def __init__(
        self,
        owner_id: int,
        source_key: str,
        grouped: dict[str, list[Event]],
        synchronizer: CalendarSynchronizer,
        on_complete,
    ) -> None:
        self.owner_id = owner_id
        self.source_key = source_key
        self.grouped = grouped
        self.synchronizer = synchronizer
        self.on_complete = on_complete
        super().__init__(
            placeholder=f"Select courses for {source_key}",
            options=[
                discord.SelectOption(label=course[:100], value=course)
                for course in sorted(grouped)[:25]
            ],
            min_values=0,
            max_values=min(len(grouped), 25),
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This selection is not yours.", ephemeral=True)
            return
        selected = set(self.values)
        self.synchronizer.choose_courses(
            self.owner_id,
            self.source_key,
            {course: course in selected for course in self.grouped},
        )
        await interaction.response.edit_message(
            content=f"Saved course choices for **{self.source_key}**. Synchronizing now...",
            view=None,
        )
        await self.on_complete(interaction)


class NewCourseView(discord.ui.View):
    def __init__(
        self,
        owner_id: int,
        source_key: str,
        grouped: dict[str, list[Event]],
        synchronizer: CalendarSynchronizer,
        on_complete,
    ) -> None:
        super().__init__(timeout=300)
        self.add_item(
            NewCourseSelect(
                owner_id, source_key, grouped, synchronizer, on_complete
            )
        )
