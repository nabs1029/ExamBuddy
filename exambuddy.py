#!/usr/bin/env python3
"""ExamBuddy — offline-friendly exam study planner.

v0.1.0 — early version. Heuristic planner; not a guarantee of exam success.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


VERSION = "0.1.0"


@dataclass
class Topic:
    subject: str
    name: str
    difficulty: float  # 1.0 (easy) .. 5.0 (hard)
    hours_needed: float


@dataclass
class Block:
    subject: str
    topic: str
    hours: float
    difficulty: float


@dataclass
class DayPlan:
    day: date
    kind: str  # "study" | "revision"
    blocks: List[Block]

    @property
    def total_hours(self) -> float:
        return round(sum(b.hours for b in self.blocks), 2)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def load_input(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "exam_date" not in data or "daily_hours" not in data or "topics" not in data:
        raise ValueError("Input must include exam_date, daily_hours, and topics")
    return data


def topics_from_input(data: Dict[str, Any]) -> List[Topic]:
    topics: List[Topic] = []
    for raw in data["topics"]:
        topics.append(
            Topic(
                subject=str(raw["subject"]),
                name=str(raw["name"]),
                difficulty=float(raw.get("difficulty", 3)),
                hours_needed=float(raw["hours_needed"]),
            )
        )
    if not topics:
        raise ValueError("At least one topic is required")
    for t in topics:
        if t.difficulty < 1 or t.difficulty > 5:
            raise ValueError(f"difficulty for {t.name!r} must be between 1 and 5")
        if t.hours_needed <= 0:
            raise ValueError(f"hours_needed for {t.name!r} must be > 0")
    return topics


def build_schedule(
    topics: Sequence[Topic],
    exam_date: date,
    daily_hours: float,
    start_date: Optional[date] = None,
    revision_days: int = 2,
) -> List[DayPlan]:
    """Front-load harder topics; reserve the last revision_days for light review.

    Study days run from start_date through the day before the revision window.
    The exam day itself is not scheduled.
    """
    if daily_hours <= 0:
        raise ValueError("daily_hours must be > 0")
    if revision_days < 0:
        raise ValueError("revision_days must be >= 0")

    start = start_date or date.today()
    if exam_date <= start:
        raise ValueError("exam_date must be after start_date")

    total_days = (exam_date - start).days  # days before exam
    if total_days < 1:
        raise ValueError("Need at least one day before the exam")

    rev = min(revision_days, max(0, total_days - 1))
    study_day_count = total_days - rev
    if study_day_count < 1:
        raise ValueError("Not enough days for study after reserving revision days")

    # Remaining hours per topic; harder topics first.
    remaining = {
        (t.subject, t.name): {
            "subject": t.subject,
            "name": t.name,
            "difficulty": t.difficulty,
            "hours": float(t.hours_needed),
        }
        for t in topics
    }
    order = sorted(
        remaining.keys(),
        key=lambda k: (-remaining[k]["difficulty"], remaining[k]["subject"], remaining[k]["name"]),
    )

    plans: List[DayPlan] = []

    def next_open_topic() -> Optional[str]:
        for key in order:
            if remaining[key]["hours"] > 1e-9:
                return key  # type: ignore[return-value]
        return None

    # Study phase — fill each day up to daily_hours, always picking hardest unfinished topic.
    for i in range(study_day_count):
        day = start + timedelta(days=i)
        blocks: List[Block] = []
        budget = float(daily_hours)
        while budget > 1e-9:
            key = next_open_topic()
            if key is None:
                break
            info = remaining[key]
            take = min(budget, info["hours"])
            # Avoid tiny leftover crumbs under 0.25h when more remains elsewhere.
            if info["hours"] - take > 1e-9 and take < 0.25 and budget >= 0.25:
                # Prefer a larger chunk if possible next loop — still allocate.
                pass
            take = round(take, 2)
            if take <= 0:
                break
            blocks.append(
                Block(
                    subject=info["subject"],
                    topic=info["name"],
                    hours=take,
                    difficulty=info["difficulty"],
                )
            )
            info["hours"] = round(info["hours"] - take, 2)
            budget = round(budget - take, 2)
        plans.append(DayPlan(day=day, kind="study", blocks=blocks))

    unfinished = [k for k in order if remaining[k]["hours"] > 1e-9]
    # Revision phase — cycle all topics lightly across reserved days.
    all_topics = list(topics)
    if rev > 0 and all_topics:
        # Equal share of daily_hours across topics, capped so each revision day is full.
        per_topic = round(max(0.25, daily_hours / len(all_topics)), 2)
        for j in range(rev):
            day = start + timedelta(days=study_day_count + j)
            blocks = []
            # Rotate starting index so each day leads with a different topic.
            rotated = all_topics[j % len(all_topics) :] + all_topics[: j % len(all_topics)]
            used = 0.0
            for t in rotated:
                if used + per_topic > daily_hours + 1e-9:
                    left = round(daily_hours - used, 2)
                    if left >= 0.25:
                        blocks.append(
                            Block(
                                subject=t.subject,
                                topic=t.name,
                                hours=left,
                                difficulty=t.difficulty,
                            )
                        )
                        used = daily_hours
                    break
                blocks.append(
                    Block(
                        subject=t.subject,
                        topic=t.name,
                        hours=per_topic,
                        difficulty=t.difficulty,
                    )
                )
                used = round(used + per_topic, 2)
            plans.append(DayPlan(day=day, kind="revision", blocks=blocks))

    # Annotate unfinished hours on the last study day as a note via zero-hour? Better: return via metadata.
    # Callers can inspect remaining via summarize_unfinished.
    plans._unfinished = unfinished  # type: ignore[attr-defined]
    plans._remaining = remaining  # type: ignore[attr-defined]
    return plans


def unfinished_hours(plans: List[DayPlan]) -> Dict[str, float]:
    remaining = getattr(plans, "_remaining", None)
    if not remaining:
        return {}
    return {
        f"{v['subject']} / {v['name']}": v["hours"]
        for v in remaining.values()
        if v["hours"] > 1e-9
    }


def render_markdown(plans: List[DayPlan], exam_date: date, daily_hours: float) -> str:
    lines = [
        f"# ExamBuddy study plan (v{VERSION})",
        "",
        f"- Exam date: **{exam_date.isoformat()}**",
        f"- Daily study hours: **{daily_hours}**",
        f"- Days planned: **{len(plans)}**",
        "",
    ]
    leftover = unfinished_hours(plans)
    if leftover:
        lines.append("> **Warning:** not enough study days to cover all estimated hours.")
        for label, hrs in leftover.items():
            lines.append(f"> - {label}: {hrs}h still unscheduled")
        lines.append("")

    lines += ["| Date | Phase | Blocks | Hours |", "|---|---|---|---|"]
    for p in plans:
        if p.blocks:
            detail = "; ".join(f"{b.subject}/{b.topic} ({b.hours}h)" for b in p.blocks)
        else:
            detail = "_(open / catch-up)_"
        lines.append(
            f"| {p.day.isoformat()} | {p.kind} | {detail} | {p.total_hours} |"
        )
    lines.append("")
    lines.append("Generated by ExamBuddy. Adjust topic hours and regenerate as needed.")
    lines.append("")
    return "\n".join(lines)


def _ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def render_ics(plans: List[DayPlan], exam_date: date) -> str:
    """Export one all-day-ish timed block per DayPlan starting at 09:00 local-as-UTC naive.

    Times are written as floating (no Z) so calendar apps treat them as local.
    """
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//NS Labs//ExamBuddy//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for idx, p in enumerate(plans):
        if not p.blocks:
            continue
        start_dt = datetime(p.day.year, p.day.month, p.day.day, 9, 0, 0)
        # Duration = total hours, capped sensibly
        minutes = int(round(p.total_hours * 60))
        if minutes < 30:
            minutes = 30
        end_dt = start_dt + timedelta(minutes=minutes)
        summary = f"ExamBuddy {p.kind}: " + ", ".join(f"{b.topic}" for b in p.blocks[:3])
        if len(p.blocks) > 3:
            summary += f" (+{len(p.blocks) - 3} more)"
        desc = " | ".join(f"{b.subject}/{b.topic} {b.hours}h" for b in p.blocks)
        uid = f"exambuddy-{p.day.isoformat()}-{idx}@nslabs"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now}",
            f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            f"CATEGORIES:{p.kind.upper()}",
            "END:VEVENT",
        ]
    # Exam marker
    exam_start = datetime(exam_date.year, exam_date.month, exam_date.day, 9, 0, 0)
    lines += [
        "BEGIN:VEVENT",
        f"UID:exambuddy-exam-{exam_date.isoformat()}@nslabs",
        f"DTSTAMP:{now}",
        f"DTSTART;VALUE=DATE:{exam_date.strftime('%Y%m%d')}",
        f"SUMMARY:{_ics_escape('EXAM DAY')}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)


def print_plan(plans: List[DayPlan], exam_date: date, daily_hours: float) -> None:
    print(f"ExamBuddy v{VERSION}")
    print("=" * 40)
    print(f"Exam: {exam_date.isoformat()}  |  {daily_hours}h / day  |  {len(plans)} days")
    leftover = unfinished_hours(plans)
    if leftover:
        print("WARNING: unscheduled hours remain:")
        for label, hrs in leftover.items():
            print(f"  - {label}: {hrs}h")
    print()
    for p in plans:
        print(f"{p.day.isoformat()}  [{p.kind}]  ({p.total_hours}h)")
        if not p.blocks:
            print("  (open / catch-up)")
        for b in p.blocks:
            print(f"  - {b.subject} / {b.topic}  {b.hours}h  (diff {b.difficulty})")
        print()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="exambuddy",
        description="Build a day-by-day exam revision plan (front-loads hard topics).",
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("sample_plan.json"),
        help="JSON plan input (default: sample_plan.json)",
    )
    parser.add_argument(
        "--start",
        type=str,
        default=None,
        help="Start date YYYY-MM-DD (default: today)",
    )
    parser.add_argument(
        "--revision-days",
        type=int,
        default=None,
        help="Days reserved for final revision (overrides input / default 2)",
    )
    parser.add_argument(
        "--markdown",
        type=Path,
        default=None,
        help="Write Markdown plan to this path",
    )
    parser.add_argument(
        "--ics",
        type=Path,
        default=None,
        help="Write iCalendar (.ics) export to this path",
    )
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.version:
        print(VERSION)
        return 0

    data = load_input(args.input)
    topics = topics_from_input(data)
    exam_date = _parse_date(str(data["exam_date"]))
    daily_hours = float(data["daily_hours"])
    start = _parse_date(args.start) if args.start else (
        _parse_date(str(data["start_date"])) if data.get("start_date") else date.today()
    )
    revision_days = (
        args.revision_days
        if args.revision_days is not None
        else int(data.get("revision_days", 2))
    )

    plans = build_schedule(
        topics,
        exam_date=exam_date,
        daily_hours=daily_hours,
        start_date=start,
        revision_days=revision_days,
    )
    print_plan(plans, exam_date, daily_hours)

    if args.markdown:
        args.markdown.write_text(render_markdown(plans, exam_date, daily_hours), encoding="utf-8")
        print(f"Wrote Markdown: {args.markdown}")
    if args.ics:
        args.ics.write_text(render_ics(plans, exam_date), encoding="utf-8")
        print(f"Wrote ICS: {args.ics}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
