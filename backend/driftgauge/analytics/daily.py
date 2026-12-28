"""Reduce events and check-ins to one value per signal per day.

A day with no value is missing (NaN), never zero, with one exception: posting frequency
is zero on days inside the period an import actually covers. Days after the last import
stay missing, so a stale import can never look like someone going quiet.
"""

from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from .metrics import METRICS

BURST_SECONDS = 300


def _mean(values: list[float]) -> float:
    kept = [v for v in values if v is not None]
    return float(np.mean(kept)) if kept else float("nan")


def build_daily(
    events: list[dict],
    checkins: dict[date, dict],
    coverage: list[tuple[date, date]],
    start: date,
    end: date,
) -> dict[str, np.ndarray]:
    """Return {signal: values for each day from start to end inclusive}.

    events: dicts with occurred_at (aware datetime), local_date, hour and features.
    coverage: date ranges that imports cover.
    """
    days = (end - start).days + 1
    series = {key: np.full(days, np.nan) for key in METRICS}

    by_day: dict[date, list[dict]] = defaultdict(list)
    previous = None
    for event in sorted(events, key=lambda e: e["occurred_at"]):
        gap = (event["occurred_at"] - previous).total_seconds() if previous else None
        previous = event["occurred_at"]
        burst = gap is not None and gap < BURST_SECONDS
        by_day[event["local_date"]].append({**event, "burst": burst})

    for offset in range(days):
        day = start + timedelta(days=offset)
        posts = by_day.get(day, [])
        if any(lo <= day <= hi for lo, hi in coverage):
            series["post_count"][offset] = len(posts)
        if posts:
            series["sentiment"][offset] = _mean([p["sentiment"] for p in posts])
            series["words"][offset] = _mean([p["words"] for p in posts])
            series["late_night"][offset] = _mean([1.0 if p["hour"] < 5 else 0.0 for p in posts])
            series["burst"][offset] = _mean([1.0 if p["burst"] else 0.0 for p in posts])
            series["intensity"][offset] = _mean([p["intensity"] for p in posts])
            series["first_person"][offset] = _mean([p["first_person"] for p in posts])
            series["engagement"][offset] = _mean([p["engagement"] for p in posts])
        entry = checkins.get(day)
        if entry:
            for key in ("mood", "energy", "sleep_hours", "activity_minutes"):
                if entry.get(key) is not None:
                    series[key][offset] = float(entry[key])
    return series


def hour_heatmap(events: list[dict], start: date, end: date) -> list[list[float]]:
    """Average posts per weekday (rows, Monday first) and hour (columns)."""
    counts = np.zeros((7, 24))
    for event in events:
        if start <= event["local_date"] <= end:
            counts[event["local_date"].weekday(), event["hour"]] += 1
    weekdays = np.zeros(7)
    for offset in range((end - start).days + 1):
        weekdays[(start + timedelta(days=offset)).weekday()] += 1
    weekdays[weekdays == 0] = 1
    return np.round(counts / weekdays[:, None], 2).tolist()
