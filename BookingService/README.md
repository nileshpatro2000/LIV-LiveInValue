# LIV Booking Service

FastAPI service for booking requests, owner decisions, payment orders, lifecycle transitions, and cancellation/refund reconciliation. Booking Service owns booking and payment records; Property Service remains the only writer of inventory.

## Local setup

1. Copy `.env.example` to `.env` and set the service database URL, internal service key, Supabase URL, and Property Service URL.
2. For deterministic local development, set `APP_ENVIRONMENT=development` and `PAYMENT_MODE=mock`. Mock payments are rejected in staging and production.
3. Install dependencies with `pip install -r requirements.txt`.
4. Start the API with `uvicorn app.main:app --host 127.0.0.1 --port 8003`.

The service reads the same environment variable names in Render. Keep database credentials, internal service keys, and Razorpay secrets on the backend; only the public Razorpay key ID is returned to the frontend.

## API and workflow

Public API routes are under `/api/v1` and are intended to be reached through APIGateway. The service requires `X-Internal-Service-Key` on all routes except `/health` and `/ready`. OpenAPI documentation is enabled only in development.

Booking creation snapshots per-bed rent and deposits from Property Service. Owner approval creates a time-limited inventory hold, but does not create a payment order. The tenant explicitly requests the payment order. Only server-verified payment capture confirms a booking. Move-in, checkout, cancellation, refunds, and recovery follow the state and inventory ownership contracts in `SteeringFiles/LIV_Development_Specification/services/BOOKING_SERVICE.md`.

For local demonstrations, use `APP_ENVIRONMENT=development` and `PAYMENT_MODE=mock`. For a private, test-only Render demo, use `APP_ENVIRONMENT=test` and `PAYMENT_MODE=mock` on BookingService. This path bypasses Razorpay, exercises server-side booking verification/refund state transitions deterministically, and the UI explicitly says that no real funds moved. It is simulated payment, not a Razorpay transaction; restrict access to the demo because it can confirm bookings without funds. Mock payments are rejected in staging and production. The current Razorpay checkout exposes Cards, Netbanking, and UPI Intent/QR; it does not expose UPI Collect or default payment methods. Razorpay deprecated UPI Collect (manual VPA/UPI-ID entry) for ordinary merchants effective 28 February 2026; desktop web uses QR while supported mobile contexts use Intent. The local test checkout previously returned “No appropriate payment method found” when configured for Collect. Do not rely on UPI-ID entry for this application unless Razorpay confirms an applicable exemption for the merchant account. See [Razorpay's UPI overview](https://razorpay.com/docs/payments/payment-methods/upi/), [Collect migration guidance](https://razorpay.com/docs/announcements/upi-collect-migration/standard-integration/), [Netbanking](https://razorpay.com/docs/payments/payment-methods/netbanking/), and [test card details](https://razorpay.com/docs/payments/payments/test-card-details/). The real checkout callback is posted to the server-side verification endpoint; a browser callback alone never confirms a booking. Tenants can request cancellation from eligible booking states and see pending-refund/refunded payment status. Owners can record move-in for confirmed bookings and checkout for active stays; inventory changes remain owned by Property Service.

Booking refunds send an explicit `speed=normal` request and Razorpay's `X-Refund-Idempotency` header. In Razorpay Test Mode, BookingService caps each refund request at ₹1,000 (100,000 paise) and lets the reconciler continue after each refund settles; this empirical bound let the tested ₹5,000 payment progress through multiple partial refunds after full-size requests were rejected. It does not guarantee the provider will accept every remainder: in the same test, Razorpay rejected the final ₹400 after processing ₹4,600. Razorpay documents insufficient merchant balance as a possible refund rejection; the generic response from this account does not confirm whether that was the cause. Mock mode continues to simulate a full refund directly. The idempotency key is deterministic for the booking, payment, refund amount, and number of prior provider refund records, so retries of the same request reuse the key while distinct refund attempts receive distinct keys. Provider rejections log the HTTP status, provider request ID, and allowlisted error fields (`code`, `description`, `source`, `step`, `field`, and `reason`) correlated to the application request ID; credentials and request secrets are never logged.

## Database

The shared Supabase schema and its tables are provisioned separately. Alembic revision `0001_adopt_provisioned_booking_schema` validates the existing Booking tables and establishes a Booking-specific Alembic version table; it does not create or recreate application tables.

Review the configured database URL and the migration's validation checks before running:

```powershell
alembic upgrade head
```

## Tests and reconciliation

Run the unit suite with `pytest`. Run the one-shot recovery command with:

```powershell
python -m app.jobs.reconcile_pending_booking_sagas
```

Schedule that command at a bounded interval in the deployed environment. It reconciles pending refunds/cancellations and removes expired Booking-scoped idempotency records. The service does not initiate real-money transactions in mock mode.
