from __future__ import annotations

from dataclasses import dataclass

import aiohttp

from .ics_importer import parse_ics
from .models import Event
from .repository import EventRepository


@dataclass(frozen=True)
class SyncChanges:
    source: str
    added: list[Event]
    changed: list[Event]
    removed: list[Event]


class CalendarSynchronizer:
    def __init__(self, repository: EventRepository) -> None:
        self.repository = repository

    async def download(self, url: str) -> bytes:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as response:
                response.raise_for_status()
                return await response.read()

    async def synchronize(
        self, owner_id: int, source_key: str, url: str
    ) -> tuple[dict[str, list[Event]], SyncChanges | None]:
        data = await self.download(url)
        grouped = parse_ics(data, owner_id, source_key)
        choices = self.repository.course_choices(owner_id, source_key)
        unknown_courses = {
            course for course in grouped if course not in choices
        }
        if unknown_courses:
            return dict(grouped), None
        events = [event for course in grouped.values() for event in course]
        added, changed, removed = self.repository.synchronize_source(
            owner_id, source_key, events
        )
        return dict(grouped), SyncChanges(source_key, added, changed, removed)

    def choose_courses(
        self, owner_id: int, source_key: str, courses: dict[str, bool]
    ) -> None:
        for course, enabled in courses.items():
            self.repository.set_course_choice(owner_id, source_key, course, enabled)
