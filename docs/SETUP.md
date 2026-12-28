# Setup

## Requirements

- Docker Compose v2.24 or later, with Linux containers
- Python 3.12
- Node.js 24

## Run locally

From the repository root:

```sh
python backend/evaluate_transformers.py fetch-horizon
docker compose up -d --build --wait backend
docker compose exec backend python -m alembic upgrade head
docker compose exec backend python -m app.db.seed
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The first command downloads the classifier (about 290 MB).

Keep the development stack on your own machine. The default console has no sign-in.

## Configuration

Settings are read from a `.env` file in the repository root. Start from [.env.example](../.env.example), which explains each one. Never commit `.env`.

| To enable | Set |
| --- | --- |
| API keys | `UNLEAK_GATEWAY_KEY_PEPPER` to a long random value |
| Google sign-in | `UNLEAK_CONSOLE_AUTH=google`, the `GOOGLE_*` values and `UNLEAK_CONSOLE_SESSION_PEPPER` |
| Email and password | Google sign-in, then `UNLEAK_PASSWORD_AUTH_ENABLED=true` and the email settings |
| Groq | `UNLEAK_EXTERNAL_FORWARDING_ENABLED=true` and `GROQ_API_KEY`, then select Groq for the server and workspace |

## Send a request

Set `UNLEAK_GATEWAY_KEY_PEPPER` in `.env`, restart the backend, then create a key:

```sh
docker compose exec backend python -m app.workspaces.cli create my-app
```

Then call the gateway with it:

```sh
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer $UNLEAK_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"mock-echo-v1","messages":[{"role":"user","content":"Hello"}]}'
```

A policy block returns 403. A missing or revoked key returns 401.

## Test

Backend:

```sh
docker compose --profile test up -d --wait postgres-test
docker compose run --rm --no-deps -e UNLEAK_CONSOLE_DOCKER_BRIDGE=false backend sh -c 'UNLEAK_ENV=test UNLEAK_DATABASE_URL="$UNLEAK_TEST_DATABASE_URL" python -m pytest -q -p no:cacheprovider'
docker compose --profile test stop postgres-test
```

Frontend, from `frontend/`:

```sh
npm run lint
npm run build
npx playwright install chromium
npm run test:e2e
```
