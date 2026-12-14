"""Action allowlisting, proposals, and human decisions. No infrastructure commands run here."""
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, select, update
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, Incident, Log, Metric, record, timestamp
from .incidents import Database, lookup
from .investigation.api import Snapshot, Report

router = APIRouter(prefix="/api/incidents/{incident_id}/remediations", tags=["Remediation"])
Action = Literal["RESTART_PROCESS", "CLEANUP_LOGS", "RESTART_SERVICE"]
Decision = Literal["approved", "rejected"]

POLICY: dict[str, tuple[str, str]] = {
    "RESTART_PROCESS": ("medium", "Restart the simulated orders worker. Worker CPU should fall if retries stop."),
    "CLEANUP_LOGS": ("low", "Remove the simulated oversized gateway debug log. Disk usage should fall."),
    "RESTART_SERVICE": ("medium", "Restart the simulated catalog API process. The service probe should recover."),
}


class Proposal(Base):
    __tablename__ = "remediation_proposals"
    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigation_snapshots.id"))
    incident_version: Mapped[int]
    action: Mapped[str]
    target: Mapped[str]
    risk: Mapped[str]
    expected_impact: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[str]
    consumed_at: Mapped[str | None] = mapped_column(default=None)


class DecisionRecord(Base):
    __tablename__ = "remediation_decisions"
    id: Mapped[str] = mapped_column(primary_key=True)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("remediation_proposals.id"), unique=True)
    actor: Mapped[str]
    decision: Mapped[str]
    decided_at: Mapped[str]


class Execution(Base):
    __tablename__ = "remediation_executions"
    id: Mapped[str] = mapped_column(primary_key=True)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("remediation_proposals.id"), unique=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    action: Mapped[str]
    outcome: Mapped[str]
    started_at: Mapped[str]
    completed_at: Mapped[str]
    detail: Mapped[str]


class ExecutionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    simulate_failure: bool = False


class ExecutionOutput(BaseModel):
    id: str
    proposal_id: str
    incident_id: int
    action: Action
    outcome: Literal["succeeded", "failed"]
    started_at: str
    completed_at: str
    detail: str


class DecisionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    actor: str = Field(min_length=1, max_length=120)
    decision: Decision


class ProposalOutput(BaseModel):
    id: str
    incident_id: int
    investigation_id: str
    incident_version: int
    action: Action
    target: str
    risk: Literal["low", "medium"]
    expected_impact: str
    status: Literal["pending", "approved", "rejected"]
    created_at: str


class DecisionOutput(BaseModel):
    proposal: ProposalOutput
    actor: str
    decision: Decision
    decided_at: str


def latest_report(db, incident_id: int) -> Report:
    snapshot = db.scalar(select(Snapshot).where(Snapshot.incident_id == incident_id)
                         .order_by(Snapshot.created_at.desc(), Snapshot.id.desc()).limit(1))
    if snapshot is None:
        raise HTTPException(409, "Run a validated investigation before proposing remediation")
    return Report.model_validate_json(snapshot.payload)


@router.post("", response_model=ProposalOutput, status_code=201)
def propose(incident_id: int, response: Response, db: Database) -> ProposalOutput:
    incident = lookup(db, incident_id)
    report = latest_report(db, incident_id)
    action = report.findings.recommended_action
    if (incident.status not in {"open", "investigating"} or action not in POLICY
            or report.incident_id != incident_id or report.asset != incident.asset):
        raise HTTPException(409, "Current incident has no eligible remediation")
    existing = db.scalar(select(Proposal).where(
        Proposal.incident_id == incident_id,
        Proposal.investigation_id == report.investigation_id,
        Proposal.incident_version == incident.version,
    ))
    if existing:
        response.status_code = 200
        return ProposalOutput.model_validate(existing, from_attributes=True)
    risk, impact = POLICY[action]
    proposal = Proposal(id=str(uuid4()), incident_id=incident_id,
                        investigation_id=report.investigation_id,
                        incident_version=incident.version, action=action,
                        target=incident.asset, risk=risk, expected_impact=impact,
                        status="pending", created_at=timestamp())
    db.add(proposal)
    from .audit import add_audit
    add_audit(db, incident_id, "proposal_created", proposal.id, at=proposal.created_at,
              metadata={"action": proposal.action, "target": proposal.target})
    db.commit()
    db.refresh(proposal)
    return ProposalOutput.model_validate(proposal, from_attributes=True)


