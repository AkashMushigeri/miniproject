"""Pytest fixtures for isolated temporary SQLite DB and FastAPI TestClient."""

from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture()
def test_client(tmp_path, monkeypatch):
    """Create an isolated SQLite database per test module/function with loaded real ML models."""
    db_file = tmp_path / "test_confiroute.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-for-pytest-only-32bytes")
    monkeypatch.setenv("ENABLE_EXTERNAL_AI", "false")

    # Clear cached settings and rebind database engine to temp SQLite
    from backend.app import config, database
    from backend.app.security.rate_limit import reset_rate_limiter
    reset_rate_limiter()
    config.get_settings.cache_clear()
    settings = config.get_settings()

    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _pragma(conn, _):
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys=ON;")
        c.close()

    database.engine = engine
    database.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    from backend.app.main import create_app
    app = create_app()
    database.init_db()

    with TestClient(app) as client:
        yield client, database
