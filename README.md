# Unleak

**Think freely. Share safely.**

Unleak is an AI security gateway for developers and engineering teams. A support assistant might send a customer's email address, a pasted password or instructions hidden in a document to a language model. Unleak inspects the request before forwarding, checks the reply before release and records the decision without storing the conversation in the audit trail.

[Run locally](#run-locally) · [Gateway example](#api-integration) · [Portfolio and demo](docs/PORTFOLIO.md) · [Verification report](docs/FINAL_REVIEW.md) · [Deployment](docs/DEPLOYMENT.md)

**Status** — Local portfolio application with an isolated public site build. Mock responses are the default. The private release gateway excludes console access, email and external forwarding. No public deployment or production usage is claimed.

## What you can try

| Surface | What happens |
| --- | --- |
| Landing page and demo | Compare four fixed synthetic examples in the browser. No detector, provider or audit calls. |
| Playground | Inspect an editable example with real local detectors and workspace policies. No model call. |
| Gateway | Authenticate a non-streaming text chat request. Allow, redact or block according to policy. Inspect the provider reply too. |
| Overview and Requests | Separate gateway totals from Playground activity. Inspect stage timings, findings, policy reasons and incomplete audit reservations. |
| Policies and API Keys | Configure rules and issue expiring, revocable keys. Key management in the console requires a signed-in workspace owner. Local mode uses the CLI. |

## Architecture

```mermaid
flowchart LR
  App[Server application] --> Auth[Bearer key and workspace]
  subgraph Gateway[FastAPI modular monolith]
    Auth --> Input[Validate and inspect request]
    Input --> Policy{Workspace policy}
    Policy -->|block| Stop[Withhold content]
    Policy -->|allow or redact| Reserve[Commit audit reservation]
    Reply[Inspect reply and apply policy] -->|block or failure| Stop
    Reply -->|allow or redact| Finish[Commit terminal event]
  end
  Reserve --> Model[Local mock by default]
  Model --> Reply
  Finish --> App
  Reserve --> DB[(PostgreSQL)]
  Finish --> DB
  Stop -. eligible events .-> DB
  Console[React console] --> API[Scoped console API]
  API --> DB
  API -->|Playground only| Input
```

Playground stops after request policy evaluation. The [standalone demo](docs/CONSOLE_AUTH.md#anonymous-demo) is a separate browser simulation. See [architecture](docs/ARCHITECTURE.md) and [schema](docs/DATABASE.md) for the boundaries.

## Run locally

Use PowerShell 7, Node.js 24, Docker Compose v2.24+ with Linux containers and Python 3.12. Start from the repository root. The disposable walkthrough uses the same fixture stack as the browser tests. It binds only to loopback on ports **15173** and **18001**. It has synthetic credentials and an in-memory database. Keep it on a trusted machine and use synthetic text only.

### Linux backend development

First-time preparation requires package and model downloads. Skip this block when dependencies, pinned models and the test images are already present. The Horizon preparation verifies pinned digests. Runtime inference stays local.

```powershell
python backend/evaluate_transformers.py fetch-horizon
docker pull postgres:16-alpine
docker compose -p unleak-portfolio -f frontend/e2e/compose.yaml build api
npm.cmd ci --prefix frontend
```

### Start the application

Use the project name below only for this temporary stack. The API automatically migrates and seeds its own PostgreSQL instance. The environment overrides apply to this terminal. They leave the private root configuration and development volume untouched.

```powershell
docker compose -p unleak-portfolio -f frontend/e2e/compose.yaml up -d --no-build --pull never --wait --wait-timeout 180
if ($LASTEXITCODE) { throw 'Demo stack did not become healthy' }
Invoke-RestMethod http://127.0.0.1:18001/ready
$env:SIEVE_CONSOLE_AUTH = 'local'
$env:SIEVE_PASSWORD_AUTH_ENABLED = 'false'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18001'
Set-Location frontend
npm.cmd exec --offline -- vite --host 127.0.0.1 --port 15173 --strictPort
```

Open [Overview](http://127.0.0.1:15173/), [Playground](http://127.0.0.1:15173/playground) or [public demo](http://127.0.0.1:15173/demo). The local console intentionally trusts loopback. For the persistent 5173/8000 stack used in Quickstart, see [local development](docs/LOCAL_DEVELOPMENT.md). For opt-in sign-in, see [console authentication](docs/CONSOLE_AUTH.md).

## API integration

In a second PowerShell 7 terminal at the repository root, create a disposable key and send a synthetic request. The key stays in memory. Avoid shell tracing and transcripts. Use the UUID printed separately by the CLI for revocation.

```powershell
$stack = @('compose', '-p', 'unleak-portfolio', '-f', 'frontend/e2e/compose.yaml')
$key = docker @stack exec -T api python -m app.workspaces.cli create walkthrough
if ($LASTEXITCODE -or -not $key) { throw 'Key creation failed' }
try {
  $body = @{
    model = 'mock-echo-v1'
    messages = @(@{ role = 'user'; content = 'Summarize modular architecture boundaries.' })
    stream = $false
  } | ConvertTo-Json -Depth 4
  $reply = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18001/v1/chat/completions' -MaximumRedirection 0 -ContentType 'application/json' -Headers @{ Authorization = "Bearer $key" } -Body $body
  $reply.object
} finally {
  Remove-Variable key
  $keyId = Read-Host 'Temporary key UUID'
  docker @stack exec -T api python -m app.workspaces.cli revoke $keyId
}
```

A successful mock request returns `chat.completion`. Find it under [Requests](http://127.0.0.1:15173/requests). Missing, expired or revoked credentials return 401. A policy block returns 403. The endpoint supports a subset of text chat completions. Streaming, tools and multimodal inputs are outside scope.

Stop Vite with Ctrl+C. In the second terminal, remove **only** the disposable project. This discards its temporary database.

```powershell
docker compose -p unleak-portfolio -f frontend/e2e/compose.yaml down
```

## Security controls and limits

- Gateway keys use HMAC-SHA-256 with a private pepper. Raw keys are returned once. Workspace identity comes from authentication. Keep provider credentials server-side.
- Workspace rules resolve conflicting actions in the order **block → redact → allow**. Required inspection failures fail closed. A response-side block withholds the reply after the provider has received the approved input.
- Audit records contain metadata such as decisions, timing, categories and identifiers. A crash can leave an incomplete reservation. It must not be treated as a successful request or a retry instruction. Infrastructure log redaction remains an operator responsibility.
- Detection is probabilistic. Technical names can trigger false positives and missed personal data can survive redaction. Small synthetic [PII and credential evaluations](docs/PROTECTION_EVALUATION.md) do not establish real-world coverage. See the [security audit](docs/SECURITY_AUDIT.md).

## Measured performance

| Local experiment | Observed result |
| --- | --- |
| [7B.3 bounded single worker](docs/PERFORMANCE.md), 30 warm serial requests, in-process mock | 58 ms p50, 171 ms p95, 552 ms first request |
| [9A Linux container rehearsal](docs/DEPLOYMENT.md), 2 vCPU quota and 2 GiB cap | 30.6 s to listen, 1,121 MiB peak gateway cgroup memory |
| Same 9A rehearsal, 10 short authenticated mock requests | 1.16 CPU-seconds over 1.22 s elapsed |

These are separate experiments. They exclude live provider latency and do not establish an SLA. Some 16-way bursts were rejected. The original sub-50 ms p95 gateway-overhead target has not been demonstrated.

## Technology stack

| Layer | Implementation |
| --- | --- |
| Console and public site | React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query |
| Gateway | Python 3.12, FastAPI, Pydantic, HTTPX, SQLAlchemy, Alembic, PostgreSQL 16 |
| Inspection | Presidio, spaCy, regex, Horizon via ONNX Runtime, scikit-learn evaluation baseline |
| Builds and tests | uv, npm, Docker Compose, GitHub Actions, Pytest, Playwright, axe-core |

### Local English PII model

The Python lockfile includes the English spaCy model. Injection inspection separately requires the pinned Horizon tokenizer and quantized model. Missing or corrupt assets prevent readiness. See [setup and evaluation](docs/LOCAL_DEVELOPMENT.md#local-english-pii-model).

### Controlled Groq activation

External forwarding is off by default. The [development trial](docs/GROQ_TRIAL.md) requires explicit operator activation and separate provider credentials. Automated tests use synthetic inputs and intercepted transport.

## Browser and accessibility tests

See [browser setup](docs/LOCAL_DEVELOPMENT.md#browser-and-accessibility-tests) and [final verification](docs/FINAL_REVIEW.md). The [CI workflow](.github/workflows/ci.yml) covers locked installs, migrations, Pytest, lint, builds, container rehearsal and public-site checks. Earlier hosted CI passed on main. The current workflow changes still need a hosted run.

## Project documentation

[Product](docs/PRODUCT.md) · [Design](docs/DESIGN.md) · [Roadmap](docs/ROADMAP.md) · [Overnight progress](docs/OVERNIGHT_PROGRESS.md) · [Deployment prerequisites](docs/DEPLOYMENT.md) · [Contributor instructions](AGENTS.md)
