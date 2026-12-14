"""Start and stop only this local release's verified processes."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.request import urlopen

PORTS = (8000, 5173)


def run_dir(root: Path) -> Path:
    return root / ".run"


def pid_file(root: Path) -> Path:
    return run_dir(root) / "iisrap.pid"


def identity(pid: int) -> dict[str, str] | None:
    """Read process birth time, command and working directory on macOS."""
    try:
        detail = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart=", "-o", "command="],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        cwd_rows = subprocess.run(
            ["lsof", "-nP", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return None
    cwd = next((row[1:] for row in cwd_rows if row.startswith("n/")), None)
    return {"detail": detail, "cwd": cwd} if detail and cwd else None


def owns(entry: dict, root: Path) -> bool:
    pid = entry.get("pid")
    role = entry.get("role")
    expected = root if role == "api" else root / "frontend" if role == "web" else None
    if type(pid) is not int or pid <= 0 or expected is None:
        return False
    observed = identity(pid)
    return bool(
        observed and observed == entry.get("identity")
        and observed["cwd"] == str(expected)
        and ("uvicorn app.main:app" in observed["detail"] if role == "api"
             else "vite" in observed["detail"])
    )


def pid_state(pid: int) -> str:
    """Return alive, absent or unknown; an inspection error is never absence."""
    if type(pid) is not int or pid <= 0:
        return "unknown"
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "pid="], capture_output=True, text=True
        )
    except OSError:
        return "unknown"
    if result.returncode == 0 and result.stdout.strip() == str(pid):
        return "alive"
    if result.returncode == 1 and not result.stdout.strip():
        return "absent"
    return "unknown"


def owner_records(root: Path) -> list[dict]:
    path = pid_file(root)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text())
        if (payload.get("root") != str(root)
                or not isinstance(payload.get("processes"), list)
                or any(not isinstance(item, dict) for item in payload["processes"])):
            raise ValueError("Invalid ownership record")
        return payload["processes"]
    except (OSError, ValueError, AttributeError) as error:
        raise RuntimeError("Cannot validate ownership record; it was preserved") from error


def write_record(root: Path, records: list[dict]) -> None:
    path = pid_file(root)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"root": str(root), "processes": records}))
    os.replace(temporary, path)


def stop_owned(root: Path, records: list[dict]) -> bool:
    """Signal verified children only; require positive absence before clearing a record."""
    all_absent = True
    for entry in records:
        pid = entry.get("pid")
        state = pid_state(pid)
        if state == "absent":
            continue
        if state == "unknown":
            print(f"PID {pid}: process inspection unavailable; no signal sent.", file=sys.stderr)
            all_absent = False
            continue
        if identity(pid) is None:
            print(f"PID {pid}: identity inspection unavailable; no signal sent.", file=sys.stderr)
            all_absent = False
            continue
        if not owns(entry, root):
            print(f"PID {pid}: identity or directory mismatch; no signal sent.", file=sys.stderr)
            all_absent = False
            continue
        try:
            if owns(entry, root):
                os.kill(pid, signal.SIGTERM)
            for _ in range(5):
                state = pid_state(pid)
                if state != "alive":
                    break
                time.sleep(0.2)
            if pid_state(pid) == "alive" and owns(entry, root):
                os.kill(pid, signal.SIGKILL)
        except OSError as error:
            print(f"PID {pid}: termination failed: {error}", file=sys.stderr)
        if pid_state(pid) != "absent":
            print(f"PID {pid}: absence not verified; ownership record retained.", file=sys.stderr)
            all_absent = False
    return all_absent


def occupied(port: int) -> bool:
    result = subprocess.run(
        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True, text=True,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"Cannot inspect port {port}: {result.stderr.strip()}")
    return result.returncode == 0 and bool(result.stdout.strip())


def ready(url: str) -> bool:
    try:
        with urlopen(url, timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def clear_if_absent(root: Path, records: list[dict]) -> bool:
    if all(pid_state(entry.get("pid")) == "absent" for entry in records):
        pid_file(root).unlink(missing_ok=True)
        return True
    return False


def start(root: Path) -> int:
    python = root / "backend/.venv/bin/python"
    vite = root / "frontend/node_modules/.bin/vite"
    if not python.is_file() or not vite.is_file():
        print("Local dependencies are missing. Follow README.md setup.", file=sys.stderr)
        return 1
    run_dir(root).mkdir(exist_ok=True)
    try:
        old = owner_records(root)
        if pid_file(root).exists() and not clear_if_absent(root, old):
            print("Existing ownership record has a live or unverified PID; no launch.", file=sys.stderr)
            return 1
        busy = [port for port in PORTS if occupied(port)]
        if busy:
            print(f"Ports {', '.join(map(str, busy))} are occupied. No process was changed.", file=sys.stderr)
            return 1
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    records = []
    commands = [
        ("api", [str(python), "-m", "uvicorn", "app.main:app", "--app-dir", "backend",
                 "--host", "127.0.0.1", "--port", "8000"], root, "api.log"),
        ("web", [str(vite), "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
         root / "frontend", "web.log"),
    ]
    try:
        for role, command, cwd, log_name in commands:
            with (run_dir(root) / log_name).open("w") as log:
                child = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
            entry = {"role": role, "pid": child.pid, "identity": None}
            records.append(entry)
            try:
                write_record(root, records)
            except OSError as error:
                entry["identity"] = identity(child.pid)
                raise RuntimeError(f"PID {child.pid}: ownership record could not be saved: {error}") from error
            observed = identity(child.pid)
            if not observed:
                raise RuntimeError(f"PID {child.pid}: {role} identity could not be verified")
            entry["identity"] = observed
            write_record(root, records)
        for _ in range(10):
            if not all(owns(entry, root) for entry in records):
                break
            if ready("http://127.0.0.1:8000/api/health") and ready("http://127.0.0.1:5173/"):
                print("IISRAP AI is ready at http://127.0.0.1:5173/")
                return 0
            time.sleep(1)
        raise RuntimeError("Services did not become ready; inspect .run/api.log and .run/web.log")
    except (OSError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        stop_owned(root, records)
        if not clear_if_absent(root, records):
            if pid_file(root).exists():
                print("Ownership record retained for a later safe recovery attempt.", file=sys.stderr)
            else:
                print("Ownership record could not be saved; inspect the reported PID manually.", file=sys.stderr)
        return 1


def stop(root: Path) -> int:
    if not pid_file(root).exists():
        print("No release PID record exists; no process was changed.")
        return 0
    try:
        records = owner_records(root)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    if not stop_owned(root, records) or not clear_if_absent(root, records):
        print("Shutdown incomplete; ownership record retained.", file=sys.stderr)
        return 1
    print("IISRAP AI release processes stopped or already absent. SQLite data is preserved.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in {"start", "stop"}:
        raise SystemExit("Usage: local_run.py start|stop ROOT")
    path = Path(sys.argv[2]).resolve()
    raise SystemExit(start(path) if sys.argv[1] == "start" else stop(path))
