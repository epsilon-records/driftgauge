import base64
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import URL, create_engine, text

BACKEND = Path(__file__).resolve().parents[1]


def _admin_url() -> URL:
    """Where the throwaway test database is. No credential is kept in the repository:
    give one with PGPASSWORD, or run PostgreSQL with trust authentication as CI does."""
    # Positional: driver, user, credential, host, port, database.
    return URL.create(
        "postgresql+psycopg",
        os.environ.get("PGUSER", "postgres"),
        os.environ.get("PGPASSWORD") or None,
        os.environ.get("PGHOST", "127.0.0.1"),
        int(os.environ.get("PGPORT", "55462")),
        os.environ.get("PGDATABASE", "driftgauge_test"),
    )


ADMIN = _admin_url()
APP_CREDENTIAL = secrets.token_urlsafe(24)
os.environ["DRIFTGAUGE_DATABASE_URL"] = ADMIN.set(
    drivername="postgresql", username="driftgauge_app", password=APP_CREDENTIAL
).render_as_string(hide_password=False)
os.environ["DRIFTGAUGE_MASTER_KEY"] = base64.b64encode(os.urandom(32)).decode()
os.environ["DRIFTGAUGE_COOKIE_SECURE"] = "false"
os.environ["DRIFTGAUGE_DEMO_MODE"] = "false"

from epsilon_id import ISSUER, ORIGIN, SIGNING_KEY, sign_in  # noqa: E402

os.environ["DRIFTGAUGE_CLERK_ISSUER"] = ISSUER
os.environ["DRIFTGAUGE_CLERK_AUTHORIZED_PARTIES"] = ORIGIN


def admin_engine():
    return create_engine(ADMIN, isolation_level="AUTOCOMMIT")


@pytest.fixture(scope="session")
def database():
    """A fresh schema built by the real migration, as the real roles."""
    engine = admin_engine()
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    env = {**os.environ,
           "DRIFTGAUGE_MIGRATION_DATABASE_URL": ADMIN.set(drivername="postgresql")
           .render_as_string(hide_password=False),
           "DRIFTGAUGE_APP_DB_PASSWORD": APP_CREDENTIAL}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env,
                   check=True)
    yield engine
    engine.dispose()


@pytest.fixture
def client(database, monkeypatch):
    from fastapi.testclient import TestClient

    from driftgauge import security
    from driftgauge.main import app

    monkeypatch.setattr(security, "signing_key", lambda token, issuer: SIGNING_KEY.public_key())
    with TestClient(app, base_url=ORIGIN) as c:
        c.headers["x-driftgauge-csrf"] = "1"
        yield c


@pytest.fixture
def account(client):
    """A signed-in Epsilon ID user with every purpose consented."""
    subject = sign_in(client)
    for purpose in ("activity_import", "checkins", "memoir", "study_journal", "meal_planning"):
        assert client.post(f"/api/v1/consents/{purpose}/grant").status_code == 200
    return {"subject": subject}
