# Unleak console access | Phase 7A

**Localhost sign-in.** The Unleak frontend supports Google sign-in, member sessions, role-aware policy controls and logout. Local mode remains the default. Membership management, demo access and production deployment remain pending. See [schema](DATABASE.md#phase-7a-planned-migrations) and [milestones](ROADMAP.md#phase-7a-unleak-and-console-access).

## Email/password and linked sign-in plan | 7A.13

**Status: registration, verification and login built (7A.13b) with their screens. Off unless `SIEVE_PASSWORD_AUTH_ENABLED=true` in Google mode. Account linking and password change (7A.13c) are not built.** Scope is a personal portfolio MVP: one account, Google and email/password sign-in, explicit linking. Milestones: [ROADMAP.md](ROADMAP.md#phase-7a13-emailpassword-and-account-linking). Schema: [DATABASE.md](DATABASE.md#phase-7a13-schema).

**Password recovery is not supported.** A user who forgets a password and has no linked Google account cannot get back in. Registration and sign-in screens must say so before the password is chosen.

**Deferred:** forgot and reset password, Google-only users adding a password, MFA, unlinking Google and other advanced account management.

The earlier scrypt prototype is removed: its routes are unmounted and its global in-memory limiter is gone. Its `console_passwords` table and rows are kept, unread. Those users sign in with Google.

### Rules

- **Identity.** Google identity is canonical issuer plus subject, stored in `user_identities`. Email never merges or links accounts.
- **Verified by construction.** A signup stays in `pending_registrations` until verified. No user, workspace or session exists before that.
- **No pre-hijacking.** Verification needs the emailed token and the password chosen at signup. Several pending signups per address may coexist; the first verified one wins.
- **No duplicates.** Verification and Google first sign-in take a transaction advisory lock on the normalized email. An unknown Google subject whose email belongs to a password account is refused and the member is told to use their password. Connecting Google waits for 7A.13c. A pending signup never blocks Google.
- **Passwords.** 15 to 256 characters after NFC normalization. Rejected if on the small offline list (`backend/app/data/breached_passwords.txt`, hand-curated, not a breach corpus) or a short repeated unit. Argon2id, memory 65536 KiB, time 3, parallelism 4, 16-byte random salt, at most 2 concurrent hashes, 429 when busy. Parameters are code constants. Hash a dummy value for unknown accounts.
- **Tokens.** 32 random bytes, stored as purpose-labelled HMAC digests, valid 24 hours, consumed once. The link carries the token in the URL fragment.
- **Sessions.** Existing opaque sessions, CSRF, roles and workspace isolation are unchanged. Login rotates the session. Password change revokes other sessions and rotates the current one.
- **Generic errors.** Register answers 202 for new and existing addresses with comparable timing, and mail is sent after the response. Login failure is always 401. No database transaction stays open while hashing.

### Account linking

A signed-in password user re-enters the password (valid 10 minutes), then starts a Google flow bound to that user and session (`oauth_attempts.intent='link'`). The callback requires the same live session, a verified Google email equal to the account email, and an unused subject. It adds the identity, rotates the session and sends a notification. Any conflict changes nothing.

### API contracts

Under `/api/v1`, mounted only in Google console mode with `SIEVE_PASSWORD_AUTH_ENABLED=true`. The three `/auth` routes are built. The `/account` routes and new session fields are planned for 7A.13c. POSTs need the exact console Origin and reject unknown fields. Member calls also need the session cookie and `X-Sieve-CSRF`.

| Method and path | Body | Success | Failures |
| --- | --- | --- | --- |
| `POST /auth/register` | `{email, password}` | 202 `{"status":"check_email"}` | 422, 429, 503 |
| `POST /auth/verify-email` | `{token, password}` | 204, no session | 400, 422, 429, 503 |
| `POST /auth/login` | `{email, password}` | 204 and cookie | 401, 429, 503 |
| `POST /account/reauth` | member `{password}` | 204 | 401, 429 |
| `POST /account/password` | member `{current_password, new_password}` | 204 and rotated cookie | 401, 422, 429 |
| `POST /account/google/link` | member, recent reauth | 200 `{"authorization_url"}` | 403, 409, 429 |
| `GET /session` | member | adds `has_password`, `google_linked` | unchanged |

### Rate limits

Persistent in PostgreSQL, counted both per account and per client. Keys are purpose-labelled HMAC digests; raw addresses and IPs are never stored or logged. Unavailable counters fail closed with 503.

| Action | Per account or address | Per client |
| --- | --- | --- |
| Login, reauth, password change | 10 per 15 min | 30 per 15 min |
| Register | 3 per hour | 10 per hour |
| Verify | 10 per token | 30 per 15 min |

### Email and environment

Resend behind a small mail port; tests use a recording fake with the network blocked. Messages: verify and "someone tried to register your address". Google linked and password changed follow in 7A.13c. Commit first, then send. Never log or store the link or token. A failed send is retried by registering again. With email disabled, registration returns 503 and login keeps working. Addresses must be ASCII.

Limits use fixed windows. Anyone can exhaust the limit for another person's address and delay their sign-in by up to 15 minutes. Behind the development Docker bridge every browser shares one client bucket.

| Variable | Default | Notes |
| --- | --- | --- |
| `SIEVE_PASSWORD_AUTH_ENABLED` | `false` | Needs `SIEVE_CONSOLE_AUTH=google`. Restart Vite after changing it. |
| `SIEVE_EMAIL_ENABLED` | `false` | When true, the key and sender are required at startup. |
| `RESEND_API_KEY` | blank | Secret alias, excluded from serialization. |
| `SIEVE_EMAIL_FROM` | blank | Verified sender, required when enabled. |

Tokens and limit keys reuse `SIEVE_CONSOLE_SESSION_PEPPER` with new labels. Email links use `SIEVE_CONSOLE_ORIGIN`.

## Private setup and configuration audit

The private file is **`D:\sieve\.env`**, next to `docker-compose.yml`. Git ignores this file. Preserve existing shell, database and CLI settings. To start a new file in PowerShell from the repository root, use `if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }`. Reconcile it with existing settings before restarting. Never copy over a populated file or share its contents.

| Variables | Source and behavior |
| --- | --- |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Existing Google Web client ID and secret, server configuration only. Explicit Settings aliases. Both are excluded from serialization. |
| `GROQ_API_KEY` | Existing Groq key. Already recognized. Keep `SIEVE_DEFAULT_PROVIDER=mock`, `SIEVE_DEFAULT_MODEL=mock-echo-v1` and `SIEVE_EXTERNAL_FORWARDING_ENABLED=false`. |
| `RESEND_API_KEY`, `SIEVE_EMAIL_FROM` | Existing Resend key and a verified sender address. Planned explicit key alias. Keep `SIEVE_EMAIL_ENABLED=false`. Both values can stay blank while off. |
| `SIEVE_GATEWAY_KEY_PEPPER` | Existing server and CLI secret. Reuse the original wherever configured. A new value invalidates existing gateway keys. |
| `SIEVE_CONSOLE_SESSION_PEPPER` | New independent server secret for keyed session and transient token digests. Generate once. Rotation invalidates sessions and pending flows. |
| `SIEVE_CONSOLE_AUTH=local`, `SIEVE_DEMO_ENABLED=false` | Keep local mode and the local peer boundary (`SIEVE_CONSOLE_LOCAL_ONLY=true`). Demo access remains deferred. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `SIEVE_DB_PORT`, `SIEVE_DATABASE_URL`, `SIEVE_TEST_DATABASE_URL` | Keep existing values. Native Settings also accepts `DATABASE_URL`. Compose overrides both container URLs with internal hosts and sets `SIEVE_CONSOLE_DOCKER_BRIDGE=true` for development only. No database credential rotation. |

Generate **one fresh value per missing pepper** in a private terminal without tracing. Paste each result into its own assignment. Skip the second command if any gateway pepper is already in use.

```powershell
# SIEVE_CONSOLE_SESSION_PEPPER
python -c "import secrets; print(secrets.token_hex(32))"
# SIEVE_GATEWAY_KEY_PEPPER (new installations only)
python -c "import secrets; print(secrets.token_hex(32))"
```

The backend recognizes Google settings, both peppers, the Groq key and the Resend settings.

The callback verifies the ID token before calling `provision_google_identity`. The helper normalizes the two Google issuer forms, preserves the exact subject and rejects inactive or membershipless returning users. Provisioning, previous session revocation and new session creation commit together before cookie release.

Console tokens use 32 random bytes and purpose-separated HMAC-SHA256 digests for sessions, state, nonce and browser binding. Digest operations require a dedicated pepper of at least 32 bytes distinct from the gateway pepper. Leaving it blank keeps local development working and prevents token use.

Vite reads root `VITE_*` values into public code. Never prefix a credential with `VITE_`. The root file is passed to Compose backend containers. Prefer leaving unused secrets blank until implementation. Keep debug and SQL echo off. Production injects secrets at runtime.

## Registered development URLs

| Setting | Exact value |
| --- | --- |
| Google authorized JavaScript origin and `SIEVE_CONSOLE_ORIGIN` | `http://localhost:5173` |
| `SIEVE_CORS_ORIGINS` | `["http://localhost:5173"]` |
| `VITE_API_BASE_URL` | `http://localhost:8000` |
| Google authorized redirect URI and `SIEVE_GOOGLE_REDIRECT_URI` | `http://localhost:8000/api/v1/auth/google/callback` |

These supplied registrations match the backend defaults exactly. This is an offline comparison, not a Google console or live sign-in test. Keep both browser URLs on `localhost`. Different ports require credentialed CORS. Do not substitute `127.0.0.1`, use a Docker hostname or append a slash to the callback. Docker can stay published on loopback. Register separate HTTPS URLs and a separate client for production.

## Gateway API keys

In authenticated console mode, only the selected workspace's owner can use these routes. Writes require the exact console Origin and session-bound `X-Sieve-CSRF`. The workspace comes from the session. Responses use `Cache-Control: no-store`.

| Route | Result |
| --- | --- |
| `GET /api/v1/api-keys` | Names, IDs, public prefixes, activity flag and creation, expiration, last use and revocation times. No secret or digest. |
| `POST /api/v1/api-keys` | Send `name` (1–120 characters) and optional `expires_at` (future timestamp with time zone). Returns `201` with `id` and the one-time `key` after commit. |
| `DELETE /api/v1/api-keys/{id}` | Revokes the key immediately. Returns `204` or `404` for an unknown, foreign or already revoked ID. |

### Manual mock gateway check

1. Use the localhost member setup above with a private `SIEVE_GATEWAY_KEY_PEPPER` of at least 32 characters, the mock provider and external forwarding disabled. Sign in as an owner.
2. Open **Account → API Keys → Create API key**. Enter a descriptive name without credentials. Optionally choose a future local time. Copy the secret before closing the dialog. If lost, revoke the key and create another.
3. In a private PowerShell 7 session with tracing off, run `$env:SIEVE_GATEWAY_KEY = Read-Host -MaskInput 'Gateway key'` and paste at the prompt. Clear the clipboard. Copy and run the page's PowerShell example. Expect `chat.completion` and a gateway event in Requests.
4. Reload API Keys. Check the prefix and last use. Confirm the full key is gone. Cancel a revocation, then revoke and confirm. Repeat the example and expect HTTP 401. Run `Remove-Item Env:SIEVE_GATEWAY_KEY`.
5. For expiry, repeat with a short future time and leave the key unrevoked. After the deadline, expect **Expired** and HTTP 401. Editors and viewers should see no API Keys link.

## Local verification

### Phase 7C operator checklist

Use an isolated development installation, a private window and two different addresses you control. Keep the gateway on mock and external forwarding off. Production intentionally has no console. Only the following manual checks contact providers.

1. **Google** — Follow [Google setup](#manual-google-sign-in) with the registered callback `http://localhost:8000/api/v1/auth/google/callback`. Cancel once, then approve. Check the workspace and email, refresh, sign out and confirm `/requests` requires sign-in.
2. **Resend** — Follow [path B](#manual-email-and-password-sign-in) with a verified sender. Disable link tracking for verification mail. Register the second address and confirm login fails before verification. Check delivery, open the link, and enter the chosen password. Reopen the same link and confirm another submission fails. Sign in and confirm the workspace is separate.
3. Repeat registration and check for the same generic screen without another usable link. Sign out, restore the previous local configuration and restart the services. Record only outcomes. Keep links, credentials and cookies private.

### Manual Google sign-in

Open [Sign in](http://localhost:5173/sign-in). Google handles both registration and returning users. If the page explains local mode, follow the setup below. An existing valid session goes straight to Overview. Use **Sign out** in the header to change accounts.

For an intentional live sign-in on this configured installation, stop the old Vite process. In `D:\sieve\.env` change the existing `SIEVE_CONSOLE_AUTH=local` line to `SIEVE_CONSOLE_AUTH=google`. Keep the registered URLs above, `SIEVE_CONSOLE_LOCAL_ONLY=true`, `SIEVE_DEBUG=false`, `SIEVE_DB_ECHO=false`, `SIEVE_DEFAULT_PROVIDER=mock`, `SIEVE_EXTERNAL_FORWARDING_ENABLED=false` and `SIEVE_EMAIL_ENABLED=false`. Keep the private Google settings, peppers and database credentials unchanged. The Vite config reads the mode from this same file and publishes only a boolean for authentication. Never add a Google secret to frontend settings.

From PowerShell with Docker Desktop running and the current images installed, run:

```powershell
Set-Location D:\sieve
docker compose up -d --wait postgres
docker compose run --rm --no-deps backend python -m alembic upgrade head
docker compose up -d --no-deps --force-recreate --wait backend
Set-Location frontend
npm.cmd run dev
```

Open [Sign in](http://localhost:5173/sign-in) in a private window. Use localhost throughout. Choose **Sign in with Google** and use a Google account permitted by the OAuth consent screen. A successful sign-in returns to `/overview`. Check the verified email, workspace and role. First sign-in creates a private workspace with mock routing. The seeded local history stays separate. Refresh, run a synthetic Playground example, then sign out. Reload `/requests` and confirm it requires sign-in again. Cancel another Google attempt to check the retry message. Never share callback URLs, response bodies, cookies or request headers.

If the local console opens without sign-in, restart Vite and recreate the backend after confirming the mode. If session loading fails, check the API URL and backend health. For a redirect mismatch, compare the exact Google Web client redirect URI above. To return to local mode, sign out, restore `SIEVE_CONSOLE_AUTH=local`, recreate the backend and restart Vite. Rebuild any static frontend when switching modes.

### Manual email and password sign-in

Run all commands in PowerShell from `D:\sieve` with Docker Desktop running. Pick one path.

**A. Disposable stack, no email sent.** Uses a temporary database and shows verification links on a local page. Build the image once with `docker compose -f frontend/fullstack-e2e/compose.yaml build`. Stop the development backend so port 8000 is free, and stop any running Vite.

```powershell
docker compose stop backend
$env:AUTH_API_PORT='8000'
docker compose -p unleak-auth-manual -f frontend/fullstack-e2e/compose.yaml up -d --wait
$env:SIEVE_CONSOLE_AUTH='google'
$env:SIEVE_PASSWORD_AUTH_ENABLED='true'
$env:VITE_API_BASE_URL='http://localhost:8000'
Set-Location frontend
npm.cmd run dev
```

Read links at [the test outbox](http://localhost:8000/__test__/outbox). Skip Google in this manual setup. Only the automated browser supplies the synthetic callback. Afterwards stop Vite with Ctrl+C, then:

```powershell
Set-Location D:\sieve
docker compose -p unleak-auth-manual -f frontend/fullstack-e2e/compose.yaml down
Remove-Item Env:AUTH_API_PORT, Env:SIEVE_CONSOLE_AUTH, Env:SIEVE_PASSWORD_AUTH_ENABLED, Env:VITE_API_BASE_URL
docker compose up -d --wait backend
```

**B. Development stack with real email.** This sends real messages through Resend. Use an address you own. In `.env` set `SIEVE_CONSOLE_AUTH=google`, `SIEVE_PASSWORD_AUTH_ENABLED=true` and `SIEVE_EMAIL_ENABLED=true`, with `RESEND_API_KEY` and a `SIEVE_EMAIL_FROM` that Resend accepts.

```powershell
docker compose build backend
docker compose up -d --wait postgres
docker compose run --rm --no-deps backend python -m alembic upgrade head
docker compose up -d --no-deps --force-recreate --wait backend
Set-Location frontend
npm.cmd run dev
```

A failed send only logs the provider status: `docker compose logs backend | Select-String "Email delivery"`.

**Checks** (use a private window and `localhost` throughout):

1. Open [Create account](http://localhost:5173/create-account). Use a password of 15 or more characters. Expect **Check your email**.
2. Sign in before verifying. Expect the generic error, and `/policies` still redirects to sign-in.
3. Open the link. Enter a wrong password (refused), then the chosen one. Expect **Email verified**. Opening the link again fails.
4. Sign in. Expect Overview, and Account showing your email, a private workspace and the owner role. Run a Playground example, then sign out.
5. Create the account again with the same address. The screen is unchanged and the message says an account exists.
6. Enter a wrong password 11 times. The 11th attempt is refused for up to 15 minutes.
7. Path B only: **Sign in with Google** still works for a Google account. Using Google with the address of a password account is refused with a message to use the password.

For offline automation from `frontend/`, use installed Chrome, cached `sieve-browser-backend:local` and `postgres:16-alpine` images and free ports 15175 and 18000. The harness replaces mail delivery with an in-memory outbox and Google token and key endpoints with a signed local fixture. The browser resumes the callback using the synthetic authorization nonce. The real API checks the signature, nonce, state and session. No live consent or delivery is tested.

```powershell
$env:PW_CHANNEL='chrome'
$env:SIEVE_E2E_OFFLINE='1'
$env:AUTH_API_PORT='18000'
npm.cmd exec --offline -- playwright test --config playwright.fullstack.config.ts
```

### Authentication endpoints

All paths below use `http://localhost:8000` in Google mode. Verify status and behavior without copying credentials.

| Endpoint | Purpose | Check |
| --- | --- | --- |
| `POST /api/v1/auth/register` | Start an unverified signup and send a link | 202 for new and taken addresses, 422 for a weak password, 503 with email off. |
| `POST /api/v1/auth/verify-email` | Consume the link with the chosen password and provision the workspace | 204 once, then 400. |
| `POST /api/v1/auth/login` | Verify the password and rotate the session | 204 and cookie, or the same 401 for every failure. |
| `POST /api/v1/auth/google/start` | Start PKCE, state and nonce binding | Submit the form on the frontend. Expect a 303 to Google. Direct navigation by GET does not start login. |
| `GET /api/v1/auth/google/callback` | Consume one attempt, verify identity and issue a session | Let Google redirect the browser. Expect a 303 to Overview or a fixed sign-in error on cancellation. The backend suite tests replay and invalid signatures. |
| `GET /api/v1/session` | Read member identity, role, selected workspace, expiry and session CSRF token | Refresh the dashboard. Expect 200 when signed in and 401 after logout. |
| `POST /api/v1/session/workspace` | Verify membership and rotate credentials | Run the offline `test_switch_rotates_and_keeps_deadline` test in `backend/tests/test_sessions.py`. It checks 404 for a foreign workspace, 403 without CSRF and 204 on a valid switch. No picker is exposed yet. |
| `DELETE /api/v1/session` | Revoke the session and expire the cookie | Select **Sign out**. Expect 204 and a return to sign-in. |

The browser uses credentialed console requests, a memory-only CSRF token and separate query caches per member, workspace and role. Session expiry unmounts private views. Console credentials never authorize the separate gateway API.

### Mocked browser checks

From `D:\sieve\frontend` with Chrome installed, run `$env:PW_CHANNEL='chrome'` followed by `npm.cmd run test:e2e -- --config playwright.auth.config.ts`. This serves a separate Google-mode build and intercepts API and navigation requests with synthetic fixtures. It does not use Google credentials. The backend tests separately exercise the signed token and database paths.

To repeat the same Chrome tests with Vite development mode, set `$env:SIEVE_E2E_DEV='1'` before the command. Remove the override afterwards with `Remove-Item Env:SIEVE_E2E_DEV`. The test server uses a separate port and cache.

### Backend regression checks

Google mode currently rejects production configuration. It uses host-only HttpOnly SameSite=Lax cookies over HTTP exclusively on localhost. The callback redirects to `http://localhost:5173/overview`. Console data routes require a valid member session in Google mode. Local mode keeps the existing local peer and seeded workspace checks. Gateway key verification stays independent.

Run the suite from the repository root in PowerShell using the existing backend and PostgreSQL images. The backend shares the temporary database's loopback interface. Neither container has an external network or receives the private environment file. OAuth uses synthetic keys and a mock transport.

```powershell
$ErrorActionPreference='Stop'
$db = docker run --pull never --rm -d --network none -e POSTGRES_USER=sieve_test -e POSTGRES_PASSWORD=synthetic -e POSTGRES_DB=sieve_test postgres:16-alpine
if ($LASTEXITCODE -ne 0) { exit 1 }
try {
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    docker exec $db pg_isready -q -h 127.0.0.1 -U sieve_test
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 1
  }
  if ($LASTEXITCODE -ne 0) { throw 'Test database unavailable' }
  $url='postgresql+psycopg://sieve_test:synthetic@127.0.0.1:5432/sieve_test'
  docker run --pull never --rm --network "container:$db" -v "${PWD}/backend:/workspace:ro" -e SIEVE_ENV=test -e SIEVE_DATABASE_URL=$url -e SIEVE_TEST_DATABASE_URL=$url -e SIEVE_EMAIL_ENABLED=false -e SIEVE_EXTERNAL_FORWARDING_ENABLED=false sieve-backend python -m pytest -p no:cacheprovider -q --tb=short
  $result=$LASTEXITCODE
} finally {docker stop $db | Out-Null}
if ($result -ne 0) { throw 'Backend tests failed' }
```

## Sign-in and session lifecycle

Authlib handles authorization and PKCE exchange. Its JOSE dependency verifies RS256 signatures against Google's fixed key endpoint. OAuth starts have a rolling process limit and a shared PostgreSQL fixed-window limit, each 30 attempts per 15 minutes. Production omits console routes entirely. Cleanup, production cookies and client-side cache clearing remain pending.

1. A user chooses **Sign in with Google**. FastAPI accepts a top-level form POST to `/api/v1/auth/google/start` with an exact frontend Origin check. Reject unsolicited starts and rate limit them. Use a maintained OIDC client and fixed Google endpoints. Request only `openid email`. No offline access.
2. Create independent random state, nonce and PKCE verifier per attempt. Send the S256 challenge. Bind the state to a short-lived host-only HttpOnly SameSite=Lax cookie holding the verifier. Store only keyed digests of state, verifier and nonce in PostgreSQL. Expire after five minutes. A new attempt replaces the prior browser binding. Never send the verifier to React.
3. Google redirects via top-level GET to the registered callback. `ConsoleBoundary` allows a cross-site request without Origin only for this exact GET in Google mode on the console API. Retain trusted Host, transport, peer and proxy checks. Reject duplicate parameters, null or unexpected origins, missing binding, expired state and replay. Atomically consume the matching attempt before code exchange. Clear the flow cookie on success or failure.
4. Exchange the code server-side with the client secret, same redirect URI and verifier. Verify signature against trusted Google keys, accepted issuer, audience, authorized party when required, expiry, issued time, nonce, subject and verified email. Reject failures before provisioning. Discard Google tokens. Suppress callback query strings in access logs, traces and error pages. Return a no-store, no-referrer redirect to a fixed console path without codes or arbitrary return URLs.
5. Identify by canonical Google issuer and stable subject. Never link accounts by email alone. In one transaction create a new user, private workspace, owner membership, baseline policies and mock provider configuration. No automatic gateway key. Concurrent first logins converge on one identity and workspace. Returning users retain their memberships. Never grant the seeded local workspace to the first public login.
6. Issue a new opaque 32-byte random session token after commit, storing only its keyed digest. Revoke prior login or demo sessions for that browser. Production cookies use `__Host-sieve_session`, Secure, HttpOnly, SameSite=Lax, Path=/ and no Domain. Use a distinct host-only cookie without the prefix for HTTP localhost development only. Require HTTPS and Secure cookies everywhere else. Use the same transport rules for the transient flow cookie.
7. `GET /api/v1/session` returns the current principal and a session-bound CSRF token derived with a separate purpose label. Use distinct labels for all keyed digests. Keep CSRF in memory. Send `credentials: 'include'` only to the configured API, explicitly allow the console origin, credentials and `X-Sieve-CSRF` on console routes. No wildcard. Require exact Origin and constant-time CSRF verification on every authenticated mutation, including logout and workspace switching. Pre-session login and demo starts require strict Origin checks and rate limits.
8. Enforce 30 minutes idle and 12 hours absolute expiry. Rotate on login or workspace switch. Revoke on logout, deactivation and membership loss. Clear cookies, query caches, drafts and previews on principal change or expiry. Never cache auth responses. Use 401 for missing sessions, 403 for denied actions, 404 for foreign resources and sanitized 503 for unavailable stores. No fallback to local mode.

## Authorization and invitations

In Google mode, call `GET /api/v1/session` with credentials to read `user_id`, `email`, `workspace_id`, `workspace_name`, `role`, `idle_expires_at`, `absolute_expires_at` and `csrf_token`. Keep the token in memory. All authenticated mutations require the registered frontend Origin and exactly one `X-Sieve-CSRF` header, including Playground inspection.

- `POST /api/v1/session/workspace` accepts only `{"workspace_id":"<UUID>"}`. A valid switch returns 204, revokes the previous session and sets a fresh cookie without extending the absolute deadline. Fetch the new session before the next mutation. A foreign workspace returns 404.
- `DELETE /api/v1/session` returns 204 and clears the cookie after committing revocation. Expired or revoked credentials return 401.
- The same session and role checks cover Overview, Requests, both events aliases, Playground and all policy routes. Anonymous demo sessions are deferred.

Resolve active membership on every console request. Use the server-selected workspace for every query and write. A workspace switch must validate membership before rotation. Never trust a client-supplied role. Scope query caches to the principal and workspace.

| Capability | Viewer | Editor | Owner | Anonymous demo |
| --- | --- | --- | --- | --- |
| Read console data | Yes | Yes | Yes | Own sandbox only |
| Local inspection | Yes | Yes | Yes | Fixed synthetic presets only |
| Change policies | No | Yes | Yes | No |
| Manage gateway keys, membership, invitations and workspace alerts | No | No | Yes | No |

Only a workspace owner may issue a 72-hour invitation or change roles. Protect the last owner under concurrent writes. Accept via a CSRF-protected POST after Google sign-in, matching the verified address. Consume once and add membership atomically. Do not silently elevate existing roles. New invitees retain their private workspace. Use an opaque single-use token in a URL fragment, strip it immediately and never send it to Google. If sign-in intervenes, reopen the link after login. Offer manual sharing when email is off.

`POST /v1/chat/completions` still requires a workspace Bearer key. Cookies confer no gateway access. Console routes reject gateway credentials. Show a newly created gateway key once to its owner, never in mail or logs.

## Anonymous demo

Phase 8B serves `/demo` outside the session boundary. It never requests a principal, workspace, key, policy, audit event, detector or provider. It uses the four fixed Playground samples and their example decisions. Only an allowed input or predefined redaction gets the simulated mock reply `OK`. Blocked requests have no output or reply. No demo results enter registration or gateway metrics.

The demo accepts no typed input, file, URL parameter or custom rule. Inspection accepts only known preset identifiers, with a 128-character ceiling for fixture inputs and outputs. Each run replaces the prior result. The tab stores up to 60 timestamps in session storage for a rolling hour with a one-second minimum interval. Storage-disabled browsers use memory until reload. Visitors can reset client limits. There is no server workload per inspection. Public hosting still needs ingress controls for static traffic.

### Deferred server-backed sandbox proposal

The following design applies only if a future demo needs server resources. No demo session or anonymous workspace endpoint is enabled today.

Enable **Explore demo** explicitly. Issue a short, non-upgradable demo session and an isolated disposable workspace per visitor. Seed synthetic fixtures, restrict inspection to server-selected examples, disable free text, policy changes, key management, invitations, delivery and forwarding. Never access the local seed or a member workspace. Require demo CSRF on inspection. Expire after 30 minutes, delete expired fixtures and cap active sandboxes. Sign-in starts a separate member session without transferring demo data.

Initial limits for testing are 30 login starts per client per 15 minutes, five demo starts per client per hour, 60 inspections per demo per hour and ten invite attempts per token per hour. Use expiring PostgreSQL counters keyed by purpose-specific digests. Return 429 on exhaustion. Record only outcome codes, time and necessary internal IDs. Never log raw addresses, IPs, cookies, payloads, OAuth parameters or invitation links.
