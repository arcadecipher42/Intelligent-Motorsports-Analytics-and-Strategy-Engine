"""FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import ws
from app.api.routes import admin, data, predictions
from app.core.config import settings
from app.core.logging import setup_logging
from app.db import session as dbs
from app.services.errors import ServiceError

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    if dbs.engine is None:  # tests pre-initialise an in-memory engine
        dbs.init_engine()
    log.info("IMASE backend ready (db=%s)", settings.database_url)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="IMASE — Intelligent Motorsports Analytics and Strategy Engine",
        version="0.1.0",
        description="Historical F1 analytics, tyre degradation forecasting, Safety Car risk and pit strategy.",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(ServiceError)
    async def service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": exc.code})

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok", "version": app.version}

    for r in (data.router, predictions.router, admin.router):
        app.include_router(r, prefix=settings.api_prefix)
    app.include_router(ws.router)
    return app


app = create_app()
