# LIV Property Service

FastAPI service for property and room management, search, saved properties, private image storage, and booking inventory commands.

## Local run

1. Copy `.env.example` to `.env` and set the service's Supabase/PostgreSQL and internal-service credentials. The existing ignored `.env` can be used locally; do not copy it into source control.
2. Create and activate a Python 3.12 virtual environment, then install `requirements.txt`.
3. Run `uvicorn app.main:app --reload --host 127.0.0.1 --port 8002`.
4. The Gateway calls this service with `X-Internal-Service-Key`; protected public endpoints also receive the original Supabase bearer JWT. Do not expose this service directly to the browser.

Render injects environment variables using the same names as the local `.env`; the service does not depend on a local env file at runtime. Keep `SUPABASE_SECRET_KEY`, the database URL, and `INTERNAL_SERVICE_KEY` in backend-only environment settings, never in React/Vite variables.

## Provisioned database

The shared Supabase platform baseline creates the `property` schema, enums, tables, and views. This service deliberately does not call `create_all()` or mutate the shared schema at startup. Run Alembic with a protected deployment-only `MIGRATION_DATABASE_URL` that can maintain the schema version table; the first migration verifies the platform baseline instead of recreating its tables. Keep that migration credential out of the running service's environment.

Search includes visible review averages from `analytics.v_property_review_summary`. The property service database role needs only:

```sql
GRANT USAGE ON SCHEMA analytics TO liv_property_service;
GRANT SELECT ON analytics.v_property_review_summary TO liv_property_service;
```

Apply these grants as the database administrator if they have not already been applied. Do not grant the service access to complaint source tables.

## Image upload and display

The `property-media` bucket is private. The owner asks the API for a short-lived signed upload URL, uploads the file directly to Supabase Storage with `PUT` and the matching `Content-Type`, then calls the finalize endpoint. Finalization checks the generated owner/target path, actual object size, and Storage MIME metadata before saving image metadata. Since the browser uploads directly to Supabase, verify that Storage accepts the local React origin and the deployed Vercel origin; Gateway CORS does not govern that separate request.

PostgreSQL stores the Storage `storage_path`, not a permanent public URL or expiring signed URL. Property/room reads issue short-lived signed read URLs (`SIGNED_URL_EXPIRES_SECONDS`) for the React client to display. The client must not receive the Supabase secret key. Unfinalized objects are removed after the configured retention window by a bounded cleanup task.

Configure the private bucket to permit JPEG, PNG, and WebP up to 10 MiB. The service applies its own size and MIME checks in addition to the bucket policy.

## API and inventory behavior

- Public routes use the `/api/v1` prefix; service-to-service inventory routes use `/internal` and are protected by the internal key.
- Portal and published property/room page views are recorded once per page-view event. The event stores only a random event key, optional property ID, and timestamp; no visitor identity, IP, cookie, or session data is retained. The Property Service role can insert events, while Analytics reads only approved aggregate views.
- Owner/admin/tenant roles come from verified Supabase `app_metadata`; request bodies cannot choose identity or role.
- `available_beds` is always computed as `total_beds - occupied_beds - reserved_beds`.
- Inventory writes lock the room row, reserve beds atomically, and make retries idempotent by `booking_id`. Expired holds are processed lazily and by a bounded background job.
- Payment holds are limited to the configured 30-minute window; paid/confirmed holds no longer expire automatically.
- Freshness uses property and room verification timestamps (0–30 days `FRESH`, 31–45 days `NEEDS_UPDATE`, otherwise `STALE`).
- CORS is intentionally handled by the API Gateway, not this service.

## Checks

Run `pytest` from this folder. Tests do not create persistent Supabase rows or Storage objects.
