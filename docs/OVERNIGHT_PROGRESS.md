# Unleak overnight progress

## Starting point

The latest completed milestones in the [roadmap](ROADMAP.md) are 7B.1 and 7B.2. These results predate the overnight queue.

| Phase | Verified work | Prior test results |
| --- | --- | --- |
| 7B.1 | Detector warm-up and readiness | 539 backend tests passed. Standalone Uvicorn returned HTTP 200 on `/ready`. |
| 7B.2 | Context-aware PII detection and [synthetic evaluation](PROTECTION_EVALUATION.md#phase-7b2-technical-context) | 551 backend tests passed. Three held-out person spans missed exact matching. |

## Queue setup

- Reviewed repository instructions, README, roadmap and working tree. Existing uncommitted changes and the earlier trial environment are outside cleanup scope.
- No new phase was specified in the setup message. No application changes or tests were needed for log initialization.
- No current blockers or required manual actions.

## Phase log

### 1. Phase 7B.2 completed and reverified

- Confirmed both 40-message fixtures, all seven requested terms and the prior [paired evaluation](PROTECTION_EVALUATION.md#phase-7b2-technical-context). Kept the detector and thresholds unchanged.
- Strengthened `backend/tests/test_pii_context.py` to reject loss of masking on two held-out person spans with known boundary or category errors. Case 27 remains an undetected name. Use new independent fixtures for further tuning.
- Offline Pytest passed 69 tests in 13.91 s across context, PII, credentials and protection evaluation. The network-disabled container used a read-only source mount and was automatically removed.
- No blocker or manual action for this phase. No additional queued phase was specified.

### 2. Phase 7B.3 completed

- Added shared admission limits, body read deadline, bounded classifier scheduling, async health probes and off-loop engine cleanup. Kept one native inference slot by default. Added a [repeatable benchmark and capacity notes](PERFORMANCE.md).
- Full offline backend suite passed 555 tests in 129.99 s. The separate benchmark passed in 35.65 s with 152 terminal audit events, 765.5 MiB peak RSS and zero residual checkouts. Both bounded runs completed all eight-way bursts. Sixteen-way bursts completed 60/64 and 64/64 compared with 30/64 before.
- The standalone Uvicorn worker passed the container readiness check in 24.1 s. No probe failures recurred. The earlier exit could not be attributed to a specific cause. First-request timings varied and increased in the two bounded runs.
- Temporary containers and databases were removed. No manual action or blocker. No existing services or private configuration were changed.

### 3. Phase 7B.4 application hardening completed

- Disabled console access in production, restricted hosts and unsafe settings, protected diagnostics, bounded console JSON, added response headers and a shared OAuth start budget. Updated dashboard accounting and [security audit](SECURITY_AUDIT.md).
- Offline full run had 572 passes and three failures. Two loopback cases received 403 instead of 404. After explicit console namespace denial, all 19 hardening tests passed. The real classifier exceeded its deadline twice and failed closed. It passed separately in 94.73 s including setup with OMP_NUM_THREADS, MKL_NUM_THREADS and OPENBLAS_NUM_THREADS set to 1 in the test container only. No timeout or detector changes. No single clean full rerun.
- Frontend build passed. All six offline Chrome tests passed with a 120 s runner timeout after cold navigation timeouts. Temporary PostgreSQL and test containers were removed.
- Before release, repeat the suite on a resource-stable host, scan dependencies with fresh advisory data and verify deployment controls. Public console and live forwarding remain gated.

### 4. Phase 7C offline authentication verification completed

- Reviewed OAuth, password registration, Resend, sessions, logout, tenant and role checks, CSRF and gateway keys. Extended the disposable browser harness with signed mock OAuth, callback replay after logout and verification replay. A same-tab link previously displayed stale success. It now clears the form and the API rejects reuse with HTTP 400.
- Added accessible mismatch feedback and focus, busy states and a 30 s client deadline for password forms. Checked narrow layouts and reduced motion. No server security deadlines changed.
- Passed 113 isolated backend tests, 5 full-stack Chrome journeys and 6 mocked Chrome tests, frontend lint and production build. Tests include expired tokens, duplicate registration, denied access, revoked sessions and gateway key revocation. Temporary stacks removed.
- No offline blocker. Real Google consent and Resend delivery remain [operator checks](CONSOLE_AUTH.md#phase-7c-operator-checklist). No live services contacted.

### 5. Phase 8A public landing completed

- Added the public page and Quickstart in Google mode. Local Overview stays at `/`. Preview at `/welcome`. Fixed dashboard links and non-owner key redirects to keep authenticated users in Overview.
- Verified animated synthetic examples, guardian keyboard feedback, copy-only Bash and PowerShell examples and zero API calls from landing and public Quickstart. Both themes passed layout and selected axe checks at 320, 768, 1366 and 1920 px. Reduced motion was exercised at 320 and 768 px.
- Frontend lint and build passed. Chrome passed 10 landing and auth tests plus 26 local console tests. Removed temporary stack and layout screenshot. No blockers or deployment. Optional manual check with Vite at `http://localhost:5173/welcome`.

### 6. Phase 8B interactive public demo completed

- Explore demo opens `/demo` with fixed synthetic Playground examples, local decisions and simulated replies. Registration starts separately. No API requests occurred during inspection, including in a tab sharing a valid member session.
- Frontend lint and build passed. Chrome passed 14 UI tests and 5 full-stack tests. Verified keyboard interaction, selected axe checks, 320/768/1366 px layouts, URL override rejection, repeat throttling and hourly limit reset. Removed temporary Docker services and network.
- No blockers. [Client limits](CONSOLE_AUTH.md#anonymous-demo) protect browser resources and are resettable. Keep hosting limits separate. No server demo session, live detector or provider is used.

### 7. Phase 9A offline deployment readiness completed

- Added multi-stage images, a public-only frontend, restricted gateway entry point, private Compose configuration, CI checks and [release runbook](DEPLOYMENT.md). No infrastructure was deployed. No public ports opened.
- Cached offline builds passed. Both read-only non-root containers ran without network egress. Verified migration refusal before upgrade, repeat upgrade, synthetic backup restoration to a second database, startup guards, health, readiness, trusted hosts, authentication and ten private mock calls. Under 2 vCPU / 2 GiB, listening took 30.6 s, peak was 1,121 MiB and ten calls took 1.16 CPU-seconds over 1.22 s.
- 50 backend tests, 14 browser regressions and one public release browser test passed. Lint, both frontend builds and Compose configuration checks passed. Removed rehearsal containers and verification image tags.
- Manual gates remain for hosted clean builds, dependency and image scanning, regional quotes, TLS and domain ownership, production recovery and future Google and Resend activation. Public console and live provider forwarding remain disabled.

### 8. Final project review and portfolio

- Fixed the untrusted verification endpoint, signed-in Quickstart workspace guidance, local Overview navigation and the default health service name. Reconciled the roadmap and moved persistent setup notes to [local development](LOCAL_DEVELOPMENT.md).
- Final offline run passed 579 backend tests in 176.73 s. Lint, both frontend builds and 47 browser tests passed across the release, auth, untrusted API, local console and full-stack suites.
- Rehearsed the [README walkthrough](../README.md#run-locally) with cached dependencies and a unique disposable project. Confirmed readiness, loopback Vite routes, one completed mock request, revocation and HTTP 401 on reuse. Cleaned up test services. No live provider, deployment, root environment edit, commit or push.
- See the [final report](FINAL_REVIEW.md) for outstanding risks, manual checks and commit groups. The [portfolio kit](PORTFOLIO.md) includes résumé bullets, screenshot guidance and a 90-second presentation.
