"""Database connection.

- `engine`       : the connection to the SQLite file.
- `SessionLocal` : a factory that creates a short-lived "conversation" with the DB.
- `Base`         : the parent class every table model inherits from.
- `get_db`       : a FastAPI dependency that gives each request its own session.
"""
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import DateTime, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DATA_DIR, get_settings

settings = get_settings()
_is_sqlite = settings.database_url.startswith("sqlite")

engine = create_engine(
    settings.database_url,
    # SQLite normally forbids using one connection from several threads.
    # FastAPI (and later our background worker) use threads, so we allow it.
    # timeout: wait up to 15 s if another thread is writing, instead of failing.
    connect_args={"check_same_thread": False, "timeout": 15} if _is_sqlite else {},
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")   # enforce relationships
        cur.execute("PRAGMA journal_mode=WAL")  # safer concurrent reads/writes
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class UTCDateTime(TypeDecorator):
    """SQLite forgets timezones. This stores UTC and always hands back
    timezone-aware UTC datetimes, so the API sends e.g. '...+00:00'."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):  # noqa: ANN001
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):  # noqa: ANN001
        return value.replace(tzinfo=timezone.utc) if value is not None else None


class Base(DeclarativeBase):
    # every `Mapped[datetime]` column automatically uses UTCDateTime
    type_annotation_map = {datetime: UTCDateTime()}


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create the data folder and all tables (safe to call on every start)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    from app import models  # noqa: F401  (import registers every table on Base)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """create_all() makes NEW tables but never changes existing ones. When a later phase adds a column
    (e.g. approval_requests.assigned_to), add it to an older database so it keeps working.
    Only nullable columns are added this way; everything else needs a fresh demo database."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have and col.nullable:
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" '
                                      f"{col.type.compile(dialect=engine.dialect)}"))
