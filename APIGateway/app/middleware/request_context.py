import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import Settings
from app.core.errors import error_body

ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
ALLOWED_HEADERS = {
    "authorization",
    "content-type",
    "x-request-id",
    "idempotency-key",
    "x-csrf-token",
}
COOKIE_PATHS = {
    "/api/v1/auth/csrf",
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
}


class RequestRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: int, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        events = self._events[key]
        cutoff = current - window
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= limit:
            return False
        events.append(current)
        if len(self._events) > 10000:
            for existing_key in list(self._events):
                if not self._events[existing_key] or self._events[existing_key][-1] <= cutoff:
                    self._events.pop(existing_key, None)
        return True


class RequestContextMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(self, request: Request, call_next):
        request_id = self._request_id(request.headers.get("x-request-id"))
        request.state.request_id = request_id
        origin = request.headers.get("origin")

        if request.method == "OPTIONS":
            response = self._preflight(request, origin, request_id)
        else:
            rate_limit = self._rate_limit(request)
            if rate_limit is not None:
                response = JSONResponse(
                    status_code=429,
                    content=error_body(
                        "RATE_LIMITED",
                        "Too many requests",
                        request_id,
                        {"retry_after_seconds": rate_limit},
                    ),
                    headers={"Retry-After": str(rate_limit)},
                )
            else:
                response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        self._append_vary_origin(response)
        if origin and origin in self._settings.allowed_origins_list:
            response.headers["Access-Control-Allow-Origin"] = origin
            if request.url.path in COOKIE_PATHS:
                response.headers["Access-Control-Allow-Credentials"] = "true"
            exposed = ["X-Request-ID"]
            if request.url.path in COOKIE_PATHS:
                exposed.append("X-CSRF-Token")
            response.headers["Access-Control-Expose-Headers"] = ", ".join(exposed)
        return response

    def _preflight(
        self,
        request: Request,
        origin: str | None,
        request_id: str,
    ) -> Response:
        method = request.headers.get("access-control-request-method", "").upper()
        requested_headers = {
            name.strip().lower()
            for name in request.headers.get("access-control-request-headers", "").split(",")
            if name.strip()
        }
        valid = (
            origin in self._settings.allowed_origins_list
            and method in ALLOWED_METHODS - {"OPTIONS"}
            and requested_headers.issubset(ALLOWED_HEADERS)
            and request.url.path.startswith("/api/v1/")
        )
        if not valid:
            return JSONResponse(
                status_code=403,
                content=error_body(
                    "FORBIDDEN",
                    "CORS preflight was not allowed",
                    request_id,
                ),
            )
        headers = {
            "Access-Control-Allow-Origin": origin or "",
            "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Request-ID, Idempotency-Key, X-CSRF-Token",
            "Access-Control-Max-Age": "600",
            "X-Request-ID": request_id,
        }
        if request.url.path in COOKIE_PATHS:
            headers["Access-Control-Allow-Credentials"] = "true"
        return Response(status_code=204, headers=headers)

    def _rate_limit(self, request: Request) -> int | None:
        path = request.url.path
        if not path.startswith("/api/v1/"):
            return None
        if path in {"/api/v1/payments/razorpay/webhook", "/api/v1/auth/csrf"}:
            return None
        method = request.method.upper()
        if path in {
            "/api/v1/auth/register",
            "/api/v1/auth/login",
            "/api/v1/auth/refresh",
        } and method == "POST":
            group = "auth:" + path
            limit = self._settings.rate_limit_auth_per_window
        elif method in {"POST", "PUT", "PATCH", "DELETE"}:
            group = "write"
            limit = self._settings.rate_limit_write_per_window
        else:
            return None
        host = request.client.host if request.client else "unknown"
        key = f"{host}:{group}"
        allowed = request.app.state.rate_limiter.allow(
            key,
            limit,
            self._settings.rate_limit_window_seconds,
        )
        return None if allowed else self._settings.rate_limit_window_seconds

    @staticmethod
    def _request_id(value: str | None) -> str:
        try:
            return str(uuid.UUID(value)) if value else str(uuid.uuid4())
        except (ValueError, TypeError, AttributeError):
            return str(uuid.uuid4())

    @staticmethod
    def _append_vary_origin(response: Response) -> None:
        current = response.headers.get("Vary", "")
        vary_items = [item.strip() for item in current.split(",") if item.strip()]
        if "Origin" not in vary_items:
            vary_items.append("Origin")
        response.headers["Vary"] = ", ".join(vary_items)


def install_request_context(app: FastAPI, settings: Settings) -> None:
    app.state.rate_limiter = RequestRateLimiter()
    app.add_middleware(RequestContextMiddleware, settings=settings)
