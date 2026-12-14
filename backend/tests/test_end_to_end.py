"""Step 14 integration checks across policy, execution, verification and reporting."""
import asyncio

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.main import create_app


def test_three_scenarios_require_approval_and_independent_verification(tmp_path):
    async def exercise():
        app = create_app(tmp_path / "flows.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            for incident_id in (1, 2, 3):
                route = f"/api/incidents/{incident_id}"
                investigation = await api.post(route + "/investigations")
                assert investigation.status_code == 200
                proposal = (await api.post(route + "/remediations")).json()
                action = f"{route}/remediations/{proposal['id']}"
                assert (await api.post(action + "/execute", json={})).status_code == 409
                assert (await api.get(route + "/report")).json()["proposals"][0]["execution"] is None
                approved = await api.post(action + "/decision", json={
                    "actor": "demo operator", "decision": "approved"})
                assert approved.status_code == 200
                execution = (await api.post(action + "/execute", json={})).json()
                assert execution["outcome"] == "succeeded"
                assert (await api.get(route)).json()["status"] != "resolved"
                assert (await api.post(action + "/execute", json={})).status_code == 409
                verification = (await api.post(action + "/verify")).json()
                assert verification["status"] == "recovered"
                assert (await api.post(action + "/verify")).json() == verification
                assert (await api.get(route)).json()["status"] == "resolved"
                assert (await api.patch(route, json={"status": "investigating"})).status_code == 409
                report = (await api.get(route + "/report")).json()
                assert report["simulated"] is True
                assert report["proposals"][0]["verification"]["evidence_ids"] == verification["evidence_ids"]
                assert [row["kind"] for row in report["timeline"]][-2:] == ["recovery_recovered", "resolved"]
            dashboard = (await api.get("/api/dashboard")).json()
            assert dashboard["resolved"] == 3
            assert dashboard["success_percent"] == 100
            assert dashboard["mttr_minutes"] is not None
            with Session(app.state.engine) as db:
                assert db.scalar(text("PRAGMA integrity_check")) == "ok"
                assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    asyncio.run(exercise())


def test_rejection_and_failed_execution_do_not_resolve(tmp_path):
    async def exercise():
        app = create_app(tmp_path / "negative.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            route = "/api/incidents/1"
            await api.post(route + "/investigations")
            rejected = (await api.post(route + "/remediations")).json()
            action = f"{route}/remediations/{rejected['id']}"
            assert (await api.post(action + "/decision", json={
                "actor": "demo", "decision": "rejected"})).status_code == 200
            assert (await api.post(action + "/execute", json={})).status_code == 409
            assert (await api.get(route)).json()["status"] == "open"
            # A new investigation version permits a separate proposal for the failed path.
            await api.patch(route, json={"status": "investigating"})
            await api.post(route + "/investigations")
            proposal = (await api.post(route + "/remediations")).json()
            action = f"{route}/remediations/{proposal['id']}"
            await api.post(action + "/decision", json={"actor": "demo", "decision": "approved"})
            assert (await api.post(action + "/execute", json={"simulate_failure": True})).status_code == 200
            verification = (await api.post(action + "/verify")).json()
            assert verification["status"] == "not_recovered"
            assert (await api.get(route)).json()["status"] != "resolved"
            assert (await api.get("/api/dashboard")).json()["success_percent"] == 0
            kinds = [row["kind"] for row in (await api.get(route + "/audit")).json()]
            assert "rejected" in kinds and "execution_failed" in kinds
            assert "resolved" not in kinds
    asyncio.run(exercise())
