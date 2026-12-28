"""Synthetic longitudinal data for the demo and the tests.

Every value here is invented by a seeded random generator. No real person's data is
used anywhere in the demo. The series has about sixteen ordinary weeks followed by ten
days in which several signals move together, so the dashboard has something to explain.
"""

import math
import random
import sys
import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select

DAYS = 120
EPISODE_DAYS = 10

_POSITIVE = [
    "Really enjoyed the walk this morning, the light was lovely",
    "Great chat with an old friend today, feeling grateful",
    "Finished the draft and I am happy with how it turned out",
    "This new recipe was a success, will make it again",
    "So many good ideas today, I love this project",
]
_NEUTRAL = [
    "Reading about how tide tables are calculated",
    "Tried the other route to the station, same time in the end",
    "Notes from the meeting are in the shared folder",
    "The library has changed its opening hours for the month",
    "Half way through the book about bridges",
]
_NEGATIVE = [
    "Tired and a bit annoyed that the train was late again",
    "That was a frustrating afternoon, nothing worked",
    "Worried about the deadline and I slept badly",
    "Sad news from a friend today",
]
_EPISODE = [
    "I have the BEST idea and I am starting it tonight!!!",
    "Why wait? Booked it! This is going to be amazing!",
    "Awake again and my mind is racing with plans!!",
    "Everything is connecting, I love this, so excited!!!",
    "Just rewrote the whole plan in an hour, brilliant!",
]


