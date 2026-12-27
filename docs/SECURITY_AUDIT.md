# Unleak security audit

## Dependency and image scan — 2026-12-27

Grype 0.124.0 (Linux release, SHA-256 matched to the published checksum file; signature not verified) with advisory database v6.1.11 built 2026-12-27T06:18:46Z (checksum matched the publisher listing). Scans ran in a container with no network, no Docker socket and no private environment file, against `docker save` archives and lockfile copies. The Windows scanner was blocked by Application Control and was not used.

| Target | Before | After fixes |
| --- | --- | --- |
| API release image | 640 matches: 20 Critical, 196 High | 235 matches: 2 Critical, 65 High. No High or Critical has a fix available |
| Site release image | 41 matches: 32 High | 0 matches |
| Python lock (94 packages) | 0 matches | unchanged |
| npm lock, including build tools (139 components, via generated SBOM) | 0 matches | unchanged |
| `postgres:16-alpine` (local, CI and rehearsal only) | 166 matches: 2 Critical, 99 High, 136 with fixes | not changed |

Counts are package-and-advisory matches, so one advisory can appear under several packages.

**Fixes.** The API image moved to a pinned Debian trixie base with CPython 3.12.16, applies Debian updates and drops system pip. The site image applies Alpine updates and removes the unused npm, corepack and Yarn.

**Accepted for now, needs owner review before exposure**

- Critical CVE-2026-151128 and CVE-2026-151129 in `perl-base`: no Debian fix. Application code starts no subprocess and does not call Perl, but the package is essential to the base and remains present.
- 22 distinct High advisories in Debian packages (util-linux, sqlite, glibc, OpenSSL, ncurses and others) without a fix. Reachability was not analysed individually.
- Medium and lower CPython findings fixed only in 3.13 or later, and `rsa` 0.9.10 compiled into the bundled `uv` binary, which the runtime does not execute.

Rescan the exact image digests before release.

## Deployment configuration observations

- `deploy/compose.yaml` mounts no database CA, while the documented `verify-full` URL references `/run/secrets/db-ca.pem`. The operator must add a read-only mount for the chosen secret store.
- The gateway bounds concurrent inspection but has no request rate limit for chat or unauthenticated traffic. Ingress must enforce one before exposure.

## Final review follow-up

The email verification page could render before trusted API bootstrap completed. A misconfigured client build could submit the link token and chosen password to an unintended API origin. Verification now clears the fragment, displays an unavailable state and omits the form for an untrusted endpoint. Password authentication requests also enforce the same endpoint check before sending. A browser regression built with a synthetic invalid loopback endpoint confirmed zero API requests and no password field. See the [final review](FINAL_REVIEW.md) for coverage and outstanding release gates.

## Phase 7B.4 — 2026-12-27

**Release remains gated.** This review covers the application boundary and offline regression tests.

| Area | Findings and controls |
| --- | --- |
| Production access | With `SIEVE_ENV=production`, mount only health, readiness and authenticated chat. Console routes, OpenAPI, interactive docs and CORS are disabled even on loopback with either local-only flag. The console namespace also returns 404 after host validation. Set `SIEVE_PRODUCTION_HOSTS` to a JSON array of exact Host values including any non-default port. Defaults are localhost and 127.0.0.1. Missing, duplicate or unlisted Host values fail closed. |
| Startup and secrets | Reject debug, verbose debug/trace logging, SQL echo, bridge trust, Google/password/email modes, external forwarding, empty or wildcard host lists, the built-in database URL and trimmed peppers shorter than 32 characters. Production is mock-only pending separate approval. Settings omit database URL and pepper from dumps and repr. SQLAlchemy hides parameters. Use independent high-entropy secrets and a dedicated database. Length alone cannot ensure entropy. |
| Identity and tenancy | Gateway bearer keys use keyed hashes, expiry and revocation. Workspace comes from the authenticated key. Console sessions bind membership and workspace, mutations require CSRF in authenticated mode, and key management requires owner access. Local bypass trusts local peers and must stay on isolated development hosts. Local HttpOnly, SameSite=Lax cookies require a separate Secure-cookie and HTTPS review before public console use. |
| Browser and inputs | Local console checks Host and Origin. Removed wildcard and opaque null CORS origins. API responses use no-store, no-referrer, nosniff, frame denial and restrictive CSP. Production HTTPS adds HSTS. Console JSON forms now count streamed bytes before parsing, capped at the smaller of 64 KiB and the configured request limit, with a 10 s deadline. Chat and Playground retain independent size, schema and time checks. |
| Abuse and failures | OAuth starts now share a PostgreSQL budget of 30 per 15-minute fixed window per database alongside the process rolling limit. Password and verification budgets already persist. Groq trial limits apply at workspace and server level. Provider deadlines, bounded admission and detector failures retain fail-closed handling. Unexpected production exceptions before response start return a fixed 500. |
| Audit durability | Reserve metadata before forwarding. Interrupted finalization can leave an incomplete row. Never infer success or retry from that row. Workspace gateway totals exclude Playground and incomplete reservations. Completed = allowed + redacted. Total = completed + blocked + failed. Latency excludes incomplete rows. A validated provider reply can still be withheld by response inspection. |

