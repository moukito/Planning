from __future__ import annotations

import discord

from .models import Event
from .repository import EventRepository


class CourseSelect(discord.ui.Select):
    def __init__(
        self,
        owner_id: int,
        repository: EventRepository,
        events_by_course: dict[str, list[Event]],
    ) -> None:
        self.owner_id = owner_id
        self.repository = repository
        self.events_by_course = events_by_course
        super().__init__(
            placeholder="Select one or more courses to import",
            options=[
                discord.SelectOption(label=course[:100], value=course)
                for course in sorted(events_by_course)[:25]
            ],
            min_values=1,
            max_values=min(len(events_by_course), 25),
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This import belongs to another user.", ephemeral=True
            )
            return
        selected_courses = self.values
        events = [
            event
            for course in selected_courses
            for event in self.events_by_course[course]
        ]
        count = self.repository.add_many(self.owner_id, events)
        course_summary = ", ".join(selected_courses)
        await interaction.response.edit_message(
            content=(
                f"Imported **{count}** event(s) for "
                f"**{course_summary}**."
            ),
            view=None,
        )


class CourseSelectionView(discord.ui.View):
    def __init__(
        self,
        owner_id: int,
        repository: EventRepository,
        events_by_course: dict[str, list[Event]],
    ) -> None:
        super().__init__(timeout=120)
        self.add_item(CourseSelect(owner_id, repository, events_by_course))
