import asyncio
from contextlib import closing
from pathlib import Path
import sqlite3

import httpx
import pytest

from app import main, migrate as migration


async def exercise(path, populate=False):
    app = main.create_app(path)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as api:
        assert (await api.get("/api/health")).json() == {"status": "ok", "service": "iisrap-api"}
        if populate:
            route = "/api/incidents/1"
            assert (await api.post(route + "/investigations")).is_success
            proposal = (await api.post(route + "/remediations")).json()
            action = f"{route}/remediations/{proposal['id']}"
            for endpoint, body in [("decision", {"actor": "demo", "decision": "approved"}),
                                   ("execute", {}), ("verify", {})]:
                assert (await api.post(action + "/" + endpoint, json=body)).is_success
            assert (await api.get(route)).json()["status"] == "resolved"
            assert (await api.get("/api/incidents/2")).json()["status"] == "open"
        return (await api.get("/api/incidents/1/report")).json()


@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_migration(tmp_path, mode):
    source, dest, copy = [tmp_path / n for n in ("old.sqlite3", "iisrap.sqlite3", "check.sqlite3")]
    report = asyncio.run(exercise(source, True))
    with closing(sqlite3.connect(source)) as live:
        assert live.execute("PRAGMA journal_mode=" + mode).fetchone() == (mode,)
        live.execute("PRAGMA wal_autocheckpoint=0")
        live.execute("UPDATE incidents SET version=version+3 WHERE id=2")
        live.commit()
        files = [source]
        if mode == "wal":
            files.append(Path(str(source) + "-wal"))
            assert files[-1].stat().st_size > 32
        raw = [p.read_bytes() for p in files]
        expected = migration.state(live)
        counts = migration.migrate(source, dest)
        assert len(counts) == 11 and min(counts.values()) > 0
        assert expected == migration.state(live)
        assert raw == [p.read_bytes() for p in files]
        assert 'ix_audit_incident_at' in [r[1] for r in expected[0][0]]
        with closing(sqlite3.connect(dest)) as d, closing(sqlite3.connect(copy)) as disposable:
            assert migration.state(d) == expected
            d.backup(disposable)
            assert migration.state(disposable) == expected
        assert asyncio.run(exercise(copy)) == report
        with closing(sqlite3.connect(copy)) as disposable:
            assert migration.state(disposable) == expected
        with pytest.raises(FileExistsError):
            migration.migrate(source, dest)
        with closing(sqlite3.connect(dest)) as d:
            assert migration.state(d) == expected
        print(mode, counts)


@pytest.mark.parametrize("failure", ["interrupt", "validation"])
def test_migration_failure_retry(tmp_path, monkeypatch, failure):
    src, dst = tmp_path/"old", tmp_path/"new"
    asyncio.run(exercise(src, True))
    raw = src.read_bytes()
    original = migration.state
    calls = 0

    def fail(db):
        nonlocal calls
        calls += 1
        if calls == 3:
            if failure == "interrupt":
                raise KeyboardInterrupt()
            return None
        return original(db)

    with monkeypatch.context() as mp:
        mp.setattr(migration, "state", fail)
        with pytest.raises((KeyboardInterrupt, ValueError)):
            migration.migrate(src, dst)
    assert not dst.exists() and not list(tmp_path.glob(".migration-*"))
    assert src.read_bytes() == raw
    migration.migrate(src, dst)


def test_missing_source_and_existing_destination(tmp_path):
    src, dst = tmp_path/"absent", tmp_path/"new"
    with pytest.raises(ValueError):
        migration.migrate(src, dst)
    assert not dst.exists() and not src.exists()
    asyncio.run(exercise(src))
    dst.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        migration.migrate(src, dst)
    assert dst.read_bytes() == b"keep"


