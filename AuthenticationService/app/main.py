import logging
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import root_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.db.session import create_session_factory
from app.integrations.supabase_auth import SupabaseAuthClient
from app.middleware.internal_key import internal_key_is_valid

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()
    configure_logging(config.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        timeout = httpx.Timeout(config.supabase_timeout_seconds)
        http_client = httpx.AsyncClient(timeout=timeout)
        engine, session_factory = create_session_factory(config)
        app.state.settings = config
        app.state.http_client = http_client
        app.state.supabase_auth = SupabaseAuthClient(config, http_client)
        app.state.engine = engine
        app.state.session_factory = session_factory
        try:
            yield
        finally:
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title="LIV Authentication Service",
        version="1.0.0",
        debug=config.debug,
        docs_url="/docs" if config.debug else None,
        redoc_url=None,
        openapi_url="/openapi.json" if config.debug else None,
        lifespan=lifespan,
    )
    app.include_router(root_router)

    @app.middleware("http")
    async def request_and_internal_auth(request: Request, call_next):
        incoming_id = request.headers.get("X-Request-ID", "")
        try:
            request_id = str(uuid.UUID(incoming_id)) if incoming_id else str(uuid.uuid4())
        except ValueError:
            request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        if request.url.path not in {"/health", "/ready"} and not internal_key_is_valid(
            request.headers.get("X-Internal-Service-Key"),
            config.internal_service_key,
        ):
            response = JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": "INTERNAL_SERVICE_UNAUTHORIZED",
                        "message": "Valid internal service authentication is required",
                        "details": {},
                        "request_id": request_id,
                    }
                },
            )
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in error.get("loc", ())),
                "message": error.get("msg", "Invalid value"),
                "code": error.get("type", "validation_error"),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": {"fields": details},
                    "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        message = "Route not found" if exc.status_code == 404 else "Request could not be completed"
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "details": {},
                    "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled request failure",
            extra={
                "request_id": getattr(request.state, "request_id", ""),
                "action": "request",
                "outcome": type(exc).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred",
                    "details": {},
                    "request_id": getattr(request.state, "request_id", str(uuid.uuid4())),
                }
            },
        )

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"], response_model=None)
    async def ready(request: Request) -> JSONResponse | dict[str, str]:
        try:
            async with request.app.state.session_factory() as session:
                await session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse(status_code=503, content={"status": "not_ready"})
        return {"status": "ready"}

    return app


app = create_app()
