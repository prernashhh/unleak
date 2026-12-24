# Sieve

> **Think freely. Share safely.**

Sieve is a developer-focused AI Security Gateway that sits between client applications and large language model (LLM) providers. It inspects prompts and responses, detects sensitive data and prompt injection attempts, enforces deterministic workspace policies, and records sanitized security events.

**Current Phase**: Phase 1 Complete (Foundation) — Phase 2 (Gateway engine) next.

## Documentation

| Document | Purpose |
| :--- | :--- |
| [AGENTS.md](./AGENTS.md) | Coding-session rules and engineering guardrails |
| [docs/PRODUCT.md](./docs/PRODUCT.md) | Product scope, target users, MVP capabilities, and core flows |
| [docs/DESIGN.md](./docs/DESIGN.md) | Brand identity, color/type tokens, mascot, UI pages, and checkpoint UX |
| [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) | Modular monolith boundaries, execution pipeline, and security model |
| [docs/DATABASE.md](./docs/DATABASE.md) | PostgreSQL schema, relationships, indexes, and audit-safety rules |
| [docs/ROADMAP.md](./docs/ROADMAP.md) | Phases 0–8 milestones and measurable acceptance criteria |

## Technology Stack

- **Backend**: Python, FastAPI, `uv`, Pydantic, HTTPX, SQLAlchemy, Alembic
- **Security & AI**: Presidio, spaCy, Regex, Hugging Face Transformers, Scikit-learn
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, React Router, Recharts
- **Database**: PostgreSQL
- **Providers**: Mock provider (initial), Groq (later)
- **Infrastructure & Testing**: Docker Compose, GitHub Actions, Pytest, Vitest, Playwright

## CI Workflow

GitHub Actions ([.github/workflows/ci.yml](./.github/workflows/ci.yml)) runs on all pushes and pull requests with two jobs:

- **`backend`**: Python 3.12 + `uv` (`uv.lock` cache), locked `uv sync --locked --dev`, an isolated `postgres:16-alpine` service (`sieve_test` with synthetic test credentials), `alembic upgrade head`, double `app.db.seed` idempotency check, and `pytest`.
- **`frontend`**: Node.js 24 (`package-lock.json` cache), `npm ci`, `npm run lint` (`oxlint`), and `npm run build` (`tsc -b && vite build`).

CI sets both `SIEVE_DATABASE_URL` and `SIEVE_TEST_DATABASE_URL` to the job's disposable PostgreSQL service. `UV_LOCKED=true` enforces the lockfile across backend commands.

For local Pytest runs, provision a separate database named `test` or ending in `_test` and set `SIEVE_TEST_DATABASE_URL` (default database `sieve_test` on port 5435). Before migrations, the fixture rejects the development database `sieve`, embedded connection strings and `dbname` overrides.

## Planned Repository Layout

```text
sieve/
├── .github/workflows/ci.yml  # Phase 1D
├── AGENTS.md
├── README.md
├── docker-compose.yml        # Phase 1B
├── docs/                     # Phase 0
├── backend/                  # Phase 1A/1B+ (FastAPI modular monolith + Pytest)
└── frontend/                 # Phase 1C+ (React/Vite console)
```
