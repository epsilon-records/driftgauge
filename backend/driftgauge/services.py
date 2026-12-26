"""What DriftGauge does with a person's data, in one place.

Every function takes an Identity, whose database transaction is already scoped to that
one person by row-level security.
"""

from datetime import UTC, date, datetime, timedelta

import numpy as np
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .analytics import daily, drift, explain
from .analytics.features import extract
from .analytics.metrics import METRICS
from .config import get_settings
from .importers import Parsed
from .models import (
    ActivityEvent,
    Alert,
    AlertSettings,
    AuditEvent,
    Checkin,
    Consent,
    DeletionReceipt,
    GroceryList,
    ImportBatch,
    MealDay,
    MealProfile,
    MemoirChapter,
    MemoirRevision,
    StudyEntry,
    StudyProtocol,
    Tenant,
    User,
    WeeklySummary,
)
from .security import Identity, end_sessions

HISTORY_DAYS = 150
TIMELINE_DAYS = 90

# Each purpose is consented to separately; withdrawing it erases the data it covers.
PURPOSES: dict[str, dict] = {
    "activity_import": {
        "title": "Import my own activity",
        "description": "Analyse exports of posts I wrote myself. The text is reduced to a few "
                       "numbers and then discarded. Other people's content is never imported.",
        "tables": [ActivityEvent, ImportBatch],
        "derived": True,
    },
    "checkins": {
        "title": "Daily check-ins",
        "description": "Store the mood, sleep, energy and activity I record, encrypted.",
        "tables": [Checkin],
        "derived": True,
    },
    "memoir": {
        "title": "Memoir",
        "description": "Store chapters I write, with their revision history, encrypted. "
                       "Nothing is generated, shared or used to train models.",
        "tables": [MemoirRevision, MemoirChapter],
    },
    "study_journal": {
        "title": "Study journal",
        "description": "Store a personal observation log that I may choose to share with my "
                       "clinician. It draws no clinical or causal conclusions.",
        "tables": [StudyEntry, StudyProtocol],
    },
    "meal_planning": {
        "title": "Meal planning",
        "description": "Store my menus, preferences, allergies and grocery lists, encrypted.",
        "tables": [GroceryList, MealDay, MealProfile],
    },
    "llm_analysis": {
        "title": "Optional AI wording (off)",
        "description": "Send summary numbers, never text I wrote, to a language model to phrase "
                       "summaries. Off unless the operator enables it and I agree here.",
        "tables": [],
    },
}
DERIVED = [Alert, WeeklySummary]


# ---------------------------------------------------------------- consent


def consents(idn: Identity) -> list[dict]:
    active = {
        c.purpose: c for c in idn.db.scalars(
            select(Consent).where(Consent.withdrawn_at.is_(None))
        )
    }
    return [
        {
            "purpose": key, "title": p["title"], "description": p["description"],
            "granted": key in active,
            "granted_at": active[key].granted_at.isoformat() if key in active else None,
            "policy_version": active[key].policy_version if key in active else None,
        }
        for key, p in PURPOSES.items()
    ]


def has_consent(idn: Identity, purpose: str) -> bool:
    return idn.db.scalar(
        select(func.count()).select_from(Consent)
        .where(Consent.purpose == purpose, Consent.withdrawn_at.is_(None))
    ) > 0


def require_consent(idn: Identity, purpose: str) -> None:
    if not has_consent(idn, purpose):
        raise HTTPException(403, f"Turn on \"{PURPOSES[purpose]['title']}\" in Privacy first.")


def grant(idn: Identity, purpose: str) -> None:
    if purpose not in PURPOSES:
        raise HTTPException(404, "Unknown purpose.")
    if not has_consent(idn, purpose):
        idn.db.add(Consent(tenant_id=idn.tenant_id, user_id=idn.user_id, purpose=purpose,
                           policy_version=get_settings().policy_version))
        idn.audit("consent_granted", purpose=purpose)


def withdraw(idn: Identity, purpose: str) -> int:
    """Stop the processing and erase what it produced. Returns rows erased."""
    if purpose not in PURPOSES:
        raise HTTPException(404, "Unknown purpose.")
    removed = 0
    spec = PURPOSES[purpose]
    for table in spec["tables"] + (DERIVED if spec.get("derived") else []):
        removed += idn.db.execute(delete(table)).rowcount
    for consent in idn.db.scalars(
        select(Consent).where(Consent.purpose == purpose, Consent.withdrawn_at.is_(None))
    ):
        consent.withdrawn_at = datetime.now(UTC)
    idn.audit("consent_withdrawn", purpose=purpose, rows_erased=removed)
    return removed