@router.get("/latest", response_model=ProposalOutput)
def latest(incident_id: int, db: Database) -> ProposalOutput:
    lookup(db, incident_id)
    proposal = db.scalar(select(Proposal).where(Proposal.incident_id == incident_id)
                          .order_by(Proposal.created_at.desc(), Proposal.id.desc()).limit(1))
    if proposal is None:
        raise HTTPException(404, "No remediation proposal")
    if proposal.status == "pending":
        _validate_pending(db, proposal)
    return ProposalOutput.model_validate(proposal, from_attributes=True)


@router.get("/{proposal_id}/execution", response_model=ExecutionOutput)
def latest_execution(incident_id: int, proposal_id: str, db: Database) -> ExecutionOutput:
    lookup(db, incident_id)
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.incident_id != incident_id:
        raise HTTPException(404, "Proposal not found")
    execution = db.scalar(select(Execution).where(Execution.proposal_id == proposal_id))
    if execution is None:
        raise HTTPException(404, "No execution recorded")
    return ExecutionOutput.model_validate(execution, from_attributes=True)


def _validate_pending(db, proposal: Proposal) -> None:
    incident = lookup(db, proposal.incident_id)
    if incident.version != proposal.incident_version or incident.asset != proposal.target:
        raise HTTPException(409, "Proposal is stale because the incident changed")
    report = db.get(Snapshot, proposal.investigation_id)
    if report is None or report.incident_id != incident.id:
        raise HTTPException(409, "Proposal investigation is unavailable")


@router.post("/{proposal_id}/decision", response_model=DecisionOutput)
def decide(incident_id: int, proposal_id: str, data: DecisionInput, db: Database) -> DecisionOutput:
    incident = lookup(db, incident_id)
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.incident_id != incident.id:
        raise HTTPException(404, "Proposal not found")
    if proposal.status != "pending":
        raise HTTPException(409, "Proposal already has a decision")
    _validate_pending(db, proposal)
    if incident.status not in {"open", "investigating"}:
        raise HTTPException(409, "Incident is no longer active")
    decided_at = timestamp()
    proposal.status = data.decision
    decision = DecisionRecord(id=str(uuid4()), proposal_id=proposal.id, actor=data.actor,
                              decision=data.decision, decided_at=decided_at)
    db.add(decision)
    from .audit import add_audit
    add_audit(db, incident_id, data.decision, decision.id, at=decided_at,
              actor_type="demo_attribution", metadata={"proposal_id": proposal.id})
    db.commit()
    db.refresh(proposal)
    return DecisionOutput(proposal=ProposalOutput.model_validate(proposal, from_attributes=True),
                          actor=data.actor, decision=data.decision, decided_at=decided_at)


class ExecutionObservation(Base):
    __tablename__ = "execution_observations"
    metric_id: Mapped[str] = mapped_column(ForeignKey("metrics.id"), primary_key=True)
    execution_id: Mapped[str] = mapped_column(ForeignKey("remediation_executions.id"), index=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))


