# LIV RecommendationService

RecommendationService owns tenant search preferences, explainable room matching, and complaint classification. It does not write PropertyService data. Candidate listings are fetched from PropertyService's authenticated `/internal/search-candidates` endpoint.

## Requirements and local setup

Use Python 3.12 for production-compatible local development. Copy `.env.example` to `.env`, set the database URL, internal service key, PropertyService URL, and Supabase JWT JWKS/issuer values, then:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python training\evaluate_classifier.py
python training\train_classifier.py
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8005
```

`GET /health` is a liveness check and `GET /ready` checks database connectivity. Non-health routes require `X-Internal-Service-Key`; public user routes also require a verified Supabase bearer JWT whose `app_metadata.role` is `TENANT`.

The local `.env` is ignored by Git. Render should inject the same variable names as `.env.example`. `MIGRATION_DATABASE_URL`, when provided, is used only by Alembic.

## Database migration

The Intelligence schema is provisioned by the shared database setup. The first Alembic migration verifies all eight owned tables, required columns, and shared enum types; it does not recreate or alter those tables. It seeds the baseline configuration only when the configuration table is completely empty. If a configuration exists but none is active, or if an active configuration has unexpected weights, the migration stops and reports the state for deliberate resolution.

The baseline version is `baseline-v1` with fixed server-owned weights: budget 30, location 25, room type 15, amenities 15, availability 10, rating 3, freshness 2. Preferences APIs do not accept weights, and runtime code only reads the active configuration.

## API

Public routes are intended to be exposed through APIGateway:

- `GET /api/v1/preferences/me`
- `PUT /api/v1/preferences/me`
- `POST /api/v1/matching/runs`
- `GET /api/v1/matching/runs/{run_id}`
- `GET /api/v1/matching/runs/{run_id}/results`

ComplaintService calls the authenticated internal classification route at `/internal/complaint-classifications`. The existing ComplaintService client also uses the legacy `/api/v1/internal/complaint-classifications` path; both paths resolve to the same internal handler and are protected by the internal service key. Optional `Idempotency-Key` values are hashed and recorded with the persisted result; key reuse with a different complaint request returns `IDEMPOTENCY_KEY_REUSED`.

Requests and responses use the common `{data, request_id}` envelope. Errors use the shared `{error:{code,message,details,request_id}}` shape. Matching runs are tenant-owned; requesting another tenant's run returns `NOT_FOUND`.

## Matching behavior

Scores are deterministic, use per-bed monthly rent, and are rounded to two decimals. Component scores are 0–100; the total is the sum of each displayed component multiplied by its configured weight and divided by 100. Ties are ordered by property UUID and then room UUID.

- Budget is neutral (50) when unspecified, 100 in range, and decreases proportionally outside the range. `strict_budget` additionally excludes out-of-range candidates.
- Location preferences score exact locality matches by their priority order; non-matches score 0.
- Room type scores 100 for a match, 0 for a mismatch, or 50 when unspecified.
- Amenity score is the fraction of required and optional amenities present. Required amenities are also sent as hard PropertyService filters.
- Availability scores 100 when available by the requested date, then decreases by 10 points per day late; an unspecified requested date is neutral.
- Rating is scaled from 0–5 to 0–100; listings without reviews are neutral.
- Freshness maps `FRESH`/`NEEDS_UPDATE`/`STALE` to 100/50/0.

Only active, published, non-deleted listings and rooms with available capacity are returned by PropertyService; RecommendationService defensively excludes zero-capacity candidates as well. A run stores its configuration ID/version, effective filter snapshot, ranked score details, and public listing summary snapshot so later reads are stable.

## Complaint classification

Category prediction uses a scikit-learn TF-IDF + logistic regression pipeline trained from the original, locally maintained samples in `training/data/complaint_samples.csv`. Sentiment uses the VADER lexicon and priority uses explicit safety/urgency rules. No complaint text is sent to a third party or stored by this service; only a normalized input hash and prediction/features summary are persisted. Duplicate complaint ID + input hash requests are serialized with a PostgreSQL advisory lock and return the persisted prediction. Idempotency keys are hashed before persistence and are also locked so the same key cannot create competing results.

Run the fixed stratified holdout evaluation with:

```powershell
python training\evaluate_classifier.py
```

It reports measured per-class precision, recall and F1, plus macro and weighted averages; no metrics are assumed by the application. Train and create the runtime artifact with `python training\train_classifier.py`. If the configured artifact is absent, the service explicitly logs that it is using the deterministic rule fallback. A present but invalid artifact prevents startup rather than silently degrading.

## Tests and container

```powershell
pytest
docker build -t liv-recommendation-service .
```

The Docker image uses Python 3.12, runs as a non-root user, and expects runtime environment variables to be injected by the deployment platform.
