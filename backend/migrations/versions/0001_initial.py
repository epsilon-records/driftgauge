"""Initial schema with row-level security.

Revision ID: 0001
Revises:
"""

import os

import sqlalchemy as sa
from alembic import op

from driftgauge.models import RLS_TABLES, Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

APP_ROLE = "driftgauge_app"


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind)

    # The API connects as a role that owns nothing, so it can never bypass the policies.
    role_credential = os.environ["DRIFTGAUGE_APP_DB_PASSWORD"]
    exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}
    ).scalar()
    verb = "ALTER" if exists else "CREATE"
    statement = bind.execute(
        sa.text(
            "SELECT format('%s ROLE %I LOGIN PASSWORD %L', "
            "CAST(:verb AS text), CAST(:role AS text), CAST(:pw AS text))"
        ),
        {"verb": verb, "role": APP_ROLE, "pw": role_credential},
    ).scalar_one()
    op.execute(statement)
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"
    )
    op.execute(f"REVOKE ALL ON alembic_version FROM {APP_ROLE}")
    # Erasure receipts are append-only for the API.
    op.execute(f"REVOKE UPDATE, DELETE ON deletion_receipts FROM {APP_ROLE}")

    identity = (
        "user_id = NULLIF(current_setting('app.user_id', true), '')::uuid "
        "AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
    )
    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY own_rows ON {table} TO {APP_ROLE} "
            f"USING ({identity}) WITH CHECK ({identity})"
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table in RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS own_rows ON {table}")
    Base.metadata.drop_all(bind)
    op.execute(f"DROP OWNED BY {APP_ROLE}")
    op.execute(f"DROP ROLE IF EXISTS {APP_ROLE}")
