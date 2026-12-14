"""Local IISRAP AI API and SQLite lifecycle."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Response, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError

from .audit import router as audit_router
from .database import open_database
from .dashboard import router as dashboard_router
from .incidents import router
from .investigation.api import router as investigation_router
from .remediation import router as remediation_router
from .scenarios import initialize

logger = logging.getLogger("uvicorn.error")


health_routes = APIRouter()


class Health(BaseModel):
    service: Literal["iisrap-api"]
    status: Literal["ok"]


@health_routes.get("/api/health", tags=["Health"])
def health(request: Request, response: Response) -> Health:
    """Check API liveness without accessing infrastructure or external services."""
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(503, "Application initialization is incomplete")
    response.headers["Cache-Control"] = "no-store"
    result = Health(service="iisrap-api", status="ok")
    logger.info(result.model_dump_json())
    return result


def create_app(path: Path) -> FastAPI:
    @asynccontextmanager
    async def lifespan(api: FastAPI) -> AsyncIterator[None]:
        api.state.ready = False
        legacy = path.with_name("opspilot.sqlite3")
        if path.name == "iisrap.sqlite3" and os.path.lexists(legacy):
            if os.path.lexists(path):
                raise RuntimeError("Database conflict: both installation files exist. Stop for an approved cutover.")
            raise RuntimeError("Migration required. Back up the installation and follow the README before startup.")
        if path.name == "iisrap.sqlite3" and any(
            os.path.lexists(str(legacy) + suffix) for suffix in ("-wal", "-shm", "-journal")
        ):
            raise RuntimeError("Orphaned legacy database sidecars: preserve them for operator review.")
        fresh = not os.path.lexists(path)
        if fresh and any(os.path.lexists(str(path) + suffix) for suffix in ("-journal", "-wal", "-shm")):
            raise RuntimeError("Orphaned database sidecars require operator review.")
        if not fresh and (path.is_symlink() or not path.is_file() or path.stat().st_size == 0):
            raise RuntimeError("Existing database path is unsafe or empty.")
        if fresh:
            # Reserve the name exclusively. A crash here leaves an empty, rejected file.
            with path.open("xb"):
                pass
        engine = open_database(path)
        try:
            initialize(engine, seed_demo=fresh)
            api.state.engine = engine
            api.state.ready = True
            yield
        finally:
            api.state.ready = False
            engine.dispose()

    api = FastAPI(title="IISRAP AI", version="0.2.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.include_router(health_routes)
    api.include_router(router)
    api.include_router(dashboard_router)
    api.include_router(investigation_router)
    api.include_router(remediation_router)
    api.include_router(audit_router)

    @api.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        if isinstance(exc, StaleDataError):
            return JSONResponse({"detail": "Incident changed. Refresh and retry."}, 409)
        logger.error('{"event":"storage_error","category":"%s"}', type(exc).__name__)
        return JSONResponse({"detail": "Storage unavailable"}, 503)

    return api


app = create_app(Path(__file__).resolve().parents[1] / "iisrap.sqlite3")
