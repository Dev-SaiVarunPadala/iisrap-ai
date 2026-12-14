import asyncio

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.audit import AuditEvent
from app.dashboard import outcomes
from app.database import Event, Incident, Log, Metric
from app.main import create_app


def test_overview(tmp_path):
    async def run():
        app = create_app(tmp_path / "dashboard.db")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            response = await api.get("/api/dashboard")
            assert response.headers["cache-control"] == "no-store"
            data = response.json()
            assert data["total"] == data["open"] == 3
            assert data["critical"] == 2 and data["resolved"] == 0
            assert data["severity"] == {"critical": 2, "high": 1, "medium": 0, "low": 0}
            assert data["success_percent"] is data["mttr_minutes"] is None
            assert len(data["assets"]) == 3 and data["simulated"]
            assert all(len(a["samples"]) == 12 for a in data["assets"])
            await api.patch("/api/incidents/1", json={"status": "investigating", "severity": "low"})
            data = (await api.get("/api/dashboard")).json()
            assert data["open"] == 3 and data["severity"]["low"] == 1
            assert data["activity"][0]["kind"] == "updated"
            with Session(app.state.engine) as db, db.begin():
                for model in (AuditEvent, Event, Metric, Log, Incident):
                    db.execute(delete(model))
            empty = (await api.get("/api/dashboard")).json()
            assert empty["total"] == 0 and empty["assets"] == empty["activity"] == []

    asyncio.run(run())


def test_outcomes_exclude_reopened_cases_from_mttr():
    start = "2026-12-08T08:00:00Z"
    items = [Incident(id=1, created_at=start, status="resolved"),
             Incident(id=2, created_at=start, status="open")]
    events = [Event(kind="recovery_failed"), Event(kind="recovery_passed"),
              Event(kind="resolved", incident_id=1, at="2026-12-08T08:30:00Z", status="resolved"),
              Event(kind="resolved", incident_id=2, at="2026-12-08T08:10:00Z", status="resolved")]
    assert outcomes(events, items) == (50, 30)
