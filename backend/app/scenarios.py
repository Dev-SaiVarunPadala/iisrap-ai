"""Fixed synthetic observations at five-minute intervals in UTC."""
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from .database import INITIALIZED, INITIALIZING, recognize, Base, Incident, Log, Metric, record

TIMES = ("2026-12-08T08:00:00Z", "2026-12-08T08:05:00Z", "2026-12-08T08:10:00Z")


def scenarios() -> list[Incident]:
    return [
        scenario(
            "cpu", "High CPU utilization", "worker-01", "high",
            "Order processing is slower than usual. Host CPU crossed 90%.",
            cpu=(34, 82, 96), memory=(51, 54, 56), disk=(42, 42, 42), up=(1, 1, 1),
            extra=[("orders_worker_cpu", "% of host", (16, 69, 87))],
            logs=[
                ("INFO", "orders-worker[2417] queue depth 18"),
                ("WARN", "orders-worker[2417] retry rate rose to 320/min"),
                ("ERROR", "orders-worker[2417] order batch timed out after 30s"),
            ],
        ),
        scenario(
            "disk", "Critical disk space", "logs-01", "critical",
            "The 100 GiB /var volume has only 2 GiB free.",
            cpu=(26, 28, 31), memory=(43, 45, 46), disk=(90, 94, 98), up=(1, 1, 1),
            extra=[("var_capacity", "GiB", (100, 100, 100)),
                   ("gateway_debug_log", "GiB", (25, 29, 33))],
            logs=[
                ("INFO", "/var/log/gateway/access.log.1 size 14 GiB"),
                ("ERROR", "rotation failed for /var/log/gateway/debug.log: permission denied"),
                ("WARN", "/var/log/gateway/debug.log size 33 GiB, /var at 98%"),
            ],
        ),
        scenario(
            "service", "Application service unavailable", "api-01", "critical",
            "The catalog API is failing its local availability probe.",
            cpu=(36, 12, 10), memory=(61, 46, 45), disk=(52, 52, 52), up=(1, 0, 0),
            extra=[("catalog_api_processes", "count", (1, 0, 0))],
            logs=[
                ("INFO", "catalog-api readiness probe returned HTTP 200"),
                ("ERROR", "catalog-api exited with status 1 after unhandled connection timeout"),
                ("ERROR", "catalog-api stopped, probe to port 8080 refused"),
            ],
        ),
    ]


Samples = tuple[int, int, int]


def scenario(key: str, title: str, asset: str, severity: str, description: str, *,
             cpu: Samples, memory: Samples, disk: Samples, up: Samples,
             extra: list[tuple[str, str, Samples]], logs: list[tuple[str, str]]) -> Incident:
    item = Incident(scenario=key, title=title, asset=asset, severity=severity,
                    description=description, status="open", created_at=TIMES[-1])
    record(item, "created", item.created_at)
    series = [("cpu", "%", cpu), ("memory", "%", memory), ("disk", "%", disk),
              ("service_up", "boolean", up), *extra]
    for name, unit, values in series:
        for i, (at, value) in enumerate(zip(TIMES, values, strict=True)):
            item.metrics.append(Metric(id=f"{key}-metric-{name}-{i}", at=at,
                                       name=name, value=value, unit=unit))
    for i, (at, (level, message)) in enumerate(zip(TIMES, logs, strict=True)):
        item.logs.append(Log(id=f"{key}-log-{i}", at=at, level=level, message=message))
    return item


def initialize(engine: Engine, *, seed_demo: bool) -> None:
    with engine.begin() as conn:
        if seed_demo:
            conn.exec_driver_sql(f"PRAGMA application_id={INITIALIZING}")
        else:
            recognize(conn.connection.driver_connection, allow_older=True)
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        if seed_demo:
            session.add_all(scenarios())
        session.flush()
        from .audit import backfill_existing
        backfill_existing(session)
        session.connection().exec_driver_sql(f"PRAGMA application_id={INITIALIZED}")
