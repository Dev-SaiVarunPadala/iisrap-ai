"""Append-only lifecycle references and read-only incident reporting."""
import json
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ForeignKey, Index, event, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from .database import Base, Event, Incident, timestamp
from .incidents import Database, Detail, lookup

router = APIRouter(prefix="/api/incidents/{incident_id}", tags=["Audit"])
Kind = Literal["incident_created", "incident_updated", "investigation_generated",
               "proposal_created", "approved", "rejected", "execution_succeeded",
               "execution_failed", "recovery_recovered", "recovery_not_recovered",
               "recovery_insufficient_evidence", "resolved", "reopened"]


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_incident_at", "incident_id", "at", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))
    at: Mapped[str]
    kind: Mapped[str]
    event_key: Mapped[str] = mapped_column(unique=True)
    actor_type: Mapped[str]
    source_id: Mapped[str]
    incident_event_id: Mapped[int | None] = mapped_column(ForeignKey("incident_events.id"))
    investigation_id: Mapped[str | None] = mapped_column(ForeignKey("investigation_snapshots.id"))
    proposal_id: Mapped[str | None] = mapped_column(ForeignKey("remediation_proposals.id"))
    decision_id: Mapped[str | None] = mapped_column(ForeignKey("remediation_decisions.id"))
    execution_id: Mapped[str | None] = mapped_column(ForeignKey("remediation_executions.id"))
    verification_id: Mapped[str | None] = mapped_column(ForeignKey("recovery_verifications.id"))
    metadata_json: Mapped[str]


@event.listens_for(AuditEvent, "before_update")
@event.listens_for(AuditEvent, "before_delete")
def reject_audit_mutation(_mapper, _connection, _target) -> None:
    raise ValueError("Audit events are append-only")


class AuditOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    incident_id: int
    at: str
    kind: Kind
    actor_type: Literal["system", "demo_attribution"]
    source_id: str
    metadata: dict[str, str]
    investigation_id: str | None = None
    proposal_id: str | None = None
    decision_id: str | None = None
    execution_id: str | None = None
    verification_id: str | None = None


class IncidentReport(BaseModel):
    incident: Detail
    simulated: Literal[True] = True
    timeline: list[AuditOutput]
    investigations: list[dict]
    proposals: list[dict]


def add_audit(db: Session, incident_id: int, kind: Kind, source_id: str, *,
              at: str | None = None, actor_type: str = "system",
              metadata: dict[str, str] | None = None) -> None:
    """Caller adds source and event before the same commit."""
    details = metadata or {}
    if any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 160
           for k, v in details.items()) or len(details) > 8:
        raise ValueError("Invalid audit metadata")
    from .investigation.api import Snapshot
    from .remediation import DecisionRecord, Execution, Proposal, Verification
    db.flush()
    column = ("incident_event_id" if kind in {"incident_created", "incident_updated", "resolved", "reopened"}
              else "investigation_id" if kind == "investigation_generated"
              else "proposal_id" if kind == "proposal_created"
              else "decision_id" if kind in {"approved", "rejected"}
              else "execution_id" if kind.startswith("execution_") else "verification_id")
    model = {"incident_event_id": Event, "investigation_id": Snapshot, "proposal_id": Proposal,
             "decision_id": DecisionRecord, "execution_id": Execution, "verification_id": Verification}[column]
    identifier = int(source_id) if column == "incident_event_id" else source_id
    source = db.get(model, identifier)
    owner = source.incident_id if column in {"incident_event_id", "investigation_id", "proposal_id",
                                             "execution_id", "verification_id"} else db.get(
        Proposal, source.proposal_id).incident_id if source is not None else None
    if source is None or owner != incident_id:
        raise ValueError("Audit source does not belong to incident")
    db.add(AuditEvent(incident_id=incident_id, at=at or timestamp(), kind=kind,
                      event_key=f"{kind}:{source_id}", source_id=source_id,
                      actor_type=actor_type, metadata_json=json.dumps(details, sort_keys=True),
                      **{column: identifier}))


def output(row: AuditEvent) -> AuditOutput:
    return AuditOutput(id=row.id, incident_id=row.incident_id, at=row.at,
                       kind=row.kind, actor_type=row.actor_type,
                       source_id=row.source_id, metadata=json.loads(row.metadata_json),
                       investigation_id=row.investigation_id, proposal_id=row.proposal_id,
                       decision_id=row.decision_id, execution_id=row.execution_id,
                       verification_id=row.verification_id)


