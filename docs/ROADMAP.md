# Development Roadmap

## Phase Overview

| Phase | Name | Status |
| :---: | :--- | :--- |
| 0 | Planning and documentation | Completed |
| 1 | Project foundation | Completed |
| 2 | Gateway engine | Pending |
| 3 | Data protection | Pending |
| 4 | Threat detection | Pending |
| 5 | Policy enforcement | Pending |
| 6 | Product interface | Pending |
| 7 | Security and reliability | Pending |
| 8 | Deployment | Pending |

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
- [x] Phase 1D: Set up GitHub Actions CI workflow (`.github/workflows/ci.yml` with isolated test PostgreSQL, Alembic + Pytest, frontend `npm ci` + `lint` + `build`, and local test-DB isolation)
- **Acceptance Criteria**: `docker compose up` starts PostgreSQL cleanly; `alembic upgrade head` succeeds on an empty DB; single local workspace seeds idempotently; `/health` returns `200 OK`; frontend builds with zero TypeScript errors; database tests reject development targets and database name overrides before migration.
- **Phase 1D verification**: Local locked sync dry run, fresh PostgreSQL 16 migration, repeated seed, Pytest, lint and production build passed. Clean installs and the hosted GitHub Actions run remain unverified.

## Phase 2: Gateway Engine
- [ ] Implement `workspaces/` module (single seeded workspace lookup + hashed gateway API key generation/verification)
- [ ] Implement `providers/` protocol and `MockProvider` (deterministic synthetic responses)
- [ ] Implement `gateway/` OpenAI-compatible `POST /v1/chat/completions` validation (non-streaming text only; explicit rejection of streaming, tools, and multimodal inputs), forwarding, and 5-stage checkpoint trace structure
- [ ] Expose mandatory-authenticated gateway endpoint and local-only API key management endpoints
- **Acceptance Criteria**: Valid gateway key authenticates and proxies non-streaming text requests to `MockProvider` in `< 50 ms` p95 overhead; unsupported features (`stream=true`, tools, multimodal) return explicit `400`/`422` errors; missing/invalid/revoked keys return `401`; cross-workspace key/resource access returns `404`; raw API keys never appear in DB or logs (verified by Pytest).

## Phase 3: Data Protection
- [ ] Implement Presidio + spaCy PII detector and deterministic placeholder redactor
- [ ] Implement deterministic Regex credential detector (API keys, bearer tokens, private key headers, cloud secrets)
- [ ] Implement post-provider response inspection for PII and credential leakage with fail-closed detector error handling
- [ ] Build synthetic PII + fake-credential test fixtures
- **Acceptance Criteria**: Pytest suite achieves `100%` detection on the synthetic credential fixture set and `≥ 95%` recall on synthetic PII fixtures; redacted prompts replace spans with typed placeholders (`[REDACTED:<TYPE>]`) before provider forwarding; response inspection catches simulated provider leaks; simulated detector failures fail closed (`503`) without calling the provider.

## Phase 4: Threat Detection
- [ ] Implement TF-IDF + Logistic Regression prompt injection baseline classifier (`Scikit-learn`)
- [ ] Evaluate pretrained Hugging Face Transformer candidates on the synthetic benchmark before selecting a model
- [ ] Enforce fail-closed behavior on required classifier load/inference failure or timeout
- [ ] Create synthetic benign vs. prompt-injection evaluation dataset
- **Acceptance Criteria**: Baseline TF-IDF + Logistic Regression model runs locally with zero network calls; transformer evaluation comparison report is recorded before selection; selected classifier achieves `≥ 85%` F1 and `≤ 10%` false-positive rate on the synthetic evaluation benchmark with p95 latency `< 150 ms` on CPU (or documented hardware baseline); classifier failures fail closed in Pytest.

## Phase 5: Policy Enforcement
- [ ] Implement `policies/` CRUD API and deterministic multi-policy evaluation engine (`priority ASC, created_at ASC, id ASC`; precedence `block` > `redact` > `allow`)
- [ ] Implement `audit/` metadata-only persistence (`security_events` + `detection_findings`, zero raw prompts/responses/previews/unkeyed hashes)
- [ ] Expose Overview metrics, Requests inspector, and Playground execution endpoints
- **Acceptance Criteria**: Multi-policy deterministic ordering and `block` > `redact` > `allow` precedence pass exhaustive unit tests; adversarial Pytest assertions confirm zero raw prompts, raw responses, sensitive previews, unkeyed prompt hashes, or fake credentials appear anywhere in `security_events`, `detection_findings`, or structured logs; workspace isolation tests pass across 2+ test workspaces.

## Phase 6: Product Interface
- [ ] Configure Sieve visual tokens (`#C8F54A`, `#242B24`, `#FF794A`, `#F6F7ED`, `#B9D9FF`, `#FFFFFF`), `Space Grotesk`, `DM Sans`, and guardian mascot SVG
- [ ] Build **Overview** page (illustrated welcome banner, 3 metrics, checkpoint visualization, recent events)
- [ ] Build **Requests** page (filters + progressive-disclosure detail drawer)
- [ ] Build **Policies** page (rule configuration, toggles, injection threshold slider)
- [ ] Build **Playground** page (synthetic presets + interactive 5-stage checkpoint animation & masked output)
- **Acceptance Criteria**: All 4 routes render cleanly with zero console errors; Vitest component tests pass; WCAG AA contrast checks pass on primary surfaces; interactive checkpoint visibly steps through all 5 stages and respects `prefers-reduced-motion`.

## Phase 7: Security and Reliability
- [ ] Add `GroqProvider` via HTTPX reading upstream credentials strictly from environment configuration (DB-backed encrypted credential storage remains deferred)
- [ ] Add console authentication prior to any public deployment (gating `Overview`, `Requests`, `Policies`, `Playground`, and API key endpoints)
- [ ] Add request size limits, rate/timeout guards, and security header middleware
- [ ] Implement Playwright E2E tests covering Overview, Policy update -> Playground block/redact -> Requests inspection
- [ ] Run redaction-leak, fail-closed, and adversarial test suite and document observed accuracy/latency results
- **Acceptance Criteria**: Groq integration works with mocked HTTPX tests and live optional env key; console routes require authentication when non-local deployment mode is enabled; Playwright E2E suite passes end-to-end; zero prompt/response/secret leakage across all E2E and adversarial tests; evaluation summary recorded before claiming production readiness.

## Phase 8: Deployment
- [ ] Author multi-stage production Dockerfiles for backend and frontend
- [ ] Harden `docker-compose.yml` (non-root users, healthchecks, secret env injection)
- [ ] Finalize GitHub Actions build/test workflow and operator deployment runbook
- **Acceptance Criteria**: Clean `docker compose up --build` boots full stack and passes smoke tests against PostgreSQL; all CI stages (lint, typecheck, Pytest, Vitest, Playwright) pass green.
