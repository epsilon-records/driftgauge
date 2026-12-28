"""Daily meal planning.

A planner the person fills in. It stores what they plan and what they ate, builds a
grocery list from their own menus and shows planned against actual. It never proposes a
diet or a therapeutic target; any target shown is one the person typed in as given by
their clinician. Allergy matches are flagged from the person's own list as a reminder.
"""

import json
import uuid
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .. import services
from ..models import GroceryList, MealDay, MealProfile
from ..security import Identity, current_identity

router = APIRouter(prefix="/meals")
PROFILE, DAY, LIST = "meal_profiles.payload", "meal_days.payload", "grocery_lists.payload"
SLOT = r"^(breakfast|lunch|dinner|snack)$"


class Target(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=80)
    provided_by: str = Field(min_length=1, max_length=120)  # the clinician who gave it


class Profile(BaseModel):
    preferences: list[str] = Field(default_factory=list, max_length=50)
    allergies: list[str] = Field(default_factory=list, max_length=50)
    clinician_targets: list[Target] = Field(default_factory=list, max_length=20)
    notes: str = Field("", max_length=2000)


class Planned(BaseModel):
    slot: str = Field(pattern=SLOT)
    name: str = Field(min_length=1, max_length=120)
    ingredients: list[str] = Field(default_factory=list, max_length=40)


class Actual(BaseModel):
    slot: str = Field(pattern=SLOT)
    name: str = Field(min_length=1, max_length=120)
    as_planned: bool = False


class Day(BaseModel):
    planned: list[Planned] = Field(default_factory=list, max_length=12)
    actual: list[Actual] = Field(default_factory=list, max_length=12)
    # Optional link to the study journal entry of the same day, chosen by the person.
    study_day: bool = False
    note: str = Field("", max_length=1000)


