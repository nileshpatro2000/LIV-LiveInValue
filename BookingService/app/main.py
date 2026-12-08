import logging
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_body
from app.core.logging import configure_logging
from app.db.session import create_session_factory
from app.integrations.property_client import PropertyClient
from app.integrations.razorpay_client import RazorpayClient
from app.security.auth import JwtVerifier
from app.services.booking_service import BookingService

logger = logging.getLogger(__name__)


def _constant_time_equal(supplied: str, expected: str) -> bool:
    import hmac

    return hmac.compare_digest(supplied.encode(), expected.encode())


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()
    configure_logging(config.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_session_factory(config)
        http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(config.http_timeout_seconds),
            follow_redirects=False,
        )
        property_client = PropertyClient(config, http_client)
        provider = RazorpayClient(config, http_client)
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.http_client = http_client
        app.state.jwt_verifier = JwtVerifier(config, http_client)
        app.state.booking_service = BookingService(config, property_client, provider)
        try:
            yield
        finally:
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title="LIV Booking Service",
        version="1.0.0",
        debug=config.debug,
        docs_url="/docs" if config.app_environment == "development" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if config.app_environment == "development" else None,
        lifespan=lifespan,
    )
    app.state.settings = config
    app.include_router(router)

    @app.middleware("http")
    async def request_context_and_internal_auth(request: Request, call_next):
        try:
            request_id = str(uuid.UUID(request.headers.get("X-Request-ID", "")))
        except ValueError:
            request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        if request.url.path not in {"/health", "/ready"} and not _constant_time_equal(
            request.headers.get("X-Internal-Service-Key", ""),
            config.internal_service_key,
        ):
            response = JSONResponse(
                error_body("UNAUTHENTICATED", "Service authentication is required.", request_id),
                status_code=401,
            )
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            error_body(exc.code, exc.message, request.state.request_id, exc.details),
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        fields = [
            {"field": ".".join(str(item) for item in error["loc"]), "message": error["msg"]}
            for error in exc.errors()
        ]
        return JSONResponse(
            error_body(
                "VALIDATION_ERROR",
                "Request validation failed.",
                request.state.request_id,
                {"fields": fields},
            ),
            status_code=422,
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        logger.info("Booking database constraint rejected a write", extra={"request_id": request.state.request_id})
        return JSONResponse(
            error_body("STATE_CONFLICT", "The requested change conflicts with existing booking data.", request.state.request_id),
            status_code=409,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError):
        logger.exception("Booking database operation failed", extra={"request_id": request.state.request_id})
        return JSONResponse(
            error_body(
                "DEPENDENCY_UNAVAILABLE",
                "Booking data is temporarily unavailable.",
                request.state.request_id,
            ),
            status_code=503,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            error_body("HTTP_ERROR", str(exc.detail), request.state.request_id),
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled Booking Service error", extra={"request_id": request.state.request_id})
        return JSONResponse(
            error_body("INTERNAL_ERROR", "An unexpected error occurred.", request.state.request_id),
            status_code=500,
        )

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(request: Request):
        try:
            async with request.app.state.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Database is not ready.", 503) from exc
        return {"status": "ready", "service": config.app_name}

    return app


app = create_app()
