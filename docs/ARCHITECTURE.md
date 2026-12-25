# System Architecture

## Architectural Style

Sieve is a **modular monolith**: a single deployable FastAPI backend and a single React SPA frontend backed by PostgreSQL. This avoids premature distributed complexity while preserving strict internal module boundaries.

## Backend Module Boundaries (`backend/app/`)

Dependencies flow strictly downward/inward; modules communicate through explicit Python interfaces and Pydantic domain models—never cross-importing private ORM internals.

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
| `api/` | FastAPI routers (`/health`, `/v1/chat/completions`, `/api/v1/workspaces`, `/api/v1/policies`, `/api/v1/events`, `/api/v1/playground`), mandatory gateway key auth dependency, local-only console guards, HTTP mapping | Business logic, direct SQL queries |
| `workspaces/` | Single seeded local workspace management (initially), gateway API key creation/revocation, cryptographic key hashing & verification | Accessing LLM providers |
| `gateway/` | Orchestrates the 5-stage checkpoint pipeline, validates OpenAI-compatible non-streaming text requests (rejecting streaming/tools/multimodal), handles `playground` vs `gateway` execution | Direct DB session management outside UoW/audit service |
| `detection/` | Local Presidio, credential regex and Horizon Small inspection. Outputs normalized `Finding` objects and propagates failures. TF-IDF remains benchmark-only. | Persisting logs, mutating policies |
| `policies/` | Deterministic multi-policy evaluator: evaluates all enabled workspace policies in deterministic order (`priority ASC, created_at ASC, id ASC`) with `block` > `redact` > `allow` precedence | Calling external networks or ML models |
| `providers/` | Async `LLMProvider` protocol, local `MockProvider` and offline-tested HTTPX `GroqProvider` adapter | Reading workspace audit logs or client API keys |
| `audit/` | Persists sanitized event metadata only (`security_events` + `detection_findings`), stage timings, and character-count stats—never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes | Storing raw/preview prompts, responses, unkeyed hashes, or secret values |
| `db/` | SQLAlchemy 2.x async/sync engine, session lifecycle, Alembic migration config | Business/security logic |

## Frontend Module Boundaries (`frontend/src/`)

- `api/`: Typed HTTP client (`fetch`/wrapper) and TanStack Query hooks (`useOverview`, `useEvents`, `usePolicies`, `usePlaygroundRun`).
- `components/ui/`: shadcn/ui primitives styled with Sieve Tailwind tokens.
- `components/checkpoint/`: Reusable 5-stage checkpoint instrument component shared by Overview and Playground.
- `pages/`: Route views (`OverviewPage`, `RequestsPage`, `PoliciesPage`, `PlaygroundPage`) wired via React Router.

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
6. **Record Sanitized Audit Event**: `audit/` persists sanitized event metadata only (decision, stage timings, finding categories/counts, character counts)—never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes.

## Policy evaluation

`evaluate_policies` takes a trusted workspace ID, a snapshot of stored policies and validated findings. It performs no I/O. A missing or unusable required policy set, mismatched workspace, duplicate policy ID or malformed input produces a block with a failure reason and no attributed IDs. Response evaluation requires an enabled response inspection policy with a credential or PII rule.

For a usable snapshot, disabled rules are skipped and no match means allow. Attribution includes all matching policies in deterministic order, even when a stronger action wins. Only a redact decision carries matching span findings. The redactor checks bounds against the original messages. `POST /v1/chat/completions` enforces request and response decisions, returning a sanitized `403 policy_blocked` response on block and redacting only applicable spans on redact.

## Required injection inspection

Each application process verifies the pinned Horizon tokenizer and quantized ONNX weights, disables truncation, loads one CPU session and runs a readiness probe during startup. A missing, altered or unusable model prevents startup. There is no fallback classifier. Each inference uses one intra-op and one inter-op thread. No repository code is loaded.

The classifier accepts 3–2,048 tokens including special tokens and at most 16,384 characters per message. A class-1 probability ≥0.5 yields a high-severity `PROMPT_INJECTION` finding with detector ID, confidence and message index. It has no matched text or character span. The tuple lives on `request.state.threat_findings` until request completion. A positive classification alone does not block or redact content.

`SIEVE_INJECTION_CONCURRENCY` defaults to one request per process (range 1–4). Excess work fails immediately. `SIEVE_INJECTION_TIMEOUT_SECONDS` defaults to five seconds across the request's entire classifier pass. The application returns a sanitized 503 before provider invocation on overload, unsupported classifier input, timeout or inference failure. Native inference can outlive a cancelled or timed-out await. Its slot remains occupied until the worker finishes. Shutdown drains workers off the event loop.

## Local PII detection

`PIIDetector` is registered as `pii` for English inspection. The process loads one [locked English model](../README.md#local-english-pii-model) on first use. A lock serializes access to the shared spaCy memory zone. Presidio decision tracing and context enhancement are disabled to keep message text out of logs. Loading or inference errors raise `InspectionFailed`.

| Category | Signal and limitations |
| --- | --- |
| `PERSON`, `LOCATION` | Small English spaCy NER model. Short, ambiguous, unfamiliar or multilingual names may be missed or mislabeled. |
| `EMAIL_ADDRESS` | Local Presidio recognizer for common dotted domains. No DNS or public suffix lookup. Unusual quoted addresses can be missed. |
| `PHONE_NUMBER` | Presidio phone recognizer with default regions. Country codes help disambiguate local numbers. Numeric identifiers may match. |
| `CREDIT_CARD` | Local 13–19 digit candidates with optional spaces or hyphens and Presidio Luhn validation. A valid checksum does not prove issuance. |

Findings preserve message-relative character spans and recognizer scores, including distinct overlapping categories. Scores are heuristic. Synthetic fixtures check specific examples and do not establish real-world recall.

## Credential patterns

Phase 3E runs `credential` then `pii` through `DetectionService` on requests and validated mock responses. Both are required. The gateway replaces all reported spans with typed placeholders before forwarding or returning content. A failed inspection or redaction returns 503. Configurable policy evaluation remains deferred.

| Category | Supported shapes | Severity / confidence |
| --- | --- | --- |
| `API_KEY` | Sieve `sv_live_` + 8 lowercase hex digits + underscore + 43 URL-safe characters, `gsk_` + 32–64 alphanumerics, `sk-` + 20–200 URL-safe characters | critical / 0.98 |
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

- **Gateway API Keys**: Generated with high entropy (`sv_live_<prefix>_<secret>`). Only `key_prefix` and a keyed/salted cryptographic hash (`HMAC-SHA256` with server pepper or `Argon2id`) are stored. The raw key is shown once at creation.
- **Provider Credentials**: Stored strictly in server environment configuration (e.g., `GROQ_API_KEY`) initially—never stored in database tables or serialized in API responses. Database-backed encrypted credential storage is deferred.
- **Console Access Boundary**: Unauthenticated console endpoints are local-only during MVP development; authentication for the console is a mandatory gate before public deployment.
- **Workspace Isolation**: Every repository/service query requires `workspace_id` as an explicit parameter; cross-workspace IDs return `404`.
- **Fail-Closed Defaults**: If any required detector (credential regex, PII analyzer when enabled, or injection classifier when enabled) fails to load, errors, or times out, Sieve fails closed and refuses to forward the request rather than silently bypassing inspection.
