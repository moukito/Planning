from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .weather_models import DailyForecast, HourlyForecast, WeatherForecastData

BACKGROUND = "#111827"
SURFACE = "#1F2937"
SURFACE_LIGHT = "#374151"
BORDER = "#4B5563"
TEXT = "#F9FAFB"
MUTED = "#9CA3AF"
PRIMARY = "#3B82F6"
TEMP_WARM = "#F87171"
TEMP_COOL = "#60A5FA"
RAIN_COLOR = "#38BDF8"
ACCENT_GREEN = "#34D399"

FRENCH_WEEKDAYS = (
    "Lundi",
    "Mardi",
    "Mercredi",
    "Jeudi",
    "Vendredi",
    "Samedi",
    "Dimanche",
)

FRENCH_WEEKDAYS_SHORT = (
    "Lun.",
    "Mar.",
    "Mer.",
    "Jeu.",
    "Ven.",
    "Sam.",
    "Dim.",
)

FRENCH_MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)

FRENCH_MONTHS_SHORT = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        Path(r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"),
        Path(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        ),
    )
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                pass
    return ImageFont.load_default()


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    cx: float,
    cy: float,
    font: ImageFont.ImageFont,
    fill: str,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text((cx - width / 2, cy - height / 2), text, font=font, fill=fill)


def _fit_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int
) -> str:
    if not text:
        return ""
    bbox = draw.textbbox((0, 0), text, font=font)
    if (bbox[2] - bbox[0]) <= max_width:
        return text

    truncated = text
    while truncated and (draw.textbbox((0, 0), truncated + "…", font=font)[2] - draw.textbbox((0, 0), truncated + "…", font=font)[0]) > max_width:
        truncated = truncated[:-1]
    return (truncated + "…") if truncated else text


