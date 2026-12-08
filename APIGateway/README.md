# LIV API Gateway

The Gateway is the only browser-facing backend. It verifies Supabase access JWTs, checks current role/account status with Authentication Service, applies role-level route policies, and proxies only documented public routes to backend services. It has no database connection and never forwards browser requests to `/internal/*`.

## Local setup

Use Python 3.12 from this directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set the project-specific JWKS URL, JWT issuer, and shared internal service key in the ignored `.env`. Use the same `INTERNAL_SERVICE_KEY` as the backend services. Do not copy `.env` into images or source control.

The local frontend origin is `http://localhost:5173`; the frontend calls `http://localhost:8000/api/v1`. To run:

```powershell
$env:PORT = "8000"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run tests with `pytest`.

## CORS and deployment

`ALLOWED_ORIGINS` is an exact comma-separated origin allowlist, with no paths or wildcards. Keep `http://localhost:5173` in the local `.env`. In Render, set it to the exact Vercel origin, for example `https://your-app.vercel.app`; add additional exact origins as a comma-separated value only when required. The frontend's Vercel variable remains `VITE_API_BASE_URL`, set to the deployed Gateway URL plus `/api/v1`.

Credentialed CORS is enabled only on the Auth cookie endpoints (`register`, `login`, `csrf`, `refresh`, and `logout`). The Gateway issues a readable double-submit CSRF cookie and response token; the React client must send `X-CSRF-Token` from `/auth/csrf` on refresh and logout. Refresh/logout also require an exact allowed `Origin`. The refresh cookie remains HttpOnly and host-only, and its attributes from Authentication Service are passed through unchanged.

For cross-site Vercel/Render hosting, set `REFRESH_COOKIE_SECURE=true` and `REFRESH_COOKIE_SAMESITE=None` on both Gateway and Authentication Service. For same-site custom domains, use `Secure` and the agreed SameSite setting. Browser third-party-cookie restrictions can still affect cross-site deployments; verify the cookie flow in target browsers.

Render must receive the same variable names as `.env.example`, including the exact Vercel `ALLOWED_ORIGINS`, service URLs, JWT settings, and internal key. No database URL, Supabase secret key, or internal key belongs in Vercel frontend settings.

## Behavior and limits

- Protected business calls verify signature, issuer, audience, expiry, subject, and trusted `app_metadata.role`, then fetch current account context from Authentication Service. A role mismatch, inactive account, or Auth dependency failure is denied. Logout is the exception: it permits session revocation for inactive users and falls back to the refresh cookie when an optional access token has expired.
- Role checks at the Gateway are coarse route policies. Services remain responsible for object ownership and domain authorization.
- GET requests may be retried once on transient transport failures or 502/503/504 responses. Writes are never automatically retried.
- Rate limiting is in-memory and per Gateway process/IP. It is suitable for local development and a single instance; use a shared limiter before scaling multiple production instances.
- `/health` is liveness; `/ready` confirms Gateway configuration and client initialization, not downstream service availability.
- Only documented route patterns are proxied. The Razorpay webhook reaches Booking Service without a user JWT; Booking Service must verify its signature against the raw body.
- Access JWTs are never cached by the Gateway; the current Auth profile is checked on every protected request so suspension takes effect immediately.
