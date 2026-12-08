# LIV - Live In Value

LIV is a residential discovery and management platform for tenants, property owners, and administrators. Tenants can find and compare rooms, submit booking requests, and manage complaints. Owners manage listings, rooms, booking requests, and complaints; administrators oversee platform operations and analytics.

## Architecture

The React application sends browser requests through the API Gateway. The Gateway verifies Supabase access tokens and routes requests to the backend services. Services own their domain data and communicate with each other through authenticated internal APIs.

| Component | Responsibility | Local port |
| --- | --- | ---: |
| `Frontend` | React, TypeScript, Vite web application | 5173 |
| `APIGateway` | Browser-facing API, authentication checks, routing, and rate limits | 8000 |
| `AuthenticationService` | Supabase Auth integration and user profile mirror | 8001 |
| `PropertyService` | Property and room listings, search, inventory, and property media | 8002 |
| `BookingService` | Booking lifecycle, payments, cancellations, and refunds | 8003 |
| `ComplaintService` | Complaints, attachments, reviews, and lifecycle actions | 8004 |
| `RecommendationService` | Tenant preferences, matching, and complaint classification | 8005 |
| `AnalyticsService` | Read-only owner and platform reporting | 8006 |

Supabase provides authentication, PostgreSQL, and private object storage. The Gateway is the browser-facing backend; do not expose internal service routes directly to the browser.

## Repository layout

```text
Nilesh_Project/
├── Frontend/
├── APIGateway/
├── AuthenticationService/
├── PropertyService/
├── BookingService/
├── ComplaintService/
├── RecommendationService/
├── AnalyticsService/
└── scripts/
```

## Prerequisites

- Windows with PowerShell
- Python 3.12
- Node.js 22.12 or newer and npm
- Git
- A configured Supabase project for database, Auth, and Storage features

## Local setup

Open a terminal at the repository root. Create local environment files from the checked-in templates; these commands leave existing local files unchanged:

```powershell
$services = @(
  "APIGateway", "AuthenticationService", "PropertyService",
  "BookingService", "ComplaintService", "RecommendationService",
  "AnalyticsService"
)

foreach ($service in $services) {
  $source = Join-Path $service ".env.example"
  $destination = Join-Path $service ".env"
  if (-not (Test-Path $destination)) {
    Copy-Item $source $destination
  }
}

if (-not (Test-Path "Frontend\.env.local")) {
  Copy-Item "Frontend\.env.example" "Frontend\.env.local"
}
```

Edit each local environment file with the values for your development environment. The templates use placeholders and are not ready to connect until configured. Use the same `INTERNAL_SERVICE_KEY` for the Gateway and backend services, set the exact frontend origin (`http://localhost:5173`) in the Gateway's `ALLOWED_ORIGINS`, and set the frontend `VITE_API_BASE_URL` to `http://localhost:8000/api/v1`.

Install backend dependencies in each service's own virtual environment:

```powershell
$services = @(
  "APIGateway", "AuthenticationService", "PropertyService",
  "BookingService", "ComplaintService", "RecommendationService",
  "AnalyticsService"
)

foreach ($service in $services) {
  Push-Location $service
  if (-not (Test-Path ".venv")) {
    py -3.12 -m venv .venv
  }
  & ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
  if ($LASTEXITCODE -ne 0) {
    Pop-Location
    throw "Dependency installation failed for $service"
  }
  Pop-Location
}
```

Install frontend dependencies from the lockfile:

```powershell
Set-Location Frontend
npm ci
```

### Database setup

The services use provisioned Supabase/PostgreSQL schemas. Database prerequisites and Alembic migration steps differ by service; follow that service's README before applying migrations. Some migrations validate an existing platform baseline rather than create it. Never use a production or elevated migration credential as a service runtime credential.

### Run the application

Run each command in its own PowerShell terminal from the repository root. Start the backend services first, then the Gateway, then the Frontend.

```powershell
Set-Location AuthenticationService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

```powershell
Set-Location PropertyService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8002
```

```powershell
Set-Location BookingService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8003
```

```powershell
Set-Location ComplaintService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8004
```

```powershell
Set-Location RecommendationService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8005
```

```powershell
Set-Location AnalyticsService
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8006
```

```powershell
Set-Location APIGateway
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
Set-Location Frontend
npm run dev
```

Open <http://localhost:5173>. Backend liveness endpoints are available at `http://localhost:<port>/health`; database-backed readiness checks are at `/ready` where implemented. API documentation is available at `/docs` in development for services that enable it.

## Tests and builds

Run a backend test suite from that service's directory:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Run frontend checks from `Frontend`:

```powershell
npm test
npm run lint
npm run build
```

Each service README documents its domain-specific checks, migration requirements, and maintenance jobs.

## Security and configuration

- Never commit `.env` files, access tokens, passwords, database credentials, private keys, or Supabase secret keys. Local environment files and generated dependencies are ignored by Git.
- `.env.example` files contain placeholders; configure secrets only in local ignored files or a deployment secret manager.
- Frontend `VITE_*` variables are public build-time values. Do not put credentials or backend secrets in them.
- Public API traffic must go through the Gateway. Internal routes require the shared service key.
- Use mock payment mode for local development. Never configure mock payments for production.
- The `Documents`, `Screenshots`, and `SteeringFiles` folders are intentionally excluded from this source repository.
