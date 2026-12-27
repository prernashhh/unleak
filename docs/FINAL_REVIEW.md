# Unleak final review

**Decision** — Suitable for a local portfolio demonstration with synthetic data. Public console access and external production forwarding remain gated. No deployment, provider validation or production traffic is implied.

## Pre-deployment audit, 2026-12-27

**Verdict: not ready for public deployment.** Release images have no High or Critical finding with an available fix, and the offline rehearsal passes on them. See the [scan results](SECURITY_AUDIT.md#dependency-and-image-scan--2026-12-27).

**Verified on the patched images:** 588 backend tests (network isolated, one native thread per library) and `deploy/smoke.py`, covering public routes and private route denial, startup guards, repeated migration, restore into a second database, readiness, trusted hosts, key authentication and revocation. Browser suites were not rerun; no frontend source changed during this audit.

**Release blockers**

1. Hosted CI and a clean hosted build have not run on the uncommitted changes.
2. Ingress with TLS, request rate and body limits and metadata-only access logs does not exist yet.
3. The production database, its CA mount, least-privilege roles and a restore rehearsal on the target are not set up.
4. The owner has not accepted the unfixed base-image findings, including two Critical ones in `perl-base`.
5. Model and dependency redistribution review and image signing are outstanding.

**Deferred:** CPython 3.13 upgrade, a smaller runtime image without `uv` or Perl, updating the local PostgreSQL image, general application rate limiting, and the open console features. The public console stays disabled.

## Delivery by phase

| Phase | Delivered | Boundary |
| --- | --- | --- |
| 0–1 | Product and design direction, modular monolith, infrastructure, migrations, CI | Earlier hosted CI passed. New release jobs still need hosted verification. |
| 2 | Workspace-key authentication, text chat validation, provider abstraction and checkpoint metadata | No streaming, tools or multimodal calls. Original overhead target unproven. |
| 3–4 | Credential patterns, Presidio/spaCy PII redaction and local Horizon classifier | English synthetic evaluations. Classifier scores and named entities can be wrong. |
| 5 | Deterministic policy precedence, response checks, metadata-only audit reservations, bounded Groq adapter | Mock is the default. Three earlier live outcomes were reported by the operator. No live requests in this review. |
| 6 | Overview, Requests, Policies, Playground, Quickstart, responsive themes and accessibility checks | Playwright coverage. No installed Vitest suite or complete accessibility certification. |
| 7A | Local Google and password auth, verification, workspace roles, sessions and owner key lifecycle | Partial. Invitations, owner membership changes, workspace picker, alerts, password change and account linking remain open. |
| 7B.1–4 | Startup warm-up, PII context, capacity limits and production hardening | Load and detection limitations below. |
| 7C | Offline authentication and replay checks | Real OAuth consent and Resend delivery require an operator. |
| 8A–B | Public landing page and interactive preset demo | Four fixed examples. No user-supplied input, workspace, provider, inference or audit writes. |
| 9A | Non-root release images, restricted public bundle, private gateway, migration and recovery rehearsal | Preparation only. No public infrastructure. |

## Final review changes

- Aligned the default health service name with Unleak. Kept existing environment keys, protocol headers, volumes and database identifiers.
- Fixed local Overview navigation at `/overview`. The authenticated Quickstart now directs owners to their workspace keys. The old CLI instructions targeted the separate seeded workspace.
- Closed the verification-page trust gap described in the [security audit](SECURITY_AUDIT.md). The negative browser test uses an untrusted loopback address.
- Reconciled roadmap status and product copy. Added a [portfolio kit](PORTFOLIO.md) and [isolated walkthrough](../README.md#run-locally).

## Verification

Full backend Pytest ran with synthetic settings, both database URLs set to the same disposable PostgreSQL 16 test database, a read-only source mount, one native thread per library and no external network. Both runs passed 579 tests. The final run after the health change took 176.73 seconds.

| Final local check | Result |
| --- | --- |
| Frontend lint, TypeScript, normal and public-only builds | Passed |
| Release site, route denial, CSP and standalone demo | 1 passed |
| Authentication, landing and preset demo | 14 passed |
| Misconfigured verification API | 1 passed |
| Local console, dashboard, Playground, policy CRUD, themes and responsive layouts | 26 passed |
| Full-stack Google and email fixtures, session, key lifecycle and demo isolation | 5 passed |

All 47 browser tests passed across five runs. No unresolved test failures or broken routes were observed on the covered journeys. Native browser and provider behavior outside those scenarios remains unverified.

Browser runs use installed Chrome, local assets and intercepted external services. The untrusted-origin scenario is a separate build. From `frontend/` in PowerShell with the pinned artifacts, cached images and dependencies ready, run the suites sequentially. Leave ports 8080, 15173–15175, 18000 and 18001 free. The Docker suites create their own disposable databases.

```powershell
$env:PW_CHANNEL = 'chrome'
$env:SIEVE_E2E_OFFLINE = '1'
$env:AUTH_API_PORT = '18000'
npm.cmd run lint
npm.cmd run build
npm.cmd run build:site
npm.cmd exec --offline -- playwright test --config playwright.site.config.ts
npm.cmd exec --offline -- playwright test --config playwright.auth.config.ts --timeout=180000
$env:UNLEAK_TEST_UNTRUSTED = '1'
try {
  npm.cmd exec --offline -- playwright test --config playwright.auth.config.ts --timeout=180000
} finally {
  Remove-Item Env:UNLEAK_TEST_UNTRUSTED
}
npm.cmd exec --offline -- playwright test --config playwright.config.ts
npm.cmd exec --offline -- playwright test --config playwright.fullstack.config.ts --timeout=180000
```

For backend reproduction use the [network-isolated instructions](CONSOLE_AUTH.md#backend-regression-checks) with `-e OMP_NUM_THREADS=1 -e MKL_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1` on the Pytest container. This changes native parallelism only. Classifier deadlines and decision thresholds were unchanged.

### Previously recorded measurements

These experiments predate the final verification. Unit and browser tests are not new measurements of latency or accuracy.

- [PII context](PROTECTION_EVALUATION.md#phase-7b2-technical-context) on 40 held-out synthetic messages improved exact-span precision from 42.6% to 63.2%, recall from 74.1% to 88.9% and F1 from 54.1% to 73.8%. False positives fell from 27 to 14 and misses from 7 to 3. P95 for just the credential and PII checks increased from 25.39 to 28.77 ms.
- [Bounded mock run](PERFORMANCE.md) measured 58 ms warm p50 and 171 ms p95 across 30 serial in-process requests. Two bounded 16-way runs completed 60/64 and 64/64 requests. These samples do not establish an SLA.
- [Release rehearsal](DEPLOYMENT.md) recorded 30.6 seconds to listening, 1,121 MiB peak gateway cgroup memory and 1.16 CPU-seconds over 1.22 seconds for ten short mock requests. PostgreSQL was separate. The two-CPU quota and 2 GiB gateway limit are a starting point for testing.

## Remaining risks and manual work

1. One name was undetected and two person spans had category or boundary errors on the context holdout. Technical false positives remain. Evaluate new independent examples before tuning. Do not use the demo to estimate detection quality.
2. Resource pressure has caused classifier timeouts. Admission can reject excess work. Test long messages, burst traffic, database pool pressure and recovery on the target host. Investigate incomplete reservations without blindly retrying provider calls.
3. Local mode trusts loopback. Keep the development stack private. Production deliberately excludes the console. Public authentication needs HTTPS origins, secure cookies, proxy and CSRF review, separate registration controls and the [Google and Resend checklist](CONSOLE_AUTH.md#phase-7c-operator-checklist). Password recovery and MFA are unavailable. No automatic account linking.
4. The public demo throttle is resettable in the browser. Configure static host and gateway ingress limits independently. The generated local fixture key and data are for demonstration only. Quickstart's normal local port is 8000. The [disposable commands](../README.md#api-integration) instead use 18001.
5. Manually review screen-reader announcements, keyboard flow, real mobile browsers and screenshots. Confirm consent and sender delivery only in a separately authorized private environment. The [Groq trial](GROQ_TRIAL.md) is optional and operator-only.
6. Before deployment, require clean hosted builds and advisory scans, model redistribution review, immutable images, independent secrets, managed TLS, DNS ownership, cost confirmation, monitored readiness, metadata-safe logs and a tested backup restoration and rollback plan. The [release runbook](DEPLOYMENT.md) covers commands and operational gates. Rebuild the images after final code changes.

## Suggested commit groups

Review the existing working tree by hunk. Some files contain changes from multiple phases. Keep each change with its tests and exclude private configuration, raw samples, test output and downloaded model artifacts.

1. Gateway inspection, audit durability, controlled provider routing and backend regression tests.
2. Detector startup, context fixtures, concurrency limits, benchmarks and evaluation documentation.
3. Console authentication, key permissions, configuration hardening and verification trust regression.
4. Dashboard metrics, Quickstart, member and local navigation, UI and accessibility tests.
5. Public landing, isolated demo, public routes and browser tests.
6. Release images, CI, operational scripts and deployment documentation.
7. Product, roadmap, README, verification report, portfolio and progress notes.

## Run the application

Use the [exact PowerShell setup and mock request](../README.md#run-locally) from the repository root. It includes first-time preparation, an offline startup path, temporary key revocation and scoped cleanup. To use the persistent development stack separately, see [local development](LOCAL_DEVELOPMENT.md).

The cached local walkthrough was rehearsed with a unique project name. The API became ready and Vite served the four walkthrough paths on loopback. An authenticated mock call returned `chat.completion`. After revocation the same key returned 401, and Overview reported one completed request. The Vite process, temporary containers and network were removed. First-time downloads were not run.
