import asyncio
import hmac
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
from app.integrations.supabase_storage import SupabaseStorage
from app.security.auth import JwtVerifier
from app.services.inventory_service import InventoryService
from app.services.idempotency import cleanup_expired_idempotency_keys
from app.services.media_service import MediaService
from app.services.property_service import PropertyService

logger = logging.getLogger(__name__)


async def _inventory_cleanup_loop(app: FastAPI) -> None:
    while True:
        await asyncio.sleep(app.state.settings.inventory_cleanup_interval_seconds)
        async with app.state.session_factory() as session:
            try:
                await app.state.inventory_service.expire_holds(
                    session,
                    app.state.settings.inventory_cleanup_batch_size,
                )
            except (AppError, SQLAlchemyError):
                logger.exception("Inventory reservation cleanup failed")


async def _media_cleanup_loop(app: FastAPI) -> None:
    while True:
        await asyncio.sleep(app.state.settings.media_cleanup_interval_seconds)
        async with app.state.session_factory() as session:
            try:
                await cleanup_expired_idempotency_keys(
                    session,
                    app.state.settings.media_cleanup_batch_size,
                )
            except (AppError, SQLAlchemyError):
                logger.exception("Expired idempotency cleanup failed")

            try:
                await app.state.media_service.cleanup_unfinalized_objects(
                    session,
                    app.state.settings.media_cleanup_batch_size,
                )
            except (AppError, SQLAlchemyError):
                logger.exception("Unfinalized media cleanup failed")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_session_factory(settings)
        http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.supabase_http_timeout_seconds)
        )
        storage = SupabaseStorage(settings, http_client)
        inventory_service = InventoryService(settings.inventory_hold_minutes)
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.http_client = http_client
        app.state.storage = storage
        app.state.jwt_verifier = JwtVerifier(settings, http_client)
        app.state.inventory_service = inventory_service
        app.state.media_service = MediaService(settings, storage)
        app.state.property_service = PropertyService(settings, storage, inventory_service)
        tasks = [
            asyncio.create_task(_inventory_cleanup_loop(app), name="inventory-cleanup"),
            asyncio.create_task(_media_cleanup_loop(app), name="media-cleanup"),
        ]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title="LIV Property Service",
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
            if not _constant_time_equal(supplied, settings.internal_service_key):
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

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            error_body(exc.code, exc.message, _request_id(request), exc.details),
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

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        logger.info("Property database constraint rejected a write", extra={"request_id": _request_id(request)})
        return JSONResponse(
            error_body(
                "STATE_CONFLICT",
                "The requested change conflicts with existing property data.",
                _request_id(request),
            ),
            status_code=409,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError):
        logger.exception("Property database operation failed", extra={"request_id": _request_id(request)})
        return JSONResponse(
            error_body(
                "DEPENDENCY_UNAVAILABLE",
                "Property data is temporarily unavailable.",
                _request_id(request),
            ),
            status_code=503,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        message = "Resource was not found." if exc.status_code == 404 else "Request could not be completed."
        return JSONResponse(
            error_body(code, message, _request_id(request)),
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled Property Service error", extra={"request_id": _request_id(request)})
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
    async def ready(request: Request):
        async with request.app.state.session_factory() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ready"}

    return app


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid.uuid4()))


def _constant_time_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


app = create_app()
