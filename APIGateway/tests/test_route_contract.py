import pytest

from app.proxy.routes import resolve_route

PROPERTY_ID = "7e4c236b-5775-4db4-b05b-10470c6fe83a"
BOOKING_ID = "82c24b16-57f3-4f3d-b8cc-98c471194152"
COMPLAINT_ID = "3826ad91-3294-4e56-a29e-3c005bfbec45"
REVIEW_ID = "7b2c94b0-d660-413a-b169-f4792500f922"
ROOM_ID = "d4750102-4c36-48f5-991c-e5cd22a73fa1"

ROUTE_CASES = [
    ("POST", "/auth/register", "auth", None),
    ("POST", "/auth/login", "auth", None),
    ("GET", "/auth/csrf", "auth", None),
    ("POST", "/auth/refresh", "auth", None),
    ("POST", "/auth/logout", "auth", None),
    ("GET", "/auth/me", "auth", {"TENANT", "OWNER", "ADMIN"}),
    ("PATCH", "/auth/me", "auth", {"TENANT", "OWNER", "ADMIN"}),
    ("GET", "/admin/users", "auth", {"ADMIN"}),
    ("PATCH", f"/admin/users/{PROPERTY_ID}/status", "auth", {"ADMIN"}),
    ("GET", "/properties", "property", None),
    ("POST", "/visits", "property", None),
    ("GET", "/properties/discovery", "property", None),
    ("POST", "/properties", "property", {"OWNER"}),
    ("GET", f"/properties/{PROPERTY_ID}", "property", None),
    ("PATCH", f"/properties/{PROPERTY_ID}", "property", {"OWNER"}),
    ("DELETE", f"/properties/{PROPERTY_ID}", "property", {"OWNER"}),
    ("POST", f"/properties/{PROPERTY_ID}/publish", "property", {"OWNER"}),
    ("GET", f"/properties/{PROPERTY_ID}/rooms", "property", None),
    ("POST", f"/properties/{PROPERTY_ID}/rooms", "property", {"OWNER"}),
    ("GET", f"/rooms/{ROOM_ID}", "property", None),
    ("PATCH", f"/rooms/{ROOM_ID}", "property", {"OWNER"}),
    ("GET", "/amenities", "property", None),
    ("GET", "/owner/properties", "property", {"OWNER"}),
    ("GET", "/owner/inventory", "property", {"OWNER"}),
    ("PUT", f"/properties/{PROPERTY_ID}/saved", "property", {"TENANT"}),
    ("DELETE", f"/properties/{PROPERTY_ID}/saved", "property", {"TENANT"}),
    ("GET", "/saved-properties", "property", {"TENANT"}),
    ("POST", f"/properties/{PROPERTY_ID}/images/upload-url", "property", {"OWNER"}),
    ("POST", f"/properties/{PROPERTY_ID}/images", "property", {"OWNER"}),
    ("POST", f"/rooms/{ROOM_ID}/images/upload-url", "property", {"OWNER"}),
    ("POST", f"/rooms/{ROOM_ID}/images", "property", {"OWNER"}),
    ("GET", "/admin/properties", "property", {"ADMIN"}),
    ("GET", f"/admin/properties/{PROPERTY_ID}", "property", {"ADMIN"}),
    ("PATCH", f"/admin/properties/{PROPERTY_ID}/listing-status", "property", {"ADMIN"}),
    ("POST", "/bookings", "booking", {"TENANT"}),
    ("GET", "/bookings", "booking", {"TENANT", "OWNER", "ADMIN"}),
    ("GET", f"/bookings/{BOOKING_ID}", "booking", {"TENANT", "OWNER", "ADMIN"}),
    ("POST", f"/bookings/{BOOKING_ID}/approve", "booking", {"OWNER"}),
    ("POST", f"/bookings/{BOOKING_ID}/reject", "booking", {"OWNER"}),
    ("POST", f"/bookings/{BOOKING_ID}/payment-order", "booking", {"TENANT"}),
    ("POST", "/payments/razorpay/verify", "booking", {"TENANT"}),
    ("POST", "/payments/razorpay/webhook", "booking", None),
    ("POST", f"/bookings/{BOOKING_ID}/move-in", "booking", {"OWNER", "ADMIN"}),
    ("POST", f"/bookings/{BOOKING_ID}/complete", "booking", {"OWNER", "ADMIN"}),
    ("POST", f"/bookings/{BOOKING_ID}/cancel", "booking", {"TENANT", "OWNER", "ADMIN"}),
    ("GET", "/owner/bookings", "booking", {"OWNER"}),
    ("GET", "/admin/bookings", "booking", {"ADMIN"}),
    ("POST", "/complaints", "complaint", {"TENANT"}),
    ("GET", "/complaints", "complaint", {"TENANT", "OWNER", "ADMIN"}),
    ("GET", f"/complaints/{COMPLAINT_ID}", "complaint", {"TENANT", "OWNER", "ADMIN"}),
    ("POST", f"/complaints/{COMPLAINT_ID}/acknowledge", "complaint", {"OWNER", "ADMIN"}),
    ("POST", f"/complaints/{COMPLAINT_ID}/confirm", "complaint", {"TENANT", "ADMIN"}),
    ("POST", f"/complaints/{COMPLAINT_ID}/classification/retry", "complaint", {"OWNER", "ADMIN"}),
    ("POST", f"/complaints/{COMPLAINT_ID}/attachments/upload-url", "complaint", {"TENANT", "OWNER", "ADMIN"}),
    ("POST", f"/complaints/{COMPLAINT_ID}/attachments", "complaint", {"TENANT", "OWNER", "ADMIN"}),
    ("GET", "/admin/complaints", "complaint", {"ADMIN"}),
    ("GET", f"/admin/complaints/{COMPLAINT_ID}", "complaint", {"ADMIN"}),
    ("POST", "/reviews", "complaint", {"TENANT"}),
    ("GET", f"/reviews/booking/{BOOKING_ID}", "complaint", {"TENANT"}),
    ("PATCH", f"/reviews/{REVIEW_ID}", "complaint", {"TENANT"}),
    ("GET", f"/properties/{PROPERTY_ID}/reviews", "complaint", None),
    ("GET", "/preferences/me", "matching", {"TENANT"}),
    ("PUT", "/preferences/me", "matching", {"TENANT"}),
    ("POST", "/matching/runs", "matching", {"TENANT"}),
    ("GET", f"/matching/runs/{PROPERTY_ID}", "matching", {"TENANT"}),
    ("GET", f"/matching/runs/{PROPERTY_ID}/results", "matching", {"TENANT"}),
    ("GET", "/owner/analytics/overview", "analytics", {"OWNER"}),
    ("GET", f"/owner/analytics/properties/{PROPERTY_ID}/health", "analytics", {"OWNER"}),
    ("GET", "/owner/analytics/complaints", "analytics", {"OWNER"}),
    ("GET", "/admin/analytics/overview", "analytics", {"ADMIN"}),
    ("GET", "/admin/analytics/properties", "analytics", {"ADMIN"}),
    ("GET", "/admin/analytics/complaints", "analytics", {"ADMIN"}),
    ("GET", "/admin/analytics/bookings", "analytics", {"ADMIN"}),
]


