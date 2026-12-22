# ExamBuddy

**v0.1.0** — early open-source release from [NS Labs](https://nabeel-a.netlify.app).

Offline-friendly exam study planner. You give it subjects/topics with difficulty weights, an exam date, and how many hours you can study each day. It builds a **day-by-day plan that front-loads harder topics** and **reserves the final days for revision**, then can export **Markdown** and **iCalendar (.ics)**.

## Requirements

- Python 3.9+ (standard library only)

## Quick start

```bash
python exambuddy.py
# uses sample_plan.json

python exambuddy.py -i sample_plan.json --markdown plan.md --ics plan.ics
python -m unittest discover -s tests -v
```

Example console output:

```
ExamBuddy v0.1.0
========================================
Exam: 2026-03-15  |  4h / day  |  14 days

2026-03-01  [study]  (4.0h)
  - Physics / Electromagnetism  4.0h  (diff 5.0)
...
2026-03-14  [revision]  (4.0h)
  - ...
```

## Input format (`sample_plan.json`)

| Field | Meaning |
|---|---|
| `exam_date` | ISO date of the exam (not scheduled as a study day) |
| `start_date` | Optional; defaults to today |
| `daily_hours` | Hours available each day |
| `revision_days` | Final days reserved for light review (default 2) |
| `topics[]` | `subject`, `name`, `difficulty` (1–5), `hours_needed` |

## How scheduling works (v0.1)

1. Count calendar days from start up to (but not including) the exam.
2. Reserve the last `revision_days` for cycling every topic at a light pace.
3. On study days, always pick the hardest unfinished topic next and fill the day up to `daily_hours`.
4. If estimated hours do not fit, the plan still generates and prints a warning with leftovers.

This is a **heuristic**, not an adaptive tutor. Re-run after you change estimates.

## Exports

- `--markdown path.md` — table of dates, phase, blocks, hours
- `--ics path.ics` — calendar events (floating local times from 09:00) plus an all-day exam marker

## Tests

```bash
python -m unittest discover -s tests -v
```

## Roadmap

- [ ] Spaced-repetition hints based on difficulty and days-until-exam
- [ ] Per-subject daily caps so one hard topic cannot consume every morning
- [ ] Progress check-ins (mark topics done, regenerate the remainder)
- [ ] Simple TUI / web form for students without editing JSON
- [ ] Import from a CSV syllabus export

## License

MIT © 2026 Nabeel Mohammad A