### Remaining release checks

- Recheck capacity on the target host. Under resource pressure the real offline classifier exceeded its unchanged deadline and denied inspection. A separate run with native thread counts limited to one passed. This does not establish the cause. See [verification results](OVERNIGHT_PROGRESS.md).

- Explicitly verify the deployment environment, trusted proxy chain, TLS, access-log redaction, frontend headers and ingress limits. Add distributed controls for unauthenticated traffic and general gateway abuse before exposure. Bound retention for rate-limit and auth records.
- Monitor incomplete reservations and finalization failures. A crash after forwarding cannot establish provider outcome from local metadata alone. Keep sensitive content out of diagnostics and reconciliation.
- Offline dependency review found 90 compatible installed Python packages and SHA-256 fields on 1,461 artifacts in the Python lock. Of 139 npm entries, six bundled components inherit the parent package integrity boundary. No local advisory database was available. Run current Python, npm and image vulnerability scans before release. Lock metadata and compatibility checks cannot establish vulnerability status.

## Historical Phase 5E.4 security verification

**2026-12-26 — Accepted for local, mock-only development.** All five original regressions passed. No release authorization for external forwarding or public console access is implied.

## Verification evidence

| Check | Result |
| --- | --- |
| Linux Compose backend, Python 3.12.12, isolated PostgreSQL | `python -m pytest -v -p no:cacheprovider --tb=short` passed 394 tests in 36.49s |
| Frontend, Node 24.12.0 | `npm.cmd --prefix frontend run lint` and `npm.cmd --prefix frontend run build` passed |
| Supplemental synthetic privacy check | Three events and four findings checked across all columns and captured application logs |

The original five test bodies and assertions in `backend/tests/test_phase5_security.py` match the initial audit in this session. The file is untracked, so there is no committed baseline for comparison. Additional durability tests were added during remediation.

| Original regression | Verified outcome |
| --- | --- |
| High — commit failure | The original forced failure now hits the reservation commit and returns 503. Separate second-commit coverage confirms no completion is released and no partial findings survive. |
| High — read-only audit transaction | No mock invocation. A successful reservation is visible to a second session before dispatch, with no open request transaction during inference. |
| High — low injection threshold | A score near 0.45 blocks at 0.40. Inclusive boundaries, the 0.50 default, endpoints 0 and 1, missing scores and conflicting rules passed. |
| Medium — untrusted browser origin | Untrusted Origin returns 403. Host and Origin checks run before CORS and body parsing. Null and duplicate headers are rejected. Configured frontend and originless local CLI cases passed. |
| Medium — policy validation disclosure | Unknown input returns a fixed 422 without the submitted value. Malformed bodies, nested changes, path/query errors and conflict messages also passed. |

## Combined behavior

- Authenticated gateway keys determine workspace scope. Multi-workspace tests cover policy writes, provider selection, enforcement and event reads. Concurrent policy writers serialize. Request and response checks share one snapshot, and the next request observes committed edits.
- Block takes precedence over redact and allow. Request blocks skip dispatch. Response blocks withhold content. Required detector failures, timeouts and size limits fail closed. Only matching injection scores become threat findings.
- Terminal decisions and findings finalize the reserved row together. Duplicate internal IDs cannot replay dispatch. Playground commits before preview release, uses masked placeholders and never invokes a provider. Gateway routing in `backend/app/gateway/service.py` rejects non-mock configurations. The external-provider rejection regression passed.
- A separate in-memory check used a redacted request and mock reply, a blocked synthetic credential and a Playground preview. No fixture text, gateway token, credential, preview or corresponding SHA-256 hex digest appeared in the inspected rows or captured INFO-and-higher logs. The temporary workspace was removed.

## Controlled Groq follow-up

The original findings above describe Phase 5E.4. Phase 5F added opt-in routing. The [operator trial](GROQ_TRIAL.md) documents the current limits. No live authorization or billing check was performed.

- Offline HTTP tests exercise the fixed Groq endpoint with synthetic credentials. The local Horizon model rejected the trial credential example before dispatch. The redaction case sent a typed placeholder. Response redaction, response blocking, detector outages, failed audit commits, timeouts, oversized responses and quota errors were tested separately.
- PostgreSQL counters and the metadata-only reservation commit together before dispatch. Fixed windows can admit bursts across boundaries. Restarting with a fresh database or changing the gateway pepper resets the budget. These controls cannot enforce organization-wide spending outside this deployment.
- Overview now uses one workspace-scoped aggregate for terminal gateway totals, decisions, validated Groq replies and mean latency. Replies include those later withheld. Incomplete reservations and Playground activity are excluded. The provider stage cannot establish billing or delivery after a timeout.

## Remaining limitations

- Interrupted reservations require review. They cannot establish whether dispatch completed. Do not replay them. Separate client submissions receive new IDs. Commit-failure simulations do not cover every crash or network partition.
- Loopback and header checks do not authenticate local processes. Console authentication remains required before public deployment. Verification used TestClient and synthetic fixtures, without live upstream calls, browser E2E or infrastructure log inspection.
- Privacy checks cover sampled values and sinks. Detection remains probabilistic and configured allow rules can pass content. No claim of exhaustive leak prevention or production readiness is made.
