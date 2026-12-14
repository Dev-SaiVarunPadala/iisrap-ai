"""File-backed SQLite storage for the single-user demo."""
from datetime import UTC, datetime
from pathlib import Path
from functools import lru_cache
from sqlite3 import Connection

from sqlalchemy import Engine, ForeignKey, URL, create_engine, event
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlalchemy.dialects.sqlite import dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


class Base(DeclarativeBase):
    pass


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario: Mapped[str | None] = mapped_column(unique=True)
    title: Mapped[str]
    asset: Mapped[str]
    description: Mapped[str]
    severity: Mapped[str]
    status: Mapped[str]
    created_at: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}

    history: Mapped[list["Event"]] = relationship(order_by="Event.id")
    metrics: Mapped[list["Metric"]] = relationship(order_by="Metric.at, Metric.id")
    logs: Mapped[list["Log"]] = relationship(order_by="Log.at, Log.id")


class Event(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    at: Mapped[str]
    kind: Mapped[str]
    status: Mapped[str]
    severity: Mapped[str]


class Metric(Base):
    __tablename__ = "metrics"

    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    at: Mapped[str]
    name: Mapped[str]
    value: Mapped[float]
    unit: Mapped[str]


class Log(Base):
    __tablename__ = "logs"

    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    at: Mapped[str]
    level: Mapped[str]
    message: Mapped[str]


def open_database(path: Path) -> Engine:
    engine = create_engine(URL.create("sqlite", database=str(path)),
                           connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def foreign_keys(connection: Connection, _record: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def record(incident: Incident, kind: str, at: str) -> None:
    incident.history.append(Event(at=at, kind=kind, status=incident.status,
                                  severity=incident.severity))

# SQLite application_id lives in the database header and survives a SQLite backup.
INITIALIZING = 0x49495330
INITIALIZED = 0x49495331
PRE_VERIFICATION = {"incidents", "incident_events", "metrics", "logs", "investigation_snapshots",
                    "remediation_proposals", "remediation_decisions", "remediation_executions"}


@lru_cache(maxsize=1)
def model_ddl():
    """Canonical catalog SQL for this application's SQLAlchemy-created databases."""
    result = {}
    for table in Base.metadata.sorted_tables:
        result[("table", table.name)] = str(CreateTable(table).compile(dialect=dialect())).strip()
        for index in table.indexes:
            result[("index", index.name)] = str(CreateIndex(index).compile(dialect=dialect())).strip()
    return result


def recognize(db, *, allow_older=False):
    """Recognize supported layouts before any application DDL or migration."""
    marker = db.execute("PRAGMA application_id").fetchone()[0]
    if marker not in (0, INITIALIZED):
        raise ValueError("Incomplete or unrecognized installation; preserve it for review")
    catalog = {(kind, name): sql for kind, name, sql in db.execute(
        "SELECT type,name,sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'")}
    tables = {name for kind, name in catalog if kind == "table"}
    models = Base.metadata.tables
    if tables != set(models) and not (allow_older and marker == 0 and tables == PRE_VERIFICATION):
        raise ValueError("Unsupported application schema; preserve the database for review")
    ddl = model_ddl()
    expected = {("table", name): ddl["table", name] for name in tables}
    for name in tables:
        for index in models[name].indexes:
            expected["index", index.name] = ddl["index", index.name]
    if catalog != expected:
        raise ValueError("Application schema differs from supported model definitions")
    if marker == 0 and not db.execute("SELECT 1 FROM incidents LIMIT 1").fetchone():
        raise ValueError("Unmarked empty installation cannot be distinguished from incomplete setup")
