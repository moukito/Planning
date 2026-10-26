from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class HourlyForecast:
    time: dt.datetime
    temperature: float
    precipitation_probability: int
    weather_code: int
    weather_description: str
    wind_speed: float


@dataclass(frozen=True)
class DailyForecast:
    date: dt.date
    temperature_min: float
    temperature_max: float
    weather_code: int
    weather_description: str
    precipitation_sum: float


@dataclass(frozen=True)
class WeatherForecastData:
    location_name: str
    latitude: float
    longitude: float
    hourly: list[HourlyForecast]
    daily: list[DailyForecast]


@dataclass(frozen=True)
class UserWeatherPreference:
    user_id: int
    location_name: str
    latitude: float
    longitude: float
    is_subscribed: bool
