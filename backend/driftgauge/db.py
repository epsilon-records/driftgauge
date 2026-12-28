from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings


def _normalize(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


@lru_cache
def get_engine() -> Engine:
    return create_engine(_normalize(get_settings().database_url), pool_pre_ping=True)


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def bind_identity(session: Session, user_id: str, tenant_id: str) -> None:
    """Scope this transaction to one person.

    The row-level security policies read these settings. They are transaction-local, so a
    pooled connection can never carry one request's identity into the next.
    """
    session.execute(
        text(
            "SELECT set_config('app.user_id', :u, true), set_config('app.tenant_id', :t, true)"
        ),
        {"u": str(user_id), "t": str(tenant_id)},
    )


@contextmanager
def session_scope() -> Iterator[Session]:
    session = _factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    with session_scope() as session:
        yield session
