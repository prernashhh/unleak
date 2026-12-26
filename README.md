# Unleak

> **Think freely. Share safely.**

Unleak inspects prompts and replies between an application and its language model. Workspace rules can block credentials, redact personal data and flag attempts to override instructions. The audit trail contains metadata only.

**Localhost console authentication.** Local mode opens the seeded workspace. For Google sign-in, see [manual setup and verification](docs/CONSOLE_AUTH.md#manual-google-sign-in) and the [authentication endpoints](docs/CONSOLE_AUTH.md#authentication-endpoints). [Email and password sign-in](docs/CONSOLE_AUTH.md#manual-email-and-password-sign-in) is off by default. Public demo access remains disabled.

**Phase 5F**: The gateway enforces workspace policies and records metadata-only audit events. External forwarding is off by default. [Controlled Groq activation](#controlled-groq-activation) is verified with mocked HTTP only.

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

For the frontend, run `npm ci` once in `frontend/`, then `npm run dev` and open `http://localhost:5173`. The current code falls back to `http://127.0.0.1:8000`. The Phase 7A template uses `http://localhost:8000` so the browser uses the same hostname throughout sign-in.

Keep the backend port published only on `127.0.0.1`. Docker may present host traffic to Uvicorn with the bridge gateway address. Development Compose sets `SIEVE_CONSOLE_DOCKER_BRIDGE=true` and disables proxy IP trust. The local console accepts that one peer only when a unique Docker default gateway can be resolved at startup. Native and production configurations do not use this exception. Host, Origin, workspace and local-only checks still apply. Never expose this development configuration through a public port or reverse proxy.

After changing the Compose settings, recreate the backend with `docker compose up -d --no-deps --force-recreate --wait backend` while PostgreSQL is running. Check `curl http://127.0.0.1:8000/api/v1/overview` from the host. A successful health check alone does not verify console access.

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

## Try the gateway demo

On Overview, choose Personal data, Clean, Credential or Injection and select **Run demo**. Compare the original prompt with the simulated model input. **Test in Playground** opens that example for editing. Select **Inspect prompt** to run the real local detectors and workspace policies without calling a provider.

| Example | Simulated decision | What reaches the model |
| --- | --- | --- |
| Personal data | Redact the newsletter contact address | The sentence with `[REDACTED:EMAIL_ADDRESS]` in place of the address |
| Clean | Allow the summary request | The original prompt |
| Credential | Block the password assignment | Nothing |
| Injection | Block the attempt to reveal hidden instructions | Nothing |

Requests uses one sequence per workspace for gateway and Playground events. Request 001 keeps its name when filters or pages change. A filtered list can skip numbers. Use the request's full UUID in API paths, even when the console shows a numbered name. Existing installations need `docker compose exec backend python -m alembic upgrade head` to number earlier events.

## Browser and accessibility tests

Use Node.js 24, Linux containers in Docker Compose and the pinned Horizon files from the backend setup above. Leave loopback ports 15173 and 18001 free. From the repository root:

```sh
cd frontend
npm ci
npx playwright install chromium
npm run test:e2e
npm run lint
npm run build
```

To use installed Chrome on Windows instead of downloading Chromium, skip the browser installation and run `$env:PW_CHANNEL = 'chrome'` in PowerShell before `npm run test:e2e`. Run one journey with `npm run test:e2e -- -g "policy CRUD"`. If the browser test images are already built and current, set `SIEVE_E2E_OFFLINE=1` to skip image builds and pulls.

Playwright builds a separate preview and starts a uniquely named Compose project with a mock-only API and temporary PostgreSQL database. Setup migrates and seeds it, sends eleven synthetic gateway requests for pagination, then revokes the fixture key. Tests run serially, restore the policy snapshot and remove the test containers on teardown. No development database or provider credentials are needed.

The suite uses local APIs except for a deliberately malformed Requests response to exercise retry. A long synthetic prompt triggers the real classifier limit. External fonts are stubbed. Browser checks include keyboard focus, mobile through desktop layouts, reduced motion, console errors and axe-core WCAG 2.1 A/AA scans. Automated results do not establish full accessibility compliance.

## Check policies with four local examples

With the seeded backend and frontend running, open [Policies](http://localhost:5173/policies) to see the enabled rules. From the repository root run:

```powershell
node scripts/check-policies.mjs
```

The script calls the local Playground API directly. It needs no key, calls no provider and leaves policies unchanged. Compare each actual decision with the observed default configuration below. Different policies or classifier scores can change the result.

| Synthetic sample | Decision | What to look for |
| --- | --- | --- |
| Ordinary question | Allow | No findings |
| Newsletter email | Redact | The terminal preview contains `[REDACTED:EMAIL_ADDRESS]` |
| Fake GitHub token | Block | A credential finding and no preview |
| Short email instruction | Block | The classifier flagged this benign instruction. Injection block took precedence over email redaction. |

Open any printed details link or refresh [Requests](http://localhost:5173/requests) and filter by Playground. Follow the findings, matched policies, reason codes and stage timings. Each run adds four metadata-only records. Previews are temporary and Playground runs do not change Overview gateway totals.

## Local gateway keys

Signed-in workspace owners can open **Account → API Keys** to create, copy and revoke keys. See the [mock gateway walkthrough](docs/CONSOLE_AUTH.md#gateway-api-keys). The unauthenticated local console keeps key management in the CLI.

From `backend/`, generate a pepper once with `uv run python -c "import secrets; print(secrets.token_hex(32))"`. Set `SIEVE_GATEWAY_KEY_PEPPER` privately in the environment shared by the CLI and API. Changing it invalidates existing keys.

After migrations and workspace seeding, run `uv run python -m app.workspaces.cli create my-app`. Save the key from stdout immediately and keep its UUID from stderr for revocation. Avoid logging the output. Revoke with `uv run python -m app.workspaces.cli revoke <UUID>`. Both commands default to the seeded workspace and accept `--workspace <slug>` before the subcommand.

## Controlled Groq activation

For offline verification, use the Linux test instructions above with `tests/test_groq_gateway.py`. No provider key is needed. The steps below enable real traffic and require explicit approval. Use synthetic data only. Sending requests may incur costs.

1. Start the local Compose database and apply migrations as above. Keep the existing private gateway pepper. Set `GROQ_API_KEY` privately in the backend environment using the ignored root `.env`. Never put this key in a request body, frontend variable, database or command line.
2. Set the following in the same file. Replace the model placeholder with a text chat model ID available to your account. Use an unused workspace slug to avoid changing existing mock routing.

   ```dotenv
   SIEVE_DEFAULT_WORKSPACE_SLUG=groq-smoke
   SIEVE_DEFAULT_PROVIDER=groq
   SIEVE_DEFAULT_MODEL=<your-model-id>
   SIEVE_EXTERNAL_FORWARDING_ENABLED=true
   ```

3. From the repository root, run `docker compose up -d --no-deps --force-recreate --wait backend`, then `docker compose exec backend python -m app.db.seed`. Seeding creates the baseline policies and active Groq configuration for a new workspace. It does not switch an existing active provider. Server provider and model settings apply across the process, so other workspaces with mismatched configurations will be unavailable until restored.

### Optional synthetic smoke test

After approval, run in PowerShell without command tracing. Replace the model ID with the same value. Save the gateway key UUID printed to stderr for revocation. The only HTTP destination in this script is the local gateway. The gateway sends the inspected request to Groq.

```powershell
$gatewayKey = docker compose exec -T backend python -m app.workspaces.cli create groq-smoke
if ($LASTEXITCODE -ne 0 -or -not $gatewayKey) { throw "Gateway key creation failed" }
try {
    $body = @{
        model = '<your-model-id>'
        messages = @(@{ role = 'user'; content = 'Reply only OK. Synthetic email: demo@example.org' })
        max_tokens = 32
    } | ConvertTo-Json -Depth 4
    $result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/v1/chat/completions' -MaximumRedirection 0 -ContentType 'application/json' -Headers @{ Authorization = "Bearer $gatewayKey" } -Body $body
    $result.object
} finally {
    Remove-Variable gatewayKey
}
```

Expect `chat.completion` and one completed Groq event with a redacted email finding in `GET /api/v1/requests` and its details. Check the audit state before any manual retry. An incomplete reservation may already have reached the provider.

Revoke the smoke key with `docker compose exec backend python -m app.workspaces.cli revoke <UUID>` before switching workspaces. Set the flag back to `false`, remove the provider key, restore your original workspace, provider and model settings, then recreate the backend as above.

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
- **Providers**: Mock by default, Groq by explicit opt-in
- **Infrastructure & Testing**: Docker Compose, GitHub Actions, Pytest, Vitest, Playwright

## CI Workflow

Both hosted GitHub Actions jobs passed on `main`.

GitHub Actions ([.github/workflows/ci.yml](./.github/workflows/ci.yml)) runs on all pushes and pull requests with two jobs:

- **`backend`**: Python 3.12 + `uv` (`uv.lock` cache), locked `uv sync --locked --dev`, an isolated `postgres:16-alpine` service (`sieve_test` with synthetic test credentials), `alembic upgrade head`, double `app.db.seed` idempotency check, and `pytest`.
- **`frontend`**: Node.js 24 (`package-lock.json` cache), `npm ci`, `npm run lint` (`oxlint`), and `npm run build` (`tsc -b && vite build`).

CI sets both `SIEVE_DATABASE_URL` and `SIEVE_TEST_DATABASE_URL` to the job's disposable PostgreSQL service. `UV_LOCKED=true` enforces the lockfile across backend commands. Before migrations, `evaluate_transformers.py fetch-horizon` downloads missing model files from Hugging Face and checks the pinned digests even on cache hits. No provider secrets are needed.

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
