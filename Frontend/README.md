# LIV Frontend

The public LIV web app is built with React, TypeScript, Vite, Material UI, and React Router. Tenant and owner workflows use the API Gateway for authentication and application data.

## Local development

1. Install Node.js 22.12 or newer.
2. Copy `.env.example` to `.env.local` and set `VITE_API_BASE_URL` to the Gateway URL. The default local value is `http://localhost:8000/api/v1`.
3. Install packages and start the app:

   ```powershell
   npm install
   npm run dev
   ```

4. Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

The Gateway must allow the exact frontend origin in `ALLOWED_ORIGINS`. The frontend does not use Supabase credentials or the Supabase SDK. Property image bytes are uploaded directly to private Supabase Storage with a short-lived upload URL issued by PropertyService through the Gateway; the finalize API stores the stable storage path and image metadata in `property_images`. PropertyService returns short-lived signed read URLs that React loads directly from Storage.

## Authentication safety

- Access tokens stay in JavaScript memory only. They are never written to local or session storage.
- Refresh tokens are used only through the Gateway-managed, HttpOnly cookie.
- Cookie endpoints opt in to credentialed requests. Refresh/logout use the Gateway CSRF bootstrap token.
- Public registration offers only `TENANT` and `OWNER`; administrator access is provisioned by trusted backend tooling.
- Signup supports email-confirmation-required responses without a session or access token.
- `VITE_API_BASE_URL` is public build-time configuration. Never put secrets in frontend environment variables.

## Commands

```powershell
npm run dev
npm run build
npm test
npm run lint
```

## Current scope

The `/register` and `/login` routes are implemented. Authenticated TENANT users land at `/tenant/dashboard`, and OWNER users land at `/owner/dashboard`; each dashboard and workflow is protected by a role guard. Owners can review their properties at `/owner/properties`, create draft listings at `/owner/properties/new`, and manage rooms, per-bed pricing, availability, and publication at `/owner/properties/:propertyId/rooms`. The room view displays server-calculated Fresh / Needs Update / Stale labels for overall details, rent, and availability freshness; status thresholds remain configured by PropertyService. Property photos use Gateway-issued signed Storage upload URLs, and React loads short-lived signed read URLs; stable Storage paths and metadata are finalized by the API.

Tenant discovery is property-first: `/properties` lists rent ranges, `/properties/:propertyId` lists rooms with vacant beds, and `/properties/:propertyId/rooms/:roomId` shows bed availability, images, amenities, and pricing. `/tenant/matches` saves matching preferences and displays ranked results with score explanations; `/tenant/matches/compare` compares the saved result snapshot. Tenant request statuses are available at `/tenant/bookings`, where each request links back to the room’s current vacancy details; owners review and approve/reject requests at `/owner/bookings`. Property and room data are fetched through the API Gateway; they are not hardcoded in the frontend. City and locality remain the primary search controls, with budget, room type, and sort in the responsive Filters drawer.

Tenant complaints are available at `/tenant/complaints`; submission requires a tenant booking in `ACTIVE` status, as independently enforced by Complaint Service. Tenants and owners can inspect complaint history, classification suggestions, and status updates; owners can acknowledge, start, resolve with a note, and retry failed/pending classification, while tenants can confirm a resolution or reopen it with a reason. Attachments are uploaded to private Supabase Storage through a Complaint Service signed upload URL, then verified and finalized through the Gateway; the service supplies short-lived signed read URLs. The browser never accesses Supabase using credentials or a Supabase SDK, and normal app data is not hardcoded or sourced from test fixtures.

After checkout, tenants can rate a completed booking from `/tenant/bookings`. Existing reviews are loaded using a tenant-scoped booking lookup and can be edited within the service-enforced seven-day window. Public property details show paginated visible reviews without displaying tenant IDs. Review eligibility, uniqueness, update ownership, and moderation visibility remain server-controlled.

Owners can review portfolio metrics at `/owner/insights`, including property health, room freshness, complaint groups, booking conversion, and public tenant reviews. Administrators land at `/admin/dashboard` and can manage user account status, moderate property listings, oversee complaint lifecycles with audit reasons, and review platform analytics at `/admin/analytics`. These pages use the authenticated API Gateway; authorization and state validation remain enforced by the backend.

Local browser-level E2E through the Gateway—including cookie/CSRF/CORS, admin and owner role navigation, live complaint and review workflows, private Storage upload/read, and the existing booking/payment paths—still needs to be run; API/component tests and a production build do not replace that acceptance gate.
