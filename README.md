# Sieve

> **Think freely. Share safely.**

Sieve is a developer-focused AI Security Gateway that sits between client applications and large language model (LLM) providers. It inspects prompts and responses, detects sensitive data and prompt injection attempts, enforces deterministic workspace policies, and records sanitized security events.

**Current work**: [Phase 4E final held-out evaluation](docs/TRANSFORMER_EVALUATION.md). The gateway records threat findings in request memory only. Policy enforcement is pending and forwarding remains mock-only.

## Linux backend development

Use Docker Compose v2.24+ with Linux containers. Stop any native server using port 8000 first. From the repository root, prepare the pinned Horizon files on the host with Python 3.12, then start the backend. The preparation command downloads missing files (289 MiB) and verifies their digests. The application requires both files at startup and never downloads them.

```sh
python backend/evaluate_transformers.py fetch-horizon
docker compose up -d --build --wait backend
curl http://127.0.0.1:8000/health
```

For a new database or pending migrations, initialize or upgrade the development database.

```sh
docker compose exec backend python -m alembic upgrade head
docker compose exec backend python -m app.db.seed
```

Compose keeps the existing `sieve_pgdata` volume and connects through `postgres:5432`. The optional root `.env` supplies settings. The Linux Python 3.12 environment lives in `/opt/venv`, separate from Windows. Uvicorn reloads changes under `backend/app`. Rebuild after dependency changes.

For the frontend, run `npm ci` once in `frontend/`, then `npm run dev` and open `http://localhost:5173`. The default API URL is `http://127.0.0.1:8000`.

Run the backend suite from the repository root after building the image. Tests do not require port 8000.

```sh
docker compose --profile test up -d --wait postgres-test
docker compose run --rm --no-deps backend sh -c 'SIEVE_ENV=test SIEVE_DATABASE_URL="$SIEVE_TEST_DATABASE_URL" python -m pytest -q -p no:cacheprovider'
docker compose --profile test stop postgres-test
```

Both test URLs point to `postgres-test:5432/sieve_test` during this command. Stopping the test service discards its in-memory data. Use `docker compose stop` to stop development services. Avoid `down -v` to preserve PostgreSQL data.

## Local English PII model

From `backend/` with Python 3.12, run:

```sh
uv sync --locked --dev
uv run --locked python -m pytest tests/test_pii.py -q
```

The initial sync needs package registry and GitHub release access unless cached. The lock includes Presidio Analyzer 2.2.366, spaCy 3.8.11 and the official `en_core_web_sm` 3.8.0 wheel. No separate model download is needed. Inference runs offline. If native spaCy modules cannot load, required inspection fails closed. The locked suite was verified on Linux with Python 3.12.

## Local gateway keys

From `backend/`, generate a pepper once with `uv run python -c "import secrets; print(secrets.token_hex(32))"`. Set `SIEVE_GATEWAY_KEY_PEPPER` privately in the environment shared by the CLI and API. Changing it invalidates existing keys.

After migrations and workspace seeding, run `uv run python -m app.workspaces.cli create my-app`. Save the key from stdout immediately and keep its UUID from stderr for revocation. Avoid logging the output. Revoke with `uv run python -m app.workspaces.cli revoke <UUID>`. Both commands default to the seeded workspace and accept `--workspace <slug>` before the subcommand.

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