# ---------------------------------------------------------------- import


def import_items(idn: Identity, parsed: Parsed) -> dict:
    require_consent(idn, "activity_import")
    settings = get_settings()
    if len(parsed.items) > settings.max_import_items:
        raise HTTPException(413, f"Too many posts in one file (limit {settings.max_import_items}).")
    batch = ImportBatch(tenant_id=idn.tenant_id, user_id=idn.user_id, source=parsed.source,
                        excluded_third_party=parsed.excluded_third_party)
    idn.db.add(batch)
    idn.db.flush()
    rows, seen = [], set()
    for item in parsed.items:
        fingerprint = idn.cipher.fingerprint(f"{item.occurred_at.isoformat()}|{item.text}")
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        features = {**extract(item.text), "engagement": item.engagement}
        rows.append({
            "tenant_id": idn.tenant_id, "user_id": idn.user_id, "batch_id": batch.id,
            "occurred_at": item.occurred_at, "fingerprint": fingerprint,
            "features_enc": idn.cipher.seal_json("activity_events.features", features),
        })
    imported = 0
    for start in range(0, len(rows), 1000):
        result = idn.db.execute(
            insert(ActivityEvent).values(rows[start:start + 1000])
            .on_conflict_do_nothing(index_elements=["user_id", "fingerprint"])
            .returning(ActivityEvent.id)
        )
        imported += len(result.all())
    batch.imported = imported
    batch.duplicates = len(parsed.items) - imported
    if parsed.items:
        tz = idn.tz
        local = [i.occurred_at.astimezone(tz).date() for i in parsed.items]
        batch.range_start, batch.range_end = min(local), max(local)
    idn.audit("activity_imported", source=parsed.source, imported=imported,
              excluded_third_party=parsed.excluded_third_party)
    return batch_dict(batch)


def batch_dict(batch: ImportBatch) -> dict:
    return {
        "id": str(batch.id), "source": batch.source, "imported": batch.imported,
        "duplicates": batch.duplicates, "excluded_third_party": batch.excluded_third_party,
        "range_start": batch.range_start.isoformat() if batch.range_start else None,
        "range_end": batch.range_end.isoformat() if batch.range_end else None,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
    }


# ---------------------------------------------------------------- check-ins

CHECKIN_FIELDS = ("mood", "energy", "sleep_hours", "activity_minutes", "note")


def save_checkin(idn: Identity, day: date, payload: dict) -> dict:
    require_consent(idn, "checkins")
    if day > idn.today() + timedelta(days=1):
        raise HTTPException(422, "A check-in cannot be dated in the future.")
    data = {k: payload.get(k) for k in CHECKIN_FIELDS}
    sealed = idn.cipher.seal_json("checkins.payload", data)
    idn.db.execute(
        insert(Checkin)
        .values(tenant_id=idn.tenant_id, user_id=idn.user_id, local_date=day, payload_enc=sealed)
        .on_conflict_do_update(index_elements=["user_id", "local_date"],
                               set_={"payload_enc": sealed, "updated_at": func.now()})
    )
    return {"date": day.isoformat(), **data}


def load_checkins(idn: Identity, start: date | None = None, end: date | None = None) -> dict:
    query = select(Checkin).order_by(Checkin.local_date)
    if start:
        query = query.where(Checkin.local_date >= start)
    if end:
        query = query.where(Checkin.local_date <= end)
    return {
        c.local_date: idn.cipher.open_json("checkins.payload", c.payload_enc)
        for c in idn.db.scalars(query)
    }


# ---------------------------------------------------------------- analysis


def load_events(idn: Identity, start: date | None = None) -> list[dict]:
    query = select(ActivityEvent.occurred_at, ActivityEvent.features_enc)
    if start:
        query = query.where(
            ActivityEvent.occurred_at >= datetime.combine(start, datetime.min.time(), UTC)
            - timedelta(days=1)
        )
    tz, out = idn.tz, []
    for occurred_at, sealed in idn.db.execute(query):
        local = occurred_at.astimezone(tz)
        out.append({
            "occurred_at": occurred_at, "local_date": local.date(), "hour": local.hour,
            **idn.cipher.open_json("activity_events.features", sealed),
        })
    return out


