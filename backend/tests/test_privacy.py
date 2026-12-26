"""Privacy tests: isolation, encryption at rest, minimisation, withdrawal, export, erasure."""

import json
import logging
from datetime import date

import pytest
from epsilon_id import epsilon_id_token, sign_in
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from driftgauge import synthetic
from driftgauge.db import get_engine
from driftgauge.models import RLS_TABLES

API = "/api/v1"
MARKER = "zebra-umbrella-private-marker"


def _fill(client):
    """Put recognisable content in every feature for the signed-in person."""
    day = date.fromisoformat(client.get(f"{API}/auth/me").json()["today"])
    export = synthetic.sample_export(day, days=70)
    export["items"].append({"created_at": f"{day}T08:00:00Z", "text": f"post {MARKER}"})
    client.post(f"{API}/imports", files={"file": ("e.json", json.dumps(export).encode(),
                                                  "application/json")})
    for d, payload in synthetic.sample_checkins(day, days=70).items():
        client.put(f"{API}/checkins/{d}", json=payload)
    client.put(f"{API}/checkins/{day}", json={"mood": 8, "note": f"note {MARKER}"})
    client.post(f"{API}/memoir/chapters", json={"title": f"t {MARKER}", "body": f"b {MARKER}"})
    client.put(f"{API}/study/protocol", json={"title": f"s {MARKER}", "phases": [
        {"name": "Baseline", "kind": "baseline", "start": str(day)}]})
    client.put(f"{API}/study/entries/{day}", json={"mood": 5, "meals": f"m {MARKER}"})
    client.put(f"{API}/meals/profile", json={"allergies": [MARKER]})
    client.put(f"{API}/meals/days/{day}", json={"planned": [
        {"slot": "lunch", "name": MARKER, "ingredients": [MARKER]}]})
    client.post(f"{API}/meals/grocery-lists", json={"start": str(day), "end": str(day)})
    client.get(f"{API}/dashboard")
    client.get(f"{API}/summaries")
    return day


def _count(conn, table):
    return conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()  # noqa: S608


def test_row_level_security_isolates_people_at_the_database(client, account, database):
    _fill(client)
    with database.connect() as admin:
        user_id, tenant_id = admin.execute(text(
            "SELECT user_id, tenant_id FROM checkins LIMIT 1")).one()
        forced = admin.execute(text(
            "SELECT count(*) FROM pg_class WHERE relname = ANY(:t) AND relrowsecurity "
            "AND relforcerowsecurity"), {"t": RLS_TABLES}).scalar()
    assert forced == len(RLS_TABLES)

    with get_engine().connect() as app:
        # No identity bound: the API role sees nothing at all.
        for table in RLS_TABLES:
            assert _count(app, table) == 0, table
        app.rollback()

        # Another person's identity, even in the same tenant: still nothing.
        app.execute(text("SELECT set_config('app.user_id', :u, true), "
                         "set_config('app.tenant_id', :t, true)"),
                    {"u": "00000000-0000-0000-0000-000000000001", "t": str(tenant_id)})
        assert _count(app, "checkins") == 0 and _count(app, "memoir_chapters") == 0
        # ... and cannot write rows that belong to someone else.
        with pytest.raises(ProgrammingError):
            app.execute(text(
                "INSERT INTO audit_events (id, tenant_id, user_id, action, detail) VALUES "
                "(gen_random_uuid(), :t, :u, 'forged', '{}')"), {"t": tenant_id, "u": user_id})
        app.rollback()

        # The right identity sees its own rows only.
        app.execute(text("SELECT set_config('app.user_id', :u, true), "
                         "set_config('app.tenant_id', :t, true)"),
                    {"u": str(user_id), "t": str(tenant_id)})
        assert _count(app, "checkins") > 0
        app.rollback()

        # The API role cannot switch security off or rewrite erasure receipts.
        for statement in ("ALTER TABLE checkins DISABLE ROW LEVEL SECURITY",
                          "DELETE FROM deletion_receipts"):
            with pytest.raises(ProgrammingError):
                app.execute(text(statement))
            app.rollback()


