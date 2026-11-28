from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.metrics import SLOW_REQUEST_THRESHOLD_MS, metrics_registry
from app.core.redis import redis_manager

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    cfg.validate_production_readiness()
    configure_logging(
        log_level=cfg.log_level,
        json_logs=cfg.app_env != "local",
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        db_manager.init(cfg)
        redis_manager.init(cfg)
        logger.info("application_startup", env=cfg.app_env)
        try:
            yield
        finally:
            await redis_manager.close()
            await db_manager.close()
            logger.info("application_shutdown")

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        debug=cfg.debug,
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json",
        docs_url=f"{cfg.api_v1_prefix}/docs" if cfg.app_env != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:12]}"
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        started = perf_counter()
        response = await call_next(request)
        duration_ms = round((perf_counter() - started) * 1000.0, 2)

        route = request.scope.get("route")
        route_key = f"{request.method} {getattr(route, 'path', request.url.path)}"
        metrics_registry.record_request(route_key, duration_ms, response.status_code)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        response.headers["Server-Timing"] = f"app;dur={duration_ms}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(self)"
        if cfg.effective_cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if duration_ms > SLOW_REQUEST_THRESHOLD_MS:
            logger.warning(
                "slow_api_request",
                route=route_key,
                duration_ms=duration_ms,
                status_code=response.status_code,
            )
        return response

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=cfg.api_v1_prefix)
    if cfg.media_storage_provider == "local":
        upload_dir = Path(cfg.media_storage_dir).resolve()
        upload_dir.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
    return app


app = create_app()
