"""Incident API. Only triage fields are writable."""
from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Incident, record, timestamp

router = APIRouter(prefix="/api/incidents", tags=["Incidents"])
Severity = Literal["low", "medium", "high", "critical"]
Status = Literal["open", "investigating", "resolved"]


class CreateIncident(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    asset: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    severity: Severity


class ChangeIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")
    severity: Severity | None = None
    status: Literal["investigating"] | None = None


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Summary(Output):
    id: int
    title: str
    asset: str
    description: str
    severity: Severity
    status: Status
    scenario: str | None
    created_at: str


class History(Output):
    id: int
    at: str
    kind: str
    status: Status
    severity: Severity


class Detail(Summary):
    history: list[History]


class Observation(Output):
    id: str
    at: str


class Reading(Observation):
    name: str
    value: float
    unit: str


class Entry(Observation):
    level: str
    message: str


class Evidence(Output):
    id: int
    asset: str
    simulated: Literal[True] = True
    metrics: list[Reading]
    logs: list[Entry]


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[Session, Depends(get_session)]


def lookup(db: Session, incident_id: int) -> Incident:
    if not 0 < incident_id < 2**63 or (item := db.get(Incident, incident_id)) is None:
        raise HTTPException(404, "Incident not found")
    return item


@router.get("")
def list_incidents(db: Database, severity: Severity | None = None,
                   status: Status | None = None,
                   limit: int = Query(50, ge=1, le=100),
                   offset: int = Query(0, ge=0, le=2**31 - 1)) -> list[Summary]:
    query = select(Incident).order_by(Incident.created_at.desc(), Incident.id.desc())
    if severity:
        query = query.where(Incident.severity == severity)
    if status:
        query = query.where(Incident.status == status)
    return [Summary.model_validate(item) for item in db.scalars(query.limit(limit).offset(offset))]


@router.post("", status_code=201)
def create_incident(data: CreateIncident, db: Database) -> Detail:
    item = Incident(**data.model_dump(), status="open", created_at=timestamp())
    record(item, "created", item.created_at)
    db.add(item)
    db.flush()
    from .audit import add_audit
    add_audit(db, item.id, "incident_created", str(item.history[0].id), at=item.created_at)
    db.commit()
    return Detail.model_validate(item)


@router.get("/{incident_id}")
def get_incident(incident_id: int, db: Database) -> Detail:
    return Detail.model_validate(lookup(db, incident_id))


@router.patch("/{incident_id}")
def update_incident(incident_id: int, data: ChangeIncident, db: Database) -> Detail:
    """Change severity or start investigation. Repeated values have no effect."""
    item = lookup(db, incident_id)
    changes = data.model_dump(exclude_unset=True)
    if not changes or None in changes.values():
        raise HTTPException(422, "Supply a severity or investigating status")
    if item.status == "resolved" and changes.get("status") == "investigating":
        raise HTTPException(409, "Resolved incidents can only reopen after failed recovery verification")
    if any(getattr(item, key) != value for key, value in changes.items()):
        for key, value in changes.items():
            setattr(item, key, value)
        record(item, "updated", timestamp())
        db.flush()
        from .audit import add_audit
        add_audit(db, item.id, "incident_updated", str(item.history[-1].id),
                  at=item.history[-1].at, metadata={"status": item.status, "severity": item.severity})
        db.commit()
    return Detail.model_validate(item)


@router.get("/{incident_id}/evidence")
def evidence(incident_id: int, db: Database) -> Evidence:
    return Evidence.model_validate(lookup(db, incident_id))