def _poisson(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sample_export(today: date | None = None, days: int = DAYS, seed: int = 7,
                  episode: bool = True) -> dict:
    """A personal export in the DriftGauge JSON format, ending today."""
    rng = random.Random(seed)
    today = today or datetime.now(UTC).date()
    items = []
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        shifted = episode and back < EPISODE_DAYS
        lam = 8.0 if shifted else (4.0 if day.weekday() >= 5 else 3.0)
        moment = None
        for _ in range(_poisson(rng, lam)):
            if shifted and moment and rng.random() < 0.45:
                moment += timedelta(seconds=rng.randint(40, 200))
            else:
                if shifted and rng.random() < 0.3:
                    hour = rng.randint(0, 4)
                else:
                    centre, spread = (13, 3) if rng.random() < 0.5 else (20, 2)
                    hour = int(_clip(rng.gauss(centre, spread), 7, 23))
                moment = datetime.combine(day, time(hour, rng.randint(0, 59), rng.randint(0, 59)),
                                          UTC)
            if moment.date() != day or moment > datetime.now(UTC):
                continue
            if shifted:
                text = rng.choice(_EPISODE if rng.random() < 0.6 else _POSITIVE)
            else:
                pool = rng.choices([_POSITIVE, _NEUTRAL, _NEGATIVE], [0.35, 0.45, 0.2])[0]
                text = rng.choice(pool)
            # Vary the text so otherwise identical posts are not treated as duplicates.
            items.append({
                "created_at": moment.isoformat(), "text": f"{text} ({len(items)})",
                "kind": "reply" if rng.random() < 0.2 else "post",
                "likes": _poisson(rng, 4.0), "replies": _poisson(rng, 1.0), "shares": 0,
            })
        if rng.random() < 0.25:
            items.append({
                "created_at": datetime.combine(day, time(12, 0, 0), UTC).isoformat(),
                "text": "RT @someone_else: a post written by another person",
                "kind": "repost", "likes": 0, "replies": 0, "shares": 0,
            })
    return {"source": "synthetic", "note": "Synthetic demonstration data. No real person.",
            "items": items}


def sample_checkins(today: date | None = None, days: int = DAYS, seed: int = 11,
                    episode: bool = True) -> dict[date, dict]:
    rng = random.Random(seed)
    today = today or datetime.now(UTC).date()
    out = {}
    for back in range(days - 1, -1, -1):
        if rng.random() > 0.88 and back != 0:
            continue  # a missed day
        shifted = episode and back < EPISODE_DAYS
        mood, energy, sleep, active = (8, 8.5, 4.8, 50) if shifted else (5.5, 5, 7.4, 35)
        out[today - timedelta(days=back)] = {
            "mood": round(_clip(rng.gauss(mood, 0.9), 1, 10)),
            "energy": round(_clip(rng.gauss(energy, 0.9), 1, 10)),
            "sleep_hours": round(_clip(rng.gauss(sleep, 0.7), 0, 14), 1),
            "activity_minutes": round(_clip(rng.gauss(active, 15), 0, 240)),
            "note": "Synthetic note." if rng.random() < 0.1 else None,
        }
    return out


def seed_demo() -> bool:
    """Create the synthetic demo account once. Returns True if it was created."""
    from . import importers, services
    from .db import session_scope
    from .models import User
    from .routers import meals, memoir, study
    from .security import SEEDED_DEMO_SUBJECT, identity_for, keyring, provision

    with session_scope() as db:
        lookup = keyring().subject_lookup(SEEDED_DEMO_SUBJECT)
        if db.scalar(select(User.id).where(User.subject_lookup == lookup)):
            return False
        user = provision(db, SEEDED_DEMO_SUBJECT, is_demo=True)
        idn = identity_for(db, user)
        for purpose in ("activity_import", "checkins", "memoir", "study_journal", "meal_planning"):
            services.grant(idn, purpose)
        db.flush()
        today = idn.today()
        export = sample_export(today)
        parsed = importers._generic(export["items"], "synthetic")
        services.import_items(idn, parsed)
        for day, payload in sample_checkins(today).items():
            services.save_checkin(idn, day, payload)

        first = memoir.create(memoir.ChapterBody(
            title="The house by the canal",
            body="This is a synthetic chapter written for the demonstration.\n\n"
                 "We moved in the spring. The first thing I remember is the sound of the water.",
            period_start=date(1998, 4, 1), period_end=date(2001, 8, 31),
            linked_dates=[today - timedelta(days=3)],
        ), idn)
        memoir.update(uuid.UUID(first["id"]), memoir.ChapterBody(
            title="The house by the canal",
            body="This is a synthetic chapter written for the demonstration.\n\n"
                 "We moved in the spring. The first thing I remember is the sound of the water, "
                 "and the way the light moved on the ceiling in the morning.",
            period_start=date(1998, 4, 1), period_end=date(2001, 8, 31),
            linked_dates=[today - timedelta(days=3)],
        ), idn)
        memoir.create(memoir.ChapterBody(
            title="Leaving", body="A second synthetic chapter, still to be written.",
            period_start=date(2001, 9, 1),
        ), idn)

        study.put_protocol(study.Protocol(
            title="Synthetic observation journal", clinician="Dr Example (synthetic)",
            questions=[study.Question(**q) for q in study.TEMPLATE_QUESTIONS],
            phases=[
                study.Phase(name="Baseline", kind="baseline", start=today - timedelta(days=41),
                            end=today - timedelta(days=21)),
                study.Phase(name="Observation", kind="observation",
                            start=today - timedelta(days=20)),
            ],
        ), idn)
        rng = random.Random(23)
        for back in range(41, -1, -1):
            if rng.random() < 0.15:
                continue
            observing = back <= 20
            study.put_entry(today - timedelta(days=back), study.Entry(
                mood=round(_clip(rng.gauss(6, 1), 1, 10)),
                energy=round(_clip(rng.gauss(6, 1), 1, 10)),
                sleep_hours=round(_clip(rng.gauss(7.2, 0.6), 3, 11), 1),
                meals="Synthetic meal notes.",
                confounders=["Poor sleep"] if rng.random() < 0.15 else [],
                adverse="Synthetic: mild headache" if observing and rng.random() < 0.1 else "",
                answers={
                    "ketones": round(_clip(rng.gauss(1.4 if observing else 0.2, 0.3), 0, 5), 1)
                    if rng.random() < 0.8 else None,
                    "focus": round(_clip(rng.gauss(6, 1.2), 1, 10)),
                    "anxiety": round(_clip(rng.gauss(4, 1.2), 1, 10)),
                    "followed_plan": rng.random() < 0.8,
                },
            ), idn)

        meals.put_profile(meals.Profile(
            preferences=["Vegetarian dinners on weekdays"], allergies=["peanut"],
            clinician_targets=[meals.Target(label="Net carbohydrate", value="under 30 g per day",
                                            provided_by="Dr Example (synthetic)")],
            notes="Synthetic demonstration profile.",
        ), idn)
        for back in range(3, -4, -1):
            eaten = back > 0
            meals.put_day(today - timedelta(days=back), meals.Day(
                planned=[
                    meals.Planned(slot="breakfast", name="Omelette with spinach",
                                  ingredients=["eggs", "spinach", "butter"]),
                    meals.Planned(slot="lunch", name="Salmon salad",
                                  ingredients=["salmon", "avocado", "olive oil", "spinach"]),
                    meals.Planned(slot="dinner", name="Satay tofu with greens",
                                  ingredients=["tofu", "peanut butter", "broccoli"]),
                ],
                actual=[
                    meals.Actual(slot="breakfast", name="Omelette with spinach", as_planned=True),
                    meals.Actual(slot="lunch", name="Soup from the café", as_planned=False),
                ] if eaten else [],
                study_day=True,
            ), idn)
        idn.audit("demo_seeded")
    return True


if __name__ == "__main__":
    if sys.argv[1:] == ["seed"]:
        print("demo account created" if seed_demo() else "demo account already present")
    elif sys.argv[1:] == ["export"]:
        import json

        json.dump(sample_export(), sys.stdout, indent=1)
    else:
        sys.exit("usage: python -m driftgauge.synthetic seed|export")
