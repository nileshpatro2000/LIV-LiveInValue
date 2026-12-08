# LIV Authentication Service

Authentication delegates password hashing, verification, JWT issuance, refresh, and session revocation to Supabase Auth. This service owns only the `profile.user_profiles` mirror and never stores passwords or tokens.

## Local development

Use Python 3.12. From this directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
$env:PORT = "8001"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

Settings load from this service's `.env` for local work. Required values are listed in `.env.example`; environment variables override the file. The API requires `X-Internal-Service-Key` on every route except `/health` and `/ready`, because public traffic must enter through the API Gateway.

## Routes

Public-to-Gateway routes are `/api/v1/auth/register`, `/login`, `/refresh`, `/logout`, `/me`, `/api/v1/admin/users`, and `/api/v1/admin/users/{user_id}/status`. The Gateway forwards the internal service key. `/internal/users/{user_id}/authorization-context` is for the Gateway only.

`/health` is a liveness check. `/ready` checks database connectivity. OpenAPI documentation is available at `/docs` in development and is protected by the internal service key.
Admin status-change reasons are written to structured service logs; keep them concise and do not include passwords, tokens, or unnecessary personal data.

## Supabase

Configure Supabase Auth email confirmation and redirect URLs in the Supabase dashboard. Supabase Auth alone handles password hashing and password verification. The service uses the publishable key for user Auth endpoints and the secret key only for trusted Admin API operations such as setting `app_metadata.role`. The secret key never belongs in the Gateway or Frontend.

Public registration accepts only TENANT and OWNER. ADMIN provisioning is operator-only:

```powershell
python -m app.cli promote-admin --email admin@example.com
```

The target identity must already exist and have a confirmed email. The CLI asks for confirmation, sets trusted `app_metadata.role`, and synchronizes the profile. It does not accept or print a password.

## Database

Apply the versioned profile migration with `alembic upgrade head`. The migration creates only `profile.user_profiles`, plus its required `profile` schema/types and `citext` extension when absent. Never write `auth.users` with SQL. Do not use runtime `create_all()`.

## Tests

```powershell
pytest
```

Tests use mocked Supabase responses and do not require live Supabase credentials. Do not log request bodies, passwords, bearer tokens, refresh cookies, or service keys.

## Deployment

Build from this directory using the included Dockerfile. Render injects the same environment variable names used by `.env`; do not copy `.env` into the image. Configure `alembic upgrade head` as a pre-deploy command, and set `PORT` through Render. Set `REFRESH_COOKIE_SECURE=true` in deployed environments. The API Gateway must forward the host-only `liv_refresh` cookie unchanged.
