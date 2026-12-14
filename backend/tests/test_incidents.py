from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.database import Incident
from app.main import create_app

pytestmark = pytest.mark.anyio
URL = "/api/incidents"
NEW = {"title": "  Job lag ", "asset": "jobs-02", "severity": "medium"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@asynccontextmanager
async def running(path):
    app = create_app(path)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, app.state.engine


@pytest.fixture
async def client(tmp_path):
    async with running(tmp_path / "test.db") as (api, _):
        yield api


async def test_scenarios_and_evidence(client):
    items = (await client.get(URL)).json()
    assert {i["scenario"] for i in items} == {"cpu", "disk", "service"}
    seen = set()
    for item in items:
        key = item["scenario"]
        evidence = (await client.get(f"{URL}/{item['id']}/evidence")).json()
        assert evidence["simulated"] and evidence["asset"] == item["asset"]
        for group in ("metrics", "logs"):
            rows = evidence[group]
            assert [r["at"] for r in rows] == sorted(r["at"] for r in rows)
            assert rows[-1]["at"] == item["created_at"]
            for row in rows:
                assert row["id"].startswith(key + "-") and row["id"] not in seen
                seen.add(row["id"])
        assert len(evidence["logs"]) == 3
        assert any(row["level"] == "ERROR" for row in evidence["logs"])
        latest = {row["name"]: row["value"] for row in evidence["metrics"]}
        assert {"cpu", "memory", "disk", "service_up"} <= latest.keys()
        if key == "cpu":
            assert latest["cpu"] == 96 and latest["orders_worker_cpu"] == 87
        elif key == "disk":
            assert latest["disk"] == 98 and latest["gateway_debug_log"] == 33
        else:
            assert latest["service_up"] == latest["catalog_api_processes"] == 0


async def test_restart_and_history(tmp_path):
    path = tmp_path / "test.db"
    async with running(path) as (api, _):
        response = await api.post(URL, json=NEW)
        assert response.status_code == 201
        item = response.json()
        assert item["title"] == "Job lag" and item["scenario"] is None
        evidence = (await api.get(f"{URL}/{item['id']}/evidence")).json()
        assert evidence["metrics"] == evidence["logs"] == []
        changes = {"severity": "low", "status": "investigating"}
        updated = (await api.patch(URL + "/1", json=changes)).json()
        assert [r["status"] for r in updated["history"]] == ["open", "investigating"]
        assert (await api.patch(URL + "/1", json=changes)).json() == updated
    async with running(path) as (api, _):
        assert len((await api.get(URL)).json()) == 4
        assert (await api.get(URL + "/1")).json() == updated
        assert (await api.get(f"{URL}/{item['id']}")).json() == item
        assert (await api.get(URL, params=changes)).json()[0]["id"] == 1


async def test_filters_and_pagination(client):
    result = (await client.get(URL + "?severity=critical&status=open")).json()
    assert [i["scenario"] for i in result] == ["service", "disk"]
    assert (await client.get(URL + "?limit=1&offset=1")).json() == result[1:]
    assert (await client.get(URL + "?status=investigating")).json() == []
    for query in ("limit=101", "offset=-1", "severity=urgent", "status=invalid"):
        assert (await client.get(URL + "?" + query)).status_code == 422


async def test_missing_incidents(client):
    for suffix in ("/999", "/999/evidence", "/999999999999999999999"):
        assert (await client.get(URL + suffix)).status_code == 404
    assert (await client.patch(URL + "/999", json={"severity": "low"})).status_code == 404


@pytest.mark.parametrize("invalid", [
    {"title": " "}, {"asset": ""}, {"severity": "urgent"}, {"status": "resolved"},
    {"scenario": "cpu"}, {"description": "x" * 2001},
])
async def test_invalid_creation(client, invalid):
    assert (await client.post(URL, json=NEW | invalid)).status_code == 422
    assert len((await client.get(URL)).json()) == 3


async def test_cannot_bypass_workflow(client):
    for data in ({}, {"status": "resolved"}, {"severity": None}, {"id": 2},
                 {"status": "open"}, {"action": "RESTART_PROCESS"}):
        assert (await client.patch(URL + "/1", json=data)).status_code == 422
    assert len((await client.get(URL + "/1")).json()["history"]) == 1


async def test_atomic_rollback_and_stale_writes(tmp_path):
    async with running(tmp_path / "test.db") as (api, engine):
        with Session(engine) as old:
            assert old.scalar(text("PRAGMA foreign_keys")) == 1
            item = old.get(Incident, 1)
            assert (await api.patch(URL + "/1", json={"severity": "low"})).status_code == 200
            item.severity = "medium"
            with pytest.raises(StaleDataError):
                old.commit()
        with engine.begin() as db:
            db.execute(text("CREATE TRIGGER fail BEFORE INSERT ON incident_events "
                            "BEGIN SELECT RAISE(ABORT, 'private database error'); END"))
        response = await api.patch(URL + "/1", json={"severity": "high"})
        assert response.status_code == 503 and "private" not in response.text
        current = (await api.get(URL + "/1")).json()
        assert current["severity"] == "low" and len(current["history"]) == 2


async def test_fresh_databases_have_identical_scenarios(tmp_path):
    async def snapshot(path):
        async with running(path) as (api, _):
            items = (await api.get(URL)).json()
            return [
                ((await api.get(f"{URL}/{item['id']}")).json(),
                 (await api.get(f"{URL}/{item['id']}/evidence")).json())
                for item in items
            ]

    assert await snapshot(tmp_path / "first.db") == await snapshot(tmp_path / "second.db")
