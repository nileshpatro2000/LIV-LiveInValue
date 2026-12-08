from http.cookies import SimpleCookie
from typing import Any

import httpx
from fastapi import Request, Response

from app.core.config import Settings
from app.core.errors import AppError, error_body
from app.proxy.routes import RouteRule
from app.security.jwt_verifier import Principal

FORWARDED_REQUEST_HEADERS = {"accept", "content-type", "idempotency-key"}
SAFE_RESPONSE_HEADERS = {"cache-control", "content-type", "retry-after", "www-authenticate"}
READ_RETRY_STATUSES = {502, 503, 504}


def _request_headers(request: Request, principal: Principal | None, service: str) -> dict[str, str]:
    headers = {
        "X-Request-ID": request.state.request_id,
        "X-Internal-Service-Key": request.app.state.settings.internal_service_key,
    }
    for name, value in request.headers.items():
        if name.lower() in FORWARDED_REQUEST_HEADERS:
            headers[name] = value
    if (
        service == "booking"
        and request.url.path == "/api/v1/payments/razorpay/webhook"
        and request.headers.get("x-razorpay-signature")
    ):
        headers["X-Razorpay-Signature"] = request.headers["x-razorpay-signature"]
    if principal is not None:
        headers["Authorization"] = f"Bearer {principal.access_token}"
    if service == "auth" and request.url.path.startswith("/api/v1/auth/"):
        refresh_token = request.cookies.get("liv_refresh")
        if refresh_token:
            cookies = SimpleCookie()
            cookies["liv_refresh"] = refresh_token
            headers["Cookie"] = cookies.output(header="", sep=";").strip()
    return headers


async def forward_request(
    request: Request,
    rule: RouteRule,
    principal: Principal | None,
    client: httpx.AsyncClient,
    settings: Settings,
) -> Response:
    service_base = settings.service_urls[rule.service]
    downstream_path = request.url.path.removeprefix("/api/v1")
    target_url = f"{service_base}/api/v1{downstream_path}"
    query = request.url.query
    if query:
        target_url = f"{target_url}?{query}"
    content = await request.body()
    headers = _request_headers(request, principal, rule.service)

    attempts = 2 if request.method == "GET" else 1
    downstream: httpx.Response | None = None
    for attempt in range(attempts):
        try:
            downstream = await client.request(
                request.method,
                target_url,
                headers=headers,
                content=content if content else None,
            )
        except httpx.TimeoutException as exc:
            if attempt + 1 < attempts:
                continue
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "The requested service timed out",
                504,
            ) from exc
        except httpx.HTTPError as exc:
            if attempt + 1 < attempts:
                continue
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "The requested service is unavailable",
                503,
            ) from exc
        if downstream.status_code in READ_RETRY_STATUSES and attempt + 1 < attempts:
            continue
        break

    if downstream is None:
        raise AppError("DEPENDENCY_UNAVAILABLE", "The requested service is unavailable", 503)

    response_body = downstream.content
    content_type = downstream.headers.get("content-type", "")
    if downstream.is_error:
        response_body = _normalized_downstream_error(
            downstream,
            request.state.request_id,
        )
        content_type = "application/json"
    response = Response(
        content=response_body,
        status_code=downstream.status_code,
        media_type=None,
    )
    if content_type:
        response.headers["Content-Type"] = content_type
    for name in SAFE_RESPONSE_HEADERS - {"content-type"}:
        value = downstream.headers.get(name)
        if value:
            response.headers[name] = value
    response.headers["X-Request-ID"] = request.state.request_id
    for cookie in downstream.headers.get_list("set-cookie"):
        response.raw_headers.append((b"set-cookie", cookie.encode("latin-1")))
    _update_csrf_cookies(request, response, settings, downstream)
    return response


def _normalized_downstream_error(response: httpx.Response, request_id: str) -> bytes:
    try:
        payload: Any = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        source = payload["error"]
        code = source.get("code")
        message = source.get("message")
        details = source.get("details")
        if isinstance(code, str) and isinstance(message, str):
            return _json_bytes(
                error_body(
                    code,
                    message,
                    request_id,
                    details if isinstance(details, dict) else {},
                )
            )

    status_mapping = {
        401: ("UNAUTHENTICATED", "Authentication is required"),
        403: ("FORBIDDEN", "The request is not permitted"),
        404: ("NOT_FOUND", "The requested resource was not found"),
        409: ("STATE_CONFLICT", "The request conflicts with the resource state"),
        422: ("VALIDATION_ERROR", "Request validation failed"),
        429: ("RATE_LIMITED", "Too many requests"),
    }
    if response.status_code in status_mapping:
        code, message = status_mapping[response.status_code]
        details: dict[str, Any] = {}
    else:
        code = "DEPENDENCY_UNAVAILABLE" if response.status_code >= 500 else "HTTP_ERROR"
        message = "A dependent service could not complete the request" if response.status_code >= 500 else "The request could not be completed"
        details = {}
    return _json_bytes(error_body(code, message, request_id, details))


def _json_bytes(payload: dict[str, Any]) -> bytes:
    import json

    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def _update_csrf_cookies(
    request: Request,
    response: Response,
    settings: Settings,
    downstream: httpx.Response,
) -> None:
    path = request.url.path
    has_refresh_cookie = any(
        cookie.split("=", 1)[0].strip() == "liv_refresh"
        for cookie in downstream.headers.get_list("set-cookie")
    )
    successful = downstream.status_code < 400
    if path == "/api/v1/auth/refresh" and downstream.status_code in {401, 403}:
        _delete_csrf_cookie(response, settings)
    elif path in {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh"}:
        if successful and has_refresh_cookie:
            from secrets import token_urlsafe

            token = token_urlsafe(32)
            _set_csrf_cookie(response, token, settings)
            response.headers["X-CSRF-Token"] = token
    elif path == "/api/v1/auth/logout" and successful:
        _delete_csrf_cookie(response, settings)


def _cookie_attributes(settings: Settings) -> str:
    secure = "; Secure" if settings.refresh_cookie_secure else ""
    same_site = settings.refresh_cookie_samesite.capitalize()
    return f"; Path=/api/v1/auth; SameSite={same_site}{secure}"


def _set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    attributes = _cookie_attributes(settings)
    response.raw_headers.append(
        (b"set-cookie", f"liv_csrf={token}{attributes}".encode("latin-1"))
    )


def _delete_csrf_cookie(response: Response, settings: Settings) -> None:
    attributes = _cookie_attributes(settings)
    response.raw_headers.append(
        (b"set-cookie", f"liv_csrf=; Max-Age=0{attributes}".encode("latin-1"))
    )
