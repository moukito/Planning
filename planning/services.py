from __future__ import annotations

import datetime as dt
import uuid

from .models import Event
from .repository import EventRepository


class PlanningService:
    """Business rules independent of Discord and SQLite details."""

    def __init__(self, repository: EventRepository) -> None:
        self.repository = repository

    def create_event(
        self,
        owner_id: int,
        title: str,
        start_at: dt.datetime,
        end_at: dt.datetime,
        course: str = "Personal",
        location: str = "",
        description: str = "",
    ) -> int:
        if end_at <= start_at:
            raise ValueError("The end must be after the start.")
        return self.repository.add(
            Event(
                id=None,
                owner_id=owner_id,
                uid=f"manual-{uuid.uuid4()}",
                source_key="manual",
                course=course,
                subject="unknown",
                title=title,
                start_at=start_at,
                end_at=end_at,
                location=location,
                description=description,
            )
        )

    def update_event(
        self, owner_id: int, event_id: int, values: dict[str, str]
    ) -> bool:
        current = self.repository.get(owner_id, event_id)
        if not current:
            return False
        start = dt.datetime.fromisoformat(values.get("start_at", current.start_at.isoformat()))
        end = dt.datetime.fromisoformat(values.get("end_at", current.end_at.isoformat()))
        if end <= start:
            raise ValueError("The end must be after the start.")
        return self.repository.update(owner_id, event_id, values)
