"""Voluntary N-of-1 observation journal for ketogenic metabolic therapy (KMT).

This is a structured diary for someone already working with a clinician. It records and
describes; it never recommends a diet, a dose or a change, never judges whether anything
"worked", and never compares phases as cause and effect. The phases, questions and any
targets are entered by the person from what their clinician gave them.
"""

import csv
import io
import json
from datetime import date, timedelta

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .. import services
from ..models import StudyEntry, StudyProtocol
from ..security import Identity, current_identity

router = APIRouter(prefix="/study")
P_FIELD, E_FIELD = "study_protocols.payload", "study_entries.payload"
CORE = {"mood": "Mood (1 to 10)", "energy": "Energy (1 to 10)", "sleep_hours": "Sleep (hours)"}

NOTICE = (
    "This journal describes what you recorded. It cannot show that anything caused a "
    "change, and it is not medical advice. Decisions about diet, medication or treatment "
    "belong with you and your clinician."
)

# Offered as a starting point; the person edits them with their clinician.
TEMPLATE_QUESTIONS = [
    {"id": "ketones", "text": "Blood ketones (mmol/L), if measured", "kind": "number"},
    {"id": "glucose", "text": "Blood glucose (mmol/L), if measured", "kind": "number"},
    {"id": "focus", "text": "Ability to concentrate today", "kind": "scale"},
    {"id": "anxiety", "text": "Anxiety today", "kind": "scale"},
    {"id": "followed_plan", "text": "Ate as planned today", "kind": "yesno"},
]
CONFOUNDERS = ["Illness", "Poor sleep", "Travel", "Alcohol", "Unusual stress",
               "Medication change (clinician-directed)", "Menstrual cycle", "Intense exercise"]