def render_day_weather_image(
    forecast: WeatherForecastData,
    target_date: dt.date,
    timezone: dt.tzinfo,
) -> io.BytesIO:
    """Render a visual dark-themed forecast card for a single day."""
    width = 1020
    height = 620
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    title_font = _font(26, bold=True)
    subtitle_font = _font(16)
    section_font = _font(18, bold=True)
    body_font = _font(14)
    small_font = _font(12)
    big_temp_font = _font(32, bold=True)

    # Filter daily data for target date
    daily_entry: DailyForecast | None = None
    for d in forecast.daily:
        if d.date == target_date:
            daily_entry = d
            break

    # Filter hourly data for target date
    day_hourly = [h for h in forecast.hourly if h.time.astimezone(timezone).date() == target_date]

    # Header
    weekday_str = FRENCH_WEEKDAYS[target_date.weekday()]
    month_str = FRENCH_MONTHS[target_date.month - 1]
    date_str = f"{weekday_str} {target_date.day:02d} {month_str} {target_date.year}"

    draw.text((32, 28), f"Météo • {forecast.location_name}", font=title_font, fill=TEXT)
    draw.text((32, 68), date_str, font=subtitle_font, fill=MUTED)

    # Top Summary Card
    summary_top = 105
    summary_bottom = 205
    draw.rounded_rectangle((32, summary_top, width - 32, summary_bottom), radius=12, fill=SURFACE, outline=SURFACE_LIGHT, width=1)

    if daily_entry:
        desc = daily_entry.weather_description
        tmin = f"{daily_entry.temperature_min:.1f}°C"
        tmax = f"{daily_entry.temperature_max:.1f}°C"
        precip = f"{daily_entry.precipitation_sum:.1f} mm"
    elif day_hourly:
        temps = [h.temperature for h in day_hourly]
        tmin = f"{min(temps):.1f}°C"
        tmax = f"{max(temps):.1f}°C"
        desc = day_hourly[len(day_hourly) // 2].weather_description
        precip = "N/A"
    else:
        tmin, tmax, desc, precip = "N/A", "N/A", "Pas de données", "N/A"

    # Summary metrics columns
    # Column 1: Condition
    draw.text((56, summary_top + 20), "Condition générale", font=small_font, fill=MUTED)
    draw.text((56, summary_top + 45), _fit_text(draw, desc, section_font, 260), font=section_font, fill=TEXT)

    # Column 2: Min / Max Temp
    draw.text((360, summary_top + 20), "Températures", font=small_font, fill=MUTED)
    draw.text((360, summary_top + 45), f"Min: {tmin}", font=body_font, fill=TEMP_COOL)
    draw.text((470, summary_top + 45), f"Max: {tmax}", font=body_font, fill=TEMP_WARM)

    # Column 3: Precipitation Sum
    draw.text((640, summary_top + 20), "Précipitations", font=small_font, fill=MUTED)
    draw.text((640, summary_top + 45), f"Total: {precip}", font=body_font, fill=RAIN_COLOR)

    # Column 4: Location Coordinates
    draw.text((820, summary_top + 20), "Coordonnées", font=small_font, fill=MUTED)
    draw.text((820, summary_top + 45), f"{forecast.latitude:.2f}°N, {forecast.longitude:.2f}°E", font=small_font, fill=MUTED)

    # Hourly Grid
    # Select 8 representative hours across the day: 00h, 03h, 06h, 09h, 12h, 15h, 18h, 21h
    target_hours = (0, 3, 6, 9, 12, 15, 18, 21)
    hourly_slots: list[HourlyForecast | None] = []
    for th in target_hours:
        match = None
        for h in day_hourly:
            local_h = h.time.astimezone(timezone)
            if local_h.hour == th:
                match = h
                break
        hourly_slots.append(match)

    grid_top = 230
    grid_bottom = height - 32
    col_width = (width - 64 - (len(target_hours) - 1) * 12) / len(target_hours)

    for i, (th, slot) in enumerate(zip(target_hours, hourly_slots)):
        col_x = 32 + i * (col_width + 12)
        col_right = col_x + col_width

        draw.rounded_rectangle(
            (col_x, grid_top, col_right, grid_bottom),
            radius=10,
            fill=SURFACE,
            outline=SURFACE_LIGHT,
            width=1,
        )

        cx = (col_x + col_right) / 2

        # Hour label
        _draw_centered_text(draw, f"{th:02d}:00", cx, grid_top + 28, section_font, TEXT)
        draw.line((col_x + 12, grid_top + 50, col_right - 12, grid_top + 50), fill=SURFACE_LIGHT, width=1)

        if slot is not None:
            # Temperature
            temp_str = f"{slot.temperature:.0f}°"
            _draw_centered_text(draw, temp_str, cx, grid_top + 95, big_temp_font, TEMP_WARM if slot.temperature >= 15 else TEMP_COOL)

            # Weather description
            short_desc = _fit_text(draw, slot.weather_description, small_font, int(col_width - 16))
            _draw_centered_text(draw, short_desc, cx, grid_top + 160, small_font, TEXT)

            # Precipitation Probability
            precip_prob_str = f"💧 {slot.precipitation_probability}%"
            _draw_centered_text(draw, precip_prob_str, cx, grid_top + 230, small_font, RAIN_COLOR)

            # Wind speed
            wind_str = f"💨 {slot.wind_speed:.0f} km/h"
            _draw_centered_text(draw, wind_str, cx, grid_top + 280, small_font, MUTED)
        else:
            _draw_centered_text(draw, "-", cx, grid_top + 150, body_font, MUTED)

    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output


def render_week_weather_image(
    forecast: WeatherForecastData,
    start_date: dt.date,
    timezone: dt.tzinfo,
) -> io.BytesIO:
    """Render a visual dark-themed 7-day weekly overview card."""
    width = 1100
    height = 580
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    title_font = _font(26, bold=True)
    subtitle_font = _font(16)
    day_name_font = _font(18, bold=True)
    date_font = _font(13)
    temp_font = _font(20, bold=True)
    body_font = _font(13)
    small_font = _font(12)

    # 7 days from start_date
    week_dates = [start_date + dt.timedelta(days=i) for i in range(7)]
    end_date = week_dates[-1]

    # Header
    start_str = f"{start_date.day} {FRENCH_MONTHS[start_date.month - 1]}"
    end_str = f"{end_date.day} {FRENCH_MONTHS[end_date.month - 1]} {end_date.year}"

    draw.text((32, 28), f"Météo • {forecast.location_name}", font=title_font, fill=TEXT)
    draw.text((32, 68), f"Semaine du {start_str} au {end_str}", font=subtitle_font, fill=MUTED)

    # Daily cards
    card_top = 115
    card_bottom = height - 32
    col_width = (width - 64 - 6 * 14) / 7

    today = dt.datetime.now(timezone).date()

    for i, day_date in enumerate(week_dates):
        col_x = 32 + i * (col_width + 14)
        col_right = col_x + col_width

        is_today = day_date == today
        card_fill = SURFACE
        outline_color = PRIMARY if is_today else SURFACE_LIGHT
        border_width = 2 if is_today else 1

        draw.rounded_rectangle(
            (col_x, card_top, col_right, card_bottom),
            radius=12,
            fill=card_fill,
            outline=outline_color,
            width=border_width,
        )

        cx = (col_x + col_right) / 2

        # Day Name & Date
        day_label = FRENCH_WEEKDAYS[day_date.weekday()]
        date_label = f"{day_date.day:02d} {FRENCH_MONTHS_SHORT[day_date.month - 1]}"

        _draw_centered_text(draw, day_label, cx, card_top + 28, day_name_font, PRIMARY if is_today else TEXT)
        _draw_centered_text(draw, date_label, cx, card_top + 54, date_font, MUTED)
        draw.line((col_x + 12, card_top + 72, col_right - 12, card_top + 72), fill=SURFACE_LIGHT, width=1)

        # Find daily forecast entry
        daily_entry: DailyForecast | None = None
        for d in forecast.daily:
            if d.date == day_date:
                daily_entry = d
                break

        if daily_entry:
            # Condition text
            desc = _fit_text(draw, daily_entry.weather_description, body_font, int(col_width - 16))
            _draw_centered_text(draw, desc, cx, card_top + 115, body_font, TEXT)

            # Max Temp
            _draw_centered_text(draw, f"Max {daily_entry.temperature_max:.0f}°C", cx, card_top + 180, temp_font, TEMP_WARM)

            # Min Temp
            _draw_centered_text(draw, f"Min {daily_entry.temperature_min:.0f}°C", cx, card_top + 230, body_font, TEMP_COOL)

            # Precipitation
            precip_str = f"💧 {daily_entry.precipitation_sum:.1f} mm"
            _draw_centered_text(draw, precip_str, cx, card_top + 310, small_font, RAIN_COLOR)
        else:
            _draw_centered_text(draw, "Pas de données", cx, card_top + 160, small_font, MUTED)

    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
