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
        view: CourseSelectionView,
    ) -> None:
        self.owner_id = owner_id
        self.repository = repository
        self.events_by_course = events_by_course
        self.course_view = view
        courses = view.page_courses
        super().__init__(
            placeholder="Select one or more courses to import",
            options=[
                discord.SelectOption(
                    label=course[:100],
                    value=course,
                    default=course in view.selected,
                )
                for course in courses
            ],
            min_values=0,
            max_values=len(courses),
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This import belongs to another user.", ephemeral=True
            )
            return
        self.course_view.update_selection(self.values)
        await interaction.response.edit_message(view=self.course_view)


class CourseSelectionView(discord.ui.View):
    def __init__(
        self,
        owner_id: int,
        repository: EventRepository,
        events_by_course: dict[str, list[Event]],
    ) -> None:
        super().__init__(timeout=120)
        self.owner_id = owner_id
        self.repository = repository
        self.events_by_course = events_by_course
        self.courses = sorted(events_by_course)
        self.page = 0
        self.selected: set[str] = set()
        self._refresh()

    @property
    def page_courses(self) -> list[str]:
        start = self.page * 25
        return self.courses[start : start + 25]

    def update_selection(self, values: list[str]) -> None:
        current_page = set(self.page_courses)
        self.selected.difference_update(current_page)
        self.selected.update(values)
        self._refresh()

    def _refresh(self) -> None:
        self.clear_items()
        self.add_item(
            CourseSelect(
                self.owner_id,
                self.repository,
                self.events_by_course,
                self,
            )
        )
        previous = discord.ui.Button(
            label="Previous",
            style=discord.ButtonStyle.secondary,
            disabled=self.page == 0,
        )
        next_page = discord.ui.Button(
            label="Next",
            style=discord.ButtonStyle.secondary,
            disabled=(self.page + 1) * 25 >= len(self.courses),
        )
        confirm = discord.ui.Button(
            label="Import selections",
            style=discord.ButtonStyle.primary,
            disabled=not self.selected,
        )

        async def previous_page(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This import belongs to another user.", ephemeral=True
                )
                return
            self.page -= 1
            self._refresh()
            await interaction.response.edit_message(view=self)

        async def next_page_callback(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This import belongs to another user.", ephemeral=True
                )
                return
            self.page += 1
            self._refresh()
            await interaction.response.edit_message(view=self)

        async def import_courses(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This import belongs to another user.", ephemeral=True
                )
                return
            events = [
                event
                for course in self.selected
                for event in self.events_by_course[course]
            ]
            count = self.repository.add_many(self.owner_id, events)
            await interaction.response.edit_message(
                content=(
                    f"Imported **{count}** event(s) for "
                    f"**{len(self.selected)}** course(s)."
                ),
                view=None,
            )

        previous.callback = previous_page
        next_page.callback = next_page_callback
        confirm.callback = import_courses
        self.add_item(previous)
        self.add_item(next_page)
        self.add_item(confirm)
