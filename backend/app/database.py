"""SQLite database engine, session management, and versioned initialization."""

from datetime import datetime, timezone
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.app.config import get_settings

settings = get_settings()

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, future=True)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()

SCHEMA_VERSION = "1.0.0"


def get_db():
    """Yield a transactional SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create database tables and seed default versioned settings if absent."""
    from backend.app.models import audit, case, user  # noqa: F401

    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        defaults = {
            "schema_version": SCHEMA_VERSION,
            "high_confidence_threshold": str(settings.HIGH_CONFIDENCE_THRESHOLD),
            "low_confidence_threshold": str(settings.LOW_CONFIDENCE_THRESHOLD),
            "tier2_accept_threshold": str(settings.TIER2_ACCEPT_THRESHOLD),
            "alert_esc_pct": "40",
            "alert_backlog": "5",
            "alert_repeat_low": "3",
        }
        now = datetime.now(timezone.utc)
        for key, val in defaults.items():
            existing = db.query(audit.Setting).filter(audit.Setting.setting_key == key).first()
            if existing is None:
                db.add(audit.Setting(setting_key=key, setting_value=val, updated_at=now))
        db.commit()
    finally:
        db.close()
