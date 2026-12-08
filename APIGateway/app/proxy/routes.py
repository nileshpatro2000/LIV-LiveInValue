import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RouteRule:
    pattern: re.Pattern[str]
    service: str
    methods: frozenset[str]
    roles: frozenset[str] | None = None
    optional_auth: bool = False

    def matches(self, path: str, method: str) -> bool:
        return method in self.methods and self.pattern.fullmatch(path) is not None


AUTHENTICATED = frozenset({"TENANT", "OWNER", "ADMIN"})
TENANT = frozenset({"TENANT"})
OWNER = frozenset({"OWNER"})
ADMIN = frozenset({"ADMIN"})
OWNER_ADMIN = frozenset({"OWNER", "ADMIN"})
TENANT_ADMIN = frozenset({"TENANT", "ADMIN"})


def _rule(
    pattern: str,
    service: str,
    methods: frozenset[str],
    roles: frozenset[str] | None = None,
    optional_auth: bool = False,
) -> RouteRule:
    return RouteRule(re.compile(pattern), service, methods, roles, optional_auth)


ROUTE_RULES = [
    _rule(r"/auth/(register|login|refresh|logout)", "auth", frozenset({"POST"})),
    _rule(r"/auth/csrf", "auth", frozenset({"GET"})),
    _rule(r"/auth/me", "auth", frozenset({"GET", "PATCH"}), AUTHENTICATED),
    _rule(r"/admin/users", "auth", frozenset({"GET"}), ADMIN),
    _rule(r"/admin/users/[^/]+/status", "auth", frozenset({"PATCH"}), ADMIN),
    _rule(r"/properties/[^/]+/reviews", "complaint", frozenset({"GET"})),
    _rule(r"/reviews", "complaint", frozenset({"POST"}), TENANT),
    _rule(r"/reviews/booking/[^/]+", "complaint", frozenset({"GET"}), TENANT),
    _rule(r"/reviews/[^/]+", "complaint", frozenset({"PATCH"}), TENANT),
    _rule(r"/admin/complaints(?:/[^/]+)?", "complaint", frozenset({"GET"}), ADMIN),
    _rule(r"/complaints", "complaint", frozenset({"POST"}), TENANT),
    _rule(r"/complaints/[^/]+", "complaint", frozenset({"GET"}), AUTHENTICATED),
    _rule(r"/complaints/[^/]+/(?:attachments|attachments/upload-url)", "complaint", frozenset({"POST"}), AUTHENTICATED),
    _rule(r"/complaints/[^/]+/classification/retry", "complaint", frozenset({"POST"}), OWNER_ADMIN),
    _rule(r"/complaints/[^/]+/(?:acknowledge|start|resolve)", "complaint", frozenset({"POST"}), OWNER_ADMIN),
    _rule(r"/complaints/[^/]+/(?:confirm|reopen)", "complaint", frozenset({"POST"}), TENANT_ADMIN),
    _rule(r"/complaints", "complaint", frozenset({"GET"}), AUTHENTICATED),
    _rule(r"/admin/bookings", "booking", frozenset({"GET"}), ADMIN),
    _rule(r"/owner/bookings", "booking", frozenset({"GET"}), OWNER),
    _rule(r"/payments/razorpay/webhook", "booking", frozenset({"POST"})),
    _rule(r"/payments/razorpay/verify", "booking", frozenset({"POST"}), TENANT),
    _rule(r"/bookings", "booking", frozenset({"POST"}), TENANT),
    _rule(r"/bookings/[^/]+/(?:approve|reject)", "booking", frozenset({"POST"}), OWNER),
    _rule(r"/bookings/[^/]+/payment-order", "booking", frozenset({"POST"}), TENANT),
    _rule(r"/bookings/[^/]+/(?:move-in|complete)", "booking", frozenset({"POST"}), OWNER_ADMIN),
    _rule(r"/bookings/[^/]+/cancel", "booking", frozenset({"POST"}), AUTHENTICATED),
    _rule(r"/bookings(?:/[^/]+)?", "booking", frozenset({"GET"}), AUTHENTICATED),
    _rule(r"/preferences/me", "matching", frozenset({"GET", "PUT"}), TENANT),
    _rule(r"/matching/runs", "matching", frozenset({"POST"}), TENANT),
    _rule(r"/matching/runs/[^/]+(?:/results)?", "matching", frozenset({"GET"}), TENANT),
    _rule(r"/owner/analytics/(?:overview|properties/[^/]+/health|complaints)", "analytics", frozenset({"GET"}), OWNER),
    _rule(r"/admin/analytics/(?:overview|properties|complaints|bookings)", "analytics", frozenset({"GET"}), ADMIN),
    _rule(r"/visits", "property", frozenset({"POST"})),
    _rule(r"/admin/properties", "property", frozenset({"GET"}), ADMIN),
    _rule(r"/admin/properties/[^/]+", "property", frozenset({"GET"}), ADMIN),
    _rule(r"/admin/properties/[^/]+/listing-status", "property", frozenset({"PATCH"}), ADMIN),
    _rule(r"/owner/(?:properties|inventory)", "property", frozenset({"GET"}), OWNER),
    _rule(r"/saved-properties", "property", frozenset({"GET"}), TENANT),
    _rule(r"/properties/discovery", "property", frozenset({"GET"})),
    _rule(r"/properties/[^/]+/saved", "property", frozenset({"PUT", "DELETE"}), TENANT),
    _rule(r"/properties/[^/]+/(?:publish|images(?:/upload-url)?)", "property", frozenset({"POST"}), OWNER),
    _rule(r"/rooms/[^/]+/images(?:/upload-url)?", "property", frozenset({"POST"}), OWNER),
    _rule(r"/properties/[^/]+/rooms", "property", frozenset({"GET"}), optional_auth=True),
    _rule(r"/properties/[^/]+/rooms", "property", frozenset({"POST"}), OWNER),
    _rule(r"/properties/[^/]+", "property", frozenset({"GET"}), optional_auth=True),
    _rule(r"/properties/[^/]+", "property", frozenset({"PATCH", "DELETE"}), OWNER),
    _rule(r"/properties", "property", frozenset({"GET"})),
    _rule(r"/properties", "property", frozenset({"POST"}), OWNER),
    _rule(r"/rooms/[^/]+", "property", frozenset({"GET"}), optional_auth=True),
    _rule(r"/rooms/[^/]+", "property", frozenset({"PATCH"}), OWNER),
    _rule(r"/amenities", "property", frozenset({"GET"})),
]


def resolve_route(path: str, method: str) -> RouteRule | None:
    for rule in ROUTE_RULES:
        if rule.matches(path, method):
            return rule
    return None
