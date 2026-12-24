# AGENTS.md

Instructions for coding agents working in the Sieve repository.

## Session Workflow

1. Read `README.md` and the relevant `docs/*.md` files before modifying code.
2. Implement only the requested task or active milestone item in `docs/ROADMAP.md`.
3. Avoid unrelated refactors, formatting churn, or unsolicited feature additions.
4. Run targeted tests for the modules you touched (`pytest`, `vitest`, or `playwright`) and verify they pass before finishing.
5. Update `docs/ROADMAP.md` when completing a task or phase deliverable.
6. Keep responses concise and report only verified file paths, commands, and observed test results.

## Non-Negotiable Engineering Guardrails

- **Privacy & Audit Safety**: Never log or persist raw prompts, raw responses, sensitive previews, or unkeyed prompt hashes in `security_events`, `detection_findings`, or application logs. Store sanitized event metadata only.
- **Credential Hygiene**: Store gateway API keys only as cryptographic hashes; keep upstream provider credentials in server environment configuration initially (DB-backed encrypted storage is deferred) and never expose them in API responses.
- **Auth & Workspace Isolation**: Start with a single seeded local workspace; enforce mandatory gateway API key authentication on proxy calls; keep the unauthenticated console strictly local-only until pre-deployment console auth is added. Scope all queries, policies, events, and configs by `workspace_id`.
- **Fail-Closed & Deterministic Controls**: Evaluate multiple enabled policies deterministically (`block` > `redact` > `allow`). Required detector failures must fail closed—never silently bypass inspection. Treat ML prompt-injection scores as probabilistic signals backed by deterministic policy rules.
- **MVP Boundaries**: Use free/open-source tooling, synthetic data for tests/demos, and only `MockProvider` (initially) and `Groq` (later). Do not add autonomous agents, extra providers, or unverified production-grade security claims.
