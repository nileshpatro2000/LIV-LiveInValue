import hmac
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.dependencies import get_session
from app.api.v1.router import router
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_body
from app.core.logging import configure_logging
from app.db.session import create_session_factory
from app.security.auth import JwtVerifier
from app.services.analytics_service import AnalyticsService

logger = logging.getLogger(__name__)
REQUIRED_VIEWS = (
    "analytics.v_property_review_summary",
    "analytics.v_property_complaint_summary",
    "analytics.v_owner_property_health",
    "analytics.v_platform_overview",
    "analytics.v_booking_conversion",
    "analytics.v_complaint_resolution_time",
    "analytics.v_complaint_daily_summary",
    "analytics.v_property_booking_conversion",
    "analytics.v_analytics_property_directory",
    "analytics.v_visit_overview",
    "analytics.v_property_visit_summary",
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_session_factory(settings)
        http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.http_timeout_seconds)
        )
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.http_client = http_client
        app.state.jwt_verifier = JwtVerifier(settings, http_client)
        app.state.analytics_service = AnalyticsService()
        try:
            yield
        finally:
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title="LIV Analytics Service",
        version="1.0.0",
        docs_url="/docs" if settings.app_environment == "development" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.app_environment == "development" else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.include_router(router)

    @app.middleware("http")
    async def request_context_and_internal_auth(request: Request, call_next):
        try:
            request_id = str(uuid.UUID(request.headers.get("X-Request-ID", "")))
        except ValueError:
            request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        if request.url.path not in {"/health", "/ready"}:
            supplied = request.headers.get("X-Internal-Service-Key", "")
            if not hmac.compare_digest(
                supplied.encode("utf-8"),
                settings.internal_service_key.encode("utf-8"),
            ):
                response = JSONResponse(
                    error_body(
                        "UNAUTHENTICATED",
                        "Service authentication is required.",
                        request_id,
                    ),
                    status_code=401,
                )
                response.headers["X-Request-ID"] = request_id
                return response

        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "Analytics request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            },
        )
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            error_body(
                exc.code,
                exc.message,
                _request_id(request),
                exc.details,
            ),
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        fields = [
            {
                "field": ".".join(str(item) for item in error["loc"]),
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            error_body(
                "VALIDATION_ERROR",
                "Request validation failed.",
                _request_id(request),
                {"fields": fields},
            ),
            status_code=422,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError):
        logger.error(
            "Analytics database operation failed",
            extra={
                "request_id": _request_id(request),
                "error_type": type(exc).__name__,
            },
        )
        return JSONResponse(
            error_body(
                "DEPENDENCY_UNAVAILABLE",
                "Analytics data is temporarily unavailable.",
                _request_id(request),
            ),
            status_code=503,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        message = (
            "Resource was not found."
            if exc.status_code == 404
            else "Request could not be completed."
        )
        return JSONResponse(
            error_body(code, message, _request_id(request)),
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception):
        logger.error(
            "Unhandled Analytics Service error",
            extra={
                "request_id": _request_id(request),
                "error_type": type(exc).__name__,
            },
        )
        return JSONResponse(
            error_body(
                "INTERNAL_ERROR",
                "An unexpected error occurred.",
                _request_id(request),
            ),
            status_code=500,
        )

    @app.get("/health", include_in_schema=False)
    async def health():
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    async def ready(session: AsyncSession = Depends(get_session)):
        transaction_read_only = await session.scalar(text("SHOW transaction_read_only"))
        if transaction_read_only != "on":
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Analytics database connection is not read-only.",
                503,
            )
        database_role = await session.scalar(text("SELECT current_user"))
        if database_role != "liv_analytics_service":
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Analytics database role is not configured correctly.",
                503,
            )
        await session.execute(text("SELECT 1"))
        for view_name in REQUIRED_VIEWS:
            await session.execute(text(f"SELECT * FROM {view_name} LIMIT 0"))
        return {"status": "ready"}

    return app


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid.uuid4()))


app = create_app()
