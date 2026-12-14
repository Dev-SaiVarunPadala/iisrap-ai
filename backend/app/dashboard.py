"""Read-only overview across all incident pages."""
from datetime import datetime
from statistics import mean

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import select, text

from .database import Event, Incident, Metric
from .incidents import Database, Reading
from .remediation import Verification

router = APIRouter(tags=["Dashboard"])


class Activity(BaseModel):
    incident_id: int
    title: str
    asset: str
    severity: str
    kind: str
    status: str
    at: str


class Asset(BaseModel):
    name: str
    samples: list[Reading]


class Overview(BaseModel):
    total: int
    open: int
    critical: int
    resolved: int
    severity: dict[str, int]
    success_percent: float | None
    mttr_minutes: float | None
    activity: list[Activity]
    assets: list[Asset]
    simulated: bool = True


def outcomes(events: list[Event], incidents: list[Incident],
             verifications: list[Verification] | None = None) -> tuple[float | None, float | None]:
    """Count verified outcomes only. Use the latest resolution for each closed case."""
    if verifications is None:
        checks = [e for e in events if e.kind in {"recovery_passed", "recovery_failed"}]
        rate = 100 * sum(e.kind == "recovery_passed" for e in checks) / len(checks) if checks else None
    else:
        checks = [v for v in verifications if v.status in {"recovered", "not_recovered"}]
        rate = 100 * sum(v.status == "recovered" for v in checks) / len(checks) if checks else None
    end = {e.incident_id: e.at for e in events if e.status == "resolved" and e.kind == "resolved"}
    durations = [
        (datetime.fromisoformat(end[i.id]) - datetime.fromisoformat(i.created_at)).total_seconds()
        for i in incidents if i.status == "resolved" and i.id in end
    ]
    return rate, mean(durations) / 60 if durations else None


@router.get("/api/dashboard")
def dashboard(db: Database, response: Response) -> Overview:
    """Return a consistent SQLite snapshot including simulated host measurements."""
    response.headers["Cache-Control"] = "no-store"
    db.execute(text("BEGIN"))
    items = list(db.scalars(select(Incident).order_by(Incident.id)))
    by_id = {i.id: i for i in items}
    events = list(db.scalars(select(Event).order_by(Event.at, Event.id)))
    severity = dict.fromkeys(("critical", "high", "medium", "low"), 0)
    for item in items:
        severity[item.severity] += 1
    activity = [
        Activity(incident_id=e.incident_id, title=by_id[e.incident_id].title,
                 asset=by_id[e.incident_id].asset, severity=e.severity,
                 kind=e.kind, status=e.status, at=e.at)
        for e in reversed(events[-10:])
    ]
    assets: dict[str, Asset] = {}
    query = select(Metric).where(
        Metric.name.in_(("cpu", "memory", "disk", "service_up"))
    ).order_by(Metric.at, Metric.incident_id, Metric.id)
    for sample in db.scalars(query):
        name = by_id[sample.incident_id].asset
        if name not in assets:
            assets[name] = Asset(name=name, samples=[])
        assets[name].samples.append(Reading.model_validate(sample))
    verifications = list(db.scalars(select(Verification).order_by(Verification.id)))
    success, mttr = outcomes(events, items, verifications)
    resolved = sum(i.status == "resolved" for i in items)
    return Overview(total=len(items), open=len(items) - resolved, critical=severity["critical"],
                    resolved=resolved, severity=severity, success_percent=success,
                    mttr_minutes=mttr, activity=activity, assets=list(assets.values()))
