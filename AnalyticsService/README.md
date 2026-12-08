# LIV Analytics Service

Read-only property, complaint, booking, and platform reporting for OWNER and ADMIN users. The service is routed through the API Gateway on port 8006 and queries PostgreSQL analytics views only. It never writes operational data.

## Runtime and security

- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy async, and PostgreSQL.
- `DATABASE_URL` must use the restricted `liv_analytics_service` role. Every request runs in a PostgreSQL `READ ONLY` transaction; readiness verifies this mode.
- The service validates the Gateway-forwarded bearer JWT and separately requires `X-Internal-Service-Key`.
- Owner queries include the authenticated `owner_id` in SQL. Admin endpoints require the trusted `ADMIN` JWT role.
- The Gateway remains the public API origin and performs current account-status checks.
- Values from `.env.example` are placeholders. Local `.env` is ignored by Git; deployment injects the same runtime variable names.

## Local setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8006
```

Set `DATABASE_URL`, `INTERNAL_SERVICE_KEY`, `JWT_JWKS_URL`, and `JWT_ISSUER` to the environment-specific values before starting. Never use a database owner or Supabase service-role credential for `DATABASE_URL`.

## Database views and migrations

The six canonical views are provisioned by the platform database baseline:

- `analytics.v_property_review_summary`
- `analytics.v_property_complaint_summary`
- `analytics.v_owner_property_health`
- `analytics.v_platform_overview`
- `analytics.v_booking_conversion`
- `analytics.v_complaint_resolution_time`

The service migration adds three reporting views for date-bounded complaint cohorts, owner/property booking cohorts, and city-filtered property pages. It grants the analytics role `SELECT` on those views only. Apply migrations with a separate, temporary migration credential that owns the `analytics` schema and has the required source-table access:

```powershell
$env:MIGRATION_DATABASE_URL = "<temporary migration URL>"
alembic upgrade head
Remove-Item Env:MIGRATION_DATABASE_URL
```

URL-encode special characters in the connection string password (for example, `@` as `%40`).
Do not set the elevated migration URL as the runtime `DATABASE_URL`. Migrations are not run at application startup. A missing view or insufficient privilege makes `/ready` fail instead of returning partial metrics.

## API

All public paths are exposed by the Gateway under `/api/v1` and use the standard single-resource/list/error envelopes in `API_CONTRACTS.md`.

| Method and path | Role | Purpose |
|---|---|---|
| `GET /owner/analytics/overview` | OWNER | Owned-property ratings, freshness, period complaints, and booking conversion |
| `GET /owner/analytics/properties/{property_id}/health` | OWNER | Property health and period metrics; non-owned properties return `NOT_FOUND` |
| `GET /owner/analytics/complaints` | OWNER | Period complaint counts grouped by property, status, category, and priority |
| `GET /admin/analytics/overview` | ADMIN | Current platform snapshot and date-bounded metrics |
| `GET /admin/analytics/properties` | ADMIN | Paginated property health, optionally filtered by city/owner |
| `GET /admin/analytics/complaints` | ADMIN | Date-bounded counts grouped by category, priority, or status |
| `GET /admin/analytics/bookings` | ADMIN | Paginated booking-request-date cohorts |

Date-based endpoints accept `from_date` and `to_date` together as inclusive UTC calendar dates. If both are omitted, the response uses the last 30 UTC calendar days and returns the effective period. Supplying only one date or a reversed range returns `422 VALIDATION_ERROR`. Lists use `page` (default 1) and `page_size` (default 20, maximum 100).

`resolution_rate` is `(RESOLVED + USER_CONFIRMED) / all complaints in the period`, expressed as a 0–1 ratio. Complaint periods cohort on complaint `created_at`; average resolution hours is the created-to-resolved duration for records with a resolution timestamp. Booking cohorts use `requested_at`; conversion is payment-confirmed bookings divided by requests. `CONFIRMED` counts only after server-verified payment is persisted. Review averages are weighted by visible review count. Current freshness and lifetime snapshots are not presented as date-specific.

## Test and run

```powershell
pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8006
```

`/health` is a liveness check. `/ready` checks the database, read-only transaction mode, and all required analytics views. API documentation is enabled only in the development environment.