def apply_simulation(db, execution: Execution, proposal: Proposal, incident: Incident) -> None:
    """Persist observations after completion, bound to this execution and incident."""
    sample_at = datetime.fromisoformat(execution.completed_at.replace("Z", "+00:00")) + timedelta(microseconds=1)
    sample_time = sample_at.isoformat(timespec="microseconds").replace("+00:00", "Z")
    values = {
        "RESTART_PROCESS": [("cpu", 32, "%"), ("orders_worker_cpu", 12, "% of host")],
        "CLEANUP_LOGS": [("disk", 64, "%")],
        "RESTART_SERVICE": [("service_up", 1, "boolean"), ("catalog_api_processes", 1, "count")],
    }[proposal.action]
    for name, value, unit in values:
        metric_id = f"simulation-{execution.id}-{name}"
        db.add(Metric(id=metric_id, incident_id=incident.id, at=sample_time,
                      name=name, value=value, unit=unit))
        db.add(ExecutionObservation(metric_id=metric_id, execution_id=execution.id,
                                    incident_id=incident.id))
    db.add(Log(id=f"simulation-{execution.id}-action", incident_id=incident.id,
               at=sample_time, level="INFO",
               message=f"Simulated {proposal.action} completed for {proposal.target}."))


@router.post("/{proposal_id}/execute", response_model=ExecutionOutput)
def execute(incident_id: int, proposal_id: str, db: Database, data: ExecutionInput = ExecutionInput()) -> ExecutionOutput:
    lookup(db, incident_id)
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.incident_id != incident_id:
        raise HTTPException(404, "Proposal not found")
    if proposal.status != "approved":
        raise HTTPException(409, "Only approved proposals can be executed")
    if proposal.consumed_at is not None:
        raise HTTPException(409, "Approval has already been consumed")
    incident = lookup(db, incident_id)
    if incident.version != proposal.incident_version or incident.asset != proposal.target:
        raise HTTPException(409, "Approved proposal is stale")
    decision = db.scalar(select(DecisionRecord).where(
        DecisionRecord.proposal_id == proposal_id, DecisionRecord.decision == "approved"))
    if decision is None:
        raise HTTPException(409, "Approval record is unavailable")
    claim = db.execute(
        update(Proposal).where(Proposal.id == proposal_id, Proposal.status == "approved",
                               Proposal.consumed_at.is_(None))
        .values(consumed_at=timestamp())
    )
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Approval has already been consumed")
    started = timestamp()
    outcome = "failed" if data.simulate_failure else "succeeded"
    detail = ("The predefined simulated action reported a controlled failure." if data.simulate_failure
              else "Simulated action completed. Recovery must be verified separately.")
    ended = timestamp()
    execution = Execution(id=str(uuid4()), proposal_id=proposal_id, incident_id=incident_id,
                          action=proposal.action, outcome=outcome, started_at=started,
                          completed_at=ended, detail=detail)
    db.add(execution)
    from .audit import add_audit
    add_audit(db, incident_id, "execution_" + outcome, execution.id, at=ended,
              metadata={"proposal_id": proposal.id})
    if not data.simulate_failure:
        apply_simulation(db, execution, proposal, incident)
    db.commit()
    return ExecutionOutput.model_validate(execution, from_attributes=True)


class Verification(Base):
    __tablename__ = "recovery_verifications"
    id: Mapped[str] = mapped_column(primary_key=True)
    execution_id: Mapped[str] = mapped_column(ForeignKey("remediation_executions.id"), unique=True)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("remediation_proposals.id"))
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    status: Mapped[str]
    checked_at: Mapped[str]
    evidence_ids: Mapped[str]
    summary: Mapped[str]


class VerificationOutput(BaseModel):
    id: str
    execution_id: str
    proposal_id: str
    incident_id: int
    status: Literal["recovered", "not_recovered", "insufficient_evidence"]
    checked_at: str
    evidence_ids: list[str]
    summary: str


THRESHOLDS = {"cpu": 80.0, "disk": 85.0}