@pytest.mark.parametrize("case", ["legacy", "both", "incomplete"])
def test_startup_guard(tmp_path, monkeypatch, case):
    old = tmp_path/"opspilot.sqlite3"
    asyncio.run(exercise(old, True))
    new = tmp_path/"iisrap.sqlite3"
    if case == "both":
        asyncio.run(exercise(tmp_path/"existing"))
        (tmp_path/"existing").rename(new)
    if case == "incomplete":
        (tmp_path/".migration-interrupted").mkdir()
    original = {p: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    monkeypatch.setattr(main, "open_database", lambda path: pytest.fail("opened before guard"))
    app = main.create_app(new)

    async def blocked():
        with pytest.raises(RuntimeError, match="conflict|Migration required"):
            async with app.router.lifespan_context(app):
                pytest.fail("startup succeeded")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test") as api:
            assert (await api.get("/api/health")).status_code == 503
    asyncio.run(blocked())
    assert {p: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()} == original


def test_fresh_then_existing(tmp_path):
    db = tmp_path/"iisrap.sqlite3"
    asyncio.run(exercise(db))
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT count(*) FROM incidents").fetchone() == (3,)
        conn.execute("UPDATE incidents SET scenario='custom',title='Preserved' WHERE id=2")
        conn.commit()
        expected = migration.state(conn)
    asyncio.run(exercise(db))
    with closing(sqlite3.connect(db)) as conn:
        assert migration.state(conn) == expected


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_reserved_destination_refused_before_copy(tmp_path, monkeypatch, suffix):
    source = tmp_path / "source.sqlite3"
    asyncio.run(exercise(source))
    original = source.read_bytes()
    monkeypatch.setattr(migration.tempfile, "TemporaryDirectory",
                        lambda **kw: pytest.fail("created a temporary directory"))
    with pytest.raises(ValueError, match="Reserved"):
        migration.migrate(source, tmp_path / (source.name + suffix))
    assert list(tmp_path.iterdir()) == [source]
    assert source.read_bytes() == original


async def assert_unready(path, error, match):
    app = main.create_app(path)
    with pytest.raises(error, match=match):
        async with app.router.lifespan_context(app):
            pytest.fail("startup was accepted")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as client:
        assert (await client.get("/api/health")).status_code == 503


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_orphaned_legacy_sidecar(tmp_path, suffix):
    leftover = tmp_path / ("opspilot.sqlite3" + suffix)
    leftover.write_bytes(b"synthetic")
    asyncio.run(assert_unready(tmp_path / "iisrap.sqlite3", RuntimeError, "Orphaned legacy"))
    assert list(tmp_path.iterdir()) == [leftover]
    assert leftover.read_bytes() == b"synthetic"


def test_interrupted_initialization_stays_blocked(tmp_path, monkeypatch):
    import app.audit
    from app.database import INITIALIZING

    path = tmp_path / "iisrap.sqlite3"
    def interrupted(session):
        raise RuntimeError("synthetic interruption")
    with monkeypatch.context() as mp:
        mp.setattr(app.audit, "backfill_existing", interrupted)
        asyncio.run(assert_unready(path, RuntimeError, "synthetic interruption"))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA application_id").fetchone() == (INITIALIZING,)
        assert db.execute("SELECT count(*) FROM incidents").fetchone() == (0,)
    original = path.read_bytes()
    asyncio.run(assert_unready(path, ValueError, "Incomplete"))
    assert path.read_bytes() == original


def test_unmarked_recognized_installation(tmp_path):
    from app.database import INITIALIZED

    path = tmp_path / "iisrap.sqlite3"
    report = asyncio.run(exercise(path, True))
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA application_id=0")
        db.execute("UPDATE incidents SET title='custom title' WHERE id=2")
        db.commit()
    assert asyncio.run(exercise(path)) == report
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA application_id").fetchone() == (INITIALIZED,)
        assert db.execute("SELECT count(*) FROM incidents").fetchone() == (3,)
        assert db.execute("SELECT title FROM incidents WHERE id=2").fetchone() == ("custom title",)


def test_foreign_database_untouched(tmp_path):
    path = tmp_path / "iisrap.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
    original = path.read_bytes()
    asyncio.run(assert_unready(path, ValueError, "Unsupported"))
    assert path.read_bytes() == original


def test_missing_proposal_uniqueness_refused(tmp_path):
    from app.database import model_ddl

    source = tmp_path / "iisrap.sqlite3"
    with closing(sqlite3.connect(source)) as db:
        for key, ddl in sorted(model_ddl().items(), key=lambda item: item[0][0], reverse=True):
            if key == ("table", "remediation_decisions"):
                assert "UNIQUE (proposal_id)" in ddl
                ddl = ddl.replace("UNIQUE (proposal_id)", "CHECK (proposal_id IS NOT NULL)")
            db.execute(ddl)
    original = source.read_bytes()
    asyncio.run(assert_unready(source, ValueError, "model definitions"))
    with pytest.raises(ValueError, match="model definitions"):
        migration.migrate(source, tmp_path / "new")
    assert list(tmp_path.iterdir()) == [source]
    assert source.read_bytes() == original
