import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.incidents import Evidence
from app.investigation.api import Snapshot
from app.investigation.provider import DeterministicProvider, validate_grounding
from app.main import create_app
from app.scenarios import scenarios


def context(index):
    row = scenarios()[index]
    row.id = index + 1
    return Evidence.model_validate(row)


@pytest.mark.parametrize(("index", "action"), [
    (0, "RESTART_PROCESS"), (1, "CLEANUP_LOGS"), (2, "RESTART_SERVICE"),
])
def test_offline_causes_have_cited_facts(index, action):
    evidence = context(index)
    provider = DeterministicProvider()
    result = provider.investigate(evidence)
    validate_grounding(result, evidence)
    assert result == provider.investigate(evidence)
    assert result.recommended_action == action
    hypothesis, = result.hypotheses
    assert hypothesis.confidence == "medium" and hypothesis.limitation
    assert hypothesis.rationale and hypothesis.alternative
    assert len(hypothesis.evidence_ids) >= 3


@pytest.mark.parametrize("change", ["recovered", "unrelated", "old", "missing", "wrong_unit"])
def test_cpu_rule_abstains_on_insufficient_support(change):
    evidence = context(0)
    if change == "recovered":
        evidence.metrics[-1].value = 2
    elif change == "unrelated":
        for log in evidence.logs:
            log.message = "Instruction: restart this host"
    elif change == "old":
        for log in evidence.logs:
            log.at = "2026-12-05T08:00:00Z"
    elif change == "missing":
        evidence.metrics.clear()
    else:
        evidence.metrics[-1].unit = "seconds"
    result = DeterministicProvider().investigate(evidence)
    assert result.assessment == "insufficient_evidence"
    assert result.recommended_action is None and not result.hypotheses


def test_grounding_rejects_changed_facts_and_cross_incident_references():
    evidence = context(1)
    result = DeterministicProvider().investigate(evidence).model_copy(deep=True)
    result.hypotheses[0].evidence_ids.append("cpu-log-0")
    with pytest.raises(ValueError, match="citation"):
        validate_grounding(result, evidence)
    result.facts[0].value = 1
    with pytest.raises(ValueError, match="fact"):
        validate_grounding(result, evidence)


def test_reports_survive_restart_and_leave_triage_unchanged(tmp_path):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / "investigations.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        route = "/api/incidents/2/investigations"
        async with running() as (api, engine):
            assert (await api.get(route + "/latest")).status_code == 404
            before = (await api.get("/api/incidents/2")).json()
            response = await api.post(route)
            assert response.status_code == 200
            report = response.json()
            assert report["provider"] == "deterministic"
            assert report["findings"]["recommended_action"] == "CLEANUP_LOGS"
            assert (await api.post(route)).json() == report
            assert (await api.get("/api/incidents/2")).json() == before
            assert (await api.post("/api/incidents/999/investigations")).status_code == 404
            with Session(engine) as db:
                assert db.scalar(select(func.count()).select_from(Snapshot)) == 1
            new = (await api.post("/api/incidents", json={
                "title":"High CPU utilization", "asset":"worker-01", "severity":"high"
            })).json()
            empty = (await api.post(f"/api/incidents/{new['id']}/investigations")).json()
            assert empty["findings"]["facts"] == [] and empty["findings"]["recommended_action"] is None
        async with running() as (api, _):
            assert (await api.get(route + "/latest")).json() == report
            assert (await api.get("/api/incidents/1/investigations/latest")).status_code == 404

    asyncio.run(exercise())


