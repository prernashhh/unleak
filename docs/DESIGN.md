# Design System & UX Specification

## Brand Identity

- **Product Name**: Sieve
- **Tagline**: *Think freely. Share safely.*
- **Design Direction**: **Playful protection** — inspired by digital guardians, inspection checkpoints, and retro-futuristic scientific instruments.
- **Tone**: Lively, minimal, modern, and professional.
- **Anti-Patterns (Avoid)**: High-density "wall of telemetry" dashboards, generic purple AI gradients, dark terminal/hacker aesthetics, and decorative charts without clear operational decisions.

## Color Palette & Accessible Contrast

Brand colors are the same in both themes. Lime, orange and blue fills always carry `dark-ink` text.

| Brand token | Hex | Role |
| :--- | :--- | :--- |
| `electric-lime` | `#C8F54A` | Primary accent, guardian eyes, active navigation, allow indicator |
| `safety-orange` | `#FF794A` | Block and high-severity states |
| `ice-blue` | `#B9D9FF` | Redacted and informational states |
| `forest` | `#19392F` | Welcome banner and checkpoint header |
| `dark-ink` | `#242B24` | Text on brand fills, code blocks |

| Theme token | Light | Dark | Role |
| :--- | :--- | :--- | :--- |
| `canvas` | `#F4F5F6` | `#131416` | Page background |
| `surface` | `#FFFFFF` | `#1C1E20` | Cards, dialogs, form controls |
| `subtle` | `#ECEEF0` | `#27292C` | Hover rows, inset panels |
| `ink` | `#242B24` | `#F1F2F3` | Body text |
| `muted` | `#53595F` | `#ACB1B7` | Secondary text |
| `line` | `#D9DCE0` | `#383B40` | Decorative dividers |
| `control` | `#80868D` | `#747A82` | Input and button borders |
| `accent` | `#19392F` | `#C8F54A` | Links, focus, control accents |
| `primary` / `on-primary` | `#19392F` / `#FFFFFF` | `#C8F54A` / `#242B24` | Primary buttons |

Tokens are defined once with CSS `light-dark()` in `frontend/src/index.css`. Use theme tokens in components, never fixed white or gray backgrounds. Body text must meet WCAG AA (4.5:1). There are no charts.

### Theme selection

The header button switches between light and dark. Without a saved choice, the first visit follows the operating system. A choice is stored as `sieve.theme` in local storage and applied before first paint. A manual change cross-fades colors over 200 ms.

## Layout

The shell spans the viewport with 1 to 3.5 rem side margins, up to 104 rem. Wide screens add columns instead of stretching controls: Overview traffic beside recent requests (from 1280 px), policy rules in one row, fixed-width request filters, and Quickstart instructions beside code. Narrow screens stack.

## Motion

- Pages rise in on section changes. Lists stagger briefly, dialogs pop and the request panel slides from the right.
- Loading states show placeholder lines. They never show placeholder values, and metrics are not animated through intermediate numbers.
- The header stays visible while scrolling from 640 px. Ctrl+Enter inspects in Playground, and stacked layouts scroll to the result.
- Refresh icons complete at least one full turn per accepted click and keep turning while loading.
- Buttons press in slightly. Primary buttons lift on hover.
- The guardian waves on pointer hover and in its Playground reactions.
- Focus rings are 3px accent outlines with a canvas halo, so they stay visible on lime, forest and dark surfaces.
- `prefers-reduced-motion` removes movement. Refresh buttons stay usable and loading states keep their text or disabled state.

## Typography

- **Headings**: `Space Grotesk` (geometric, retro-futuristic precision; weights 500–700).
- **Interface & Body**: `DM Sans` (clean legibility for tables, controls, and descriptions; weights 400–600).
- **Monospace**: System monospace for code samples, API key prefixes, identifiers and structured metadata.

## Console language and references

- Lead with the decision, then show findings and timings. Use plain text for metadata and reserve colored badges for actionable states. Keep policy descriptions and technical reason codes expandable.
- Display the stored workspace number as Request 001, Request 002 and so on, with at least three digits. Filters and pagination never change it. Use full UUIDs for routing, authorization, cache keys, record selection and mutations.
- Show current policy names or “Policy unavailable” for unresolved matches. Display the seeded default as Default protection and preserve its stored name in the editor.
- Show the workspace name on Requests. Display Local Default as Local workspace. Label gateway providers Local mock provider and Groq. Playground never calls a provider.
- Use the same finding labels in filters and results. Avoid repeated summaries, decorative symbols and em dashes. Show missing measurements as unavailable or omit them.

## Mascot

- **Character**: A compact, friendly robotic guardian with `electric-lime` (`#C8F54A`) eyes and a clean retro-futuristic silhouette (rounded instrument chassis, subtle visor/lens motif).
- **Usage**: Keep the Overview banner still at rest and wave on pointer hover. In Playground, the guardian nods and waves after allow or redact and tilts on block or failure. Always pair motion with a text outcome.

## Information Architecture (5 Main Pages)

1. **Overview (`/`)**
   - **Welcome Banner**: The existing illustrated guardian and Playground link. Connection status stays in the navigation.
   - **Gateway demo**: Place a synthetic, user-triggered walkthrough above the real metrics. Keep the sample input, decision and forwarding destination together.
   - **Three Essential Metrics**: Total Inspected Requests, Redacted/Blocked Interventions, and Average Checkpoint Latency (avoid extra vanity charts; at most one restrained Recharts trend spark/bar if operationally useful).
   - **Recent Security Events**: Compact table of the latest 5–10 sanitized events linking into Requests.
2. **Requests (`/requests`)**
   - Filterable list by decision (`ALLOW`, `REDACT`, `BLOCK`), source (`gateway`, `playground`), and time window.
   - The details panel shows stage timings, matched policy names and finding metadata. It never displays prompt or response content.
3. **Policies (`/policies`)**
   - Clear rule cards for multiple enabled policies with priority ordering, PII handling (`allow`/`redact`/`block`), credential detection (`block`/`redact`), prompt injection threshold slider, and response inspection toggle.
4. **Playground (`/playground`)**
   - Pair the editable prompt and four synthetic presets with the local inspection result. Stack the panels on small screens. Clear stale results when editing, retrying or changing samples.
5. **Quickstart (`/quickstart`)**
   - Provide copyable PowerShell examples for key creation, a non-streaming mock request and revocation. Distinguish gateway traffic from Playground inspections and explain when data can leave the machine.

On the first Overview visit, show a dismissible native dialog. Support Escape and reopening via Getting started. Only the dismissal preference goes into local storage.

## Signature Interaction: The Security Checkpoint

The Overview demo illustrates application input → credentials → personal data → injection → policy → model. It shows a synthetic prompt, the detection, the reason for the decision and the simulated model input. Block stops the packet at policy. Redact replaces the email address. Allow preserves the prompt. The demo makes no inspection calls and never contributes to metrics.

Test in Playground passes only an allowlisted preset name in the URL. The user can edit the example before submitting it. Actual inspection results depend on workspace policies and detector scores.

Playground replays the five timings returned by the API after inspection completes. Show validation, policy loading, combined credential and PII scanning, injection screening and policy evaluation. Never imply a provider call. Show a temporary masked preview only for a verified redact result. On failure, show an error without inferred timings or a policy decision. Requests links lead to metadata only.

Use 200–300 ms transitions with explicit text labels. Under `prefers-reduced-motion`, show the full outcome immediately and omit packet, scan and guardian movement.
