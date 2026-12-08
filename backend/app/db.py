"""SQLite demo persistence. Every query is scoped to a sandbox session."""

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from sqlalchemy import JSON, DateTime, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

data_dir = Path(os.getenv("COMPLIANCEIQ_DATA_DIR", ".data"))
data_dir.mkdir(parents=True, exist_ok=True)
url = os.getenv("DATABASE_URL", f"sqlite:///{data_dir / 'complianceiq.sqlite3'}")
engine = create_engine(url, pool_pre_ping=True)

if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")


class Base(DeclarativeBase):
    pass


class SandboxRecord(Base):
    """Versioned JSON contracts stored at aggregate boundaries for the prototype."""

    __tablename__ = "sandbox_records"

    namespace: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1, nullable=False)
    touched: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )

    __mapper_args__: ClassVar = {"version_id_col": revision}


Session = sessionmaker(bind=engine, expire_on_commit=False)