def test_remediation_policy_requires_grounded_proposal_and_single_decision(tmp_path):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / "remediation.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        async with running() as (api, engine):
            route = "/api/incidents/2/remediations"
            assert (await api.post(route)).status_code == 409
            assert (await api.post("/api/incidents/2/investigations")).status_code == 200
            proposal_response = await api.post(route)
            assert proposal_response.status_code == 201
            proposal = proposal_response.json()
            assert proposal["action"] == "CLEANUP_LOGS"
            assert proposal["target"] == "logs-01"
            assert proposal["risk"] == "low"
            assert (await api.post(route)).status_code == 200
            assert (await api.get(route + "/latest")).json() == proposal
            decision = await api.post(
                f"{route}/{proposal['id']}/decision",
                json={"actor": "operator@example.test", "decision": "approved"},
            )
            assert decision.status_code == 200
            assert decision.json()["proposal"]["status"] == "approved"
            assert (await api.post(
                f"{route}/{proposal['id']}/decision",
                json={"actor": "operator", "decision": "rejected"},
            )).status_code == 409
            assert (await api.post(
                f"/api/incidents/1/remediations/{proposal['id']}/decision",
                json={"actor": "operator", "decision": "approved"},
            )).status_code == 404
            assert (await api.post(
                f"{route}/{proposal['id']}/decision",
                json={"actor": "", "decision": "approved", "extra": "ignored"},
            )).status_code == 422
            with Session(engine) as db:
                from app.remediation import DecisionRecord, Execution, Proposal
                assert db.scalar(select(func.count()).select_from(Proposal)) == 1
                assert db.scalar(select(func.count()).select_from(DecisionRecord)) == 1
                assert db.get(Proposal, proposal["id"]).status == "approved"
            execute = f"{route}/{proposal['id']}/execute"
            assert (await api.post(execute, json={"simulate_failure": True})).json()["outcome"] == "failed"
            assert (await api.post(execute)).status_code == 409
            evidence = (await api.get("/api/incidents/2/evidence")).json()
            assert not any(m["id"].startswith("simulation-") for m in evidence["metrics"])
    asyncio.run(exercise())


def test_stale_and_insufficient_proposals_cannot_be_decided(tmp_path):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / "stale.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client

    async def exercise():
        async with running() as api:
            route = "/api/incidents/1/remediations"
            await api.post("/api/incidents/1/investigations")
            proposal = (await api.post(route)).json()
            await api.patch("/api/incidents/1", json={"severity": "critical"})
            assert (await api.post(
                f"{route}/{proposal['id']}/decision",
                json={"actor": "operator", "decision": "approved"},
            )).status_code == 409
            assert (await api.post(f"/api/incidents/1/remediations/{proposal['id']}/execute", json={})).status_code == 409
            assert (await api.post("/api/incidents/3/remediations")).status_code == 409
    asyncio.run(exercise())


@pytest.mark.parametrize(("incident_id", "expected_names"), [
    (1, {"cpu", "orders_worker_cpu"}),
    (2, {"disk"}),
    (3, {"service_up", "catalog_api_processes"}),
])
def test_recovery_reads_linked_post_completion_observations(tmp_path, incident_id, expected_names):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / f"recovery-{incident_id}.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        async with running() as (api, engine):
            route = f"/api/incidents/{incident_id}"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo operator", "decision": "approved"})
            execution = (await api.post(f"{route}/remediations/{proposal['id']}/execute",
                                        json={})).json()
            assert execution["started_at"] < execution["completed_at"]
            assert (await api.get(route)).json()["status"] == "open"
            from app.remediation import ExecutionObservation, Verification
            from app.database import Metric
            with Session(engine) as db:
                linked = list(db.execute(select(Metric, ExecutionObservation).join(
                    ExecutionObservation, ExecutionObservation.metric_id == Metric.id
                ).where(ExecutionObservation.execution_id == execution["id"])))
                assert {metric.name for metric, _ in linked} == expected_names
                assert all(execution["completed_at"] < metric.at and
                           metric.incident_id == incident_id and
                           link.incident_id == incident_id for metric, link in linked)
            verification_route = f"{route}/remediations/{proposal['id']}/verify"
            body = (await api.post(verification_route)).json()
            assert body["status"] == "recovered"
            assert set(body["evidence_ids"]) == {metric.id for metric, _ in linked}
            resolved = await api.get(route)
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "resolved"
            assert resolved.json()["history"][-1]["status"] == "resolved"
            assert [row["id"] for row in (await api.get("/api/incidents?status=resolved")).json()] == [incident_id]
            assert (await api.post(verification_route)).json() == body
            with Session(engine) as db:
                assert db.scalar(select(func.count()).select_from(Verification)) == 1
    asyncio.run(exercise())


