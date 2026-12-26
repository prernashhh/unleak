# Database Schema

Database: **PostgreSQL** managed via **SQLAlchemy 2.x** and **Alembic**.

## Design Rules

1. **Workspace Isolation**: Every workspace-owned table includes `workspace_id` (`UUID`, `NOT NULL`, indexed) with foreign key to `workspaces.id` (starting with a single seeded local workspace).
2. **Metadata-Only Audit Logs**: `security_events` and `detection_findings` store sanitized event metadata only (decisions, stage timings, character counts, entity categories, counts, and confidence scores)—never raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes.
3. **Separated Credentials**: Client gateway keys (`api_keys`) are one-way hashed; upstream LLM provider API keys reside strictly in server environment configuration initially (database-backed encrypted credential storage is deferred).

## Entity Relationship Overview

```text
workspaces 1──* api_keys
workspaces 1──* provider_configs
workspaces 1──* policies
workspaces 1──* security_events 1──* detection_findings
```

## Tables

### 1. `workspaces`
Tenant boundary for keys, policies, provider settings, and audit events.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Default `gen_random_uuid()` |
| `name` | `VARCHAR(120)` | `NOT NULL` | Display name |
| `slug` | `VARCHAR(80)` | `UNIQUE, NOT NULL` | URL-safe identifier |
| `last_request_number` | `BIGINT` | `NOT NULL, DEFAULT 0` | Last allocated audit number for this workspace |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

### 2. `api_keys`
Hashed client credentials used to authenticate requests to the AI gateway.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `workspace_id` | `UUID` | `FK -> workspaces.id, NOT NULL` | Workspace scope |
| `name` | `VARCHAR(120)` | `NOT NULL` | Key label (e.g., `ci-eval-app`) |
| `key_prefix` | `VARCHAR(16)` | `NOT NULL` | Indexed lookup prefix (e.g., `sv_live_a1b2c3d4`) |
| `key_hash` | `VARCHAR(255)` | `UNIQUE, NOT NULL` | Cryptographic hash; raw key never stored |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Quick disable toggle |
| `last_used_at` | `TIMESTAMPTZ` | `NULL` | Updated on valid auth |
| `expires_at` | `TIMESTAMPTZ` | `NULL` | Optional expiration |
| `revoked_at` | `TIMESTAMPTZ` | `NULL` | Soft revocation timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

### 3. `provider_configs`
Non-secret upstream LLM provider selection and model defaults per workspace (provider API keys live in environment configuration; DB-backed encrypted credential storage is deferred).

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `workspace_id` | `UUID` | `FK -> workspaces.id, NOT NULL` | Workspace scope |
| `provider_type` | `VARCHAR(32)` | `NOT NULL` | `mock` \| `groq` |
| `default_model` | `VARCHAR(120)` | `NOT NULL` | e.g., `mock-echo-v1` or Groq model ID |
| `is_active` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Active provider per workspace |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

### 4. `policies`
Deterministic inspection and enforcement rules per workspace. Multiple enabled policies are evaluated in deterministic order (`priority ASC, created_at ASC, id ASC`) with enforcement precedence `block` > `redact` > `allow`.

Phase 5A accepts one rule per category and takes workspace identity from the caller outside the configuration payload. Priorities range from 0 to 2,147,483,647. An enabled policy requires at least one enabled rule. Only injection has a configurable confidence threshold. Phase 5B sets the default to Horizon's inclusive 0.50 finding cutoff. Lower thresholds cannot recover scores the detector did not emit. Nonempty custom patterns are unsupported. Reseeding preserves existing policy settings.

Migration `d1f50d78ab02` changes the server default and updates rows matching the original seed name, description, settings and unchanged timestamps. Review customized baselines separately. Downgrade restores only the server default to avoid overwriting explicit thresholds.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `workspace_id` | `UUID` | `FK -> workspaces.id, NOT NULL` | Workspace scope |
| `name` | `VARCHAR(120)` | `NOT NULL` | Policy name |
| `description` | `TEXT` | `NULL` | Human-readable purpose |
| `is_enabled` | `BOOLEAN` | `NOT NULL, DEFAULT true` | |
| `priority` | `INTEGER` | `NOT NULL, DEFAULT 100` | Lower evaluates first |
| `detect_pii` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Toggle Presidio PII check |
| `pii_action` | `VARCHAR(16)` | `NOT NULL, DEFAULT 'redact'` | `allow` \| `redact` \| `block` |
| `detect_credentials` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Toggle Regex secret check |
| `credential_action` | `VARCHAR(16)` | `NOT NULL, DEFAULT 'block'` | `block` \| `redact` |
| `detect_injection` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Toggle local ML classifier |
| `injection_threshold` | `DOUBLE PRECISION` | `NOT NULL, DEFAULT 0.50` | Range `0.0`–`1.0` |
| `injection_action` | `VARCHAR(16)` | `NOT NULL, DEFAULT 'block'` | `allow` \| `block` |
| `inspect_response` | `BOOLEAN` | `NOT NULL, DEFAULT true` | Scan provider output |
| `custom_patterns` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Bounded custom regex/keyword rules |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