@router.get("/audit", response_model=list[AuditOutput])
def audit(incident_id: int, db: Database, limit: int = Query(50, ge=1, le=100),
          offset: int = Query(0, ge=0)) -> list[AuditOutput]:
    lookup(db, incident_id)
    rows = db.scalars(select(AuditEvent).where(AuditEvent.incident_id == incident_id)
                      .order_by(AuditEvent.at, AuditEvent.id).limit(limit).offset(offset))
    return [output(row) for row in rows]


@router.get("/report", response_model=IncidentReport)
def report(incident_id: int, db: Database) -> IncidentReport:
    from .investigation.api import Report, Snapshot
    from .remediation import DecisionRecord, Execution, Proposal, Verification
    db.execute(text("BEGIN"))
    incident = lookup(db, incident_id)
    timeline = [output(row) for row in db.scalars(
        select(AuditEvent).where(AuditEvent.incident_id == incident_id)
        .order_by(AuditEvent.at, AuditEvent.id))]
    investigations = [Report.model_validate_json(row.payload).model_dump() for row in db.scalars(
        select(Snapshot).where(Snapshot.incident_id == incident_id).order_by(Snapshot.created_at, Snapshot.id))]
    proposals = []
    for row in db.scalars(select(Proposal).where(Proposal.incident_id == incident_id)
                          .order_by(Proposal.created_at, Proposal.id)):
        decision = db.scalar(select(DecisionRecord).where(DecisionRecord.proposal_id == row.id))
        execution = db.scalar(select(Execution).where(Execution.proposal_id == row.id))
        verification = db.scalar(select(Verification).where(Verification.proposal_id == row.id))
        proposals.append({
            "id": row.id, "investigation_id": row.investigation_id, "action": row.action,
            "target": row.target, "risk": row.risk, "expected_impact": row.expected_impact,
            "status": row.status, "created_at": row.created_at,
            "decision": None if decision is None else {
                "id": decision.id, "actor": decision.actor, "actor_type": "demo_attribution",
                "decision": decision.decision, "decided_at": decision.decided_at},
            "execution": None if execution is None else {
                "id": execution.id, "outcome": execution.outcome,
                "completed_at": execution.completed_at},
            "verification": None if verification is None else {
                "id": verification.id, "status": verification.status, "summary": verification.summary,
                "evidence_ids": verification.evidence_ids.splitlines()},
        })
    return IncidentReport(incident=Detail.model_validate(incident), timeline=timeline,
                          investigations=investigations, proposals=proposals)


def backfill_existing(db: Session) -> None:
    """Index historical source rows once; preserve their original timestamps and data."""
    from sqlalchemy.dialects.sqlite import insert
    from .investigation.api import Snapshot
    from .remediation import DecisionRecord, Execution, Proposal, Verification

    rows = []
    for source in db.scalars(select(Event)):
        kind = {"created": "incident_created", "updated": "incident_updated"}.get(
            source.kind, source.kind)
        if kind not in {"incident_created", "incident_updated", "resolved", "reopened"}:
            continue
        rows.append((source.incident_id, source.at, kind, str(source.id), "system",
                     "incident_event_id", source.id, {}))
    for source in db.scalars(select(Snapshot)):
        rows.append((source.incident_id, source.created_at, "investigation_generated",
                     source.id, "system", "investigation_id", source.id, {}))
    proposals = {source.id: source for source in db.scalars(select(Proposal))}
    for source in proposals.values():
        rows.append((source.incident_id, source.created_at, "proposal_created",
                     source.id, "system", "proposal_id", source.id, {"action": source.action}))
    for source in db.scalars(select(DecisionRecord)):
        proposal = proposals.get(source.proposal_id)
        if proposal:
            rows.append((proposal.incident_id, source.decided_at, source.decision,
                         source.id, "demo_attribution", "decision_id", source.id, {}))
    for source in db.scalars(select(Execution)):
        if source.proposal_id in proposals:
            rows.append((source.incident_id, source.completed_at, "execution_" + source.outcome,
                         source.id, "system", "execution_id", source.id, {}))
    for source in db.scalars(select(Verification)):
        if source.proposal_id in proposals:
            rows.append((source.incident_id, source.checked_at, "recovery_" + source.status,
                         source.id, "system", "verification_id", source.id, {}))
    for incident_id, at, kind, source_id, actor, column, identifier, metadata in rows:
        db.execute(insert(AuditEvent).values(
            incident_id=incident_id, at=at, kind=kind, event_key=f"{kind}:{source_id}",
            actor_type=actor, source_id=source_id, metadata_json=json.dumps(metadata),
            **{column: identifier}).on_conflict_do_nothing(index_elements=["event_key"]))
