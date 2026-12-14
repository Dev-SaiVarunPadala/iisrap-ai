"""Generate and retrieve repeatable investigation snapshots."""
import asyncio
import logging
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import ForeignKey, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base, timestamp
from ..incidents import Database, Evidence, lookup
from .provider import Contract, DeterministicProvider, Findings
from .reliability import Trace, run

router = APIRouter(prefix="/api/incidents/{incident_id}/investigations", tags=["Investigation"])
provider = DeterministicProvider()


class Snapshot(Base):
    __tablename__ = "investigation_snapshots"
    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    created_at: Mapped[str]
    payload: Mapped[str]


class Report(Contract):
    investigation_id: str
    incident_id: int
    asset: str
    simulated: Literal[True] = True
    provider: str
    ruleset_version: str
    created_at: str
    findings: Findings
    trace: Trace | None = None


@router.post("")
def investigate(incident_id: int, db: Database) -> Report:
    """Generate an offline report. Identical evidence and rules reuse the original report."""
    evidence = Evidence.model_validate(lookup(db, incident_id))
    fingerprint = sha256(
        f"{provider.name}/{provider.version}\n{evidence.model_dump_json()}".encode()
    ).hexdigest()
    existing = db.get(Snapshot, fingerprint)
    if existing:
        return Report.model_validate_json(existing.payload)
    try:
        findings, trace = asyncio.run(run(evidence))
    except ValueError as exc:
        logging.getLogger("uvicorn.error").error(
            '{"event":"investigation_validation_failed","incident_id":%d}', incident_id)
        raise HTTPException(500, "Investigation could not be validated") from exc
    report = Report(investigation_id=fingerprint, incident_id=incident_id, asset=evidence.asset,
                    provider=provider.name, ruleset_version=provider.version,
                    created_at=timestamp(), findings=findings, trace=trace)
    db.execute(insert(Snapshot).values(id=fingerprint, incident_id=incident_id,
               created_at=report.created_at, payload=report.model_dump_json())
               .on_conflict_do_nothing(index_elements=["id"]))
    from ..audit import add_audit
    add_audit(db, incident_id, "investigation_generated", fingerprint, at=report.created_at,
              metadata={"evidence_count": str(len(findings.facts))})
    db.commit()
    return Report.model_validate_json(db.get_one(Snapshot, fingerprint).payload)


@router.get("/latest")
def latest(incident_id: int, db: Database) -> Report:
    lookup(db, incident_id)
    snapshot = db.scalar(select(Snapshot).where(Snapshot.incident_id == incident_id)
                         .order_by(Snapshot.created_at.desc(), Snapshot.id.desc()).limit(1))
    if snapshot is None:
        raise HTTPException(404, "No saved investigation for this incident")
    return Report.model_validate_json(snapshot.payload)