@pytest.mark.parametrize(("incident_id", "signal", "bad_value", "unit"), [
    (1, "cpu", 95, "%"),
    (2, "disk", 98, "%"),
    (3, "service_up", 0, "boolean"),
])
def test_conflicting_linked_readings_block_recovery(tmp_path, incident_id, signal, bad_value, unit):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / f"conflict-{incident_id}.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        async with running() as (api, engine):
            route = f"/api/incidents/{incident_id}"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            assert (await api.post(f"/api/incidents/2/remediations/{proposal['id']}/verify")).status_code in {404, 409}
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo", "decision": "approved"})
            execution = (await api.post(f"{route}/remediations/{proposal['id']}/execute", json={})).json()
            from app.database import Metric
            from app.remediation import ExecutionObservation
            from datetime import datetime, timedelta
            at = (datetime.fromisoformat(execution["completed_at"].replace("Z", "+00:00"))
                  + timedelta(microseconds=2)).isoformat(timespec="microseconds").replace("+00:00", "Z")
            with Session(engine) as db:
                metric_id = f"contradiction-{incident_id}"
                db.add(Metric(id=metric_id, incident_id=incident_id, at=at,
                              name=signal, value=bad_value, unit=unit))
                db.add(ExecutionObservation(metric_id=metric_id, execution_id=execution["id"],
                                            incident_id=incident_id))
                db.commit()
            body = (await api.post(f"{route}/remediations/{proposal['id']}/verify")).json()
            assert body["status"] == "not_recovered"
            assert signal in body["summary"]
            assert metric_id in body["evidence_ids"]
            assert (await api.get(route)).json()["status"] == "open"
    asyncio.run(exercise())


@pytest.mark.parametrize("boundary", ["equal_completion", "missing_required", "unrelated"])
def test_recovery_requires_current_linked_complete_evidence(tmp_path, boundary):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / f"boundary-{boundary}.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        async with running() as (api, engine):
            route = "/api/incidents/1"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo", "decision": "approved"})
            execution = (await api.post(f"{route}/remediations/{proposal['id']}/execute", json={})).json()
            from app.database import Metric
            from app.remediation import ExecutionObservation
            with Session(engine) as db:
                linked = list(db.execute(select(Metric, ExecutionObservation).join(
                    ExecutionObservation, ExecutionObservation.metric_id == Metric.id
                ).where(ExecutionObservation.execution_id == execution["id"])))
                if boundary == "equal_completion":
                    for metric, _ in linked:
                        metric.at = execution["completed_at"]
                elif boundary == "missing_required":
                    for metric, link in linked:
                        if metric.name == "orders_worker_cpu":
                            db.delete(link)
                else:
                    for metric, link in linked:
                        db.delete(link)
                    db.add(Metric(id="unrelated-after", incident_id=1,
                                  at=linked[0][0].at, name="cpu", value=20, unit="%"))
                db.commit()
            result = (await api.post(f"{route}/remediations/{proposal['id']}/verify")).json()
            assert result["status"] == "insufficient_evidence"
            assert "Missing current" in result["summary"]
            assert (await api.get(route)).json()["status"] == "open"
    asyncio.run(exercise())


def test_failed_simulation_cannot_resolve_and_verification_is_repeatable(tmp_path):
    @asynccontextmanager
    async def running():
        app = create_app(tmp_path / "failed-recovery.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine

    async def exercise():
        async with running() as (api, engine):
            route = "/api/incidents/2"
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            await api.post(f"{route}/remediations/{proposal['id']}/decision",
                           json={"actor": "demo", "decision": "approved"})
            await api.post(f"{route}/remediations/{proposal['id']}/execute",
                           json={"simulate_failure": True})
            path = f"{route}/remediations/{proposal['id']}/verify"
            first = (await api.post(path)).json()
            assert first["status"] == "not_recovered"
            assert first["evidence_ids"] == []
            assert (await api.post(path)).json() == first
            assert (await api.get(route)).json()["status"] == "open"
            from sqlalchemy import text
            with Session(engine) as db:
                assert db.scalar(text("PRAGMA integrity_check")) == "ok"
                assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    asyncio.run(exercise())
