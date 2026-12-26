import os

from alembic import context
from sqlalchemy import create_engine

from driftgauge.models import Base

target_metadata = Base.metadata


def _url() -> str:
    # Migrations run as the schema owner, never as the API role.
    url = os.environ["DRIFTGAUGE_MIGRATION_DATABASE_URL"]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def run_migrations_online() -> None:
    # Never echo statement parameters: one of them is the API role's password.
    engine = create_engine(_url(), hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