def test_one_person_cannot_reach_another_through_the_api(client, account):
    chapter = client.post(f"{API}/memoir/chapters", json={"title": "mine", "body": "x"}).json()
    client.put(f"{API}/checkins/2026-01-01", json={"mood": 3})
    sign_in(client)  # a different Epsilon ID user
    for purpose in ("checkins", "memoir"):
        client.post(f"{API}/consents/{purpose}/grant")
    assert client.get(f"{API}/checkins").json() == []
    assert client.get(f"{API}/memoir/chapters").json() == []
    assert client.get(f"{API}/memoir/chapters/{chapter['id']}").status_code == 404
    assert client.put(f"{API}/memoir/chapters/{chapter['id']}", json={
        "title": "taken", "body": "y"}).status_code == 404
    assert client.delete(f"{API}/memoir/chapters/{chapter['id']}").status_code == 404
    assert "mine" not in client.get(f"{API}/privacy/export").text


def test_nothing_personal_is_stored_in_clear_and_post_text_is_not_stored(client, account,
                                                                         database):
    _fill(client)
    with database.connect() as admin:
        tables = admin.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars().all()
        dump = ""
        for table in tables:
            rows = admin.execute(text(f"SELECT * FROM {table}")).all()  # noqa: S608
            dump += repr([[bytes(v) if isinstance(v, memoryview) else v for v in r] for r in rows])
    assert len(dump) > 10_000
    for secret in (MARKER, account["subject"], "Synthetic note", "enjoyed the walk"):
        assert secret not in dump, secret

    # The post text is gone for good: even the person's own export holds only numbers.
    exported = client.get(f"{API}/privacy/export").json()
    assert exported["activity"] and all(
        not any(isinstance(v, str) for k, v in row.items() if k != "occurred_at")
        for row in exported["activity"])
    assert f"post {MARKER}" not in json.dumps(exported["activity"])


def test_export_contains_everything_the_person_gave(client, account):
    _fill(client)
    body = client.get(f"{API}/privacy/export")
    assert "attachment" in body.headers["content-disposition"]
    data = body.json()
    assert "email" not in data["account"] and data["account"]["timezone"] == "UTC"
    assert len(data["activity"]) > 100 and len(data["checkins"]) > 40
    assert {c["purpose"] for c in data["consents"]} >= {"activity_import", "checkins", "memoir"}
    assert any(MARKER in (c.get("note") or "") for c in data["checkins"])
    assert MARKER in data["memoir"]["chapters"][0]["body"] and data["memoir"]["revisions"]
    assert MARKER in data["study_journal"]["protocol"]["title"]
    assert MARKER in data["study_journal"]["entries"][0]["meals"]
    assert data["meals"]["profile"]["allergies"] == [MARKER]
    assert data["meals"]["days"] and data["meals"]["grocery_lists"]
    assert data["weekly_summaries"] and data["imports"]
    actions = [a["action"] for a in data["audit"]]
    assert "activity_imported" in actions and "data_exported" in actions
    assert "data_exported" in [a["action"] for a in client.get(f"{API}/privacy/audit").json()]


def test_withdrawing_consent_erases_that_data_and_stops_processing(client, account):
    _fill(client)
    assert client.get(f"{API}/dashboard").json()["data"]["posts"] > 0
    out = client.post(f"{API}/consents/activity_import/withdraw").json()
    assert out["rows_erased"] > 100
    assert not next(c for c in out["consents"] if c["purpose"] == "activity_import")["granted"]
    d = client.get(f"{API}/dashboard").json()
    assert d["data"]["posts"] == 0 and client.get(f"{API}/imports").json() == []
    # Anything still flagged comes from check-ins alone; no activity signal survives.
    for alert in client.get(f"{API}/alerts").json():
        assert all(s["source"] == "checkin" for s in alert["signals"])
    assert all(s["status"] == "insufficient_data" for s in d["signals"]
               if s["source"] == "activity")
    assert client.post(f"{API}/imports", files={"file": ("e.json", b"[]", "application/json")}
                       ).status_code == 403
    # Other purposes are untouched.
    assert client.get(f"{API}/checkins").json() and client.get(f"{API}/memoir/chapters").json()

    for purpose, path in (("checkins", "checkins"), ("memoir", "memoir/chapters"),
                          ("study_journal", "study/entries"), ("meal_planning", "meals/days")):
        assert client.post(f"{API}/consents/{purpose}/withdraw").status_code == 200
        assert client.get(f"{API}/{path}").status_code in (200, 403)
        client.post(f"{API}/consents/{purpose}/grant")
        assert client.get(f"{API}/{path}").json() == [], purpose
    history = [c for c in client.get(f"{API}/privacy/export").json()["consents"]
               if c["purpose"] == "memoir"]
    assert len(history) == 2 and history[0]["withdrawn_at"] and not history[1]["withdrawn_at"]


