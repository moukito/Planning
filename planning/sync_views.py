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
        view: NewCourseView,
    ) -> None:
        self.owner_id = owner_id
        self.source_key = source_key
        self.grouped = grouped
        self.synchronizer = synchronizer
        self.course_view = view
        courses = view.page_courses
        super().__init__(
            placeholder=f"Select courses for {source_key}",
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
            await interaction.response.send_message("This selection is not yours.", ephemeral=True)
            return
        self.course_view.update_selection(self.values)
        await interaction.response.edit_message(view=self.course_view)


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
        self.owner_id = owner_id
        self.source_key = source_key
        self.grouped = grouped
        self.synchronizer = synchronizer
        self.on_complete = on_complete
        self.courses = sorted(grouped)
        self.page = 0
        existing_choices = synchronizer.repository.course_choices(owner_id, source_key)
        self.selected: set[str] = {
            course for course in self.courses if existing_choices.get(course, False)
        }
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
            NewCourseSelect(
                self.owner_id,
                self.source_key,
                self.grouped,
                self.synchronizer,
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
            label="Save selections",
            style=discord.ButtonStyle.primary,
        )

        async def previous_page(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This selection is not yours.", ephemeral=True
                )
                return
            self.page -= 1
            self._refresh()
            await interaction.response.edit_message(view=self)

        async def next_page_callback(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This selection is not yours.", ephemeral=True
                )
                return
            self.page += 1
            self._refresh()
            await interaction.response.edit_message(view=self)

        async def save(interaction: discord.Interaction) -> None:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "This selection is not yours.", ephemeral=True
                )
                return
            self.synchronizer.choose_courses(
                self.owner_id,
                self.source_key,
                {course: course in self.selected for course in self.grouped},
            )
            await interaction.response.edit_message(
                content=f"Saved course choices for **{self.source_key}**. Synchronizing now...",
                view=None,
            )
            await self.on_complete(interaction)

        previous.callback = previous_page
        next_page.callback = next_page_callback
        confirm.callback = save
        self.add_item(previous)
        self.add_item(next_page)
        self.add_item(confirm)