@pytest.mark.parametrize(("method", "path", "service", "roles"), ROUTE_CASES)
def test_documented_route_has_expected_service_and_role_policy(method, path, service, roles):
    rule = resolve_route(path, method)

    assert rule is not None
    assert rule.service == service
    assert rule.roles == (frozenset(roles) if roles is not None else None)


@pytest.mark.parametrize(
    "path",
    [
        f"/properties/{PROPERTY_ID}",
        f"/properties/{PROPERTY_ID}/rooms",
        f"/rooms/{ROOM_ID}",
    ],
)
def test_public_property_reads_accept_optional_authentication(path):
    assert resolve_route(path, "GET").optional_auth is True
    assert resolve_route("/properties", "GET").optional_auth is False


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/internal/users/any/authorization-context"),
        ("GET", "/not-a-contract-route"),
        ("DELETE", "/amenities"),
        ("GET", "/auth/register"),
        ("PATCH", "/payments/razorpay/webhook"),
        ("PATCH", "/admin/users"),
        ("GET", "/admin/users/any/status"),
        ("GET", "/admin/bookings/any"),
        ("GET", "/admin/analytics"),
        ("POST", "/matching/runs/any"),
        ("GET", "/owner/analytics"),
        ("GET", "/admin/properties/any/listing-status"),
    ],
)
def test_undocumented_methods_and_internal_routes_are_not_routable(method, path):
    assert resolve_route(path, method) is None