### 5. `security_events`
Sanitized metadata-only audit record for every gateway and playground checkpoint run (no raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes).

Migration `30be02f7a912` assigns existing events numbers once in ascending `created_at, id` order per workspace. A PostgreSQL insert trigger atomically increments the workspace counter in the audit transaction. Concurrent inserts serialize on that workspace row. Rollback reverses the increment, finalization retains the reservation number and deleting an event never renumbers later requests. A downgrade drops the numbering data.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `workspace_id` | `UUID` | `FK -> workspaces.id, NOT NULL` | Workspace scope |
| `api_key_id` | `UUID` | `FK -> api_keys.id, NULL` | `NULL` when `source = 'playground'` |
| `request_number` | `BIGINT` | `NOT NULL, UNIQUE (workspace_id, request_number)` | Display only. Routing and authorization use UUIDs. |
| `policy_id` | `UUID` | `FK -> policies.id, NULL` | Primary deciding policy |
| `matched_policy_ids` | `JSONB` | `NOT NULL, DEFAULT '[]'` | Ordered UUIDs of evaluated/triggered policies |
| `source` | `VARCHAR(16)` | `NOT NULL` | `gateway` \| `playground` |
| `provider_type` | `VARCHAR(32)` | `NOT NULL` | `mock` \| `groq` |
| `model` | `VARCHAR(120)` | `NOT NULL` | Requested model identifier |
| `decision` | `VARCHAR(16)` | `NOT NULL` | `allow` \| `redact` \| `block` \| `error` |
| `prompt_char_count` | `INTEGER` | `NOT NULL, DEFAULT 0` | Request prompt character length |
| `response_char_count` | `INTEGER` | `NULL` | Provider response character length; `NULL` when blocked/failed |
| `injection_score` | `DOUBLE PRECISION` | `NULL` | Classifier score if executed |
| `failure_reason` | `VARCHAR(64)` | `NULL` | Fail-closed error code (e.g., `detector_unavailable`) |
| `latency_ms` | `INTEGER` | `NOT NULL` | Total gateway processing duration |
| `stage_timings` | `JSONB` | `NOT NULL, DEFAULT '{}'` | Per-stage status and duration ms |
| `status_code` | `INTEGER` | `NOT NULL` | HTTP status returned to caller |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

### 6. `detection_findings`
Normalized findings linked to an audit event (category and counts only, never matched secrets).

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `event_id` | `UUID` | `FK -> security_events.id ON DELETE CASCADE, NOT NULL` | Parent event |
| `workspace_id` | `UUID` | `FK -> workspaces.id, NOT NULL` | Redundant tenant key for safe direct filtering |
| `stage` | `VARCHAR(32)` | `NOT NULL` | `request_pii` \| `request_credential` \| `request_injection` \| `response_inspection` |
| `category` | `VARCHAR(64)` | `NOT NULL` | e.g., `EMAIL_ADDRESS`, `AWS_ACCESS_KEY`, `PROMPT_INJECTION` |
| `severity` | `VARCHAR(16)` | `NOT NULL` | `low` \| `medium` \| `high` \| `critical` |
| `action_taken` | `VARCHAR(16)` | `NOT NULL` | `flagged` \| `redacted` \| `blocked` |
| `confidence` | `DOUBLE PRECISION` | `NULL` | Detector confidence `0.0`–`1.0` |
| `match_count` | `INTEGER` | `NOT NULL, DEFAULT 1` | Number of matches in this category |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL, DEFAULT now()` | |

## Required Indexes

- `api_keys`: `(key_prefix)` for O(1) prefix lookup; `(workspace_id, is_active)`.
- `provider_configs`: `(workspace_id, is_active)`.
- `policies`: `(workspace_id, is_enabled, priority)`.
- `security_events`: `(workspace_id, created_at DESC)` for Overview and Requests pagination; `(workspace_id, decision, created_at DESC)`.
- `detection_findings`: `(workspace_id, event_id)`.
