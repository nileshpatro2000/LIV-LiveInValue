import logging
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router as api_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_body
from app.core.logging import configure_logging
from app.middleware.request_context import install_request_context
from app.security.jwt_verifier import JwksProvider

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    config = settings or get_settings()
    configure_logging(config.log_level)
    timeout = httpx.Timeout(
        connect=config.http_connect_timeout_seconds,
        read=config.http_read_timeout_seconds,
        write=config.http_write_timeout_seconds,
        pool=config.http_pool_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        client = httpx.AsyncClient(timeout=timeout, transport=transport)
        app.state.settings = config
        app.state.http_client = client
        app.state.jwks_provider = JwksProvider(config, client)
        try:
            yield
        finally:
            await client.aclose()

    app = FastAPI(
        title="LIV API Gateway",
        version="1.0.0",
        debug=config.debug,
        docs_url="/docs" if config.debug else None,
        redoc_url=None,
        openapi_url="/openapi.json" if config.debug else None,
        lifespan=lifespan,
    )
    install_request_context(app, config)
    app.include_router(api_router)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                exc.code,
                exc.message,
                getattr(request.state, "request_id", str(uuid.uuid4())),
                exc.details,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        fields = [
            {
                "field": ".".join(str(part) for part in error.get("loc", ())),
                "message": error.get("msg", "Invalid value"),
                "code": error.get("type", "validation_error"),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body(
                "VALIDATION_ERROR",
                "Request validation failed",
                getattr(request.state, "request_id", str(uuid.uuid4())),
                {"fields": fields},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        message = "Route not found" if exc.status_code == 404 else "Request could not be completed"
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                code,
                message,
                getattr(request.state, "request_id", str(uuid.uuid4())),
            ),
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled Gateway request failure",
            extra={
                "request_id": getattr(request.state, "request_id", ""),
                "action": "gateway_request",
                "path": request.url.path,
                "method": request.method,
                "outcome": type(exc).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            content=error_body(
                "INTERNAL_ERROR",
                "An unexpected error occurred",
                getattr(request.state, "request_id", str(uuid.uuid4())),
            ),
        )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        logger.info(
            "Gateway request completed",
            extra={
                "request_id": getattr(request.state, "request_id", ""),
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    async def ready() -> dict[str, str]:
        return {"status": "ready"}

    return app


app = create_app()
