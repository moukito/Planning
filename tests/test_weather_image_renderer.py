from __future__ import annotations

import datetime as dt
import io
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from planning.weather_image_renderer import (
    render_day_weather_image,
    render_week_weather_image,
)
from planning.weather_models import (
    DailyForecast,
    HourlyForecast,
    WeatherForecastData,
)


class WeatherImageRendererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tz = ZoneInfo("Europe/Paris")
        self.base_date = dt.date(2026, 10, 17)

        hourly: list[HourlyForecast] = []
        for h in range(24):
            t = dt.datetime(2026, 10, 17, h, 0, tzinfo=self.tz)
            hourly.append(
                HourlyForecast(
                    time=t,
                    temperature=10.0 + (h % 10),
                    precipitation_probability=10 if h > 12 else 0,
                    weather_code=0 if h < 12 else 61,
                    weather_description="Ensoleillé" if h < 12 else "Pluie légère",
                    wind_speed=12.0,
                )
            )

        daily: list[DailyForecast] = []
        for d in range(14):
            day_date = self.base_date + dt.timedelta(days=d)
            daily.append(
                DailyForecast(
                    date=day_date,
                    temperature_min=8.0 + (d % 3),
                    temperature_max=18.0 + (d % 4),
                    weather_code=0 if d % 2 == 0 else 2,
                    weather_description="Ensoleillé" if d % 2 == 0 else "Partiellement nuageux",
                    precipitation_sum=0.0 if d % 2 == 0 else 2.5,
                )
            )

        self.forecast = WeatherForecastData(
            location_name="Villeurbanne, France",
            latitude=45.7719,
            longitude=4.8902,
            hourly=hourly,
            daily=daily,
        )

        self.output_dir = Path(__file__).parent / "output"
        self.output_dir.mkdir(exist_ok=True)

    def test_render_day_weather_image(self) -> None:
        buf = render_day_weather_image(self.forecast, self.base_date, self.tz)
        png_bytes = buf.getvalue()
        self.assertGreater(len(png_bytes), 1000)

        preview_path = self.output_dir / "day_weather_preview.png"
        preview_path.write_bytes(png_bytes)

        with Image.open(io.BytesIO(png_bytes)) as img:
            self.assertEqual(img.format, "PNG")
            self.assertEqual(img.width, 1020)
            self.assertEqual(img.height, 620)

    def test_render_week_weather_image(self) -> None:
        buf = render_week_weather_image(self.forecast, self.base_date, self.tz)
        png_bytes = buf.getvalue()
        self.assertGreater(len(png_bytes), 1000)

        preview_path = self.output_dir / "week_weather_preview.png"
        preview_path.write_bytes(png_bytes)

        with Image.open(io.BytesIO(png_bytes)) as img:
            self.assertEqual(img.format, "PNG")
            self.assertEqual(img.width, 1100)
            self.assertEqual(img.height, 580)


if __name__ == "__main__":
    unittest.main()
