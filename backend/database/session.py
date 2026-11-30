from os import getenv
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL = getenv("DATABASE_URL", "sqlite:///./data/omisearch.db")

connect_args: dict = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    if DATABASE_URL.startswith("sqlite:///") and not DATABASE_URL.startswith(
        "sqlite:///:memory:"
    ):
        db_path = Path(DATABASE_URL.removeprefix("sqlite:///"))
        db_path.parent.mkdir(parents=True, exist_ok=True)


def configure_sqlite_pragmas(target_engine: Engine) -> None:
    """Apply concurrency and integrity PRAGMAs on every new SQLite connection.

    Using SQLAlchemy's `connect` event ensures per-connection settings
    (`synchronous`, `busy_timeout`, `foreign_keys`) are applied to every
    connection opened by the pool, not just once at startup.
    """

    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        # WAL (Write-Ahead Logging): allow concurrent readers and writers without blocking each other.
        cursor.execute("PRAGMA journal_mode=WAL")
        # NORMAL: skips fsync on every commit (syncs on WAL checkpoints instead), improving write throughput while remaining crash-safe.
        cursor.execute("PRAGMA synchronous=NORMAL")
        # Wait up to 5 seconds for another thread/writer's lock to clear before raising `database is locked`.
        cursor.execute("PRAGMA busy_timeout=5000")
        # Enforce ForeignKey constraints (including `ON DELETE CASCADE`), which SQLite disables per-connection by default.
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


engine = create_engine(DATABASE_URL, connect_args=connect_args)
if DATABASE_URL.startswith("sqlite"):
    configure_sqlite_pragmas(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
