# LIV Complaint Service

FastAPI service for tenant complaints, owner/admin lifecycle actions, bounded complaint classification, verified private attachments, and post-checkout reviews. The Gateway is the browser-facing API; this service does not enable CORS.

## Ownership and dependencies

- Writes only `complaint.complaints`, `complaint.complaint_status_history`, `complaint.complaint_attachments`, and `complaint.reviews`.
- Verifies active/completed booking state and derives tenant, owner, property, and room using Booking Service's authenticated internal eligibility endpoint.
- Sends complaint title/description (redacting email addresses and phone-like numbers) to the Matching & Intelligence internal classifier. Classifier results update only predicted fields; human-corrected fields remain separate.
- Uploads use signed URLs to the private Supabase `complaint-attachments` bucket. Only object paths and attachment metadata are stored in PostgreSQL; response read URLs are short-lived.

## Local setup

1. Copy `.env.example` to `.env` and set values using the same variable names configured in Render.
2. Use the existing provisioned Supabase complaint tables and `liv_complaint_service` database role. Do not use a Supabase admin role in the service runtime.
3. Install and run:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m alembic upgrade head
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8004
   ```

The migration validates the four pre-provisioned Complaint tables and records this service's Alembic baseline in the `complaint` schema. It does not create, alter, or drop shared application tables. `GET /health` checks process liveness; `GET /ready` also checks the database.

## Public routes (Gateway only)

- `POST`, `GET /api/v1/complaints`; `GET /api/v1/complaints/{complaint_id}`.
- Lifecycle: `POST /acknowledge`, `/start`, `/resolve`, `/confirm`, `/reopen` below a complaint ID.
- Attachments: `POST /attachments/upload-url`, then upload bytes directly to the returned URL and `POST /attachments` to verify/finalize.
- Classification retry: `POST /classification/retry` for property owners/admins while `PENDING` or `FAILED`.
- Admin oversight: `GET /api/v1/admin/complaints` and `GET /api/v1/admin/complaints/{complaint_id}`.
- Reviews: `POST /api/v1/reviews`, `PATCH /api/v1/reviews/{review_id}`, and `GET /api/v1/properties/{property_id}/reviews`.

All public routes require a verified bearer JWT (except public property review listing, which is still reached through the Gateway). Gateway forwarding also includes `X-Internal-Service-Key`; the service rejects direct calls that lack it. Identity and role come only from the verified Supabase JWT. Admin lifecycle actions require an `audit_reason`, stored with their status-history entry.

Complaint creation requires an ACTIVE booking, writes the complaint and initial OPEN history before classification, and remains successful if classification is unavailable. The service makes at most `CLASSIFICATION_MAX_ATTEMPTS` immediate attempts; failures persist only a safe error code and end in `FAILED`. The schema stores category confidence and predicted labels, but has no `sentiment_score` column; the classifier's sentiment score is validated and intentionally not persisted.

Reviews require the booking to be COMPLETED and are unique per booking. A tenant may edit their review for seven days after creation; identity fields are never accepted by the update schema.

## Configuration

See `.env.example`. Required backend-only values include:

- `DATABASE_URL`, `INTERNAL_SERVICE_KEY`
- `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, optional JWT issuer/JWKS overrides
- `BOOKING_SERVICE_URL`, `INTELLIGENCE_SERVICE_URL`
- Attachment bucket, allowed MIME types, byte limit and signed URL lifetime

Never set secrets with a `VITE_` prefix. Do not commit `.env`; configure the same variable names in Render.

## Tests and maintenance

```powershell
python -m pytest -q
python -m compileall -q app alembic tests
```

Run the bounded orphan-upload cleanup as a scheduled job (for example, once per hour):

```powershell
python -m app.jobs.cleanup_unfinalized_attachments
```

It deletes only old objects under `pending/complaints/` that are not referenced by finalized attachment rows. Unknown object timestamps are retained rather than deleted.
