# Phase 5E.4 security verification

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

## Remaining limitations

- **Overview accounting.** `backend/app/audit/queries.py` aggregates all gateway rows, including in-flight or interrupted `audit_incomplete` reservations. Totals and mean latency can therefore differ from completed-request metrics. Separate or exclude reservations before relying on terminal-only reporting.
- Interrupted reservations require review. They cannot establish whether dispatch completed. Do not replay them. Separate client submissions receive new IDs. Commit-failure simulations do not cover every crash or network partition.
- Loopback and header checks do not authenticate local processes. Console authentication remains required before public deployment. Verification used TestClient and synthetic fixtures, without live upstream calls, browser E2E or infrastructure log inspection.
- Privacy checks cover sampled values and sinks. Detection remains probabilistic and configured allow rules can pass content. No claim of exhaustive leak prevention or production readiness is made.
