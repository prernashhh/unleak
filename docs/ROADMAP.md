# Development Roadmap

## Phase Overview

| Phase | Name | Status |
| :---: | :--- | :--- |
| 0 | Planning and documentation | Completed |
| 1 | Project foundation | Completed |
| 2 | Gateway engine | Implemented. Original latency target unproven |
| 3 | Data protection | Completed on original synthetic criteria |
| 4 | Threat detection | Completed on synthetic criteria |
| 5 | Policy enforcement | Offline enforcement verified. Groq opt-in only |
| 6 | Product interface | Implemented with browser regression coverage |
| 7 | Security and reliability | Local auth and 7B–7C verified. Membership and release checks open |
| 8 | Public experience | Landing page and synthetic demo delivered |
| 9 | Deployment readiness | Offline rehearsal complete. No deployment |

See the [final review](FINAL_REVIEW.md) for current evidence and outstanding work. Earlier milestone notes describe the state at the time of each check.

### Portfolio review

- [x] Reconcile delivery status, correct verification and workspace integration gaps, run the full backend and relevant browser suites, and document the [portfolio walkthrough](PORTFOLIO.md). See the [local startup commands](../README.md#run-locally).

---

## Phase 0: Planning and Documentation
- [x] Inspect target repository directory (`D:\sieve`)
- [x] Author `AGENTS.md` and `README.md`
- [x] Author `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, and `docs/ROADMAP.md`
- [x] Finalize Phase 0 architectural & security decisions (single seeded local workspace, mandatory gateway auth, local-only console until pre-deployment auth, non-streaming OpenAI-compatible `POST /v1/chat/completions`, TF-IDF + Logistic Regression baseline, multi-policy precedence, metadata-only audit logs, fail-closed detectors, env-based provider keys)
- **Acceptance Criteria**: All 7 docs exist with resolved cross-links; all Phase 0 design decisions are consistently recorded across `AGENTS.md`, `PRODUCT.md`, `DESIGN.md`, `ARCHITECTURE.md`, `DATABASE.md`, and `ROADMAP.md`; schema covers all 6 tables with workspace isolation, metadata-only `security_events` (no raw/preview/unkeyed-hash columns), and no DB-stored provider secrets; module boundaries have no circular dependencies.

## Phase 1: Project Foundation
- [x] Phase 1A: Initialize `backend/` with `uv` (Python 3.12), FastAPI, Pydantic settings, modular package structure, `.env.example`, `.gitignore`, `GET /health`, and Pytest health test
- [x] Phase 1B: Add SQLAlchemy, Alembic, Psycopg, `docker-compose.yml` for PostgreSQL (`127.0.0.1:5435`), baseline migration for Phase 0 schema, and idempotent single local workspace seed script (`app.db.seed`)
- [x] Phase 1C: Initialize `frontend/` with React, TypeScript, Vite, Tailwind CSS, shadcn/ui foundation, React Router, TanStack Query, Lucide, layout/tokens, guardian mascot banner, `/health` status wiring, and Overview/Requests/Policies/Playground page shells (`Recharts`, `Vitest`, `Playwright` added in Phases 6–7)
- [x] Phase 1D: Run `.github/workflows/ci.yml` on pushes and pull requests. Use Python 3.12, locked uv dependencies, verified Horizon files, isolated PostgreSQL, Alembic and Pytest. Run `npm ci`, lint and production build on Node.js 24.
- **Acceptance Criteria**: `docker compose up` starts PostgreSQL cleanly; `alembic upgrade head` succeeds on an empty DB; single local workspace seeds idempotently; `/health` returns `200 OK`; frontend builds with zero TypeScript errors; database tests reject development targets and database name overrides before migration.
- **Phase 1D verification complete.** Local locked sync dry run, fresh PostgreSQL 16 migration, repeated seed, Pytest, lint and production build passed. Both hosted GitHub Actions jobs passed on `main`, including dependency installation.

## Phase 2: Gateway Engine
- [x] Phase 2A: Local workspace key creation and revocation CLI, HMAC-SHA256 storage, constant-time Bearer verification and workspace identity dependency. Tests cover rejected credentials, revocation and isolation across colliding prefixes.
- [x] Phase 2B: Define strict request, response and sanitized error contracts for `POST /v1/chat/completions`. Authenticated parsing enforces configurable byte, message count and per-message character limits. Tests reject streaming, tools, multimodal content and unknown fields.
- [x] Phase 2C: Register authenticated `POST /v1/chat/completions` and forward validated requests through the async `LLMProvider` protocol to the local `MockProvider`. Require an active mock configuration matching the authenticated workspace and model. Missing, inactive, external or mismatched configurations return sanitized `503` errors. Tests cover isolation, authentication and prompt exclusion from SQL and logs.
- [x] Phase 2D: Limit each mock provider call to one attempt with a positive, finite `SIEVE_PROVIDER_TIMEOUT_SECONDS` (default 30). Preserve caller cancellation, revalidate responses and return sanitized errors for rate limits (429), invalid responses or unexpected failures (502), unavailability (503) and timeouts (504). External forwarding remains disabled.
- [x] Phase 2E: Add the HTTPX Groq adapter with a fixed endpoint, environment-only credentials and mocked success, malformed response, authentication, rate limit and timeout tests. Gateway routing remains mock-only.
- [x] Record checkpoint metadata with `AuditTrace`. The implementation separates request content, injection, request policy, provider, response inspection and response policy where reached.
- [x] Expose key management to authenticated localhost workspace owners (7A.7).
- **Acceptance Criteria**: Valid gateway key authenticates and proxies non-streaming text requests to `MockProvider` in `< 50 ms` p95 overhead; unsupported features (`stream=true`, tools, multimodal) return explicit `400`/`422` errors; missing/invalid/revoked keys return `401`; cross-workspace key/resource access returns `404`; raw API keys never appear in DB or logs (verified by Pytest).

## Phase 3: Data Protection
- [x] Linux development environment: Run the locked Python 3.12 backend and English model in Compose with hot reload, localhost API access and separate ephemeral test PostgreSQL.
- [x] Phase 3A: Add the detector protocol, registry, typed in-memory inputs and metadata-only findings. Validate confidence and message-relative character spans. Synthetic tests distinguish clean inspection from required detector failure without logging or storing content.
- [x] Phase 3B: Implement bounded credential patterns for API keys, AWS access key IDs, GitHub and Bearer tokens, private key markers and password assignments. Test synthetic matches, exclusions, Unicode offsets, overlaps and large near-misses.
- [x] Phase 3C: Add local English Presidio and spaCy detection for people, locations, email addresses, phones and payment cards. Test synthetic examples, negative cases, offsets, overlaps, engine reuse, privacy and fail-closed errors.
- [x] Phase 3D: Validate all message-relative spans before replacing them with `[REDACTED:<CATEGORY>]`. Merge overlaps using the earliest start, longest span at that start and alphabetical category for ties. Preserve adjacent spans, roles and unaffected text. Invalid input aborts redaction without returning partial output.
- [x] Phase 3E: Inspect and redact requests and mock responses. Required inspection failures return 503. Run the [synthetic evaluation](PROTECTION_EVALUATION.md) and verify removal of every exact match.
- [x] Phase 3F: Refine contextual recognition and check thresholds. Original recall met both targets (15/15 credentials, 26/26 PII). Separate held-out recall was 8/9 credentials and 17/21 PII. See [evaluation and remaining gaps](PROTECTION_EVALUATION.md).
- **Acceptance Criteria**: Pytest suite achieves `100%` detection on the synthetic credential fixture set and `≥ 95%` recall on synthetic PII fixtures; redacted prompts replace spans with typed placeholders (`[REDACTED:<TYPE>]`) before provider forwarding; response inspection catches simulated provider leaks; simulated detector failures fail closed (`503`) without calling the provider.

## Phase 4: Threat Detection
- [x] Phase 4A: Review public dataset licenses and prepare [240 synthetic labeled requests](INJECTION_DATASET.md) in 20 disjoint topics. Validate duplicates, class balance and deterministic 168/36/36 splits. Reserve test for final evaluation.
- [x] Phase 4B: Train and verify the [local TF-IDF and logistic regression baseline](INJECTION_BASELINE.md). Validation F1 84.85%, false-positive rate 5.56%, warm CPU p95 1.55 ms.
- [x] Phase 4C: [Compare two pinned CPU transformers with the baseline](TRANSFORMER_EVALUATION.md). Recommend Horizon Small for further evaluation (validation F1 94.12%, FPR 0%, p95 39.35 ms, peak RSS 622.8 MiB).
- [x] Phase 4D: Integrate pinned offline Horizon Small at startup and inspect all request roles. Verify metadata-only findings, bounded CPU concurrency, timeout and cancellation behavior, fail-closed startup and request failures. Keep policy decisions deferred.
- [x] Phase 4E: [Final frozen evaluation](TRANSFORMER_EVALUATION.md#phase-4e-final-held-out-results) on 36 held-out requests. Horizon F1 100%, FPR 0%, protected chat p95 56.55 ms. All synthetic criteria met. The split is now used. Burst capacity remains a deployment limitation.
- **Acceptance Criteria**: Baseline TF-IDF + Logistic Regression model runs locally with zero network calls; transformer evaluation comparison report is recorded before selection; selected classifier achieves `≥ 85%` F1 and `≤ 10%` false-positive rate on the synthetic evaluation benchmark with p95 latency `< 150 ms` on CPU (or documented hardware baseline); classifier failures fail closed in Pytest.

## Phase 5: Policy Enforcement
- [x] Phase 5A: Validate typed workspace policy configurations and category-specific actions. Seed enabled rules for credential blocking, PII redaction and injection blocking with response inspection enabled. Verify isolated storage and ordering.
- [x] Phase 5B: Align the default injection threshold to 0.50 inclusive. Evaluate workspace policy snapshots in ascending priority, creation time and UUID order. Return typed decisions, ordered matches, reasons and applicable spans. Verify `block` > `redact` > `allow` and fail-closed handling.
- [x] Phase 5C: Enforce enabled workspace policies in `POST /v1/chat/completions` across request and response inspection (`block` -> sanitized `403`, `redact` -> selective span replacement, `allow` -> pass; fail closed on missing/unusable policies or required detector failures; external forwarding remains disabled).
- [x] Phase 5D.1: Add local-only workspace-scoped Policy CRUD API (`/api/v1/policies`) reusing `PolicyConfig` validation, preserving deterministic ordering, preventing unusable inspection policy states, and rejecting gateway API keys and non-local/proxied callers.
- [x] Phase 5D.2: Implement `audit/` metadata-only persistence (`security_events` + `detection_findings`, one atomic terminal event per authenticated request across allow/redact/block/error paths, fail-closed on audit failure, zero raw prompts/responses/previews/unkeyed hashes)
- [x] Phase 5D.3: Local-only, workspace-scoped console reads (348 Linux backend tests passed).
  - `GET /api/v1/overview` counts gateway terminal events, redactions and blocks, and averages gateway end-to-end latency in milliseconds (null when empty).
  - `GET /api/v1/requests` lists newest first. Filter by decision, source and timezone-aware start (inclusive) and end (exclusive). Pages start at 1 with `page_size` default 20, maximum 100.
  - `GET /api/v1/requests/{request_id}` returns metadata, matched policy IDs, findings and stage timings. Both Requests routes also accept the documented `/api/v1/events` prefix.
- [x] Phase 5D.4: Local-only `POST /api/v1/playground/inspect` accepts a single JSON `prompt` under gateway byte and content limits. Runs the workspace request checkpoint without a provider. Returns decision, reasons, matched policy IDs, findings and timings. Only redactions include a non-cacheable preview with category placeholders and all surrounding characters masked. Requests shows metadata under `source=playground`, excluded from Overview. Linux backend suite passed all 359 tests.
- **Acceptance Criteria**: Multi-policy deterministic ordering and `block` > `redact` > `allow` precedence pass exhaustive unit tests; adversarial Pytest assertions confirm zero raw prompts, raw responses, sensitive previews, unkeyed prompt hashes, or fake credentials appear anywhere in `security_events`, `detection_findings`, or structured logs; workspace isolation tests pass across 2+ test workspaces.

### Phase 5E — End-to-end security verification

- [x] Audited the mock-only path with synthetic fixtures and isolated PostgreSQL. Initial Linux Docker Pytest on 2026-12-26 produced **362 passed, 5 failed** in 33.21s. See Phase 5E.1 for follow-up results.
- Passing checks include gateway authentication and workspace isolation, request and response rules, detector failures, timeouts, oversized bodies and masked Playground output. Overlapping policy writers serialized. An in-flight response used its original snapshot and the next request applied the committed policy. Immediate retroactive enforcement was not assumed.

| Severity | Observation | Affected files under `backend/app/` and proposed fix |
|---|---|---|
| High | Forced final commit failure left no event but the client received 200. | `db/session.py`, `api/chat.py`, `api/playground.py` — finish the transaction before sending response bytes and return sanitized 503 on failure. |
| High | A read-only transaction passed the readiness probe. The mock ran once before audit failure returned 503. | `audit/service.py`, `api/chat.py` — require a durable metadata-only reservation before forwarding and finalize it once. Define recovery for interrupted requests before changing the event lifecycle. |
| High | A configured 0.40 block threshold allowed a synthetic score near 0.45 because the detector drops scores below 0.50. | `detection/injection.py`, `policies/schemas.py`, `policies/evaluation.py` — pass scores through for policy comparison while preserving the evaluated 0.50 default. |
| Medium | A local console GET with an untrusted Origin returned 200. CORS withheld read permission. Cross-origin browser data access was not demonstrated. | `api/auth.py`, `main.py` — check supplied origins against trusted console origins and validate Host. Preserve local non-browser access. |
| Medium | Policy validation echoed a synthetic email from an unknown field in a 422 response. | `api/policies.py` — use sanitized validation errors as in `api/requests.py`. |

### Phase 5E.1 — Audit durability

- [x] Resolved the first two high-severity findings. Commit a metadata-only gateway event before dispatch, release the transaction during inference, then atomically finalize the same scoped row and findings before returning the response. Playground commits before preview release. Persistence failures return sanitized `503 audit_unavailable`.
- Reservations use existing `decision=error`, `status_code=503` and `failure_reason=audit_incomplete` fields. Interrupted runs retain this marker for review. Provider execution may already have occurred, so never replay a reservation. Duplicate internal IDs fail closed. Separate client submissions receive new IDs.
- Linux Docker Pytest with isolated PostgreSQL returned **367 passed, 3 failed** in 37.47s. Remaining sign-off blockers are sub-0.50 injection thresholds, browser Origin checks and policy validation echoes. External forwarding remains disabled.

### Phase 5E.2 — Injection thresholds

- [x] Pass every validated message score to policy evaluation. Enabled rules use inclusive thresholds from 0 to 1, defaulting to 0.50. Only matching messages produce threat findings. Missing scores fail closed.
- Linux Docker Pytest returned **378 passed, 2 failed** in 43.70s. The unchanged 0.40 regression and ten new boundary, precedence, audit and failure cases passed. Console Origin enforcement and policy validation echoes remain open. External forwarding remains disabled.

### Phase 5E.3 — Local console and policy errors

- [x] Validate console Host and Origin before CORS and request parsing. Require a single local Host on the configured API port and, when supplied, a single explicitly configured loopback browser origin. Reject null origins and cross-site browser requests missing Origin. Originless local CLI access retains existing loopback and workspace checks.
- [x] Policy validation and conflict responses use fixed messages without submitted values, field paths or exception text. Both original Phase 5E regressions passed unchanged. Complete Linux Docker backend suite passed **394 tests in 31.50s**, including 14 new cases. External forwarding remains disabled and console authentication is still required before public deployment.

### Phase 5E.4 — Final security verification

- [x] Accepted for local mock-only development. All five original regressions passed unchanged. Linux Docker backend passed **394 tests in 36.49s**. Frontend lint and production build passed. Supplemental privacy checks passed across three events and four findings.
- [x] Overview reservation accounting from the [Phase 5E audit](SECURITY_AUDIT.md) was addressed in Phase 5F.

### Phase 5F — Controlled Groq activation

- [x] Added [local opt-in and a synthetic smoke test](../README.md#controlled-groq-activation). External forwarding defaults off. Require matching server and workspace configuration, protective policies, successful request inspection and committed reservation. Inspect responses and commit the terminal event before release. Exclude incomplete reservations from completed Overview metrics.
- [x] Linux Docker backend passed **412 tests in 36.70s**, including 18 new mocked HTTP integration cases and all previous security regressions. No live calls were made. Live model compatibility, credentials and provider behavior remain unverified.

## Phase 6: Product Interface
- [x] Phase 6A: Refine visual tokens, Space Grotesk and DM Sans typography, responsive navigation, SVG guardian, welcome banner, static checkpoint guide and shared UI states. Retain the existing health query and manual refresh.
  - Frontend lint and production build passed. Headless Chrome checked all four routes at 320, 390, 640, 768, 1024 and 1366 px without horizontal overflow or runtime exceptions. Verified reduced motion and offline-to-online refresh with simulated health responses and fallback fonts.
- [x] Phase 6B: Connect Overview to all-time gateway totals, intervention counts and average latency. Show the latest five gateway records, per-request detection categories, date presets and metadata links to `/requests/:requestId`. Date filters apply only to activity because Overview has no date parameters.
  - Derive failures from terminal totals minus allow, redact and block only when the gateway allow count is stable across the aggregate read. Playground and incomplete reservations do not enter totals. Ambiguous HTTP 503 records show “Failed or incomplete” without a latency because the public detail omits the reservation marker.
  - Frontend lint and production build passed. Chrome verified retry, empty and populated states, date filtering, detail navigation and layout at six widths from 320 to 1366 px using captured FastAPI responses. Synthetic data was rolled back in isolated test PostgreSQL.
- [x] Phase 6B live connectivity: Docker translated host loopback traffic to the bridge gateway, triggering `403 local_console_only`. Development Compose now admits that exact peer with loopback-only publication and proxy IP trust disabled. Origin, Host, authorization and workspace checks remain in force.
  - Chrome verified the live default workspace and a separate Docker backend with isolated PostgreSQL and mock forwarding. Overview matched four completed gateway requests, two interventions, one of each decision and 1,180.5 ms average latency. Requests, detail navigation, Policies and Playground succeeded. Playground did not affect totals.
  - Linux Docker backend passed 424 tests including 12 new bridge regressions. Frontend lint and production build passed. External forwarding remained disabled.
- [x] Interactive checkpoint implemented in Phase 6E and verified in Phase 6F.2.
- [x] Phase 6C: Requests inspector with server-side pagination, decision, finding category, source and inclusive local date filters. Overview and list links open a metadata-only panel with recorded findings, matched policy IDs, allowlisted reason codes and actual stage timings. The Requests API now distinguishes incomplete reservations from terminal errors explicitly, replacing the Phase 6B fallback.
  - Linux Docker backend passed 427 tests. Frontend lint and production build passed. Live Chrome verification used 12 synthetic records in isolated PostgreSQL and covered two pages, combined filters, empty results, detail navigation, page restoration and responsive layouts from 320 to 1366 px. External forwarding remained disabled.
- [x] Phase 6D: Policies page with server-confirmed CRUD, enable and disable controls, category-specific actions, priority, response inspection and an injection threshold slider with numeric input.
  - Frontend lint and production build passed. Live Chrome checks against isolated PostgreSQL covered CRUD, cancellation, validation, duplicate names, protected policy conflicts and layouts from 320 to 1366 px. Both workspace configurations matched their initial snapshots. External forwarding stayed disabled.
  - Verified the README walkthrough with `node scripts/check-policies.mjs` against the local Playground API. Four synthetic examples demonstrated allow, redact, block and overlapping rules.
- [x] Phase 6E: Interactive Playground with editable synthetic presets, a five-stage replay of recorded timings, findings, matched policy IDs, temporary masked previews and Requests links. Inspections stay local.
  - Chrome against the live backend confirmed clean → allow, email → redact, credential and injection → block. Verified preview privacy, detail navigation, duplicate submission prevention, character limits, sanitized HTTP 503 on token overflow, recovery, reduced motion and widths from 320 to 1366 px. Frontend lint and production build passed.
- [x] Phase 6E UX: Overview now prioritizes a browser-only gateway demo above real traffic. Added first-visit guidance, Quickstart, guardian reactions and distinct checkpoint outcomes.
  - Live Chrome checks passed for guide dismissal, Escape, reopening, all demo paths, copy controls, Playground outcomes and privacy, Requests navigation, reduced motion and responsive layouts (320–1366 px). The Quickstart request returned `chat.completion` on an isolated mock backend and the temporary key was revoked. Lint and production build passed.
- [x] Phase 6F.1: Refined console copy, spacing and status labels across all five pages and onboarding. Added display-only request and policy references, current policy names, shared finding labels and expandable decision reasons.
  - Live Chrome checks passed at 320–1366 px for onboarding, demo paths, policy display and editor, Quickstart copy controls, Playground results, error recovery, reduced motion and full-ID navigation to Requests. Frontend lint and production build passed.
- [x] Phase 6F.2: [Playwright and accessibility checks](../README.md#browser-and-accessibility-tests) cover onboarding and all five routes. Fixed lost keyboard focus when closing Requests and cancelling a policy dialog.
  - 9 Playwright tests passed in headless Chrome with isolated mock routing and temporary PostgreSQL. Verified policy restoration, live inspection results, privacy, links, keyboard focus, reduced motion, loading, empty states, failure and retry. No unexpected console errors. Checked layouts at 320, 768 and 1366 px.
  - Automated axe-core checks and guide contrast measurements passed. Frontend lint, test type-checking, production build and 427 Linux backend tests passed. Vitest component coverage remains separate from these browser checks.
- [x] Phase 6 usability follow-up: Persistent workspace request numbers replace shortened UUIDs. Overview explains four simulated decisions and opens the corresponding editable Playground preset without submitting it.
  - 429 Linux backend tests and 10 Playwright tests passed. Verified concurrent allocation, migration backfill and downgrade, and all four preset links. The browser checks that both the displayed name and UUID route survive a refresh and a filter change that resets pagination. Frontend lint, test type-checking and production build passed.
- [x] Phase 6 final refinements: Wider responsive layouts, neutral light theme, dark theme with system and saved preference, restored guardian hover wave, full-turn refresh icons and copy cleanup. Request numbering needed no further backend change.
  - 21 Playwright tests passed in headless Chrome, covering all five pages in both themes at 320, 390, 768, 1366 and 1920 px, dialogs, theme persistence, refresh rotation, hover and reduced motion. 429 Linux backend tests, frontend lint and production build passed.
- [x] Phase 6 interaction polish: Page, list, dialog and drawer entrances, loading placeholders, sticky header, hover details, Ctrl+Enter in Playground and scroll to result on small screens.
- [x] Phase 6 requirement audit: Fixed the guardian hover wave after a Playground result, kept the Overview refresh visible after a failed refresh and made focus rings visible on all surfaces. Verified request names, policy names, demo, layout, both themes and copy.
- **Acceptance Criteria**: All five routes render cleanly with zero console errors; Vitest component tests pass; WCAG AA contrast checks pass on primary surfaces; interactive checkpoint visibly steps through all 5 stages and respects `prefers-reduced-motion`.

## Phase 7: Security and Reliability

### Phase 7A: Unleak and console access

[Authentication and configuration](CONSOLE_AUTH.md) · [Architecture](ARCHITECTURE.md) · [Schema](DATABASE.md#phase-7a-planned-migrations) · [Landing page](DESIGN.md#public-landing-page)

- [x] **7A.1 Plan and templates.** Google OAuth 2.0 and OIDC, PostgreSQL sessions, isolated workspaces, demo, optional Resend and public Unleak branding approved. Reviewed supplied localhost URLs offline. No feature implementation or provider validation.
- [x] **7A.2 Google identity and session storage.** Revision `f2148c5b7d03`, atomic private workspace provisioning and keyed token digests. Linux Docker backend passed 440 tests including 11 new cases covering migration rollback, gateway data preservation, concurrent first login, identity uniqueness, membership isolation and session constraints. Local console access unchanged.
- [x] **7A.3 Google flow.** Applied development revision `f2148c5b7d03` and verified workspace and gateway key preservation. Added localhost Authlib code exchange, single-use PKCE binding, state, nonce, OIDC verification, scoped credentialed CORS and initial session rotation. Linux Docker passed 463 tests including 23 OAuth cases. Two initial synthetic exchanges escaped the HTTP mock. Tests now require an injected transport and block network connections. Live sign-in remains unverified. Keep local mode active.
- [x] **7A.4 Brand and settings.** Unleak branding includes the default health identity. Typed settings, masking, disabled defaults, production guards, themes and key controls have regression coverage. Existing internal identifiers remain compatible.
- [x] **7A.5 Sessions.** Added session bootstrap, idle and absolute expiry, logout, rotation, CSRF and revocation. Applied development migration `af82d0413ac6` and verified the deactivation trigger. Membership deletion cascades to sessions. Localhost cookies remain host-only, HttpOnly and SameSite=Lax. Production mode stays disabled.
- [x] **7A.6 Workspace access.** Enforced active membership and role checks across existing console routes, including event aliases and Playground. Switching requires membership and rotates both credentials without extending the absolute deadline. Tested cross-workspace denial and gateway credential separation. Linux Docker passed 478 tests including 15 new session cases with synthetic credentials and no external network. [Offline test commands](CONSOLE_AUTH.md#local-verification). Last-owner race tests accompany membership mutations in 7A.7.
- [x] **7A.10a Member sign-in, advanced before 7A.7.** Connected Google navigation, protected routes, session bootstrap, identity, viewer restrictions, credentialed requests, CSRF, expiry and logout. Workspace changes reset cached data and drafts. Passed 479 isolated Linux backend tests, 24 local dashboard browser tests, 3 mocked authentication journeys on both Vite dev and the production preview, lint and both builds. [Manual sign-in and endpoint checks](CONSOLE_AUTH.md#manual-google-sign-in) remain available for a live Google test.
- [x] **Sign-in navigation.** Replaced the header health indicator with account controls. Google sign-in also creates first-time accounts. In local mode, `/sign-in` explains setup instead of redirecting home. Verified the running localhost Google form in Chrome without submitting it, three mocked authentication journeys, lint and production build.
- [x] **Browser tab.** Keep the logo and use only Unleak as the title.
- [x] **7A.7 Gateway keys.** Owner-only listing, one-time creation, optional expiry and confirmed revocation. Verified workspace and CSRF enforcement, mobile layout and a [mock gateway request before and after revocation](CONSOLE_AUTH.md#gateway-api-keys).
- [ ] **7A.7 Membership.** Owner-only single-use invitations, role changes and removal. Test expiry, verified-recipient matching and revocation. Manual invites work without delivery.
- **7A.8 Anonymous demo.** Delivered in 8B with browser-only fixtures. Server-backed disposable workspaces remain deferred.
- [ ] **7A.9 Optional Resend.** Add preference and delivery migrations. Test all four message types with mocked transport, opt-in alerts, quotas, deduplication, failure isolation and zero calls when disabled.
- [ ] **7A.10b Member console.** Add the workspace picker, invitation acceptance and owner-only membership controls after 7A.7. Test cache clearing and keyboard navigation.
- [ ] **7A.11 Dashboard refinement.** Public landing delivered in 8A. Verify [Overview](DESIGN.md#dashboard-refinement) guides empty workspaces, highlights only confirmed new activity and status changes, and preserves existing interactions. Test unchanged refreshes, demo isolation, keyboard access, reduced motion, performance and both themes from mobile to desktop.
- [ ] **7A.12 Release review.** Run isolated backend and Playwright suites, lint, build, leakage tests and production configuration checks. Review TLS, backup restoration, migration rollback and remaining risks in SECURITY_AUDIT.md. Keep public exposure gated. Live provider checks require separate approval.

### Phase 7B.1: Detector startup and readiness

- [x] Warm the shared Presidio/spaCy analyzer and bounded Horizon scanner with synthetic input before serving requests. [Detector readiness](ARCHITECTURE.md#detector-startup-and-readiness) gates Compose health. Test failed startup, shutdown, reuse and readiness without live forwarding.
- Local Linux Docker benchmark used three fresh Python processes per revision, isolated PostgreSQL and authenticated mock chat with a fixed synthetic message. Median lifespan entry took 10.49 s before and 17.97 s after. Median first request fell from 4,548 ms to 204 ms. Median of seven subsequent requests per process, then across processes, rose from 57.6 ms to 73.6 ms.
- Median process RSS at lifespan entry completion rose from 689.6 to 755.0 MiB. After warm requests it was 760.7 and 753.5 MiB respectively. Measurements include TestClient and exclude container startup, application imports from startup timing, and PostgreSQL memory. Three runs cannot establish a steady-state regression or savings.

### Phase 7B.2: Context-aware PII accuracy

- [x] Evaluate 40 synthetic development and 40 held-out messages, including technical names used as personal identifiers. Narrow person and location exclusions by context. Verify exact-position redaction, fail-closed behavior and preservation of prior true positives. [Results and limitations](PROTECTION_EVALUATION.md#phase-7b2-technical-context) include three remaining held-out person errors.

- [x] Verify that the two known held-out boundary and category errors still mask the sensitive names. [Overnight verification](OVERNIGHT_PROGRESS.md) records the focused test run.

### Phase 7B.3: Performance and concurrency

- [x] Bound chat and Playground admission before database checkout, include classifier waiting in its existing deadline, time out stalled bodies and keep probes independent of synchronous workers. [Isolated measurements](PERFORMANCE.md) cover startup, serial and concurrent mock traffic, detector timings, RSS, readiness and pool recovery. The historical readiness exit remains unexplained.

### Phase 7B.4: Production security hardening

- Hardened the gateway-only production boundary, bounded console form parsing, restricted CORS, added security headers and persisted OAuth start limits. Overview distinguishes incomplete reservations, successful redactions, blocks and terminal errors. See [security audit and release gates](SECURITY_AUDIT.md).

### Remaining reliability work

- [x] Prepare the [controlled Groq trial](GROQ_TRIAL.md). Bound inputs, completions, deadlines and dispatch budgets. Verify request and response enforcement offline and distinguish Groq replies from gateway outcomes.
- [ ] Operator reported three earlier trial outcomes. Recheck account permissions, quota, response handling and dashboard activity before wider use. The final review used no live provider.
- [ ] Verify deployment ingress limits and distributed abuse controls before public access.
- [x] Overview and policy update → Playground block/redact → Requests inspection covered in Phase 6F.2.
- [ ] Run redaction-leak, fail-closed, and adversarial test suite and document observed accuracy/latency results
- **Acceptance Criteria**: Groq integration works with mocked HTTPX tests and live optional env key; console routes require authentication when non-local deployment mode is enabled; Playwright E2E suite passes end-to-end; zero prompt/response/secret leakage across all E2E and adversarial tests; evaluation summary recorded before claiming production readiness.

### Phase 7A.13: Email/password and account linking

[Plan](CONSOLE_AUTH.md#emailpassword-and-linked-sign-in-plan--7a13) · [Schema](DATABASE.md#phase-7a13-schema). Portfolio MVP. Password recovery, adding passwords to Google-only accounts, MFA, unlinking and advanced account management are deferred.

- [x] **7A.13a Identity and credential foundation.** Revision `b7c1e4a90d52` with identity backfill, Argon2id policy and offline blocklist. Prototype routes removed. 492 backend tests passed in isolated containers.
- [x] **7A.13b Registration, verification and login.** Revision `c4a8f2e61b37`, persistent per-account and per-client limits, Resend mail port, pending signups, Google email-collision guard. Sign-in, create-account and verify-email screens brought forward from 7A.13d and the unsupported password action removed. 522 isolated backend tests, 25 console, 4 mocked auth and 4 full-stack browser tests, lint and build passed. No live email sent. Off by default; development database not yet migrated to this revision.
- [ ] **7A.13c Linking and password change.** Reauth, session-bound link flow. Test wrong email, used subject, session swap, stale reauth and session revocation.
- [ ] **7A.13d Screens.** Account page for password change and linking. Theme coverage for the three screens built in 7A.13b.
- [ ] **7A.13e Review.** Full suites, leakage tests, SECURITY_AUDIT.md, then decide whether to enable.

### Phase 7C: Authentication readiness and verification

- [x] Verify Google and password flows offline, including callback and verification replay, session revocation, CSRF, workspace boundaries and owner key lifecycle. Fix same-tab verification state, accessible password confirmation and stalled form requests.
- [ ] Operator check of real Google consent and Resend delivery using the [manual checklist](CONSOLE_AUTH.md#phase-7c-operator-checklist). Public console access remains disabled.

## Phase 8: Deployment

### Phase 8A: Public landing page

- [x] Add the [Unleak landing page](DESIGN.md#public-landing-page), synthetic gateway walkthrough, guardian feedback, key capabilities, copyable integrations, sign-in and public Quickstart. Check mobile, tablet and desktop layouts, keyboard controls, theme persistence, motion preferences and isolation from workspace traffic.

### Phase 8B: Interactive public demo

- [x] Connect Explore demo to `/demo` and registration. Show deterministic allow, redact and block outcomes with fixed synthetic examples. Verify [limits and isolation](CONSOLE_AUTH.md#anonymous-demo), keyboard operation and responsive layouts.

### Phase 8C: Cloudflare static site

- [x] Configure [Workers Static Assets](DEPLOYMENT.md#public-site-on-cloudflare-workers-static-assets) for the public routes, headers and 404s, verified in the local Workers runtime.
- [ ] Deploy and verify the hosted routes and headers. Requires separate authorization.

## Phase 9: Deployment readiness

### Phase 9A: Offline release rehearsal

- [x] Package the public site and private mock gateway in non-root multi-stage images. Add a separate hardened Compose template, model checks, migration gates and a database-aware container probe.
- [x] Rehearse migrations, backup restoration, production guards and synthetic mock calls. Add CI image and site checks. Document [capacity, budgets, ingress, identity and rollback](DEPLOYMENT.md).
- [ ] Before public exposure, verify hosted clean builds, advisory scans, production restore and identity controls, DNS, TLS, ingress and actual regional pricing. Deployment requires separate authorization.
