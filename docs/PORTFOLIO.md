# Unleak portfolio kit

**Think freely. Share safely.**

## Project description

Unleak is an AI security gateway for teams building applications with language models. It inspects outgoing prompts and incoming replies, applies workspace rules and shows developers why a request was allowed, redacted or blocked. A FastAPI service combines deterministic credential checks, English PII recognition and a local prompt-injection classifier. A React console lets developers test policies and review decisions without storing conversation text in the audit trail.

The project separates a browser-only demonstration, a Playground that runs real detectors and an authenticated gateway that calls a mock provider by default. The demo can be shown without a model API key. The private console and live forwarding remain gated. [Technical walkthrough](../README.md) · [Evaluation limits](PROTECTION_EVALUATION.md) · [Verification report](FINAL_REVIEW.md)

## Résumé bullets

- Built a FastAPI and PostgreSQL gateway for non-streaming LLM traffic with workspace-scoped HMAC authentication, request and response inspection, deterministic policy precedence and metadata-only audit events.
- Improved exact-span PII F1 from 54.1% to 73.8% on a 40-message synthetic holdout by distinguishing technical terms from names and locations. Reduced false positives from 27 to 14 on that set.
- Built a responsive React and TypeScript console for policy editing, synthetic inspection and request tracing, plus a browser-only demo isolated from workspace analytics.
- Rehearsed non-root Docker builds, Alembic migrations and a synthetic PostgreSQL restore. Measured a 1,121 MiB gateway memory peak under a 2 GiB limit in a local mock workload.

Choose two or three bullets relevant to the role. Retain the experiment qualifiers. The [original evaluation](PROTECTION_EVALUATION.md#phase-7b2-technical-context) still recorded three held-out PII misses. The [release rehearsal](DEPLOYMENT.md) measured one machine, with no external inference.

## Screenshot checklist

Use the [temporary stack](../README.md#run-locally), a fresh browser profile and synthetic examples. Wait for animations to settle. Capture one wide desktop layout and one narrow mobile layout. Use meaningful captions and alt text. Hide the address bar, bookmarks and notifications. Never capture credentials, a creation modal with a raw key, real user data, the outbox, verification URLs, private logs or browser developer tools.

| Shot | What to show | Suggested caption |
| --- | --- | --- |
| 1 | `/welcome` in light mode with the guardian and Email selected | A simulated gateway masks an email before forwarding. |
| 2 | `/demo` on mobile after Credentials → Run inspection | A synthetic password assignment stops before the provider. |
| 3 | `/playground` after inspecting the newsletter preset | Local detectors and workspace rules explain the result. |
| 4 | `/requests` with a Playground detail open | A finding, decision and stage timings without the original message. |
| 5 | `/policies` showing enabled baseline rules | Workspace rules determine which actions take precedence. |
| 6 | Overview in dark mode after a real local mock gateway request | Gateway totals exclude browser simulations and Playground activity. |

Show actual observed outcomes and counts. If a preset yields an unexpected result, explain it or repeat in a fresh disposable workspace. Do not edit metrics into a screenshot.

## 90-second product demonstration

Before recording, start the temporary stack, dismiss onboarding and run the [mock API example](../README.md#api-integration) once off camera. Revoke its key. Keep the Overview, landing page and Playground available in separate tabs.

| Time | Action and narration |
| --- | --- |
| 0–12 s | Open `/welcome`. “A developer can paste a credential into a model request without realizing it. Unleak checks what leaves the app and what comes back.” |
| 12–30 s | Choose Explore demo, Personal data and Run inspection. “This is a fixed example. Compare the original email with the placeholder the provider would receive.” |
| 30–42 s | Select Credentials and run again. “This policy stops the request. No provider reply is generated. The demo runs in the browser.” |
| 42–60 s | Switch to Playground and inspect the synthetic newsletter example. “Here the local detectors actually run. They can make mistakes, so I can inspect the findings and the policy behind this decision.” |
| 60–76 s | Open Requests and show a detail. “The inspector records categories, reasons and timings. It keeps the conversation out of the audit trail.” |
| 76–90 s | Return to Overview. “This activity came from an authenticated request to a local mock. Neither the public demo nor Playground inflates these gateway totals. The next step is evaluating more independent examples.” |
