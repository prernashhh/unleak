# Architecture

Unleak is a single FastAPI application and a React frontend, backed by PostgreSQL.

```mermaid
flowchart LR
  App[Your application] -->|API key| Check[Inspect request]
  Check --> Policy{Policy}
  Policy -->|block| Stop[Refused]
  Policy -->|allow or redact| Model[Model provider]
  Model --> Reply[Inspect reply]
  Reply -->|block| Stop
  Reply -->|allow or redact| App
  Policy -.-> Audit[(Audit metadata)]
  Reply -.-> Audit
```

## Request flow

1. The API key identifies the workspace.
2. The request is validated against size and format limits.
3. Detectors inspect every message.
4. The workspace policies decide. When rules conflict, **block** wins over **redact**, which wins over **allow**.
5. An audit reservation is committed before anything is sent to the model.
6. The reply is inspected and the same rules apply.
7. The final decision is recorded, and only then is the reply returned.

If a detector, the policy set or the audit write fails, the request is refused.

## Detection

| Threat | How it is detected |
| --- | --- |
| Credentials | Pattern rules for common keys, tokens, passwords and private keys |
| Personal data | Presidio and a small English spaCy model, plus checks for emails, phone numbers and payment cards |
| Prompt injection | The Horizon Small classifier, run locally with ONNX Runtime |

Models are verified when the application starts and are never downloaded while it is running. The release image converts the classifier to a memory-mapped format at build time, which lowers memory use.

## Components

| Path | Responsibility |
| --- | --- |
| `backend/app/api` | HTTP routes, authentication and limits |
| `backend/app/gateway` | Inspection, redaction and forwarding |
| `backend/app/detection` | The detectors |
| `backend/app/policies` | Policy rules and evaluation |
| `backend/app/audit` | Audit records and console queries |
| `backend/app/providers` | Mock provider (default) and Groq (opt-in) |
| `frontend/src` | Console, public website and demo |

## Data and privacy

- Prompts and replies are not stored in the database or written to application logs. Audit records hold decisions, categories, timings and identifiers.
- API keys are stored as keyed hashes and shown only once. Provider credentials stay on the server.
- Every query, policy, key and event is scoped to a workspace.

## Sign-in

By default the console has no sign-in and only accepts connections from your own machine. Optional Google sign-in and email with password add member accounts and sessions.

## Scope

The API accepts non-streaming text chat completions. Tools, images and audio are not accepted. Personal data detection targets English.
