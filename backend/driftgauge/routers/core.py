import json
import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as DbSession

from .. import importers, reports, services, synthetic
from ..config import get_settings
from ..db import get_db
from ..models import Alert, AuditEvent, Checkin, ImportBatch, Session, User
from ..security import (
    COOKIE,
    SEEDED_DEMO_SUBJECT,
    Identity,
    clerk_issuer,
    current_identity,
    identity_for,
    keyring,
    provision,
    start_session,
)

router = APIRouter()


# ---------------------------------------------------------------- accounts
#
# Sign-in, sign-up, passwords and the identity profile all live in Epsilon ID (Clerk).
# What is kept here is an app setting (time zone) and the person's wellbeing data.


class Settings(BaseModel):
    timezone: str = Field(max_length=64)

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Unknown time zone.") from exc
        return value


def _me(idn: Identity) -> dict:
    settings = get_settings()
    return {
        "timezone": idn.user.timezone,
        "demo": idn.user.is_demo,
        "demo_mode": settings.demo_mode,
        "today": idn.today().isoformat(),
    }


@router.get("/auth/config")
def auth_config() -> dict:
    """What a client needs to start Epsilon ID sign-in. The publishable key is public."""
    settings = get_settings()
    configured = bool(settings.clerk_publishable_key and clerk_issuer())
    return {
        "provider": "epsilon-id",
        "clerk_publishable_key": settings.clerk_publishable_key if configured else None,
        "configured": configured,
        "demo": settings.demo_mode,
    }


class DemoEntry(BaseModel):
    token_response: bool = False
    # A private, empty synthetic account for trying import through deletion.
    fresh: bool = False


