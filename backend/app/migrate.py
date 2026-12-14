"""Explicit, verified SQLite filename migration for a quiescent local installation."""
import argparse
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from urllib.parse import urlencode

from .database import recognize
from . import main  # Registers all application models without running lifespan.


def state(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Database integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Foreign-key check failed")
    recognize(db)
    schema = db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
    ).fetchall()
    tables = {name for kind, name, _, _ in schema if kind == "table"}
    records = {}
    for table in sorted(tables):
        quoted = '"' + table.replace('"', '""') + '"'
        order = ",".join(str(i + 1) for i in range(len(db.execute(
            f"SELECT * FROM {quoted} LIMIT 0").description)))
        digest = hashlib.sha256()
        count = 0
        for row in db.execute(f"SELECT * FROM {quoted} ORDER BY {order}"):
            digest.update(repr(row).encode() + b"\n")
            count += 1
        records[table] = (count, digest.digest())
    return (schema, db.execute("PRAGMA application_id").fetchone()[0]), records


def copy_verified(source, path, expected):
    with closing(sqlite3.connect(path)) as target:
        source.backup(target)
        # Produce a standalone output before closing or publishing its main file.
        if target.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
            raise ValueError("Cannot finalize a standalone database")
        if state(target) != expected:
            raise ValueError("Snapshot comparison failed")


def migrate(source: Path, destination: Path):
    if destination.name.lower().endswith(("-wal", "-shm", "-journal")):
        raise ValueError("Reserved SQLite sidecar destination name")

    def destination_clear():
        if any(os.path.lexists(str(destination) + suffix)
               for suffix in ("", "-journal", "-wal", "-shm")):
            raise FileExistsError("Destination or sidecar exists; refusing overwrite")

    if source.is_symlink() or not source.is_file():
        raise ValueError("Source must be an existing regular database file")
    if os.path.lexists(str(source) + "-journal"):
        raise ValueError("Source rollback journal present; obtain a clean, quiescent source")
    wal = Path(str(source) + "-wal")
    shm = Path(str(source) + "-shm")
    options = {"mode": "ro"}
    if os.path.lexists(wal):
        if not wal.is_file() or wal.is_symlink() or not shm.is_file() or shm.is_symlink():
            raise ValueError("Unsafe WAL sidecars; obtain a clean, quiescent source")
    elif os.path.lexists(shm):
        raise ValueError("Unexpected shared-memory sidecar")
    else:
        # Offline input only: avoid creating WAL sidecars for a cleanly closed WAL database.
        options["immutable"] = "1"
    destination_clear()
    with tempfile.TemporaryDirectory(prefix=".migration-", dir=destination.parent) as temp:
        snapshot = Path(temp) / "snapshot"
        complete = Path(temp) / "validated"
        with closing(sqlite3.connect(source.resolve().as_uri() + "?" + urlencode(options), uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            expected = state(db)
            copy_verified(db, snapshot, expected)
        with closing(sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            copy_verified(db, complete, expected)
        # Atomic no-clobber publication, on the same local filesystem.
        complete.chmod(0o600)
        destination_clear()
        os.link(complete, destination)
    return {table: count for table, (count, _) in expected[1].items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        counts = migrate(args.source, args.destination)
    except (sqlite3.Error, OSError, ValueError) as error:
        parser.exit(1, f"Migration refused or incomplete: {error}\n")
    print(f"Source: {args.source}\nDestination: {args.destination}")
    print("Migration validated. Integrity check: ok. Foreign-key violations: 0.")
    for table, count in counts.items():
        print(f"{table}: {count}")
    print("Preserve the source; cutover requires approval.")
