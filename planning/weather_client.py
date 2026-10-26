from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

import aiohttp

from .weather_models import DailyForecast, HourlyForecast, WeatherForecastData

logger = logging.getLogger("planning.weather_client")

GEOCODING_API_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_API_URL = "https://api.open-meteo.com/v1/forecast"

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Ensoleillé",
    1: "Principalement dégagé",
    2: "Partiellement nuageux",
    3: "Couvert",
    45: "Brouillard",
    48: "Brouillard givrant",
    51: "Bruine légère",
    53: "Bruine modérée",
    55: "Bruine dense",
    56: "Bruine verglaçante légère",
    57: "Bruine verglaçante dense",
    61: "Pluie légère",
    63: "Pluie modérée",
    65: "Forte pluie",
    66: "Pluie verglaçante légère",
    67: "Pluie verglaçante forte",
    71: "Chute de neige légère",
    73: "Chute de neige modérée",
    75: "Forte chute de neige",
    77: "Grains de neige",
    80: "Averses de pluie légères",
    81: "Averses de pluie modérées",
    82: "Averses violentes",
    85: "Averses de neige légères",
    86: "Fortes averses de neige",
    95: "Orage",
    96: "Orage avec grêle légère",
    99: "Orage avec forte grêle",
}


def wmo_code_to_description(code: int) -> str:
    """Return French description for a given WMO weather code."""
    return WMO_WEATHER_CODES.get(code, "Inconnu")


class WeatherClientError(Exception):
    """Base exception for weather client errors."""


class WeatherClient:
    """Client for interacting with Open-Meteo APIs."""

    def __init__(self, session: aiohttp.ClientSession | None = None) -> None:
        self._session = session

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is not None and not self._session.closed:
            return self._session
        return aiohttp.ClientSession()

    async def geocode(self, city_name: str) -> tuple[str, float, float] | None:
        """Search for coordinates and formatted name of a city.

        Returns (location_name, latitude, longitude) or None if not found.
        """
        params = {
            "name": city_name.strip(),
            "count": 1,
            "language": "fr",
            "format": "json",
        }
        if self._session is not None and not self._session.closed:
            session = self._session
            close_session = False
        else:
            session = aiohttp.ClientSession()
            close_session = True

        try:
            async with session.get(GEOCODING_API_URL, params=params, timeout=aiohttp.ClientTimeout(total=10)) as response:
                if response.status != 200:
                    raise WeatherClientError(f"Geocoding API returned HTTP status {response.status}")
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError) as error:
            raise WeatherClientError(f"Failed to connect to geocoding API: {error}") from error
        finally:
            if close_session:
                await session.close()

        results = data.get("results")
        if not results:
            return None

        top = results[0]
        name = top.get("name", city_name)
        country = top.get("country")
        admin1 = top.get("admin1")
        
        parts = [name]
        if admin1 and admin1 != name:
            parts.append(admin1)
        if country:
            parts.append(country)
        formatted_name = ", ".join(parts[:2] if len(parts) > 2 else parts)

        latitude = float(top["latitude"])
        longitude = float(top["longitude"])
        return formatted_name, latitude, longitude

    async def get_forecast(
        self,
        latitude: float,
        longitude: float,
        location_name: str,
        timezone: str = "Europe/Paris",
        past_days: int = 1,
        forecast_days: int = 14,
    ) -> WeatherForecastData:
        """Fetch hourly and daily weather forecast data from Open-Meteo."""
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "temperature_2m,precipitation_probability,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": timezone,
            "past_days": past_days,
            "forecast_days": forecast_days,
        }
        if self._session is not None and not self._session.closed:
            session = self._session
            close_session = False
        else:
            session = aiohttp.ClientSession()
            close_session = True

        try:
            async with session.get(FORECAST_API_URL, params=params, timeout=aiohttp.ClientTimeout(total=10)) as response:
                if response.status != 200:
                    raise WeatherClientError(f"Forecast API returned HTTP status {response.status}")
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError) as error:
            raise WeatherClientError(f"Failed to connect to forecast API: {error}") from error
        finally:
            if close_session:
                await session.close()

        tz = ZoneInfo(timezone) if isinstance(timezone, str) else timezone
        hourly_data = data.get("hourly", {})
        daily_data = data.get("daily", {})

        times: list[str] = hourly_data.get("time", [])
        temps: list[float] = hourly_data.get("temperature_2m", [])
        precip_probs: list[int | float | None] = hourly_data.get("precipitation_probability", [])
        weather_codes: list[int] = hourly_data.get("weather_code", [])
        wind_speeds: list[float] = hourly_data.get("wind_speed_10m", [])

        hourly_forecasts: list[HourlyForecast] = []
        for i, time_str in enumerate(times):
            parsed_time = dt.datetime.fromisoformat(time_str).replace(tzinfo=tz)
            code = int(weather_codes[i]) if i < len(weather_codes) else 0
            temp = float(temps[i]) if i < len(temps) else 0.0
            prob = int(precip_probs[i]) if i < len(precip_probs) and precip_probs[i] is not None else 0
            wind = float(wind_speeds[i]) if i < len(wind_speeds) else 0.0
            hourly_forecasts.append(
                HourlyForecast(
                    time=parsed_time,
                    temperature=temp,
                    precipitation_probability=prob,
                    weather_code=code,
                    weather_description=wmo_code_to_description(code),
                    wind_speed=wind,
                )
            )

        daily_dates: list[str] = daily_data.get("time", [])
        daily_codes: list[int] = daily_data.get("weather_code", [])
        daily_tmax: list[float] = daily_data.get("temperature_2m_max", [])
        daily_tmin: list[float] = daily_data.get("temperature_2m_min", [])
        daily_precip: list[float] = daily_data.get("precipitation_sum", [])

        daily_forecasts: list[DailyForecast] = []
        for i, date_str in enumerate(daily_dates):
            parsed_date = dt.date.fromisoformat(date_str)
            code = int(daily_codes[i]) if i < len(daily_codes) else 0
            tmin = float(daily_tmin[i]) if i < len(daily_tmin) else 0.0
            tmax = float(daily_tmax[i]) if i < len(daily_tmax) else 0.0
            precip = float(daily_precip[i]) if i < len(daily_precip) else 0.0
            daily_forecasts.append(
                DailyForecast(
                    date=parsed_date,
                    temperature_min=tmin,
                    temperature_max=tmax,
                    weather_code=code,
                    weather_description=wmo_code_to_description(code),
                    precipitation_sum=precip,
                )
            )

        return WeatherForecastData(
            location_name=location_name,
            latitude=latitude,
            longitude=longitude,
            hourly=hourly_forecasts,
            daily=daily_forecasts,
        )
