from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from planning.weather_models import UserWeatherPreference
from planning.weather_repository import WeatherRepository


class WeatherRepositoryTest(unittest.TestCase):
    @patch("planning.weather_repository.psycopg.connect")
    def test_initialize_and_get_preference(self, mock_connect: MagicMock) -> None:
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        mock_conn.execute.return_value.fetchone.return_value = {
            "user_id": 12345,
            "location_name": "Lyon, France",
            "latitude": 45.75,
            "longitude": 4.85,
            "is_subscribed": True,
        }

        repo = WeatherRepository("postgresql://user:pass@localhost/db")
        pref = repo.get_preference(12345)

        self.assertIsNotNone(pref)
        assert pref is not None
        self.assertEqual(pref.user_id, 12345)
        self.assertEqual(pref.location_name, "Lyon, France")
        self.assertEqual(pref.latitude, 45.75)
        self.assertEqual(pref.longitude, 4.85)
        self.assertTrue(pref.is_subscribed)

    @patch("planning.weather_repository.psycopg.connect")
    def test_set_location(self, mock_connect: MagicMock) -> None:
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        mock_conn.execute.return_value.fetchone.return_value = {
            "user_id": 12345,
            "location_name": "Paris, France",
            "latitude": 48.85,
            "longitude": 2.35,
            "is_subscribed": False,
        }

        repo = WeatherRepository("postgresql://user:pass@localhost/db")
        pref = repo.set_location(12345, "Paris, France", 48.85, 2.35)

        self.assertEqual(pref.location_name, "Paris, France")
        self.assertFalse(pref.is_subscribed)

    @patch("planning.weather_repository.psycopg.connect")
    def test_set_subscription_and_list_subscribers(self, mock_connect: MagicMock) -> None:
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        mock_conn.execute.return_value.fetchone.return_value = {
            "user_id": 12345,
            "location_name": "Villeurbanne, France",
            "latitude": 45.7719,
            "longitude": 4.8902,
            "is_subscribed": True,
        }
        mock_conn.execute.return_value.fetchall.return_value = [
            {
                "user_id": 12345,
                "location_name": "Villeurbanne, France",
                "latitude": 45.7719,
                "longitude": 4.8902,
                "is_subscribed": True,
            }
        ]

        repo = WeatherRepository("postgresql://user:pass@localhost/db")
        pref = repo.set_subscription(12345, True)
        self.assertTrue(pref.is_subscribed)

        subscribers = repo.list_subscribers()
        self.assertEqual(len(subscribers), 1)
        self.assertEqual(subscribers[0].user_id, 12345)


if __name__ == "__main__":
    unittest.main()