def check_recovery(db, execution: Execution, proposal: Proposal, incident: Incident) -> Verification:
    existing = db.scalar(select(Verification).where(Verification.execution_id == execution.id))
    if existing:
        return existing

    # Only observations explicitly linked to this execution may establish recovery.
    signals = list(db.scalars(
        select(Metric).join(ExecutionObservation, ExecutionObservation.metric_id == Metric.id)
        .where(ExecutionObservation.execution_id == execution.id,
               ExecutionObservation.incident_id == incident.id,
               Metric.incident_id == incident.id)
        .order_by(Metric.at, Metric.id)
    ))
    required = {
        "RESTART_PROCESS": {"cpu": ("%", lambda v: 0 <= v < 80),
                            "orders_worker_cpu": ("% of host", lambda v: 0 <= v < 50)},
        "CLEANUP_LOGS": {"disk": ("%", lambda v: 0 <= v < 85)},
        "RESTART_SERVICE": {"service_up": ("boolean", lambda v: v == 1),
                            "catalog_api_processes": ("count", lambda v: v >= 1)},
    }[proposal.action]
    relevant = [m for m in signals if m.name in required]
    ids = [m.id for m in relevant]
    checked_at = timestamp()
    failures = []
    missing = []
    for name, (unit, predicate) in required.items():
        readings = [m for m in relevant if m.name == name and m.unit == unit
                    and execution.completed_at < m.at <= checked_at]
        if not readings:
            missing.append(name)
        elif any(not predicate(m.value) for m in readings):
            failures.append(name)
    if execution.outcome != "succeeded":
        status = "not_recovered"
        summary = "The simulated action failed; recovery is not confirmed."
    elif failures:
        status = "not_recovered"
        summary = "Recovery condition failed or readings conflict: " + ", ".join(failures)
    elif missing:
        status = "insufficient_evidence"
        summary = "Missing current post-execution evidence: " + ", ".join(missing)
    else:
        status = "recovered"
        summary = "All required post-execution measurements meet recovery conditions."

    verification = Verification(
        id=str(uuid4()), execution_id=execution.id, proposal_id=proposal.id,
        incident_id=incident.id, status=status, checked_at=checked_at,
        evidence_ids="\n".join(ids), summary=summary,
    )
    db.add(verification)
    from .audit import add_audit
    add_audit(db, incident.id, "recovery_" + status, verification.id, at=checked_at,
              metadata={"execution_id": execution.id})
    if status == "recovered" and incident.status != "resolved":
        incident.status = "resolved"
        at = timestamp()
        record(incident, "resolved", at)
        db.flush()
        add_audit(db, incident.id, "resolved", str(incident.history[-1].id), at=at)
    elif status != "recovered" and incident.status == "resolved":
        incident.status = "open"
        at = timestamp()
        record(incident, "reopened", at)
        db.flush()
        add_audit(db, incident.id, "reopened", str(incident.history[-1].id), at=at)
    db.commit()
    db.refresh(verification)
    return verification


@router.post("/{proposal_id}/verify", response_model=VerificationOutput)
def verify_recovery(incident_id: int, proposal_id: str, db: Database) -> VerificationOutput:
    lookup(db, incident_id)
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.incident_id != incident_id:
        raise HTTPException(404, "Proposal not found")
    execution = db.scalar(select(Execution).where(Execution.proposal_id == proposal_id))
    if execution is None or execution.incident_id != incident_id:
        raise HTTPException(409, "No execution exists for this incident proposal")
    result = check_recovery(db, execution, proposal, lookup(db, incident_id))
    return VerificationOutput(
        id=result.id, execution_id=result.execution_id, proposal_id=result.proposal_id,
        incident_id=result.incident_id, status=result.status, checked_at=result.checked_at,
        evidence_ids=result.evidence_ids.splitlines() if result.evidence_ids else [],
        summary=result.summary,
    )


@router.get("/{proposal_id}/verification", response_model=VerificationOutput)
def latest_verification(incident_id: int, proposal_id: str, db: Database) -> VerificationOutput:
    lookup(db, incident_id)
    result = db.scalar(select(Verification).where(
        Verification.proposal_id == proposal_id, Verification.incident_id == incident_id
    ))
    if result is None:
        raise HTTPException(404, "No recovery verification exists")
    return VerificationOutput(
        id=result.id, execution_id=result.execution_id, proposal_id=result.proposal_id,
        incident_id=result.incident_id, status=result.status, checked_at=result.checked_at,
        evidence_ids=result.evidence_ids.splitlines() if result.evidence_ids else [],
        summary=result.summary,
    )
