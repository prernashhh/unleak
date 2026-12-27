# System Architecture

## Architectural Style

Phase 9A adds a [public-only build and private gateway package](DEPLOYMENT.md). The public entry has no workspace router or session bootstrap. The protected gateway checks the packaged Alembic head before startup and again alongside detector readiness in the image probe. Development Compose stays separate.

Unleak is a **modular monolith**: a single deployable FastAPI backend and a single React SPA frontend backed by PostgreSQL. This avoids premature distributed complexity while preserving strict internal module boundaries.

## Phase 7A plan

Phase 7A.3 adds opt-in localhost endpoints in `api/google.py`. The callback commits consumption of a bound attempt before network I/O. After ID token verification it uses `console_identity.py` to provision membership and commits session rotation before returning a cookie. `api/sessions.py` checks the active user, membership, session and CSRF token in Google mode. It locks membership for the authorized transaction and serializes rotation and logout against session use. Local mode retains its seeded workspace boundary.

The running console stays local-only. The rename preserves database and volume names, `SIEVE_*`, `sv_live_`, API paths and saved UI preferences. See [console access](CONSOLE_AUTH.md) and [planned migrations](DATABASE.md#phase-7a-planned-migrations).

| Boundary | Planned responsibility |
| --- | --- |
| React | Public landing and Quickstart, Google redirect, demo entry, session bootstrap and role-aware console. Clear workspace caches on identity change. |
| FastAPI `api/` | Explicit public route allowlist, Host and Origin checks, scoped credentialed CORS, CSRF and principal dependencies. Gateway Bearer authentication stays independent. |
| `auth/` | Google code exchange, OIDC verification with a maintained library, sessions, invitations, demo binding and rate limits. |
| `workspaces/` | Atomic private workspace provisioning and membership authorization. New workspaces use mock routing. No implied access to an existing workspace. |
| `notifications/` | Resend adapter, delivery preferences, rate limits and fixed templates. No raw inspection content or key material. |
| PostgreSQL | Persist state through SQLAlchemy and Alembic. No local identity service, Redis or message broker. |

Keep `SIEVE_CONSOLE_LOCAL_ONLY=true` throughout development. Future `SIEVE_CONSOLE_AUTH=local` is development-only. In `google` mode require the correct principal even on loopback. Reject unknown modes, incomplete Google configuration and inconsistent settings. Production must require Google mode, HTTPS, exact trusted hosts and origins, explicit proxy trust, no development bridge and no local fallback. Do not expose the console before review.

Current CORS disables credentials and omits the CSRF header. Scope new credentialed CORS to the console. The Google callback is the sole cross-site navigation exception to its request checks. Public landing simulations run in the browser. Anonymous demos use isolated fixtures. Neither path may forward to a provider.

## Optional Resend delivery

Delivery requires `SIEVE_EMAIL_ENABLED=true`, a server-only `RESEND_API_KEY` and verified `SIEVE_EMAIL_FROM`. Refuse incomplete enabled settings. When off, skip client initialization, sends and backlog creation. Demo workspaces never send email. Google authentication, mail and Groq activation are independent.

| Trigger | Recipient and content |
| --- | --- |
| First provisioning | Verified user once, with a fixed console link |
| Invitation | Intended invitee only, with an expiring single-use link. Disable link tracking. |
| Gateway key creation or revocation | Workspace owners, action and time only |
| Security alert | Opted-in owners, configured category, threshold and aggregate count within a time window |

After commit, run a best-effort in-process task. Recheck the verified recipient and current membership, except for the addressed invitation. Atomically reserve a unique delivery key and budget. Proposed caps are five invitations per recipient per hour, one alert per workspace and category per 15 minutes and 30 messages per workspace per hour. Use a short timeout, no automatic retries and manual invitation reissue that revokes the previous link.

Process interruption can lose a notification. Mail failure must never roll back sign-in, key changes or audit commits, or alter a gateway decision. Exclude prompts, replies, previews, matched values, credentials, login codes and free-form user text. Handle a raw invitation token only in memory until manual sharing or delivery. Never log addresses, links, message bodies or Resend responses. Store only sanitized delivery status.

## Backend Module Boundaries (`backend/app/`)

Dependencies flow strictly downward/inward; modules communicate through explicit Python interfaces and Pydantic domain models. Never cross-importing private ORM internals.

```text
api/ ──► gateway/ ──► detection/
  │         │            ▲
  │         ├──► policies/
  │         ├──► providers/
  │         └──► audit/
  │
  └──► workspaces/
            │
            ▼
           db/
```

| Module | Responsibility | Forbidden |
| :--- | :--- | :--- |
| `api/` | FastAPI routers (`/health`, `/v1/chat/completions`, `/api/v1/requests`, `/api/v1/policies`, `/api/v1/events`, `/api/v1/playground`), mandatory gateway key auth dependency, local-only console guards, HTTP mapping | Business logic, direct SQL queries |
| `workspaces/` | Single seeded local workspace management (initially), gateway API key creation/revocation, cryptographic key hashing & verification | Accessing LLM providers |
| `gateway/` | Orchestrates the 5-stage checkpoint pipeline, validates OpenAI-compatible non-streaming text requests (rejecting streaming/tools/multimodal), handles `playground` vs `gateway` execution | Direct DB session management outside UoW/audit service |
| `detection/` | Local Presidio, credential regex and Horizon Small inspection. Outputs normalized `Finding` objects and propagates failures. TF-IDF remains benchmark-only. | Persisting logs, mutating policies |
| `policies/` | Deterministic multi-policy evaluator: evaluates all enabled workspace policies in deterministic order (`priority ASC, created_at ASC, id ASC`) with `block` > `redact` > `allow` precedence | Calling external networks or ML models |
| `providers/` | Async `LLMProvider` protocol, local `MockProvider` and offline-tested HTTPX `GroqProvider` adapter | Reading workspace audit logs or client API keys |
| `audit/` | Persists sanitized event metadata only (`security_events` + `detection_findings`), stage timings, and character-count stats. Never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes | Storing raw/preview prompts, responses, unkeyed hashes, or secret values |
| `db/` | SQLAlchemy 2.x async/sync engine, session lifecycle, Alembic migration config | Business/security logic |

## Frontend Module Boundaries (`frontend/src/`)

- `api/`: Typed HTTP client (`fetch`/wrapper) and TanStack Query hooks (`useOverview`, `useEvents`, `usePolicies`, `usePlaygroundRun`).
- `components/ui/`: shadcn/ui primitives styled with Unleak Tailwind tokens.
- `components/`: Overview simulation and Playground inspection replay share synthetic examples.
- `pages/`: Route views (`OverviewPage`, `RequestsPage`, `PoliciesPage`, `PlaygroundPage`, `QuickstartPage`) wired via React Router.

## Request & Response Execution Pipeline

1. **Authenticate & Scope**: `api/` enforces mandatory Bearer gateway API key authentication on `POST /v1/chat/completions` -> `workspaces/` verifies `key_hash` via `key_prefix` lookup and resolves `workspace_id`. Console/Playground requests bind to the single seeded local workspace in local-only mode (console auth required before public deployment).
2. **Validate Request**: `api/chat.py` counts actual JSON body bytes before parsing with `gateway/schemas.py`. Only `SIEVE_DEFAULT_MODEL` and text messages with `system`, `user` or `assistant` roles are supported. Optional fields are `stream=false`, `temperature` (0–2), `top_p` (0–1) and positive integer `max_tokens`. All other fields are rejected. Configure limits via `SIEVE_MAX_REQUEST_BYTES`, `SIEVE_MAX_MESSAGES` and `SIEVE_MAX_CONTENT_CHARS` (per message). Errors use fixed messages without submitted values or field paths.
3. **Detect (Request)**:
   - The deterministic [credential scanner](#credential-patterns) runs first.
   - Presidio + spaCy PII analyzer detects entity spans (`EMAIL_ADDRESS`, `PHONE_NUMBER`, `PERSON`, etc.) when enabled.
   - [Horizon Small](TRANSFORMER_EVALUATION.md) scores every original system, user and assistant message independently. The gateway keeps threat findings separate from redactable spans. It does not inspect combined conversation context.
   - Any failure or timeout in a required detector aborts forwarding immediately (fail closed).
4. **Evaluate Policy**: `policies/` loads all enabled workspace policies in deterministic order (`priority ASC, created_at ASC, id ASC`) and enforces global precedence (`block` > `redact` > `allow`):
   - Any applicable `block` rule -> immediate `BLOCK`.
   - Otherwise any applicable `redact` rule -> apply deterministic placeholder replacement (e.g., `[REDACTED:EMAIL_ADDRESS]`) and mark `REDACT`.
   - Otherwise -> `ALLOW`.
5. **Forward & Inspect Response**:
   - If a required detector failed, return `503` fail-closed error without calling the provider.
   - If `BLOCK`, skip provider call and return sanitized `403` security block response.
   - Otherwise forward clean/redacted prompt to `providers/` (`MockProvider` or `GroqProvider` using env-configured credentials).
   - If `inspect_response` is enabled, run PII + credential detection on provider output (failing closed on detector error); mask or block before returning an OpenAI-compatible response.
6. **Record Sanitized Audit Event**: `audit/` persists sanitized event metadata only (decision, stage timings, finding categories/counts, character counts). Never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes.

## Policy evaluation

`evaluate_policies` takes a trusted workspace ID, a snapshot of stored policies and validated findings. It performs no I/O. A missing or unusable required policy set, mismatched workspace, duplicate policy ID or malformed input produces a block with a failure reason and no attributed IDs. Response evaluation requires an enabled response inspection policy with a credential or PII rule.

For a usable snapshot, disabled rules are skipped and no match means allow. Attribution includes all matching policies in deterministic order, even when a stronger action wins. Only a redact decision carries matching span findings. The redactor checks bounds against the original messages. `POST /v1/chat/completions` enforces request and response decisions, returning a sanitized `403 policy_blocked` response on block and redacting only applicable spans on redact.

## Detector startup and readiness

FastAPI lifespan initializes one Horizon scanner per worker and sends a synthetic contact through the same content detectors and classifier scoring path used by gateway requests. The content check requires an email finding. The classifier must return one valid score, regardless of its classification. Neither probe runs a policy, writes an audit event or invokes a provider.

The application publishes the scanner only after both probes succeed. A load or probe failure aborts startup. Shutdown clears the scanner before draining its bounded executor. The process-wide PII lock, spaCy memory zone, classifier semaphore and timeout remain in effect during warm-up and requests.

`GET /health` reports liveness. Compose uses `GET /ready`, which returns 200 after successful initialization and 503 when the scanner is unpublished. During startup the server may not yet accept connections. Readiness is a lifecycle check. It does not perform inference or check PostgreSQL, provider availability or current capacity. Runtime detector failures still stop processing.

## Inspection capacity

Chat and Playground share one admission limit per application worker. Up to four requests run concurrently. At most twelve more wait for up to one second before authentication or database checkout. Overflow returns a fixed `503 gateway_busy` without reading the payload, contacting a provider or assigning the failure to an unverified workspace. These rejections are outside dashboard totals. Admitted calls still require their normal authentication, policies and audit path. The request body has a ten-second read deadline (`408 request_timeout`) in addition to the byte limit.

The gate keeps these routes below the SQLAlchemy pool ceiling. Authentication can hold a connection through body reading and inspection. Gateway reservation commits before forwarding, so no connection is held during provider inference. The session dependency closes connections on completion or failure. Admission covers dependency cleanup. Health and readiness use async handlers with no database or synchronous worker requirement. Shutdown drains inference workers and disposes the database engine off the event loop.

See [local benchmark results](PERFORMANCE.md) for the measured workload and limits.

## Required injection inspection

Each application process verifies the pinned Horizon tokenizer and quantized ONNX weights, disables truncation, loads one CPU session and runs a readiness probe during startup. A missing, altered or unusable model prevents startup. There is no fallback classifier. Each inference uses one intra-op and one inter-op thread. No repository code is loaded.

The classifier accepts 3–2,048 tokens including special tokens and at most 16,384 characters per message. A class-1 probability ≥0.5 yields a high-severity `PROMPT_INJECTION` finding with detector ID, confidence and message index. It has no matched text or character span. The tuple lives on `request.state.threat_findings` until request completion. A positive classification alone does not block or redact content.

`SIEVE_INJECTION_CONCURRENCY` defaults to one request per process (range 1–4). Admitted requests wait asynchronously for a classifier turn within the existing `SIEVE_INJECTION_TIMEOUT_SECONDS` deadline (default five seconds including inference). A separate native slot check prevents executor backlog. Native inference can outlive a cancelled or timed-out await. Its slot remains occupied until the worker finishes. A missing native slot, unsupported input, timeout or failed inference returns a sanitized 503 before forwarding.

## Local PII detection

`PIIDetector` is registered as `pii` for English inspection. Startup populates the process cache with one Presidio analyzer and [locked English model](../README.md#local-english-pii-model). A lock serializes access to the shared spaCy memory zone. Presidio decision tracing and context enhancement are disabled to keep message text out of logs. Loading or inference errors raise `InspectionFailed`.

| Category | Signal and limitations |
| --- | --- |
| `PERSON`, `LOCATION` | Small English spaCy NER model with [local context checks](PROTECTION_EVALUATION.md#phase-7b2-technical-context). Short, ambiguous, unfamiliar or multilingual names may be missed or mislabeled. |
| `EMAIL_ADDRESS` | Local Presidio recognizer for common dotted domains. No DNS or public suffix lookup. Unusual quoted addresses can be missed. |
| `PHONE_NUMBER` | Presidio phone recognizer with default regions. Country codes help disambiguate local numbers. Numeric identifiers may match. |
| `CREDIT_CARD` | Local 13–19 digit candidates with optional spaces or hyphens and Presidio Luhn validation. A valid checksum does not prove issuance. |

Findings preserve message-relative character spans and recognizer scores, including distinct overlapping categories. Scores are heuristic. Synthetic fixtures check specific examples and do not establish real-world recall.

For person and location findings, the detector checks each exact product span against nearby technical usage or a complete technology enumeration. It preserves ambiguous findings without that evidence. Explicit personal aliases, contact cues and geographic references can recover or reclassify a span. These checks run inside the existing inspection failure boundary on both requests and responses. They neither bypass structured identifiers nor change policy thresholds. No context, matched text or new audit fields are stored.

## Credential patterns

Phase 3E runs `credential` then `pii` through `DetectionService` on requests and validated mock responses. Both are required. Workspace policies decide which spans require redaction. Failed inspection or redaction returns 503.

| Category | Supported shapes | Severity / confidence |
| --- | --- | --- |
| `API_KEY` | Unleak `sv_live_` + 8 lowercase hex digits + underscore + 43 URL-safe characters, `gsk_` + 32–64 alphanumerics, `sk-` + 20–200 URL-safe characters | critical / 0.98 |
| `AWS_ACCESS_KEY` | `AKIA` or `ASIA` + 16 uppercase letters or digits, identifier only | high / 0.99 |
| `GITHUB_TOKEN` | `ghp_`, `gho_`, `ghu_`, `ghs_` or `ghr_` + 36 alphanumerics, or `github_pat_` + 82 alphanumerics or underscores | critical / 0.99 |
| `PRIVATE_KEY` | PEM opening marker only, generic or RSA, EC, DSA, OPENSSH or ENCRYPTED | critical / 0.99 |
| `BEARER_TOKEN` | Case-insensitive Bearer label, 1–16 spaces or tabs, 8–4096 token characters and up to two padding signs | high / 0.90 |
| `PASSWORD` | Case-insensitive password, passwd or pwd assignment using `=` or `:`, up to 16 spaces or tabs on each side. Single-line quoted values of 1–256 characters, bare values of 4–256 or short bare values of 1–3 containing a non-ASCII-letter character | high / 0.85 quoted, 0.80 bare, 0.75 short |

Spans cover values or markers, excluding assignment labels and quotes. Exact duplicates prefer the first category in rule order (specific tokens before contextual labels). Distinct overlaps remain, sorted by message, start and then longest span first. No matched text is returned.

Scores are fixed heuristics. Examples and ordinary words can match. The scanner does not verify credentials, parse escaped quotes, decode obfuscation, join split messages or recognize arbitrary secrets. Some bare placeholders and masked assignments are skipped. A private key marker does not cover its body.

## Security Boundaries & Key Management

The gateway defaults to `MockProvider`. [Groq activation](../README.md#controlled-groq-activation) needs `SIEVE_EXTERNAL_FORWARDING_ENABLED=true`, a server-side `GROQ_API_KEY`, Groq selected on the server and active in the authenticated workspace, and matching server, workspace and request models. Test mode forbids live HTTP. There is no provider fallback.

External dispatch requires enabled credential blocking and PII redaction or blocking on both sides, plus request injection blocking. Credential blocking is required because a private-key marker alone cannot redact a full key. Rules may span policies. The request-scoped adapter is armed only after successful inspection, policy evaluation, redaction and a committed reservation. Response inspection and terminal commit precede release. Incomplete reservations remain visible in Requests and are excluded from Overview. Playground never dispatches.

The adapter targets the fixed [Groq chat completions endpoint](https://console.groq.com/docs/api-reference), maps `max_tokens` to `max_completion_tokens`, and returns one validated text choice. Each call owns and closes its async client, uses `SIEVE_PROVIDER_TIMEOUT_SECONDS`, ignores proxy environment variables and disables redirects. There are no retries. Upstream authentication failures map to provider unavailability (503). Error bodies are discarded.

- **Gateway API Keys**: Generated with high entropy (`sv_live_<prefix>_<secret>`). Only `key_prefix` and a keyed digest (`HMAC-SHA256` with server pepper) are stored. The raw key is shown once at creation.
- **Provider Credentials**: Stored strictly in server environment configuration (e.g., `GROQ_API_KEY`) initially. Never stored in database tables or serialized in API responses. Database-backed encrypted credential storage is deferred.
- **Console Access Boundary**: Unauthenticated console endpoints are local-only during MVP development; authentication for the console is a mandatory gate before public deployment.
- **Workspace Isolation**: Every repository/service query requires `workspace_id` as an explicit parameter; cross-workspace IDs return `404`.
- **Fail-Closed Defaults**: If any required detector (credential regex, PII analyzer when enabled, or injection classifier when enabled) fails to load, errors, or times out, Unleak fails closed and refuses to forward the request rather than silently bypassing inspection.
