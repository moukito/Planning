from __future__ import annotations

import datetime as dt
import io
import math
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from .formatting import local_time
from .models import Event

BACKGROUND = "#111827"
SURFACE = "#1F2937"
GRID = "#374151"
TEXT = "#F9FAFB"
MUTED = "#9CA3AF"
EVENT_COLORS = ("#2563EB", "#7C3AED", "#059669", "#D97706", "#DB2777")
FRENCH_WEEKDAYS = (
    "Lundi",
    "Mardi",
    "Mercredi",
    "Jeudi",
    "Vendredi",
    "Samedi",
    "Dimanche",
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


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        Path(r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> str:
    if draw.textbbox((0, 0), text, font=font)[2] <= width:
        return text
    suffix = "..."
    while text and draw.textbbox((0, 0), text + suffix, font=font)[2] > width:
        text = text[:-1]
    return text + suffix


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    center_x: float,
    y: float,
    font: ImageFont.ImageFont,
    fill: str,
) -> None:
    bounds = draw.textbbox((0, 0), text, font=font)
    text_width = bounds[2] - bounds[0]
    draw.text((center_x - text_width / 2, y), text, fill=fill, font=font)


def _text_height(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    bounds = draw.textbbox((0, 0), text, font=font)
    return bounds[3] - bounds[1]


def render_schedule_image(
    period: str,
    period_start: dt.datetime,
    period_end: dt.datetime,
    events: list[Event],
    timezone: ZoneInfo,
) -> io.BytesIO:
    """Render a day or week schedule as a PNG ready for a Discord attachment."""
    day_view = period == "day"
    day_count = 1 if day_view else 7
    local_start = period_start.astimezone(timezone)
    local_end = period_end.astimezone(timezone)
    first_hour = min(8, min((local_time(event.start_at, timezone).hour for event in events), default=7))
    last_hour = max(18, max((math.ceil(local_time(event.end_at, timezone).hour +
                                         local_time(event.end_at, timezone).minute / 60)
                             for event in events), default=21))
    last_hour = min(last_hour, 24)

    left = 92
    top = 96
    column_width = 360 if day_view else 220
    row_height = 72
    width = left + day_count * column_width + 32
    height = top + (last_hour - first_hour) * row_height + 40
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    header_font = _font(18, bold=True)
    body_font = _font(15)
    small_font = _font(13)

    for day_index in range(day_count):
        x = left + day_index * column_width
        day = local_start.date() + dt.timedelta(days=day_index)
        card_right = x + column_width - 4
        card_center = (x + 4 + card_right) / 2
        draw.rounded_rectangle((x + 4, 16, card_right, top - 8), 8, fill=SURFACE)
        _draw_centered(
            draw,
            FRENCH_WEEKDAYS[day.weekday()],
            card_center,
            23,
            header_font,
            TEXT,
        )
        _draw_centered(
            draw,
            f"{day.day:02d} {FRENCH_MONTHS[day.month - 1]} {day.year}",
            card_center,
            53,
            header_font,
            TEXT,
        )

    for hour in range(first_hour, last_hour + 1):
        y = top + (hour - first_hour) * row_height
        draw.text((16, y - 9), f"{hour:02d}:00", fill=MUTED, font=small_font)
        draw.line((left, y, width - 16, y), fill=GRID, width=1)

    for index, event in enumerate(events):
        start = local_time(event.start_at, timezone)
        end = local_time(event.end_at, timezone)
        day_index = (start.date() - local_start.date()).days
        if not 0 <= day_index < day_count:
            continue
        start_minutes = start.hour * 60 + start.minute
        end_minutes = max(start_minutes + 30, end.hour * 60 + end.minute)
        x = left + day_index * column_width + 8
        y = top + ((start_minutes / 60) - first_hour) * row_height
        bottom = top + ((end_minutes / 60) - first_hour) * row_height
        y = max(top + 2, y)
        bottom = min(height - 8, max(y + 50, bottom))
        card_color = EVENT_COLORS[index % len(EVENT_COLORS)]
        card_right = x + column_width - 16
        card_center = (x + card_right) / 2
        draw.rounded_rectangle((x, y, card_right, bottom), 8, fill=card_color)
        title = event.title or event.subject or event.course if event.course == "Personal" else event.course or event.title or event.subject
        title = _fit_text(draw, title, header_font, column_width - 38)
        times = f"{start:%H:%M} - {end:%H:%M}"
        details = _fit_text(draw, event.location, small_font, column_width - 38)
        lines = [(title, header_font), (times, body_font)]
        if event.location and bottom - y >= 78:
            lines.append((details, small_font))
        line_gap = 10
        content_height = sum(_text_height(draw, text, font) for text, font in lines)
        content_height += line_gap * (len(lines) - 1)
        content_y = y + (bottom - y - content_height) / 2
        for line_index, (text, font) in enumerate(lines):
            _draw_centered(draw, text, card_center, content_y, font, TEXT)
            content_y += _text_height(draw, text, font) + line_gap

    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
