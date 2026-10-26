from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from planning.weather_client import (
    WeatherClient,
    WeatherClientError,
    wmo_code_to_description,
)
from planning.weather_models import DailyForecast, HourlyForecast, WeatherForecastData


class WeatherClientTest(unittest.IsolatedAsyncioTestCase):
    def test_wmo_code_to_description(self) -> None:
        self.assertEqual(wmo_code_to_description(0), "Ensoleillé")
        self.assertEqual(wmo_code_to_description(2), "Partiellement nuageux")
        self.assertEqual(wmo_code_to_description(61), "Pluie légère")
        self.assertEqual(wmo_code_to_description(95), "Orage")
        self.assertEqual(wmo_code_to_description(9999), "Inconnu")

    async def test_geocode_success(self) -> None:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "results": [
                    {
                        "name": "Paris",
                        "latitude": 48.8534,
                        "longitude": 2.3488,
                        "country": "France",
                        "admin1": "Île-de-France",
                    }
                ]
            }
        )

        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_response

        mock_session = MagicMock()
        mock_session.closed = False
        mock_session.get.return_value = mock_cm

        client = WeatherClient(session=mock_session)
        result = await client.geocode("Paris")
        self.assertIsNotNone(result)
        assert result is not None
        name, lat, lon = result
        self.assertIn("Paris", name)
        self.assertAlmostEqual(lat, 48.8534)
        self.assertAlmostEqual(lon, 2.3488)

    async def test_geocode_not_found(self) -> None:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={})

        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_response

        mock_session = MagicMock()
        mock_session.closed = False
        mock_session.get.return_value = mock_cm

        client = WeatherClient(session=mock_session)
        result = await client.geocode("UnknownCityXYZ")
        self.assertIsNone(result)

    async def test_get_forecast_success(self) -> None:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "hourly": {
                    "time": ["2026-10-17T00:00", "2026-10-17T01:00"],
                    "temperature_2m": [12.5, 11.8],
                    "precipitation_probability": [10, 20],
                    "weather_code": [0, 2],
                    "wind_speed_10m": [8.2, 9.5],
                },
                "daily": {
                    "time": ["2026-10-17", "2026-10-18"],
                    "weather_code": [0, 61],
                    "temperature_2m_max": [18.2, 16.0],
                    "temperature_2m_min": [10.1, 9.5],
                    "precipitation_sum": [0.0, 3.2],
                },
            }
        )

        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_response

        mock_session = MagicMock()
        mock_session.closed = False
        mock_session.get.return_value = mock_cm

        client = WeatherClient(session=mock_session)
        forecast = await client.get_forecast(
            45.7719, 4.8902, "Villeurbanne, France", timezone="Europe/Paris"
        )
        self.assertEqual(forecast.location_name, "Villeurbanne, France")
        self.assertEqual(len(forecast.hourly), 2)
        self.assertEqual(len(forecast.daily), 2)
        self.assertEqual(forecast.hourly[0].temperature, 12.5)
        self.assertEqual(forecast.hourly[0].weather_description, "Ensoleillé")
        self.assertEqual(forecast.daily[1].weather_description, "Pluie légère")
        self.assertEqual(forecast.daily[1].precipitation_sum, 3.2)


if __name__ == "__main__":
    unittest.main()
