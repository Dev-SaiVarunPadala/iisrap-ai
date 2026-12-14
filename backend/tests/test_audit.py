import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.audit import AuditEvent, add_audit
from app.main import create_app


@asynccontextmanager
async def running(path):
    app = create_app(path)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, app.state.engine


def test_complete_audit_and_report(tmp_path):
    async def exercise():
        async with running(tmp_path / "audit.sqlite3") as (api, engine):
            route = "/api/incidents/2"
            created = await api.post("/api/incidents", json={
                "title": "New incident", "asset": "other-01", "severity": "medium"})
            assert created.status_code == 201
            assert [e["kind"] for e in (await api.get(
                f"/api/incidents/{created.json()['id']}/audit")).json()] == ["incident_created"]
            await api.patch(route, json={"status": "investigating"})
            investigation = (await api.post(route + "/investigations")).json()
            assert (await api.post(route + "/investigations")).json() == investigation
            proposal = (await api.post(route + "/remediations")).json()
            assert (await api.post(route + "/remediations")).status_code == 200
            decision = (await api.post(f"{route}/remediations/{proposal['id']}/decision",
                                       json={"actor": "demo operator", "decision": "approved"})).json()
            execution = (await api.post(f"{route}/remediations/{proposal['id']}/execute",
                                        json={})).json()
            verification = (await api.post(f"{route}/remediations/{proposal['id']}/verify")).json()
            timeline = (await api.get(route + "/audit")).json()
            kinds = [e["kind"] for e in timeline]
            assert kinds == ["incident_created", "incident_updated", "investigation_generated", "proposal_created",
                             "approved", "execution_succeeded", "recovery_recovered", "resolved"]
            assert timeline == sorted(timeline, key=lambda e: (e["at"], e["id"]))
            assert [e["kind"] for e in (await api.get(route + "/audit?limit=2&offset=2")).json()] == kinds[2:4]
            assert timeline[4]["actor_type"] == "demo_attribution"
            assert timeline[4]["decision_id"] and timeline[4]["source_id"] == timeline[4]["decision_id"]
            report = (await api.get(route + "/report")).json()
            assert report["simulated"] and report["incident"]["status"] == "resolved"
            assert report["timeline"] == timeline
            assert report["investigations"][0]["investigation_id"] == investigation["investigation_id"]
            assert report["proposals"][0]["decision"]["actor_type"] == "demo_attribution"
            assert report["proposals"][0]["execution"]["id"] == execution["id"]
            assert report["proposals"][0]["verification"]["id"] == verification["id"]
            assert (await api.get("/api/incidents/999/audit")).status_code == 404
            with Session(engine) as db:
                assert db.scalar(text("PRAGMA integrity_check")) == "ok"
                assert db.execute(text("PRAGMA foreign_key_check")).all() == []
                assert db.scalar(select(func.count()).select_from(AuditEvent)
                                 .where(AuditEvent.incident_id == 2)) == 8
                with pytest.raises(ValueError, match="belong"):
                    add_audit(db, 1, "proposal_created", proposal["id"])
                db.rollback()
                old = db.scalars(select(AuditEvent).where(AuditEvent.incident_id == 2)).first()
                old.kind = "rejected"
                with pytest.raises(ValueError, match="append-only"):
                    db.flush()
    asyncio.run(exercise())


def test_failed_action_and_audit_insert_rollback(tmp_path):
    async def exercise():
        async with running(tmp_path / "failed.sqlite3") as (api, engine):
            route = "/api/incidents/1"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo", "decision": "approved"})
            await api.post(f"{route}/remediations/{proposal['id']}/execute",
                           json={"simulate_failure": True})
            result = (await api.post(f"{route}/remediations/{proposal['id']}/verify")).json()
            assert result["status"] == "not_recovered"
            assert (await api.get(route + "/report")).json()["incident"]["status"] == "open"
            kinds = [e["kind"] for e in (await api.get(route + "/audit")).json()]
            assert "execution_failed" in kinds and "recovery_not_recovered" in kinds
            assert "resolved" not in kinds
            with Session(engine) as db:
                db.execute(text("CREATE TRIGGER reject_audit BEFORE INSERT ON audit_events "
                                "BEGIN SELECT RAISE(ABORT, 'audit insert failed'); END"))
                db.commit()
            before = (await api.get(route)).json()
            response = await api.patch(route, json={"severity": "critical"})
            assert response.status_code == 503
            assert (await api.get(route)).json() == before
    asyncio.run(exercise())


def test_existing_database_backfill_is_idempotent(tmp_path):
    from app.database import Base, Event, Incident, Log, Metric, open_database
    from app.investigation.api import Snapshot
    from app.remediation import DecisionRecord, Execution, Proposal
    path = tmp_path / "old.sqlite3"
    engine = open_database(path)
    Base.metadata.create_all(engine, tables=[
        Incident.__table__, Event.__table__, Metric.__table__, Log.__table__,
        Snapshot.__table__, Proposal.__table__, DecisionRecord.__table__, Execution.__table__])
    with Session(engine) as db:
        db.add(Incident(id=9, title="Historical", asset="legacy", description="",
                        severity="low", status="open", created_at="2026-12-01T00:00:00Z",
                        version=1))
        db.add(Event(incident_id=9, at="2026-12-01T00:00:00Z",
                     kind="created", status="open", severity="low"))
        db.commit()
    engine.dispose()

    async def exercise():
        for _ in range(2):
            async with running(path) as (api, engine):
                response = await api.get("/api/incidents/9/audit")
                assert response.status_code == 200
                assert [row["kind"] for row in response.json()] == ["incident_created"]
                assert (await api.get("/api/incidents/9")).json()["title"] == "Historical"
                with Session(engine) as db:
                    assert db.scalar(text("PRAGMA integrity_check")) == "ok"
                    assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    asyncio.run(exercise())


def test_duplicate_audit_event_rolls_back_without_changing_history(tmp_path):
    from sqlalchemy.exc import IntegrityError

    async def exercise():
        async with running(tmp_path / "duplicate.sqlite3") as (api, engine):
            before = (await api.get("/api/incidents/1/audit")).json()
            created = next(row for row in before if row["kind"] == "incident_created")
            with Session(engine) as db:
                add_audit(db, 1, "incident_created", created["source_id"])
                with pytest.raises(IntegrityError):
                    db.commit()
                db.rollback()
            assert (await api.get("/api/incidents/1/audit")).json() == before
    asyncio.run(exercise())


def test_failed_recovery_reopens_a_previously_resolved_incident(tmp_path):
    async def exercise():
        async with running(tmp_path / "reopen.sqlite3") as (api, engine):
            route = "/api/incidents/1"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo", "decision": "approved"})
            await api.post(f"{route}/remediations/{proposal['id']}/execute",
                           json={"simulate_failure": True})
            from app.database import Incident
            with Session(engine) as db:
                db.get(Incident, 1).status = "resolved"
                db.commit()
            result = (await api.post(f"{route}/remediations/{proposal['id']}/verify")).json()
            assert result["status"] == "not_recovered"
            assert (await api.get(route)).json()["status"] == "open"
            assert [row["kind"] for row in (await api.get(route + "/audit")).json()][-2:] == [
                "recovery_not_recovered", "reopened"]
    asyncio.run(exercise())
