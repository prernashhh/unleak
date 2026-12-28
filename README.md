# Unleak

**Think freely. Share safely.**

Unleak is an AI security gateway that keeps sensitive data and malicious instructions out of your language model traffic. Put it between your application and the model: it checks each request before it is sent and each reply before it comes back.

## What it does

- Finds credentials, personal data and prompt injection
- Allows, redacts or blocks each message according to your rules
- Gives your applications a chat completions API with their own keys
- Shows what happened to every request without storing the conversation

## Using the web app

| Page | What you can do |
| --- | --- |
| **Overview** | See how much traffic was allowed, redacted or blocked, and run a sample |
| **Playground** | Type a prompt and see what Unleak finds and what the model would receive |
| **Policies** | Choose what to allow, redact or block |
| **Requests** | Open any request to see its findings and the decision |
| **API Keys** | Create and revoke keys for your applications (requires sign-in) |

A good first run: open **Playground**, enter a message containing a made-up email address, select **Inspect prompt** and see the address redacted.

## Get started

You need Docker Compose, Python 3.12 and Node.js 24.

```sh
git clone https://github.com/prernashhh/unleak.git
cd unleak
python backend/evaluate_transformers.py fetch-horizon
docker compose up -d --build --wait backend
docker compose exec backend python -m alembic upgrade head
docker compose exec backend python -m app.db.seed
cd frontend
npm ci
npm run dev
```

Then open http://localhost:5173.

## Using the API

Set `UNLEAK_GATEWAY_KEY_PEPPER` to a long random value in a `.env` file, restart the backend and create a key:

```sh
docker compose up -d --wait backend
docker compose exec backend python -m app.workspaces.cli create my-app
```

Send your chat requests to Unleak using that key:

```sh
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"mock-echo-v1","messages":[{"role":"user","content":"Hello"}]}'
```

The default model is a local mock, so you can try the whole flow without a provider account. A blocked request returns `403`.

## How it works

```mermaid
flowchart LR
  App[Your application] --> Input[Inspect request]
  Input --> Policy{Your policy}
  Policy -->|block| Stop[Refused]
  Policy -->|allow or redact| Model[Language model]
  Model --> Reply[Inspect reply]
  Reply -->|block| Stop
  Reply -->|allow or redact| App
```

## Built with

FastAPI, PostgreSQL, React, TypeScript, Presidio, spaCy and ONNX Runtime.

More detail: [Architecture](docs/ARCHITECTURE.md) · [Setup and testing](docs/SETUP.md)
