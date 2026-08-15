import sqlalchemy as sa
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base
from app.models.cache import SoilCache, WeatherCache

TEST_DB_NAME = "agrin_test"


def _test_engine_url():
    url = sa.engine.url.make_url(settings.database_url)
    return url.set(database=TEST_DB_NAME)


def _ensure_test_db():
    admin_url = sa.engine.url.make_url(settings.database_url)
    engine = sa.create_engine(admin_url)
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": TEST_DB_NAME},
            ).fetchone()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def test_engine():
    try:
        _ensure_test_db()
    except Exception:
        pytest.skip("Postgres is not reachable; DB-backed tests skipped")
    engine = sa.create_engine(_test_engine_url())
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db(test_engine):
    with Session(test_engine) as session:
        tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
        session.execute(text(f"TRUNCATE {tables} CASCADE"))
        session.commit()
        yield session