class GroceryItem(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    count: int = Field(1, ge=1, le=999)
    checked: bool = False
    allergy_match: str | None = None


class GroceryBody(BaseModel):
    items: list[GroceryItem] = Field(max_length=400)


def _consented(idn: Identity = Depends(current_identity)) -> Identity:
    services.require_consent(idn, "meal_planning")
    return idn


def _profile(idn: Identity) -> dict:
    row = idn.db.get(MealProfile, idn.user_id)
    return idn.cipher.open_json(PROFILE, row.payload_enc) if row else Profile().model_dump()


def _days(idn: Identity, start: date | None, end: date | None) -> dict[date, dict]:
    query = select(MealDay).order_by(MealDay.local_date)
    if start:
        query = query.where(MealDay.local_date >= start)
    if end:
        query = query.where(MealDay.local_date <= end)
    return {d.local_date: idn.cipher.open_json(DAY, d.payload_enc) for d in idn.db.scalars(query)}


@router.get("/profile")
def get_profile(idn: Identity = Depends(_consented)) -> dict:
    return _profile(idn)


@router.put("/profile")
def put_profile(body: Profile, idn: Identity = Depends(_consented)) -> dict:
    data = body.model_dump()
    sealed = idn.cipher.seal_json(PROFILE, data)
    idn.db.execute(
        insert(MealProfile).values(user_id=idn.user_id, tenant_id=idn.tenant_id,
                                   payload_enc=sealed)
        .on_conflict_do_update(index_elements=["user_id"],
                               set_={"payload_enc": sealed, "updated_at": func.now()})
    )
    return data


@router.get("/days")
def get_days(start: date | None = None, end: date | None = None,
             idn: Identity = Depends(_consented)) -> list[dict]:
    return [{"date": d.isoformat(), **v} for d, v in _days(idn, start, end).items()]


@router.put("/days/{day}")
def put_day(day: date, body: Day, idn: Identity = Depends(_consented)) -> dict:
    data = body.model_dump()
    sealed = idn.cipher.seal_json(DAY, data)
    idn.db.execute(
        insert(MealDay).values(tenant_id=idn.tenant_id, user_id=idn.user_id, local_date=day,
                               payload_enc=sealed)
        .on_conflict_do_update(index_elements=["user_id", "local_date"],
                               set_={"payload_enc": sealed, "updated_at": func.now()})
    )
    return {"date": day.isoformat(), **data}


@router.delete("/days/{day}", status_code=204)
def delete_day(day: date, idn: Identity = Depends(_consented)) -> None:
    idn.db.execute(delete(MealDay).where(MealDay.local_date == day))


def compare(days: dict[date, dict]) -> dict:
    """Planned against actual, as counts. Descriptive only."""
    rows, planned_total, matched_total = [], 0, 0
    for day, data in days.items():
        planned = len(data["planned"])
        matched = sum(1 for a in data["actual"] if a["as_planned"])
        planned_total, matched_total = planned_total + planned, matched_total + matched
        rows.append({"date": day.isoformat(), "planned": planned, "actual": len(data["actual"]),
                     "as_planned": matched, "recorded": bool(data["actual"]),
                     "study_day": data.get("study_day", False)})
    return {"days": rows, "planned": planned_total, "as_planned": matched_total,
            "days_without_record": sum(1 for r in rows if r["planned"] and not r["recorded"]),
            "note": "Counts of what you planned and what you recorded. Days with no record "
                    "are missing, not failures."}


@router.get("/comparison")
def comparison(start: date | None = None, end: date | None = None,
               idn: Identity = Depends(_consented)) -> dict:
    return compare(_days(idn, start, end))


def build_grocery(days: dict[date, dict], allergies: list[str]) -> list[dict]:
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for data in days.values():
        for meal in data["planned"]:
            for raw in meal["ingredients"]:
                key = raw.strip().lower()
                if key:
                    counts[key] += 1
                    names.setdefault(key, raw.strip())
    items = []
    for key in sorted(counts):
        match = next((a for a in allergies if a.strip() and a.strip().lower() in key), None)
        items.append({"name": names[key], "count": counts[key], "checked": False,
                      "allergy_match": match})
    return items


class Range(BaseModel):
    start: date
    end: date


def _list(idn: Identity, row: GroceryList) -> dict:
    return {"id": str(row.id), "created_at": row.created_at.isoformat(),
            **idn.cipher.open_json(LIST, row.payload_enc)}


@router.post("/grocery-lists", status_code=201)
def create_list(body: Range, idn: Identity = Depends(_consented)) -> dict:
    if body.end < body.start or body.end - body.start > timedelta(days=31):
        raise HTTPException(422, "Choose a range of up to 31 days.")
    payload = {"start": body.start.isoformat(), "end": body.end.isoformat(),
               "items": build_grocery(_days(idn, body.start, body.end),
                                      _profile(idn)["allergies"])}
    row = GroceryList(tenant_id=idn.tenant_id, user_id=idn.user_id,
                      payload_enc=idn.cipher.seal_json(LIST, payload))
    idn.db.add(row)
    idn.db.flush()
    idn.db.refresh(row)
    return _list(idn, row)


@router.get("/grocery-lists")
def lists(idn: Identity = Depends(_consented)) -> list[dict]:
    return [_list(idn, r) for r in idn.db.scalars(
        select(GroceryList).order_by(GroceryList.created_at.desc()))]


@router.put("/grocery-lists/{list_id}")
def update_list(list_id: uuid.UUID, body: GroceryBody, idn: Identity = Depends(_consented)) -> dict:
    row = idn.db.get(GroceryList, list_id)
    if not row:
        raise HTTPException(404, "List not found.")
    payload = idn.cipher.open_json(LIST, row.payload_enc)
    payload["items"] = json.loads(body.model_dump_json())["items"]
    row.payload_enc = idn.cipher.seal_json(LIST, payload)
    return _list(idn, row)


@router.delete("/grocery-lists/{list_id}", status_code=204)
def delete_list(list_id: uuid.UUID, idn: Identity = Depends(_consented)) -> None:
    idn.db.execute(delete(GroceryList).where(GroceryList.id == list_id))


@router.delete("", status_code=204)
def erase(idn: Identity = Depends(_consented)) -> None:
    removed = sum(idn.db.execute(delete(t)).rowcount for t in (GroceryList, MealDay, MealProfile))
    idn.audit("meals_erased", rows=removed)