def coverage(idn: Identity) -> list[tuple[date, date]]:
    return [
        (lo, hi) for lo, hi in idn.db.execute(
            select(ImportBatch.range_start, ImportBatch.range_end)
            .where(ImportBatch.range_start.is_not(None))
        )
    ]


def alert_settings(idn: Identity) -> AlertSettings:
    settings = idn.db.get(AlertSettings, idn.user_id)
    if not settings:
        settings = AlertSettings(user_id=idn.user_id, tenant_id=idn.tenant_id, enabled=True,
                                 min_effect=1.5, min_signals=2, weekly_summary=True)
        idn.db.add(settings)
        idn.db.flush()
    return settings


class Workspace:
    """A person's recent data, loaded and decrypted once per request."""

    def __init__(self, idn: Identity, as_of: date):
        self.idn, self.as_of = idn, as_of
        self.start = as_of - timedelta(days=HISTORY_DAYS - 1)
        self.events = load_events(idn, self.start)
        self.checkins = load_checkins(idn, self.start, as_of)
        self.coverage = coverage(idn)
        self.settings = alert_settings(idn)
        self.series = daily.build_daily(self.events, self.checkins, self.coverage, self.start,
                                        as_of)
        self.dates = [self.start + timedelta(days=i) for i in range(HISTORY_DAYS)]
        self.weekdays = np.array([d.weekday() for d in self.dates])

    def evaluate(self, on: date | None = None) -> dict:
        n = HISTORY_DAYS if on is None else (on - self.start).days + 1
        return drift.evaluate({k: v[:n] for k, v in self.series.items()}, self.weekdays[:n],
                              self.settings.min_effect, self.settings.min_signals)


def _level(result: dict) -> str:
    if result["drift_index"] is None:
        return "not_enough_data"
    if result["notable"]:
        return "notable_shift"
    return "some_movement" if result["drift_index"] >= 25 else "usual"


def _alert_payload(as_of: date, result: dict) -> dict:
    shifted = [explain.explain_signal(result["signals"][k]) for k in result["persistent"]]
    return {
        "as_of": as_of.isoformat(),
        "drift_index": round(result["drift_index"], 1),
        "pattern": result["pattern"],
        "headline": f"{len(shifted)} signals have moved away from your usual range",
        "pattern_text": explain.PATTERN_TEXT[result["pattern"]],
        "self_report": explain.self_report_context(result["signals"]),
        "signals": shifted,
        "disclaimer": explain.DISCLAIMER,
    }


def _nan_list(values: np.ndarray, digits: int = 3) -> list[float | None]:
    return [None if np.isnan(v) else round(float(v), digits) for v in values]


def dashboard(idn: Identity, as_of: date | None = None) -> dict:
    as_of = as_of or idn.today()
    ws = Workspace(idn, as_of)
    result = ws.evaluate()

    alert = None
    if result["notable"] and ws.settings.enabled:
        payload = _alert_payload(as_of, result)
        sealed = idn.cipher.seal_json("alerts.payload", payload)
        idn.db.execute(
            insert(Alert)
            .values(tenant_id=idn.tenant_id, user_id=idn.user_id, as_of=as_of, payload_enc=sealed)
            .on_conflict_do_update(index_elements=["user_id", "as_of"],
                                   set_={"payload_enc": sealed})
        )
        row = idn.db.scalar(select(Alert).where(Alert.as_of == as_of))
        alert = {"id": str(row.id), "acknowledged": row.acknowledged_at is not None, **payload}

    tl = slice(HISTORY_DAYS - TIMELINE_DAYS, HISTORY_DAYS)
    signals = result["signals"]
    baseline = {
        k: {"median": s.baseline_median, "low": s.baseline_low, "high": s.baseline_high}
        for k, s in signals.items() if s.status == "assessed"
    }
    recent_start = as_of - timedelta(days=27)
    correlations = []
    for x, y, label in (
        ("sleep_hours", "mood", "Sleep and mood on the same day"),
        ("activity_minutes", "mood", "Physical activity and mood on the same day"),
        ("sleep_hours", "post_count", "Sleep and posting frequency on the same day"),
    ):
        xs, ys = ws.series[x], ws.series[y]
        ok = ~np.isnan(xs) & ~np.isnan(ys)
        correlations.append({
            "x": x, "y": y, "label": label, "x_label": METRICS[x].label,
            "y_label": METRICS[y].label, **drift.spearman(xs, ys),
            "points": [[round(float(a), 2), round(float(b), 2)] for a, b in zip(xs[ok], ys[ok],
                                                                             strict=True)],
        })

    return {
        "as_of": as_of.isoformat(),
        "demo": idn.user.is_demo,
        "data": {
            "posts": len(ws.events), "checkins": len(ws.checkins),
            "covered_until": max((hi for _, hi in ws.coverage), default=None),
        },
        "drift": {
            "index": None if result["drift_index"] is None else round(result["drift_index"], 1),
            "low": None if result["drift_low"] is None else round(result["drift_low"], 1),
            "high": None if result["drift_high"] is None else round(result["drift_high"], 1),
            "level": _level(result), "assessed": result["assessed"],
            "total_signals": len(METRICS), "notable": result["notable"],
            "pattern": result["pattern"], "pattern_text": explain.PATTERN_TEXT[result["pattern"]],
            "self_report": explain.self_report_context(signals),
        },
        "signals": [explain.explain_signal(s) for s in signals.values()],
        "timeline": {
            "dates": [d.isoformat() for d in ws.dates[tl]],
            "series": {k: _nan_list(ws.series[k][tl]) for k in
                       ("mood", "energy", "sleep_hours", "activity_minutes", "post_count",
                        "sentiment")},
            "baseline": baseline,
        },
        "heatmap": {
            "recent": daily.hour_heatmap(ws.events, recent_start, as_of),
            "usual": daily.hour_heatmap(ws.events, recent_start - timedelta(days=56),
                                        recent_start - timedelta(days=1)),
        },
        "correlations": correlations,
        "correlation_note": "These show what tended to move together in your data. They do "
                            "not show that one thing caused another.",
        "alert": alert,
        "disclaimer": explain.DISCLAIMER,
    }