def test_account_deletion_removes_every_row(client, account, database):
    _fill(client)
    with database.connect() as admin:
        user_id = admin.execute(text(
            "SELECT id FROM users ORDER BY created_at DESC LIMIT 1")).scalar()
        receipts_before = _count(admin, "deletion_receipts")

    assert client.post(f"{API}/privacy/delete-account", json={"confirm": "delete"}
                       ).status_code == 422
    out = client.post(f"{API}/privacy/delete-account", json={"confirm": "DELETE"})
    assert out.status_code == 200 and out.json()["rows_removed"] > 100

    with database.connect() as admin:
        for table in [*RLS_TABLES, "sessions"]:
            left = admin.execute(text(
                f"SELECT count(*) FROM {table} WHERE user_id = :u"), {"u": user_id}).scalar()  # noqa: S608
            assert left == 0, table
        assert admin.execute(text("SELECT count(*) FROM users WHERE id = :u"),
                             {"u": user_id}).scalar() == 0
        assert _count(admin, "deletion_receipts") == receipts_before + 1
        receipt = admin.execute(text(
            "SELECT * FROM deletion_receipts WHERE id = :i"), {"i": out.json()["receipt"]}).one()
        assert str(user_id) not in repr(receipt) and account["subject"] not in repr(receipt)

    # Their Epsilon ID still works, and opens an empty DriftGauge with nothing carried over.
    assert all(not c["granted"] for c in client.get(f"{API}/consents").json())
    with database.connect() as admin:
        assert admin.execute(text("SELECT count(*) FROM users WHERE id = :u"),
                             {"u": user_id}).scalar() == 0


def test_request_logs_hold_no_personal_data(client, account, caplog):
    with caplog.at_level(logging.INFO, logger="driftgauge"):
        client.put(f"{API}/checkins/2026-03-03", json={"mood": 2, "note": MARKER})
        client.get(f"{API}/checkins?start=2026-03-03")
        token = epsilon_id_token(account["subject"])
        client.get(f"{API}/auth/me", headers={"authorization": f"Bearer {token}"})
        client.get(f"{API}/auth/me", headers={"authorization": "Bearer bad.token.value"})
    records = [r for r in caplog.records if r.getMessage() == "request"]
    assert {r.route for r in records} >= {"/api/v1/checkins/{day}", "/api/v1/checkins",
                                          "/api/v1/auth/me"}
    # Only the service's own records: the test client logs the addresses it calls.
    logged = " ".join(json.dumps(r.__dict__, default=str) for r in caplog.records
                      if r.name.startswith("driftgauge"))
    for secret in (MARKER, account["subject"], token, "bad.token.value", "2026-03-03",
                   "dg_session"):
        assert secret not in logged, secret


def test_api_role_cannot_bypass_and_app_url_is_not_a_superuser(database):
    engine = create_engine(get_engine().url)
    with engine.connect() as app:
        is_super, bypass = app.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")).one()
    assert not is_super and not bypass


def test_server_starts_without_an_access_log():
    """The web server's access log would record dates and query strings from addresses."""
    import inspect

    from driftgauge import bootstrap
    assert "--no-access-log" in inspect.getsource(bootstrap)


def test_identity_stays_in_epsilon_id_and_wellbeing_stays_out_of_it(client, account, database):
    """EPSILON-1116: the identity profile holds identity fields only. This service has no way
    to write to Clerk (no secret key, no call to its management API) and keeps no copy of the
    identity profile."""
    import pathlib

    import driftgauge
    from driftgauge.config import Settings

    assert not [f for f in Settings.model_fields if "secret" in f]
    source = "".join(p.read_text() for p in pathlib.Path(driftgauge.__file__).parent.rglob("*.py"))
    for forbidden in ("api.clerk", "public_metadata", "unsafe_metadata", "private_metadata",
                      "CLERK_SECRET", "password_hash", "argon2"):
        assert forbidden not in source, forbidden
    with database.connect() as admin:
        columns = set(admin.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
        )).scalars())
    assert columns == {"id", "tenant_id", "subject_lookup", "wrapped_dek", "timezone", "is_demo",
                       "created_at"}
    exported = client.get(f"{API}/privacy/export").json()["account"]
    assert set(exported) == {"identity", "timezone", "created_at"}
