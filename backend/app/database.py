import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

# Use DATABASE_URL from centralized settings (e.g. PostgreSQL for production),
# otherwise fall back to local SQLite for development.
DATABASE_URL = settings.database_url

# Relative SQLite URLs otherwise resolve against whichever directory launched
# the process, which can silently select a different database for tests,
# Uvicorn, Electron, and the documented root commands.
if DATABASE_URL.startswith("sqlite:///"):
    sqlite_path = DATABASE_URL[len("sqlite:///"):]
    if not os.path.isabs(sqlite_path):
        sqlite_path = (Path(__file__).resolve().parents[1] / sqlite_path).resolve()
        DATABASE_URL = f"sqlite:///{sqlite_path.as_posix()}"

# SQLite-specific args (not needed for PostgreSQL/MySQL)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# Connection pooling: SQLite uses the default pool; server databases get an
# explicit pool with pre-ping and recycling so stale connections are avoided.
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args=connect_args)
else:
    engine = create_engine(
        DATABASE_URL,
        connect_args=connect_args,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=True,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# NOTE: SQLAlchemy is used in sync mode while FastAPI is async. FastAPI runs
# synchronous ("def") path operations in a threadpool, so route handlers that
# touch the DB are defined as plain `def` (not `async def`) to avoid blocking
# the event loop. Do not convert DB-touching handlers to `async def` without
# migrating to sqlalchemy.ext.asyncio first.


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