class Question(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{1,32}$")
    text: str = Field(min_length=1, max_length=200)
    kind: str = Field(pattern=r"^(scale|number|yesno|text)$")


class Phase(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = Field(pattern=r"^(baseline|observation)$")
    start: date
    end: date | None = None

    @model_validator(mode="after")
    def ordered(self):
        if self.end and self.end < self.start:
            raise ValueError("A phase cannot end before it starts.")
        return self


class Protocol(BaseModel):
    title: str = Field("My observation journal", max_length=200)
    clinician: str = Field("", max_length=200)
    questions: list[Question] = Field(default_factory=list, max_length=20)
    phases: list[Phase] = Field(default_factory=list, max_length=12)
    notes: str = Field("", max_length=4000)


class Entry(BaseModel):
    mood: int | None = Field(None, ge=1, le=10)
    energy: int | None = Field(None, ge=1, le=10)
    sleep_hours: float | None = Field(None, ge=0, le=24)
    meals: str = Field("", max_length=4000)
    confounders: list[str] = Field(default_factory=list, max_length=20)
    adverse: str = Field("", max_length=4000)
    answers: dict[str, float | bool | str | None] = Field(default_factory=dict)


def _consented(idn: Identity = Depends(current_identity)) -> Identity:
    services.require_consent(idn, "study_journal")
    return idn


def _protocol(idn: Identity) -> dict | None:
    row = idn.db.get(StudyProtocol, idn.user_id)
    return idn.cipher.open_json(P_FIELD, row.payload_enc) if row else None


def _entries(idn: Identity) -> dict[date, dict]:
    return {e.local_date: idn.cipher.open_json(E_FIELD, e.payload_enc)
            for e in idn.db.scalars(select(StudyEntry).order_by(StudyEntry.local_date))}


@router.get("/template")
def template(_: Identity = Depends(_consented)) -> dict:
    return {"questions": TEMPLATE_QUESTIONS, "confounders": CONFOUNDERS, "notice": NOTICE}


@router.get("/protocol")
def get_protocol(idn: Identity = Depends(_consented)) -> dict | None:
    return _protocol(idn)


@router.put("/protocol")
def put_protocol(body: Protocol, idn: Identity = Depends(_consented)) -> dict:
    data = json.loads(body.model_dump_json())
    sealed = idn.cipher.seal_json(P_FIELD, data)
    idn.db.execute(
        insert(StudyProtocol).values(user_id=idn.user_id, tenant_id=idn.tenant_id,
                                     payload_enc=sealed)
        .on_conflict_do_update(index_elements=["user_id"],
                               set_={"payload_enc": sealed, "updated_at": func.now()})
    )
    return data


@router.get("/entries")
def get_entries(idn: Identity = Depends(_consented)) -> list[dict]:
    return [{"date": d.isoformat(), **e} for d, e in _entries(idn).items()]


@router.put("/entries/{day}")
def put_entry(day: date, body: Entry, idn: Identity = Depends(_consented)) -> dict:
    if day > idn.today() + timedelta(days=1):
        raise HTTPException(422, "An entry cannot be dated in the future.")
    data = body.model_dump()
    sealed = idn.cipher.seal_json(E_FIELD, data)
    idn.db.execute(
        insert(StudyEntry).values(tenant_id=idn.tenant_id, user_id=idn.user_id, local_date=day,
                                  payload_enc=sealed)
        .on_conflict_do_update(index_elements=["user_id", "local_date"],
                               set_={"payload_enc": sealed, "updated_at": func.now()})
    )
    return {"date": day.isoformat(), **data}


@router.delete("/entries/{day}", status_code=204)
def delete_entry(day: date, idn: Identity = Depends(_consented)) -> None:
    idn.db.execute(delete(StudyEntry).where(StudyEntry.local_date == day))


def describe(values: list[float | None], seed: int = 0) -> dict:
    """Median with a 90% bootstrap interval, and how much is missing."""
    present = np.array([v for v in values if v is not None], dtype=float)
    out = {"days": len(values), "recorded": int(len(present)),
           "missing": len(values) - int(len(present)), "median": None, "low": None, "high": None}
    if len(present) >= 5:
        rng = np.random.default_rng(seed)
        boots = np.median(rng.choice(present, (1000, len(present))), axis=1)
        out.update(median=round(float(np.median(present)), 2),
                   low=round(float(np.percentile(boots, 5)), 2),
                   high=round(float(np.percentile(boots, 95)), 2))
    elif len(present):
        out["median"] = round(float(np.median(present)), 2)
        out["note"] = "Too few days for a range."
    return out


def summary_for(protocol: dict | None, entries: dict[date, dict], today: date) -> dict:
    measures = dict(CORE)
    for q in (protocol or {}).get("questions", []):
        if q["kind"] in ("scale", "number"):
            measures[q["id"]] = q["text"]

    def value(entry: dict | None, key: str):
        if entry is None:
            return None
        raw = entry.get(key) if key in CORE else entry.get("answers", {}).get(key)
        return float(raw) if isinstance(raw, int | float) and not isinstance(raw, bool) else None

    phases = []
    for i, phase in enumerate((protocol or {}).get("phases", [])):
        start = date.fromisoformat(phase["start"])
        end = min(date.fromisoformat(phase["end"]) if phase["end"] else today, today)
        days = [start + timedelta(days=n) for n in range(max((end - start).days + 1, 0))]
        phases.append({
            **phase,
            "days": len(days),
            "entries": sum(1 for d in days if d in entries),
            "confounder_days": sum(1 for d in days if entries.get(d, {}).get("confounders")),
            "adverse_days": sum(1 for d in days if entries.get(d, {}).get("adverse")),
            "measures": {k: describe([value(entries.get(d), k) for d in days], seed=i)
                         for k in measures},
        })
    dates = sorted(entries)
    series = {}
    if dates:
        span = [dates[0] + timedelta(days=n) for n in range((dates[-1] - dates[0]).days + 1)]
        series = {"dates": [d.isoformat() for d in span],
                  **{k: [value(entries.get(d), k) for d in span] for k in measures}}
    return {"measures": measures, "phases": phases, "series": series, "notice": NOTICE}


@router.get("/summary")
def summary(idn: Identity = Depends(_consented)) -> dict:
    return summary_for(_protocol(idn), _entries(idn), idn.today())


@router.get("/export")
def export(format: str = "json", idn: Identity = Depends(_consented)) -> Response:
    """A file the person downloads and may hand to their clinician themselves."""
    protocol, entries = _protocol(idn), _entries(idn)
    idn.audit("study_exported", format=format)
    if format == "csv":
        questions = [q["id"] for q in (protocol or {}).get("questions", [])]
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["date", "mood", "energy", "sleep_hours", "meals", "confounders",
                         "adverse", *questions])
        for d, e in entries.items():
            writer.writerow([d.isoformat(), e["mood"], e["energy"], e["sleep_hours"], e["meals"],
                             "; ".join(e["confounders"]), e["adverse"],
                             *[e["answers"].get(q, "") for q in questions]])
        return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="study-journal.csv"'})
    body = {"format": "driftgauge-study/1", "notice": NOTICE, "protocol": protocol,
            "entries": [{"date": d.isoformat(), **e} for d, e in entries.items()],
            "summary": summary_for(protocol, entries, idn.today())}
    return Response(json.dumps(body, indent=2), media_type="application/json", headers={
        "Content-Disposition": 'attachment; filename="study-journal.json"'})


@router.delete("", status_code=204)
def erase(idn: Identity = Depends(_consented)) -> None:
    removed = idn.db.execute(delete(StudyEntry)).rowcount
    idn.db.execute(delete(StudyProtocol))
    idn.audit("study_erased", entries=removed)
