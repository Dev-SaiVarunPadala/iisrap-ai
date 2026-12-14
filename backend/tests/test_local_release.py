"""Release process tests use only mocked PIDs and never signal real services."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

RUNNER = Path(__file__).resolve().parents[2] / "scripts/local_run.py"
spec = importlib.util.spec_from_file_location("local_run", RUNNER)
assert spec and spec.loader
local_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local_run)


def fixture_root(tmp_path):
    (tmp_path / "backend/.venv/bin").mkdir(parents=True)
    (tmp_path / "frontend/node_modules/.bin").mkdir(parents=True)
    (tmp_path / "backend/.venv/bin/python").touch()
    (tmp_path / "frontend/node_modules/.bin/vite").touch()
    local_run.run_dir(tmp_path).mkdir()
    return tmp_path


def entry(root, pid, role="api"):
    return {"pid": pid, "role": role, "identity": {
        "cwd": str(root if role == "api" else root / "frontend"),
        "detail": "Dec 13 11:00:00 2026 " + ("uvicorn app.main:app" if role == "api" else "vite")}}


def test_occupied_ports_do_not_launch_or_signal(tmp_path):
    root = fixture_root(tmp_path)
    with patch.object(local_run, "occupied", side_effect=[True, True]), \
         patch.object(local_run.subprocess, "Popen") as popen, \
         patch.object(local_run.os, "kill") as kill:
        assert local_run.start(root) == 1
    popen.assert_not_called()
    kill.assert_not_called()
    assert not local_run.pid_file(root).exists()


def test_inspection_unavailable_retains_record(tmp_path):
    root = fixture_root(tmp_path)
    local_run.write_record(root, [entry(root, 123)])
    with patch.object(local_run, "pid_state", return_value="unknown"), \
         patch.object(local_run.os, "kill") as kill:
        assert local_run.stop(root) == 1
    kill.assert_not_called()
    assert local_run.pid_file(root).exists()


def test_reused_pid_retains_record_and_is_not_signalled(tmp_path):
    root = fixture_root(tmp_path)
    local_run.write_record(root, [entry(root, 123)])
    reused = {"cwd": str(root), "detail": "Dec 13 11:01:00 2026 uvicorn app.main:app"}
    with patch.object(local_run, "pid_state", return_value="alive"), \
         patch.object(local_run, "identity", return_value=reused), \
         patch.object(local_run.os, "kill") as kill:
        assert local_run.stop(root) == 1
    kill.assert_not_called()
    assert local_run.pid_file(root).exists()


def test_verified_child_still_alive_retains_record(tmp_path):
    root = fixture_root(tmp_path)
    record = entry(root, 123)
    local_run.write_record(root, [record])
    with patch.object(local_run, "pid_state", return_value="alive"), \
         patch.object(local_run, "identity", return_value=record["identity"]), \
         patch.object(local_run.time, "sleep"), \
         patch.object(local_run.os, "kill") as kill:
        assert local_run.stop(root) == 1
    assert kill.call_count == 2
    assert local_run.pid_file(root).exists()


def test_normal_start_and_shutdown(tmp_path):
    root = fixture_root(tmp_path)
    api = type("Child", (), {"pid": 123})()
    web = type("Child", (), {"pid": 124})()
    identities = {123: entry(root, 123)["identity"], 124: entry(root, 124, "web")["identity"]}
    alive = {123, 124}
    def state(pid):
        return "alive" if pid in alive else "absent"
    def observed(pid):
        return identities[pid] if pid in alive else None
    def signalled(pid, _signal):
        alive.discard(pid)
    with patch.object(local_run, "occupied", return_value=False), \
         patch.object(local_run.subprocess, "Popen", side_effect=[api, web]), \
         patch.object(local_run, "identity", side_effect=observed), \
         patch.object(local_run, "pid_state", side_effect=state), \
         patch.object(local_run, "ready", return_value=True), \
         patch.object(local_run.os, "kill", side_effect=signalled) as kill:
        assert local_run.start(root) == 0
        saved = json.loads(local_run.pid_file(root).read_text())
        assert [row["pid"] for row in saved["processes"]] == [123, 124]
        assert local_run.stop(root) == 0
    assert kill.call_count == 2
    assert not local_run.pid_file(root).exists()


def test_partial_launch_with_unidentified_child_retains_record(tmp_path):
    root = fixture_root(tmp_path)
    api = type("Child", (), {"pid": 123})()
    web = type("Child", (), {"pid": 124})()
    api_identity = entry(root, 123)["identity"]
    alive = {123, 124}
    def state(pid):
        return "alive" if pid in alive else "absent"
    def observed(pid):
        return api_identity if pid == 123 and pid in alive else None
    def signalled(pid, _signal):
        alive.discard(pid)
    with patch.object(local_run, "occupied", return_value=False), \
         patch.object(local_run.subprocess, "Popen", side_effect=[api, web]), \
         patch.object(local_run, "identity", side_effect=observed), \
         patch.object(local_run, "pid_state", side_effect=state), \
         patch.object(local_run.os, "kill", side_effect=signalled) as kill:
        assert local_run.start(root) == 1
    kill.assert_called_once_with(123, local_run.signal.SIGTERM)
    saved = json.loads(local_run.pid_file(root).read_text())
    assert [row["pid"] for row in saved["processes"]] == [123, 124]
    assert saved["processes"][1]["identity"] is None


def test_record_persistence_failure_cleans_verified_child(tmp_path):
    root = fixture_root(tmp_path)
    api = type("Child", (), {"pid": 123})()
    api_identity = entry(root, 123)["identity"]
    alive = {123}
    def state(pid):
        return "alive" if pid in alive else "absent"
    def signalled(pid, _signal):
        alive.discard(pid)
    with patch.object(local_run, "occupied", return_value=False), \
         patch.object(local_run.subprocess, "Popen", return_value=api), \
         patch.object(local_run, "write_record", side_effect=OSError("disk full")), \
         patch.object(local_run, "identity", return_value=api_identity), \
         patch.object(local_run, "pid_state", side_effect=state), \
         patch.object(local_run.os, "kill", side_effect=signalled) as kill:
        assert local_run.start(root) == 1
    kill.assert_called_once_with(123, local_run.signal.SIGTERM)
    assert not local_run.pid_file(root).exists()


def test_stale_absent_record_can_be_cleared_before_port_check(tmp_path):
    root = fixture_root(tmp_path)
    local_run.write_record(root, [entry(root, 123)])
    with patch.object(local_run, "pid_state", return_value="absent"), \
         patch.object(local_run, "occupied", return_value=True), \
         patch.object(local_run.os, "kill") as kill:
        assert local_run.start(root) == 1
    kill.assert_not_called()
    assert not local_run.pid_file(root).exists()
