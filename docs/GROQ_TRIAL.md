# Controlled Groq trial

Operator only. This sends up to two synthetic prompts to Groq and can incur charges. Check [model access](https://console.groq.com/docs/models) for `openai/gpt-oss-20b`, [organization limits](https://console.groq.com/docs/rate-limits) and available spending controls first. A populated credential does not establish authorization or quota. Do not use customer data.

## 1. Start an isolated backend

Use PowerShell 7.3+ from the repository root with Docker Compose, the [pinned Horizon files](../README.md#linux-backend-development) and installed frontend dependencies. Reserve ports 18002 and 5173. Keep the existing `GROQ_API_KEY` and independent `SIEVE_GATEWAY_KEY_PEPPER` (at least 32 characters) in the private root `.env`. Leave its mock defaults unchanged. Never print Compose configuration, credentials or request bodies.

Run the following in one terminal. Keep it open for cleanup. The temporary project uses its own in-memory PostgreSQL service. The API binds to loopback. Only this container opts into forwarding. The database seed, health check and credential preflight do not contact Groq.

```powershell
$trial = 'unleak-trial-' + [guid]::NewGuid().ToString('N')
$compose = @('compose', '-p', $trial, '--profile', 'test')
docker @compose build backend
if ($LASTEXITCODE) { throw 'Build failed' }
docker @compose up -d --wait postgres-test
if ($LASTEXITCODE) { throw 'Trial database failed' }

$settings = @(
  'SIEVE_ENV=development'
  'SIEVE_PORT=18002'
  'SIEVE_CONSOLE_AUTH=local'
  'SIEVE_CONSOLE_LOCAL_ONLY=true'
  'SIEVE_PASSWORD_AUTH_ENABLED=false'
  'SIEVE_EMAIL_ENABLED=false'
  'SIEVE_DATABASE_URL=postgresql+psycopg://sieve_test:sieve_test_password@postgres-test:5432/sieve_test'
  'SIEVE_DEFAULT_WORKSPACE_SLUG=groq-trial'
  'SIEVE_DEFAULT_PROVIDER=groq'
  'SIEVE_DEFAULT_MODEL=openai/gpt-oss-20b'
  'SIEVE_MAX_REQUEST_BYTES=8192'
  'SIEVE_MAX_MESSAGES=4'
  'SIEVE_MAX_CONTENT_CHARS=1024'
  'SIEVE_GROQ_MAX_TOKENS=256'
  'SIEVE_PROVIDER_TIMEOUT_SECONDS=15'
  'SIEVE_EXTERNAL_FORWARDING_ENABLED=true'
)
$flags = foreach ($setting in $settings) { '-e'; $setting }
docker @compose run --rm -d --no-deps --name $trial -p 127.0.0.1:18002:8000 @flags backend sh -ec 'python -m alembic upgrade head && python -m app.db.seed && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers --no-access-log'
if ($LASTEXITCODE) { throw 'Trial backend failed' }
docker exec $trial python -c 'from app.config import Settings; import re,sys; s=Settings(); sys.exit(0 if re.fullmatch(r"[!-~]+",s.groq_api_key.get_secret_value()) and len(s.gateway_key_pepper.get_secret_value().strip())>=32 else 1)'
if ($LASTEXITCODE) { throw 'Check the private server credentials and restart the trial' }
$ready = $false
foreach ($attempt in 1..60) {
  try {
    $ready = (Invoke-RestMethod http://127.0.0.1:18002/health -TimeoutSec 3).status -eq 'ok'
    if ($ready) { break }
  } catch {}
  Start-Sleep 2
}
if (!$ready) { throw 'Trial backend unavailable. Stop and clean up.' }
```

In a second PowerShell terminal at the repository root, start a local dashboard. Close this terminal after the trial.

```powershell
$env:SIEVE_CONSOLE_AUTH = 'local'
$env:SIEVE_PASSWORD_AUTH_ENABLED = 'false'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18002'
npm.cmd --prefix frontend run dev
```

Open `http://localhost:5173`. Check that Overview is empty and the default policy enables credential blocking, PII redaction, injection blocking and response inspection. Stop if the workspace or settings differ. Playground never calls Groq.

## 2. Run the synthetic checks

In the first terminal, define this helper. It creates and revokes one disposable gateway key per check inside the container. It prints only the gateway HTTP status and a fixed error code. It never prints a raw completion. The endpoint is the local gateway.

```powershell
function Invoke-UnleakTrial([ValidateSet('block','allow','redact')][string]$Case) {
@'
import subprocess, sys
import httpx
samples = {
    "block": "ghp_" + "Q" * 36,
    "allow": "Summarize modular architecture boundaries.",
    "redact": "The newsletter contact address is reader@example.org.",
}
cli = [sys.executable, "-m", "app.workspaces.cli"]
created = subprocess.run([*cli, "create", "trial"], capture_output=True, text=True, check=True)
try:
    with httpx.Client(trust_env=False, timeout=45, follow_redirects=False) as client:
        response = client.post("http://127.0.0.1:8000/v1/chat/completions",
            headers={"Authorization": "Bearer " + created.stdout.strip()},
            json={"model": "openai/gpt-oss-20b", "max_tokens": 256, "stream": False,
                  "messages": [{"role": "user", "content": samples[sys.argv[1]]}]})
        print(response.status_code, response.json().get("error", {}).get("code", "completed"))
finally:
    subprocess.run([*cli, "revoke", created.stderr.strip().split()[-1]], check=True)
'@ | docker exec -i $trial python - $Case
  if ($LASTEXITCODE) { throw 'Stop and inspect the trial dashboard before any retry' }
}
Invoke-UnleakTrial block
```

Expect `403 policy_blocked`. Refresh Overview and inspect Requests. Check **Not sent to Groq**, a credential finding and no provider call stage. Stop on any unexpected result.

Run these individually only when ready for live traffic. Review each result before proceeding.

```powershell
Invoke-UnleakTrial allow
```

Expect `200 completed`, **Groq replied** and a response inspection stage.

```powershell
Invoke-UnleakTrial redact
```

Expect `200 completed` and a request email redaction. The offline transport test checked the exact outbound replacement `[REDACTED:EMAIL_ADDRESS]`. Live audit metadata cannot reconstruct the payload. With both expected replies and no further interventions, Overview shows three gateway requests, two interventions, two Groq replies and zero failures. A response policy can change the final decision. A model can also exhaust its completion allowance before producing usable text.

## Limits and failure handling

- Groq trials cap the inbound JSON body at 8,192 bytes, four messages and 1,024 characters per message. Oversized bodies return 413. Invalid fields or excess tokens return 400. Omitted completion limits default to the configured ceiling, at most 256 tokens. Input size is bounded in bytes and characters, not by an exact provider tokenizer.
- After request inspection, PostgreSQL permits three attempts per workspace per UTC minute and twelve per UTC day. The shared deployment ceiling is six per minute and twenty-four per day with the same database and gateway pepper. Fixed windows reset at their boundaries. Provider errors consume attempts. Local blocks do not.
- Stop on `429 gateway_rate_limited` (local budget) or `429 provider_rate_limited` (upstream limit). Check provider quota manually. No automatic retries. The deadline is at most 15 seconds per provider call. Invalid or oversized replies (over 64 KiB) fail closed. HTTP 502, 503 and 504 suppress upstream details. Review Requests before considering any retry. A timeout or interrupted audit may still represent billable work.
- The reply count measures validated provider responses, including replies later withheld. It is not a billing counter. Only metadata is stored.

## 3. Stop and discard the trial

Stop Vite with Ctrl+C. In the first terminal run the following even after errors. The project name is unique to this session. This discards its temporary audit records and rate counters. Keep the normal development backend in mock mode.

```powershell
docker stop $trial
docker @compose down
```