@router.post("/auth/demo")
def demo_entry(response: Response, body: DemoEntry | None = None,
               db: DbSession = Depends(get_db)) -> dict:
    """Open a synthetic account without signing in. Exists only in demo mode."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(404, "Not found")
    if body and body.fresh:
        sandboxes = db.scalar(select(func.count()).select_from(User).where(User.is_demo))
        if sandboxes >= settings.max_demo_sandboxes:
            raise HTTPException(429, "This demonstration server is full. Try again later.")
        user = provision(db, f"demo:{uuid.uuid4()}", is_demo=True)
    else:
        user = db.scalar(select(User).where(
            User.subject_lookup == keyring().subject_lookup(SEEDED_DEMO_SUBJECT),
            User.is_demo.is_(True)))
        if user is None:
            raise HTTPException(404, "The demo account has not been set up.")
    token = start_session(db, user, response)
    idn = identity_for(db, user)
    return {**_me(idn), **({"token": token} if body and body.token_response else {})}


@router.post("/auth/logout", status_code=204)
def logout(response: Response, idn: Identity = Depends(current_identity)) -> None:
    """Ends a demo session. Epsilon ID sessions are ended by the client, with Epsilon ID."""
    if idn.session_id is not None:
        idn.db.execute(delete(Session).where(Session.id == idn.session_id))
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/me")
def me(idn: Identity = Depends(current_identity)) -> dict:
    return _me(idn)


@router.put("/account/settings")
def update_settings(body: Settings, idn: Identity = Depends(current_identity)) -> dict:
    idn.user.timezone = body.timezone
    idn.audit("settings_changed")
    return _me(idn)


# ---------------------------------------------------------------- consent


@router.get("/consents")
def get_consents(idn: Identity = Depends(current_identity)) -> list[dict]:
    return services.consents(idn)


@router.post("/consents/{purpose}/grant")
def grant(purpose: str, idn: Identity = Depends(current_identity)) -> list[dict]:
    services.grant(idn, purpose)
    idn.db.flush()
    return services.consents(idn)


@router.post("/consents/{purpose}/withdraw")
def withdraw(purpose: str, idn: Identity = Depends(current_identity)) -> dict:
    erased = services.withdraw(idn, purpose)
    idn.db.flush()
    return {"rows_erased": erased, "consents": services.consents(idn)}


# ---------------------------------------------------------------- imports


@router.post("/imports", status_code=201)
async def upload(file: UploadFile = File(...), idn: Identity = Depends(current_identity)) -> dict:
    services.require_consent(idn, "activity_import")
    limit = get_settings().max_import_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, "The file is too large.")
    try:
        parsed = importers.parse(raw, file.filename or "")
    except importers.ImportError_ as exc:
        raise HTTPException(422, str(exc)) from exc
    return services.import_items(idn, parsed)


@router.get("/imports")
def list_imports(idn: Identity = Depends(current_identity)) -> list[dict]:
    return [services.batch_dict(b) for b in idn.db.scalars(
        select(ImportBatch).order_by(ImportBatch.created_at.desc()))]


@router.delete("/imports/{batch_id}", status_code=204)
def delete_import(batch_id: uuid.UUID, idn: Identity = Depends(current_identity)) -> None:
    if not idn.db.execute(delete(ImportBatch).where(ImportBatch.id == batch_id)).rowcount:
        raise HTTPException(404, "Import not found.")
    for table in services.DERIVED:
        idn.db.execute(delete(table))
    idn.audit("import_deleted")


# ---------------------------------------------------------------- check-ins


class CheckinBody(BaseModel):
    mood: int | None = Field(None, ge=1, le=10)
    energy: int | None = Field(None, ge=1, le=10)
    sleep_hours: float | None = Field(None, ge=0, le=24)
    activity_minutes: int | None = Field(None, ge=0, le=1440)
    note: str | None = Field(None, max_length=4000)


@router.get("/checkins")
def get_checkins(start: date | None = None, end: date | None = None,
                 idn: Identity = Depends(current_identity)) -> list[dict]:
    return [{"date": d.isoformat(), **v}
            for d, v in services.load_checkins(idn, start, end).items()]


@router.put("/checkins/{day}")
def put_checkin(day: date, body: CheckinBody, idn: Identity = Depends(current_identity)) -> dict:
    return services.save_checkin(idn, day, body.model_dump())


@router.delete("/checkins/{day}", status_code=204)
def delete_checkin(day: date, idn: Identity = Depends(current_identity)) -> None:
    idn.db.execute(delete(Checkin).where(Checkin.local_date == day))


# ---------------------------------------------------------------- analysis


@router.get("/dashboard")
def dashboard(as_of: date | None = None, idn: Identity = Depends(current_identity)) -> dict:
    if as_of and as_of > idn.today():
        raise HTTPException(422, "as_of cannot be in the future.")
    return services.dashboard(idn, as_of)


class AlertSettingsBody(BaseModel):
    enabled: bool
    min_effect: float = Field(ge=1.0, le=4.0)
    min_signals: int = Field(ge=1, le=6)
    weekly_summary: bool


def _settings(idn: Identity) -> dict:
    s = services.alert_settings(idn)
    return {"enabled": s.enabled, "min_effect": s.min_effect, "min_signals": s.min_signals,
            "weekly_summary": s.weekly_summary}


@router.get("/alerts/settings")
def get_alert_settings(idn: Identity = Depends(current_identity)) -> dict:
    return _settings(idn)


@router.put("/alerts/settings")
def put_alert_settings(body: AlertSettingsBody, idn: Identity = Depends(current_identity)) -> dict:
    s = services.alert_settings(idn)
    for key, value in body.model_dump().items():
        setattr(s, key, value)
    return _settings(idn)


@router.get("/alerts")
def alerts(idn: Identity = Depends(current_identity)) -> list[dict]:
    return services.list_alerts(idn)


@router.post("/alerts/{alert_id}/acknowledge", status_code=204)
def acknowledge(alert_id: uuid.UUID, idn: Identity = Depends(current_identity)) -> None:
    alert = idn.db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "Alert not found.")
    alert.acknowledged_at = datetime.now(UTC)


@router.get("/summaries")
def summaries(idn: Identity = Depends(current_identity)) -> list[dict]:
    return services.weekly_summaries(idn)


@router.get("/reports/current")
def report(format: str = "html", idn: Identity = Depends(current_identity)) -> Response:
    """A report the person downloads themselves. Nothing is ever sent to anyone."""
    data = reports.build(idn)
    idn.audit("report_downloaded", format=format)
    name = f"driftgauge-report-{data['as_of']}"
    if format == "json":
        return Response(json.dumps(data, indent=2, default=str), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    if format != "html":
        raise HTTPException(422, "format must be html or json.")
    return Response(reports.render_html(data), media_type="text/html; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.html"'})


# ---------------------------------------------------------------- privacy


@router.get("/privacy/export")
def export(idn: Identity = Depends(current_identity)) -> Response:
    body = json.dumps(services.export_all(idn), indent=2, default=str)
    return Response(body, media_type="application/json", headers={
        "Content-Disposition": 'attachment; filename="driftgauge-my-data.json"'})


@router.get("/privacy/audit")
def audit(idn: Identity = Depends(current_identity)) -> list[dict]:
    return [{"action": a.action, "at": a.created_at.isoformat(), "detail": a.detail}
            for a in idn.db.scalars(
                select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200))]


class DeleteBody(BaseModel):
    confirm: str


@router.post("/privacy/delete-account")
def delete_account(body: DeleteBody, response: Response,
                   idn: Identity = Depends(current_identity)) -> dict:
    """Erase everything DriftGauge holds about the person. Their Epsilon ID account is a
    separate thing and is not touched."""
    if body.confirm != "DELETE":
        raise HTTPException(422, "Type DELETE to confirm.")
    if idn.user.subject_lookup == keyring().subject_lookup(SEEDED_DEMO_SUBJECT):
        raise HTTPException(403, "The shared demo account cannot be deleted. "
                                 "Open a private demo account to try deletion.")
    response.delete_cookie(COOKIE, path="/")
    return services.delete_account(idn)


# ---------------------------------------------------------------- optional LLM (off)


@router.get("/llm/status")
def llm_status(idn: Identity = Depends(current_identity)) -> dict:
    enabled = get_settings().llm_enabled
    consented = services.has_consent(idn, "llm_analysis")
    return {"operator_enabled": enabled, "consented": consented, "active": enabled and consented}


@router.post("/llm/summarise")
def llm_summarise(idn: Identity = Depends(current_identity)) -> dict:
    if not get_settings().llm_enabled:
        raise HTTPException(403, "AI wording is switched off on this server.")
    services.require_consent(idn, "llm_analysis")
    raise HTTPException(501, "No language model provider is configured in this release.")


# ---------------------------------------------------------------- demo helpers


@router.get("/demo/sample-export")
def sample_export() -> Response:
    """A synthetic personal export ending today, for trying the import. Demo mode only."""
    if not get_settings().demo_mode:
        raise HTTPException(404, "Not found.")
    body = json.dumps(synthetic.sample_export(), indent=1)
    return Response(body, media_type="application/json", headers={
        "Content-Disposition": 'attachment; filename="synthetic-export.json"'})
