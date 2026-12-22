#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import exambuddy as eb


TOPICS = [
    eb.Topic("Physics", "Electromagnetism", 5, 8),
    eb.Topic("Physics", "Optics", 3, 4),
    eb.Topic("Maths", "Calculus", 4, 6),
    eb.Topic("Maths", "Probability", 2, 3),
    eb.Topic("Chemistry", "Organic reactions", 4, 5),
]


class ExamBuddyTests(unittest.TestCase):
    def test_front_loads_hard_topics(self):
        plans = eb.build_schedule(
            TOPICS,
            exam_date=date(2026, 3, 15),
            daily_hours=4,
            start_date=date(2026, 3, 1),
            revision_days=2,
        )
        self.assertEqual(len(plans), 14)
        self.assertTrue(all(p.kind == "study" for p in plans[:-2]))
        self.assertTrue(all(p.kind == "revision" for p in plans[-2:]))
        first = plans[0].blocks[0]
        self.assertEqual(first.topic, "Electromagnetism")
        self.assertEqual(first.difficulty, 5)

    def test_revision_days_reserved(self):
        plans = eb.build_schedule(
            TOPICS,
            exam_date=date(2026, 3, 10),
            daily_hours=3,
            start_date=date(2026, 3, 1),
            revision_days=3,
        )
        self.assertEqual([p.kind for p in plans[-3:]], ["revision", "revision", "revision"])

    def test_markdown_and_ics_export(self):
        plans = eb.build_schedule(
            TOPICS[:2],
            exam_date=date(2026, 3, 8),
            daily_hours=4,
            start_date=date(2026, 3, 1),
            revision_days=1,
        )
        md = eb.render_markdown(plans, date(2026, 3, 8), 4)
        self.assertIn("# ExamBuddy study plan", md)
        self.assertIn("2026-03-01", md)
        ics = eb.render_ics(plans, date(2026, 3, 8))
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertIn("EXAM DAY", ics)

    def test_cli_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            inp = tdir / "plan.json"
            md = tdir / "out.md"
            ics = tdir / "out.ics"
            payload = {
                "exam_date": "2026-03-10",
                "start_date": "2026-03-01",
                "daily_hours": 3,
                "revision_days": 1,
                "topics": [
                    {"subject": "Maths", "name": "Algebra", "difficulty": 3, "hours_needed": 4},
                    {"subject": "Maths", "name": "Geometry", "difficulty": 2, "hours_needed": 2},
                ],
            }
            inp.write_text(json.dumps(payload), encoding="utf-8")
            code = eb.main(["-i", str(inp), "--markdown", str(md), "--ics", str(ics)])
            self.assertEqual(code, 0)
            self.assertTrue(md.exists())
            self.assertTrue(ics.exists())
            self.assertIn("VCALENDAR", ics.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
