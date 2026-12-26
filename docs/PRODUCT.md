# Product Specification

## Overview

Applications integrating LLMs routinely risk leaking PII, API credentials, and internal context or falling victim to prompt injection. **Unleak** acts as a lightweight, developer-first security gateway between client applications and LLM providers, turning opaque model calls into observable, policy-enforced checkpoints.

The approved public name is Unleak. The current console still displays Sieve. [Phase 7A](CONSOLE_AUTH.md) plans a public landing page, Google sign-in, private workspaces, owner/editor/viewer access, an isolated anonymous demo and optional Resend notifications. Keep the current console local until the release checks pass.

## Target Users

- **AI Developers**: Integrating LLM APIs into apps while preventing accidental secret or PII leakage.
- **Software Companies**: Needing centralized, auditable guardrails across teams without vendor lock-in.
- **Engineering Teams**: Inspecting blocked/redacted traffic, tuning policies, and testing prompts interactively before shipping.

## MVP Scope

### 1. Gateway & Protection Core
- **Authenticated AI Gateway**: Mandatory workspace-scoped gateway API keys (stored hashed) authenticating client proxy requests against a single seeded local workspace initially.
- **Request Validation & Forwarding**: OpenAI-compatible `POST /v1/chat/completions` endpoint supporting non-streaming text requests initially; unsupported features (streaming, tool calling, multimodal inputs) are explicitly rejected.
- **Sensitive Data Detection & Redaction**: PII detection and masking (e.g., emails, phone numbers, names, IDs) prior to forwarding.
- **Credential Pattern Detection**: Deterministic regex matching for API keys, tokens, private keys, and secrets.
- **Local Prompt Injection Classifier**: Local ML scoring (starting with a TF-IDF + Logistic Regression baseline; transformer candidates evaluated in Phase 4) for adversarial instruction overrides and jailbreak patterns.
- **Configurable Policies**: Multiple enabled workspace policies evaluated in deterministic order with `block` > `redact` > `allow` precedence.
- **Response Inspection**: Post-provider output screening for leaked credentials, PII, or policy violations before returning to callers; required detector failures fail closed.
- **Sanitized Audit Events**: Structured event metadata logging (decision, stage timings, finding categories/counts). No raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes stored by default.

### 2. Developer Console UI (Local-Only Initially)
- **Overview Dashboard**: Essential metrics, checkpoint visualization, and recent sanitized security events.
- **Request Inspector**: Filterable event log with progressive disclosure of per-stage timings and finding metadata (categories, severities, counts).
- **Policy Management**: Create, toggle, prioritize, and tune multiple workspace security policies and thresholds.
- **Interactive Security Playground**: Live local sandbox to submit synthetic prompts and replay measured checkpoint stages after inspection.
- *Deployment Gate*: Console authentication must be implemented before any public deployment.

## Explicit MVP Constraints & Non-Goals

- **Providers**: Use `MockProvider` by default. Groq requires explicit activation. No other providers in MVP.
- **No Autonomous Agents**: Unleak inspects and enforces synchronously; it does not orchestrate autonomous tool-using agents.
- **Synthetic Data Only**: Demonstrations, benchmarks, and automated tests must use synthetic prompts and fake credentials.
- **Honest Security Posture**: Do not claim production-grade security without completing Phase 7 evaluation benchmarks.

## Core User Flows

1. **Gateway Proxy Flow**: Client sends a non-streaming text `POST /v1/chat/completions` request with a workspace gateway API key -> Unleak validates key and request features -> runs checkpoint pipeline (failing closed if a required detector errors) -> forwards clean/redacted prompt to provider -> inspects response -> logs sanitized event metadata -> returns OpenAI-compatible response or `403`/`503` block/failure payload.
2. **Policy Tuning Flow**: Engineer opens **Policies**, creates or updates enabled policies with priorities (`redact` PII, `block` credentials, injection threshold), and saves; subsequent gateway and playground calls evaluate all enabled policies deterministically.
3. **Playground Verification Flow**: Developer enters a synthetic prompt (e.g., containing a fake AWS key or injection phrase) in **Playground** and observes step-by-step stage outcomes (`Inspect` -> `Privacy` -> `Threat` -> `Policy` -> `Decision`) without persisting sensitive text.
4. **Incident Review Flow**: Team lead checks **Overview** metrics, clicks a flagged item in **Requests**, and reviews stage timings and detection finding metadata without exposing raw or previewed user input.