def list_alerts(idn: Identity) -> list[dict]:
    return [
        {"id": str(a.id), "acknowledged": a.acknowledged_at is not None,
         **idn.cipher.open_json("alerts.payload", a.payload_enc)}
        for a in idn.db.scalars(select(Alert).order_by(Alert.as_of.desc()).limit(60))
    ]


def weekly_summaries(idn: Identity, weeks: int = 4) -> list[dict]:
    """Summaries for the last completed Monday-to-Sunday weeks."""
    today = idn.today()
    ws = Workspace(idn, today)
    if not ws.settings.weekly_summary:
        return []
    last_sunday = today - timedelta(days=today.weekday() + 1)
    out = []
    for back in range(weeks):
        end = last_sunday - timedelta(days=7 * back)
        start = end - timedelta(days=6)
        lo, hi = (start - ws.start).days, (end - ws.start).days + 1
        if lo < 0:
            break
        result = ws.evaluate(end)

        def med(key: str, lo=lo, hi=hi) -> float | None:
            values = ws.series[key][lo:hi]
            values = values[~np.isnan(values)]
            return round(float(np.median(values)), 1) if len(values) else None

        posts = ws.series["post_count"][lo:hi]
        checkin_days = int((~np.isnan(ws.series["mood"][lo:hi])).sum())
        shifted = [METRICS[k].label for k in result["persistent"]]
        lines = [
            f"You checked in on {checkin_days} of 7 days."
            if checkin_days else "No check-ins were recorded this week.",
            (f"{int(np.nansum(posts))} posts were covered by your imports."
             if (~np.isnan(posts)).any() else "No imported activity covers this week."),
        ]
        if result["drift_index"] is None:
            lines.append("There was not enough data to compare this week with your usual.")
        elif shifted:
            lines.append("Moved away from your usual range: " + ", ".join(shifted) + ". "
                         + explain.PATTERN_TEXT[result["pattern"]])
        else:
            lines.append("Your signals stayed within your usual range.")
        payload = {
            "week_start": start.isoformat(), "week_end": end.isoformat(),
            "drift_index": None if result["drift_index"] is None
            else round(result["drift_index"], 1),
            "pattern": result["pattern"], "shifted": shifted, "checkin_days": checkin_days,
            "mood": med("mood"), "energy": med("energy"), "sleep_hours": med("sleep_hours"),
            "lines": lines,
        }
        sealed = idn.cipher.seal_json("weekly_summaries.payload", payload)
        idn.db.execute(
            insert(WeeklySummary)
            .values(tenant_id=idn.tenant_id, user_id=idn.user_id, week_start=start,
                    payload_enc=sealed)
            .on_conflict_do_update(index_elements=["user_id", "week_start"],
                                   set_={"payload_enc": sealed})
        )
        out.append(payload)
    return out


# ---------------------------------------------------------------- privacy


