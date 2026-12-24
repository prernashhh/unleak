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
| `api/` | FastAPI routers (`/health`, `/v1/chat/completions`, `/api/v1/workspaces`, `/api/v1/policies`, `/api/v1/events`, `/api/v1/playground`), mandatory gateway key auth dependency, HTTP mapping | Business logic, direct SQL queries |
| `workspaces/` | Single seeded local workspace management (initially), gateway API key creation/revocation, cryptographic key hashing & verification | Accessing LLM providers |
| `gateway/` | Orchestrates the 5-stage checkpoint pipeline, validates OpenAI-compatible non-streaming text requests (rejecting streaming/tools/multimodal), handles `playground` vs `gateway` execution | Direct DB session management outside UoW/audit service |
| `detection/` | Pure inspection pipelines: PII (Presidio + spaCy), Credentials (compiled Regex), Prompt Injection (TF-IDF + Logistic Regression baseline; transformer candidates evaluated in Phase 4). Outputs normalized `Finding` objects; errors propagate for fail-closed handling | Persisting logs, mutating policies |
| `policies/` | Deterministic multi-policy evaluator: evaluates all enabled workspace policies in deterministic order (`priority ASC, created_at ASC, id ASC`) with `block` > `redact` > `allow` precedence | Calling external networks or ML models |
| `providers/` | `LLMProvider` protocol + implementations (`MockProvider` initially, `GroqProvider` in Phase 7 via HTTPX). Reads upstream provider credentials from server environment configuration | Reading workspace audit logs or client API keys |
| `audit/` | Persists sanitized event metadata only (`security_events` + `detection_findings`), stage timings, and character-count stats—never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes | Storing raw/preview prompts, responses, unkeyed hashes, or secret values |
| `db/` | SQLAlchemy 2.x async/sync engine, session lifecycle, Alembic migration config | Business/security logic |

## Frontend Module Boundaries (`frontend/src/`)

- `api/`: Typed HTTP client (`fetch`/wrapper) and TanStack Query hooks (`useOverview`, `useEvents`, `usePolicies`, `usePlaygroundRun`).
- `components/ui/`: shadcn/ui primitives styled with Sieve Tailwind tokens.
- `components/checkpoint/`: Reusable 5-stage checkpoint instrument component shared by Overview and Playground.
- `pages/`: Route views (`OverviewPage`, `RequestsPage`, `PoliciesPage`, `PlaygroundPage`) wired via React Router.

## Request & Response Execution Pipeline

1. **Authenticate & Scope**: `api/` enforces mandatory Bearer gateway API key authentication on `POST /v1/chat/completions` -> `workspaces/` verifies `key_hash` via `key_prefix` lookup and resolves `workspace_id`. Console/Playground requests bind to the single seeded local workspace in local-only mode (console auth required before public deployment).
2. **Validate Request**: `gateway/` validates OpenAI-compatible non-streaming text payload structure, model allowlist, and maximum character bounds; explicitly rejects unsupported features (`stream=true`, `tools`/`functions`, multimodal/image content).
3. **Detect (Request)**:
   - Deterministic Regex credential scanner runs first (zero-ambiguity secret patterns).
   - Presidio + spaCy PII analyzer detects entity spans (`EMAIL_ADDRESS`, `PHONE_NUMBER`, `PERSON`, etc.) when enabled.
   - Local prompt injection classifier (TF-IDF + Logistic Regression baseline; transformer candidates evaluated in Phase 4) computes `injection_score` ∈ `[0.0, 1.0]` when enabled.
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

## Security Boundaries & Key Management

- **Gateway API Keys**: Generated with high entropy (`sv_live_<prefix>_<secret>`). Only `key_prefix` and a keyed/salted cryptographic hash (`HMAC-SHA256` with server pepper or `Argon2id`) are stored. The raw key is shown once at creation.
- **Provider Credentials**: Stored strictly in server environment configuration (e.g., `GROQ_API_KEY`) initially—never stored in database tables or serialized in API responses. Database-backed encrypted credential storage is deferred.
- **Console Access Boundary**: Unauthenticated console endpoints are local-only during MVP development; authentication for the console is a mandatory gate before public deployment.
- **Workspace Isolation**: Every repository/service query requires `workspace_id` as an explicit parameter; cross-workspace IDs return `404`.
- **Fail-Closed Defaults**: If any required detector (credential regex, PII analyzer when enabled, or injection classifier when enabled) fails to load, errors, or times out, Sieve fails closed and refuses to forward the request rather than silently bypassing inspection.
