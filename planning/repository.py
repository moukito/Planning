from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Iterable

from .models import Event


class EventRepository:
    """SQLite persistence for user-owned planning events."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    uid TEXT NOT NULL,
                    source_key TEXT NOT NULL DEFAULT 'manual',
                    course TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT 'unknown',
                    title TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    end_at TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    reminder_sent_at TEXT,
                    UNIQUE(owner_id, uid, start_at)
                );
                CREATE TABLE IF NOT EXISTS event_sources (
                    owner_id INTEGER NOT NULL,
                    event_id INTEGER NOT NULL,
                    source_key TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    PRIMARY KEY(owner_id, source_key, uid, start_at),
                    FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS events_due_idx
                    ON events(owner_id, start_at, reminder_sent_at);
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(events)")
            }
            if "subject" not in columns:
                connection.execute(
                    "ALTER TABLE events ADD COLUMN subject TEXT NOT NULL DEFAULT 'unknown'"
                )
            if "source_key" not in columns:
                connection.execute(
                    "ALTER TABLE events ADD COLUMN source_key TEXT NOT NULL DEFAULT 'manual'"
                )
            connection.execute(
                """
                INSERT OR IGNORE INTO event_sources
                    (owner_id, event_id, source_key, uid, start_at)
                SELECT owner_id, id, source_key, uid, start_at
                FROM events
                WHERE source_key != 'manual'
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS course_choices (
                    owner_id INTEGER NOT NULL,
                    source_key TEXT NOT NULL,
                    course TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    PRIMARY KEY(owner_id, source_key, course)
                )
                """
            )
            connection.commit()

    @staticmethod
    def _to_event(row: sqlite3.Row) -> Event:
        return Event(
            id=row["id"],
            owner_id=row["owner_id"],
            uid=row["uid"],
            source_key=row["source_key"],
            course=row["course"],
            subject=row["subject"],
            title=row["title"],
            start_at=dt.datetime.fromisoformat(row["start_at"]),
            end_at=dt.datetime.fromisoformat(row["end_at"]),
            location=row["location"],
            description=row["description"],
            reminder_sent_at=(
                dt.datetime.fromisoformat(row["reminder_sent_at"])
                if row["reminder_sent_at"]
                else None
            ),
        )

    def add_many(self, owner_id: int, events: Iterable[Event]) -> int:
        events = list(events)
        rows = [
            (
                owner_id,
                event.uid,
                event.source_key,
                event.course,
                event.subject,
                event.title,
                event.start_at.isoformat(),
                event.end_at.isoformat(),
                event.location,
                event.description,
            )
            for event in events
        ]
        with closing(self._connect()) as connection:
            connection.executemany(
                """
                INSERT INTO events
                (owner_id, uid, source_key, course, subject, title, start_at, end_at, location, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner_id, uid, start_at) DO UPDATE SET
                    course = excluded.course,
                    subject = excluded.subject,
                    title = excluded.title,
                    end_at = excluded.end_at,
                    location = excluded.location,
                    description = excluded.description,
                    reminder_sent_at = NULL
                """,
                rows,
            )
            connection.executemany(
                """
                INSERT OR IGNORE INTO event_sources
                    (owner_id, event_id, source_key, uid, start_at)
                SELECT ?, id, ?, uid, start_at
                FROM events
                WHERE owner_id = ? AND uid = ? AND start_at = ?
                """,
                [
                    (
                        owner_id,
                        event.source_key,
                        owner_id,
                        event.uid,
                        event.start_at.isoformat(),
                    )
                    for event in events
                    if event.source_key != "manual"
                ],
            )
            connection.commit()
            return connection.total_changes

    def add(self, event: Event) -> int:
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                """
                INSERT INTO events
                (owner_id, uid, source_key, course, subject, title, start_at, end_at, location, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.owner_id,
                    event.uid,
                    event.source_key,
                    event.course,
                    event.subject,
                    event.title,
                    event.start_at.isoformat(),
                    event.end_at.isoformat(),
                    event.location,
                    event.description,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid or 0)

    def list_between(self, owner_id: int, start: dt.datetime, end: dt.datetime) -> list[Event]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM events
                WHERE owner_id = ? AND start_at >= ? AND start_at < ?
                ORDER BY start_at
                """,
                (owner_id, start.isoformat(), end.isoformat()),
            )
            return [self._to_event(row) for row in rows]

    def get(self, owner_id: int, event_id: int) -> Event | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM events WHERE owner_id = ? AND id = ?",
                (owner_id, event_id),
            ).fetchone()
            return self._to_event(row) if row else None

    def delete(self, owner_id: int, event_id: int) -> bool:
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM events WHERE owner_id = ? AND id = ?",
                (owner_id, event_id),
            )
            connection.commit()
            return cursor.rowcount == 1

    def list_courses(self, owner_id: int) -> list[str]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT course FROM events
                WHERE owner_id = ?
                ORDER BY course
                """,
                (owner_id,),
            )
            return [row["course"] for row in rows]

    def delete_course(self, owner_id: int, course: str) -> int:
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM events WHERE owner_id = ? AND course = ?",
                (owner_id, course),
            )
            connection.execute(
                "UPDATE course_choices SET enabled = 0 WHERE owner_id = ? AND course = ?",
                (owner_id, course),
            )
            connection.commit()
            return cursor.rowcount

    def course_choices(self, owner_id: int, source_key: str) -> dict[str, bool]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT course, enabled FROM course_choices WHERE owner_id = ? AND source_key = ?",
                (owner_id, source_key),
            )
            return {row["course"]: bool(row["enabled"]) for row in rows}

    def synchronization_owners(self) -> list[int]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT DISTINCT owner_id FROM course_choices WHERE enabled = 1"
            )
            return [row["owner_id"] for row in rows]

    def set_course_choice(
        self, owner_id: int, source_key: str, course: str, enabled: bool
    ) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO course_choices(owner_id, source_key, course, enabled)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(owner_id, source_key, course)
                DO UPDATE SET enabled = excluded.enabled
                """,
                (owner_id, source_key, course, int(enabled)),
            )
            connection.commit()

    def synchronize_source(
        self, owner_id: int, source_key: str, events: list[Event]
    ) -> tuple[list[Event], list[Event], list[Event]]:
        choices = self.course_choices(owner_id, source_key)
        selected = {
            event.course for event in events if choices.get(event.course, False)
        }
        incoming = [event for event in events if event.course in selected]
        with closing(self._connect()) as connection:
            existing_rows = connection.execute(
                "SELECT * FROM events WHERE owner_id = ? AND source_key != 'manual'",
                (owner_id,),
            )
            existing = {
                (row["uid"], row["start_at"]): self._to_event(row)
                for row in existing_rows
            }
            incoming_by_key = {
                (event.uid, event.start_at.isoformat()): event for event in incoming
            }
            source_rows = connection.execute(
                """
                SELECT event_id, uid, start_at FROM event_sources
                WHERE owner_id = ? AND source_key = ?
                """,
                (owner_id, source_key),
            )
            previous_keys = {
                (row["uid"], row["start_at"]): row["event_id"] for row in source_rows
            }
            added = [
                event for key, event in incoming_by_key.items() if key not in existing
            ]
            removed = [
                existing[key]
                for key in previous_keys
                if key not in incoming_by_key and key in existing
            ]
            def fingerprint(event: Event) -> tuple:
                return (
                    event.uid,
                    event.course,
                    event.subject,
                    event.title,
                    event.start_at,
                    event.end_at,
                    event.location,
                    event.description,
                )

            changed = [
                event
                for key, event in incoming_by_key.items()
                if key in existing and fingerprint(event) != fingerprint(existing[key])
            ]
            for event in [*added, *changed]:
                connection.execute(
                    """
                    INSERT INTO events
                    (owner_id, uid, source_key, course, subject, title, start_at, end_at, location, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(owner_id, uid, start_at) DO UPDATE SET
                        course = excluded.course,
                        subject = excluded.subject, title = excluded.title,
                        end_at = excluded.end_at, location = excluded.location,
                        description = excluded.description, reminder_sent_at = NULL
                    """,
                    (
                        owner_id, event.uid, source_key, event.course, event.subject,
                        event.title, event.start_at.isoformat(), event.end_at.isoformat(),
                        event.location, event.description,
                    ),
                )
            connection.executemany(
                """
                INSERT OR IGNORE INTO event_sources
                    (owner_id, event_id, source_key, uid, start_at)
                SELECT ?, id, ?, uid, start_at
                FROM events
                WHERE owner_id = ? AND uid = ? AND start_at = ?
                """,
                [
                    (
                        owner_id,
                        source_key,
                        owner_id,
                        event.uid,
                        event.start_at.isoformat(),
                    )
                    for event in incoming
                ],
            )
            connection.executemany(
                """
                DELETE FROM event_sources
                WHERE owner_id = ? AND source_key = ? AND uid = ? AND start_at = ?
                """,
                [
                    (owner_id, source_key, event.uid, event.start_at.isoformat())
                    for event in removed
                ],
            )
            still_referenced = {
                row["event_id"]
                for row in connection.execute(
                    "SELECT event_id FROM event_sources WHERE owner_id = ?",
                    (owner_id,),
                )
            }
            removed = [event for event in removed if event.id not in still_referenced]
            connection.execute(
                """
                DELETE FROM events
                WHERE owner_id = ? AND source_key != 'manual'
                  AND id NOT IN (SELECT event_id FROM event_sources)
                """,
                (owner_id,),
            )
            connection.commit()
            return added, changed, removed

    def update(self, owner_id: int, event_id: int, values: dict[str, str]) -> bool:
        assignments = ", ".join(f"{field} = ?" for field in values)
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                f"UPDATE events SET {assignments}, reminder_sent_at = NULL "
                "WHERE owner_id = ? AND id = ?",
                [*values.values(), owner_id, event_id],
            )
            connection.commit()
            return cursor.rowcount == 1

    def due_for_reminder(
        self, now: dt.datetime, reminder_minutes: int
    ) -> list[Event]:
        lower = now + dt.timedelta(minutes=reminder_minutes - 1)
        upper = now + dt.timedelta(minutes=reminder_minutes + 1)
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM events
                WHERE reminder_sent_at IS NULL
                  AND start_at >= ? AND start_at < ?
                """,
                (lower.isoformat(), upper.isoformat()),
            )
            return [self._to_event(row) for row in rows]

    def mark_reminder_sent(self, event_id: int, sent_at: dt.datetime) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                "UPDATE events SET reminder_sent_at = ? WHERE id = ?",
                (sent_at.isoformat(), event_id),
            )
            connection.commit()
