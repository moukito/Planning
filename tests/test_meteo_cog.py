from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import discord

from planning.cogs.meteo import MeteoCog, parse_schedule_date
from planning.weather_models import (
    DailyForecast,
    HourlyForecast,
    UserWeatherPreference,
    WeatherForecastData,
)


class MeteoCogTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.tz = ZoneInfo("Europe/Paris")
        self.bot = MagicMock()
        self.bot.settings.timezone = self.tz
        self.bot.settings.meteo_evening_time = dt.time(20, 0, tzinfo=self.tz)
        self.bot.settings.default_meteo_location = "Villeurbanne, France"
        self.bot.settings.default_latitude = 45.7719
        self.bot.settings.default_longitude = 4.8902

        self.mock_repo = MagicMock()
        self.mock_client = MagicMock()

        self.cog = MeteoCog(
            bot=self.bot,
            weather_client=self.mock_client,
            weather_repository=self.mock_repo,
        )

        self.sample_forecast = WeatherForecastData(
            location_name="Villeurbanne, France",
            latitude=45.7719,
            longitude=4.8902,
            hourly=[
                HourlyForecast(
                    time=dt.datetime(2026, 10, 17, 12, 0, tzinfo=self.tz),
                    temperature=18.0,
                    precipitation_probability=10,
                    weather_code=0,
                    weather_description="Ensoleillé",
                    wind_speed=10.0,
                )
            ],
            daily=[
                DailyForecast(
                    date=dt.date(2026, 10, 17),
                    temperature_min=10.0,
                    temperature_max=19.0,
                    weather_code=0,
                    weather_description="Ensoleillé",
                    precipitation_sum=0.0,
                )
            ],
        )
        self.mock_client.get_forecast = AsyncMock(return_value=self.sample_forecast)

    def test_parse_schedule_date(self) -> None:
        d = parse_schedule_date("21-09-2026", self.tz)
        self.assertEqual(d, dt.date(2026, 9, 21))
        with self.assertRaises(ValueError):
            parse_schedule_date("invalid-date", self.tz)

    async def test_meteo_daytime_vs_evening(self) -> None:
        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = MagicMock()
        interaction.user.id = 123
        interaction.user.send = AsyncMock()
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        self.mock_repo.get_preference.return_value = None

        # Daytime: 14:00 (before 20:00)
        daytime = dt.datetime(2026, 10, 17, 14, 0, tzinfo=self.tz)
        with patch("planning.cogs.meteo.dt.datetime") as mock_dt:
            mock_dt.now.return_value = daytime
            mock_dt.strptime = dt.datetime.strptime
            await self.cog.meteo.callback(self.cog, interaction)
            self.mock_client.get_forecast.assert_called_once()
            interaction.user.send.assert_called_once()

        self.mock_client.get_forecast.reset_mock()
        interaction.user.send.reset_mock()

        # Evening: 20:30 (after 20:00) -> targets tomorrow
        evening = dt.datetime(2026, 10, 17, 20, 30, tzinfo=self.tz)
        with patch("planning.cogs.meteo.dt.datetime") as mock_dt:
            mock_dt.now.return_value = evening
            mock_dt.strptime = dt.datetime.strptime
            await self.cog.meteo.callback(self.cog, interaction)
            self.mock_client.get_forecast.assert_called_once()
            interaction.user.send.assert_called_once()

    async def test_meteo_set_location_success(self) -> None:
        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = MagicMock()
        interaction.user.id = 123
        interaction.response = MagicMock()
        interaction.response.defer = AsyncMock()
        interaction.followup = MagicMock()
        interaction.followup.send = AsyncMock()

        self.mock_client.geocode = AsyncMock(return_value=("Paris, France", 48.85, 2.35))

        await self.cog.meteo_set_location.callback(self.cog, interaction, city="Paris")
        self.mock_repo.set_location.assert_called_once_with(123, "Paris, France", 48.85, 2.35)
        interaction.followup.send.assert_called_once()
        self.assertIn("Paris, France", interaction.followup.send.call_args[0][0])

    async def test_meteo_set_location_not_found(self) -> None:
        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = MagicMock()
        interaction.user.id = 123
        interaction.response = MagicMock()
        interaction.response.defer = AsyncMock()
        interaction.followup = MagicMock()
        interaction.followup.send = AsyncMock()

        self.mock_client.geocode = AsyncMock(return_value=None)

        await self.cog.meteo_set_location.callback(self.cog, interaction, city="UnknownPlace")
        interaction.followup.send.assert_called_once()
        self.assertIn("Ville introuvable", interaction.followup.send.call_args[0][0])

    async def test_meteo_subscribe_and_unsubscribe(self) -> None:
        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = MagicMock()
        interaction.user.id = 123
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        await self.cog.meteo_subscribe.callback(self.cog, interaction)
        self.mock_repo.set_subscription.assert_called_once_with(
            123,
            True,
            default_location="Villeurbanne, France",
            default_latitude=45.7719,
            default_longitude=4.8902,
        )

        self.mock_repo.set_subscription.reset_mock()
        await self.cog.meteo_unsubscribe.callback(self.cog, interaction)
        self.mock_repo.set_subscription.assert_called_once_with(123, False)

    async def test_evening_meteo_loop(self) -> None:
        subscribers = [
            UserWeatherPreference(
                user_id=456,
                location_name="Lyon, France",
                latitude=45.75,
                longitude=4.85,
                is_subscribed=True,
            )
        ]
        self.mock_repo.list_subscribers.return_value = subscribers

        mock_user = MagicMock()
        mock_user.send = AsyncMock()
        self.bot.get_user.return_value = mock_user

        await self.cog.evening_meteo_loop()

        self.mock_client.get_forecast.assert_called_once_with(
            45.75, 4.85, "Lyon, France", timezone="Europe/Paris"
        )
        mock_user.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