def _open_all(idn: Identity, model, field: str, extra=lambda row: {}) -> list[dict]:
    return [
        {**extra(row), **idn.cipher.open_json(field, row.payload_enc)}
        for row in idn.db.scalars(select(model))
    ]


def export_all(idn: Identity) -> dict:
    """Everything held about the person, decrypted, in a portable structure."""
    db, cipher = idn.db, idn.cipher
    idn.audit("data_exported")
    protocol = db.get(StudyProtocol, idn.user_id)
    profile = db.get(MealProfile, idn.user_id)
    settings = alert_settings(idn)
    return {
        "format": "driftgauge-export/1",
        "exported_at": datetime.now(UTC).isoformat(),
        "account": {
            "identity": "Epsilon ID (name and email are held there, not in DriftGauge)",
            "timezone": idn.user.timezone,
            "created_at": idn.user.created_at.isoformat(),
        },
        "consents": [
            {"purpose": c.purpose, "policy_version": c.policy_version,
             "granted_at": c.granted_at.isoformat(),
             "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else None}
            for c in db.scalars(select(Consent).order_by(Consent.granted_at))
        ],
        "imports": [batch_dict(b) for b in db.scalars(select(ImportBatch))],
        "activity": [
            {"occurred_at": occurred.isoformat(),
             **cipher.open_json("activity_events.features", sealed)}
            for occurred, sealed in db.execute(
                select(ActivityEvent.occurred_at, ActivityEvent.features_enc)
                .order_by(ActivityEvent.occurred_at)
            )
        ],
        "activity_note": "The text of your posts was never stored; these are the derived "
                         "numbers kept for each post.",
        "checkins": [{"date": d.isoformat(), **v} for d, v in load_checkins(idn).items()],
        "alert_settings": {"enabled": settings.enabled, "min_effect": settings.min_effect,
                           "min_signals": settings.min_signals,
                           "weekly_summary": settings.weekly_summary},
        "alerts": _open_all(idn, Alert, "alerts.payload"),
        "weekly_summaries": _open_all(idn, WeeklySummary, "weekly_summaries.payload"),
        "memoir": {
            "chapters": _open_all(idn, MemoirChapter, "memoir_chapters.payload",
                                  lambda r: {"id": str(r.id), "position": r.position}),
            "revisions": _open_all(
                idn, MemoirRevision, "memoir_revisions.payload",
                lambda r: {"chapter_id": str(r.chapter_id), "saved_at": r.created_at.isoformat()},
            ),
        },
        "study_journal": {
            "protocol": cipher.open_json("study_protocols.payload", protocol.payload_enc)
            if protocol else None,
            "entries": _open_all(idn, StudyEntry, "study_entries.payload",
                                 lambda r: {"date": r.local_date.isoformat()}),
        },
        "meals": {
            "profile": cipher.open_json("meal_profiles.payload", profile.payload_enc)
            if profile else None,
            "days": _open_all(idn, MealDay, "meal_days.payload",
                              lambda r: {"date": r.local_date.isoformat()}),
            "grocery_lists": _open_all(idn, GroceryList, "grocery_lists.payload",
                                       lambda r: {"id": str(r.id)}),
        },
        "audit": [
            {"action": a.action, "at": a.created_at.isoformat(), "detail": a.detail}
            for a in db.scalars(select(AuditEvent).order_by(AuditEvent.created_at))
        ],
    }


USER_TABLES = [
    ActivityEvent, ImportBatch, Checkin, Alert, WeeklySummary, AlertSettings, MemoirRevision,
    MemoirChapter, StudyEntry, StudyProtocol, GroceryList, MealDay, MealProfile, Consent,
    AuditEvent,
]


def delete_account(idn: Identity) -> dict:
    """Erase the person. Their data key goes with the account, so any copy of the rows left
    in a backup is unreadable."""
    removed = sum(idn.db.execute(delete(table)).rowcount for table in USER_TABLES)
    end_sessions(idn.db, idn.user_id)
    tenant_id = idn.tenant_id
    idn.db.execute(delete(User).where(User.id == idn.user_id))
    if not idn.db.scalar(select(func.count()).select_from(User).where(User.tenant_id == tenant_id)):
        idn.db.execute(delete(Tenant).where(Tenant.id == tenant_id))
    receipt = DeletionReceipt(rows_removed=removed + 1)
    idn.db.add(receipt)
    idn.db.flush()
    return {"receipt": str(receipt.id), "rows_removed": receipt.rows_removed}
