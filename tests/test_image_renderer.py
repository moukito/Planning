from __future__ import annotations

import datetime as dt
import io
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from planning.image_renderer import render_schedule_image
from planning.models import Event


class ScheduleImageTest(unittest.TestCase):
    def test_day_and_week_images_are_generated_and_saved_for_preview(self) -> None:
        period_start = dt.datetime(2026, 9, 21, tzinfo=dt.timezone.utc)
        events = [
            Event(
                id=1,
                owner_id=123,
                uid="preview-1",
                source_key="manual",
                course="Math",
                subject="Algebra",
                title="Cours de mathématiques",
                start_at=period_start + dt.timedelta(hours=8, minutes=30),
                end_at=period_start + dt.timedelta(hours=10),
                location="Salle 101",
            ),
            Event(
                id=2,
                owner_id=123,
                uid="preview-2",
                source_key="manual",
                course="Physics",
                subject="Lab",
                title="Travaux pratiques",
                start_at=period_start + dt.timedelta(days=2, hours=13),
                end_at=period_start + dt.timedelta(days=2, hours=15),
                location="Laboratoire",
            ),
        ]
        output_dir = Path(__file__).parent / "output"
        output_dir.mkdir(exist_ok=True)

        cases = (
            ("day", period_start, period_start + dt.timedelta(days=1)),
            ("week", period_start, period_start + dt.timedelta(days=7)),
        )
        for period, start, end in cases:
            with self.subTest(period=period):
                image_data = render_schedule_image(
                    period, start, end, events, ZoneInfo("Europe/Paris")
                )
                image_path = output_dir / f"{period}_schedule_preview.png"
                image_path.write_bytes(image_data.getvalue())

                with Image.open(io.BytesIO(image_data.getvalue())) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertGreater(image.width, 0)
                    self.assertGreater(image.height, 0)
                    self.assertGreater(len(image_data.getvalue()), 1_000)


if __name__ == "__main__":
    unittest.main()
