"""Database engine (SQLite or PostgreSQL), session management, and versioned initialization + migrations."""

from datetime import datetime, timezone
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.app.config import PROJECT_ROOT, get_settings

settings = get_settings()

database_url = (settings.DATABASE_URL or "").strip()
if not database_url:
    database_url = f"sqlite:///{(PROJECT_ROOT / 'confiroute.db').as_posix()}"
if database_url.startswith("postgres://"):
    database_url = "postgresql://" + database_url[len("postgres://"):]

is_sqlite = database_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs = {"connect_args": connect_args, "future": True}
if not is_sqlite:
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(database_url, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()

SCHEMA_VERSION = "1.2.0"


def get_db():
    """Yield a transactional SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _apply_migrations(target_engine) -> None:
    """Idempotently add new columns introduced after initial v1.0.0 schema."""
    inspector = inspect(target_engine)
    dialect = target_engine.dialect.name
    ts_type = "DATETIME" if dialect == "sqlite" else "TIMESTAMP WITH TIME ZONE"
    bool_false = "0" if dialect == "sqlite" else "FALSE"

    migrations: dict[str, list[tuple[str, str]]] = {
        "users": [
            ("updated_at", ts_type),
            ("last_login_at", ts_type),
            ("must_change_password", f"BOOLEAN NOT NULL DEFAULT {bool_false}"),
        ],
        "cases": [
            ("conversation_id", "INTEGER REFERENCES conversations(id) ON DELETE SET NULL"),
            ("claimed_by_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
            ("claimed_at", ts_type),
            ("assigned_by_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
            ("assigned_at", ts_type),
        ],
        "reviews": [
            ("rejection_reason", "TEXT"),
        ],
    }

    with target_engine.begin() as conn:
        existing_tables = set(inspector.get_table_names())
        for table_name, columns in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))


def init_db() -> None:
    """Create database tables, apply incremental migrations, and seed default settings."""
    from backend.app.models import audit, case, user  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _apply_migrations(engine)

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
            elif key == "schema_version" and existing.setting_value != SCHEMA_VERSION:
                existing.setting_value = SCHEMA_VERSION
                existing.updated_at = now
        db.commit()
    finally:
        db.close()
