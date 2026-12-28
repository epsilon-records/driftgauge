"""Private long-form memoir.

The person writes every word. Nothing here generates, suggests or invents text, nothing
is shared automatically, and nothing is used to train a model. Each save is kept as a
revision; chapters, revisions and the links to journal days are sealed with the user's key.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from .. import services
from ..models import MemoirChapter, MemoirRevision
from ..security import Identity, current_identity

router = APIRouter(prefix="/memoir")
FIELD, REV_FIELD = "memoir_chapters.payload", "memoir_revisions.payload"


class ChapterBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field("", max_length=400_000)
    # Where the chapter sits on the life timeline. Optional and chosen by the writer.
    period_start: date | None = None
    period_end: date | None = None
    # Check-in days the writer chose to link. Never added automatically.
    linked_dates: list[date] = Field(default_factory=list, max_length=366)


def _consented(idn: Identity = Depends(current_identity)) -> Identity:
    services.require_consent(idn, "memoir")
    return idn


def _payload(body: ChapterBody) -> dict:
    return {
        "title": body.title, "body": body.body,
        "period_start": body.period_start.isoformat() if body.period_start else None,
        "period_end": body.period_end.isoformat() if body.period_end else None,
        "linked_dates": sorted({d.isoformat() for d in body.linked_dates}),
    }


def _summary(idn: Identity, chapter: MemoirChapter, full: bool = False) -> dict:
    data = idn.cipher.open_json(FIELD, chapter.payload_enc)
    out = {"id": str(chapter.id), "position": chapter.position,
           "updated_at": chapter.updated_at.isoformat(), "words": len(data["body"].split()),
           **data}
    if not full:
        out.pop("body")
    return out


def _get(idn: Identity, chapter_id: uuid.UUID) -> MemoirChapter:
    chapter = idn.db.get(MemoirChapter, chapter_id)
    if not chapter:
        raise HTTPException(404, "Chapter not found.")
    return chapter


def _add_revision(idn: Identity, chapter: MemoirChapter, data: dict) -> None:
    idn.db.add(MemoirRevision(
        tenant_id=idn.tenant_id, user_id=idn.user_id, chapter_id=chapter.id,
        payload_enc=idn.cipher.seal_json(REV_FIELD, {"title": data["title"], "body": data["body"]}),
    ))


@router.get("/chapters")
def chapters(idn: Identity = Depends(_consented)) -> list[dict]:
    return [_summary(idn, c) for c in idn.db.scalars(
        select(MemoirChapter).order_by(MemoirChapter.position, MemoirChapter.created_at))]


@router.post("/chapters", status_code=201)
def create(body: ChapterBody, idn: Identity = Depends(_consented)) -> dict:
    position = (idn.db.scalar(select(func.max(MemoirChapter.position))) or 0) + 1
    data = _payload(body)
    chapter = MemoirChapter(tenant_id=idn.tenant_id, user_id=idn.user_id, position=position,
                            payload_enc=idn.cipher.seal_json(FIELD, data))
    idn.db.add(chapter)
    idn.db.flush()
    _add_revision(idn, chapter, data)
    idn.db.refresh(chapter)
    return _summary(idn, chapter, full=True)


@router.get("/chapters/{chapter_id}")
def read(chapter_id: uuid.UUID, idn: Identity = Depends(_consented)) -> dict:
    out = _summary(idn, _get(idn, chapter_id), full=True)
    days = services.load_checkins(idn) if out["linked_dates"] else {}
    out["links"] = [
        {"date": d, **days[date.fromisoformat(d)]}
        for d in out["linked_dates"] if date.fromisoformat(d) in days
    ]
    return out


@router.put("/chapters/{chapter_id}")
def update(chapter_id: uuid.UUID, body: ChapterBody, idn: Identity = Depends(_consented)) -> dict:
    chapter = _get(idn, chapter_id)
    data = _payload(body)
    previous = idn.cipher.open_json(FIELD, chapter.payload_enc)
    chapter.payload_enc = idn.cipher.seal_json(FIELD, data)
    chapter.updated_at = func.now()
    if (previous["title"], previous["body"]) != (data["title"], data["body"]):
        _add_revision(idn, chapter, data)
    idn.db.flush()
    idn.db.refresh(chapter)
    return _summary(idn, chapter, full=True)


class Order(BaseModel):
    ids: list[uuid.UUID]


@router.put("/order", status_code=204)
def reorder(body: Order, idn: Identity = Depends(_consented)) -> None:
    for position, chapter_id in enumerate(body.ids, start=1):
        _get(idn, chapter_id).position = position


@router.get("/chapters/{chapter_id}/revisions")
def revisions(chapter_id: uuid.UUID, idn: Identity = Depends(_consented)) -> list[dict]:
    _get(idn, chapter_id)
    out = []
    for r in idn.db.scalars(select(MemoirRevision).where(MemoirRevision.chapter_id == chapter_id)
                            .order_by(MemoirRevision.created_at.desc(), MemoirRevision.id)):
        data = idn.cipher.open_json(REV_FIELD, r.payload_enc)
        out.append({"id": str(r.id), "saved_at": r.created_at.isoformat(),
                    "words": len(data["body"].split()), **data})
    return out


@router.post("/chapters/{chapter_id}/revisions/{revision_id}/restore")
def restore(chapter_id: uuid.UUID, revision_id: uuid.UUID,
            idn: Identity = Depends(_consented)) -> dict:
    chapter, revision = _get(idn, chapter_id), idn.db.get(MemoirRevision, revision_id)
    if not revision or revision.chapter_id != chapter_id:
        raise HTTPException(404, "Revision not found.")
    old = idn.cipher.open_json(REV_FIELD, revision.payload_enc)
    data = {**idn.cipher.open_json(FIELD, chapter.payload_enc), **old}
    chapter.payload_enc = idn.cipher.seal_json(FIELD, data)
    chapter.updated_at = func.now()
    _add_revision(idn, chapter, data)
    idn.db.flush()
    idn.db.refresh(chapter)
    return _summary(idn, chapter, full=True)


@router.delete("/chapters/{chapter_id}", status_code=204)
def remove(chapter_id: uuid.UUID, idn: Identity = Depends(_consented)) -> None:
    idn.db.delete(_get(idn, chapter_id))


@router.get("/export")
def export(idn: Identity = Depends(_consented)) -> Response:
    """The whole book as Markdown, downloaded by the writer. Nothing is sent anywhere."""
    parts = ["# My memoir\n"]
    for c in idn.db.scalars(select(MemoirChapter).order_by(MemoirChapter.position)):
        data = idn.cipher.open_json(FIELD, c.payload_enc)
        when = " to ".join(x for x in (data["period_start"], data["period_end"]) if x)
        parts.append(f"## {data['title']}\n" + (f"*{when}*\n\n" if when else "\n") + data["body"])
    idn.audit("memoir_exported")
    return Response("\n\n".join(parts) + "\n", media_type="text/markdown; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="my-memoir.md"'})


@router.delete("", status_code=204)
def erase(idn: Identity = Depends(_consented)) -> None:
    idn.db.execute(delete(MemoirRevision))
    removed = idn.db.execute(delete(MemoirChapter)).rowcount
    idn.audit("memoir_erased", chapters=removed)
