from __future__ import annotations

from contextlib import closing

import psycopg
from psycopg.rows import dict_row

from .weather_models import UserWeatherPreference


class WeatherRepository:
    """PostgreSQL persistence for user weather preferences and notifications."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise RuntimeError("DATABASE_URL is required")
        self.database_url = database_url
        self._initialize()

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS user_weather_preferences (
                    user_id BIGINT PRIMARY KEY,
                    location_name TEXT NOT NULL,
                    latitude DOUBLE PRECISION NOT NULL,
                    longitude DOUBLE PRECISION NOT NULL,
                    is_subscribed BOOLEAN NOT NULL DEFAULT FALSE
                );
                """
            )
            connection.commit()

    @staticmethod
    def _to_preference(row: dict) -> UserWeatherPreference:
        return UserWeatherPreference(
            user_id=row["user_id"],
            location_name=row["location_name"],
            latitude=row["latitude"],
            longitude=row["longitude"],
            is_subscribed=row["is_subscribed"],
        )

    def get_preference(self, user_id: int) -> UserWeatherPreference | None:
        """Fetch preference for a given user if set."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT user_id, location_name, latitude, longitude, is_subscribed
                FROM user_weather_preferences
                WHERE user_id = %s
                """,
                (user_id,),
            ).fetchone()
            return self._to_preference(row) if row else None

    def set_location(
        self,
        user_id: int,
        location_name: str,
        latitude: float,
        longitude: float,
    ) -> UserWeatherPreference:
        """Save or update custom location for a user."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                INSERT INTO user_weather_preferences (user_id, location_name, latitude, longitude, is_subscribed)
                VALUES (%s, %s, %s, %s, FALSE)
                ON CONFLICT (user_id) DO UPDATE SET
                    location_name = EXCLUDED.location_name,
                    latitude = EXCLUDED.latitude,
                    longitude = EXCLUDED.longitude
                RETURNING user_id, location_name, latitude, longitude, is_subscribed;
                """,
                (user_id, location_name, latitude, longitude),
            ).fetchone()
            connection.commit()
            assert row is not None
            return self._to_preference(row)

    def set_subscription(
        self,
        user_id: int,
        is_subscribed: bool,
        default_location: str = "Villeurbanne, France",
        default_latitude: float = 45.7719,
        default_longitude: float = 4.8902,
    ) -> UserWeatherPreference:
        """Enable or disable evening forecast notifications for a user."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                INSERT INTO user_weather_preferences (user_id, location_name, latitude, longitude, is_subscribed)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    is_subscribed = EXCLUDED.is_subscribed
                RETURNING user_id, location_name, latitude, longitude, is_subscribed;
                """,
                (user_id, default_location, default_latitude, default_longitude, is_subscribed),
            ).fetchone()
            connection.commit()
            assert row is not None
            return self._to_preference(row)

    def list_subscribers(self) -> list[UserWeatherPreference]:
        """List all users opted in to evening weather notifications."""
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT user_id, location_name, latitude, longitude, is_subscribed
                FROM user_weather_preferences
                WHERE is_subscribed = TRUE
                """
            ).fetchall()
            return [self._to_preference(row) for row in rows]
